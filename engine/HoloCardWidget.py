"""
HoloCardWidget.py -- Reusable holographic overlay widget.

A standalone widget that renders an animated holographic overlay.
Stack it on top of a card Image in a layout to add holo effects.
Driven by per-card config stored in collection.xml.

Usage:
    # In a FloatLayout:
    import game_assets
    card_img = Image(source=game_assets.card_art_path("card_001.png"), ...)
    holo = HoloCardWidget(card_number=34, card_size=(250, 350))
    layout.add_widget(card_img)
    layout.add_widget(holo)
    holo.load_and_start()
    # If card #34 has holo_enabled=True in collection.xml, the overlay
    # animates automatically.  Otherwise the widget is invisible.

Lessons from HoloOverlayWidget debugging (June 2026):
  * Inherit from RelativeLayout (not FloatLayout) so children render
    relative to the widget position, not absolute window coords.
  * Use a child Widget for the rainbow tint (not canvas.after) so it
    inherits the layout position transform.
  * Size the rainbow tint to norm_image_size with a >0 fallback.
"""

import math
import os
import xml.etree.ElementTree as ET
from typing import Optional

from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.uix.relativelayout import RelativeLayout
from kivy.uix.image import Image
from kivy.uix.stencilview import StencilView
from kivy.uix.widget import Widget

import game_assets
from holo_patterns_data import HOLO_PATTERNS_BY_ID, DEFAULT_HOLO_CONFIG

# ---------------------------------------------------------------------------
# Constants (mirrored from prototype)
# ---------------------------------------------------------------------------

SCROLL_RANGE = 3               # pixels of drift in scroll_opacity
RAINBOW_TINT_RATIO = 0.7       # tint alpha = overlay_opacity * this
BASE_CYCLE_SECONDS = 3.0       # base cycle duration at speed=1.0

# Default opacity parameters
OPACITY_MIN_DEFAULT = 0.35
OPACITY_MAX_DEFAULT = 0.60
OPACITY_FIXED_DEFAULT = 0.50


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _safe_float(text, default=1.0) -> float:
    try:
        return float(text)
    except (ValueError, TypeError):
        return default


def get_holo_config(card_number: int, collection_path: Optional[str] = None) -> dict | None:
    """Load holo attributes for a card_number from collection.xml.

    Returns None if the card has no holo applied.  Otherwise returns a
    dict with keys: pattern, color_r, color_g, color_b, speed,
    animation, enabled.
    """
    try:
        if collection_path is not None:
            if not os.path.exists(collection_path):
                return None
            root = ET.parse(collection_path).getroot()
        else:
            data = game_assets.read_collection_xml()
            if data is None:
                return None
            root = ET.fromstring(data)
        for node in root.findall("card"):
            if node.get("card_number") == str(card_number):
                pattern = node.get("holo_pattern", "")
                if not pattern:
                    return None
                return {
                    "pattern": pattern,
                    "color_r": _safe_float(node.get("holo_color_r"), 1.0),
                    "color_g": _safe_float(node.get("holo_color_g"), 1.0),
                    "color_b": _safe_float(node.get("holo_color_b"), 1.0),
                    "speed": _safe_float(node.get("holo_speed"), 1.0),
                    "animation": node.get("holo_animation", "opacity_pulse"),
                    "enabled": node.get("holo_enabled", "false").lower() == "true",
                    "opacity_min": _safe_float(node.get("holo_opacity_min"), OPACITY_MIN_DEFAULT),
                    "opacity_max": _safe_float(node.get("holo_opacity_max"), OPACITY_MAX_DEFAULT),
                    "opacity_fixed": _safe_float(node.get("holo_opacity_fixed"), OPACITY_FIXED_DEFAULT),
                }
        return None
    except Exception as e:
        print(f"[HoloCardWidget] Failed to read holo config for card #{card_number}: {e}")
        return None


def is_card_holo(card_number: int, collection_path: Optional[str] = None) -> bool:
    """Quick check: does this card have an active holo?"""
    cfg = get_holo_config(card_number, collection_path)
    return cfg is not None and cfg.get("enabled", False)


# ---------------------------------------------------------------------------
# HoloCardWidget
# ---------------------------------------------------------------------------

