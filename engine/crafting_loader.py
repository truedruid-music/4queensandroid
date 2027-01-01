"""Crafting data loader.

Single access point for the Crafting data in ``crafting_data.json`` (project
root in dev, RO archive when packaged). Deliberately free of Kivy/UI imports so
the engine, the screens and the tests can all use it.

The registry holds material definitions, tier costs, recipe unlocks, dismantle
returns, the colour swap rule, the common drop roll rule and the per-opponent
drop colours. All numbers are meant to be tuned by editing the JSON, not by
touching Python.

Usage::

    from crafting_loader import material_by_id, tier_cost, opponent_colours

    material = material_by_id("mat_pink")
    cost = tier_cost(2)
    colours = opponent_colours(1)
"""

import json
import os

import game_assets

# Colour order used across the game: White, Black, Pink, Green, Blue.
COLOURS = ("white", "black", "pink", "green", "blue")

# Gift tiers that can be crafted and dismantled.
TIERS = (1, 2, 3)

# Material item ids use this prefix inside the inventory dict.
MATERIAL_PREFIX = "mat_"

_registry = None


class CraftingDataError(ValueError):
    """Raised when crafting_data.json is missing or structurally invalid."""


# ---------------------------------------------------------------------------
#  Validation helpers
# ---------------------------------------------------------------------------

def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _positive_int(value):
    return _is_int(value) and value > 0


def _non_negative_int(value):
    return _is_int(value) and value >= 0


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _require_text(where, obj, key):
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise CraftingDataError(f"{where} is missing a non-empty {key!r}")
    return value


def _validate_material(where, material):
    if not isinstance(material, dict):
        raise CraftingDataError(f"{where} must be an object")

    material_id = _require_text(where, material, "id")
    if not material_id.startswith(MATERIAL_PREFIX):
        raise CraftingDataError(
            f"{where} id {material_id!r} must start with {MATERIAL_PREFIX!r}"
        )
    _require_text(where, material, "name")

    kind = material.get("kind")
    if kind not in ("base", "colour"):
        raise CraftingDataError(
            f"{where} has unknown kind {kind!r} (expected 'base' or 'colour')"
        )

    icon = _require_text(where, material, "icon")
    if "/" in icon or "\\" in icon:
        raise CraftingDataError(
            f"{where} 'icon' must be a bare filename inside flats/pngs, got {icon!r}"
        )

    if kind == "colour":
        colour = material.get("colour")
        if colour not in COLOURS:
            raise CraftingDataError(
                f"{where} needs a 'colour' from {list(COLOURS)}, got {colour!r}"
            )


def _validate_materials(materials):
    if not isinstance(materials, list) or not materials:
        raise CraftingDataError("crafting_data.json is missing a non-empty 'materials' list")

    seen_ids = set()
    seen_colours = set()
    base_count = 0

    for index, material in enumerate(materials):
        _validate_material(f"material {index}", material)
        material_id = material["id"]
        if material_id in seen_ids:
            raise CraftingDataError(f"duplicate material id {material_id!r}")
        seen_ids.add(material_id)

        if material["kind"] == "base":
            base_count += 1
        else:
            colour = material["colour"]
            if material_id != MATERIAL_PREFIX + colour:
                raise CraftingDataError(
                    f"colour material {material_id!r} must be named "
                    f"{MATERIAL_PREFIX + colour!r}"
                )
            if colour in seen_colours:
                raise CraftingDataError(f"duplicate colour material for {colour!r}")
            seen_colours.add(colour)

    if base_count != 1:
        raise CraftingDataError(
            f"crafting_data.json needs exactly one base material, found {base_count}"
        )
    if not seen_colours:
        raise CraftingDataError("crafting_data.json needs at least one colour material")


