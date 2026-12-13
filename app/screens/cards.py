"""Cards: the collection, one text row per card.

No art here. A row says the card's name, its type, its cost and how many copies
the player has. Tap a row to read the full text in place.
"""

from __future__ import annotations

from kivy.metrics import dp

from app import data, theme
from app.kit import Chip, Label, ListRow, Panel
from app.screens.base import BaseScreen

LETTER = {"WHITE": "W", "BLACK": "B", "BLUE": "U", "GREEN": "G", "PINK": "P", "YELLOW": "Y"}


def _cost_text(costs: dict) -> str:
    if not costs:
        return "No cost"
    return "  ".join(f"{amount} {LETTER.get(name, name[:1])}" for name, amount in costs.items())


class CardsScreen(BaseScreen):
    heading = "Cards"

    def build(self) -> None:
        counts = data.collection()
        self.section(f"OWNED  {counts['owned']} OF {counts['total']}")

        summary = Panel(size_hint_y=None, height=dp(72))
        summary.add_widget(Label(text=f"{counts['copies']} cards in the collection.",
                                 size=theme.FONT_BODY, size_hint_y=None, height=dp(22)))
        summary.add_widget(Label(text="Every card is free to play. No keys, no gates.",
                                 size=theme.FONT_SMALL, colour=theme.MUTED,
                                 size_hint_y=None, height=dp(18)))
        self.body.add_widget(summary)

        # The tapped card's text goes here, just under the summary.
        self._detail = Panel(size_hint_y=None, height=dp(0), opacity=0)
        self._detail_name = Label(text="", size=theme.FONT_BODY, colour=theme.GOLD,
                                  size_hint_y=None, height=dp(22), shorten=True)
        self._detail_text = Label(text="", size=theme.FONT_SMALL, colour=theme.TEXT,
                                  wrap=True, halign="left", size_hint_y=None,
                                  height=dp(58))
        self._detail.add_widget(self._detail_name)
        self._detail.add_widget(self._detail_text)
        self.body.add_widget(self._detail)

        self.section("YOUR CARDS")
        rows = data.cards()
        if not rows:
            self.body.add_widget(Label(text="No cards owned yet.", size=theme.FONT_SMALL,
                                       colour=theme.DIM, halign="center",
                                       size_hint_y=None, height=dp(28)))
            return

        for card in rows:
            chips = [card["type"].title()]
            if card["rarity"]:
                chips.append(card["rarity"])
            chips.append(f"x{card['owned']}")
            row = ListRow(
                title=card["name"],
                subtitle=_cost_text(card["costs"]),
                chips=chips,
                on_tap=lambda _row, card=card: self._show_text(card),
            )
            self.body.add_widget(row)

    def _show_text(self, card: dict) -> None:
        """Show the tapped card's rule text under the summary."""
        if self._detail_name.text == card["name"]:
            # A second tap on the same row closes the text again.
            self._detail_name.text = ""
            self._detail_text.text = ""
            self._detail.height = dp(0)
            self._detail.opacity = 0
            return
        self._detail_name.text = card["name"]
        self._detail_text.text = card.get("text") or "This card has no text."
        self._detail_text.text_size = (max(self.width - dp(46), 1), None)
        self._detail.height = dp(112)
        self._detail.opacity = 1
