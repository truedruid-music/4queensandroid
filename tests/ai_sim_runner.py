#!/usr/bin/env python3
"""
AI vs AI Simulation Runner

A headless simulator for running card game matches between two AI opponents.
Supports batch runs, stat collection, and deterministic seeding.

Usage:
    python ai_sim_runner.py --deck-a 001 --deck-b 002 --games 1
    python ai_sim_runner.py --deck-a 001 --deck-b 002 --games 100 --seed 42
    python ai_sim_runner.py --deck-a 001 --deck-b 002 --games 100 --workers 4
"""

import argparse
import sys
import os
import random
import time
from datetime import datetime
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional, Dict, Tuple, List
from dataclasses import dataclass, field
from enum import Enum

# Ensure stdout can handle Unicode characters (e.g. → arrows in debug prints)
# on Windows where the default charmap codec would otherwise crash.
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# Add workspace to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ingame_context import GameContext
from ai_opponent import AIOpponent
from ingame_state import InGameState
from WhosTurn import WhosTurn
from card import CardType, CurrentState

import game_assets


# ============================================================================
# HeadlessClockMock: Replace Kivy Clock for synchronous execution
# ============================================================================

class HeadlessClockMock:
    """
    Mock Kivy Clock for headless mode.
    
    Executes all scheduled callbacks immediately instead of deferring.
    This ensures zone transitions (EXILE -> FIELD) complete synchronously
    without waiting for the Kivy event loop.
    """
    
    def schedule_once(self, fn, delay=0):
        """Execute callbacks synchronously using an iterative queue (ignore delay)."""
        if not hasattr(self, "_queue"):
            self._queue = []
            self._executing = False

        self._queue.append(fn)
        if self._executing:
            return

        self._executing = True
        try:
            while self._queue:
                callback = self._queue.pop(0)
                try:
                    callback(0)  # Clock passes dt=0 as first argument
                except Exception as e:
                    print(f"[ERROR] Clock callback failed: {e}")
        finally:
            self._executing = False
    
    def schedule_interval(self, fn, interval):
        """No-op: no need for UI refresh loops in headless mode."""
        pass
    
    def unschedule(self, event):
        """No-op: cleanup not needed if not scheduling."""
        pass


class _NoOpNotificationManager:
    """Silences all notification_manager.show() calls in headless sim mode."""
    def show(self, *args, **kwargs):
        pass
    def hide(self, *args, **kwargs):
        pass

@dataclass
class CardPlayRecord:
    """Record of a single card being played."""
    turn: int
    player: str  # "USER" or "OP"
    card_id: int
    card_uid: str
    card_name: str
    card_type: str  # CardType enum value
    success: bool
    error_reason: Optional[str] = None


@dataclass
class CardDiscardRecord:
    """Record of a single card being discarded."""
    turn: int
    player: str  # "USER" or "OP"
    card_id: int
    card_uid: str
    card_name: str
    card_type: str  # CardType enum value
    reason: str = "Hand limit"  # "Hand limit", "Effect", etc.


@dataclass
class MatchStats:
    """Statistics from a single match."""
    match_id: int
    deck_a_id: str
    deck_b_id: str
    winner: Optional[str] = None  # "USER" or "OP", None if incomplete
    turns_taken: int = 0
    journey_history: List[dict] = field(default_factory=list)  # per-Journey claims
    cards_drawn_user: int = 0
    cards_drawn_op: int = 0
    cards_played_log: List[CardPlayRecord] = field(default_factory=list)  # Phase B: Card play tracking
    cards_discarded_log: List[CardDiscardRecord] = field(default_factory=list)  # Track all discards
    
    # Keyword effect stats (Phase C)
    tucks_user: int = 0
    tucks_op: int = 0
    peaks_user: int = 0
    peaks_op: int = 0
    gathers_user: int = 0
    gathers_op: int = 0
    recalls_user: int = 0
    recalls_op: int = 0
    illuminates_user: int = 0
    illuminates_op: int = 0
    dreams_user: int = 0
    dreams_op: int = 0
    silences_user: int = 0
    silences_op: int = 0
    twirls_user: int = 0
    twirls_op: int = 0
    discards_user: int = 0
    discards_op: int = 0
    flips_user: int = 0
    flips_op: int = 0
    shuffles_user: int = 0
    shuffles_op: int = 0
    weaves_user: int = 0
    weaves_op: int = 0
    plucks_user: int = 0
    plucks_op: int = 0
    
    # Card type stats placeholders (to be filled in Phase C)
    heroines_played_user: int = 0
    heroines_played_op: int = 0
    items_played_user: int = 0
    items_played_op: int = 0
    events_played_user: int = 0
    events_played_op: int = 0
    charms_played_user: int = 0
    charms_played_op: int = 0
    actions_played_user: int = 0
    actions_played_op: int = 0

    # Match-end state tracking
    end_mana_user: Dict[str, int] = field(default_factory=dict)
    end_mana_op: Dict[str, int] = field(default_factory=dict)
    end_mana_pool_user: Dict[str, int] = field(default_factory=dict)
    end_mana_pool_op: Dict[str, int] = field(default_factory=dict)
    end_hand_cards_user: int = 0
    end_hand_cards_op: int = 0
    end_hand_heroines_user: int = 0
    end_hand_heroines_op: int = 0
    end_field_cards_user: List[str] = field(default_factory=list)
    end_field_cards_op: List[str] = field(default_factory=list)
    end_field_heroines_user: int = 0
    end_field_heroines_op: int = 0
    end_all_cards_user: List[str] = field(default_factory=list)
    end_all_cards_op: List[str] = field(default_factory=list)
    end_state_counts_user: Dict[str, int] = field(default_factory=dict)
    end_state_counts_op: Dict[str, int] = field(default_factory=dict)
    
    max_steps_exceeded: bool = False
    abort_reason: Optional[str] = None


