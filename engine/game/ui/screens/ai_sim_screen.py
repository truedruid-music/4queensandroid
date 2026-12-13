"""AI Simulator screen — configure and run AI-vs-AI simulations.

Provides deck checklist, game count, difficulty, seed, and mode controls.
Supports Standard (2-deck), Round Robin, and Single Elimination tournaments.
Runs simulations on the main thread with progress bar updates.
"""
import os
import game_assets
from kivy.uix.screenmanager import Screen
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.uix.progressbar import ProgressBar
from kivy.uix.dropdown import DropDown
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.uix.modalview import ModalView
from kivy.uix.widget import Widget
from kivy.clock import Clock
from kivy.graphics import Color, RoundedRectangle, Line

from game.ui.menu_button import BackMenuButton
from game.ui.layouts.ai_sim_screen_layout import AI_SIM_SCREEN_LAYOUT
from game.sim.progress import SimProgress, SimConfig, MatchupResult
from game.sim.manager import SimManager
from game.sim.integration import SimRunner

_NEUTON = game_assets.font_path("Neuton-Regular.ttf")
_NEUTON_BOLD = game_assets.font_path("Neuton-Bold.ttf")


class AiSimScreen(Screen):
    """Configuration and progress screen for AI simulation."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._cfg = AI_SIM_SCREEN_LAYOUT
        self._runner: SimRunner = None
        self._all_results = []
        self._run_dir = None

        # State
        self._deck_a_id = ""
        self._deck_b_id = ""
        self._deck_a_name = ""
        self._deck_b_name = ""
        self._game_count = 20
        self._games_per_matchup = 5
        self._difficulty = "intermediate"
        self._seed_text = ""
        self._mode = "standard"

        # Deck checklist state
        self._selected_decks: dict = {}  # deck_id -> deck_info dict
        self._checklist_overlay = None

        self._build_ui()

    # ────────────────────────────────────────────────────────────────
    # UI construction
    # ────────────────────────────────────────────────────────────────

    def _build_ui(self):
        root = FloatLayout()

        # Background
        bg_cfg = self._cfg["background"]
        root.add_widget(Image(
            source=bg_cfg["source"],
            pos_hint=bg_cfg["pos_hint"],
            size_hint=bg_cfg["size_hint"],
            allow_stretch=bg_cfg["allow_stretch"],
            keep_ratio=bg_cfg["keep_ratio"],
        ))

        # Title
        title_area = self._cfg["title_area"]
        title = Label(
            text="AI Simulator",
            font_name=self._cfg["label_row"]["font_name"],
            font_size="28sp",
            color=(0.06, 0.04, 0.12, 1),
            size_hint=title_area["size_hint"],
            pos_hint=title_area["pos_hint"],
            halign="center",
            valign="middle",
        )
        root.add_widget(title)

        # ── Configuration panel ──
        config_area = self._cfg["config_area"]
        self._config_layout = BoxLayout(
            orientation="vertical",
            pos_hint=config_area["pos_hint"],
            size_hint=config_area["size_hint"],
            spacing=config_area["spacing"],
            padding=[10, 5],
        )

        # Row: Deck checklist button (replaces Deck A/B dropdowns)
        cl_cfg = self._cfg["checklist"]
        self._deck_checklist_btn = Button(
            text="Select Decks (0 selected)",
            font_name=_NEUTON,
            font_size="17sp",
            background_normal="",
            background_color=(0.82, 0.78, 0.72, 0.92),
            color=(0.12, 0.10, 0.18, 1),
            size_hint=(1, None),
            height=38,
            halign="left",
            valign="middle",
            text_size=(None, None),
        )
        self._deck_checklist_btn.bind(size=lambda i, v: setattr(i, "text_size", (i.width - 20, None)))
        self._deck_checklist_btn.bind(on_release=lambda _: self._open_deck_checklist())
        self._config_layout.add_widget(self._make_row("Decks:", self._deck_checklist_btn))

        # Row: Mode (Standard / Round Robin / Single Elimination)
        self._mode_spinner = Spinner(
            text="Standard",
            values=["Standard", "Round Robin", "Single Elimination"],
            **{k: v for k, v in self._cfg["spinner"].items() if k != "halign"},
        )
        self._mode_spinner.bind(text=self._on_mode_changed)
        self._config_layout.add_widget(self._make_row("Mode:", self._mode_spinner))

        # Row: Games (per matchup, or total in Standard mode)
        self._games_spinner = Spinner(
            text="20",
            values=["1", "5", "10", "20", "50", "100", "200"],
            **{k: v for k, v in self._cfg["spinner"].items() if k != "halign"},
        )
        self._games_spinner.bind(text=self._on_games_changed)
        self._config_layout.add_widget(self._make_row("Games:", self._games_spinner))

        # Row: Games per matchup (only visible in tournament modes)
        self._gpm_label = Label(
            text="Games/Matchup:",
            **self._cfg["label_row"],
        )
        self._gpm_label.size_hint = (0.3, 1)
        self._gpm_spinner = Spinner(
            text="5",
            values=["1", "2", "3", "5", "10", "20"],
            **{k: v for k, v in self._cfg["spinner"].items() if k != "halign"},
        )
        self._gpm_spinner.bind(text=self._on_gpm_changed)
        self._gpm_row = self._make_row("Games/Matchup:", self._gpm_spinner)
        self._gpm_row.opacity = 0
        self._gpm_row.disabled = False
        self._config_layout.add_widget(self._gpm_row)

        # Row: Seed
        self._seed_input = TextInput(
            text="",
            hint_text="(optional)",
            font_name=self._cfg["label_row"]["font_name"],
            font_size="16sp",
            foreground_color=(0.10, 0.08, 0.16, 1),
            background_color=(0.88, 0.85, 0.78, 0.90),
            size_hint=(0.5, None),
            height=38,
            halign="center",
            multiline=False,
            input_filter="int",
        )
        self._config_layout.add_widget(self._make_row("Seed:", self._seed_input))

        # Run button row
        btn_row = BoxLayout(
            orientation="horizontal",
            size_hint=(1, None),
            height=56,
            spacing=12,
            padding=[0, 8],
        )

        self._run_btn = Button(
            text="Run Simulation",
            disabled=True,
            **self._cfg["run_button"],
        )
        self._run_btn.bind(on_release=self._on_run)
        btn_row.add_widget(BoxLayout(size_hint=(0.275, 1)))  # spacer
        btn_row.add_widget(self._run_btn)

        self._cancel_btn = Button(
            text="Cancel",
            disabled=True,
            opacity=0,
            **self._cfg["cancel_button"],
        )
        self._cancel_btn.bind(on_release=self._on_cancel)
        btn_row.add_widget(self._cancel_btn)
        btn_row.add_widget(BoxLayout(size_hint=(0.275, 1)))  # spacer
        self._config_layout.add_widget(btn_row)

        # Disabled-reason label (shown when run button is disabled)
        self._run_reason_label = Label(
            text="",
            font_name=_NEUTON,
            font_size="12sp",
            color=(0.55, 0.20, 0.20, 1),
            size_hint=(1, None),
            height=22,
            halign="center",
            valign="middle",
            opacity=0,
        )
        self._run_reason_label.bind(size=lambda i, v: setattr(i, "text_size", v))
        self._config_layout.add_widget(self._run_reason_label)

        root.add_widget(self._config_layout)

        # ── Progress area ──
        prog_area = self._cfg["progress_area"]
        self._progress_layout = BoxLayout(
            orientation="vertical",
            pos_hint=prog_area["pos_hint"],
            size_hint=prog_area["size_hint"],
            spacing=6,
            opacity=0,
            disabled=False,
        )

        self._progress_label = Label(
            text="",
            **self._cfg["progress_label"],
        )
        self._progress_layout.add_widget(self._progress_label)

        self._progress_bar = ProgressBar(max=100, value=0, size_hint=(1, None), height=20)
        self._progress_layout.add_widget(self._progress_bar)

        # Sub-label for tournament matchup info
        self._progress_sub_label = Label(
            text="",
            font_name=_NEUTON,
            font_size="13sp",
            color=(0.10, 0.08, 0.16, 1),
            size_hint=(1, None),
            height=20,
            halign="center",
            valign="middle",
        )
        self._progress_layout.add_widget(self._progress_sub_label)

        root.add_widget(self._progress_layout)

        # ── Summary area ──
        sum_area = self._cfg["summary_area"]
        self._summary_label = Label(
            text="",
            **self._cfg["summary_label"],
            size_hint=sum_area["size_hint"],
            pos_hint=sum_area["pos_hint"],
            opacity=0,
        )
        self._summary_label.bind(size=lambda i, v: setattr(i, "text_size", v))
        root.add_widget(self._summary_label)

        # View results button (hidden by default)
        self._results_btn = Button(
            text="View Full Results",
            font_name=self._cfg["run_button"]["font_name"],
            font_size="18sp",
            background_normal="",
            background_color=(0.28, 0.45, 0.70, 0.95),
            color=(0.98, 0.98, 0.99, 1),
            size_hint=(0.30, None),
            height=44,
            pos_hint={"center_x": 0.5, "y": 0.10},
            opacity=0,
            disabled=True,
        )
        self._results_btn.bind(on_release=self._on_view_results)
        root.add_widget(self._results_btn)

        # Back button
        back_area = self._cfg["back_button_area"]
        back_btn = BackMenuButton(
            text="Back",
            size_hint=back_area["size_hint"],
            pos_hint=back_area["pos_hint"],
        )
        back_btn.bind(on_release=self._go_back)
        root.add_widget(back_btn)

        self.add_widget(root)

    # ────────────────────────────────────────────────────────────────
    # Row helper
    # ────────────────────────────────────────────────────────────────

    def _make_row(self, label_text: str, widget) -> BoxLayout:
        row = BoxLayout(
            orientation="horizontal",
            size_hint=(1, None),
            height=self._cfg["config_area"]["row_height"],
            spacing=8,
        )
        lbl = Label(
            text=label_text,
            **self._cfg["label_row"],
        )
        lbl.size_hint = (0.3, 1)
        row.add_widget(lbl)
        widget.size_hint = (0.7, 1)
        row.add_widget(widget)
        return row

    # ────────────────────────────────────────────────────────────────
    # Deck checklist overlay
    # ────────────────────────────────────────────────────────────────

    def _open_deck_checklist(self):
        """Open a ModalView with a scrollable checklist of all available decks."""
        if self._checklist_overlay is not None:
            try:
                self._checklist_overlay.dismiss()
            except Exception:
                pass
            self._checklist_overlay = None

        from load_player_decks import load_player_decks, load_default_decks
        player_decks = load_player_decks()
        default_decks = load_default_decks(available_to_player_id=None)
        all_decks = player_decks + default_decks

        # Deduplicate by deck_id (player decks take priority)
        seen = {}
        for d in all_decks:
            if d["deck_id"] not in seen:
                seen[d["deck_id"]] = d
        all_decks = list(seen.values())

        cl_cfg = self._cfg["checklist"]

        overlay = ModalView(
            size_hint=cl_cfg["overlay_size"],
            background_color=(0.92, 0.90, 0.86, 0.97),
        )
        self._checklist_overlay = overlay

        root_box = BoxLayout(orientation="vertical", padding=14, spacing=8)

        # Title
        title_lbl = Label(
            text="Select Decks for Simulation",
            font_name=_NEUTON_BOLD,
            font_size=cl_cfg["title_font_size"],
            color=cl_cfg["title_color"],
            size_hint=(1, None),
            height=38,
            halign="left",
            valign="middle",
        )
        title_lbl.bind(size=lambda i, v: setattr(i, "text_size", v))
        root_box.add_widget(title_lbl)

        # Select All / Deselect All row
        toggle_row = BoxLayout(orientation="horizontal", size_hint=(1, None), height=34, spacing=10)
        sa_cfg = cl_cfg["select_all_button"]
        select_all_btn = Button(
            text="Select All",
            font_name=sa_cfg["font_name"],
            font_size=sa_cfg["font_size"],
            background_normal="",
            background_color=sa_cfg["background_color"],
            color=sa_cfg["color"],
            size_hint=(0.5, 1),
        )
        deselect_all_btn = Button(
            text="Deselect All",
            font_name=sa_cfg["font_name"],
            font_size=sa_cfg["font_size"],
            background_normal="",
            background_color=sa_cfg["background_color"],
            color=sa_cfg["color"],
            size_hint=(0.5, 1),
        )
        toggle_row.add_widget(select_all_btn)
        toggle_row.add_widget(deselect_all_btn)
        root_box.add_widget(toggle_row)

        # Scrollable deck list
        scroll = ScrollView(
            size_hint=(1, 1),
            do_scroll_x=False,
            do_scroll_y=True,
            bar_width=8,
        )
        scroll_content = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            spacing=4,
            padding=[2, 0],
        )
        scroll_content.bind(minimum_height=scroll_content.setter("height"))

        deck_btns = {}  # deck_id -> Button (for updating style)

        db_cfg = cl_cfg["deck_button"]
        for deck in all_decks:
            d_id = deck["deck_id"]
            d_name = deck["deck_name"]
            is_selected = d_id in self._selected_decks

            btn = Button(
                text=f"{'* ' if is_selected else '  '}{d_name} ({d_id})",
                font_name=db_cfg["font_name"],
                font_size=db_cfg["font_size"],
                size_hint=(1, None),
                height=db_cfg["height"],
                background_normal="",
                background_color=db_cfg["selected_bg"] if is_selected else db_cfg["unselected_bg"],
                color=db_cfg["selected_color"] if is_selected else db_cfg["unselected_color"],
                halign=db_cfg["halign"],
                valign=db_cfg["valign"],
            )
            btn._deck_info = deck
            btn.bind(on_release=lambda _, b=btn: self._toggle_checklist_deck(b))
            deck_btns[d_id] = btn
            scroll_content.add_widget(btn)

        scroll.add_widget(scroll_content)
        root_box.add_widget(scroll)

        # Done button
        done_btn = Button(
            text="Done",
            font_name=cl_cfg["done_button"]["font_name"],
            font_size=cl_cfg["done_button"]["font_size"],
            background_normal="",
            background_color=cl_cfg["done_button"]["background_color"],
            color=cl_cfg["done_button"]["color"],
            size_hint=(1, None),
            height=cl_cfg["done_button"]["height"],
        )
        done_btn.bind(on_release=lambda _: overlay.dismiss())
        root_box.add_widget(done_btn)

        overlay.add_widget(root_box)

        # Wire up select/deselect all to access deck_btns
        def _select_all(instance):
            for d_id, btn in deck_btns.items():
                self._selected_decks[d_id] = btn._deck_info
                d = btn._deck_info
                btn.text = f"*  {d['deck_name']} ({d['deck_id']})"
                btn.background_color = db_cfg["selected_bg"]
                btn.color = db_cfg["selected_color"]
            self._update_checklist_button()

        def _deselect_all(instance):
            self._selected_decks.clear()
            for d_id, btn in deck_btns.items():
                d = btn._deck_info
                btn.text = f"   {d['deck_name']} ({d['deck_id']})"
                btn.background_color = db_cfg["unselected_bg"]
                btn.color = db_cfg["unselected_color"]
            self._update_checklist_button()

        select_all_btn.bind(on_release=_select_all)
        deselect_all_btn.bind(on_release=_deselect_all)

        overlay.open()

    def _toggle_checklist_deck(self, btn):
        """Toggle a single deck in the checklist."""
        deck = btn._deck_info
        d_id = deck["deck_id"]
        db_cfg = self._cfg["checklist"]["deck_button"]

        if d_id in self._selected_decks:
            del self._selected_decks[d_id]
            btn.text = f"   {deck['deck_name']} ({deck['deck_id']})"
            btn.background_color = db_cfg["unselected_bg"]
            btn.color = db_cfg["unselected_color"]
        else:
            self._selected_decks[d_id] = deck
            btn.text = f"*  {deck['deck_name']} ({deck['deck_id']})"
            btn.background_color = db_cfg["selected_bg"]
            btn.color = db_cfg["selected_color"]

        self._update_checklist_button()

    def _update_checklist_button(self):
        """Update the main checklist button text and run button state."""
        count = len(self._selected_decks)
        if count == 0:
            self._deck_checklist_btn.text = "Select Decks (0 selected)"
        elif count == 1:
            d = list(self._selected_decks.values())[0]
            self._deck_checklist_btn.text = f"1 deck: {d['deck_name']} ({d['deck_id']})"
        elif count == 2:
            items = list(self._selected_decks.values())
            self._deck_checklist_btn.text = f"2 decks: {items[0]['deck_name']}, {items[1]['deck_name']}"
        else:
            self._deck_checklist_btn.text = f"{count} decks selected"
        self._update_run_button()

    # ────────────────────────────────────────────────────────────────
    # Spinner callbacks
    # ────────────────────────────────────────────────────────────────

    def _on_games_changed(self, spinner, text):
        try:
            self._game_count = int(text)
        except ValueError:
            self._game_count = 20
        self._update_run_button()

    def _on_gpm_changed(self, spinner, text):
        try:
            self._games_per_matchup = int(text)
        except ValueError:
            self._games_per_matchup = 5
        self._update_run_button()

    def _on_mode_changed(self, spinner, text):
        if text == "Standard":
            self._mode = "standard"
            self._gpm_row.opacity = 0
            self._gpm_row.disabled = False
        elif text == "Round Robin":
            self._mode = "round_robin"
            self._gpm_row.opacity = 1
            self._gpm_row.disabled = False
        elif text == "Single Elimination":
            self._mode = "single_elimination"
            self._gpm_row.opacity = 1
            self._gpm_row.disabled = False
        self._update_run_button()

    def _update_run_button(self):
        """Update run button text, disabled state, opacity, and disabled-reason label."""
        count = len(self._selected_decks)
        reason = ""
        disabled = True
        text = "Run Simulation"

        if self._mode == "standard":
            disabled = (count != 2)
            if count == 0:
                reason = "Select exactly 2 decks to run a Standard simulation"
                text = "Run Simulation"
            elif count == 1:
                reason = "Select 1 more deck (need exactly 2 for Standard mode)"
                text = "Run Simulation"
            elif count > 2:
                reason = f"Too many decks ({count} selected) — switch to Tournament mode or deselect"
                text = "Run Simulation"
            else:
                reason = ""
                text = f"Run {self._game_count} Games"
        elif self._mode == "round_robin":
            disabled = (count < 2)
            if count == 0:
                reason = "Select at least 2 decks to run a Round Robin"
                text = "Run Round Robin"
            elif count == 1:
                reason = "Select at least 1 more deck for Round Robin"
                text = "Run Round Robin"
            else:
                matchups = count * (count - 1) // 2
                total = matchups * self._games_per_matchup
                text = f"Run Round Robin ({count} decks » {matchups} matchups × {self._games_per_matchup} = {total} games)"
                reason = ""
        elif self._mode == "single_elimination":
            disabled = (count < 2)
            if count == 0:
                reason = "Select at least 2 decks to run a Tournament"
                text = "Run Tournament"
            elif count == 1:
                reason = "Select at least 1 more deck for Tournament"
                text = "Run Tournament"
            else:
                # N-1 matchups at most (some decks may get byes)
                matchups = max(0, count - 1)
                total = matchups * self._games_per_matchup
                text = f"Run Tournament ({count} decks » up to {matchups} matchups × {self._games_per_matchup} = {total} games)"
                reason = ""

        self._run_btn.text = text
        self._run_btn.disabled = disabled
        self._run_btn.opacity = 0.5 if disabled else 1.0

        # Update reason label
        if disabled and reason:
            self._run_reason_label.text = reason
            self._run_reason_label.opacity = 1
        else:
            self._run_reason_label.text = ""
            self._run_reason_label.opacity = 0

    # ────────────────────────────────────────────────────────────────
    # Run / Cancel
    # ────────────────────────────────────────────────────────────────

    def _on_run(self, instance):
        """Start the simulation."""
        count = len(self._selected_decks)
        if count < 2:
            return

        if self._mode == "standard":
            # Standard mode: exactly 2 decks, pick them from selected_decks
            ids = list(self._selected_decks.keys())
            self._deck_a_id = ids[0]
            self._deck_b_id = ids[1]
            self._deck_a_name = self._selected_decks[ids[0]]["deck_name"]
            self._deck_b_name = self._selected_decks[ids[1]]["deck_name"]
        else:
            # Tournament mode: all selected decks
            self._deck_a_id = ""
            self._deck_b_id = ""
            self._deck_a_name = ""
            self._deck_b_name = ""

        # Disable config, show progress
        self._set_config_enabled(False)
        self._cancel_btn.text = "Cancel"
        self._cancel_btn.disabled = False
        self._cancel_btn.opacity = 1
        self._progress_layout.opacity = 1
        self._progress_layout.disabled = False
        self._progress_bar.value = 0
        self._progress_label.text = "Starting..."
        self._progress_sub_label.text = ""
        self._summary_label.opacity = 0
        self._results_btn.opacity = 0
        self._results_btn.disabled = True
        self._all_results = []

        seed = int(self._seed_input.text) if self._seed_input.text.strip() else None

        # Build deck_ids and deck_names for tournament modes
        deck_ids_list = list(self._selected_decks.keys())
        deck_names_dict = {d_id: self._selected_decks[d_id]["deck_name"] for d_id in deck_ids_list}

        config = SimConfig(
            mode=self._mode,
            deck_a_id=self._deck_a_id,
            deck_b_id=self._deck_b_id,
            deck_a_name=self._deck_a_name,
            deck_b_name=self._deck_b_name,
            games=self._game_count,
            games_per_matchup=self._games_per_matchup,
            difficulty=self._difficulty,
            seed=seed,
            deck_ids=deck_ids_list,
            deck_names=deck_names_dict,
        )

        try:
            self._runner = SimRunner(config, self._on_progress, self._on_complete)
            self._runner.start()
        except Exception as e:
            print(f"[SIM SCREEN] Failed to start simulation: {e}")
            import traceback
            traceback.print_exc()
            # Re-enable config so user can retry
            self._cancel_btn.text = "Cancel"
            self._set_config_enabled(True)
            self._cancel_btn.disabled = True
            self._cancel_btn.opacity = 0
            self._progress_layout.opacity = 0
            self._progress_layout.disabled = False
            self._progress_label.text = ""
            self._progress_sub_label.text = ""

    def _on_cancel(self, instance):
        """Request cancellation."""
        if self._runner:
            self._runner.cancel()
        self._cancel_btn.disabled = True
        self._cancel_btn.text = "Cancelling..."

    def _on_progress(self, progress: SimProgress):
        """Called after each game completes."""
        pct = (progress.completed_games / progress.total_games * 100) if progress.total_games > 0 else 0
        self._progress_bar.value = pct
        self._progress_label.text = (
            f"Game {progress.completed_games} / {progress.total_games} "
            f"({progress.elapsed_seconds:.1f}s)"
        )

        # Show matchup info for tournament modes
        if self._mode != "standard" and progress.current_deck_a_name:
            if progress.total_matchups > 0:
                self._progress_sub_label.text = (
                    f"Matchup {progress.current_matchup_index}/{progress.total_matchups}: "
                    f"{progress.current_deck_a_name} vs {progress.current_deck_b_name}"
                )
            else:
                self._progress_sub_label.text = (
                    f"Bracket Round {progress.bracket_round}/{progress.bracket_round_total} — "
                    f"{progress.current_deck_a_name} vs {progress.current_deck_b_name}"
                )
        else:
            self._progress_sub_label.text = ""

    def _on_complete(self, progress: SimProgress, all_stats, run_dir=None):
        """Called when the sim finishes (or is cancelled)."""
        self._all_results = all_stats
        self._run_dir = run_dir
        self._cancel_btn.text = "Cancel"
        self._cancel_btn.opacity = 0
        self._cancel_btn.disabled = True
        self._progress_layout.opacity = 0
        self._progress_layout.disabled = False

        cancelled_note = " (CANCELLED — partial results)" if progress.is_cancelled else ""

        if self._mode == "standard":
            # Standard summary (same as before)
            deck_a_wins = progress.deck_a_wins
            deck_b_wins = progress.deck_b_wins
            total = progress.completed_games
            win_rate = (deck_a_wins / total * 100) if total > 0 else 0

            summary = (
                f"Results: {self._deck_a_name} (#{self._deck_a_id}) "
                f"{deck_a_wins} — {deck_b_wins} "
                f"{self._deck_b_name} (#{self._deck_b_id}){cancelled_note}\n"
                f"Win rate: {win_rate:.1f}%\n"
                f"Avg turns: {progress.avg_turns:.1f}\n"
                f"Games: {total} | Failed plays: {progress.errors}\n"
                f"Completed in {progress.elapsed_seconds:.1f}s"
            )
        else:
            # Tournament summary
            # Build standings from matchup results
            standings = self._build_standings(progress)
            lines = [f"Mode: {self._mode.replace('_', ' ').title()}{cancelled_note}"]
            lines.append(f"Decks: {len(self._selected_decks)} | Total games: {progress.completed_games}")
            lines.append(f"Completed in {progress.elapsed_seconds:.1f}s")
            lines.append("")

            # Top 5 standings
            lines.append("Top Decks:")
            for rank, (d_name, wins, losses) in enumerate(standings[:5], 1):
                lines.append(f"  #{rank} {d_name}: {wins}W — {losses}L")
            summary = "\n".join(lines)

        self._summary_label.text = summary
        self._summary_label.opacity = 1
        self._results_btn.opacity = 1
        self._results_btn.disabled = False
        self._set_config_enabled(True)

    def _build_standings(self, progress: SimProgress):
        """Build standings list from matchup results: [(name, wins, losses), ...] sorted by wins desc."""
        # Accumulate wins/losses per deck across all matchups
        deck_records = {}
        for mr in progress.matchup_results:
            a_name = mr.get("deck_a_name", "?")
            b_name = mr.get("deck_b_name", "?")
            a_wins = mr.get("deck_a_wins", 0)
            b_wins = mr.get("deck_b_wins", 0)

            if a_name not in deck_records:
                deck_records[a_name] = [0, 0]
            if b_name not in deck_records:
                deck_records[b_name] = [0, 0]

            deck_records[a_name][0] += a_wins
            deck_records[a_name][1] += b_wins
            deck_records[b_name][0] += b_wins
            deck_records[b_name][1] += a_wins

        # Sort by total wins descending
        standings = [(name, w, l) for name, (w, l) in deck_records.items()]
        standings.sort(key=lambda x: x[1], reverse=True)
        return standings

    def _on_view_results(self, instance):
        """Navigate to the results screen."""
        if not self._all_results:
            return
        results_screen = self.manager.get_screen("ai_sim_results")
        results_screen.set_results(
            self._all_results,
            self._deck_a_name,
            self._deck_a_id,
            self._deck_b_name,
            self._deck_b_id,
            self._difficulty,
            getattr(self, '_run_dir', None),
            mode=self._mode,
            matchup_results=self._runner._manager.progress.matchup_results
                if self._runner else [],
            selected_decks=self._selected_decks,
            standings=self._build_standings(self._runner._manager.progress)
                if self._runner else [],
        )
        self.manager.current = "ai_sim_results"

    # ────────────────────────────────────────────────────────────────

    def _set_config_enabled(self, enabled: bool):
        self._deck_checklist_btn.disabled = not enabled
        self._games_spinner.disabled = not enabled
        self._seed_input.disabled = not enabled
        self._mode_spinner.disabled = not enabled
        self._gpm_spinner.disabled = not enabled
        if not enabled:
            self._run_btn.disabled = True
            self._run_btn.opacity = 0.5
        else:
            self._run_btn.opacity = 1
            self._update_run_button()

    def _go_back(self, instance):
        if self._runner and self._runner.is_running:
            self._on_cancel(instance)
        self.manager.current = "menu"

    def on_leave(self, *args):
        """Cancel any running sim when leaving the screen."""
        if self._runner and self._runner.is_running:
            self._runner.cancel()
        super().on_leave(*args)

    def on_enter(self, *args):
        super().on_enter(*args)
        self._update_run_button()
