"""button_feedback.py — clear press feedback for every menu button.

When the player presses any button, the button does two things:

  * it squashes to ``PRESS_SCALE`` straight away, and springs back to full
    size with a small overshoot when the player lets go;
  * a pale-gold frame flashes around it and fades out.

Both effects are drawn on the button itself, so the button's own canvas keeps
its normal look and nothing is covered up.

Use this only in the menus.  The in-game play field is skipped through
``SKIP_SCREENS``.

Usage
-----
Call ``ButtonPressFeedback.initialize()`` once, after the root widget tree
exists.  ``main.py`` does this next to ``ClickEffectManager.initialize()``.
"""

from __future__ import annotations

import time

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line, PopMatrix, PushMatrix, Scale
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.button import Button
from kivy.uix.screenmanager import Screen

# ---------------------------------------------------------------------------
# Tuning — change these to make the feedback stronger or weaker
# ---------------------------------------------------------------------------

PRESS_SCALE = 0.93        # how far the button squashes while it is held
RELEASE_TIME = 0.20       # seconds for the spring back to full size
HOLD_LIMIT = 0.9          # spring back anyway if the release is never seen

FLASH_TIME = 0.24         # seconds for the frame flash
FLASH_ALPHA = 0.9         # starting alpha of the frame
FLASH_COLOR = (1.0, 0.95, 0.72)   # pale gold
FLASH_WIDTH = dp(2.5)
FLASH_GROW = dp(5)        # how far the frame expands while it fades
FLASH_RADIUS = dp(10)
MAX_FLASHES = 6           # keep at most this many frames at the same time

# Screens that must keep their current look (in-game).
SKIP_SCREENS = {"cardgame"}

_TICK = 1.0 / 60.0


def _ease_out_back(u: float) -> float:
    """Ease-out with a small overshoot, so the button springs past full size."""
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * (u - 1.0) ** 3 + c1 * (u - 1.0) ** 2


