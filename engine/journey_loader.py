"""Journey registry loader.

Single access point for the Journey data in ``journeys.json`` (project root in
dev, RO archive when packaged). Deliberately free of Kivy/UI imports so the
headless AI-sim, the engine, and the tests can all use it.

The registry holds two pools:

* ``journeys`` -- the shared per-match objectives both players race.
* ``rewards``  -- the prize options offered to whoever completes a Journey.

Timings (unlock turn, repeat gap, option count) deliberately live in Python
(``journey_tracker``), not here: they are logic, not content.

Usage::

    from journey_loader import journey_by_id, rewards, weight_of

    journey = journey_by_id("pyre")
    for reward in rewards():
        ...
"""

import json

import game_assets

# Objective kinds the tracker implements. Anything else is a data error.
OBJECTIVE_KINDS = (
    "PLAY_TYPE",    # plays of one card type
    "PLAY_TOTAL",   # any card plays
    "TURN_PLAYS",   # plays within a single turn
    "USED_TYPE",    # cards of one type sent to a Used pile
    "USED_TOTAL",   # any cards sent to a Used pile
    "DRAW_TOTAL",   # any cards drawn (deck -> hand)
)

# Kinds that name a card type.
TYPED_OBJECTIVE_KINDS = ("PLAY_TYPE", "USED_TYPE")

CARD_TYPES = ("HEROINE", "ACTION", "EVENT", "ITEM", "CHARM")

# Weight used when a reward omits the field.
DEFAULT_WEIGHT = 1

_registry = None


class JourneyDataError(ValueError):
    """Raised when journeys.json is missing or structurally invalid."""


# ---------------------------------------------------------------------------
#  Loading + validation
# ---------------------------------------------------------------------------

def _positive_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _require_text(where, obj, key):
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise JourneyDataError(f"{where} is missing a non-empty {key!r}")
    return value


def _validate_objective(where, objective):
    if not isinstance(objective, dict):
        raise JourneyDataError(f"{where} must be an object")

    kind = objective.get("kind")
    if kind not in OBJECTIVE_KINDS:
        raise JourneyDataError(
            f"{where} has unknown kind {kind!r} (expected one of {list(OBJECTIVE_KINDS)})"
        )

    if not _positive_int(objective.get("count")):
        raise JourneyDataError(
            f"{where} 'count' must be a positive integer, got {objective.get('count')!r}"
        )

    if kind in TYPED_OBJECTIVE_KINDS:
        card_type = objective.get("card_type")
        if card_type not in CARD_TYPES:
            raise JourneyDataError(
                f"{where} needs a 'card_type' from {list(CARD_TYPES)}, got {card_type!r}"
            )


def _validate_journey(where, journey):
    if not isinstance(journey, dict):
        raise JourneyDataError(f"{where} must be an object")

    _require_text(where, journey, "id")
    _require_text(where, journey, "name")
    _require_text(where, journey, "text")

    objectives = journey.get("objectives")
    if not isinstance(objectives, list) or not objectives:
        raise JourneyDataError(f"{where} needs a non-empty 'objectives' list")

    for index, objective in enumerate(objectives):
        _validate_objective(f"{where} objective {index}", objective)


def _validate_reward(where, reward):
    if not isinstance(reward, dict):
        raise JourneyDataError(f"{where} must be an object")

    _require_text(where, reward, "id")
    _require_text(where, reward, "text")

    effect = reward.get("effect")
    if not isinstance(effect, dict) or not effect.get("kind"):
        raise JourneyDataError(f"{where} has a non-object or kind-less 'effect'")

    weight = reward.get("weight", DEFAULT_WEIGHT)
    if not _positive_int(weight):
        raise JourneyDataError(f"{where} 'weight' must be a positive integer, got {weight!r}")


def _check_unique_ids(where, entries):
    seen = set()
    for entry in entries:
        entry_id = entry.get("id")
        if entry_id in seen:
            raise JourneyDataError(f"duplicate {where} id {entry_id!r}")
        seen.add(entry_id)


