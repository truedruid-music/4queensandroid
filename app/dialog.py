"""Confirm sheets: one question over a screen, with two answers."""

from __future__ import annotations

from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.widget import Widget

from app import theme
from app.kit import Label, Panel, PrimaryButton, Title


class ConfirmSheet(Widget):
    """A scrim and a bottom panel with a stay button and a leave button."""

    def __init__(self, heading="", title="", message="", stay_text="STAY",
                 leave_text="EXIT", on_stay=None, on_leave=None, **kwargs):
        super().__init__(**kwargs)
        self._on_stay = on_stay
        self._on_leave = on_leave
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.88)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(16), dp(14)], spacing=dp(8))
        self.add_widget(self._panel)
        self._panel.add_widget(Label(text=str(heading).upper(),
                                     size=theme.FONT_MICRO, colour=theme.GOLD,
                                     size_hint_y=None, height=dp(18)))
        self._panel.add_widget(Title(text=title, size=theme.FONT_HEADING,
                                     size_hint_y=None, height=dp(28), shorten=True))
        self._panel.add_widget(Label(text=message, size=theme.FONT_SMALL,
                                     colour=theme.MUTED, wrap=True, halign="left",
                                     size_hint_y=None, height=dp(34), valign="top"))
        self._panel.add_widget(PrimaryButton(
            text=stay_text, on_tap=lambda _b: self._stay()))
        self._panel.add_widget(PrimaryButton(
            text=leave_text, accent=False, on_tap=lambda _b: self._leave()))

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        height = min(self.height * 0.34, dp(250))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def _stay(self):
        if self._on_stay:
            self._on_stay()

    def _leave(self):
        if self._on_leave:
            self._on_leave()

    def on_touch_down(self, touch):
        # Swallow the touch so the screen below cannot take it.
        super().on_touch_down(touch)
        return True


class ExitConfirmSheet(ConfirmSheet):
    """The main-menu back question: close the app or stay."""

    def __init__(self, on_stay, on_leave, **kwargs):
        super().__init__(
            heading="EXIT",
            title="Close 4Queens?",
            message="Your progress is saved.",
            stay_text="STAY",
            leave_text="EXIT APP",
            on_stay=on_stay,
            on_leave=on_leave,
            **kwargs,
        )
