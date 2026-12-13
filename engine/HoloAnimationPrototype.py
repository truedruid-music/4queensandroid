"""
HoloAnimationPrototype.py -- Standalone prototype of 3 holographic overlay
animation styles for cards.

Run this file directly to see one card at a time with style toggle buttons:
    python HoloAnimationPrototype.py

Each style wraps a card image with a translucent holographic overlay PNG
and applies a different animation pattern:
  1. opacity_pulse  -- overlay fades in/out like breathing
  2. scroll_opacity -- overlay drifts diagonally while pulsing opacity
  3. rainbow_cycle -- a colour-shifting tint cycles through the rainbow

Toggle buttons let you switch between styles (only one active at a time).
Speed controls at the bottom adjust the animation rate.

REQUIRES:
  * card_art/holofx/Holo1.png (or Holo2-4.png) -- holographic overlay PNG
  * card_art/cardback.png or any card art -- base card image
"""

import math
import os
import sys

# Ensure the project root is on sys.path so imports work
_project_root = os.path.dirname(os.path.abspath(__file__))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.uix.relativelayout import RelativeLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.slider import Slider
from kivy.uix.stencilview import StencilView
from kivy.uix.widget import Widget
from kivy.core.window import Window
import game_assets

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Which holo overlay PNG to use (Holo1-Holo4)
HOLO_OVERLAY_PATH = game_assets.card_art_path(os.path.join("holofx", "Holo1.png"))

# Base card image (use cardback as fallback since it is guaranteed to exist)
CARD_IMAGE_PATH = game_assets.card_art_path("cardback.png")
# Try to use an actual card art if it exists
_alt_card = game_assets.card_art_path("card_001.png")
if os.path.exists(_alt_card):
    CARD_IMAGE_PATH = _alt_card

# Default animation parameters
DEFAULT_SPEED = 1.0           # speed multiplier: 0.25-3.0
OPACITY_MIN_DEFAULT = 0.35    # default lowest overlay opacity during pulse
OPACITY_MAX_DEFAULT = 0.60    # default highest overlay opacity during pulse
OPACITY_FIXED_DEFAULT = 0.50  # default fixed opacity for rainbow_cycle
BASE_CYCLE_SECONDS = 3.0      # base cycle duration at speed=1.0
SCROLL_RANGE = 3              # pixels of drift in each axis for scroll_opacity
RAINBOW_TINT_RATIO = 0.7      # rainbow tint alpha = opacity_fixed * this

# Style metadata
STYLE_KEYS = ["opacity_pulse", "scroll_opacity", "rainbow_cycle"]
STYLE_LABELS = ["Opacity Pulse", "Scroll + Opacity", "Rainbow Cycle"]
STYLE_DESCS = [
    "Overlay fades in/out like breathing.\nSmooth sinusoidal cycle.",
    "Overlay drifts diagonally while pulsing.\nLissajous figure-8 drift.",
    "Overlay at fixed opacity +\nrainbow hue-shifting colour tint.",
]

# Button colours
BTN_INACTIVE = (0.18, 0.18, 0.28, 0.85)
BTN_ACTIVE = (0.32, 0.45, 0.65, 0.95)
BTN_HOVER = (0.24, 0.24, 0.38, 0.9)


# ---------------------------------------------------------------------------
# HoloOverlayWidget -- Animates a holographic overlay on top of a card image.
# ---------------------------------------------------------------------------

