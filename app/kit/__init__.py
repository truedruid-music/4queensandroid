"""Widget kit for the Android UI.

Small, flat widgets drawn with Kivy canvas instructions. No images, no shadows,
no per-frame layout. Each one takes plain data, never a game object.

Sizing rules that keep this sane on a phone:
- Text labels keep their natural width unless ``wrap=True``.
- Chips size themselves from their text, never from a default 100x100 box.
- Panels and tiles fill the space their parent gives them.
"""

from __future__ import annotations

from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label as KivyLabel
from kivy.uix.widget import Widget

from app import theme


class Label(KivyLabel):
    """Text with theme defaults. Natural size unless ``wrap=True``."""

    def __init__(self, text="", size=None, colour=None, wrap=False, shorten=False, **kwargs):
        kwargs.setdefault("font_size", dp(size or theme.FONT_BODY))
        kwargs.setdefault("color", colour or theme.TEXT)
        kwargs.setdefault("halign", "left" if not wrap else "center")
        kwargs.setdefault("valign", "middle")
        kwargs.setdefault("markup", False)
        super().__init__(text=text, **kwargs)
        # Kivy draws nothing (a 1 px speck) when text_size is unset at this
        # window density, and shorten= needs it to match the final width.
        self.text_size = (self.width if self.width > 1 else 400, None)
        self.shorten = shorten

    def on_size(self, *_args):
        self.text_size = (max(self.width, 1), None)


class Title(Label):
    """A serif heading. The one place the app leaves the sans face."""

    def __init__(self, text="", size=None, colour=None, **kwargs):
        kwargs.setdefault("font_name", theme.FONT_SERIF)
        super().__init__(text=text, size=size or theme.FONT_TITLE, colour=colour, **kwargs)


class Panel(BoxLayout):
    """A dark plate with a thin border. The base surface of every screen."""

    def __init__(self, colour=None, border=None, radius=None, **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("padding", dp(theme.PAD))
        kwargs.setdefault("spacing", dp(theme.GAP))
        super().__init__(**kwargs)
        self._radius = dp(radius if radius is not None else theme.RADIUS)
        self._base_colour = colour or theme.PANEL
        self._base_border = border or theme.LINE
        # The border is a slightly larger filled plate under the surface. A
        # stroked Line draws slanted sides on short, wide boxes.
        with self.canvas.before:
            self._border_colour = Color(*self._base_border)
            self._border_rect = RoundedRectangle(
                pos=self.pos, size=self.size, radius=[self._radius],
            )
            self._colour = Color(*self._base_colour)
            self._rect = RoundedRectangle(
                pos=self.pos, size=self.size, radius=[self._radius],
            )
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *_):
        pos, size = self.pos, self.size
        self._border_rect.pos = pos
        self._border_rect.size = size
        self._rect.pos = (pos[0] + 1, pos[1] + 1)
        self._rect.size = (max(0, size[0] - 2), max(0, size[1] - 2))

    def set_border(self, colour) -> None:
        self._border_colour.rgba = colour

    def set_colour(self, colour) -> None:
        self._colour.rgba = colour

    def reset(self) -> None:
        self._colour.rgba = self._base_colour
        self._border_colour.rgba = self._base_border


class Chip(KivyLabel):
    """A small pill: cost, keyword, filter, status.

    Sized from the text, drawn as a filled stadium. No outline, because a stroked
    rounded rectangle on a short box warps badly.
    """

    def __init__(self, text="", colour=None, filled=False, **kwargs):
        self._tint = colour or theme.GOLD
        self._filled = filled
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("font_size", dp(theme.FONT_MICRO))
        kwargs.setdefault("color", theme.BG if filled else theme.MUTED)
        kwargs.setdefault("halign", "center")
        kwargs.setdefault("valign", "middle")
        super().__init__(text=text, **kwargs)
        with self.canvas.before:
            self._bg_colour = Color(*(self._tint if filled else theme.PANEL_3))
            self._bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(10)])
        self.bind(texture_size=self._resize, pos=self._sync, size=self._sync)
        self.texture_update()
        self._resize()

    def _resize(self, *_):
        width = max(dp(24), self.texture_size[0] + dp(18))
        height = max(dp(20), self.texture_size[1] + dp(4))
        self.size = (width, height)

    def _sync(self, *_):
        self._bg.pos = self.pos
        self._bg.size = self.size
        self._bg.radius = [self.height / 2]


