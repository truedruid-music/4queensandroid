"""Deck Power registry loader.

Single access point for the Deck Power data in ``deck_powers.json`` (project root
in dev, RO archive when packaged). Deliberately free of Kivy/UI imports so the
headless AI-sim tests, the engine, and the deckbuilder can all use it.

The registry holds names, mana costs, effect quantities and display text. Costs and
effect numbers are meant to be tuned by editing the JSON, not by touching Python.

Usage::

    from deck_power_loader import resolve_power, power_definition, can_afford

    key = resolve_power(deck_dict.get("deck_fx"))     # unknown -> "Scrounger"
    definition = power_definition(key)
    if can_afford(definition["cost"], player.mana_pool):
        ...
"""

import json

import game_assets

# Mana color keys, in the canonical display/tie-break order used across the game.
MANA_COLORS = ("WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW")

# Human-readable color names for cost text / picker rows.
COLOR_LABELS = {
    "WHITE": "White",
    "BLACK": "Black",
    "PINK": "Pink",
    "GREEN": "Green",
    "BLUE": "Blue",
    "YELLOW": "Yellow",
}

# The "any color" cost key. Kept out of MANA_COLORS so callers can distinguish
# a flexible cost from a specific color.
ANY_KEY = "any"

# Effect kinds the current resolvers implement. Unknown kinds are tolerated at
# load time (a future set may add one) but should log and no-op when resolved.
KNOWN_EFFECT_KINDS = (
    "scrounge",
    "surge",
    "dream",
    "peak",
    "gather",
    "recycle_used",
    "sacrifice_and_draw",
    "spark",
    "silence_charm",
    # Boss powers (ai_only, spec: boss-deck-powers-spec.md §5).
    "boss_dream_recall",
    "boss_hand_tuck",
    "boss_bounce_charm",
    "boss_silence_charms",
    "boss_tutor_heroine",
    "boss_copy_last_card",
)

# Hard fallback if the registry cannot be read at all. Gameplay must never crash
# because the data file is missing, so every resolver path funnels through
# resolve_power() and this constant is the last resort.
FALLBACK_POWER = "Scrounger"

_registry = None


class DeckPowerDataError(ValueError):
    """Raised when deck_powers.json is missing or structurally invalid."""


# ---------------------------------------------------------------------------
#  Loading + validation
# ---------------------------------------------------------------------------

def _validate(registry):
    """Raise DeckPowerDataError if the registry is structurally unusable.

    Fails loudly here (at load) rather than silently no-op'ing mid-match.
    """
    if not isinstance(registry, dict):
        raise DeckPowerDataError("deck_powers.json must contain a JSON object")

    powers = registry.get("powers")
    if not isinstance(powers, dict) or not powers:
        raise DeckPowerDataError("deck_powers.json is missing a non-empty 'powers' object")

    default = registry.get("default_power")
    if not default:
        raise DeckPowerDataError("deck_powers.json is missing 'default_power'")
    if default not in powers:
        raise DeckPowerDataError(
            f"default_power {default!r} is not defined in 'powers'"
        )

    order = registry.get("display_order")
    if not isinstance(order, list) or not order:
        raise DeckPowerDataError("deck_powers.json is missing a non-empty 'display_order' list")
    unknown = [name for name in order if name not in powers]
    if unknown:
        raise DeckPowerDataError(f"display_order references undefined powers: {unknown}")
    # Powers outside display_order are legal, but only as AI-only boss powers:
    # they must never be reachable from the player's Deckbuilder picker.
    missing = [
        name for name in powers
        if name not in order and not (isinstance(powers[name], dict) and powers[name].get("ai_only"))
    ]
    if missing:
        raise DeckPowerDataError(f"powers missing from display_order: {missing}")
    if len(set(order)) != len(order):
        raise DeckPowerDataError("display_order contains duplicates")

    for name, power in powers.items():
        where = f"power {name!r}"
        if not isinstance(power, dict):
            raise DeckPowerDataError(f"{where} must be an object")

        for key in ("display_name", "icon", "cost", "effect", "text", "short_text", "sfx"):
            if key not in power:
                raise DeckPowerDataError(f"{where} is missing required key {key!r}")

        for flag in ("ai_only", "auto"):
            if flag in power and not isinstance(power[flag], bool):
                raise DeckPowerDataError(f"{where} {flag!r} must be a boolean")

        # A power that is not offered to the player must say so explicitly.
        if name not in order and not power.get("ai_only"):
            raise DeckPowerDataError(
                f"{where} is outside display_order and must set \"ai_only\": true"
            )

        icon = power["icon"]
        if not isinstance(icon, str) or not icon.strip():
            raise DeckPowerDataError(f"{where} 'icon' must be a non-empty filename string")
        if "/" in icon or "\\" in icon:
            raise DeckPowerDataError(
                f"{where} 'icon' must be a bare filename inside flats/pngs, got {icon!r}"
            )

        cost = power["cost"]
        if not isinstance(cost, dict) or not cost:
            raise DeckPowerDataError(f"{where} has an empty or non-object 'cost'")
        for color, amount in cost.items():
            if color != ANY_KEY and color not in MANA_COLORS:
                raise DeckPowerDataError(
                    f"{where} has unknown cost key {color!r} "
                    f"(expected {ANY_KEY!r} or one of {list(MANA_COLORS)})"
                )
            if not isinstance(amount, int) or isinstance(amount, bool) or amount < 0:
                raise DeckPowerDataError(
                    f"{where} cost for {color!r} must be a non-negative integer, got {amount!r}"
                )
            # Free is reserved for automatic powers (Undertow); everything a
            # player can buy must cost mana.
            if amount == 0 and not power.get("auto"):
                raise DeckPowerDataError(
                    f"{where} cost for {color!r} may only be 0 when \"auto\": true"
                )

        effect = power["effect"]
        if not isinstance(effect, dict) or not effect.get("kind"):
            raise DeckPowerDataError(f"{where} has a non-object or kind-less 'effect'")

        requires = power.get("requires")
        if requires is not None and not isinstance(requires, str):
            raise DeckPowerDataError(f"{where} 'requires' must be null or a string")


