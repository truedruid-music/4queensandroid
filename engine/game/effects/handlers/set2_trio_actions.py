# game/effects/handlers/set2_trio_actions.py
"""SET2 trio ACTION handlers — cards 40–59, one per 3-color trio.

Each card is a 3-color ACTION (min 3 mana). Card texts live in
card_db_set2.xml; handlers here implement them using the shared helpers in
``game.effects.helpers`` (plus the SET2 trio helpers added there: dream from
the full collection, weave-with-exclusion, flip-to-Nth-from-top, extra Item
plays, mana-capacity reduction, and the Solstice Voyage bargain chain).

AI: decision-heavy helpers are swappable via ai_dispatcher.run_ai_card_logic
(see set2_ai_helpers.ai_* counterparts), and opponent-choice routing mirrors
the Riva (SET2 #5) pattern.
"""
from game.effects.registry import register_effect
from game.effects import helpers
from card import CardType, CurrentState
from ingame_state import InGameState

_ALL_TYPES = [CardType.HEROINE, CardType.ACTION, CardType.EVENT, CardType.ITEM, CardType.CHARM]


def _is_counter_step(ctx):
    return ctx.CurrentGameState == InGameState.COUNTER_OP


def _is_main_phase(ctx):
    return ctx.CurrentGameState in (InGameState.MAIN_ONE, InGameState.MAIN_TWO)


def _spark_is(ctx, card, n):
    return helpers.get_spark(ctx, card.owner) == n


def _count_field(ctx, player, card_types):
    """Count FIELD cards of the given type(s) for a player."""
    return sum(
        1 for c in player.deck.get_cards_in_state(CurrentState.FIELD)
        if c.card_type in card_types
    )


def _destroy_opponent(ctx, card, card_types, on_complete, card_filter=None):
    """Send one opponent FIELD card of the given type(s) to the Used Pile."""
    helpers.impact_x_card_types_from_state(
        ctx,
        impactChoice="DESTROY",
        cardTypes=card_types,
        fromStates=[CurrentState.FIELD],
        whichPlayer="opponent",
        xNum=1,
        isRandom=False,
        decision_player=card.owner,
        card_filter=card_filter,
        on_complete=on_complete,
    )


def _flip_own_used(ctx, card, on_complete, card_filter=None):
    """Flip one of the caster's USED cards onto the top of their Deck."""
    helpers.impact_x_card_types_from_state(
        ctx,
        impactChoice="FLIP",
        cardTypes=_ALL_TYPES,
        fromStates=[CurrentState.USED],
        whichPlayer="self",
        xNum=1,
        isRandom=False,
        decision_player=card.owner,
        card_filter=card_filter,
        on_complete=on_complete,
    )


# ===========================================================================
# 40 — Garden Party Politics (White Black Pink)
# ===========================================================================

@register_effect(40, set_id="SET2")
def set2_trio_40_garden_party_politics(card, ctx, on_complete=None):
    """Choose to either: Silence an Event for 3 Turns, or Peak 3 then Draw 1,
    or Flip a card from your Used Pile to the 3rd Card from the Top."""
    def _silence():
        helpers.silence(ctx, xNum=1, cardTypes=["EVENT"], duration=3,
                        mayDecision=False, on_complete=on_complete)

    def _peak_draw():
        def _draw():
            helpers.draw(ctx, amount=1, on_complete=on_complete)
        helpers.peak(ctx, 3, on_complete=_draw)

    def _flip_third():
        helpers.flip_from_used_to_position(ctx, 3, on_complete=on_complete)

    def _choose(choice):
        if "Silence" in choice:
            _silence()
        elif "Peak" in choice:
            _peak_draw()
        else:
            _flip_third()

    helpers.custom_question_return_choice(
        ctx,
        card=card,
        question_text="Garden Party Politics: Silence an Event for 3 Turns, Peak 3 then Draw 1, or Flip a card from your Used Pile to 3rd-from-top?",
        optionsList=["Silence an Event for 3 Turns", "Peak 3 then Draw 1", "Flip a card from my Used Pile"],
        on_complete=_choose,
        target_player=card.owner,
    )
    return


