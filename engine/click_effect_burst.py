"""
click_effect_burst.py — One-shot particle burst on every user click.

Provides:
  - ClickEffectBurst: spawns particles at a click position, animates and fades.
  - ClickEffectManager: singleton that listens globally and spawns bursts.
"""
import math
import os
import random
import time

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.uix.widget import Widget

import game_assets
from card_economy import load_equipped_click_effect
from click_effects_data import CLICK_EFFECTS, CLICK_EFFECTS_BY_ID, DEFAULT_CLICK_EFFECT_ID

# ---------------------------------------------------------------------------
# Throttle & concurrency constants
# ---------------------------------------------------------------------------
_THROTTLE_MS = 0.08        # minimum seconds between bursts
_MAX_CONCURRENT = 3        # maximum simultaneous bursts


# ---------------------------------------------------------------------------
# ClickEffectBurst — one-shot animated particle burst
# ---------------------------------------------------------------------------

class ClickEffectBurst:
    """Create and animate a one-shot burst of particles at a click position.

    Parameters
    ----------
    effect_def : dict
        Effect definition from ``CLICK_EFFECTS``.
    pos : tuple[float, float]
        Click coordinates ``(x, y)`` in window space.
    overlay : Widget
        Transparent overlay widget whose canvas receives the particles.
    """

    def __init__(self, effect_def: dict, pos: tuple, overlay: Widget) -> None:
        self._effect = effect_def
        self._overlay = overlay
        self._start_time = time.monotonic()
        self._elapsed = 0.0
        self._particles: list[dict] = []
        self._symbol_rects: list[dict] = []
        self._dead = False
        self._center = pos  # used by spiral pattern

        lifespan: float = effect_def.get("lifespan", 1.0)
        fade_start: float = effect_def.get("fade_start", 0.3)
        self._lifespan = lifespan
        self._fade_delay = lifespan * fade_start

        # Spawn particles and optional symbols on the overlay canvas
        self._spawn_particles(pos)
        self._spawn_symbols(pos)

        # Start the animation clock; clean-up after lifespan
        self._clock = Clock.schedule_interval(self._tick, 1 / 60.0)
        Clock.schedule_once(self._cleanup, lifespan)

    # ------------------------------------------------------------------
    # Spawn helpers
    # ------------------------------------------------------------------

    def _spawn_particles(self, pos: tuple) -> None:
        """Create coloured Rectangle particles on the overlay canvas."""
        count: int = self._effect.get("particle_count", 10)
        primary: tuple = self._effect.get("primary_color", (1, 1, 1, 1))
        secondary: tuple = self._effect.get("secondary_color", (1, 1, 1, 0.8))
        etype: str = self._effect.get("effect_type", "burst")

        x, y = pos
        is_sparkle_ring = (etype == "sparkle_ring")
        with self._overlay.canvas:
            for _ in range(count):
                # ~1 in 5 particles uses the secondary (sparkle) colour
                if random.randint(1, 5) == 1:
                    color_inst = Color(*secondary)
                else:
                    color_inst = Color(*primary)

                size = random.uniform(2, 6)
                if is_sparkle_ring:
                    # Scatter particles within a ~20px ring radius
                    angle = random.uniform(0, 2 * math.pi)
                    radius = random.uniform(5, 25)
                    px = x + math.cos(angle) * radius
                    py = y + math.sin(angle) * radius
                else:
                    px = x + random.uniform(-10, 10)
                    py = y + random.uniform(-10, 10)

                rect = Rectangle(
                    pos=(px, py),
                    size=(size, size),
                )

                self._particles.append({
                    "color": color_inst,
                    "rect": rect,
                    "vx": 0,
                    "vy": 0,
                })

        # Assign velocities based on the effect pattern
        self._assign_velocities()

    def _spawn_symbols(self, pos: tuple) -> None:
        """Spawn textured Rectangles for the click-fx symbol.

        For sparkle_ring effects: spawn exactly 5 symbols arranged in
        a clockwise ring that pulses and expands outward.
        For all other effects: spawn 1-3 floating symbols (existing behavior).
        """
        symbol_path: str = self._effect.get("symbol_path", "")
        resolved_symbol = game_assets.resolve_media_path(symbol_path) if symbol_path else symbol_path
        if not resolved_symbol or not os.path.exists(resolved_symbol):
            return

        # Load the texture once
        from kivy.core.image import Image as CoreImage
        try:
            texture = CoreImage(resolved_symbol).texture
        except Exception:
            return  # skip symbols if texture fails to load

        etype: str = self._effect.get("effect_type", "burst")
        x, y = pos

        if etype == "sparkle_ring":
            # Sparkle ring: 3-5 big symbols evenly spaced clockwise,
            # with a random rotation offset so it varies each time.
            # Each symbol staggers its appearance — one shows up, shines, fades,
            # then the next begins. Overlap is allowed for a trailing sparkle effect.
            # Each symbol also gets its own random rotation so the PNGs face different ways.
            from kivy.graphics import PushMatrix, PopMatrix, Rotate

            symbol_count = random.randint(3, 5)
            ring_rotation = random.uniform(0, 2 * math.pi)  # random spin of the whole ring
            symbol_size = 48  # 3x larger than default 16x16 so the art is readable
            half = symbol_size / 2
            stagger_gap = 0.12  # seconds between each symbol's start
            shine_duration = 0.15  # how long it shines at full alpha
            fade_duration = 0.20  # how long to fade out
            start_radius = 28  # wider ring to fit 48px symbols
            with self._overlay.canvas:
                for i in range(symbol_count):
                    angle = ring_rotation + (2 * math.pi * i) / symbol_count
                    # Center of this symbol — used as rotation origin
                    origin_x = x + math.cos(angle) * start_radius
                    origin_y = y + math.sin(angle) * start_radius
                    # Each symbol gets its own random rotation (0-360 degrees)
                    png_rotation = random.uniform(0, 360)
                    push = PushMatrix()
                    rot = Rotate(angle=png_rotation, origin=(origin_x, origin_y))
                    color_inst = Color(1, 1, 1, 1)
                    rect = Rectangle(
                        texture=texture,
                        pos=(
                            origin_x - half,
                            origin_y - half,
                        ),
                        size=(symbol_size, symbol_size),
                    )
                    pop = PopMatrix()
                    # Initially hide the symbol (alpha 0) — tick reveals it on schedule
                    color_inst.a = 0.0
                    self._symbol_rects.append({
                        "color": color_inst,
                        "rect": rect,
                        "push": push,
                        "rot": rot,
                        "pop": pop,
                        "angle": angle,
                        "radius": start_radius,
                        "expand_speed": random.uniform(30, 50),  # px/sec outward drift
                        "start_delay": i * stagger_gap,  # staggered start time
                        "shine_duration": shine_duration,
                        "fade_duration": fade_duration,
                    })
        else:
            # Existing behavior: 1-3 symbols float upward
            count = random.randint(1, 3)
            with self._overlay.canvas:
                for _ in range(count):
                    color_inst = Color(1, 1, 1, 1)
                    rect = Rectangle(
                        texture=texture,
                        pos=(x + random.uniform(-15, 15),
                             y + random.uniform(-5, 5)),
                        size=(16, 16),
                    )
                    self._symbol_rects.append({
                        "color": color_inst,
                        "rect": rect,
                    })



    def _assign_velocities(self) -> None:
        """Set particle velocities according to the effect pattern."""
        etype: str = self._effect.get("effect_type", "burst")
        speed: float = self._effect.get("speed", 200)

        if etype == "burst":
            self._apply_burst(speed)
        elif etype == "rise":
            self._apply_rise(speed)
        elif etype == "spiral":
            self._apply_spiral(speed)
        elif etype == "inward_spiral":
            self._apply_spiral(speed, inward=True)
        elif etype == "rain_down":
            self._apply_rain_down(speed)
        elif etype == "sparkle_ring":
            self._apply_burst(speed)  # particles burst outward within ring
        else:
            self._apply_burst(speed)  # fallback

    # ------------------------------------------------------------------
    # Movement patterns
    # ------------------------------------------------------------------

    def _apply_burst(self, speed: float) -> None:
        for p in self._particles:
            angle = random.uniform(0, 2 * math.pi)
            p["vx"] = math.cos(angle) * speed * random.uniform(0.7, 1.3)
            p["vy"] = math.sin(angle) * speed * random.uniform(0.7, 1.3)

    def _apply_rise(self, speed: float) -> None:
        for p in self._particles:
            p["vx"] = random.uniform(-0.3, 0.3) * speed
            p["vy"] = speed * random.uniform(0.6, 1.2)

    def _apply_spiral(self, speed: float, inward: bool = False) -> None:
        count = len(self._particles)
        cx, cy = self._center
        for i, p in enumerate(self._particles):
            # Distribute particles evenly around a tight starting ring
            start_angle = (2 * math.pi * i) / count + random.uniform(-0.15, 0.15)
            start_radius = random.uniform(4, 12)
            p["angle"] = start_angle
            p["radius"] = start_radius
            # Angular speed (radians/sec) and drift (px/sec)
            # inward=True reverses drift so particles pull toward center
            p["angular_speed"] = speed * 0.015 * random.uniform(0.8, 1.2)
            drift = speed * 0.5 * random.uniform(0.8, 1.2)
            p["drift"] = -drift if inward else drift
            # Place at start position
            p["rect"].pos = (
                cx + math.cos(start_angle) * start_radius,
                cy + math.sin(start_angle) * start_radius,
            )
            p["vx"] = 0
            p["vy"] = 0

    def _apply_rain_down(self, speed: float) -> None:
        for p in self._particles:
            p["vx"] = random.uniform(-0.2, 0.2) * speed
            p["vy"] = -speed * random.uniform(0.5, 1.0)

    # ------------------------------------------------------------------
    # Animation tick
    # ------------------------------------------------------------------

    def _tick(self, dt: float) -> None:
        """Update particle positions and handle fade-out."""
        self._elapsed += dt

        # Compute fade multiplier (1.0 → 0.0 after fade_delay)
        if self._elapsed <= self._fade_delay:
            alpha = 1.0
        else:
            fade_window = self._lifespan - self._fade_delay
            if fade_window <= 0:
                alpha = 0.0
            else:
                alpha = max(0.0, 1.0 - (self._elapsed - self._fade_delay) / fade_window)

        etype = self._effect.get("effect_type", "")
        is_orbital = etype in ("spiral", "inward_spiral")
        cx, cy = self._center

        for p in self._particles:
            if is_orbital and "angle" in p:
                # Orbital: continuously orbit + drift (outward or inward)
                p["angle"] += p["angular_speed"] * dt
                p["radius"] += p["drift"] * dt
                new_x = cx + math.cos(p["angle"]) * p["radius"]
                new_y = cy + math.sin(p["angle"]) * p["radius"]
                p["rect"].pos = (new_x, new_y)
            else:
                # Standard linear movement
                p["rect"].pos = (
                    p["rect"].pos[0] + p["vx"] * dt,
                    p["rect"].pos[1] + p["vy"] * dt,
                )
            # Fade — store original alpha on first fade tick to avoid compounding
            if "orig_alpha" not in p:
                p["orig_alpha"] = p["color"].rgba[3]
            c = p["color"].rgba
            p["color"].rgba = (c[0], c[1], c[2], p["orig_alpha"] * alpha)

        for s in self._symbol_rects:
            etype = self._effect.get("effect_type", "")
            if etype == "sparkle_ring" and "start_delay" in s:
                # Staggered sparkle: each symbol has its own timeline
                # First: expand outward
                cx, cy = self._center
                s["radius"] += s["expand_speed"] * dt
                half_size = s["rect"].size[0] / 2
                new_x = cx + math.cos(s["angle"]) * s["radius"] - half_size
                new_y = cy + math.sin(s["angle"]) * s["radius"] - half_size
                s["rect"].pos = (new_x, new_y)

                # Staggered alpha: local_time = elapsed - start_delay
                local_t = round(self._elapsed - s["start_delay"], 4)
                shine_dur = s["shine_duration"]
                fade_dur = s["fade_duration"]
                if local_t < 0:
                    # Not yet started — invisible
                    sym_alpha = 0.0
                elif local_t < shine_dur:
                    # Shine phase: ramp from 0 → 1
                    sym_alpha = local_t / shine_dur
                elif local_t < shine_dur + fade_dur:
                    # Fade phase: ramp from 1 → 0
                    fade_progress = (local_t - shine_dur) / fade_dur
                    sym_alpha = 1.0 - fade_progress
                else:
                    # Fully faded — stay invisible
                    sym_alpha = 0.0

                # Clamp & apply
                sym_alpha = max(0.0, min(1.0, sym_alpha))
                s["color"].rgba = (1, 1, 1, sym_alpha)
            else:
                # Symbols rise slowly (existing behavior)
                rise_speed: float = self._effect.get("speed", 140) * 0.6
                s["rect"].pos = (
                    s["rect"].pos[0] + random.uniform(-5, 5) * dt,
                    s["rect"].pos[1] + rise_speed * dt,
                )
                # Fade — store original alpha on first fade tick to avoid compounding
                if "orig_alpha" not in s:
                    s["orig_alpha"] = s["color"].rgba[3]
                s["color"].rgba = (1, 1, 1, s["orig_alpha"] * alpha)

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    def _cleanup(self, dt: float) -> None:
        """Remove all canvas instructions and stop the clock."""
        if self._dead:
            return
        self._dead = True
        if self._clock is not None:
            self._clock.cancel()
            self._clock = None

        canvas = self._overlay.canvas
        for p in self._particles:
            try:
                canvas.remove(p["color"])
                canvas.remove(p["rect"])
            except Exception:
                pass

        for s in self._symbol_rects:
            try:
                canvas.remove(s["push"])
                canvas.remove(s["rot"])
                canvas.remove(s["pop"])
                canvas.remove(s["color"])
                canvas.remove(s["rect"])
            except Exception:
                pass

        self._particles.clear()
        self._symbol_rects.clear()

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    @property
    def is_dead(self) -> bool:
        return self._dead


