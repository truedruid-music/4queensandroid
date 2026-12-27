"""The engine front door.

One small API for the phone UI. It hides the desktop rule modules, the popup
helper and the Kivy clock, so a view module never imports the rules directly.

    from engine import facade

    match = facade.start_match("200", "201", seed=7).begin()
    match.actions()        -> what the player may tap right now
    match.play(card_id)    -> play a card from hand
    match.activate(card_id)-> activate a charm on the field
    match.end_phase()      -> advance, then let the AI take its turn
    match.state()          -> dict snapshot, safe to render
    match.run_ai_turns()   -> advance both seats with the built-in AI
    match.events           -> recent rule lines, newest last
    match.finished, match.winner

Status: Phase 4. The interactive layer exists. Rule choices that the desktop
shows as popups (pick a colour, pick cards) are answered by the headless
policy in ``headless_modals``: the first option wins. The sheet UI for those
arrives later, so do not claim they are answered by the player.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from engine import headless_modals  # noqa: E402  (path setup must come first)

_counter_helpers_installed = False


class SyncClock:
    """Runs scheduled callbacks at once, in order.

    The rules schedule work with the Kivy clock. A phone UI wants the engine to
    finish a step before it paints. This clock keeps that behaviour: call the
    callback now, drain anything it schedules, and never touch a real event loop.
    """

    def __init__(self) -> None:
        self._queue: list = []
        self._running = False
        self.pending = 0

    def schedule_once(self, fn, delay=0):
        self._queue.append(fn)
        self.pending = len(self._queue)
        if self._running:
            return None
        self._running = True
        try:
            while self._queue:
                callback = self._queue.pop(0)
                try:
                    callback(0)
                except Exception as exc:  # keep the queue moving, report loudly
                    print(f"[facade] clock callback failed: {exc}")
        finally:
            self._running = False
            self.pending = 0
        return None

    def schedule_interval(self, fn, interval):
        return None

    def unschedule(self, fn):
        return None

    def cancel(self, event):
        return None


class Match:
    """One match, seen through the engine facade."""

    def __init__(self, context, modals: headless_modals.HeadlessModals, deck_a: str, deck_b: str):
        self.context = context
        self.modals = modals
        self.deck_a = deck_a
        self.deck_b = deck_b
        self.log: list[str] = []
        self.events: list[dict[str, Any]] = []
        # Called after each AI step with the step kind, so a phone UI can show
        # the rival's plays one at a time instead of all at once.
        self.ai_step_hook = None
        self.ai = None
        self.player_ai = None
        self._db: dict | None = None
        # Heroines the player put on the field: the match reward pays per one.
        self.heroines_played = 0
        # Set by the mobile network layer when this is an online match.
        self.network = None
        self._pending_counter_complete = False

    # ── setup ──────────────────────────────────────────────────────────────
    def begin(self) -> "Match":
        """Deal both decks and walk to the player's first main phase."""
        from ingame_deck import InGameDeck

        ctx = self.context
        ctx.game_mode = "ai"
        db = card_database()

        # Player decks are stored under player_id 1, AI decks under 2. Retry the
        # other seat when a deck id comes from the wrong table.
        original = InGameDeck.load_deck

        def patched(deck, deck_id="0", card_db=None, player_owner=None, deck_player_id="1"):
            result = original(deck, deck_id, card_db, player_owner, deck_player_id)
            if deck_player_id == "1" and not result.cards:
                deck.cards = []
                result = original(deck, deck_id, card_db, player_owner, "2")
            return result

        InGameDeck.load_deck = patched
        try:
            ctx.setup_game_state(deck_id=self.deck_a, db_dict=db, opponent_deck_id=self.deck_b)
        finally:
            InGameDeck.load_deck = original

        try:
            ctx.add_game_log_listener(self._on_log)
        except Exception:
            pass
        self._pull_events()
        # The coin flip can give the AI the first turn.
        if self._ai_can_act():
            self.run_ai()
        return self

    def begin_network(self, deck_id: str, opponent_deck_id: str, *, seed: int | None = None,
                      opponent_deck_cards: list | None = None) -> "Match":
        """Deal a deterministic online match and stop before the mulligan."""
        from ingame_deck import InGameDeck

        ctx = self.context
        ctx.game_mode = "multiplayer"
        db = card_database()

        original = InGameDeck.load_deck

        def patched(deck, deck_id="0", card_db=None, player_owner=None, deck_player_id="1"):
            result = original(deck, deck_id, card_db, player_owner, deck_player_id)
            if deck_player_id == "1" and not result.cards:
                deck.cards = []
                result = original(deck, deck_id, card_db, player_owner, "2")
            return result

        InGameDeck.load_deck = patched
        try:
            ctx.setup_game_state_network(
                deck_id=str(deck_id), db_dict=db, opponent_deck_id=str(opponent_deck_id),
                seed=seed, opponent_deck_cards=opponent_deck_cards or None,
            )
        finally:
            InGameDeck.load_deck = original
        ctx.game_mode = "multiplayer"
        try:
            ctx.add_game_log_listener(self._on_log)
        except Exception:
            pass
        self._pull_events()
        return self

    def _on_log(self, logger) -> None:
        """Copy the logger's structured entries into a flat, newest-last list."""
        events = []
        for turn_key in logger.turn_order:
            for entry in logger.entries_by_turn.get(turn_key, []):
                events.append({
                    "turn": turn_key,
                    "actor": entry.get("actor"),
                    "phase": entry.get("phase"),
                    "message": entry.get("message", ""),
                })
        self.events = events
        self.log = [str(e["message"]) for e in events]

    def _pull_events(self) -> None:
        logger = getattr(self.context, "game_logger", None)
        if logger is not None and hasattr(logger, "turn_order"):
            self._on_log(logger)

    # ── read side ──────────────────────────────────────────────────────────
    @property
    def finished(self) -> bool:
        return getattr(self.context, "victory_winner", None) is not None

    @property
    def winner(self) -> str | None:
        winner = getattr(self.context, "victory_winner", None)
        return None if winner is None else str(winner)

    def state(self) -> dict[str, Any]:
        """A flat snapshot of what a UI needs. No widgets, no card objects."""
        ctx = self.context
        me = getattr(ctx, "current_player", None)
        op = getattr(ctx, "opposing_player", None)
        return {
            "turn": getattr(ctx, "CurrentTurn", 0),
            "phase": getattr(getattr(ctx, "CurrentGameState", None), "name", ""),
            "active_seat": getattr(getattr(ctx, "WhosTurnIsIt", None), "name", ""),
            "me": _player_view(me),
            "opponent": _player_view(op),
            "finished": self.finished,
            "winner": self.winner,
            "prompts": len(self.modals.prompts),
            "my_turn": self._my_turn(),
            "heroines_played": self.heroines_played,
            "last_message": self.last_message(),
        }

    def journey(self) -> dict[str, Any]:
        """The shared Journey: what it asks, how far each seat is, what it pays.

        Empty until the rules arm the first one (the opening turn).
        """
        tracker = getattr(self.context, "journey", None)
        definition = getattr(tracker, "journey", None)
        if tracker is None or not definition:
            return {}
        import journey_loader  # noqa: F401  (path setup lives in start_match)

        turn = getattr(self.context, "CurrentTurn", 0)
        progress = {key: list(counts) for key, counts in (tracker.progress or {}).items()}
        rewards = []
        for reward_id in tracker.preview_offers("USER"):
            reward = journey_loader.reward_by_id(reward_id) or {}
            rewards.append({"id": reward_id,
                            "text": reward.get("text") or reward_id})
        return {
            "name": definition.get("name", ""),
            "text": definition.get("text", ""),
            "active": bool(tracker.active),
            "unlock_turn": tracker.unlock_turn,
            "turns_until": tracker.turns_until_unlock(turn),
            "completed_by": tracker.completed_by or "",
            "objectives": [_objective_row(obj) for obj in definition.get("objectives") or []],
            "progress": {"USER": progress.get("USER", []),
                         "OP": progress.get("OP", [])},
            "rewards": rewards,
        }

    def last_message(self) -> str:
        """The most recent rule popup text, if any."""
        if not self.modals.prompts:
            return ""
        return str(self.modals.prompts[-1].get("text", ""))

    def _my_turn(self) -> bool:
        name = getattr(getattr(self.context, "WhosTurnIsIt", None), "name", "")
        return name == "PLAYER_TURN"

    def _counter_window(self) -> bool:
        """True during the rival's Counter Op, while the player may respond."""
        if self.finished:
            return False
        ctx = self.context
        op_turn = getattr(getattr(ctx, "WhosTurnIsIt", None), "name", "") == "OP_TURN"
        phase = getattr(getattr(ctx, "CurrentGameState", None), "name", "")
        return op_turn and phase == "COUNTER_OP"

    def answer_with(self, hook) -> "Match":
        """Let the app answer rule questions. The hook may block until a tap.

        ``hook(kind, payload)`` is called for "choice", "pick_cards" and
        "order_cards". Return one option, a list of cards, or None to let the
        default stand.
        """
        self.modals.answer_hook = hook
        return self

    # ── interactive side ───────────────────────────────────────────────────
    def actions(self) -> dict[str, Any]:
        """Everything the player may tap now, as plain data."""
        ctx = self.context
        phase = getattr(getattr(ctx, "CurrentGameState", None), "name", "")
        my_turn = self._my_turn()
        me = ctx.current_player
        in_main = phase in ("MAIN_ONE", "MAIN_TWO")
        in_counter = phase == "COUNTER_OP"

        counter_window = self._counter_window()
        hand = []
        for card in _zone(ctx, me, "HAND"):
            hand.append(_card_row(card, playable=self._can_play(card, my_turn, in_main, in_counter)))

        field = []
        for card in _zone(ctx, me, "FIELD"):
            can_activate = ((my_turn and phase in ("MAIN_ONE", "MAIN_TWO"))
                            or counter_window)
            field.append(_card_row(
                card,
                activatable=(can_activate
                             and getattr(getattr(card, "card_type", None), "name", "") == "CHARM"
                             and not getattr(card, "is_silenced", False)),
            ))

        opponent_field = [_card_row(card) for card in _zone(ctx, ctx.opposing_player, "FIELD")]
        if self.network is not None:
            # Online: the turn owner ends a main phase, and only the inactive
            # player passes the counter window.
            can_end = (not self.finished and (
                (my_turn and phase in ("MAIN_ONE", "MAIN_TWO"))
                or (not my_turn and phase == "COUNTER_OP")
            ))
        else:
            can_end = (not self.finished
                       and ((my_turn and phase in ("MAIN_ONE", "MAIN_TWO", "COUNTER_OP"))
                            or counter_window))
        can_power, power_reason = False, ""
        if not self.finished and getattr(me, "deck_power", None):
            try:
                can_power, power_reason = ctx.deck_power_status(me)
            except Exception as exc:
                print(f"[facade] deck power status failed: {exc}")
                can_power, power_reason = False, ""
        return {
            "phase": phase,
            "turn": getattr(ctx, "CurrentTurn", 0),
            "my_turn": my_turn,
            "hand": hand,
            "field": field,
            "opponent_field": opponent_field,
            "can_end": can_end,
            "counter_window": counter_window,
            "can_power": bool(can_power),
            "power_reason": str(power_reason or ""),
            "finished": self.finished,
            "winner": self.winner,
        }

    def _can_play(self, card, my_turn: bool, in_main: bool, in_counter: bool) -> bool:
        if self.finished or getattr(card, "is_frozen", False):
            return False
        kind = getattr(getattr(card, "card_type", None), "name", "")
        in_counter = in_counter and (self.network is None or not my_turn)
        if not ((in_main and my_turn) or (in_counter and kind == "ACTION")):
            return False
        me = self.context.current_player
        try:
            girl_cost = int(getattr(card, "girl_cost", 0) or 0)
            if not any(me.can_afford_cost(costs, girl_cost)
                       for costs in _cost_variants(me, card)):
                return False
        except Exception:
            return False
        if kind == "ITEM" and getattr(me, "played_item_this_turn", False):
            if int(getattr(me, "extra_item_plays", 0) or 0) <= 0:
                return False
        return True

    def _network_blocked(self) -> dict[str, Any] | None:
        if self.network is not None and getattr(self.context, "effect_resolution_pending", False):
            return {"ok": False, "message": "Wait for the current effect to finish."}
        return None

    def play(self, card_id: str) -> dict[str, Any]:
        """Play one card from hand. Returns {ok, message}."""
        blocked = self._network_blocked()
        if blocked:
            return blocked
        card = self._card(card_id)
        if card is None:
            return {"ok": False, "message": "That card has moved."}
        before = len(self.modals.prompts)
        try:
            accepted = self.context.play_card(card)
        except Exception as exc:
            import traceback

            print(f"[facade] play failed: {exc}")
            traceback.print_exc()
            return {"ok": False, "message": "The play was refused."}
        if accepted and getattr(getattr(card, "card_type", None), "name", "") == "HEROINE":
            self.heroines_played += 1
        if accepted and self._counter_window():
            self._note_counter_play(card)
        self._pull_events()
        if self._ai_can_act():
            self.run_ai()
        return {"ok": bool(accepted), "message": self._new_message(before)}

    def activate(self, card_id: str) -> dict[str, Any]:
        """Activate a charm on the field."""
        blocked = self._network_blocked()
        if blocked:
            return blocked
        card = self._card(card_id)
        if card is None:
            return {"ok": False, "message": "That card has moved."}
        before = len(self.modals.prompts)
        try:
            accepted = self.context.activate_card(card)
        except Exception as exc:
            print(f"[facade] activate failed: {exc}")
            return {"ok": False, "message": "The activation was refused."}
        self._pull_events()
        if self._ai_can_act():
            self.run_ai()
        return {"ok": bool(accepted), "message": self._new_message(before)}

    def use_power(self) -> dict[str, Any]:
        """Use the deck power once this turn."""
        blocked = self._network_blocked()
        if blocked:
            return blocked
        before = len(self.modals.prompts)
        try:
            accepted = self.context.use_deck_power()
        except Exception as exc:
            print(f"[facade] deck power failed: {exc}")
            return {"ok": False, "message": "The deck power was refused."}
        self._pull_events()
        if self._ai_can_act():
            self.run_ai()
        return {"ok": bool(accepted), "message": self._new_message(before)}

    def end_phase(self) -> dict[str, Any]:
        """Advance one phase, then hand the turn to the AI when it is theirs."""
        if self.finished:
            return {"ok": False, "message": "The match is over."}
        blocked = self._network_blocked()
        if blocked:
            return blocked
        if not self.actions()["can_end"]:
            return {"ok": False, "message": "Not your move."}
        if self.network is not None:
            return self._network_end_phase()
        before = len(self.modals.prompts)
        self.context.goto_next_game_phase(caller="player_button")
        if self._ai_can_act():
            self.run_ai()
        self._pull_events()
        return {"ok": True, "message": self._new_message(before)}

    def _set_pending_counter(self, value: bool) -> None:
        self._pending_counter_complete = bool(value)
        if self.network is not None:
            self.network._pending_counter_complete = bool(value)
        screen = getattr(self.context, "screen_ref", None)
        if screen is not None:
            try:
                setattr(screen, "_pending_counter_complete", bool(value))
            except Exception:
                pass

    def _network_end_phase(self) -> dict[str, Any]:
        """Push the phase handoff over the network instead of advancing past the opponent's window."""
        ctx = self.context
        phase = getattr(getattr(ctx, "CurrentGameState", None), "name", "")
        my_turn = self._my_turn()
        if self.network is None:
            return {"ok": False, "message": "Not connected."}
        if phase == "COUNTER_OP" and not my_turn:
            # Inactive player passes the counter window: notify the active player,
            # who resolves TURN_END (or MAIN_TWO) on their own engine.
            ctx.effect_resolution_pending = True
            self._set_pending_counter(True)
            snapshot = ctx.to_snapshot()
            snapshot["counter_complete"] = True
            if self.network.push_state(snapshot, opponent_action=None):
                self._pull_events()
                return {"ok": True, "message": ""}
            ctx.effect_resolution_pending = False
            self._set_pending_counter(False)
            return {"ok": False, "message": "Could not reach the opponent."}
        # Turn owner ends MAIN_ONE (into COUNTER_OP) or MAIN_TWO (end turn).
        prior_pending = bool(getattr(ctx, "effect_resolution_pending", False))
        ctx.effect_resolution_pending = True
        before = len(self.modals.prompts)
        ctx.goto_next_game_phase(caller="network")
        self._pull_events()
        snapshot = ctx.to_snapshot()
        snapshot["effect_resolution_pending"] = False
        if self.network.push_state(snapshot, opponent_action=None):
            ctx.effect_resolution_pending = False
            return {"ok": True, "message": self._new_message(before)}
        ctx.effect_resolution_pending = prior_pending
        return {"ok": False, "message": "Could not reach the opponent."}

    def _new_message(self, before: int) -> str:
        """Only messages raised by the action just taken, never an old one."""
        new = self.modals.prompts[before:]
        if not new:
            return ""
        return str(new[-1].get("text", ""))

    # ── AI ─────────────────────────────────────────────────────────────────
    def _ensure_ai(self):
        if self.ai is None:
            import game_assets
            from ai_opponent import AIOpponent

            self.ai = AIOpponent(card_db_path=game_assets.card_db_path(), difficulty="intermediate")
            self.context.ai_opponent = self.ai
        return self.ai

    def _note_counter_play(self, card) -> None:
        """A card played in the rival's Counter Op earns a Main Two for the rival."""
        kind = getattr(getattr(card, "card_type", None), "name", "")
        if kind == "ACTION" and self._counter_window():
            self.context.main_2_check = True

    def _player_counter_can_act(self) -> bool:
        """True if the player has an ACTION, a field Charm, or a Deck Power."""
        ctx = self.context
        me = getattr(ctx, "current_player", None)
        if me is None:
            return False
        for card in _zone(ctx, me, "HAND"):
            if self._can_play(card, False, False, True):
                return True
        for card in _zone(ctx, me, "FIELD"):
            if (getattr(getattr(card, "card_type", None), "name", "") == "CHARM"
                    and not getattr(card, "is_silenced", False)):
                return True
        if getattr(me, "deck_power", None):
            try:
                can_power, _reason = ctx.deck_power_status(me)
                if can_power:
                    return True
            except Exception as exc:
                print(f"[facade] deck power check failed: {exc}")
        return False

    def _auto_pass_empty_counter(self) -> bool:
        """Pass the rival's Counter Op when the player has nothing to use."""
        if not self._counter_window() or self._player_counter_can_act():
            return False
        ctx = self.context
        before = (ctx.CurrentTurn, ctx.CurrentGameState.name)
        ctx.goto_next_game_phase(caller="ai_action")
        changed = (ctx.CurrentTurn, ctx.CurrentGameState.name) != before
        if changed:
            self._pull_events()
            self._ai_step("phase")
        return changed

    def _ai_can_act(self) -> bool:
        if self.finished or self.network is not None:
            return False
        ctx = self.context
        op_turn = getattr(getattr(ctx, "WhosTurnIsIt", None), "name", "") == "OP_TURN"
        phase = getattr(getattr(ctx, "CurrentGameState", None), "name", "")
        if op_turn and phase == "COUNTER_OP":
            # The player's response window on the rival's turn.
            return False
        return op_turn or (phase == "COUNTER_OP" and not op_turn)

    def run_ai(self, max_actions: int = 160) -> "Match":
        """Let the AI seat finish its move, then stop at the player's turn."""
        ai = self._ensure_ai()
        ctx = self.context
        for _ in range(max_actions):
            if self.finished:
                break
            if not self._ai_can_act():
                if self._auto_pass_empty_counter():
                    continue
                break
            try:
                action = ai.choose_action(ctx, 2)
            except Exception as exc:
                print(f"[facade] AI choose_action failed: {exc}")
                break
            if action is None:
                before = (ctx.CurrentTurn, ctx.CurrentGameState.name)
                ctx.goto_next_game_phase(caller="ai_action")
                if (ctx.CurrentTurn, ctx.CurrentGameState.name) == before:
                    break
                self._pull_events()
                self._ai_step("phase")
                continue
            kind = action.get("type")
            try:
                if kind == "play_card":
                    ctx.play_card(action.get("card"))
                elif kind == "activate_charm":
                    ctx.activate_card(action.get("card"))
                elif kind == "use_deck_power":
                    if not ctx.use_deck_power():
                        break
                else:
                    break
            except Exception as exc:
                print(f"[facade] AI {kind} failed: {exc}")
                break
            self._pull_events()
            self._ai_step(kind)
        self._pull_events()
        return self

    def _ai_step(self, kind: str) -> None:
        """Tell the UI that one AI step is done. Never let it break the rules."""
        hook = self.ai_step_hook
        if hook is None:
            return
        try:
            hook(kind)
        except Exception as exc:
            print(f"[facade] AI step hook failed: {exc}")

    # ── two-seat simulation ───────────────────────────────────────────────
    def _player_can_act(self) -> bool:
        """True while the player's seat has an action to take."""
        if self.finished:
            return False
        name = getattr(getattr(self.context, "WhosTurnIsIt", None), "name", "")
        return name == "PLAYER_TURN" or self._counter_window()

    def _ensure_player_ai(self):
        if self.player_ai is None:
            import game_assets
            from ai_opponent import AIOpponent

            self.player_ai = AIOpponent(
                card_db_path=game_assets.card_db_path(),
                difficulty=getattr(self._ensure_ai(), "difficulty", "intermediate"),
            )
        return self.player_ai

    def run_player_ai(self, max_actions: int = 160) -> "Match":
        """Let the built-in AI play the player's seat, then stop at the AI's turn."""
        ai = self._ensure_player_ai()
        ctx = self.context
        for _ in range(max_actions):
            if self.finished or not self._player_can_act():
                break
            # The AI can name a card the engine will not take right now (no
            # mana for it, a full field). The hand view knows; use it.
            playable = {c["id"]: c for c in self.actions()["hand"] if c["playable"]}
            try:
                action = ai.choose_action(ctx, 1)
            except Exception as exc:
                print(f"[facade] player AI choose_action failed: {exc}")
                action = None
            action = action or {}
            kind = action.get("type")
            card = action.get("card")
            card_id = getattr(card, "card_ingame_identifier", None)
            try:
                if kind == "play_card" and card_id in playable:
                    ctx.play_card(card)
                    self._note_counter_play(card)
                    self._pull_events()
                    continue
                if kind == "use_deck_power" and not playable:
                    if ctx.use_deck_power():
                        self._pull_events()
                        continue
                if playable:
                    first = self._card(next(iter(playable)))
                    if first is not None:
                        ctx.play_card(first)
                        self._pull_events()
                        continue
                before = (ctx.CurrentTurn, ctx.CurrentGameState.name)
                ctx.goto_next_game_phase(caller="sim_player")
                if (ctx.CurrentTurn, ctx.CurrentGameState.name) == before:
                    break
            except Exception as exc:
                print(f"[facade] player AI {kind} failed: {exc}")
                break
        self._pull_events()
        return self

    def simulate(self, max_steps: int = 600) -> "Match":
        """Play the match out with the AI on both seats.

        Used by the bracket: the player's match is played for real, the other
        slots are decided this way. Rule questions go to the first option, the
        same policy the headless tests use.
        """
        if self.finished:
            return self
        self.answer_with(lambda kind, payload: (payload.get("options") or [None])[0])
        ctx = self.context
        steps = 0
        stall = 0
        last = None
        while not self.finished and steps < max_steps:
            steps += 1
            if self._ai_can_act():
                self.run_ai()
            elif self._player_can_act():
                self.run_player_ai()
            else:
                self._step()
            stamp = (getattr(ctx, "CurrentTurn", 0),
                     getattr(getattr(ctx, "CurrentGameState", None), "name", ""))
            stall = stall + 1 if stamp == last else 0
            last = stamp
            if stall > 60:
                print(f"[facade] sim stalled at turn {stamp[0]}; stopping")
                break
        return self

    def _card(self, card_id: str):
        if not card_id:
            return None
        for player in (self.context.current_player, self.context.opposing_player):
            for card in getattr(getattr(player, "deck", None), "cards", []) or []:
                if getattr(card, "card_ingame_identifier", None) == card_id:
                    return card
        return None

    # ── run side ───────────────────────────────────────────────────────────
    def run_ai_turns(self, max_steps: int = 4000) -> "Match":
        """Advance the match with the built-in AI until it ends or the cap hits."""
        ctx = self.context
        steps = 0
        while not self.finished and steps < max_steps:
            self._step()
            steps += 1
        if steps >= max_steps and not self.finished:
            print(f"[facade] step cap hit after {steps} steps (turn {getattr(ctx, 'CurrentTurn', '?')})")
        return self

    def _step(self) -> None:
        """Let the engine handle one phase transition."""
        ctx = self.context
        advance = getattr(ctx, "_sim_advance_phase", None)
        if callable(advance):
            advance(self)
            return
        handle = getattr(ctx, "handle_turn_advance", None)
        if callable(handle):
            handle(None)
            return
        # Fallback: ask the engine for the next turn.
        next_turn = getattr(ctx, "next_turn", None)
        if callable(next_turn):
            next_turn()
            return
        raise RuntimeError("No phase driver found on GameContext; update facade._step")