def _validate_tiers(registry, key):
    table = registry.get(key)
    if not isinstance(table, dict):
        raise CraftingDataError(f"crafting_data.json is missing a '{key}' object")

    for tier in TIERS:
        entry = table.get(str(tier))
        if not isinstance(entry, dict):
            raise CraftingDataError(f"{key} is missing tier {tier}")
        if key == "tier_costs":
            if not _positive_int(entry.get("base")):
                raise CraftingDataError(
                    f"{key} tier {tier} 'base' must be a positive integer"
                )
            if not _positive_int(entry.get("colour")):
                raise CraftingDataError(
                    f"{key} tier {tier} 'colour' must be a positive integer"
                )
        elif key == "tier_unlocks":
            if not _non_negative_int(entry.get("heroines")):
                raise CraftingDataError(
                    f"{key} tier {tier} 'heroines' must be a non-negative integer"
                )
            affection = entry.get("affection")
            if not _is_int(affection) or not 0 <= affection <= 100:
                raise CraftingDataError(
                    f"{key} tier {tier} 'affection' must be 0..100"
                )
        elif key == "dismantle_returns":
            if not _non_negative_int(entry.get("base")):
                raise CraftingDataError(
                    f"{key} tier {tier} 'base' must be a non-negative integer"
                )
            if not _non_negative_int(entry.get("colour")):
                raise CraftingDataError(
                    f"{key} tier {tier} 'colour' must be a non-negative integer"
                )


def _validate_swap(swap):
    if not isinstance(swap, dict):
        raise CraftingDataError("crafting_data.json is missing a 'swap' object")
    if not _positive_int(swap.get("cost")):
        raise CraftingDataError("swap 'cost' must be a positive integer")
    if not _positive_int(swap.get("give")):
        raise CraftingDataError("swap 'give' must be a positive integer")


def _validate_drop_roll(rule):
    if not isinstance(rule, dict):
        raise CraftingDataError("crafting_data.json is missing a 'drop_roll' object")
    if not _positive_int(rule.get("base_max")):
        raise CraftingDataError("drop_roll 'base_max' must be a positive integer")
    chance = rule.get("colour_chance")
    if not _is_number(chance) or not 0 <= chance <= 1:
        raise CraftingDataError("drop_roll 'colour_chance' must be between 0 and 1")
    if not _non_negative_int(rule.get("minimum")):
        raise CraftingDataError("drop_roll 'minimum' must be a non-negative integer")


def _validate_opponent_drops(drops, known_colours):
    if not isinstance(drops, dict) or not drops:
        raise CraftingDataError(
            "crafting_data.json is missing a non-empty 'opponent_drops' object"
        )

    for key, colours in drops.items():
        where = f"opponent_drops[{key!r}]"
        if not isinstance(key, str) or not key.isdigit():
            raise CraftingDataError(f"{where} key must be an opponent id string")
        if not isinstance(colours, list) or len(colours) != 2:
            raise CraftingDataError(f"{where} must list exactly 2 colours")
        if colours[0] == colours[1]:
            raise CraftingDataError(f"{where} must list 2 different colours")
        for colour in colours:
            if colour not in COLOURS:
                raise CraftingDataError(
                    f"{where} has unknown colour {colour!r} (expected one of {list(COLOURS)})"
                )
            if colour not in known_colours:
                raise CraftingDataError(
                    f"{where} colour {colour!r} has no material in 'materials'"
                )

    opponent_ids = _opponent_ids()
    if opponent_ids is None:
        return
    missing = [str(oid) for oid in opponent_ids if str(oid) not in drops]
    if missing:
        raise CraftingDataError(
            f"opponent_drops is missing opponent ids: {missing}"
        )
    unknown = [key for key in drops if key.isdigit() and int(key) not in opponent_ids]
    if unknown:
        raise CraftingDataError(
            f"opponent_drops has unknown opponent ids: {unknown}"
        )


def _opponent_ids():
    """Opponent ids from ai_opponents.json, or None when it cannot be read."""
    try:
        raw = game_assets.ai_opponents_bytes()
        data = json.loads(raw.decode("utf-8"))
        return [int(opponent["id"]) for opponent in data.get("opponents", [])]
    except Exception:
        return None


def _validate(registry):
    """Raise CraftingDataError if the registry is structurally unusable."""
    if not isinstance(registry, dict):
        raise CraftingDataError("crafting_data.json must contain a JSON object")

    version = registry.get("version")
    if not _is_int(version) or version < 1:
        raise CraftingDataError("crafting_data.json needs a positive integer 'version'")

    _validate_materials(registry.get("materials"))
    _validate_tiers(registry, "tier_costs")
    _validate_tiers(registry, "tier_unlocks")
    _validate_tiers(registry, "dismantle_returns")
    _validate_swap(registry.get("swap"))
    _validate_drop_roll(registry.get("drop_roll"))

    known_colours = {
        material["colour"]
        for material in registry["materials"]
        if material["kind"] == "colour"
    }
    _validate_opponent_drops(registry.get("opponent_drops"), known_colours)


