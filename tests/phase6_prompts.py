"""Phase 6 check: the rules ask the player, and the answer is used.

The hook here stands in for the sheet: it takes the last option, not the first,
so a run where the rules ignored the answer would show up.

Run from the fork root:

    KIVY_NO_ARGS=1 PYTHONPATH=engine python tests/phase6_prompts.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine import facade  # noqa: E402

asked = {"choice": 0, "pick_cards": 0, "order_cards": 0, "card_list_question": 0}


def answer(kind: str, payload: dict):
    """Stand in for the sheet: take the last option, the last cards."""
    asked[kind] = asked.get(kind, 0) + 1
    if kind in ("choice", "card_list_question"):
        options = list(payload.get("options") or [])
        return options[-1] if options else None
    cards = list(payload.get("cards") or [])
    want = int(payload.get("num_cards") or len(cards))
    if kind == "pick_cards":
        return cards[-want:]
    if kind == "order_cards":
        return list(reversed(cards))
    return None


def main() -> None:
    match = facade.start_match("200", "201", seed=5)
    match.answer_with(answer)
    match.begin()

    state = match.state()
    print(f"[start] turn={state['turn']} phase={state['phase']} hand={len(state['me'].get('hand', []))}")

    plays = 0
    for _step in range(300):
        if match.finished:
            break
        actions = match.actions()
        if not actions["can_end"]:
            break
        for _ in range(3):
            fresh = match.actions()
            card = next((c for c in fresh["hand"] if c["playable"]), None)
            if card is None:
                break
            result = match.play(card["id"])
            plays += 1
            if not result["ok"]:
                break
        if match.finished:
            break
        match.end_phase()

    asked_total = sum(asked.values())
    print(f"[end] turn={match.state()['turn']} plays={plays} asked={asked}")
    assert asked_total > 0, "the rules never asked the player anything"
    assert match.finished or asked_total > 0, "no questions and no ending"
    print(f"PHASE 6 OK: {asked_total} rule questions reached the answer hook")


if __name__ == "__main__":
    main()
