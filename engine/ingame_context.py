from debug_log import debug
from player import Player
from card import Card, CurrentState, CardType
from ingame_deck import InGameDeck
from enum import Enum
import os
import random
import player as player_module
from modal_example import Modal_Helper
import game_assets
from kivy.core.window import Window
from sfx import SfxManager
from click_effect_burst import spawn_card_resolve_burst

from ingame_effects import *
# Module HANDLE only, never "from game.effects.dispatcher import name": this is the
# bottom of the effects-package import chain, so at this point dispatcher may still
# be executing. Binding the module is safe (the import system resolves the submodule
# from sys.modules); binding a name off it is not. Call sites use dispatcher.<fn>.
from game.effects import dispatcher
from ingame_state import InGameState
from WhosTurn import WhosTurn
from kivy.clock import Clock
from game_logging import MatchGameLogger
from quest_progress_tracker import QuestProgressTracker
from typing import Dict, List, Optional
import hashlib
import json

import deck_power_loader
import journey_loader
import journey_tracker

# ---------------------------------------------------------------------------
# Multi-set card support (spec: multi-set-support-spec.md §4.1)
# ---------------------------------------------------------------------------
# Canonical flat list of valid sets. Order = load order AND bundle-hash order.
# DERIVED from net/card_db_loader.SET_DB_FILES so there is a single source of
# truth: adding a new set means editing only the registration table there.
from net.card_db_loader import SET_DB_FILES as _SET_DB_FILES

VALID_SETS = [set_id for set_id, _file_name in _SET_DB_FILES]
DEFAULT_SET_ID = VALID_SETS[0] if VALID_SETS else "SET1"

