"""The Court Cup: an eight-slot bracket, three rounds, seven rivals.

The player fills slot 0 and plays one match in each round. The other matches of
a round are decided by the rules: both seats are played by the built-in AI
(``facade.Match.simulate``), so the bracket is a real result, not a die roll.
The other matches of a round resolve when the Cup screen opens, so the wait
sits on that screen and never in the middle of the player's own match.

The rules own the gold and the packs; this module only calls them.
"""

from __future__ import annotations

import random
import time

from app import data, storage

STATE_FILE = "court_cup.json"

CUP_NAME = "Court Cup"
ENTRY_FEE = 1000
SLOTS = 8
ROUND_NAMES = ["Quarterfinal", "Semifinal", "Final"]

CHAMPION_PRIZE = 3000
PACK_PRIZE = 1  # standard card packs handed over with the Cup
KEY_PRIZE = 1  # Golden Keys handed over to the champion
# Gold for the round the run ended in (1 = lost the quarterfinal).
LOSS_PRIZE = {1: 200, 2: 600, 3: 1200}


def load() -> dict | None:
    """The saved Cup, or None. A finished Cup is still returned: it shows the result."""
    state = storage.read_json(STATE_FILE)
    if not isinstance(state, dict) or not state.get("slots"):
        return None
    return state


def save(state: dict | None) -> None:
    storage.write_json(STATE_FILE, {} if state is None else state)


def clear() -> None:
    save(None)


def leave() -> None:
    """Walk away: no prize, the Cup is gone."""
    clear()


# ── a fresh Cup ────────────────────────────────────────────────────────────
def rivals(count: int) -> list[dict]:
    """Rivals for the bracket, drawn from the AI roster."""
    roster = [row for row in data.opponents() if row.get("deck")]
    if len(roster) < count:
        return []
    return random.sample(roster, count)


def enter(deck_id: str) -> dict:
    """Pay the fee and start a Cup. Returns the state, or its ``error``."""
    current = load()
    if current and current.get("active"):
        return {"error": "Finish or leave the Cup you are in first."}
    balance = data.currency()
    if balance < ENTRY_FEE:
        return {"error": f"The entry fee is {ENTRY_FEE} gold. You have {balance}."}
    picked = rivals(SLOTS - 1)
    if not picked:
        return {"error": "No rivals are free for a Cup right now."}
    try:
        data.spend(ENTRY_FEE)
    except Exception as exc:
        print(f"[cup] fee failed: {exc}")
        return {"error": f"The entry fee could not be paid: {exc}"}

    slots = [{"name": "You", "deck": str(deck_id), "you": True}]
    for rival in picked:
        slots.append({"name": rival["name"], "deck": str(rival.get("deck", "")),
                      "difficulty": rival.get("difficulty", ""), "you": False})
    state = {
        "deck_id": str(deck_id),
        "slots": slots,
        "rounds": [],
        "round": 1,
        "results": [],
        "active": True,
        "finished": False,
        "won": False,
        "prize": 0,
        "seed": random.randrange(1, 10_000),
    }
    _open_round(state)
    save(state)
    return state


# ── the bracket ────────────────────────────────────────────────────────────
def _open_round(state: dict) -> None:
    """Pair the round's slots. Round one shuffles; later rounds take the winners."""
    slots = state["slots"]
    if state["round"] == 1:
        order = list(range(len(slots)))
        random.Random(state.get("seed")).shuffle(order)
    else:
        previous = state["rounds"][-1]["matches"]
        order = [match["winner"] for match in previous]
        order = [slot for slot in order if slot is not None]
    matches = []
    for index in range(0, len(order), 2):
        matches.append({"a": order[index], "b": order[index + 1], "winner": None})
    state["rounds"].append({"matches": matches})


def current_round(state: dict | None) -> dict:
    state = state or {}
    rounds = state.get("rounds") or []
    index = int(state.get("round", 1)) - 1
    return rounds[index] if 0 <= index < len(rounds) else {}


def player_match(state: dict | None) -> dict | None:
    """The match the player is in this round."""
    for match in current_round(state).get("matches") or []:
        if 0 in (match["a"], match["b"]):
            return match
    return None


def slot(state: dict, index: int) -> dict:
    slots = (state or {}).get("slots") or []
    return slots[index] if 0 <= index < len(slots) else {"name": "A rival", "deck": ""}


def opponent_of(state: dict, match: dict) -> dict:
    """The rival in a match the player is in."""
    other = match["b"] if match["a"] == 0 else match["a"]
    return slot(state, other)


def current_rival(state: dict | None) -> dict | None:
    """The rival you play next, or None when the run is over."""
    state = state or {}
    if not state.get("active"):
        return None
    match = player_match(state)
    if not match:
        return None
    return opponent_of(state, match)


def pending(state: dict | None) -> int:
    """How many AI matches this round still need a result (not the player's)."""
    return sum(1 for match in current_round(state).get("matches") or []
               if match["winner"] is None and 0 not in (match["a"], match["b"]))


