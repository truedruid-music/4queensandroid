"""Crafting logic (engine only, no UI imports).

Holds the rules for the Gifts crafting system:

* recipe list built from ``gifts_data.GIFTS`` and the tier costs
* live tier unlocks from ``heroine_affection`` progress
* craft a gift, dismantle a gift, swap colour materials
* the common material drop roll and its inventory grant

All numbers come from ``crafting_data.json`` through ``crafting_loader``.
Materials live in the existing ``inventory`` dict inside PlayerProgress.xml as
``mat_base`` and ``mat_<colour>`` entries, so desktop and mobile share the same
save format with no migration.
"""

import random

import card_economy
import crafting_loader
import gifts_data

# Separate RNG for material rolls so the match card RNG stays untouched.
_rng = random.Random()

# Gift ids that are not craftable, even though they carry a tier.
_NON_CRAFTABLE_PREFIXES = ("gift_bonanza_", "gift_tier")


# ---------------------------------------------------------------------------
#  Small helpers
# ---------------------------------------------------------------------------

def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _load(filepath=None):
    return card_economy.load_player_progress(filepath)


def _save(progress, filepath=None):
    card_economy.save_player_progress(progress, filepath)


def _inventory(progress):
    inventory = progress.get("inventory")
    if not isinstance(inventory, dict):
        inventory = {}
        progress["inventory"] = inventory
    return inventory


def _count(inventory, item_id):
    try:
        return int(inventory.get(item_id, 0) or 0)
    except (TypeError, ValueError):
        return 0


def _add(inventory, item_id, quantity):
    if quantity <= 0:
        return
    inventory[item_id] = _count(inventory, item_id) + quantity


def _deduct(inventory, item_id, quantity):
    remaining = _count(inventory, item_id) - quantity
    if remaining > 0:
        inventory[item_id] = remaining
    else:
        inventory.pop(item_id, None)


def _fail(reason, **extra):
    result = {"ok": False, "reason": reason}
    result.update(extra)
    return result


# ---------------------------------------------------------------------------
#  Recipes
# ---------------------------------------------------------------------------

def _is_craftable(gift):
    gift_id = str(gift.get("id", ""))
    if gift_id.startswith(_NON_CRAFTABLE_PREFIXES):
        return False
    return gift.get("tier") in crafting_loader.TIERS


def recipes():
    """The 15 craftable gifts, grouped by tier then colour order.

    Each entry: {gift_id, name, tier, colour, icon_hint, base_id, colour_id,
    cost: {base, colour}}.
    """
    colour_order = {colour: index for index, colour in enumerate(crafting_loader.COLOURS)}
    items = []
    for gift in gifts_data.GIFTS:
        if not _is_craftable(gift):
            continue
        cost = crafting_loader.tier_cost(gift["tier"])
        colour = gift.get("vibe", "")
        items.append({
            "gift_id": gift["id"],
            "name": gift["name"],
            "tier": gift["tier"],
            "colour": colour,
            "icon_hint": gift.get("icon_hint", ""),
            "base_id": crafting_loader.base_material_id(),
            "colour_id": crafting_loader.MATERIAL_PREFIX + colour,
            "cost": {"base": int(cost.get("base", 0)), "colour": int(cost.get("colour", 0))},
        })
    items.sort(key=lambda item: (item["tier"], colour_order.get(item["colour"], 99)))
    return items


def recipe_for(gift_id):
    """Recipe dict for `gift_id`, or None when the gift is not craftable."""
    if not gift_id:
        return None
    for item in recipes():
        if item["gift_id"] == gift_id:
            return item
    return None


# ---------------------------------------------------------------------------
#  Unlocks
# ---------------------------------------------------------------------------

def _meeting_affection(affection, pct):
    count = 0
    for info in (affection or {}).values():
        try:
            if int(info.get("progress", 0) or 0) >= pct:
                count += 1
        except (TypeError, ValueError, AttributeError):
            continue
    return count


def tier_progress(tier, filepath=None):
    """(current, needed) Heroine count for `tier`.

    Tier 1 needs no Heroines, so it returns (0, 0). Unknown tier returns (0, 0).
    """
    rule = crafting_loader.tier_unlock(tier)
    if not rule:
        return (0, 0)
    needed = int(rule.get("heroines", 0))
    if needed <= 0:
        return (0, 0)
    progress = _load(filepath)
    current = _meeting_affection(progress.get("heroine_affection", {}), int(rule.get("affection", 0)))
    return (current, needed)


def tier_unlocked(tier, filepath=None):
    """True when the player meets the Heroine threshold for `tier`."""
    rule = crafting_loader.tier_unlock(tier)
    if not rule:
        return False
    needed = int(rule.get("heroines", 0))
    if needed <= 0:
        return True
    progress = _load(filepath)
    current = _meeting_affection(progress.get("heroine_affection", {}), int(rule.get("affection", 0)))
    return current >= needed


