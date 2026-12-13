# game/effects/handlers/set2_event_effects.py
"""SET2 event effects — real handlers landing per-phase (set2-effect-handlers-spec.md).

Phase 2 (43, 45): EOT-choice events using existing mechanics.
40-42, 44, 46, 47 remain stub-registered until their phases land.
"""
from game.effects.registry import register_effect
from game.effects import helpers
from ingame_state import InGameState
from ingame_effects import CardEffect
from .set2_common import set2_stub_handler
from card import Card, CardType, CurrentState

@register_effect(63, set_id="SET2")
def set2_event_63_declare_a_new_holiday(card, ctx, on_complete=None):
    """At the End of your Turn, Choose to either:
    - Silence a Heroine for 2 Turns to Draw a Card, or
    - Silence an Event for 2 Turns to Weave a Non-Heroine."""
    gamestate = ctx.CurrentGameState
    if gamestate in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        # Queue the EOT effect.
        ctx.add_effect(
            CardEffect(
                trigger_time=InGameState.TURN_END,
                name="Declare a New Holiday EOT",
                card=card,
                player=card.owner,
            )
        )
        if on_complete:
            on_complete()
        return

    if gamestate == InGameState.TURN_END:
        # The draw/weave is CONDITIONAL on actually silencing a valid target
        # (card text: "Silence a Heroine ... TO draw a Card"). If no valid
        # target exists for an option, that option is not offered; if neither
        # option has a valid target, the effect fizzles entirely (no draw).
        def _field_cards(card_type):
            return (
                ctx.get_active_player().deck.get_all_card_type_from_state(card_type, CurrentState.FIELD)
                + ctx.get_inactive_player().deck.get_all_card_type_from_state(card_type, CurrentState.FIELD)
            )

        has_heroine_target = bool(_field_cards(CardType.HEROINE))
        has_event_target = bool(_field_cards(CardType.EVENT))

        def _silence_heroine():
            def _draw():
                helpers.draw(ctx, amount=1, on_complete=on_complete)
            helpers.silence(ctx, xNum=1, cardTypes=["HEROINE"], duration=2,
                            mayDecision=False, on_complete=_draw)

        def _silence_event():
            def _weave():
                helpers.weave(ctx, xNum=1, yType=["HEROINE", "ACTION", "EVENT", "ITEM", "CHARM"],
                              on_complete=on_complete)
            helpers.silence(ctx, xNum=1, cardTypes=["EVENT"], duration=2,
                            mayDecision=False, on_complete=_weave)

        if not has_heroine_target and not has_event_target:
            if on_complete:
                on_complete()
            return

        options_list = []
        if has_heroine_target:
            options_list.append("Silence Heroine - Draw 1")
        if has_event_target:
            options_list.append("Silence Event - Weave Non-Heroine")

        helpers.custom_question_return_choice(
            ctx,
            card=card,
            question_text="Declare a New Holiday: Silence a Heroine to Draw, or Silence an Event to Weave?",
            optionsList=options_list,
            # NOTE: check the option prefix, not a substring search — "Non-Heroine"
            # contains "Heroine", which used to route the Event option to the
            # Heroine branch.
            on_complete=lambda choice: _silence_heroine() if str(choice).startswith("Silence Heroine") else _silence_event(),
            target_player=card.owner,
        )
        return
    return


