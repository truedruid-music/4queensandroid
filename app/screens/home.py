"""Home: one clean list of big bold main-menu buttons."""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.widget import Widget

from app import theme
from app.kit import MenuButton
from app.screens.base import BaseScreen


class HomeScreen(BaseScreen):
    heading = "4Queens"
    show_back = False

    MENU = (
        ("SINGLE PLAYER", "play_modes", theme.GOLD),
        ("MULTIPLAYER", "multiplayer", None),
        ("STORE", "store", None),
        ("COLLECTION", "cards", None),
        ("DECKS", "decks", None),
        ("QUESTS", "quests", None),
        ("GLOSSARY", "glossary", None),
        ("HOLOGRAPHICS", "holo_maker", None),
        ("LEARN TO PLAY", "tutorial", None),
        ("SETTINGS", "settings", None),
    )

    def build(self) -> None:
        self.body.spacing = dp(8)
        self.body.add_widget(Widget(size_hint_y=None, height=dp(4)))
        for label, target, tint in self.MENU:
            self.body.add_widget(MenuButton(
                text=label,
                tint=tint,
                on_tap=lambda _button, target=target: self.nav(target),
            ))
