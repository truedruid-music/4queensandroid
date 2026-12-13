"""Cards: the collection, one text row per card.

No art here. A row says the card's name, its type, its cost and how many copies
the player has. Tap a row to read the full text in place.
"""

from __future__ import annotations

from kivy.metrics import dp

from app import data, theme
from app.kit import Label, ListRow, Panel
from app.screens.base import BaseScreen

LETTER = {"WHITE": "W", "BLACK": "B", "BLUE": "U", "GREEN": "G", "PINK": "P", "YELLOW": "Y"}
MANA_ORDER = ("WHITE", "BLACK", "BLUE", "GREEN", "PINK", "YELLOW")

# A card with no mana cost is tinted by its type instead.
TYPE_COLOUR = {
    "HEROINE": theme.GOLD,
    "ACTION": theme.BLUE,
    "EVENT": theme.GREEN,
    "ITEM": theme.MUTED,
    "CHARM": theme.MANA["VIOLET"],
}


def _cost_text(costs: dict) -> str:
    if not costs:
        return "No cost"
    return "  ".join(f"{amount} {LETTER.get(name, name[:1])}" for name, amount in costs.items())


def _tint(card: dict) -> list:
    """The colours that stripe this row: its mana, or its type when it is free."""
    colours = [theme.mana_colour(name) for name in MANA_ORDER if name in card["costs"]]
    if colours:
        return colours
    return [TYPE_COLOUR.get(str(card["type"]).upper(), theme.DIM)]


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
                tint=_tint(card),
                on_tap=lambda _row, card=card: self._open_card(card),
            )
            self.body.add_widget(row)

    # ── the pulled-up card ─────────────────────────────────────────────────
    def _ensure_sheet(self):
        if getattr(self, "_sheet", None) is None:
            from app.match.view import CardSheet

            self._sheet = CardSheet(on_close=self._close_card,
                                    on_action=lambda _card: self._close_card())
        return self._sheet

    def _open_card(self, card: dict) -> None:
        sheet = self._ensure_sheet()
        sheet.open_card({
            "name": card["name"],
            "type": card["type"],
            "text": card["text"],
            "cost": card["costs"],
            "girl_cost": 0,
            "number": card["number"],
        }, can_play=False, can_activate=False, show_action=False)
        self.show_sheet(sheet)

    def _close_card(self) -> None:
        self.hide_sheet(getattr(self, "_sheet", None))

    def demo_open(self) -> None:
        """Open the first card. The screenshot runner uses this."""
        rows = data.cards()
        if rows:
            self._open_card(rows[0])
