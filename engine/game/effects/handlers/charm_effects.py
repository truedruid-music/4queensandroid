# event_effects.py
from debug_log import debug
from game.effects.registry import *
from game.effects.helpers import *
from game.effects import helpers
import ai_effects_helpers
from ingame_state import InGameState
from ingame_effects import CardEffect
from WhosTurn import WhosTurn


def _should_use_ai_helpers(ctx):
    """
    Detect if we should use AI effect helpers.
    Returns True if the active player is controlled by AI.

    AI action windows:
    - OP's normal turn (in ai/sim mode).
    - COUNTER_OP during PLAYER_TURN (OP response window, in ai/sim mode).
    - Any turn in sim mode (both players are AI).

    Only uses AI helpers in 'ai' or 'sim' mode. In multiplayer mode,
    this always returns False since both players are human-controlled.
    """
    try:
        mode = getattr(ctx, "game_mode", "human")
        # In sim mode, both players are AI — always use AI helpers
        if mode == "sim":
            return True
        # In ai mode, check for OP turn or counter-response windows
        if mode == "ai":
            from WhosTurn import WhosTurn
            if ctx.WhosTurnIsIt == WhosTurn.OP_TURN:
                return True
            if ctx.CurrentGameState == InGameState.COUNTER_OP and ctx.WhosTurnIsIt == WhosTurn.PLAYER_TURN:
                return True
    except Exception:
        pass
    return False

@register_effect(126) #TESTED
def gilded_thyme_leaf(card, ctx, on_complete=None):
    """ When this enters the field, Gather X, where X is twice the number of CHARMs you control.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Enters effect for Guilded Thyme Leaf - MAIN 1")

            #first we gotta get the number of charms on the field.
            numCharms = 1 + ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD,CardType.CHARM)

            helpers.gather(ctx, value=2*numCharms, on_complete=on_complete)

            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Enters effect for Guilded Thyme Leaf - MAIN 2")
            #first we gotta get the number of charms on the field.
            numCharms = 1 + ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD,CardType.CHARM)

            helpers.gather(ctx, value=2*numCharms, on_complete=on_complete)

            return
        case InGameState.COUNTER_OP: #though technically you can't play it - it can be RECALL'd or lucked onto the Field
            debug("[DEBUG] Enters effect for Guilded Thyme Leaf - INTERRUPT")
            #first we gotta get the number of charms on the field.
            numCharms = 1 + ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD,CardType.CHARM)

            helpers.gather(ctx, value=2*numCharms, on_complete=on_complete)

            return
        case _:
            return

    return


@register_effect(127) #TESTED
def sproutstone_bud(card, ctx, on_complete=None):
    """When this enters, Dream X, where X is twice the number of Charms you control.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Enters effect for Sproutstone Bud - MAIN 1")
            #first we gotta get the number of charms on the field.
            numCharms = 1 + ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD,CardType.CHARM)

            helpers.dream(ctx, xNum=2*numCharms, on_complete=on_complete)

            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Enters effect for Sproutstone Bud - MAIN 2")
            #first we gotta get the number of charms on the field.
            numCharms = 1 + ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD,CardType.CHARM)

            helpers.dream(ctx, xNum=2*numCharms, on_complete=on_complete)

            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Enters effect for Sproutstone Bud - INTERRUPT")
            #first we gotta get the number of charms on the field.
            numCharms = 1 + ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD,CardType.CHARM)

            helpers.dream(ctx, xNum=2*numCharms, on_complete=on_complete)

            return
        case _:
            return

    return