class SimStatsHooks:
    """
    Phase C stats instrumentation.

    Monkey-patches game.effects.helpers and ai_effects_helpers to intercept
    all tooltip keywords (Tuck, Peak, Gather, Dream, Recall, Silence,
    Illuminate, Twirl, Flip, Discard, Shuffle, Weave, Pluck) and count
    firings per player.

    Also wires into GameContext.add_card_draw_listener to track cards drawn.

    Usage::
        hooks = SimStatsHooks(game_context, stats)
        hooks.install()
        try:
            run_match_loop()
        finally:
            hooks.remove()
    """

    def __init__(self, game_context, stats: MatchStats):
        self._ctx = game_context
        self._stats = stats
        self._saved: Dict[str, object] = {}  # module_attr_key -> (mod, name, original)

    def install(self) -> None:
        """Patch helpers modules and register draw listener."""
        import game.effects.helpers as h
        import ai_effects_helpers as ah

        stats = self._stats
        ctx = self._ctx

        # --- wrap function: save + patch + will restore in remove() ---
        def _wrap(mod, name, wrapper):
            original = getattr(mod, name, None)
            if original is None:
                return False
            key = f"{mod.__name__}.{name}"
            self._saved[key] = (mod, name, original)
            setattr(mod, name, wrapper)
            return True

        # ---- Tuck (human + AI) ----
        orig_tuck = h.tuck
        def _tuck(ctx2, x, fromState, **kw):
            p = getattr(ctx2.get_active_player(), 'name', 'USER')
            if p == 'USER':  stats.tucks_user += x
            else:            stats.tucks_op   += x
            return orig_tuck(ctx2, x, fromState, **kw)
        _wrap(h, 'tuck', _tuck)

        if hasattr(ah, 'ai_tuck'):
            orig_ai_tuck = ah.ai_tuck
            def _ai_tuck(ctx2, x, fromState='HAND', evaluator=None, **kw):
                p = getattr(ctx2.get_active_player(), 'name', 'USER')
                if p == 'USER':  stats.tucks_user += x
                else:            stats.tucks_op   += x
                return orig_ai_tuck(ctx2, x, fromState, evaluator, **kw)
            _wrap(ah, 'ai_tuck', _ai_tuck)

        # ---- Peak (human + AI) ----
        orig_peak = h.peak
        def _peak(ctx2, x, **kw):
            p = getattr(ctx2.get_active_player(), 'name', 'USER')
            if p == 'USER':  stats.peaks_user += 1
            else:            stats.peaks_op   += 1
            return orig_peak(ctx2, x, **kw)
        _wrap(h, 'peak', _peak)

        if hasattr(ah, 'ai_peak'):
            orig_ai_peak = ah.ai_peak
            def _ai_peak(ctx2, x, evaluator=None, **kw):
                p = getattr(ctx2.get_active_player(), 'name', 'USER')
                if p == 'USER':  stats.peaks_user += 1
                else:            stats.peaks_op   += 1
                return orig_ai_peak(ctx2, x, evaluator, **kw)
            _wrap(ah, 'ai_peak', _ai_peak)

        # ---- Gather (human + AI) ----
        orig_gather = h.gather
        def _gather(ctx2, value, **kw):
            p = getattr(ctx2.get_active_player(), 'name', 'USER')
            if p == 'USER':  stats.gathers_user += 1
            else:            stats.gathers_op   += 1
            return orig_gather(ctx2, value, **kw)
        _wrap(h, 'gather', _gather)

        if hasattr(ah, 'ai_gather'):
            orig_ai_gather = ah.ai_gather
            def _ai_gather(ctx2, value, evaluator=None, **kw):
                p = getattr(ctx2.get_active_player(), 'name', 'USER')
                if p == 'USER':  stats.gathers_user += 1
                else:            stats.gathers_op   += 1
                return orig_ai_gather(ctx2, value, evaluator, **kw)
            _wrap(ah, 'ai_gather', _ai_gather)

        # ---- Recall (human + AI) ----
        orig_recall = h.recall
        def _recall(ctx2, max_cost, **kw):
            p = getattr(ctx2.get_active_player(), 'name', 'USER')
            if p == 'USER':  stats.recalls_user += 1
            else:            stats.recalls_op   += 1
            return orig_recall(ctx2, max_cost, **kw)
        _wrap(h, 'recall', _recall)

        if hasattr(ah, 'ai_recall'):
            orig_ai_recall = ah.ai_recall
            def _ai_recall(ctx2, max_cost, evaluator=None, **kw):
                p = getattr(ctx2.get_active_player(), 'name', 'USER')
                if p == 'USER':  stats.recalls_user += 1
                else:            stats.recalls_op   += 1
                return orig_ai_recall(ctx2, max_cost, evaluator, **kw)
            _wrap(ah, 'ai_recall', _ai_recall)

        # ---- Illuminate (human + AI) ----
        orig_ill = h.illuminate
        def _illuminate(ctx2, xNum, **kw):
            p = getattr(ctx2.get_active_player(), 'name', 'USER')
            if p == 'USER':  stats.illuminates_user += 1
            else:            stats.illuminates_op   += 1
            return orig_ill(ctx2, xNum, **kw)
        _wrap(h, 'illuminate', _illuminate)

        if hasattr(ah, 'ai_illuminate'):
            orig_ai_ill = ah.ai_illuminate
            def _ai_illuminate(ctx2, xNum, evaluator=None, **kw):
                p = getattr(ctx2.get_active_player(), 'name', 'USER')
                if p == 'USER':  stats.illuminates_user += 1
                else:            stats.illuminates_op   += 1
                return orig_ai_ill(ctx2, xNum, evaluator, **kw)
            _wrap(ah, 'ai_illuminate', _ai_illuminate)

        # ---- Dream (human + AI) ----
        orig_dream = h.dream
        def _dream(ctx2, xNum, cardTypes=None, **kw):
            p = getattr(ctx2.get_active_player(), 'name', 'USER')
            if p == 'USER':  stats.dreams_user += xNum
            else:            stats.dreams_op   += xNum
            return orig_dream(ctx2, xNum, cardTypes, **kw)
        _wrap(h, 'dream', _dream)

        if hasattr(ah, 'ai_dream'):
            orig_ai_dream = ah.ai_dream
            def _ai_dream(ctx2, xNum, evaluator=None, **kw):
                p = getattr(ctx2.get_active_player(), 'name', 'USER')
                if p == 'USER':  stats.dreams_user += xNum
                else:            stats.dreams_op   += xNum
                return orig_ai_dream(ctx2, xNum, evaluator, **kw)
            _wrap(ah, 'ai_dream', _ai_dream)

        # ---- Silence (human + AI) ----
        orig_silence = h.silence
        def _silence(ctx2, xNum, cardTypes, duration, mayDecision, **kw):
            p = getattr(ctx2.get_active_player(), 'name', 'USER')
            if p == 'USER':  stats.silences_user += 1
            else:            stats.silences_op   += 1
            return orig_silence(ctx2, xNum, cardTypes, duration, mayDecision, **kw)
        _wrap(h, 'silence', _silence)

        if hasattr(ah, 'ai_silence'):
            orig_ai_silence = ah.ai_silence
            def _ai_silence(ctx2, xNum=1, cardTypes=None, fromStates='FIELD', whichPlayer='opponent', evaluator=None, **kw):
                p = getattr(ctx2.get_active_player(), 'name', 'USER')
                if p == 'USER':  stats.silences_user += 1
                else:            stats.silences_op   += 1
                return orig_ai_silence(ctx2, xNum, cardTypes, fromStates, whichPlayer, evaluator, **kw)
            _wrap(ah, 'ai_silence', _ai_silence)

        # ---- Twirl (human only — no AI variant) ----
        orig_twirl = h.twirl
        def _twirl(ctx2, xNum, **kw):
            p = getattr(ctx2.get_active_player(), 'name', 'USER')
            if p == 'USER':  stats.twirls_user += 1
            else:            stats.twirls_op   += 1
            return orig_twirl(ctx2, xNum, **kw)
        _wrap(h, 'twirl', _twirl)

        # ---- Discard (human + AI) ----
        orig_discard = h.discard
        def _discard(ctx2, xNum, whichPlayer='self', isRandom=False, **kw):
            p = getattr(ctx2.get_active_player(), 'name', 'USER')
            if p == 'USER':  stats.discards_user += xNum
            else:            stats.discards_op   += xNum
            return orig_discard(ctx2, xNum, whichPlayer, isRandom, **kw)
        _wrap(h, 'discard', _discard)

        if hasattr(ah, 'ai_discard'):
            orig_ai_discard = ah.ai_discard
            def _ai_discard(ctx2, xNum, whichPlayer='self', isRandom=False, evaluator=None, **kw):
                p = getattr(ctx2.get_active_player(), 'name', 'USER')
                if p == 'USER':  stats.discards_user += xNum
                else:            stats.discards_op   += xNum
                return orig_ai_discard(ctx2, xNum, whichPlayer, isRandom, evaluator, **kw)
            _wrap(ah, 'ai_discard', _ai_discard)

        # ---- Flip (human only — no AI variant) ----
        orig_flip = h.flip
        def _flip(ctx2, xNum, fromState, **kw):
            p = getattr(ctx2.get_active_player(), 'name', 'USER')
            if p == 'USER':  stats.flips_user += xNum
            else:            stats.flips_op   += xNum
            return orig_flip(ctx2, xNum, fromState, **kw)
        _wrap(h, 'flip', _flip)

        # ---- Shuffle (human only — no AI variant) ----
        orig_shuffle = h.shuffle_in_used_pile
        def _shuffle(ctx2, whichPlayer, **kw):
            p = getattr(ctx2.get_active_player(), 'name', 'USER')
            if p == 'USER':  stats.shuffles_user += 1
            else:            stats.shuffles_op   += 1
            return orig_shuffle(ctx2, whichPlayer, **kw)
        _wrap(h, 'shuffle_in_used_pile', _shuffle)

        # ---- Weave (human + sim/AI via shared helper) ----
        orig_weave = h.weave
        def _weave(ctx2, xNum, yType, **kw):
            p = getattr(ctx2.get_active_player(), 'name', 'USER')
            if p == 'USER':  stats.weaves_user += xNum
            else:            stats.weaves_op   += xNum
            return orig_weave(ctx2, xNum, yType, **kw)
        _wrap(h, 'weave', _weave)

        # ---- Pluck (human + AI) ----
        orig_pluck = h.pluck
        def _pluck(ctx2, xNumToHand, yNumPluckedFromDeck, **kw):
            p = getattr(ctx2.get_active_player(), 'name', 'USER')
            if p == 'USER':  stats.plucks_user += xNumToHand
            else:            stats.plucks_op   += xNumToHand
            return orig_pluck(ctx2, xNumToHand, yNumPluckedFromDeck, **kw)
        _wrap(h, 'pluck', _pluck)

        if hasattr(ah, 'ai_pluck'):
            orig_ai_pluck = ah.ai_pluck
            def _ai_pluck(ctx2, xNumToHand=1, yNumPluckedFromDeck=3, evaluator=None, **kw):
                p = getattr(ctx2.get_active_player(), 'name', 'USER')
                if p == 'USER':  stats.plucks_user += xNumToHand
                else:            stats.plucks_op   += xNumToHand
                return orig_ai_pluck(ctx2, xNumToHand, yNumPluckedFromDeck, evaluator, **kw)
            _wrap(ah, 'ai_pluck', _ai_pluck)

        # ---- card draws via existing listener hook ----
        def _on_draw(card):
            drawn = card[0] if isinstance(card, list) and card else card
            if drawn is None:
                return
            owner_name = getattr(getattr(drawn, 'owner', None), 'name', None)
            if owner_name == 'USER':
                stats.cards_drawn_user += 1
            elif owner_name == 'OP':
                stats.cards_drawn_op += 1

        self._draw_listener = _on_draw
        ctx.add_card_draw_listener(_on_draw)

    def remove(self) -> None:
        """Restore all patched functions and remove the draw listener."""
        for key, (mod, name, orig_fn) in self._saved.items():
            setattr(mod, name, orig_fn)
        self._saved.clear()

        if hasattr(self, '_draw_listener'):
            try:
                self._ctx.card_draw_listeners.remove(self._draw_listener)
            except ValueError:
                pass