def locked_reason(tier, filepath=None):
    """Display text for a locked tier, e.g. 'Tier 2: 10 Heroines at 33% (7/10)'."""
    rule = crafting_loader.tier_unlock(tier)
    if not rule:
        return ""
    current, needed = tier_progress(tier, filepath)
    return (
        f"Tier {tier}: {needed} Heroines at {int(rule.get('affection', 0))}% "
        f"({current}/{needed})"
    )


# ---------------------------------------------------------------------------
#  Inventory counts
# ---------------------------------------------------------------------------

def material_count(item_id, filepath=None):
    """Current count of a material in the inventory."""
    return _count(_inventory(_load(filepath)), item_id)


def material_counts(filepath=None):
    """{material_id: count} for every defined material, in display order."""
    inventory = _inventory(_load(filepath))
    return {material["id"]: _count(inventory, material["id"]) for material in crafting_loader.materials()}


def short_name(item_id):
    """Display name without the ' Material' suffix, e.g. 'Pink'."""
    name = crafting_loader.material_name(item_id)
    if name.endswith(" Material"):
        return name[:-len(" Material")]
    return name


# ---------------------------------------------------------------------------
#  Craft
# ---------------------------------------------------------------------------

def _can_craft(progress, recipe, quantity):
    if not _is_int(quantity) or quantity < 1:
        return (False, "Choose at least 1")

    tier = recipe["tier"]
    rule = crafting_loader.tier_unlock(tier)
    needed = int(rule.get("heroines", 0)) if rule else 0
    if needed > 0:
        affection = int(rule.get("affection", 0))
        current = _meeting_affection(progress.get("heroine_affection", {}), affection)
        if current < needed:
            return (
                False,
                f"Tier {tier} is locked: {needed} Heroines at {affection}% ({current}/{needed})",
            )

    inventory = progress.get("inventory") or {}
    base_id = recipe["base_id"]
    colour_id = recipe["colour_id"]
    base_need = recipe["cost"]["base"] * quantity
    colour_need = recipe["cost"]["colour"] * quantity

    base_have = _count(inventory, base_id)
    if base_have < base_need:
        return (
            False,
            f"Need {base_need - base_have} more {crafting_loader.material_name(base_id)} "
            f"({base_have} of {base_need})",
        )

    colour_have = _count(inventory, colour_id)
    if colour_have < colour_need:
        return (
            False,
            f"Need {colour_need - colour_have} more {crafting_loader.material_name(colour_id)} "
            f"({colour_have} of {colour_need})",
        )

    return (True, "")


def can_craft(gift_id, quantity=1, filepath=None):
    """(ok, reason) for crafting `quantity` of `gift_id`."""
    recipe = recipe_for(gift_id)
    if recipe is None:
        return (False, "This gift cannot be crafted")
    progress = _load(filepath)
    return _can_craft(progress, recipe, quantity)