# ===========================================================================
# 41 — Moonlit Harvest (White Black Green)
# ===========================================================================

@register_effect(41, set_id="SET2")
def set2_trio_41_moonlit_harvest(card, ctx, on_complete=None):
    """Send an Event or Charm your Opponent controls to the Used Pile.
    If you don't control a Heroine, Draw a card."""
    def _rider():
        if card.owner.get_heroines_on_field() == 0:
            helpers.draw(ctx, amount=1, on_complete=on_complete)
        else:
            if on_complete:
                on_complete()
    _destroy_opponent(ctx, card, [CardType.EVENT, CardType.CHARM], _rider)
    return


# ===========================================================================
# 42 — Celestial Audit (White Black Blue)
# ===========================================================================

@register_effect(42, set_id="SET2")
def set2_trio_42_celestial_audit(card, ctx, on_complete=None):
    """Look at your Opponent's Hand. You may Tuck one non-Heroine card from it.
    If you play this during the Counter Op phase, you may also look at the top
    3 cards of your Opponent's Deck and Dream a copy into your Used Pile."""
    def _counter_bonus():
        if not _is_counter_step(ctx):
            if on_complete:
                on_complete()
            return
        opponent = ctx.get_inactive_player()
        top3 = opponent.deck.look_at_top_x(3)
        if not top3:
            if on_complete:
                on_complete()
            return

        def _ask_may(choice):
            if str(choice).startswith("Yes"):
                def _pick(chosen):
                    if chosen:
                        helpers.dream_copy_of_card(
                            ctx, chosen[0], target_player="self",
                            target_zone="USED", on_complete=on_complete,
                        )
                    else:
                        if on_complete:
                            on_complete()
                ctx.modals.pick_x_cards_from_card_list_modal(
                    card_list=top3,
                    num_cards=1,
                    title="Celestial Audit: choose one of the top 3 to Dream a copy of.",
                    callback=_pick,
                    target_player=card.owner,
                )
            else:
                if on_complete:
                    on_complete()

        helpers.custom_question_return_choice(
            ctx,
            card=card,
            question_text="Celestial Audit: Dream a copy of one of the top 3 cards of your Opponent's Deck into your Used Pile?",
            optionsList=["Yes", "No"],
            on_complete=_ask_may,
            target_player=card.owner,
        )

    def _may_tuck():
        def _ask(choice):
            if str(choice).startswith("Yes"):
                helpers.impact_x_card_types_from_state(
                    ctx,
                    impactChoice="TUCK",
                    cardTypes=_ALL_TYPES,
                    fromStates=[CurrentState.HAND],
                    whichPlayer="opponent",
                    xNum=1,
                    isRandom=False,
                    decision_player=card.owner,
                    card_filter=lambda c: c.card_type != CardType.HEROINE,
                    on_complete=_counter_bonus,
                )
            else:
                _counter_bonus()

        helpers.custom_question_return_choice(
            ctx,
            card=card,
            question_text="Celestial Audit: Tuck one non-Heroine card from your Opponent's Hand to the bottom of their Deck?",
            optionsList=["Yes", "No"],
            on_complete=_ask,
            target_player=card.owner,
        )

    helpers.reveal_zone_with_decision(
        ctx,
        zone="HAND",
        questionText="Celestial Audit: look at your Opponent's Hand.",
        optionList=["OK"],
        on_complete=_may_tuck,
    )
    return


# ===========================================================================
# 43 — Gilded Oath (White Black Yellow)
# ===========================================================================

@register_effect(43, set_id="SET2")
def set2_trio_43_gilded_oath(card, ctx, on_complete=None):
    """If you control exactly 1 Heroine, Illuminate 10, then Draw 1.
    If you control exactly 2 Heroines, Dream a Random Set1 or Set2 Heroine into
    your Top 10 cards. If you control exactly 3 Heroines, Surge 4, return a
    card of your choice from your Used Pile to your Hand."""
    heroines = card.owner.get_heroines_on_field()

    def _one():
        def _draw():
            helpers.draw(ctx, amount=1, on_complete=on_complete)
        helpers.illuminate(ctx, 10, on_complete=_draw)

    def _two():
        helpers.dream_random_from_db(
            ctx, 1, sets=["SET1", "SET2"], cardTypes=[CardType.HEROINE],
            target_zone="DECK", position=10, which_player="self",
            on_complete=on_complete,
        )

    def _three():
        def _return_card():
            helpers.return_from_used_pile(ctx, 1, _ALL_TYPES, "HAND", on_complete=on_complete)
        helpers.surge(ctx, 4, pCard=card, on_complete=_return_card)

    if heroines == 1:
        _one()
    elif heroines == 2:
        _two()
    elif heroines == 3:
        _three()
    else:
        if on_complete:
            on_complete()
    return