class SimulationContext:
    """
    Wraps GameContext to provide a synchronous game loop for headless execution.
    
    Replaces Kivy Clock scheduling with direct function calls and
    initializes two AI opponents for independent decision-making.
    """
    
    def __init__(self, game_context: GameContext, ai_opponent_a: AIOpponent, 
                 ai_opponent_b: AIOpponent, max_steps: int = 10000):
        """
        Initialize simulation context.
        
        Args:
            game_context: The GameContext instance to wrap
            ai_opponent_a: AI for player 1 (USER)
            ai_opponent_b: AI for player 2 (OP)
            max_steps: Maximum phase transitions before aborting (very high to prevent limit)
        """
        self.game_context = game_context
        self.ai_opponent_a = ai_opponent_a
        self.ai_opponent_b = ai_opponent_b
        self.max_steps = max_steps
        self.steps_taken = 0
        
        # Forfeit tracking: consecutive turns without playing a heroine
        self.user_turns_without_heroine = 0
        self.op_turns_without_heroine = 0
        # Grace period and threshold are set in __init__
        self.FORFEIT_THRESHOLD = 40  # Forfeit after 40 consecutive turns without heroine
        self.FORFEIT_GRACE_TURNS = 20  # Don't start forfeit tracking until after this many turns
        
        # Flags to track if heroine was played this turn
        self.user_played_heroine_this_turn = False
        self.op_played_heroine_this_turn = False
        
    def _load_card_db_lookup_from_bytes(self, raw_bytes: bytes) -> Dict[int, 'Card']:
        """
        Load card database from raw bytes and create Card objects.
        Used in packaged mode where card_db.xml is inside the .girl archive.
        Mirrors card_game.py load_card_db_lookup().
        """
        from lxml import etree
        from card import Card
        
        card_db_XML = etree.fromstring(raw_bytes)
        card_lookup_dict = {}
        
        for card_elem in card_db_XML.xpath('//card'):
            try:
                card_number_elem = card_elem.find('card_number')
                card_number = int(card_number_elem.text) if card_number_elem is not None else None
                if not card_number:
                    continue

                # Create a Card object with all fields (matching card_game.py)
                card_obj = Card(
                    name=card_elem.find('name').text if card_elem.find('name') is not None else "",
                    white_cost=int(card_elem.find('white_cost').text) if card_elem.find('white_cost') is not None else 0,
                    black_cost=int(card_elem.find('black_cost').text) if card_elem.find('black_cost') is not None else 0,
                    pink_cost=int(card_elem.find('pink_cost').text) if card_elem.find('pink_cost') is not None else 0,
                    green_cost=int(card_elem.find('green_cost').text) if card_elem.find('green_cost') is not None else 0,
                    blue_cost=int(card_elem.find('blue_cost').text) if card_elem.find('blue_cost') is not None else 0,
                    girl_cost=int(card_elem.find('girl_cost').text) if card_elem.find('girl_cost') is not None else 0,
                    text=card_elem.find('text').text if card_elem.find('text') is not None else "",
                    flavor_text=card_elem.find('flavor_text').text if card_elem.find('flavor_text') is not None else "",
                    picture=card_elem.find('picture').text if card_elem.find('picture') is not None else "",
                    logic=card_elem.find('logic').text if card_elem.find('logic') is not None else "",
                    card_type=card_elem.find('card_type').text if card_elem.find('card_type') is not None else "",
                    rarity=card_elem.find('rarity').text if card_elem.find('rarity') is not None else "",
                    card_number=card_number,
                    set_identifier=card_elem.find('set_identifier').text if card_elem.find('set_identifier') is not None else "",
                    is_revealed=(card_elem.find('is_revealed').text.lower() == "true") if card_elem.find('is_revealed') is not None else False,
                    current_state=card_elem.find('current_state').text if card_elem.find('current_state') is not None else ""
                )

                card_lookup_dict[card_number] = card_obj

            except Exception as e:
                print(f"[WARN] Error parsing card: {e}")
                continue
        
        return card_lookup_dict
        
    def run_match(self, deck_a_id: str, deck_b_id: str, match_id: int = 1) -> MatchStats:
        """
        Run a complete match between two AI opponents.
        
        Args:
            deck_a_id: Deck ID for player 1 (USER)
            deck_b_id: Deck ID for player 2 (OP)
            match_id: Match identifier for logging
            
        Returns:
            MatchStats object with final state
        """
        stats = MatchStats(match_id=match_id, deck_a_id=deck_a_id, deck_b_id=deck_b_id)
        patched_modal_prompts = None
        
        # Load card database from archive (packaged mode) or filesystem (dev mode)
        try:
            from lxml import etree
            raw = game_assets.card_db_bytes()
            card_dict = self._load_card_db_lookup_from_bytes(raw)
        except Exception as e:
            stats.abort_reason = f"Failed to load card database: {e}"
            return stats
        
        # Patch Kivy Clock for synchronous execution
        import kivy.clock
        import ingame_context as ic_module
        import game.effects.helpers as effects_helpers
        original_clock = kivy.clock.Clock
        original_helpers_clock = effects_helpers.Clock
        kivy.clock.Clock = HeadlessClockMock()
        ic_module.Clock = HeadlessClockMock()  # Patch the local reference
        effects_helpers.Clock = HeadlessClockMock()  # Patch helper module-local Clock import
        
        # Patch load_deck to handle player_id mismatch: AI decks have player_id='2'
        # but setup_game_state loads Deck A with player_id='1'. Try the given ID
        # first, then fall back to the opposite player_id.
        from ingame_deck import InGameDeck as InGameDeckClass
        _orig_load = InGameDeckClass.load_deck
        def _patched_load(self, deck_id='0', card_db={}, player_owner=None, deck_player_id='1'):
            # load_deck catches all exceptions internally and returns self.
            # If the deck is empty after loading with player_id='1',
            # retry with player_id='2' (AI decks are stored as player_id='2').
            result = _orig_load(self, deck_id, card_db, player_owner, deck_player_id)
            if deck_player_id == '1' and len(result.cards) == 0:
                # Clear empty result and retry with player_id='2'
                self.cards = []
                result = _orig_load(self, deck_id, card_db, player_owner, '2')
            return result
        
        # Mark as sim mode BEFORE setup_game_state so quest tracking is disabled
        self.game_context.game_mode = "sim"

        try:
            InGameDeckClass.load_deck = _patched_load
            self.game_context.setup_game_state(
                deck_id=deck_a_id,
                db_dict=card_dict,
                opponent_deck_id=deck_b_id
            )
        finally:
            InGameDeckClass.load_deck = _orig_load  # Always restore
        
        # Check if USER's deck loaded correctly
        if len(self.game_context.current_player.deck.cards) == 0:
            stats.abort_reason = f"Failed to load deck {deck_a_id}: no cards loaded"
            kivy.clock.Clock = original_clock
            ic_module.Clock = original_clock
            effects_helpers.Clock = original_helpers_clock
            return stats
        
        # Assign AI opponents
        self.game_context.ai_opponent = self.ai_opponent_b  # OP gets ai_opponent_b
        self.game_context.notification_manager = _NoOpNotificationManager()

        # Track all card discards at the deck layer.
        patched_discard_methods = []
        try:
            # Auto-resolve modal choice prompts in headless sim mode.
            from modal_example import Modal_Helper
            original_prompt_choice = Modal_Helper.prompt_modal_choice
            original_prompt_choice_with_card = Modal_Helper.prompt_modal_choice_with_card
            original_pick_x_cards = Modal_Helper.pick_x_cards_from_card_list_modal
            original_show_card_list = Modal_Helper.show_card_list_modal
            original_show_card_list_with_question = Modal_Helper.show_card_list_with_question
            original_show_order_cards = Modal_Helper.show_order_cards_modal

            sim_context = self

            def _choose_headless_option(options):
                if not options:
                    return None

                mana_colors = {"WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"}
                normalized = [str(o).upper() for o in options]
                if not all(opt in mana_colors for opt in normalized):
                    return options[0]

                color_option_map = {}
                for opt in options:
                    color_option_map[str(opt).upper()] = opt

                try:
                    active_player = sim_context.game_context.get_active_player()
                    hand_cards = active_player.deck.get_cards_in_state(CurrentState.HAND)
                    mana_base = dict(getattr(active_player, "mana", {}))

                    required_counts = {color: 0 for color in normalized}
                    demand = {color: 0 for color in normalized}
                    for hand_card in hand_cards:
                        mana_cost = getattr(hand_card, "mana_cost", {}) or {}
                        for color in normalized:
                            raw_cost = mana_cost.get(color, 0)
                            try:
                                required = int(raw_cost)
                            except Exception:
                                required = 0

                            if required <= 0:
                                continue

                            required_counts[color] += 1

                            current = int(mana_base.get(color, 0))
                            deficit = max(0, required - current)
                            demand[color] += deficit if deficit > 0 else 1

                    zero_required = [
                        color for color in normalized
                        if int(mana_base.get(color, 0)) == 0 and required_counts.get(color, 0) > 0
                    ]
                    if zero_required:
                        best_color = max(zero_required, key=lambda c: (required_counts[c], demand.get(c, 0)))
                        return color_option_map.get(best_color, options[0])

                    if any(demand.values()):
                        best_color = max(normalized, key=lambda c: (demand[c], -int(mana_base.get(c, 0))))
                    else:
                        best_color = min(normalized, key=lambda c: int(mana_base.get(c, 0)))

                    return color_option_map.get(best_color, options[0])
                except Exception:
                    return options[0]

            def _auto_prompt_modal_choice(self, message, options, callback=None, dismissal_callback=None, may_Choice=False, **kwargs):
                self.IsModalOpen = False
                if options and callback:
                    callback(_choose_headless_option(options))
                elif dismissal_callback:
                    dismissal_callback()

            def _auto_prompt_modal_choice_with_card(self, message, options, card, callback, dismissal_callback=None, **kwargs):
                self.IsModalOpen = False
                if options and callback:
                    callback(_choose_headless_option(options))
                elif dismissal_callback:
                    dismissal_callback()

            def _auto_pick_x_cards_from_card_list_modal(self, num_cards, card_list, callback=None, **kwargs):
                self.IsModalOpen = False
                if callback is None:
                    return

                may_decision = kwargs.get("mayDecision", False)
                chosen_cards = list(card_list[:num_cards])
                if may_decision:
                    callback(chosen_cards)
                elif len(chosen_cards) == num_cards:
                    callback(chosen_cards)
                else:
                    callback(list(card_list))

            def _auto_show_card_list_modal(self, card_list, callback=None, on_dismiss=None, **kwargs):
                self.IsModalOpen = False
                if callback:
                    try:
                        callback()
                    except TypeError:
                        callback(card_list)
                if on_dismiss:
                    on_dismiss()

            def _auto_show_order_cards_modal(self, card_list, callback, **kwargs):
                self.IsModalOpen = False
                if callback:
                    callback(list(card_list))

            def _auto_show_card_list_with_question(
                self,
                message,
                card_list,
                options,
                callback=None,
                dismissal_callback=None,
                may_choice=False,
                option_display_text=None,
                option_colors=None,
                **kwargs,
            ):
                self.IsModalOpen = False
                if callback:
                    choice = _choose_headless_option(options or ["OK"])
                    callback(choice)
                elif dismissal_callback:
                    dismissal_callback()

            Modal_Helper.prompt_modal_choice = _auto_prompt_modal_choice
            Modal_Helper.prompt_modal_choice_with_card = _auto_prompt_modal_choice_with_card
            Modal_Helper.pick_x_cards_from_card_list_modal = _auto_pick_x_cards_from_card_list_modal
            Modal_Helper.show_card_list_modal = _auto_show_card_list_modal
            Modal_Helper.show_card_list_with_question = _auto_show_card_list_with_question
            Modal_Helper.show_order_cards_modal = _auto_show_order_cards_modal
            patched_modal_prompts = (
                Modal_Helper,
                original_prompt_choice,
                original_prompt_choice_with_card,
                original_pick_x_cards,
                original_show_card_list,
                original_show_card_list_with_question,
                original_show_order_cards,
            )

            def _patch_player_discard_methods(player_obj, player_label: str) -> None:
                deck = player_obj.deck
                original_specific = deck.discard_specific_cards
                original_random = deck.randomly_discard_x_cards

                def _log_discarded(discarded_cards, reason: str) -> None:
                    if not discarded_cards:
                        return
                    for discarded_card in discarded_cards:
                        stats.cards_discarded_log.append(
                            CardDiscardRecord(
                                turn=self.game_context.CurrentTurn,
                                player=player_label,
                                card_id=discarded_card.card_number,
                                card_uid=getattr(discarded_card, "card_ingame_identifier", ""),
                                card_name=discarded_card.name,
                                card_type=str(discarded_card.card_type),
                                reason=reason,
                            )
                        )

                def _wrapped_discard_specific(cards_to_discard):
                    discarded_cards = original_specific(cards_to_discard)
                    _log_discarded(discarded_cards, reason="Specific discard")
                    return discarded_cards

                def _wrapped_random_discard(x):
                    discarded_cards = original_random(x)
                    _log_discarded(discarded_cards, reason="Random discard")
                    return discarded_cards

                deck.discard_specific_cards = _wrapped_discard_specific
                deck.randomly_discard_x_cards = _wrapped_random_discard
                patched_discard_methods.append((deck, original_specific, original_random))

            _patch_player_discard_methods(self.game_context.current_player, "USER")
            _patch_player_discard_methods(self.game_context.opposing_player, "OP")
        except Exception as e:
            stats.abort_reason = f"Failed to patch discard tracking: {e}"
            kivy.clock.Clock = original_clock
            ic_module.Clock = original_clock
            effects_helpers.Clock = original_helpers_clock
            return stats
        
        # Run synchronous game loop with Phase C stats hooks
        hooks = SimStatsHooks(self.game_context, stats)
        hooks.install()
        try:
            self._run_sync_loop(stats)
        except Exception as e:
            stats.abort_reason = f"Exception during game loop: {e}"
            print(f"[ERROR] Match {match_id} failed: {e}")
            import traceback
            traceback.print_exc()
        finally:
            hooks.remove()
            if patched_modal_prompts:
                (
                    modal_helper_cls,
                    original_prompt_choice,
                    original_prompt_choice_with_card,
                    original_pick_x_cards,
                    original_show_card_list,
                    original_show_card_list_with_question,
                    original_show_order_cards,
                ) = patched_modal_prompts
                modal_helper_cls.prompt_modal_choice = original_prompt_choice
                modal_helper_cls.prompt_modal_choice_with_card = original_prompt_choice_with_card
                modal_helper_cls.pick_x_cards_from_card_list_modal = original_pick_x_cards
                modal_helper_cls.show_card_list_modal = original_show_card_list
                modal_helper_cls.show_card_list_with_question = original_show_card_list_with_question
                modal_helper_cls.show_order_cards_modal = original_show_order_cards
            for deck, original_specific, original_random in patched_discard_methods:
                deck.discard_specific_cards = original_specific
                deck.randomly_discard_x_cards = original_random
            kivy.clock.Clock = original_clock           # Always restore Clock in kivy.clock
            ic_module.Clock = original_clock            # Always restore Clock in ingame_context
            effects_helpers.Clock = original_helpers_clock
        
        # Finalize stats
        stats.turns_taken = self.game_context.CurrentTurn
        stats.winner = self.game_context.victory_winner

        # Journey validation: which Journey appeared, who claimed it, when, and
        # which prize was taken. Same CurrentTurn scale as turns_taken.
        try:
            tracker = getattr(self.game_context, "journey", None)
            if tracker is not None:
                stats.journey_history = [dict(entry) for entry in tracker.history]
        except Exception:
            pass

        # Capture match-end mana bases and hand composition.
        try:
            user_player = self.game_context.current_player
            op_player = self.game_context.opposing_player

            stats.end_mana_user = dict(getattr(user_player, "mana", {}))
            stats.end_mana_op = dict(getattr(op_player, "mana", {}))
            stats.end_mana_pool_user = dict(getattr(user_player, "mana_pool", {}))
            stats.end_mana_pool_op = dict(getattr(op_player, "mana_pool", {}))

            user_hand = user_player.deck.get_cards_in_state(CurrentState.HAND)
            op_hand = op_player.deck.get_cards_in_state(CurrentState.HAND)
            stats.end_hand_cards_user = len(user_hand)
            stats.end_hand_cards_op = len(op_hand)
            stats.end_hand_heroines_user = sum(1 for c in user_hand if c.card_type == CardType.HEROINE)
            stats.end_hand_heroines_op = sum(1 for c in op_hand if c.card_type == CardType.HEROINE)

            user_field = user_player.deck.get_cards_in_state(CurrentState.FIELD)
            op_field = op_player.deck.get_cards_in_state(CurrentState.FIELD)
            stats.end_field_cards_user = [c.name for c in user_field]
            stats.end_field_cards_op = [c.name for c in op_field]
            stats.end_field_heroines_user = sum(1 for c in user_field if c.card_type == CardType.HEROINE)
            stats.end_field_heroines_op = sum(1 for c in op_field if c.card_type == CardType.HEROINE)

            def _card_state_text(card_obj) -> str:
                card_state = getattr(card_obj, "current_state", "UNKNOWN")
                card_state_text = getattr(card_state, "value", str(card_state))
                card_type_text = getattr(getattr(card_obj, "card_type", "UNKNOWN"), "value", str(getattr(card_obj, "card_type", "UNKNOWN")))
                card_uid = getattr(card_obj, "card_ingame_identifier", "")
                return f"{card_obj.card_number}|{card_uid}|{card_obj.name}|{card_type_text}|{card_state_text}"

            def _state_counts(cards) -> Dict[str, int]:
                counts: Dict[str, int] = {}
                for c in cards:
                    card_state = getattr(c, "current_state", "UNKNOWN")
                    state_text = getattr(card_state, "value", str(card_state))
                    counts[state_text] = counts.get(state_text, 0) + 1
                return counts

            user_all_cards = sorted(list(user_player.deck.cards), key=lambda c: (c.card_number, getattr(c, "card_ingame_identifier", "")))
            op_all_cards = sorted(list(op_player.deck.cards), key=lambda c: (c.card_number, getattr(c, "card_ingame_identifier", "")))
            stats.end_all_cards_user = [_card_state_text(c) for c in user_all_cards]
            stats.end_all_cards_op = [_card_state_text(c) for c in op_all_cards]
            stats.end_state_counts_user = _state_counts(user_all_cards)
            stats.end_state_counts_op = _state_counts(op_all_cards)
        except Exception as e:
            print(f"[WARNING] Failed to capture end-state stats: {e}")
        
        return stats
    
    def _run_sync_loop(self, stats: MatchStats) -> None:
        """
        Execute a synchronous game loop until victory (or forfeit).
        
        Replaces Kivy Clock scheduling with direct calls to phase logic.
        Games play until someone wins or forfeits (40+ consecutive turns without heroine play, after 20-turn grace period).
        """
        self.steps_taken = 0
        self.user_turns_without_heroine = 0
        self.op_turns_without_heroine = 0
        
        print(f"\n[SIM] Starting match {stats.match_id}: {stats.deck_a_id} vs {stats.deck_b_id}")
        print(f"[SIM] Initial state: turn={self.game_context.CurrentTurn}, state={self.game_context.CurrentGameState}, active={self.game_context.WhosTurnIsIt}")
        
        # Transition from PRE_GAME to initial game state if needed
        if self.game_context.CurrentGameState.name == "PRE_GAME":
            self.game_context.CurrentGameState = InGameState.TURN_START
            self.game_context.CurrentTurn = 1
            print(f"[SIM] Transitioned to initial state: state={self.game_context.CurrentGameState}")
        
        while self.game_context.victory_winner is None and self.steps_taken < self.max_steps:
            self.steps_taken += 1

            # Headless safety: clear stale modal-open flags that can deadlock
            # async helper chains when no real UI modal is present.
            try:
                if hasattr(self.game_context, "modals") and getattr(self.game_context.modals, "IsModalOpen", False):
                    self.game_context.modals.IsModalOpen = False
            except Exception:
                pass
            
            # Log current phase info
            current_player = "USER" if self.game_context.WhosTurnIsIt == WhosTurn.PLAYER_TURN else "OP"
            current_state = self.game_context.CurrentGameState.name if hasattr(self.game_context.CurrentGameState, 'name') else str(self.game_context.CurrentGameState)
            
            if self.steps_taken <= 5 or self.steps_taken % 50 == 0:
                print(f"[SIM] Step {self.steps_taken}: {current_player} - {current_state}, winner={self.game_context.victory_winner}")
            
            # Reset heroine flags at start of MAIN_ONE (new turn)
            if self.game_context.CurrentGameState == InGameState.MAIN_ONE:
                # This marks the start of a new turn's action phases
                if self.game_context.WhosTurnIsIt == WhosTurn.OP_TURN:
                    self.user_played_heroine_this_turn = False
                    self.op_played_heroine_this_turn = False
                else:
                    self.user_played_heroine_this_turn = False
                    self.op_played_heroine_this_turn = False
            
            # Handle player action phases (MAIN_ONE, MAIN_TWO)
            if self.game_context.CurrentGameState == InGameState.MAIN_ONE:
                if self.game_context.WhosTurnIsIt == WhosTurn.OP_TURN:
                    self._ai_play_cards(player_id=2, stats=stats)
                elif self.game_context.WhosTurnIsIt == WhosTurn.PLAYER_TURN:
                    self._ai_play_cards(player_id=1, stats=stats)
                
            elif self.game_context.CurrentGameState == InGameState.MAIN_TWO:
                if self.game_context.WhosTurnIsIt == WhosTurn.OP_TURN:
                    self._ai_play_cards(player_id=2, stats=stats)
                elif self.game_context.WhosTurnIsIt == WhosTurn.PLAYER_TURN:
                    self._ai_play_cards(player_id=1, stats=stats)
                
            elif self.game_context.CurrentGameState == InGameState.COUNTER_OP:
                if self.game_context.WhosTurnIsIt == WhosTurn.PLAYER_TURN:
                    # OP AI responds to USER's plays (OP is inactive)
                    self._ai_play_cards(player_id=2, stats=stats)
                elif self.game_context.WhosTurnIsIt == WhosTurn.OP_TURN:
                    # USER AI responds to OP's plays (USER is inactive)
                    self._ai_play_cards(player_id=1, stats=stats)
            
            # Advance to next phase
            self._goto_next_phase_sync(stats)
            
            # Check for forfeit condition (40+ consecutive turns without heroine play)
            # Grace period: don't track forfeits during the first 20 turns
            if self.game_context.CurrentTurn > self.FORFEIT_GRACE_TURNS:
                self._check_forfeit_condition()
            
            # Safety check for infinite loops (very high limit)
            if self.steps_taken >= self.max_steps:
                stats.max_steps_exceeded = True
                stats.abort_reason = f"Timeout: {self.max_steps} steps (max {self.game_context.CurrentTurn} turns)"
                self.game_context.victory_winner = "DRAW"
                self.game_context.stop_game_flow()
                break
        
        print(f"[SIM] Match ended: winner={self.game_context.victory_winner}, turns={self.game_context.CurrentTurn}, steps={self.steps_taken}")
    
    def _ai_play_cards(self, player_id: int, stats: MatchStats) -> None:
        """
        Let AI make card plays using its complete strategic state machine.
        
        Loops AIOpponent.choose_action() which follows the state machine:
        1) Play free items
        2) Play heroines
        3) Activate mana charms to enable heroines
        4) Play non-heroine cards
        5) Activate charms to enable non-heroines
        6) Activate non-mana charms for utility
        7) Activate mana charms proactively
        8) Pass
        
        Handles both "play_card" and "activate_charm" action types.
        """
        if player_id == 1:
            player_name = "USER"
            ai_opponent = self.ai_opponent_a
        else:
            player_name = "OP"
            ai_opponent = self.ai_opponent_b
        
        # Loop the AI's state machine until it chooses to pass
        max_plays = 30  # Safeguard against infinite loops (higher for charm+play cycles)
        plays_this_phase = 0
        
        while plays_this_phase < max_plays:
            # Use AI opponent's complete strategic decision-making
            action = ai_opponent.choose_action(self.game_context, player_id)
            
            # None = AI passes
            if action is None:
                break
            
            action_type = action.get("type")
            
            # Handle charm activations
            if action_type == "activate_charm":
                charm = action.get("card")
                if charm is None:
                    break
                
                try:
                    turn = self.game_context.CurrentTurn
                    success = self._activate_charm_sync(charm, player_name)
                    
                    # Log the activation
                    record = CardPlayRecord(
                        turn=turn,
                        player=player_name,
                        card_id=charm.card_number,
                        card_uid=getattr(charm, "card_ingame_identifier", ""),
                        card_name=charm.name,
                        card_type=str(charm.card_type),
                        success=success,
                        error_reason=None if success else "Charm activation failed"
                    )
                    stats.cards_played_log.append(record)
                    
                    if success:
                        plays_this_phase += 1
                        continue  # Re-evaluate after charm activation
                    else:
                        break  # Activation failed - stop trying
                except Exception as e:
                    print(f"[ERROR] activate_charm exception: {e}")
                    break

            # Handle the Deck Power (deck-powers-spec.md §9). Headless sims
            # auto-assign any flexible mana cost, so this resolves inline.
            if action_type == "use_deck_power":
                try:
                    used = bool(self.game_context.use_deck_power(ai_player))
                except Exception as e:
                    print(f"[ERROR] use_deck_power exception: {e}")
                    break
                if used:
                    plays_this_phase += 1
                    continue  # Re-evaluate after the activation
                break  # No longer legal - stop trying

            # Handle card plays
            if action_type != "play_card":
                break
            
            card = action.get("card")
            if card is None:
                break
            
            try:
                # Log the attempt
                turn = self.game_context.CurrentTurn
                card_id = card.card_number
                card_uid = getattr(card, "card_ingame_identifier", "")
                card_name = card.name
                card_type_str = str(card.card_type)
                
                # Try to play the card synchronously
                success = self._play_card_sync(card, player_name)
                
                # Log the play
                record = CardPlayRecord(
                    turn=turn,
                    player=player_name,
                    card_id=card_id,
                    card_uid=card_uid,
                    card_name=card_name,
                    card_type=card_type_str,
                    success=success,
                    error_reason=None if success else "Failed (cost/timing)"
                )
                stats.cards_played_log.append(record)
                
                if success:
                    plays_this_phase += 1
                    # Update card type counters
                    if card.card_type == CardType.HEROINE:
                        if player_name == "USER":
                            stats.heroines_played_user += 1
                            self.user_played_heroine_this_turn = True  # Reset forfeit counter
                        else:
                            stats.heroines_played_op += 1
                            self.op_played_heroine_this_turn = True  # Reset forfeit counter
                    elif card.card_type == CardType.ITEM:
                        if player_name == "USER":
                            stats.items_played_user += 1
                        else:
                            stats.items_played_op += 1
                    elif card.card_type == CardType.EVENT:
                        if player_name == "USER":
                            stats.events_played_user += 1
                        else:
                            stats.events_played_op += 1
                    elif card.card_type == CardType.CHARM:
                        if player_name == "USER":
                            stats.charms_played_user += 1
                        else:
                            stats.charms_played_op += 1
                    elif card.card_type == CardType.ACTION:
                        if player_name == "USER":
                            stats.actions_played_user += 1
                        else:
                            stats.actions_played_op += 1
                else:
                    # Play failed - AI will re-evaluate on next loop
                    break
                        
            except Exception as e:
                # Log error and stop this phase
                record = CardPlayRecord(
                    turn=self.game_context.CurrentTurn,
                    player=player_name,
                    card_id=card.card_number,
                    card_uid=getattr(card, "card_ingame_identifier", ""),
                    card_name=card.name,
                    card_type=str(card.card_type),
                    success=False,
                    error_reason=str(e)
                )
                stats.cards_played_log.append(record)
                break
    
    def _activate_charm_sync(self, charm, player_name: str) -> bool:
        """
        Attempt to activate a charm synchronously.
        Returns True if activation was dispatched successfully.
        Returns False if activation failed.
        """
        try:
            result = self.game_context.activate_card(charm)
            if not result:
                print(f"[SIM] activate_card returned False for {charm.name}")
                return False
            
            # In headless sim, charm should leave FIELD after activation
            if charm.current_state == CurrentState.FIELD:
                print(f"[SIM] Charm activation unresolved: {charm.name} remained on FIELD")
                return False
            
            return True
        except Exception as e:
            print(f"[ERROR] activate_charm_sync exception: {e}")
            return False
    
    def _play_card_sync(self, card, player_name: str) -> bool:
        """
        Attempt to play a single card synchronously.
        Returns True if play was initiated.
        Returns False if play failed immediately (e.g., not in valid zone, wrong phase).
        
        Note: In headless mode, the card will be moved to EXILE but zone-update callbacks
        may not fire immediately due to Clock.schedule_once calls. Cards should be
        manually moved to field/used in the next phase transition.
        """
        try:
            result = self.game_context.play_card(card)
            if not result:
                return False

            # In headless sim we only treat play as successful once card leaves HAND.
            if card.current_state == CurrentState.HAND:
                print(f"[SIM] Play unresolved: {card.name} remained in HAND after play call.")
                return False

            return True
        except Exception as e:
            print(f"[ERROR] play_card_sync exception: {e}")
            return False
    
    def _check_forfeit_condition(self) -> None:
        """
        Check if either player should forfeit due to 40+ consecutive turns without heroine play.
        
        If a heroine was played in this turn, reset the streak counter.
        If a player reaches 40 consecutive turns without a heroine, they forfeit.
        
        The forfeit counter only starts after the grace period (20 turns),
        giving both players time to set up their boards.
        """
        # Only evaluate once per completed turn. The sync loop advances phases
        # multiple times per turn, so checking every phase would undercount turns.
        if self.game_context.CurrentGameState != InGameState.TURN_START:
            return

        # Check USER's heroine streak
        if self.user_played_heroine_this_turn:
            self.user_turns_without_heroine = 0
        else:
            self.user_turns_without_heroine += 1
        
        # Check OP's heroine streak
        if self.op_played_heroine_this_turn:
            self.op_turns_without_heroine = 0
        else:
            self.op_turns_without_heroine += 1
        
        # Check for forfeit conditions
        if self.user_turns_without_heroine >= self.FORFEIT_THRESHOLD:
            print(f"[SIM] USER forfeits: {self.user_turns_without_heroine} turns without heroine")
            self.game_context.victory_winner = "OP"
            self.game_context.stop_game_flow()
            return
        
        if self.op_turns_without_heroine >= self.FORFEIT_THRESHOLD:
            print(f"[SIM] OP forfeits: {self.op_turns_without_heroine} turns without heroine")
            self.game_context.victory_winner = "USER"
            self.game_context.stop_game_flow()
            return
        
        # Reset flags for next turn
        self.user_played_heroine_this_turn = False
        self.op_played_heroine_this_turn = False
    
    def _resolve_journey_reward_sync(self) -> None:
        """Headless Journey prize hand-off.

        The engine offers the prize inside ``goto_next_game_phase``, but this
        synchronous phase walk bypasses that method, so mirror it here. The sim is
        AI-vs-AI, so only the bot pick path can run.
        """
        import journey_tracker
        from game.effects import journey_reward_effects

        ctx = self.game_context
        tracker = getattr(ctx, "journey", None)
        if tracker is None or not getattr(tracker, "enabled", False):
            return

        active = ctx.get_active_player()
        key = journey_tracker.player_key(active)
        if not tracker.has_pending_reward(key):
            return

        offers = tracker.take_pending_reward(ctx, key)
        if not offers:
            return

        choice = tracker.bot_reward_choice(key, offers)
        tracker.record_reward(ctx, key, choice)
        journey_reward_effects.resolve_journey_reward(
            ctx, active, choice, on_complete=lambda: None,
        )

    def _goto_next_phase_sync(self, stats: MatchStats) -> None:
        """
        Synchronous version of GameContext.goto_next_game_phase().
        
        Handles phase transitions without Clock scheduling or modals.
        Directly calls effect processing and continues the loop.
        """
        current_state = self.game_context.CurrentGameState
        
        if current_state == InGameState.TURN_START:
            # A claimed Journey's prize is taken at the start of the claimer's
            # next turn, before the draw.
            self._resolve_journey_reward_sync()

            # TURN_START → DRAW → MAIN_ONE
            self.game_context.CurrentGameState = InGameState.DRAW
            
            # Draw card if not turn 1
            if self.game_context.CurrentTurn > 1:
                if self.game_context.WhosTurnIsIt == WhosTurn.OP_TURN:
                    self.game_context.draw_card_for_player(self.game_context.opposing_player)
                    stats.cards_drawn_op += 1
                else:
                    self.game_context.draw_card_for_player(self.game_context.current_player)
                    stats.cards_drawn_user += 1
            
            self.game_context.CurrentGameState = InGameState.MAIN_ONE
            
        elif current_state == InGameState.DRAW:
            self.game_context.CurrentGameState = InGameState.MAIN_ONE
            
        elif current_state == InGameState.MAIN_ONE:
            self.game_context.CurrentGameState = InGameState.COUNTER_OP
            
        elif current_state == InGameState.COUNTER_OP:
            if self.game_context.main_2_check:
                self.game_context.CurrentGameState = InGameState.MAIN_TWO
                self.game_context.main_2_check = False
            else:
                self.game_context.CurrentGameState = InGameState.TURN_END
                self._process_eot_sync()
                
        elif current_state == InGameState.MAIN_TWO:
            self.game_context.CurrentGameState = InGameState.TURN_END
            self._process_eot_sync()
            
        elif current_state == InGameState.TURN_END:
            self.game_context.next_turn()
            self.game_context.CurrentGameState = InGameState.TURN_START
            self._process_sot_sync()
    
    def _process_sot_sync(self) -> None:
        """Process Start of Turn effects synchronously."""
        try:
            self.game_context.process_sot_effects()
        except Exception as e:
            print(f"[ERROR] SOT effects error: {e}")
    
    def _process_eot_sync(self) -> None:
        """Process End of Turn effects synchronously."""
        try:
            self.game_context.process_eot_effects()
            # Victory check is handled inside process_eot_effects() via on_complete callback
        except Exception as e:
            print(f"[ERROR] EOT effects error: {e}")