# ── results ────────────────────────────────────────────────────────────────
def record(won: bool) -> dict:
    """Record the player's match and move the run on.

    Returns ``{"message", "finished", "prize", "won"}``. The other matches of
    the round are resolved by :func:`resolve_round`.
    """
    state = load()
    if not state or not state.get("active"):
        return {"message": "", "finished": False, "prize": 0, "won": False}

    match = player_match(state)
    if match is None or match["winner"] is not None:
        return {"message": "", "finished": False, "prize": 0, "won": False}
    # The player is slot 0, which is not always side "a" of their match.
    other = match["b"] if match["a"] == 0 else match["a"]
    match["winner"] = 0 if won else other
    state.setdefault("results", []).append("win" if won else "loss")
    played = int(state.get("round", 1))

    if not won:
        prize = LOSS_PRIZE.get(played, 0)
        state.update({"active": False, "finished": True, "won": False, "prize": prize})
        save(state)
        _pay(prize)
        return {"message": f"The Cup ends in the {ROUND_NAMES[played - 1].lower()}. "
                           f"You take {prize} gold.",
                "finished": True, "prize": prize, "won": False}

    if played >= len(ROUND_NAMES):
        state.update({"active": False, "finished": True, "won": True,
                      "prize": CHAMPION_PRIZE, "keys": KEY_PRIZE})
        save(state)
        _pay(CHAMPION_PRIZE, packs=PACK_PRIZE, keys=KEY_PRIZE)
        return {"message": (f"The Court Cup is yours: {CHAMPION_PRIZE} gold, "
                           f"a card pack and a Golden Key."),
                "finished": True, "prize": CHAMPION_PRIZE, "won": True}

    state["round"] = played + 1
    _open_round(state)
    save(state)
    return {"message": f"{ROUND_NAMES[played - 1]} won. The "
                       f"{ROUND_NAMES[played].lower()} is next.",
            "finished": False, "prize": 0, "won": True}


def resolve_round(state: dict | None = None) -> dict:
    """Play out the matches this round that the player is not in.

    Both seats are played by the built-in AI. Slow on a phone (a few seconds per
    match), so call it while the Cup screen says it is resolving.
    """
    state = state or load()
    if not state:
        return {"resolved": 0, "seconds": 0.0}
    started = time.time()
    resolved = 0
    for match in current_round(state).get("matches") or []:
        if match["winner"] is not None or 0 in (match["a"], match["b"]):
            continue
        side = _simulate(slot(state, match["a"]), slot(state, match["b"]))
        match["winner"] = match["a"] if side == 0 else match["b"]
        resolved += 1
    if resolved:
        save(state)
    return {"resolved": resolved, "seconds": round(time.time() - started, 1), "state": state}


def _simulate(a: dict, b: dict) -> int:
    """One AI-vs-AI match. Returns 0 when slot ``a`` wins, 1 when slot ``b`` does."""
    try:
        from engine import facade

        match = facade.start_match(str(a.get("deck", "")), str(b.get("deck", "")),
                                   seed=random.randrange(1, 100_000)).begin()
        match.simulate()
        winner = match.winner
    except Exception as exc:
        print(f"[cup] sim failed: {exc}")
        winner = None
    if winner == "USER":
        return 0
    if winner == "OP":
        return 1
    return 0 if random.random() < 0.5 else 1


def _pay(gold: int, packs: int = 0, keys: int = 0) -> None:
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
    if keys:
        try:
            data.add_item("golden_key", keys)
        except Exception as exc:
            print(f"[cup] key failed: {exc}")


# ── what the screen draws ──────────────────────────────────────────────────
def short_name(name: str) -> str:
    """The first part of a rival's name, so two fit on one row."""
    text = str(name or "")
    for cut in (" of ", ", ", " the "):
        text = text.split(cut)[0]
    return text.strip() or "Rival"


def bracket(state: dict | None) -> list[dict]:
    """The three rounds as rows: names, results and whose match is next."""
    state = state or {}
    rows = []
    rounds = state.get("rounds") or []
    current = int(state.get("round", 1)) - 1
    for index, round_data in enumerate(rounds):
        matches = []
        for match in round_data.get("matches") or []:
            a = slot(state, match["a"])["name"]
            b = slot(state, match["b"])["name"]
            winner = match["winner"]
            matches.append({
                "a": a,
                "b": b,
                "winner": None if winner is None else slot(state, winner)["name"],
                "mine": 0 in (match["a"], match["b"]),
                "live": index == current and winner is None,
            })
        rows.append({"name": ROUND_NAMES[index], "matches": matches,
                     "done": index < current or all(m["winner"] for m in matches)})
    return rows


def entry_prize(state: dict | None) -> str:
    """One line about what the run is worth from here."""
    state = state or {}
    played = int(state.get("round", 1))
    return f"Win it all: {CHAMPION_PRIZE} gold, a card pack and a Golden Key."
