# game/effects/handlers/set2_heroine_effects.py
"""SET2 heroine effects — real handlers landing per-phase (set2-effect-handlers-spec.md).

Phase 2 (11, 12): conditional existing-mechanic heroines.
1-10, 13-15 remain stub-registered until their phases land.
"""
from game.effects.registry import register_effect
from game.effects import helpers
from card import CurrentState, CardType
from ingame_state import InGameState
from ingame_effects import CardEffect
from .set2_common import set2_stub_handler
import ai_effects_helpers


@register_effect(11, set_id="SET2")
def set2_heroine_11_shiro(card, ctx, on_complete=None):
    """When Shiro enters, if you have exactly 1 Card in Hand, Weave an Item
    and 2 Non-Items. Otherwise, Weave an Item and a Non-Item."""
    player = card.owner
    hand_count = len(player.deck.get_cards_in_state(CurrentState.HAND))

    if hand_count == 1:
        def _non_items():
            helpers.weave(ctx, xNum=2, yType=["HEROINE", "ACTION", "EVENT", "CHARM"], on_complete=on_complete)
        helpers.weave(ctx, xNum=1, yType=["ITEM"], on_complete=_non_items)
    else:
        def _non_item():
            helpers.weave(ctx, xNum=1, yType=["HEROINE", "ACTION", "EVENT", "CHARM"], on_complete=on_complete)
        helpers.weave(ctx, xNum=1, yType=["ITEM"], on_complete=_non_item)
    return


@register_effect(12, set_id="SET2")
def set2_heroine_12_aimi(card, ctx, on_complete=None):
    """When Aimi enters, if your Opponent controls 2 Heroines or Less, they Flip
    a Card of their Choice from their Used Pile. If they control 3 Heroines,
    they return a Heroine of their Choice from the Field to their Hand."""
    gamestate = ctx.CurrentGameState
    if gamestate not in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        return

    opponent = ctx.get_inactive_player()
    opp_heroines = sum(
        1 for c in opponent.deck.get_cards_in_state(CurrentState.FIELD)
        if c.card_type == CardType.HEROINE
    )

    # Opponent-choice routing: when the opponent is AI-controlled (sim mode, or
    # ai mode vs the OP bot), the AI helper auto-picks. In multiplayer, the
    # human helper sends a remote decision prompt to the opponent's seat so
    # THEY choose, and we reconcile their private hand via decision resolutions
    # (mirrors SET1 Card 88 Suppressed Insights and SET2 Riva #5).
    _mode = getattr(ctx, "game_mode", "human")
    opponent_chooser_is_ai = (
        _mode == "sim"
        or (_mode == "ai" and getattr(opponent, "name", "") == "OP")
    )
    if opponent_chooser_is_ai:
        impact_helper = ai_effects_helpers.ai_impact_x_card_types_from_state
    else:
        # Unswapped helper: the AI dispatcher patches helpers.* to ai_* while
        # the OP bot plays, and this decision belongs to the human opponent.
        from ai_dispatcher import normal_helper
        impact_helper = normal_helper("impact_x_card_types_from_state")

    # Track the remote decision so the opponent's private state is reconciled
    # once the effect resolves. Only one branch runs per play, but the list
    # keeps the pattern uniform with Riva and safe for future multi-step cards.
    resolutions = []

    def remember_resolution(decision_id, selected_cards, impact_choice):
        resolutions.append((decision_id, list(selected_cards or []), impact_choice))

    def finish_aimi():
        _send = getattr(helpers, "_send_remote_decision_resolution", None)
        if callable(_send):
            for decision_id, selected_cards, impact_choice in resolutions:
                _send(ctx, decision_id, opponent, selected_cards, impact_choice)
        if on_complete:
            on_complete()

    if opp_heroines <= 2:
        # Opponent flips a card of THEIR choice from THEIR Used pile.
        impact_helper(
            ctx,
            impactChoice="FLIP",
            cardTypes=[CardType.HEROINE, CardType.ACTION, CardType.EVENT, CardType.ITEM, CardType.CHARM],
            fromStates=[CurrentState.USED],
            whichPlayer="opponent",
            xNum=1,
            isRandom=False,
            decision_player=opponent,
            target_player=opponent,
            question="Aimi: choose a card from your Used Pile to Flip to the top of your Deck.",
            on_remote_resolution=lambda d, s: remember_resolution(d, s, "FLIP"),
            on_complete=finish_aimi,
        )
    elif opp_heroines == 3:
        # Opponent returns a Heroine of THEIR choice from their Field.
        impact_helper(
            ctx,
            impactChoice="HAND",
            cardTypes=[CardType.HEROINE],
            fromStates=[CurrentState.FIELD],
            whichPlayer="opponent",
            xNum=1,
            isRandom=False,
            decision_player=opponent,
            target_player=opponent,
            question="Aimi: choose a Heroine on your Field to return to your Hand.",
            on_remote_resolution=lambda d, s: remember_resolution(d, s, "HAND"),
            on_complete=finish_aimi,
        )
    else:
        finish_aimi()
    return


