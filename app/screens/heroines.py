"""Heroines: the 35 allies, their colour and how far their affection has come.

One text row each, no art until a row is tapped. The sheet shows her card, her
affection, a way to give a gift, and the milestones she has reached.
"""

from __future__ import annotations

import os

from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from app import data, haptics, theme
from app.fx import slide_in
from app.kit import Chip, Label, ListRow, MeterBar, Panel, PrimaryButton, Section, Title
from app.screens.base import BaseScreen

ART_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "assets", "cards",
)


def _art_path(number) -> str:
    try:
        path = os.path.join(ART_DIR, f"{int(number)}.jpg")
    except (TypeError, ValueError):
        return ""
    return path if os.path.exists(path) else ""


class GiftSheet(Widget):
    """The gifts you hold, and what each one gives her."""

    def __init__(self, on_close, on_pick, **kwargs):
        super().__init__(**kwargs)
        self._on_pick = on_pick
        self._on_close = on_close
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.86)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(14), dp(12)], spacing=dp(6))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        head.add_widget(Chip(text="GIFTS", colour=theme.GOLD))
        head.add_widget(Label(text="", size=theme.FONT_MICRO))
        # A full finger target: the small pill itself was easy to miss.
        close = Chip(text="Close", colour=theme.MUTED,
                     min_width=dp(76), min_height=dp(44))
        close.bind(on_touch_down=self._tap_close)
        head.add_widget(close)
        self._panel.add_widget(head)

        self._title = Title(text="", size=theme.FONT_HEADING, size_hint_y=None,
                            height=dp(28), shorten=True)
        self._panel.add_widget(self._title)
        self._note = Label(text="", size=theme.FONT_MICRO, colour=theme.MUTED,
                           size_hint_y=None, height=dp(18), shorten=True)
        self._panel.add_widget(self._note)

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                            bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._list = BoxLayout(orientation="vertical", size_hint_y=None,
                               spacing=dp(4))
        self._list.bind(minimum_height=self._list.setter("height"))
        scroll.add_widget(self._list)
        self._panel.add_widget(scroll)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        height = min(self.height * 0.78, dp(600))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def show(self, gifts: list[dict], heroine: dict) -> "GiftSheet":
        from gifts_data import get_heroine_vibe, get_vibe_display_name

        try:
            vibe = get_heroine_vibe(int(heroine["number"]))
            colour_name = get_vibe_display_name(vibe)
        except Exception:
            vibe, colour_name = "", ""
        self._title.text = f"A gift for {heroine['name']}"
        self._note.text = (f"Her colour is {colour_name}: a matching gift counts twice."
                           if colour_name else "A matching gift counts twice.")
        self._list.clear_widgets()
        if not gifts:
            self._list.add_widget(Label(text="No gifts yet. Wins drop some.",
                                        size=theme.FONT_SMALL, colour=theme.DIM,
                                        size_hint_y=None, height=dp(28)))
            return self
        for gift in gifts:
            matched = bool(vibe) and gift.get("vibe") == vibe
            gain = int(gift.get("affection") or 0) * (2 if matched else 1)
            chips = [f"x{gift['quantity']}"]
            if matched:
                chips.append("Her colour")
            self._list.add_widget(ListRow(
                title=gift["name"],
                subtitle=f"+{gain}% affection",
                chips=chips,
                colour=theme.PANEL_2 if matched else theme.BG_SOFT,
                border=theme.GOLD_DIM if matched else theme.LINE,
                on_tap=lambda _row, gift=gift: self._on_pick(gift["id"]),
            ))
        return self

    def _tap_close(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            self._on_close()
        return True

    def on_touch_down(self, touch):
        super().on_touch_down(touch)
        return True


class HeroineSheet(Widget):
    """One heroine: her face, her affection, a gift and her milestones."""

    def __init__(self, on_close, on_gift, on_claim, **kwargs):
        super().__init__(**kwargs)
        self._on_close = on_close
        self._on_gift = on_gift
        self._on_claim = on_claim
        self._heroine = {}
        self._milestone_rows = {}
        self._milestone_order = None
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.9)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        # The face, as on a card.
        self._face = Widget()
        self._art = Image(fit_mode="contain")
        self._face.add_widget(self._art)
        self._face.bind(pos=self._sync_face, size=self._sync_face)
        self.add_widget(self._face)

        self._panel = Panel(padding=[dp(14), dp(10)], spacing=dp(6))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        head.add_widget(Chip(text="HEROINE", colour=theme.GOLD))
        head.add_widget(Label(text="", size=theme.FONT_MICRO))
        # A full finger target: the small pill itself was easy to miss.
        close = Chip(text="Close", colour=theme.MUTED,
                     min_width=dp(76), min_height=dp(44))
        close.bind(on_touch_down=self._tap_close)
        head.add_widget(close)
        self._panel.add_widget(head)

        self._name = Title(text="", size=theme.FONT_HEADING, size_hint_y=None,
                           height=dp(26), shorten=True)
        self._panel.add_widget(self._name)
        self._line = Label(text="", size=theme.FONT_SMALL, colour=theme.MUTED,
                           size_hint_y=None, height=dp(18), shorten=True)
        self._panel.add_widget(self._line)

        bar_line = BoxLayout(size_hint_y=None, height=dp(18), spacing=dp(8))
        self._meter = MeterBar(value=0.0)
        bar_line.add_widget(self._meter)
        self._percent = Label(text="", size=theme.FONT_MICRO, colour=theme.GOLD,
                              size_hint_x=None, width=dp(40), halign="right")
        bar_line.add_widget(self._percent)
        self._panel.add_widget(bar_line)

        self._note = Label(text="", size=theme.FONT_MICRO, colour=theme.GOLD,
                           size_hint_y=None, height=dp(16), shorten=True)
        self._panel.add_widget(self._note)

        self._gift = PrimaryButton(text="GIVE A GIFT",
                                   on_tap=lambda _b: self._on_gift(self._heroine))
        self._panel.add_widget(self._gift)

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(2), size_hint_y=1,
                            bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._list = BoxLayout(orientation="vertical", size_hint_y=None,
                               spacing=dp(4))
        self._list.bind(minimum_height=self._list.setter("height"))
        scroll.add_widget(self._list)
        self._panel.add_widget(scroll)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        face = self.height * 0.5
        self._face.pos = (self.x, self.y + self.height - face)
        self._face.size = (self.width, face)
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, self.height - face)

    def _sync_face(self, *_):
        self._art.pos = self._face.pos
        self._art.size = self._face.size

    def show(self, heroine: dict, milestones: list[dict], gifts_held: int) -> "HeroineSheet":
        changed = str(self._heroine.get("number")) != str(heroine.get("number"))
        self._heroine = heroine
        if changed:
            self._note.text = ""
        progress = int(heroine.get("progress") or 0)
        self._name.text = heroine["name"]
        self._line.text = f"{heroine.get('vibe', '')}  ·  {heroine.get('type', '').title()}"
        self._meter.set_value(progress / 100.0)
        self._percent.text = f"{progress}%"
        art = _art_path(heroine["number"])
        self._art.source = art
        self._face.opacity = 1 if art else 0
        self._gift.children[0].text = ("GIVE A GIFT" if gifts_held
                                       else "NO GIFTS YET")
        self._gift.set_accent(bool(gifts_held))
        if self._note.text == "":
            self._note.text = (f"{gifts_held} gift{'s' if gifts_held != 1 else ''} ready."
                               if gifts_held else "Win matches to earn gifts.")

        self._sync_milestones(milestones)
        return self

    def _milestone_row(self, milestone: dict, state: str, colour,
                       tappable: bool) -> ListRow:
        return ListRow(
            title=milestone["label"],
            subtitle=f"{milestone['pct']}% affection",
            chips=[state],
            colour=theme.PANEL_2 if tappable else theme.BG_SOFT,
            border=theme.GOLD_DIM if tappable else theme.LINE,
            on_tap=(lambda _row, pct=milestone["pct"]:
                    self._on_claim(self._heroine, pct)) if tappable else None,
        )

    def _sync_milestones(self, milestones: list[dict]) -> None:
        """Update only the milestone rows whose state changed."""
        items = []
        for milestone in milestones:
            if milestone["claimed"]:
                state, colour, tappable = "Taken", theme.DIM, False
            elif milestone["reached"]:
                state, colour, tappable = "Claim", theme.GOLD, True
            else:
                state, colour, tappable = f"Needs {milestone['pct']}%", theme.MUTED, False
            items.append((milestone, state, colour, tappable))
        order = [int(milestone["pct"]) for milestone, _s, _c, _t in items]
        slots = self._milestone_rows
        if order != self._milestone_order:
            # A different heroine: build her short list once.
            self._list.clear_widgets()
            slots = {}
            self._milestone_rows = slots
            self._milestone_order = order
        for milestone, state, colour, tappable in items:
            pct = int(milestone["pct"])
            key = (state, tappable)
            slot = slots.get(pct)
            if slot is not None and slot["key"] == key:
                continue
            row = self._milestone_row(milestone, state, colour, tappable)
            old = slot["row"] if slot is not None else None
            slots[pct] = {"row": row, "key": key}
            if old is not None and old.parent is self._list:
                index = self._list.children.index(old)
                self._list.remove_widget(old)
                self._list.add_widget(row, index=index)
            else:
                self._list.add_widget(row)

    def say(self, text: str) -> None:
        self._note.text = text

    def _tap_close(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            self._on_close()
        return True

    def on_touch_down(self, touch):
        # Swallow the touch so the list below cannot take it.
        super().on_touch_down(touch)
        return True


class HeroinesScreen(BaseScreen):
    heading = "Heroines"
    back_target = "play_modes"

    def build(self) -> None:
        self._sheet = None
        self._gift_sheet = None
        self._gift_heroine = None
        self._claim_pending = False
        rows = data.heroines()
        gifts = data.gift_count()
        self._hero_data = {int(row["number"]): row for row in rows}
        self._hero_rows = {}
        started = sum(1 for row in rows if row["progress"] > 0)
        maxed = sum(1 for row in rows if row["progress"] >= 100)

        self._affection_section = Section(
            text=f"AFFECTION  {started} STARTED  {maxed} MAXED")
        self.body.add_widget(self._affection_section)
        note = Panel(size_hint_y=None, height=dp(66))
        self._gift_label = Label(text=f"{gifts} gifts to give. Win matches to earn more.",
                                 size=theme.FONT_BODY, size_hint_y=None, height=dp(22))
        note.add_widget(self._gift_label)
        note.add_widget(Label(text="Tap a heroine to gift her and claim milestones.",
                              size=theme.FONT_SMALL, colour=theme.MUTED,
                              size_hint_y=None, height=dp(18)))
        self.body.add_widget(note)

        for heroine in rows:
            row = self._row(heroine)
            self._hero_rows[int(heroine["number"])] = row
            self.body.add_widget(row)

    def _row(self, heroine: dict) -> ListRow:
        chips = [f"{heroine['progress']}%"]
        if heroine["claimed"]:
            chips.append(f"{heroine['claimed']} claimed")
        return ListRow(
            title=heroine["name"],
            subtitle=f"{heroine['vibe']}  ·  {heroine['type'].title()}",
            chips=chips,
            colour=theme.PANEL_2 if heroine["progress"] >= 100 else theme.BG_SOFT,
            border=theme.GOLD_DIM if heroine["progress"] >= 100 else theme.LINE,
            on_tap=lambda _row, heroine=heroine: self._open_card(heroine),
        )

    def on_back_pressed(self) -> bool:
        gift = getattr(self, "_gift_sheet", None)
        if gift is not None and gift.parent is self:
            self._close_gifts()
            return True
        sheet = getattr(self, "_sheet", None)
        if sheet is not None and sheet.parent is self:
            # Same close as the sheet's button, so the list repaints.
            self._close_card()
            return True
        return super().on_back_pressed()

    # ── the pulled-up heroine ──────────────────────────────────────────────
    def _open_card(self, heroine: dict) -> None:
        if self._sheet is None:
            self._sheet = HeroineSheet(on_close=self._close_card,
                                       on_gift=self._open_gifts,
                                       on_claim=self._claim)
        if str(self._sheet._heroine.get("number")) != str(heroine.get("number")):
            self._sheet._note.text = ""
        self.show_sheet(self._sheet)
        self._refresh_sheet(heroine)

    def _refresh_sheet(self, heroine: dict) -> None:
        sheet = self._sheet
        if sheet is None:
            return
        sheet.show(heroine, data.affection_milestones(heroine), data.gift_count())

    def _close_card(self) -> None:
        self._close_gifts()
        self.hide_sheet(self._sheet)
        self._sync_rows()  # the list carries the new affection

    def demo_open(self) -> None:
        """Open the first heroine. The screenshot runner uses this."""
        rows = data.heroines()
        if rows:
            self._open_card(rows[0])

    # ── gifts ──────────────────────────────────────────────────────────────
    def _open_gifts(self, heroine: dict) -> None:
        self._gift_heroine = dict(heroine)
        if self._gift_sheet is None:
            self._gift_sheet = GiftSheet(on_close=self._close_gifts,
                                         on_pick=self._pick_gift)
        self._gift_sheet.pos = self.pos
        self._gift_sheet.size = self.size
        self._gift_sheet.show(data.gifts(), heroine)
        if self._gift_sheet.parent is not self:
            self.add_widget(self._gift_sheet)
        slide_in(self._gift_sheet)

    def _pick_gift(self, gift_id: str) -> None:
        """Give on the next frame, so closing the sheet is not done mid-touch."""
        heroine = dict(getattr(self, "_gift_heroine", {}) or {})
        if not heroine:
            return
        Clock.schedule_once(lambda *_args: self._give(heroine, gift_id), 0)

    def _close_gifts(self) -> None:
        sheet = self._gift_sheet
        if sheet is not None and sheet.parent is self:
            self.remove_widget(sheet)

    def _give(self, heroine: dict, gift_id: str) -> None:
        result = data.give_gift(int(heroine["number"]), gift_id)
        self._close_gifts()
        if result.get("error"):
            if self._sheet is not None:
                self._sheet.say(str(result["error"]))
            return
        fresh = self._sync_rows().get(int(heroine["number"])) or self._fresh(heroine["number"])
        note = f"+{result['gain']}% affection"
        if result.get("matched"):
            note += " (her colour)"
        if self._sheet is not None:
            self._sheet._note.text = note
        self._refresh_sheet(fresh)

    def _claim(self, heroine: dict, threshold: int) -> None:
        """Claim on the next frame, so the tapped row is not replaced mid-touch."""
        if getattr(self, "_claim_pending", False):
            return
        self._claim_pending = True
        hero = dict(heroine)
        Clock.schedule_once(lambda *_args: self._do_claim(hero, int(threshold)), 0)

    def _do_claim(self, heroine: dict, threshold: int) -> None:
        self._claim_pending = False
        label = next((str(m.get("label") or "")
                      for m in data.affection_milestones(heroine)
                      if int(m.get("pct") or 0) == threshold), "")
        result = data.claim_affection(int(heroine["number"]), threshold)
        if self._sheet is not None:
            if result.get("error"):
                self._sheet.say(str(result["error"]))
            else:
                self._sheet.say(f"{label or 'Milestone'} claimed.")
        fresh = self._sync_rows().get(int(heroine["number"])) or self._fresh(heroine["number"])
        self._refresh_sheet(fresh)

    def _sync_rows(self, rows: list[dict] | None = None) -> dict[int, dict]:
        """Update only the heroine rows that changed, and the two counters."""
        rows = rows if rows is not None else data.heroines()
        data_by_number = getattr(self, "_hero_data", {})
        widgets = getattr(self, "_hero_rows", {})
        for heroine in rows:
            number = int(heroine["number"])
            old = data_by_number.get(number)
            data_by_number[number] = heroine
            if (old is not None and old.get("progress") == heroine.get("progress")
                    and old.get("claimed") == heroine.get("claimed")):
                continue
            row = self._row(heroine)
            previous = widgets.get(number)
            widgets[number] = row
            if previous is not None and previous.parent is self.body:
                index = self.body.children.index(previous)
                self.body.remove_widget(previous)
                self.body.add_widget(row, index=index)
            else:
                self.body.add_widget(row)
        self._hero_data = data_by_number
        self._hero_rows = widgets
        section = getattr(self, "_affection_section", None)
        if section is not None:
            started = sum(1 for row in data_by_number.values() if row["progress"] > 0)
            maxed = sum(1 for row in data_by_number.values() if row["progress"] >= 100)
            section.set_text(f"AFFECTION  {started} STARTED  {maxed} MAXED")
        label = getattr(self, "_gift_label", None)
        if label is not None:
            gifts = data.gift_count()
            label.text = f"{gifts} gifts to give. Win matches to earn more."
        return data_by_number

    def _fresh(self, number: int) -> dict:
        for row in data.heroines():
            if int(row["number"]) == int(number):
                return row
        return {"number": number, "name": f"Card {number}", "vibe": "",
                "type": "HEROINE", "text": "", "progress": 0, "claimed": 0,
                "claimed_pcts": []}