def _objective_row(objective: dict) -> dict[str, Any]:
    """One Journey objective as a line of English."""
    kind = str(objective.get("kind", ""))
    count = int(objective.get("count", 0) or 0)
    card_type = str(objective.get("card_type", "")).title()
    plural = "" if count == 1 else "s"
    if kind == "PLAY_TYPE":
        text = f"Play {count} {card_type} card{plural}"
    elif kind == "PLAY_TOTAL":
        text = f"Play {count} card{plural}"
    elif kind == "TURN_PLAYS":
        text = f"Play {count} cards in one turn"
    elif kind == "USED_TYPE":
        text = f"Send {count} {card_type} card{plural} to the Used pile"
    elif kind == "USED_TOTAL":
        text = f"Send {count} card{plural} to the Used pile"
    elif kind == "DRAW_TOTAL":
        text = f"Draw {count} card{plural}"
    else:
        text = kind.replace("_", " ").title()
    return {"text": text, "count": count}


def _player_view(player) -> dict[str, Any]:
    if player is None:
        return {}
    deck = getattr(player, "deck", None)
    hand = _cards_in(deck, "HAND")
    field = _cards_in(deck, "FIELD")
    return {
        "name": getattr(player, "name", ""),
        "mana": dict(getattr(player, "mana", {}) or {}),
        "pool": dict(getattr(player, "mana_pool", {}) or {}),
        "hand": hand,
        "field": field,
        "used": _cards_in(deck, "USED"),
        # What is still in the deck, never in order: the decklist sheet reads it.
        "deck": _cards_in(deck, "DECK"),
        "hand_count": len(hand),
        "field_count": len(field),
        "deck_count": len(getattr(deck, "cards", []) or []),
        "power": str(getattr(player, "deck_power", "") or ""),
        "heroines": sum(1 for c in field if c.get("type") == "HEROINE"),
    }


