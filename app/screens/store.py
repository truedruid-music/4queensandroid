"""Store: gold buys cardbacks, emoji, logos and tap effects.

One row per item: name, kind and price. A tap arms the row; a second tap buys
it. Armed rows glow gold, so a slow scroll never costs gold by accident.
"""

from __future__ import annotations

from kivy.metrics import dp

from app import data, theme
from app.kit import Label, ListRow, Panel
from app.screens.base import BaseScreen


class StoreScreen(BaseScreen):
    heading = "Store"

    def build(self) -> None:
        # build() also runs on a redraw, so keep what the player armed.
        self._armed = getattr(self, "_armed", "")
        self._status = getattr(self, "_status", "")
        rows = data.store_items()
        owned = sum(1 for row in rows if row["owned"])

        if self._status:
            note = Panel(size_hint_y=None, height=dp(44),
                         colour=theme.PANEL_2, border=theme.GOLD)
            note.add_widget(Label(text=self._status, size=theme.FONT_SMALL,
                                  colour=theme.GOLD, size_hint_y=None, height=dp(20)))
            self.body.add_widget(note)

        self.section(f"FOR SALE  {owned} OF {len(rows)} OWNED")
        if not rows:
            self.body.add_widget(Label(text="The store is empty.", size=theme.FONT_SMALL,
                                       colour=theme.DIM, halign="center",
                                       size_hint_y=None, height=dp(28)))
            return

        kind = ""
        for row in rows:
            if row["kind"] != kind:
                kind = row["kind"]
                self.section(kind.upper())
            self.body.add_widget(self._row(row))

    def _row(self, item: dict) -> ListRow:
        armed = self._armed == item["id"]
        if item["owned"]:
            chips, colour, border = ["Owned"], theme.BG_SOFT, theme.LINE
        elif armed:
            chips, colour, border = [f"Buy {item['price']}"], theme.PANEL_2, theme.GOLD
        else:
            chips, colour, border = [str(item["price"])], theme.BG_SOFT, theme.LINE
        subtitle = "Owned" if item["owned"] else (
            "Tap again to buy" if armed else "Tap to pick")
        return ListRow(
            title=item["name"],
            subtitle=subtitle,
            chips=chips,
            colour=colour,
            border=border,
            on_tap=None if item["owned"] else (lambda _row, item=item: self._tap(item)),
        )

    def _tap(self, item: dict) -> None:
        """First tap arms the row. The second tap buys it."""
        if self._armed != item["id"]:
            self._armed = item["id"]
            self._status = ""
            self._redraw()
            return

        answer = data.buy(item["id"])
        self._armed = ""
        if answer.get("error"):
            self._status = answer["error"]
        else:
            self._status = f"Bought {answer.get('name', item['name'])}. {answer.get('balance', 0)} gold left."
        self._redraw()
        self.set_currency(data.currency())

    def _redraw(self) -> None:
        self.body.clear_widgets()
        self.build()