@register_effect(128) #TESTED
def verdant_knot_relic(card, ctx, on_complete=None):
    """When this enters the field, Gather 3.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Enters effect for Verdant Knot Relic - MAIN 1")
            helpers.gather(ctx,
                           value=3,
                           on_complete=on_complete)
            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Enters effect for Verdant Knot Relic - MAIN 2")
            helpers.gather(ctx,
                           value=3,
                           on_complete=on_complete)
            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Enters effect for Verdant Knot Relic - INTERRUPT")
            helpers.gather(ctx,
                           value=3,
                           on_complete=on_complete)
            return
        case _:
            return

    return


@register_effect(129) #TESTED
def mosswhisper_token(card, ctx, on_complete=None):
    """When this enters, you may return an Item from your Used Pile to the top of your Deck.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activating effect for Mosswhisper Token - MAIN 1")

            helpers.return_from_used_pile(ctx,
                                          xNumberToHand=1,
                                          cardTypes=["ITEM"],
                                          destination="DECK",
                                          on_complete=on_complete,
                                          mayDecision=True)

            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activating effect for Mosswhisper Token - MAIN 2")
            helpers.return_from_used_pile(ctx,
                                          xNumberToHand=1,
                                          cardTypes=["ITEM"],
                                          destination="DECK",
                                          on_complete=on_complete,
                                          mayDecision=True)

            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Mosswhisper Token - INTERRUPT")
            helpers.return_from_used_pile(ctx,
                                          xNumberToHand=1,
                                          cardTypes=["ITEM"],
                                          destination="DECK",
                                          on_complete=on_complete,
                                          mayDecision=True)

            return
        case _:
            return

    return


@register_effect(130) #TESTED
def colorful_hat_feather(card, ctx, on_complete=None):
    """When this enters, look at the top 4 cards of your Deck. 
    You may reveal an Event among them and put it into your hand.
    """
    gamestate = ctx.CurrentGameState
    
    # Select the appropriate helper based on whether AI is playing
    helper_func = ai_effects_helpers.ai_look_top_X_add_Y_TYPE_to_ZONE if _should_use_ai_helpers(ctx) else helpers.look_top_X_add_Y_TYPE_to_ZONE

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Rootbound Sprig - MAIN 1")
            helper_func(ctx,
                        xTopCards=4,
                        yNumberToHand=1,
                        cardTypes=["EVENT"],
                        move_leftovers_to_bottom=False,
                        on_complete=on_complete)
            return
        case _:
            return

    return


@register_effect(131) #TESTED
def glowing_cloverbud_branch(card, ctx, on_complete=None):
    """When this enters the field, draw 1 card.
    Activate: Tuck the top card of OPs deck.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:

        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activating effect for Glowing Cloverbud Branch - MAIN 1")
            helpers.draw(ctx, amount=1, on_complete=on_complete)
            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activating effect for Glowing Cloverbud Branch - MAIN 2")
            helpers.draw(ctx, amount=1, on_complete=on_complete)
            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Glowing Cloverbud Branch - INTERRUPT")
            helpers.draw(ctx, amount=1, on_complete=on_complete)
            return
        case _:
            return

    return

@register_effect(132) #TESTED
def brilliant_moonpetal_bud(card, ctx, on_complete=None):
    """When this enters the field, Tuck 1, then draw a card.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activating effect for Brilliant Moonpetal Bud - MAIN 1")
            def _uponTuck():
                helpers.draw(ctx, 1, on_complete=on_complete)
            
            helpers.tuck(ctx,
                         x=1,
                         fromState=CurrentState.HAND,
                         on_complete=_uponTuck
                         )

            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activating effect for Brilliant Moonpetal Bud - MAIN 2")
            def _uponTuck():
                helpers.draw(ctx, 1, on_complete=on_complete)
            
            helpers.tuck(ctx,
                         x=1,
                         fromState=CurrentState.HAND,
                         on_complete=_uponTuck
                         )

            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Brilliant Moonpetal Bud - INTERRUPT")
            def _uponTuck():
                helpers.draw(ctx, 1, on_complete=on_complete)
            
            helpers.tuck(ctx,
                         x=1,
                         fromState=CurrentState.HAND,
                         on_complete=_uponTuck
                         )

            return
        case _:
            return

    return


