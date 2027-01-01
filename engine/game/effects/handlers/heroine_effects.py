# game/effects/handlers/heroine_effects.py
from debug_log import debug
from game.effects.registry import *
from game.effects.helpers import *
from game.effects import helpers
import ai_effects_helpers
from ingame_state import InGameState
from ingame_effects import CardEffect
from WhosTurn import WhosTurn
import random
import re

""" 
NOTE If an effect occurs during TURN_START or TURN_END, it needs to use _should_use_ai_helpers to check for the AI version of the function.

During MAIN1 or MAIN2, the dispatcher should replace the function, if its in this list from ai_dispatcher.py: 

ai_replacements = {
        'discard': ai_helpers.ai_discard,
        'pluck': ai_helpers.ai_pluck,
        'choose_or_mana': ai_helpers.ai_choose_or_mana,
        'impact_x_card_types_from_state': ai_helpers.ai_impact_x_card_types_from_state,
        'tuck': ai_helpers.ai_tuck,
        'choose_card_from_list': lambda *a, **kw: ai_helpers.ai_choose_card_from_list(*a, evaluator=evaluator, **kw),
        'search_deck': ai_helpers.ai_search_deck,
        'custom_question_return_choice': ai_helpers.ai_custom_question_return_choice,
        'peak': lambda *a, **kw: ai_helpers.ai_peak(*a, evaluator=evaluator, **kw),
        'gather': lambda *a, **kw: ai_helpers.ai_gather(*a, evaluator=evaluator, **kw),
        'recall': lambda *a, **kw: ai_helpers.ai_recall(*a, evaluator=evaluator, **kw),
        'look_top_x_add_y_TYPE_to_hand_rest_bottom': lambda *a, **kw: ai_helpers.ai_look_top_x_add_y_TYPE_to_hand_rest_bottom(*a, evaluator=evaluator, **kw),
        'look_top_x_add_y_TYPE_to_hand_rest_shuffle': lambda *a, **kw: ai_helpers.ai_look_top_x_add_y_TYPE_to_hand_rest_shuffle(*a, evaluator=evaluator, **kw),
        'silence': lambda *a, **kw: ai_helpers.ai_silence(*a, evaluator=evaluator, **kw),
        'pay_or_shuffle_in': lambda *a, **kw: ai_helpers.ai_pay_or_shuffle_in(*a, evaluator=evaluator, **kw),
        # ---- heroine-effect helpers ----
        'reveal_zone_with_decision': lambda *a, **kw: ai_helpers.ai_reveal_zone_with_decision(*a, evaluator=evaluator, **kw),
        'return_from_used_pile': lambda *a, **kw: ai_helpers.ai_return_from_used_pile(*a, evaluator=evaluator, **kw),
        'reveal_top_or_bottom_x_with_decision_simple': lambda *a, **kw: ai_helpers.ai_reveal_top_or_bottom_x_with_decision_simple(*a, **kw),
        'randomly_insert_x_to_y_deck_from_zone': lambda *a, **kw: ai_helpers.ai_randomly_insert_x_to_y_deck_from_zone(*a, evaluator=evaluator, **kw),

    }
"""

def _should_use_ai_helpers(ctx):
    """
    Detect if we should use AI effect helpers.
    Returns True if the acting side is controlled by AI.

    AI action windows:
    - OP's normal turn (in ai/sim mode).
    - COUNTER_OP during PLAYER_TURN (OP response window, in ai/sim mode).
    - Any turn in sim mode (both players are AI).
    """
    try:
        mode = getattr(ctx, "game_mode", "human")
        # In sim mode, both players are AI â€” always use AI helpers
        if mode == "sim":
            return True
        from WhosTurn import WhosTurn
        if mode == "ai" and ctx.WhosTurnIsIt == WhosTurn.OP_TURN:
            return True
        if mode == "ai" and ctx.CurrentGameState == InGameState.COUNTER_OP and ctx.WhosTurnIsIt == WhosTurn.PLAYER_TURN:
            return True
    except Exception:
        pass
    return False

@register_effect(1) #TESTED
def serena_guiding_star(card, ctx, on_complete=None):
    """ When this enters, you may search your deck for another Heroine and put it on top of your deck. Draw 2 cards.</text>"""
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Serena Guiding Star - MAIN 1")
            
            # Step 1: Tutor 1 HEROINE to top
            def step2():
                # Step 2: Draw 2
                helpers.draw(ctx, amount=2, on_complete=on_complete)
            
            helpers.tutor_for_X_card_type_put_top(ctx, cardType="HEROINE", xNumberToTop=1, on_complete=step2)
            return
        case _:
            return

    return

