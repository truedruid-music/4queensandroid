"""Quests: daily rotation, repeatable slots and the milestone ladders.

Four daily quests rotate each weekday, three repeatable slots reroll as they
are claimed, and hundreds of milestone quests give rising targets. Milestones
are grouped into families and shown thirty rows at a time so the phone stays
fast; READY puts every finished reward at the top.
"""

from __future__ import annotations

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView

from app import data, haptics, theme
from app.fx import BurstOverlay
from app.kit import Chip, Label, ListRow, PrimaryButton
from app.screens.base import BaseScreen

PAGE_SIZE = 30

FAMILY_GROUPS = (
    ("cards", "CARDS", (
        "play_cards", "play_items", "play_events", "play_actions", "play_charm",
        "play_white_cards", "play_black_cards", "play_blue_cards",
        "play_green_cards", "play_pink_cards",
    )),
    ("heroines", "HEROINES", (
        "play_heroines", "play_heroines_match", "play_specific_heroine",
    )),
    ("effects", "EFFECTS", (
        "search_effects", "draw_effects", "weave_effects", "pluck_effects",
        "discard_cards",
    )),
    ("mana", "MANA", (
        "gain_mana_white", "gain_mana_black", "gain_mana_blue", "gain_mana_green",
        "gain_mana_pink", "gain_mana_yellow", "gain_mana_capacity", "mana_colors",
        "mana_colors_multi",
    )),
    ("matches", "MATCHES", ("win_match", "defeat_opponents", "field_heroines")),
    ("collection", "COLLECTION", ("open_packs", "currency_earned", "draft_complete")),
)

FAMILY_LABEL: dict[str, str] = {}
FAMILY_OF: dict[str, str] = {}
FAMILY_RANK: dict[str, int] = {}
CATEGORY_RANK: dict[str, int] = {}
for _index, (_key, _label, _categories) in enumerate(FAMILY_GROUPS):
    FAMILY_LABEL[_key] = _label
    for _category_index, _category in enumerate(_categories):
        FAMILY_OF[_category] = _key
        FAMILY_RANK[_category] = _index
        CATEGORY_RANK[_category] = _category_index

REWARD_LABELS = {"gift": "Gift", "icon": "Icon", "logo": "Logo", "click_effect": "Effect"}
READY_LABEL = "READY TO CLAIM"


def _family_key(quest: dict) -> str:
    return FAMILY_OF.get(str(quest.get("category") or ""), "collection")


def _sort_key(quest: dict):
    category = str(quest.get("category") or "")
    return (
        FAMILY_RANK.get(category, len(FAMILY_GROUPS)),
        CATEGORY_RANK.get(category, 99),
        int(quest.get("heroine_card_number") or 0),
        int(quest.get("target") or 0),
        str(quest.get("name") or ""),
    )


