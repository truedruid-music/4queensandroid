"""Canvas sparks, pulses and sheet motion for the Android UI.

No extra library: every effect is plain Kivy shapes moved by one Clock
interval and cleared when faded. Small enough for a 2020 phone.

    overlay = BurstOverlay()
    overlay.burst((x, y), rarity="S+")
    overlay.burst((x, y), colours=mana_palette(["WHITE", "BLUE"]), count=16)

An overlay holds at most ``MAX_PARTICLES`` sparks at once, so a busy fight or
many quick taps cannot flood a weak phone.
"""

from __future__ import annotations

import math
import random

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse
from kivy.metrics import dp
from kivy.uix.widget import Widget

from app import theme

LIFESPAN = 1.15
FADE_START = 0.35          # share of LIFESPAN at full brightness
GRAVITY = -dp(210)         # dp per second squared
COUNTS = {"S": 28, "S+": 46}
MAX_PARTICLES = 120        # the cap for one overlay, for weak phones
MAX_STEP = 1 / 20          # longest step one tick may take, so a stall cannot skip a burst

GOLD = (1.0, 0.84, 0.36)
PALE = (1.0, 0.97, 0.84)
ROSE = (1.0, 0.56, 0.78)
BLUE = (0.45, 0.78, 1.0)

PALETTES = {
    "S": (GOLD, PALE, BLUE),
    "S+": (GOLD, PALE, ROSE, GOLD),
}


def mana_palette(names) -> list[tuple[float, float, float]]:
    """Spark colours for mana names: each bright colour and a lighter tint."""
    palette: list[tuple[float, float, float]] = []
    for name in names or ():
        colour = theme.mana_colour(name)
        r, g, b = float(colour[0]), float(colour[1]), float(colour[2])
        if 0.299 * r + 0.587 * g + 0.114 * b < 0.32:
            # Black is too dark on the board: lift it to a pale grey.
            r, g, b = (c + (1.0 - c) * 0.72 for c in (r, g, b))
        palette.append((r, g, b))
        palette.append((r + (1.0 - r) * 0.6, g + (1.0 - g) * 0.6,
                        b + (1.0 - b) * 0.6))
    return palette


class BurstOverlay(Widget):
    """A stretch of screen that draws bursts of sparks over whatever is there."""

    def __init__(self, **kwargs):
        kwargs.setdefault("size_hint", (None, None))
        super().__init__(**kwargs)
        self._particles = []
        self._elapsed = 0.0
        self._life = LIFESPAN
        self._event = None

    def burst(self, center, rarity="S", *, colours=None, count=None, life=None,
              gravity=None, upward=None, speed=None, clear=True) -> None:
        """Throw a ring of sparks out from ``center``.

        Canvas instructions use the parent's coordinate space, as everywhere in
        Kivy, so pass ``widget.center`` for the middle of this widget.

        ``colours`` swaps the rarity palette for an RGB tuple list. ``clear``
        starts a fresh burst; pass ``False`` to add another colour to the same
        burst in the same frame.
        """
        if clear:
            self.stop()
        rarity = str(rarity or "S").upper()
        palette = [tuple(colour[:3]) for colour in (colours or [])
                   if colour] or list(PALETTES.get(rarity, PALETTES["S"]))
        if count is None:
            count = COUNTS.get(rarity, COUNTS["S"])
        count = min(int(max(0, count)), MAX_PARTICLES - len(self._particles))
        if count <= 0:
            return
        life = float(life or LIFESPAN)
        if clear or self._event is None:
            self._elapsed = 0.0
            self._life = life
        else:
            self._life = max(self._life, life)
        cx, cy = center
        speed = speed or (dp(90), dp(280))
        upward = dp(40) if upward is None else upward
        gravity = GRAVITY if gravity is None else gravity
        with self.canvas:
            for _ in range(count):
                tint = random.choice(palette)
                angle = random.uniform(0, 2 * math.pi)
                pace = random.uniform(speed[0], speed[1])
                vx = math.cos(angle) * pace
                # A small upward kick: sparks fall back under gravity.
                vy = math.sin(angle) * pace + upward
                size = random.uniform(dp(3), dp(7))
                colour = Color(tint[0], tint[1], tint[2], 1.0)
                shape = Ellipse(pos=(cx - size / 2, cy - size / 2),
                                size=(size, size))
                self._particles.append({
                    "colour": colour,
                    "shape": shape,
                    "tint": tint,
                    "vx": vx,
                    "vy": vy,
                    "gravity": gravity,
                    "size": size,
                    "x": cx,
                    "y": cy,
                })
        if self._event is None:
            self._elapsed = 0.0
            self._event = Clock.schedule_interval(self._tick, 1 / 60)

    def _tick(self, dt) -> None:
        # The first tick after a slow frame can carry the whole stall as its
        # step. Left alone, the sparks jump out and fade, or the life ends at
        # once and nothing shows. Cap the step so the burst always plays out.
        dt = min(max(0.0, float(dt)), MAX_STEP)
        self._elapsed += dt
        if self._elapsed >= self._life:
            self.stop()
            return
        fade_from = self._life * FADE_START
        if self._elapsed <= fade_from:
            alpha = 1.0
        else:
            alpha = max(0.0, 1.0 - (self._elapsed - fade_from)
                        / max(0.01, self._life - fade_from))
        for p in self._particles:
            p["vy"] += p["gravity"] * dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            size = p["size"]
            p["shape"].pos = (p["x"] - size / 2, p["y"] - size / 2)
            tint = p["tint"]
            p["colour"].rgba = (tint[0], tint[1], tint[2], alpha)

    def stop(self) -> None:
        """Cancel the tick and clear every spark at once."""
        if self._event is not None:
            self._event.cancel()
            self._event = None
        if self._particles:
            self._particles = []
            self.canvas.clear()


def pulse(widget, duration: float = 0.26, low: float = 0.35) -> None:
    """Dip a widget's opacity and bring it back, so a change catches the eye."""
    if widget is None:
        return
    try:
        Animation.cancel_all(widget, "opacity")
        widget.opacity = low
        Animation(opacity=1.0, d=duration, t="out_quad").start(widget)
    except Exception:
        pass


def slide_in(widget, duration: float = 0.16, lift: float | None = None) -> None:
    """Bring a sheet up into place with a fast fade."""
    if widget is None:
        return
    try:
        Animation.cancel_all(widget, "y", "opacity")
        target_y = widget.y
        widget.opacity = 0
        widget.y = target_y - (dp(44) if lift is None else lift)
        Animation(y=target_y, opacity=1.0, d=duration,
                  t="out_cubic").start(widget)
    except Exception:
        try:
            widget.opacity = 1
        except Exception:
            pass