# ===========================================================================
# Phase 3 — Spark heroines (spec §7 Phase 3)
# ===========================================================================

@register_effect(1, set_id="SET2")
def set2_heroine_1_solara(card, ctx, on_complete=None):
    """When Solara enters, increase your Spark Counter by 2. At the Start of
    your Turn, your next Action costs 1 less mana."""
    gamestate = ctx.CurrentGameState
    match gamestate:
        case InGameState.TURN_START:
            helpers.reduce_next_cost(ctx, role="ACTION", value=-1, on_complete=on_complete)
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_START,
                    name="Solara SOT: next Action -1",
                    card=card,
                    player=card.owner,
                )
            )
            helpers.add_spark(ctx, card.owner, 2)
            if on_complete:
                on_complete()
            return
        case _:
            return
    return


@register_effect(2, set_id="SET2")
def set2_heroine_2_lysette(card, ctx, on_complete=None):
    """When Lysette enters, Illuminate 4. Spark 2: Draw 1. Spark 4: Gain 1 mana
    of any color. Draw 1 card."""
    gamestate = ctx.CurrentGameState
    if gamestate not in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        return

    def _spark_bonuses():
        player = card.owner
        def _spark4():
            def _draw_spark4():
                helpers.draw(ctx, amount=1, on_complete=on_complete)
            helpers.choose_any_mana(ctx, pCard=card, amount=1, isTemp=False,
                                    on_complete=_draw_spark4)

        # Spark N is an exact-match trigger: Spark 2 fires only when the
        # counter is exactly 2, Spark 4 only when it is exactly 4.
        spark = helpers.get_spark(ctx, player)
        if spark == 2:
            helpers.draw(ctx, amount=1, on_complete=on_complete)
        elif spark == 4:
            _spark4()
        else:
            if on_complete:
                on_complete()

    helpers.illuminate(ctx, xNum=4, on_complete=_spark_bonuses)
    return


@register_effect(4, set_id="SET2")
def set2_heroine_4_helia(card, ctx, on_complete=None):
    """When Helia enters, reveal cards from the top of your Deck until you
    reveal an Action. Put it into your hand. Shuffle your deck. Spark 3: Your
    next Action costs 1 less Mana."""
    gamestate = ctx.CurrentGameState
    if gamestate not in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        return

    def _spark_check():
        if helpers.get_spark(ctx, card.owner) == 3:
            helpers.reduce_next_cost(ctx, role="ACTION", value=-1, on_complete=on_complete)
        else:
            if on_complete:
                on_complete()

    helpers.reveal_until_type_to_hand(ctx, cardTypes=["ACTION"], on_complete=_spark_check)
    return