def load_registry(force_reload=False):
    """Return the validated Deck Power registry (cached).

    Raises DeckPowerDataError if the file is missing or malformed.
    """
    global _registry
    if _registry is not None and not force_reload:
        return _registry

    try:
        raw = game_assets.deck_powers_bytes()
    except Exception as exc:  # missing file, archive failure, ...
        raise DeckPowerDataError(f"could not read deck_powers.json: {exc}") from exc

    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise DeckPowerDataError(f"deck_powers.json is not valid JSON: {exc}") from exc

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

def default_power_name():
    """The power used whenever a deck has none recorded (Scrounger)."""
    try:
        return load_registry()["default_power"]
    except DeckPowerDataError:
        return FALLBACK_POWER


def power_names():
    """Power keys in picker/display order."""
    try:
        return list(load_registry()["display_order"])
    except DeckPowerDataError:
        return [FALLBACK_POWER]


def get_power(name):
    """Return the power definition dict, or None if `name` is unknown."""
    if not name:
        return None
    try:
        return load_registry()["powers"].get(str(name).strip())
    except DeckPowerDataError:
        return None


def is_valid_power(name):
    return get_power(name) is not None


def is_ai_only(name):
    """Whether `name` is a boss power the player may never equip."""
    definition = get_power(name)
    return bool(definition and definition.get("ai_only"))


def is_auto(name):
    """Whether `name` fires itself (no activation button, no mana payment)."""
    definition = get_power(name)
    return bool(definition and definition.get("auto"))


def boss_power_names():
    """Boss power keys, in registry order (stable for tests and tooling)."""
    try:
        powers = load_registry()["powers"]
    except DeckPowerDataError:
        return []
    return [name for name, definition in powers.items()
            if isinstance(definition, dict) and definition.get("ai_only")]


def resolve_power(name):
    """Return a usable power key.

    Unknown, blank, or None values fall back to the default power so an old deck
    (or a bad XML value) always plays as Scrounger rather than breaking a match.
    """
    if is_valid_power(name):
        return str(name).strip()
    return default_power_name()


def resolve_player_power(name):
    """Resolve a power for a *player* deck.

    Boss powers are AI-only, so a hand-edited or corrupted XML asking for one
    falls back to the default instead of handing a player a boss power.
    """
    key = str(name).strip() if name else ""
    if is_valid_power(key) and not is_ai_only(key):
        return key
    return default_power_name()


def power_definition(name):
    """Resolved definition for `name`. Never returns None."""
    definition = get_power(name)
    if definition is not None:
        return definition
    return get_power(default_power_name()) or {}


def display_name(name):
    return power_definition(name).get("display_name", resolve_power(name))


def text_of(name):
    return power_definition(name).get("text", "")


def short_text_of(name):
    return power_definition(name).get("short_text", "")


def cost_of(name):
    return power_definition(name).get("cost", {})


def effect_of(name):
    return power_definition(name).get("effect", {})


def effect_kind(name):
    return effect_of(name).get("kind")


def sfx_of(name):
    return power_definition(name).get("sfx")


def requires_of(name):
    """Extra requirement key ('charm') or None."""
    return power_definition(name).get("requires")


