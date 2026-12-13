"""Trivia puzzle screen — unified interface for all 8 trivia game types.

Game type routing:
    1: RecallCardNamesGame   — TextInput, category checklist
    2: FlavorMCGame          — 5 MC buttons, auto-advance
    3: FlavorTypeGame        — TextInput, flavor text hint
    4: ChainGame             — TextInput, chain link display
    5: CardTextGame          — TextInput, rules text hint
    6: HangmanGame           — Letter buttons grid, name display
    7: ArtQuizGame           — Cropped image, timer, TextInput
    8: ManaCostTriviaGame    — Mana color palette, OK button, timer
"""

import os
import sys
import game_assets
from kivy.uix.screenmanager import Screen
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.image import Image as KivyImage
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.clock import Clock
from kivy.properties import StringProperty, NumericProperty, BooleanProperty
from kivy.core.window import Window

from game.ui.menu_button import BackMenuButton
from game.ui.layout_config import TRIVIA_PUZZLE_LAYOUT
from game.trivia.game_data import load_all_cards
from game.trivia.game_types import (
    RecallCardNamesGame,
    FlavorMCGame,
    FlavorTypeGame,
    ChainGame,
    CardTextGame,
    HangmanGame,
)
from game.trivia.mana_cost_trivia import (
    ManaCostTriviaGame,
    TIMER_SECONDS as MANA_TIMER_SECONDS,
    load_cards_with_mana_costs,
    MANA_COLOR_FILES,
)
from card_economy import (
    add_currency,
    mark_trivia_completed,
    unlock_item,
    get_trivia_progress,
)
from game.trivia.art_quiz import (
    ArtQuizRound,
    load_card_data,
    build_flat_art_mapping,
    calculate_total_reward,
    TIMER_SECONDS,
)
from unlockables_data import ICONS_BY_ID, CARDBACKS_BY_ID



# ===========================================================================
# Trivia Puzzle Screen
# ===========================================================================

