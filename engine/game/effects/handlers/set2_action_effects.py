# game/effects/handlers/set2_action_effects.py
"""SET2 action effects — real handlers landing per-phase (set2-effect-handlers-spec.md).

Phase 2 (27-32): simple / existing-mechanic actions.
33-39 remain stub-registered until their phases land (Spark 33/34/35/38, Surge 36/37/39).
"""
from game.effects.registry import register_effect
from game.effects import helpers
from card import CardType, CurrentState
from .set2_common import set2_stub_handler


@register_effect(27, set_id="SET2")
def set2_action_27_rooftop_sunset_visit(card, ctx, on_complete=None):
    """Draw a card. If you control a Bunnygirl, look at your Opponent's Hand."""
    def _tribal_step():
        player = card.owner
        if helpers.controls_subtype(ctx, player, "BUNNYGIRL"):
            helpers.reveal_zone_with_decision(
                ctx,
                zone="HAND",
                questionText="Rooftop Sunset Visit: look at your Opponent's Hand.",
                optionList=["OK"],
                on_complete=on_complete,
            )
        else:
            if on_complete:
                on_complete()
    helpers.draw(ctx, amount=1, on_complete=_tribal_step)
    return


@register_effect(28, set_id="SET2")
def set2_action_28_solo_date(card, ctx, on_complete=None):
    """Peak 3. If you control a Knight, Draw a card."""
    def _tribal_step():
        player = card.owner
        if helpers.controls_subtype(ctx, player, "KNIGHT"):
            helpers.draw(ctx, amount=1, on_complete=on_complete)
        else:
            if on_complete:
                on_complete()
    helpers.peak(ctx, 3, on_complete=_tribal_step)
    return


@register_effect(30, set_id="SET2")
def set2_action_30_friendly_encounter(card, ctx, on_complete=None):
    """Add a copy of Flowers to your Hand. If you control a Bunnygirl,
    shuffle an Ultra Deluxe Pin into your Deck."""
    def _tribal_step():
        player = card.owner
        if helpers.controls_subtype(ctx, player, "BUNNYGIRL"):
            helpers.add_named_card_to_deck_bottom(
                ctx, name="Ultra-Deluxe Pin", set_id="SET2", count=1, shuffle=True,
                on_complete=on_complete,
            )
        else:
            if on_complete:
                on_complete()
    helpers.add_named_card_to_hand(ctx, name="Flowers", set_id="SET1", on_complete=_tribal_step)
    return


@register_effect(31, set_id="SET2")
def set2_action_31_hire_a_helper(card, ctx, on_complete=None):
    """Weave an Item. If you control a Hired-Hand, Weave a Non-Item instead."""
    def _tribal_step():
        player = card.owner
        if helpers.controls_subtype(ctx, player, "HIREDHAND"):
            helpers.weave(ctx, xNum=1, yType=["HEROINE", "ACTION", "EVENT", "CHARM"], on_complete=on_complete)
        else:
            helpers.weave(ctx, xNum=1, yType=["ITEM"], on_complete=on_complete)
    _tribal_step()
    return


@register_effect(32, set_id="SET2")
def set2_action_32_cautious_planning(card, ctx, on_complete=None):
    """Illuminate X, where X is 2 plus the number of Hired-Hands you control.
    Then Draw a Card if the Top card is an Action or Heroine."""
    player = card.owner
    hired_hands = helpers.count_subtype_in_zone(ctx, player, "HIREDHAND", "FIELD")
    x = 2 + hired_hands

    def _draw_step():
        helpers.look_top_conditional_draw(ctx, cardTypes=["ACTION", "HEROINE"], on_complete=on_complete)

    helpers.illuminate(ctx, xNum=x, on_complete=_draw_step)
    return


# ===========================================================================
# Phase 3 — Spark actions (spec §7 Phase 3)
# ===========================================================================