# ===========================================================================
# 44 — Rose Parade (White Pink Green)
# ===========================================================================

@register_effect(44, set_id="SET2")
def set2_trio_44_rose_parade(card, ctx, on_complete=None):
    """Peak 2, then Draw 1. If you don't control a Heroine, Weave a non-Action
    as well."""
    def _draw_step():
        def _weave_step():
            if card.owner.get_heroines_on_field() == 0:
                helpers.weave_excluding(ctx, 1, [CardType.ACTION], on_complete=on_complete)
            else:
                if on_complete:
                    on_complete()
        helpers.draw(ctx, amount=1, on_complete=_weave_step)
    helpers.peak(ctx, 2, on_complete=_draw_step)
    return


# ===========================================================================
# 45 — Courtly Masquerade (White Pink Blue)
# ===========================================================================

@register_effect(45, set_id="SET2")
def set2_trio_45_courtly_masquerade(card, ctx, on_complete=None):
    """Flip an Event you control on the Field to Weave 3 Non-Events.
    Only if you control no Events, you may choose to Flip a Charm you control
    to Weave an Event. Only if you control no Charms, Twirl 3 then Draw 1 from
    the Bottom."""
    def _flip_self_field(card_types, after):
        helpers.impact_x_card_types_from_state(
            ctx,
            impactChoice="FLIP",
            cardTypes=card_types,
            fromStates=[CurrentState.FIELD],
            whichPlayer="self",
            xNum=1,
            isRandom=False,
            decision_player=card.owner,
            on_complete=after,
        )

    def _weave_3_non_events():
        helpers.weave_excluding(ctx, 3, [CardType.EVENT], on_complete=on_complete)

    def _weave_event():
        helpers.weave(ctx, xNum=1, yType=["EVENT"], on_complete=on_complete)

    def _twirl_draw():
        def _draw_bottom():
            helpers.draw_from_bottom(ctx, amount=1, on_complete=on_complete)
        helpers.twirl(ctx, 3, on_complete=_draw_bottom)

    events = _count_field(ctx, card.owner, [CardType.EVENT])
    charms = _count_field(ctx, card.owner, [CardType.CHARM])

    if events > 0:
        _flip_self_field([CardType.EVENT], _weave_3_non_events)
    elif charms > 0:
        def _ask(choice):
            if str(choice).startswith("Yes"):
                _flip_self_field([CardType.CHARM], _weave_event)
            else:
                if on_complete:
                    on_complete()
        helpers.custom_question_return_choice(
            ctx,
            card=card,
            question_text="Courtly Masquerade: Flip a Charm you control to Weave an Event?",
            optionsList=["Yes", "No"],
            on_complete=_ask,
            target_player=card.owner,
        )
    else:
        _twirl_draw()
    return


# ===========================================================================
# 46 — Golden Hour Encore (White Pink Yellow)
# ===========================================================================