@register_effect(133) #TESTED
def heartstring_keepsake(card, ctx, on_complete=None):
    """When this enters, Peak X, where X is twice the number of Charms you control.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activating effect for Heartstring Keepsake - MAIN 1")
            numCharms = 1 + ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD,CardType.CHARM)

            (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, 
                         x=2*numCharms, 
                         on_complete=on_complete
                         )

            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activating effect for Heartstring Keepsake - MAIN 2")
            numCharms = 1 + ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD,CardType.CHARM)

            (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, 
                         x=2*numCharms, 
                         on_complete=on_complete
                         )

            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Heartstring Keepsake - INTERRUPT")
            numCharms = 1 + ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD,CardType.CHARM)

            (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, 
                         x=2*numCharms, 
                         on_complete=on_complete
                         )

            return
        case _:
            return

    return


@register_effect(134) #TESTED
def roselight_trinket(card, ctx, on_complete=None):
    """When this enters the field, Pluck 1 of 3.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:

        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Roselight Trinket - MAIN 1")
            (ai_effects_helpers.ai_pluck if _should_use_ai_helpers(ctx) else helpers.pluck)(ctx,
                          xNumToHand=1,
                          yNumPluckedFromDeck=3,
                          on_complete=on_complete
                          )

            return
        case _:
            return

    return


@register_effect(135) #TESTED
def ribbon_of_echoes(card, ctx, on_complete=None):
    """
    When this enters, look at the bottom 2 cards of your Deck. Put a HEROINE or EVENT into your hand.
    """
    gamestate = ctx.CurrentGameState

    # Guard: deck may be empty or have only 1 card
    deck_cards = card.owner.deck.get_cards_in_state("DECK")
    bot_two = []
    if len(deck_cards) == 1:
        bot_two.append(deck_cards[-1])
    if len(deck_cards) >= 2:
        bot_two.append(deck_cards[-1])
        bot_two.append(deck_cards[-2])

    if len(bot_two) < 1:
        debug("[DEBUG] Ribbon of Echoes: Deck empty, nothing to reveal")
        if on_complete:
            on_complete()
        return

    options = []

    for iCard in bot_two:
        if iCard.card_type == CardType.HEROINE or iCard.card_type == CardType.EVENT:
            options.append(iCard)

    da_question = "Add which card to Hand?"
    da_options = []

    for pCard in options:
        da_options.append(pCard.name)

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating play effect for Ribbon of Echoes")

            # In headless/sim mode, modals may not work; auto-resolve instead
            is_headless = _should_use_ai_helpers(ctx)

            if is_headless:
                # Auto-pick: add first eligible HEROINE/EVENT to hand
                debug(f"[AI] Ribbon of Echoes HEADLESS MODE")
                if len(options) == 0:
                    if on_complete:
                        on_complete()
                elif len(options) >= 1:
                    card.owner.add_card_to_hand(options[0])
                    debug(f"[AI] Ribbon of Echoes auto-added: {options[0].name}")
                    if on_complete:
                        on_complete()
                return

            def _after_look():

                if len(options) == 0: #shortcut if there are none
                    debug(f"[DEBUG] Ribbon of Echoes shortcut out, no options")
                    if (on_complete):
                        on_complete()
                    return 

                def _choice(chosen_card):

                    for qCard in options:
                        if qCard.name == chosen_card:
                            card.owner.add_card_to_hand(qCard)
                            debug(f"[DEBUG] Ribbon of Echoes player chose: {qCard.name}")

                    if (on_complete):
                        on_complete()
                    return

                if len(options) == 1:
                    #auto-add the one.
                    card.owner.add_card_to_hand(options[0])
                    debug(f"[DEBUG] Ribbon of Echoes auto-added: {options[0].name}")

                    if (on_complete):
                        on_complete()
                    return

                elif len(options) == 2:

                    helpers.custom_question_return_choice(ctx,
                                                        card=card,
                                                        question_text=da_question,
                                                        optionsList=da_options,
                                                        on_complete=_choice
                                                        )

            ctx.modals.show_card_list_modal(card_list=bot_two, 
                                            callback=None, 
                                            on_dismiss=_after_look,
                                            title="Bottom 2 Cards of your Deck.")

            return
        case _:
            return

    return