def max_craftable(gift_id, filepath=None):
    """Highest quantity of `gift_id` the player can craft right now."""
    recipe = recipe_for(gift_id)
    if recipe is None:
        return 0
    progress = _load(filepath)
    if not _can_craft(progress, recipe, 1)[0]:
        return 0
    inventory = progress.get("inventory") or {}
    base_cost = recipe["cost"]["base"]
    colour_cost = recipe["cost"]["colour"]
    if base_cost <= 0 or colour_cost <= 0:
        return 0
    base_count = _count(inventory, recipe["base_id"])
    colour_count = _count(inventory, recipe["colour_id"])
    return min(base_count // base_cost, colour_count // colour_cost)


def craft(gift_id, quantity=1, filepath=None):
    """Craft `quantity` of `gift_id`.

    Removes materials and adds the gift in one progress save, so a crash
    cannot leave materials taken with no gift.
    Result: {ok, reason, gift_id, quantity, spent, gift_count}.
    """
    recipe = recipe_for(gift_id)
    if recipe is None:
        return _fail("This gift cannot be crafted", gift_id=gift_id, quantity=0, spent={})

    progress = _load(filepath)
    ok, reason = _can_craft(progress, recipe, quantity)
    if not ok:
        return _fail(reason, gift_id=gift_id, quantity=0, spent={})

    inventory = _inventory(progress)
    base_id = recipe["base_id"]
    colour_id = recipe["colour_id"]
    base_spent = recipe["cost"]["base"] * quantity
    colour_spent = recipe["cost"]["colour"] * quantity

    _deduct(inventory, base_id, base_spent)
    _deduct(inventory, colour_id, colour_spent)
    _add(inventory, gift_id, quantity)
    progress["inventory"] = inventory
    _save(progress, filepath)

    return {
        "ok": True,
        "reason": "",
        "gift_id": gift_id,
        "quantity": quantity,
        "spent": {base_id: base_spent, colour_id: colour_spent},
        "gift_count": _count(inventory, gift_id),
    }


# ---------------------------------------------------------------------------
#  Dismantle
# ---------------------------------------------------------------------------

def _gift_tier_and_colour(gift_id):
    """(tier, colour) for any dismantlable gift, or (None, None)."""
    gift = gifts_data.get_gift_or_fallback(gift_id)
    if not gift:
        return (None, None)
    tier = gift.get("tier")
    if tier not in crafting_loader.TIERS:
        return (None, None)
    colour = gift.get("vibe", "white")
    if colour not in crafting_loader.COLOURS:
        colour = "white"
    return (tier, colour)


def max_dismantle(gift_id, filepath=None):
    """How many of `gift_id` the player can dismantle."""
    tier, _colour = _gift_tier_and_colour(gift_id)
    if tier is None:
        return 0
    return _count(_inventory(_load(filepath)), gift_id)


def dismantle(gift_id, quantity=1, filepath=None):
    """Dismantle `quantity` of a held gift back into materials.

    Works for the 15 named gifts, the Bonanza gifts and Lucky Gifts.
    Result: {ok, reason, gift_id, quantity, gained}.
    """
    tier, colour = _gift_tier_and_colour(gift_id)
    if tier is None:
        return _fail("This gift cannot be dismantled", gift_id=gift_id, quantity=0, gained={})
    if not _is_int(quantity) or quantity < 1:
        return _fail("Choose at least 1", gift_id=gift_id, quantity=0, gained={})

    progress = _load(filepath)
    inventory = _inventory(progress)
    have = _count(inventory, gift_id)
    if have < quantity:
        return _fail(
            f"You only have {have} of this gift",
            gift_id=gift_id,
            quantity=0,
            gained={},
        )

    returns = crafting_loader.dismantle_return(tier)
    base_id = crafting_loader.base_material_id()
    colour_id = crafting_loader.MATERIAL_PREFIX + colour
    base_gain = int(returns.get("base", 0)) * quantity
    colour_gain = int(returns.get("colour", 0)) * quantity

    _deduct(inventory, gift_id, quantity)
    _add(inventory, base_id, base_gain)
    _add(inventory, colour_id, colour_gain)
    progress["inventory"] = inventory
    _save(progress, filepath)

    gained = {}
    if base_gain > 0:
        gained[base_id] = base_gain
    if colour_gain > 0:
        gained[colour_id] = colour_gain

    return {
        "ok": True,
        "reason": "",
        "gift_id": gift_id,
        "quantity": quantity,
        "gained": gained,
        "gift_count": _count(inventory, gift_id),
    }


# ---------------------------------------------------------------------------
#  Colour swap
# ---------------------------------------------------------------------------

def _valid_colour(colour):
    return isinstance(colour, str) and colour in crafting_loader.COLOURS


def swap_colour(source_colour, target_colour, quantity=1, filepath=None):
    """Swap `swap.cost` of one colour for `swap.give` of another.

    Base material cannot be swapped. A source colour below the cost is refused.
    Result: {ok, reason, source, target, quantity, spent, gained}.
    """
    def _bad(reason):
        return _fail(reason, source=source_colour, target=target_colour, quantity=0, spent={}, gained={})

    if source_colour == "base" or target_colour == "base":
        return _bad("Base Material cannot be swapped")
    if not _valid_colour(source_colour) or not _valid_colour(target_colour):
        return _bad("Choose a colour material")
    if source_colour == target_colour:
        return _bad("Choose two different colours")
    if not _is_int(quantity) or quantity < 1:
        return _bad("Choose at least 1")

    rule = crafting_loader.swap_rule()
    cost_each = int(rule.get("cost", 2))
    give_each = int(rule.get("give", 1))
    if cost_each <= 0 or give_each <= 0:
        return _bad("Colour swap is not available")

    progress = _load(filepath)
    inventory = _inventory(progress)
    source_id = crafting_loader.MATERIAL_PREFIX + source_colour
    target_id = crafting_loader.MATERIAL_PREFIX + target_colour
    need = cost_each * quantity
    have = _count(inventory, source_id)
    if have < need:
        return _bad(
            f"Need {need} {crafting_loader.material_name(source_id)} ({have} available)"
        )

    give = give_each * quantity
    _deduct(inventory, source_id, need)
    _add(inventory, target_id, give)
    progress["inventory"] = inventory
    _save(progress, filepath)

    return {
        "ok": True,
        "reason": "",
        "source": source_colour,
        "target": target_colour,
        "quantity": quantity,
        "spent": {source_id: need},
        "gained": {target_id: give},
    }


def max_swap(source_colour, filepath=None):
    """How many swaps the player can pay for with `source_colour`."""
    if not _valid_colour(source_colour):
        return 0
    rule = crafting_loader.swap_rule()
    cost_each = int(rule.get("cost", 2))
    if cost_each <= 0:
        return 0
    have = material_count(crafting_loader.MATERIAL_PREFIX + source_colour, filepath)
    return have // cost_each


# ---------------------------------------------------------------------------
#  Material drops
# ---------------------------------------------------------------------------

def roll_materials(opponent_id=None, rng=None):
    """Run one common material roll.

    base 0..base_max, colour 0..1 at colour_chance, at least `minimum`
    material in total. The colour pool is the opponent's two colours when
    `opponent_id` is given, otherwise all five colours at random.

    Returns {material_id: quantity} with only positive entries.
    """
    rng = rng or _rng
    rule = crafting_loader.drop_rule()
    base_max = max(0, int(rule.get("base_max", 2)))
    colour_chance = float(rule.get("colour_chance", 0.5))
    minimum = max(1, int(rule.get("minimum", 1)))

    base = rng.randint(0, base_max) if base_max > 0 else 0

    colour = None
    if rng.random() < colour_chance:
        if opponent_id is not None:
            pool = crafting_loader.opponent_colours(opponent_id)
            if not pool:
                print(f"[crafting] opponent {opponent_id!r} is not in opponent_drops; using a random colour")
                pool = list(crafting_loader.COLOURS)
        else:
            pool = list(crafting_loader.COLOURS)
        colour = rng.choice(pool)

    if base <= 0 and colour is None:
        base = minimum

    roll = {}
    base_id = crafting_loader.base_material_id()
    if base > 0 and base_id:
        roll[base_id] = base
    if colour and crafting_loader.material_by_colour(colour):
        colour_id = crafting_loader.MATERIAL_PREFIX + colour
        roll[colour_id] = roll.get(colour_id, 0) + 1
    return roll


def roll_many(count, opponent_id=None, rng=None):
    """Run `count` common rolls and return one combined {material_id: quantity}."""
    total = {}
    try:
        count = int(count)
    except (TypeError, ValueError):
        return total
    rng = rng or _rng
    for _ in range(max(0, count)):
        for item_id, quantity in roll_materials(opponent_id=opponent_id, rng=rng).items():
            total[item_id] = total.get(item_id, 0) + quantity
    return total


def sort_materials(roll):
    """Return roll items in display order: base first, then colour order."""
    if not roll:
        return {}
    base_id = crafting_loader.base_material_id()
    ordered = {}
    if base_id and roll.get(base_id, 0) > 0:
        ordered[base_id] = roll[base_id]
    for colour in crafting_loader.COLOURS:
        item_id = crafting_loader.MATERIAL_PREFIX + colour
        if roll.get(item_id, 0) > 0:
            ordered[item_id] = roll[item_id]
    for item_id, quantity in roll.items():
        if item_id not in ordered and quantity > 0:
            ordered[item_id] = quantity
    return ordered


def format_roll(roll):
    """Result-sheet text such as 'Materials: +2 Base, +1 Pink' ('' when empty)."""
    ordered = sort_materials(roll)
    if not ordered:
        return ""
    parts = [f"+{quantity} {short_name(item_id)}" for item_id, quantity in ordered.items()]
    return "Materials: " + ", ".join(parts)


def grant_roll(roll, filepath=None):
    """Add a rolled {material_id: quantity} to the inventory in one save.

    Returns {ok, materials, items: [{id, name, quantity}], text}.
    """
    ordered = sort_materials(roll)
    display = {
        "ok": True,
        "materials": {},
        "items": [],
        "text": "",
    }
    if not ordered:
        return display

    known = set(crafting_loader.material_ids())
    valid = {item_id: quantity for item_id, quantity in ordered.items() if item_id in known}
    if not valid:
        return display

    progress = _load(filepath)
    inventory = _inventory(progress)
    for item_id, quantity in valid.items():
        _add(inventory, item_id, quantity)
    progress["inventory"] = inventory
    _save(progress, filepath)

    display["materials"] = dict(valid)
    display["items"] = [
        {
            "id": item_id,
            "name": crafting_loader.material_name(item_id),
            "quantity": quantity,
        }
        for item_id, quantity in valid.items()
    ]
    display["text"] = format_roll(valid)
    return display


def roll_and_grant(opponent_id=None, filepath=None, rng=None):
    """Roll materials for a source and add them to the inventory."""
    return grant_roll(roll_materials(opponent_id=opponent_id, rng=rng), filepath=filepath)