@register_effect(46, set_id="SET2")
def set2_trio_46_golden_hour_encore(card, ctx, on_complete=None):
    """Draw 2 cards, then if you control a Bunnygirl, Illuminate 2 then Draw 1.
    Spark 2: If it is the Counter Op phase, Silence up to one Event or Heroine
    for 3 Turns."""
    def _spark_check():
        # Guard: only offer the silence when a valid target exists on either field.
        targets = _count_field(ctx, card.owner, [CardType.EVENT, CardType.HEROINE]) + \
            _count_field(ctx, ctx.get_inactive_player(), [CardType.EVENT, CardType.HEROINE])
        if _spark_is(ctx, card, 2) and _is_counter_step(ctx) and targets:
            helpers.silence(ctx, xNum=1, cardTypes=["EVENT", "HEROINE"], duration=3,
                            mayDecision=True, on_complete=on_complete)
        else:
            if on_complete:
                on_complete()

    def _bunny_step():
        if helpers.controls_subtype(ctx, card.owner, "BUNNYGIRL"):
            def _illuminate_done():
                helpers.draw(ctx, amount=1, on_complete=_spark_check)
            helpers.illuminate(ctx, 2, on_complete=_illuminate_done)
        else:
            _spark_check()

    helpers.draw(ctx, amount=2, on_complete=_bunny_step)
    return


# ===========================================================================
# 47 — Verdant Horizons (White Green Blue)
# ===========================================================================

@register_effect(47, set_id="SET2")
def set2_trio_47_verdant_horizons(card, ctx, on_complete=None):
    """Gather 3, Discard 1. Pluck 1 of 4. You may play another Item this Turn."""
    def _discard_step():
        def _pluck_step():
            def _extra_item():
                card.owner.extra_item_plays = int(getattr(card.owner, "extra_item_plays", 0)) + 1
                if on_complete:
                    on_complete()
            helpers.pluck(ctx, xNumToHand=1, yNumPluckedFromDeck=4, on_complete=_extra_item)
        helpers.discard(ctx, xNum=1, whichPlayer="self", isRandom=False, on_complete=_pluck_step)
    helpers.gather(ctx, 3, on_complete=_discard_step)
    return


# ===========================================================================
# 48 — Harvest Festival (White Green Yellow)
# ===========================================================================

@register_effect(48, set_id="SET2")
def set2_trio_48_harvest_festival(card, ctx, on_complete=None):
    """Gain 1 Mana of any color, Draw a card.
    If you play this during your Main Phase, Dream a Random Basic Item into
    your Hand."""
    import random
    def _draw_step():
        def _main_bonus():
            if _is_main_phase(ctx):
                basic_items = ["Flowers", "Coffee Mug", "Camping Gear", "Textbook", "Skull Ring", "Fireworks"]
                name = random.choice(basic_items)
                set_id = "SET2" if name == "Fireworks" else "SET1"
                helpers.dream_named_card_to_zone(
                    ctx, name=name, set_id=set_id, target_zone="HAND",
                    which_player="self", on_complete=on_complete,
                )
            else:
                if on_complete:
                    on_complete()
        helpers.draw(ctx, amount=1, on_complete=_main_bonus)
    helpers.choose_any_mana(ctx, pCard=card, amount=1, isTemp=False, capacity=False,
                            on_complete=_draw_step)
    return


# ===========================================================================
# 49 — Skyline Fireworks Finale (White Blue Yellow)
# ===========================================================================

@register_effect(49, set_id="SET2")
def set2_trio_49_skyline_fireworks_finale(card, ctx, on_complete=None):
    """Pluck 2 of X, where X is 1 + the result of a roll of a 6-sided dice."""
    dice = helpers.roll_d6()
    x = 1 + dice
    ctx.notification_manager.show(
        "center", f"Skyline Fireworks Finale: rolled a {dice} — Pluck 2 of {x}."
    )
    helpers.pluck(ctx, xNumToHand=2, yNumPluckedFromDeck=x, on_complete=on_complete)
    return


# ===========================================================================
# 50 — Underworld Soiree (Black Pink Green)
# ===========================================================================

@register_effect(50, set_id="SET2")
def set2_trio_50_underworld_soiree(card, ctx, on_complete=None):
    """Gather 4, then Discard 1, then Dream X where X is the number of Items in
    your Used Pile. If you control no heroines on the field, return a card of
    your choice from the Used Pile to your Hand."""
    def _discard_step():
        def _dream_step():
            item_count = len(card.owner.deck.get_all_card_type_from_state(
                CardType.ITEM, card_state=CurrentState.USED))

            def _return_step():
                if card.owner.get_heroines_on_field() == 0:
                    helpers.return_from_used_pile(ctx, 1, _ALL_TYPES, "HAND", on_complete=on_complete)
                else:
                    if on_complete:
                        on_complete()

            if item_count <= 0:
                _return_step()
            else:
                helpers.dream(ctx, item_count, cardTypes=None, on_complete=_return_step)
        helpers.discard(ctx, xNum=1, whichPlayer="self", isRandom=False, on_complete=_dream_step)
    helpers.gather(ctx, 4, on_complete=_discard_step)
    return


