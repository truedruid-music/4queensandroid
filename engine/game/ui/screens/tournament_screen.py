"""
TournamentScreen — single-elimination bracket tournament against AI opponents.

Phase C implementation: entry flow, 8-player bracket generation, round-based
match play (player vs AI + AI sims), persist/resume, and rewards distribution.

Navigated from Single Player Menu → "Tournament" button.
"""
import json
import os
import random
import re
import subprocess
import sys
import threading
import game_assets
from kivy.uix.screenmanager import Screen
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.modalview import ModalView
from kivy.graphics import Color, RoundedRectangle
from kivy.clock import Clock

from game.ui.menu_button import BackMenuButton
from game.ui.layouts.tournament_screen_layout import TOURNAMENT_SCREEN_LAYOUT

from card_economy import (
    load_tournament_state, save_tournament_state, clear_tournament_state,
    has_active_tournament, load_player_progress, save_player_progress,
    add_inventory_item, add_currency,
)
from load_player_decks import load_all_decks, load_grouped_decks, load_ai_default_decks

# Paths (3 levels up from game/ui/screens/ = project root)
_PROJECT_ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "..")
_SIM_RUNNER = os.path.join(_PROJECT_ROOT, "ai_sim_runner.py")

_C = TOURNAMENT_SCREEN_LAYOUT  # short alias

ENTRY_FEE = 1000
NUM_SLOTS = 8
NUM_ROUNDS = 3  # 8 -> 4 -> 2 -> 1

REWARDS_SCHEDULE = {
    1: 4,   # lost round 1
    2: 6,   # lost round 2
    3: 8,   # lost finals
    0: 12,  # won tournament (0 = never eliminated)
}

# Cached deck-to-heroines lookup
_DECK_HEROINES_CACHE = {}


def _get_deck_heroines(deck_id):
    """Return up to 4 heroine card numbers for a given deck_id."""
    deck_id_str = str(deck_id)
    if deck_id_str in _DECK_HEROINES_CACHE:
        return _DECK_HEROINES_CACHE[deck_id_str]

    heroines = []
    try:
        # Search player + player_id=1 default decks, then AI default decks (player_id=2)
        all_decks = load_all_decks() + load_ai_default_decks()
        for deck in all_decks:
            if str(deck.get("deck_id")) == deck_id_str:
                for c in deck.get("cards", []):
                    cn = int(c.get("card_number", 0))
                    if 1 <= cn <= 35:
                        heroines.append(cn)
                        if len(heroines) >= 4:
                            break
                break
    except Exception as e:
        print(f"[Tournament] Could not load heroines for deck {deck_id_str}: {e}")

    _DECK_HEROINES_CACHE[deck_id_str] = heroines
    return heroines


def _load_opponents():
    """Return list of opponent dicts from ai_opponents.json."""
    try:
        raw = game_assets.ai_opponents_bytes()
        data = json.loads(raw)
        return data.get("opponents", [])
    except Exception as e:
        print(f"[Tournament] Failed to load opponents: {e}")
        return []


def _get_all_opponents():
    """Return ALL opponents from ai_opponents.json (no unlock filter)."""
    return _load_opponents()


def _generate_bracket(player_deck_id, player_name="You"):
    """Generate an 8-slot single-elimination bracket."""
    all_opponents = _get_all_opponents()
    if len(all_opponents) < 7:
        return None

    chosen = random.sample(all_opponents, 7)
    player_slot_idx = random.randint(0, NUM_SLOTS - 1)
    slots = []
    opp_idx = 0
    for i in range(NUM_SLOTS):
        if i == player_slot_idx:
            slots.append({
                "slot": i,
                "name": player_name,
                "deck_id": player_deck_id,
                "is_player": True,
                "opponent_id": None,
            })
        else:
            opp = chosen[opp_idx]
            opp_idx += 1
            slots.append({
                "slot": i,
                "name": opp["name"],
                "deck_id": str(opp["deck_id"]),
                "is_player": False,
                "opponent_id": opp["id"],
            })
    return slots


class _DeckPickerPopup(ModalView):
    """Simple deck-selection popup for choosing the player's tournament deck."""

    def __init__(self, on_selected, **kwargs):
        kwargs.setdefault("size_hint", _C["deck_picker"]["overlay_size"])
        kwargs.setdefault("background_color", (0.92, 0.90, 0.86, 0.97))
        super().__init__(**kwargs)
        self._on_selected = on_selected

        grouped = load_grouped_decks(mode_filter="sp")
        dcfg = _C["deck_picker"]

        root_box = BoxLayout(orientation="vertical", padding=14, spacing=8)

        root_box.add_widget(Label(
            text="Select Your Tournament Deck",
            font_name=dcfg["title_font_name"],
            font_size=dcfg["title_font_size"],
            color=dcfg["title_color"],
            size_hint=(1, None),
            height=38,
            halign="left",
            valign="middle",
        ))

        scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False, do_scroll_y=True, bar_width=8)
        scroll_content = BoxLayout(
            orientation="vertical", size_hint_y=None, spacing=4, padding=[2, 0]
        )
        scroll_content.bind(minimum_height=scroll_content.setter("height"))

        db_cfg = dcfg["deck_button"]
        all_decks = grouped["player"] + grouped["default"]
        for deck in all_decks:
            is_readonly = " (Read Only)" if deck.get("is_readonly") else ""
            btn = Button(
                text=f"{deck['deck_name']}  (ID: {deck['deck_id']}){is_readonly}",
                font_name=db_cfg["font_name"],
                font_size=db_cfg["font_size"],
                size_hint=(1, None),
                height=db_cfg["height"],
                background_normal="",
                background_color=db_cfg["bg_color"],
                color=db_cfg["color"],
                halign="left",
                valign="middle",
            )
            btn._deck_info = deck
            btn.bind(on_release=lambda _, d=deck: self._pick(d))
            scroll_content.add_widget(btn)

        scroll.add_widget(scroll_content)
        root_box.add_widget(scroll)

        cancel = Button(
            text="Cancel",
            font_name=dcfg["cancel_button"]["font_name"],
            font_size=dcfg["cancel_button"]["font_size"],
            background_normal="",
            background_color=dcfg["cancel_button"]["bg_color"],
            color=dcfg["cancel_button"]["color"],
            size_hint=(1, None),
            height=dcfg["cancel_button"]["height"],
        )
        cancel.bind(on_release=self.dismiss)
        root_box.add_widget(cancel)

        self.add_widget(root_box)

    def _pick(self, deck):
        self.dismiss()
        self._on_selected(deck)