def _validate(registry):
    """Raise JourneyDataError if the registry is structurally unusable.

    Fails loudly here (at load) rather than silently no-op'ing mid-match.
    """
    if not isinstance(registry, dict):
        raise JourneyDataError("journeys.json must contain a JSON object")

    journeys = registry.get("journeys")
    if not isinstance(journeys, list) or not journeys:
        raise JourneyDataError("journeys.json is missing a non-empty 'journeys' list")

    rewards = registry.get("rewards")
    if not isinstance(rewards, list) or not rewards:
        raise JourneyDataError("journeys.json is missing a non-empty 'rewards' list")

    for index, journey in enumerate(journeys):
        _validate_journey(f"journey {index}", journey)
    for index, reward in enumerate(rewards):
        _validate_reward(f"reward {index}", reward)

    _check_unique_ids("journey", journeys)
    _check_unique_ids("reward", rewards)


def load_registry(force_reload=False):
    """Return the validated Journey registry (cached).

    Raises JourneyDataError if the file is missing or malformed.
    """
    global _registry
    if _registry is not None and not force_reload:
        return _registry

    try:
        raw = game_assets.journeys_bytes()
    except Exception as exc:  # missing file, archive failure, ...
        raise JourneyDataError(f"could not read journeys.json: {exc}") from exc

    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise JourneyDataError(f"journeys.json is not valid JSON: {exc}") from exc

    _validate(data)
    _registry = data
    return _registry


def clear_cache():
    """Drop the cached registry (tests / hot-reload)."""
    global _registry
    _registry = None


# ---------------------------------------------------------------------------
#  Lookup
# ---------------------------------------------------------------------------

def journeys():
    """All Journey definitions, in file order. Empty list if the data is broken.

    The tracker disables itself on an empty pool rather than crashing a match.
    """
    try:
        return list(load_registry()["journeys"])
    except JourneyDataError:
        return []


def rewards():
    """All reward definitions, in file order. Empty list if the data is broken."""
    try:
        return list(load_registry()["rewards"])
    except JourneyDataError:
        return []


def journey_ids():
    return [journey["id"] for journey in journeys()]


def reward_ids():
    return [reward["id"] for reward in rewards()]


def journey_by_id(journey_id):
    """Return the Journey definition, or None if unknown."""
    if not journey_id:
        return None
    for journey in journeys():
        if journey["id"] == journey_id:
            return journey
    return None


def reward_by_id(reward_id):
    """Return the reward definition, or None if unknown."""
    if not reward_id:
        return None
    for reward in rewards():
        if reward["id"] == reward_id:
            return reward
    return None


def name_of(journey_id):
    journey = journey_by_id(journey_id)
    return journey["name"] if journey else ""


def text_of(journey_id):
    journey = journey_by_id(journey_id)
    return journey["text"] if journey else ""


def objectives_of(journey_id):
    journey = journey_by_id(journey_id)
    return list(journey["objectives"]) if journey else []


def weight_of(reward):
    """Relative draw weight of a reward dict (default 1)."""
    if not isinstance(reward, dict):
        return DEFAULT_WEIGHT
    weight = reward.get("weight", DEFAULT_WEIGHT)
    return weight if _positive_int(weight) else DEFAULT_WEIGHT


def effect_of(reward_id):
    reward = reward_by_id(reward_id)
    return dict(reward["effect"]) if reward else {}


def text_of_reward(reward_id):
    reward = reward_by_id(reward_id)
    return reward["text"] if reward else ""


# ---------------------------------------------------------------------------
#  Eligibility (deck / pile dependent rewards)
# ---------------------------------------------------------------------------

def requirement_of(reward):
    """Describe what a reward needs to be worth offering.

    Returns a dict that the tracker evaluates against the completer's board:

    ``{"card_type": "CHARM"}``  -- a weave reward, needs that type in deck
    ``{"needs_used": True}``    -- needs a non-empty Used pile
    ``{"min_deck": 4}``         -- needs at least N cards in deck
    ``{}``                      -- always offerable

    Kept here (not in the tracker) so content changes stay in one file.
    """
    if not isinstance(reward, dict):
        return {}

    effect = reward.get("effect") or {}
    kind = effect.get("kind")

    if kind == "weave":
        return {"card_type": effect.get("card_type")}

    if kind in ("used_to_hand", "recycle_used", "flip_used", "recover_used"):
        return {"needs_used": True}

    if kind == "pluck":
        try:
            return {"min_deck": int(effect.get("from_deck", 1))}
        except (TypeError, ValueError):
            return {"min_deck": 1}

    return {}