# ===========================================================================
# 51 — Midnight Auction (Black Pink Blue)
# ===========================================================================

@register_effect(51, set_id="SET2")
def set2_trio_51_midnight_auction(card, ctx, on_complete=None):
    """Return an Event or Charm from your Used Pile to your Hand.
    If you play this during the Counter Op phase, you may look at the
    Opponent's Hand."""
    def _counter_peek():
        if not _is_counter_step(ctx):
            if on_complete:
                on_complete()
            return

        def _ask(choice):
            if str(choice).startswith("Yes"):
                helpers.reveal_zone_with_decision(
                    ctx,
                    zone="HAND",
                    questionText="Midnight Auction: look at your Opponent's Hand.",
                    optionList=["OK"],
                    on_complete=on_complete,
                )
            else:
                if on_complete:
                    on_complete()

        helpers.custom_question_return_choice(
            ctx,
            card=card,
            question_text="Midnight Auction: look at your Opponent's Hand?",
            optionsList=["Yes", "No"],
            on_complete=_ask,
            target_player=card.owner,
        )

    helpers.return_from_used_pile(ctx, 1, ["EVENT", "CHARM"], "HAND", on_complete=_counter_peek)
    return


# ===========================================================================
# 52 — Street Fair Brawl (Black Pink Yellow)
# ===========================================================================

@register_effect(52, set_id="SET2")
def set2_trio_52_street_fair_brawl(card, ctx, on_complete=None):
    """Send a Charm your Opponent controls to the Used Pile. Surge 2.
    If you play this during the Counter Op phase, you may instead send an
    Event your Opponent controls to the Used Pile with No Surge."""
    def _surge2():
        helpers.surge(ctx, 2, pCard=card, on_complete=on_complete)

    def _event_mode():
        _destroy_opponent(ctx, card, [CardType.EVENT], on_complete)

    def _charm_mode():
        _destroy_opponent(ctx, card, [CardType.CHARM], _surge2)

    if _is_counter_step(ctx):
        def _choose(choice):
            if "Event" in choice:
                _event_mode()
            else:
                _charm_mode()
        helpers.custom_question_return_choice(
            ctx,
            card=card,
            question_text="Street Fair Brawl: send a Charm to the Used Pile and Surge 2, or send an Event to the Used Pile with no Surge?",
            optionsList=["Send a Charm and Surge 2", "Send an Event (no Surge)"],
            on_complete=_choose,
            target_player=card.owner,
        )
    else:
        _charm_mode()
    return


# ===========================================================================
# 53 — Deep Blue Feast (Black Green Blue)
# ===========================================================================

@register_effect(53, set_id="SET2")
def set2_trio_53_deep_blue_feast(card, ctx, on_complete=None):
    """Choose to either: Send an Event your Opponent controls back to their
    Hand, or Flip a Non-Action, Non-Heroine Card from your Used Pile.
    If you play this during the Counter step, you may do both."""
    def _return_event(after=None):
        helpers.impact_x_card_types_from_state(
            ctx,
            impactChoice="HAND",
            cardTypes=[CardType.EVENT],
            fromStates=[CurrentState.FIELD],
            whichPlayer="opponent",
            xNum=1,
            isRandom=False,
            decision_player=card.owner,
            on_complete=after or on_complete,
        )

    def _flip_used(after=None):
        _flip_own_used(
            ctx, card, after or on_complete,
            card_filter=lambda c: c.card_type not in (CardType.ACTION, CardType.HEROINE),
        )

    def _both():
        _return_event(after=_flip_used)

    def _choose(choice):
        if "opponent Event" in choice:
            _return_event()
        else:
            _flip_used()

    if _is_counter_step(ctx):
        _both()
    else:
        helpers.custom_question_return_choice(
            ctx,
            card=card,
            question_text="Deep Blue Feast: return an opponent Event to their Hand, or Flip a Non-Action/Non-Heroine card from your Used Pile?",
            optionsList=["Return opponent Event to Hand", "Flip a card from my Used Pile"],
            on_complete=_choose,
            target_player=card.owner,
        )
    return