class HoloCardWidget(RelativeLayout):
    """Transparent overlay that sits on top of a card image and animates.

    The widget auto-sizes to match the card image.  If the card has no
    active holo, the overlay stays invisible (opacity 0).

    Parameters
    ----------
    card_number : int
        Look up holo config for this card in collection.xml.
    card_size : tuple[int, int]
        ``(width, height)`` of the card image in pixels.
    overlay_source : str or None
        Override the overlay PNG path (used by the Holo Maker live preview).
    collection_path : str or None
        Path to collection.xml.  Defaults to project root.
    """

    def __init__(
        self,
        card_number: int,
        card_size: tuple = (250, 350),
        overlay_source: Optional[str] = None,
        collection_path: Optional[str] = None,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self.size_hint = (None, None)
        self.size = card_size
        self._card_size = card_size
        self._card_number = card_number
        self._collection_path = collection_path
        self._overlay_source_override = overlay_source

        self._style: str | None = None
        self._speed: float = 1.0
        self._elapsed: float = 0.0
        self._opacity_min: float = OPACITY_MIN_DEFAULT
        self._opacity_max: float = OPACITY_MAX_DEFAULT
        self._opacity_fixed: float = OPACITY_FIXED_DEFAULT

        # Rainbow tint widget (child Widget, not canvas.after)
        self._rainbow_tint_widget: Widget | None = None
        self._rainbow_rect: Rectangle | None = None
        self._rainbow_color: Color | None = None

        # User RGB tint for rainbow cycle
        self._tint_color: tuple[float, float, float] | None = None

        # StencilView for scroll_opacity
        self._stencil: StencilView | None = None

        self._clock = None

        # ---- Holo overlay image ----
        overlay_path = overlay_source or ""
        self._overlay_img = Image(
            source=overlay_path,
            size=card_size,
            size_hint=(None, None),
            pos=(0, 0),
            allow_stretch=True,
            keep_ratio=True,
            opacity=0.0,
        )
        self.add_widget(self._overlay_img)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def speed(self) -> float:
        return self._speed

    @speed.setter
    def speed(self, value: float) -> None:
        self._speed = max(0.25, min(3.0, float(value)))

    @property
    def opacity_min(self) -> float:
        return self._opacity_min

    @opacity_min.setter
    def opacity_min(self, value: float) -> None:
        self._opacity_min = max(0.0, min(float(value), self._opacity_max))

    @property
    def opacity_max(self) -> float:
        return self._opacity_max

    @opacity_max.setter
    def opacity_max(self, value: float) -> None:
        self._opacity_max = min(1.0, max(float(value), self._opacity_min))

    @property
    def opacity_fixed(self) -> float:
        return self._opacity_fixed

    @opacity_fixed.setter
    def opacity_fixed(self, value: float) -> None:
        self._opacity_fixed = max(0.0, min(1.0, float(value)))

    @property
    def tint_color(self) -> tuple[float, float, float] | None:
        """User RGB tint for rainbow cycle, or None to use pure rainbow."""
        return self._tint_color

    @tint_color.setter
    def tint_color(self, value: tuple[float, float, float] | None) -> None:
        if value is None:
            self._tint_color = None
        else:
            self._tint_color = (
                max(0.0, min(1.0, float(value[0]))),
                max(0.0, min(1.0, float(value[1]))),
                max(0.0, min(1.0, float(value[2]))),
            )

    def load_and_start(self, start_clock: bool = True) -> None:
        """Read holo config from collection.xml and start animation.

        Call this after adding the widget to the tree.  If the card has
        no active holo, the overlay stays invisible.

        Set start_clock=False when using a master clock (e.g. collection
        screen) — the caller is responsible for calling _tick(dt) and
        cleanup().
        """
        cfg = get_holo_config(self._card_number, self._collection_path)
        if cfg is None or not cfg.get("enabled", False):
            return

        # Determine overlay source
        if self._overlay_source_override:
            overlay_path = self._overlay_source_override
        else:
            pattern_id = cfg.get("pattern", "1")
            pattern = HOLO_PATTERNS_BY_ID.get(pattern_id, HOLO_PATTERNS_BY_ID["1"])
            overlay_path = pattern.get("overlay_path", "")

        resolved_overlay = game_assets.resolve_media_path(overlay_path) if overlay_path else overlay_path
        if resolved_overlay and os.path.exists(resolved_overlay):
            self._overlay_img.source = resolved_overlay
        elif overlay_path:
            # Diagnose missing holofx overlay files (silent failure in packaged builds)
            cache_dir = game_assets.get_temp_cache_dir()
            print(f"[HoloCardWidget] Holo overlay NOT FOUND for card #{self._card_number}:")
            print(f"  overlay_path: {overlay_path!r}")
            print(f"  resolved_to:  {resolved_overlay!r}")
            print(f"  temp_cache:   {cache_dir} (exists={os.path.exists(cache_dir)})")
            if os.path.exists(cache_dir):
                holofx_dir = os.path.join(cache_dir, "card_art", "holofx")
                print(f"  holofx dir:   {holofx_dir} (exists={os.path.exists(holofx_dir)})")
                if os.path.exists(holofx_dir):
                    try:
                        pngs = [f for f in os.listdir(holofx_dir) if f.endswith('.png')]
                        print(f"  .png count in holofx/: {len(pngs)}")
                    except Exception:
                        pass

        self._speed = float(cfg.get("speed", 1.0))
        self._opacity_min = float(cfg.get("opacity_min", OPACITY_MIN_DEFAULT))
        self._opacity_max = float(cfg.get("opacity_max", OPACITY_MAX_DEFAULT))
        self._opacity_fixed = float(cfg.get("opacity_fixed", OPACITY_FIXED_DEFAULT))

        # Load tint color
        tr = float(cfg.get("color_r", 1.0))
        tg = float(cfg.get("color_g", 1.0))
        tb = float(cfg.get("color_b", 1.0))
        self._tint_color = (tr, tg, tb)

        anim = cfg.get("animation", "opacity_pulse")
        self.set_style(anim)

        if start_clock:
            self._clock = Clock.schedule_interval(self._tick, 1 / 60.0)

    def set_style(self, style: str) -> None:
        if style == self._style:
            return
        self._teardown_style()

        self._overlay_img.size = self._card_size
        self._overlay_img.pos = (0, 0)

        if style == "scroll_opacity":
            self._setup_scroll_opacity()
        elif style == "rainbow_cycle":
            self._setup_rainbow_cycle()

        self._style = style

    def cleanup(self) -> None:
        if hasattr(self, "_clock") and self._clock is not None:
            self._clock.cancel()
            self._clock = None

    # ------------------------------------------------------------------
    # Style setup / teardown
    # ------------------------------------------------------------------

    def _teardown_style(self) -> None:
        if self._stencil is not None:
            if self._overlay_img.parent is self._stencil:
                self._stencil.remove_widget(self._overlay_img)
                self.add_widget(self._overlay_img)
            if self._stencil in self.children:
                self.remove_widget(self._stencil)
            self._stencil = None

        # Remove rainbow tint widget (child Widget, not canvas.after)
        if self._rainbow_tint_widget is not None:
            if self._rainbow_tint_widget in self.children:
                self.remove_widget(self._rainbow_tint_widget)
            self._rainbow_tint_widget = None
            self._rainbow_color = None
            self._rainbow_rect = None

    def _setup_scroll_opacity(self) -> None:
        pad = SCROLL_RANGE * 2
        self._overlay_img.size = (self._card_size[0] + pad, self._card_size[1] + pad)
        self._overlay_img.pos = (-SCROLL_RANGE, -SCROLL_RANGE)
        self.remove_widget(self._overlay_img)
        self._stencil = StencilView(
            size=self._card_size, size_hint=(None, None), pos=(0, 0),
        )
        self._stencil.add_widget(self._overlay_img)
        self.add_widget(self._stencil)

    def _setup_rainbow_cycle(self) -> None:
        """Create a child Widget for the tint — child widgets in RelativeLayout
        are correctly positioned relative to the parent, unlike canvas.after."""
        self._rainbow_tint_widget = Widget(
            size=self._card_size, pos=(0, 0), size_hint=(None, None),
        )
        with self._rainbow_tint_widget.canvas:
            self._rainbow_color = Color(1, 1, 1, 0.35)
            self._rainbow_rect = Rectangle(pos=(0, 0), size=self._card_size)
        self.add_widget(self._rainbow_tint_widget)

    # ------------------------------------------------------------------
    # Tick
    # ------------------------------------------------------------------

    def _tick(self, dt: float) -> None:
        self._elapsed += dt
        style = self._style or "opacity_pulse"
        if style == "opacity_pulse":
            self._tick_opacity_pulse()
        elif style == "scroll_opacity":
            self._tick_scroll_opacity()
        elif style == "rainbow_cycle":
            self._tick_rainbow_cycle()

    def _tick_opacity_pulse(self) -> None:
        cycle = BASE_CYCLE_SECONDS / self._speed
        raw = math.sin(self._elapsed * 2 * math.pi / cycle)
        opacity = self._opacity_min + (self._opacity_max - self._opacity_min) * ((raw + 1) / 2)
        self._overlay_img.opacity = opacity

    def _tick_scroll_opacity(self) -> None:
        # Keep stencil and overlay sized to current card_size
        if self._stencil is not None and tuple(self._stencil.size) != tuple(self._card_size):
            pad = SCROLL_RANGE * 2
            self._stencil.size = self._card_size
            self._overlay_img.size = (self._card_size[0] + pad, self._card_size[1] + pad)

        cycle_x = BASE_CYCLE_SECONDS * 1.3 / self._speed
        cycle_y = BASE_CYCLE_SECONDS * 0.9 / self._speed
        x_off = math.sin(self._elapsed * 2 * math.pi / cycle_x) * SCROLL_RANGE
        y_off = math.cos(self._elapsed * 2 * math.pi / cycle_y) * SCROLL_RANGE
        bx = -SCROLL_RANGE
        by_ = -SCROLL_RANGE
        self._overlay_img.pos = (bx + x_off, by_ + y_off)

        cycle_o = BASE_CYCLE_SECONDS / self._speed
        raw = math.sin(self._elapsed * 2 * math.pi / cycle_o)
        opacity = self._opacity_min + (self._opacity_max - self._opacity_min) * ((raw + 1) / 2)
        self._overlay_img.opacity = opacity

    def _tick_rainbow_cycle(self) -> None:
        self._overlay_img.opacity = self._opacity_fixed

        # Size tint to the overlay's rendered bounds (letterboxed for keep_ratio)
        if self._rainbow_rect is not None:
            nw, nh = self._overlay_img.norm_image_size
            if nw > 0 and nh > 0:
                ox = (self._card_size[0] - nw) / 2
                oy = (self._card_size[1] - nh) / 2
                self._rainbow_rect.pos = (ox, oy)
                self._rainbow_rect.size = (nw, nh)
            else:
                self._rainbow_rect.pos = (0, 0)
                self._rainbow_rect.size = self._card_size

        cycle = BASE_CYCLE_SECONDS * 2.5 / self._speed
        hue = (self._elapsed % cycle) / cycle
        r, g, b = _hsv_to_rgb(hue, 0.5, 1.0)

        if self._rainbow_color is not None:
            self._rainbow_color.a = self._opacity_fixed * RAINBOW_TINT_RATIO
            if self._tint_color is not None:
                tr, tg, tb = self._tint_color
                self._rainbow_color.rgb = (r * tr, g * tg, b * tb)
            else:
                self._rainbow_color.rgb = (r, g, b)


def _hsv_to_rgb(h: float, s: float, v: float) -> tuple[float, float, float]:
    """Convert HSV (h:0-1, s:0-1, v:0-1) to RGB (0-1 each)."""
    if s == 0:
        return (v, v, v)
    i = int(h * 6)
    f = h * 6 - i
    p = v * (1 - s)
    q = v * (1 - s * f)
    t = v * (1 - s * (1 - f))
    i = i % 6
    if i == 0: return (v, t, p)
    if i == 1: return (q, v, p)
    if i == 2: return (p, v, t)
    if i == 3: return (p, q, v)
    if i == 4: return (t, p, v)
    return (v, p, q)
