"""Widget kit for the Android UI.

Small, flat widgets drawn with Kivy canvas instructions. No images, no shadows,
no per-frame layout. Each one takes plain data, never a game object.

Sizing rules that keep this sane on a phone:
- Text labels keep their natural width unless ``wrap=True``.
- Chips size themselves from their text, never from a default 100x100 box.
- Panels and tiles fill the space their parent gives them.
"""

from __future__ import annotations

import os

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import (Color, Ellipse, PopMatrix, PushMatrix, Rectangle,
                           RoundedRectangle, Scale)
from kivy.graphics.texture import Texture
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label as KivyLabel
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from app import theme

# Gradient textures are shared: one per colour pair, built once.
_GRADIENTS: dict = {}


def _lift(colour, amount: float = 0.05):
    """A slightly lighter copy of a colour. Panels are lit from the top."""
    return tuple(min(1.0, c + amount) if i < 3 else c for i, c in enumerate(colour))


def _deep(colour, amount: float = 0.68):
    """The same hue, pulled most of the way to the screen's black.

    A colour button is a dark plate of its own colour with a bright edge, so
    the light name on it stays readable.
    """
    return tuple(colour[i] + (theme.BG[i] - colour[i]) * amount
                 for i in range(3)) + (1.0,)


def vertical_gradient(bottom, top=None, steps: int = 24) -> Texture:
    """A 1 x ``steps`` texture from ``bottom`` to ``top``. Cached per pair."""
    top = top or _lift(bottom)
    key = (tuple(bottom), tuple(top))
    texture = _GRADIENTS.get(key)
    if texture is not None:
        return texture
    texture = Texture.create(size=(1, steps), colorfmt="rgba")
    data = bytearray()
    for row in range(steps):
        amount = row / max(1, steps - 1)
        for channel in range(4):
            low = bottom[channel] if channel < len(bottom) else 1.0
            high = top[channel] if channel < len(top) else 1.0
            value = int(round((low + (high - low) * amount) * 255))
            data.append(max(0, min(255, value)))
    texture.blit_buffer(bytes(data), colorfmt="rgba", bufferfmt="ubyte")
    texture.mag_filter = "linear"
    texture.min_filter = "linear"
    _GRADIENTS[key] = texture
    return texture


def horizontal_gradient(colours, steps: int = 64, start_alpha: float = 0.16):
    """A ``steps`` x 1 texture: the colours on the left, fading out to the right.

    This is the card editor's left-panel tint: a row shows a card's mana colours
    as one soft stripe that dies away before the chips. Two colours blend into
    each other instead of meeting at a seam.
    """
    if not colours:
        return None
    key = ("h", tuple(tuple(c) for c in colours), round(start_alpha, 3), steps)
    texture = _GRADIENTS.get(key)
    if texture is not None:
        return texture
    texture = Texture.create(size=(steps, 1), colorfmt="rgba")
    data = bytearray()
    for column in range(steps):
        share = column / max(1, steps - 1)
        # Pick the two colours either side of this column and mix them.
        if len(colours) == 1:
            low = high = colours[0]
            mix = 0.0
        else:
            spot = share * (len(colours) - 1)
            index = min(len(colours) - 2, int(spot))
            low, high = colours[index], colours[index + 1]
            mix = spot - index
        alpha = start_alpha * (1.0 - share) ** 1.3
        for channel in range(3):
            value = low[channel] + (high[channel] - low[channel]) * mix
            data.append(max(0, min(255, int(round(value * 255)))))
        data.append(max(0, min(255, int(round(alpha * 255)))))
    texture.blit_buffer(bytes(data), colorfmt="rgba", bufferfmt="ubyte")
    texture.mag_filter = "linear"
    texture.min_filter = "linear"
    _GRADIENTS[key] = texture
    return texture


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


class Rule(Widget):
    """A hairline. It divides sections without drawing a box."""

    def __init__(self, colour=None, **kwargs):
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(1))
        super().__init__(**kwargs)
        with self.canvas:
            self._colour = Color(*(colour or theme.LINE))
            self._rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *_):
        self._rect.pos = self.pos
        self._rect.size = self.size


