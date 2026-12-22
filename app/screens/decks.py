"""Decks: the saved decks, one row each.

A row shows the deck's name, its deck power and how many cards it holds. Tapping
a row pulls the deck up: its card list and a PLAY THIS DECK button that opens
Play with the deck already chosen.
"""

from __future__ import annotations

from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from app import data, haptics, theme
from app.kit import Chip, Label, ListRow, Panel, PrimaryButton, Title
from app.screens.base import BaseScreen

TYPE_ORDER = ("HEROINE", "ACTION", "EVENT", "ITEM", "CHARM")
TYPE_LABELS = {
    "HEROINE": "HEROINES",
    "ACTION": "ACTIONS",
    "EVENT": "EVENTS",
    "ITEM": "ITEMS",
    "CHARM": "CHARMS",
    "CARD": "OTHER",
}


class DecksScreen(BaseScreen):
    heading = "Decks"

    def build(self) -> None:
        rows = data.decks()
        mine = [row for row in rows if not row["readonly"]]
        built_in = [row for row in rows if row["readonly"]]

        self.section(f"YOUR DECKS  {len(mine)}")
        if not mine:
            panel = Panel(size_hint_y=None, height=dp(56))
            panel.add_widget(Label(text="No decks of your own yet.",
                                   size=theme.FONT_SMALL, colour=theme.MUTED))
            self.body.add_widget(panel)
        for deck in mine:
            self.body.add_widget(self._row(deck))

        self.section(f"BUILT-IN  {len(built_in)}")
        for deck in built_in:
            self.body.add_widget(self._row(deck))

        # 188 = the line plus two buttons plus spacing and padding; a shorter
        # panel lets its children spill over the deck row above it.
        footer = Panel(size_hint_y=None, height=dp(188))
        footer.add_widget(Label(text="SP uses owned cards. MP uses every card.",
                                size=theme.FONT_SMALL, colour=theme.MUTED,
                                size_hint_y=None, height=dp(20)))
        new_row = BoxLayout(size_hint_y=None, height=dp(56), spacing=dp(8))
        new_row.add_widget(PrimaryButton(
            text="NEW SP DECK",
            on_tap=lambda _button: self.nav("deckbuilder", mode="sp")))
        new_row.add_widget(PrimaryButton(
            text="NEW MP DECK", accent=False,
            on_tap=lambda _button: self.nav("deckbuilder", mode="mp")))
        footer.add_widget(new_row)
        footer.add_widget(PrimaryButton(text="PLAY A MATCH", accent=False,
                                        on_tap=lambda _button: self.nav("play_modes")))
        self.body.add_widget(footer)

    def _row(self, deck: dict) -> ListRow:
        chips = [f"{deck['cards']} cards"]
        if deck["readonly"]:
            chips.append("Built-in")
        chips.append("MP" if deck["multiplayer"] else "SP")
        power = str(deck.get("power") or "").replace("_", " ").title()
        return ListRow(
            title=deck["name"],
            subtitle=power or "No deck power",
            chips=chips,
            on_tap=lambda _row, deck=deck: self._open(deck),
        )

    def _open(self, deck: dict) -> None:
        sheet = self._ensure_sheet()
        sheet.open_deck(deck)
        self.show_sheet(sheet)

    def _close(self) -> None:
        self.hide_sheet(getattr(self, "_sheet", None))

    def _ensure_sheet(self) -> "DeckSheet":
        if getattr(self, "_sheet", None) is None:
            self._sheet = DeckSheet(on_close=self._close, on_play=self._play,
                                    on_edit=self._edit)
        return self._sheet

    def _play(self, deck: dict) -> None:
        self._close()
        mode = "skirmish" if deck.get("multiplayer") else "sp"
        self.nav("play", deck=deck, mode=mode)

    def _edit(self, deck: dict) -> None:
        self._close()
        self.nav("deckbuilder", deck=deck)

    def on_enter(self, *args):
        # A deck may have been saved while this screen was out of sight.
        super().on_enter(*args)
        self.reload()

    def demo_open(self) -> None:
        """Open the first deck. The screenshot runner uses this."""
        rows = data.decks()
        if rows:
            self._open(rows[0])


