"""The engine front door.

One small API for the phone UI. It hides the desktop rule modules, the popup
helper and the Kivy clock, so a view module never imports the rules directly.

    from engine import facade

    match = facade.start_match("200", "201", seed=7)
    match.state()          -> dict snapshot, safe to render
    match.run_ai_turns()   -> advance both seats with the built-in AI
    match.log              -> one line per rule event
    match.finished, match.winner

Status: Phase 1. The rules run with no Kivy widgets (see tests/phase1_no_widgets).
The interactive layer, `actions()`, `play()` and `answer()`, arrives with the
match view in Phase 4: it needs the pending-decision queue that the sheet UI
consumes, and that does not exist yet. Do not add those names before they work.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from engine import headless_modals  # noqa: E402  (path setup must come first)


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
        }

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


def _player_view(player) -> dict[str, Any]:
    if player is None:
        return {}
    deck = getattr(player, "deck", None)
    return {
        "name": getattr(player, "name", ""),
        "mana": dict(getattr(player, "mana", {}) or {}),
        "hand": _cards_in(deck, "HAND"),
        "field": _cards_in(deck, "FIELD"),
        "used": _cards_in(deck, "USED"),
    }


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
            "cost": dict(getattr(card, "mana_cost", {}) or {}),
            "type": getattr(getattr(card, "card_type", None), "name", ""),
        })
    return rows


def start_match(deck_a: str, deck_b: str, *, seed: int | None = None) -> Match:
    """Create a match with no widgets. Rules load only after the stubs are in."""
    modals = headless_modals.install()

    import random

    if seed is not None:
        random.seed(seed)

    import kivy.clock  # noqa: F401  (real module, but no window is created)

    import ingame_context
    import game.effects.helpers as effects_helpers

    clock = SyncClock()
    kivy.clock.Clock = clock
    ingame_context.Clock = clock
    effects_helpers.Clock = clock

    context = ingame_context.GameContext()
    context.modals = modals

    return Match(context, modals, str(deck_a), str(deck_b))
