"""Phase 4 check: a human seat can play through the facade, with the AI replying.

No Kivy widgets, no window. The test fills the player's seat with a simple
policy: play every affordable card, then end the phase. It stops when the match
ends or the turn cap is reached.

Run from the fork root:

    KIVY_NO_ARGS=1 PYTHONPATH=engine python tests/phase4_interactive.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine import facade  # noqa: E402


def main() -> None:
    match = facade.start_match("200", "201", seed=5).begin()
    state = match.state()
    print(f"[start] turn={state['turn']} phase={state['phase']} hand={len(state['me'].get('hand', []))}")
    assert state["phase"] != "PRE_GAME", "the match did not leave PRE_GAME"
    assert state["me"].get("hand"), "the player was dealt no cards"

    plays = 0
    for step in range(300):
        if match.finished:
            break
        actions = match.actions()
        if not actions["can_end"]:
            break
        # Play up to three cards, then move on.
        for _ in range(3):
            fresh = match.actions()
            card = next((c for c in fresh["hand"] if c["playable"]), None)
            if card is None:
                break
            result = match.play(card["id"])
            assert result["ok"], result
            plays += 1
        match.end_phase()

    state = match.state()
    print(f"[end] turn={state['turn']} phase={state['phase']} "
          f"plays={plays} events={len(match.events)} winner={state['winner']}")
    assert plays > 0, "no card was ever playable"
    assert len(match.events) > 4, "the rule log stayed empty"
    assert state["turn"] > 1 or state["finished"], "no turn passed"

    print("PHASE 4 OK: the player played cards and the AI replied")


if __name__ == "__main__":
    main()
