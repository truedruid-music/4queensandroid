"""Title screen: the 4Queens logo on a solid background, shown after the presplash."""

from __future__ import annotations

import math
import os

from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.screenmanager import Screen
from kivy.uix.widget import Widget

from app import haptics, theme
from app.dialog import ExitConfirmSheet
from app.fx import slide_in
from app.kit import Label

_ASSET = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "assets", "title_logo.png",
)
# Purple sampled from the title logo (Queens lettering / potion).
_PURPLE = (0x74 / 255, 0x14 / 255, 0xB4 / 255, 1)


class _Bar(Widget):
    """A short gold line centred beside the touch prompt."""

    def __init__(self, **kwargs):
        kwargs.setdefault("size_hint", (1, None))
        kwargs.setdefault("height", dp(36))
        super().__init__(**kwargs)
        with self.canvas:
            self._colour = Color(*theme.rgba(_PURPLE, 0.75))
            self._rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *_):
        self._rect.pos = (self.x, self.center_y - dp(1))
        self._rect.size = (self.width, dp(2))


class TitleScreen(Screen):
    """The first app screen: logo and a flashing "Touch to Start" prompt."""

    def __init__(self, nav=None, **kwargs):
        super().__init__(**kwargs)
        self.nav = nav
        self._pulse = None
        self._elapsed = 0.0
        self._left = False
        self._confirm = None

        with self.canvas.before:
            self._bg = Color(*theme.BG)
            self._bg_rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync_bg, size=self._sync_bg)

        outer = BoxLayout(orientation="vertical",
                          padding=[dp(24), dp(48), dp(24), dp(64)])
        outer.add_widget(Widget(size_hint_y=5))
        logo = Image(
            source=_ASSET,
            size_hint=(1, None),
            height=dp(150),
            allow_stretch=True,
            keep_ratio=True,
            mipmap=True,
        )
        outer.add_widget(logo)
        outer.add_widget(Widget(size_hint_y=4))
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(36),
                        spacing=dp(12))
        row.add_widget(_Bar())
        self._prompt = Label(
            text="Touch to Start",
            size=18,
            colour=_PURPLE,
            font_name=theme.FONT_SERIF_BOLD,
            size_hint=(None, 1),
            width=dp(160),
            halign="center",
            valign="middle",
        )
        row.add_widget(self._prompt)
        row.add_widget(_Bar())
        outer.add_widget(row)
        outer.add_widget(Widget(size_hint_y=2))
        self.add_widget(outer)

    def _sync_bg(self, *_):
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size

    def on_enter(self, *args):
        self._left = False
        if self._pulse is None:
            self._pulse = Clock.schedule_interval(self._flash, 0.05)
        self._elapsed = 0.0
        self._flash(0.0)

    def on_leave(self, *args):
        if self._pulse is not None:
            self._pulse.cancel()
            self._pulse = None

    def _flash(self, _dt):
        # A smooth bright/dim pulse so the text visibly flashes but stays readable.
        self._elapsed += 0.05
        wave = (math.sin(self._elapsed * 2 * math.pi / 1.2) + 1.0) / 2.0
        self._prompt.opacity = 0.25 + 0.75 * wave

    def on_touch_down(self, touch):
        if self._confirm is not None and self._confirm.parent is self:
            # Let the confirm sheet take its buttons.
            return super().on_touch_down(touch)
        if self._left:
            return True
        self._left = True
        haptics.tap()
        if self.nav:
            self.nav("home")
        return True

    # ── back: ask before the app closes ────────────────────────────────────
    def on_back_pressed(self) -> bool:
        haptics.back()
        if self._confirm is not None and self._confirm.parent is self:
            self._close_confirm()
            return True
        if self._confirm is None:
            self._confirm = ExitConfirmSheet(on_stay=self._close_confirm,
                                             on_leave=self._exit_app)
        self._confirm.pos = self.pos
        self._confirm.size = self.size
        if self._confirm.parent is not self:
            self.add_widget(self._confirm)
        slide_in(self._confirm)
        return True

    def _close_confirm(self) -> None:
        if self._confirm is not None and self._confirm.parent is self:
            self.remove_widget(self._confirm)

    def _exit_app(self) -> None:
        self._close_confirm()
        app = App.get_running_app()
        if app is not None:
            app.stop()