@register_effect(2) #TESTED SOT draw from bot for each heroine
def rosaria_crown_jewel(card, ctx, on_complete=None):
    """
    At the beginning of your turn, draw one card from the bottom of your deck for each Heroine on your field.
    
    :param card: The card object that is triggering the effect
    :param ctx: The game context singleton
    :param on_complete: Optional callback function to be called when the effect is complete
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    #Effect = Draw 1 for each Heroine @ SOT
    match gamestate:
        case InGameState.TURN_START: 
            debug("[DEBUG] Activating effect for Rosaria Crown Jewel - SOT")
            #Draw 1 Card for Each Heroine in Play.
            num_girls = ctx.current_player.get_heroines_on_field()
            helpers.draw_from_bottom(ctx, num_girls,on_complete=on_complete)
            return
        
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Rosaria Crown Jewel - MAIN 1")
            #When this is played, we need to queue up the SOT effect in the game context.
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Rosaria Crown Jewel SOT Draw", 
                    card=card, 
                    player=card.owner
                    )
                )
            if (on_complete):           #DONT FORGET TO CALL ON_COMPLETE
                on_complete()
            return
        case _:
            return

    return

@register_effect(3) #TESTED look at top 3 for each heroine
def aurora_keeper_of_secrets(card, ctx, on_complete=None):
    """ When this enters, 
    for each Heroine you control, look at the top 3 cards of your deck. 
    Put one into your hand and the rest on the bottom of your Deck."""
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] No effect for Aurora Keeper Of Secrets - SOT")
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Aurora Keeper Of Secrets - MAIN 1")

            #get number of heroines
            num_girls = ctx.current_player.get_heroines_on_field()+1 #count herself here. (+1)

            #for number of heroines, look at top 3 and choose one to hand, rest to bottom.
            #this might get a bit complicated, as we need to iterate through multiple times.
            topThree = 3
            numToHand = 1
            allowedTypes = ["ACTION","HEROINE","ITEM","EVENT","CHARM"]
            #so lets do a match case for num_girls
            match num_girls:
                case 1:
                    #just do the effect once.
                    helpers.look_top_x_add_y_TYPE_to_hand_rest_bottom(ctx, xTopCards=topThree, 
                                                                      yNumberToHand=numToHand, 
                                                                      cardTypes=allowedTypes, 
                                                                      on_complete=on_complete)
                case 2:
                    # Call look_top_x_add_y_TYPE_to_hand_rest_bottom twice
                    def step2():
                        (ai_effects_helpers.ai_look_top_x_add_y_TYPE_to_hand_rest_bottom if _should_use_ai_helpers(ctx) else helpers.look_top_x_add_y_TYPE_to_hand_rest_bottom)(
                            ctx, xTopCards=topThree, yNumberToHand=numToHand, cardTypes=allowedTypes, on_complete=on_complete)
                    
                    (ai_effects_helpers.ai_look_top_x_add_y_TYPE_to_hand_rest_bottom if _should_use_ai_helpers(ctx) else helpers.look_top_x_add_y_TYPE_to_hand_rest_bottom)(
                        ctx, xTopCards=topThree, yNumberToHand=numToHand, cardTypes=allowedTypes, on_complete=step2)
                case 3:
                    # Call look_top_x_add_y_TYPE_to_hand_rest_bottom three times
                    def step3():
                        (ai_effects_helpers.ai_look_top_x_add_y_TYPE_to_hand_rest_bottom if _should_use_ai_helpers(ctx) else helpers.look_top_x_add_y_TYPE_to_hand_rest_bottom)(
                            ctx, xTopCards=topThree, yNumberToHand=numToHand, cardTypes=allowedTypes, on_complete=on_complete)
                    
                    def step2():
                        (ai_effects_helpers.ai_look_top_x_add_y_TYPE_to_hand_rest_bottom if _should_use_ai_helpers(ctx) else helpers.look_top_x_add_y_TYPE_to_hand_rest_bottom)(
                            ctx, xTopCards=topThree, yNumberToHand=numToHand, cardTypes=allowedTypes, on_complete=step3)
                    
                    (ai_effects_helpers.ai_look_top_x_add_y_TYPE_to_hand_rest_bottom if _should_use_ai_helpers(ctx) else helpers.look_top_x_add_y_TYPE_to_hand_rest_bottom)(
                        ctx, xTopCards=topThree, yNumberToHand=numToHand, cardTypes=allowedTypes, on_complete=step2)
                case 4:
                    # Call look_top_x_add_y_TYPE_to_hand_rest_bottom four times
                    def step4():
                        (ai_effects_helpers.ai_look_top_x_add_y_TYPE_to_hand_rest_bottom if _should_use_ai_helpers(ctx) else helpers.look_top_x_add_y_TYPE_to_hand_rest_bottom)(
                            ctx, xTopCards=topThree, yNumberToHand=numToHand, cardTypes=allowedTypes, on_complete=on_complete)
                    
                    def step3():
                        (ai_effects_helpers.ai_look_top_x_add_y_TYPE_to_hand_rest_bottom if _should_use_ai_helpers(ctx) else helpers.look_top_x_add_y_TYPE_to_hand_rest_bottom)(
                            ctx, xTopCards=topThree, yNumberToHand=numToHand, cardTypes=allowedTypes, on_complete=step4)
                    
                    def step2():
                        (ai_effects_helpers.ai_look_top_x_add_y_TYPE_to_hand_rest_bottom if _should_use_ai_helpers(ctx) else helpers.look_top_x_add_y_TYPE_to_hand_rest_bottom)(
                            ctx, xTopCards=topThree, yNumberToHand=numToHand, cardTypes=allowedTypes, on_complete=step3)
                    
                    (ai_effects_helpers.ai_look_top_x_add_y_TYPE_to_hand_rest_bottom if _should_use_ai_helpers(ctx) else helpers.look_top_x_add_y_TYPE_to_hand_rest_bottom)(
                        ctx, xTopCards=topThree, yNumberToHand=numToHand, cardTypes=allowedTypes, on_complete=step2)
            return
        case _:
            return

    return

@register_effect(4) #TESTED EOT draw for each heroine
def luna_arcane_muse(card, ctx, on_complete=None):
    """ At the end of your turn, draw 1 card for each Heroine you control. """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Luna Arcane Muse - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Luna Arcane Muse EOT Pluck 1 of X", 
                    card=card, 
                    player=card.owner
                    )
                )
            
            if (on_complete):           #DONT FORGET TO CALL ON_COMPLETE
                on_complete()
            return
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Luna Arcane Muse - EOT")
            #get number of heroines
            num_girls = ctx.current_player.get_heroines_on_field()

            #Pluck 1 of xNumGirls
            helpers.pluck(ctx, xNumToHand=1, yNumPluckedFromDeck=num_girls, on_complete=on_complete)

            return
        case _:
            return

    return

@register_effect(5) #TESTED iterate peak pluck
def tuuli_woodland_whisper(card, ctx, on_complete=None):
    """ When this enters, Peak 2 (Look at the top two cards, you may choose to put them on the bottom of your library). Then, Pluck 1 of 3.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Tuuli Woodland Whisper - MAIN 1")
            
            # Step 1: Peak 2
            def step2():
                # Step 2: Pluck 1 of 3 to hand
                (ai_effects_helpers.ai_pluck if _should_use_ai_helpers(ctx) else helpers.pluck)(
                    ctx, xNumToHand=1, yNumPluckedFromDeck=3, on_complete=on_complete)
            
            (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(
                ctx, x=2, on_complete=step2)
            return
        case _:
            return

    return

@register_effect(6) #TESTED look top x for y type
def tina_sweet_bud_tender(card, ctx, on_complete=None):
    #When Tina enters the Field, look at the top 5 cards of your Deck. 
    #        Choose up to one CHARM from among them and put it into your hand. 
    #        Put the rest on the bottom of your Deck in any order.
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:

        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for tina_sweet_bud_tender - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            helpers.look_top_x_add_y_TYPE_to_hand_rest_bottom(ctx, 5, 1, "CHARM", on_complete=on_complete)

            return
        case _:
            return

    return

@register_effect(7) #TESTED no hand limit, EOT weave foreach blue heroine
def cassandra_celestial_sage(card, ctx, on_complete=None):
    """When this enters, for the rest of the game, 
        you no longer have to Discard down to 7 Cards at the End of your Turn.
        At the End of your Turn, Weave a card for each Heroine with a blue Mana cost on your Field.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:

        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Cassandra Celestial Sage - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.get_active_player().hand_limit = 99

            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Cassandra EOT Weave foreach Blue Heroine", 
                    card=card, 
                    player=card.owner
                    )
                )
            if (on_complete):           #DONT FORGET TO CALL ON_COMPLETE
                on_complete()
            return
        
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Cassandra Celestial Sage - EOT")

            #Weave foreach Blue Heroine (Cass is Blue, so always 1 at least)
            #first check for any Heroines other than Cass
            currHeroines = ctx.get_active_player().deck.get_all_card_type_and_color_from_state(CardType.HEROINE, "BLUE", CurrentState.FIELD)

            numHeroines = len(currHeroines)

            helpers.weave(ctx, 
                          xNum=numHeroines, 
                          yType="ANY", 
                          on_complete=on_complete)
            
            return
        case _:
            return

    return

@register_effect(8) #TESTED gain 1 any mana question, draw 2 bot
def vivienne_radiant_blossom(card, ctx, on_complete=None):
    """ When Vivienne enters, Gain 1 Mana of any Color. 
        Draw 2 Cards from the Bottom of your Deck.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    _text = "Choose a Color of Mana to Add to your Total Pool."
    _options=["WHITE","BLACK","PINK","BLUE","GREEN","YELLOW"]

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Vivienne Radiant Blossom - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.

            def after_decision(choice):

                def after_mana():
                    #Draw 2
                    helpers.draw_from_bottom(ctx, 2, on_complete=on_complete)

                helpers.add_mana(ctx, value=1, color=choice, on_complete=after_mana)

            helpers.custom_question_return_choice(ctx, card, _text, _options, on_complete=after_decision)
            
            return
        case _:
            return

    return

@register_effect(9) #TESTED effect queue peak gather
def elyra_spirit_weaver(card, ctx, on_complete=None):
    """
    At the beginning of your turn: Peak 1 (Look at the top card of your deck, you may put it to the bottom). Then, Gather 2 (Reveal the top 2 cards of your deck. You may add an Item card from among them to your hand. Put the rest on the bottom of your deck in any order).
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Elyra Spirit Weaver - SOT")
            
            # Step 1: Peak 1
            def step2():
                # Step 2: Gather 2
                helpers.gather(ctx, value=2, on_complete=on_complete)
            
            (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(
                ctx, x=1, on_complete=step2)
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Elyra Spirit Weaver - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Elyra Spirit Weaver SOT Peak+Gather", 
                    card=card, 
                    player=card.owner
                    )
                )
            if (on_complete):           #DONT FORGET TO CALL ON_COMPLETE
                on_complete()
            return
        case _:
            return

    return

@register_effect(10) #TESTED choices revealing flipping returning to hand
def naomi_frosted_elegance(card, ctx, on_complete=None):
    """
    When this enters, choose up to one Event you control and up to one Event your opponent controls and return them to their respective hands.
    Your opponent Flips a random card from their Hand.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Naomi Frosted Elegance - SOT")
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Naomi Frosted Elegance - MAIN 1")

            #5then, OP Flips a random card.
            def _stepFive():
                helpers.impact_x_card_types_from_state(ctx,
                                                       impactChoice="FLIP",
                                                       cardTypes=["ITEM","EVENT","ACTION","HEROINE","CHARM"],
                                                       fromStates=["HAND"],
                                                       whichPlayer="opponent",
                                                       xNum=1,
                                                       isRandom=True,
                                                       on_complete=on_complete)

            #4which card we returning?
            def _stepFour(decisionTwo="No"):

                if decisionTwo == "Yes":
                    #we are returning an event we control to our Hand.
                    helpers.impact_x_card_types_from_state(ctx,
                                                           impactChoice="HAND",
                                                           cardTypes=["EVENT"],
                                                           fromStates=["FIELD"],
                                                           whichPlayer="opponent",
                                                           xNum=1,
                                                           isRandom=False,
                                                           on_complete=_stepFive)
                else:
                    _stepFive()

            #3then, choose up to one Event your OP controls and return it to their Hand.
            #we can shortcut out if there are no current events.
            def _stepThree():
                if ctx.get_inactive_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD, CardType.EVENT) > 0:
                    helpers.reveal_zone_with_decision(ctx,
                                                      zone="FIELD",
                                                      questionText="Would you like to return an EVENT your Opponent controls to their Hand?",
                                                      optionList=["Yes","No"], 
                                                      on_complete=_stepFour)
                else:
                    _stepFour()

            #2which card we returning?
            def _stepTwo(decisionOne="No"):

                if decisionOne == "Yes":
                    #we are returning an event we control to our Hand.
                    helpers.impact_x_card_types_from_state(ctx,
                                                           impactChoice="HAND",
                                                           cardTypes=["EVENT"],
                                                           fromStates=["FIELD"],
                                                           whichPlayer="self",
                                                           xNum=1,
                                                           isRandom=False,
                                                           on_complete=_stepThree)
                else:
                    _stepThree()
            
            #1first, choose up to one Event you control and return it to your Hand.
            #We can shortcut out if there are no current events.
            def _stepOne():

                if ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD, CardType.EVENT) > 0:
                    helpers.reveal_zone_with_decision(ctx,
                                                      zone="FIELD",
                                                      questionText="Would you like to return an EVENT you control to your Hand?",
                                                      optionList=["Yes","No"], 
                                                      on_complete=_stepTwo,
                                                      player=True)
                else:
                    _stepTwo()

            _stepOne()

        case _:
            return

    return