@register_effect(65, set_id="SET2")
def set2_event_65_lucky_roll_combo(card, ctx, on_complete=None):
    """At the End of your Turn, Choose to either:
    - Look at the Top Four (4) cards of your Deck, add a Bunnygirl card from among them to your Hand. Or,
    - Return an Event your Opponent controls more than 1-of on the Field to their Hand."""
    gamestate = ctx.CurrentGameState
    if gamestate in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        ctx.add_effect(
            CardEffect(
                trigger_time=InGameState.TURN_END,
                name="Lucky Roll Combo EOT",
                card=card,
                player=card.owner,
            )
        )
        if on_complete:
            on_complete()
        return

    if gamestate == InGameState.TURN_END:
        # The return option is only valid when the opponent controls more than
        # 1-of an Event on the Field (i.e. at least 2 copies of the same Event
        # name). If they don't, the option is not offered at all, and only the
        # eligible Events appear in the pick modal.
        opponent = ctx.get_inactive_player()
        field_events = opponent.deck.get_all_card_type_from_state(CardType.EVENT, CurrentState.FIELD)
        name_counts = {}
        for ev in field_events:
            name_counts[ev.name] = name_counts.get(ev.name, 0) + 1
        eligible_names = {name for name, cnt in name_counts.items() if cnt >= 2}
        has_return_target = bool(eligible_names)

        def _top_four():
            helpers.look_top_x_reveal_subtype_to_hand(
                ctx, x=4, subtype="BUNNYGIRL", on_complete=on_complete
            )

        def _return_event():
            helpers.return_cards_to_hand(
                ctx, which_player="opponent", cardTypes=["EVENT"],
                xNum=1, isRandom=False,
                card_filter=lambda c: c.name in eligible_names,
                on_complete=on_complete,
            )

        options_list = ["Look at top 4 (Bunnygirl)"]
        if has_return_target:
            options_list.append("Return opponent Event to Hand (more than 1-of)")

        helpers.custom_question_return_choice(
            ctx,
            card=card,
            question_text="Lucky Roll Combo: top-4 Bunnygirl tutor, or return an opponent Event they hold more than 1-of?",
            optionsList=options_list,
            on_complete=lambda choice: _top_four() if "top 4" in choice else _return_event(),
            target_player=card.owner,
        )
        return
    return


# ===========================================================================
# Phase 3 — Spark event (spec §7 Phase 3)
# ===========================================================================

@register_effect(61, set_id="SET2")
def set2_event_61_good_night_sleep(card, ctx, on_complete=None):
    """When this Enters, Dream 1 HEROINE. At the Start of your Turn, increment
    your Spark counter by 1."""
    gamestate = ctx.CurrentGameState
    match gamestate:
        case InGameState.TURN_START:
            helpers.add_spark(ctx, card.owner, 1)
            if on_complete:
                on_complete()
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_START,
                    name="Good Night Sleep SOT: +1 Spark",
                    card=card,
                    player=card.owner,
                )
            )
            helpers.dream(ctx, xNum=1, cardTypes=["HEROINE"], on_complete=on_complete)
            return
        case _:
            return
    return


# ===========================================================================
# Phase 4 — Surge event (spec §7 Phase 4)
# ===========================================================================

@register_effect(60, set_id="SET2")
def set2_event_60_drinking_party(card, ctx, on_complete=None):
    """At the End of your Turn, if you Gained temporary Mana this turn, Draw a Card."""
    gamestate = ctx.CurrentGameState
    if gamestate in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        ctx.add_effect(
            CardEffect(
                trigger_time=InGameState.TURN_END,
                name="Drinking Party EOT: temp-mana draw",
                card=card,
                player=card.owner,
            )
        )
        if on_complete:
            on_complete()
        return

    if gamestate == InGameState.TURN_END:
        if card.owner.temp_mana_gained_this_turn > 0:
            helpers.draw(ctx, amount=1, on_complete=on_complete)
        else:
            if on_complete:
                on_complete()
        return
    return


# ===========================================================================
# Phase 5 — Dream/placement events (spec §7 Phase 5)
# ===========================================================================

@register_effect(64, set_id="SET2")
def set2_event_64_preparing_for_an_eclipse(card, ctx, on_complete=None):
    """At the End of your Turn, Choose to either:
    - Dream 3, return one card randomly from your Used Pile to your Hand. Or,
    - If there are 4 or more Dreamed Items in your Used Pile, Randomly Insert a
      Dreamed Skull Ring into your Opponents Deck."""
    gamestate = ctx.CurrentGameState
    if gamestate in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        ctx.add_effect(
            CardEffect(
                trigger_time=InGameState.TURN_END,
                name="Preparing for an Eclipse EOT",
                card=card,
                player=card.owner,
            )
        )
        if on_complete:
            on_complete()
        return

    if gamestate == InGameState.TURN_END:
        # The Skull Ring option is only valid once there are already 4+ Dreamed
        # Items in the Used Pile (card text: "If there are 4 or more ...").
        # Otherwise it is not offered at all.
        dreamed_items = helpers.count_dreamed_in_zone(
            ctx, card.owner, CurrentState.USED, ["ITEM"]
        )
        has_skull_ring_target = dreamed_items >= 4

        def _dream3_return1():
            def _return1():
                helpers.return_random_from_used_to_hand(ctx, card.owner, on_complete=on_complete)
            helpers.dream(ctx, xNum=3, on_complete=_return1)

        def _insert_skull():
            helpers.insert_named_dreamed_into_deck(
                ctx, name="Skull Ring", set_id="SET1", count=1,
                which_player="opponent", on_complete=on_complete,
            )

        options_list = ["Dream 3 + return used card"]
        if has_skull_ring_target:
            options_list.append("Insert Dreamed Skull Ring")

        helpers.custom_question_return_choice(
            ctx,
            card=card,
            question_text="Preparing for an Eclipse: Dream 3 + return a used card, or insert a Dreamed Skull Ring?",
            optionsList=options_list,
            on_complete=lambda choice: _dream3_return1() if "Dream 3" in choice else _insert_skull(),
            target_player=card.owner,
        )
        return
    return