class ListRow(ButtonBehavior, Panel):
    """One tappable row: primary line, optional secondary line, chips on the right."""

    def __init__(self, title="", subtitle="", chips=None, on_tap=None, **kwargs):
        self.on_tap = on_tap
        self._selected = False
        # Two lines: the title gets the full width, the meta row below holds the
        # subtitle and the chips. Side by side, the chips leave no room for a
        # deck name.
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(theme.TAP_PREFERRED + 24))
        kwargs.setdefault("padding", [dp(theme.PAD), dp(6)])
        kwargs.setdefault("colour", theme.BG_SOFT)
        super().__init__(**kwargs)

        # One line only: a wrapping title pushes the chips off the row.
        self._title = Label(text=title, size=theme.FONT_BODY, shorten=True,
                            size_hint_y=None, height=dp(22))
        self.add_widget(self._title)

        meta = BoxLayout(orientation="horizontal", size_hint_y=None,
                         height=dp(22), spacing=dp(6))
        # With chips, the subtitle keeps a set width so the chips are not
        # squeezed off the row. Without chips it takes the whole line.
        self._subtitle = Label(text=subtitle, size=theme.FONT_SMALL,
                               colour=theme.MUTED, shorten=True)
        meta.add_widget(self._subtitle)
        if chips:
            right = BoxLayout(orientation="horizontal", size_hint_x=None,
                              spacing=dp(6))
            right.bind(minimum_width=right.setter("width"))
            for text in chips:
                right.add_widget(Chip(text=text))
            meta.add_widget(right)
        self.add_widget(meta)

    def set_title(self, text: str) -> None:
        self._title.text = text

    def set_subtitle(self, text: str) -> None:
        if self._subtitle is not None:
            self._subtitle.text = text

    def set_selected(self, selected: bool) -> None:
        """Mark the row as the current pick: gold edge, lighter plate."""
        self._selected = bool(selected)
        if self._selected:
            self.set_colour(theme.PANEL_2)
            self.set_border(theme.GOLD)
        else:
            self.reset()

    def on_press(self):
        self.set_colour(theme.PANEL_3)

    def on_release(self):
        # Come back to the pick look, not to the plain one.
        self.set_selected(self._selected)
        if self.on_tap:
            self.on_tap(self)


class Tile(ButtonBehavior, Panel):
    """Home screen tile: a glyph, a title and one status line."""

    def __init__(self, glyph="", title="", status="", on_tap=None, **kwargs):
        self.on_tap = on_tap
        kwargs.setdefault("size_hint", (1, 1))
        super().__init__(**kwargs)
        self.add_widget(Label(text=glyph, size=theme.FONT_TITLE, colour=theme.GOLD,
                              size_hint_y=None, height=dp(26)))
        self.add_widget(Label(text=title, size=theme.FONT_HEADING))
        if status:
            self.add_widget(Label(text=status, size=theme.FONT_SMALL,
                                  colour=theme.MUTED, size_hint_y=None, height=dp(18)))

    def on_press(self):
        self.set_colour(theme.PANEL_2)
        self.set_border(theme.GOLD_DIM)

    def on_release(self):
        self.reset()
        if self.on_tap:
            self.on_tap(self)


class MeterBar(Widget):
    """A thin bar with a filled fraction. Mana, health, quest progress."""

    def __init__(self, value=0.0, colour=None, track=None, **kwargs):
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(6))
        super().__init__(**kwargs)
        self._value = max(0.0, min(1.0, float(value)))
        self._colour = colour or theme.GOLD
        with self.canvas:
            self._track_colour = Color(*(track or theme.LINE))
            self._track = Rectangle(pos=self.pos, size=self.size)
            self._fill_colour = Color(*self._colour)
            self._fill = Rectangle(pos=self.pos, size=(0, self.height))
        self.bind(pos=self._sync, size=self._sync)
        self._sync()

    def _sync(self, *_):
        self._track.pos = self.pos
        self._track.size = self.size
        self._fill.pos = self.pos
        self._fill.size = (self.width * self._value, self.height)

    def set_value(self, value: float) -> None:
        self._value = max(0.0, min(1.0, float(value)))
        self._sync()


class PrimaryButton(ButtonBehavior, Panel):
    """The one main action at the bottom of a screen."""

    def __init__(self, text="", accent=True, on_tap=None, **kwargs):
        self.on_tap = on_tap
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(theme.TAP_PREFERRED + 8))
        kwargs.setdefault("colour", theme.BLUE_SOFT if accent else theme.PANEL_2)
        kwargs.setdefault("border", theme.BLUE if accent else theme.LINE)
        super().__init__(**kwargs)
        self._accent = accent
        self.add_widget(Label(text=text, size=theme.FONT_BODY, colour=theme.TEXT,
                              halign="center"))

    def set_accent(self, accent: bool) -> None:
        """Turn the main action look on or off without rebuilding the button."""
        self._accent = bool(accent)
        self._base_colour = theme.BLUE_SOFT if accent else theme.PANEL_2
        self._base_border = theme.BLUE if accent else theme.LINE
        self.reset()

    def on_press(self):
        self.set_colour(theme.BLUE if self._accent else theme.PANEL_3)

    def on_release(self):
        self.reset()
        if self.on_tap:
            self.on_tap(self)


__all__ = ["Label", "Title", "Panel", "ListRow", "Chip", "Tile", "MeterBar", "PrimaryButton"]
