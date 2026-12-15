"""Celebration sparks drawn with Kivy canvas instructions.

No extra library: the desktop click effect is also plain Kivy shapes, so a
burst here is a few small ellipses moved by one Clock interval and cleared
when faded. Small enough for a 2020 phone.

    overlay = BurstOverlay()
    overlay.burst((x, y), rarity="S+")
"""

from __future__ import annotations

import math
import random

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse
from kivy.metrics import dp
from kivy.uix.widget import Widget

LIFESPAN = 1.15
FADE_START = 0.35          # share of LIFESPAN at full brightness
GRAVITY = -dp(210)         # dp per second squared
COUNTS = {"S": 28, "S+": 46}

GOLD = (1.0, 0.84, 0.36)
PALE = (1.0, 0.97, 0.84)
ROSE = (1.0, 0.56, 0.78)
BLUE = (0.45, 0.78, 1.0)

PALETTES = {
    "S": (GOLD, PALE, BLUE),
    "S+": (GOLD, PALE, ROSE, GOLD),
}


class BurstOverlay(Widget):
    """A stretch of screen that can draw one burst of sparks at a time."""

    def __init__(self, **kwargs):
        kwargs.setdefault("size_hint", (None, None))
        super().__init__(**kwargs)
        self._particles = []
        self._elapsed = 0.0
        self._event = None

    def burst(self, center, rarity="S") -> None:
        """Throw a ring of sparks out from ``center``.

        Canvas instructions use the parent's coordinate space, as everywhere in
        Kivy, so pass ``widget.center`` for the middle of this widget.
        """
        rarity = str(rarity or "S").upper()
        self.stop()
        count = COUNTS.get(rarity, COUNTS["S"])
        palette = PALETTES.get(rarity, PALETTES["S"])
        cx, cy = center
        with self.canvas:
            for _ in range(count):
                tint = random.choice(palette)
                angle = random.uniform(0, 2 * math.pi)
                speed = random.uniform(dp(90), dp(280))
                vx = math.cos(angle) * speed
                # A small upward kick: sparks fall back under gravity.
                vy = math.sin(angle) * speed + dp(40)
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
                    "size": size,
                    "x": cx,
                    "y": cy,
                })
        self._elapsed = 0.0
        self._event = Clock.schedule_interval(self._tick, 1 / 60)

    def _tick(self, dt) -> None:
        self._elapsed += dt
        if self._elapsed >= LIFESPAN:
            self.stop()
            return
        fade_from = LIFESPAN * FADE_START
        if self._elapsed <= fade_from:
            alpha = 1.0
        else:
            alpha = max(0.0, 1.0 - (self._elapsed - fade_from) / (LIFESPAN - fade_from))
        for p in self._particles:
            p["vy"] += GRAVITY * dt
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