# ===========================================================================
# 54 — Ember Bazaar (Black Green Yellow)
# ===========================================================================

@register_effect(54, set_id="SET2")
def set2_trio_54_ember_bazaar(card, ctx, on_complete=None):
    """Discard 1. Surge 2. If you control a Hired-Hand, Draw 2."""
    def _surge_step():
        def _tribal():
            if helpers.controls_subtype(ctx, card.owner, "HIREDHAND"):
                helpers.draw(ctx, amount=2, on_complete=on_complete)
            else:
                if on_complete:
                    on_complete()
        helpers.surge(ctx, 2, pCard=card, on_complete=_tribal)
    helpers.discard(ctx, xNum=1, whichPlayer="self", isRandom=False, on_complete=_surge_step)
    return


# ===========================================================================
# 55 — Midnight Oil Ration (Black Blue Yellow)  [Spark ladder]
# ===========================================================================

@register_effect(55, set_id="SET2")
def set2_trio_55_midnight_oil_ration(card, ctx, on_complete=None):
    """Spark 2: Dream a random Set1 or Set2 Charm onto the Field under your
    Control. Spark 3: Search your Deck for an Action, add it to your Hand.
    Spark 4+: Search your Deck for a Card, Flip it (Put it on Top)."""
    spark = helpers.get_spark(ctx, card.owner)
    if spark == 2:
        helpers.dream_random_from_db(
            ctx, 1, sets=["SET1", "SET2"], cardTypes=[CardType.CHARM],
            target_zone="FIELD", which_player="self", on_complete=on_complete,
        )
    elif spark == 3:
        helpers.impact_x_card_types_from_state(
            ctx,
            impactChoice="HAND",
            cardTypes=[CardType.ACTION],
            fromStates=[CurrentState.DECK],
            whichPlayer="self",
            xNum=1,
            isRandom=False,
            decision_player=card.owner,
            on_complete=on_complete,
        )
    elif spark >= 4:
        helpers.impact_x_card_types_from_state(
            ctx,
            impactChoice="FLIP",
            cardTypes=_ALL_TYPES,
            fromStates=[CurrentState.DECK],
            whichPlayer="self",
            xNum=1,
            isRandom=False,
            decision_player=card.owner,
            on_complete=on_complete,
        )
    else:
        if on_complete:
            on_complete()
    return


# ===========================================================================
# 56 — Tropical Getaway (Pink Green Blue)
# ===========================================================================

@register_effect(56, set_id="SET2")
def set2_trio_56_tropical_getaway(card, ctx, on_complete=None):
    """Pluck 1 of X, where X is 5 minus the number of Heroines you control on
    the Field. If you control a Knight or Hired-Hand, Illuminate 4, then Draw
    a card."""
    def _tribal():
        if (helpers.controls_subtype(ctx, card.owner, "KNIGHT")
                or helpers.controls_subtype(ctx, card.owner, "HIREDHAND")):
            def _draw():
                helpers.draw(ctx, amount=1, on_complete=on_complete)
            helpers.illuminate(ctx, 4, on_complete=_draw)
        else:
            if on_complete:
                on_complete()

    x = 5 - card.owner.get_heroines_on_field()
    if x >= 1:
        helpers.pluck(ctx, xNumToHand=1, yNumPluckedFromDeck=x, on_complete=_tribal)
    else:
        _tribal()
    return


# ===========================================================================
# 57 — Sunset Picnic (Pink Green Yellow)
# ===========================================================================