@register_effect(11) #TESTED look top x shuffle in rest
def preesh_twilight_oracle(card, ctx, on_complete=None):
    """ When this enters, look at the top 3 cards of your Deck. 
        Choose a Heroine from among them and add it to your hand. 
        Shuffle the rest into your Deck.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:

        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Preesh Twilight Oracle - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.

            def _stepTwo(choice="yes"):
                helpers.look_top_x_add_y_TYPE_to_hand_rest_shuffle(ctx,
                                                                xTopCards=3,
                                                                yNumberToHand=1,
                                                                cardTypes=["HEROINE"],
                                                                on_complete=on_complete
                                                                )
                
            def _stepOne():
                helpers.reveal_top_or_bottom_x_with_decision_simple(ctx,
                                                                    x=3,
                                                                    isTop=True,
                                                                    questionText=f"Here are the top 3 cards.",
                                                                    optionList=["OK."],
                                                                    on_complete=_stepTwo)
                
            _stepOne()
    
        case _:
            return

    return

@register_effect(12) #TESTED dream, effect SOT weave
def morgana_abyssal_tempest(card, ctx, on_complete=None):
    """ When this enters, Dream 3.
        At the Start of your Turn, Weave an Item.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Morgana Abyssal Tempest - SOT")
            helpers.weave(ctx, 1, "ITEM", on_complete=on_complete)

            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Morgana Abyssal Tempest - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.

            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Morgana SOT Weave Item", 
                    card=card, 
                    player=card.owner
                    )
                )

            helpers.dream(ctx, 3, on_complete=on_complete)

            return
        
        case _:
            return

    return