class Panel(BoxLayout):
    """A dark plate with a thin border and a lit top edge. Every screen's base."""

    def __init__(self, colour=None, border=None, radius=None, tint=None, **kwargs):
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
            # A card's colours ride on the plate, under the text: a soft stripe
            # on the left that dies away to the right. With no texture the
            # stripe stays empty, so it cannot hide the plate.
            self._tint_texture = None
            self._tint_colour = Color(1, 1, 1, 0)
            self._tint_rect = RoundedRectangle(pos=self.pos, size=(0, 0),
                                               radius=[self._radius])
        self.bind(pos=self._sync, size=self._sync)
        self._paint(self._base_colour)
        if tint:
            self.set_tint(tint)

    def _paint(self, colour) -> None:
        # A soft top light: the plate reads as a surface, not a flat rectangle.
        self._rect.texture = vertical_gradient(colour)

    def _sync(self, *_):
        pos, size = self.pos, self.size
        self._border_rect.pos = pos
        self._border_rect.size = size
        self._rect.pos = (pos[0] + 1, pos[1] + 1)
        self._rect.size = (max(0, size[0] - 2), max(0, size[1] - 2))
        self._sync_tint()

    def _sync_tint(self, *_):
        if self._tint_texture is None:
            self._tint_rect.size = (0, 0)
            return
        self._tint_rect.pos = (self.x + 1, self.y + 1)
        self._tint_rect.size = (max(0, self.width - 2), max(0, self.height - 2))

    def set_tint(self, colours, alpha: float = 0.16) -> None:
        """Tint the plate with a card's colours. An empty list leaves it plain."""
        texture = horizontal_gradient(colours or [], start_alpha=alpha)
        self._tint_texture = texture
        self._tint_colour.rgba = (1, 1, 1, 1) if texture else (1, 1, 1, 0)
        if texture is None:
            self._tint_rect.size = (0, 0)
            return
        self._tint_rect.texture = texture
        self._sync_tint()

    def set_border(self, colour) -> None:
        self._border_colour.rgba = colour

    def set_colour(self, colour) -> None:
        self._colour.rgba = colour
        self._paint(colour)

    def reset(self) -> None:
        self.set_colour(self._base_colour)
        self.set_border(self._base_border)


class Chip(KivyLabel):
    """A small pill: cost, keyword, filter, status.

    Sized from the text, drawn as a filled stadium. No outline, because a stroked
    rounded rectangle on a short box warps badly.
    """

    def __init__(self, text="", colour=None, filled=False, **kwargs):
        # A pill in a tight line may ask for less than its usual height.
        self._min_height = kwargs.pop("min_height", dp(20))
        self._min_width = kwargs.pop("min_width", dp(24))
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
        width = max(self._min_width, self.texture_size[0] + dp(18))
        height = max(self._min_height, self.texture_size[1] + dp(4))
        self.size = (width, height)

    def _sync(self, *_):
        self._bg.pos = self.pos
        self._bg.size = self.size
        self._bg.radius = [self.height / 2]


