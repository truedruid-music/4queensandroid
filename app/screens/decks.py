"""Decks: the saved decks, one row each.

A row shows the deck's name, its deck power and how many cards it holds. Tapping
a row opens Play with that deck already chosen.
"""

from __future__ import annotations

from kivy.metrics import dp

from app import data, theme
from app.kit import Label, ListRow, Panel, PrimaryButton
from app.screens.base import BaseScreen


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

        # 96 = the line plus the button plus padding; a shorter panel lets its
        # children spill over the deck row above it.
        footer = Panel(size_hint_y=None, height=dp(96))
        footer.add_widget(Label(text="A deck from this list plays against any rival.",
                                size=theme.FONT_SMALL, colour=theme.MUTED,
                                size_hint_y=None, height=dp(20)))
        footer.add_widget(PrimaryButton(text="PLAY A MATCH",
                                        on_tap=lambda _button: self.nav("play")))
        self.body.add_widget(footer)

    def _row(self, deck: dict) -> ListRow:
        chips = [f"{deck['cards']} cards"]
        if deck["readonly"]:
            chips.append("Built-in")
        if deck["multiplayer"]:
            chips.append("Multiplayer")
        power = str(deck.get("power") or "").replace("_", " ").title()
        return ListRow(
            title=deck["name"],
            subtitle=power or "No deck power",
            chips=chips,
            on_tap=lambda _row, deck=deck: self._open(deck),
        )

    def _open(self, deck: dict) -> None:
        self.nav("play", deck=deck)
