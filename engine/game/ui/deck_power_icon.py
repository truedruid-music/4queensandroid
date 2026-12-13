"""Small inline Deck Power icon widgets (deck-powers-spec.md §8).

Each of the nine Deck Powers ships a ``<Name>_FX.png`` in
``card_art/flats/pngs/``. Kivy has no inline-image markup tag (``[img=...]`` is
*not* parsed by ``kivy.core.text``), so an icon beside text means a real
``Image`` widget in a ``BoxLayout``. This module is the single place that builds
those rows so the deckbuilder picker, the in-match panel, the activation banner
and the opponent-action overlay all render the icon the same way.

Two shapes are provided:

``power_icon_row(...)``
    A horizontal ``BoxLayout`` (icon + label) to drop straight into a vertical
    layout such as the Deck Power panel.

``attach_power_icon(host, ...)``
    Gives a widget that is *not* a Layout -- a ``Button`` in practice -- an icon
    row child. Because a ``Button`` does not lay its children out, the row's
    ``pos``/``size`` are synced by binding to the host.

Both degrade to text-only when the asset is missing, so a bad filename can never
blank out a button.
"""

from kivy.graphics import Color as _Color, Ellipse as _Ellipse, RoundedRectangle as _RoundedRectangle
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.widget import Widget

import deck_power_loader as _deck_power_loader

# Neutral tint for the flexible "N of any Mana" pips, which have no symbol PNG.
ANY_PIP_RGBA = (0.72, 0.68, 0.82, 1)

# Default icon box, in raw pixels before any ui_scale is applied. The images are
# not square (roughly 200x180), so keep_ratio letterboxes them inside this box
# rather than stretching them.
DEFAULT_ICON_SIZE = 24


def _mana_symbol_path(color_key):
    """Absolute path to the mana symbol PNG for a cost colour key, or ""."""
    try:
        from card_image_maker.config import MANA_ICON_FILENAMES
        import game_assets
        import os
    except Exception:
        return ""
    filename = MANA_ICON_FILENAMES.get(color_key)
    if not filename:
        return ""
    try:
        path = game_assets.card_art_path("flats/pngs/" + filename)
    except Exception:
        return ""
    return path if os.path.exists(path) else ""