@register_effect(13) #TESTED random insert
def vesper_veil_of_shadows(card, ctx, on_complete=None):
    """ When Vesper enters, Pluck 1 of 5. 
        At the End of your Turn, you may choose to randomly insert up to one card from the opponent's Used Pile into their Deck."""
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Vesper Veil Of Shadows - SOT")
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Vesper Veil Of Shadows - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Vesper EOT Random Insert", 
                    card=card, 
                    player=card.owner
                    )
                )

            (ai_effects_helpers.ai_pluck if _should_use_ai_helpers(ctx) else helpers.pluck)(ctx, 1, 4, on_complete=on_complete)

            return
        
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Vesper Veil Of Shadows - EOT")

            #You may choose to randomly insert up to one card from the opponent's Used Pile into their Deck.
            helpers.randomly_insert_x_to_y_deck_from_zone(ctx,
                                                            1,
                                                            "INACTIVE",
                                                            CurrentState.USED,
                                                            mayDecision=True,
                                                            randomSelect=False,
                                                            on_complete=on_complete)
            return
        case _:
            return

    return

@register_effect(14) #TESTED SOT flip effect, Dream
def liora_tightrope_walker(card, ctx, on_complete=None):
    """ When this enters, Dream 3 Events or Charms.
        At the Start of your Turn, you may Flip an Event or Charm card from your Used Pile.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Liora Tight-rope Walker - SOT")
            #Flip an Event or Item from USED pile
            helpers.return_from_used_pile(ctx,
                                            xNumberToHand=1,
                                            cardTypes=[CardType.EVENT, CardType.CHARM],
                                            destination="DECK",
                                            mayDecision=True,
                                            on_complete=on_complete)

            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating enters effect for Liora Tight-rope Walker")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Liora SOT Flip Event or Item from Used", 
                    card=card, 
                    player=card.owner
                    )
                )

            helpers.dream(ctx, 3, cardTypes=[CardType.CHARM, CardType.EVENT], on_complete=on_complete)
            return

        case _:
            return

    return

@register_effect(15) #TESTED
def amelia_blooming_radiance(card, ctx, on_complete=None):
    """
    <text>When this enters, the next Heroine you play costs 1 less mana of any color. At the beginning of your turn, pay 1 pink mana, otherwise shuffle Amelia into your deck.</text>
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Amelia Blooming Radiance - SOT")
            #If this effect is queued up, it should make you pay 1 else shuffle Amelia into your deck.
            helpers.pay_or_shuffle_in(ctx, x=1, color="PINK", card=card, on_complete=on_complete)
            return #EXAMPLE of PAY_OR_SHUFFLE_IN function use.
            
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Amelia Blooming Radiance - MAIN 1")
            #When this is played, we need to queue up the SOT effect in the game context.
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Amelia Blooming Radiance SOT Pay1Pink", 
                    card=card, 
                    player=card.owner
                    )
                )
            #We're also going to set the temporary cost reduction effect for the next Heroine played.
            ctx.get_active_player().reduce_next_cost(pRole="HEROINE", pValue=1) #EXAMPLE of REDUCE_NEXT_COST function use.
            if (on_complete):           #DONT FORGET TO CALL ON_COMPLETE
                on_complete()
            return
        
        case _:
            return

    return

@register_effect(16) #TESTED weave, SOT effect weave
def seraphine_weaver_of_moments(card, ctx, on_complete=None):
    """
            When Seraphine enters the field, Weave an Event or Charm
			At the Start of your Turn, you may Tuck 1 card from your hand.
			If you do, Weave an Event or Charm
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Seraphine, Weaver of Moments - SOT")

            #At the Start of your Turn, you may Tuck 1 card from your hand. If you do, Weave an Event.
            #This will have to be a decision.
            question_text = "Do you want to Tuck 1 card from your hand to Weave an Event?" #EXAMPLE of CUSTOM QUESTION function use.
            optionsList = ["Yes","No"]

            #We may want to instead do helpers.iterate_through_effects here... but lets test it.. Seemd to work.
            def after_decision(choice):
                if choice == "Yes":
                    #Tuck 1 card from hand
                    def after_tuck():
                        #Weave an Event
                        helpers.weave(ctx, xNum=1, yType=["EVENT","CHARM"], on_complete=on_complete) #EXAMPLE of WEAVE function use.
                    helpers.tuck(ctx, 1, "HAND", on_complete=after_tuck) #EXAMPLE of TUCK function use.
                else:
                    if on_complete:
                        on_complete()

            helpers.custom_question_return_choice(ctx, card, question_text, optionsList, on_complete=after_decision)
            
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Seraphine, Weaver of Moments - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Seraphine, Weaver of Moments SOT Tuck+Weave", 
                    card=card, 
                    player=card.owner
                    )
                )
            #Then Weave a Card
            helpers.weave(ctx, xNum=1, yType=["EVENT","CHARM"], on_complete=on_complete) #EXAMPLE of WEAVE function use.

            return
    
        case _:
            return

    return

@register_effect(17) #TESTED shuffle in random card from OP hand
def nysa_shadowborn_seer(card, ctx, on_complete=None):
    """ When this enters, shuffle a random card from your opponent's hand into their Deck. Draw 1.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Nysa Shadowborn Seer - MAIN 1")
            
            def stepTwo():
                helpers.draw(ctx, 1, on_complete=on_complete)

            helpers.impact_x_card_types_from_state(ctx,
                                                   impactChoice="SHUFFLE",
                                                   cardTypes=["HEROINE","ITEM","CHARM","EVENT","ACTION"],
                                                   fromStates=["HAND"],
                                                   whichPlayer="opponent",
                                                   xNum=1,
                                                   isRandom=True,
                                                   on_complete=stepTwo)
            return
        case _:
            return

    return

