# game/effects/handlers/set2_charm_effects.py
"""SET2 charm effects — real handlers landing per-phase (set2-effect-handlers-spec.md).

Phase 2 (49, 50): flip-on-enter charms with Recall / hand-peek activations.
48, 51-53 remain stub-registered until their phases land.
"""
from game.effects.registry import register_effect, register_activation
from game.effects import helpers
from card import CurrentState, CardType
from ingame_state import InGameState
from .set2_common import set2_stub_handler


@register_effect(69, set_id="SET2")
def set2_charm_69_ancient_crypt_key(card, ctx, on_complete=None):
    """When this Enters, Flip a Random Card from your Hand."""
    helpers.impact_x_card_types_from_state(
        ctx,
        impactChoice="FLIP",
        cardTypes=[CardType.HEROINE, CardType.ACTION, CardType.EVENT, CardType.ITEM, CardType.CHARM],
        fromStates=[CurrentState.HAND],
        whichPlayer="self",
        xNum=1,
        isRandom=True,
        on_complete=on_complete,
    )
    return


@register_activation(69, set_id="SET2")
def set2_charm_69_ancient_crypt_key_activate(card, ctx, on_complete=None):
    """Activate: Recall 3."""
    helpers.recall(ctx, max_cost=3, on_complete=on_complete)
    return


@register_effect(70, set_id="SET2")
def set2_charm_70_vip_badge(card, ctx, on_complete=None):
    """When this Enters, Flip a Randomly chosen Heroine or Event your Opponent Controls."""
    helpers.impact_x_card_types_from_state(
        ctx,
        impactChoice="FLIP",
        cardTypes=[CardType.HEROINE, CardType.EVENT],
        fromStates=[CurrentState.FIELD],
        whichPlayer="opponent",
        xNum=1,
        isRandom=True,
        on_complete=on_complete,
    )
    return


@register_activation(70, set_id="SET2")
def set2_charm_70_vip_badge_activate(card, ctx, on_complete=None):
    """Activate: Look at your Opponent's Hand."""
    helpers.reveal_zone_with_decision(
        ctx,
        zone="HAND",
        questionText="VIP Badge: look at your Opponent's Hand.",
        optionList=["OK"],
        on_complete=on_complete,
    )
    return


# ===========================================================================
# Phase 3 — Spark charm (spec §7 Phase 3)
# ===========================================================================

@register_effect(68, set_id="SET2")
def set2_charm_68_royal_rank_emblem(card, ctx, on_complete=None):
    """When this Enters, Peak 3. Activate: Increase your Spark Counter by 2."""
    gamestate = ctx.CurrentGameState
    if gamestate in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        helpers.peak(ctx, 3, on_complete=on_complete)
        return
    return


@register_activation(68, set_id="SET2")
def set2_charm_68_royal_rank_emblem_activate(card, ctx, on_complete=None):
    """Activate: Increase your Spark Counter by 2."""
    helpers.add_spark(ctx, card.owner, 2)
    if on_complete:
        on_complete()
    return


# ===========================================================================
# Phase 5 — Dream charm (spec §7 Phase 5)
# ===========================================================================

@register_effect(71, set_id="SET2")
def set2_charm_71_silver_plated_buckle(card, ctx, on_complete=None):
    """When this Enters, Send a Charm of your Opponents to the Used Pile.
    Activate: Create a Dreamed copy of Fireworks in your Hand."""
    gamestate = ctx.CurrentGameState
    if gamestate in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        helpers.impact_x_card_types_from_state(
            ctx,
            impactChoice="DESTROY",
            cardTypes=[CardType.CHARM],
            fromStates=[CurrentState.FIELD],
            whichPlayer="opponent",
            xNum=1,
            isRandom=False,
            decision_player=card.owner,
            on_complete=on_complete,
        )
        return
    return


@register_activation(71, set_id="SET2")
def set2_charm_71_silver_plated_buckle_activate(card, ctx, on_complete=None):
    """Activate: Create a Dreamed copy of Fireworks in your Hand."""
    helpers.dream_named_card_to_zone(
        ctx, name="Fireworks", set_id="SET2", target_zone="HAND",
        which_player="self", on_complete=on_complete,
    )
    return


# ===========================================================================
# Phase 6 — Special charms (spec §7 Phase 6)
# ===========================================================================

@register_effect(72, set_id="SET2")
def set2_charm_72_security_keycard(card, ctx, on_complete=None):
    """When this Enters, Silence the card with the next effect for your
    Opponent for 2 Turns. Activate: Weave a Non-Heroine Card."""
    gamestate = ctx.CurrentGameState
    if gamestate in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        helpers.effect_silence_lock(ctx, ctx.get_inactive_player(), 2, on_complete=on_complete)
        return
    return


@register_activation(72, set_id="SET2")
def set2_charm_72_security_keycard_activate(card, ctx, on_complete=None):
    """Activate: Weave a Non-Heroine Card."""
    helpers.weave(ctx, xNum=1, yType=["ACTION", "EVENT", "ITEM", "CHARM"], on_complete=on_complete)
    return


@register_effect(73, set_id="SET2")
def set2_charm_73_ultra_deluxe_pin(card, ctx, on_complete=None):
    """When this Enters, look at the top Six cards of your Deck. You may reveal
    a Bunnygirl from among them and add it to your Hand. Activate: Add 1
    Temporary Girl Mana to your Mana Pool for this turn."""
    gamestate = ctx.CurrentGameState
    if gamestate in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        helpers.look_top_x_reveal_subtype_to_hand(ctx, 6, "BUNNYGIRL", on_complete=on_complete)
        return
    return


@register_activation(73, set_id="SET2")
def set2_charm_73_ultra_deluxe_pin_activate(card, ctx, on_complete=None):
    """Activate: Add 1 Temporary Girl Mana to your Mana Pool for this turn."""
    helpers.add_temporary_girl_credit(ctx, card.owner, 1)
    if on_complete:
        on_complete()
    return
