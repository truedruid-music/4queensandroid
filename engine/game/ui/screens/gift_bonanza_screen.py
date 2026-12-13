"""
gift_bonanza_screen.py — Gift Bonanza mini-game screen.

A click-based mini-game where gift images appear randomly on screen.
Player clicks them within a 30-second time limit. Free play (no prizes)
or paid play (330 currency for gift rewards).

Gifts come from card_art/emojis/inv_gift (1-91).png.
"""
import math
import os
import random
import time

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.screenmanager import Screen
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.popup import Popup
from kivy.graphics import Color, Rectangle
from kivy.core.image import Image as CoreImage

import game_assets
from card_economy import (
    get_currency, add_currency, add_inventory_item,
    increment_gift_bonanza_stat,
    update_gift_bonanza_high_score,
)
from gifts_data import GIFTS_BY_TIER
from gift_bonanza_config import (
    ROUND_DURATION_SECONDS, TUTORIAL_OVERLAY_SECONDS,
    SPAWN_INTERVAL_MIN_START, SPAWN_INTERVAL_MAX_START,
    SPAWN_INTERVAL_MIN_END, SPAWN_INTERVAL_MAX_END,
    MAX_CONCURRENT_GIFTS,
    GIFT_LIFESPAN_MIN_START, GIFT_LIFESPAN_MAX_START,
    GIFT_LIFESPAN_MIN_END, GIFT_LIFESPAN_MAX_END,
    GIFT_SCALE_MIN, GIFT_SCALE_MAX, GIFT_BASE_SIZE_PX,
    GIFT_MIN_DISTANCE_PX, GIFT_FADE_IN_SECONDS, GIFT_SHRINK_TO_SCALE,
    BASE_SCORE_PER_CLICK, SPEED_BONUS_MAX,
    PAID_ENTRY_COST, REWARD_TIERS,
    GIFT_IMAGE_MIN, GIFT_IMAGE_MAX,
)
from click_effect_burst import spawn_gift_bonanza_hit, spawn_gift_bonanza_miss
from game.ui.layouts.gift_bonanza_layout import GIFT_BONANZA_LAYOUT


class _GiftWidget(ButtonBehavior, Image):
    """A clickable gift image with shrinking/timer behavior."""

    def __init__(self, gift_index, texture, scale, lifespan, on_click, on_timeout, **kwargs):
        kwargs.setdefault("allow_stretch", True)
        kwargs.setdefault("keep_ratio", True)
        kwargs.setdefault("size_hint", (None, None))
        super().__init__(**kwargs)
        self._gift_index = gift_index
        self._texture = texture
        self.texture = texture
        self._initial_scale = scale
        self._lifespan = lifespan
        self._remaining = lifespan
        self._on_click = on_click
        self._on_timeout = on_timeout
        self._clicked = False
        self._dead = False

        # Compute pixel size
        px_size = GIFT_BASE_SIZE_PX * scale
        self.size = (px_size, px_size)

        # Start with 0 opacity, fade in
        self.opacity = 0.0
        self._fade_in_remaining = GIFT_FADE_IN_SECONDS

    @property
    def remaining_life_pct(self):
        """Return remaining life as a fraction (0.0 to 1.0)."""
        if self._lifespan <= 0:
            return 0.0
        return max(0.0, self._remaining / self._lifespan)

    def tick(self, dt):
        """Advance one frame: fade in, shrink, or expire."""
        if self._dead:
            return

        # Fade-in phase
        if self._fade_in_remaining > 0:
            self._fade_in_remaining -= dt
            if self._fade_in_remaining <= 0:
                self.opacity = 1.0
            else:
                progress = 1.0 - (self._fade_in_remaining / GIFT_FADE_IN_SECONDS)
                self.opacity = max(0.0, min(1.0, progress))
            return

        # Shrink phase
        self._remaining -= dt
        if self._remaining <= 0:
            # Timeout - fire red FX
            self._dead = True
            try:
                center = self.to_window(*self.center)
                spawn_gift_bonanza_miss(center)
            except Exception:
                pass
            if self._on_timeout:
                self._on_timeout(self)
            return

        # Update scale: lerp from initial to shrink scale
        life_pct = self.remaining_life_pct
        current_scale = GIFT_SHRINK_TO_SCALE + (self._initial_scale - GIFT_SHRINK_TO_SCALE) * life_pct
        px_size = GIFT_BASE_SIZE_PX * current_scale
        self.size = (px_size, px_size)

        # Fade out as the gift shrinks — opacity tracks remaining life
        self.opacity = max(0.2, life_pct)

    def on_click_callback(self):
        """Called when player clicks this gift. Returns score earned."""
        if self._clicked or self._dead:
            return 0
        self._clicked = True
        self._dead = True
        life_pct = self.remaining_life_pct
        score = BASE_SCORE_PER_CLICK + int(life_pct * SPEED_BONUS_MAX)
        try:
            center = self.to_window(*self.center)
            spawn_gift_bonanza_hit(center)
        except Exception:
            pass
        if self._on_click:
            self._on_click(self, score)
        return score

    def on_release(self):
        """Kivy ButtonBehavior calls this on click."""
        return self.on_click_callback()