# ---------------------------------------------------------------------------
#  Loading
# ---------------------------------------------------------------------------

def load_registry(force_reload=False):
    """Return the validated Crafting registry (cached).

    Raises CraftingDataError if the file is missing or malformed.
    """
    global _registry
    if _registry is not None and not force_reload:
        return _registry

    try:
        raw = game_assets.crafting_bytes()
    except Exception as exc:
        raise CraftingDataError(f"could not read crafting_data.json: {exc}") from exc

    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise CraftingDataError(f"crafting_data.json is not valid JSON: {exc}") from exc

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

def materials():
    """All material definitions, in file order. Empty list if the data is broken."""
    try:
        return list(load_registry()["materials"])
    except CraftingDataError:
        return []


def material_ids():
    return [material["id"] for material in materials()]


def material_by_id(material_id):
    """Return the material definition, or None if unknown."""
    if not material_id:
        return None
    for material in materials():
        if material["id"] == material_id:
            return material
    return None


def material_by_colour(colour):
    """Return the colour material definition for `colour`, or None."""
    if not colour:
        return None
    for material in materials():
        if material["kind"] == "colour" and material.get("colour") == colour:
            return material
    return None


def colour_materials():
    """Colour material definitions in canonical colour order."""
    by_colour = {}
    for material in materials():
        if material["kind"] == "colour":
            by_colour[material["colour"]] = material
    return [by_colour[colour] for colour in COLOURS if colour in by_colour]


def base_material():
    """The base material definition, or None."""
    for material in materials():
        if material["kind"] == "base":
            return material
    return None


def base_material_id():
    base = base_material()
    return base["id"] if base else ""


def material_name(material_id):
    material = material_by_id(material_id)
    return material["name"] if material else ""


def material_colour(material_id):
    """Colour key for a colour material, or None for base/unknown."""
    material = material_by_id(material_id)
    if material and material["kind"] == "colour":
        return material.get("colour")
    return None


def icon_filename(material_id):
    material = material_by_id(material_id)
    return material["icon"] if material else ""


def icon_path(material_id):
    """Absolute path to the material icon inside card_art/flats/pngs.

    Returns "" when the asset is missing so screens fall back to text-only
    rows instead of raising.
    """
    filename = icon_filename(material_id)
    if not filename:
        return ""
    try:
        path = game_assets.card_art_path("flats/pngs/" + filename)
    except Exception:
        return ""
    return path if os.path.exists(path) else ""


def icon_exists(material_id):
    return bool(icon_path(material_id))


def _tier_entry(key, tier):
    try:
        table = load_registry()[key]
    except CraftingDataError:
        return {}
    entry = table.get(str(tier))
    return dict(entry) if isinstance(entry, dict) else {}


def tier_cost(tier):
    """{"base": n, "colour": n} for `tier`, or {} when unknown."""
    return _tier_entry("tier_costs", tier)


def tier_unlock(tier):
    """{"heroines": n, "affection": pct} for `tier`, or {} when unknown."""
    return _tier_entry("tier_unlocks", tier)


def dismantle_return(tier):
    """{"base": n, "colour": n} for `tier`, or {} when unknown."""
    return _tier_entry("dismantle_returns", tier)


def swap_rule():
    """{"cost": n, "give": n}; falls back to 2-for-1."""
    try:
        swap = load_registry()["swap"]
        return {"cost": int(swap["cost"]), "give": int(swap["give"])}
    except (CraftingDataError, KeyError, TypeError, ValueError):
        return {"cost": 2, "give": 1}


def drop_rule():
    """The common roll rule with safe defaults."""
    try:
        rule = load_registry()["drop_roll"]
        return {
            "base_max": int(rule["base_max"]),
            "colour_chance": float(rule["colour_chance"]),
            "minimum": int(rule["minimum"]),
        }
    except (CraftingDataError, KeyError, TypeError, ValueError):
        return {"base_max": 2, "colour_chance": 0.5, "minimum": 1}


def opponent_drops():
    """Full opponent id string -> [colour, colour] table ({} if broken)."""
    try:
        return {str(key): list(value) for key, value in load_registry()["opponent_drops"].items()}
    except CraftingDataError:
        return {}


def opponent_colours(opponent_id):
    """The two drop colours for `opponent_id`, or [] when unknown."""
    if opponent_id is None:
        return []
    drops = opponent_drops()
    colours = drops.get(str(opponent_id))
    return list(colours) if colours else []