@register_effect(18) #TESTED draw for each heroine
def clara_gilded_princess(card, ctx, on_complete=None):
    #Check the game context for which part of the turn we're in...
    """ When this enters, Draw 1 card for each Heroine you control. """
    gamestate = ctx.CurrentGameState

    match gamestate:

        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Clara Gilded Princess - MAIN 1")
            
            numGirls = 1 + ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD,CardType.HEROINE)

            helpers.draw(ctx, 
                         amount=numGirls, 
                         on_complete=on_complete)
            return
        case _:
            return

    return

@register_effect(19) #TESTED Dream, SOT draw 2
def karina_thorn_digger(card, ctx, on_complete=None):
    """ When the enters, Dream 5.
        At the Start of your Turn if your Used Pile contains more than 10 Items, Draw 2.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Karina Thorn Digger - SOT")

            #check USED Pile for >10 items, if yes, Draw 2.
            numItems = ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.USED, CardType.ITEM)

            if numItems > 10:
                helpers.draw(ctx, amount=2, on_complete=on_complete)
            else:
                if (on_complete):           #DONT FORGET TO CALL ON_COMPLETE
                    on_complete()
                
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Karina Thorn Digger - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Karina SOT Draw 2 if Used > 10 items", 
                    card=card, 
                    player=card.owner
                    )
                )
            #Then Dream 5.
            helpers.dream(ctx, xNum=5, on_complete=on_complete) #EXAMPLE of DREAM function use.

            return
        
        case _:
            return

    return

@register_effect(20) #TESTED
def elyse_herald_of_dawn(card, ctx, on_complete=None):
    """ <text>When Elyse enters, search your Deck for a Heroine. Shuffle your Deck then put the chosen Heroine on Top.</text>"""
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] When Played activation for Elyse Herald Of Dawn - MAIN 1")
            #If played in MAIN 1 or 2, we need to search the deck for a Heroine and add it to Hand. Shuffle after.
            #helpers.tutor_for_X_card_type_shuffle_deck(ctx=ctx, cardType="HEROINE",xNumberToHand=1)
            card.owner.deck.shuffle() #shuffle the owners deck
            helpers.tutor_for_X_card_type_put_top(ctx, cardType="HEROINE", xNumberToTop=1, on_complete=on_complete)
            if (on_complete):           #DONT FORGET TO CALL ON_COMPLETE
                on_complete()
            return
        case _:
            return

    return

@register_effect(21) #TESTED add effect multi-tiered question impact and weave
def talia_mystic_archivist(card, ctx, on_complete=None):
    #Check the game context for which part of the turn we're in...
    """ At the End of your Turn, you may shuffle a card from your Used Pile into your Deck.
        If you do, Weave an Action.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:

        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Talia Mystic Archivist - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Talia EOT May Shuffle In and Weave Action", 
                    card=card, 
                    player=card.owner
                    )
                )
            if (on_complete):           #DONT FORGET TO CALL ON_COMPLETE
                on_complete()
            return
        
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Talia Mystic Archivist - EOT")

            #Step Three, Weave an Action
            def stepThree():
                helpers.weave(ctx, xNum=1, yType="ANY", on_complete=on_complete)

            #Step Two, If yes, Shuffle it in -> Step 3.
            #Step 2.5, If no, call on_complete
            def stepTwo(decision):
                if decision == "Yes":
                    #we shuffle it in
                    helpers.impact_x_card_types_from_state(ctx, 
                                                           impactChoice="SHUFFLE",
                                                           cardTypes=["HEROINE", "ACTION", "EVENT", "CHARM"],
                                                           fromStates=["USED"],
                                                           whichPlayer="self",
                                                           xNum=1,
                                                           isRandom=False,
                                                           on_complete=stepThree)
                else:
                    if (on_complete):
                        on_complete()

            #Step One, Ask if they want to Shuffle in a Card from your USED pile.
            def stepOne():
                #realistically, we can only do this if our items in Used pile is > 0
                #first let's check that.
                numCards = card.owner.deck.get_number_of_cards_in_state_with_type(state=CurrentState.USED, type=CardType.HEROINE)
                numCards += card.owner.deck.get_number_of_cards_in_state_with_type(state=CurrentState.USED, type=CardType.ACTION)
                numCards += card.owner.deck.get_number_of_cards_in_state_with_type(state=CurrentState.USED, type=CardType.EVENT)
                numCards += card.owner.deck.get_number_of_cards_in_state_with_type(state=CurrentState.USED, type=CardType.CHARM)

                if numCards > 0:
                    helpers.custom_question_return_choice(ctx,
                                                        card=card,
                                                        question_text="Do you want to Shuffle In a Non-Item Card from your USED Pile?",
                                                        optionsList=["Yes", "No"],
                                                        on_complete=stepTwo)
                else:
                    if (on_complete):
                        on_complete()

            stepOne() #start here

        case _:
            return

    return

@register_effect(22) #TESTED
def freya_natures_pact(card, ctx, on_complete=None):
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState
    #get the on_complete parameter, if there was one
    on_complete_local = on_complete if on_complete else None

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Freya Natures Pact - SOT")
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Freya Natures Pact - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Freya Nature's Pact EOT Gather3", 
                    card=card, 
                    player=card.owner
                    )
                )
            if (on_complete):           #DONT FORGET TO CALL ON_COMPLETE
                on_complete()
            return
        
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Freya Natures Pact - EOT")
            #At END OF TURN - GATHER 3
            helpers.gather(ctx, 3, on_complete=on_complete_local)
            return
        case _:
            return

    return