def _zone(context, player, state_name: str) -> list:
    """Return the live card objects in one zone."""
    if player is None:
        return []
    deck = getattr(player, "deck", None)
    getter = getattr(deck, "get_cards_in_state", None)
    if not callable(getter):
        return []
    try:
        from card import CurrentState

        return list(getter(getattr(CurrentState, state_name)) or [])
    except Exception:
        return []


def _cost_variants(player, card) -> list[dict[str, int]]:
    """Mana costs the card may have now, after a next-cost reduction.

    A reduction of N can come off any one colour the card costs. Each variant
    is one possible choice, so the UI can mark the card playable when any
    choice can be paid.
    """
    base = dict(getattr(card, "mana_cost", {}) or {})
    kind = getattr(getattr(card, "card_type", None), "name", "")
    try:
        adjustment = int((getattr(player, "next_cost_adjustments", {}) or {}).get(kind, 0) or 0)
    except Exception:
        adjustment = 0
    if adjustment <= 0:
        return [base]
    variants = []
    for color, amount in base.items():
        if amount > 0:
            preview = base.copy()
            preview[color] = max(0, amount - adjustment)
            variants.append(preview)
    return variants or [base]


def _card_row(card, playable: bool = False, activatable: bool = False) -> dict[str, Any]:
    """One card as the UI needs it: text, cost, id. No game object."""
    kind = getattr(getattr(card, "card_type", None), "name", "")
    costs = {key: value for key, value in (getattr(card, "mana_cost", {}) or {}).items() if value}
    return {
        "id": getattr(card, "card_ingame_identifier", ""),
        "number": int(getattr(card, "card_number", 0) or 0),
        "name": getattr(card, "name", ""),
        "type": kind,
        "text": getattr(card, "text", "") or "",
        "cost": costs,
        "girl_cost": int(getattr(card, "girl_cost", 0) or 0),
        "frozen": bool(getattr(card, "is_frozen", False)),
        "silenced": bool(getattr(card, "is_silenced", False)),
        "dreamed": bool(getattr(card, "is_dream_created", False)),
        "playable": bool(playable),
        "activatable": bool(activatable),
        "owner": str(getattr(getattr(card, "owner", None), "name", "") or ""),
    }


