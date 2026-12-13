"""Heroines: the 35 allies, their colour and how far their affection has come.

One text row each, no art until a row is tapped. The art opens in the same
pulled-up sheet the collection uses.
"""

from __future__ import annotations

from kivy.metrics import dp

from app import data, theme
from app.kit import Label, ListRow, Panel
from app.screens.base import BaseScreen


class HeroinesScreen(BaseScreen):
    heading = "Heroines"

    def build(self) -> None:
        rows = data.heroines()
        gifts = data.gift_count()
        started = sum(1 for row in rows if row["progress"] > 0)
        maxed = sum(1 for row in rows if row["progress"] >= 100)

        self.section(f"AFFECTION  {started} STARTED  {maxed} MAXED")
        note = Panel(size_hint_y=None, height=dp(66))
        note.add_widget(Label(text=f"{gifts} gifts to give. Win matches to earn more.",
                              size=theme.FONT_BODY, size_hint_y=None, height=dp(22)))
        note.add_widget(Label(text="Tap a heroine to see her card.",
                              size=theme.FONT_SMALL, colour=theme.MUTED,
                              size_hint_y=None, height=dp(18)))
        self.body.add_widget(note)

        for heroine in rows:
            chips = [f"{heroine['progress']}%"]
            if heroine["claimed"]:
                chips.append(f"{heroine['claimed']} claimed")
            row = ListRow(
                title=heroine["name"],
                subtitle=f"{heroine['vibe']}  ·  {heroine['type'].title()}",
                chips=chips,
                colour=theme.PANEL_2 if heroine["progress"] >= 100 else theme.BG_SOFT,
                border=theme.GOLD_DIM if heroine["progress"] >= 100 else theme.LINE,
                on_tap=lambda _row, heroine=heroine: self._open_card(heroine),
            )
            self.body.add_widget(row)

    # ── the pulled-up card ─────────────────────────────────────────────────
    def _ensure_sheet(self):
        if getattr(self, "_sheet", None) is None:
            from app.match.view import CardSheet

            self._sheet = CardSheet(on_close=self._close_card,
                                    on_action=lambda _card: self._close_card())
        return self._sheet

    def _open_card(self, heroine: dict) -> None:
        sheet = self._ensure_sheet()
        sheet.open_card({
            "name": heroine["name"],
            "type": heroine["type"],
            "text": heroine["text"],
            "cost": {},
            "girl_cost": 0,
            "number": heroine["number"],
        }, can_play=False, can_activate=False, show_action=False)
        sheet.pos = self.pos
        sheet.size = self.size
        if sheet.parent is not self:
            self.add_widget(sheet)

    def _close_card(self) -> None:
        sheet = getattr(self, "_sheet", None)
        if sheet is not None and sheet.parent is self:
            self.remove_widget(sheet)

    def demo_open(self) -> None:
        """Open the first heroine. The screenshot runner uses this."""
        rows = data.heroines()
        if rows:
            self._open_card(rows[0])