@register_effect(23) #Tested op discard randomly draw 1 for every 7 in used
def zara_keeper_of_depths(card, ctx, on_complete=None):
    """At the Start of your Turn, your opponent discards a Non-Heroine card randomly.
        At the End of your Turn, Draw 1 for every 7 cards you have in your Used Pile. 
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            
            helpers.impact_x_card_types_from_state(ctx,
                                                   impactChoice="DESTROY",
                                                   cardTypes=["ITEM", "ACTION", "CHARM", "EVENT"],
                                                   fromStates=["HAND"],
                                                   whichPlayer="opponent",
                                                   xNum=1,
                                                   isRandom=True,
                                                   on_complete=on_complete)
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] When Played activation for Zara Keeper Of Depths - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            #Add the effect.
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Zara SOT OP discards non-heroine randomly", 
                    card=card, 
                    player=card.owner
                    )
                )
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Zara EOT draw for every 7 used", 
                    card=card, 
                    player=card.owner
                    )
                )
            if (on_complete):           #DONT FORGET TO CALL ON_COMPLETE
                on_complete()
            return
        
        case InGameState.TURN_END:
            debug("[DEBUG] No effect for Zara Keeper Of Depths - EOT")
            # Draw 1 for every 7 cards in your USED pile
            numCards = ctx.get_active_player().deck.get_number_of_cards_in_state("USED")

            drawnCards = numCards // 7

            if drawnCards > 0:
                helpers.draw(ctx, amount=drawnCards, on_complete=on_complete)
            else:
                if on_complete:
                    on_complete()
            return
        case _:
            return

    return

@register_effect(24) #TESTED
def elara_druidic_harmony(card, ctx, on_complete=None):
    """When this enters, gather 4 (Look at the top four cards of your deck, you may put an Item from among them into your hand. Put the rest on the bottom of your Deck in any order.)."""
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:

        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] When Played effect for Elara Druidic Harmony - MAIN 1")

            def stepTwo():
                if gamestate == InGameState.MAIN_TWO:
                    helpers.draw(ctx,
                                 amount=3,
                                 on_complete=on_complete)
                else:
                    if on_complete:
                        on_complete()
            #When this is played, we gather 4.
            helpers.gather(ctx, 4, on_complete=stepTwo)
            return
        
        case _:
            return

    return

@register_effect(25) #TESTED dream effect search event/charm shuffle
def celine_lunar_enchantress(card, ctx, on_complete=None):
    """ When this enters, search your deck for an Event or Charm and put it in your Hand.
        At the Start of your Turn, Dream 4.
    """

    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Celine Lunar Enchantress - SOT")

            helpers.dream(ctx, xNum=4, on_complete=on_complete)

            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Celine Lunar Enchantress - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Celine SOT Dream 4", 
                    card=card, 
                    player=card.owner
                    )
                )
            if (on_complete):           #DONT FORGET TO CALL ON_COMPLETE
                on_complete()

            #When this enters, search your deck for an Event or Charm and put it in your Hand.
            helpers.look_top_x_add_y_TYPE_to_hand_rest_shuffle(ctx, 
                                                               xTopCards=150, 
                                                               yNumberToHand=1,
                                                               cardTypes=["EVENT","CHARM"],
                                                               on_complete=on_complete)
            return
        
        case _:
            return

    return

@register_effect(26) #TESTED weave random discard
def ulu_the_unbothered(card, ctx, on_complete=None):
    """ When this enters, Weave 3 Non-Item Cards. 
        Then Randomly discard a card from your Hand.
        At the Start of your Turn, randomly insert up to 1 card from your Used Pile into your Deck.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Ulu - SOT")
            """ At the Start of your Turn, randomly insert up to 1 card from your Used Pile into your Deck."""
            
            helpers.randomly_insert_x_to_y_deck_from_zone(ctx, xNum=1, 
                                                          yPlayer="ACTIVE", 
                                                          fromZone=CurrentState.USED,
                                                          mayDecision=True, 
                                                          randomSelect=False,
                                                          on_complete=on_complete)

            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Ivana Shadows Embrace - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            #add effect
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Ulu SOT May randomly insert 1 card from Used to Deck", 
                    card=card, 
                    player=card.owner
                    )
                )

            def stepTwo():
                #randomly discard one.
                helpers.impact_x_card_types_from_state(ctx,
                                                    impactChoice="DESTROY",
                                                    cardTypes=["ITEM","HEROINE","CHARM","EVENT","ACTION"],
                                                    fromStates=["HAND"],
                                                    whichPlayer="self",
                                                    xNum=1,
                                                    isRandom=True,
                                                    on_complete=on_complete)
            
            #Weave 3 non-items
            helpers.weave(ctx, 
                          xNum=3, 
                          yType=["HEROINE","ACTION","EVENT","CHARM"], 
                          on_complete=stepTwo)
            
            return
        case _:
            return

    return

@register_effect(27) #TESTED effect question random insert to draw
def astrid_verdant_sanctuary(card, ctx, on_complete=None):
    """ At the End of your Turn, 
    you may randomly insert exactly two Item cards into your Deck to Draw 1 card.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Astrid Verdant Sanctuary - SOT")
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Astrid Verdant Sanctuary - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.

            #add effect
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Astrid EOT May randomly insert 2 items from Used to Draw", 
                    card=card, 
                    player=card.owner
                    )
                )
            if (on_complete):           #DONT FORGET TO CALL ON_COMPLETE
                on_complete()
            
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Astrid Verdant Sanctuary - EOT")

            #First check if you have 2 items, if we do, we can ask if they want to insert 2 of them
            numItems = ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(state=CurrentState.USED,type=CardType.ITEM)

            def stepThree():
                helpers.draw(ctx, amount=1, on_complete=on_complete)

            def stepTwo(choice):
                if choice == "Yes":
                    helpers.randomly_insert_x_to_y_deck_from_zone(ctx,
                                                                  xNum=2,
                                                                  yPlayer="ACTIVE",
                                                                  fromZone=CurrentState.USED,
                                                                  mayDecision=False,
                                                                  randomSelect=False,
                                                                  card_type=[CardType.ITEM],
                                                                  on_complete=stepThree)
                else:
                    if (on_complete):           #DONT FORGET TO CALL ON_COMPLETE
                        on_complete()

            if numItems > 1:
                #lets ask em
                helpers.custom_question_return_choice(ctx, card=card,
                                                      question_text="Want to randomly insert 2 Items from your Used Pile to Draw a card?",
                                                      optionsList=["Yes","No"],
                                                      on_complete=stepTwo)
            else:
                if (on_complete):           #DONT FORGET TO CALL ON_COMPLETE
                    on_complete()
            
        case _:
            return

    return

@register_effect(28) #TESTED pluck
def fiora_prismatic_elegance(card, ctx, on_complete=None):
    """ When this enters, Pluck 2 of 5. (Pluck picks cards randomly from your deck for you to pick from blindly)."""
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Fiora Prismatic Elegance - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            #Perform Pluck 2 of 5
            (ai_effects_helpers.ai_pluck if _should_use_ai_helpers(ctx) else helpers.pluck)(ctx, xNumToHand=2, yNumPluckedFromDeck=5, on_complete=on_complete)
            return
        case _:
            return

    return

@register_effect(29) #TESTED tutor for action event
def celestine_jewel_of_virtue(card, ctx, on_complete=None):
    """ When Celestine enters, search your Deck for an Action or Event Card and add it to your hand. 
        Shuffle your Deck.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Celestine Jewel Of Virtue - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.

            helpers.tutor_for_X_card_type_shuffle_deck(ctx, 
                                                       cardType=["ACTION","EVENT"],
                                                       xNumberToHand=1,
                                                       on_complete=on_complete)
            return
        case _:
            return

    return

