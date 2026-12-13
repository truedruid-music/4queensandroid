# game/effects/handlers/set2_item_effects.py
"""SET2 item effects (16-26) — real handlers (spec: set2-effect-handlers-spec.md).

All SET2 items are free (0 cost) and go immediately to the Used pile when
played. 16-21 gain 1 yellow(-or-X) mana; 22-26 gain yellow-or-X capacity
then conditionally draw the top card if it is an Item.
"""
from game.effects.registry import register_effect
from game.effects import helpers


@register_effect(16, set_id="SET2")
def set2_item_16_fireworks(card, ctx, on_complete=None):
    """When you play this, Gain one (1) Yellow Mana."""
    helpers.gain_item_mana(ctx, card, ["YELLOW"], on_complete=on_complete)
    return


@register_effect(17, set_id="SET2")
def set2_item_17_gold_trimmed_cloak(card, ctx, on_complete=None):
    """When you play this, Gain one (1) Yellow or White Mana."""
    helpers.gain_item_mana(ctx, card, ["YELLOW", "WHITE"], on_complete=on_complete)
    return


@register_effect(18, set_id="SET2")
def set2_item_18_potion_of_warmth(card, ctx, on_complete=None):
    """When you play this, Gain one (1) Yellow or Black Mana."""
    helpers.gain_item_mana(ctx, card, ["YELLOW", "BLACK"], on_complete=on_complete)
    return


@register_effect(19, set_id="SET2")
def set2_item_19_sun_hat(card, ctx, on_complete=None):
    """When you play this, Gain one (1) Yellow or Pink Mana."""
    helpers.gain_item_mana(ctx, card, ["YELLOW", "PINK"], on_complete=on_complete)
    return


@register_effect(20, set_id="SET2")
def set2_item_20_solar_compass(card, ctx, on_complete=None):
    """When you play this, Gain one (1) Yellow or Green Mana."""
    helpers.gain_item_mana(ctx, card, ["YELLOW", "GREEN"], on_complete=on_complete)
    return


@register_effect(21, set_id="SET2")
def set2_item_21_sun_ink_quill(card, ctx, on_complete=None):
    """When you play this, Gain one (1) Yellow or Blue Mana."""
    helpers.gain_item_mana(ctx, card, ["YELLOW", "BLUE"], on_complete=on_complete)
    return


# --- Capacity + conditional top-card draw items (22-26) --------------------

def _capacity_then_conditional_draw(ctx, card, colorOne, colorTwo, on_complete):
    """Gain 1 Yellow-or-{colorTwo} capacity, then draw the top card if it is an Item."""
    def _draw_step():
        helpers.look_top_conditional_draw(ctx, cardTypes=["ITEM"], on_complete=on_complete)
    helpers.gain_item_mana(
        ctx, card, [colorOne, colorTwo],
        capacity=True, on_complete=_draw_step,
    )


@register_effect(22, set_id="SET2")
def set2_item_22_radiant_sash(card, ctx, on_complete=None):
    """Gain one (1) Yellow or White Capacity. Then look at the top card; if Item, draw it."""
    _capacity_then_conditional_draw(ctx, card, "YELLOW", "WHITE", on_complete)


@register_effect(23, set_id="SET2")
def set2_item_23_gloom_gleam_vial(card, ctx, on_complete=None):
    """Gain one (1) Yellow or Black Capacity. Then look at the top card; if Item, draw it."""
    _capacity_then_conditional_draw(ctx, card, "YELLOW", "BLACK", on_complete)


@register_effect(24, set_id="SET2")
def set2_item_24_sunpetal_hairpin(card, ctx, on_complete=None):
    """Gain one (1) Yellow or Pink Capacity. Then look at the top card; if Item, draw it."""
    _capacity_then_conditional_draw(ctx, card, "YELLOW", "PINK", on_complete)


@register_effect(25, set_id="SET2")
def set2_item_25_sunleaf_satchel(card, ctx, on_complete=None):
    """Gain one (1) Yellow or Green Capacity. Then look at the top card; if Item, draw it."""
    _capacity_then_conditional_draw(ctx, card, "YELLOW", "GREEN", on_complete)


@register_effect(26, set_id="SET2")
def set2_item_26_skyflare_bookmark(card, ctx, on_complete=None):
    """Gain one (1) Yellow or Blue Capacity. Then look at the top card; if Item, draw it."""
    _capacity_then_conditional_draw(ctx, card, "YELLOW", "BLUE", on_complete)