class DeckSheet(Widget):
    """The pulled-up deck: its card list and one way on."""

    def __init__(self, on_close, on_play, on_edit=None, **kwargs):
        super().__init__(**kwargs)
        self._on_close = on_close
        self._on_play = on_play
        self._on_edit = on_edit
        self._deck = None
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.74)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(14), dp(12)], spacing=dp(8))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(8))
        self._kind = Chip(text="DECK", colour=theme.GOLD)
        head.add_widget(self._kind)
        head.add_widget(Label(text="", size=theme.FONT_MICRO))
        close = Chip(text="Close", colour=theme.MUTED)
        close.bind(on_touch_down=self._tap_close)
        head.add_widget(close)
        self._panel.add_widget(head)

        self._name = Title(text="", size=theme.FONT_HEADING, size_hint_y=None,
                           height=dp(32), shorten=True)
        self._panel.add_widget(self._name)
        self._line = Label(text="", size=theme.FONT_SMALL, colour=theme.MUTED,
                           size_hint_y=None, height=dp(18), shorten=True)
        self._panel.add_widget(self._line)

        self._scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                                  bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._list = BoxLayout(orientation="vertical", size_hint_y=None,
                               spacing=dp(2))
        self._list.bind(minimum_height=self._list.setter("height"))
        self._scroll.add_widget(self._list)
        self._panel.add_widget(self._scroll)

        self._edit = PrimaryButton(text="EDIT CARDS", accent=False,
                                   on_tap=lambda _b: self._act_edit())
        self._panel.add_widget(self._edit)
        self._play = PrimaryButton(text="PLAY THIS DECK",
                                   on_tap=lambda _b: self._act())
        self._panel.add_widget(self._play)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        height = min(self.height * 0.8, dp(620))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def open_deck(self, deck: dict) -> "DeckSheet":
        self._deck = deck
        cards = data.deck_cards(deck["id"])
        self._name.text = deck["name"]
        power = str(deck.get("power") or "").replace("_", " ").title()
        origin = "Built-in deck" if deck["readonly"] else "Your deck"
        bits = [origin, f"{deck['cards']} cards"]
        if power:
            bits.append(power)
        self._line.text = "  ·  ".join(bits)
        self._list.clear_widgets()
        if not cards:
            self._list.add_widget(Label(text="This deck has no cards.",
                                        size=theme.FONT_SMALL, colour=theme.DIM,
                                        size_hint_y=None, height=dp(28)))
        grouped: dict[str, list[dict]] = {}
        for card in cards:
            kind = str(card.get("type") or "CARD").upper()
            grouped.setdefault(kind, []).append(card)
        order = ([kind for kind in TYPE_ORDER if kind in grouped]
                 + sorted(kind for kind in grouped if kind not in TYPE_ORDER))
        for kind in order:
            group = sorted(grouped[kind],
                           key=lambda card: (card["name"].lower(), card["number"]))
            total = sum(card["quantity"] for card in group)
            self._list.add_widget(Label(
                text=f"{TYPE_LABELS.get(kind, kind.title())}  {total}",
                size=theme.FONT_MICRO,
                colour=theme.TYPE_COLOUR.get(kind, theme.MUTED),
                size_hint_y=None, height=dp(22),
            ))
            for card in group:
                self._list.add_widget(self._card_row(card))
        self._scroll.scroll_y = 1
        # A built-in deck is the rules' own file; only player decks are edited.
        editable = (not deck.get("readonly")) and self._on_edit is not None
        self._edit.opacity = 1 if editable else 0
        self._edit.disabled = not editable
        self._edit.height = dp(theme.TAP_PREFERRED + 8) if editable else 0
        return self

    def _card_row(self, card: dict) -> Panel:
        """One card line with the same colour stripe as the Cards screen."""
        colours = theme.card_colours(card.get("costs"), card.get("type"),
                                     card.get("text"))
        row = Panel(size_hint_y=None, height=dp(30), padding=[dp(8), dp(2)],
                    spacing=0, colour=theme.BG_SOFT, border=theme.LINE,
                    tint=colours)
        line = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(24),
                         spacing=dp(8))
        line.add_widget(Label(text=str(card["quantity"]), size=theme.FONT_SMALL,
                              colour=theme.GOLD, size_hint_x=None, width=dp(20),
                              halign="right"))
        line.add_widget(Label(text=card["name"], size=theme.FONT_SMALL,
                              colour=theme.TEXT, shorten=True))
        row.add_widget(line)
        return row

    def _act(self):
        if self._deck:
            self._on_play(self._deck)

    def _act_edit(self):
        if self._deck and self._on_edit:
            self._on_edit(self._deck)

    def _tap_close(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            self._on_close()
        return True

    def on_touch_down(self, touch):
        # Swallow the touch so the deck list below cannot take it.
        super().on_touch_down(touch)
        return True