@register_effect(30) #TESTED
def vanya_nightshade_duelist(card, ctx, on_complete=None):
    """ When this enters, Recall 4.
        At the End of your Turn, Dream 1.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Vanya Nightshade Duelist - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            #add effect
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Vanya EOT Dream 1", 
                    card=card, 
                    player=card.owner
                    )
                )
            
            helpers.recall(ctx, 
                           max_cost=4, 
                           on_complete=on_complete)

        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Vanya Nightshade Duelist - EOT")

            helpers.dream(ctx, xNum=1, on_complete=on_complete)
            
        case _:
            return

    return# ---------------------------------------------------------------------------
# New heroines #31-35 (from 5_additional_heroines.xml)
# ---------------------------------------------------------------------------

@register_effect(31)
def thalara_trailbinder(card, ctx, on_complete=None):
    """ Every other turn, at the Start of your Turn, your opponent shuffles a
        random card from their hand into their Deck, then adds a Dreamed copy
        of Camping Gear to their Hand.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            # Toggle every-other-turn flag
            is_active = getattr(card, "_thalara_trigger", True)
            card._thalara_trigger = not is_active

            if not is_active:
                # Off-turn: skip the effect
                if on_complete:
                    on_complete()
                return

            debug("[DEBUG] Activating effect for Thalara Trailbinder - SOT (active turn)")

            # Step 2: Dream a copy of Camping Gear (card #39) into opponent's hand
            def step2():
                helpers.dream_copy_card(
                    ctx,
                    card_number=39,
                    target_player="opponent",
                    target_state=CurrentState.HAND,
                    on_complete=on_complete
                )

            # Step 1: Opponent shuffles a random card from hand into deck
            helpers.impact_x_card_types_from_state(
                ctx,
                impactChoice="SHUFFLE",
                cardTypes=["HEROINE","ITEM","ACTION","EVENT","CHARM"],
                fromStates=["HAND"],
                whichPlayer="opponent",
                xNum=1,
                isRandom=True,
                on_complete=step2
            )
            return

        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating enters effect for Thalara Trailbinder")
            # Initialise the every-other-turn toggle: trigger on the NEXT SOT
            card._thalara_trigger = True

            # Queue the SOT effect
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_START,
                    name="Thalara SOT Shuffle+DreamCampingGear",
                    card=card,
                    player=card.owner
                )
            )
            if on_complete:
                on_complete()
            return

        case _:
            return

    return


