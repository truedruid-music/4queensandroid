"""Single Player sub-menu: campaign, local skirmish, Court Cup, Heroines and Trivia."""

from __future__ import annotations

from kivy.metrics import dp

from app import theme
from app.kit import MenuButton
from app.screens.base import BaseScreen


class PlayModesScreen(BaseScreen):
    heading = "Single Player"

    def build(self) -> None:
        self.body.spacing = dp(12)
        buttons = (
            ("SP PLAY", theme.GOLD, lambda: self.nav("play", mode="sp")),
            ("LOCAL SKIRMISH", None, lambda: self.nav("play", mode="skirmish")),
            ("COURT CUP", None, lambda: self.nav("cup")),
            ("HEROINES", None, lambda: self.nav("heroines")),
            ("CRAFTING", theme.GOLD_DIM, lambda: self.nav("crafting")),
            ("TRIVIA", theme.MANA["VIOLET"], lambda: self.nav("trivia_hub")),
        )
        for label, tint, action in buttons:
            self.body.add_widget(MenuButton(
                text=label,
                tint=tint,
                on_tap=lambda _button, action=action: action(),
            ))
