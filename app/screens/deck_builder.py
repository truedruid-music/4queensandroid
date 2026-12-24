"""Deck Builder for SP and MP decks.

SP decks only show cards the player owns through SP progress. MP decks show
every card in the pool, whether owned or not. Both modes have search, type,
colour and cost filters, tap-for-details, a slide-out decklist whose cards
can be selected and have copies added or removed, and the deck rules in the
footer.
"""

from __future__ import annotations

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import NumericProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from app import data, haptics, theme
from app.fx import slide_in
from app.kit import (Chip, Label, ListRow, Panel, PrimaryButton, Section,
                     Tappable, Title)
from app.screens.base import BaseScreen

DECK_SIZE = 40
MAX_COPIES = 4
TYPES = ("ALL", "HEROINE", "ACTION", "EVENT", "ITEM", "CHARM")
TYPE_LABELS = {
    "ALL": "All types",
    "HEROINE": "Heroine",
    "ACTION": "Action",
    "EVENT": "Event",
    "ITEM": "Item",
    "CHARM": "Charm",
}
COLOURS = (
    ("ALL", "Any colour"),
    ("WHITE", "White"),
    ("BLACK", "Black"),
    ("BLUE", "Blue"),
    ("GREEN", "Green"),
    ("PINK", "Pink"),
    ("YELLOW", "Yellow"),
    ("NONE", "No colour"),
)
COSTS = ("ALL",) + tuple(data.MANA_CURVE_BINS)
MODE_TITLES = {"sp": "SP Deck Builder", "mp": "MP Deck Builder"}
CURVE_BINS = data.MANA_CURVE_BINS
DECKLIST_HINT = "Tap a card for details  \u00b7  \u2212 / + change copies"


def _copy_cap(card: dict, mode: str) -> int:
    """Most copies a card may have in this builder."""
    kind = str(card.get("type") or "").upper()
    limit = 1 if kind == "HEROINE" else MAX_COPIES
    if mode == "sp":
        owned = int(card.get("owned") or 0)
        return max(0, min(limit, owned))
    return limit


def _card_cost(card: dict) -> int:
    """Total printed mana cost of a card (the same figure the curve uses)."""
    return sum(int(value or 0) for value in (card.get("costs") or {}).values())


def _card_colours(card: dict) -> set[str]:
    """The colours a card belongs to: its costs, or an Item/Charm's text."""
    costs = card.get("costs") or {}
    found = {str(name).upper() for name in costs}
    if not found and str(card.get("type") or "").upper() in ("ITEM", "CHARM"):
        upper = str(card.get("text") or "").upper()
        found = {name for name in theme.MANA_ORDER if name in upper}
    return found


class Stepper(Tappable):
    """A 34 dp square with one sign on it."""

    def __init__(self, text, on_tap, **kwargs):
        self.on_tap = on_tap
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("size", (dp(34), dp(34)))
        kwargs.setdefault("padding", [dp(0), dp(0)])
        kwargs.setdefault("colour", theme.PANEL_3)
        kwargs.setdefault("border", theme.LINE)
        kwargs.setdefault("radius", theme.RADIUS_SMALL)
        super().__init__(**kwargs)
        self.add_widget(Label(text=text, size=theme.FONT_HEADING, colour=theme.TEXT,
                              halign="center"))

    def press_look(self):
        self.set_colour(theme.PANEL_2)

    def tap_action(self):
        if self.on_tap:
            self.on_tap()


class StepperRow(Tappable):
    """One card in the builder: tap for details, minus and plus to change count."""

    def __init__(self, card: dict, count: int, on_step, mode: str = "sp",
                 on_tap=None, **kwargs):
        self._card = card
        self._mode = mode
        self._count = int(count or 0)
        self._on_card_tap = on_tap
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(58))
        kwargs.setdefault("padding", [dp(10), dp(6)])
        kwargs.setdefault("spacing", dp(8))
        kwargs.setdefault("colour", theme.BG_SOFT)
        kwargs.setdefault("border", theme.LINE)
        # The same stripe the Cards screen gives the card.
        kwargs.setdefault("tint", theme.card_colours(card.get("costs"), card.get("type"),
                                                     card.get("text")))
        super().__init__(**kwargs)

        left = BoxLayout(orientation="vertical", spacing=dp(1))
        left.add_widget(Label(text=card["name"], size=theme.FONT_BODY, shorten=True))
        # The cost wears the game's own mana symbols, as it does in a match.
        meta = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(18),
                         spacing=dp(6))
        meta.add_widget(Label(text=_subtitle(card, mode), size=theme.FONT_MICRO,
                              colour=theme.MUTED, shorten=True))
        costs = card.get("costs") or {}
        if costs:
            from app.match.view import ManaCost

            meta.add_widget(ManaCost(costs))
        left.add_widget(meta)
        self.add_widget(left)

        self._count_label = Label(text="", size=theme.FONT_BODY, colour=theme.GOLD,
                                  size_hint_x=None, width=dp(26), halign="center")
        box = BoxLayout(size_hint_x=None, spacing=dp(4))
        box.bind(minimum_width=box.setter("width"))
        self._minus = Stepper("\u2212", lambda: on_step(card, -1))
        self._plus = Stepper("+", lambda: on_step(card, 1))
        box.add_widget(self._minus)
        box.add_widget(self._count_label)
        box.add_widget(self._plus)
        self.add_widget(box)
        self.set_count(count, card)

    def tap_action(self):
        if self._on_card_tap:
            self._on_card_tap(self._card)

    def press_look(self):
        self.set_colour(theme.PANEL_3)

    def rest_look(self):
        self._paint_row()

    def _paint_row(self) -> None:
        self.set_colour(theme.BG_SOFT)
        self.set_border(theme.GOLD_DIM if self._count else theme.LINE)

    def set_count(self, count: int, card: dict) -> None:
        self._card = card
        self._count = int(count or 0)
        cap = _copy_cap(card, self._mode)
        self._count_label.text = str(self._count) if self._count else "\u00b7"
        self._count_label.color = theme.GOLD if self._count else theme.DIM
        self._plus.opacity = 0.42 if self._count >= cap else 1.0
        self._minus.opacity = 0.42 if self._count <= 0 else 1.0
        self._paint_row()


def _subtitle(card: dict, mode: str) -> str:
    """The type, rarity and owned count. The cost is a row of symbols."""
    kind = str(card.get("type") or "CARD").title()
    rarity = str(card.get("rarity") or "").upper()
    owned = int(card.get("owned") or 0)
    bits = [kind]
    if rarity:
        bits.append(rarity)
    if owned > 0:
        bits.append(f"own {owned}")
    elif mode == "mp":
        bits.append("not owned")
    else:
        bits.append("not owned")
    if not (card.get("costs") or {}):
        bits.append("no cost")
    return "  \u00b7  ".join(bits)