class GameContext:
    def __init__(self):

        #initialize the GameContext elements
        #Players
        self.current_player = Player("USER") #hardcode these for now... until we've fleshed out the entirety of gameplay.
        self.opposing_player = Player("OP") #lets call em OP

        #Get the Deck ID so we can load it from the XML into an InGameDeck object.
        self.players_deck_id = ""

        #Setup the Modal Helper
        self.modals = Modal_Helper()
        self.notification_manager = None #and Notification manager
        self.screen_ref = None  # back-reference to CardGame screen (set by card_game.py)

        # Ensure player-level modal prompts (like EOT forced discard) use the same
        # modal state object that phase-advance waiting logic observes.
        self.current_player.modals = self.modals
        self.opposing_player.modals = self.modals

        #Setup the Ingame_Effects
        self.myeffects = InGameEffects(self)

        # Journey tracker: the shared per-match objective both seats race, plus
        # the queued prize for whoever claimed it. Engine-only, no UI.
        self.rng_seed = None  # set by setup_game_state_network; keeps Journey rolls in sync
        self.journey = journey_tracker.JourneyTracker()

        #Initialize Game State Variables
        self.CurrentTurn = 0
        self.WhosTurnIsIt = WhosTurn.PLAYER_TURN
        self.CurrentGameState = InGameState.PRE_GAME
        self.card_db_dictionary = None
        self.main_2_check = False #This is a variable to see if someone made a move during the OP_CHANCE phase.
        self.game_mode = "human"  # Default to human vs human
        # Last successful play (actor_name, card_name) — used so COUNTER_OP
        # gamelog entries can reference the play they are responding to.
        self._last_play_info = None
        self._last_play_card = None

        #Effects that happen at specific times
        self.sot_effects = []  # Start of Turn global effects
        self.eot_effects = []  # End of Turn global effects
        # Snapshot-safe, display-only copy of the queue received from the
        # multiplayer peer.  Runtime effect objects/callbacks never cross the
        # network.  None means no peer queue has been received yet.
        self.display_effect_queue = None
        # Network-only barrier state. This is metadata, not executable effect
        # state; it prevents a peer from treating a transitional snapshot as
        # permission to act.
        self.effect_resolution_pending = False
        self._timed_effects_in_progress = False  # Guards auto-advance while queued timed effects are still resolving

        #Special Effect lists
        self.silenced_cards = []  # List of silenced cards in play, so we dont have to search the field every time.
        self.frozen_cards = []  # SET3 Freeze: Frozen cards (hand-only), so we dont have to search both hands.

        self.card_draw_listeners = []  # Listeners for card draw events
        self.victory_winner = None  # 'USER' or 'OP' when victory has been reached
        self.victory_image_path = None  # Path to the overlay image to display on victory
        # True once victory/surrender ends the match — halts ALL further phase/
        # turn advancement and SOT/EOT triggered effects (set by stop_game_flow).
        self.game_flow_stopped = False
        self.game_logger = MatchGameLogger()
        self.quest_tracker = QuestProgressTracker()

        # Wire discard tracking for the human player.
        def _player_discard_hook(count):
            self.quest_tracker.on_card_discarded(count)
        self.current_player._on_discard_hook = _player_discard_hook

        # Wire mana gain tracking for the human player.
        def _player_mana_gained_hook(color, amount):
            self.quest_tracker.on_mana_gained(color, amount)
        self.current_player._on_mana_gained_hook = _player_mana_gained_hook

        # Wire mana capacity gain tracking for the human player.
        def _player_mana_capacity_hook(color, amount):
            self.quest_tracker.on_mana_capacity_gained(amount)
        self.current_player._on_mana_capacity_gained_hook = _player_mana_capacity_hook

    # ── Fingerprint for relay-model state corruption detection ──────────
    def compute_fingerprint(
        self, player_a_id: str, player_b_id: str
    ) -> str:
        """Compute a deterministic SHA-256 hash of the critical game state.

        Uses **engine POV**: ``player_a_id`` is the alphabetically-first
        player_id (sorted lexicographically), ``player_b_id`` is the second.
        Both clients use the same ids from ``match_found.player_ids_sorted``
        so they produce identical fingerprints regardless of seat.

        The fingerprint covers: turn_number, current_phase, whos_turn,
        hand/used/field card-ingame-identifiers for both players, mana
        capacity + mana pool dicts, victory_winner, silenced card ids,
        SOT/EOT effect card ids, and a game-log hash.
        """
        # Map engine names (USER/OP) to canonical ids
        engine_to_canon = {}
        if player_a_id and player_b_id:
            # Determine which engine name maps to which canonical id.
            # In engine POV, current_player is always the first player
            # loaded.  But for fingerprinting we use lexical order.
            ids_sorted = sorted([player_a_id, player_b_id])
            engine_to_canon["USER"] = ids_sorted[0]
            engine_to_canon["OP"] = ids_sorted[1]

        def _sorted_card_ids(player):
            deck = getattr(player, "deck", None)
            if deck is None:
                return []
            hand = sorted(
                getattr(c, "card_ingame_identifier", "")
                for c in deck.get_cards_in_state(CurrentState.HAND)
            )
            used = sorted(
                getattr(c, "card_ingame_identifier", "")
                for c in deck.get_cards_in_state(CurrentState.USED)
            )
            field = sorted(
                getattr(c, "card_ingame_identifier", "")
                for c in deck.get_cards_in_state(CurrentState.FIELD)
            )
            return hand, used, field

        user_hand, user_used, user_field = _sorted_card_ids(self.current_player)
        op_hand, op_used, op_field = _sorted_card_ids(self.opposing_player)

        # Game log hash (canonicalized entries with seat-swapped actor labels)
        log_entries = self.game_logger.to_serializable()
        log_canon = json.dumps(log_entries, sort_keys=True, separators=(",", ":"))
        log_hash = hashlib.sha256(log_canon.encode()).hexdigest()

        fields = {
            "turn_number": int(self.CurrentTurn),
            "current_phase": (
                self.CurrentGameState.name
                if hasattr(self.CurrentGameState, "name")
                else str(self.CurrentGameState)
            ),
            "whos_turn": (
                self.WhosTurnIsIt.name
                if hasattr(self.WhosTurnIsIt, "name")
                else str(self.WhosTurnIsIt)
            ),
            "hand_user": user_hand,
            "hand_op": op_hand,
            "used_user": user_used,
            "used_op": op_used,
            "field_user": user_field,
            "field_op": op_field,
            "mana_capacity_user": dict(sorted(getattr(self.current_player, "mana", {}).items())),
            "mana_capacity_op": dict(sorted(getattr(self.opposing_player, "mana", {}).items())),
            "mana_pool_user": dict(sorted(getattr(self.current_player, "mana_pool", {}).items())),
            "mana_pool_op": dict(sorted(getattr(self.opposing_player, "mana_pool", {}).items())),
            "victory_winner": self.victory_winner,
            "silenced_card_ids": sorted(
                getattr(c, "card_ingame_identifier", "")
                for c in self.silenced_cards
                if c is not None
            ),
            "sot_effect_card_ids": sorted(
                getattr(e, "card_id", "")
                for e in self.sot_effects
            ),
            "eot_effect_card_ids": sorted(
                getattr(e, "card_id", "")
                for e in self.eot_effects
            ),
            "game_log_hash": log_hash,
        }

        canonical = json.dumps(fields, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()

    # ── Legacy network event queue (REMOVED in relay model) ─────────
    # queue_network_event() and pop_pending_network_events() are dead.
    # All modals are local now; opponent overlays are embedded in
    # state_push envelopes via the opponent_action field.

### LISTENERS

    def add_card_draw_listener(self, listener_fn):
        """
        Registers a function to be called when a card is drawn.
        """
        self.card_draw_listeners.append(listener_fn)

    def notify_card_draw(self, card):
        """
        Notifies all registered listeners about a drawn card.
        """
        drawn_card = card[0] if isinstance(card, list) and len(card) > 0 else card
        if drawn_card is not None:
            owner_name = getattr(getattr(drawn_card, "owner", None), "name", "Unknown")
            # The engine runs in seat-absolute POV: the "USER" label always
            # refers to player_a. In single-player this is the human, so
            # revealing the card name is fine. In multiplayer, the same log
            # entry is broadcast to BOTH clients via snapshot["game_log"],
            # so revealing "Drew Coffee Mug" for player_a's draw would leak
            # player_a's hand to player_b. The seat-swap on render only
            # changes the actor label, not the inlined card name. Force the
            # generic "Drew a card." wording in MP -- each player can see
            # their own drawn card in their hand UI.
            is_mp = getattr(self, "game_mode", "human") == "multiplayer"
            reveal_name = (not is_mp) and (
                bool(getattr(player_module, "DEBUG_MODE", False)) or owner_name == "USER"
            )
            draw_text = f"Drew {drawn_card.name}." if reveal_name else "Drew a card."
            self.log_game_event(draw_text, actor=owner_name)
        for listener in self.card_draw_listeners:
            listener(card)  # Pass the card data to the listener

    def draw_card_for_player(self, player):
        drawn_cards = player.draw_card()
        if drawn_cards:
            self.notify_card_draw(drawn_cards)
            self.journey.on_cards_drawn(self, player, len(drawn_cards))
        return drawn_cards

    def add_game_log_listener(self, listener_fn):
        self.game_logger.add_listener(listener_fn)

    def remove_game_log_listener(self, listener_fn):
        self.game_logger.remove_listener(listener_fn)

    def reset_game_log(self):
        self.game_logger.reset()

    def log_game_event(self, message, *, actor=None, phase=None, turn=None):
        active_turn = self.CurrentTurn if turn is None else turn
        return self.game_logger.log(message, turn=active_turn, actor=actor, phase=phase)

    def _last_play_reference(self):
        """Return ``"ACTOR's CARD"`` for the most recent successful play, or
        ``None`` if no play has happened yet this turn. Used so COUNTER_OP
        response entries can name the play they are responding to."""
        if not self._last_play_info:
            return None
        actor_name, card_name = self._last_play_info
        return f"{actor_name}'s {card_name}"

    def _format_visible_hand_summary(self, player):
        hand_cards = player.deck.get_cards_in_state(CurrentState.HAND)
        if not hand_cards:
            return "empty"

        grouped = {}
        for card in hand_cards:
            grouped[card.name] = grouped.get(card.name, 0) + 1

        summary_parts = [f"{name} x{count}" for name, count in sorted(grouped.items(), key=lambda item: item[0])]
        return ", ".join(summary_parts)

    def log_turn_hand_summaries(self, stage_label):
        # In multiplayer, hands are private — the active player's hand cards
        # are NOT visible to the opponent. The engine runs in seat-absolute
        # POV, so a single "USER hand summary" entry listing player_a's card
        # names would leak to player_b when the snapshot's game_log is
        # shipped to both clients. The seat-swap on render only changes the
        # actor label (USER <-> OP), not the inlined card names. In MP we
        # log the count only (no card names); the SP branch keeps the full
        # hand summary for the human player.
        if getattr(self, "game_mode", "human") == "multiplayer":
            turn_owner = self.current_player if self.WhosTurnIsIt == WhosTurn.PLAYER_TURN else self.opposing_player
            actor = getattr(turn_owner, "name", "Unknown")
            self.log_game_event(
                f"{stage_label} hand summary - {actor}: {len(turn_owner.deck.get_cards_in_state(CurrentState.HAND))} cards.",
                actor=actor,
                phase=self.CurrentGameState.name,
            )
            return
        turn_owner = self.current_player if self.WhosTurnIsIt == WhosTurn.PLAYER_TURN else self.opposing_player
        owner_name = getattr(turn_owner, "name", "Unknown")
        owner_hand = turn_owner.deck.get_cards_in_state(CurrentState.HAND)

        if owner_name == "USER":
            summary_text = f"{stage_label} hand summary - USER ({len(owner_hand)}): {self._format_visible_hand_summary(turn_owner)}"
        else:
            summary_text = f"{stage_label} hand summary - OP: {len(owner_hand)} cards."

        self.log_game_event(
            summary_text,
            actor=owner_name,
            phase=self.CurrentGameState.name,
        )

    def get_game_log_text(self, seat=1):
        # seat=1: engine POV (default for SP / replay files).
        # seat=2: Client 2 (OP) — swap USER/OP actor labels so the on-screen
        # log reads from the local player's point of view. The log entries
        # themselves are stored engine-POV so the replay file stays stable.
        return self.game_logger.get_formatted_text(seat=seat)

    def get_game_log_path(self):
        return self.game_logger.get_replay_path()

### EFFECT SPECIFIC FUNCTIONS ###

    def add_effect(self, pCardEffect):
        """
        Adds an effect function to the appropriate effects list (SOT or EOT). Optionally associates a card_id with that effect.
        
        Parameters:
            trigger_time (str): "SOT" for Start of Turn or "EOT" for End of Turn.
            effect_fn (function): The effect function to be called later.
            card_id (str, optional): The unique identifier for the card that originated the effect.
            player (player, optional): The player who played the effect, if it belonged to one.
        """
        #effect_entry = (effect_fn, card_id, player) #We store the player so that we can query the context for it later in a modal.

        # Prevent duplicate per-card, per-trigger effect entries
        target_list = self.sot_effects if pCardEffect.trigger_time == InGameState.TURN_START else self.eot_effects

        duplicate = any(
            eff.card.card_ingame_identifier == pCardEffect.card.card_ingame_identifier
            for eff in target_list
        )

        if duplicate:
            debug(f"[DEBUG] Effect already queued: {pCardEffect.name} for card {pCardEffect.card.name}. Skipping duplicate.")
            return

        if pCardEffect.trigger_time == InGameState.TURN_START:
            self.sot_effects.append(pCardEffect)
            self.log_game_event(
                f"Queued start-of-turn effect '{pCardEffect.name}' from {pCardEffect.card.name}.",
                actor=getattr(pCardEffect.player, "name", None),
                phase="TURN_START",
            )
            #print out the entire contents of the effect queue after addition.
            print("Current SOT Effect Queue after addition.\n")
            num = 1
            for p_effect in self.sot_effects:
                print(f"EFFECT #{num} in SOT effects: {p_effect.name}!!")
                num = num + 1
        elif pCardEffect.trigger_time == InGameState.TURN_END:
            self.eot_effects.append(pCardEffect)
            self.log_game_event(
                f"Queued end-of-turn effect '{pCardEffect.name}' from {pCardEffect.card.name}.",
                actor=getattr(pCardEffect.player, "name", None),
                phase="TURN_END",
            )
            #print out the entire contents of the effect queue after addition.
            print("Current EOT Effect Queue after addition.\n")
            num = 1
            for p_effect in self.eot_effects:
                print(f"EFFECT #{num}: {p_effect.name} in EOT effects!!")
                num = num + 1

    def _process_timed_effects(
        self,
        queue,
        phase_name,
        pre_phase_fn=None,
        post_phase_fn=None,
        decrement_silence=False
    ):
        """
        Generalized processor for SOT/EOT timed effects.

        Parameters
        ----------
        queue : list[Effect]
            The effect queue to process (SOT or EOT).

        phase_name : str
            "SOT" or "EOT" — used for debug output.

        pre_phase_fn : callable | None
            Function to run BEFORE processing effects (e.g., mana refill).

        post_phase_fn : callable | None
            Function to run AFTER all effects finish (e.g., EOT cleanup).

        decrement_silence : bool
            If True, silence timers are decremented before running effects.
            (SOT only)
        """

        # Game-over guard: drop any timed effects that are about to start firing
        # after victory/surrender (stop_game_flow also clears the queues).
        if self.game_flow_stopped:
            self._timed_effects_in_progress = False
            return

        self._timed_effects_in_progress = True

        def _finish_timed_phase():
            self._timed_effects_in_progress = False
            if post_phase_fn:
                post_phase_fn()

        # ------------------------------------------------------------
        # 1. PRE‑PHASE LOGIC (SOT: mana refill, EOT: none)
        # ------------------------------------------------------------
        if pre_phase_fn:
            pre_phase_fn()

        # ------------------------------------------------------------
        # 2. SILENCE TIMER DECREMENT (SOT only)
        # ------------------------------------------------------------
        if decrement_silence:
            for silenced_card in list(self.silenced_cards):
                silenced_card.decrement_silence_timer()

                if not silenced_card.is_silenced:
                    debug(f"[DEBUG] {silenced_card.name} silence expired. Removing.")
                    self.silenced_cards.remove(silenced_card)

                elif silenced_card.current_state != CurrentState.FIELD:
                    debug(f"[DEBUG] {silenced_card.name} left FIELD. Clearing silence.")
                    silenced_card.is_silenced = False
                    silenced_card.silence_timer = 0
                    silenced_card.silence_originator = None
                    self.silenced_cards.remove(silenced_card)

        # FREEZE (SET3): a Frozen ITEM loses 1 Freeze value at the start of its
        # owner's turn. The silence block above only runs at SOT, so this is the
        # same window, and here only the active player's turn has just started.
        if decrement_silence:
            self.decrement_frozen_items(self.get_active_player())

        # ------------------------------------------------------------
        # 3. SHORTCUTS
        # ------------------------------------------------------------
        if not queue:
            debug(f"[DEBUG] No {phase_name} effects. SHORTCUT OUT.")
            self.log_game_event("No queued effects to resolve.", phase=phase_name)
            _finish_timed_phase()
            return

        relevant = [
            eff for eff in queue
            if (self.WhosTurnIsIt == WhosTurn.PLAYER_TURN and eff.player.name == "USER")
            or (self.WhosTurnIsIt == WhosTurn.OP_TURN and eff.player.name == "OP")
        ]

        if not relevant:
            debug(f"[DEBUG] No {phase_name} effects for current player. SHORTCUT OUT.")
            self.log_game_event("No queued effects for the active side.", phase=phase_name)
            _finish_timed_phase()
            return

        debug(f"[DEBUG] Processing {phase_name} Effects... ")
        for i, eff in enumerate(queue, start=1):
            debug(f"[DEBUG] Effect #{i}: {eff.name} | {eff.card_id} - Repeat Factor {eff.player.repeat_factor}")

        # ------------------------------------------------------------
        # 4. ASYNC MODAL‑GATED ITERATOR
        # ------------------------------------------------------------
        iteratorX = -1

        def advance():
            # Game-over guard: stop mid-queue if victory/surrender happened while
            # this async chain was awaiting a modal (queues are cleared by
            # stop_game_flow, but our local ``queue`` still points at the old list).
            if self.game_flow_stopped:
                return

            nonlocal iteratorX
            iteratorX += 1

            if iteratorX < len(queue):
                effect = queue[iteratorX]

                def _proceed():
                    # Game-over guard: this is reached via a 0.5s-scheduled
                    # callback after advance(), so re-check the flag here too.
                    if self.game_flow_stopped:
                        return

                    # Correct player?
                    if not effect.player:
                        return wait_for_modal_then_advance()

                    correct_turn = (
                        (self.WhosTurnIsIt == WhosTurn.PLAYER_TURN and effect.player.name == "USER")
                        or (self.WhosTurnIsIt == WhosTurn.OP_TURN and effect.player.name == "OP")
                    )

                    if not correct_turn:
                        return wait_for_modal_then_advance()

                    debug(f"[DEBUG] Correct Turn. Processing {phase_name} Effect: {effect.name}")
                    self.log_game_event(
                        f"Resolving effect '{effect.name}' from {effect.card.name}.",
                        actor=getattr(effect.player, "name", None),
                        phase=phase_name,
                    )

                    # Card still on field?
                    if effect.card.current_state != CurrentState.FIELD:
                        debug(f"[DEBUG] {effect.card.name} left FIELD. Removing from queue.")
                        queue.remove(effect)
                        nonlocal iteratorX
                        if iteratorX:
                            iteratorX -= 1
                        return wait_for_modal_then_advance()

                    # Silenced?
                    if effect.card.is_silenced:
                        debug(f"[DEBUG] {effect.card.name} is silenced. Skipping.")
                        self.modals.show_text_popup_no_border(f"{effect.card.name} is Silenced! Effect Skipped.")
                        return wait_for_modal_then_advance()

                    # Effect-lock (SET2 Security Keycard): while the effect's
                    # player has a lock remaining, their NEXT triggered effect
                    # is skipped instead of resolving (consumed on skip).
                    if effect.player is not None and getattr(effect.player, "effect_lock_remaining", 0) > 0:
                        debug(f"[DEBUG] {effect.player.name} effect is locked (Security Keycard). Skipping.")
                        effect.player.effect_lock_remaining = 0
                        self.modals.show_text_popup_no_border(f"{effect.card.name} Effect Locked! Skipped.")
                        return wait_for_modal_then_advance()

                    # Normal or repeated trigger
                    is_ai_effect = effect.player and getattr(effect.player, 'name', None) == 'OP'

                    if not is_ai_effect:
                        self.modals.show_text_popup_no_border(f"{effect.card.name} Effect Trigger.")

                    def _execute_effect(on_complete_callback):
                        # In multiplayer mode, OP is a human seat -- never
                        # route through the AI dispatcher, even when
                        # is_ai_effect was set by owner-name inspection.
                        # Falling through to process_card_logic keeps the
                        # normal (UI-modal) handler path, which is MP-safe
                        # and honors target_player=ctx.get_active_player()
                        # routing hints the helpers.* functions now pass.
                        if is_ai_effect and getattr(self, 'game_mode', None) != 'multiplayer':
                            debug(f"[AI] Using AI dispatcher for timed effect: {effect.name}")
                            # Imported lazily: ai_dispatcher imports game.effects.helpers
                            # and game.effects.registry, so a module-scope import here
                            # puts this module back inside the cycle it must stay out
                            # of (see the note in game/effects/helpers.py).
                            from ai_dispatcher import run_ai_card_logic
                            evaluator_obj = None
                            if hasattr(self, 'ai_opponent') and self.ai_opponent:
                                evaluator_obj = getattr(self.ai_opponent, 'evaluator', None)
                            run_ai_card_logic(effect.card, self, evaluator=evaluator_obj, on_complete=on_complete_callback)
                        else:
                            dispatcher.process_card_logic(card=effect.card, ctx=self, on_complete=on_complete_callback)

                    def trigger_second_time():
                        if self.game_flow_stopped:
                            return
                        debug(f"[DEBUG] Running second trigger for {effect.name}")
                        _execute_effect(wait_for_modal_then_advance)

                    if effect.player.repeat_factor > 0:
                        debug(f"[DEBUG] Repeat Factor active for {effect.name}. Triggering twice.")
                        effect.player.repeat_factor -= 1

                        _execute_effect(lambda *_args, **_kwargs: trigger_second_time())
                    else:
                        _execute_effect(wait_for_modal_then_advance)

                # Delay after first effect for readability
                if iteratorX > 0:
                    Clock.schedule_once(lambda dt: _proceed(), 0.5)
                else:
                    _proceed()

            else:
                # ------------------------------------------------------------
                # 5. FINISH PHASE
                # ------------------------------------------------------------
                if not self.modals.IsModalOpen:
                    debug(f"[DEBUG] All {phase_name} effects processed.")
                    self.refresh_effect_queues()
                    _finish_timed_phase()

        def wait_for_modal_then_advance(*_args, **_kwargs):
            if self.modals.IsModalOpen:
                Clock.schedule_once(lambda dt: wait_for_modal_then_advance(), 0.1)
            else:
                advance()

        advance()

    def process_sot_effects(self):
        if self.game_flow_stopped:
            return
        active_player = self.get_active_player()

        def _after_auto_power():
            # The auto power can be asynchronous (Gather opens a pick for the
            # bot), so the queued SOT effects start only once it has resolved.
            if self.game_flow_stopped:
                return
            self._process_timed_effects(
                queue=self.sot_effects,
                phase_name="SOT",
                pre_phase_fn=active_player.process_sot_effects,
                post_phase_fn=None,
                decrement_silence=True
            )

        self._run_auto_boss_power(active_player, on_complete=_after_auto_power)

    def process_eot_effects(self): #process the EOT effects
        if self.game_flow_stopped:
            return

        def _post_eot_and_check_victory():
            # Capture the active player at call time of process_eot_effects,
            # NOT at callback time, to prevent race condition when turn switches
            # mid-effect-processing (e.g., AI EOT effects still processing while
            # turn passes to human player, causing human discard to fire early).
            active_player.process_eot_effects() #self- discard
            
        def _next_step():
            self._process_timed_effects(
            queue=self.eot_effects,
            phase_name="EOT",
            pre_phase_fn=None,
            post_phase_fn=_post_eot_and_check_victory,
            decrement_silence=False
        )
        
        # Capture active player BEFORE scheduling async effects to prevent race
        active_player = self.get_active_player()
        
        self.check_victory_condition(on_complete=_next_step) #Check for VICTORY first, then go to timed effects.

    def stop_game_flow(self):
        """Halt all further game-state advancement.

        Called when victory has been achieved or someone has surrendered, so no
        additional phase/turn transitions or SOT/EOT triggered effects fire on
        the victory/loss screen. Guards:
          - goto_next_game_phase (no next phase / next turn)
          - process_sot_effects / process_eot_effects (no more timed effects)
          - _process_timed_effects (drops in-flight queues immediately)

        Pending SOT/EOT effect queues are cleared so nothing left queued fires.
        """
        self.game_flow_stopped = True
        self.sot_effects = []
        self.eot_effects = []
        self._timed_effects_in_progress = False
        print(f"[GameContext] Game flow stopped (victory_winner={self.victory_winner}).")

    def check_victory_condition(self, on_complete):
        """
        Checks whether the current active player controls at least 4 heroines on the field.
        If so, marks victory for the active player and saves the overlay image path.
        """
        if self.victory_winner is not None:
            return

        active_player = self.get_active_player()
        heroine_count = sum(
            1
            for card in active_player.deck.get_cards_in_state(CurrentState.FIELD)
            if card.card_type == CardType.HEROINE
        )

        debug(f"[DEBUG] Victory check: {active_player.name} controls {heroine_count} heroines on the field.")

        if heroine_count >= 4:
            self.victory_winner = active_player.name
            if self.victory_winner == "USER":
                self.victory_image_path = game_assets.card_art_path(os.path.join("banners", "YouWin.png"))
            else:
                self.victory_image_path = game_assets.card_art_path(os.path.join("banners", "NiceTry.png"))
            self.log_game_event(
                f"Won the match with {heroine_count} heroines on the field.",
                actor=active_player.name,
                phase=self.CurrentGameState.name,
            )
            debug(f"[DEBUG] Victory achieved by {self.victory_winner}. Image: {self.victory_image_path}")
            self.quest_tracker.on_match_end(self.victory_winner)
            # Halt the game state machine — no EOT/SOT effects or turn changes
            # should fire after the match is decided.
            self.stop_game_flow()
        else:
            # Alternate win condition (SET2 Praise the Sun!, card 42): at the
            # owner's SOT, if 15+ Dreamed Items are in the OPPONENT's deck the
            # active player wins. Hooks here so both clients resolve it from
            # the same snapshot-derived state.
            try:
                from game.effects.helpers import count_dreamed_items_in_deck
                opponent = self.get_inactive_player()
                if count_dreamed_items_in_deck(self, opponent) >= 15:
                    self.victory_winner = active_player.name
                    if self.victory_winner == "USER":
                        self.victory_image_path = game_assets.card_art_path(os.path.join("banners", "YouWin.png"))
                    else:
                        self.victory_image_path = game_assets.card_art_path(os.path.join("banners", "NiceTry.png"))
                    self.log_game_event(
                        f"Won the match via Praise the Sun! (15+ Dreamed Items in opponent's deck).",
                        actor=active_player.name,
                        phase=self.CurrentGameState.name,
                    )
                    debug(f"[DEBUG] Alternate victory achieved by {self.victory_winner} (Praise the Sun!).")
                    self.quest_tracker.on_match_end(self.victory_winner)
                    self.stop_game_flow()
            except Exception as exc:
                debug(f"[DEBUG] Alt-win check failed: {exc}")

        if(on_complete):
            on_complete()

    def refresh_effect_queues(self):
        """
        Cleans SOT and EOT effect queues by removing effects whose cards are
        no longer on the field OR whose owner no longer matches the effect's player.
        """

        def clean_queue(effect_list, queue_name):
            cleaned = []

            for effect in effect_list:
                card = effect.card

                # Normalize player name (supports Player object or string)
                effect_player_name = (
                    effect.player.name if hasattr(effect.player, "name") else effect.player
                )

                # Condition A: card must be on the field
                on_field = (card.current_state == CurrentState.FIELD)

                # Condition B: card owner must match effect.player
                owner_matches = (
                    hasattr(card.owner, "name") and card.owner.name == effect_player_name
                )

                if on_field and owner_matches:
                    cleaned.append(effect)
                else:
                    reason = []
                    if not on_field:
                        reason.append("card not on FIELD")
                    if not owner_matches:
                        reason.append("owner mismatch")

                    print(
                        f"[DEBUG] Removing {effect.name} from {queue_name} queue "
                        f"({', '.join(reason)})"
                    )

            # Replace list contents in-place
            effect_list[:] = cleaned

        clean_queue(self.sot_effects, "SOT")
        clean_queue(self.eot_effects, "EOT")

### GAME STATE PROCESSING FUNCTIONS ###

    def process_beginning_of_game_actions(self):
        """
        Handles the initial actions at the beginning of the game, such as drawing cards
        for both players and deciding who goes first.
        FOR DEBUGGING PURPOSES, YOU CAN SPAWN CARDS HERE.
        """
        INITIAL_HAND_SIZE = 7 #Should be 7

        #Shuffle each players deck before drawing their initial hands.
        self.current_player.deck.shuffle()
        self.opposing_player.deck.shuffle()
        SfxManager.play("shuffle")
        debug("[DEBUG] Both Decks Shuffled.")

        #DEBUG - SPAWN A SPECIFIC CARD INTO THE PLAYER'S HAND FOR TESTING PURPOSES
        #self.debug_spawn_card(21, "HAND") #SPAWN CARD
        #self.debug_spawn_card(9, "HAND") #SPAWN CARD
        #self.debug_spawn_card(1, "HAND") #SPAWN CARD event
        #self.debug_spawn_card(3, "HAND") #SPAWN CARD event
        #self.debug_spawn_card(78, "USED") #SPAWN CARD action
        #self.debug_spawn_card(1, "FIELD", forPlayer="OP") #SPAWN CARD for OP on the field.
        #self.debug_spawn_card(2, "FIELD", forPlayer="OP") #SPAWN CARD for OP on the field.
        #self.debug_spawn_card(113, "HAND", forPlayer="OP") #SPAWN CARD for OP on the field.
        #self.debug_spawn_card(117, "HAND", forPlayer="OP") #SPAWN CARD for OP on the field.
        #self.debug_spawn_card(82, "HAND", forPlayer="OP") #SPAWN CARD for OP on the field.
        #self.debug_spawn_card(95, "USED", forPlayer="OP") #SPAWN CARD for OP on the field.

        self.mulligan_count = 0
        self.current_hand_size = INITIAL_HAND_SIZE
        self.ai_mulligan_count = 0
        self.ai_current_hand_size = INITIAL_HAND_SIZE

        # Each player draws their initial hand
        debug("[DEBUG] Starting initial draw phase for both players.")
        debug(f"[DEBUG] {self.current_player.name} is drawing {INITIAL_HAND_SIZE} cards.")
        for i in range(INITIAL_HAND_SIZE):
            card = self.draw_card_for_player(self.current_player)
            if card:
                debug(f"[DEBUG] {self.current_player.name} drew card: {card[0].name}.")
            else:
                debug(f"[DEBUG] {self.current_player.name}'s deck is empty, unable to draw card.")
        
        # OP draws
        debug(f"[AI] {self.opposing_player.name} is drawing {INITIAL_HAND_SIZE} cards.")
        for i in range(INITIAL_HAND_SIZE):
            card = self.draw_card_for_player(self.opposing_player)
            if card:
                debug(f"[AI] {self.opposing_player.name} drew card: {card[0].name}.")

        debug("[DEBUG] Initial draw phase complete for both players.")

        # AI Mulligan: Check for <2 items in hand
        self._handle_ai_mulligan()

        # Decide who goes first with a coin flip
        debug("[DEBUG] Flipping a coin to determine who goes first.")
        outcome = random.choice(["Heads", "Tails"])
        if outcome == "Heads":
            debug("[DEBUG] Coin flip result: Heads. Player goes first.")
            self.WhosTurnIsIt = WhosTurn.PLAYER_TURN
        else:
            debug("[DEBUG] Coin flip result: Tails. Opponent goes first.")
            self.WhosTurnIsIt = WhosTurn.OP_TURN

        self.log_game_event(f"Coin flip decided that {self.WhosTurnIsIt.value} goes first.", phase="PRE_GAME", turn=0)

        # Human Mulligan: Start modal loop
        self._handle_mulligan()

    def _handle_ai_mulligan(self):
        """
        Handles automated mulligan for AI opponent.
        Mulligans if <2 items in hand, with hand size reduction after first mulligan.
        """
        while True:
            hand = self.opposing_player.deck.get_cards_in_state(CurrentState.HAND)
            item_count = sum(1 for card in hand if card.card_type == CardType.ITEM)
            debug(f"[AI] AI hand has {item_count} items (hand size: {len(hand)}).")
            
            if item_count >= 2 or self.ai_current_hand_size <= 0:
                if item_count >= 2:
                    debug("[AI] AI satisfied with hand.")
                else:
                    debug("[AI] AI hand size reached 0; forcing proceed.")
                break
            
            self.ai_mulligan_count += 1
            if self.ai_mulligan_count > 1:
                self.ai_current_hand_size -= 1
                debug(f"[AI] Mulligan #{self.ai_mulligan_count}; hand size reduced to {self.ai_current_hand_size}.")
            
            # Return current hand to deck
            for card in hand:
                card.current_state = CurrentState.DECK
            self.opposing_player.deck.shuffle()
            debug("[AI] AI hand returned to deck and shuffled.")
            
            # Draw new hand
            for i in range(min(self.ai_current_hand_size, len(self.opposing_player.deck.cards))):
                card = self.draw_card_for_player(self.opposing_player)
                if card:
                    debug(f"[AI] Drew card: {card[0].name}.")

    def _handle_mulligan(self):
        """
        Handles the mulligan modal loop for the human player.
        Shows modal, processes response, and recurses if needed.
        """
        if self.current_hand_size <= 0:
            debug("[DEBUG] Hand size reached 0; forcing game start.")
            self._finalize_game_start()
            return
        
        def mulligan_callback(choice):
            if choice == "Yes":
                debug("[DEBUG] Player satisfied with hand; starting game.")
                self._finalize_game_start()
            else:
                self.mulligan_count += 1
                if self.mulligan_count > 1:
                    self.current_hand_size -= 1
                    debug(f"[DEBUG] Mulligan #{self.mulligan_count}; hand size reduced to {self.current_hand_size}.")
                
                # Return current hand to deck
                hand = self.current_player.deck.get_cards_in_state(CurrentState.HAND)
                for card in hand:
                    card.current_state = CurrentState.DECK
                self.current_player.deck.shuffle()
                debug("[DEBUG] Hand returned to deck and shuffled.")
                
                # Draw new hand
                for i in range(min(self.current_hand_size, len(self.current_player.deck.cards))):
                    card = self.draw_card_for_player(self.current_player)
                    if card:
                        debug(f"[DEBUG] Drew card: {card[0].name}.")
                
                # Recurse to ask again
                self._handle_mulligan()
        
        # Show modal
        hand = self.current_player.deck.get_cards_in_state(CurrentState.HAND)
        self.modals.show_card_list_with_question(
            message=f"Are you satisfied with your hand? (Mulligans used: {self.mulligan_count})",
            card_list=hand,
            options=["Yes", "No"],
            callback=mulligan_callback,
            may_choice=False,
            option_display_text={
                "Yes": "Yes im satisfied",
                "No": "No, please Mulligan"
            },
            option_colors={
                "Yes": (0.20, 0.65, 0.20, 1.0),
                "No": (0.75, 0.20, 0.20, 1.0)
            },
            title="Mulligan"
        )
    
    def _finalize_game_start(self):
        """
        Finalizes game start after mulligan resolution.
        """
        self.CurrentTurn = 1
        self.CurrentGameState = InGameState.TURN_START
        self.log_game_event(f"{self.WhosTurnIsIt.value} begins the match.", phase=self.CurrentGameState.name)
        self.log_turn_hand_summaries("Start")
        debug(f"[DEBUG] Game initialized. Turn number set to {self.CurrentTurn}.")
        debug(f"[DEBUG] Current Game State: {self.CurrentGameState}.")
        debug(f"[DEBUG] It is now Turn # {self.CurrentTurn} - {self.WhosTurnIsIt.value}.")

        # Kick off Turn 1 identically to a normal turn transition.
        # Normal turns get their mana-refresh + auto-progress from the
        # TURN_END block in goto_next_game_phase, but Turn 1 skips TURN_END
        # entirely.  We replicate the same chain here:
        #    process_sot_effects() → goto_next_game_phase("auto_progress")
        # which walks TURN_START → DRAW → MAIN_ONE.
        self.process_sot_effects()

        # In multiplayer only the active player auto-advances; the inactive
        # player receives MAIN_ONE via a snapshot pushed by the active player.
        is_mp = getattr(self, "game_mode", "human") == "multiplayer"
        is_my_turn = self.WhosTurnIsIt == WhosTurn.PLAYER_TURN
        if not is_mp or is_my_turn:
            if not self._timed_effects_in_progress and not self.modals.IsModalOpen:
                self.goto_next_game_phase(caller="auto_progress")
            else:
                # SOT effects are still resolving — wait for them to finish.
                def _kickoff():
                    if self.modals.IsModalOpen or self._timed_effects_in_progress:
                        Clock.schedule_once(lambda dt: _kickoff(), 0.1)
                        return
                    self.goto_next_game_phase(caller="auto_progress")
                Clock.schedule_once(lambda dt: _kickoff(), 0.1)

    def reset_match_state(self):
        """
        Reset all match-scoped state so a new setup starts from a truly clean slate.
        Keeps long-lived services/listeners (logger, quest tracker, modal helper) intact.
        """
        # Fresh player objects fully reset mana pools, hand/field/used state, and per-turn flags.
        self.current_player = Player("USER")
        self.opposing_player = Player("OP")

        # Ensure player-owned modal prompts continue to use the shared modal state object.
        self.current_player.modals = self.modals
        self.opposing_player.modals = self.modals

        # Wire discard tracking for the human player.
        def _player_discard_hook(count):
            self.quest_tracker.on_card_discarded(count)
        self.current_player._on_discard_hook = _player_discard_hook

        # Wire mana gain tracking for the human player.
        def _player_mana_gained_hook(color, amount):
            self.quest_tracker.on_mana_gained(color, amount)
        self.current_player._on_mana_gained_hook = _player_mana_gained_hook

        # Wire mana capacity gain tracking for the human player.
        def _player_mana_capacity_hook(color, amount):
            self.quest_tracker.on_mana_capacity_gained(amount)
        self.current_player._on_mana_capacity_gained_hook = _player_mana_capacity_hook

        # Clear match-only state and queues.
        self.players_deck_id = ""
        self.CurrentTurn = 0
        self.WhosTurnIsIt = WhosTurn.PLAYER_TURN
        self.CurrentGameState = InGameState.PRE_GAME
        self.main_2_check = False
        self._last_play_info = None
        self._last_play_card = None
        self.sot_effects = []
        self.eot_effects = []
        self.display_effect_queue = None
        self.effect_resolution_pending = False
        self.silenced_cards = []
        self.frozen_cards = []
        self._timed_effects_in_progress = False
        self.victory_winner = None
        self.victory_image_path = None
        self.game_flow_stopped = False

        # Best-effort reset of modal-open flag between matches.
        if hasattr(self.modals, "IsModalOpen"):
            self.modals.IsModalOpen = False

    def setup_game_state(self, deck_id="0", db_dict={}, opponent_deck_id='103'):
        """
        Sets up the initial game state, including loading and shuffling player decks.
        Loading the card db dictionary for card lookups.
        Processsing beginning of game actions.
        
        :param self: the card_game object
        :param deck_id: the ID for the deck to load
        :param db_dict: Description
        """
        # Always start from a clean match context.
        self.rng_seed = None
        self.reset_match_state()
        # Single-player / AI: draw the match seed from the global stream so sims
        # stay reproducible when --seed is passed.
        self.journey = journey_tracker.JourneyTracker(seed=random.randrange(1 << 31))

        # Setup the Game State
        self.CurrentGameState = InGameState.PRE_GAME
        self.reset_game_log()
        self.log_game_event(f"Match initialized with deck id {deck_id}.", phase=self.CurrentGameState.name, turn=0)
        print(f"Game State is Now: {self.CurrentGameState}!")

        # Store the card database dictionary for card lookups, mainly for spawning cards.
        self.card_db_dictionary = db_dict

        # Also cache the set-aware index so snapshot rebuilds resolve
        # (set, number) templates in single-player too, not just MP.
        # Only wired when a real db_dict was provided: a None/partial
        # db_dict must NOT silently mix templates from the global cache.
        if db_dict and not getattr(self, "card_db_by_set", None):
            try:
                from game.ui.asset_preloader import get_card_db_by_set
                self.card_db_by_set = get_card_db_by_set()
            except Exception as exc:
                print(f"[MultiSet] card_db_by_set unavailable: {exc}")
                self.card_db_by_set = None

        # Load and Shuffle their Decks
        self.current_player.deck = InGameDeck()
        self.current_player.deck._set_index = getattr(self, "card_db_by_set", None)
        self.current_player.deck = self.current_player.deck.load_deck(
            deck_id=deck_id,
            card_db=db_dict,
            player_owner=self.current_player,
            deck_player_id='1',
        )

        #Load the Opposing deck.
        self.opposing_player.deck = InGameDeck()
        self.opposing_player.deck._set_index = getattr(self, "card_db_by_set", None)
        self.opposing_player.deck = self.opposing_player.deck.load_deck(
            deck_id=opponent_deck_id,
            card_db=db_dict,
            player_owner=self.opposing_player,
            deck_player_id='2',
        )

        # Deck Powers come from each deck's <deck_fx>; resolve now so the badge
        # and the ACTIVATE button are correct before the first turn.
        self._sync_deck_powers()
        self._log_deck_powers_setup()

        #Process beginning of game actions.
        self.process_beginning_of_game_actions()
        
        # Disable quest tracking during sim runs to avoid polluting real progress.
        self.quest_tracker.enabled = (self.game_mode != "sim")

        # Notify quest tracker that match has started (resets per-match counters)
        self.quest_tracker.on_match_start()

        # Announce the Journey now, not on the first turn flip: the countdown is
        # supposed to be visible from the match start, and `begin()` is idempotent.
        self.journey.begin(self)

    def setup_game_state_network(self, deck_id="0", db_dict=None, opponent_deck_id="103", *, seed=None, opponent_deck_cards=None):
        """
        Deterministic match setup for dedicated multiplayer server.
        Shuffles decks, draws initial hands, decides turn order, and handles
        AI mulligan automatically. Stays in PRE_GAME until the human player(s)
        resolve their mulligan via the protocol.

        When ``opponent_deck_cards`` is provided (list of {"card_number", "quantity"}
        dicts), the opponent's deck is built from that data instead of loading
        from local ``player_decks.xml``. This is how the relay multiplayer model
        avoids requiring the opponent's ``player_decks.xml`` on your machine.
        """
        if db_dict is None:
            db_dict = {}

        # Both relay clients seed from the server's rng_seed, so the Journey roll
        # and its unlock turn come out identical on both sides.
        self.rng_seed = seed
        self.reset_match_state()
        self.journey = journey_tracker.JourneyTracker(seed=seed)
        self.CurrentGameState = InGameState.PRE_GAME
        self.reset_game_log()
        self.card_db_dictionary = db_dict
        # Same set-aware cache wiring as setup_game_state (SP path); gated on
        # a real db_dict so partial/None DBs never mix with the global cache.
        if db_dict and not getattr(self, "card_db_by_set", None):
            try:
                from game.ui.asset_preloader import get_card_db_by_set
                self.card_db_by_set = get_card_db_by_set()
            except Exception as exc:
                print(f"[MultiSet] card_db_by_set unavailable: {exc}")
                self.card_db_by_set = None
        self.log_game_event(f"Network match initialized with decks {deck_id} vs {opponent_deck_id}.", phase="PRE_GAME", turn=0)

        self.current_player.deck = InGameDeck()
        self.current_player.deck._set_index = getattr(self, "card_db_by_set", None)
        self.current_player.deck = self.current_player.deck.load_deck(
            deck_id=deck_id,
            card_db=db_dict,
            player_owner=self.current_player,
            deck_player_id='1',
        )

        # Build opponent's deck from wire data when available, otherwise
        # fall back to local XML load (legacy/SP path).
        if opponent_deck_cards:
            card_tuples = [(c["card_number"], c["quantity"]) for c in opponent_deck_cards]
            self.opposing_player.deck = InGameDeck()
            self.opposing_player.deck._set_index = getattr(self, "card_db_by_set", None)
            self.opposing_player.deck = self.opposing_player.deck.build_from_card_numbers(
                card_numbers=card_tuples,
                card_db=db_dict,
                player_owner=self.opposing_player,
            )
        else:
            self.opposing_player.deck = InGameDeck()
            self.opposing_player.deck._set_index = getattr(self, "card_db_by_set", None)
            self.opposing_player.deck = self.opposing_player.deck.load_deck(
                deck_id=opponent_deck_id,
                card_db=db_dict,
                player_owner=self.opposing_player,
                deck_player_id='2',
            )

        # Deck Powers: resolved from each deck's <deck_fx>. The opponent's power
        # arrives with their activation event (hidden until first use, spec §2 #10),
        # so the client only needs its own here.
        self._sync_deck_powers()
        self._log_deck_powers_setup()

        if seed is not None:
            random.seed(seed)
        self.current_player.deck.shuffle()
        self.opposing_player.deck.shuffle()
        SfxManager.play("shuffle")

        initial_hand_size = 7
        for _ in range(initial_hand_size):
            self.draw_card_for_player(self.current_player)
            self.draw_card_for_player(self.opposing_player)

        # Decide who goes first — deterministic from seed when available.
        # Using random.choice() depends on the EXACT sequence of all prior
        # random calls matching between clients (shuffles, draws, etc.).
        # If anything perturbs that order, clients get different coin flips,
        # the seat-2 WhosTurn inversion then makes them identical, and both
        # clients think they're first (or both think they're second).
        # Deriving from the seed itself is guaranteed identical.
        if seed is not None:
            self.WhosTurnIsIt = (
                WhosTurn.PLAYER_TURN if (int(seed) % 2 == 0)
                else WhosTurn.OP_TURN
            )
        else:
            if random.choice(["Heads", "Tails"]) == "Heads":
                self.WhosTurnIsIt = WhosTurn.PLAYER_TURN
            else:
                self.WhosTurnIsIt = WhosTurn.OP_TURN
        self.log_game_event(f"Coin flip decided that {self.WhosTurnIsIt.value} goes first.", phase="PRE_GAME", turn=0)

        # ── Mulligan tracking vars (mirrors process_beginning_of_game_actions) ──
        self.mulligan_count = 0
        self.current_hand_size = initial_hand_size
        self.ai_mulligan_count = 0
        self.ai_current_hand_size = initial_hand_size
        self.mulligan_pending = True

        # AI mulligan is NOT applied here — both players receive a mulligan_prompt
        # via the protocol. The AI bot client or headless patches handle the auto-decision.
        # For human-vs-human, both players see the prompt.

        # Stay in PRE_GAME — do NOT advance to TURN_START until mulligan is resolved
        # via resolve_mulligan().

        # Disable quest tracking during sim runs to avoid polluting real progress.
        self.quest_tracker.enabled = (self.game_mode != "sim")
        self.quest_tracker.on_match_start()

        # Same as the single-player path: the Journey exists (and its countdown
        # is visible) from the moment the match is built.
        self.journey.begin(self)

    def resolve_mulligan(self, player_name: str, keep_hand: bool) -> bool:
        """
        Process a mulligan choice for a human player (called by the server).

        Args:
            player_name: "USER" or "OP"
            keep_hand: True if the player wants to keep their hand

        Returns:
            True if mulligan is fully resolved (game is ready to start),
            False if the player mulliganed and needs to be prompted again.
        """
        if player_name == "USER":
            return self._resolve_user_mulligan(keep_hand)
        else:
            return self._resolve_opponent_mulligan(keep_hand)

    def _resolve_user_mulligan(self, keep_hand: bool) -> bool:
        if keep_hand:
            self._log_mulligan_resolved("USER")
            return True

        self.mulligan_count += 1
        if self.mulligan_count > 1:
            self.current_hand_size -= 1
            print(f"[MULLIGAN] USER mulligan #{self.mulligan_count}; hand size reduced to {self.current_hand_size}.")
        else:
            print(f"[MULLIGAN] USER first mulligan.")

        if self.current_hand_size <= 0:
            print("[MULLIGAN] Hand size reached 0; forcing resolution.")
            # Forced resolution — server's GameInstance.handle_mulligan_response
            # decides when BOTH players are done and calls _finalize_game_start().
            return True

        # Return current hand to deck, reshuffle, redraw
        hand = self.current_player.deck.get_cards_in_state(CurrentState.HAND)
        for card in hand:
            card.current_state = CurrentState.DECK
        self.current_player.deck.shuffle()
        for i in range(min(self.current_hand_size, len(self.current_player.deck.cards))):
            card = self.draw_card_for_player(self.current_player)
            if card:
                print(f"[MULLIGAN] Drew: {card[0].name}.")

        return False  # needs another prompt

    def _resolve_opponent_mulligan(self, keep_hand: bool) -> bool:
        if keep_hand:
            self._log_mulligan_resolved("OP")
            return True

        self.ai_mulligan_count += 1
        if self.ai_mulligan_count > 1:
            self.ai_current_hand_size -= 1

        if self.ai_current_hand_size <= 0:
            # Forced resolution — server's GameInstance.handle_mulligan_response
            # decides when BOTH players are done and calls _finalize_game_start().
            return True

        hand = self.opposing_player.deck.get_cards_in_state(CurrentState.HAND)
        for card in hand:
            card.current_state = CurrentState.DECK
        self.opposing_player.deck.shuffle()
        for i in range(min(self.ai_current_hand_size, len(self.opposing_player.deck.cards))):
            self.draw_card_for_player(self.opposing_player)

        return False

    def _log_mulligan_resolved(self, player_name: str) -> None:
        """Log that a player resolved their mulligan. The server tracks per-player state."""
        print(f"[MULLIGAN] {player_name} mulligan resolved (kept hand).")
        self.log_game_event(f"{player_name} kept their hand after mulligan.", actor=player_name, phase="PRE_GAME", turn=0)

    def goto_next_game_phase(self, caller: str = "unknown"):
        """
            GOTO_NEXT_GAME_PHASE
            Controls the State-flow of the game.
            Depending on the current state, different things will occur.

            The `caller` parameter tracks who initiated the phase change:
            - "player_button": Player clicked End Phase
            - "ai_action": AI-driven phase advancement
            - "auto_progress": Scheduled auto-advance after timed effects
            - "network": Multiplayer end_phase action
            - "unknown": Backward compatible (no guard)

            Originator-based guards prevent the AI or stale auto-progress
            callbacks from advancing phases during the player's turn.
        """
        # --- Game-over guard: no phase/turn advancement after victory/surrender ---
        if self.game_flow_stopped:
            print(f"[GUARD] goto_next_game_phase BLOCKED: game flow stopped "
                  f"(winner={self.victory_winner}).")
            return

        # --- Originator-based guard ---
        if not self._caller_may_advance(caller):
            print(f"[GUARD] goto_next_game_phase BLOCKED: caller={caller} "
                  f"from {self.CurrentGameState.name} on {self.WhosTurnIsIt.name}")
            return

        def _continue_after_modals(callback):
            if self.modals.IsModalOpen or self._timed_effects_in_progress:
                Clock.schedule_once(lambda dt: _continue_after_modals(callback), 0.1)
                return
            callback()

        if self.CurrentGameState == InGameState.TURN_START:

            def _continue_turn_start():
                #Change the State
                self.CurrentGameState = InGameState.DRAW
                self.log_game_event("Advanced to Draw.", phase=self.CurrentGameState.name)
                print(f"Game State is Now: {self.CurrentGameState}!")

                #Draw the Cards for the turn
                if self.CurrentTurn > 1: #We don't draw on turn 1.
                    self.draw_card_for_player(self.get_active_player()) #draw for the active player.

                #After we Draw, we go to Main_One immediately.
                self.CurrentGameState = InGameState.MAIN_ONE
                self.log_game_event("Advanced to Main One.", phase=self.CurrentGameState.name)
                print(f"Game State is Now: {self.CurrentGameState}!")

            # A claimed Journey's prize resolves before the draw. If one is queued
            # it owns the continuation via on_complete, so return here.
            if self._offer_journey_reward(_continue_turn_start):
                return
            _continue_turn_start()

        elif self.CurrentGameState == InGameState.DRAW: #If somehow we're ever stuck at Draw, it should go to Main_One

            self.CurrentGameState = InGameState.MAIN_ONE
            self.log_game_event("Advanced to Main One.", phase=self.CurrentGameState.name)
            print(f"Game State is Now: {self.CurrentGameState}!")

        elif self.CurrentGameState == InGameState.MAIN_ONE:  # If it's the first main, go to the counter op

            self.CurrentGameState = InGameState.COUNTER_OP
            self.log_game_event("Advanced to Counter Opportunity.", phase=self.CurrentGameState.name)
            print(f"Game State is Now: {self.CurrentGameState}!")

        elif self.CurrentGameState == InGameState.COUNTER_OP and self.main_2_check: #If its the Counter Op, and the opponent makes a Play

            self.CurrentGameState = InGameState.MAIN_TWO #go to Main Two
            self.log_game_event("Advanced to Main Two.", phase=self.CurrentGameState.name)
            print(f"Game State is Now: {self.CurrentGameState}!")
            self.main_2_check = False #turn off the main_2_check

        elif self.CurrentGameState == InGameState.COUNTER_OP and not self.main_2_check: #If its the Counter Op, and the opponent doesn't make a Play

            self.CurrentGameState = InGameState.TURN_END #go to Turn End
            # Notify deck stats recorder of turn-end snapshot
            screen = getattr(self, 'screen_ref', None)
            recorder = getattr(screen, '_deck_stats_recorder', None) if screen else None
            if recorder is not None:
                recorder.record_turn_snapshot(self.CurrentTurn, self)
            self.log_game_event("Advanced to Turn End.", phase=self.CurrentGameState.name)
            self.log_turn_hand_summaries("End")
            print(f"Game State is Now: {self.CurrentGameState}!")

            #Handle End of Turn events
            self.process_eot_effects()

            # Auto-progress once EOT effects (and modals) are done.
            _continue_after_modals(lambda: self.goto_next_game_phase(caller="auto_progress"))

        elif self.CurrentGameState == InGameState.MAIN_TWO: #If its Main Two and you press advance
            self.CurrentGameState = InGameState.TURN_END #go to Turn End
            self.log_game_event("Advanced to Turn End.", phase=self.CurrentGameState.name)
            self.log_turn_hand_summaries("End")
            print(f"Game State is Now: {self.CurrentGameState}!")

            #Handle End of Turn events
            self.process_eot_effects()

            # Auto-progress through the standard TURN_END branch once
            # EOT effects (and any modals) are fully resolved.
            _continue_after_modals(lambda: self.goto_next_game_phase(caller="auto_progress"))

        elif self.CurrentGameState == InGameState.TURN_END: #If its Main Two
            #return
            #Advance Turns
            self.next_turn()

            # When auto-progress fires after EOT modals finish (async path),
            # kick off the AI opponent. The synchronous path (no EOT modals)
            # is handled by end_turn_button_click in card_game.py.
            if caller == "auto_progress" and self.game_mode == "ai" and self.WhosTurnIsIt == WhosTurn.OP_TURN:
                screen = getattr(self, 'screen_ref', None)
                if screen and hasattr(screen, '_ai_make_move'):
                    def _kickoff_ai_when_ready():
                        if self.modals.IsModalOpen or self._timed_effects_in_progress:
                            Clock.schedule_once(lambda dt: _kickoff_ai_when_ready(), 0.2)
                            return
                        if getattr(screen, 'ai_opponent', None) is None:
                            from ai_opponent import AIOpponent
                            screen.ai_opponent = AIOpponent(game_assets.card_db_path(), 'intermediate')
                        screen.game_context.ai_opponent = screen.ai_opponent
                        Clock.schedule_once(lambda dt: screen._ai_make_move(dt), 0.5)
                    Clock.schedule_once(lambda dt: _kickoff_ai_when_ready(), 0.5)

            #Set the State to the New Turn Start
            self.CurrentGameState = InGameState.TURN_START #go to Turn End
            self.log_game_event(f"{self.WhosTurnIsIt.value} started the turn.", phase=self.CurrentGameState.name)
            self.log_turn_hand_summaries("Start")
            print(f"New Turn! Game State is Now: {self.CurrentGameState}!")

            # In multiplayer, the new active player must run its own
            # process_sot_effects() + auto-progress locally.  After
            # next_turn() flipped WhosTurn, PLAYER_TURN means this
            # engine is now the active player and needs mana refill
            # and played_item reset.  OP_TURN means the opponent just
            # became active; they handle SOT on their own engine.
            if self.game_mode == "multiplayer":
                if self.WhosTurnIsIt == WhosTurn.PLAYER_TURN:
                    # If this is the counter_complete initiator, stop at
                    # TURN_START.  The snapshot (with counter_complete
                    # flag) must reach the opponent first; the opponent
                    # processes EOT locally and pushes back.  Only then
                    # can we auto-advance to MAIN_ONE.
                    screen = getattr(self, 'screen_ref', None)
                    if screen and getattr(screen, '_pending_counter_complete', False):
                        return
                    self.process_sot_effects()
                    def _mp_advance_after_sot():
                        if self.modals.IsModalOpen or self._timed_effects_in_progress:
                            Clock.schedule_once(lambda dt: _mp_advance_after_sot(), 0.1)
                            return
                        self.goto_next_game_phase(caller="auto_progress")
                    _mp_advance_after_sot()
                return

            #Handle Start Of Turn Events
            self.process_sot_effects()

            # Auto-progress once SOT effects (and modals) are done.
            # TURN_START branch will immediately draw and enter MAIN_ONE.
            # Only schedule if we're not already processing timed effects - the
            # _process_timed_effects chain will call _continue_after_modals itself
            # when all effects have been resolved, preventing double-progression.
            if not self._timed_effects_in_progress:
                _continue_after_modals(lambda: self.goto_next_game_phase(caller="auto_progress"))

    def _caller_may_advance(self, caller: str) -> bool:
        """
        Check whether the given caller is authorized to advance from the
        current phase and turn. Prevents the AI or stale auto-progress
        callbacks from advancing phases during the player's turn.

        Rules:
        - "player_button": Any phase on PLAYER_TURN, or COUNTER_OP on OP_TURN
        - "ai_action": Any phase on OP_TURN, or COUNTER_OP on PLAYER_TURN
        - "auto_progress": TURN_START, DRAW, TURN_END only (not interaction phases)
        - "network": Always allowed (server manages timing)
        - "unknown": Always allowed (backward compatible)
        """
        if caller in ("unknown", "network"):
            return True

        turn = self.WhosTurnIsIt
        phase = self.CurrentGameState

        if caller == "player_button":
            # Player can advance during their own turn (any phase).
            # Also allowed during COUNTER_OP on OP's turn (player's response window).
            if turn == WhosTurn.PLAYER_TURN:
                return True
            if phase == InGameState.COUNTER_OP and turn == WhosTurn.OP_TURN:
                return True
            return False

        if caller == "ai_action":
            # AI can advance during its own turn (any phase).
            # Also allowed during COUNTER_OP on player's turn (AI's response window).
            if turn == WhosTurn.OP_TURN:
                return True
            if phase == InGameState.COUNTER_OP and turn == WhosTurn.PLAYER_TURN:
                return True
            return False

        if caller == "auto_progress":
            # Auto-progress is only safe during transitional/non-interactive phases.
            # TURN_START → DRAW → MAIN_ONE (turn start chain)
            # TURN_END → next turn
            # Block during MAIN_ONE, MAIN_TWO, COUNTER_OP (require player/AI input).
            if phase in (InGameState.TURN_START, InGameState.DRAW, InGameState.TURN_END):
                return True
            return False

        return True  # unknown callers pass through

    def next_turn(self):
        """
        Advances the game to the next turn, 
        switching the active player (self.WhosTurnIsIt) 
        and incrementing the turn counter.
        """
        # Defense-in-depth: never flip turns after victory/surrender.
        if self.game_flow_stopped:
            return

        if (self.WhosTurnIsIt == WhosTurn.PLAYER_TURN):
            self.WhosTurnIsIt = WhosTurn.OP_TURN
        else:
            self.WhosTurnIsIt = WhosTurn.PLAYER_TURN
        
        self.CurrentTurn = self.CurrentTurn + 1 #increment the turn number
        # A new turn means a new counter context — don't reference last turn's plays.
        self._last_play_info = None
        self._last_play_card = None
        self.log_game_event(f"Turn passes to {self.WhosTurnIsIt.value}.", phase="TURN_END")

        # Journey countdown / unlock / re-arm runs on every turn flip. Timings are
        # in global CurrentTurn terms, so one hook serves both seats.
        self.journey.on_turn_start(self, self.CurrentTurn)

    def _offer_journey_reward(self, on_complete):
        """Present a claimed Journey's prize at the start of the claimer's turn.

        Returns True when the reward is being resolved (the caller must not run
        the turn-start chain itself), False when nothing is queued.

        Resolving here rather than at claim time is what makes the reward land on
        the right seat: the claimer is the active player now, and every reward
        helper resolves against ``get_active_player()``.
        """
        tracker = getattr(self, "journey", None)
        if tracker is None or not getattr(tracker, "enabled", False):
            return False

        active = self.get_active_player()
        key = journey_tracker.player_key(active)
        if not tracker.has_pending_reward(key):
            return False

        offers = tracker.take_pending_reward(self, key)
        if not offers:
            return False

        # Lazy import: this module sits at the bottom of the effects import chain.
        from game.effects import journey_reward_effects

        if journey_reward_effects.is_ai_controlled(self, active):
            choice = tracker.bot_reward_choice(key, offers)
            tracker.record_reward(self, key, choice)
            journey_reward_effects.resolve_journey_reward(
                self, active, choice, on_complete=on_complete,
            )
            return True

        labels = {}
        options = []
        for reward_id in offers:
            text = journey_loader.text_of_reward(reward_id) or reward_id
            if text in labels:
                text = f"{text} ({reward_id})"
            labels[text] = reward_id
            options.append(text)

        def _resolve(reward_id):
            tracker.record_reward(self, key, reward_id)
            journey_reward_effects.resolve_journey_reward(
                self, active, reward_id, on_complete=on_complete,
            )

        def _on_choice(choice):
            _resolve(labels.get(choice, offers[0]))

        def _on_dismiss():
            # Never forfeit a prize to a dismissed modal: take the first offer.
            _resolve(offers[0])

        self.modals.prompt_modal_choice(
            message="You claimed the Journey! Choose your prize:",
            options=options,
            callback=_on_choice,
            dismissal_callback=_on_dismiss,
            may_Choice=True,
            target_player=active,
        )
        return True

    def context_cleanup_loop(self):
        """ This function occurs every 1 second of gameplay.
            ✔ Silence cleanup
            ✔ Resetting temporary flags
            ✔ Clearing expired UI markers
            ✔ Cleaning orphaned references
            ✔ Removing cards from tracking lists if they moved
            ✔ Fixing inconsistent states caused by async UI
            These are “state‑based actions,” not “gameplay events.”
        """
        #lets check our silenced_cards list and make sure theres none in there that aren't on the FIELD.
        self.silence_cleanup()
        #and that no card is still listed as Frozen after it thawed or left HAND.
        self.freeze_cleanup()

        return

### NETWORK ACTION/EVENT + SNAPSHOT FUNCTIONS

    def _enum_name_or_default(self, value, default_name):
        if hasattr(value, "name"):
            return value.name
        return default_name

    def _serialize_card(self, card):
        owner_name = getattr(getattr(card, "owner", None), "name", None)
        silence_origin_id = None
        if getattr(card, "silence_originator", None) is not None:
            silence_origin_id = getattr(card.silence_originator, "card_ingame_identifier", None)
        freeze_origin_id = None
        if getattr(card, "freeze_originator", None) is not None:
            freeze_origin_id = getattr(card.freeze_originator, "card_ingame_identifier", None)
        # NOTE: owner_id (absolute player uuid) is NOT computed here because
        # GameContext is engine-only and has no multiplayer seat context.
        # Callers (GameInstance.get_mulligan_hand_data, modal_dispatcher,
        # notification manager) post-process this dict to inject owner_id
        # before sending across the wire. This keeps _serialize_card pure.
        return {
            "card_ingame_identifier": card.card_ingame_identifier,
            "card_number": int(getattr(card, "card_number", 0)),
            "set_identifier": getattr(card, "set_identifier", "") or "SET1",
            "name": card.name,
            "card_type": self._enum_name_or_default(card.card_type, "ACTION"),
            "sub_type": getattr(card, "sub_type", "") or "",
            "current_state": self._enum_name_or_default(card.current_state, "DECK"),
            "owner": owner_name,
            "is_silenced": bool(getattr(card, "is_silenced", False)),
            "silence_timer": int(getattr(card, "silence_timer", 0)),
            "silence_originator_id": silence_origin_id,
            "is_dream_created": bool(getattr(card, "is_dream_created", False)),
            "is_frozen": bool(getattr(card, "is_frozen", False)),
            "freeze_value": int(getattr(card, "freeze_value", 0) or 0),
            "freeze_originator_id": freeze_origin_id,
        }

    def _serialize_player(self, player):
        deck_obj = getattr(player, "deck", None)
        cards = getattr(deck_obj, "cards", []) if deck_obj is not None else []
        return {
            "name": player.name,
            "mana": dict(getattr(player, "mana", {})),
            "mana_pool": dict(getattr(player, "mana_pool", {})),
            "deck_name": getattr(deck_obj, "deck_name", ""),
            "deck_id": getattr(deck_obj, "deck_id", ""),
            # Deck Power: the deck's own <deck_fx> plus the per-player latch, so a
            # rebuilt deck keeps its power and both clients agree on availability.
            "deck_fx": getattr(deck_obj, "deck_fx", "") or "",
            "deck_power": getattr(player, "deck_power", "") or "",
            "deck_power_used_this_round": bool(
                getattr(player, "deck_power_used_this_round", False)
            ),
            # SET2 per-player state (Spark Counter, Surge trackers, girl credit,
            # effect lock) must ride every snapshot so both clients agree.
            "spark_counter": int(getattr(player, "spark_counter", 0)),
            "temp_mana_gained_this_turn": int(getattr(player, "temp_mana_gained_this_turn", 0)),
            "temp_mana_spent_this_turn": int(getattr(player, "temp_mana_spent_this_turn", 0)),
            "temporary_girl_credit": int(getattr(player, "temporary_girl_credit", 0)),
            "effect_lock_remaining": int(getattr(player, "effect_lock_remaining", 0)),
            # SET3 Freeze: the opponent-facing view is a COUNT, not identities.
            "frozen_hand_count": self.frozen_hand_count(player),
            "cards": [self._serialize_card(c) for c in cards],
        }

    def _serialize_effect_queue_for_display(self):
        """Return a safe, UI-only description of both effect queues.

        Effect functions and live Card/Player references are intentionally not
        serialized.  The receiver uses these records only to render the queue;
        it never reconstructs executable ``CardEffect`` instances from them.
        """
        display_queue = []
        for trigger_name, queue in (("SOT", self.sot_effects), ("EOT", self.eot_effects)):
            for effect in queue:
                card = getattr(effect, "card", None)
                display_queue.append({
                    "card_id": getattr(effect, "card_id", None),
                    "card_number": int(getattr(card, "card_number", 0) or 0),
                    "card_name": getattr(card, "name", ""),
                    "name": getattr(effect, "name", "Effect"),
                    "trigger": trigger_name,
                    "owner": getattr(getattr(effect, "player", None), "name", ""),
                    "silenced": bool(getattr(card, "is_silenced", False)),
                })
        return display_queue

    def apply_display_effect_snapshot(self, effect_queue):
        """Store a sanitized, non-executable queue received from multiplayer."""
        if not isinstance(effect_queue, list):
            return
        sanitized = []
        for entry in effect_queue:
            if not isinstance(entry, dict):
                continue
            try:
                card_number = int(entry.get("card_number", 0) or 0)
            except (TypeError, ValueError):
                card_number = 0
            sanitized.append({
                "card_id": entry.get("card_id"),
                "card_number": card_number,
                "card_name": str(entry.get("card_name", "")),
                "name": str(entry.get("name", "Effect")),
                "trigger": str(entry.get("trigger", "")),
                "owner": str(entry.get("owner", "")),
                "silenced": bool(entry.get("silenced", False)),
            })
        self.display_effect_queue = sanitized

    def to_snapshot(self):
        snapshot = {
            "turn_number": int(self.CurrentTurn),
            "turn_owner": self._enum_name_or_default(self.WhosTurnIsIt, "PLAYER_TURN"),
            "game_state": self._enum_name_or_default(self.CurrentGameState, "PRE_GAME"),
            "main_2_check": bool(self.main_2_check),
            "game_mode": self.game_mode,
            "victory_winner": self.victory_winner,
            "game_flow_stopped": bool(self.game_flow_stopped),
            "players": {
                "USER": self._serialize_player(self.current_player),
                "OP": self._serialize_player(self.opposing_player),
            },
            "sot_effects": [getattr(effect, "card_id", None) for effect in self.sot_effects],
            "eot_effects": [getattr(effect, "card_id", None) for effect in self.eot_effects],
            "effect_queue": self._serialize_effect_queue_for_display(),
            "effect_resolution_pending": bool(self.effect_resolution_pending),
            "silenced_cards": [c.card_ingame_identifier for c in self.silenced_cards if c is not None],
            "frozen_cards": [c.card_ingame_identifier for c in self.frozen_cards if c is not None],
            "game_log": self.game_logger.to_serializable(),
            "journey": self.journey.to_state(),
        }
        return snapshot

    def _card_type_from_name(self, card_type_name):
        if card_type_name in CardType.__members__:
            return CardType[card_type_name]
        return CardType.ACTION

    def _state_from_name(self, state_name):
        if state_name in CurrentState.__members__:
            return CurrentState[state_name]
        return CurrentState.DECK

    def _build_card_from_snapshot(self, card_data, owner_obj):
        card_number = int(card_data.get("card_number", 0))
        set_id = card_data.get("set_identifier", "") or "SET1"
        template = None
        if self.card_db_dictionary:
            template = self.card_db_dictionary.get(card_number)
        # Set-aware lookup: prefer the exact (set, number) template so a SET2
        # card never inherits SET1's card data/effects via the flat dict.
        set_index = getattr(self, "card_db_by_set", None)
        if set_index is not None:
            template = set_index.get((set_id, card_number)) or template
        if template is not None:
            card = template.clone(quantity=1)
            card.card_ingame_identifier = card_data.get("card_ingame_identifier", card.card_ingame_identifier)
        else:
            card = Card(
                name=card_data.get("name", f"Card {card_number}"),
                card_number=card_number,
                card_type=card_data.get("card_type", "ACTION"),
                current_state=card_data.get("current_state", "DECK"),
                card_ingame_identifier=card_data.get("card_ingame_identifier"),
                set_identifier=set_id,
            )
        card.set_identifier = set_id
        card.owner = owner_obj
        card.card_type = self._card_type_from_name(card_data.get("card_type", "ACTION"))
        card.sub_type = "".join(ch for ch in str(card_data.get("sub_type", "") or "").upper() if ch.isalnum())
        card.current_state = self._state_from_name(card_data.get("current_state", "DECK"))
        card.is_silenced = bool(card_data.get("is_silenced", False))
        card.silence_timer = int(card_data.get("silence_timer", 0))
        card.is_dream_created = bool(card_data.get("is_dream_created", False))
        card.is_frozen = bool(card_data.get("is_frozen", False))
        card.freeze_value = int(card_data.get("freeze_value", 0) or 0)
        freeze_origin_id = card_data.get("freeze_originator_id")
        card.freeze_originator = (
            self.get_card_by_ingame_identifier(freeze_origin_id)
            if freeze_origin_id else None
        )
        # Freeze is hand-only: a declared freeze on a card that is not in HAND
        # is stale (it left the hand), so drop it rather than resurrect an
        # unplayable ghost.
        if card.is_frozen and card.current_state != CurrentState.HAND:
            card.thaw_freeze()
        return card

    def _apply_player_snapshot(self, player, player_data):
        player.mana = dict(player_data.get("mana", player.mana))
        player.mana_pool = dict(player_data.get("mana_pool", player.mana_pool))
        # SET2 per-player state rides the snapshot so both clients agree.
        player.spark_counter = int(player_data.get("spark_counter", getattr(player, "spark_counter", 0)))
        player.temp_mana_gained_this_turn = int(player_data.get("temp_mana_gained_this_turn", getattr(player, "temp_mana_gained_this_turn", 0)))
        player.temp_mana_spent_this_turn = int(player_data.get("temp_mana_spent_this_turn", getattr(player, "temp_mana_spent_this_turn", 0)))
        player.temporary_girl_credit = int(player_data.get("temporary_girl_credit", getattr(player, "temporary_girl_credit", 0)))
        player.effect_lock_remaining = int(player_data.get("effect_lock_remaining", getattr(player, "effect_lock_remaining", 0)))

        # Deck Power: the snapshot's value wins when present; otherwise keep the
        # power already resolved from this client's local deck XML (the opponent's
        # XML only exists server-side).
        existing = getattr(player, "deck", None)
        rebuilt_deck = InGameDeck()
        rebuilt_deck.deck_name = player_data.get("deck_name", "")
        rebuilt_deck.deck_id = player_data.get("deck_id", "")
        rebuilt_deck.deck_fx = deck_power_loader.resolve_power(
            player_data.get("deck_fx") or getattr(existing, "deck_fx", None)
        )
        rebuilt_deck.deck_owner = player
        rebuilt_deck.cards = []
        for card_data in player_data.get("cards", []):
            rebuilt_deck.cards.append(self._build_card_from_snapshot(card_data, player))
        player.deck = rebuilt_deck

        player.deck_power = deck_power_loader.resolve_power(
            player_data.get("deck_power") or rebuilt_deck.deck_fx
        )
        player.deck_power_used_this_round = bool(
            player_data.get(
                "deck_power_used_this_round",
                getattr(player, "deck_power_used_this_round", False),
            )
        )

    def apply_snapshot(self, snapshot, apply_local=True):
        """Apply a full snapshot to this GameContext.

        In the relay multiplayer model, apply_local=False so the local
        player's deck (current_player) is never overwritten by the
        opponent's stale view of it. Only the opponent's data and
        global game state are applied.
        """
        players = snapshot.get("players", {})
        if apply_local and "USER" in players:
            self._apply_player_snapshot(self.current_player, players["USER"])
        if "OP" in players:
            self._apply_player_snapshot(self.opposing_player, players["OP"])

        self.CurrentTurn = int(snapshot.get("turn_number", self.CurrentTurn))
        turn_owner_name = snapshot.get("turn_owner", "PLAYER_TURN")
        if turn_owner_name in WhosTurn.__members__:
            self.WhosTurnIsIt = WhosTurn[turn_owner_name]
        game_state_name = snapshot.get("game_state", "PRE_GAME")
        if game_state_name in InGameState.__members__:
            self.CurrentGameState = InGameState[game_state_name]

        self.main_2_check = bool(snapshot.get("main_2_check", False))
        self.game_mode = snapshot.get("game_mode", self.game_mode)
        self.victory_winner = snapshot.get("victory_winner")
        # A snapshot that declares a winner (or carries the stopped flag) halts
        # the local state machine too, so no further phases/SOT/EOT fire.
        self.game_flow_stopped = bool(
            snapshot.get("game_flow_stopped", False)
            or self.victory_winner is not None
        )

        journey_state = snapshot.get("journey")
        if isinstance(journey_state, dict):
            self.journey.apply_state(journey_state)

        if "effect_queue" in snapshot:
            self.apply_display_effect_snapshot(snapshot.get("effect_queue"))
        if "effect_resolution_pending" in snapshot:
            self.effect_resolution_pending = bool(snapshot.get("effect_resolution_pending"))

        # Silence state is carried per-card (is_silenced / silence_timer /
        # silence_originator_id) and in the silenced_cards id list.  Sync the
        # flags onto the LIVE deck cards regardless of apply_local: the deck
        # rebuild (apply_local=True) already copies them for rebuilt cards,
        # but a preserved deck (apply_local=False) would otherwise never
        # learn about an opponent-applied silence, and the SOT/EOT gates read
        # card.is_silenced directly.  The sender's per-card payload is
        # therefore authoritative for silence state on BOTH decks (including
        # the preserved one) — this is intentional convergence: silences the
        # sender expired/removed propagate back to us, with the inherent
        # staleness window of any in-flight snapshot.  Rebuild the tracking
        # list from the flags so silence timers still decrement.
        card_data_by_id = {}
        players_dict = players or {}
        for _player_key in ("USER", "OP"):
            _pdata = players_dict.get(_player_key) or {}
            for _cdata in _pdata.get("cards", []) or []:
                _cid = _cdata.get("card_ingame_identifier")
                if _cid:
                    card_data_by_id[_cid] = _cdata

        # Defensive fallback: the explicit silenced_cards id list is
        # authoritative even if a (partial) snapshot omits a card's per-card
        # payload entry — never drop a silence the sender declared.
        silenced_ids = set(snapshot.get("silenced_cards", []) or [])

        for card in self.get_all_cards():
            data = card_data_by_id.get(card.card_ingame_identifier)
            if data is not None:
                card.is_silenced = bool(data.get("is_silenced", False))
                card.silence_timer = int(data.get("silence_timer", 0) or 0)
                origin_id = data.get("silence_originator_id")
                if origin_id:
                    card.silence_originator = self.get_card_by_ingame_identifier(origin_id)
                else:
                    card.silence_originator = None
            elif card.card_ingame_identifier in silenced_ids:
                card.is_silenced = True

        self.silenced_cards = [
            card for card in self.get_all_cards() if card.is_silenced
        ]

        # Freeze (SET3) rides the same wires as Silence: the per-card fields are
        # authoritative for BOTH decks (so an opponent-applied Freeze reaches
        # the preserved local deck too), with the explicit frozen_cards id list
        # as the fallback for partial payloads.
        frozen_ids = set(snapshot.get("frozen_cards", []) or [])
        for card in self.get_all_cards():
            data = card_data_by_id.get(card.card_ingame_identifier)
            if data is not None:
                card.is_frozen = bool(data.get("is_frozen", False))
                card.freeze_value = int(data.get("freeze_value", 0) or 0)
                origin_id = data.get("freeze_originator_id")
                card.freeze_originator = (
                    self.get_card_by_ingame_identifier(origin_id)
                    if origin_id else None
                )
            elif card.card_ingame_identifier in frozen_ids:
                card.is_frozen = True
                card.freeze_value = max(1, int(card.freeze_value or 0))
            if card.is_frozen and card.current_state != CurrentState.HAND:
                card.thaw_freeze()
        self.sync_frozen_cards()

        # The deck rebuild above creates NEW card instances, but queued
        # SOT/EOT effects still reference the pre-rebuild objects, so gates
        # reading card.is_silenced / current_state would see stale state.
        self._rebind_effect_queue_cards()

        # Restore game log entries from the server so the client can see
        # the full action history when pressing L.
        log_entries = snapshot.get("game_log")
        if log_entries is not None:
            self.game_logger.load_from_serializable(log_entries)

    def _rebind_effect_queue_cards(self):
        """Re-point queued SOT/EOT effects at the live (post-snapshot) cards.

        The snapshot deck rebuild creates new Card objects while
        CardEffect.card still holds the pre-rebuild instance, so the SOT/EOT
        silence and field-state gates would read stale data.  Look up the
        live card by its stable in-game identifier (preserved by
        _build_card_from_snapshot) and rebind the effect reference.
        """
        for effect in list(self.sot_effects) + list(self.eot_effects):
            live = self.get_card_by_ingame_identifier(
                getattr(effect, "card_id", "") or ""
            )
            if live is not None:
                effect.card = live

    def get_all_cards(self):
        cards = []
        for player in (self.current_player, self.opposing_player):
            deck_obj = getattr(player, "deck", None)
            if deck_obj and getattr(deck_obj, "cards", None):
                cards.extend(deck_obj.cards)
        return cards

    def get_card_by_ingame_identifier(self, ingame_identifier):
        if not ingame_identifier:
            return None
        for card in self.get_all_cards():
            if str(card.card_ingame_identifier) == str(ingame_identifier):
                return card
        return None

    def _resolve_action_actor(self, actor_name):
        if actor_name == "USER":
            return self.current_player
        if actor_name == "OP":
            return self.opposing_player
        return None

    def apply_action(self, action, actor_name=None):
        action_type = action.get("type")
        actor_obj = self._resolve_action_actor(actor_name)
        if action_type == "play_card":
            card = self.get_card_by_ingame_identifier(action.get("card_id"))
            if card is None:
                return {"ok": False, "error": "card_not_found"}
            if actor_obj is not None and card.owner is not actor_obj:
                return {"ok": False, "error": "card_owner_mismatch"}
            ok = bool(self.play_card(card))
            result = {"ok": ok}
            if not ok:
                result["error"] = "illegal_play"
            return result

        if action_type == "activate_card":
            card = self.get_card_by_ingame_identifier(action.get("card_id"))
            if card is None:
                return {"ok": False, "error": "card_not_found"}
            if actor_obj is not None and card.owner is not actor_obj:
                return {"ok": False, "error": "card_owner_mismatch"}
            ok = bool(self.activate_card(card))
            result = {"ok": ok}
            if not ok:
                result["error"] = "illegal_activation"
            return result

        if action_type == "use_deck_power":
            # Deck Powers are activated abilities, not cards, so there is no
            # card_id to resolve. The engine's own gate still applies (acting
            # player, Action window, once per round, affordability), so passing
            # the resolved actor can only ever refuse an illegal activation.
            ok = bool(self.use_deck_power(player=actor_obj))
            result = {"ok": ok}
            if not ok:
                result["error"] = "illegal_deck_power"
            return result

        if action_type == "end_phase":
            self.goto_next_game_phase(caller="network")
            return {"ok": True}

        if action_type == "concede":
            winner = "OP" if actor_name == "USER" else "USER"
            self.victory_winner = winner
            self.stop_game_flow()
            return {"ok": True}

        return {"ok": False, "error": "unsupported_action"}

    def apply_events(self, events):
        if not isinstance(events, list):
            return
        for event in events:
            event_type = event.get("type")
            if event_type == "snapshot":
                self.apply_snapshot(event.get("snapshot", {}))
            elif event_type == "state_delta":
                snapshot = event.get("snapshot")
                if snapshot:
                    self.apply_snapshot(snapshot)



    def play_card(self, card_in_question):
        """
        Attempt to play a card from HAND.

        Rules:
        - Only cards in HAND may be played via this function.
        - The player who currently has priority is returned by get_active_player().
        - If the card's owner is the active player, they may play only in MAIN_ONE or MAIN_TWO.
        - If the card's owner is the inactive player, they may play ACTION cards during COUNTER_OP.
        When the inactive player successfully plays during COUNTER_OP, self.main_2_check is set True
        (state transition handled elsewhere).
        - Async callbacks and zone updates are preserved.
        """

        # Resolve owner by who owns the card.
        owner = card_in_question.owner
        """if card_in_question in self.current_player.deck.get_cards_in_state(CurrentState.HAND):
            owner = self.current_player
        elif card_in_question in self.opposing_player.deck.get_cards_in_state(CurrentState.HAND):
            owner = self.opposing_player"""

        if owner is None:
            debug("[DEBUG] Invalid card: The card does not belong to any player's HAND.")
            self.modals.show_text_popup_no_border("Where'd you find that?")
            return False

        # Ensure the card is being played from HAND only
        if card_in_question.current_state != CurrentState.HAND:
            debug(f"[DEBUG] Card {card_in_question.name} is not in HAND (state={card_in_question.current_state}).")
            self.modals.show_text_popup_no_border("You can only play cards from your hand.")
            return False

        # FREEZE (SET3): a Frozen card cannot be played. This is the
        # authoritative gate - the human UI, the MP action handler and the AI
        # sim all funnel through play_card, so none of them can bypass it.
        if getattr(card_in_question, "is_frozen", False):
            debug(f"[DEBUG] {card_in_question.name} is Frozen (value={card_in_question.freeze_value}) and cannot be played.")
            self.modals.show_text_popup_no_border(
                f"{card_in_question.name} is Frozen! ({int(card_in_question.freeze_value or 0)} Freeze left)"
            )
            return False

        active = self.get_active_player()
        inactive = self.get_inactive_player()

        # ---------- Owner is the active player ----------
        if owner is active:
            # Active player can play normally during MAIN phases.
            # During COUNTER_OP, only ACTION cards are legal from hand.
            if self.CurrentGameState in (InGameState.MAIN_ONE, InGameState.MAIN_TWO):
                pass
            elif self.CurrentGameState == InGameState.COUNTER_OP and card_in_question.card_type == CardType.ACTION:
                pass
            else:
                debug(f"[DEBUG] Active player cannot play {card_in_question.name} in phase {self.CurrentGameState}.")
                self.modals.show_text_popup_no_border("Now's Not the Time for That.")
                return False

            debug(f"[DEBUG] Attempting to play {card_in_question.name} for {owner.name} (active player).")
            mana_before = owner.mana_pool.copy()

            def after_play(success):
                if not success:
                    debug("[DEBUG] Not enough resources to play the card.")
                    self.log_game_event(f"Failed to play {card_in_question.name}.", actor=owner.name, phase=self.CurrentGameState.name)
                    self.modals.show_text_popup_no_border("Not Enough Mana.")
                    return False #get outta here and return False.

                # Immediately exile so it can't be chosen while resolving
                card_in_question.current_state = CurrentState.EXILE

                # Spark Counter (SET2): +1 for every card played, before the
                # enter-effect dispatch runs so "Spark N after playing this"
                # thresholds see this play's increment.
                owner.spark_counter += 1

                # FREEZE (SET3): this non-Item play ticks the owner's other
                # Frozen non-Items. Done before the card's own effect resolves,
                # so a Freeze cast by the card lands on a fresh clock.
                self.apply_nonitem_play_freeze_tick(owner, card_in_question)

                # After effect resolves, move card to correct zone
                def _update_zone():
                    if card_in_question.card_type in (CardType.ACTION, CardType.ITEM):
                        card_in_question.current_state = CurrentState.USED
                        # Particle burst on resolve
                        ct = "ACTION" if card_in_question.card_type == CardType.ACTION else "ITEM"
                        spawn_card_resolve_burst(ct)
                    else:
                        if not card_in_question.current_state == CurrentState.USED:
                            debug(f"[DEBUG] _update_zone: Setting {card_in_question.name} (id={card_in_question.card_ingame_identifier}) to FIELD state. Current deck count: {len(owner.deck.cards)}")
                            card_in_question.current_state = CurrentState.FIELD
                            debug(f"[DEBUG] _update_zone: Card state set. Deck count after: {len(owner.deck.cards)}")
                            # Play landing SFX depending on card type
                            if card_in_question.card_type == CardType.HEROINE:
                                SfxManager.play("heroine_landing")
                                heroine_count = sum(
                                    1 for c in owner.deck.get_cards_in_state(CurrentState.FIELD)
                                    if c is not card_in_question and c.card_type == CardType.HEROINE
                                )
                                spawn_card_resolve_burst(
                                    "HEROINE",
                                    pos=(Window.width / 2, Window.height * 0.55),
                                    heroine_count=heroine_count,
                                )
                            elif card_in_question.card_type == CardType.CHARM:
                                SfxManager.play("charm_landing")
                                spawn_card_resolve_burst("CHARM")
                            elif card_in_question.card_type == CardType.EVENT:
                                SfxManager.play("event_landing")
                                spawn_card_resolve_burst("EVENT")

                    # Tally anything that just landed in a Used pile on this play.
                    self.journey.sync_used_piles(self)

                dispatcher.process_card_logic(card=card_in_question, ctx=self, on_complete=_update_zone)
                mana_spent = []
                for color, before_amount in mana_before.items():
                    spent = before_amount - owner.mana_pool.get(color, 0)
                    if spent > 0:
                        mana_spent.append(f"{spent} {color}")
                mana_text = f" Spent {', '.join(mana_spent)}." if mana_spent else ""
                if self.CurrentGameState == InGameState.COUNTER_OP:
                    # The responder is "active" during COUNTER_OP, but the play
                    # is still a counter — say what it is responding to.
                    ref = self._last_play_reference()
                    resp = f" in response to {ref}" if ref else " in response"
                    self.log_game_event(
                        f"{owner.name} played {card_in_question.name}{resp}.{mana_text}",
                        actor=owner.name,
                        phase=self.CurrentGameState.name,
                    )
                else:
                    self.log_game_event(
                        f"{owner.name} played {card_in_question.name}.{mana_text}",
                        actor=owner.name,
                        phase=self.CurrentGameState.name,
                    )
                self._last_play_info = (owner.name, card_in_question.name)
                self._last_play_card = card_in_question
                debug(f"[DEBUG] Successfully played {card_in_question.name} (active player).")
                self.quest_tracker.on_card_played(card_in_question, owner.name)
                self.journey.on_card_played(self, card_in_question, owner)
                return True

            owner.play_card(card_in_question, on_complete=after_play)
            return True  # actual result handled asynchronously

        # ---------- Owner is the inactive player ----------
        if owner is inactive:
            # Only allow inactive player to play ACTION during active player's COUNTER_OP
            if self.CurrentGameState == InGameState.COUNTER_OP and card_in_question.card_type == CardType.ACTION:
                debug(f"[DEBUG] Inactive player attempting to play {card_in_question.name} during COUNTER_OP.")
                mana_before = owner.mana_pool.copy()

                def after_play(success):
                    if not success:
                        debug("[DEBUG] Inactive player failed to play card (insufficient resources).")
                        self.log_game_event(f"Failed to play {card_in_question.name} in response.", actor=owner.name, phase=self.CurrentGameState.name)
                        self.modals.show_text_popup_no_border("Not Enough Mana.")
                        return False

                    # Immediately exile so it can't be chosen while resolving
                    card_in_question.current_state = CurrentState.EXILE

                    # Spark Counter (SET2): COUNTER_OP plays also increment.
                    owner.spark_counter += 1

                    # FREEZE (SET3): interrupt plays are plays too, so they tick
                    # the responding player's Frozen non-Items.
                    self.apply_nonitem_play_freeze_tick(owner, card_in_question)

                    # After effect resolves, move card to correct zone
                    def _update_zone():
                        if card_in_question.card_type in (CardType.ACTION, CardType.ITEM):
                            card_in_question.current_state = CurrentState.USED
                        else:
                            card_in_question.current_state = CurrentState.FIELD

                        # Tally anything that just landed in a Used pile.
                        self.journey.sync_used_piles(self)

                    dispatcher.process_card_logic(card=card_in_question, ctx=self, on_complete=_update_zone)
                    mana_spent = []
                    for color, before_amount in mana_before.items():
                        spent = before_amount - owner.mana_pool.get(color, 0)
                        if spent > 0:
                            mana_spent.append(f"{spent} {color}")
                    mana_text = f" Spent {', '.join(mana_spent)}." if mana_spent else ""
                    ref = self._last_play_reference()
                    resp = f" in response to {ref}" if ref else " in response"
                    self.log_game_event(
                        f"{owner.name} played {card_in_question.name}{resp}.{mana_text}",
                        actor=owner.name,
                        phase=self.CurrentGameState.name,
                    )
                    self._last_play_info = (owner.name, card_in_question.name)
                    self._last_play_card = card_in_question

                    # Signal to main flow that a COUNTER_OP response occurred
                    debug(f"[DEBUG] Inactive player successfully played {card_in_question.name} during COUNTER_OP.")
                    self.quest_tracker.on_card_played(card_in_question, owner.name)
                    self.journey.on_card_played(self, card_in_question, owner)
                    self.main_2_check = True
                    return True

                owner.play_card(card_in_question, on_complete=after_play)
                return True

            # Otherwise, disallow
            debug(f"[DEBUG] Inactive player cannot play {card_in_question.name} during phase {self.CurrentGameState}.")
            self.modals.show_text_popup_no_border("You can't play that right now.")
            return False

        # Fallback: should not reach here, but keep safe behavior
        debug("[DEBUG] play_card reached unexpected branch.")
        self.modals.show_text_popup_no_border("Now's Not the Time for That.")
        return False

    def activate_card(self, card_in_question):
        """
        Attempt to activate a card that is already on the FIELD.

        Rules:
        - Only cards in FIELD may be activated via this function.
        - The player who currently has priority is returned by get_active_player().
        - By default, only the active player may activate cards during MAIN_ONE or MAIN_TWO.
        (If a card explicitly allows activation at other times, that card's logic should
        handle timing exceptions inside the dispatcher.)
        - This function does NOT call owner.play_card; the card is assumed to already be on the FIELD.
        - Activation resolution uses dispatcher.process_activation_logic(...) and moves the card
        to EXILE while resolving to prevent re-selection. After resolution the card is moved
        to the appropriate post-activation zone (usually USED).
        - Async callbacks and zone updates are preserved.
        """

        # Resolve owner by checking each player's FIELD
        owner = None
        if card_in_question in self.current_player.deck.get_cards_in_state(CurrentState.FIELD):
            owner = self.current_player
        elif card_in_question in self.opposing_player.deck.get_cards_in_state(CurrentState.FIELD):
            owner = self.opposing_player

        if owner is None:
            debug("[DEBUG] Invalid card: The card does not belong to any player's FIELD.")
            self.modals.show_text_popup_no_border("That card isn't on the field.")
            return False

        # Ensure the card is on the FIELD only
        if card_in_question.current_state != CurrentState.FIELD:
            debug(f"[DEBUG] Card {card_in_question.name} is not in FIELD (state={card_in_question.current_state}).")
            self.modals.show_text_popup_no_border("You can only activate cards that are on the field.")
            return False

        # Silenced cards cannot be activated. This is the authoritative guard:
        # every activation path funnels through here (the human UI, the MP
        # network action handler, and the AI/sim charm loops). `is_silenced` is
        # cleared by the silence timer, which decrements at each turn start, so
        # activation is restored exactly when the silence expires.
        if getattr(card_in_question, "is_silenced", False):
            debug(f"[DEBUG] {card_in_question.name} is silenced and cannot be activated.")
            self.modals.show_text_popup_no_border(f"{card_in_question.name} is Silenced!")
            return False

        active = self.get_active_player()
        inactive = self.get_inactive_player()

        # ---------- Owner is the active player ----------
        if owner is active:
            # Only allow active player to activate during MAIN phases by default
            if self.CurrentGameState not in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
                debug(f"[DEBUG] Active player cannot activate {card_in_question.name} in phase {self.CurrentGameState}.")
                self.modals.show_text_popup_no_border("Now's Not the Time for That.")
                return False

            debug(f"[DEBUG] Attempting to activate {card_in_question.name} for {owner.name} (active player).")
            self.log_game_event(
                f"Activated {card_in_question.name}.",
                actor=owner.name,
                phase=self.CurrentGameState.name,
            )

            # Immediately exile so it can't be chosen while resolving
            card_in_question.current_state = CurrentState.EXILE

            # After effect resolves, move card to correct zone (CHARMs typically go to USED)
            def _update_zone():
                if card_in_question.card_type in (CardType.ACTION, CardType.ITEM):
                    card_in_question.current_state = CurrentState.USED
                else:
                    # CHARMs and most activatable permanents become USED after activation
                    card_in_question.current_state = CurrentState.USED
                # Reset AI flag
                if hasattr(self, 'ai_activating'):
                    self.ai_activating = False
                # An activated Charm (or permanent) just went to Used: count it.
                self.journey.sync_used_piles(self)

            # Set AI flag for activation only if AI controls this turn
            # Multiplayer must never flip ai_activating -- the engine is driving
            # real card effects on a remote seat, not bots auto-activating cards.
            # Use getattr(..., "human") so a missing/None game_mode falls back
            # to the documented default -- never accidentally treats None or
            # case-mismatched strings as MP-active.
            _mp_active = (getattr(self, "game_mode", "human") == "multiplayer")
            ai_card_activation = (
                self.WhosTurnIsIt.name == "OP_TURN"
                and not _mp_active
            )
            if ai_card_activation:
                self.ai_activating = True

            # Effect-lock (SET2 Security Keycard): activations count as effects.
            # While the owner has a lock remaining, the activation is skipped
            # instead of resolving (consumed on skip).
            if getattr(owner, "effect_lock_remaining", 0) > 0:
                debug(f"[DEBUG] {owner.name} activation locked (Security Keycard). Skipping.")
                owner.effect_lock_remaining = 0
                card_in_question.current_state = CurrentState.FIELD
                self.modals.show_text_popup_no_border(f"{card_in_question.name} Effect Locked! Skipped.")
                return True

            # Call the activation dispatcher (async style)
            try:
                dispatcher.process_activation_logic(card=card_in_question, ctx=self, on_complete=_update_zone)
                debug(f"[DEBUG] Activation dispatched for {card_in_question.name} (active player).")
                return True
            finally:
                if ai_card_activation:
                    self.ai_activating = False

        # ---------- Owner is the inactive player ----------
        if owner is inactive:
            # By default, disallow inactive player activations (unless card logic permits it)
            # If you want to allow certain activations during COUNTER_OP, the card's dispatcher
            # should check timing and either allow or reject the activation.
            debug(f"[DEBUG] Inactive player attempted to activate {card_in_question.name} during phase {self.CurrentGameState}.")
            self.modals.show_text_popup_no_border("You can't activate that right now.")
            return False

        # Fallback: should not reach here, but keep safe behavior
        debug("[DEBUG] activate_card reached unexpected branch.")
        self.modals.show_text_popup_no_border("Now's Not the Time for That.")
        return False

    def play_from_zone_without_cost(self, card_in_question, fromZone):
        """
        Play a card immediately via the dispatcher without performing player cost checks.
        - `fromZone` may be a `CurrentState` or a string name of the state.
        - Confirms the card is in the stated zone
          and moves cards to their designated zone after processing via `_update_Zone`.
        Returns True on dispatch, False on validation failure.
        """
        # Normalize fromZone if provided as a string
        if isinstance(fromZone, str):
            try:
                fromZone = CurrentState[fromZone.upper()]
            except Exception:
                pass

        # Confirm the card is actually in the requested zone
        if card_in_question.current_state != fromZone:
            debug(f"[DEBUG] Card {card_in_question.name} not in expected zone {fromZone}. (actual: {card_in_question.current_state})")
            try:
                self.modals.show_text_popup_no_border("Card not in that zone.")
            except Exception:
                pass
            return False

        # Completion helper: move ACTION/ITEM to USED after the effect resolves
        def _update_Zone():
            if card_in_question.card_type == CardType.ACTION or card_in_question.card_type == CardType.ITEM:
                card_in_question.current_state = CurrentState.USED
            elif card_in_question.card_type == CardType.HEROINE or card_in_question.card_type == CardType.EVENT or card_in_question.card_type == CardType.CHARM:
                 card_in_question.current_state = CurrentState.FIELD

            # Tally anything that just landed in a Used pile.
            self.journey.sync_used_piles(self)

        #immediately make the card exiled so it can't be chosen among options.
        card_in_question.current_state = CurrentState.EXILE

        # Spark Counter (SET2): tutored/recalled cards played immediately also
        # count as a play (user decision #4) — increment before dispatch.
        owner = card_in_question.owner
        if owner is not None:
            owner.spark_counter += 1
            # Keep the "in response to" reference accurate for later COUNTER_OP
            # plays (mirrors play_card).
            self._last_play_info = (owner.name, card_in_question.name)
            self._last_play_card = card_in_question

        # Dispatch the card logic immediately (no cost checks)

        dispatcher.process_card_logic(card=card_in_question, ctx=self, on_complete=_update_Zone)

        debug(f"[DEBUG] Dispatched {card_in_question.name} from {fromZone} without cost checks.")

        return True
    
### HELPER functions

    def get_active_player(self):
        """
        Return the player who currently has priority to act.
        - Normally this is the turn owner.
        - During COUNTER_OP, priority belongs to the non-turn player (the responder).
        """
        if self.CurrentGameState == InGameState.COUNTER_OP:
            # During counter window, the non-turn player may act
            return self.opposing_player if self.WhosTurnIsIt == WhosTurn.PLAYER_TURN else self.current_player
        # Normal case: active = turn owner
        return self.current_player if self.WhosTurnIsIt == WhosTurn.PLAYER_TURN else self.opposing_player

    def get_inactive_player(self):
        """
        The opposite of get_active_player().
        """
        active = self.get_active_player()
        return self.opposing_player if active is self.current_player else self.current_player

    def get_card_owner(self, card):
        """ returns the card owner of the specified card. """

        return card.owner

    # ------------------------------------------------------------------
    #  Deck Powers (deck-powers-spec.md)
    # ------------------------------------------------------------------

    def _log_deck_powers_setup(self):
        """Record the local player's Deck Power as a turn-0 replay header line.

        The opponent's power stays hidden until they first activate it, so only
        the acting seat's power is logged here.
        """
        player = getattr(self, "current_player", None)
        if player is None:
            return
        power_name = getattr(player, "deck_power", None)
        if not power_name:
            return
        definition = deck_power_loader.power_definition(power_name)
        self.log_game_event(
            f"Deck Power equipped: {definition.get('display_name', power_name)} "
            f"({definition.get('text', '')})",
            actor=getattr(player, "name", None),
            phase="PRE_GAME",
            turn=0,
        )

    def _boss_power_name(self):
        """The regional boss power for this match's AI opponent, or None.

        Single-player AI only: network matches have no boss seat and the
        headless sim carries no opponent id, so both return None. Cached per
        opponent id because deck_power_status() -> _sync_deck_powers() polls
        this on every UI refresh.
        """
        if getattr(self, "game_mode", "human") != "ai":
            return None

        # Tournaments are excluded: the boss seat is a world-map feature, so a
        # tournament draw of the same opponent fights with its deck's own power.
        screen = getattr(self, "screen_ref", None)
        if screen is not None and getattr(screen, "_tournament_mode", False):
            return None

        opponent_id = getattr(self, "current_ai_opponent_id", None)
        cache = getattr(self, "_boss_power_cache", None)
        if cache is not None and cache[0] == opponent_id:
            return cache[1]

        power = None
        try:
            import card_economy
            power = card_economy.boss_power_for_opponent(opponent_id)
        except Exception as exc:
            debug(f"[BossPower] lookup failed: {exc}")

        # A boss power must be AI-only; anything else is ignored so a bad
        # roster entry can never hand the bot a player power.
        if power and not deck_power_loader.is_ai_only(power):
            debug(f"[BossPower] {power!r} is not ai_only - ignoring.")
            power = None

        self._boss_power_cache = (opponent_id, power)
        return power

    def _apply_boss_deck_power(self):
        """Equip the AI opponent's boss power by overriding its <deck_fx>.

        The boss power *replaces* the opponent deck's own power; the player's
        seat, deck and emblem are never touched. Idempotent, so re-running it
        after a snapshot rebuild cannot leave the boss on its old power.
        """
        power = self._boss_power_name()
        if not power:
            return
        deck = getattr(self.opposing_player, "deck", None)
        if deck is None:
            return
        if getattr(deck, "deck_fx", None) != power:
            debug(f"[BossPower] equipping {power!r} on the opponent deck.")
        deck.deck_fx = power

    def _run_auto_boss_power(self, player, on_complete=None):
        """Fire an automatic boss power (Undertow) at its owner's SOT.

        Auto powers are passive: no activation button, no mana payment, and
        they do not consume the once-per-round Deck Power activation.
        """
        def _done(*_args, **_kwargs):
            if on_complete:
                on_complete()

        name = getattr(player, "deck_power", None)
        if not name or not deck_power_loader.is_auto(name):
            return _done()
        # Only the real boss seat may run one; a hand-edited deck_fx on a
        # player or network deck must not fire an AI-only power.
        if self._boss_power_name() != name or player is not self.opposing_player:
            return _done()

        definition = deck_power_loader.power_definition(name)
        try:
            from game.effects.deck_power_effects import resolve_deck_power
            resolve_deck_power(
                self,
                player,
                self.get_inactive_player(),
                definition.get("effect", {}),
                on_complete=_done,
            )
        except Exception as exc:
            debug(f"[BossPower] auto power {name!r} failed: {exc}")
            _done()

    def _sync_deck_powers(self):
        """Keep each player's Deck Power in step with their loaded deck.

        The loaded deck's <deck_fx> is the source of truth, so a deck swap or a
        snapshot rebuild can never leave a stale power latched onto a player.
        The AI boss seat is the one exception: its power is re-asserted here so
        a rebuilt deck can never revert it to the deck's own <deck_fx>.
        """
        self._apply_boss_deck_power()
        for p in (self.current_player, self.opposing_player):
            deck = getattr(p, "deck", None)
            resolved = deck_power_loader.resolve_power(
                getattr(deck, "deck_fx", None) if deck is not None else None
            )
            p.deck_power = resolved

    def deck_power_status(self, player=None):
        """Return ``(available, reason)`` for a player's Deck Power.

        ``reason`` is the player-facing explanation used for the disabled-button
        tooltip, and is "" when the power is available.

        The availability window is deliberately *exactly* the Action-card window: the
        player must be the acting player (``get_active_player()``, which already
        hands priority to the responder during COUNTER_OP) in MAIN_ONE, MAIN_TWO or
        COUNTER_OP. That keeps Deck Powers and Action cards in lockstep, and it
        guarantees the ``helpers.*`` calls resolve against the acting player.
        """
        player = player or self.get_active_player()
        if player is None:
            return False, "No player to act."

        self._sync_deck_powers()

        if player is not self.get_active_player():
            return False, "Wait for your turn."

        if self.CurrentGameState not in (
            InGameState.MAIN_ONE,
            InGameState.MAIN_TWO,
            InGameState.COUNTER_OP,
        ):
            return False, "Now's Not the Time for That."

        if self.game_flow_stopped:
            return False, "The match is over."

        if bool(getattr(self.modals, "IsModalOpen", False)):
            return False, "Wait for the current effect to finish."

        if getattr(player, "deck_power_used_this_round", False):
            return False, "Already used this turn."

        definition = deck_power_loader.power_definition(getattr(player, "deck_power", None))
        cost = definition.get("cost", {})
        if not deck_power_loader.can_afford(cost, getattr(player, "mana_pool", {})):
            return False, f"Needs {deck_power_loader.cost_text(cost)}."

        if definition.get("requires") == "charm":
            charms = [
                c for c in player.deck.get_cards_in_state(CurrentState.FIELD)
                if c.card_type == CardType.CHARM
            ]
            if not charms:
                return False, "Requires a Charm."

        return True, ""

    def use_deck_power(self, player=None, on_complete=None):
        """Activate ``player``'s Deck Power, paying its mana cost.

        Returns True if the activation was accepted (the effect may still be
        asynchronous). Resolves immediately -- it opens no response window and is
        explicitly NOT a card play (no Spark increment, no on-play triggers, no
        `played_item_this_turn`), per spec §2 #6/#8.
        """
        # Import for the side effect of registering the effect kinds.
        import game.effects.deck_power_effects  # noqa: F401
        from game.effects import helpers as effects_helpers

        # "human" is a shortcut alias on Player for the acting seat.
        if isinstance(player, str):
            player = self.current_player if player == "USER" else self.opposing_player
        player = player or self.get_active_player()

        available, reason = self.deck_power_status(player)
        if not available:
            debug(f"[DeckPower] refused: {reason}")
            self.modals.show_text_popup_no_border(reason)
            if on_complete:
                on_complete()
            return False

        power_name = player.deck_power
        definition = deck_power_loader.power_definition(power_name)
        opponent = self.get_inactive_player()

        def _cancelled():
            debug("[DeckPower] payment cancelled; activation aborted.")
            if on_complete:
                on_complete()

        def _after_payment():
            # Latch first so a re-entrant activation cannot double-fire.
            player.deck_power_used_this_round = True

            self.log_game_event(
                f"Activated Deck Power [{power_name}]: {definition.get('text', '')}",
                actor=getattr(player, "name", None),
                phase=getattr(self.CurrentGameState, "name", None),
            )

            sfx_id = definition.get("sfx")
            if sfx_id:
                try:
                    SfxManager.play(sfx_id)
                except Exception:
                    pass

            # Hook for the presentation layer (banner / badge refresh).
            hook = getattr(self, "on_deck_power_used", None)
            if callable(hook):
                try:
                    hook(power_name, getattr(player, "name", None))
                except Exception as exc:
                    debug(f"[DeckPower] on_deck_power_used hook failed: {exc}")

            from game.effects.deck_power_effects import resolve_deck_power
            return resolve_deck_power(
                self,
                player,
                opponent,
                definition.get("effect", {}),
                on_complete=on_complete,
            )

        return effects_helpers.pay_deck_power_cost(
            self,
            player,
            definition.get("cost", {}),
            on_complete=_after_payment,
            on_cancel=_cancelled,
        )

    # ── FREEZE (SET 3) ──────────────────────────────────────────────────
    # Freeze is Silence's mirror: a timer on a HAND card that blocks the PLAY
    # instead of the trigger.  The clock counts PLAYS, not turns, for non-Items
    # (Charm ACTIVATIONS are not plays and deliberately do not tick it); a Frozen
    # Item loses 1 at the start of its owner's turn.

    def get_frozen_cards_in_hand(self, player):
        """Every Frozen card in ``player``'s HAND (Freeze is hand-only)."""
        deck_obj = getattr(player, "deck", None)
        if deck_obj is None:
            return []
        return [
            c for c in deck_obj.get_cards_in_state(CurrentState.HAND)
            if getattr(c, "is_frozen", False)
        ]

    def frozen_hand_count(self, player):
        """How many cards in this hand are Frozen (the opponent-facing view)."""
        return len(self.get_frozen_cards_in_hand(player))

    def decrement_frozen_items(self, player):
        """Start-of-turn clock: each Frozen ITEM in the hand loses 1."""
        for card in self.get_frozen_cards_in_hand(player):
            if card.card_type == CardType.ITEM:
                card.decrement_freeze_value(1)

    def apply_nonitem_play_freeze_tick(self, player, played_card):
        """Play clock: a non-Item play lowers the owner's Frozen non-Items by 1.

        Reached from ``play_card`` only (main phases and COUNTER_OP responses).
        ``activate_card`` deliberately does not route here: activations are not
        plays.
        """
        if played_card is None or played_card.card_type == CardType.ITEM:
            return
        for card in self.get_frozen_cards_in_hand(player):
            if card is played_card:
                continue
            if card.card_type != CardType.ITEM:
                card.decrement_freeze_value(1)

    def freeze_cleanup(self):
        """State-based cleanup: drop freezes that thawed or left the hand."""
        for card in list(self.frozen_cards):
            if (not getattr(card, "is_frozen", False)
                    or card.current_state != CurrentState.HAND):
                card.thaw_freeze()
                self.frozen_cards.remove(card)

    def sync_frozen_cards(self):
        """Rebuild the tracking list from live card flags (after a snapshot)."""
        self.frozen_cards = [
            card for card in self.get_all_cards()
            if getattr(card, "is_frozen", False)
            and card.current_state == CurrentState.HAND
        ]

    def silence_cleanup(self):
        """ iterate through silenced_cards list and make sure theres none in there that aren't on the FIELD. If there is, reset its silenced attributes( is_silenced, silence_originator, silence_timer)."""
        for iCard in list(self.silenced_cards):
            if not iCard.current_state == CurrentState.FIELD:
                iCard.is_silenced = False
                iCard.silence_originator = None
                iCard.silence_timer = 0
                self.silenced_cards.remove(iCard)
                debug(f"[DEBUG] Card {iCard.name} is no longer on the FIELD. Removing from silenced cards list, and resetting silenced state")

### DEBUG FUNCTIONS

    # --- Debug spawn helpers ---------------------------------------------
    # Set ids/files live in net.card_db_loader.SET_DB_FILES, so a newly
    # registered set is spawnable here with no further changes.

    def _debug_card_db_by_set(self):
        """Return the ``(set_id, card_number) -> Card`` index for debug spawns.

        Prefers the index cached on the context (wired by setup_game_state /
        setup_game_state_network), then the shared asset preloader, then a
        fresh multi-set load. ``{}`` means no set-aware DB is available and
        callers should fall back to the legacy flat dict.
        """
        index = getattr(self, "card_db_by_set", None)
        if index:
            return index
        try:
            from game.ui.asset_preloader import get_card_db_by_set
            index = get_card_db_by_set()
        except Exception:
            index = None
        if not index:
            try:
                from net.card_db_loader import load_all_sets_db
                index = load_all_sets_db()["by_set"]
            except Exception as exc:
                debug(f"[DEBUG] debug_spawn_card: no set-aware card DB ({exc})")
                index = {}
        self.card_db_by_set = index or None
        return index or {}

    @staticmethod
    def _normalize_debug_card_ref(card_number, set_id=None):
        """Normalize a debug card reference into ``(set_id, number, raw)``.

        Accepts the legacy int form (``debug_spawn_card(3, "HAND")``), an
        explicit ``"SET2:3"`` string, or a ``("SET2", 3)`` tuple so manual
        test passes can reach SET2+ cards whose numbers collide with SET1.
        """
        raw = card_number
        if isinstance(card_number, (tuple, list)) and len(card_number) == 2:
            set_id, card_number = card_number
        elif isinstance(card_number, str) and ":" in card_number:
            set_id, card_number = card_number.split(":", 1)
        if isinstance(card_number, str):
            card_number = card_number.strip()
            card_number = int(card_number) if card_number.isdigit() else None
        set_id = str(set_id).upper().strip() if set_id else None
        return set_id, card_number, raw

    def resolve_debug_card(self, card_number, set_id=None):
        """Resolve a debug card reference to a template, set-aware.

        Resolution order:
          1. explicit ``(set_id, number)`` in the set-aware index
          2. legacy flat ``card_db_dictionary`` (SET1-first) when the caller
             did not ask for a specific set
          3. any loaded set matching the number, in ``SET_DB_FILES`` order

        Returns ``(card_template, set_id)`` or ``(None, None)``.
        """
        set_id, number, raw = self._normalize_debug_card_ref(card_number, set_id)
        if number is None:
            debug(f"[DEBUG] debug_spawn_card: could not parse card ref {raw!r}")
            return None, None

        index = self._debug_card_db_by_set()
        template = None

        if set_id is not None:
            template = index.get((set_id, number))
            if template is None:
                debug(f"[DEBUG] debug_spawn_card: {set_id}:{number} is not in the card DB")
        else:
            # No set requested: keep legacy SET1-first behavior so existing
            # debug lines spawn exactly what they always did.
            if self.card_db_dictionary:
                template = self.card_db_dictionary.get(number)
            if template is None and index:
                for (sid, num), obj in index.items():  # SET_DB_FILES load order
                    if num == number:
                        template, set_id = obj, sid
                        break

        if template is not None and set_id is None:
            set_id = getattr(template, "set_identifier", None) or "SET1"
        return template, set_id

    def debug_spawn_card(self, card_number, targetZone, forPlayer="USER", set_id=None):
        """
        Debug function to spawn a specific card into a target zone.

        Set-aware (multi-set spec §4.9): ``card_number`` may be an int
        (legacy, SET1-first), a ``"SET2:12"`` string, or a ``(set, number)``
        tuple, and a set can also be passed explicitly via ``set_id``.
        Any set registered in ``net.card_db_loader.SET_DB_FILES`` works here
        with no further changes.

        :param targetZone: "HAND", "DECK", "USED" or "FIELD".
        :param forPlayer: "USER" (local) or "OP" (opponent).
        :param set_id: optional set id, e.g. "SET2".
        :returns: the spawned Card, or None if nothing was spawned.
        """
        template, resolved_set = self.resolve_debug_card(card_number, set_id)
        if template is None:
            debug(f"[DEBUG] debug_spawn_card: no card found for {card_number!r} "
                  f"(set_id={set_id!r}) — nothing spawned.")
            return None

        newCard = template.clone(quantity=1) #CARD_DB stores CARD OBJECTS. We're just copying the reference here.

        if forPlayer == "USER":
            da_player = self.current_player
        elif forPlayer == "OP":
            da_player = self.opposing_player
        else:
            debug(f"[DEBUG] debug_spawn_card: unknown forPlayer {forPlayer!r}")
            return None

        newCard.owner = da_player #gotta set this else the cards dont act normally

        debug(f"[DEBUG] Spawning Card: {resolved_set}:{newCard.card_number} "
              f"({newCard.name}) into Player's {targetZone}.")

        if targetZone == "HAND":
            da_player.deck.shuffle_x_into_deck(newCard)
            # Move THIS exact card to hand. Tutoring by number would grab a
            # colliding lower-set card now that numbers repeat across sets.
            newCard.current_state = CurrentState.HAND
        elif targetZone == "DECK":
            da_player.deck.shuffle_x_into_deck(newCard)
        elif targetZone == "USED":
            newCard.current_state = CurrentState.USED
            da_player.deck.cards.append(newCard)
        elif targetZone == "FIELD":
            newCard.current_state = CurrentState.FIELD
            da_player.deck.cards.append(newCard)
        else:
            debug(f"[DEBUG] debug_spawn_card: unknown targetZone {targetZone!r}")
            return None

        return newCard