@register_effect(34, set_id="SET2")
def set2_action_34_stir_the_competition(card, ctx, on_complete=None):
    """Choose to either: Flip an Event on the Field, or Weave 2 Items or
    Actions. Spark 3: Instead, Flip an Event on the Field, then Weave 2 Cards."""
    # User clarification: the caster may target an Event on EITHER player's field.
    def _flip_event():
        helpers.impact_x_card_types_from_state(
            ctx,
            impactChoice="FLIP",
            cardTypes=[CardType.EVENT],
            fromStates=["FIELD"],
            whichPlayer="both",
            xNum=1,
            isRandom=False,
            decision_player=card.owner,
            on_complete=on_complete,
        )

    def _weave_2():
        helpers.weave(ctx, xNum=2, yType=["ITEM", "ACTION"], on_complete=on_complete)

    def _spark3_both():
        def _after_flip():
            helpers.weave(ctx, xNum=2, yType=["HEROINE", "ACTION", "EVENT", "ITEM", "CHARM"],
                          on_complete=on_complete)
        helpers.impact_x_card_types_from_state(
            ctx,
            impactChoice="FLIP",
            cardTypes=[CardType.EVENT],
            fromStates=["FIELD"],
            whichPlayer="both",
            xNum=1,
            isRandom=False,
            decision_player=card.owner,
            on_complete=_after_flip,
        )

    def _choose():
        if helpers.get_spark(ctx, card.owner) == 3:
            _spark3_both()
            return
        helpers.custom_question_return_choice(
            ctx,
            card=card,
            question_text="Stir the Competition: Flip an Event on the Field, or Weave 2 Items/Actions?",
            optionsList=["Flip an Event", "Weave 2 Items or Actions"],
            on_complete=lambda choice: _flip_event() if "Flip" in choice else _weave_2(),
            target_player=card.owner,
        )

    _choose()
    return


@register_effect(38, set_id="SET2")
def set2_action_38_light_the_firecrackers(card, ctx, on_complete=None):
    """Choose to either: Add a Fireworks to your Hand, or Add a Rooftop Sunset
    Visit to your Hand. Spark 3: Instead, Do both."""
    def _add_fireworks():
        helpers.add_named_card_to_hand(ctx, name="Fireworks", set_id="SET2", on_complete=on_complete)

    def _add_rooftop():
        helpers.add_named_card_to_hand(ctx, name="Rooftop Sunset Visit", set_id="SET2", on_complete=on_complete)

    def _choose():
        if helpers.get_spark(ctx, card.owner) == 3:
            # Spark 3 (exact): do both (Fireworks then Rooftop Sunset Visit).
            helpers.add_named_card_to_hand(
                ctx, name="Fireworks", set_id="SET2",
                on_complete=_add_rooftop,
            )
            return
        helpers.custom_question_return_choice(
            ctx,
            card=card,
            question_text="Light the Firecrackers!: Add a Fireworks or a Rooftop Sunset Visit?",
            optionsList=["Add Fireworks", "Add Rooftop Sunset Visit"],
            on_complete=lambda choice: _add_fireworks() if "Fireworks" in choice else _add_rooftop(),
            target_player=card.owner,
        )

    _choose()
    return


# ===========================================================================
# Phase 4 — Surge actions (spec §7 Phase 4)
# ===========================================================================

@register_effect(36, set_id="SET2")
def set2_action_36_start_the_party(card, ctx, on_complete=None):
    """Surge 1. You may Discard a card, if you do, Weave an Item."""
    def _discard_prompt():
        def _yes():
            def _weave_item():
                helpers.weave(ctx, xNum=1, yType=["ITEM"], on_complete=on_complete)
            helpers.discard(ctx, xNum=1, whichPlayer="self", isRandom=False, on_complete=_weave_item)
        def _no():
            if on_complete:
                on_complete()
        ctx.modals.prompt_modal_choice(
            message="Start the Party: discard a card to Weave an Item?",
            options=["Yes", "No"],
            callback=lambda choice: _yes() if str(choice).startswith("Yes") else _no(),
            target_player=card.owner,
        )

    helpers.surge(ctx, 1, pCard=card, on_complete=_discard_prompt)
    return


@register_effect(37, set_id="SET2")
def set2_action_37_re_mixed_solution(card, ctx, on_complete=None):
    """Surge 2. Shuffle your Hand into your Deck, then Draw that many cards
    plus One (1)."""
    def _shuffle_draw():
        helpers.shuffle_hand_to_deck_draw_n_plus_1(ctx, on_complete=on_complete)
    helpers.surge(ctx, 2, pCard=card, on_complete=_shuffle_draw)
    return