class TriviaPuzzleScreen(Screen):
    """Unified puzzle screen driven by a game-type ID and optional category."""

    game_type_id = NumericProperty(0)   # 1–7
    category = StringProperty("")
    pool_size = NumericProperty(0)      # 0 = use full pool (games 2,3,5)
    difficulty = StringProperty("easy") # "easy", "medium", "hard" (game 8)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.game = None                # _BaseGame subclass instance
        self._flash_event = None
        self._art_quiz_round = None     # ArtQuizRound instance (Game 7)
        self._art_timer_event = None    # Clock schedule for art quiz timer
        self._art_timer_remaining = 0   # Seconds remaining
        self._art_card_data = None      # Card data dict for art quiz
        self._art_flat_mapping = None   # Flat art mapping for art quiz
        self._timer_remaining = 0       # General-purpose timer (games 1-5)
        self._timer_event = None        # Clock schedule for general timer
        self._timer_duration = 0        # Base duration for per-card reset
        self._feedback_event = None     # Clock schedule for feedback label hide

        # ── Root ──
        root = FloatLayout()

        # Background
        bg_cfg = TRIVIA_PUZZLE_LAYOUT["background"]
        self._bg = KivyImage(
            source=bg_cfg["source"],
            pos_hint=bg_cfg["pos_hint"],
            size_hint=bg_cfg["size_hint"],
            allow_stretch=bg_cfg["allow_stretch"],
            keep_ratio=bg_cfg["keep_ratio"],
        )
        root.add_widget(self._bg)

        # Question label
        qa = TRIVIA_PUZZLE_LAYOUT["question_area"]
        ql = TRIVIA_PUZZLE_LAYOUT["question_label"]
        self._question_label = Label(
            text="",
            font_name=ql["font_name"],
            font_size=ql["font_size"],
            color=ql["color"],
            halign=ql["halign"],
            size_hint=qa["size_hint"],
            pos_hint=qa["pos_hint"],
        )
        root.add_widget(self._question_label)

        # Hint label
        ha = TRIVIA_PUZZLE_LAYOUT["hint_area"]
        hl = TRIVIA_PUZZLE_LAYOUT["hint_label"]
        self._hint_label = Label(
            text="",
            font_name=hl["font_name"],
            font_size=hl["font_size"],
            color=hl["color"],
            halign=hl["halign"],
            size_hint=ha["size_hint"],
            pos_hint=ha["pos_hint"],
            text_size=(None, None),
        )
        root.add_widget(self._hint_label)

        # Answer area container (replaced per game type)
        aa = TRIVIA_PUZZLE_LAYOUT["answer_area"]
        self._answer_area = FloatLayout(
            size_hint=aa["size_hint"],
            pos_hint=aa["pos_hint"],
        )
        root.add_widget(self._answer_area)

        # Timer label (added AFTER answer area so it renders on top)
        ta = TRIVIA_PUZZLE_LAYOUT["timer_area"]
        tl = TRIVIA_PUZZLE_LAYOUT["timer_label"]
        self._timer_label = Label(
            text="",
            font_name=tl["font_name"],
            font_size=tl["font_size"],
            color=tl["color_normal"],
            halign="center",
            valign="middle",
            size_hint=ta["size_hint"],
            pos_hint=ta["pos_hint"],
        )
        root.add_widget(self._timer_label)

        # Checklist area
        ca = TRIVIA_PUZZLE_LAYOUT["checklist_area"]
        self._checklist_area = FloatLayout(
            size_hint=ca["size_hint"],
            pos_hint=ca["pos_hint"],
        )
        root.add_widget(self._checklist_area)

        # Back button
        ba = TRIVIA_PUZZLE_LAYOUT["back_button_area"]
        back_btn = BackMenuButton(
            text="Back",
            size_hint=ba["size_hint"],
            pos_hint=ba["pos_hint"],
        )
        back_btn.bind(on_release=self._go_back)
        root.add_widget(back_btn)

        # ── Feedback label (CORRECT / INCORRECT) — hidden by default ──
        self._feedback_label = Label(
            text="",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="48sp",
            color=(1, 1, 1, 1),
            halign="center",
            valign="middle",
            size_hint=(0.8, 0.2),
            pos_hint={"center_x": 0.5, "center_y": 0.78},
            opacity=0,
        )
        root.add_widget(self._feedback_label)

        # ── Timer penalty label (-3s) — hidden by default ──
        self._penalty_label = Label(
            text="",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="32sp",
            color=(0.95, 0.25, 0.25, 1.0),
            halign="center",
            valign="middle",
            size_hint=(0.3, 0.1),
            pos_hint={"center_x": 0.5, "center_y": 0.48},
            opacity=0,
        )
        root.add_widget(self._penalty_label)

        # ── Mana cost trivia (Game 8) state ──
        self._mana_counters = {}          # dict[COLOR] -> int
        self._mana_slot_widgets = {}      # dict[COLOR] -> dict of widget refs
        self._mana_timer_remaining = 0    # Seconds remaining
        self._mana_timer_event = None     # Clock schedule for mana timer
        self._mana_total_box = None        # BoxLayout with visual mana icon + xN display
        self._mana_palette_built = False  # Flag to avoid re-building each refresh

        # ── Completion popup overlay (hidden by default) ──
        self._popup_overlay = FloatLayout(
            size_hint=(1, 1),
            pos_hint={"x": 0, "y": 0},
        )
        # Semi-transparent dark bg
        self._popup_bg = Button(
            background_normal="",
            background_color=(0, 0, 0, 0.7),
            size_hint=(1, 1),
            pos_hint={"x": 0, "y": 0},
        )
        self._popup_overlay.add_widget(self._popup_bg)

        # Popup card
        cp_cfg = TRIVIA_PUZZLE_LAYOUT["completion_popup"]
        self._popup_card = BoxLayout(
            orientation="vertical",
            size_hint=cp_cfg["size_hint"],
            pos_hint={"center_x": 0.5, "center_y": 0.5},
            padding=24,
            spacing=16,
        )
        # Use a colored background via canvas
        with self._popup_card.canvas.before:
            from kivy.graphics import Color, RoundedRectangle
            self._popup_card._bg_color = Color(0.15, 0.10, 0.25, 0.95)
            self._popup_card._bg_rect = RoundedRectangle(
                size=self._popup_card.size,
                pos=self._popup_card.pos,
                radius=[16],
            )
            self._popup_card.bind(
                size=lambda inst, val: setattr(inst._bg_rect, "size", val),
                pos=lambda inst, val: setattr(inst._bg_rect, "pos", val),
            )

        self._popup_title = Label(
            text="Puzzle Complete!",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size=cp_cfg["title_font_size"],
            color=(0.95, 0.90, 0.55, 1.0),
            size_hint=(1, 0.25),
            halign="center",
            valign="middle",
        )
        self._popup_card.add_widget(self._popup_title)

        self._popup_detail = Label(
            text="",
            font_name=game_assets.font_path("Neuton-Regular.ttf"),
            font_size=cp_cfg["detail_font_size"],
            color=(0.85, 0.85, 0.85, 1.0),
            size_hint=(1, 0.40),
            halign="center",
            valign="middle",
        )
        self._popup_card.add_widget(self._popup_detail)

        popup_ok = Button(
            text="OK",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size=cp_cfg["button_font_size"],
            background_normal="",
            background_color=(0.25, 0.55, 0.30, 1.0),
            color=(1, 1, 1, 1),
            size_hint=(0.4, 0.20),
            pos_hint={"center_x": 0.5},
        )
        popup_ok.bind(on_release=self._dismiss_completion)
        self._popup_card.add_widget(popup_ok)

        self._popup_overlay.add_widget(self._popup_card)
        # NOTE: overlay starts OFF the widget tree — only added when
        # _show_popup() is called, so it doesn't block touches when hidden.

        self._root = root
        self.add_widget(root)

    # ──────────────────────────────────────────────────────────────────
    # Lifecycle
    # ──────────────────────────────────────────────────────────────────

    def on_pre_enter(self, *args):
        """Initialize the game when entering the screen."""
        self._setup_game()

    def on_leave(self, *args):
        """Clean up when leaving."""
        self._clear_flash()
        self._stop_timer()
        self._stop_art_timer()
        self._stop_mana_timer()
        if self._art_quiz_round:
            self._art_quiz_round._cleanup_current_crop()
            self._art_quiz_round = None
        if self.game and hasattr(self.game, "cleanup"):
            self.game.cleanup()
        self.game = None
        self._mana_palette_built = False

    # ──────────────────────────────────────────────────────────────────
    # Timer (games 1–5)
    # ──────────────────────────────────────────────────────────────────

    # Per-game timer durations in seconds.
    _GAME_1_DURATIONS = {
        "HEROINE": 900,   # 15 min
        "ITEM": 900,
        "EVENT": 900,
        "ACTION": 900,
        "CHARM": 450,     # 7.5 min
    }
    _GAME_4_DURATION = 180      # 3 min, resets on correct

    # Per-card timer durations for games 2, 3, 5 by (game_id, pool_size).
    # Smaller pool = easier = more time per card.
    _PER_CARD_TIMER = {
        2: {10: 12, 20: 10, 30: 8},     # Flavor MC (5 choices)
        3: {10: 60, 20: 50, 30: 40},    # Flavor Type (type name)
        5: {10: 30, 20: 25, 30: 20},    # Card Text (type name)
    }

    def _start_timer(self, duration):
        """Start (or restart) the countdown timer with *duration* seconds."""
        self._stop_timer()
        self._timer_duration = duration
        self._timer_remaining = duration
        self._update_timer_display()
        self._timer_event = Clock.schedule_interval(self._timer_tick, 1.0)

    def _stop_timer(self):
        """Cancel the general timer tick event (if running)."""
        if self._timer_event:
            self._timer_event.cancel()
            self._timer_event = None

    def _timer_tick(self, dt):
        """Decrement the general timer each second; fire expiry when zero."""
        self._timer_remaining -= 1
        if self._timer_remaining <= 0:
            self._timer_remaining = 0
            self._update_timer_display()
            self._stop_timer()
            self._on_timer_expire()
            return
        self._update_timer_display()

    def _update_timer_display(self):
        """Refresh the timer label text and colour based on urgency."""
        if self._timer_remaining <= 0:
            self._timer_label.text = "0:00"
            self._timer_label.color = TRIVIA_PUZZLE_LAYOUT["timer_label"]["color_critical"]
            return

        mins = int(self._timer_remaining) // 60
        secs = int(self._timer_remaining) % 60
        self._timer_label.text = f"{mins}:{secs:02d}"

        tl = TRIVIA_PUZZLE_LAYOUT["timer_label"]
        if self._timer_remaining <= 10:
            self._timer_label.color = tl["color_critical"]
        elif self._timer_remaining <= 30:
            self._timer_label.color = tl["color_warning"]
        else:
            self._timer_label.color = tl["color_normal"]

    def _on_timer_expire(self):
        """Handle timer expiry — behaviour varies by game type."""
        gid = int(self.game_type_id or 0)

        if gid in (1, 4):
            # Global-timer games — game over immediately with partial reward.
            self._show_time_up()
            return

        # Per-card timers (games 2, 3, 5) — loss, back to hub with no reward.
        self._refresh_ui()
        self._show_popup("Time's Up!", "You ran out of time.\nNo reward earned.")
        # Override dismiss to go to hub (not keep playing)
        return

    def _show_time_up(self):
        """Show a 'Time's Up' popup with partial rewards, then navigate."""
        self._stop_timer()  # Already stopped, but be defensive
        if self.game is None:
            self._go_back(None)
            return

        gid = int(self.game_type_id or 0)
        reward = 0

        if gid == 1:
            total = self.game.total if hasattr(self.game, "total") else 1
            guessed = len(self.game.guessed) if hasattr(self.game, "guessed") else 0
            full = self.game.get_reward() if hasattr(self.game, "get_reward") else 300
            reward = int(full * (guessed / max(total, 1)))
        elif gid == 4:
            links = len(self.game.completed_links) if hasattr(self.game, "completed_links") else 0
            total_links = len(self.game.chain) if hasattr(self.game, "chain") else 1
            full = self.game.get_reward() if hasattr(self.game, "get_reward") else 200
            reward = int(full * (links / max(total_links, 1)))

        if reward > 0:
            add_currency(reward)

        detail_lines = [
            "Time ran out!",
            f"Partial reward: {reward} coins",
        ]
        self._show_popup("Time's Up!", "\n".join(detail_lines))

    # ──────────────────────────────────────────────────────────────────
    # Game setup
    # ──────────────────────────────────────────────────────────────────

    def _setup_game(self):
        """Instantiate the correct game class based on game_type_id."""
        cards = load_all_cards()

        # Reset layout that may have been modified by Art Quiz
        aa = TRIVIA_PUZZLE_LAYOUT["answer_area"]
        self._answer_area.size_hint = aa["size_hint"]
        self._answer_area.pos_hint = aa["pos_hint"]
        ca = TRIVIA_PUZZLE_LAYOUT["checklist_area"]
        self._checklist_area.size_hint = ca["size_hint"]
        self._checklist_area.pos_hint = ca["pos_hint"]

        gid = int(self.game_type_id or 0)
        cat = (self.category or "").strip().upper()

        if gid == 1:
            if not cat:
                cat = "HEROINE"
            self.game = RecallCardNamesGame(cat, cards=cards)
        elif gid == 2:
            pool_sz = int(self.pool_size) if int(self.pool_size) > 0 else None
            self.game = FlavorMCGame(cards=cards, pool_size=pool_sz)
            self.game.start()
        elif gid == 3:
            pool_sz = int(self.pool_size) if int(self.pool_size) > 0 else None
            self.game = FlavorTypeGame(cards=cards, pool_size=pool_sz)
            self.game.start()
        elif gid == 4:
            self.game = ChainGame(cards=cards)
            if not self.game.start():
                # Chain generation failed — show error and go back
                self._question_label.text = "Chain Game Unavailable"
                self._hint_label.text = (
                    "Could not generate a chain of at least 4 links.\n"
                    "The card database may not have enough cards with\n"
                    "matching first/last letters."
                )
                self.game = None
                return
        elif gid == 5:
            pool_sz = int(self.pool_size) if int(self.pool_size) > 0 else None
            self.game = CardTextGame(cards=cards, pool_size=pool_sz)
            self.game.start()
        elif gid == 6:
            self.game = HangmanGame(cards=cards)
            self.game.start()
            # Apply hangman-specific layout overrides
            ha_cfg = TRIVIA_PUZZLE_LAYOUT.get("hangman", {})
            ha_area = ha_cfg.get("answer_area", {})
            if ha_area:
                self._answer_area.size_hint = ha_area.get("size_hint", aa["size_hint"])
                self._answer_area.pos_hint = ha_area.get("pos_hint", aa["pos_hint"])
            ha_checklist = ha_cfg.get("checklist_area", {})
            if ha_checklist:
                self._checklist_area.size_hint = ha_checklist.get("size_hint", ca["size_hint"])
                self._checklist_area.pos_hint = ha_checklist.get("pos_hint", ca["pos_hint"])
        elif gid == 7:
            # Art quiz — handled via separate flow
            self.game = None
            self._timer_label.text = ""  # Clear general-purpose timer from games 1-4
            self._setup_art_quiz(cards)
            return
        elif gid == 8:
            # Mana Cost Trivia
            pool_sz = int(self.pool_size) if int(self.pool_size) > 0 else 10
            self.game = ManaCostTriviaGame(
                cards=load_cards_with_mana_costs(),
                pool_size=pool_sz,
                difficulty=self.difficulty,
            )
            if self.game.pool_size == 0:
                self._question_label.text = "Mana Cost Trivia unavailable"
                self._hint_label.text = "No cards with mana cost data available."
                self.game = None
                return
            self.game.start_round()
        else:
            self.game = None
            return

        if self.game is None:
            return

        self._build_answer_ui()
        self._build_checklist()
        self._refresh_ui()

        # ── Start the appropriate timer ──
        if gid == 1:
            cat = (self.category or "").strip().upper()
            duration = self._GAME_1_DURATIONS.get(cat, 900)
            self._start_timer(duration)
        elif gid in (2, 3, 5):
            pool_sz = int(self.pool_size) if int(self.pool_size) > 0 else None
            tier_map = self._PER_CARD_TIMER.get(gid, {})
            duration = tier_map.get(pool_sz, tier_map.get(20, 30))
            self._start_timer(duration)
        elif gid == 4:
            self._start_timer(self._GAME_4_DURATION)
        elif gid == 8:
            # Mana Cost Trivia uses its own timer in the answer area
            self._timer_label.text = ""
            self._start_mana_timer()
        else:
            # Games 6 (Hangman), 7 (Art Quiz) — no general timer
            self._timer_label.text = ""

    # ──────────────────────────────────────────────────────────────────
    # Answer area builders
    # ──────────────────────────────────────────────────────────────────

    def _clear_answer_area(self):
        self._answer_area.clear_widgets()
        self._answer_area.canvas.after.clear()

    def _build_answer_ui(self):
        """Build the answer area based on game type."""
        self._clear_answer_area()

        gid = int(self.game_type_id or 0)

        if gid == 2:
            self._build_mc_buttons()
        elif gid == 6:
            self._build_hangman_ui()
        elif gid == 8:
            self._build_mana_palette()
        else:
            self._build_text_input()

    def _build_text_input(self):
        """Generic TextInput for games 1,3,4,5."""
        ti = TRIVIA_PUZZLE_LAYOUT["text_input"]
        self._text_input = TextInput(
            font_name=ti["font_name"],
            font_size=ti["font_size"],
            foreground_color=ti["foreground_color"],
            cursor_color=ti["cursor_color"],
            halign=ti["halign"],
            multiline=ti["multiline"],
            background_normal=ti["background_normal"],
            background_active=ti["background_active"],
            size_hint=(0.88, 0.40),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )
        self._text_input.bind(on_text_validate=self._on_text_submit)
        self._answer_area.add_widget(self._text_input)
        # Auto-focus so the user can type immediately.
        Clock.schedule_once(lambda dt: setattr(self._text_input, "focus", True), 0.1)

    def _build_mc_buttons(self):
        """Build 5 MC choice buttons for FlavorMCGame."""
        mb = TRIVIA_PUZZLE_LAYOUT["mc_button"]
        self._mc_buttons = []

        layout = BoxLayout(
            orientation="vertical",
            spacing=mb["spacing"],
            size_hint=(1, 1),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )

        for i in range(5):
            btn = Button(
                text="",
                font_name=mb["font_name"],
                font_size=mb["font_size"],
                background_normal="",
                background_color=mb["bg_color"],
                color=mb["text_color"],
                size_hint_y=mb["size_hint_y"],
            )
            btn.bind(on_release=self._on_mc_choice)
            btn.card_index = i
            self._mc_buttons.append(btn)
            layout.add_widget(btn)

        self._answer_area.add_widget(layout)

    def _build_hangman_ui(self):
        """Build hangman display + QWERTY letter button rows."""
        h_cfg = TRIVIA_PUZZLE_LAYOUT.get("hangman", {})
        keyboard = h_cfg.get("keyboard_layout", ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"])

        # Outer vertical layout: name display + letter grid
        outer = BoxLayout(
            orientation="vertical",
            spacing=h_cfg.get("spacing", 5),
            size_hint=(1, 1),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )

        # Name display
        hd = TRIVIA_PUZZLE_LAYOUT["hangman_display"]
        self._hangman_display = Label(
            text="",
            font_name=hd["font_name"],
            font_size=hd["font_size"],
            color=hd["color"],
            halign="center",
            size_hint=(1, h_cfg.get("display_size_hint_y", 0.18)),
        )
        outer.add_widget(self._hangman_display)

        # QWERTY keyboard rows inside a vertical BoxLayout
        lb = TRIVIA_PUZZLE_LAYOUT["letter_button"]
        row_sz_hint_y = lb.get("row_size_hint_y", 0.28)
        row_spacing = h_cfg.get("row_spacing", 4)

        keyboard_box = BoxLayout(
            orientation="vertical",
            spacing=row_spacing,
            size_hint=(1, h_cfg.get("grid_size_hint_y", 0.68)),
        )
        self._letter_buttons = {}

        for row_chars in keyboard:
            row = BoxLayout(
                orientation="horizontal",
                spacing=h_cfg.get("spacing", 5),
                size_hint=(1, row_sz_hint_y),
            )
            for ch in row_chars:
                btn = Button(
                    text=ch,
                    font_name=lb["font_name"],
                    font_size=lb["font_size"],
                    background_normal="",
                    background_color=lb["bg_color_unused"],
                    color=lb["text_color"],
                )
                btn.bind(on_release=self._on_letter_guess)
                btn.letter = ch
                self._letter_buttons[ch] = btn
                row.add_widget(btn)
            keyboard_box.add_widget(row)

        outer.add_widget(keyboard_box)

        # Vowel rule label
        self._hangman_rule_label = Label(
            text="Vowels (A,E,I,O,U) cost 2 guesses",
            font_name=lb["font_name"],
            font_size="14sp",
            color=(1.0, 0.85, 0.40, 0.90),
            halign="center",
            valign="middle",
            size_hint=(1, h_cfg.get("rule_label_size_hint_y", 0.04)),
        )
        outer.add_widget(self._hangman_rule_label)

        # Also allow full-name guess via TextInput below the grid
        ti = TRIVIA_PUZZLE_LAYOUT["text_input"]
        self._text_input = TextInput(
            hint_text="Or type full card name...",
            font_name=ti["font_name"],
            font_size="20sp",
            foreground_color=ti["foreground_color"],
            cursor_color=ti["cursor_color"],
            halign=ti["halign"],
            multiline=ti["multiline"],
            background_normal=ti["background_normal"],
            background_active=ti["background_active"],
            size_hint=(1, h_cfg.get("input_size_hint_y", 0.12)),
        )
        self._text_input.bind(on_text_validate=self._on_text_submit)
        outer.add_widget(self._text_input)

        self._answer_area.add_widget(outer)
        # Auto-focus the text input so the user can type immediately.
        Clock.schedule_once(lambda dt: setattr(self._text_input, "focus", True), 0.15)

    # ──────────────────────────────────────────────────────────────────
    # Checklist
    # ──────────────────────────────────────────────────────────────────

    def _build_checklist(self):
        """Build the checklist area (ScrollView with grid)."""
        self._checklist_area.clear_widgets()
        self._checklist_grid = None

    def _update_checklist(self):
        """Refresh the checklist contents."""
        if self.game is None:
            return

        gid = int(self.game_type_id or 0)
        self._checklist_area.clear_widgets()

        if gid == 1:
            self._build_recall_checklist()
        elif gid in (4,):
            self._build_chain_checklist()
        elif gid == 6:
            self._build_hangman_checklist()
        # Other games just show progress in question label

    def _build_recall_checklist(self):
        """Show all correctly guessed names for recall game."""
        guessed_names = self.game.get_guessed_names()
        total = self.game.total
        remaining = total - len(guessed_names)

        # Header
        ch = TRIVIA_PUZZLE_LAYOUT["checklist_header"]
        header = Label(
            text=f"[{len(guessed_names)} / {total}] Guessed",
            font_name=ch["font_name"],
            font_size=ch["font_size"],
            color=ch["color"],
            size_hint=(1, 0.08),
            pos_hint={"top": 1.0},
        )
        self._checklist_area.add_widget(header)

        # ScrollView with grid
        sv = ScrollView(
            size_hint=(1, 0.9),
            pos_hint={"top": 0.92},
        )
        ci = TRIVIA_PUZZLE_LAYOUT["checklist_item"]
        grid = GridLayout(
            cols=2,
            spacing=4,
            padding=8,
            size_hint_y=None,
        )
        grid.bind(minimum_height=grid.setter("height"))

        # Show guessed names
        for name in guessed_names:
            grid.add_widget(Label(
                text=f"· {name}",
                font_name=ci["font_name"],
                font_size=ci["font_size"],
                color=ci["color_correct"],
                size_hint_y=None,
                height=30,
                halign="left",
                text_size=(None, None),
            ))

        # Show empty slots
        for _ in range(max(0, remaining)):
            grid.add_widget(Label(
                text="---",
                font_name=ci["font_name"],
                font_size=ci["font_size"],
                color=ci["color_empty"],
                size_hint_y=None,
                height=30,
            ))

        sv.add_widget(grid)
        self._checklist_area.add_widget(sv)

    def _build_chain_checklist(self):
        """Show all chain links — guessed cards marked, unguessed as placeholders."""
        if not hasattr(self.game, "get_full_chain_status"):
            return

        chain_status = self.game.get_full_chain_status()
        if not chain_status:
            return

        guessed_count = sum(1 for _, is_guessed in chain_status if is_guessed)
        total = len(chain_status)

        ch = TRIVIA_PUZZLE_LAYOUT["checklist_header"]
        header = Label(
            text=f"Chain — {guessed_count} / {total} links",
            font_name=ch["font_name"],
            font_size=ch["font_size"],
            color=ch["color"],
            size_hint=(1, 0.08),
            pos_hint={"top": 1.0},
        )
        self._checklist_area.add_widget(header)

        sv = ScrollView(
            size_hint=(1, 0.9),
            pos_hint={"top": 0.92},
        )
        ci = TRIVIA_PUZZLE_LAYOUT["checklist_item"]
        grid = GridLayout(
            cols=1,
            spacing=2,
            padding=8,
            size_hint_y=None,
        )
        grid.bind(minimum_height=grid.setter("height"))

        for i, (card, is_guessed) in enumerate(chain_status):
            arrow = " » " if i > 0 else ""
            if is_guessed:
                grid.add_widget(Label(
                    text=f"{arrow}· {card['name']}",
                    font_name=ci["font_name"],
                    font_size=ci["font_size"],
                    color=ci["color_correct"],
                    size_hint_y=None,
                    height=30,
                    halign="left",
                ))
            else:
                grid.add_widget(Label(
                    text=f"{arrow}---",
                    font_name=ci["font_name"],
                    font_size=ci["font_size"],
                    color=ci["color_empty"],
                    size_hint_y=None,
                    height=30,
                    halign="left",
                ))

        sv.add_widget(grid)
        self._checklist_area.add_widget(sv)

    def _build_hangman_checklist(self):
        """Show cards correctly guessed in hangman."""
        completed = self.game.completed_cards
        if not completed:
            return

        ch = TRIVIA_PUZZLE_LAYOUT["checklist_header"]
        header = Label(
            text=f"Guessed: {len(completed)} card{'s' if len(completed) != 1 else ''}",
            font_name=ch["font_name"],
            font_size=ch["font_size"],
            color=ch["color"],
            size_hint=(1, 0.08),
            pos_hint={"top": 1.0},
        )
        self._checklist_area.add_widget(header)

        sv = ScrollView(
            size_hint=(1, 0.9),
            pos_hint={"top": 0.92},
        )
        ci = TRIVIA_PUZZLE_LAYOUT["checklist_item"]
        grid = GridLayout(
            cols=2,
            spacing=4,
            padding=8,
            size_hint_y=None,
        )
        grid.bind(minimum_height=grid.setter("height"))

        for card in completed:
            grid.add_widget(Label(
                text=f"· {card['name']}",
                font_name=ci["font_name"],
                font_size=ci["font_size"],
                color=ci["color_correct"],
                size_hint_y=None,
                height=30,
                halign="left",
            ))

        sv.add_widget(grid)
        self._checklist_area.add_widget(sv)

    # ──────────────────────────────────────────────────────────────────
    # UI refresh
    # ──────────────────────────────────────────────────────────────────

    def _refresh_ui(self):
        """Update all labels to reflect current game state."""
        if self.game is None:
            return

        self._question_label.text = self.game.get_question_text()
        self._hint_label.text = self.game.get_hint_text()
        self._update_checklist()

        gid = int(self.game_type_id or 0)

        # Update MC buttons
        if gid == 2:
            choices = self.game.get_current_choices()
            for i, btn in enumerate(self._mc_buttons):
                if i < len(choices):
                    btn.text = choices[i].get("name", "???")
                    btn.card_number = choices[i].get("card_number", 0)
                    btn.disabled = False
                    btn.background_color = TRIVIA_PUZZLE_LAYOUT["mc_button"]["bg_color"]
                else:
                    btn.text = ""
                    btn.disabled = True

        # Update hangman display
        if gid == 6:
            self._hangman_display.text = self.game.get_display_name()
            guessed = self.game.guessed_letters
            remaining = self.game.MAX_WRONG - self.game.wrong_guesses
            for ch, btn in self._letter_buttons.items():
                if ch.lower() in guessed:
                    btn.background_color = TRIVIA_PUZZLE_LAYOUT["letter_button"]["bg_color_used"]
                    btn.disabled = True
                else:
                    btn.background_color = TRIVIA_PUZZLE_LAYOUT["letter_button"]["bg_color_unused"]
                    # Vowels unchoosable with <2 guesses left
                    if ch.lower() in self.game.VOWELS and remaining < 2:
                        btn.disabled = True
                    else:
                        btn.disabled = False

        # Update mana palette (game 8) — reset counters for new card
        if gid == 8 and self._mana_palette_built:
            self._reset_mana_counters()

        # Check completion
        if self.game.is_complete() and gid != 8:
            # Game 8 handles completion separately via _mana_round_end()
            self._show_completion()
        elif gid == 6 and self.game.is_game_over():
            self._show_hangman_game_over()

    # ──────────────────────────────────────────────────────────────────
    # Input handling
    # ──────────────────────────────────────────────────────────────────

    def _on_text_submit(self, instance):
        """Handle Enter key on TextInput."""
        guess = instance.text.strip()
        if not guess:
            # Re-focus even on empty submit.
            Clock.schedule_once(lambda dt: setattr(instance, "focus", True), 0.05)
            return

        if self.game is None:
            return

        gid = int(self.game_type_id or 0)

        # Hangman passes through its own handler (handles both letters and full names)
        if gid == 6:
            self._handle_hangman_guess(guess.lower(), instance)
            instance.text = ""
            Clock.schedule_once(lambda dt: setattr(instance, "focus", True), 0.05)
            return

        ok, msg = self.game.check_guess(guess)

        if ok:
            self._flash_input((0.25, 0.85, 0.35, 1.0), 0.5)
            instance.text = ""
            advanced = self.game.advance()
            # Game 4: reset the 3‑min timer only when the cursor actually advances.
            gid_now = int(self.game_type_id or 0)
            if gid_now == 4 and advanced and self.game and not self.game.is_complete():
                self._start_timer(self._GAME_4_DURATION)
            # Games 3, 5: per‑card timer resets only when the card advances.
            elif gid_now in (3, 5) and self.game and not self.game.is_complete():
                self._start_timer(self._timer_duration)
        else:
            if "Already guessed" in msg:
                self._flash_input(TRIVIA_PUZZLE_LAYOUT["already_guessed_flash_color"],
                                  TRIVIA_PUZZLE_LAYOUT["already_guessed_flash_duration"])
            else:
                self._flash_input(TRIVIA_PUZZLE_LAYOUT["wrong_flash_color"],
                                  TRIVIA_PUZZLE_LAYOUT["wrong_flash_duration"])

            # MC auto-advance: check if the game already advanced
            gid = int(self.game_type_id or 0)
            if gid == 2:
                # FlavorMCGame may have auto-advanced internally
                self.game.advance()

            instance.text = ""

        self._refresh_ui()
        # Re-focus so the user can keep typing without clicking.
        Clock.schedule_once(lambda dt: setattr(instance, "focus", True), 0.05)

    def _on_mc_choice(self, instance):
        """Handle MC button press."""
        if self.game is None:
            return

        card_num = getattr(instance, "card_number", 0)
        ok, msg = self.game.check_guess(str(card_num))

        if ok:
            # Flash green
            instance.background_color = (0.25, 0.85, 0.35, 0.90)
            Clock.schedule_once(lambda dt: setattr(instance, "background_color",
                TRIVIA_PUZZLE_LAYOUT["mc_button"]["bg_color"]), 0.5)
            self._show_feedback("CORRECT!", (0.25, 0.85, 0.35, 1.0))
        else:
            # Flash red
            instance.background_color = TRIVIA_PUZZLE_LAYOUT["wrong_flash_color"]
            Clock.schedule_once(lambda dt: setattr(instance, "background_color",
                TRIVIA_PUZZLE_LAYOUT["mc_button"]["bg_color"]),
                TRIVIA_PUZZLE_LAYOUT["wrong_flash_duration"])
            self._show_feedback("INCORRECT", (0.95, 0.30, 0.30, 1.0))

            # Penalty: remove 3 seconds from timer on wrong guess.
            gid_now = int(self.game_type_id or 0)
            if gid_now == 2:
                self._flash_penalty()
                self._timer_remaining = max(0, self._timer_remaining - 3)
                self._update_timer_display()
                if self._timer_remaining <= 0:
                    self._stop_timer()
                    self._on_timer_expire()
                    return

        # Advance (load next card from pool)
        self.game.advance()
        self._refresh_ui()

        # Per‑card timer for game 2 — reset only on correct answers.
        # Wrong guesses shuffle the card to the back and cost -3s, but don't extend time.
        gid_now = int(self.game_type_id or 0)
        if gid_now == 2 and ok and self.game and not self.game.is_complete():
            self._start_timer(self._timer_duration)

    def _on_letter_guess(self, instance):
        """Handle letter button press for Hangman."""
        if self.game is None:
            return

        letter = instance.letter
        self._handle_hangman_guess(letter.lower(), instance)

    def _handle_hangman_guess(self, letter_lower, widget=None):
        """Process a hangman letter guess."""
        ok, msg, extra = self.game.check_guess(letter_lower)

        if extra.get("already_guessed"):
            # Yellow flash
            if widget and hasattr(widget, "background_color"):
                widget.background_color = TRIVIA_PUZZLE_LAYOUT["already_guessed_flash_color"]
                Clock.schedule_once(lambda dt: setattr(widget, "background_color",
                    TRIVIA_PUZZLE_LAYOUT["letter_button"]["bg_color_used"]),
                    TRIVIA_PUZZLE_LAYOUT["already_guessed_flash_duration"])
        elif extra.get("vowel_blocked"):
            # Amber flash — vowel blocked (via text input; buttons already disabled)
            if widget and hasattr(widget, "background_color"):
                widget.background_color = (1.0, 0.65, 0.0, 0.90)
                Clock.schedule_once(lambda dt: setattr(widget, "background_color",
                    TRIVIA_PUZZLE_LAYOUT["letter_button"]["bg_color_unused"]),
                    0.4)
        elif ok:
            # Correct letter or complete
            if extra.get("complete"):
                # Card completed — pay out immediately and advance
                add_currency(self.game.get_reward())
                self.game.advance()
        else:
            # Wrong guess
            if widget and hasattr(widget, "background_color"):
                widget.background_color = TRIVIA_PUZZLE_LAYOUT["wrong_flash_color"]
                Clock.schedule_once(lambda dt: setattr(widget, "background_color",
                    TRIVIA_PUZZLE_LAYOUT["letter_button"]["bg_color_used"]),
                    TRIVIA_PUZZLE_LAYOUT["wrong_flash_duration"])

        self._refresh_ui()

    # ──────────────────────────────────────────────────────────────────
    # Flash effects
    # ──────────────────────────────────────────────────────────────────

    def _flash_input(self, color, duration):
        """Flash the TextInput background."""
        if not hasattr(self, "_text_input") or self._text_input is None:
            return
        # Kivy TextInput doesn't have a simple background flash;
        # instead we change the foreground color briefly.
        original_fg = self._text_input.foreground_color
        self._text_input.foreground_color = color
        Clock.schedule_once(
            lambda dt: setattr(self._text_input, "foreground_color", original_fg),
            duration,
        )

    def _clear_flash(self):
        if self._flash_event:
            self._flash_event.cancel()
            self._flash_event = None
        if self._feedback_event:
            self._feedback_event.cancel()
            self._feedback_event = None

    def _show_feedback(self, text, color, duration=1.2):
        """Show a brief CORRECT/INCORRECT feedback label that auto-hides."""
        self._feedback_label.text = text
        self._feedback_label.color = color
        self._feedback_label.opacity = 1
        if self._feedback_event:
            self._feedback_event.cancel()
        self._feedback_event = Clock.schedule_once(
            lambda dt: setattr(self._feedback_label, "opacity", 0), duration)

    def _flash_penalty(self):
        """Show a brief -3s penalty popup near the timer that fades out."""
        self._penalty_label.text = "-3s"
        self._penalty_label.opacity = 1
        Clock.schedule_once(lambda dt: setattr(self._penalty_label, "opacity", 0), 0.8)

    # ──────────────────────────────────────────────────────────────────
    # Mana Cost Trivia (Game 8) — Palette & Timer
    # ──────────────────────────────────────────────────────────────────

    def _build_mana_palette(self):
        """Build the 6-color mana palette with +/- counters, total display, OK button, and timer."""
        self._mana_palette_built = True
        mp = TRIVIA_PUZZLE_LAYOUT["mana_palette"]

        # Override answer area size/pos
        aa_cfg = mp["answer_area"]
        self._answer_area.size_hint = aa_cfg["size_hint"]
        self._answer_area.pos_hint = aa_cfg["pos_hint"]

        # ── Timer label (top of answer area) ──
        tm = mp["timer"]
        self._mana_timer_label = Label(
            text="",
            font_name=tm["font_name"],
            font_size=tm["font_size"],
            color=tm["color"],
            size_hint=tm["size_hint"],
            pos_hint=tm["pos_hint"],
            halign="center",
            valign="middle",
        )
        self._answer_area.add_widget(self._mana_timer_label)

        # ── Color palette grid (2 rows x 3 cols) ──
        slot_cfg = mp["slot"]
        palette_grid = GridLayout(
            rows=2,
            cols=3,
            spacing=8,
            size_hint=(0.9, 0.42),
            pos_hint={"center_x": 0.5, "center_y": 0.62},
        )

        self._mana_counters = {}
        self._mana_slot_widgets = {}

        for color in ManaCostTriviaGame.MANA_COLORS:
            icon_file = MANA_COLOR_FILES[color]
            icon_path = game_assets.card_art_path(os.path.join("flats", "pngs", icon_file))
            print(f"[mana_cost_trivia] Loading icon: {icon_path} (exists: {os.path.exists(icon_path)})")
            self._mana_counters[color] = 0

            # Vertical slot layout
            slot = BoxLayout(
                orientation="vertical",
                spacing=2,
                size_hint_y=mp.get("slot_size_hint_y", 1),
            )

            # Color background
            with slot.canvas.before:
                from kivy.graphics import Color, RoundedRectangle
                slot._bg_c = Color(0.15, 0.12, 0.22, 0.70)
                slot._bg_r = RoundedRectangle(
                    size=slot.size, pos=slot.pos, radius=[6]
                )
            slot.bind(
                size=lambda w, s: setattr(w._bg_r, "size", s),
                pos=lambda w, p: setattr(w._bg_r, "pos", p),
            )

            # Mana icon
            icon = KivyImage(
                source=icon_path,
                size_hint=(None, None),
                size=slot_cfg["icon_size"],
                pos_hint={"center_x": 0.5},
            )
            slot.add_widget(icon)

            # Counter label
            counter_label = Label(
                text="0",
                font_name=slot_cfg["counter_font_name"],
                font_size=slot_cfg["counter_font_size"],
                color=slot_cfg["counter_color"],
                halign="center",
                valign="middle",
                size_hint=(1, 0.35),
            )
            slot.add_widget(counter_label)

            # [-] [+] button row
            btn_row = BoxLayout(
                orientation="horizontal",
                spacing=4,
                size_hint=(1, 0.30),
            )

            minus_btn = Button(
                text="-",
                font_name=slot_cfg["counter_font_name"],
                font_size=slot_cfg["counter_font_size"],
                size_hint=(0.5, 1),
                background_normal="",
                background_color=slot_cfg["minus_bg"],
                color=slot_cfg["btn_color"],
            )
            minus_btn.mana_color = color
            minus_btn.bind(on_release=self._on_mana_minus)
            btn_row.add_widget(minus_btn)

            plus_btn = Button(
                text="+",
                font_name=slot_cfg["counter_font_name"],
                font_size=slot_cfg["counter_font_size"],
                size_hint=(0.5, 1),
                background_normal="",
                background_color=slot_cfg["plus_bg"],
                color=slot_cfg["btn_color"],
            )
            plus_btn.mana_color = color
            plus_btn.bind(on_release=self._on_mana_plus)
            btn_row.add_widget(plus_btn)

            slot.add_widget(btn_row)

            palette_grid.add_widget(slot)

            self._mana_slot_widgets[color] = {
                "icon": icon,
                "counter_label": counter_label,
                "minus": minus_btn,
                "plus": plus_btn,
                "slot": slot,
            }

        self._answer_area.add_widget(palette_grid)

        # ── Total display (visual mana icon + xN row) ──
        td = mp["total_display"]
        self._mana_total_box = BoxLayout(
            orientation="horizontal",
            spacing=6,
            size_hint=td["size_hint"],
            pos_hint=td["pos_hint"],
            padding=[20, 0, 20, 0],
        )
        # Background for the total box
        with self._mana_total_box.canvas.before:
            from kivy.graphics import Color, RoundedRectangle
            self._mana_total_box._bg_c = Color(0.12, 0.10, 0.20, 0.60)
            self._mana_total_box._bg_r = RoundedRectangle(
                size=self._mana_total_box.size,
                pos=self._mana_total_box.pos,
                radius=[8],
            )
        self._mana_total_box.bind(
            size=lambda w, s: setattr(w._bg_r, "size", s),
            pos=lambda w, p: setattr(w._bg_r, "pos", p),
        )
        self._answer_area.add_widget(self._mana_total_box)

        # ── OK button ──
        okb = mp["ok_button"]
        ok_btn = Button(
            text="OK",
            font_name=okb["font_name"],
            font_size=okb["font_size"],
            background_normal="",
            background_color=okb["bg_color"],
            color=okb["text_color"],
            size_hint=okb["size_hint"],
            pos_hint=okb["pos_hint"],
        )
        ok_btn.bind(on_release=self._on_mana_cost_submit)
        self._answer_area.add_widget(ok_btn)

        # ── Reset checklist area to empty for game 8 ──
        self._checklist_area.clear_widgets()
        self._checklist_area.size_hint = (0, 0)

    def _reset_mana_counters(self):
        """Reset all mana counters to 0 and update the display."""
        for color in self._mana_counters:
            self._mana_counters[color] = 0
        self._update_mana_counter_displays()

    def _update_mana_counter_displays(self):
        """Refresh all counter labels and total display."""
        for color, val in self._mana_counters.items():
            widgets = self._mana_slot_widgets.get(color)
            if widgets:
                widgets["counter_label"].text = str(val)
        self._rebuild_mana_total_display()

    def _rebuild_mana_total_display(self):
        """Rebuild the visual total display: small mana icons + xN labels for each color with count > 0."""
        self._mana_total_box.clear_widgets()

        # Check if any counters are non-zero
        non_zero = {c: v for c, v in self._mana_counters.items() if v > 0}
        td_cfg = TRIVIA_PUZZLE_LAYOUT["mana_palette"]["total_display"]
        if not non_zero:
            blank = Label(
                text="—",
                font_name=game_assets.font_path("Neuton-Regular.ttf"),
                font_size="22sp",
                color=(0.60, 0.55, 0.65, 0.60),
                size_hint=(1, 1),
                halign="center",
                valign="middle",
            )
            self._mana_total_box.add_widget(blank)
            return

        # Filter colors that have count > 0 in MANA_COLORS order
        for color in ManaCostTriviaGame.MANA_COLORS:
            count = non_zero.get(color, 0)
            if count == 0:
                continue

            icon_file = MANA_COLOR_FILES[color]
            icon_path = game_assets.card_art_path(os.path.join("flats", "pngs", icon_file))

            item = BoxLayout(
                orientation="horizontal",
                spacing=2,
                size_hint=(None, 1),
                width=td_cfg["item_width"],
            )

            mini_icon = KivyImage(
                source=icon_path,
                size_hint=(None, None),
                size=td_cfg["mini_icon_size"],
                pos_hint={"center_y": 0.5},
            )
            item.add_widget(mini_icon)

            x_label = Label(
                text=f"x{count}",
                font_name=game_assets.font_path("Neuton-Bold.ttf"),
                font_size="18sp",
                color=(0.95, 0.90, 0.55, 1.0),
                size_hint=(None, 1),
                width=td_cfg["label_width"],
                halign="left",
                valign="middle",
            )
            item.add_widget(x_label)

            self._mana_total_box.add_widget(item)

    def _on_mana_plus(self, instance):
        """Increment a mana color counter (max 10)."""
        color = instance.mana_color
        if self._mana_counters.get(color, 0) < 10:
            self._mana_counters[color] = self._mana_counters.get(color, 0) + 1
            self._update_mana_counter_displays()

    def _on_mana_minus(self, instance):
        """Decrement a mana color counter (min 0)."""
        color = instance.mana_color
        if self._mana_counters.get(color, 0) > 0:
            self._mana_counters[color] = self._mana_counters.get(color, 0) - 1
            self._update_mana_counter_displays()

    def _on_mana_cost_submit(self, instance):
        """Handle OK button press — submit current counter values to the game."""
        if self.game is None:
            return

        submitted = dict(self._mana_counters)
        ok, msg = self.game.check_guess(submitted)

        if ok:
            self._show_feedback("CORRECT!", (0.25, 0.85, 0.35, 1.0))
        else:
            self._show_feedback("INCORRECT", (0.95, 0.30, 0.30, 1.0))
            # Penalty: remove 3 seconds from mana timer on wrong guess
            self._flash_penalty()
            self._mana_timer_remaining = max(0, self._mana_timer_remaining - 3)
            self._update_mana_timer_display()
            if self._mana_timer_remaining <= 0:
                self._stop_mana_timer()
                self._mana_timer_expire()
                return

        # Advance to next card
        self.game.advance()
        self._refresh_ui()

        # Check for round completion
        if self.game and self.game.is_round_complete():
            self._stop_mana_timer()
            self._mana_round_end()
            return

        # Reset counters for next card
        self._reset_mana_counters()

    # ── Mana Timer ────────────────────────────────────────────────────

    def _start_mana_timer(self):
        """Start the 5-minute countdown timer for the mana trivia round."""
        self._stop_mana_timer()
        self._mana_timer_remaining = MANA_TIMER_SECONDS
        self._update_mana_timer_display()
        self._mana_timer_event = Clock.schedule_interval(self._mana_timer_tick, 1.0)

    def _stop_mana_timer(self):
        """Cancel the mana trivia timer tick event."""
        if self._mana_timer_event:
            self._mana_timer_event.cancel()
            self._mana_timer_event = None

    def _mana_timer_tick(self, dt):
        """Decrement the mana timer each second; fire expiry when zero."""
        self._mana_timer_remaining -= 1
        if self._mana_timer_remaining <= 0:
            self._mana_timer_remaining = 0
            self._update_mana_timer_display()
            self._stop_mana_timer()
            self._mana_timer_expire()
            return
        self._update_mana_timer_display()

    def _update_mana_timer_display(self):
        """Refresh the mana timer label — m:ss format."""
        if self._mana_timer_remaining <= 0:
            if hasattr(self, "_mana_timer_label"):
                self._mana_timer_label.text = "0:00"
            return

        mins = int(self._mana_timer_remaining) // 60
        secs = int(self._mana_timer_remaining) % 60
        if hasattr(self, "_mana_timer_label"):
            self._mana_timer_label.text = f"{mins}:{secs:02d}"

        # Show card type hint in last 5 seconds
        if self._mana_timer_remaining <= 5 and self.game:
            ct = self.game.get_current_card_type()
            if ct:
                self._hint_label.text = f"HINT — Card Type: {ct}"

    def _mana_timer_expire(self):
        """Handle mana trivia timer expiry — partial results, back to hub."""
        if self.game is None:
            return
        self._mana_round_end()

    def _mana_round_end(self):
        """Handle mana trivia round completion / timer expiry with reward."""
        if self.game is None:
            return

        results = self.game.get_results(self._mana_timer_remaining)
        total_reward = results["total_reward"]

        # Deliver reward
        add_currency(total_reward)

        # Build results summary
        correct = results["total_correct"]
        card_count = results["total_count"]
        accuracy = int(results["accuracy"] * 100)
        base = results["base_reward"]
        bonus = results["time_bonus"]

        if correct >= card_count:
            title = "Round Complete!"
        else:
            title = "Time's Up!"

        detail_lines = [
            f"You identified {correct} / {card_count} cards",
            f"Accuracy: {accuracy}%",
            f"Base reward: {base}",
            f"Time bonus: {bonus}",
            f"Total earned: {total_reward} coins",
        ]

        self._show_popup(title, "\n".join(detail_lines))

    # ──────────────────────────────────────────────────────────────────
    # Completion popup
    # ──────────────────────────────────────────────────────────────────

    def _show_completion(self):
        """Handle game completion with reward delivery and popup."""
        self._stop_timer()  # Stop timer on normal completion
        if self.game is None:
            return

        gid = int(self.game_type_id or 0)
        category = (self.category or "").strip().upper()

        # Determine progress key for one-time games
        progress_key = None
        detail_lines = []
        cosmetic_unlocked = None

        # ── Per-session games (2, 3, 5) — flat round completion reward ──
        if gid in (2, 3, 5):
            reward = self.game.get_reward()
            add_currency(reward)
            detail_lines.append(f"Reward: {reward} coins")
            self._show_popup("Session Complete!", "\n".join(detail_lines))
            return

        # ── Game 1 (Recall) and other one-time games (4) ──
        if gid == 1:
            reward = self.game.get_reward() if hasattr(self.game, "get_reward") else 300
            # Recall game — mark specific category
            cat_map = {
                "HEROINE": "recall_heroines",
                "ITEM": "recall_items",
                "EVENT": "recall_events",
                "ACTION": "recall_actions",
                "CHARM": "recall_charms",
            }
            progress_key = cat_map.get(category)
            detail_lines.append(f"Category: {category}")

            # Check if all Game 1 categories are now done
            if progress_key:
                mark_trivia_completed(progress_key)
            all_trivia = get_trivia_progress()
            if all(all_trivia.get(pid, False) for pid in [
                "recall_heroines", "recall_items", "recall_events",
                "recall_charms", "recall_actions"
            ]):
                cosmetic_unlocked = "icon_trivia_master"
        else:
            # Game 4 (Chain) — flat reward
            reward = self.game.get_reward() if hasattr(self.game, "get_reward") else 0

        # Mark one-time completion
        if progress_key:
            mark_trivia_completed(progress_key)

        # Deliver currency
        add_currency(reward)
        detail_lines.append(f"Reward: {reward} coins")

        # Check for cosmetic unlock (game 1 categories only)
        if gid == 1:
            all_trivia = get_trivia_progress()
            one_time_keys = [
                "recall_heroines", "recall_items", "recall_events",
                "recall_charms", "recall_actions",
            ]
            if all_trivia and all(all_trivia.get(pid, False) for pid in one_time_keys):
                item = CARDBACKS_BY_ID.get("cb_trivia_scholar")
                if item:
                    unlock_item("cb_trivia_scholar")
                    detail_lines.append(f"Unlocked: {item['name']}!")

        # Unlock icon_trivia_master if all Game 1 categories done
        if cosmetic_unlocked:
            icon_item = ICONS_BY_ID.get(cosmetic_unlocked)
            if icon_item:
                unlock_item(cosmetic_unlocked)
                detail_lines.append(f"Unlocked: {icon_item['name']}!")

        self._show_popup("Puzzle Complete!", "\n".join(detail_lines))

    def _show_hangman_game_over(self):
        """Show game over popup for hangman."""
        self._stop_timer()  # Stop general timer (unused for hangman, but safe)
        if self.game is None:
            return

        reward = self.game.total_correct * self.game.get_reward()
        card_name = ""
        if self.game.current_card:
            card_name = self.game.current_card['name']

        # Currency already delivered per-card in _handle_hangman_guess.

        detail_lines = [
            f"The card was: {card_name}" if card_name else "",
            f"Cards guessed: {self.game.total_correct}",
            f"Earned: {reward} coins",
        ]

        self._show_popup("Game Over", "\n".join(line for line in detail_lines if line))

    def _show_popup(self, title, detail):
        """Display the completion popup overlay."""
        self._popup_title.text = title
        self._popup_detail.text = detail
        # Only add overlay to tree when actually showing it.
        if self._popup_overlay.parent is None:
            self._root.add_widget(self._popup_overlay)
        self._popup_overlay.opacity = 1
        self._popup_overlay.disabled = False

    def _dismiss_completion(self, instance):
        """Dismiss the completion popup and return to hub."""
        # Remove overlay from tree so it no longer blocks touches.
        if self._popup_overlay.parent is not None:
            self._popup_overlay.parent.remove_widget(self._popup_overlay)
        self.manager.current = "trivia_hub"

    # ──────────────────────────────────────────────────────────────────
    # Art Quiz (Game 7) — full integration
    # ──────────────────────────────────────────────────────────────────

    def _setup_art_quiz(self, cards):
        """Initialize the card art quiz with crop image, timer, and TextInput."""
        self._clear_answer_area()
        self._art_quiz_round = None
        self._stop_art_timer()

        # Load card data and flat art mapping
        try:
            self._art_card_data = load_card_data()
            self._art_flat_mapping = build_flat_art_mapping()
        except Exception as e:
            self._question_label.text = "Art Quiz unavailable"
            self._hint_label.text = f"Error loading art data: {e}"
            return

        available = [
            n for n in self._art_flat_mapping
            if n in self._art_card_data
        ]
        if len(available) < 3:
            self._question_label.text = "Art Quiz unavailable"
            self._hint_label.text = (
                f"Only {len(available)} cards have flat art. Need at least 3."
            )
            return

        # Create the round
        try:
            self._art_quiz_round = ArtQuizRound(
                self._art_card_data, self._art_flat_mapping
            )
        except ValueError as e:
            self._question_label.text = "Art Quiz unavailable"
            self._hint_label.text = str(e)
            return

        # Start the round
        card_number, crop_path, flat_path = self._art_quiz_round.start_round()
        if card_number is None:
            self._question_label.text = "Art Quiz unavailable"
            self._hint_label.text = "No cards available for quiz."
            return

        self._question_label.text = f"Art Quiz — {self._art_quiz_round.get_total_count()} cards"
        self._hint_label.text = ""

        # Build art quiz UI: crop image (top 55%), timer + input (below)
        aq = TRIVIA_PUZZLE_LAYOUT["art_quiz"]
        self._answer_area.size_hint = aq["answer_area"]["size_hint"]
        self._answer_area.pos_hint = aq["answer_area"]["pos_hint"]

        # Resize checklist area to be smaller
        ca = TRIVIA_PUZZLE_LAYOUT["checklist_area"]
        self._checklist_area.size_hint = (
            ca["size_hint"][0],
            ca["size_hint"][1] - 0.25,
        )

        # Crop image — dominant, centered top (added directly to answer_area)
        img_cfg = aq["image"]
        self._art_image = KivyImage(
            source=crop_path,
            size_hint=img_cfg["size_hint"],
            pos_hint=img_cfg["pos_hint"],
            allow_stretch=True,
            keep_ratio=True,
        )
        self._answer_area.add_widget(self._art_image)

        # Timer label
        timer_cfg = aq["timer"]
        self._art_timer_remaining = TIMER_SECONDS
        mins = self._art_timer_remaining // 60
        secs = self._art_timer_remaining % 60
        self._art_timer_label = Label(
            text=f"{mins}:{secs:02d}",
            font_name=timer_cfg["font_name"],
            font_size=timer_cfg["font_size"],
            color=timer_cfg["color"],
            size_hint=timer_cfg["size_hint"],
            pos_hint=timer_cfg["pos_hint"],
            halign="center",
            valign="middle",
        )
        self._answer_area.add_widget(self._art_timer_label)

        # Text input for guesses
        ti = TRIVIA_PUZZLE_LAYOUT["text_input"]
        input_cfg = aq["text_input"]
        self._text_input = TextInput(
            hint_text="Type card name...",
            font_name=ti["font_name"],
            font_size=ti["font_size"],
            foreground_color=ti["foreground_color"],
            cursor_color=ti["cursor_color"],
            halign=ti["halign"],
            multiline=ti["multiline"],
            background_normal=ti["background_normal"],
            background_active=ti["background_active"],
            size_hint=input_cfg["size_hint"],
            pos_hint=input_cfg["pos_hint"],
        )
        self._text_input.bind(on_text_validate=self._on_art_quiz_submit)
        self._answer_area.add_widget(self._text_input)

        # Auto-focus so the user can type immediately.
        Clock.schedule_once(lambda dt: setattr(self._text_input, "focus", True), 0.15)
        self._checklist_area.clear_widgets()

        # Start the timer
        self._art_timer_event = Clock.schedule_interval(self._art_quiz_tick, 1.0)

    def _art_quiz_tick(self, dt):
        """Decrement the art quiz timer each second."""
        self._art_timer_remaining -= 1
        if self._art_timer_remaining <= 0:
            self._art_timer_remaining = 0
            self._stop_art_timer()
            self._art_quiz_round_end()
            return

        mins = int(self._art_timer_remaining) // 60
        secs = int(self._art_timer_remaining) % 60
        self._art_timer_label.text = f"{mins}:{secs:02d}"

        # Show card type hint in last 5 seconds
        if self._art_timer_remaining <= 5:
            ct = ""
            if self._art_quiz_round:
                ct = self._art_quiz_round.get_current_card_type()
            self._hint_label.text = f"HINT — Card Type: {ct}" if ct else ""
        else:
            progress = ""
            if self._art_quiz_round:
                progress = (
                    f"{self._art_quiz_round.get_guessed_count()}"
                    f"/{self._art_quiz_round.get_total_count()} guessed"
                )
            self._hint_label.text = progress

    def _stop_art_timer(self):
        """Cancel the art quiz timer."""
        if self._art_timer_event:
            self._art_timer_event.cancel()
            self._art_timer_event = None

    def _on_art_quiz_submit(self, instance):
        """Handle text submission for Art Quiz."""
        if self._art_quiz_round is None:
            return

        guess = instance.text.strip()
        if not guess:
            Clock.schedule_once(lambda dt: setattr(instance, "focus", True), 0.05)
            return

        is_correct, msg = self._art_quiz_round.submit_guess(guess)

        if is_correct:
            # Green flash
            self._flash_input((0.25, 0.85, 0.35, 1.0), 0.5)
            instance.text = ""
            self._hint_label.text = msg

            if self._art_quiz_round.is_round_complete():
                self._stop_art_timer()
                self._art_quiz_round_end()
                return

            # Load next card
            self._load_art_quiz_card()
        else:
            # Wrong — red flash, card shuffled to back
            self._flash_input(TRIVIA_PUZZLE_LAYOUT["wrong_flash_color"],
                              TRIVIA_PUZZLE_LAYOUT["wrong_flash_duration"])
            instance.text = ""
            self._hint_label.text = msg
            # Load next card (wrong one was shuffled to back)
            self._load_art_quiz_card()

        # Re-focus so the user can keep typing.
        Clock.schedule_once(lambda dt: setattr(instance, "focus", True), 0.05)

    def _load_art_quiz_card(self):
        """Load the next cropped card into the art quiz UI."""
        if self._art_quiz_round is None:
            return

        card_number, crop_path, flat_path = self._art_quiz_round.advance_to_next()
        if card_number is None:
            # Queue exhausted (shouldn't happen with shuffle-back, but be safe)
            self._stop_art_timer()
            self._art_quiz_round_end()
            return

        if crop_path:
            self._art_image.source = crop_path
            self._art_image.reload()

    def _art_quiz_round_end(self):
        """Handle art quiz round completion / timer expiry."""
        if self._art_quiz_round is None:
            return

        results = self._art_quiz_round.get_results(self._art_timer_remaining)
        base, bonus, total = calculate_total_reward(self._art_timer_remaining)

        # Deliver reward
        add_currency(total)

        # Build results summary
        correct = results["total_correct"]
        card_count = results["total_count"]
        accuracy = int(results["accuracy"] * 100)

        detail_lines = [
            f"You identified {correct} / {card_count} cards",
            f"Accuracy: {accuracy}%",
            f"Base reward: {base}",
            f"Time bonus: {bonus}",
            f"Total earned: {total} coins",
        ]

        self._show_popup("Round Complete!", "\n".join(detail_lines))

    # ──────────────────────────────────────────────────────────────────
    # Navigation
    # ──────────────────────────────────────────────────────────────────

    def _go_back(self, instance):
        self._stop_timer()
        self._stop_art_timer()
        self._stop_mana_timer()
        if self._art_quiz_round:
            self._art_quiz_round._cleanup_current_crop()
        self.manager.current = "trivia_hub"
