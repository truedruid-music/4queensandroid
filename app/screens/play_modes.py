"""Play mode picker: SP campaign or Local Skirmish."""

from __future__ import annotations

from kivy.metrics import dp

from app import data, theme
from app.kit import Label, ListRow, Panel
from app.screens.base import BaseScreen


class PlayModesScreen(BaseScreen):
    heading = "Play"

    def build(self) -> None:
        sp_decks = len(data.decks(mode="sp"))
        all_decks = len(data.decks(include_ai=True))

        self.section("CHOOSE A MODE")
        self.body.add_widget(ListRow(
            title="SP Play",
            subtitle="Campaign. Use your owned cards and beat zone rivals.",
            chips=["Campaign", f"{sp_decks} decks"],
            on_tap=lambda _row: self.nav("play", mode="sp"),
        ))
        self.body.add_widget(ListRow(
            title="Local Skirmish",
            subtitle="Use any deck and pick any rival deck.",
            chips=["Casual", f"{all_decks} decks"],
            on_tap=lambda _row: self.nav("play", mode="skirmish"),
        ))

        panel = Panel(size_hint_y=None, height=dp(72))
        panel.add_widget(Label(
            text="Both modes pay gold, items and quest progress. "
                 "Only SP Play beats zone rivals and opens new zones.",
            size=theme.FONT_SMALL, colour=theme.MUTED, wrap=True, shorten=True,
        ))
        self.body.add_widget(panel)

    def on_enter(self, *args):
        # Decks can change while this screen is out of sight.
        super().on_enter(*args)
        self.reload()