def load_deck_ids(xml_path: str) -> Dict[str, List[int]]:
    """
    Load available deck IDs from default_decks.xml.
    
    Returns dict mapping deck_id -> list of card numbers.
    """
    decks = {}
    try:
        tree = ET.parse(xml_path)
        for deck in tree.getroot().findall('deck'):
            deck_id = deck.get('deck_id')
            if deck_id:
                cards = []
                for card in deck.findall('card'):
                    card_num = card.get('card_number')
                    if card_num:
                        cards.append(int(card_num))
                decks[deck_id] = cards
    except Exception as e:
        print(f"[ERROR] Failed to load deck IDs: {e}")
    
    return decks


def print_card_play_log(stats: MatchStats, verbose: bool = False) -> None:
    """
    Print a summary of cards played in the match.
    Helps identify which cards are causing issues with the AI.
    """
    if not stats.cards_played_log:
        print(f"  [Match {stats.match_id}] No cards played (game ended in phase loop)")
        return
    
    if verbose:
        print(f"\n  === Card Plays for Match {stats.match_id} ===")
        user_plays = [p for p in stats.cards_played_log if p.player == "USER"]
        op_plays = [p for p in stats.cards_played_log if p.player == "OP"]
        
        if user_plays:
            print(f"  USER ({len(user_plays)} plays):")
            for play in user_plays:
                status = "OK" if play.success else f"FAIL: {play.error_reason}"
                print(f"    T{play.turn} {play.card_name} ({play.card_type}) - {status}")
        
        if op_plays:
            print(f"  OP ({len(op_plays)} plays):")
            for play in op_plays:
                status = "OK" if play.success else f"FAIL: {play.error_reason}"
                print(f"    T{play.turn} {play.card_name} ({play.card_type}) - {status}")
    else:
        # Summary line
        total_plays = len(stats.cards_played_log)
        failed_plays = sum(1 for p in stats.cards_played_log if not p.success)
        user_plays = sum(1 for p in stats.cards_played_log if p.player == "USER" and p.success)
        op_plays = sum(1 for p in stats.cards_played_log if p.player == "OP" and p.success)
        print(f"  [Cards: {total_plays} total, {user_plays} USER, {op_plays} OP, {failed_plays} failed]")