class ButtonPressFeedback:
    """Global listener that adds press feedback to menu buttons."""

    _instance: "ButtonPressFeedback | None" = None

    def __init__(self) -> None:
        # widget -> {"t", "touch", "pressed", "phase"}
        self._animations: dict = {}
        self._flashes: list[dict] = []
        self._clock = None

        Window.bind(on_touch_down=self._on_touch_down,
                    on_touch_up=self._on_touch_up)

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------

    @classmethod
    def initialize(cls) -> "ButtonPressFeedback":
        """Create the singleton (safe to call more than once)."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    # ------------------------------------------------------------------
    # Touch handling
    # ------------------------------------------------------------------

    def _on_touch_down(self, _window, touch) -> None:
        if getattr(touch, "is_mouse_scrolling", False):
            return
        widget = self._hit(self._window_widgets(), touch.pos)
        if widget is None or self._inside_skipped_screen(widget):
            return
        self._press(widget, touch)

    def _on_touch_up(self, _window, touch) -> None:
        for rec in self._animations.values():
            if rec["touch"] is touch and rec["phase"] == "down":
                rec["pressed"] = False
                rec["phase"] = "up"
                rec["t"] = time.monotonic()

    # ------------------------------------------------------------------
    # Finding the pressed button
    # ------------------------------------------------------------------

    @staticmethod
    def _window_widgets():
        """Widgets attached to the window, topmost first.

        ``Window`` is not a widget, so its children are searched directly.
        Kivy keeps ``children`` in reverse draw order: index 0 is on top.
        """
        return list(Window.children)

    def _hit(self, children, pos):
        """Return the topmost button under ``pos``, or None."""
        for child in children:          # index 0 = drawn last = on top
            found = self._hit_widget(child, pos)
            if found is not None:
                return found
        return None

    def _hit_widget(self, widget, pos):
        try:
            if not widget.collide_point(*pos):
                return None
        except Exception:
            return None
        found = self._hit(list(widget.children), pos)
        if found is not None:
            return found
        if self._is_button(widget):
            return widget
        return None

    @staticmethod
    def _is_button(widget) -> bool:
        if not isinstance(widget, (ButtonBehavior, Button)):
            return False
        if widget.disabled:
            return False
        try:
            if widget.opacity < 0.15:
                return False
        except Exception:
            pass
        return True

    @staticmethod
    def _inside_skipped_screen(widget) -> bool:
        """True if the widget sits inside a screen that must stay unchanged.

        The walk is bounded: ``Window`` can report itself as a parent.
        """
        node = widget
        seen = set()
        for _ in range(64):
            if node is None or id(node) in seen:
                return False
            seen.add(id(node))
            if isinstance(node, Screen) and node.name in SKIP_SCREENS:
                return True
            try:
                node = node.parent
            except Exception:
                return False
        return False

    # ------------------------------------------------------------------
    # Press / release
    # ------------------------------------------------------------------

    def _press(self, widget, touch) -> None:
        self._ensure_scale(widget)
        self._set_scale(widget, PRESS_SCALE)
        self._flash(widget)
        self._animations[widget] = {
            "t": time.monotonic(),
            "touch": touch,
            "pressed": True,
            "phase": "down",
        }
        self._start_clock()

    # ------------------------------------------------------------------
    # Squash animation
    # ------------------------------------------------------------------

    def _ensure_scale(self, widget) -> None:
        """Add the push/scale/pop instructions once per widget."""
        if getattr(widget, "_pressfb", None) is not None:
            return
        push = PushMatrix()
        scale = Scale(1.0, 1.0, 1.0,
                      origin=(widget.center_x, widget.center_y, 0))
        pop = PopMatrix()
        # Put the transform first in canvas.before so the whole button —
        # its background, its text and its children — squashes as one piece.
        widget.canvas.before.insert(0, push)
        widget.canvas.before.insert(1, scale)
        widget.canvas.after.add(pop)
        widget._pressfb = {"push": push, "scale": scale, "pop": pop}
        widget.bind(center=self._on_widget_center)

    def _on_widget_center(self, widget, center) -> None:
        rec = getattr(widget, "_pressfb", None)
        if rec is None:
            return
        try:
            rec["scale"].origin = (center[0], center[1], 0)
        except Exception:
            pass

    @staticmethod
    def _set_scale(widget, value: float) -> None:
        rec = getattr(widget, "_pressfb", None)
        if rec is None:
            return
        try:
            rec["scale"].x = value
            rec["scale"].y = value
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Frame flash
    # ------------------------------------------------------------------

    def _flash(self, widget) -> None:
        width, height = widget.width, widget.height
        if width <= 0 or height <= 0:
            return
        x, y = widget.x, widget.y
        with widget.canvas.after:
            color = Color(FLASH_COLOR[0], FLASH_COLOR[1], FLASH_COLOR[2],
                          FLASH_ALPHA)
            line = Line(
                rounded_rectangle=(x, y, width, height, FLASH_RADIUS),
                width=FLASH_WIDTH,
            )
        self._flashes.append({
            "widget": widget,
            "color": color,
            "line": line,
            "rect": (x, y, width, height),
            "t": time.monotonic(),
        })
        # Trim old frames if the player clicks very fast.
        while len(self._flashes) > MAX_FLASHES:
            self._remove_flash(self._flashes[0])

    def _remove_flash(self, flash: dict) -> None:
        canvas = flash["widget"].canvas.after
        for instr in (flash["color"], flash["line"]):
            try:
                canvas.remove(instr)
            except Exception:
                pass
        if flash in self._flashes:
            self._flashes.remove(flash)

    # ------------------------------------------------------------------
    # Clock
    # ------------------------------------------------------------------

    def _start_clock(self) -> None:
        if self._clock is None:
            self._clock = Clock.schedule_interval(self._tick, _TICK)

    def _stop_clock_if_idle(self) -> None:
        if self._clock is not None and not self._animations and not self._flashes:
            try:
                self._clock.cancel()
            except Exception:
                pass
            self._clock = None

    def _tick(self, _dt) -> bool:
        now = time.monotonic()

        # --- squash and spring back ---
        for widget, rec in list(self._animations.items()):
            if rec["phase"] == "down":
                held = now - rec["t"]
                if rec["pressed"] and held < HOLD_LIMIT:
                    continue
                rec["phase"] = "up"
                rec["t"] = now
            u = (now - rec["t"]) / RELEASE_TIME
            if u >= 1.0:
                self._set_scale(widget, 1.0)
                self._animations.pop(widget, None)
                continue
            value = PRESS_SCALE + (1.0 - PRESS_SCALE) * _ease_out_back(u)
            self._set_scale(widget, value)

        # --- frame flash ---
        for flash in list(self._flashes):
            u = (now - flash["t"]) / FLASH_TIME
            if u >= 1.0:
                self._remove_flash(flash)
                continue
            grow = FLASH_GROW * u
            x, y, w, h = flash["rect"]
            try:
                flash["line"].rounded_rectangle = (
                    x - grow, y - grow, w + 2 * grow, h + 2 * grow, FLASH_RADIUS,
                )
                flash["color"].a = FLASH_ALPHA * (1.0 - u) ** 1.5
            except Exception:
                self._remove_flash(flash)

        self._stop_clock_if_idle()
        return True