def icon_filename(name):
    """Bare icon filename declared for `name` (e.g. 'Scrounger_FX.png')."""
    return power_definition(name).get("icon", "") or ""


def icon_path(name):
    """Absolute path to the power's icon inside card_art/flats/pngs.

    Returns "" when the asset is missing so callers degrade to text-only UI
    instead of raising. Resolved through game_assets so packaged builds read
    from the extracted archive and dev reads from the project tree.
    """
    filename = icon_filename(name)
    if not filename:
        return ""
    try:
        import os
        path = game_assets.card_art_path("flats/pngs/" + filename)
    except Exception:
        return ""
    return path if os.path.exists(path) else ""


def icon_exists(name):
    """Whether the power's icon asset is present on disk."""
    return bool(icon_path(name))


def keywords_of(name):
    return list(power_definition(name).get("keywords", []))


# ---------------------------------------------------------------------------
#  Cost helpers
# ---------------------------------------------------------------------------

def cost_items(cost):
    """[(key, amount)] for a cost dict in stable display order.

    'any' first, then colors in MANA_COLORS order. Unknown keys are dropped.
    """
    if not cost:
        return []
    items = []
    if ANY_KEY in cost:
        items.append((ANY_KEY, int(cost[ANY_KEY])))
    for color in MANA_COLORS:
        if color in cost:
            items.append((color, int(cost[color])))
    return items


def cost_total(cost):
    """Total mana required, counting flexible 'any' mana."""
    return sum(amount for _key, amount in cost_items(cost))


def required_colors(cost):
    """Specific colors the cost demands (excludes 'any')."""
    return [color for color, _amount in cost_items(cost) if color != ANY_KEY]


def any_amount(cost):
    """How much of the cost is flexible 'any mana'."""
    return int((cost or {}).get(ANY_KEY, 0))


def cost_text(cost):
    """Human-readable cost, e.g. '4 of any Mana' or '2 Black Mana'.

    A mixed cost joins with ' + ': '2 Black Mana + 1 of any Mana'.
    """
    parts = []
    for key, amount in cost_items(cost):
        if key == ANY_KEY:
            parts.append(f"{amount} of any Mana")
        else:
            label = COLOR_LABELS.get(key, key.title())
            parts.append(f"{amount} {label} Mana")
    return " + ".join(parts)


def cost_pips(cost):
    """[(color_key_or_'any', amount)] for rendering cost pips in the UI."""
    return list(cost_items(cost))


def can_afford(cost, mana_pool):
    """Whether `mana_pool` can pay `cost` in full.

    Specific colors must be covered by that color; the flexible 'any' portion
    must be coverable by whatever is left over. Pure affordability check -- no
    girl cost, no cost modifiers.
    """
    if not cost:
        return True
    pool = mana_pool or {}

    remaining = {}
    for color in MANA_COLORS:
        try:
            remaining[color] = max(0, int(pool.get(color, 0) or 0))
        except (TypeError, ValueError):
            remaining[color] = 0

    for color in required_colors(cost):
        need = int(cost[color])
        if remaining.get(color, 0) < need:
            return False
        remaining[color] -= need

    return sum(remaining.values()) >= any_amount(cost)


def any_payment_options(cost, mana_pool):
    """Which colors can contribute to the flexible 'any' portion.

    Returns {color: amount_available_after_specific_costs}. Only colors with a
    positive remainder are included.
    """
    pool = mana_pool or {}
    remaining = {}
    for color in MANA_COLORS:
        try:
            remaining[color] = max(0, int(pool.get(color, 0) or 0))
        except (TypeError, ValueError):
            remaining[color] = 0

    for color in required_colors(cost):
        remaining[color] = max(0, remaining[color] - int(cost[color]))

    return {color: amount for color, amount in remaining.items() if amount > 0}


def greedy_any_split(cost, mana_pool):
    """Auto-allocate the flexible portion: largest pools first, then MANA_COLORS.

    Used by the AI/sim (which never open the mana-allocation prompt) and as the
    forced split when only one allocation is possible. Returns {color: amount} or
    None when the cost cannot be afforded at all.
    """
    if not can_afford(cost, mana_pool):
        return None

    remaining = any_payment_options(cost, mana_pool)
    needed = any_amount(cost)
    allocation = {}

    if needed <= 0:
        return allocation

    # Sort by available amount desc, then canonical color order for determinism.
    order = sorted(
        remaining.items(),
        key=lambda pair: (-pair[1], MANA_COLORS.index(pair[0])),
    )
    for color, available in order:
        if needed <= 0:
            break
        take = min(available, needed)
        if take:
            allocation[color] = take
            needed -= take

    return allocation if needed <= 0 else None