@register_effect(32)
def kivvy_starblight(card, ctx, on_complete=None):
    """ When Kivvy enters, a card chosen randomly, either an Event your
        opponent controls or a Card in their hand, is shuffled into their Deck.
        At the End of your Turn, Draw 1 from the bottom of your Deck.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            return

        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating enters effect for Kivvy Starblight")

            # Queue EOT effect
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_END,
                    name="Kivvy EOT Draw 1 from Bottom",
                    card=card,
                    player=card.owner
                )
            )

            # --- Random shuffle: pick from opponent's hand cards OR field Events ---
            op = ctx.get_inactive_player()
            target_cards = list(op.deck.get_cards_in_state(CurrentState.HAND))
            field_events = op.deck.get_all_card_type_from_state(CardType.EVENT, CurrentState.FIELD)
            target_cards.extend(field_events)

            if not target_cards:
                debug("[DEBUG] Kivvy: opponent has no cards to target")
                if on_complete:
                    on_complete()
                return

            chosen = random.choice(target_cards)
            op.deck.insert_cards_randomly_no_shuffle([chosen])  # random position, not the top
            debug(f"[DEBUG] Kivvy: shuffled {chosen.name} into opponent's deck")
            ctx.notification_manager.show(      
                    "deck", 
                    f"{chosen.name} Shuffled into Deck.",
                    card_list=chosen
                )
            if on_complete:
                on_complete()
            return

        case InGameState.TURN_END:
            debug("[DEBUG] Activating EOT effect for Kivvy Starblight")
            helpers.draw_from_bottom(ctx, 1, on_complete=on_complete)
            return

        case _:
            return

    return


@register_effect(33)
def orlaya_royal_gardener(card, ctx, on_complete=None):
    """ When Orlaya enters, Flip an Item of your choice from your opponent's
        Used Pile. Peak 3.
        At the End of your Turn, you may choose to Flip the top card of your
        Used Pile.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            return

        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating enters effect for Orlaya Royal Gardener")

            # Queue EOT effect
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_END,
                    name="Orlaya EOT May Flip Top of Used",
                    card=card,
                    player=card.owner
                )
            )

            # Step 2: Peak 3
            def step2():
                (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(
                    ctx, x=3, on_complete=on_complete
                )

            # Step 1: Flip an Item from opponent's Used Pile
            helpers.impact_x_card_types_from_state(
                ctx,
                impactChoice="FLIP",
                cardTypes=["ITEM"],
                fromStates=["USED"],
                whichPlayer="opponent",
                xNum=1,
                isRandom=False,
                on_complete=step2
            )
            return

        case InGameState.TURN_END:
            debug("[DEBUG] Activating EOT effect for Orlaya Royal Gardener")
            # May Flip top card of Used Pile
            used_pile = ctx.get_active_player().deck.get_cards_in_state(CurrentState.USED)

            if not used_pile:
                if on_complete:
                    on_complete()
                return

            top_card = used_pile[-1]

            def _on_choice(choice):
                if choice == "Yes":
                    ctx.get_active_player().deck.add_cards_to_top([top_card])
                    ctx.notification_manager.show(
                        "deck",
                        f"Flipped {top_card.name} to top of DECK.",
                        card_list=[top_card]
                    )
                if on_complete:
                    on_complete()

            helpers.custom_question_return_choice(
                ctx,
                card=top_card,
                question_text=f"Flip {top_card.name} from the top of your Used Pile to the top of your Deck?",
                optionsList=["Yes", "No"],
                on_complete=_on_choice
            )
            return

        case _:
            return

    return


@register_effect(34)
def eirwyn_spirit_harvester(card, ctx, on_complete=None):
    """ At the End of your Turn, if you have 1 or more cards in Hand and
        your opponent has more cards in Hand than you, they Discard 1.
        If you have exactly 0 cards in Hand, Draw 2.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            return

        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating enters effect for Eirwyn Spirit Harvester")
            # Queue EOT effect
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_END,
                    name="Eirwyn EOT Hand Comparison",
                    card=card,
                    player=card.owner
                )
            )
            if on_complete:
                on_complete()
            return

        case InGameState.TURN_END:
            debug("[DEBUG] Activating EOT effect for Eirwyn Spirit Harvester")

            my_hand = len(ctx.get_active_player().deck.get_cards_in_state(CurrentState.HAND))
            op_hand = len(ctx.get_inactive_player().deck.get_cards_in_state(CurrentState.HAND))

            if my_hand == 0:
                # Draw 2
                helpers.draw(ctx, amount=2, on_complete=on_complete)
            elif my_hand >= 1 and op_hand > my_hand:
                # Opponent Discards 1 card of their choice. Only let the AI
                # pick for an AI opponent; a human opponent gets the modal.
                opponent = ctx.get_inactive_player()
                _mode = getattr(ctx, "game_mode", "human")
                opponent_chooser_is_ai = (
                    _mode == "sim"
                    or (_mode == "ai" and getattr(opponent, "name", "") == "OP")
                )
                if opponent_chooser_is_ai:
                    impact_helper = ai_effects_helpers.ai_impact_x_card_types_from_state
                else:
                    # The AI dispatcher swaps helpers.* to ai_* while the OP
                    # bot plays. Use the unswapped helper for the human.
                    from ai_dispatcher import normal_helper
                    impact_helper = normal_helper("impact_x_card_types_from_state")
                impact_helper(
                    ctx,
                    impactChoice="DESTROY",
                    cardTypes=["HEROINE","ITEM","ACTION","EVENT","CHARM"],
                    fromStates=["HAND"],
                    whichPlayer="opponent",
                    xNum=1,
                    isRandom=False,
                    decision_player="opponent",
                    target_player=opponent,
                    question="Eirwyn: choose a card from your Hand to Discard.",
                    on_complete=on_complete
                )
            else:
                # Neither condition met
                if on_complete:
                    on_complete()
            return

        case _:
            return

    return


@register_effect(35)
def lixie_the_bitterbloom(card, ctx, on_complete=None):
    """ When Lixie enters, your Opponent reveals a random card from their
        Hand. Choose to either:
        - Shuffle another randomly chosen card from their hand into their Deck, or
        - Shuffle the chosen card into their Deck, or
        - Weave 1 Non-Item.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START | InGameState.TURN_END:
            return

        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating enters effect for Lixie The Bitterbloom")

            op = ctx.get_inactive_player()
            op_hand = op.deck.get_cards_in_state(CurrentState.HAND)

            if not op_hand:
                debug("[DEBUG] Lixie: opponent hand is empty")
                if on_complete:
                    on_complete()
                return

            # Pick a random card to reveal to the active player
            revealed_card = random.choice(op_hand)

            # Resolve the 3-option choice
            def _resolve_choice(choice):
                if choice == "Shuffle another":
                    others = [c for c in op_hand if c.card_ingame_identifier != revealed_card.card_ingame_identifier]
                    if others:
                        target = random.choice(others)
                        op.deck.insert_cards_randomly_no_shuffle([target])  # random position, not the top
                        debug(f"[DEBUG] Lixie: shuffled another card into opponent's deck")
                        ctx.notification_manager.show(      
                            "center", 
                            f"Lixie: shuffled another card {target.name} into opponent's deck.",
                            card_list=target
                        )
                    else:
                        debug("[DEBUG] Lixie: no other cards to shuffle")
                    if on_complete:
                        on_complete()
                elif choice == "Shuffle this":
                    op.deck.insert_cards_randomly_no_shuffle([revealed_card])  # random position, not the top
                    debug(f"[DEBUG] Lixie: shuffled revealed card into opponent's deck")
                    ctx.notification_manager.show(      
                            "center", 
                            f"Lixie: shuffled revealed card {revealed_card.name} into opponent's deck.",
                            card_list=revealed_card
                        )
                    if on_complete:
                        on_complete()
                else:  # "Weave 1"
                    helpers.weave(
                        ctx,
                        xNum=1,
                        yType=["HEROINE","ACTION","EVENT","CHARM"],
                        on_complete=on_complete
                    )

            # AI/sim path: auto-decide to Weave 1 (card advantage is reliably beneficial)
            is_ai_game = _should_use_ai_helpers(ctx)
            if is_ai_game:
                debug(f"[DEBUG] Lixie AI: auto-choose Weave 1")
                helpers.weave(
                    ctx,
                    xNum=1,
                    yType=["HEROINE","ACTION","EVENT","CHARM"],
                    on_complete=on_complete
                )
                return

            # Human path: reveal the single card + show 3-choice modal
            helpers.reveal_single_card_with_choice(
                ctx,
                card=revealed_card,
                question_text=f"Opponent reveals {revealed_card.name}. What do you want to do?",
                optionsList=["Shuffle another", "Shuffle this", "Weave 1"],
                on_complete=_resolve_choice
            )
            return

        case _:
            return

    return