@register_effect(5, set_id="SET2")
def set2_heroine_5_riva(card, ctx, on_complete=None):
    """When Riva enters, your opponent Flips 1 card of their choice from their
    Hand. Spark 2: They Flip an additional card. Spark 5: They Shuffle an
    additional random card from their Hand into their Deck."""
    gamestate = ctx.CurrentGameState
    if gamestate not in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        return

    opponent = ctx.get_inactive_player()

    # Opponent-choice routing: when the opponent is AI-controlled (sim mode, or
    # ai mode vs the OP bot), the AI helper auto-picks. In multiplayer, the
    # human helper sends a remote decision prompt to the opponent's seat so
    # THEY choose, and we reconcile their private hand via decision resolutions
    # (mirrors SET1 Card 88 Suppressed Insights).
    _mode = getattr(ctx, "game_mode", "human")
    opponent_chooser_is_ai = (
        _mode == "sim"
        or (_mode == "ai" and getattr(opponent, "name", "") == "OP")
    )
    if opponent_chooser_is_ai:
        impact_helper = ai_effects_helpers.ai_impact_x_card_types_from_state
    else:
        # Unswapped helper: the AI dispatcher patches helpers.* to ai_* while
        # the OP bot plays, and this decision belongs to the human opponent.
        from ai_dispatcher import normal_helper
        impact_helper = normal_helper("impact_x_card_types_from_state")

    # Track every remote decision so the opponent's private hand state is
    # reconciled after the whole Riva chain (flip + flip + shuffle) resolves.
    resolutions = []

    def remember_resolution(decision_id, selected_cards, impact_choice="FLIP"):
        resolutions.append((decision_id, list(selected_cards or []), impact_choice))

    def finish_riva():
        _send = getattr(helpers, "_send_remote_decision_resolution", None)
        if callable(_send):
            for decision_id, selected_cards, impact_choice in resolutions:
                _send(ctx, decision_id, opponent, selected_cards, impact_choice)
        if on_complete:
            on_complete()

    def _spark5():
        # Random shuffle from the opponent's Hand into their Deck — no choice.
        impact_helper(
            ctx,
            impactChoice="SHUFFLE",
            cardTypes=[CardType.HEROINE, CardType.ACTION, CardType.EVENT, CardType.ITEM, CardType.CHARM],
            fromStates=[CurrentState.HAND],
            whichPlayer="opponent",
            xNum=1,
            isRandom=True,
            decision_player=opponent,
            on_complete=finish_riva,
        )

    def _second_flip():
        impact_helper(
            ctx,
            impactChoice="FLIP",
            cardTypes=[CardType.HEROINE, CardType.ACTION, CardType.EVENT, CardType.ITEM, CardType.CHARM],
            fromStates=[CurrentState.HAND],
            whichPlayer="opponent",
            xNum=1,
            isRandom=False,
            decision_player=opponent,
            target_player=opponent,
            question="Riva: choose a card from your Hand to Flip to the top of your Deck.",
            on_remote_resolution=remember_resolution,
            on_complete=finish_riva,
        )

    def _first_flip():
        def _after_flip():
            # Spark N is an exact-match trigger: at 2 an extra Flip, at 5 a
            # Shuffle — a counter of 3 or 4 fires neither bonus.
            spark = helpers.get_spark(ctx, card.owner)
            if spark == 2:
                _second_flip()
            elif spark == 5:
                _spark5()
            else:
                finish_riva()
        impact_helper(
            ctx,
            impactChoice="FLIP",
            cardTypes=[CardType.HEROINE, CardType.ACTION, CardType.EVENT, CardType.ITEM, CardType.CHARM],
            fromStates=[CurrentState.HAND],
            whichPlayer="opponent",
            xNum=1,
            isRandom=False,
            decision_player=opponent,
            target_player=opponent,
            question="Riva: choose a card from your Hand to Flip to the top of your Deck.",
            on_remote_resolution=remember_resolution,
            on_complete=_after_flip,
        )

    _first_flip()
    return


@register_effect(7, set_id="SET2")
def set2_heroine_7_dina(card, ctx, on_complete=None):
    """When Dina enters, Surge 1. Spark 2: Surge 1. Spark 4: Surge 2."""
    gamestate = ctx.CurrentGameState
    if gamestate not in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        return

    def _surge1():
        # Spark N is an exact-match trigger: at 2 an extra Surge 1, at 4 an
        # extra Surge 2 — a counter of 3 fires neither bonus.
        spark = helpers.get_spark(ctx, card.owner)
        if spark == 2:
            helpers.surge(ctx, 1, pCard=card, on_complete=on_complete)
        elif spark == 4:
            helpers.surge(ctx, 2, pCard=card, on_complete=on_complete)
        else:
            if on_complete:
                on_complete()

    helpers.surge(ctx, 1, pCard=card, on_complete=_surge1)
    return


