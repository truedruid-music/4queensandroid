"""Card Glossary: every card in the currently legal sets, with search.

The list is read-only. Search checks both a card's name and its rule text.
A tap opens the same pulled-up card sheet the collection uses.
"""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.textinput import TextInput

from app import data, theme
from app.kit import Label, ListRow, Panel
from app.screens.base import BaseScreen


class CardGlossaryScreen(BaseScreen):
    heading = "Card Glossary"

    def build(self) -> None:
        self._sheet = None
        self._cards = data.glossary_cards()
        sets = data.legal_sets()
        set_label = "  \u00b7  ".join(sets) if sets else "LEGAL SETS"
        self.section(f"{set_label}  \u00b7  {len(self._cards)} CARDS")

        search_panel = Panel(size_hint_y=None, height=dp(54),
                             padding=[dp(10), dp(8)])
        self._search = TextInput(
            text="",
            hint_text="Search names and card text",
            multiline=False,
            write_tab=False,
            background_normal="",
            background_active="",
            background_color=(0, 0, 0, 0),
            foreground_color=theme.TEXT,
            cursor_color=theme.GOLD,
            font_size=dp(theme.FONT_BODY),
            padding=[dp(6), dp(8)],
            # On Android a tap can send a second touch after the keyboard
            # resizes the window; do not let it drop focus and close the IME.
            unfocus_on_touch=False,
        )
        self._search.bind(text=self._on_search)
        search_panel.add_widget(self._search)
        self.body.add_widget(search_panel)

        self._count = Label(text="", size=theme.FONT_SMALL, colour=theme.MUTED,
                            size_hint_y=None, height=dp(20), shorten=True)
        self.body.add_widget(self._count)

        self._results = BoxLayout(orientation="vertical", size_hint_y=None,
                                  spacing=dp(4))
        self._results.bind(minimum_height=self._results.setter("height"))
        self.body.add_widget(self._results)

        self._rows = {}
        for card in self._cards:
            chips = [card["type"].title()]
            if card["rarity"]:
                chips.append(card["rarity"])
            row = ListRow(
                title=card["name"],
                subtitle=card["text"] or "No text on this card.",
                chips=chips,
                tint=theme.card_colours(card["costs"], card["type"], card["text"]),
                on_tap=lambda _row, card=card: self._open_card(card),
            )
            self._rows[(card["set"], card["number"])] = row
        self._paint_results("")

    # ── search ─────────────────────────────────────────────────────────────
    def _on_search(self, *_):
        self._paint_results(self._search.text if self._search else "")

    def _paint_results(self, query: str) -> None:
        shown = data.filter_cards(self._cards, query)
        self._results.clear_widgets()
        for card in shown:
            self._results.add_widget(self._rows[(card["set"], card["number"])])
        total = len(self._cards)
        text = " ".join(str(query or "").split())
        if not text:
            self._count.text = f"Showing all {total} cards."
        elif len(shown) == total:
            self._count.text = f'All {total} cards match "{text}".'
        else:
            self._count.text = f'{len(shown)} of {total} cards match "{text}".'
        if not shown:
            self._results.add_widget(Label(
                text=f'No cards match "{text}".',
                size=theme.FONT_SMALL, colour=theme.DIM, halign="center",
                size_hint_y=None, height=dp(36),
            ))

    # ── the pulled-up card ─────────────────────────────────────────────────
    def _ensure_sheet(self):
        if self._sheet is None:
            from app.match.view import CardSheet

            self._sheet = CardSheet(on_close=self._close_card,
                                    on_action=lambda _card: self._close_card())
        return self._sheet

    def _open_card(self, card: dict) -> None:
        if self._search is not None:
            self._search.focus = False
        sheet = self._ensure_sheet()
        sheet.open_card({
            "name": card["name"],
            "type": card["type"],
            "text": card["text"],
            "cost": card["costs"],
            "girl_cost": card.get("girl_cost", 0),
            "number": card["number"],
        }, can_play=False, can_activate=False, show_action=False)
        self.show_sheet(sheet)

    def _close_card(self) -> None:
        self.hide_sheet(getattr(self, "_sheet", None))