class Tappable(ButtonBehavior, Panel):
    """A plate that answers a tap, and gives a drag back to its list.

    Kivy's ButtonBehavior grabs the touch on press, and a ScrollView never
    scrolls a touch it does not own. On a phone that left a row blinking under a
    slow finger while the list stayed still. After dp(10) of movement the press
    is dropped and the row scrolls its ScrollView itself.
    """

    LONG_PRESS_SECONDS = 0.45

    def __init__(self, **kwargs):
        self._tap_touch = None
        # Extra touches held on the same widget while the first one is down.
        # A phone can send two copies of one tap (the finger and a synthetic
        # mouse touch); both must count as the same press.
        self._tap_others = []
        self._tap_start = (0.0, 0.0)
        self._tap_moved = False
        # A held finger becomes a long press unless it drags or lifts first.
        self._long_event = None
        self._long_fired = False
        super().__init__(**kwargs)
        # A quick scale dip on press, around the widget's own centre. The
        # transform wraps the plate and every child, and touch input still
        # uses the widget's real box.
        self._dip = Scale(1, 1, 1)
        self.canvas.before.insert(0, PushMatrix())
        self.canvas.before.insert(1, self._dip)
        self.canvas.after.add(PopMatrix())
        self.bind(pos=self._sync_dip, size=self._sync_dip)
        self._sync_dip()

    def _sync_dip(self, *_):
        self._dip.origin = (self.center_x, self.center_y, 0)

    def _dip_down(self) -> None:
        Animation.cancel_all(self._dip, "x", "y")
        Animation(x=0.96, y=0.96, d=0.05, t="out_quad").start(self._dip)

    def _dip_up(self) -> None:
        Animation.cancel_all(self._dip, "x", "y")
        Animation(x=1, y=1, d=0.12, t="out_back").start(self._dip)

    # ── each subclass says how it looks and what a tap does ──
    def press_look(self) -> None:
        self.set_colour(theme.PANEL_3)

    def rest_look(self) -> None:
        self.reset()

    def tap_action(self) -> None:
        pass

    def long_press_action(self) -> None:
        pass

    def _schedule_long_press(self) -> None:
        self._cancel_long_press()
        self._long_fired = False
        self._long_event = Clock.schedule_once(
            self._long_press_fire, self.LONG_PRESS_SECONDS)

    def _cancel_long_press(self) -> None:
        if self._long_event is not None:
            self._long_event.cancel()
            self._long_event = None

    def _long_press_fire(self, *_):
        self._long_event = None
        if self._tap_touch is None or self._tap_moved:
            return
        self._long_fired = True
        self._dip_up()
        self.set_colour(getattr(self, "_base_colour", theme.PANEL))
        self._tap_haptic()
        self.long_press_action()

    def on_press(self):
        self.press_look()
        self._dip_down()
        self._tap_haptic()

    def _tap_haptic(self) -> None:
        """A short vibration on a phone, so every press is felt."""
        try:
            from app import haptics

            haptics.tap()
        except Exception:
            pass

    def on_release(self):
        self._dip_up()
        self.rest_look()
        self._tap_sound()
        self.tap_action()

    def _tap_sound(self) -> None:
        """One short effect for every tap, so no press is silent.

        Sound never breaks a screen: a phone with no audio provider just stays
        quiet.
        """
        try:
            from app import audio

            audio.audio.play("tap")
        except Exception:
            pass

    def on_touch_down(self, touch):
        handled = super().on_touch_down(touch)
        if handled:
            if self._tap_touch is None:
                self._tap_touch = touch
                self._tap_start = touch.pos
                self._tap_moved = False
                self._schedule_long_press()
            elif touch not in self._tap_others:
                self._tap_others.append(touch)
        return handled

    def on_touch_move(self, touch):
        if touch is not self._tap_touch:
            if touch in self._tap_others:
                return True
            return super().on_touch_move(touch)
        if not self._tap_moved:
            if (abs(touch.x - self._tap_start[0]) > dp(16)
                    or abs(touch.y - self._tap_start[1]) > dp(16)):
                self._tap_moved = True
                self._cancel_long_press()
                self._dip_up()
                self.rest_look()
        if self._tap_moved:
            self._scroll_by(touch)
        return True

    def on_touch_up(self, touch):
        if touch is not self._tap_touch:
            if touch in self._tap_others:
                # The second copy of the press ends: drop it with no tap.
                self._tap_others.remove(touch)
                touch.ungrab(self)
                return True
            return super().on_touch_up(touch)
        self._cancel_long_press()
        moved = self._tap_moved
        fired = self._long_fired
        self._tap_touch = None
        self._tap_moved = False
        self._long_fired = False
        if moved or fired:
            # A drag or a long press is not a tap. The look is already back.
            self._dip_up()
            touch.ungrab(self)
            return True
        return super().on_touch_up(touch)

    def _scroll_by(self, touch) -> None:
        """Move the nearest ScrollView by the finger's own step.

        A side strip of card faces scrolls sideways and a list scrolls up, so
        the axis comes from the ScrollView: the strip under the faces was the
        one place a drag on a face moved nothing.
        """
        parent = self.parent
        while parent is not None and not isinstance(parent, ScrollView):
            parent = parent.parent
        if parent is None:
            return
        viewport = getattr(parent, "_viewport", None)
        if viewport is None:
            return
        side = bool(parent.do_scroll_x)
        up = bool(parent.do_scroll_y)
        if up:
            span = viewport.height - parent.height
            if span > 1:
                # scroll_y 1 shows the top of the list, so a finger that moves
                # up (a positive step) has to read lower. Adding the step ran
                # the list the wrong way. A list that only overflows a little
                # gets gentler drag, so a tap does not jump it to the end.
                damping = min(1.0, max(0.35, span / dp(120)))
                parent.scroll_y = max(0.0, min(1.0, parent.scroll_y - touch.dy * damping / span))
        if side:
            span = viewport.width - parent.width
            if span > 1:
                # scroll_x 0 shows the left end, so a finger that moves left
                # (a negative step) has to read further right.
                damping = min(1.0, max(0.35, span / dp(120)))
                parent.scroll_x = max(0.0, min(1.0, parent.scroll_x - touch.dx * damping / span))


