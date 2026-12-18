"""Deck Builder: name the deck, pick a power, add cards, save.

One row per owned card with a minus and a plus. A type filter keeps the list
short. The footer counts the deck and holds Save; the rules want exactly 40
cards and at most 4 copies of one card.
"""

from __future__ import annotations

from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from app import data, theme
from app.kit import (Chip, Label, ListRow, Panel, PrimaryButton, Tappable, Title)
from app.screens.base import BaseScreen

DECK_SIZE = 40
MAX_COPIES = 4
TYPES = ("ALL", "HEROINE", "ACTION", "EVENT", "ITEM", "CHARM")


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


class StepperRow(Panel):
    """One card in the builder: its name and cost, then minus, count, plus."""

    def __init__(self, card: dict, count: int, on_step, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(56))
        kwargs.setdefault("padding", [dp(10), dp(6)])
        kwargs.setdefault("spacing", dp(8))
        kwargs.setdefault("colour", theme.BG_SOFT)
        # The same stripe the collection screen gives the card.
        kwargs.setdefault("tint", theme.card_colours(card.get("costs"), card.get("type"),
                                                   card.get("text")))
        super().__init__(**kwargs)

        left = BoxLayout(orientation="vertical", spacing=dp(1))
        left.add_widget(Label(text=card["name"], size=theme.FONT_BODY, shorten=True))
        # The cost wears the game's own mana symbols, as it does in a match.
        meta = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(18),
                         spacing=dp(6))
        meta.add_widget(Label(text=_subtitle(card), size=theme.FONT_MICRO,
                              colour=theme.MUTED, shorten=True))
        costs = card.get("costs") or {}
        if costs:
            from app.match.view import ManaCost

            meta.add_widget(ManaCost(costs))
        left.add_widget(meta)
        self.add_widget(left)

        self._count = Label(text="", size=theme.FONT_BODY, colour=theme.GOLD,
                            size_hint_x=None, width=dp(26), halign="center")
        box = BoxLayout(size_hint_x=None, spacing=dp(4))
        box.bind(minimum_width=box.setter("width"))
        box.add_widget(Stepper("\u2212", lambda: on_step(card, -1)))
        box.add_widget(self._count)
        box.add_widget(Stepper("+", lambda: on_step(card, 1)))
        self.add_widget(box)
        self.set_count(count, card)

    def set_count(self, count: int, card: dict) -> None:
        capped = min(MAX_COPIES, int(card.get("owned") or 0))
        self._count.text = str(count) if count else "\u00b7"
        self._count.color = theme.GOLD if count else theme.DIM
        self.set_border(theme.GOLD_DIM if count else theme.LINE)