@register_effect(57, set_id="SET2")
def set2_trio_57_sunset_picnic(card, ctx, on_complete=None):
    """Weave an Item. If you've already played an Item this turn, you may play
    an additional Item this turn.
    Spark 2: Dream a random Set1 or Set2 Pink, Green or Yellow Charm into the
    top 5 cards of your Deck."""
    # Snapshot the Item-limit state before Weave resolves: the bonus Item play
    # only applies if an Item was genuinely played earlier this turn.
    already_played_item = bool(getattr(card.owner, "played_item_this_turn", False))

    def _extra_item():
        if already_played_item:
            card.owner.extra_item_plays = int(getattr(card.owner, "extra_item_plays", 0)) + 1

        def _spark():
            if _spark_is(ctx, card, 2):
                helpers.dream_random_from_db(
                    ctx, 1, sets=["SET1", "SET2"], cardTypes=[CardType.CHARM],
                    colors=["PINK", "GREEN", "YELLOW"],
                    target_zone="DECK", position=5, which_player="self",
                    on_complete=on_complete,
                )
            else:
                if on_complete:
                    on_complete()
        _spark()

    helpers.weave(ctx, xNum=1, yType=["ITEM"], on_complete=_extra_item)
    return


# ===========================================================================
# 58 — Neon Confetti (Pink Blue Yellow)
# ===========================================================================

@register_effect(58, set_id="SET2")
def set2_trio_58_neon_confetti(card, ctx, on_complete=None):
    """Look at a random card of your Deck. If it costs exactly 3, you may Play
    it without paying its cost. If it costs less than 3, add it to your Hand.
    If it costs more than 3, you may choose to Flip it. If you do, Dream a copy
    of Neon Confetti and randomly insert it into your Deck. (Costs do not
    include Girl Mana)"""
    import random
    deck_cards = card.owner.deck.get_cards_in_state(CurrentState.DECK)
    if not deck_cards:
        if on_complete:
            on_complete()
        return
    target = random.choice(deck_cards)
    cost = helpers.total_mana_cost(target)
    ctx.notification_manager.show(
        "deck", f"Neon Confetti reveals {target.name} (mana cost {cost}).",
        card_list=[target],
    )

    def _free_play():
        ctx.play_from_zone_without_cost(target, "DECK")
        if on_complete:
            on_complete()

    if cost == 3:
        def _ask(choice):
            if str(choice).startswith("Yes"):
                _free_play()
            else:
                if on_complete:
                    on_complete()
        helpers.custom_question_return_choice(
            ctx,
            card=card,
            question_text=f"Neon Confetti: play {target.name} without paying its cost?",
            optionsList=["Yes", "No"],
            on_complete=_ask,
            target_player=card.owner,
        )
    elif cost < 3:
        target.current_state = CurrentState.HAND
        card.owner.add_card_to_hand(target)
        ctx.notify_card_draw(target)
        if on_complete:
            on_complete()
    else:
        def _ask(choice):
            if str(choice).startswith("Yes"):
                card.owner.deck.add_cards_to_top([target])
                helpers.insert_named_dreamed_into_deck(
                    ctx, "Neon Confetti", set_id="SET2", count=1,
                    which_player="self", on_complete=on_complete,
                )
            else:
                if on_complete:
                    on_complete()
        helpers.custom_question_return_choice(
            ctx,
            card=card,
            question_text=f"Neon Confetti: Flip {target.name} to the top of your Deck and Dream a copy of Neon Confetti into your Deck?",
            optionsList=["Yes", "No"],
            on_complete=_ask,
            target_player=card.owner,
        )
    return


# ===========================================================================
# 59 — Solstice Voyage (Green Blue Yellow)  [S+ bargain chain]
# ===========================================================================