class PowerSheet(Widget):
    """The deck powers on offer. One tap takes one."""

    def __init__(self, on_pick, on_close, **kwargs):
        super().__init__(**kwargs)
        self._on_pick = on_pick
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.86)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(14), dp(12)], spacing=dp(6))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(8))
        head.add_widget(Chip(text="DECK POWER", colour=theme.GOLD))
        head.add_widget(Label(text="", size=theme.FONT_MICRO))
        close = Chip(text="Close", colour=theme.MUTED)
        close.bind(on_touch_down=lambda chip, touch: self._close(chip, touch, on_close))
        head.add_widget(close)
        self._panel.add_widget(head)

        self._note = Label(text="One power per deck. It is used once a turn in a match.",
                           size=theme.FONT_MICRO, colour=theme.MUTED,
                           size_hint_y=None, height=dp(18), shorten=True)
        self._panel.add_widget(self._note)

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                            bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._list = BoxLayout(orientation="vertical", size_hint_y=None,
                               spacing=dp(6))
        self._list.bind(minimum_height=self._list.setter("height"))
        scroll.add_widget(self._list)
        self._panel.add_widget(scroll)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        height = min(self.height * 0.78, dp(600))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def _close(self, chip, touch, on_close):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            on_close()
        return True

    def show(self, powers: list[dict], current: str) -> "PowerSheet":
        self._list.clear_widgets()
        for power in powers:
            row = ListRow(
                title=power["name"],
                subtitle=power["text"],
                icon=power.get("icon") or None,
                chips=["In use"] if power["id"] == current else None,
                colour=theme.PANEL_2 if power["id"] == current else theme.BG_SOFT,
                border=theme.GOLD_DIM if power["id"] == current else theme.LINE,
                on_tap=lambda _row, power=power: self._on_pick(power["id"]),
            )
            self._list.add_widget(row)
        return self

    def on_touch_down(self, touch):
        super().on_touch_down(touch)
        return True


class CurveChart(Widget):
    """A small bar chart of mana costs, 0 to 6+. Bars grow when they change."""

    anim = NumericProperty(1.0)

    def __init__(self, **kwargs):
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(62))
        super().__init__(**kwargs)
        self._counts = {label: 0 for label in CURVE_BINS}
        self._from = dict(self._counts)
        self._bars = []
        with self.canvas:
            for _label in CURVE_BINS:
                colour = Color(*theme.GOLD_DIM)
                rect = RoundedRectangle(pos=(0, 0), size=(0, 0), radius=[dp(2)])
                self._bars.append((colour, rect))
        self._count_labels = []
        self._cost_labels = []
        for label in CURVE_BINS:
            count = Label(text="", size=theme.FONT_MICRO, colour=theme.GOLD,
                          halign="center", size_hint=(None, None))
            self._count_labels.append(count)
            self.add_widget(count)
            cost = Label(text=label, size=theme.FONT_MICRO, colour=theme.MUTED,
                         halign="center", size_hint=(None, None))
            self._cost_labels.append(cost)
            self.add_widget(cost)
        self.bind(pos=self._sync, size=self._sync, anim=self._sync)
        self._sync()

    def set_counts(self, counts) -> None:
        target = {label: int((counts or {}).get(label, 0) or 0)
                  for label in CURVE_BINS}
        if target == self._counts:
            return
        self._from = dict(self._counts)
        self._counts = target
        Animation.cancel_all(self, "anim")
        self.anim = 0.0
        Animation(anim=1.0, d=0.24, t="out_quad").start(self)
        self._sync()

    def _sync(self, *_):
        axis = dp(14)
        chart = max(1.0, self.height - axis * 2)
        column = self.width / len(CURVE_BINS)
        bar_width = min(dp(22), max(dp(6), column * 0.55))
        top = max(self._counts.values()) or 1
        share = max(0.0, min(1.0, float(self.anim)))
        for index, label in enumerate(CURVE_BINS):
            target = self._counts.get(label, 0)
            start = self._from.get(label, target)
            shown = start + (target - start) * share
            centre = self.x + column * (index + 0.5)
            bottom = self.y + axis
            height = chart * shown / top if shown > 0 else 0.0
            if target > 0 and shown > 0:
                height = max(dp(1.5), height)
            colour, rect = self._bars[index]
            colour.rgba = theme.GOLD if target else theme.GOLD_DIM
            rect.pos = (centre - bar_width / 2, bottom)
            rect.size = (bar_width, height) if shown > 0 else (0, 0)
            count_label = self._count_labels[index]
            count_label.text = str(target) if target else ""
            count_label.size = (column, axis)
            count_label.pos = (centre - column / 2, self.y + self.height - axis)
            cost_label = self._cost_labels[index]
            cost_label.size = (column, axis)
            cost_label.pos = (centre - column / 2, self.y)


