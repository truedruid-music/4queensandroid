"""AI Simulator Results screen — detailed match results viewer."""
import json
import os
from pathlib import Path

import game_assets
from kivy.uix.screenmanager import Screen
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.scrollview import ScrollView
from kivy.uix.image import Image
from kivy.uix.modalview import ModalView
from kivy.uix.widget import Widget
from kivy.graphics import Color, RoundedRectangle
from typing import List

from game.ui.menu_button import BackMenuButton
from game.ui.menu_button import FramelessMenuButton

_NEUTON = game_assets.font_path("Neuton-Regular.ttf")
_NEUTON_BOLD = game_assets.font_path("Neuton-Bold.ttf")
_BG = game_assets.bg_art_path("loading_screen_bg.png")


class AiSimResultsScreen(Screen):
    """Full match-by-match results viewer."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._stats = []
        self._deck_a_name = ""
        self._deck_a_id = ""
        self._deck_b_name = ""
        self._deck_b_id = ""
        self._difficulty = ""
        self._run_dir = None
        self._mode = "standard"
        self._matchup_results = []
        self._selected_decks = {}
        self._standings = []
        self._scroll = None
        self._content = None
        self._build_ui()

        # Enable/disable breakdown button based on results
        self._breakdown_btn.disabled = True

    def set_results(self, all_stats, deck_a_name, deck_a_id,
                    deck_b_name, deck_b_id, difficulty, run_dir=None,
                    mode="standard", matchup_results=None, selected_decks=None,
                    standings=None):
        """Populate results data and refresh display."""
        self._stats = all_stats
        self._deck_a_name = deck_a_name
        self._deck_a_id = deck_a_id
        self._deck_b_name = deck_b_name
        self._deck_b_id = deck_b_id
        self._difficulty = difficulty
        self._run_dir = run_dir
        self._mode = mode
        self._matchup_results = matchup_results or []
        self._selected_decks = selected_decks or {}
        self._standings = standings or []
        self._breakdown_btn.disabled = (run_dir is None)
        self._refresh()

    def _build_ui(self):
        root = FloatLayout()

        # Background
        root.add_widget(Image(
            source=_BG,
            pos_hint={"center_x": 0.5, "center_y": 0.5},
            size_hint=(1.0, 1.0),
            allow_stretch=True,
            keep_ratio=False,
        ))

        # Title
        self._title = Label(
            text="Simulation Results",
            font_name=_NEUTON_BOLD,
            font_size="26sp",
            color=(0.06, 0.04, 0.12, 1),
            size_hint=(0.8, 0.06),
            pos_hint={"center_x": 0.5, "top": 0.97},
            halign="center",
            valign="middle",
        )
        root.add_widget(self._title)

        # Scrollable content area
        self._scroll = ScrollView(
            size_hint=(0.78, 0.78),
            pos_hint={"center_x": 0.5, "top": 0.88},
            do_scroll_x=False,
            do_scroll_y=True,
            bar_width=8,
        )
        self._content = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            spacing=6,
            padding=[8, 4],
        )
        self._content.bind(minimum_height=self._content.setter("height"))
        self._scroll.add_widget(self._content)
        root.add_widget(self._scroll)

        # Back button + breakdown button row
        btn_row_area = BoxLayout(
            orientation="horizontal",
            size_hint=(0.78, 0.08),
            pos_hint={"center_x": 0.5, "bottom": 0.04},
            spacing=14,
        )

        back_btn = BackMenuButton(
            text="Back",
            size_hint=(0.42, 1),
        )
        back_btn.bind(on_release=self._go_back)
        btn_row_area.add_widget(back_btn)

        self._breakdown_btn = FramelessMenuButton(
            text="Game-by-Game Breakdown",
            font_name=_NEUTON,
            font_size="12sp",
            background_normal="",
            background_color=(0.28, 0.45, 0.70, 0.95),
            color=(0.98, 0.98, 0.99, 1),
            size_hint=(0.58, 1),
        )
        self._breakdown_btn.bind(on_release=self._show_game_breakdown)
        btn_row_area.add_widget(self._breakdown_btn)

        root.add_widget(btn_row_area)

        # Breakdown overlay (hidden by default)
        self._breakdown_overlay = None

        self.add_widget(root)

    def _refresh(self):
        """Rebuild the content area with current results."""
        self._content.clear_widgets()
        if not self._stats:
            self._content.add_widget(self._make_label("No results available.", 16))
            return

        total = len(self._stats)
        deck_a_wins = sum(1 for s in self._stats if s.winner == "USER")
        deck_b_wins = sum(1 for s in self._stats if s.winner == "OP")
        avg_turns = (sum(s.turns_taken for s in self._stats) / total) if total > 0 else 0

        all_plays = []
        for s in self._stats:
            all_plays.extend(s.cards_played_log)
        total_plays = len(all_plays)
        success_plays = sum(1 for p in all_plays if p.success)
        failed_plays = total_plays - success_plays
        success_rate = (success_plays / total_plays * 100) if total_plays > 0 else 0

        # ── Header ──
        mode_label = self._mode.replace("_", " ").title()
        if self._mode != "standard":
            deck_count = len(self._selected_decks)
            self._title.text = f"{mode_label} Results ({deck_count} decks)"
            self._content.add_widget(self._make_label(
                f"{mode_label} — {deck_count} decks, {total} total games",
                20, _NEUTON_BOLD,
            ))
            self._content.add_widget(self._make_label(
                f"Games per matchup: {self._game_count_per_matchup()}  |  Difficulty: {self._difficulty}  |  Avg turns: {avg_turns:.1f}",
                14,
            ))
            # ── Standings table ──
            if self._standings:
                self._content.add_widget(self._make_spacer(6))
                self._content.add_widget(self._make_label("Standings", 18, _NEUTON_BOLD))
                for rank, (name, wins, losses) in enumerate(self._standings[:len(self._selected_decks)], 1):
                    self._content.add_widget(self._make_label(
                        f"  #{rank} {name}: {wins}W – {losses}L", 14
                    ))
            # ── Matchup results ──
            if self._matchup_results:
                self._content.add_widget(self._make_spacer(6))
                self._content.add_widget(self._make_label("Matchup Results", 18, _NEUTON_BOLD))
                for mr in self._matchup_results:
                    a = mr.get("deck_a_name", "?")
                    b = mr.get("deck_b_name", "?")
                    aw = mr.get("deck_a_wins", 0)
                    bw = mr.get("deck_b_wins", 0)
                    w = mr.get("winner_name", "?")
                    if b == "BYE":
                        self._content.add_widget(self._make_label(
                            f"  {a}: BYE (auto-advances)", 14
                        ))
                    else:
                        self._content.add_widget(self._make_label(
                            f"  {a} {aw} – {bw} {b}  »  Winner: {w}", 14
                        ))
            self._content.add_widget(self._make_spacer(10))
        else:
            self._title.text = "Simulation Results"
            self._content.add_widget(self._make_label(
                f"{self._deck_a_name} (#{self._deck_a_id})  vs  "
                f"{self._deck_b_name} (#{self._deck_b_id})",
                20, _NEUTON_BOLD,
            ))
            self._content.add_widget(self._make_label(
                f"Games: {total}  |  Difficulty: {self._difficulty}  |  "
                f"Avg turns: {avg_turns:.1f}",
                14,
            ))
            self._content.add_widget(self._make_spacer(8))

        # ── Win/Loss bars (standard mode only) ──
        if self._mode == "standard":
            a_pct = (deck_a_wins / total * 100) if total > 0 else 0
            b_pct = (deck_b_wins / total * 100) if total > 0 else 0
            self._content.add_widget(self._make_label(
                f"Win/Loss: {self._deck_a_name}: {deck_a_wins} ({a_pct:.1f}%)  —  "
                f"{self._deck_b_name}: {deck_b_wins} ({b_pct:.1f}%)",
                16,
            ))
            # Visual win bar
            bar_row = BoxLayout(
                orientation="horizontal",
                size_hint=(1, None),
                height=20,
                spacing=0,
            )
            bar_bg = BoxLayout(size_hint=(1, None), height=20)
            with bar_bg.canvas.before:
                Color(0.18, 0.20, 0.28, 0.90)
                self._win_bar_bg = RoundedRectangle(pos=bar_bg.pos, size=bar_bg.size, radius=[6])
            bar_bg.bind(pos=lambda i, v: setattr(self._win_bar_bg, "pos", i.pos),
                         size=lambda i, v: setattr(self._win_bar_bg, "size", i.size))

            if total > 0:
                a_w = bar_bg.width * a_pct / 100 if bar_bg.width > 0 else 0
                with bar_bg.canvas.after:
                    Color(0.30, 0.55, 0.75, 0.90)
                    self._win_fg = RoundedRectangle(pos=bar_bg.pos, size=(a_w, 20), radius=[6])
                def _update_fg(*_):
                    a_w2 = bar_bg.width * a_pct / 100 if bar_bg.width > 0 else 0
                    self._win_fg.pos = bar_bg.pos
                    self._win_fg.size = (a_w2, 20)
                bar_bg.bind(pos=_update_fg, size=_update_fg)

            bar_row.add_widget(bar_bg)
            self._content.add_widget(bar_row)
            self._content.add_widget(self._make_spacer(8))

        # ── Card play stats ──
        self._content.add_widget(self._make_label("Card Play Stats", 18, _NEUTON_BOLD))
        self._content.add_widget(self._make_label(
            f"Total plays: {total_plays}  |  Successful: {success_plays} ({success_rate:.1f}%)  "
            f"|  Failed: {failed_plays}",
            14,
        ))

        # Failed by card
        failed_by_card = {}
        for p in all_plays:
            if not p.success:
                key = (p.card_id, p.card_name)
                failed_by_card[key] = failed_by_card.get(key, 0) + 1
        if failed_by_card:
            self._content.add_widget(self._make_label("Failed plays by card:", 14))
            for (cid, cname), cnt in sorted(failed_by_card.items(), key=lambda x: x[1], reverse=True)[:10]:
                self._content.add_widget(self._make_label(f"  #{cid} {cname}: {cnt}", 13))

        self._content.add_widget(self._make_spacer(8))

        # ── Card type breakdown ──
        if self._mode == "standard":
            self._show_card_type_breakdown_standard()
        self._content.add_widget(self._make_spacer(8))

        # ── Keyword effects ──
        if self._mode == "standard":
            self._show_keyword_effects_standard()
        self._content.add_widget(self._make_spacer(8))

        # ── End-state diagnostics ──
        if self._mode == "standard":
            self._show_endstate_standard(total)
        self._content.add_widget(self._make_spacer(12))

        # ── Per-match log ──
        self._content.add_widget(self._make_label("Per-Match Log", 18, _NEUTON_BOLD))
        for i, stats in enumerate(self._stats, 1):
            if self._mode == "standard":
                winner_name = self._deck_a_name if stats.winner == "USER" else (
                    self._deck_b_name if stats.winner == "OP" else "Draw/Abort")
            else:
                # Tournament: determine winner from stats context
                winner_name = "A" if stats.winner == "USER" else (
                    "B" if stats.winner == "OP" else "Draw/Abort")
            self._content.add_widget(self._make_label(
                f"  Match {i}: {winner_name} wins ({stats.turns_taken} turns)", 14
            ))

        # Bottom spacer
        self._content.add_widget(self._make_spacer(20))

    # ── Helpers ──

    def _make_label(self, text, font_size, font_name=None):
        lbl = Label(
            text=text,
            font_name=font_name or _NEUTON,
            font_size=f"{font_size}sp",
            color=(0.08, 0.06, 0.14, 1),
            size_hint=(1, None),
            halign="left",
            valign="top",
        )
        lbl.bind(size=lambda i, v: setattr(i, "text_size", (v[0], None)))
        lbl.bind(texture_size=lambda i, v: setattr(i, "height", v[1] + 4))
        return lbl

    def _make_spacer(self, height_px):
        return Widget(size_hint=(1, None), height=height_px)

    def _game_count_per_matchup(self):
        """Estimate games per matchup from data."""
        if self._matchup_results:
            first = self._matchup_results[0]
            return first.get("deck_a_wins", 0) + first.get("deck_b_wins", 0)
        return 0

    def _show_game_breakdown(self, instance):
        """Open overlay showing per-game JSON data in scrollable sections."""
        if not self._run_dir:
            return

        run_path = Path(self._run_dir) if isinstance(self._run_dir, str) else self._run_dir
        if not run_path.exists():
            return

        # Dismiss existing overlay if any
        if self._breakdown_overlay is not None:
            try:
                self._breakdown_overlay.dismiss()
            except Exception:
                pass
            self._breakdown_overlay = None

        # Collect game JSON files
        game_files = sorted(
            [f for f in os.listdir(str(run_path)) if f.startswith("game_") and f.endswith(".json")],
            key=lambda x: int(x.split("_")[1].split(".")[0]) if x.split("_")[1].split(".")[0].isdigit() else 0
        )

        if not game_files:
            return

        # Build overlay
        overlay = ModalView(size_hint=(0.88, 0.88), background_color=(0.08, 0.06, 0.15, 0.92))
        self._breakdown_overlay = overlay

        root_layout = BoxLayout(orientation="vertical", padding=12, spacing=8)

        # Title row with close button
        title_row = BoxLayout(orientation="horizontal", size_hint=(1, None), height=42, spacing=8)
        title_lbl = Label(
            text=f"Game-by-Game Breakdown ({len(game_files)} games)",
            font_name=_NEUTON_BOLD,
            font_size="20sp",
            color=(0.90, 0.92, 0.98, 1),
            size_hint=(0.8, 1),
            halign="left",
            valign="middle",
        )
        title_lbl.bind(size=lambda i, v: setattr(i, "text_size", v))
        title_row.add_widget(title_lbl)

        close_btn = Button(
            text="X",
            size_hint=(0.08, 0.7),
            pos_hint={"center_y": 0.5},
            background_normal="",
            background_color=(0.75, 0.35, 0.40, 0.90),
            color=(1, 1, 1, 1),
            font_name=_NEUTON_BOLD,
            font_size="16sp",
        )
        close_btn.bind(on_release=lambda _: overlay.dismiss())
        title_row.add_widget(close_btn)
        root_layout.add_widget(title_row)

        # Scrollable content
        scroll = ScrollView(
            size_hint=(1, 1),
            do_scroll_x=False,
            do_scroll_y=True,
            bar_width=8,
        )
        scroll_content = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            spacing=6,
            padding=[4, 2],
        )
        scroll_content.bind(minimum_height=scroll_content.setter("height"))

        for gf in game_files:
            try:
                with open(run_path / gf, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                continue

            match_id = data.get("match_id", "?")
            winner_label = data.get("winner", "?") or "Draw/Abort"
            turns = data.get("turns_taken", 0)
            deck_a_id = data.get("deck_a_id", "?")
            deck_b_id = data.get("deck_b_id", "?")

            winner_display = self._deck_a_name if winner_label == "A" else (
                self._deck_b_name if winner_label == "B" else winner_label
            )

            # Section header
            header_btn = Button(
                text=f"Game {match_id}: {winner_display} wins ({turns} turns) | A={deck_a_id} vs B={deck_b_id}",
                size_hint=(1, None),
                height=38,
                font_name=_NEUTON,
                font_size="14sp",
                background_normal="",
                background_color=(0.28, 0.45, 0.70, 0.90),
                color=(0.96, 0.96, 0.99, 1),
                halign="left",
                valign="middle",
            )
            header_btn.bind(
                on_release=lambda _, d=data, h=header_btn, sc=scroll_content: self._toggle_game_detail(h, d, sc)
            )
            header_btn._detail_visible = False
            header_btn._detail_data = data
            scroll_content.add_widget(header_btn)

            # Hidden detail container (initially collapsed)
            detail_box = BoxLayout(
                orientation="vertical",
                size_hint=(1, None),
                height=0,
                spacing=2,
                padding=[12, 0],
                opacity=0,
            )
            detail_box.bind(minimum_height=detail_box.setter("height"))
            header_btn._detail_box = detail_box
            scroll_content.add_widget(detail_box)

        # Bottom spacer
        scroll_content.add_widget(Widget(size_hint=(1, None), height=12))

        scroll.add_widget(scroll_content)
        root_layout.add_widget(scroll)
        overlay.add_widget(root_layout)
        overlay.open()

    def _toggle_game_detail(self, header_btn, data, scroll_content):
        """Expand/collapse game detail section."""
        detail_box = header_btn._detail_box
        if header_btn._detail_visible:
            # Collapse
            detail_box.clear_widgets()
            detail_box.height = 0
            detail_box.opacity = 0
            header_btn._detail_visible = False
            header_btn.background_color = (0.28, 0.45, 0.70, 0.90)
            return

        # Expand - build detail content
        header_btn._detail_visible = True
        header_btn.background_color = (0.18, 0.30, 0.55, 0.95)

        detail_box.opacity = 1

        total = data.get("total_plays", 0)
        success = data.get("successful_plays", 0)
        failed = data.get("failed_plays", 0)
        rate = (success / total * 100) if total > 0 else 0

        # Plays summary
        summary = Label(
            text=f"[b]Plays:[/b] {total} total | {success} success ({rate:.0f}%) | {failed} failed",
            markup=True,
            font_name=_NEUTON_BOLD,
            font_size="14sp",
            color=(0.95, 0.96, 0.99, 1),
            size_hint=(1, None),
            halign="left",
            valign="top",
        )
        summary.bind(texture_size=lambda i, v: setattr(i, "height", v[1] + 6))
        summary.bind(size=lambda i, v: setattr(i, "text_size", (v[0], None)))
        detail_box.add_widget(summary)

        # Card plays timeline
        plays = data.get("card_plays", [])
        if plays:
            header = Label(
                text="[b]Card Plays:[/b]",
                markup=True,
                font_name=_NEUTON_BOLD,
                font_size="14sp",
                color=(0.92, 0.94, 0.98, 1),
                size_hint=(1, None),
                height=24,
                halign="left",
                valign="middle",
            )
            detail_box.add_widget(header)

            for p in plays:
                player_name = self._deck_a_name if p.get("player") == "A" else self._deck_b_name
                status = " [FAILED]" if not p.get("success", True) else ""
                line = f"  Turn {p.get('turn', '?')}: {p.get('card_name', '?')} ({p.get('card_type', '?')}) by {player_name}{status}"
                lbl = Label(
                    text=line,
                    font_name=_NEUTON,
                    font_size="12sp",
                    color=(0.88, 0.90, 0.95, 1),
                    size_hint=(1, None),
                    halign="left",
                    valign="top",
                )
                lbl.bind(texture_size=lambda i, v: setattr(i, "height", v[1] + 2))
                lbl.bind(size=lambda i, v: setattr(i, "text_size", (v[0], None)))
                detail_box.add_widget(lbl)

        # Keywords
        kw = data.get("keywords", {})
        if kw:
            kw_spacer = Widget(size_hint=(1, None), height=6)
            detail_box.add_widget(kw_spacer)
            kw_header = Label(
                text="[b]Keyword Effects:[/b]",
                markup=True,
                font_name=_NEUTON_BOLD,
                font_size="14sp",
                color=(0.92, 0.94, 0.98, 1),
                size_hint=(1, None),
                height=24,
                halign="left",
                valign="middle",
            )
            detail_box.add_widget(kw_header)

            kw_parts = []
            for kname, sides in sorted(kw.items()):
                a_val = sides.get("A", 0)
                b_val = sides.get("B", 0)
                if a_val or b_val:
                    kw_parts.append(f"{kname}: A={a_val} B={b_val}")
            if kw_parts:
                kw_text = "  " + " | ".join(kw_parts)
                kw_lbl = Label(
                    text=kw_text,
                    font_name=_NEUTON,
                    font_size="12sp",
                    color=(0.88, 0.90, 0.95, 1),
                    size_hint=(1, None),
                    halign="left",
                    valign="top",
                )
                kw_lbl.bind(texture_size=lambda i, v: setattr(i, "height", v[1] + 2))
                kw_lbl.bind(size=lambda i, v: setattr(i, "text_size", (v[0], None)))
                detail_box.add_widget(kw_lbl)

        # End state
        es = data.get("end_state", {})
        if es:
            es_spacer = Widget(size_hint=(1, None), height=6)
            detail_box.add_widget(es_spacer)

            field_a = es.get("field", {}).get("A", {})
            field_b = es.get("field", {}).get("B", {})
            heroines_a = field_a.get("heroines", 0)
            heroines_b = field_b.get("heroines", 0)
            deck_a_rem = es.get("deck_remaining", {}).get("A", 0)
            deck_b_rem = es.get("deck_remaining", {}).get("B", 0)

            es_text = (
                f"[b]End State:[/b]  "
                f"{self._deck_a_name}: {heroines_a} heroines, {deck_a_rem} cards left | "
                f"{self._deck_b_name}: {heroines_b} heroines, {deck_b_rem} cards left"
            )
            es_lbl = Label(
                text=es_text,
                markup=True,
                font_name=_NEUTON,
                font_size="13sp",
                color=(0.90, 0.92, 0.96, 1),
                size_hint=(1, None),
                halign="left",
                valign="top",
            )
            es_lbl.bind(texture_size=lambda i, v: setattr(i, "height", v[1] + 4))
            es_lbl.bind(size=lambda i, v: setattr(i, "text_size", (v[0], None)))
            detail_box.add_widget(es_lbl)

    # ── Tournament-aware helper sections ──

    def _show_card_type_breakdown_standard(self):
        self._content.add_widget(self._make_label("Cards Played by Type", 18, _NEUTON_BOLD))
        types = [
            ("Heroines", "heroines_played_user", "heroines_played_op"),
            ("Items", "items_played_user", "items_played_op"),
            ("Events", "events_played_user", "events_played_op"),
            ("Charms", "charms_played_user", "charms_played_op"),
            ("Actions", "actions_played_user", "actions_played_op"),
        ]
        for label, user_attr, op_attr in types:
            u = sum(getattr(s, user_attr, 0) for s in self._stats)
            o = sum(getattr(s, op_attr, 0) for s in self._stats)
            if u + o > 0:
                self._content.add_widget(self._make_label(
                    f"  {label}: {self._deck_a_name}={u}  {self._deck_b_name}={o}", 14
                ))

    def _show_keyword_effects_standard(self):
        self._content.add_widget(self._make_label("Keyword Effects", 18, _NEUTON_BOLD))
        keywords = [
            ("Tuck", "tucks_user", "tucks_op"),
            ("Peak", "peaks_user", "peaks_op"),
            ("Gather", "gathers_user", "gathers_op"),
            ("Recall", "recalls_user", "recalls_op"),
            ("Illuminate", "illuminates_user", "illuminates_op"),
            ("Dream", "dreams_user", "dreams_op"),
            ("Silence", "silences_user", "silences_op"),
            ("Twirl", "twirls_user", "twirls_op"),
            ("Discard", "discards_user", "discards_op"),
            ("Flip", "flips_user", "flips_op"),
            ("Shuffle", "shuffles_user", "shuffles_op"),
            ("Weave", "weaves_user", "weaves_op"),
            ("Pluck", "plucks_user", "plucks_op"),
        ]
        for label, user_attr, op_attr in keywords:
            u = sum(getattr(s, user_attr, 0) for s in self._stats)
            o = sum(getattr(s, op_attr, 0) for s in self._stats)
            if u + o > 0:
                self._content.add_widget(self._make_label(
                    f"  {label}: {self._deck_a_name}={u}  {self._deck_b_name}={o}", 14
                ))

    def _show_endstate_standard(self, total):
        self._content.add_widget(self._make_label("End-State Diagnostics", 18, _NEUTON_BOLD))
        if self._stats:
            mana_colors = ["WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"]

            def _avg_mana(attr_name, color):
                vals = [getattr(s, attr_name, {}).get(color, 0) for s in self._stats]
                return sum(vals) / len(vals) if vals else 0.0

            user_line = ", ".join(f"{c}={_avg_mana('end_mana_user', c):.1f}" for c in mana_colors)
            op_line = ", ".join(f"{c}={_avg_mana('end_mana_op', c):.1f}" for c in mana_colors)
            self._content.add_widget(self._make_label(f"  Avg mana ({self._deck_a_name}): {user_line}", 14))
            self._content.add_widget(self._make_label(f"  Avg mana ({self._deck_b_name}): {op_line}", 14))

            avg_user_heroines = sum(s.end_field_heroines_user for s in self._stats) / total
            avg_op_heroines = sum(s.end_field_heroines_op for s in self._stats) / total
            self._content.add_widget(self._make_label(
                f"  Avg heroines on field: {self._deck_a_name}={avg_user_heroines:.1f}  "
                f"{self._deck_b_name}={avg_op_heroines:.1f}", 14
            ))

    def _go_back(self, instance):
        self.manager.current = "ai_sim"