def _write_phase_d_outputs(all_stats: List[MatchStats], deck_a_id: str, deck_b_id: str, elapsed: float, out_dir: str) -> None:
    """
    Phase D: Write simulation results to output files.
    
    Writes:
      - simulation_summary.txt: Overall stats, play success rates, keyword counts
      - simulation_matches.csv: Per-match details (optional)
    """
    os.makedirs(out_dir, exist_ok=True)
    
    # --- Write simulation_summary.txt ---
    summary_path = os.path.join(out_dir, "simulation_summary.txt")
    try:
        with open(summary_path, "w", encoding="utf-8") as f:
            f.write("=" * 70 + "\n")
            f.write("SIMULATION SUMMARY\n")
            f.write("=" * 70 + "\n\n")
            
            # Basic config
            f.write("Configuration:\n")
            f.write(f"  Deck A: {deck_a_id}\n")
            f.write(f"  Deck B: {deck_b_id}\n")
            f.write(f"  Games: {len(all_stats)}\n")
            f.write(f"  Elapsed: {elapsed:.2f}s\n")
            if len(all_stats) > 0:
                f.write(f"  Avg turns: {sum(s.turns_taken for s in all_stats) / len(all_stats):.1f}\n")
            f.write("\n")
            
            # Win counts
            deck_a_wins = sum(1 for s in all_stats if s.winner == "USER")
            deck_b_wins = sum(1 for s in all_stats if s.winner == "OP")
            f.write(f"Results:\n")
            f.write(f"  Deck A wins: {deck_a_wins}\n")
            f.write(f"  Deck B wins: {deck_b_wins}\n")
            f.write(f"  Draws/Incomplete: {len(all_stats) - deck_a_wins - deck_b_wins}\n")
            f.write("\n")
            
            # Phase B: Card play stats
            f.write("Card Play Summary (Phase B):\n")
            all_plays = []
            for stats in all_stats:
                all_plays.extend(stats.cards_played_log)
            
            if all_plays:
                total_plays = len(all_plays)
                success_plays = sum(1 for p in all_plays if p.success)
                fail_plays = total_plays - success_plays
                f.write(f"  Total plays: {total_plays}\n")
                f.write(f"  Successful: {success_plays} ({100*success_plays/total_plays:.1f}%)\n")
                f.write(f"  Failed: {fail_plays} ({100*fail_plays/total_plays:.1f}%)\n")

                heroine_attempts = [p for p in all_plays if p.card_type == str(CardType.HEROINE)]
                heroine_fails = [p for p in heroine_attempts if not p.success]
                f.write(f"  Heroine attempts: {len(heroine_attempts)}\n")
                f.write(f"  Heroine failed attempts: {len(heroine_fails)}\n")
            else:
                f.write(f"  No cards played\n")
            f.write("\n")
            
            # Phase C: Keyword stats
            f.write("Keyword Effect Summary (Phase C):\n")
            def _sum(attr):
                return sum(getattr(s, attr, 0) for s in all_stats)
            
            keywords = [
                ("Tucks", "tucks_user", "tucks_op"),
                ("Peaks", "peaks_user", "peaks_op"),
                ("Gathers", "gathers_user", "gathers_op"),
                ("Recalls", "recalls_user", "recalls_op"),
                ("Illuminates", "illuminates_user", "illuminates_op"),
                ("Dreams", "dreams_user", "dreams_op"),
                ("Silences", "silences_user", "silences_op"),
                ("Twirls", "twirls_user", "twirls_op"),
                ("Discards", "discards_user", "discards_op"),
                ("Flips", "flips_user", "flips_op"),
                ("Shuffles", "shuffles_user", "shuffles_op"),
                ("Weaves", "weaves_user", "weaves_op"),
                ("Plucks", "plucks_user", "plucks_op"),
                ("Card Draws", "cards_drawn_user", "cards_drawn_op"),
            ]
            
            for label, user_attr, op_attr in keywords:
                u = _sum(user_attr)
                o = _sum(op_attr)
                t = u + o
                if t > 0:
                    f.write(f"  {label:<14} total={t:5d}  USER={u:5d}  OP={o:5d}\n")

            all_discards = []
            for stats in all_stats:
                all_discards.extend(stats.cards_discarded_log)

            f.write("\nDiscard Log Summary:\n")
            if all_discards:
                total_discards = len(all_discards)
                user_discards = sum(1 for d in all_discards if d.player == "USER")
                op_discards = sum(1 for d in all_discards if d.player == "OP")
                heroine_discards = sum(1 for d in all_discards if d.card_type == str(CardType.HEROINE))
                f.write(f"  Total discarded cards: {total_discards}\n")
                f.write(f"  USER discarded: {user_discards}\n")
                f.write(f"  OP discarded: {op_discards}\n")
                f.write(f"  Heroine discards: {heroine_discards}\n")
            else:
                f.write("  No cards discarded\n")

            # End-state mana + hand diagnostics
            f.write("\nEnd-State Diagnostics:\n")
            if all_stats:
                mana_colors = ["WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"]

                def _avg_end_mana(attr_name: str, color: str) -> float:
                    vals = [getattr(s, attr_name, {}).get(color, 0) for s in all_stats]
                    return sum(vals) / len(vals) if vals else 0.0

                f.write("  Avg ending mana base (USER): ")
                f.write(", ".join(f"{c}={_avg_end_mana('end_mana_user', c):.2f}" for c in mana_colors) + "\n")
                f.write("  Avg ending mana base (OP):   ")
                f.write(", ".join(f"{c}={_avg_end_mana('end_mana_op', c):.2f}" for c in mana_colors) + "\n")

                avg_user_hand_heroines = sum(s.end_hand_heroines_user for s in all_stats) / len(all_stats)
                avg_op_hand_heroines = sum(s.end_hand_heroines_op for s in all_stats) / len(all_stats)
                f.write(f"  Avg heroines left in USER hand: {avg_user_hand_heroines:.2f}\n")
                f.write(f"  Avg heroines left in OP hand:   {avg_op_hand_heroines:.2f}\n")

                avg_user_field_heroines = sum(s.end_field_heroines_user for s in all_stats) / len(all_stats)
                avg_op_field_heroines = sum(s.end_field_heroines_op for s in all_stats) / len(all_stats)
                f.write(f"  Avg heroines on USER field at end: {avg_user_field_heroines:.2f}\n")
                f.write(f"  Avg heroines on OP field at end:   {avg_op_field_heroines:.2f}\n")

                high_user_stall = sum(1 for s in all_stats if s.end_hand_heroines_user >= 2)
                high_op_stall = sum(1 for s in all_stats if s.end_hand_heroines_op >= 2)
                f.write(f"  Matches USER ended with >=2 heroines in hand: {high_user_stall}\n")
                f.write(f"  Matches OP ended with >=2 heroines in hand:   {high_op_stall}\n")

                all_states = sorted({
                    state
                    for s in all_stats
                    for state in list(getattr(s, "end_state_counts_user", {}).keys()) + list(getattr(s, "end_state_counts_op", {}).keys())
                })
                if all_states:
                    f.write("\n  Avg cards by end-state (all 40 tracked):\n")
                    for state_name in all_states:
                        avg_user_state = sum(getattr(s, "end_state_counts_user", {}).get(state_name, 0) for s in all_stats) / len(all_stats)
                        avg_op_state = sum(getattr(s, "end_state_counts_op", {}).get(state_name, 0) for s in all_stats) / len(all_stats)
                        f.write(f"    {state_name:<6} USER={avg_user_state:.2f} OP={avg_op_state:.2f}\n")
            
            f.write("\n")
            f.write("=" * 70 + "\n")
        
        print(f"  [Phase D] Wrote summary to: {summary_path}")
    except Exception as e:
        print(f"  [ERROR] Failed to write summary: {e}")
    
    # --- Write simulation_matches.csv (optional, if there are stats) ---
    if all_stats and all(s.cards_played_log for s in all_stats):
        csv_path = os.path.join(out_dir, "simulation_matches.csv")
        try:
            import csv


            with open(csv_path, "w", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "match_id", "winner", "turns", "deck_a_plays", "deck_b_plays",
                    "tucks_user", "tucks_op", "peaks_user", "peaks_op",
                    "gathers_user", "gathers_op", "recalls_user", "recalls_op",
                    "illuminates_user", "illuminates_op", "dreams_user", "dreams_op",
                    "silences_user", "silences_op", "twirls_user", "twirls_op",
                    "discards_user", "discards_op", "flips_user", "flips_op",
                    "shuffles_user", "shuffles_op", "weaves_user", "weaves_op",
                    "plucks_user", "plucks_op", "cards_drawn_user", "cards_drawn_op",
                    "end_mana_user", "end_mana_op", "end_mana_pool_user", "end_mana_pool_op",
                    "end_hand_cards_user", "end_hand_cards_op", "end_hand_heroines_user", "end_hand_heroines_op",
                    "end_field_heroines_user", "end_field_heroines_op", "end_field_cards_user", "end_field_cards_op",
                    "end_state_counts_user", "end_state_counts_op", "end_all_cards_user", "end_all_cards_op"
                ])
                
                for stats in all_stats:
                    end_mana_user_str = ";".join(f"{k}:{v}" for k, v in sorted(stats.end_mana_user.items()))
                    end_mana_op_str = ";".join(f"{k}:{v}" for k, v in sorted(stats.end_mana_op.items()))
                    end_pool_user_str = ";".join(f"{k}:{v}" for k, v in sorted(stats.end_mana_pool_user.items()))
                    end_pool_op_str = ";".join(f"{k}:{v}" for k, v in sorted(stats.end_mana_pool_op.items()))
                    end_field_user_str = ";".join(stats.end_field_cards_user)
                    end_field_op_str = ";".join(stats.end_field_cards_op)
                    end_state_counts_user_str = ";".join(f"{k}:{v}" for k, v in sorted(stats.end_state_counts_user.items()))
                    end_state_counts_op_str = ";".join(f"{k}:{v}" for k, v in sorted(stats.end_state_counts_op.items()))
                    end_all_cards_user_str = ";".join(stats.end_all_cards_user)
                    end_all_cards_op_str = ";".join(stats.end_all_cards_op)
                    user_plays = sum(1 for p in stats.cards_played_log if p.player == "USER" and p.success)
                    op_plays = sum(1 for p in stats.cards_played_log if p.player == "OP" and p.success)
                    writer.writerow([
                        stats.match_id, stats.winner or "INCOMPLETE", stats.turns_taken,
                        user_plays, op_plays,
                        stats.tucks_user, stats.tucks_op, stats.peaks_user, stats.peaks_op,
                        stats.gathers_user, stats.gathers_op, stats.recalls_user, stats.recalls_op,
                        stats.illuminates_user, stats.illuminates_op, stats.dreams_user, stats.dreams_op,
                        stats.silences_user, stats.silences_op, stats.twirls_user, stats.twirls_op,
                        stats.discards_user, stats.discards_op, stats.flips_user, stats.flips_op,
                        stats.shuffles_user, stats.shuffles_op, stats.weaves_user, stats.weaves_op,
                        stats.plucks_user, stats.plucks_op, stats.cards_drawn_user, stats.cards_drawn_op,
                        end_mana_user_str, end_mana_op_str, end_pool_user_str, end_pool_op_str,
                        stats.end_hand_cards_user, stats.end_hand_cards_op,
                        stats.end_hand_heroines_user, stats.end_hand_heroines_op,
                        stats.end_field_heroines_user, stats.end_field_heroines_op,
                        end_field_user_str, end_field_op_str,
                        end_state_counts_user_str, end_state_counts_op_str,
                        end_all_cards_user_str, end_all_cards_op_str
                    ])
            
            print(f"  [Phase D] Wrote match data to: {csv_path}")
        except Exception as e:
            print(f"  [WARNING] Failed to write CSV: {e}")

    # --- Write detailed per-card event log ---
    detailed_path = os.path.join(out_dir, "detailed_card_events.txt")
    try:
        with open(detailed_path, "w", encoding="utf-8") as f:
            f.write("=" * 70 + "\n")
            f.write("DETAILED CARD EVENTS\n")
            f.write("=" * 70 + "\n\n")

            for stats in all_stats:
                f.write(f"Match {stats.match_id}: winner={stats.winner} turns={stats.turns_taken}\n")
                f.write(
                    f"  End mana USER={stats.end_mana_user} OP={stats.end_mana_op} | "
                    f"End hand heroines USER={stats.end_hand_heroines_user} OP={stats.end_hand_heroines_op} | "
                    f"End field heroines USER={stats.end_field_heroines_user} OP={stats.end_field_heroines_op}\n"
                )
                f.write(f"  End USER field cards: {stats.end_field_cards_user}\n")
                f.write(f"  End OP field cards:   {stats.end_field_cards_op}\n")
                f.write(f"  End USER state counts (40 cards): {stats.end_state_counts_user}\n")
                f.write(f"  End OP state counts (40 cards):   {stats.end_state_counts_op}\n")
                f.write("  End USER all cards (id|uid|name|type|state):\n")
                for card_line in stats.end_all_cards_user:
                    f.write(f"    {card_line}\n")
                f.write("  End OP all cards (id|uid|name|type|state):\n")
                for card_line in stats.end_all_cards_op:
                    f.write(f"    {card_line}\n")
                f.write("-" * 70 + "\n")

                combined_events = []
                for idx, play in enumerate(stats.cards_played_log):
                    combined_events.append((play.turn, 0, idx, "PLAY", play))
                for idx, discard in enumerate(stats.cards_discarded_log):
                    combined_events.append((discard.turn, 1, idx, "DISCARD", discard))

                combined_events.sort(key=lambda item: (item[0], item[1], item[2]))

                for _, _, _, event_type, event in combined_events:
                    if event_type == "PLAY":
                        status = "OK" if event.success else f"FAIL ({event.error_reason})"
                        f.write(
                            f"TURN {event.turn:>3} | PLAY    | {event.player:>4} | "
                            f"{event.card_name} #{event.card_id} uid={event.card_uid} {event.card_type} | {status}\n"
                        )
                    else:
                        f.write(
                            f"TURN {event.turn:>3} | DISCARD | {event.player:>4} | "
                            f"{event.card_name} #{event.card_id} uid={event.card_uid} {event.card_type} | {event.reason}\n"
                        )

                f.write("\n")

        print(f"  [Phase D] Wrote detailed events to: {detailed_path}")
    except Exception as e:
        print(f"  [WARNING] Failed to write detailed events: {e}")