def card_database() -> dict:
    """Load the card pool the rules look up, keyed by card number.

    Only ``card_db.xml`` is read, which is what the desktop single-player path
    and the AI simulator use. Decks store card numbers, not (set, number)
    pairs, so loading set 2 or 3 into the same table would replace the base
    card of that number with one that has no effect handler.
    """
    import xml.etree.ElementTree as ET

    import game_assets
    from card import Card

    lookup: dict = {}
    for file_name in ("card_db.xml",):
        try:
            raw = game_assets.card_db_bytes(file_name)
        except Exception:
            continue
        if not raw:
            continue
        try:
            root = ET.fromstring(raw)
        except Exception as exc:
            print(f"[facade] {file_name} did not parse: {exc}")
            continue
        for node in root.iter("card"):
            number = _int(_text(node, "card_number"))
            if not number:
                continue
            try:
                lookup[number] = Card(
                    name=_text(node, "name"),
                    white_cost=_int(_text(node, "white_cost")),
                    black_cost=_int(_text(node, "black_cost")),
                    pink_cost=_int(_text(node, "pink_cost")),
                    green_cost=_int(_text(node, "green_cost")),
                    blue_cost=_int(_text(node, "blue_cost")),
                    yellow_cost=_int(_text(node, "yellow_cost")),
                    girl_cost=_int(_text(node, "girl_cost")),
                    text=_text(node, "text"),
                    flavor_text=_text(node, "flavor_text"),
                    picture=_text(node, "picture") or None,
                    logic=_text(node, "logic"),
                    card_type=_text(node, "card_type") or "ACTION",
                    rarity=_text(node, "rarity") or "C",
                    card_number=number,
                    set_identifier=_text(node, "set_identifier"),
                    sub_type=_text(node, "sub_type"),
                    current_state=_text(node, "current_state") or "DECK",
                )
            except Exception as exc:
                print(f"[facade] card {number} did not load: {exc}")
    return lookup


