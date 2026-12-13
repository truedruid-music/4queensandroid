"""Full-screen loading screen shown while assets are preloaded at startup.

Displays the background image from ``bg_art/loading_screen_bg.png``, a styled
ProgressBar, an animated "Loading…" text with cycling ellipses, and a detail
label that shows the current loading step (e.g. "Card art 45 / 135").

The screen is intentionally minimal — it only *displays* progress.  The actual
work is driven by ``main.py`` via ``Clock`` callbacks that update the screen's
properties between batches.
"""

import os

from kivy.clock import Clock
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.progressbar import ProgressBar
from kivy.uix.screenmanager import Screen

from game.ui.layout_config import UI_FONTS
import game_assets

# ---------------------------------------------------------------------------
# Layout constants
# ---------------------------------------------------------------------------
_BG_IMAGE = game_assets.bg_art_path("loading_screen_bg.png")
_SAGES_LOGO_IMAGE = game_assets.card_art_path("flats/pngs/SagesLogo.png")

_ELLIPSES_CYCLE = ["", ".", "..", "...", "...."]
_ELLIPSES_INTERVAL = 0.40  # seconds between ellipsis ticks

# Colours matching the game's dark-blue / purple aesthetic.
_BAR_BG_RGBA = (0.12, 0.14, 0.22, 0.85)
_BAR_FG_RGBA = (0.30, 0.55, 0.75, 1.0)
_TEXT_COLOR = (0.92, 0.91, 0.89, 1.0)
_DETAIL_COLOR = (0.70, 0.74, 0.82, 1.0)


class LoadingScreen(Screen):
    """Splash / loading screen shown during asset preloading.

    Usage from ``main.py``::

        ls = LoadingScreen()
        sm.add_widget(ls)          # show it first

        # Then drive loading via Clock.schedule_once …
        # Update ls.progress_bar.value, ls.detail_label.text, etc.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._ellipsis_idx = 0
        self._ellipsis_event = None

        root = FloatLayout()

        # --- Background image (fills the whole window) ---
        bg = Image(
            source=_BG_IMAGE,
            allow_stretch=True,
            keep_ratio=False,
            size_hint=(1, 1),
            pos_hint={"x": 0, "y": 0},
        )
        root.add_widget(bg)

        # --- Sages logo (front and center) ---
        sages_logo = Image(
            source=_SAGES_LOGO_IMAGE,
            allow_stretch=True,
            keep_ratio=True,
            size_hint=(0.32, 0.48),
            pos_hint={"center_x": 0.5, "center_y": 0.58},
        )
        root.add_widget(sages_logo)

        # --- Semi-transparent backdrop behind the progress area ---
        backdrop = FloatLayout(
            size_hint=(0.50, 0.22),
            pos_hint={"center_x": 0.5, "center_y": 0.18},
        )
        with backdrop.canvas.before:
            from kivy.graphics import Color, RoundedRectangle
            self._backdrop_color = Color(*_BAR_BG_RGBA)
            self._backdrop_rect = RoundedRectangle(
                pos=backdrop.pos,
                size=backdrop.size,
                radius=[12],
            )
        backdrop.bind(
            pos=lambda _i, _v: setattr(self._backdrop_rect, "pos", _i.pos),
            size=lambda _i, _v: setattr(self._backdrop_rect, "size", _i.size),
        )
        root.add_widget(backdrop)

        # --- "Loading…" label with animated ellipses ---
        self._loading_label = Label(
            text="Loading",
            font_name=UI_FONTS["body_bold"],
            font_size="32sp",
            color=_TEXT_COLOR,
            size_hint=(0.50, 0.06),
            pos_hint={"center_x": 0.5, "center_y": 0.27},
            halign="center",
            valign="middle",
        )
        root.add_widget(self._loading_label)

        # --- Progress bar ---
        self.progress_bar = ProgressBar(
            max=100,
            value=0,
            size_hint=(0.42, None),
            height=28,
            pos_hint={"center_x": 0.5, "center_y": 0.19},
        )
        # Custom styling: clear the default canvas and draw both bg + fg ourselves.
        self.progress_bar.canvas.clear()
        with self.progress_bar.canvas:
            from kivy.graphics import Color as GColor, RoundedRectangle as GRRect
            # Background track
            self._bar_bg_color = GColor(0.18, 0.20, 0.28, 0.90)
            self._bar_bg_rect = GRRect(
                pos=self.progress_bar.pos,
                size=self.progress_bar.size,
                radius=[6],
            )
            # Foreground fill
            self._bar_fg_color = GColor(*_BAR_FG_RGBA)
            self._bar_fg_rect = GRRect(
                pos=self.progress_bar.pos,
                size=(0, self.progress_bar.height),
                radius=[6],
            )
        self.progress_bar.bind(
            pos=self._reposition_bar_fg,
            size=self._reposition_bar_fg,
            value_normalized=self._update_bar_canvas,
        )
        root.add_widget(self.progress_bar)

        # --- Detail label ("Card art 45 / 135") ---
        self.detail_label = Label(
            text="Preparing…",
            font_name=UI_FONTS["body"],
            font_size="18sp",
            color=_DETAIL_COLOR,
            size_hint=(0.50, 0.05),
            pos_hint={"center_x": 0.5, "center_y": 0.13},
            halign="center",
            valign="middle",
        )
        root.add_widget(self.detail_label)

        self.add_widget(root)

    # ------------------------------------------------------------------
    # Ellipsis animation
    # ------------------------------------------------------------------

    def on_enter(self, *args):
        """Start the ellipsis cycling animation when the screen is shown."""
        self._ellipsis_idx = 0
        self._ellipsis_event = Clock.schedule_interval(
            self._tick_ellipsis, _ELLIPSES_INTERVAL
        )

    def on_leave(self, *args):
        """Stop the ellipsis animation when transitioning away."""
        if self._ellipsis_event is not None:
            self._ellipsis_event.cancel()
            self._ellipsis_event = None

    def _tick_ellipsis(self, _dt):
        self._ellipsis_idx = (self._ellipsis_idx + 1) % len(_ELLIPSES_CYCLE)
        dots = _ELLIPSES_CYCLE[self._ellipsis_idx]
        self._loading_label.text = f"Loading{dots}"

    # ------------------------------------------------------------------
    # ProgressBar custom foreground (the default Kivy bar is very plain)
    # ------------------------------------------------------------------

    def _update_bar_canvas(self, _instance, _value_normalized):
        self._reposition_bar_fg()

    def _reposition_bar_fg(self, *_args):
        pb = self.progress_bar
        # Keep background track in sync with widget geometry
        self._bar_bg_rect.pos = pb.pos
        self._bar_bg_rect.size = pb.size
        vn = pb.value_normalized
        if vn <= 0:
            self._bar_fg_rect.size = (0, pb.height)
            self._bar_fg_rect.pos = pb.pos
            return
        full_w = pb.width * vn
        self._bar_fg_rect.pos = pb.pos
        self._bar_fg_rect.size = (full_w, pb.height)