# ---------------------------------------------------------------------------
# ClickEffectManager — singleton global listener
# ---------------------------------------------------------------------------

class _ClickEffectOverlay(Widget):
    """Transparent full-window overlay that holds particle canvas instructions.

    Sits on top of everything but passes all touches through so the
    underlying UI receives input normally.
    """
    # This Widget is purely a canvas host — touches pass through.
    pass


class ClickEffectManager:
    """Singleton that listens to global clicks and spawns ``ClickEffectBurst``.

    Usage
    -----
    Call ``ClickEffectManager.initialize()`` once after the Kivy app's root
    widget tree is built (e.g. in ``main.py`` after adding screens).
    """

    _instance: "ClickEffectManager | None" = None
    _last_burst_time: float = 0.0
    _active_bursts: list[ClickEffectBurst] = []
    _overlay: _ClickEffectOverlay | None = None
    _touch_bound: bool = False

    def __init__(self) -> None:
        if ClickEffectManager._instance is not None:
            return  # already initialised
        ClickEffectManager._instance = self

        # Preload all symbol textures so bursts don't hitch on first load.
        self._preload_symbol_textures()

        # Create the transparent overlay widget.
        overlay = _ClickEffectOverlay(
            size=Window.size,
            pos=(0, 0),
        )
        Window.add_widget(overlay)
        ClickEffectManager._overlay = overlay

        # Keep overlay sized to window
        Window.bind(size=self._on_window_resize)

        # Bind global touch listener
        if not ClickEffectManager._touch_bound:
            Window.bind(on_touch_down=self._on_touch_down)
            ClickEffectManager._touch_bound = True

    @classmethod
    def initialize(cls) -> "ClickEffectManager":
        """Create the singleton instance (idempotent)."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------

    def _on_window_resize(self, window, width: int, height: int) -> None:
        """Keep the overlay covering the full window."""
        overlay = ClickEffectManager._overlay
        if overlay is not None:
            overlay.size = (width, height)

    def _on_touch_down(self, window, touch) -> None:
        """Handle a global touch-down event; spawn a burst if not throttled."""
        now = time.monotonic()

        # Throttle: ignore rapid clicks within the cooldown window
        if now - ClickEffectManager._last_burst_time < _THROTTLE_MS:
            return

        # Concurrency cap: skip if we already have max concurrent bursts
        self._prune_dead_bursts()
        if len(ClickEffectManager._active_bursts) >= _MAX_CONCURRENT:
            return

        # Read equipped effect
        effect_id = load_equipped_click_effect()
        effect_def = CLICK_EFFECTS_BY_ID.get(effect_id)
        if effect_def is None:
            # Fall back to default if data is missing
            effect_def = CLICK_EFFECTS_BY_ID.get(DEFAULT_CLICK_EFFECT_ID)
            if effect_def is None:
                return  # safety: no effect data at all

        # Spawn burst
        overlay = ClickEffectManager._overlay
        if overlay is None:
            return

        burst = ClickEffectBurst(effect_def, touch.pos, overlay)
        ClickEffectManager._active_bursts.append(burst)
        ClickEffectManager._last_burst_time = now

    @staticmethod
    def _preload_symbol_textures() -> None:
        """Warm Kivy's image cache with every unique symbol texture.

        Called once during initialisation so ``_spawn_symbols`` returns
        instantly instead of blocking on disk I/O the first time a burst
        with symbols fires.
        """
        from kivy.core.image import Image as CoreImage

        seen: set[str] = set()
        for effect in CLICK_EFFECTS:
            path = effect.get("symbol_path", "")
            resolved = game_assets.resolve_media_path(path) if path else path
            if resolved and resolved not in seen and os.path.exists(resolved):
                seen.add(resolved)
                try:
                    CoreImage(resolved)  # cached automatically by Kivy
                except Exception:
                    pass

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _prune_dead_bursts() -> None:
        """Remove expired bursts from the active list."""
        ClickEffectManager._active_bursts = [
            b for b in ClickEffectManager._active_bursts if not b.is_dead
        ]

    @staticmethod
    def force_cleanup_all() -> None:
        """Immediately clean up ALL active bursts and their overlay widgets.

        Call this when leaving a screen to prevent orphaned particles
        and stale Clock callbacks.
        """
        for burst in list(ClickEffectManager._active_bursts):
            try:
                burst._cleanup(0)
                # Remove overlay from Window if still attached
                if burst._overlay and burst._overlay.parent:
                    burst._overlay.parent.remove_widget(burst._overlay)
            except Exception:
                pass
        ClickEffectManager._active_bursts.clear()


# ---------------------------------------------------------------------------
# spawn_quest_celebration — celebratory burst when claiming a quest reward
# ---------------------------------------------------------------------------

def spawn_quest_celebration(pos: tuple | None = None) -> None:
    """Spawn a celebratory particle burst when a quest reward is claimed.

    Creates a temporary overlay, fires a single golden burst at the
    specified screen position (or center of screen if None), and cleans
    up after the effect completes.

    Parameters
    ----------
    pos : tuple[float, float] | None
        Screen coordinates ``(x, y)`` for the burst center.
        If ``None``, uses the center of the screen.
    """
    from kivy.uix.widget import Widget

    # Fresh overlay on top of all widgets
    overlay = Widget(size=Window.size, pos=(0, 0))
    Window.add_widget(overlay)

    # Effect definition — golden coin burst
    _CELEBRATION_EFFECT = {
        "effect_type": "burst",
        "primary_color": (1.0, 0.85, 0.2, 1.0),           # gold
        "secondary_color": (1.0, 1.0, 0.8, 0.9),           # pale yellow sparkles
        "symbol_path": "",
        "particle_count": 24,
        "lifespan": 1.2,
        "fade_start": 0.35,
        "speed": 250,
    }

    if pos is None:
        pos = (Window.width / 2, Window.height / 2)

    # Fire one big burst at the target position
    burst = ClickEffectBurst(_CELEBRATION_EFFECT, pos, overlay)
    ClickEffectManager._active_bursts.append(burst)

    # Remove the overlay after the burst finishes (lifespan + buffer)
    Clock.schedule_once(lambda dt: Window.remove_widget(overlay), 2.0)


# ---------------------------------------------------------------------------
# spawn_heroine_celebration — pixel explosions for heroine pack reveals
# ---------------------------------------------------------------------------

def spawn_heroine_celebration() -> None:
    """Spawn a foray of pixel explosions across the screen.

    Called when a HEROINE card is revealed during pack opening.
    Creates a temporary overlay on top of everything (including popups)
    so particles are always visible. Staggers 20 bursts over 950ms.
    """
    from kivy.uix.widget import Widget

    # Fresh overlay on top of all widgets (including the pack reveal Popup)
    overlay = Widget(size=Window.size, pos=(0, 0))
    Window.add_widget(overlay)

    # Effect definition — hot pink burst with golden sparkles
    _CELEBRATION_EFFECT = {
        "effect_type": "burst",
        "primary_color": (1, 0.25, 0.55, 1),          # hot pink
        "secondary_color": (1, 0.85, 0.2, 0.9),        # golden sparkles
        "symbol_path": "",
        "particle_count": 14,
        "lifespan": 1.0,
        "fade_start": 0.3,
        "speed": 220,
    }

    def _fire_one(dt: float) -> None:
        x = random.uniform(60, Window.width - 60)
        y = random.uniform(60, Window.height - 60)
        burst = ClickEffectBurst(_CELEBRATION_EFFECT, (x, y), overlay)
        ClickEffectManager._active_bursts.append(burst)

    # Stagger 45 bursts over 2.25s for a cascade feel
    for i in range(45):
        Clock.schedule_once(_fire_one, i * 0.05)

    # Remove the overlay after all bursts finish (last fires at ~2.25s, lifespan 1.0s)
    Clock.schedule_once(lambda dt: Window.remove_widget(overlay), 3.75)


# ---------------------------------------------------------------------------
# spawn_gift_bonanza_hit — green burst for Gift Bonanza click success
# ---------------------------------------------------------------------------

def spawn_gift_bonanza_hit(pos: tuple) -> None:
    """Spawn a green particle burst at a gift click position.

    Used by the Gift Bonanza mini-game when the player successfully
    clicks a gift before it disappears.

    Parameters
    ----------
    pos : tuple[float, float]
        Screen coordinates ``(x, y)`` for the burst center.
    """
    from kivy.uix.widget import Widget
    from gift_bonanza_config import HIT_EFFECT

    overlay = Widget(size=Window.size, pos=(0, 0))
    Window.add_widget(overlay)

    burst = ClickEffectBurst(HIT_EFFECT, pos, overlay)
    ClickEffectManager._active_bursts.append(burst)

    Clock.schedule_once(lambda dt: Window.remove_widget(overlay), 2.0)


# ---------------------------------------------------------------------------
# spawn_card_resolve_burst — type-colored burst when a card resolves onto the field
# ---------------------------------------------------------------------------

# Color scheme per card type (primary, secondary)
_RESOLVE_COLORS: dict = {
    "HEROINE": [  # multicolored cycle
        (1.0, 0.25, 0.55, 1.0),   # hot pink
        (1.0, 0.85, 0.20, 1.0),   # gold
        (0.30, 0.70, 1.00, 1.0),  # blue
        (0.80, 0.40, 1.00, 1.0),  # purple
        (1.0, 1.0, 1.0, 1.0),     # white
    ],
    "ACTION": ((0.30, 0.55, 1.00, 1.0), (0.50, 0.80, 1.00, 0.7)),   # blue
    "ITEM": ((0.15, 0.80, 0.30, 1.0), (0.40, 0.95, 0.55, 0.7)),      # green
    "CHARM": ((1.00, 0.85, 0.20, 1.0), (1.00, 0.95, 0.55, 0.7)),     # yellow/gold
    "EVENT": ((0.95, 0.35, 0.65, 1.0), (1.00, 0.60, 0.80, 0.7)),     # pink
}


def spawn_card_resolve_burst(
    card_type: str,
    pos: tuple | None = None,
    heroine_count: int = 0,
) -> None:
    """Spawn a particle burst when a card resolves onto the field.

    Color and quantity vary by card type:
      - ITEM    : green,  1 burst, 10 particles
      - ACTION  : blue,   1 burst, 12 particles
      - CHARM   : yellow, 1 burst, 14 particles
      - EVENT   : pink,   1 burst, 16 particles
      - HEROINE : multicolored, (heroine_count+1) bursts, 12 particles each

    Parameters
    ----------
    card_type : str
        One of "HEROINE", "ACTION", "ITEM", "CHARM", "EVENT".
    pos : tuple[float, float] | None
        Screen position for the burst center.  Defaults to screen center.
    heroine_count : int
        For HEROINE type only: number of heroines already on the field.
    """
    from kivy.uix.widget import Widget

    if pos is None:
        pos = (Window.width / 2, Window.height / 2)

    overlay = Widget(size=Window.size, pos=(0, 0))
    Window.add_widget(overlay)

    if card_type == "HEROINE":
        palette = _RESOLVE_COLORS["HEROINE"]
        burst_count = max(1, heroine_count + 1)
        for i in range(burst_count):
            primary = palette[i % len(palette)]
            secondary = (1.0, 1.0, 1.0, 0.7)
            effect_def = {
                "effect_type": "burst",
                "primary_color": primary,
                "secondary_color": secondary,
                "symbol_path": "",
                "particle_count": 12,
                "lifespan": 1.0,
                "fade_start": 0.25,
                "speed": 200,
            }
            bx = pos[0] + random.uniform(-30, 30)
            by = pos[1] + random.uniform(-20, 20)
            burst = ClickEffectBurst(effect_def, (bx, by), overlay)
            ClickEffectManager._active_bursts.append(burst)
    else:
        colors = _RESOLVE_COLORS.get(card_type)
        if colors is None:
            colors = ((1.0, 1.0, 1.0, 1.0), (0.8, 0.8, 0.8, 0.7))
        primary, secondary = colors[0], colors[1]
        particle_count = {"ACTION": 12, "ITEM": 10, "CHARM": 14, "EVENT": 16}.get(card_type, 10)
        effect_def = {
            "effect_type": "burst",
            "primary_color": primary,
            "secondary_color": secondary,
            "symbol_path": "",
            "particle_count": particle_count,
            "lifespan": 0.9,
            "fade_start": 0.30,
            "speed": 180,
        }
        burst = ClickEffectBurst(effect_def, pos, overlay)
        ClickEffectManager._active_bursts.append(burst)

    Clock.schedule_once(lambda dt: Window.remove_widget(overlay), 2.0)


# ---------------------------------------------------------------------------
# spawn_gift_bonanza_miss — red burst for Gift Bonanza gift timeout
# ---------------------------------------------------------------------------

def spawn_gift_bonanza_miss(pos: tuple) -> None:
    """Spawn a red particle burst when a gift times out.

    Used by the Gift Bonanza mini-game when a gift disappears without
    being clicked by the player.

    Parameters
    ----------
    pos : tuple[float, float]
        Screen coordinates ``(x, y)`` for the burst center.
    """
    from kivy.uix.widget import Widget
    from gift_bonanza_config import MISS_EFFECT

    overlay = Widget(size=Window.size, pos=(0, 0))
    Window.add_widget(overlay)

    burst = ClickEffectBurst(MISS_EFFECT, pos, overlay)
    ClickEffectManager._active_bursts.append(burst)

    Clock.schedule_once(lambda dt: Window.remove_widget(overlay), 2.0)