class ListRow(Tappable):
    """One tappable row: primary line, optional secondary line, chips on the right."""

    def __init__(self, title="", subtitle="", chips=None, on_tap=None, tint=None,
                 icon=None, **kwargs):
        self.on_tap = on_tap
        self._selected = False
        self._icon = None
        # Two lines: the title gets the full width, the meta row below holds the
        # subtitle and the chips. Side by side, the chips leave no room for a
        # deck name.
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(theme.TAP_PREFERRED + 24))
        kwargs.setdefault("padding", [dp(theme.PAD), dp(6)])
        kwargs.setdefault("colour", theme.BG_SOFT)
        super().__init__(tint=tint, **kwargs)

        # One line only: a wrapping title pushes the chips off the row.
        line = BoxLayout(orientation="horizontal", size_hint_y=None,
                         height=dp(22), spacing=dp(6))
        self._line = line
        self._title = Label(text=title, size=theme.FONT_BODY, shorten=True)
        line.add_widget(self._title)
        line.add_widget(Label(text="\u203a", size=theme.FONT_HEADING, colour=theme.DIM,
                              size_hint_x=None, width=dp(14), halign="right"))
        self.add_widget(line)
        if icon:
            self.set_icon(icon)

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

    def set_icon(self, source: str, size: float = 28) -> None:
        """Show a small picture before the title, or hide it when empty."""
        path = str(source or "")
        if not path or not os.path.exists(path):
            if self._icon is not None:
                self._icon.opacity = 0
            return
        if self._icon is None:
            from kivy.uix.image import Image

            self._icon = Image(source=path, size_hint=(None, 1), width=dp(size),
                               allow_stretch=True, keep_ratio=True)
            # BoxLayout lays children out in reverse, so the last child sits
            # at the left edge of the line.
            self._line.add_widget(self._icon, index=len(self._line.children))
        else:
            self._icon.source = path
            self._icon.reload()
        self._icon.opacity = 1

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

    def press_look(self):
        self.set_colour(theme.PANEL_3)

    def rest_look(self):
        # Come back to the pick look, not to the plain one.
        self.set_selected(self._selected)

    def tap_action(self):
        if self.on_tap:
            self.on_tap(self)


class Tile(Tappable):
    """Home screen tile: a gold plate, a serif title and one status line."""

    def __init__(self, glyph="", title="", status="", on_tap=None, **kwargs):
        self.on_tap = on_tap
        kwargs.setdefault("size_hint", (1, 1))
        kwargs.setdefault("padding", [dp(14), dp(12)])
        super().__init__(**kwargs)

        plate = Panel(size_hint=(None, None), size=(dp(34), dp(34)),
                      padding=[dp(1), dp(1)], radius=theme.RADIUS_SMALL,
                      colour=theme.GOLD_DIM, border=theme.GOLD)
        plate.add_widget(Label(text=glyph, size=theme.FONT_HEADING, colour=theme.BG,
                               halign="center"))
        self.add_widget(plate)
        self.add_widget(Title(text=title, size=theme.FONT_HEADING))
        if status:
            self.add_widget(Label(text=status, size=theme.FONT_SMALL,
                                  colour=theme.MUTED, size_hint_y=None, height=dp(18)))

    def press_look(self):
        self.set_colour(theme.PANEL_2)
        self.set_border(theme.GOLD_DIM)

    def tap_action(self):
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