@register_effect(39, set_id="SET2")
def set2_action_39_set_the_pace(card, ctx, on_complete=None):
    """Discard 1, then Draw 2. Surge 1."""
    def _draw2():
        def _surge():
            helpers.surge(ctx, 1, pCard=card, on_complete=on_complete)
        helpers.draw(ctx, amount=2, on_complete=_surge)
    helpers.discard(ctx, xNum=1, whichPlayer="self", isRandom=False, on_complete=_draw2)
    return


# ===========================================================================
# Phase 5 — Dream/insert action (spec §7 Phase 5)
# ===========================================================================

@register_effect(29, set_id="SET2")
def set2_action_29_over_interest(card, ctx, on_complete=None):
    """Randomly insert a Dreamed Skull Ring into your Opponent's Deck. Repeat
    this for each Knight you control. Peak 2."""
    knight_count = helpers.count_subtype_in_zone(ctx, card.owner, "KNIGHT", CurrentState.FIELD)

    def stepTwo():
        helpers.peak(ctx, x=2, on_complete=on_complete)

    # "Repeat this for each Knight you control" = one guaranteed insert, plus
    # one more per Knight (so 1 Knight -> 2 inserts).
    helpers.insert_named_dreamed_into_deck(
        ctx, name="Skull Ring", set_id="SET1", count=1 + knight_count,
        which_player="opponent", on_complete=stepTwo,
    )
    return


# ===========================================================================
# Phase 6 — Special actions (spec §7 Phase 6)
# ===========================================================================

@register_effect(33, set_id="SET2")
def set2_action_33_vote_for_your_favorite(card, ctx, on_complete=None):
    """Choose to either: Silence an Event for 6 turns, or Temporarily Gain 1
    Girl Mana. Spark 3: Instead, Silence an Event or Heroine for 6 Turns and
    Temporarily Gain 1 Girl Mana."""
    def _silence_event():
        helpers.silence(ctx, xNum=1, cardTypes=["EVENT"], duration=6,
                        mayDecision=False, on_complete=on_complete)

    def _girl_credit():
        helpers.add_temporary_girl_credit(ctx, card.owner, 1)
        if on_complete:
            on_complete()

    def _spark3_both():
        def _credit_after_silence():
            helpers.add_temporary_girl_credit(ctx, card.owner, 1)
            if on_complete:
                on_complete()
        helpers.silence(ctx, xNum=1, cardTypes=["EVENT", "HEROINE"], duration=6,
                        mayDecision=False, on_complete=_credit_after_silence)

    def _choose():
        if helpers.get_spark(ctx, card.owner) == 3:
            _spark3_both()
            return
        helpers.custom_question_return_choice(
            ctx,
            card=card,
            question_text="Vote for your Favorite: Silence an Event for 6 turns, or Gain 1 Temporary Girl Mana?",
            optionsList=["Silence an Event", "Temporarily Gain 1 Girl Mana"],
            on_complete=lambda choice: _silence_event() if "Silence" in choice else _girl_credit(),
            target_player=card.owner,
        )

    _choose()
    return


@register_effect(35, set_id="SET2")
def set2_action_35_street_run_in(card, ctx, on_complete=None):
    """Choose to either: Search the Top Half of your Deck for a Bunnygirl Card,
    put it on the Bottom of your Deck. Or, Draw 2 from the Bottom. Spark 3:
    Instead, Do Both."""
    def _search_top_half():
        helpers.search_top_half_deck_for_subtype(ctx, "BUNNYGIRL", on_complete=on_complete)

    def _draw_2_bottom():
        helpers.draw_from_bottom(ctx, amount=2, on_complete=on_complete)

    def _spark3_both():
        def _after_search():
            helpers.draw_from_bottom(ctx, amount=2, on_complete=on_complete)
        helpers.search_top_half_deck_for_subtype(ctx, "BUNNYGIRL", on_complete=_after_search)

    def _choose():
        if helpers.get_spark(ctx, card.owner) == 3:
            _spark3_both()
            return
        helpers.custom_question_return_choice(
            ctx,
            card=card,
            question_text="Street Run-in: search top half for a Bunnygirl, or draw 2 from the bottom?",
            optionsList=["Search top half (Bunnygirl)", "Draw 2 from the Bottom"],
            on_complete=lambda choice: _search_top_half() if "Search" in choice else _draw_2_bottom(),
            target_player=card.owner,
        )

    _choose()
    return