@register_effect(59, set_id="SET2")
def set2_trio_59_solstice_voyage(card, ctx, on_complete=None):
    """Dream a random Hired-Hand Heroine. With the card still unknown, you may
    choose to reduce one of your Mana Capacities by 1. If you do, Flip the
    newly dreamt Heroine. If you do not reduce your Mana, you may choose to
    discard exactly 3 Item cards. If you do, Put the newly dreamt Heroine into
    your Hand. If you do not reduce your Mana or discard exactly 3 Items, your
    opponent is presented with the same options."""
    caster = card.owner
    opponent = ctx.get_inactive_player()

    # 1) Dream a random Hired-Hand Heroine face-down into the caster's USED pile.
    clones = helpers.dream_random_from_db(
        ctx, 1, sets=["SET1", "SET2"], cardTypes=[CardType.HEROINE],
        subtype="HIREDHAND", target_zone="USED", which_player=caster,
        reveal=False,
    )
    heroine = clones[0] if clones else None

    def _give_to_hand(player):
        if heroine is None:
            if on_complete:
                on_complete()
            return
        if heroine in caster.deck.cards:
            caster.deck.cards.remove(heroine)
        heroine.owner = player
        heroine.current_state = CurrentState.HAND
        player.deck.cards.append(heroine)
        player.add_card_to_hand(heroine)
        ctx.notify_card_draw(heroine)
        if on_complete:
            on_complete()

    def _flip_to_deck_top(player):
        if heroine is None:
            if on_complete:
                on_complete()
            return
        if heroine in caster.deck.cards:
            caster.deck.cards.remove(heroine)
        heroine.owner = player
        player.deck.add_cards_to_top([heroine])
        if on_complete:
            on_complete()

    def _caster_reduce():
        def _after_reduce():
            _flip_to_deck_top(caster)
        helpers.reduce_mana_capacity_choice(ctx, caster, on_complete=_after_reduce)

    def _caster_discard():
        def _after_discard():
            _give_to_hand(caster)
        helpers.discard_exactly_n_items(ctx, caster, 3, on_complete=_after_discard)

    def _opponent_choice():
        opp_has_items = len(
            [c for c in opponent.deck.get_cards_in_state(CurrentState.HAND)
             if c.card_type == CardType.ITEM]
        ) >= 3
        _mode = getattr(ctx, "game_mode", "human")
        opponent_chooser_is_ai = (
            _mode == "sim"
            or (_mode == "ai" and getattr(opponent, "name", "") == "OP")
        )

        if opponent_chooser_is_ai:
            import set2_ai_helpers
            def _ai_done(choice):
                if choice == "REDUCE":
                    set2_ai_helpers.ai_reduce_mana_capacity_choice(
                        ctx, opponent, on_complete=lambda: _flip_to_deck_top(opponent))
                elif choice == "DISCARD":
                    set2_ai_helpers.ai_discard_exactly_n_items(
                        ctx, opponent, 3, on_complete=lambda: _give_to_hand(opponent))
                else:
                    if on_complete:
                        on_complete()
            set2_ai_helpers.ai_solstice_opponent_choice(
                ctx, opponent, opp_has_items, on_complete=_ai_done)
        else:
            options = ["Reduce a Mana Capacity by 1 (Flip the Heroine to your Deck's Top)"]
            if opp_has_items:
                options.append("Discard exactly 3 Items (Put the Heroine into your Hand)")
            options.append("Decline")

            # Unswapped helpers: the AI dispatcher patches helpers.* to ai_*
            # while the OP bot plays, and this choice belongs to the human.
            from ai_dispatcher import normal_helper
            reduce_helper = normal_helper("reduce_mana_capacity_choice")
            discard_helper = normal_helper("discard_exactly_n_items")

            def _apply(choice):
                if "Reduce" in choice:
                    def _after_reduce():
                        _flip_to_deck_top(opponent)
                    reduce_helper(ctx, opponent, on_complete=_after_reduce)
                elif "Discard" in choice:
                    def _after_discard():
                        _give_to_hand(opponent)
                    discard_helper(ctx, opponent, 3, on_complete=_after_discard)
                else:
                    if on_complete:
                        on_complete()

            helpers.remote_choice_prompt(
                ctx,
                opponent,
                "Solstice Voyage: the caster passed — you may take one of the same options.",
                options,
                _apply,
                fallback_option="Decline",
                decision_timeout_seconds=90,
            )

    def _caster_choice(choice):
        if choice == "REDUCE":
            _caster_reduce()
        elif choice == "DISCARD":
            _caster_discard()
        else:
            _opponent_choice()

    caster_has_items = len(
        [c for c in caster.deck.get_cards_in_state(CurrentState.HAND)
         if c.card_type == CardType.ITEM]
    ) >= 3
    helpers.solstice_caster_choice(ctx, card, caster_has_items, on_complete=_caster_choice)
    return