def _resolve_output_dir(deck_a_id: str, deck_b_id: str, out_dir_arg: Optional[str]) -> str:
    """
    Resolve output directory so all runs live under ./sim-results.

    Rules:
      - If --out-dir is omitted/empty, create a timestamped per-run folder.
      - If --out-dir is absolute and already inside sim-results, use as-is.
      - If --out-dir is absolute and outside sim-results, relocate basename under sim-results.
      - If --out-dir is relative, place it under sim-results.
    """
    workspace_root = Path(__file__).resolve().parent
    results_root = workspace_root / "sim-results"
    results_root.mkdir(parents=True, exist_ok=True)

    if out_dir_arg is None or str(out_dir_arg).strip() == "":
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        run_name = f"{stamp}_{deck_a_id}v{deck_b_id}"
        resolved = results_root / run_name
    else:
        candidate = Path(out_dir_arg)
        if candidate.is_absolute():
            try:
                candidate.relative_to(results_root)
                resolved = candidate
            except ValueError:
                resolved = results_root / candidate.name
        else:
            resolved = results_root / candidate

    resolved.mkdir(parents=True, exist_ok=True)
    return str(resolved)


def main():
    """Parse CLI arguments and run simulation."""
    parser = argparse.ArgumentParser(
        description="AI vs AI Card Game Simulator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python ai_sim_runner.py --deck-a 001 --deck-b 002 --games 1
  python ai_sim_runner.py --deck-a 001 --deck-b 002 --games 100 --seed 42
    python ai_sim_runner.py --deck-a 001 --deck-b 002 --games 100 --workers 4 --out-dir run_001v002
        """
    )
    
    parser.add_argument('--deck-a', required=True, help='Deck ID for player 1 (USER)')
    parser.add_argument('--deck-b', required=True, help='Deck ID for player 2 (OP)')
    parser.add_argument(
        '--games', type=int, default=1,
        help='Number of matches to simulate (default: 1)'
    )
    parser.add_argument(
        '--seed', type=int, default=None,
        help='Random seed for deterministic runs'
    )
    parser.add_argument(
        '--workers', type=int, default=1,
        help='Number of parallel workers for batch runs (Phase E - not yet implemented)'
    )
    parser.add_argument(
        '--out-dir', default=None,
        help='Run folder name/path; all outputs are written under ./sim-results'
    )
    parser.add_argument(
        '--difficulty', default='intermediate',
        choices=['easy', 'intermediate', 'hard'],
        help='AI difficulty level (default: intermediate)'
    )
    
    args = parser.parse_args()
    
    # Validate deck IDs
    default_decks_path = game_assets.default_decks_path()
    player_decks_path = game_assets.player_decks_path()
    available_decks = load_deck_ids(default_decks_path)
    available_decks.update(load_deck_ids(player_decks_path))  # player_decks takes precedence (matches load_deck first-match behavior)
    
    if args.deck_a not in available_decks:
        print(f"[ERROR] Deck A not found: {args.deck_a}")
        print(f"Available deck IDs: {list(available_decks.keys())}")
        return 1
    
    if args.deck_b not in available_decks:
        print(f"[ERROR] Deck B not found: {args.deck_b}")
        print(f"Available deck IDs: {list(available_decks.keys())}")
        return 1
    
    # Set seed if provided
    if args.seed is not None:
        random.seed(args.seed)
    
    # Initialize AI opponents
    card_db_path = game_assets.card_db_path()
    ai_a = AIOpponent(card_db_path, difficulty=args.difficulty)
    ai_b = AIOpponent(card_db_path, difficulty=args.difficulty)
    
    if args.seed is not None:
        ai_a.set_random_seed(args.seed)
        ai_b.set_random_seed(args.seed)
    
    # Run simulation(s)
    print(f"[SIM] Configuration:")
    print(f"  Deck A: {args.deck_a}")
    print(f"  Deck B: {args.deck_b}")
    print(f"  Games: {args.games}")
    print(f"  Difficulty: {args.difficulty}")
    if args.seed:
        print(f"  Seed: {args.seed}")
    if args.workers > 1:
        print(f"  Workers: {args.workers} (Phase E - single-process for now)")
    print()
    
    start_time = time.time()
    all_stats = []
    
    for match_num in range(1, args.games + 1):
        # Create fresh GameContext for each match
        game_context = GameContext()
        sim = SimulationContext(game_context, ai_a, ai_b)
        
        # Run match
        stats = sim.run_match(args.deck_a, args.deck_b, match_id=match_num)
        all_stats.append(stats)
        
        # Print quick result
        status = f"WINNER={stats.winner}" if stats.winner else f"FAIL: {stats.abort_reason or 'Unknown'}"
        print(f"Match {match_num:3d}: {status} ({stats.turns_taken} turns)")
        
        # Print card play log (Phase B validation)
        print_card_play_log(stats, verbose=False)
    
    elapsed = time.time() - start_time
    
    # Print summary
    print(f"\n[SIM] Summary:")
    print(f"  Matches completed: {sum(1 for s in all_stats if s.winner)}/{args.games}")
    print(f"  Elapsed time: {elapsed:.2f}s")
    if args.games > 1:
        print(f"  Matches/sec: {args.games/elapsed:.2f}")
    
    # Count wins
    deck_a_wins = sum(1 for s in all_stats if s.winner == "USER")
    deck_b_wins = sum(1 for s in all_stats if s.winner == "OP")
    print(f"  Wins: Deck A={deck_a_wins}, Deck B={deck_b_wins}")
    
    if all_stats:
        avg_turns = sum(s.turns_taken for s in all_stats) / len(all_stats)
        print(f"  Avg turns: {avg_turns:.1f}")

    # Journey pool validation: claim rate and average claim turn per Journey.
    journey_rows = {}
    for stats in all_stats:
        for entry in getattr(stats, "journey_history", []) or []:
            journey_id = entry.get("journey_id")
            if not journey_id:
                continue
            bucket = journey_rows.setdefault(
                journey_id, {"claims": 0, "turns": [], "rewards": {}}
            )
            if entry.get("winner"):
                bucket["claims"] += 1
                if entry.get("turn"):
                    bucket["turns"].append(entry["turn"])
            reward_id = entry.get("reward_id")
            if reward_id:
                bucket["rewards"][reward_id] = bucket["rewards"].get(reward_id, 0) + 1

    if journey_rows:
        total_claims = sum(bucket["claims"] for bucket in journey_rows.values())
        print("\n[Journey]:")
        print(f"  Claims: {total_claims} across {len(all_stats)} match(es)")
        for journey_id, bucket in sorted(journey_rows.items()):
            claim_turns = bucket["turns"]
            avg_claim = sum(claim_turns) / len(claim_turns) if claim_turns else 0.0
            print(f"  {journey_id:12s} claims={bucket['claims']:3d}  avg_turn={avg_claim:.1f}")
            for reward_id, count in sorted(bucket["rewards"].items()):
                print(f"      {reward_id:18s} x{count}")
    
    # Phase B: Card play validation summary
    print(f"\n[Phase B - Card Play Validation]:")
    all_plays = []
    for stats in all_stats:
        all_plays.extend(stats.cards_played_log)
    
    if all_plays:
        total_plays = len(all_plays)
        successful_plays = sum(1 for p in all_plays if p.success)
        failed_plays = sum(1 for p in all_plays if not p.success)
        
        print(f"  Total card plays: {total_plays}")
        print(f"  Successful: {successful_plays} ({100*successful_plays/total_plays:.1f}%)")
        print(f"  Failed: {failed_plays} ({100*failed_plays/total_plays:.1f}%)")

        heroine_attempts = [p for p in all_plays if p.card_type == str(CardType.HEROINE)]
        heroine_failed = [p for p in heroine_attempts if not p.success]
        print(f"  Heroine attempts: {len(heroine_attempts)}")
        print(f"  Heroine failed attempts: {len(heroine_failed)}")
        
        # Identify problematic cards
        if failed_plays > 0:
            failed_by_card = {}
            for play in all_plays:
                if not play.success:
                    key = (play.card_id, play.card_name)
                    if key not in failed_by_card:
                        failed_by_card[key] = 0
                    failed_by_card[key] += 1
            
            print(f"\n  Problematic cards (failed to play):")
            for (card_id, card_name), count in sorted(failed_by_card.items(), key=lambda x: x[1], reverse=True):
                print(f"    Card {card_id}: {card_name} ({count} failures)")
        
        # Card type breakdown
        by_type = {}
        for play in all_plays:
            if play.success:
                card_type = play.card_type
                if card_type not in by_type:
                    by_type[card_type] = 0
                by_type[card_type] += 1
        
        if by_type:
            print(f"\n  Cards played by type:")
            for card_type, count in sorted(by_type.items()):
                print(f"    {card_type}: {count}")
    else:
        print(f"  No cards played in any matches (games ended early)")

    # Phase C: Keyword effect stats
    if all_stats:
        print(f"\n[Phase C - Keyword Effect Stats]:")
        def _sum(attr):
            return sum(getattr(s, attr, 0) for s in all_stats)

        def _row(label, user_attr, op_attr):
            u = _sum(user_attr);  o = _sum(op_attr);  t = u + o
            if t > 0:
                print(f"  {label:<14} total={t:4d}  USER={u:4d}  OP={o:4d}")

        _row("Tucks",       "tucks_user",       "tucks_op")
        _row("Peaks",       "peaks_user",       "peaks_op")
        _row("Gathers",     "gathers_user",     "gathers_op")
        _row("Recalls",     "recalls_user",     "recalls_op")
        _row("Illuminates", "illuminates_user", "illuminates_op")
        _row("Dreams",      "dreams_user",      "dreams_op")
        _row("Silences",    "silences_user",    "silences_op")
        _row("Twirls",      "twirls_user",      "twirls_op")
        _row("Discards",    "discards_user",    "discards_op")
        _row("Flips",       "flips_user",       "flips_op")
        _row("Shuffles",    "shuffles_user",    "shuffles_op")
        _row("Weaves",      "weaves_user",      "weaves_op")
        _row("Plucks",      "plucks_user",      "plucks_op")
        _row("Draws",       "cards_drawn_user", "cards_drawn_op")

        mana_colors = ["WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"]

        def _avg_end_mana(attr_name: str, color: str) -> float:
            vals = [getattr(s, attr_name, {}).get(color, 0) for s in all_stats]
            return sum(vals) / len(vals) if vals else 0.0

        print("\n[End-State Diagnostics]:")
        user_line = ", ".join(f"{c}={_avg_end_mana('end_mana_user', c):.2f}" for c in mana_colors)
        op_line = ", ".join(f"{c}={_avg_end_mana('end_mana_op', c):.2f}" for c in mana_colors)
        print(f"  Avg ending mana base USER: {user_line}")
        print(f"  Avg ending mana base OP:   {op_line}")

        avg_user_hand_hero = sum(s.end_hand_heroines_user for s in all_stats) / len(all_stats)
        avg_op_hand_hero = sum(s.end_hand_heroines_op for s in all_stats) / len(all_stats)
        print(f"  Avg ending heroines in hand USER: {avg_user_hand_hero:.2f}")
        print(f"  Avg ending heroines in hand OP:   {avg_op_hand_hero:.2f}")

        has_any = any(_sum(a) > 0 for a in [
            "tucks_user","tucks_op","peaks_user","peaks_op",
            "gathers_user","gathers_op","recalls_user","recalls_op",
            "illuminates_user","illuminates_op","dreams_user","dreams_op",
            "silences_user","silences_op","twirls_user","twirls_op",
            "discards_user","discards_op","flips_user","flips_op",
            "shuffles_user","shuffles_op","weaves_user","weaves_op",
            "plucks_user","plucks_op",
        ])
        if not has_any:
            print("  (no keyword effects fired in these matches)")

    # Phase D: Output files
    output_dir = _resolve_output_dir(args.deck_a, args.deck_b, args.out_dir)
    print(f"\n[SIM] Writing output files to: {output_dir}")
    _write_phase_d_outputs(all_stats, args.deck_a, args.deck_b, elapsed, output_dir)

    return 0


if __name__ == "__main__":
    sys.exit(main())