@register_effect(10, set_id="SET2")
def set2_heroine_10_talia(card, ctx, on_complete=None):
    """When Talia enters, Surge 2, then Tuck a random card from your Hand.
    Spark 2: Draw 2 cards."""
    gamestate = ctx.CurrentGameState
    if gamestate not in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        return

    def _spark_check():
        if helpers.get_spark(ctx, card.owner) == 2:
            helpers.draw(ctx, amount=2, on_complete=on_complete)
        else:
            if on_complete:
                on_complete()

    def _tuck():
        helpers.impact_x_card_types_from_state(
            ctx,
            impactChoice="TUCK",
            cardTypes=[CardType.HEROINE, CardType.ACTION, CardType.EVENT, CardType.ITEM, CardType.CHARM],
            fromStates=[CurrentState.HAND],
            whichPlayer="self",
            xNum=1,
            isRandom=True,
            on_complete=_spark_check,
        )

    helpers.surge(ctx, 2, pCard=card, on_complete=_tuck)
    return


# ===========================================================================
# Phase 4 — Surge heroines (spec §7 Phase 4)
# ===========================================================================

@register_effect(3, set_id="SET2")
def set2_heroine_3_maribelle(card, ctx, on_complete=None):
    """When Maribelle enters, Weave a Charm. Spark 3: Add Y, P, and G to your
    mana pool for this turn."""
    gamestate = ctx.CurrentGameState
    if gamestate not in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        return

    def _spark_bonus():
        if helpers.get_spark(ctx, card.owner) == 3:
            player = card.owner
            for color in ("YELLOW", "PINK", "GREEN"):
                player.add_temporary_mana_to_pool(color, 1)
            if on_complete:
                on_complete()
        else:
            if on_complete:
                on_complete()

    helpers.weave(ctx, xNum=1, yType=["CHARM"], on_complete=_spark_bonus)
    return


@register_effect(6, set_id="SET2")
def set2_heroine_6_kaela(card, ctx, on_complete=None):
    """When Kaela enters, Surge 3. At the Start of your Turn, if you have 3 or
    more temporary mana, Draw 2 cards."""
    gamestate = ctx.CurrentGameState
    match gamestate:
        case InGameState.TURN_START:
            if helpers.current_temp_mana(card.owner) >= 3:
                helpers.draw(ctx, amount=2, on_complete=on_complete)
            else:
                if on_complete:
                    on_complete()
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_START,
                    name="Kaela SOT: temp-mana check draw 2",
                    card=card,
                    player=card.owner,
                )
            )
            helpers.surge(ctx, 3, pCard=card, on_complete=on_complete)
            return
        case _:
            return
    return


@register_effect(8, set_id="SET2")
def set2_heroine_8_safa(card, ctx, on_complete=None):
    """When Safa enters, Surge X, where X is your Spark Counter. At the End of
    your Turn, if you spent 3 or more temporary mana this turn, your opponent
    Tucks a random card from their Hand."""
    gamestate = ctx.CurrentGameState
    match gamestate:
        case InGameState.TURN_END:
            if card.owner.temp_mana_spent_this_turn >= 3:
                helpers.impact_x_card_types_from_state(
                    ctx,
                    impactChoice="TUCK",
                    cardTypes=[CardType.HEROINE, CardType.ACTION, CardType.EVENT, CardType.ITEM, CardType.CHARM],
                    fromStates=[CurrentState.HAND],
                    whichPlayer="opponent",
                    xNum=1,
                    isRandom=True,
                    on_complete=on_complete,
                )
            else:
                if on_complete:
                    on_complete()
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_END,
                    name="Safa EOT: temp-spent check tuck",
                    card=card,
                    player=card.owner,
                )
            )
            helpers.surge_x_spark(ctx, pCard=card, on_complete=on_complete)
            return
        case _:
            return
    return


@register_effect(9, set_id="SET2")
def set2_heroine_9_elowen(card, ctx, on_complete=None):
    """When Elowen enters, Surge 1. Reveal the top 3 cards of your Deck. You may
    put an Action from among them into your hand. Put the rest on the bottom.
    If you control another Knight, Illuminate 2."""
    gamestate = ctx.CurrentGameState
    if gamestate not in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        return

    def _knight_check():
        knight_count = helpers.count_subtype_in_zone(ctx, card.owner, "KNIGHT", CurrentState.FIELD)
        # "another Knight" — exclude the entering Elowen herself (she is on the
        # field by dispatch time), so count others.
        others = knight_count - (1 if card.sub_type == "KNIGHT" else 0)
        if others >= 1:
            helpers.illuminate(ctx, xNum=2, on_complete=on_complete)
        else:
            if on_complete:
                on_complete()

    def _top3():
        helpers.look_top_x_add_y_TYPE_to_hand_rest_bottom(
            ctx, xTopCards=3, yNumberToHand=1, cardTypes=[CardType.ACTION],
            on_complete=_knight_check,
        )

    helpers.surge(ctx, 1, pCard=card, on_complete=_top3)
    return