class PrimaryButton(Tappable):
    """The one main action at the bottom of a screen.

    ``tint`` makes a colour answer: a dark plate of that colour with a bright
    edge. The label goes black on a pale colour.
    """

    def __init__(self, text="", accent=True, on_tap=None, tint=None, **kwargs):
        self.on_tap = on_tap
        self._tint = tint
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(theme.TAP_PREFERRED + 8))
        if tint is not None:
            kwargs.setdefault("colour", _deep(tint, 0.6))
            # A black mana answer would get a black edge: give it a grey one.
            kwargs.setdefault("border", tint if sum(tint[:3]) > 0.3 else theme.MUTED)
        else:
            kwargs.setdefault("colour", theme.BLUE_SOFT if accent else theme.PANEL_2)
            kwargs.setdefault("border", theme.BLUE if accent else theme.LINE)
        super().__init__(**kwargs)
        self._accent = accent and tint is None
        # The plate keeps only 40% of its colour, so the light label always reads.
        self.add_widget(Label(text=text, size=theme.FONT_BODY, colour=theme.TEXT,
                              halign="center"))

    def set_text(self, text: str) -> None:
        """Change the label without rebuilding the button."""
        for child in self.children:
            if isinstance(child, Label):
                child.text = str(text)
                return

    def set_accent(self, accent: bool) -> None:
        """Turn the main action look on or off without rebuilding the button."""
        self._accent = bool(accent)
        self._base_colour = theme.BLUE_SOFT if accent else theme.PANEL_2
        self._base_border = theme.BLUE if accent else theme.LINE
        self.reset()

    def press_look(self):
        if self._tint is not None:
            self.set_colour(_deep(self._tint, 0.42))
            return
        self.set_colour(theme.BLUE if self._accent else theme.PANEL_3)

    def tap_action(self):
        if self.on_tap:
            self.on_tap(self)


class MenuButton(Tappable):
    """A wide main-menu button: one big bold centered label, no subtitle."""

    def __init__(self, text="", on_tap=None, tint=None, **kwargs):
        self.on_tap = on_tap
        self._tint = tint
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(74))
        kwargs.setdefault("padding", [dp(16), dp(8)])
        if tint is not None:
            kwargs.setdefault("colour", _deep(tint, 0.58))
            kwargs.setdefault("border", tint)
        else:
            kwargs.setdefault("colour", theme.PANEL_2)
            kwargs.setdefault("border", theme.rgba(theme.GOLD_DIM, 0.7))
        super().__init__(**kwargs)
        self._label = Label(
            text=str(text).upper(),
            size=theme.FONT_MENU,
            colour=theme.TEXT,
            font_name=theme.FONT_SERIF_BOLD,
            halign="center",
            valign="middle",
        )
        self.add_widget(self._label)

    def set_text(self, text: str) -> None:
        self._label.text = str(text).upper()

    def press_look(self):
        if self._tint is not None:
            self.set_colour(_deep(self._tint, 0.42))
            return
        self.set_colour(theme.PANEL_3)
        self.set_border(theme.GOLD)

    def tap_action(self):
        if self.on_tap:
            self.on_tap(self)


class Section(BoxLayout):
    """The start of a list: a gold micro label over a hairline."""

    def __init__(self, text="", **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(28))
        kwargs.setdefault("spacing", dp(6))
        super().__init__(**kwargs)
        self._label = Label(text=text, size=theme.FONT_MICRO, colour=theme.GOLD,
                            size_hint_y=None, height=dp(18))
        self.add_widget(self._label)
        self.add_widget(Rule(colour=theme.rgba(theme.GOLD_DIM, 0.55)))

    def set_text(self, text: str) -> None:
        self._label.text = text


__all__ = ["Label", "Title", "Panel", "ListRow", "Chip", "Tile", "MeterBar",
           "PrimaryButton", "MenuButton", "Tappable", "Section", "Rule",
           "vertical_gradient", "horizontal_gradient"]