def _install_counter_helper_routing() -> None:
    """Make rule helpers treat the player's Counter Op as a human window.

    The synced rule handlers assume OP_TURN means the OP seat is acting, so
    they pick AI helper choices during the player's response window on the
    rival's turn. Point them at an active-seat check instead. Also stop
    ``activate_card`` from setting the AI flag for a player Charm activation
    during that window.

    No rule file is edited; these are runtime wrappers on the fork side.
    """
    global _counter_helpers_installed
    if _counter_helpers_installed:
        return
    try:
        import game.effects.dispatcher as dispatcher
        from game.effects.handlers import (
            charm_activations,
            charm_effects,
            event_effects,
            heroine_effects,
            item_effects,
        )

        def ai_is_acting(ctx) -> bool:
            """True only while the AI seat has priority.

            On OP_TURN's COUNTER_OP the responder is the player, so OP_TURN
            alone is not enough to pick an AI helper.
            """
            try:
                mode = getattr(ctx, "game_mode", "human")
                if mode == "sim":
                    return True
                if mode != "ai":
                    return False
                return getattr(ctx.get_active_player(), "name", "") == "OP"
            except Exception:
                return False

        for module in (charm_activations, charm_effects, event_effects,
                       heroine_effects, item_effects):
            module._should_use_ai_helpers = ai_is_acting

        fn = dispatcher.process_activation_logic
        if fn is not None and not getattr(fn, "_fq_counter_activation", False):
            def activation(*args, **kwargs):
                ctx = kwargs.get("ctx")
                card = kwargs.get("card")
                if ctx is None and len(args) > 1:
                    ctx = args[1]
                if card is None and args:
                    card = args[0]
                owner = getattr(card, "owner", None)
                op_turn = getattr(getattr(ctx, "WhosTurnIsIt", None), "name", "") == "OP_TURN"
                phase = getattr(getattr(ctx, "CurrentGameState", None), "name", "") == "COUNTER_OP"
                if (ctx is not None and op_turn and phase
                        and getattr(owner, "name", "") == "USER"):
                    old = getattr(ctx, "ai_activating", False)
                    ctx.ai_activating = False
                    try:
                        return fn(*args, **kwargs)
                    finally:
                        ctx.ai_activating = old
                return fn(*args, **kwargs)

            activation._fq_counter_activation = True
            activation._fq_source_tracked = True
            activation.__name__ = getattr(fn, "__name__", "process_activation_logic")
            dispatcher.process_activation_logic = activation
        _counter_helpers_installed = True
    except Exception as exc:
        print(f"[facade] counter helper routing failed: {exc}")