@register_effect(136) #TESTED
def blushpetal_relic(card, ctx, on_complete=None):
    """When this enters the field, draw a card.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activating effect for Blushpetal Relic - MAIN 1")
            helpers.draw(ctx, amount=1, on_complete=on_complete)
            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activating effect for Blushpetal Relic - MAIN 2")
            helpers.draw(ctx, amount=1, on_complete=on_complete)
            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Blushpetal Relic - INTERRUPT")
            helpers.draw(ctx, amount=1, on_complete=on_complete)
            return
        case _:
            return

    return


@register_effect(137) #TESTED
def crystal_dew_bunch(card, ctx, on_complete=None):
    """
    When this enters, Illuminate X, where X is twice the number of Charms you control.
    """
    gamestate = ctx.CurrentGameState
    illuminate_helper = ai_effects_helpers.ai_illuminate if _should_use_ai_helpers(ctx) else helpers.illuminate

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activating effect for Crystal Dew Bunch - MAIN 1")
            numCharms = 1 + ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD,CardType.CHARM)

            illuminate_helper(ctx, 
                         xNum=2*numCharms, 
                         on_complete=on_complete
                         )

            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activating effect for Crystal Dew Bunch - MAIN 2")
            numCharms = 1 + ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD,CardType.CHARM)

            illuminate_helper(ctx, 
                         xNum=2*numCharms, 
                         on_complete=on_complete
                         )

            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Crystal Dew Bunch - INTERRUPT")
            numCharms = 1 + ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD,CardType.CHARM)

            illuminate_helper(ctx, 
                         xNum=2*numCharms, 
                         on_complete=on_complete
                         )

            return
        case _:
            return

    return


@register_effect(138) #TESTED
def sack_of_tideglass(card, ctx, on_complete=None):
    """When this enters the field, Look at the Opponent's Hand.
    """
    gamestate = ctx.CurrentGameState
    helper_func = ai_effects_helpers.ai_reveal_zone_with_decision if _should_use_ai_helpers(ctx) else helpers.reveal_zone_with_decision

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activating effect for Sack of Tideglass - MAIN 1")
            helper_func(ctx,
                        zone="HAND",
                        questionText="Your Opponents Hand.",
                        optionList=["OK"],
                        on_complete=on_complete
                        )

            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activating effect for Sack of Tideglass - MAIN 2")
            helper_func(ctx,
                        zone="HAND",
                        questionText="Your Opponents Hand.",
                        optionList=["OK"],
                        on_complete=on_complete
                        )

            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Sack of Tideglass - INTERRUPT")
            helper_func(ctx,
                        zone="HAND",
                        questionText="Your Opponents Hand.",
                        optionList=["OK"],
                        on_complete=on_complete
                        )

            return
        case _:
            return

    return


@register_effect(139) #TESTED
def frostwhorl_shard(card, ctx, on_complete=None):
    """
    When this enters, Weave an Action.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:

        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activating effect for Frostwhorl Shard - MAIN 1")
            helpers.weave(ctx, xNum=1, yType=CardType.ACTION, on_complete=on_complete)
            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activating effect for Frostwhorl Shard - MAIN 2")
            helpers.weave(ctx, xNum=1, yType=CardType.ACTION, on_complete=on_complete)
            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Frostwhorl Shard - INTERRUPT")
            helpers.weave(ctx, xNum=1, yType=CardType.ACTION, on_complete=on_complete)
            return

        case _:
            return

    return


@register_effect(140)
def echoquartz_bloom(card, ctx, on_complete=None):
    """
    When this enters the field, 
    The next time that card's triggered ability would trigger this turn, 
    it triggers an additional time.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activating effect for Echoquartz Bloom - MAIN 1")
            card.owner.repeat_factor += 1
            ctx.notification_manager.show(      
                "center", 
                f"Repeat Factor is now {card.owner.repeat_factor}!" 
            )
            debug("[DEBUG] Repeat Factor is now {card.owner.repeat_factor} after Echoquartz Bloom - MAIN 1")
            if (on_complete):
                on_complete()
            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activating effect for Echoquartz Bloom - MAIN 2")
            card.owner.repeat_factor += 1
            ctx.notification_manager.show(      
                "center", 
                f"Repeat Factor is now {card.owner.repeat_factor}!" 
            )
            if (on_complete):
                on_complete()
            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Echoquartz Bloom - INTERRUPT")
            card.owner.repeat_factor += 1
            ctx.notification_manager.show(      
                "center", 
                f"Repeat Factor is now {card.owner.repeat_factor}!" 
            )
            if (on_complete):
                on_complete()
            return
        case _:
            return

    return