@register_effect(67, set_id="SET2")
def set2_event_67_scientific_breakthroughs(card, ctx, on_complete=None):
    """At the Start of your Turn, your Opponent Tucks a Card chosen randomly
    from their Hand or Used Pile. At the End of your Turn, create a Dreamed
    Crystal Dew Bunch on the Field."""
    gamestate = ctx.CurrentGameState
    match gamestate:
        case InGameState.TURN_START:
            # User clarification: one combined random array (Hand + Used), the
            # winner is tucked (sent to their Deck bottom).
            helpers.tuck_random_from_hand_or_used(ctx, ctx.get_inactive_player(), on_complete=on_complete)
            return
        case InGameState.TURN_END:
            helpers.dream_named_card_to_zone(
                ctx, name="Crystal Dew Bunch", set_id="SET1", target_zone="FIELD",
                which_player="self", on_complete=on_complete,
            )
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_START,
                    name="Scientific Breakthroughs SOT: opponent tucks",
                    card=card,
                    player=card.owner,
                )
            )
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_END,
                    name="Scientific Breakthroughs EOT: dream Crystal Dew Bunch",
                    card=card,
                    player=card.owner,
                )
            )
            if on_complete:
                on_complete()
            return
        case _:
            return
    return


# ===========================================================================
# Phase 6 — Special events (spec §7 Phase 6)
# ===========================================================================

@register_effect(62, set_id="SET2")
def set2_event_62_praise_the_sun(card, ctx, on_complete=None):
    """At the End of your Turn, Randomly Insert a Dreamed Fireworks into your
    Opponents Deck. At the Start of your Turn, if there are 15 or More Dreamed
    Items in your Opponents Deck, You Win the Game."""
    gamestate = ctx.CurrentGameState
    match gamestate:
        case InGameState.TURN_START:
            # The alternate win is resolved by check_victory_condition (engine
            # hook). Here we simply complete — the EOT insert drives the count.
            if on_complete:
                on_complete()
            return
        case InGameState.TURN_END:
            helpers.insert_named_dreamed_into_deck(
                ctx, name="Fireworks", set_id="SET2", count=1,
                which_player="opponent", on_complete=on_complete,
            )
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_START,
                    name="Praise the Sun! SOT: alt-win check",
                    card=card,
                    player=card.owner,
                )
            )
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_END,
                    name="Praise the Sun! EOT: insert dreamed Fireworks",
                    card=card,
                    player=card.owner,
                )
            )
            if on_complete:
                on_complete()
            return
        case _:
            return
    return


@register_effect(66, set_id="SET2")
def set2_event_66_big_game_luncheon(card, ctx, on_complete=None):
    """When this Enters, search your Deck for Two (2) Items and Play them
    Immediately. At the Start of your Turn, you may Pay Three (3) Mana of any
    color to Draw 1 and Increase your Spark counter by 1."""
    gamestate = ctx.CurrentGameState
    match gamestate:
        case InGameState.TURN_START:
            def _on_yes():
                def _spark():
                    helpers.add_spark(ctx, card.owner, 1)
                    helpers.draw(ctx, amount=1, on_complete=on_complete)
                helpers.pay_mana_of_any_color(ctx, 3, on_complete=_spark)

            def _on_no():
                if on_complete:
                    on_complete()

            ctx.modals.prompt_modal_choice(
                message="Big Game Luncheon: pay 3 mana of any color to Draw 1 and +1 Spark?",
                options=["Yes", "No"],
                callback=lambda choice: _on_yes() if str(choice).startswith("Yes") else _on_no(),
                target_player=card.owner,
            )
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_START,
                    name="Big Game Luncheon SOT: pay-3 draw+spark",
                    card=card,
                    player=card.owner,
                )
            )
            helpers.search_and_play_x_items_immediately(ctx, 2, on_complete=on_complete)
            return
        case _:
            return
    return