def _redirect_log_dir(context) -> None:
    """Give the rule logger a folder it can write to on a phone.

    The logger writes a replay file next to its own module, which lives inside
    the APK. That folder is not writable on Android, so point it at the app's
    private storage instead.
    """
    if "ANDROID_ARGUMENT" not in os.environ and not hasattr(sys, "getandroidapilevel"):
        return
    base = os.environ.get("ANDROID_PRIVATE") or os.environ.get("ANDROID_APP_PATH")
    folder = os.path.join(base, "replay") if base else ""
    try:
        if folder:
            os.makedirs(folder, exist_ok=True)
        else:
            folder = tempfile.mkdtemp(prefix="4queens-replay-")
        context.game_logger.replay_dir = folder
    except OSError as exc:
        print(f"[facade] no writable log folder: {exc}")


def _text(node, tag: str) -> str:
    child = node.find(tag)
    return (child.text or "").strip() if child is not None and child.text else ""


def _int(value: str) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _cards_in(deck, state_name: str) -> list[dict[str, Any]]:
    """Return compact card rows for one zone."""
    if deck is None:
        return []
    getter = getattr(deck, "get_cards_in_state", None)
    if not callable(getter):
        return []
    try:
        from card import CurrentState

        zone = getattr(CurrentState, state_name)
        cards = getter(zone) or []
    except Exception:
        return []
    rows = []
    for card in cards:
        rows.append({
            "name": getattr(card, "name", ""),
            # The number finds the card face; the UI draws it, so keep it here.
            "number": int(getattr(card, "card_number", 0) or 0),
            "cost": dict(getattr(card, "mana_cost", {}) or {}),
            "type": getattr(getattr(card, "card_type", None), "name", ""),
            # A used pile lists its cards in a sheet, so it needs their text.
            "text": getattr(card, "text", "") or "",
            "girl_cost": int(getattr(card, "girl_cost", 0) or 0),
            "dreamed": bool(getattr(card, "is_dream_created", False)),
        })
    return rows


