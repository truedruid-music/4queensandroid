"""Home: the two-wide tile grid that fills the screen with real numbers."""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.gridlayout import GridLayout

from app import data, theme
from app.kit import Label, ListRow, Panel, Tile
from app.screens.base import BaseScreen


class HomeScreen(BaseScreen):
    heading = "4Queens"
    show_back = False

    def build(self) -> None:
        self._currency_chip.text = str(data.currency())
        overview = data.overview()

        grid = GridLayout(cols=2, spacing=dp(theme.GAP), size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))
        tiles = [
            (">", "Play", f"{overview['opponents']} rivals", "play_modes"),
            ("#", "Decks", f"{overview['decks']} saved", "decks"),
            ("*", "Card Collection", f"{overview['owned']} of {overview['total']}", "cards"),
            ("+", "Store", f"{overview['currency']} gold", "store"),
        ]
        for glyph, title, status, target in tiles:
            grid.add_widget(Tile(
                glyph=glyph, title=title, status=status,
                on_tap=(lambda _tile, target=target: self.nav(target)) if target else None,
            ))
        for child in grid.children:
            child.size_hint = (1, None)
            child.height = dp(118)
        self.body.add_widget(grid)

        self.section("THIS WEEK")
        panel = Panel(size_hint_y=None, height=dp(78))
        panel.add_widget(Label(text="Play a match to earn gold and cards.",
                               size=theme.FONT_BODY, size_hint_y=None, height=dp(22)))
        panel.add_widget(Label(text="Zones open as you beat their rivals.",
                               size=theme.FONT_SMALL, colour=theme.MUTED,
                               size_hint_y=None, height=dp(18)))
        self.body.add_widget(panel)

        self.section("MORE")
        self.body.add_widget(ListRow(
            title="Multiplayer", subtitle="Ranked matches, ELO and direct challenges",
            on_tap=lambda _row: self.nav("multiplayer"),
        ))
        self.body.add_widget(ListRow(
            title="Learn to Play", subtitle="Goal, deck rules and keywords",
            on_tap=lambda _row: self.nav("tutorial"),
        ))
        self.body.add_widget(ListRow(
            title="Court Cup", subtitle="Beat four rivals in a row",
            on_tap=lambda _row: self.nav("cup"),
        ))
        self.body.add_widget(ListRow(
            title="Card Glossary", subtitle="Search every card in the legal sets",
            on_tap=lambda _row: self.nav("glossary"),
        ))
        self.body.add_widget(ListRow(
            title="Heroines", subtitle="Affection, colour and their cards",
            on_tap=lambda _row: self.nav("heroines"),
        ))
        self.body.add_widget(ListRow(
            title="Holo Maker", subtitle="Holographic styles for your cards",
            on_tap=lambda _row: self.nav("holo_maker"),
        ))
        self.body.add_widget(ListRow(
            title="Quests", subtitle="Daily, repeatable and milestones",
            on_tap=lambda _row: self.nav("quests"),
        ))
        self.body.add_widget(ListRow(
            title="Settings", subtitle="Audio, player name, about",
            on_tap=lambda _row: self.nav("settings"),
        ))

    def on_enter(self, *args):
        # Gold, cards and decks change in a match or in the builder.
        super().on_enter(*args)
        self.reload()