def _subtitle(card: dict) -> str:
    """The type and the owned count. The cost is a row of symbols, not letters."""
    kind = str(card.get("type") or "CARD").title()
    text = f"{kind}  ·  own {card.get('owned', 0)}"
    if not (card.get("costs") or {}):
        text += "  ·  no cost"
    return text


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
            on_close()
        return True

    def show(self, powers: list[dict], current: str) -> "PowerSheet":
        self._list.clear_widgets()
        for power in powers:
            row = ListRow(
                title=power["name"],
                subtitle=power["text"],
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


class DeckBuilderScreen(BaseScreen):
    heading = "Deck Builder"

    def build(self) -> None:
        self._deck_id = None
        self._power = ""
        self._cards: dict[int, int] = {}
        self._filter = "ALL"
        self._pool: list[dict] = []
        self._by_number: dict[int, dict] = {}
        self._rows: dict[int, StepperRow] = {}
        self._power_sheet = None
        self._chips: dict[str, Chip] = {}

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

        self._filter_row = BoxLayout(size_hint_y=None, height=dp(30), spacing=dp(6))
        self.body.add_widget(self._filter_row)
        for name in TYPES:
            chip = Chip(text=name.title(), colour=theme.GOLD)
            chip.bind(on_touch_down=lambda c, t, name=name: self._tap_filter(c, t, name))
            self._chips[name] = chip
            self._filter_row.add_widget(chip)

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

    # ── loading ────────────────────────────────────────────────────────────
    def prepare(self, deck: dict | None = None) -> None:
        """Open the builder on one deck, or on an empty new deck."""
        powers = data.deck_powers()
        fallback = powers[0]["id"] if powers else ""
        self._pool = data.cards()
        self._by_number = {card["number"]: card for card in self._pool}

        if deck:
            detail = data.deck_detail(deck["id"]) or {}
            self._deck_id = detail.get("id")
            self._name_input.text = detail.get("name") or deck.get("name", "Deck")
            self._power = detail.get("power") or fallback
            self._cards = {number: qty for number, qty in
                           (detail.get("cards") or {}).items() if qty > 0}
        else:
            self._deck_id = None
            self._name_input.text = "New Deck"
            self._power = fallback
            self._cards = {}
        self._filter = "ALL"
        self._refresh_power_row()
        self._paint_filters()
        self._fill_list()
        self._refresh_footer()

    def _refresh_power_row(self) -> None:
        powers = {row["id"]: row for row in data.deck_powers()}
        chosen = powers.get(self._power) or {}
        name = chosen.get("name") or "Default"
        text = chosen.get("text") or "Tap to choose a power."
        self._power_row.set_title(f"Deck power: {name}")
        self._power_row.set_subtitle(text)

    # ── the card list ──────────────────────────────────────────────────────
    def _paint_filters(self) -> None:
        for name, chip in self._chips.items():
            chosen = name == self._filter
            chip._bg_colour.rgba = theme.GOLD if chosen else theme.PANEL_3
            chip.color = theme.BG if chosen else theme.MUTED

    def _tap_filter(self, chip, touch, name: str):
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        if name != self._filter:
            self._filter = name
            self._paint_filters()
            self._fill_list()
        return True

    def _fill_list(self) -> None:
        self._list_box.clear_widgets()
        self._rows = {}
        pool = [card for card in self._pool
                if self._filter == "ALL" or str(card["type"]).upper() == self._filter]
        # Cards already in the deck but not in the pool still need a row.
        known = {card["number"] for card in pool}
        extra = [{"number": number, "name": f"Card {number}", "type": "", "costs": {},
                  "owned": 0} for number in self._cards if number not in known]
        for card in pool + extra:
            row = StepperRow(card, self._cards.get(card["number"], 0), self._step)
            self._rows[card["number"]] = row
            self._list_box.add_widget(row)
        if not pool and not extra:
            self._list_box.add_widget(Label(text="No cards of this type.",
                                            size=theme.FONT_SMALL, colour=theme.DIM,
                                            size_hint_y=None, height=dp(28)))

    def _step(self, card: dict, delta: int) -> None:
        number = card["number"]
        current = self._cards.get(number, 0)
        capped = min(MAX_COPIES, int(card.get("owned") or 0))
        if delta > 0 and current >= capped:
            self._note.text = f"{card['name']}: {capped} copies is the limit."
            return
        new = max(0, current + delta)
        if new:
            self._cards[number] = new
        else:
            self._cards.pop(number, None)
        row = self._rows.get(number)
        if row is not None:
            row.set_count(new, card)
        self._refresh_footer()

    # ── the power ──────────────────────────────────────────────────────────
    def _open_powers(self) -> None:
        if self._power_sheet is None:
            self._power_sheet = PowerSheet(on_pick=self._pick_power,
                                           on_close=self._close_powers)
        self._power_sheet.pos = self.pos
        self._power_sheet.size = self.size
        self._power_sheet.show(data.deck_powers(), self._power)
        if self._power_sheet.parent is not self:
            self.add_widget(self._power_sheet)

    def _pick_power(self, power_id: str) -> None:
        self._power = power_id
        self._close_powers()
        self._refresh_power_row()
        self._refresh_footer()

    def _close_powers(self) -> None:
        sheet = self._power_sheet
        if sheet is not None and sheet.parent is self:
            self.remove_widget(sheet)

    # ── the footer ─────────────────────────────────────────────────────────
    def _refresh_footer(self) -> None:
        total = sum(self._cards.values())
        powers = {row["id"]: row for row in data.deck_powers()}
        name = (powers.get(self._power) or {}).get("name") or "no power"
        if total == DECK_SIZE:
            self._note.text = f"{DECK_SIZE} cards  ·  {name}  ·  ready to save"
        else:
            left = DECK_SIZE - total
            self._note.text = (f"{total} of {DECK_SIZE} cards  ·  {name}  ·  "
                               + (f"{left} to add" if left > 0 else f"{-left} too many"))
        self._save.set_accent(total == DECK_SIZE)

    def _save_deck(self) -> None:
        if sum(self._cards.values()) != DECK_SIZE:
            self._refresh_footer()
            return
        result = data.save_deck(self._deck_id, self._name_input.text,
                                self._power, self._cards)
        if result.get("error"):
            self._note.text = str(result["error"])
            return
        print(f"[deck] saved deck {result.get('id')}")
        self.nav("decks")