class DeckStatsSheet(Widget):
    """Detailed numbers for the deck in the builder, pulled up over it."""

    def __init__(self, on_close, **kwargs):
        super().__init__(**kwargs)
        self._on_close = on_close
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.86)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(14), dp(12)], spacing=dp(6))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        head.add_widget(Chip(text="DECK STATS", colour=theme.GOLD))
        head.add_widget(Label(text="", size=theme.FONT_MICRO))
        close = Chip(text="Close", colour=theme.MUTED, min_width=dp(72),
                     min_height=dp(36))
        close.bind(on_touch_down=self._tap_close)
        head.add_widget(close)
        self._panel.add_widget(head)

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                            bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._body = BoxLayout(orientation="vertical", size_hint_y=None,
                               spacing=dp(4))
        self._body.bind(minimum_height=self._body.setter("height"))
        scroll.add_widget(self._body)
        self._panel.add_widget(scroll)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        height = min(self.height * 0.84, dp(640))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def _tap_close(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            self._on_close()
        return True

    def update(self, stats: dict, mode: str = "sp",
               issues: list[str] | None = None) -> "DeckStatsSheet":
        self._body.clear_widgets()
        total = int(stats.get("total") or 0)
        unique = int(stats.get("unique") or 0)
        self._body.add_widget(Label(
            text=f"{total} of {DECK_SIZE} cards  \u00b7  {unique} different  \u00b7  {mode.upper()}",
            size=theme.FONT_SMALL, colour=theme.TEXT, size_hint_y=None,
            height=dp(20), shorten=True))

        self._body.add_widget(Section(text="RULES"))
        heroines = int(stats.get("heroines") or 0)
        heroine_cost = int(stats.get("heroine_cost") or 0)
        self._body.add_widget(self._row(
            "Heroines", f"{heroines} / 4",
            theme.GOLD if heroines == 4 else theme.DANGER))
        self._body.add_widget(self._row(
            "Heroine cost", f"{heroine_cost} / {data.HEROINE_COST_MINIMUM}",
            theme.GOLD if heroine_cost >= data.HEROINE_COST_MINIMUM else theme.DANGER))
        issues = list(issues or [])
        if issues:
            for issue in issues[:4]:
                self._body.add_widget(Label(
                    text=issue, size=theme.FONT_SMALL, colour=theme.DANGER,
                    size_hint_y=None, height=dp(18), shorten=True))
            if len(issues) > 4:
                self._body.add_widget(Label(
                    text=f"and {len(issues) - 4} more", size=theme.FONT_SMALL,
                    colour=theme.MUTED, size_hint_y=None, height=dp(18)))
        else:
            self._body.add_widget(self._row("Rules", "All good", theme.GREEN))

        self._body.add_widget(Section(text="CARD TYPES"))
        types = stats.get("types") or {}
        labels = {"HEROINE": "Heroines", "ACTION": "Actions", "EVENT": "Events",
                  "ITEM": "Items", "CHARM": "Charms"}
        kinds = ([kind for kind in data.CARD_TYPE_ORDER if types.get(kind)]
                 + sorted(kind for kind in types if kind not in data.CARD_TYPE_ORDER))
        if not kinds:
            self._body.add_widget(Label(text="No cards yet.", size=theme.FONT_SMALL,
                                        colour=theme.DIM, size_hint_y=None,
                                        height=dp(18)))
        for kind in kinds:
            self._body.add_widget(self._row(
                labels.get(kind, kind.title()), str(int(types.get(kind) or 0)),
                theme.TYPE_COLOUR.get(kind, theme.TEXT)))

        self._body.add_widget(Section(text="MANA"))
        paid = int(stats.get("paid") or 0)
        self._body.add_widget(self._row(
            "Total mana pips", str(int(stats.get("mana_total") or 0))))
        self._body.add_widget(self._row("Cards with a cost", str(paid)))
        self._body.add_widget(self._row(
            "Free cards", str(int(stats.get("free") or 0))))
        if paid:
            self._body.add_widget(self._row(
                "Average cost", f"{float(stats.get('average_cost') or 0):.2f}"))
        mana = stats.get("mana") or {}
        mana_cards = stats.get("mana_cards") or {}
        colours = [name for name in theme.MANA_ORDER if int(mana.get(name) or 0)]
        if not colours:
            self._body.add_widget(self._row("Colours", "No coloured mana", theme.DIM))
        for name in colours:
            self._body.add_widget(self._row(
                name.title(),
                f"{int(mana.get(name) or 0)} pips  \u00b7  {int(mana_cards.get(name) or 0)} cards"))

        self._body.add_widget(Section(text="MANA SOURCES (ITEMS)"))
        sources = stats.get("mana_sources") or {}
        source_order = [name for name in (*theme.MANA_ORDER, "VIOLET")
                        if int(sources.get(name) or 0)]
        if not source_order:
            self._body.add_widget(self._row("From Items", "None", theme.DIM))
        for name in source_order:
            self._body.add_widget(self._row(
                name.title(), str(int(sources.get(name) or 0)),
                theme.mana_colour(name)))
        items = int(stats.get("mana_source_items") or 0)
        if items:
            self._body.add_widget(self._row(
                "Items that make mana", str(items), theme.MUTED))

        self._body.add_widget(Section(text="MANA CURVE"))
        chart = CurveChart()
        chart.set_counts(stats.get("curve") or {})
        self._body.add_widget(chart)

        self._body.add_widget(Section(text="HEROINE FIELD COST"))
        self._body.add_widget(self._row(
            "Cards needing Heroines",
            str(int(stats.get("girl_cards") or 0))))
        self._body.add_widget(self._row(
            "Highest field cost", str(int(stats.get("max_girl") or 0))))
        self._body.add_widget(self._row(
            "Total field cost pips", str(int(stats.get("girl_total") or 0))))

        self._body.add_widget(Section(text="RARITIES"))
        rarities = stats.get("rarities") or {}
        order = ([name for name in data.RARITY_ORDER if rarities.get(name)]
                 + sorted(name for name in rarities if name not in data.RARITY_ORDER))
        if not order:
            self._body.add_widget(Label(text="No rarity data.", size=theme.FONT_SMALL,
                                        colour=theme.DIM, size_hint_y=None,
                                        height=dp(18)))
        for name in order:
            self._body.add_widget(self._row(name, str(int(rarities.get(name) or 0))))
        return self

    @staticmethod
    def _row(label: str, value: str, colour=None) -> BoxLayout:
        row = BoxLayout(orientation="horizontal", size_hint_y=None,
                        height=dp(24), spacing=dp(8))
        row.add_widget(Label(text=label, size=theme.FONT_SMALL,
                             colour=theme.MUTED, shorten=True))
        row.add_widget(Label(text=value, size=theme.FONT_SMALL,
                             colour=colour or theme.TEXT, halign="right",
                             shorten=True, size_hint_x=None, width=dp(140)))
        return row

    def on_touch_down(self, touch):
        super().on_touch_down(touch)
        return True


class DecklistRow(Tappable):
    """One card in the decklist: tap to select it, minus and plus change copies."""

    def __init__(self, card: dict, count: int, mode: str, on_step, on_select,
                 selected: bool = False, **kwargs):
        self._card = card
        self._mode = mode
        self._count = int(count or 0)
        self._on_select = on_select
        self._selected = False
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(58))
        kwargs.setdefault("padding", [dp(8), dp(5)])
        kwargs.setdefault("spacing", dp(6))
        kwargs.setdefault("colour", theme.BG_SOFT)
        kwargs.setdefault("border", theme.LINE)
        kwargs.setdefault("tint", theme.card_colours(card.get("costs"), card.get("type"),
                                                     card.get("text")))
        super().__init__(**kwargs)

        left = BoxLayout(orientation="vertical", spacing=dp(2))
        self._left = left
        # The name and its copy count sit together on the top line. The name
        # keeps its natural width beside the count, and shortens only when the
        # pair will not fit.
        self._name_label = Label(text=str(card.get("name") or "Card"),
                                 size=theme.FONT_SMALL, colour=theme.TEXT,
                                 shorten=True, shorten_from="right",
                                 size_hint_x=None)
        self._count_label = Label(text="", size=theme.FONT_SMALL, colour=theme.GOLD,
                                  size_hint_x=None, width=dp(22), halign="left")
        top = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(20),
                        spacing=dp(5))
        top.add_widget(self._name_label)
        top.add_widget(self._count_label)
        left.add_widget(top)
        meta = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(18),
                         spacing=dp(5))
        costs = card.get("costs") or {}
        girl = int(card.get("girl_cost") or 0)
        if costs or girl:
            from app.match.view import ManaCost

            meta.add_widget(ManaCost(costs, girl))
        else:
            meta.add_widget(Label(text="0", size=theme.FONT_MICRO, colour=theme.MUTED))
        kind = str(card.get("type") or "").title()
        if kind:
            meta.add_widget(Label(text=kind, size=theme.FONT_MICRO,
                                  colour=theme.MUTED, shorten=True))
        left.add_widget(meta)
        self.add_widget(left)

        box = BoxLayout(size_hint_x=None, spacing=dp(4))
        box.bind(minimum_width=box.setter("width"))
        self._minus = Stepper("\u2212", lambda: on_step(card, -1))
        self._plus = Stepper("+", lambda: on_step(card, 1))
        box.add_widget(self._minus)
        box.add_widget(self._plus)
        self.add_widget(box)
        left.bind(width=self._fit_name)
        self.set_count(count, card)
        self.set_selected(selected)

    def _fit_name(self, *_):
        """Keep the count just after the name, cutting the name when it is long."""
        try:
            natural = self._name_label.get_extents(self._name_label.text)[2]
        except Exception:
            natural = self._left.width
        room = max(dp(32), self._left.width - self._count_label.width - dp(5))
        self._name_label.width = min(room, max(dp(24), natural))

    def tap_action(self):
        self.set_selected(True)
        if self._on_select:
            self._on_select(self._card)

    def press_look(self):
        self.set_colour(theme.PANEL_3)

    def rest_look(self):
        self._paint_row()

    def _paint_row(self) -> None:
        if self._selected:
            self.set_colour(theme.PANEL_2)
            self.set_border(theme.GOLD)
        else:
            self.set_colour(theme.BG_SOFT)
            self.set_border(theme.GOLD_DIM if self._count else theme.LINE)

    def set_selected(self, selected: bool) -> None:
        """Mark this row as the picked card: gold edge, lighter plate."""
        self._selected = bool(selected)
        self._paint_row()

    def set_count(self, count: int, card: dict) -> None:
        self._card = card
        self._count = int(count or 0)
        cap = _copy_cap(card, self._mode)
        self._count_label.text = f"x{self._count}"
        self._fit_name()
        self._plus.opacity = 0.42 if self._count >= cap else 1.0
        self._minus.opacity = 0.42 if self._count <= 0 else 1.0
        self._paint_row()