def _any_pip(side, rgba=ANY_PIP_RGBA):
    """A solid rounded pip for the flexible 'any mana' portion of a cost.

    There is no 'any mana' symbol PNG, and drawing it with canvas avoids the
    missing-glyph tofu boxes a text bullet produced in the Neuton font.
    """
    pip = Widget(size_hint=(None, None), size=(side, side), pos_hint={"center_y": 0.5})
    with pip.canvas:
        _Color(*rgba)
        pip._rect = _RoundedRectangle(pos=pip.pos, size=pip.size, radius=[max(2, side // 6)])
    pip.bind(pos=lambda inst, val: setattr(inst._rect, "pos", val))
    pip.bind(size=lambda inst, val: setattr(inst._rect, "size", val))
    return pip


def mana_pip_row(cost, pip_size=18, spacing=3):
    """Row of mana symbols for a Deck Power cost.

    Coloured costs use the real symbol PNGs from ``card_art/flats/pngs`` (inlined
    as image widgets); the flexible "any Mana" portion uses a neutral rounded pip
    drawn with canvas. Returns a horizontal BoxLayout sized to its contents.
    """
    row = BoxLayout(orientation="horizontal", size_hint=(None, 1), spacing=spacing)

    count = 0
    for key, amount in _deck_power_loader.cost_pips(cost):
        path = _mana_symbol_path(key) if key != _deck_power_loader.ANY_KEY else ""
        for _ in range(int(amount)):
            count += 1
            if path:
                row.add_widget(
                    Image(
                        source=path,
                        size_hint=(None, 1),
                        width=pip_size,
                        allow_stretch=True,
                        keep_ratio=True,
                    )
                )
            else:
                row.add_widget(_any_pip(pip_size))

    row.width = count * pip_size + max(0, count - 1) * spacing
    return row


def power_icon_row(
    power_name,
    text,
    icon_size=DEFAULT_ICON_SIZE,
    gap=6,
    font_name=None,
    font_size=None,
    color=None,
    label_kwargs=None,
    padding=0,
):
    """Return a horizontal BoxLayout holding the power's icon then ``text``.

    The icon is omitted (label fills the row) when the asset is missing.
    ``padding`` is a left inset so an icon inside a pill is not glued to its edge.
    """
    row = BoxLayout(orientation="horizontal", spacing=gap, padding=(padding, 0, 0, 0))

    path = _deck_power_loader.icon_path(power_name)
    if path:
        row.add_widget(
            Image(
                source=path,
                size_hint=(None, 1),
                width=icon_size,
                allow_stretch=True,
                keep_ratio=True,
            )
        )

    # Kivy raises "None is not allowed for Label.<prop>" for font_name, font_size
    # and color, so only forward the ones the caller actually supplied.
    label_kwargs = dict(label_kwargs or {})
    if font_name is not None:
        label_kwargs["font_name"] = font_name
    if font_size is not None:
        label_kwargs["font_size"] = font_size
    if color is not None:
        label_kwargs["color"] = color

    label = Label(
        text=text,
        size_hint=(1, 1),
        halign="left",
        valign="middle",
        **label_kwargs,
    )
    # Label alignment only applies once text_size tracks the widget size.
    label.bind(size=lambda inst, val: setattr(inst, "text_size", val))
    row.add_widget(label)
    return row


class DeckPowerEmblem(ButtonBehavior, FloatLayout):
    """Circular Deck Power medallion for the game screen (spec §8.1).

    The symbol art is not circular -- the nine `_FX.png` silhouettes run 0.8 to 1.5
    in aspect and fill only 45-64% of their bounding box -- so the circle is drawn,
    not clipped: an outer disc in the *ring* colour with a slightly smaller disc in
    the *backdrop* colour on top of it, then the symbol inset so it never covers the
    ring. That gives a medallion look without a stencil or a mask texture.

    Ready and spent are distinguished by the ring and symbol brightness, mirroring
    how the thin text badge on the deck stack dims.
    """

    # State colours. Deliberately class-level rather than in the layout config:
    # these are emblem state, not tunable geometry.
    RING_READY = (0.95, 0.90, 0.55, 0.95)
    RING_SPENT = (0.45, 0.42, 0.52, 0.55)
    BACKDROP_READY = (0.16, 0.13, 0.22, 0.92)
    BACKDROP_SPENT = (0.11, 0.10, 0.15, 0.78)
    SYMBOL_OPACITY_READY = 1.0
    SYMBOL_OPACITY_SPENT = 0.6

    def __init__(self, side=84, border=5, symbol_scale=0.74, **kwargs):
        # `side` rather than `size`: `size` is Kivy's own property, and naming the
        # parameter that way made the real property receive a nested tuple.
        kwargs.setdefault("size_hint", (None, None))
        kwargs["size"] = (side, side)
        super().__init__(**kwargs)
        self._border = border
        self._symbol_scale = symbol_scale
        self._power = None
        self._ready = None

        with self.canvas.before:
            self._ring_color = _Color(*self.RING_READY)
            self._ring_shape = _Ellipse(pos=self.pos, size=self.size)
            self._backdrop_color = _Color(*self.BACKDROP_READY)
            self._backdrop_shape = _Ellipse(pos=self.pos, size=self.size)
        self.bind(pos=self._sync_shapes, size=self._sync_shapes)

        self.symbol = Image(
            source="",
            size_hint=(self._symbol_scale, self._symbol_scale),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
            allow_stretch=True,
            keep_ratio=True,
        )
        self.add_widget(self.symbol)
        self._sync_shapes()
        self.set_ready(True)

    # -- geometry ---------------------------------------------------------
    def _sync_shapes(self, *_args):
        """Outer disc fills the widget; the backdrop is inset by the border width."""
        self._ring_shape.pos = self.pos
        self._ring_shape.size = self.size
        inset = self._border
        self._backdrop_shape.pos = (self.x + inset, self.y + inset)
        self._backdrop_shape.size = (
            max(0, self.width - 2 * inset),
            max(0, self.height - 2 * inset),
        )

    # -- content ----------------------------------------------------------
    def set_power(self, power_name):
        """Point the emblem at a power's symbol. Returns True when it has art."""
        power_name = _deck_power_loader.resolve_power(power_name)
        path = _deck_power_loader.icon_path(power_name)
        if (power_name, path) == self._power:
            return bool(path)
        self._power = (power_name, path)
        if not path:
            self.symbol.source = ""
        else:
            self.symbol.source = path
            self.symbol.reload()
        return bool(path)

    def set_ready(self, ready):
        """Brighten or mute the medallion for the ready / spent state."""
        ready = bool(ready)
        if self._ready == ready:
            return
        self._ready = ready
        self._ring_color.rgba = self.RING_READY if ready else self.RING_SPENT
        self._backdrop_color.rgba = self.BACKDROP_READY if ready else self.BACKDROP_SPENT
        self.symbol.opacity = (
            self.SYMBOL_OPACITY_READY if ready else self.SYMBOL_OPACITY_SPENT
        )


def attach_power_icon(
    host,
    power_name,
    text=None,
    icon_size=DEFAULT_ICON_SIZE,
    gap=6,
    font_name=None,
    font_size=None,
    color=None,
    label_kwargs=None,
    follow_host_color=True,
    padding=0,
):
    """Give ``host`` a small icon + label row child, returning the row.

    ``host`` must be a widget that is not a Layout (a Button). Its own ``text`` is
    cleared because the row now carries the label. Returns None when the icon
    asset is missing, in which case ``host`` keeps its own text untouched.

    When ``follow_host_color`` is set the label's colour tracks the host's
    ``color`` property, so existing hover/press/selected styling keeps working
    (``SfxButton`` tints ``color``, and the picker dims it for the selected pill).
    """
    path = _deck_power_loader.icon_path(power_name)
    if not path:
        return None

    if text is None:
        text = host.text or ""

    row = power_icon_row(
        power_name,
        text,
        icon_size=icon_size,
        gap=gap,
        font_name=font_name,
        font_size=font_size,
        color=color if color is not None else host.color,
        label_kwargs=label_kwargs,
        padding=padding,
    )
    label = row.children[0]

    # The row carries the visible label now; the Button's own text must go.
    host.text = ""

    # A Button is not a Layout, so the row's geometry is synced manually: its
    # window position tracks the host's, which is what Kivy's own Layouts do when
    # they assign children an absolute ``pos`` (BoxLayout.do_layout computes
    # ``c.pos = padding + self.x``, where self.x is already in window space).
    row.size_hint = (None, None)
    row.pos = host.pos
    row.size = host.size

    def _sync(*_args):
        row.pos = host.pos
        row.size = host.size

    host.bind(pos=_sync, size=_sync)

    if follow_host_color:
        host.bind(color=lambda inst, value, lbl=label: setattr(lbl, "color", value))

    host.add_widget(row)
    return row