class HoloOverlayWidget(RelativeLayout):
    """Wraps a card Image with a holographic overlay PNG.

    The overlay is always rendered at the same pixel size as the card.
    For ``scroll_opacity``, the overlay is slightly padded and clipped
    via a StencilView so the drift never exposes card edges.
    """

    def __init__(
        self,
        card_source: str,
        overlay_source: str,
        animation_style: str = "opacity_pulse",
        speed: float = 1.0,
        card_size: tuple = (250, 350),
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self.size_hint = (None, None)
        self.size = card_size

        self._style: str | None = None
        self._speed = self._clamp_speed(speed)
        self._elapsed = 0.0
        self._card_size = card_size

        # Adjustable opacity parameters (live-slider-controlled)
        self._opacity_min = OPACITY_MIN_DEFAULT
        self._opacity_max = OPACITY_MAX_DEFAULT
        self._opacity_fixed = OPACITY_FIXED_DEFAULT

        # Rainbow tint widget (child Widget, not canvas.after)
        self._rainbow_tint_widget: Widget | None = None
        self._rainbow_rect: Rectangle | None = None
        self._rainbow_color: Color | None = None

        # User RGB tint applied to rainbow cycle (optional, None = no tint)
        self._tint_color: tuple[float, float, float] | None = None

        # StencilView + overlay for scroll_opacity (created lazily)
        self._stencil: StencilView | None = None

        # ---- Base card image ----
        self._card_img = Image(
            source=card_source,
            size=card_size,
            size_hint=(None, None),
            pos=(0, 0),
            allow_stretch=True,
            keep_ratio=True,
        )
        self.add_widget(self._card_img)

        # ---- Holo overlay image (same size as card) ----
        self._overlay_img = Image(
            source=overlay_source,
            size=card_size,
            size_hint=(None, None),
            pos=(0, 0),
            allow_stretch=True,
            keep_ratio=True,
            opacity=0.0,
        )
        self.add_widget(self._overlay_img)

        # Apply the initial style
        self.set_style(animation_style)

        # Start animation clock
        self._clock = Clock.schedule_interval(self._tick, 1 / 60.0)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def style(self) -> str:
        return self._style or "opacity_pulse"

    @property
    def speed(self) -> float:
        return self._speed

    @speed.setter
    def speed(self, value: float) -> None:
        self._speed = self._clamp_speed(value)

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

    def set_style(self, style: str) -> None:
        """Switch animation style at runtime."""
        if style == self._style:
            return

        # ---- Tear down previous style's extra widgets ----
        self._teardown_style()

        # ---- Reset overlay to default (same size as card, no clip) ----
        self._overlay_img.size = self._card_size
        self._overlay_img.pos = (0, 0)

        # ---- Set up new style ----
        if style == "scroll_opacity":
            self._setup_scroll_opacity()
        elif style == "rainbow_cycle":
            self._setup_rainbow_cycle()

        self._style = style

    def cleanup(self) -> None:
        """Stop the animation clock. Call when removing from widget tree."""
        if self._clock is not None:
            self._clock.cancel()
            self._clock = None

    # ------------------------------------------------------------------
    # Style setup / teardown
    # ------------------------------------------------------------------

    def _teardown_style(self) -> None:
        """Remove extra widgets / canvas instructions from current style."""
        # Remove StencilView (scroll_opacity) and reparent overlay back to self
        if self._stencil is not None:
            # Reparent overlay from StencilView back to self first
            if self._overlay_img.parent is self._stencil:
                self._stencil.remove_widget(self._overlay_img)
                self.add_widget(self._overlay_img)
            if self._stencil in self.children:
                self.remove_widget(self._stencil)
            self._stencil = None

        # Remove rainbow tint widget (rainbow_cycle)
        if self._rainbow_tint_widget is not None:
            if self._rainbow_tint_widget in self.children:
                self.remove_widget(self._rainbow_tint_widget)
            self._rainbow_tint_widget = None
            self._rainbow_color = None
            self._rainbow_rect = None

    def _setup_scroll_opacity(self) -> None:
        """Pad overlay and wrap in StencilView so drift stays clipped."""
        pad = SCROLL_RANGE * 2
        self._overlay_img.size = (self._card_size[0] + pad,
                                  self._card_size[1] + pad)
        self._overlay_img.pos = (-SCROLL_RANGE, -SCROLL_RANGE)

        # Remove overlay from direct children...
        self.remove_widget(self._overlay_img)

        # ...and reparent it inside a StencilView that clips to card bounds
        self._stencil = StencilView(
            size=self._card_size,
            size_hint=(None, None),
            pos=(0, 0),
        )
        self._stencil.add_widget(self._overlay_img)
        self.add_widget(self._stencil)

    def _setup_rainbow_cycle(self) -> None:
        """Create a child Widget for the tint — child widgets in RelativeLayout
        are correctly positioned relative to the parent, unlike canvas.after."""
        self._rainbow_tint_widget = Widget(size=self._card_size, pos=(0, 0), size_hint=(None, None))
        with self._rainbow_tint_widget.canvas:
            self._rainbow_color = Color(1, 1, 1, 0.35)
            self._rainbow_rect = Rectangle(pos=(0, 0), size=self._card_size)
        # Add as a child so it renders on top of the overlay
        self.add_widget(self._rainbow_tint_widget)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _clamp_speed(value: float) -> float:
        return max(0.25, min(3.0, float(value)))

    @staticmethod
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

    # ------------------------------------------------------------------
    # Animation tick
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
        """Overlay fades in/out in a smooth sinusoidal wave."""
        cycle = BASE_CYCLE_SECONDS / self._speed
        raw = math.sin(self._elapsed * 2 * math.pi / cycle)
        opacity = self._opacity_min + (self._opacity_max - self._opacity_min) * ((raw + 1) / 2)
        self._overlay_img.opacity = opacity

    def _tick_scroll_opacity(self) -> None:
        """Overlay drifts diagonally while opacity pulses.

        The overlay is padded and clipped by a StencilView so no card
        edges are ever exposed.  Offset stays within [-R, +R] from the
        base position of (-R, -R), keeping the overlay in the padded zone.
        """
        cycle_x = BASE_CYCLE_SECONDS * 1.3 / self._speed
        cycle_y = BASE_CYCLE_SECONDS * 0.9 / self._speed
        x_off = math.sin(self._elapsed * 2 * math.pi / cycle_x) * SCROLL_RANGE
        y_off = math.cos(self._elapsed * 2 * math.pi / cycle_y) * SCROLL_RANGE

        bx = -SCROLL_RANGE
        by_ = -SCROLL_RANGE
        self._overlay_img.pos = (bx + x_off, by_ + y_off)

        # Opacity pulse (same pattern as opacity_pulse)
        cycle_o = BASE_CYCLE_SECONDS / self._speed
        raw = math.sin(self._elapsed * 2 * math.pi / cycle_o)
        opacity = self._opacity_min + (self._opacity_max - self._opacity_min) * ((raw + 1) / 2)
        self._overlay_img.opacity = opacity

    def _tick_rainbow_cycle(self) -> None:
        """Overlay at fixed opacity; rainbow hue cycles on top.

        The tint rectangle covers the full widget area at (0,0) in local
        coords (RelativeLayout applies the transform).  Both overlay
        opacity and tint alpha track the opacity_fixed slider.
        """
        self._overlay_img.opacity = self._opacity_fixed

        # Size tint to the overlay's rendered bounds (letterboxed for keep_ratio)
        if self._rainbow_rect is not None:
            nw, nh = self._overlay_img.norm_image_size
            if nw > 0 and nh > 0:
                # Center the tint rectangle on the letterboxed image
                ox = (self._card_size[0] - nw) / 2
                oy = (self._card_size[1] - nh) / 2
                self._rainbow_rect.pos = (ox, oy)
                self._rainbow_rect.size = (nw, nh)
            else:
                # Fallback: full widget size (texture not loaded yet)
                self._rainbow_rect.pos = (0, 0)
                self._rainbow_rect.size = self._card_size

        # Tint alpha tracks the slider proportionally
        cycle = BASE_CYCLE_SECONDS * 2.5 / self._speed
        hue = (self._elapsed % cycle) / cycle  # 0.0 -> 1.0
        r, g, b = self._hsv_to_rgb(hue, 0.5, 1.0)

        if self._rainbow_color is not None:
            self._rainbow_color.a = self._opacity_fixed * RAINBOW_TINT_RATIO
            # Apply user RGB tint on top of rainbow hue
            if self._tint_color is not None:
                tr, tg, tb = self._tint_color
                self._rainbow_color.rgb = (r * tr, g * tg, b * tb)
            else:
                self._rainbow_color.rgb = (r, g, b)


# ---------------------------------------------------------------------------
# Demo App -- Single card with style toggle buttons + speed controls
# ---------------------------------------------------------------------------

class HoloPrototypeApp(App):
    """Standalone Kivy app for testing holographic animation styles."""

    def build(self):
        Window.clearcolor = (0.08, 0.08, 0.12, 1)  # dark background
        card_size = (250, 350)

        root = BoxLayout(orientation="vertical", padding=20, spacing=12)

        # ---- Header ----
        header = Label(
            text="Holographic Animation Prototype",
            font_size="32sp",
            size_hint_y=0.07,
            color=(1, 0.9, 0.7, 1),
            bold=True,
        )
        root.add_widget(header)

        # ---- Card area (centered) ----
        card_area = FloatLayout(size_hint_y=0.38)
        self._holo_widget = HoloOverlayWidget(
            card_source=CARD_IMAGE_PATH,
            overlay_source=HOLO_OVERLAY_PATH,
            animation_style="opacity_pulse",
            speed=DEFAULT_SPEED,
            card_size=card_size,
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )
        card_area.add_widget(self._holo_widget)
        root.add_widget(card_area)

        # ---- Style label ----
        self._style_label = Label(
            text="Style: Opacity Pulse",
            font_size="18sp",
            size_hint_y=0.05,
            color=(0.85, 0.82, 0.78, 1),
        )
        root.add_widget(self._style_label)

        # ---- Style toggle buttons (only one active at a time) ----
        btn_row = BoxLayout(
            orientation="horizontal",
            spacing=10,
            size_hint_y=0.07,
            size_hint_x=0.85,
            pos_hint={"center_x": 0.5},
        )
        self._style_buttons: list[Button] = []
        for key, label_text in zip(STYLE_KEYS, STYLE_LABELS):
            btn = Button(
                text=label_text,
                font_size="14sp",
                background_normal="",
                background_color=BTN_INACTIVE,
                color=(0.9, 0.88, 0.85, 1),
            )
            btn.bind(on_release=lambda _, k=key: self._on_style_change(k))
            self._style_buttons.append(btn)
            btn_row.add_widget(btn)
        # Highlight the default active button
        self._style_buttons[0].background_color = BTN_ACTIVE
        root.add_widget(btn_row)

        # ---- Style description ----
        self._desc_label = Label(
            text=STYLE_DESCS[0],
            font_size="13sp",
            size_hint_y=0.08,
            color=(0.55, 0.55, 0.6, 1),
            halign="center",
            valign="top",
        )
        self._desc_label.bind(
            size=lambda inst, val: setattr(inst, "text_size", (val[0], None))
        )
        root.add_widget(self._desc_label)

        # ---- Opacity controls (pulse styles: min/max; rainbow: single) ----
        self._pulse_opacity_box = BoxLayout(
            orientation="vertical", spacing=2, size_hint_y=0.10,
            size_hint_x=0.8, pos_hint={"center_x": 0.5},
        )
        pulse_row = BoxLayout(orientation="horizontal", spacing=15)
        # Min slider
        min_col = BoxLayout(orientation="vertical", spacing=1)
        self._opacity_min_label = Label(
            text=f"Min: {OPACITY_MIN_DEFAULT:.2f}", font_size="13sp",
            size_hint_y=0.35, color=(0.8, 0.8, 0.85, 1),
        )
        min_slider = Slider(
            min=0.0, max=1.0, value=OPACITY_MIN_DEFAULT, step=0.01,
            size_hint_y=0.65,
        )
        min_slider.bind(value=lambda _, v: self._on_opacity_min_change(v))
        min_col.add_widget(self._opacity_min_label)
        min_col.add_widget(min_slider)
        pulse_row.add_widget(min_col)
        # Max slider
        max_col = BoxLayout(orientation="vertical", spacing=1)
        self._opacity_max_label = Label(
            text=f"Max: {OPACITY_MAX_DEFAULT:.2f}", font_size="13sp",
            size_hint_y=0.35, color=(0.8, 0.8, 0.85, 1),
        )
        max_slider = Slider(
            min=0.0, max=1.0, value=OPACITY_MAX_DEFAULT, step=0.01,
            size_hint_y=0.65,
        )
        max_slider.bind(value=lambda _, v: self._on_opacity_max_change(v))
        max_col.add_widget(self._opacity_max_label)
        max_col.add_widget(max_slider)
        pulse_row.add_widget(max_col)
        self._pulse_opacity_box.add_widget(pulse_row)
        root.add_widget(self._pulse_opacity_box)

        # Rainbow opacity box (hidden by default)
        self._rainbow_opacity_box = BoxLayout(
            orientation="vertical", spacing=2, size_hint_y=0.10,
            size_hint_x=0.8, pos_hint={"center_x": 0.5},
            opacity=0, disabled=True,
        )
        self._opacity_fixed_label = Label(
            text=f"Opacity: {OPACITY_FIXED_DEFAULT:.2f}", font_size="13sp",
            size_hint_y=0.35, color=(0.8, 0.8, 0.85, 1),
        )
        fixed_slider = Slider(
            min=0.0, max=1.0, value=OPACITY_FIXED_DEFAULT, step=0.01,
            size_hint_y=0.65,
        )
        fixed_slider.bind(value=lambda _, v: self._on_opacity_fixed_change(v))
        self._rainbow_opacity_box.add_widget(self._opacity_fixed_label)
        self._rainbow_opacity_box.add_widget(fixed_slider)
        root.add_widget(self._rainbow_opacity_box)

        # ---- Speed control ----
        self._speed_label = Label(
            text="Speed: 1.00x",
            font_size="16sp",
            size_hint_y=0.05,
            color=(1, 0.85, 0.6, 1),
        )
        root.add_widget(self._speed_label)

        speed_slider = Slider(
            min=0.25,
            max=3.0,
            value=DEFAULT_SPEED,
            step=0.01,
            size_hint_x=0.8,
            size_hint_y=0.05,
            pos_hint={"center_x": 0.5},
        )
        speed_slider.bind(value=lambda _, v: self._on_speed_change(v))
        root.add_widget(speed_slider)

        hint = Label(
            text="0.25x (slow)  <--  drag  -->  3.0x (fast)",
            font_size="12sp",
            size_hint_y=0.03,
            color=(0.5, 0.5, 0.55, 1),
        )
        root.add_widget(hint)

        # ---- Overlay switcher label ----
        self._overlay_label = Label(
            text=f"Overlay: {os.path.basename(HOLO_OVERLAY_PATH)}",
            font_size="14sp",
            size_hint_y=0.03,
            color=(0.7, 0.7, 0.75, 1),
        )
        root.add_widget(self._overlay_label)

        # ---- Overlay selector buttons ----
        ov_btns = BoxLayout(
            orientation="horizontal",
            spacing=10,
            size_hint_y=0.06,
            size_hint_x=0.85,
            pos_hint={"center_x": 0.5},
        )
        for i in range(1, 5):
            ov_path = game_assets.card_art_path(os.path.join("holofx", f"Holo{i}.png"))
            exists = "OK" if os.path.exists(ov_path) else "MISSING"
            btn = Button(
                text=f"Holo{i} [{exists}]",
                font_size="13sp",
                background_normal="",
                background_color=(
                    (0.22, 0.22, 0.35, 0.9)
                    if os.path.exists(ov_path)
                    else (0.15, 0.15, 0.2, 0.5)
                ),
                color=(0.85, 0.83, 0.8, 1),
            )
            btn.bind(on_release=lambda _, p=ov_path: self._on_overlay_change(p))
            ov_btns.add_widget(btn)
        root.add_widget(ov_btns)

        return root

    # ------------------------------------------------------------------
    # Callbacks
    # ------------------------------------------------------------------

    def _on_style_change(self, style_key: str) -> None:
        """Switch animation style and update button highlights."""
        self._holo_widget.set_style(style_key)

        idx = STYLE_KEYS.index(style_key)
        self._style_label.text = f"Style: {STYLE_LABELS[idx]}"
        self._desc_label.text = STYLE_DESCS[idx]

        # Update button colours
        for i, btn in enumerate(self._style_buttons):
            btn.background_color = BTN_ACTIVE if i == idx else BTN_INACTIVE

        # Show/hide the appropriate opacity controls
        if style_key == "rainbow_cycle":
            self._pulse_opacity_box.opacity = 0
            self._pulse_opacity_box.disabled = True
            self._rainbow_opacity_box.opacity = 1
            self._rainbow_opacity_box.disabled = False
        else:
            self._pulse_opacity_box.opacity = 1
            self._pulse_opacity_box.disabled = False
            self._rainbow_opacity_box.opacity = 0
            self._rainbow_opacity_box.disabled = True

    def _on_opacity_min_change(self, value: float) -> None:
        self._holo_widget.opacity_min = value
        self._opacity_min_label.text = f"Min: {value:.2f}"

    def _on_opacity_max_change(self, value: float) -> None:
        self._holo_widget.opacity_max = value
        self._opacity_max_label.text = f"Max: {value:.2f}"

    def _on_opacity_fixed_change(self, value: float) -> None:
        self._holo_widget.opacity_fixed = value
        self._opacity_fixed_label.text = f"Opacity: {value:.2f}"

    def _on_speed_change(self, value: float) -> None:
        self._holo_widget.speed = value
        self._speed_label.text = f"Speed: {value:.2f}x"

    def _on_overlay_change(self, path: str) -> None:
        """Swap the overlay PNG on the card."""
        if not os.path.exists(path):
            print(f"[HoloPrototype] Overlay not found: {path}")
            return
        self._holo_widget._overlay_img.source = path
        self._holo_widget._overlay_img.reload()
        self._overlay_label.text = f"Overlay: {os.path.basename(path)}"

    def on_stop(self) -> None:
        """Clean up animation clock."""
        self._holo_widget.cleanup()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    HoloPrototypeApp().run()