class QuestsScreen(BaseScreen):
    heading = "Quests"

    def __init__(self, nav=None, **kwargs):
        self._family = "ALL"
        self._page = PAGE_SIZE
        self._milestones: list[dict] = []
        self._chips: dict[str, Chip] = {}
        self._list_box = None
        self._count_label = None
        self._notice = ""
        super().__init__(nav=nav, **kwargs)
        # Claiming a quest throws a small burst of sparks over the screen.
        self._fx = BurstOverlay()
        self._fx.pos = self.pos
        self._fx.size = self.size
        self.bind(pos=self._sync_fx, size=self._sync_fx)
        self.add_widget(self._fx)

    def _sync_fx(self, *_):
        if getattr(self, "_fx", None) is not None:
            self._fx.pos = self.pos
            self._fx.size = self.size

    def build(self) -> None:
        quests = data.quests()
        daily = quests["daily"]
        repeatable = quests["repeatable"]
        self._milestones = quests["milestones"]

        done_today = sum(1 for quest in daily if quest["done"])
        self.section(f"TODAY  {done_today} OF {len(daily)} DONE")
        for quest in daily:
            self.body.add_widget(self._row(quest))
        if not daily:
            self.body.add_widget(self._empty("No daily quests are set for today."))

        ready_repeatable = sum(1 for quest in repeatable if quest["done"])
        self.section(f"REPEATABLE  {ready_repeatable} OF {len(repeatable)} READY")
        for quest in repeatable:
            self.body.add_widget(self._row(quest))
        if not repeatable:
            self.body.add_widget(self._empty("No repeatable quest slots."))

        claimed = sum(1 for quest in self._milestones if quest["claimed"])
        self.section(f"MILESTONES  {claimed} OF {len(self._milestones)} CLAIMED")
        if self._notice:
            self.body.add_widget(Label(
                text=self._notice, size=theme.FONT_SMALL, colour=theme.DANGER,
                size_hint_y=None, height=dp(22), shorten=True))
            self._notice = ""

        self._build_filters()

        self._count_label = Label(text="", size=theme.FONT_SMALL, colour=theme.MUTED,
                                  size_hint_y=None, height=dp(22), shorten=True)
        self.body.add_widget(self._count_label)

        self._list_box = BoxLayout(orientation="vertical", size_hint_y=None,
                                   spacing=dp(4))
        self._list_box.bind(minimum_height=self._list_box.setter("height"))
        self.body.add_widget(self._list_box)
        self._fill_milestones()

    def on_enter(self, *args):
        # Progress and the daily rotation can change while this screen is out
        # of sight, so read them fresh every time the screen opens.
        super().on_enter(*args)
        self._refresh(keep_scroll=False)
        self._scroll_top()

    # ── milestone filters ───────────────────────────────────────────────────
    def _build_filters(self) -> None:
        ready_total = sum(1 for quest in self._milestones
                          if quest["done"] and not quest["claimed"])
        options = [("ALL", "ALL"),
                   ("READY", f"READY {ready_total}" if ready_total else "READY")]
        for key, label, _categories in FAMILY_GROUPS:
            open_count = sum(
                1 for quest in self._milestones
                if not quest["claimed"] and _family_key(quest) == key)
            options.append((key, f"{label} {open_count}"))
        scroll = ScrollView(do_scroll_x=True, do_scroll_y=False, bar_width=0,
                            size_hint_y=None, height=dp(32))
        box = BoxLayout(orientation="horizontal", size_hint=(None, 1), spacing=dp(6))
        box.bind(minimum_width=box.setter("width"))
        self._chips = {}
        for value, label in options:
            chip = Chip(text=label, colour=theme.GOLD, min_height=dp(28))
            chip.bind(on_touch_down=lambda c, t, v=value: self._tap_filter(c, t, v))
            self._chips[value] = chip
            box.add_widget(chip)
        scroll.add_widget(box)
        self.body.add_widget(scroll)
        self._paint_chips()

    def _paint_chips(self) -> None:
        for value, chip in self._chips.items():
            chosen = value == self._family
            chip._bg_colour.rgba = theme.GOLD if chosen else theme.PANEL_3
            chip.color = theme.BG if chosen else theme.MUTED

    def _tap_filter(self, chip, touch, value: str):
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        haptics.tap()
        if self._family != value:
            self._family = value
            self._page = PAGE_SIZE
            self._paint_chips()
            self._fill_milestones()
            self._scroll_top()
        return True

    def _visible_milestones(self) -> list[dict]:
        """Open milestones for the current filter: ready ones first."""
        open_rows = [quest for quest in self._milestones if not quest["claimed"]]
        ready = sorted((q for q in open_rows if q["done"]), key=_sort_key)
        rest = sorted((q for q in open_rows if not q["done"]), key=_sort_key)
        if self._family == "READY":
            return ready
        if self._family == "ALL":
            return ready + rest
        return ([quest for quest in ready if _family_key(quest) == self._family]
                + [quest for quest in rest if _family_key(quest) == self._family])

    def _fill_milestones(self) -> None:
        if self._list_box is None:
            return
        self._list_box.clear_widgets()
        rows = self._visible_milestones()
        shown = rows[:self._page]
        remaining = len(rows) - len(shown)
        ready_total = sum(1 for quest in rows if quest["done"])
        if self._count_label is not None:
            self._count_label.text = (
                f"SHOWING {len(shown)} OF {len(rows)} OPEN  ·  "
                f"{ready_total} READY TO CLAIM")

        if not rows:
            message = ("Nothing is ready to claim." if self._family == "READY"
                       else "No open milestones here. Well played.")
            self._list_box.add_widget(self._empty(message))
            return

        last_header = None
        for quest in shown:
            header = (READY_LABEL if quest["done"]
                      else FAMILY_LABEL[_family_key(quest)])
            if header != last_header:
                self._list_box.add_widget(Label(
                    text=header, size=theme.FONT_MICRO,
                    colour=theme.GOLD if header == READY_LABEL else theme.MUTED,
                    size_hint_y=None, height=dp(24)))
                last_header = header
            self._list_box.add_widget(self._row(quest))
        if remaining > 0:
            step = min(PAGE_SIZE, remaining)
            self._list_box.add_widget(PrimaryButton(
                text=f"SHOW {step} MORE  ({remaining} LEFT)",
                accent=False,
                on_tap=lambda _button: self._show_more()))

    def _show_more(self) -> None:
        self._page += PAGE_SIZE
        self._fill_milestones()

    def _scroll_top(self) -> None:
        scroll = self.body.parent
        if scroll is not None and hasattr(scroll, "scroll_y"):
            scroll.scroll_y = 1

    # ── rows and claiming ───────────────────────────────────────────────────
    def _empty(self, text: str) -> Label:
        return Label(text=text, size=theme.FONT_SMALL, colour=theme.DIM,
                     halign="center", size_hint_y=None, height=dp(28))

    def _row(self, quest: dict) -> ListRow:
        claimed = bool(quest.get("claimed"))
        ready = bool(quest["done"]) and not claimed
        if claimed:
            state = "Claimed"
        elif quest["done"]:
            state = "Claim"
        else:
            state = f"{quest['current']}/{quest['target']}"
        chips = [state]
        reward_type = quest.get("reward_type") or "currency"
        if reward_type == "currency" and quest.get("reward"):
            chips.append(f"+{quest['reward']}")
        elif reward_type in REWARD_LABELS:
            chips.append(REWARD_LABELS[reward_type])
        elif quest.get("reward_id"):
            chips.append(str(reward_type).replace("_", " ").title())
        return ListRow(
            title=quest["name"],
            subtitle=quest["description"],
            chips=chips,
            colour=theme.PANEL_2 if ready else theme.BG_SOFT,
            border=theme.GOLD_DIM if ready else theme.LINE,
            on_tap=(lambda _row, quest=quest: self._claim(quest)) if ready else None,
        )

    def _claim(self, quest: dict) -> None:
        """Take a finished quest's reward, then redraw the list in place."""
        if quest.get("claimed"):
            return
        result = data.claim(quest) or {}
        self._notice = str(result.get("error") or "")
        claimed = not self._notice and not result.get("already_claimed")
        self._refresh()
        if claimed:
            # A small gold burst at the middle of the screen. The list has
            # just been rebuilt, so a fixed centre is always in view.
            self._fx.burst((self.width / 2, self.height / 2), "S")

    def _refresh(self, keep_scroll: bool = True) -> None:
        scroll = self.body.parent
        keep = None
        if keep_scroll and scroll is not None and hasattr(scroll, "scroll_y"):
            keep = scroll.scroll_y
        self.body.clear_widgets()
        self.build()
        self.set_currency(data.currency())
        if keep is not None:
            scroll.scroll_y = keep
            Clock.schedule_once(lambda *_: setattr(scroll, "scroll_y", keep), 0)