_NAME_NUMBERS: dict[str, int] = {}


def number_for_name(name: str) -> int:
    """The card number behind a card name, from the card pool.

    The board only knows the cards it can see. A play can move its card out of
    every zone on the screen, so the UI asks the pool for the number instead.
    Returns 0 when the pool has no such card, for example a token.
    """
    key = str(name or "")
    if not key:
        return 0
    if not _NAME_NUMBERS:
        try:
            for number, card in card_database().items():
                _NAME_NUMBERS.setdefault(getattr(card, "name", ""), int(number))
        except Exception as exc:
            print(f"[facade] card name index failed: {exc}")
            return 0
    return int(_NAME_NUMBERS.get(key, 0) or 0)


def start_match(deck_a: str, deck_b: str, *, seed: int | None = None) -> Match:
    """Create a match with no widgets. Rules load only after the stubs are in."""
    modals = headless_modals.install()

    import random

    if seed is not None:
        random.seed(seed)

    import kivy.clock  # noqa: F401  (real module, but no window is created)

    import ingame_context
    import game.effects.helpers as effects_helpers
    headless_modals.install_source_tracking()
    _install_counter_helper_routing()

    clock = SyncClock()
    kivy.clock.Clock = clock
    ingame_context.Clock = clock
    effects_helpers.Clock = clock

    context = ingame_context.GameContext()
    context.modals = modals
    # The rules flash toasts through this object. There is no screen here.
    context.notification_manager = headless_modals.HeadlessNotices()
    _redirect_log_dir(context)

    return Match(context, modals, str(deck_a), str(deck_b))