# ===========================================================================
# Phase 5 — Dream heroines (spec §7 Phase 5)
# ===========================================================================

@register_effect(13, set_id="SET2")
def set2_heroine_13_erina(card, ctx, on_complete=None):
    """When Erina enters, Draw a Card. At the End of your Turn, randomly Dream
    either a Gilded Thyme Leaf or a Silver-plated Buckle onto the Field."""
    gamestate = ctx.CurrentGameState
    match gamestate:
        case InGameState.TURN_END:
            # Random dream of one of the two named cards ONTO the Field.
            import random
            name = random.choice(["Gilded Thyme Leaf", "Silver-plated Buckle"])
            helpers.dream_named_card_to_zone(
                ctx, name=name, target_zone="FIELD", which_player="self",
                on_complete=on_complete,
            )
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_END,
                    name="Erina EOT: dream named charm onto Field",
                    card=card,
                    player=card.owner,
                )
            )
            helpers.draw(ctx, amount=1, on_complete=on_complete)
            return
        case _:
            return
    return


@register_effect(14, set_id="SET2")
def set2_heroine_14_princess_guard(card, ctx, on_complete=None):
    """When The Princess' Personal Guard enters, Dream 3. At the End of your
    Turn, if you have 10 or more Dreamed Heroines in your Used Pile, Flip one
    chosen randomly to Third from the Top of your Deck."""
    gamestate = ctx.CurrentGameState
    match gamestate:
        case InGameState.TURN_END:
            dreamed_used = helpers.count_dreamed_in_zone(
                ctx, card.owner, CurrentState.USED, ["HEROINE"]
            )
            if dreamed_used >= 10:
                used_heroines = [
                    c for c in card.owner.deck.get_cards_in_state(CurrentState.USED)
                    if c.is_dream_created and c.card_type == CardType.HEROINE
                ]
                if used_heroines:
                    import random
                    chosen = random.choice(used_heroines)
                    helpers.flip_card_to_position(
                        ctx, chosen, position_from_top=3, on_complete=on_complete
                    )
                else:
                    if on_complete:
                        on_complete()
            else:
                if on_complete:
                    on_complete()
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_END,
                    name="Princess' Guard EOT: dreamed-heroine flip check",
                    card=card,
                    player=card.owner,
                )
            )
            helpers.dream(ctx, xNum=3, cardTypes=["HEROINE"], on_complete=on_complete)
            return
        case _:
            return
    return


# ===========================================================================
# Phase 6 — Special heroine (spec §7 Phase 6)
# ===========================================================================

@register_effect(15, set_id="SET2")
def set2_heroine_15_mira(card, ctx, on_complete=None):
    """When Mira enters, Dream a random basic Item into your Hand. (Flowers,
    Coffee Mug, Camping Gear, Textbook, Skull Ring and Fireworks are Basic
    Items). If you control 2 or more Heroines, You may choose any color of
    Mana when you play a Dreamed Item."""
    gamestate = ctx.CurrentGameState
    if gamestate not in (InGameState.MAIN_ONE, InGameState.MAIN_TWO, InGameState.COUNTER_OP):
        return

    # NOTE: the "choose any color of Mana when you play a Dreamed Item" half of
    # this card is enforced at the mana-gain site instead of via a Player flag:
    # see helpers.mira_any_color_item_active / helpers.gain_item_mana.

    import random
    basic_items = ["Flowers", "Coffee Mug", "Camping Gear", "Textbook", "Skull Ring", "Fireworks"]
    name = random.choice(basic_items)
    set_id = "SET2" if name == "Fireworks" else "SET1"
    helpers.dream_named_card_to_zone(
        ctx, name=name, set_id=set_id, target_zone="HAND",
        which_player="self", on_complete=on_complete,
    )
    return