class DecklistDrawer(Widget):
    """A live decklist that slides out from the right over the builder.

    Rows are sorted by card type, then mana cost, and wear the card's own
    colour stripe. Each row can be picked for the card details, and its minus
    and plus buttons add or remove a copy. The list refreshes while the drawer
    is open and keeps its place.
    """

    def __init__(self, on_close, on_step=None, on_select=None, **kwargs):
        super().__init__(**kwargs)
        self._on_close = on_close
        self._on_step = on_step
        self._on_select = on_select
        self._sliding = False
        self._selected_key = None
        self._rows: dict[str, DecklistRow] = {}
        self._drawer_width = dp(288)
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0)
            self._scrim = Rectangle(pos=self.pos, size=self.size)

        self._panel = Panel(size_hint=(None, None), radius=0,
                            padding=[dp(10), dp(8)], spacing=dp(6),
                            colour=theme.PANEL, border=theme.LINE)
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(8))
        head.add_widget(Chip(text="DECKLIST", colour=theme.GOLD))
        self._count = Label(text=f"0 / {DECK_SIZE}", size=theme.FONT_MICRO,
                            colour=theme.MUTED, halign="right", shorten=True)
        head.add_widget(self._count)
        close = Chip(text="Close", colour=theme.MUTED, min_width=dp(58),
                     min_height=dp(30))
        close.bind(on_touch_down=self._tap_close)
        head.add_widget(close)
        self._panel.add_widget(head)

        self._hint = Label(text=DECKLIST_HINT, size=theme.FONT_MICRO,
                           colour=theme.MUTED, size_hint_y=None, height=dp(16),
                           shorten=True)
        self._panel.add_widget(self._hint)

        self._scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                                  bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._list = BoxLayout(orientation="vertical", size_hint_y=None,
                               spacing=dp(3))
        self._list.bind(minimum_height=self._list.setter("height"))
        self._scroll.add_widget(self._list)
        self._panel.add_widget(self._scroll)
        self.bind(pos=self._sync, size=self._sync)

    def _width(self) -> float:
        return min(self._drawer_width, self.width * 0.84)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        width = self._width()
        self._panel.size = (width, self.height)
        self._panel.y = self.y
        if not self._sliding:
            self._panel.x = self.right - width

    def open_in(self, parent) -> "DecklistDrawer":
        if self.parent is not parent:
            parent.add_widget(self)
        self.pos = parent.pos
        self.size = parent.size
        self._sync()
        self._scroll.scroll_y = 1
        self._panel.x = self.right
        self._dim.rgba = (0, 0, 0, 0)
        self._sliding = True
        anim = Animation(x=self.right - self._width(), d=0.18, t="out_cubic")
        anim.bind(on_complete=self._slide_done)
        anim.start(self._panel)
        Animation(a=0.55, d=0.18).start(self._dim)
        return self

    def close(self, immediate: bool = False) -> None:
        if self.parent is None:
            return
        if immediate:
            self._sliding = False
            self._reset_pick()
            self.parent.remove_widget(self)
            return
        self._sliding = True
        anim = Animation(x=self.right, d=0.16, t="in_cubic")
        anim.bind(on_complete=lambda *_a: self._finish_close())
        anim.start(self._panel)
        Animation(a=0.0, d=0.16).start(self._dim)

    def _slide_done(self, *_):
        self._sliding = False

    def _finish_close(self, *_):
        self._sliding = False
        self._reset_pick()
        if self.parent is not None:
            self.parent.remove_widget(self)

    def _reset_pick(self) -> None:
        self._selected_key = None
        self._set_hint("")

    def _tap_close(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            self._on_close()
            return True
        return False

    def set_cards(self, cards, deck_name: str = "",
                  mode: str = "sp") -> "DecklistDrawer":
        """Fill the list: grouped by type, then mana cost, then name."""
        scroll_y = self._scroll.scroll_y
        self._list.clear_widgets()
        self._rows = {}
        groups: dict[str, list[tuple[dict, int]]] = {}
        total = 0
        for card, qty in cards or []:
            qty = int(qty or 0)
            if qty <= 0:
                continue
            kind = str(card.get("type") or "").upper() or "OTHER"
            groups.setdefault(kind, []).append((card, qty))
            total += qty
        self._count.text = f"{total} / {DECK_SIZE}"
        present = {data._card_key(card) for rows in groups.values()
                   for card, _qty in rows}
        if self._selected_key not in present:
            self._selected_key = None
        if not groups:
            self._list.add_widget(Label(
                text="No cards in the deck yet.", size=theme.FONT_SMALL,
                colour=theme.DIM, size_hint_y=None, height=dp(40)))
            return self
        labels = {"HEROINE": "Heroines", "ACTION": "Actions", "EVENT": "Events",
                  "ITEM": "Items", "CHARM": "Charms"}
        order = ([kind for kind in data.CARD_TYPE_ORDER if kind in groups]
                 + sorted(kind for kind in groups
                          if kind not in data.CARD_TYPE_ORDER))
        for kind in order:
            rows = groups[kind]
            count = sum(qty for _card, qty in rows)
            self._list.add_widget(Section(
                text=f"{labels.get(kind, kind.title()).upper()}  \u00b7  {count}"))
            rows.sort(key=lambda item: (_card_cost(item[0])
                                        + int(item[0].get("girl_cost") or 0),
                                        str(item[0].get("name") or "").lower()))
            for card, qty in rows:
                key = data._card_key(card)
                row = DecklistRow(card, qty, mode, on_step=self._step_card,
                                  on_select=self._select,
                                  selected=key == self._selected_key)
                self._rows[key] = row
                self._list.add_widget(row)
        # A change made from this list keeps the drawer at the same place.
        self._scroll.scroll_y = scroll_y
        Clock.schedule_once(lambda _dt: setattr(self._scroll, "scroll_y", scroll_y), 0)
        return self

    def _set_hint(self, message: str = "") -> None:
        """The line under the title: a copy-limit note, or the how-to hint."""
        self._hint.text = str(message) if message else DECKLIST_HINT
        self._hint.color = theme.GOLD if message else theme.MUTED

    def _select(self, card: dict) -> None:
        """Pick one card: a gold edge on its row, then its details sheet."""
        key = data._card_key(card)
        self._selected_key = key
        for row_key, row in self._rows.items():
            row.set_selected(row_key == key)
        self._set_hint("")
        if self._on_select is not None:
            self._on_select(card)

    def _step_card(self, card: dict, delta: int) -> None:
        """Ask the builder to add or remove a copy, and show any limit note."""
        message = ""
        if self._on_step is not None:
            message = self._on_step(card, delta) or ""
        self._set_hint(message)

    def on_touch_down(self, touch):
        if self._sliding:
            return True
        if self._panel.collide_point(*touch.pos):
            super().on_touch_down(touch)
            return True
        if touch.button == "left":
            haptics.tap()
            self._on_close()
        return True


class DeckBuilderScreen(BaseScreen):
    heading = "Deck Builder"
    back_target = "decks"

    def build(self) -> None:
        self._mode = "sp"
        self._deck_id = None
        self._power = ""
        self._cards: dict[int, int] = {}
        self._full_pool: list[dict] = []
        self._all_by_key: dict[str, dict] = {}
        self._pool: list[dict] = []
        self._by_key: dict[str, dict] = {}
        self._all_rows: list[tuple[dict, StepperRow]] = []
        self._rows: dict[str, StepperRow] = {}
        self._power_sheet = None
        self._card_sheet = None
        self._stats_sheet = None
        self._decklist = None
        self._decklist_open = False

        self._search = ""
        self._type_filter = "ALL"
        self._colour_filter = "ALL"
        self._cost_filter = "ALL"
        self._owned_only = False
        self._type_chips: dict[str, Chip] = {}
        self._colour_chips: dict[str, Chip] = {}
        self._cost_chips: dict[str, Chip] = {}

        name_panel = Panel(size_hint_y=None, height=dp(48), padding=[dp(10), dp(6)])
        # An empty background image: the panel behind it is the field.
        self._name_input = TextInput(text="", multiline=False, write_tab=False,
                                     background_normal="", background_active="",
                                     background_color=(0, 0, 0, 0),
                                     foreground_color=theme.TEXT,
                                     cursor_color=theme.GOLD,
                                     font_size=dp(theme.FONT_BODY), padding=[dp(6), dp(8)],
                                     # Keep focus when Android sends a stray
                                     # touch as the keyboard opens.
                                     unfocus_on_touch=False)
        name_panel.add_widget(self._name_input)
        self.body.add_widget(name_panel)

        self._power_row = ListRow(title="Deck power", subtitle="Tap to choose",
                                  on_tap=lambda _row: self._open_powers())
        self.body.add_widget(self._power_row)

        stats_panel = Panel(size_hint_y=None, height=dp(146),
                            padding=[dp(10), dp(8)], spacing=dp(4))
        mana_head = BoxLayout(orientation="horizontal", size_hint_y=None,
                              height=dp(18), spacing=dp(6))
        mana_head.add_widget(Label(text="MANA", size=theme.FONT_MICRO,
                                   colour=theme.GOLD, size_hint_x=None,
                                   width=dp(46)))
        self._mana_summary = Label(text="", size=theme.FONT_MICRO,
                                   colour=theme.MUTED, shorten=True)
        mana_head.add_widget(self._mana_summary)
        stats_panel.add_widget(mana_head)
        self._mana_row = BoxLayout(orientation="horizontal", size_hint_y=None,
                                   height=dp(20), spacing=dp(8))
        stats_panel.add_widget(self._mana_row)
        curve_head = BoxLayout(orientation="horizontal", size_hint_y=None,
                               height=dp(18), spacing=dp(6))
        curve_head.add_widget(Label(text="CURVE", size=theme.FONT_MICRO,
                                    colour=theme.GOLD, size_hint_x=None,
                                    width=dp(46)))
        self._curve_note = Label(text="", size=theme.FONT_MICRO,
                                 colour=theme.MUTED, shorten=True)
        curve_head.add_widget(self._curve_note)
        stats_panel.add_widget(curve_head)
        self._curve = CurveChart()
        stats_panel.add_widget(self._curve)
        self.body.add_widget(stats_panel)

        search_panel = Panel(orientation="horizontal", size_hint_y=None, height=dp(46),
                             padding=[dp(8), dp(4)], spacing=dp(6))
        self._search_input = TextInput(text="", multiline=False, write_tab=False,
                                       hint_text="Search cards",
                                       background_normal="", background_active="",
                                       background_color=(0, 0, 0, 0),
                                       foreground_color=theme.TEXT,
                                       hint_text_color=theme.DIM,
                                       cursor_color=theme.GOLD,
                                       font_size=dp(theme.FONT_BODY),
                                       padding=[dp(6), dp(9)],
                                       # Keep focus when Android sends a stray
                                       # touch as the keyboard opens.
                                       unfocus_on_touch=False)
        self._search_input.bind(text=self._on_search)
        search_panel.add_widget(self._search_input)
        clear_search = Chip(text="Clear", colour=theme.MUTED, min_height=dp(28))
        clear_search.bind(on_touch_down=self._tap_clear_search)
        search_panel.add_widget(clear_search)
        self.body.add_widget(search_panel)

        self._type_box, self._type_chips = self._filter_row(
            "type", [(value, TYPE_LABELS[value]) for value in TYPES])
        self._colour_box, self._colour_chips = self._filter_row("colour", COLOURS)
        self._cost_box, self._cost_chips = self._filter_row(
            "cost", [(value, "Any cost" if value == "ALL" else value)
                     for value in COSTS])
        self._owned_chip = Chip(text="Owned only", colour=theme.GOLD,
                                min_height=dp(26))
        self._owned_chip.bind(on_touch_down=self._tap_owned)

        result_row = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(6))
        self._result_label = Label(text="", size=theme.FONT_MICRO,
                                   colour=theme.MUTED, shorten=True)
        result_row.add_widget(self._result_label)
        self._decklist_chip = Chip(text="DECKLIST", colour=theme.GOLD,
                                   min_height=dp(24))
        self._decklist_chip.color = theme.GOLD
        self._decklist_chip.bind(on_touch_down=self._tap_decklist)
        result_row.add_widget(self._decklist_chip)
        self._stats_chip = Chip(text="STATS", colour=theme.GOLD, min_height=dp(24))
        self._stats_chip.color = theme.GOLD
        self._stats_chip.bind(on_touch_down=self._tap_stats)
        result_row.add_widget(self._stats_chip)
        self._reset_chip = Chip(text="RESET", colour=theme.MUTED, min_height=dp(24))
        self._reset_chip.bind(on_touch_down=self._tap_reset)
        result_row.add_widget(self._reset_chip)
        self.body.add_widget(result_row)

        self._list_box = BoxLayout(orientation="vertical", size_hint_y=None,
                                   spacing=dp(4))
        self._list_box.bind(minimum_height=self._list_box.setter("height"))
        self.body.add_widget(self._list_box)

        footer = Panel(size_hint_y=None, height=dp(112), padding=[dp(10), dp(8)],
                       spacing=dp(6))
        self._note = Label(text="", size=theme.FONT_SMALL, colour=theme.MUTED,
                           size_hint_y=None, height=dp(20), shorten=True)
        footer.add_widget(self._note)
        self._save = PrimaryButton(text="SAVE DECK", on_tap=lambda _b: self._save_deck())
        footer.add_widget(self._save)
        self.footer.add_widget(footer)
        self.footer.height = dp(112)

    def _filter_row(self, key: str, options):
        scroll = ScrollView(do_scroll_x=True, do_scroll_y=False, bar_width=0,
                            size_hint_y=None, height=dp(30))
        box = BoxLayout(orientation="horizontal", size_hint=(None, 1), spacing=dp(6))
        box.bind(minimum_width=box.setter("width"))
        chips: dict[str, Chip] = {}
        for value, label in options:
            chip = Chip(text=label, colour=theme.GOLD, min_height=dp(26))
            chip.bind(on_touch_down=lambda c, t, k=key, v=value: self._tap_filter(c, t, k, v))
            chips[value] = chip
            box.add_widget(chip)
        scroll.add_widget(box)
        self.body.add_widget(scroll)
        return box, chips

    # ── loading ────────────────────────────────────────────────────────────
    def prepare(self, deck: dict | None = None, mode: str | None = None) -> None:
        """Open one builder mode, or edit a saved deck in its own mode."""
        self._close_powers()
        self._close_card()
        self._close_stats()
        self._close_decklist(immediate=True)
        powers = data.deck_powers()
        fallback = powers[0]["id"] if powers else ""
        self._full_pool = data.cards(owned_only=False)
        self._all_by_key = {data._card_key(card): card for card in self._full_pool}

        detail: dict = {}
        if deck:
            detail = data.deck_detail(deck["id"]) or {}
            if mode is None:
                mp = detail.get("multiplayer", deck.get("multiplayer", False))
                mode = "mp" if mp else "sp"
        self._mode = "mp" if str(mode or "sp").lower() in ("mp", "multiplayer") else "sp"
        self._title.text = MODE_TITLES[self._mode]

        if self._mode == "sp":
            self._pool = [card for card in self._full_pool
                          if int(card.get("owned") or 0) > 0]
        else:
            self._pool = list(self._full_pool)
        self._by_key = {data._card_key(card): card for card in self._pool}

        if deck:
            self._deck_id = detail.get("id") or deck.get("id")
            self._name_input.text = detail.get("name") or deck.get("name", "Deck")
            self._power = detail.get("power") or fallback
            self._cards = {str(key): int(qty) for key, qty in
                           (detail.get("cards") or {}).items() if int(qty) > 0}
        else:
            self._deck_id = None
            self._name_input.text = "New Deck"
            self._power = fallback
            self._cards = {}

        self._search = ""
        self._search_input.text = ""
        self._type_filter = "ALL"
        self._colour_filter = "ALL"
        self._cost_filter = "ALL"
        self._owned_only = False
        self._sync_owned_chip()
        self._paint_filters()
        self._refresh_power_row()
        self._build_rows()
        self._fill_list()
        self._refresh_footer()
        self._refresh_stats_view()

    def _sync_owned_chip(self) -> None:
        if self._mode == "mp":
            if self._owned_chip.parent is None:
                self._cost_box.add_widget(self._owned_chip)
        else:
            if self._owned_chip.parent is self._cost_box:
                self._cost_box.remove_widget(self._owned_chip)
            self._owned_only = False

    def _refresh_power_row(self) -> None:
        powers = {row["id"]: row for row in data.deck_powers()}
        chosen = powers.get(self._power) or {}
        name = chosen.get("name") or "Default"
        text = chosen.get("text") or "Tap to choose a power."
        self._power_row.set_title(f"Deck power: {name}")
        self._power_row.set_subtitle(text)
        self._power_row.set_icon(chosen.get("icon") or "")

    # ── filters and search ──────────────────────────────────────────────────
    def _paint_filters(self) -> None:
        for value, chip in self._type_chips.items():
            self._paint_chip(chip, value == self._type_filter)
        for value, chip in self._colour_chips.items():
            self._paint_chip(chip, value == self._colour_filter)
        for value, chip in self._cost_chips.items():
            self._paint_chip(chip, value == self._cost_filter)
        self._paint_chip(self._owned_chip, self._mode == "mp" and self._owned_only)
        active = self._filters_active()
        self._reset_chip.color = theme.GOLD if active else theme.DIM

    def _paint_chip(self, chip: Chip, chosen: bool) -> None:
        chip._bg_colour.rgba = theme.GOLD if chosen else theme.PANEL_3
        chip.color = theme.BG if chosen else theme.MUTED

    def _filters_active(self) -> bool:
        return bool(self._search
                    or self._type_filter != "ALL"
                    or self._colour_filter != "ALL"
                    or self._cost_filter != "ALL"
                    or (self._mode == "mp" and self._owned_only))

    def _unfocus(self) -> None:
        for field in (self._search_input, self._name_input):
            try:
                field.focus = False
            except Exception:
                pass

    def _on_search(self, _instance, value) -> None:
        self._search = str(value or "").strip().lower()
        if hasattr(self, "_list_box"):
            self._fill_list()

    def _tap_clear_search(self, chip, touch):
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        haptics.tap()
        self._search_input.text = ""
        return True

    def _tap_filter(self, chip, touch, key: str, value: str):
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        haptics.tap()
        self._unfocus()
        if key == "type":
            self._type_filter = value
        elif key == "colour":
            self._colour_filter = value
        elif key == "cost":
            self._cost_filter = value
        self._paint_filters()
        self._fill_list()
        return True

    def _tap_owned(self, chip, touch):
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        if self._mode != "mp":
            return True
        haptics.tap()
        self._unfocus()
        self._owned_only = not self._owned_only
        self._paint_filters()
        self._fill_list()
        return True

    def _tap_reset(self, chip, touch):
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        haptics.tap()
        self._unfocus()
        self._search = ""
        self._search_input.text = ""
        self._type_filter = "ALL"
        self._colour_filter = "ALL"
        self._cost_filter = "ALL"
        self._owned_only = False
        self._paint_filters()
        self._fill_list()
        return True

    def _tap_stats(self, chip, touch):
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        haptics.tap()
        self._unfocus()
        self._open_stats()
        return True

    def _open_stats(self) -> None:
        stats = data.deck_stats(self._cards, pool=self._full_pool)
        issues = data.deck_issues(self._cards, self._mode, pool=self._full_pool)
        if self._stats_sheet is None:
            self._stats_sheet = DeckStatsSheet(on_close=self._close_stats)
        self._stats_sheet.update(stats, self._mode, issues)
        self.show_sheet(self._stats_sheet)

    def _close_stats(self) -> None:
        self.hide_sheet(getattr(self, "_stats_sheet", None))

    # ── the live decklist ────────────────────────────────────────────────
    def _tap_decklist(self, chip, touch):
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        haptics.tap()
        self._unfocus()
        if self._decklist_open:
            self._close_decklist()
        else:
            self._open_decklist()
        return True

    def _decklist_cards(self) -> list[tuple[dict, int]]:
        """(card, copies) for every card in the deck as it is now."""
        rows = []
        for key, qty in self._cards.items():
            qty = int(qty or 0)
            if qty <= 0:
                continue
            card = self._all_by_key.get(key) or self._by_key.get(key)
            if card is None:
                _set_id, number = data._key_parts(key)
                card = {"name": f"Card {number}", "type": "", "costs": {},
                        "girl_cost": 0, "text": ""}
            rows.append((card, qty))
        return rows

    def _open_decklist(self) -> None:
        if self._decklist is None:
            self._decklist = DecklistDrawer(on_close=self._close_decklist,
                                            on_step=self._step,
                                            on_select=self._open_card)
        self._decklist.set_cards(self._decklist_cards(), self._name_input.text,
                                 self._mode)
        self._decklist.open_in(self)
        self._decklist_open = True

    def _close_decklist(self, immediate: bool = False) -> None:
        self._decklist_open = False
        drawer = getattr(self, "_decklist", None)
        if drawer is not None:
            drawer.close(immediate=immediate)

    def _refresh_decklist(self) -> None:
        if self._decklist_open and self._decklist is not None:
            self._decklist.set_cards(self._decklist_cards(),
                                     self._name_input.text, self._mode)

    def _refresh_stats_view(self) -> None:
        if not hasattr(self, "_curve"):
            return
        stats = data.deck_stats(self._cards, pool=self._full_pool)
        self._mana_row.clear_widgets()
        pips = [(name, int(stats["mana"].get(name) or 0))
                for name in theme.MANA_ORDER if int(stats["mana"].get(name) or 0)]
        if pips:
            from app.match.view import Pip

            for name, amount in pips:
                self._mana_row.add_widget(Pip(name, amount))
        else:
            self._mana_row.add_widget(Label(
                text="No coloured mana yet.", size=theme.FONT_MICRO,
                colour=theme.DIM, size_hint_y=None, height=dp(18)))
        total = int(stats.get("total") or 0)
        paid = int(stats.get("paid") or 0)
        self._mana_summary.text = (f"{int(stats.get('mana_total') or 0)} pips"
                                   f"  \u00b7  {paid} costed")
        if paid:
            average = float(stats.get("average_cost") or 0)
            self._curve_note.text = f"{total} cards  \u00b7  avg cost {average:.2f}"
        else:
            self._curve_note.text = f"{total} cards"
        self._curve.set_counts(stats.get("curve") or {})

    def _matches(self, card: dict) -> bool:
        if self._type_filter != "ALL":
            if str(card.get("type") or "").upper() != self._type_filter:
                return False
        if self._cost_filter != "ALL":
            cost = _card_cost(card)
            if self._cost_filter == "6+":
                if cost < 6:
                    return False
            elif cost != int(self._cost_filter):
                return False
        if self._colour_filter != "ALL":
            colours = _card_colours(card)
            if self._colour_filter == "NONE":
                if colours:
                    return False
            elif self._colour_filter not in colours:
                return False
        if self._mode == "mp" and self._owned_only:
            if int(card.get("owned") or 0) <= 0:
                return False
        if self._search:
            haystack = " ".join(str(card.get(key) or "")
                                for key in ("name", "text", "type", "rarity")).lower()
            for term in self._search.split():
                if term not in haystack:
                    return False
        return True

    # ── the card list ──────────────────────────────────────────────────────
    def _build_rows(self) -> None:
        self._list_box.clear_widgets()
        self._all_rows = []
        self._rows = {}
        seen = set()
        for card in self._pool:
            key = data._card_key(card)
            row = StepperRow(card, self._cards.get(key, 0), self._step,
                             mode=self._mode, on_tap=self._open_card)
            self._all_rows.append((card, row))
            self._rows[key] = row
            seen.add(key)
        # Cards already in the deck but not in the pool still need a row, so
        # the player can remove them from an old or invalid deck.
        for key in sorted(set(self._cards) - seen, key=str):
            base = dict(self._all_by_key.get(key) or {})
            if not base:
                set_id, number = data._key_parts(key)
                base = {"number": number, "set": set_id,
                        "name": f"Card {number}", "type": "",
                        "rarity": "", "text": "", "costs": {}, "girl_cost": 0}
            base["owned"] = 0
            row = StepperRow(base, self._cards.get(key, 0), self._step,
                             mode=self._mode, on_tap=self._open_card)
            self._all_rows.append((base, row))
            self._rows[key] = row

    def _fill_list(self) -> None:
        self._list_box.clear_widgets()
        shown = 0
        for card, row in self._all_rows:
            if self._matches(card):
                row.set_count(self._cards.get(data._card_key(card), 0), card)
                self._list_box.add_widget(row)
                shown += 1
        if shown == 0:
            text = ("No cards match your search and filters."
                    if self._filters_active() else "No cards in this builder.")
            self._list_box.add_widget(Label(text=text, size=theme.FONT_SMALL,
                                            colour=theme.DIM, halign="center",
                                            size_hint_y=None, height=dp(40)))
        total = len(self._pool)
        if self._filters_active():
            self._result_label.text = f"Showing {shown} of {total} cards"
        elif self._mode == "sp":
            self._result_label.text = f"{total} owned cards"
        else:
            self._result_label.text = f"{total} cards  ·  all free in MP"
        self._paint_filters()
        self._scroll_top()

    def _scroll_top(self) -> None:
        """A new search or filter starts at the top of its results."""
        scroll = getattr(self._list_box, "parent", None)
        if scroll is None:
            return
        scroll.scroll_y = 1
        Clock.schedule_once(lambda _dt: setattr(scroll, "scroll_y", 1), 0)

    def _step(self, card: dict, delta: int) -> str:
        """Add or remove copies. Returns a limit note, or "" when it worked."""
        key = data._card_key(card)
        number = card["number"]
        current = self._cards.get(key, 0)
        cap = _copy_cap(card, self._mode)
        name = card.get("name") or f"Card {number}"
        if delta > 0 and current >= cap:
            kind = str(card.get("type") or "").upper()
            if self._mode == "sp" and int(card.get("owned") or 0) <= 0:
                note = f"{name} is not owned in SP."
            elif kind == "HEROINE" and cap == 1:
                note = f"{name}: a Heroine can only have 1 copy."
            elif self._mode == "sp" and cap < MAX_COPIES:
                note = f"{name}: only {cap} owned in SP."
            else:
                note = f"{name}: {cap} copies is the limit."
            self._note.text = note
            return note
        new = max(0, min(cap, current + delta))
        if new:
            self._cards[key] = new
        else:
            self._cards.pop(key, None)
        row = self._rows.get(key)
        if row is not None:
            row.set_count(new, card)
        self._refresh_footer()
        self._refresh_stats_view()
        self._refresh_decklist()
        return ""

    # ── the card details ───────────────────────────────────────────────────
    def _open_card(self, card: dict) -> None:
        self._unfocus()
        if self._card_sheet is None:
            from app.match.view import CardSheet

            self._card_sheet = CardSheet(on_close=self._close_card,
                                         on_action=lambda _card: None)
        owned = int(card.get("owned") or 0)
        if owned > 0:
            note = f"Owned x{owned} (free in MP)" if self._mode == "mp" else f"Owned x{owned}"
        elif self._mode == "mp":
            note = "Not owned (free in MP)"
        else:
            note = "Not owned in SP"
        self._card_sheet.open_card({
            "name": card.get("name", "Card"),
            "type": card.get("type") or "CARD",
            "text": card.get("text") or "",
            "cost": card.get("costs") or {},
            "girl_cost": int(card.get("girl_cost") or 0),
            "number": card.get("number") or 0,
            "note": note,
        }, can_play=False, can_activate=False, show_action=False)
        self.show_sheet(self._card_sheet)

    def _close_card(self) -> None:
        self.hide_sheet(getattr(self, "_card_sheet", None))

    # ── the power ──────────────────────────────────────────────────────────
    def _open_powers(self) -> None:
        self._unfocus()
        if self._power_sheet is None:
            self._power_sheet = PowerSheet(on_pick=self._pick_power,
                                           on_close=self._close_powers)
        self._power_sheet.pos = self.pos
        self._power_sheet.size = self.size
        self._power_sheet.show(data.deck_powers(), self._power)
        if self._power_sheet.parent is not self:
            self.add_widget(self._power_sheet)
        slide_in(self._power_sheet)

    def _pick_power(self, power_id: str) -> None:
        self._power = power_id
        self._close_powers()
        self._refresh_power_row()
        self._refresh_footer()

    def _close_powers(self) -> None:
        sheet = getattr(self, "_power_sheet", None)
        if sheet is not None and sheet.parent is self:
            self.remove_widget(sheet)

    # ── the footer ─────────────────────────────────────────────────────────
    def _refresh_footer(self) -> None:
        total = sum(self._cards.values())
        powers = {row["id"]: row for row in data.deck_powers()}
        name = (powers.get(self._power) or {}).get("name") or "no power"
        issues = data.deck_issues(self._cards, self._mode, pool=self._full_pool)
        if total == DECK_SIZE:
            if issues:
                self._note.text = issues[0]
            else:
                self._note.text = f"{DECK_SIZE} cards  ·  {name}  ·  ready to save"
        else:
            left = DECK_SIZE - total
            self._note.text = (f"{total} of {DECK_SIZE} cards  ·  {name}  ·  "
                               + (f"{left} to add" if left > 0 else f"{-left} too many"))
        self._save.set_accent(total == DECK_SIZE and not issues)

    def on_back_pressed(self) -> bool:
        sheet = self._shown_sheet
        if sheet is not None and sheet.parent is self:
            if sheet is self._card_sheet:
                self._close_card()
            elif sheet is self._stats_sheet:
                self._close_stats()
            else:
                self.hide_sheet(sheet)
            return True
        if self._decklist_open:
            self._close_decklist()
            return True
        power = getattr(self, "_power_sheet", None)
        if power is not None and power.parent is self:
            self._close_powers()
            return True
        return super().on_back_pressed()

    def _save_deck(self) -> None:
        if sum(self._cards.values()) != DECK_SIZE:
            self._refresh_footer()
            return
        issues = data.deck_issues(self._cards, self._mode, pool=self._full_pool)
        if issues:
            self._note.text = issues[0]
            return
        result = data.save_deck(self._deck_id, self._name_input.text,
                                self._power, self._cards,
                                multiplayer=(self._mode == "mp"))
        if result.get("error"):
            self._note.text = str(result["error"])
            return
        print(f"[deck] saved deck {result.get('id')} ({self._mode})")
        self._close_decklist(immediate=True)
        self.nav("decks")
