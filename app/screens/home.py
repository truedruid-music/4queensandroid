"""Home: one clean list of big bold main-menu buttons."""

from __future__ import annotations

from kivy.app import App
from kivy.metrics import dp
from kivy.uix.widget import Widget

from app import haptics, theme
from app.dialog import ExitConfirmSheet
from app.fx import slide_in
from app.kit import MenuButton
from app.screens.base import BaseScreen


class HomeScreen(BaseScreen):
    heading = "4Queens"
    show_back = False

    def __init__(self, nav=None, **kwargs):
        # build() runs inside BaseScreen.__init__, so set the state first.
        self._confirm = None
        super().__init__(nav=nav, **kwargs)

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

    # ── back: ask before the app closes ────────────────────────────────────
    def on_back_pressed(self) -> bool:
        haptics.back()
        if self._confirm is not None and self._confirm.parent is self:
            self._close_confirm()
        else:
            self._ask_exit()
        return True

    def _ask_exit(self) -> None:
        if self._confirm is None:
            self._confirm = ExitConfirmSheet(on_stay=self._close_confirm,
                                             on_leave=self._exit_app)
        if self._confirm.parent is not self:
            self._confirm.pos = self.pos
            self._confirm.size = self.size
            self.add_widget(self._confirm)
            slide_in(self._confirm)

    def _close_confirm(self) -> None:
        if self._confirm is not None and self._confirm.parent is self:
            self.remove_widget(self._confirm)

    def _exit_app(self) -> None:
        self._close_confirm()
        app = App.get_running_app()
        if app is not None:
            app.stop()