class GiftBonanzaScreen(Screen):
    """Main Gift Bonanza game screen."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._cfg = GIFT_BONANZA_LAYOUT

        # Game state
        self._paid_mode = False
        self._game_active = False
        self._score = 0
        self._max_possible = 0
        self._gifts_clicked = 0
        self._gifts = []          # list of _GiftWidget
        self._clocks = []         # active Clock events
        self._textures = {}       # cached gift textures {index: texture}
        self._elapsed = 0.0
        self._spawn_next = 0.0
        self._tutorial_shown = False

        self._build_ui()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        cfg = self._cfg
        root = FloatLayout()

        # Solid dark background
        bg_color = cfg["background_color"]
        with root.canvas.before:
            Color(*bg_color)
            self._bg_rect = Rectangle(pos=root.pos, size=root.size)
        root.bind(
            pos=lambda i, v: setattr(self._bg_rect, "pos", i.pos),
            size=lambda i, v: setattr(self._bg_rect, "size", i.size),
        )

        # HUD bar
        hud_cfg = cfg["hud"]
        hud = BoxLayout(
            orientation="horizontal",
            pos_hint=hud_cfg["pos_hint"],
            size_hint=hud_cfg["size_hint"],
            spacing=hud_cfg["spacing"],
            padding=hud_cfg["padding"],
        )
        with hud.canvas.before:
            Color(*hud_cfg["bg_color"])
            hud._bg_rect = Rectangle(pos=hud.pos, size=hud.size)
            hud.bind(
                pos=lambda i, v: setattr(i._bg_rect, "pos", i.pos),
                size=lambda i, v: setattr(i._bg_rect, "size", i.size),
            )

        # Timer label
        timer_cfg = cfg["timer"]
        self._timer_label = Label(
            text="30.0",
            font_name=game_assets.font_path(timer_cfg["font_name_key"]),
            font_size=timer_cfg["font_size"],
            color=timer_cfg["color"],
            size_hint=(0.33, 1),
            halign="left", valign="middle",
        )
        self._timer_label.bind(size=self._timer_label.setter("text_size"))
        hud.add_widget(self._timer_label)

        # Spacer
        from kivy.uix.widget import Widget
        hud.add_widget(Widget(size_hint=(0.34, 1)))

        # Score label
        score_cfg = cfg["score"]
        self._score_label = Label(
            text="0",
            font_name=game_assets.font_path(score_cfg["font_name_key"]),
            font_size=score_cfg["font_size"],
            color=score_cfg["color"],
            size_hint=(0.33, 1),
            halign="right", valign="middle",
        )
        self._score_label.bind(size=self._score_label.setter("text_size"))
        hud.add_widget(self._score_label)

        root.add_widget(hud)

        # Play area
        play_cfg = cfg["play_area"]
        self._play_area = FloatLayout(
            pos_hint=play_cfg["pos_hint"],
            size_hint=play_cfg["size_hint"],
        )
        root.add_widget(self._play_area)

        self.add_widget(root)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def on_pre_enter(self, *args):
        """Called before screen is shown. Read paid_mode."""
        self._paid_mode = getattr(self, "paid_mode", False)
        self._game_active = False
        self._score = 0
        self._elapsed = 0.0
        self._max_possible = 0
        self._tutorial_shown = False

    def on_enter(self, *args):
        """Show arrival modal, then start the game."""
        self._show_arrival_modal()

    def on_leave(self, *args):
        """Clean up all clocks and gifts when navigating away."""
        self._cleanup()

    def _cleanup(self):
        """Cancel all clocks and remove all gift widgets."""
        self._game_active = False
        for clock in self._clocks:
            try:
                clock.cancel()
            except Exception:
                pass
        self._clocks.clear()
        for gift in self._gifts:
            try:
                if gift.parent:
                    gift.parent.remove_widget(gift)
            except Exception:
                pass
        self._gifts.clear()
        # Dismiss any open popups
        if hasattr(self, '_results_popup') and self._results_popup:
            try:
                self._results_popup.dismiss()
            except Exception:
                pass
            self._results_popup = None
        if hasattr(self, '_tutorial_overlay') and self._tutorial_overlay:
            try:
                if self._tutorial_overlay.parent:
                    self._tutorial_overlay.parent.remove_widget(self._tutorial_overlay)
            except Exception:
                pass
            self._tutorial_overlay = None

    # ------------------------------------------------------------------
    # Arrival Modal
    # ------------------------------------------------------------------

    def _show_arrival_modal(self):
        """Show modal asking to confirm free or paid play."""
        cfg = self._cfg["arrival_modal"]

        content = BoxLayout(
            orientation="vertical",
            padding=cfg["padding"],
            spacing=cfg["spacing"],
        )

        if self._paid_mode:
            title_text = "Gift Bonanza!"
            body_text = f"Pay {PAID_ENTRY_COST} currency for a chance to win gifts!\nClick fast for the best prizes."
            btn_text = f"Pay {PAID_ENTRY_COST} & Play!"
        else:
            title_text = "Gift Bonanza!"
            body_text = "Play for free? You won't earn any gift prizes, but it's great practice!"
            btn_text = "Let's Go!"

        content.add_widget(Label(
            text=title_text,
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size=cfg["title_font_size"],
            color=(0.92, 0.88, 0.78, 1),
            size_hint=(1, None), height=36,
            halign="center", valign="middle",
        ))
        content.add_widget(Label(
            text=body_text,
            font_size=cfg["body_font_size"],
            color=(0.82, 0.78, 0.72, 1),
            size_hint=(1, None), height=50,
            halign="center", valign="middle",
        ))

        btn_row = BoxLayout(
            orientation="horizontal",
            size_hint=(1, None), height=cfg["button_height"],
            spacing=8,
        )

        confirm_btn = Button(
            text=btn_text,
            font_size=cfg["button_font_size"],
            background_normal="",
            background_color=(0.28, 0.52, 0.28, 0.90),
            color=(1, 1, 1, 1),
        )
        back_btn = Button(
            text="Back to Store",
            font_size=cfg["button_font_size"],
            background_normal="",
            background_color=(0.35, 0.30, 0.38, 0.90),
            color=(0.85, 0.80, 0.90, 1),
        )

        popup = Popup(
            title="",
            content=content,
            size_hint=cfg["size_hint"],
            background_color=cfg["bg_color"],
            auto_dismiss=False,
        )

        confirm_btn.bind(on_release=lambda _: self._on_arrival_confirm(popup))
        back_btn.bind(on_release=lambda _: self._on_arrival_back(popup))

        btn_row.add_widget(confirm_btn)
        btn_row.add_widget(back_btn)
        content.add_widget(btn_row)

        popup.open()

    def _on_arrival_confirm(self, popup):
        """Player confirmed - deduct currency if paid, start tutorial."""
        popup.dismiss()

        if self._paid_mode:
            currency = get_currency()
            if currency < PAID_ENTRY_COST:
                self._show_message(
                    "Not Enough Currency",
                    f"You need {PAID_ENTRY_COST} currency, but only have {currency}.\nSwitching to free play.",
                    on_dismiss=lambda: setattr(self, "paid_mode", False),
                )
                self._paid_mode = False
            else:
                add_currency(-PAID_ENTRY_COST)

        # Preload textures
        self._preload_textures()

        # Show tutorial overlay
        self._show_tutorial_overlay()

    def _on_arrival_back(self, popup):
        """Player chose to go back to store."""
        popup.dismiss()
        if self.manager:
            self.manager.current = "store"

    # ------------------------------------------------------------------
    # Tutorial Overlay
    # ------------------------------------------------------------------

    def _show_tutorial_overlay(self):
        """Show a brief overlay explaining the game before starting."""
        cfg = self._cfg["tutorial_overlay"]

        # Full-screen overlay
        overlay = FloatLayout(
            size_hint=(1, 1),
            pos_hint={"x": 0, "y": 0},
        )
        with overlay.canvas.before:
            Color(*cfg["bg_color"])
            overlay._bg_rect = Rectangle(pos=overlay.pos, size=overlay.size)
            overlay.bind(
                pos=lambda i, v: setattr(i._bg_rect, "pos", i.pos),
                size=lambda i, v: setattr(i._bg_rect, "size", i.size),
            )

        inner = BoxLayout(
            orientation="vertical",
            spacing=20,
            size_hint=(0.6, 0.3),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )

        inner.add_widget(Label(
            text="Click the gifts before they shrink!",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size=cfg["title_font_size"],
            color=cfg["title_color"],
            size_hint=(1, None), height=50,
            halign="center", valign="middle",
        ))
        inner.add_widget(Label(
            text="Faster clicks = more points!",
            font_size="18sp",
            color=(0.82, 0.78, 0.72, 1),
            size_hint=(1, None), height=30,
            halign="center", valign="middle",
        ))

        self._tutorial_countdown = TUTORIAL_OVERLAY_SECONDS
        self._tutorial_label = Label(
            text="3",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size=cfg["subtitle_font_size"],
            color=cfg["subtitle_color"],
            size_hint=(1, None), height=60,
            halign="center", valign="middle",
        )
        inner.add_widget(self._tutorial_label)

        overlay.add_widget(inner)
        self._play_area.add_widget(overlay)
        self._tutorial_overlay = overlay

        # Update countdown
        def _tick_tutorial(dt):
            self._tutorial_countdown -= dt
            if self._tutorial_countdown <= 0:
                self._tutorial_countdown = 0
            count = max(1, int(math.ceil(self._tutorial_countdown)))
            self._tutorial_label.text = str(count)

        self._clocks.append(Clock.schedule_interval(_tick_tutorial, 0.1))

        # Remove overlay and start game after tutorial duration
        def _start_after_tutorial(dt):
            if self._tutorial_overlay and self._tutorial_overlay.parent:
                self._tutorial_overlay.parent.remove_widget(self._tutorial_overlay)
            self._tutorial_overlay = None
            self._start_game()

        Clock.schedule_once(_start_after_tutorial, TUTORIAL_OVERLAY_SECONDS)

    # ------------------------------------------------------------------
    # Game Start & Loop
    # ------------------------------------------------------------------

    def _start_game(self):
        """Begin the actual game: start spawn + animation clocks."""
        self._game_active = True
        self._score = 0
        self._elapsed = 0.0
        self._max_possible = 0
        self._spawn_next = self._random_spawn_interval(0.0)
        self._update_hud()

        # Preload textures if not done yet
        if not self._textures:
            self._preload_textures()

        # Main game tick (runs every frame)
        self._clocks.append(Clock.schedule_interval(self._game_tick, 1 / 60.0))

    def _game_tick(self, dt):
        """Main game loop: update timer, spawn gifts, tick existing gifts."""
        if not self._game_active:
            return False

        self._elapsed += dt
        remaining = max(0.0, ROUND_DURATION_SECONDS - self._elapsed)

        # Update HUD
        self._update_hud()

        # Check if time is up
        if remaining <= 0:
            self._end_game()
            return False

        # Spawn logic
        self._spawn_next -= dt
        progress = self._elapsed / ROUND_DURATION_SECONDS
        if self._spawn_next <= 0 and len(self._gifts) < MAX_CONCURRENT_GIFTS:
            self._spawn_gift(progress)
            self._spawn_next = self._random_spawn_interval(progress)

        # Tick existing gifts
        for gift in list(self._gifts):
            if gift._dead:
                if gift.parent:
                    gift.parent.remove_widget(gift)
                self._gifts.remove(gift)
            else:
                gift.tick(dt)

        return True

    def _update_hud(self):
        """Refresh timer and score display."""
        remaining = max(0.0, ROUND_DURATION_SECONDS - self._elapsed)
        timer_cfg = self._cfg["timer"]
        if remaining <= timer_cfg["warning_at"]:
            self._timer_label.color = timer_cfg["color_warning"]
        else:
            self._timer_label.color = timer_cfg["color"]
        self._timer_label.text = f"{remaining:.1f}"
        self._score_label.text = str(self._score)

    # ------------------------------------------------------------------
    # Gift Spawning
    # ------------------------------------------------------------------

    def _preload_textures(self):
        """Load all 91 gift textures into memory."""
        if self._textures:
            return
        for idx in range(GIFT_IMAGE_MIN, GIFT_IMAGE_MAX + 1):
            try:
                path = game_assets.card_art_path(f"emojis/inv_gift ({idx}).png")
                if os.path.exists(path):
                    self._textures[idx] = CoreImage(path).texture
            except Exception:
                pass
        print(f"[GiftBonanza] Preloaded {len(self._textures)} gift textures")

    def _random_spawn_interval(self, progress):
        """Get a randomized spawn interval based on round progress (0→1)."""
        min_ival = self._lerp(SPAWN_INTERVAL_MIN_START, SPAWN_INTERVAL_MIN_END, progress)
        max_ival = self._lerp(SPAWN_INTERVAL_MAX_START, SPAWN_INTERVAL_MAX_END, progress)
        return random.uniform(min_ival, max_ival)

    def _random_lifespan(self, progress):
        """Get a randomized gift lifespan based on round progress."""
        min_life = self._lerp(GIFT_LIFESPAN_MIN_START, GIFT_LIFESPAN_MIN_END, progress)
        max_life = self._lerp(GIFT_LIFESPAN_MAX_START, GIFT_LIFESPAN_MAX_END, progress)
        return random.uniform(min_life, max_life)

    @staticmethod
    def _lerp(a, b, t):
        """Linear interpolation between a and b at fraction t."""
        return a + (b - a) * t

    def _spawn_gift(self, progress):
        """Create and place a new gift widget in the play area."""
        if not self._textures:
            return

        # Pick random gift image
        idx = random.randint(GIFT_IMAGE_MIN, GIFT_IMAGE_MAX)
        texture = self._textures.get(idx)
        if texture is None:
            return

        # Determine scale and lifespan
        scale = random.uniform(GIFT_SCALE_MIN, GIFT_SCALE_MAX)
        lifespan = self._random_lifespan(progress)

        # Find a valid position
        pos = self._find_valid_position()
        px_size = GIFT_BASE_SIZE_PX * scale

        gift = _GiftWidget(
            gift_index=idx,
            texture=texture,
            scale=scale,
            lifespan=lifespan,
            on_click=self._on_gift_clicked,
            on_timeout=self._on_gift_timeout,
            pos=pos,
            size=(px_size, px_size),
        )
        self._play_area.add_widget(gift)
        self._gifts.append(gift)

        # Track max possible score for this gift
        self._max_possible += BASE_SCORE_PER_CLICK + SPEED_BONUS_MAX

    def _find_valid_position(self):
        """Find a random position that respects min distance from other gifts."""
        play_w, play_h = self._play_area.size
        margin = GIFT_BASE_SIZE_PX * GIFT_SCALE_MAX
        max_attempts = 20

        for attempt in range(max_attempts):
            x = random.uniform(margin, max(margin + 1, play_w - margin))
            y = random.uniform(margin, max(margin + 1, play_h - margin))

            # Check distance to all existing gifts
            valid = True
            for gift in self._gifts:
                if not gift._dead:
                    dx = x - gift.center_x
                    dy = y - gift.center_y
                    dist = math.sqrt(dx * dx + dy * dy)
                    if dist < GIFT_MIN_DISTANCE_PX:
                        valid = False
                        break

            if valid:
                return (x, y)

        # Fallback: place anywhere
        x = random.uniform(margin, max(margin + 1, play_w - margin))
        y = random.uniform(margin, max(margin + 1, play_h - margin))
        return (x, y)

    # ------------------------------------------------------------------
    # Gift Callbacks
    # ------------------------------------------------------------------

    def _on_gift_clicked(self, gift, score):
        """Called when a gift is successfully clicked."""
        self._score += score
        self._gifts_clicked += 1
        self._update_hud()

    def _on_gift_timeout(self, gift):
        """Called when a gift expires without being clicked."""
        pass  # Visual FX handled by _GiftWidget.tick()

    # ------------------------------------------------------------------
    # Game End
    # ------------------------------------------------------------------

    def _end_game(self):
        """Game over: calculate results, give rewards, show modal."""
        self._game_active = False

        # Clean up remaining gifts
        for gift in list(self._gifts):
            if not gift._dead:
                if gift.parent:
                    gift.parent.remove_widget(gift)
            self._gifts.remove(gift)

        # Calculate percentage
        if self._max_possible > 0:
            pct = (self._score / self._max_possible) * 100.0
        else:
            pct = 0.0

        # Determine reward tier
        tier = None
        for t in REWARD_TIERS:
            if pct >= t["min_pct"] and pct < t["max_pct"]:
                tier = t
                break
        if tier is None:
            tier = REWARD_TIERS[0]

        # Award gifts if paid mode
        gifts_won = []
        if self._paid_mode and tier["rewards"]:
            for tier_key, count in tier["rewards"]:
                tier_num = int(tier_key[-1])  # "tier1" -> 1
                pool = [g for g in GIFTS_BY_TIER.get(tier_num, []) if not g["id"].startswith("gift_bonanza_")]
                for _ in range(count):
                    if pool:
                        gift = random.choice(pool)
                        # Store as generic T1/T2/T3 gift in inventory
                        add_inventory_item(f"gift_bonanza_t{tier_num}", 1)
                        gifts_won.append(gift)

        # Update stats
        try:
            increment_gift_bonanza_stat("games_played")
            if self._paid_mode:
                increment_gift_bonanza_stat("games_paid")
            increment_gift_bonanza_stat("total_gifts_clicked", self._gifts_clicked)
            if pct >= 100.0:
                increment_gift_bonanza_stat("perfect_games")
            update_gift_bonanza_high_score(self._score)
            if gifts_won:
                increment_gift_bonanza_stat("total_gifts_won", len(gifts_won))
        except Exception:
            pass  # Stats tracking is non-critical

        # Show results modal
        self._show_results_modal(pct, tier, gifts_won)

    # ------------------------------------------------------------------
    # Results Modal
    # ------------------------------------------------------------------

    def _show_results_modal(self, pct, tier, gifts_won):
        """Show the end-of-game results popup."""
        cfg = self._cfg["results_modal"]

        content = BoxLayout(
            orientation="vertical",
            padding=[cfg["padding"], 8, cfg["padding"], 8],
            spacing=16,
        )

        # Title — pushed way up
        content.add_widget(Label(
            text="Gift Bonanza!",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size=cfg["title_font_size"],
            color=(0.92, 0.88, 0.78, 1),
            size_hint=(1, None), height=36,
            halign="center", valign="top",
        ))

        # Score
        content.add_widget(Label(
            text=f"Score: {self._score} / {self._max_possible} ({pct:.0f}%)",
            font_size=cfg["score_font_size"],
            color=(1, 0.85, 0.2, 0.9),
            size_hint=(1, None), height=34,
            halign="center", valign="top",
        ))

        # Tier
        content.add_widget(Label(
            text=f"Tier: {tier['label']}",
            font_size=cfg["tier_font_size"],
            color=(0.82, 0.78, 0.72, 1),
            size_hint=(1, None), height=28,
            halign="center", valign="top",
        ))

        # Rewards (if any)
        if gifts_won:
            reward_text = "Rewards Earned:"
            for g in gifts_won:
                reward_text += f"\n  - {g['name']} (T{g['tier']})"
            content.add_widget(Label(
                text=reward_text,
                font_size=cfg["reward_font_size"],
                color=(0.35, 0.85, 0.35, 1),
                size_hint=(1, None), height=22 * len(gifts_won) + 30,
                halign="center", valign="top",
            ))
        elif self._paid_mode:
            content.add_widget(Label(
                text="No rewards this time.\nBetter luck next round!",
                font_size=cfg["reward_font_size"],
                color=(0.55, 0.50, 0.60, 1),
                size_hint=(1, None), height=44,
                halign="center", valign="top",
            ))
        else:
            content.add_widget(Label(
                text="Free Play - No Prizes\nPlay for Prizes to earn real gifts!",
                font_size=cfg["reward_font_size"],
                color=(0.55, 0.50, 0.60, 1),
                size_hint=(1, None), height=44,
                halign="center", valign="top",
            ))

        # Flexible spacer — pushes content up, buttons stay at bottom
        from kivy.uix.widget import Widget
        content.add_widget(Widget(size_hint=(1, 1)))

        # Buttons
        btn_row = BoxLayout(
            orientation="horizontal",
            size_hint=(1, None), height=cfg["button_height"],
            spacing=8,
        )

        if self._paid_mode:
            currency = get_currency()
            again_text = f"Play Again ({PAID_ENTRY_COST})" if currency >= PAID_ENTRY_COST else "Not Enough Currency"
            again_btn = Button(
                text=again_text,
                font_size=cfg["button_font_size"],
                background_normal="",
                background_color=(0.28, 0.52, 0.28, 0.90) if currency >= PAID_ENTRY_COST else (0.25, 0.25, 0.25, 0.50),
                color=(1, 1, 1, 1),
            )
            if currency >= PAID_ENTRY_COST:
                again_btn.bind(on_release=self._play_again)
        else:
            again_btn = Button(
                text="Play Again (Free)",
                font_size=cfg["button_font_size"],
                background_normal="",
                background_color=(0.28, 0.52, 0.28, 0.90),
                color=(1, 1, 1, 1),
            )
            again_btn.bind(on_release=self._play_again)

        back_btn = Button(
            text="Back to Store",
            font_size=cfg["button_font_size"],
            background_normal="",
            background_color=(0.35, 0.30, 0.38, 0.90),
            color=(0.85, 0.80, 0.90, 1),
        )
        back_btn.bind(on_release=lambda _: self._go_to_store())

        btn_row.add_widget(again_btn)
        btn_row.add_widget(back_btn)
        content.add_widget(btn_row)

        popup = Popup(
            title="",
            content=content,
            size_hint=cfg["size_hint"],
            background_color=cfg["bg_color"],
            auto_dismiss=False,
        )
        popup.open()
        self._results_popup = popup

    def _play_again(self, *args):
        """Restart the game."""
        if self._results_popup:
            self._results_popup.dismiss()
            self._results_popup = None
        self._cleanup()
        self._score = 0
        self._elapsed = 0.0
        self._max_possible = 0
        self._show_arrival_modal()

    def _go_to_store(self):
        """Navigate back to the store screen."""
        if self._results_popup:
            self._results_popup.dismiss()
            self._results_popup = None
        self._cleanup()
        if self.manager:
            self.manager.current = "store"

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    def _show_message(self, title, message, on_dismiss=None):
        """Show a simple message popup."""
        content = BoxLayout(orientation="vertical", padding=15, spacing=10)
        content.add_widget(Label(text=message, halign="center", valign="middle"))
        close_btn = Button(text="OK", size_hint_y=0.3)
        popup = Popup(
            title=title, content=content,
            size_hint=(0.45, 0.28),
            background_color=(0.08, 0.06, 0.16, 0.97),
        )
        close_btn.bind(on_release=popup.dismiss)
        content.add_widget(close_btn)
        if on_dismiss:
            popup.bind(on_dismiss=lambda _: on_dismiss())
        popup.open()