class TournamentScreen(Screen):
    """Single-elimination 8-player tournament screen."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._state = None
        self._expecting_match_result = False
        self._sim_complete = False
        self._sim_winner_slot = None
        self._sim_result_stdout = ""
        self._sim_lock = threading.Lock()

        self._root = FloatLayout()
        self.add_widget(self._root)

    # ==================================================================
    # Lifecycle
    # ==================================================================

    def on_enter(self, *args):
        self._root.clear_widgets()
        self._state = load_tournament_state()

        if self._expecting_match_result:
            self._expecting_match_result = False
            self._process_player_match_result()
            self._state = load_tournament_state()
            if self._state is None:
                self._build_entry_ui()
                return
            # Tournament was just finalized — rewards already displayed
            if self._state.get("_finalized"):
                return

        if self._state is None:
            self._build_entry_ui()
        else:
            self._build_bracket_ui()

    # ==================================================================
    # Entry UI (no active tournament)
    # ==================================================================

    def _build_entry_ui(self):
        """Show background, title, and entry panel — all FloatLayout positioned."""
        bg = Image(
            source=_C["background"]["source"],
            pos_hint=_C["background"]["pos_hint"],
            size_hint=_C["background"]["size_hint"],
            allow_stretch=_C["background"]["allow_stretch"],
            keep_ratio=_C["background"]["keep_ratio"],
        )
        self._root.add_widget(bg)

        self._root.add_widget(Label(
            text="Tournament",
            font_name=_C["title"]["font_name"],
            font_size=_C["title"]["font_size"],
            color=_C["title"]["color"],
            pos_hint=_C["title_area"]["pos_hint"],
            size_hint=_C["title_area"]["size_hint"],
            halign="center", valign="middle",
        ))

        # Entry panel — FloatLayout with RoundedRectangle background
        panel = FloatLayout(
            pos_hint=_C["entry_panel"]["pos_hint"],
            size_hint=_C["entry_panel"]["size_hint"],
        )
        with panel.canvas.before:
            Color(*_C["entry_panel"]["bg_color"])
            RoundedRectangle(
                pos=panel.pos, size=panel.size,
                radius=[_C["entry_panel"]["border_radius"]],
            )
        panel.bind(
            pos=lambda i, v: self._update_panel_bg(i, "entry_panel"),
            size=lambda i, v: self._update_panel_bg(i, "entry_panel"),
        )

        # All children positioned with explicit pos_hint inside the panel
        panel.add_widget(Label(
            text="Enter the Tournament",
            font_name=_C["entry_title"]["font_name"],
            font_size=_C["entry_title"]["font_size"],
            color=_C["entry_title"]["color"],
            pos_hint={"center_x": 0.5, "top": 0.96},
            size_hint=(0.88, 0.10),
            halign="center", valign="middle",
        ))

        panel.add_widget(Label(
            text="8-Player Single Elimination · 3 Rounds",
            font_name=_C["entry_detail"]["font_name"],
            font_size=_C["entry_detail"]["font_size"],
            color=_C["entry_detail"]["color"],
            pos_hint={"center_x": 0.5, "top": 0.86},
            size_hint=(0.88, 0.05),
            halign="center", valign="middle",
        ))

        panel.add_widget(Label(
            text=f"Entry Fee: {ENTRY_FEE} gold",
            font_name=_C["entry_gold"]["font_name"],
            font_size=_C["entry_gold"]["font_size"],
            color=_C["entry_gold"]["color"],
            pos_hint={"center_x": 0.5, "top": 0.80},
            size_hint=(0.88, 0.06),
            halign="center", valign="middle",
        ))

        # Reward breakdown — 4 labels positioned top to bottom
        reward_texts = [
            "· Lose Round 1 » 4 packs  (same as buying packs)",
            "· Lose Round 2 » 6 packs  (+2 per round won)",
            "· Lose Finals   » 8 packs  (+2 per round won)",
            "· WIN IT ALL    » 12 packs + a rare Gift!",
        ]
        reward_y = 0.72
        for txt in reward_texts:
            panel.add_widget(Label(
                text=txt,
                font_name=_C["entry_rewards"]["font_name"],
                font_size=_C["entry_rewards"]["font_size"],
                color=_C["entry_rewards"]["color"],
                pos_hint={"x": 0.06, "top": reward_y},
                size_hint=(0.88, 0.045),
                halign="left", valign="middle",
            ))
            reward_y -= 0.048

        # Gold check
        progress = load_player_progress()
        gold = progress.get("currency", 0)
        can_afford = gold >= ENTRY_FEE

        if not can_afford:
            panel.add_widget(Label(
                text=f"Not enough gold (need {ENTRY_FEE}, have {gold})",
                font_name=_C["entry_detail"]["font_name"],
                font_size="14sp",
                color=(0.85, 0.30, 0.30, 1),
                pos_hint={"center_x": 0.5, "top": 0.53},
                size_hint=(0.88, 0.05),
                halign="center", valign="middle",
            ))

        # Enter button — at bottom of panel
        enter_btn = Button(
            text=f"Enter Tournament ({ENTRY_FEE} gold)" if can_afford
            else f"Need {ENTRY_FEE - gold} more gold",
            font_name=_C["enter_button"]["font_name"],
            font_size=_C["enter_button"]["font_size"],
            background_normal="",
            background_color=_C["enter_button"]["bg_color"] if can_afford
            else _C["enter_button"]["disabled_bg"],
            color=_C["enter_button"]["text_color"] if can_afford
            else _C["enter_button"]["disabled_text"],
            pos_hint={"center_x": 0.5, "y": 0.04},
            size_hint=(0.72, 0.13),
            disabled=not can_afford,
        )
        enter_btn.bind(on_release=self._on_enter_tournament)
        panel.add_widget(enter_btn)

        self._root.add_widget(panel)

        # Back button
        back_btn = BackMenuButton(
            text="Back",
            pos_hint=_C["back_button"]["pos_hint"],
            size_hint=_C["back_button"]["size_hint"],
            text_color=_C["back_button"]["text_color"],
            hover_color=_C["back_button"]["hover_color"],
            press_color=_C["back_button"]["press_color"],
        )
        back_btn.bind(on_release=lambda _: setattr(self.manager, "current", "single_player_menu"))
        self._root.add_widget(back_btn)

    def _update_panel_bg(self, panel, section="entry_panel"):
        """Redraw rounded rectangle background for a panel."""
        panel.canvas.before.clear()
        with panel.canvas.before:
            Color(*_C[section]["bg_color"])
            RoundedRectangle(
                pos=panel.pos, size=panel.size,
                radius=[_C[section]["border_radius"]],
            )

    # ==================================================================
    # Tournament Entry
    # ==================================================================

    def _on_enter_tournament(self, instance):
        popup = _DeckPickerPopup(on_selected=self._start_tournament)
        popup.open()

    def _start_tournament(self, player_deck):
        new_balance = add_currency(-ENTRY_FEE)
        if new_balance < 0:
            add_currency(ENTRY_FEE)
            return

        slots = _generate_bracket(str(player_deck["deck_id"]))
        if slots is None:
            add_currency(ENTRY_FEE)
            return

        player_slot = next(s["slot"] for s in slots if s["is_player"])

        self._state = {
            "entry_fee": ENTRY_FEE,
            "round": 1,
            "player_deck_id": str(player_deck["deck_id"]),
            "player_deck_name": player_deck["deck_name"],
            "player_slot": player_slot,
            "bracket_slots": slots,
            "results": {},
            "player_alive": True,
            "packs_earned": 4,
            "pending_player_match": True,
        }

        save_tournament_state(self._state)
        self._root.clear_widgets()
        self._build_bracket_ui()

    # ==================================================================
    # Bracket UI
    # ==================================================================

    def _build_bracket_ui(self):
        if self._state is None:
            self._build_entry_ui()
            return

        state = self._state
        current_round = state["round"]

        bg = Image(
            source=_C["background"]["source"],
            pos_hint=_C["background"]["pos_hint"],
            size_hint=_C["background"]["size_hint"],
            allow_stretch=_C["background"]["allow_stretch"],
            keep_ratio=_C["background"]["keep_ratio"],
        )
        self._root.add_widget(bg)

        round_names = {1: "Quarterfinals", 2: "Semifinals", 3: "Finals"}
        self._root.add_widget(Label(
            text=f"Tournament \u2014 {round_names.get(current_round, f'Round {current_round}')}",
            font_name=_C["title"]["font_name"],
            font_size=_C["title"]["font_size"],
            color=_C["title"]["color"],
            pos_hint=_C["title_area"]["pos_hint"],
            size_hint=_C["title_area"]["size_hint"],
            halign="center", valign="middle",
        ))

        packs = state.get("packs_earned", 0)
        self._root.add_widget(Label(
            text="Packs earned so far: " + str(packs) + "  |  " +
                 ("Still in it!" if state['player_alive'] else "Eliminated \u2014 watching remainder"),
            font_name=_C["subtitle"]["font_name"],
            font_size=_C["subtitle"]["font_size"],
            color=_C["subtitle"]["color"],
            pos_hint=_C["subtitle_area"]["pos_hint"],
            size_hint=_C["subtitle_area"]["size_hint"],
            halign="center", valign="middle",
        ))

        bracket_area = BoxLayout(
            orientation="vertical",
            pos_hint=_C["bracket_area"]["pos_hint"],
            size_hint=_C["bracket_area"]["size_hint"],
        )
        self._build_matchup_cards(bracket_area, current_round)
        self._root.add_widget(bracket_area)

        self._build_bottom_buttons()

    # ==================================================================
    # Survivors & Matchup Pairs
    # ==================================================================

    def _get_survivors_for_round(self, round_num):
        state = self._state
        if round_num == 1:
            return list(range(NUM_SLOTS))
        survivors = []
        prev_results = state["results"].get(str(round_num - 1), [])
        for match in prev_results:
            survivors.append(match["winner_slot"])
        return survivors

    def _get_matchup_pairs(self, round_num, survivors):
        if round_num == 1:
            return [(0, 1), (2, 3), (4, 5), (6, 7)]
        elif round_num == 2:
            sorted_survivors = sorted(survivors)
            top_half = [s for s in sorted_survivors if s in (0, 1, 2, 3)]
            bottom_half = [s for s in sorted_survivors if s in (4, 5, 6, 7)]
            pairs = []
            if len(top_half) == 2:
                pairs.append((top_half[0], top_half[1]))
            if len(bottom_half) == 2:
                pairs.append((bottom_half[0], bottom_half[1]))
            return pairs
        elif round_num == 3:
            sorted_survivors = sorted(survivors)
            if len(sorted_survivors) >= 2:
                return [(sorted_survivors[0], sorted_survivors[1])]
            elif len(sorted_survivors) == 1:
                return [(sorted_survivors[0], None)]
            return []
        return []

    # ==================================================================
    # Matchup cards — inside a ScrollView, each card shows heroine images
    # ==================================================================

    def _build_matchup_cards(self, parent, current_round):
        """Build scrollable matchup card list."""
        slots = self._state["bracket_slots"]
        survivors = self._get_survivors_for_round(current_round)
        pairs = self._get_matchup_pairs(current_round, survivors)
        results = self._state["results"].get(str(current_round), [])

        if not pairs:
            self._build_final_results(parent)
            return

        scroll = ScrollView(
            size_hint=(1, 1), pos_hint={"x": 0, "y": 0},
            do_scroll_x=False, do_scroll_y=True, bar_width=6,
        )
        content = BoxLayout(
            orientation="vertical", size_hint_y=None, spacing=8, padding=[4, 2],
        )
        content.bind(minimum_height=content.setter("height"))

        match_num = 0
        for idx, pair in enumerate(pairs):
            slot_a, slot_b = pair[0], pair[1]
            card_a = slots[slot_a]
            card_b = slots[slot_b] if slot_b is not None else None

            existing = None
            for r in results:
                if r["slot_a"] == slot_a and r.get("slot_b") == slot_b:
                    existing = r
                    break

            match_num += 1
            card = self._build_matchup_card(
                match_num, current_round,
                slot_a, slot_b, card_a, card_b, existing,
            )
            content.add_widget(card)

        content.add_widget(Label(size_hint=(1, None), height=12))  # bottom spacer
        scroll.add_widget(content)
        parent.add_widget(scroll)

    def _build_matchup_card(self, match_num, round_num,
                            slot_a, slot_b, card_a, card_b,
                            existing_result):
        """Build a single matchup card with heroine images and details."""
        mc = _C["matchup_card"]
        is_player_match = card_a["is_player"] or (card_b and card_b["is_player"])

        bg_color = mc["bg_pending"]
        if existing_result:
            bg_color = mc["bg_complete"]
        elif is_player_match:
            bg_color = mc["bg_player"]

        # Card container — tall card dominated by heroine images
        card = BoxLayout(orientation="vertical", size_hint=(1, None), height=mc["height"],
                         padding=mc["padding"], spacing=mc["spacing"])
        with card.canvas.before:
            Color(*bg_color)
            RoundedRectangle(
                pos=card.pos, size=card.size,
                radius=[mc["border_radius"]],
            )
        card.bind(
            pos=lambda i, v, c=bg_color: self._update_card_bg(i, c),
            size=lambda i, v, c=bg_color: self._update_card_bg(i, c),
        )

        # Match header row: number + round
        round_names = {1: "Quarterfinal", 2: "Semifinal", 3: "Final"}
        header = BoxLayout(orientation="horizontal", size_hint=(1, None), height=22)
        header.add_widget(Label(
            text=f"Match {match_num}  \u2014  {round_names.get(round_num, f'Round {round_num}')}",
            font_name=mc["font_name"],
            font_size="14sp",
            color=(0.70, 0.65, 0.75, 1),
            size_hint=(0.7, 1),
            halign="left", valign="middle",
        ))
        if existing_result:
            header.add_widget(Label(
                text=f"Winner: {existing_result['winner_name'][:18]}",
                font_name=mc["font_name"],
                font_size="14sp",
                color=mc["winner_color"],
                size_hint=(0.3, 1),
                halign="right", valign="middle",
            ))
        card.add_widget(header)

        # Main row: Left player + VS + Right player with heroine images
        main_row = BoxLayout(orientation="horizontal", spacing=6, size_hint=(1, 1))

        # Left side
        main_row.add_widget(self._build_player_box(card_a, slot_a, existing_result))

        # VS divider
        vs_box = BoxLayout(orientation="vertical", size_hint=(0.08, 1))
        vs_box.add_widget(Label(
            text="VS",
            font_name=mc["font_name"],
            font_size="18sp",
            color=mc["vs_color"],
            size_hint=(1, 1),
            halign="center", valign="middle",
        ))
        main_row.add_widget(vs_box)

        # Right side
        main_row.add_widget(self._build_player_box(card_b, slot_b, existing_result))

        card.add_widget(main_row)

        # Bottom action row
        bottom = BoxLayout(orientation="horizontal", size_hint=(1, None), height=34, spacing=6)

        if existing_result and not is_player_match and existing_result.get("sim_output"):
            detail_btn = Button(
                text="View Sim Details",
                font_name=_C["sim_status"]["font_name"],
                font_size="12sp",
                background_normal="",
                background_color=(0.22, 0.35, 0.58, 0.88),
                color=(0.92, 0.92, 0.96, 1),
                size_hint=(1, 1),
            )
            detail_btn.bind(on_release=lambda _, r=existing_result: self._show_sim_details(r))
            bottom.add_widget(detail_btn)
        elif is_player_match and self._state.get("pending_player_match"):
            play_btn = Button(
                text="Play Match!",
                font_name=_C["play_button"]["font_name"],
                font_size=_C["play_button"]["font_size"],
                background_normal="",
                background_color=_C["play_button"]["bg_color"],
                color=_C["play_button"]["text_color"],
                size_hint=(1, 1),
            )
            play_btn.bind(on_release=lambda _: self._launch_player_match(
                slot_a, slot_b, card_a, card_b))
            bottom.add_widget(play_btn)
        elif is_player_match and not self._state.get("pending_player_match"):
            bottom.add_widget(Label(
                text="Simulating other matches first...",
                font_name=_C["sim_status"]["font_name"],
                font_size=_C["sim_status"]["font_size"],
                color=_C["sim_status"]["color"],
                size_hint=(1, 1),
                halign="center", valign="middle",
            ))
        else:
            bottom.add_widget(Label(
                text="Pending...",
                font_name=_C["sim_status"]["font_name"],
                font_size=_C["sim_status"]["font_size"],
                color=_C["sim_status"]["color"],
                size_hint=(1, 1),
                halign="center", valign="middle",
            ))

        card.add_widget(bottom)

        return card

    def _build_player_box(self, slot_data, slot_num, existing_result):
        """Build a player info box — heroine images fill nearly all the height."""
        mc = _C["matchup_card"]
        if slot_data is None:
            box = BoxLayout(orientation="vertical", size_hint=(0.46, 1), spacing=2)
            box.add_widget(Label(
                text="BYE",
                font_name=mc["font_name"],
                font_size="16sp",
                color=(0.5, 0.5, 0.5, 1),
                size_hint=(1, 0.4),
                halign="center", valign="middle",
            ))
            return box

        # Name color
        name_color = mc["player_highlight"] if slot_data["is_player"] else (1, 1, 1, 0.85)
        if existing_result:
            if existing_result["winner_slot"] == slot_num:
                name_color = mc["winner_color"]
            else:
                name_color = mc["loser_color"]

        box = BoxLayout(orientation="vertical", size_hint=(0.46, 1), spacing=1)

        # Name — thin banner
        box.add_widget(Label(
            text=slot_data["name"][:20],
            font_name=mc["font_name"],
            font_size=mc["font_size"],
            color=name_color,
            size_hint=(1, 0.08),
            halign="center", valign="middle",
        ))

        # Deck ID — tiny
        box.add_widget(Label(
            text=f"Deck #{slot_data['deck_id']}",
            font_name=mc["font_name"],
            font_size="10sp",
            color=(0.55, 0.50, 0.60, 1),
            size_hint=(1, 0.07),
            halign="center", valign="middle",
        ))

        # Heroine images — fill the rest of the card
        heroines = _get_deck_heroines(slot_data["deck_id"])
        img_row = BoxLayout(orientation="horizontal", size_hint=(1, 0.85), spacing=3)
        if heroines:
            for cn in heroines:
                img_path = game_assets.card_art_path(f"card_{cn:03d}.png")
                if not os.path.exists(img_path):
                    img_path = game_assets.card_art_path("cardback_default.png")
                img = Image(
                    source=img_path,
                    size_hint=(0.25, 1),
                    allow_stretch=False,
                    keep_ratio=True,
                )
                img_row.add_widget(img)
            for _ in range(4 - len(heroines)):
                img_row.add_widget(Label(size_hint=(0.25, 1)))
        else:
            img_row.add_widget(Label(
                text="(no heroines)",
                font_name=mc["font_name"],
                font_size="11sp",
                color=(0.50, 0.45, 0.55, 1),
                size_hint=(1, 1),
                halign="center", valign="middle",
            ))
        box.add_widget(img_row)

        return box

    def _update_card_bg(self, card, bg_color):
        card.canvas.before.clear()
        with card.canvas.before:
            Color(*bg_color)
            RoundedRectangle(
                pos=card.pos, size=card.size,
                radius=[_C["matchup_card"]["border_radius"]],
            )

    # ==================================================================
    # Bottom Buttons (FloatLayout row)
    # ==================================================================

    def _build_bottom_buttons(self):
        """Build bottom row using FloatLayout."""
        btn_float = FloatLayout(
            size_hint=(0.70, 0.06),
            pos_hint={"center_x": 0.5, "y": 0.02},
        )

        current_round = self._state["round"]
        survivors = self._get_survivors_for_round(current_round)
        pairs = self._get_matchup_pairs(current_round, survivors)
        results = self._state["results"].get(str(current_round), [])
        completed_slots = {r["slot_a"] for r in results}

        has_pending_sim = False
        for pair in pairs:
            if pair[0] not in completed_slots:
                slot_a, slot_b = pair[0], pair[1]
                card_a = self._state["bracket_slots"][slot_a]
                is_player = card_a["is_player"] or (
                    slot_b is not None and self._state["bracket_slots"][slot_b]["is_player"]
                )
                if not is_player:
                    has_pending_sim = True
                    break

        if has_pending_sim:
            sim_btn = Button(
                text="Sim. AI Matches",
                font_name=_C["play_button"]["font_name"],
                font_size="15sp",
                background_normal="",
                background_color=(0.28, 0.38, 0.58, 0.95),
                color=_C["play_button"]["text_color"],
                pos_hint={"center_x": 0.25, "center_y": 0.5},
                size_hint=(0.42, 0.85),
            )
            sim_btn.bind(on_release=lambda _: self._sim_all_pending())
            btn_float.add_widget(sim_btn)

        # Green shortcut "Play Match!" when only the player's match remains
        if (not has_pending_sim and self._state.get("pending_player_match")
                and self._state.get("player_alive")):
            # Find the player's match pair
            survivors = self._get_survivors_for_round(current_round)
            for pair in pairs:
                slot_a, slot_b = pair[0], pair[1]
                card_a = self._state["bracket_slots"][slot_a]
                card_b = self._state["bracket_slots"][slot_b] if slot_b is not None else None
                if card_a["is_player"] or (card_b and card_b["is_player"]):
                    play_shortcut = Button(
                        text="Play Match!",
                        font_name=_C["play_button"]["font_name"],
                        font_size="17sp",
                        background_normal="",
                        background_color=_C["play_button"]["bg_color"],
                        color=_C["play_button"]["text_color"],
                        pos_hint={"center_x": 0.25, "center_y": 0.5},
                        size_hint=(0.42, 0.85),
                    )
                    play_shortcut.bind(on_release=lambda _: self._launch_player_match(
                        slot_a, slot_b, card_a, card_b))
                    btn_float.add_widget(play_shortcut)
                    break

        forfeit_btn = Button(
            text="Forfeit",
            font_name=_C["forfeit_button"]["font_name"],
            font_size=_C["forfeit_button"]["font_size"],
            background_normal="",
            background_color=_C["forfeit_button"]["bg_color"],
            color=_C["forfeit_button"]["text_color"],
            pos_hint={"center_x": 0.60, "center_y": 0.5},
            size_hint=(0.18, 0.75),
        )
        forfeit_btn.bind(on_release=self._on_forfeit)
        btn_float.add_widget(forfeit_btn)

        back_btn = BackMenuButton(
            text="Back",
            pos_hint={"center_x": 0.85, "center_y": 0.5},
            size_hint=(0.22, 0.90),
            text_color=_C["back_button"]["text_color"],
            hover_color=_C["back_button"]["hover_color"],
            press_color=_C["back_button"]["press_color"],
        )
        back_btn.bind(on_release=lambda _: setattr(self.manager, "current", "single_player_menu"))
        btn_float.add_widget(back_btn)

        self._root.add_widget(btn_float)

    # ==================================================================
    # Player Match
    # ==================================================================

    def _launch_player_match(self, slot_a, slot_b, card_a, card_b):
        if card_a["is_player"]:
            opponent = card_b
        else:
            opponent = card_a

        cardgame = self.manager.get_screen("cardgame")

        from load_player_decks import load_player_decks, load_default_decks

        player_deck_id = self._state["player_deck_id"]
        player_decks = load_player_decks()
        default_decks = load_default_decks(available_to_player_id=None)

        player_deck = None
        for d in player_decks + default_decks:
            if str(d["deck_id"]) == str(player_deck_id):
                player_deck = d
                break

        if player_deck is None:
            return

        cardgame.selected_deck = player_deck
        cardgame.opponent_deck_id = opponent["deck_id"]
        cardgame.current_ai_opponent_id = opponent.get("opponent_id", 0)
        cardgame._opponent_defeat_recorded = False
        cardgame.game_mode = "ai"
        cardgame.game_context.game_mode = "ai"
        cardgame._tournament_mode = True

        match_result = self.manager.get_screen("match_result")
        match_result._return_screen = "tournament"

        self._expecting_match_result = True
        self._state["pending_player_match"] = False
        save_tournament_state(self._state)

        self.manager.current = "cardgame"

    def _process_player_match_result(self):
        match_result = self.manager.get_screen("match_result")
        state = self._state
        if state is None:
            return

        player_won = (match_result.winner == "USER")

        current_round = state["round"]
        player_slot = state["player_slot"]
        survivors = self._get_survivors_for_round(current_round)
        pairs = self._get_matchup_pairs(current_round, survivors)

        player_pair = None
        for pair in pairs:
            slot_a, slot_b = pair[0], pair[1]
            if slot_a == player_slot or slot_b == player_slot:
                player_pair = pair
                break

        if player_pair is None:
            return

        slot_a, slot_b = player_pair[0], player_pair[1]
        if player_slot == slot_a:
            opponent_slot = slot_b
        else:
            opponent_slot = slot_a

        winner_slot = player_slot if player_won else opponent_slot
        result = {
            "slot_a": slot_a,
            "slot_b": slot_b,
            "winner_slot": winner_slot,
            "winner_name": self._state["bracket_slots"][winner_slot]["name"],
        }

        if str(current_round) not in state["results"]:
            state["results"][str(current_round)] = []
        state["results"][str(current_round)].append(result)

        if not player_won:
            state["player_alive"] = False
            state["packs_earned"] = REWARDS_SCHEDULE.get(current_round, 4)
        else:
            state["packs_earned"] = state.get("packs_earned", 4) + 2

        save_tournament_state(state)

        if player_won and self._all_matches_in_round_complete(current_round):
            self._advance_round()
        elif not player_won:
            self._sim_remaining_after_elimination()

    # ==================================================================
    # AI Simulation
    # ==================================================================

    def _sim_all_pending(self):
        state = self._state
        current_round = state["round"]
        survivors = self._get_survivors_for_round(current_round)
        pairs = self._get_matchup_pairs(current_round, survivors)
        results = state["results"].get(str(current_round), [])
        completed_slots = {r["slot_a"] for r in results}

        pending_pairs = []
        for pair in pairs:
            if pair[0] not in completed_slots:
                slot_a, slot_b = pair[0], pair[1]
                card_a = state["bracket_slots"][slot_a]
                card_b = state["bracket_slots"][slot_b] if slot_b is not None else None
                is_player = card_a["is_player"] or (card_b and card_b["is_player"])
                if not is_player and card_b is not None:
                    pending_pairs.append((slot_a, slot_b, card_a, card_b))

        if not pending_pairs:
            if self._all_matches_in_round_complete(current_round):
                self._advance_round()
            return

        self._sim_next_match(pending_pairs, 0, current_round)

    def _sim_next_match(self, pending_pairs, idx, round_num):
        if idx >= len(pending_pairs):
            if self._all_matches_in_round_complete(round_num):
                self._advance_round()
            return

        slot_a, slot_b, card_a, card_b = pending_pairs[idx]
        deck_a = card_a["deck_id"]
        deck_b = card_b["deck_id"]

        self._sim_complete = False
        self._sim_winner_slot = None

        self._root.clear_widgets()
        self._state["_sim_status"] = f"Simulating: {card_a['name'][:20]} vs {card_b['name'][:20]}"
        self._build_bracket_ui()

        def run_sim():
            try:
                winner_slot, _sim_stdout = self._run_sim_match(deck_a, deck_b, slot_a, slot_b)
                with self._sim_lock:
                    self._sim_winner_slot = winner_slot
                    self._sim_result_stdout = _sim_stdout
                    self._sim_complete = True
            except Exception as e:
                print(f"[Tournament] Sim failed: {e}")
                with self._sim_lock:
                    self._sim_winner_slot = slot_a
                    self._sim_result_stdout = f"SIM ERROR: {e}"
                    self._sim_complete = True

        thread = threading.Thread(target=run_sim, daemon=True)
        thread.start()

        def check_sim(dt):
            with self._sim_lock:
                done = self._sim_complete
                w_slot = self._sim_winner_slot
                sim_stdout = self._sim_result_stdout
            if not done:
                Clock.schedule_once(check_sim, 0.1)
                return

            winner_slot = w_slot
            self._state.pop("_sim_status", None)

            result = {
                "slot_a": slot_a,
                "slot_b": slot_b,
                "winner_slot": winner_slot,
                "winner_name": self._state["bracket_slots"][winner_slot]["name"],
                "sim_output": sim_stdout,
            }
            if str(round_num) not in self._state["results"]:
                self._state["results"][str(round_num)] = []
            self._state["results"][str(round_num)].append(result)
            save_tournament_state(self._state)

            self._root.clear_widgets()
            self._build_bracket_ui()
            self._sim_next_match(pending_pairs, idx + 1, round_num)

        Clock.schedule_once(check_sim, 0.1)

    def _sim_remaining_after_elimination(self):
        state = self._state
        current_round = state["round"]
        survivors = self._get_survivors_for_round(current_round)
        pairs = self._get_matchup_pairs(current_round, survivors)
        results = state["results"].get(str(current_round), [])
        completed_slots = {r["slot_a"] for r in results}

        pending_pairs = []
        for pair in pairs:
            if pair[0] not in completed_slots:
                slot_a, slot_b = pair[0], pair[1]
                card_a = state["bracket_slots"][slot_a]
                card_b = state["bracket_slots"][slot_b] if slot_b is not None else None
                if card_b is not None:
                    pending_pairs.append((slot_a, slot_b, card_a, card_b))

        def sim_remaining():
            for slot_a, slot_b, card_a, card_b in pending_pairs:
                try:
                    winner_slot, sim_stdout = self._run_sim_match(
                        card_a["deck_id"], card_b["deck_id"], slot_a, slot_b)
                except Exception:
                    winner_slot = slot_a
                    sim_stdout = "SIM ERROR (exception)"

                result = {
                    "slot_a": slot_a,
                    "slot_b": slot_b,
                    "winner_slot": winner_slot,
                    "winner_name": self._state["bracket_slots"][winner_slot]["name"],
                    "sim_output": sim_stdout,
                }
                if str(current_round) not in self._state["results"]:
                    self._state["results"][str(current_round)] = []
                self._state["results"][str(current_round)].append(result)
                save_tournament_state(self._state)

            for rnd in range(current_round + 1, NUM_ROUNDS + 1):
                self._sim_full_round(rnd)
                save_tournament_state(self._state)

            self._finalize_tournament()

        thread = threading.Thread(target=sim_remaining, daemon=True)
        thread.start()

        def check_done(dt):
            if thread.is_alive():
                Clock.schedule_once(check_done, 0.2)
                return
            self._state = load_tournament_state()
            self._root.clear_widgets()
            self._build_bracket_ui()
            self._show_final_rewards()

        Clock.schedule_once(check_done, 0.2)

    def _sim_full_round(self, round_num):
        survivors = self._get_survivors_for_round(round_num)
        pairs = self._get_matchup_pairs(round_num, survivors)
        state = self._state
        if str(round_num) not in state["results"]:
            state["results"][str(round_num)] = []

        for pair in pairs:
            slot_a, slot_b = pair[0], pair[1]
            if slot_b is None:
                state["results"][str(round_num)].append({
                    "slot_a": slot_a, "slot_b": None,
                    "winner_slot": slot_a,
                    "winner_name": state["bracket_slots"][slot_a]["name"],
                })
                continue

            card_a = state["bracket_slots"][slot_a]
            card_b = state["bracket_slots"][slot_b]
            try:
                winner_slot, sim_stdout = self._run_sim_match(
                    card_a["deck_id"], card_b["deck_id"], slot_a, slot_b)
            except Exception:
                winner_slot = slot_a
                sim_stdout = "SIM ERROR (exception)"

            state["results"][str(round_num)].append({
                "slot_a": slot_a, "slot_b": slot_b,
                "winner_slot": winner_slot,
                "winner_name": state["bracket_slots"][winner_slot]["name"],
                "sim_output": sim_stdout,
            })

    def _run_sim_match(self, deck_a_id, deck_b_id, slot_a, slot_b):
        cmd = [
            sys.executable, _SIM_RUNNER,
            "--deck-a", str(deck_a_id),
            "--deck-b", str(deck_b_id),
            "--games", "1",
            "--difficulty", "intermediate",
        ]
        env = os.environ.copy()
        env["KIVY_NO_ARGS"] = "1"

        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, env=env,
                cwd=_PROJECT_ROOT, timeout=120,
            )
            stdout = result.stdout
            winner_slot = slot_a  # default

            if "winner=USER" in stdout:
                winner_slot = slot_a
            elif "winner=OP" in stdout:
                winner_slot = slot_b
            else:
                for line in stdout.split("\n"):
                    if "winner=" in line:
                        if "USER" in line:
                            winner_slot = slot_a
                        elif "OP" in line:
                            winner_slot = slot_b
                        break
                else:
                    winner_slot = slot_a if random.random() < 0.5 else slot_b

            return winner_slot, stdout
        except Exception as e:
            print(f"[Tournament] Sim subprocess failed: {e}")
            return slot_a, f"SIM FAILED: {e}"

    # ==================================================================
    # Round Progression
    # ==================================================================

    def _all_matches_in_round_complete(self, round_num):
        survivors = self._get_survivors_for_round(round_num)
        pairs = self._get_matchup_pairs(round_num, survivors)
        results = self._state["results"].get(str(round_num), [])
        completed_slots = {r["slot_a"] for r in results}
        return all(pair[0] in completed_slots for pair in pairs)

    def _advance_round(self):
        state = self._state
        current_round = state["round"]

        if current_round >= NUM_ROUNDS:
            self._finalize_tournament()
            return

        state["round"] = current_round + 1

        if state["player_alive"]:
            prev_results = state["results"].get(str(current_round), [])
            player_slot = state["player_slot"]
            player_advanced = False
            for r in prev_results:
                if r["slot_a"] == player_slot or r.get("slot_b") == player_slot:
                    if r["winner_slot"] == player_slot:
                        player_advanced = True
                    break

            if player_advanced:
                state["pending_player_match"] = True
            else:
                state["player_alive"] = False

        save_tournament_state(state)
        self._root.clear_widgets()
        self._build_bracket_ui()

    def _finalize_tournament(self):
        state = self._state
        if state is None:
            return

        player_alive = state.get("player_alive", False)
        packs_earned = state.get("packs_earned", 4)

        if player_alive and state.get("round", 1) >= NUM_ROUNDS:
            packs_earned = 12
            state["packs_earned"] = packs_earned

            from gifts_data import GIFTS
            tier3_gifts = [g for g in GIFTS if g["tier"] == 3]
            if tier3_gifts:
                gift = random.choice(tier3_gifts)
                add_inventory_item(gift["id"], 1)
                state["_gift_awarded"] = gift["name"]
        else:
            eliminated_round = state.get("round", 1)
            packs_earned = REWARDS_SCHEDULE.get(eliminated_round, 4)
            state["packs_earned"] = packs_earned

        for _ in range(packs_earned):
            add_inventory_item("pack_standard", 1)

        state["_finalized"] = True
        save_tournament_state(state)
        self._root.clear_widgets()
        self._build_bracket_ui()
        self._show_final_rewards()

    # ==================================================================
    # Rewards Display (FloatLayout)
    # ==================================================================

    def _show_final_rewards(self):
        state = self._state
        if state is None:
            return

        packs = state.get("packs_earned", 0)
        player_won = state.get("player_alive", False) and state.get("round", 1) >= NUM_ROUNDS

        panel = FloatLayout(
            pos_hint=_C["rewards_panel"]["pos_hint"],
            size_hint=_C["rewards_panel"]["size_hint"],
        )
        with panel.canvas.before:
            Color(*_C["rewards_panel"]["bg_color"])
            RoundedRectangle(
                pos=panel.pos, size=panel.size,
                radius=[_C["rewards_panel"]["border_radius"]],
            )
        panel.bind(
            pos=lambda i, v: self._update_panel_bg(i, "rewards_panel"),
            size=lambda i, v: self._update_panel_bg(i, "rewards_panel"),
        )

        panel.add_widget(Label(
            text="TOURNAMENT CHAMPION!" if player_won else "Tournament Complete!",
            font_name=_C["rewards_title"]["font_name"],
            font_size=_C["rewards_title"]["font_size"],
            color=_C["rewards_title"]["color"],
            pos_hint={"center_x": 0.5, "top": 0.93},
            size_hint=(0.85, 0.10),
            halign="center", valign="middle",
        ))

        if player_won:
            panel.add_widget(Label(
                text="YOU WON THE TOURNAMENT!",
                font_name=_C["rewards_highlight"]["font_name"],
                font_size=_C["rewards_highlight"]["font_size"],
                color=_C["rewards_highlight"]["color"],
                pos_hint={"center_x": 0.5, "top": 0.83},
                size_hint=(0.85, 0.08),
                halign="center", valign="middle",
            ))

        panel.add_widget(Label(
            text=f"Packs Awarded: {packs}",
            font_name=_C["rewards_detail"]["font_name"],
            font_size=_C["rewards_detail"]["font_size"],
            color=_C["rewards_detail"]["color"],
            pos_hint={"center_x": 0.5, "top": 0.73},
            size_hint=(0.85, 0.07),
            halign="center", valign="middle",
        ))

        gift_name = state.get("_gift_awarded")
        top_y = 0.64
        if gift_name:
            panel.add_widget(Label(
                text=f"Gift Awarded: {gift_name}",
                font_name=_C["rewards_highlight"]["font_name"],
                font_size=_C["rewards_detail"]["font_size"],
                color=_C["rewards_highlight"]["color"],
                pos_hint={"center_x": 0.5, "top": top_y},
                size_hint=(0.85, 0.07),
                halign="center", valign="middle",
            ))
            top_y -= 0.08

        # Always offer a direct way into the inventory (packs + gifts land there).
        inventory_btn = Button(
            text="Open Inventory",
            font_name=_C["inventory_button"]["font_name"],
            font_size=_C["inventory_button"]["font_size"],
            background_normal="",
            background_color=_C["inventory_button"]["bg_color"],
            color=_C["inventory_button"]["text_color"],
            pos_hint={"center_x": 0.5, "top": top_y},
            size_hint=(0.45, 0.11),
        )
        inventory_btn.bind(on_release=self._on_open_inventory)
        panel.add_widget(inventory_btn)

        continue_btn = Button(
            text="Continue",
            font_name=_C["enter_button"]["font_name"],
            font_size=_C["enter_button"]["font_size"],
            background_normal="",
            background_color=_C["enter_button"]["bg_color"],
            color=_C["enter_button"]["text_color"],
            pos_hint={"center_x": 0.5, "y": 0.05},
            size_hint=(0.55, 0.12),
        )
        continue_btn.bind(on_release=self._on_continue_after_tournament)
        panel.add_widget(continue_btn)

        self._root.add_widget(panel)

    def _on_open_inventory(self, instance):
        """Jump straight to the inventory so the player can open their rewards."""
        clear_tournament_state()
        self._state = None
        self._root.clear_widgets()
        self._build_entry_ui()
        if self.manager and self.manager.has_screen("inventory"):
            self.manager.current = "inventory"

    def _on_continue_after_tournament(self, instance):
        clear_tournament_state()
        self._state = None
        self._root.clear_widgets()
        self._build_entry_ui()

    # ==================================================================
    # Forfeit
    # ==================================================================

    def _on_forfeit(self, instance):
        if self._state is None:
            return

        packs = self._state.get("packs_earned", 0)
        content = BoxLayout(orientation="vertical", padding=14, spacing=10)

        content.add_widget(Label(
            text="Forfeit Tournament?",
            font_name=_C["entry_title"]["font_name"],
            font_size="24sp",
            color=(0.92, 0.88, 0.78, 1),
            size_hint=(1, None), height=40,
            halign="center",
        ))
        content.add_widget(Label(
            text=f"You'll keep {packs} packs earned so far,\n"
                 "but lose your entry fee and any chance at more rewards.",
            font_name=_C["entry_detail"]["font_name"],
            font_size=_C["entry_detail"]["font_size"],
            color=_C["entry_detail"]["color"],
            size_hint=(1, None), height=50,
            halign="center",
        ))

        btn_row = BoxLayout(orientation="horizontal", size_hint=(1, None), height=44, spacing=10)
        confirm_btn = Button(
            text="Yes, Forfeit",
            font_name=_C["forfeit_button"]["font_name"],
            font_size="16sp",
            background_normal="",
            background_color=_C["forfeit_button"]["bg_color"],
            color=_C["forfeit_button"]["text_color"],
        )
        cancel_btn = Button(
            text="Cancel",
            font_name=_C["forfeit_button"]["font_name"],
            font_size="16sp",
            background_normal="",
            background_color=(0.22, 0.20, 0.28, 0.90),
            color=(0.92, 0.88, 0.84, 1),
        )
        btn_row.add_widget(confirm_btn)
        btn_row.add_widget(cancel_btn)
        content.add_widget(btn_row)

        popup = Popup(
            title="",
            content=content,
            size_hint=(0.45, 0.30),
            background_color=(0.10, 0.08, 0.16, 0.97),
            auto_dismiss=False,
        )

        def do_forfeit(btn):
            popup.dismiss()
            for _ in range(packs):
                add_inventory_item("pack_standard", 1)
            clear_tournament_state()
            self._state = None
            self._root.clear_widgets()
            self._build_entry_ui()

        confirm_btn.bind(on_release=do_forfeit)
        cancel_btn.bind(on_release=lambda _: popup.dismiss())
        popup.open()

    # ==================================================================
    # Sim Detail Viewer
    # ==================================================================

    def _show_sim_details(self, result):
        """Show a popup with parsed AI match simulation details."""
        sim_output = result.get("sim_output", "")
        winner_name = result.get("winner_name", "?")

        content = BoxLayout(orientation="vertical", padding=14, spacing=8)

        # Title
        content.add_widget(Label(
            text=f"Match Result: {winner_name} wins",
            font_name=_C["entry_title"]["font_name"],
            font_size="22sp",
            color=_C["rewards_highlight"]["color"],
            size_hint=(1, None), height=36,
            halign="center", valign="middle",
        ))

        # Parse sim output for stats
        turns = "?"
        cards_total = "?"
        cards_user = "?"
        cards_op = "?"
        cards_failed = "?"
        keyword_lines = []

        output = sim_output if sim_output else ""
        for line in output.split("\n"):
            line = line.strip()
            # "Match   1: WINNER=USER (5 turns)"
            if "WINNER=" in line and "turns" in line:
                m = re.search(r'\((\d+)\s*turns?\)', line)
                if m:
                    turns = m.group(1)
            # "[Cards: 8 total, 4 USER, 4 OP, 0 failed]"
            elif "[Cards:" in line:
                m_total = re.search(r'(\d+)\s+total', line)
                m_user = re.search(r'(\d+)\s+USER', line)
                m_op = re.search(r'(\d+)\s+OP', line)
                m_fail = re.search(r'(\d+)\s+failed', line)
                if m_total:
                    cards_total = m_total.group(1)
                if m_user:
                    cards_user = m_user.group(1)
                if m_op:
                    cards_op = m_op.group(1)
                if m_fail:
                    cards_failed = m_fail.group(1)
            # Keyword lines: "  Tucks       total=   2  USER=   1  OP=   1"
            elif any(kw in line for kw in ["Tucks", "Peaks", "Gathers", "Recalls",
                   "Illuminates", "Dreams", "Silences", "Twirls", "Discards",
                   "Flips", "Shuffles", "Weaves", "Plucks", "Draws"]):
                m_total = re.search(r'total=\s*(\d+)', line)
                if m_total and int(m_total.group(1)) > 0:
                    keyword_lines.append(line.strip())

        # Stats scroll area
        scroll = ScrollView(
            size_hint=(1, 1), do_scroll_x=False, do_scroll_y=True, bar_width=6,
        )
        scroll_content = BoxLayout(
            orientation="vertical", size_hint_y=None, spacing=4, padding=[4, 0],
        )
        scroll_content.bind(minimum_height=scroll_content.setter("height"))

        def _stat_label(text, fs="14sp"):
            lbl = Label(
                text=text,
                font_name=_C["entry_detail"]["font_name"],
                font_size=fs,
                color=_C["entry_detail"]["color"],
                size_hint=(1, None),
                halign="left", valign="top",
            )
            lbl.bind(texture_size=lambda i, v: setattr(i, "height", v[1] + 4))
            return lbl

        scroll_content.add_widget(_stat_label(f"Turns played: {turns}"))
        scroll_content.add_widget(_stat_label(
            f"Cards played: {cards_total} total — {cards_user} USER, {cards_op} OP ({cards_failed} failed)"))

        if keyword_lines:
            scroll_content.add_widget(_stat_label("", fs="4sp"))  # spacer
            scroll_content.add_widget(_stat_label("Keyword effects fired:", fs="13sp"))
            for kw_line in keyword_lines:
                scroll_content.add_widget(_stat_label(f"  {kw_line}", fs="12sp"))

        if not sim_output or sim_output.startswith("SIM "):
            scroll_content.add_widget(_stat_label(
                f"Raw output:\n{output[:800]}", fs="12sp"))

        scroll.add_widget(scroll_content)
        content.add_widget(scroll)

        # Close button
        close_btn = Button(
            text="Close",
            font_name=_C["forfeit_button"]["font_name"],
            font_size="16sp",
            background_normal="",
            background_color=(0.25, 0.42, 0.62, 0.92),
            color=(0.96, 0.96, 0.98, 1),
            size_hint=(1, None),
            height=42,
        )
        content.add_widget(close_btn)

        popup = Popup(
            title="",
            content=content,
            size_hint=(0.52, 0.48),
            background_color=(0.08, 0.06, 0.16, 0.95),
            auto_dismiss=True,
        )
        close_btn.bind(on_release=lambda _: popup.dismiss())
        popup.open()

    # ==================================================================
    # Final Results (FloatLayout)
    # ==================================================================

    def _build_final_results(self, parent):
        state = self._state
        if state is None:
            return

        results = state["results"].get(str(NUM_ROUNDS), [])
        champion_slot = results[0]["winner_slot"] if results else None

        layout = FloatLayout(
            size_hint=(0.70, 0.40),
            pos_hint={"center_x": 0.5, "center_y": 0.55},
        )

        if champion_slot is not None:
            champion = state["bracket_slots"][champion_slot]
            if champion["is_player"]:
                layout.add_widget(Label(
                    text="YOU ARE THE CHAMPION!",
                    font_name=_C["rewards_title"]["font_name"],
                    font_size="28sp",
                    color=_C["rewards_highlight"]["color"],
                    pos_hint={"center_x": 0.5, "top": 0.95},
                    size_hint=(0.9, 0.25),
                    halign="center", valign="middle",
                ))
            else:
                layout.add_widget(Label(
                    text=f"Champion: {champion['name']}",
                    font_name=_C["rewards_title"]["font_name"],
                    font_size="28sp",
                    color=_C["rewards_title"]["color"],
                    pos_hint={"center_x": 0.5, "top": 0.95},
                    size_hint=(0.9, 0.25),
                    halign="center", valign="middle",
                ))

        eliminated_round = state.get("round", 1)

        layout.add_widget(Label(
            text=f"Your Result: Eliminated in Round {eliminated_round}"
                 if not state.get("player_alive", True) else "You won the tournament!",
            font_name=_C["entry_detail"]["font_name"],
            font_size=_C["entry_detail"]["font_size"],
            color=_C["entry_detail"]["color"],
            pos_hint={"center_x": 0.5, "top": 0.65},
            size_hint=(0.9, 0.15),
            halign="center", valign="middle",
        ))

        layout.add_widget(Label(
            text=f"Packs earned: {state.get('packs_earned', 0)}",
            font_name=_C["entry_gold"]["font_name"],
            font_size=_C["entry_gold"]["font_size"],
            color=_C["entry_gold"]["color"],
            pos_hint={"center_x": 0.5, "top": 0.48},
            size_hint=(0.9, 0.18),
            halign="center", valign="middle",
        ))

        parent.add_widget(layout)
