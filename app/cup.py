"""The Court Cup: four rivals in a row, one match each.

A run is one entry fee, then four matches. Win all four and the Cup and the
prize are yours. Lose one and the run ends with the prize for the round you
reached. The run is saved in a small JSON file, so it survives a restart.

The rules own the gold and the packs; this module only calls them.
"""

from __future__ import annotations

import random

from app import data, storage

STATE_FILE = "court_cup.json"

CUP_NAME = "Court Cup"
ENTRY_FEE = 1000
ROUNDS = 4
WIN_PRIZE = 2000
PACK_PRIZE = 1  # standard card packs handed over with a Cup win

# Gold for the round the run ended in (1 = lost the first match).
LOSS_PRIZE = {1: 150, 2: 300, 3: 500, 4: 900}


def load() -> dict | None:
    """The saved Cup, or None. A finished Cup is still returned: it shows the result."""
    state = storage.read_json(STATE_FILE)
    if not isinstance(state, dict) or not state.get("rivals"):
        return None
    return state


def save(state: dict | None) -> None:
    if state is None:
        storage.write_json(STATE_FILE, {})
        return
    storage.write_json(STATE_FILE, state)


def clear() -> None:
    save(None)


def rivals() -> list[dict]:
    """Four rivals for a fresh Cup, drawn from the AI roster."""
    roster = [row for row in data.opponents() if row.get("deck")]
    if len(roster) < ROUNDS:
        return []
    return random.sample(roster, ROUNDS)


def enter(deck_id: str) -> dict:
    """Pay the fee and start a Cup. Returns the state, or an error string."""
    if load() and (load() or {}).get("active"):
        return {"error": "Finish or leave the Cup you are in first."}
    balance = data.currency()
    if balance < ENTRY_FEE:
        return {"error": f"The entry fee is {ENTRY_FEE} gold. You have {balance}."}
    picked = rivals()
    if not picked:
        return {"error": "No rivals are free for a Cup right now."}
    try:
        data.spend(ENTRY_FEE)
    except Exception as exc:
        print(f"[cup] fee failed: {exc}")
        return {"error": f"The entry fee could not be paid: {exc}"}
    state = {
        "deck_id": str(deck_id),
        "round": 1,
        "rivals": [{"id": str(r["id"]), "name": r["name"],
                    "deck": str(r.get("deck", "")),
                    "difficulty": r.get("difficulty", "")} for r in picked],
        "results": [],
        "active": True,
        "finished": False,
        "won": False,
        "prize": 0,
    }
    save(state)
    return state


def current_rival(state: dict | None) -> dict | None:
    """The rival you play next, or None when the run is over."""
    state = state or {}
    if not state.get("active"):
        return None
    index = int(state.get("round", 1)) - 1
    rivals_list = state.get("rivals") or []
    if 0 <= index < len(rivals_list):
        return rivals_list[index]
    return None


def record(won: bool) -> dict:
    """Record the result of the round you just played and pay out if the run ends.

    Returns ``{"message": str, "finished": bool, "prize": int, "won": bool}``.
    """
    state = load()
    if not state or not state.get("active"):
        return {"message": "", "finished": False, "prize": 0, "won": False}

    state.setdefault("results", []).append("win" if won else "loss")
    played = int(state.get("round", 1))

    if not won:
        prize = LOSS_PRIZE.get(played, 0)
        state.update({"active": False, "finished": True, "won": False, "prize": prize})
        save(state)
        _pay(prize)
        return {"message": f"The run ends in round {played}. You take {prize} gold.",
                "finished": True, "prize": prize, "won": False}

    if played >= ROUNDS:
        state.update({"active": False, "finished": True, "won": True, "prize": WIN_PRIZE})
        save(state)
        _pay(WIN_PRIZE, packs=PACK_PRIZE)
        return {"message": f"The Cup is yours: {WIN_PRIZE} gold and a card pack.",
                "finished": True, "prize": WIN_PRIZE, "won": True}

    state["round"] = played + 1
    save(state)
    return {"message": f"Round {played} won. Round {played + 1} is next.",
            "finished": False, "prize": 0, "won": True}


def _pay(gold: int, packs: int = 0) -> None:
    if gold:
        try:
            data.add_gold(gold)
        except Exception as exc:
            print(f"[cup] prize failed: {exc}")
    if packs:
        try:
            data.add_item("pack_standard", packs)
        except Exception as exc:
            print(f"[cup] pack failed: {exc}")


def leave() -> None:
    """Walk away: no prize, the Cup is gone."""
    clear()
