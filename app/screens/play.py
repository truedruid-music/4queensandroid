"""Play: pick a deck, pick an opponent, start.

Tapping a deck or an opponent selects it. Start is wired for the match view in
Phase 4; until then it says so instead of pretending to work.
"""

from __future__ import annotations

from kivy.metrics import dp

from app import data, theme
from app.kit import Label, ListRow, Panel, PrimaryButton
from app.screens.base import BaseScreen


class PlayScreen(BaseScreen):
    heading = "Play"

    def build(self) -> None:
        self._deck = None
        self._opponent = None
        self._note = Label(text="Pick a deck and an opponent.", size=theme.FONT_SMALL,
                           colour=theme.MUTED, halign="center")

        self.section("YOUR DECKS")
        for deck in data.decks():
            origin = "Built-in" if deck["readonly"] else "Your deck"
            subtitle = f"{origin} \u00b7 {deck['power']}" if deck["power"] else origin
            row = ListRow(
                title=deck["name"],
                subtitle=subtitle,
                chips=None,
                on_tap=lambda _row, deck=deck: self._pick_deck(deck),
            )
            self.body.add_widget(row)

        self.section("OPPONENTS")
        for opponent in data.opponents():
            chips = [opponent["difficulty"]] if opponent["difficulty"] else []
            if opponent["defeated"]:
                chips.append("Beaten")
            row = ListRow(
                title=opponent["name"],
                subtitle=f"Deck {opponent['deck']}" if opponent.get("deck") else "Rival",
                chips=chips,
                on_tap=lambda _row, opponent=opponent: self._pick_opponent(opponent),
            )
            self.body.add_widget(row)

        footer = Panel(size_hint_y=None, height=dp(104))
        footer.add_widget(self._note)
        footer.add_widget(PrimaryButton(text="START MATCH",
                                        on_tap=lambda _button: self._start()))
        self.body.add_widget(footer)

    def prepare(self, deck: dict | None = None) -> None:
        """Open Play with a deck already chosen (the Decks screen does this)."""
        if deck:
            self._pick_deck(deck)

    def _pick_deck(self, deck: dict) -> None:
        self._deck = deck
        self._refresh()

    def _pick_opponent(self, opponent: dict) -> None:
        self._opponent = opponent
        self._refresh()

    def _refresh(self) -> None:
        if not self._deck or not self._opponent:
            missing = "a deck" if not self._deck else "an opponent"
            self._note.text = f"Pick {missing}."
            return
        self._note.text = f"{self._deck['name']} vs {self._opponent['name']}"

    def _start(self) -> None:
        if not (self._deck and self._opponent):
            self._refresh()
            return
        self.nav("match", deck_id=self._deck["id"], opponent=self._opponent)
