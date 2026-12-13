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
    Returns True if the acting side is controlled by AI.

    AI action windows:
    - OP's normal turn.
    - COUNTER_OP during PLAYER_TURN (OP response window).
    - Any turn in sim mode (both players are AI).
    """
    try:
        # In sim mode, both players are AI — always use AI helpers
        if getattr(ctx, "game_mode", "human") == "sim":
            return True
        from WhosTurn import WhosTurn
        if ctx.WhosTurnIsIt == WhosTurn.OP_TURN:
            return True
        if ctx.CurrentGameState == InGameState.COUNTER_OP and ctx.WhosTurnIsIt == WhosTurn.PLAYER_TURN:
            return True
    except Exception:
        pass
    return False

@register_effect(96) #TESTED silence, peak
def keep_the_order(card, ctx, on_complete=None):
    """ When this enters, Silence up to one target Heroine or Event until the Start of your next Turn.
        At the start of your turn, Peak 1. """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START: #Turn Start/Turn End go around the AI Dispatcher
            debug("[DEBUG] Activating effect for Keep The Order - SOT")
            #SOT Peak 1
            (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, 1, on_complete=on_complete)

            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating ENTER effect for Keep The Order")
            #When this is played, we need to queue up the EOT effect in the game context.
            #in this case, we queue up the SOT peak 1
            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Keep the Order SOT Peak 1", 
                    card=card, 
                    player=card.owner
                    )
                )
            #and we also Silence something!
            helpers.silence(ctx, 1, 
                            cardTypes=["EVENT", "HEROINE"], 
                            duration=2, 
                            mayDecision=True,
                            on_complete=on_complete)

            return
        case _:
            return

    return

@register_effect(97) #TESTED on self.
def fleet_footed_messenger(card, ctx, on_complete=None):
    """ When this enters, Silence up to one other Event on the Field.
        At the end of your turn, draw 1 card.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for fleet_footed_messenger - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Fleet Footed Messenger EOT Draw 1", 
                    card=card, 
                    player=card.owner
                    )
                )
            #and we also Silence something!
            helpers.silence(ctx, 1, 
                            cardTypes=["EVENT"], 
                            duration=9999, 
                            mayDecision=True,
                            on_complete=on_complete)
            
            return
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for fleet_footed_messenger - EOT")
            helpers.draw(ctx, amount=1, on_complete=on_complete)
            return
        case _:
            return

    return

@register_effect(98) #TESTED (effect, peak, draw)
def council_mandate(card, ctx, on_complete=None):
    """ At the end of your turn, Peak 2. At the start of your turn, Draw 1. """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Council Mandate - SOT")

            #we just draw 1.
            helpers.draw(ctx, amount=1,on_complete=on_complete)

            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Council Mandate - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.

            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Council Mandate EOT Peak 2", 
                    card=card, 
                    player=card.owner
                    )
                )
            
            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Council Mandate SOT Draw 1", 
                    card=card, 
                    player=card.owner
                    )
                )

            if (on_complete): #Dont forget
                on_complete()
            return
        
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Council Mandate - EOT")

            #we just peak 2 with AI equivalent
            (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, x=2, on_complete=on_complete)

            return
        case _:
            return

    return

@register_effect(99) #TESTED (random discard non-heroine)
def succumb_to_temptation(card, ctx, on_complete=None): #2-mana black discard
    """ When this enters, both players randomly discards 1 non-Heroine card from their hand. """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating ENTERS effect for Succumb to Temptation")
            #When this is played, we need to queue up the EOT effect in the game context.

            def stepTwo():
                helpers.impact_x_card_types_from_state(ctx, impactChoice="DESTROY",
                                                   cardTypes=["ITEM","CHARM","EVENT","ACTION"],
                                                   fromStates=["HAND"],
                                                   whichPlayer="self",
                                                   xNum=1,
                                                   isRandom=True,
                                                   on_complete=on_complete)

            helpers.impact_x_card_types_from_state(ctx, impactChoice="DESTROY",
                                                   cardTypes=["ITEM","CHARM","EVENT","ACTION"],
                                                   fromStates=["HAND"],
                                                   whichPlayer="opponent",
                                                   xNum=1,
                                                   isRandom=True,
                                                   on_complete=stepTwo)
            return
        case _:
            return

    return

@register_effect(100) #TESTED
def shadows_claim(card, ctx, on_complete=None): #3-mana black dream engine, or draw 2.
    """ When this enters, you may send one of your other Events to the Used Pile. If you do, Draw 2.
        At the end of your turn, Dream 2. (Create a dream copy of 2 cards chosen randomly from either players' Decks and add them to your Used Pile.)"""
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating ENTERS effect for Shadows Claim")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #queuing up an effect in the game context.
                            CardEffect(
                                trigger_time=InGameState.TURN_END, 
                                name="Shadow's Claim EOT Dream 2", 
                                card=card, 
                                player=card.owner
                                )
                            )

            def stepThree():
                helpers.draw(ctx, amount=2, on_complete=on_complete)

            def stepTwo(choice):
                if choice == "Yes":
                    #we need to open a dialog to destroy an Event
                    helpers.impact_x_card_types_from_state(ctx, impactChoice="DESTROY",
                                                           cardTypes=["EVENT"],
                                                           fromStates=["FIELD"],
                                                           whichPlayer="self",
                                                           xNum=1,
                                                           isRandom=False,
                                                           on_complete=stepThree
                                                           )
                else:
                    if(on_complete):
                        on_complete()

            #check the number of Events on Field, if > 0 we can ask them if they want to Sac one.
            numEvents = ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(state=CurrentState.FIELD, type=CardType.EVENT)
            if numEvents > 0:
                helpers.custom_question_return_choice(ctx, 
                                                      card=card,
                                                      question_text="Want to send one of your other Events to the Used Pile to Draw 2?",
                                                      optionsList=["Yes","No"],
                                                      on_complete=stepTwo
                                                      )
            else:
                if(on_complete):
                        on_complete()
            return
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Shadows Claim - EOT")
            helpers.dream(ctx, xNum=2, cardTypes=None,on_complete=on_complete)
            return
        case _:
            return

    return

@register_effect(101) #TESTED (choice, return action from used pile, recall)
def playful_taunt(card, ctx, on_complete=None):
    """ When this enters in Main 1 or Main 2, 
        choose to either Return an Action from your Used Pile to your Hand, or Recall 3.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO:
            debug("[DEBUG] Activating effect for playful_taunt - MAIN 1/2")
            #When this is played, we need to queue up the EOT effect in the game context.
            def stepTwo(choice):
                if choice == "Return Action":
                    helpers.return_from_used_pile(ctx, 
                                                  xNumberToHand=1, 
                                                  cardTypes=["ACTION"], 
                                                  destination="Hand", 
                                                  on_complete=on_complete)
                else:
                    helpers.recall(ctx, 
                                   max_cost=3, 
                                   on_complete=on_complete)

            helpers.custom_question_return_choice(ctx,
                                                  card=card,
                                                  question_text="Would you like to Return an Action from your Used Pile, or Recall 3?",
                                                  optionsList=["Return Action","Recall 3"],
                                                  on_complete=stepTwo)
            return
        case _:
            return

    return

@register_effect(102) #TESTED illuminate, effect, draw bot
def whim_of_the_crown(card, ctx, on_complete=None):
    """ When this enters, Draw 1 from the Bottom of your Deck.
        At the Start of your Turn, Illuminate 2.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Whim Of The Crown - SOT")
            (ai_effects_helpers.ai_illuminate if _should_use_ai_helpers(ctx) else helpers.illuminate)(ctx, xNum=2, on_complete=on_complete)
            
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Whim Of The Crown - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Whim of the Crown SOT Illuminate 2", 
                    card=card, 
                    player=card.owner
                    )
                )
            
            helpers.draw_from_bottom(ctx, amount=1, on_complete=on_complete)
            return
        case _:
            return

    return

@register_effect(103) #TESTED twirl, draw bot, effect
def shopping_spree(card, ctx, on_complete=None):
    """ At the Start of your Turn, Twirl 4. (Re-order the bottom 4 cards of your Deck.)
        At the End of your Turn, Draw 1 from the Bottom.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Shopping Spree - SOT")
            (ai_effects_helpers.ai_twirl if _should_use_ai_helpers(ctx) else helpers.twirl)(ctx, xNum=4, on_complete=on_complete)
            
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            
            debug("[DEBUG] Activating ENTERS effect for Shopping Spree")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Shopping Spree SOT Twirl 4", 
                    card=card, 
                    player=card.owner
                    )
                )
            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Shopping Spree EOT Draw 1 Bot", 
                    card=card, 
                    player=card.owner
                    )
                )
            if(on_complete):
                on_complete()
            
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Royal Makeover - EOT")
            helpers.draw_from_bottom(ctx, amount=1, on_complete=on_complete)
            
        case _:
            return

    return

@register_effect(104) #TESTED peak, draw, effect, tuck
def court_of_sparkles(card, ctx, on_complete=None):
    """ At the Start of your Turn, Peak 1. 
        At the End of your Turn, Draw 1 card for each Event on your Field, then Tuck 1.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Court Of Sparkles - SOT")
            (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, x=1, on_complete=on_complete)
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Court Of Sparkles - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Court of Sparkles SOT Peak 1", 
                    card=card, 
                    player=card.owner
                    )
                )
            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Court of Sparkles EOT Draw for Events, Tuck 1", 
                    card=card, 
                    player=card.owner
                    )
                )
            if(on_complete):
                on_complete() 
            return
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Court Of Sparkles - EOT")
            numEvents = ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(state=CurrentState.FIELD, type=CardType.EVENT)

            def stepTwo():
                (ai_effects_helpers.ai_tuck if _should_use_ai_helpers(ctx) else helpers.tuck)(ctx, x=1, fromState="HAND", on_complete=on_complete) #fixed cuz TUCK opens a modal

            helpers.draw(ctx, amount=numEvents, on_complete=stepTwo)
            return
        case _:
            return

    return

@register_effect(105) #TESTED draw, discard, EOT return event, effect, ai example
def scrollkeepers_puzzle(card, ctx, on_complete=None):
    """When this enters, Draw 1 then Discard 1. 
        At the End of your Turn, return an Event you control on the Field back to your Hand.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Scrollkeepers Puzzle - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.

            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Scrollkeepers Puzzle EOT Return 1 Event", 
                    card=card, 
                    player=card.owner
                    )
                )
            
            def stepTwo():
                helpers.discard(ctx, xNum=1, on_complete=on_complete)

            helpers.draw(ctx, amount=1, on_complete=stepTwo)

            return
    
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Scrollkeepers Puzzle - EOT")
            #
            (ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers(ctx) else helpers.impact_x_card_types_from_state)(ctx, 
                                                   impactChoice="HAND", 
                                                   cardTypes=[CardType.EVENT], 
                                                   fromStates=[CurrentState.FIELD], 
                                                   whichPlayer="self",
                                                   xNum=1,
                                                   isRandom=False,
                                                   on_complete=on_complete
                                                   ) #fixed

            return
        case _:
            return

    return

@register_effect(106) #TESTED draw, shuffle in, effect, reveal OP hand, ai example
def arcane_lectures(card, ctx, on_complete=None):
    """ When this enters, look at your opponent’s hand. 
        At the Start of your Turn, Draw 2, then shuffle 1 card from your hand into your Deck.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Arcane Lectures - SOT")

            def stepThree():
                (ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers(ctx) else helpers.impact_x_card_types_from_state)(ctx,
                                                       cardTypes=[CardType.ACTION, CardType.CHARM, CardType.EVENT, CardType.HEROINE, CardType.ITEM],
                                                       impactChoice="SHUFFLE",
                                                       fromStates=[CurrentState.HAND],
                                                       whichPlayer="self",
                                                       xNum=1,
                                                       isRandom=False,
                                                       on_complete=on_complete) #fixed
                
            helpers.draw(ctx, amount=2, on_complete=stepThree)
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Arcane Lectures - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Arcane Lectures SOT Draw 2 Shuffle 1", 
                    card=card, 
                    player=card.owner
                    )
                )
            
            def stepTwo(decision="OK"):
                if(on_complete):
                    on_complete()
            helpers.reveal_zone_with_decision(ctx, zone="HAND",
                                              questionText="Opponent's Hand",
                                               optionList=["OK"],
                                                on_complete=stepTwo)

            return
        case _:
            return

    return

@register_effect(107) #TESTED draw, effect, random insert upto 1
def masterful_debate(card, ctx, on_complete=None):
    """
    When this enters, When this enters, choose to either Pluck 1 of 4, or Silence up to one Heroine or Event until this leaves the Field.

        At the End of your Turn, you may randomly insert up to 1 card from your either player’s Used Pile into their Deck.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating ENTERS effect for Masterful Debate")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Masterful Debate EOT Random Insert", 
                    card=card, 
                    player=card.owner
                    )
                )
            
            #Then perform the choice!
            def _stepDeux(choice):
                if choice == "Pluck":
                    helpers.pluck(ctx, xNumToHand=1,
                                  yNumPluckedFromDeck=4, 
                                  on_complete=on_complete)
                else:
                    helpers.silence(ctx, xNum=1, 
                                    cardTypes=[CardType.HEROINE,CardType.EVENT], 
                                    duration=9999, 
                                    mayDecision=True,
                                    on_complete=on_complete,
                                    originator=card)

            #first, we ask what they want to do!
            helpers.custom_question_return_choice(ctx, card, 
                                                  question_text="Pluck or Silence?", 
                                                  optionsList=["Pluck","Silence"], 
                                                  on_complete=_stepDeux)
            
            return
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Masterful Debate - EOT")
            #random insert up to 1 from OP USED PILE to DECK
            (ai_effects_helpers.ai_randomly_insert_x_to_y_deck_from_zone if _should_use_ai_helpers(ctx) else helpers.randomly_insert_x_to_y_deck_from_zone)(ctx,
                                                          xNum=1,
                                                          yPlayer="BOTH",
                                                          fromZone=CurrentState.USED,
                                                          mayDecision=True,
                                                          randomSelect=False,
                                                          on_complete=on_complete)#fixed
            return
        case _:
            return

    return

@register_effect(108) #TESTED weave top, peak 1
def dewlight_gathering(card, ctx, on_complete=None):
    """ When this enters, Weave a Charm to the Top of your Deck.
        At the Start of your Turn, Peak 1.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Dewlight Gathering - SOT")
            (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, x=1, on_complete=on_complete)
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating ENTERS effect for Dewlight Gathering")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Dewlight Gathering SOT Peak 1", 
                    card=card, 
                    player=card.owner
                    )
                )
            helpers.weave(ctx, xNum=1, yType=CardType.CHARM, Top=True, on_complete=on_complete)
            return
        case _:
            return

    return

@register_effect(109) #TESTED gain any color mana, effect, question may discard to weave
def forests_gift(card, ctx, on_complete=None):
    """ 
    When this enters, Gain 1 Mana of any Color. 
    At the End of your Turn, you may choose to Discard a card, if you do, Weave an Item.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating ENTERS effect for Forests Gift")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Forest's Gift EOT Discard to Weave Item", 
                    card=card, 
                    player=card.owner
                    )
                )
            
            helpers.choose_any_mana(ctx, pCard=card, amount=1, isTemp=False, on_complete=on_complete)
            return
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Forests Gift - EOT")
            #This will have to be a decision.
            question_text = "Do you want to Discard 1 card from your hand to Weave an Item?" #EXAMPLE of CUSTOM QUESTION function use.
            optionsList = ["Yes","No"]
            numInHand = ctx.get_active_player().deck.get_number_of_cards_in_state("HAND")

            #We may want to instead do helpers.iterate_through_effects here... but lets test it.. Seemd to work.
            def after_decision(choice):
                
                if choice == "Yes" and numInHand > 0:
                    #Tuck 1 card from hand
                    def after_tuck():
                        #Weave an Event
                        helpers.weave(ctx, xNum=1, yType=["ITEM"], on_complete=on_complete) #EXAMPLE of WEAVE function use.
                    #discard 1
                    (ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers(ctx) else helpers.impact_x_card_types_from_state)(ctx,
                                                           impactChoice="DESTROY",
                                                           cardTypes=[CardType.ACTION, CardType.CHARM, CardType.EVENT,CardType.HEROINE, CardType.ITEM],
                                                           fromStates=[CurrentState.HAND],
                                                           whichPlayer="self",
                                                           xNum=1,
                                                           isRandom=False,
                                                           on_complete=after_tuck) #fixed
                else:
                    if on_complete:
                        on_complete()

            if numInHand > 0:
                (ai_effects_helpers.ai_custom_question_return_choice if _should_use_ai_helpers(ctx) else helpers.custom_question_return_choice)(ctx, 
                                                                                                                                                card, 
                                                                                                                                                question_text, 
                                                                                                                                                optionsList, 
                                                                                                                                                on_complete=after_decision) #fixed
            else:
                if on_complete:
                    on_complete()

            return
        case _:
            return

    return

@register_effect(110) #TESTED, draw, discard, question may return item.
def runes_of_renewal(card, ctx, on_complete=None):
    """
    When this enters, Draw 3 then Discard 2. 
    At the End of your Turn, you may return up to 1 Item from your Used Pile to Hand.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Runes Of Renewal - SOT")
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating ENTERS effect for Runes Of Renewal")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Runes of Renewal EOT May Return Item", 
                    card=card, 
                    player=card.owner
                    )
                )

            #Discard second.
            def stepTwo():
                helpers.impact_x_card_types_from_state(ctx,
                                                       impactChoice="DESTROY",
                                                       cardTypes=[CardType.ACTION, CardType.CHARM, CardType.EVENT, CardType.HEROINE, CardType.ITEM],
                                                       fromStates=[CurrentState.HAND],
                                                       whichPlayer="self",
                                                       xNum=2,
                                                       isRandom=False,
                                                       on_complete=on_complete
                                                       )
            #draw first
            helpers.draw(ctx, amount=3, on_complete=stepTwo)
            return
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Runes Of Renewal - EOT")

            #May return up to 1 item from USED to HAND.

            #first, check if there even is one.
            numItemInUsed = ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(state=CurrentState.USED, type=CardType.ITEM)

            def stepThree(choice):
                if choice == "Yes" and numItemInUsed > 0:
                    (ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers(ctx) else helpers.impact_x_card_types_from_state)(ctx,
                                                           impactChoice="HAND",
                                                           cardTypes=[CardType.ITEM],
                                                           fromStates=[CurrentState.USED],
                                                           whichPlayer="self",
                                                           xNum=1,
                                                           isRandom=False,
                                                           on_complete=on_complete)
                else:
                    if on_complete:
                        on_complete()

            if numItemInUsed > 0:
                (ai_effects_helpers.ai_custom_question_return_choice if _should_use_ai_helpers(ctx) else helpers.custom_question_return_choice)(ctx,
                                                      card=card,
                                                      question_text="Want to return an Item from USED to HAND?",
                                                      optionsList=["Yes","No"],
                                                      on_complete=stepThree)
            else:
                if on_complete:
                    on_complete()

            return
        case _:
            return

    return

@register_effect(111) #TESTED, silence heroine, weave action
def royal_decree(card, ctx, on_complete=None):
    """ 
        When this enters, Silence up to one Heroine until this card leaves the field. 
        At the start of each turn, Weave an Action.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Royal Decree - SOT")
            #Weave 1 action.
            helpers.weave(ctx, 
                          xNum=1,
                          yType="ACTION", 
                          on_complete=on_complete)
            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Royal Decree - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Royal Decree SOT Weave Action", 
                    card=card, 
                    player=card.owner
                    )
                )
            #Also, Silence up to one Heroine.
            helpers.silence(ctx, 
                            xNum=1, 
                            cardTypes="HEROINE", 
                            duration=1, 
                            mayDecision=True, #up to 1
                            originator=card, #since this locks down another card, we set the originator #EXAMPLE OF BANISHER type effect
                            on_complete=on_complete)
            return
        case _:
            return

    return

@register_effect(112) #TESTED, silence event, illuminate 
def meeting_with_an_arcane_secretary(card, ctx, on_complete=None):
    """ When this enters, Illuminate 4 (Look at the top 4 cards of your deck; you may reorder them).
        At the end of your turn, Silence up to one Event on the field until your next turn.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Arcane Secretary - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_END, 
                    name="Arcane Secretary EOT Silence", 
                    card=card, 
                    player=card.owner
                    )
                )
            #Also, Illuminate 4.
            (ai_effects_helpers.ai_illuminate if _should_use_ai_helpers(ctx) else helpers.illuminate)(ctx, xNum=4, on_complete=on_complete)
            return
        case InGameState.TURN_END:
            debug("[DEBUG] Activating effect for Arcane Secretary - EOT")
            #At the end of your turn, Silence up to one Event on the field until your next turn.
            (ai_effects_helpers.ai_silence if _should_use_ai_helpers(ctx) else helpers.silence)(ctx, xNum=1, cardTypes="EVENT", duration=2, mayDecision=True, on_complete=on_complete) #EXAMPLE of SILENCE effect, AI safe
            return
        case _:
            return

    return

@register_effect(113) #TESTED, weave, question, decision, effect.
def sacred_forest_pact(card, ctx, on_complete=None):
    """
    When this enters, Weave a Non-Heroine card.
    If you control another Event called Sacred Forest Pact, Weave a Non-Item instead.
    At the Start of your Turn, choose to either 
        - Flip a Card from your Hand, or 
        - Return this Event to your Hand.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.TURN_START:
            debug("[DEBUG] Activating effect for Sacred Forest Pact - SOT")

            question_textz = "Choose to Either: Flip a Card from your Hand, or\nReturn this Event to your Hand."
            options_listz = ["Flip Card","Return this"]
            numCardsInHand = ctx.get_active_player().deck.get_number_of_cards_in_state(state=CurrentState.HAND)

            def stepTwo(decision):
                if decision == "Flip Card" and numCardsInHand > 0:
                    #were Flippin
                    (ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers(ctx) else helpers.impact_x_card_types_from_state)(ctx,
                                                           impactChoice="FLIP",
                                                           cardTypes=[CardType.ACTION, CardType.CHARM, CardType.EVENT, CardType.HEROINE, CardType.ITEM],
                                                           fromStates=[CurrentState.HAND],
                                                           whichPlayer="self",
                                                           xNum=1,
                                                           isRandom=False,
                                                           on_complete=on_complete) #ai safe
                else:
                    card.current_state = CurrentState.HAND #put it in hand
                    if (on_complete): #call on_complete
                        on_complete()

            (ai_effects_helpers.ai_custom_question_return_choice if _should_use_ai_helpers(ctx) else helpers.custom_question_return_choice)(ctx,
                                                  card,
                                                  question_text=question_textz,
                                                  optionsList=options_listz,
                                                  on_complete=stepTwo) #ai safe

            return
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Sacred Forest Pact - MAIN 1")
            #When this is played, we need to queue up the EOT effect in the game context.
            ctx.add_effect(             #EXAMPLE of queuing up an effect in the game context.
                CardEffect(
                    trigger_time=InGameState.TURN_START, 
                    name="Sacred Forest Pact SOT Decision", 
                    card=card, 
                    player=card.owner
                    )
                )
            ##When this enters, Weave a Non-Heroine card.
            ##If you control another Event called Sacred Forest Pact, Weave a Non-Item card instead.
            #check to see if we control another Sacred Forest Pact, and its ID isn't ours.
            ourId = card.card_ingame_identifier
            numEvents = ctx.get_active_player().deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD, CardType.EVENT)
            if numEvents > 0:
                ourEvents = ctx.get_active_player().deck.get_all_card_type_from_state(CardType.EVENT, CurrentState.FIELD)
                found = False

                #if any of our Events are named Sacred Forest Pact, we're checkin the id.
                for pEvent in ourEvents:
                    if pEvent.name == "Sacred Forest Pact":
                        if not pEvent.card_ingame_identifier == ourId:
                            found = True
                            helpers.weave(ctx, xNum=2, yType=[CardType.ACTION, CardType.CHARM, CardType.EVENT, CardType.HEROINE], on_complete=on_complete)
                            break
                
                if not found:
                    helpers.weave(ctx, 
                                  xNum=1, 
                                  yType=[CardType.ACTION, CardType.CHARM, CardType.EVENT, CardType.ITEM], 
                                  on_complete=on_complete)
            else:
                helpers.weave(ctx, 
                              xNum=1, 
                              yType=[CardType.ACTION, CardType.CHARM, CardType.EVENT, CardType.ITEM], 
                              on_complete=on_complete)

            return
        case _:
            return

    return

@register_effect(114) #TESTED, draw, weave, if check, illuminate
def forbidden_liaison(card, ctx, on_complete=None):
    """
        When this enters, Draw 3.
        If you control at least two Heroines, one White and one Black (on different Heroines),
        Weave 3 Non-Item cards instead.
        At the Start of your Turn, Illuminate 3.
    """

    gamestate = ctx.CurrentGameState

    match gamestate:

        # ---------------------------------------------------------
        # START OF TURN — Illuminate 3
        # ---------------------------------------------------------
        case InGameState.TURN_START:
            debug("[DEBUG] Forbidden Liaison - SOT -> Illuminate 3")
            (ai_effects_helpers.ai_illuminate if _should_use_ai_helpers(ctx) else helpers.illuminate)(ctx, xNum=3, on_complete=on_complete)
            return

        # ---------------------------------------------------------
        # MAIN 1 / MAIN 2 / COUNTER OP — When this enters
        # ---------------------------------------------------------
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug(f"[DEBUG] Forbidden Liaison - {gamestate.name} -> ETB effect")

            # Queue SOT Illuminate
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_START,
                    name="Forbidden Liaison SOT Illuminate",
                    card=card,
                    player=card.owner
                )
            )

            # -----------------------------------------------------
            # Evaluate heroine colors on FIELD
            # -----------------------------------------------------
            player = ctx.get_active_player()
            deck = player.deck

            heroines = deck.get_all_card_type_from_state(
                CardType.HEROINE,
                CurrentState.FIELD
            )

            # Need at least 2 heroines
            if len(heroines) < 2:
                debug("[DEBUG] <2 Heroines -> Draw 3")
                helpers.draw(ctx, amount=3, on_complete=on_complete)
                return

            # Check for one White heroine AND one Black heroine
            hasWhite = False
            hasBlack = False

            for h in heroines:
                if h.white_cost > 0:
                    hasWhite = True
                if h.black_cost > 0:
                    hasBlack = True

            # But they must be on DIFFERENT heroines
            # A single heroine with both colors does NOT count.
            # So we check counts:
            white_heroines = [h for h in heroines if h.white_cost > 0]
            black_heroines = [h for h in heroines if h.black_cost > 0]

            valid_color_pair = (
                len(white_heroines) >= 1 and
                len(black_heroines) >= 1 and
                # Ensure they are not the same heroine
                not (len(white_heroines) == 1 and len(black_heroines) == 1 and white_heroines[0] is black_heroines[0])
            )

            if valid_color_pair:
                debug("[DEBUG] White + Black Heroines (different cards) -> Weave 3 Non-Items")
                helpers.weave(
                    ctx,
                    xNum=3,
                    yType=[CardType.ACTION, CardType.CHARM, CardType.EVENT, CardType.HEROINE],
                    on_complete=on_complete
                )
                return

            # Otherwise -> Draw 3
            debug("[DEBUG] Forbidden Liaison conditions not met -> Draw 3")
            helpers.draw(ctx, amount=3, on_complete=on_complete)
            return

        case _:
            return

@register_effect(115) #TESTED, random look, pluck, cast without cost
def witty_banter(card, ctx, on_complete=None):
    """
    When this enters, look at a random card from your Deck.
        If it's a Heroine or Charm, play it without paying its Mana Cost.
        If it's an Item or Action, put it in your Hand.
        If it's an Event, put it in your Used Pile.
    At the End of your Turn, Pluck 1 of 3.
    """

    gamestate = ctx.CurrentGameState

    match gamestate:

        # ---------------------------------------------------------
        # MAIN 1 / MAIN 2 / COUNTER OP — ETB effect
        # ---------------------------------------------------------
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug(f"[DEBUG] Witty Banter - {gamestate.name} -> ETB effect")

            # Queue the EOT Pluck effect
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_END,
                    name="Witty Banter EOT Pluck",
                    card=card,
                    player=card.owner
                )
            )

            # -----------------------------------------------------
            # Randomly sample 1 card from deck
            # -----------------------------------------------------
            deck_cards = ctx.get_active_player().deck.get_cards_in_state(CurrentState.DECK)

            if len(deck_cards) == 0:
                debug("[DEBUG] Witty Banter: Deck empty -> nothing to reveal")
                if on_complete:
                    on_complete()
                return

            import random
            pulled = random.choice(deck_cards)

            # -----------------------------------------------------
            # Show the card to the player before routing it
            # -----------------------------------------------------
            def after_reveal(_):

                # Route based on type
                if pulled.card_type == CardType.HEROINE or pulled.card_type == CardType.CHARM:
                    debug("[DEBUG] Witty Banter: Pulled Heroine/Charm -> Play for free")
                    #pulled.current_state = CurrentState.FIELD
                    ctx.play_from_zone_without_cost(pulled, "DECK")
                    if on_complete:
                        on_complete()
                    return

                elif pulled.card_type == CardType.ITEM or pulled.card_type == CardType.ACTION:
                    debug("[DEBUG] Witty Banter: Pulled Item/Action -> Add to Hand")
                    pulled.current_state = CurrentState.HAND
                    if on_complete:
                        on_complete()
                    return

                elif pulled.card_type == CardType.EVENT:
                    debug("[DEBUG] Witty Banter: Pulled Event -> Send to Used")
                    pulled.current_state = CurrentState.USED
                    if on_complete:
                        on_complete()
                    return

                else:
                    debug("[DEBUG] Witty Banter: Unknown type -> default to Hand")
                    pulled.current_state = CurrentState.HAND
                    if on_complete:
                        on_complete()
                    return

            # Modal to show the card (1 option)
            helpers.custom_question_return_choice(
                ctx,
                pulled,
                question_text=f"Witty Banter revealed {pulled.name}",
                optionsList=["Continue"],
                on_complete=after_reveal
            )

            return

        # ---------------------------------------------------------
        # TURN END — Pluck 1 of 3
        # ---------------------------------------------------------
        case InGameState.TURN_END:
            debug("[DEBUG] Witty Banter - EOT -> Pluck 1 of 3")
            (ai_effects_helpers.ai_pluck if _should_use_ai_helpers(ctx) else helpers.pluck)(ctx, xNumToHand=1, yNumPluckedFromDeck=3, on_complete=on_complete) #AI safe
            return

        case _:
            return

@register_effect(116) #TESTED, gain mana, weave
def charming_picnic(card, ctx, on_complete=None):
    """
    Charming Picnic (Event 111)
    When this enters, gain 2 Pink Mana.
    At the Start of your Turn, Weave a Non-Action Card.
    """

    gamestate = ctx.CurrentGameState

    match gamestate:

        # ---------------------------------------------------------
        # ETB — Gain 2 Pink Mana
        # ---------------------------------------------------------
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Charming Picnic — ETB: Gain 2 Pink Mana")

            # Queue the SOT trigger
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_START,
                    name="Charming Picnic SOT Weave",
                    card=card,
                    player=card.owner
                )
            )

            # Correct mana helper
            helpers.add_mana(ctx, 2, "PINK")

            if on_complete:
                on_complete()
            return

        # ---------------------------------------------------------
        # SOT — Weave a Non-Action Card
        # ---------------------------------------------------------
        case InGameState.TURN_START:
            debug("[DEBUG] Charming Picnic — SOT: Weave a Non-Action Card")

            # Allowed types = everything except ACTION
            allowed = [
                CardType.HEROINE,
                CardType.ITEM,
                CardType.EVENT,
                CardType.CHARM
            ]

            helpers.weave(
                ctx,
                1,          # weave 1 card
                allowed,    # list of CardType enums
                on_complete=on_complete
            )
            return

        case _:
            return

@register_effect(117) #TESTED, random tuck, draw 1, dream 3
def seductive_invitation(card, ctx, on_complete=None):
    """
    Seductive Invitation (Event 112)
    ETB: Opponent Tucks 1 card from their hand randomly.
    EOT: Choose to Draw 1 or Dream 3.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:

        # ---------------------------------------------------------
        # ETB — Opponent Tucks 1 card randomly
        # ---------------------------------------------------------
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Seductive Invitation — ETB: Opponent Tucks 1 Random")

            # Add the EOT trigger for later
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_END,
                    name="Seductive Invitation EOT Choice",
                    card=card,
                    player=card.owner
                )
            )

            # Use your universal impact helper
            helpers.impact_x_card_types_from_state(
                ctx,
                impactChoice="TUCK",
                cardTypes=["HEROINE", "ITEM", "EVENT", "ACTION", "CHARM"],
                fromStates=["HAND"],
                whichPlayer="opponent",
                xNum=1,
                isRandom=True,
                on_complete=on_complete
            )
            return

        # ---------------------------------------------------------
        # EOT — Choose Draw 1 or Dream 3
        # ---------------------------------------------------------
        case InGameState.TURN_END:
            debug("[DEBUG] Seductive Invitation — EOT: Player chooses Draw 1 or Dream 3")

            def _choice(chosen):
                debug(f"[DEBUG] Seductive Invitation — Player chose: {chosen}")

                if chosen == "Draw 1":
                    helpers.draw(ctx, 1, on_complete=on_complete)
                else:
                    helpers.dream(ctx, 3, on_complete=on_complete)

            (ai_effects_helpers.ai_custom_question_return_choice if _should_use_ai_helpers(ctx) else helpers.custom_question_return_choice)(
                ctx,
                card=card,
                question_text="Choose one:",
                optionsList=["Draw 1", "Dream 3"],
                on_complete=_choice
            ) #AI safe
            return

        case _:
            return

@register_effect(118) #TESTED, triple choice, gather, look top for action, illuminate 3.
def magical_grove(card, ctx, on_complete=None):
    """
    Magical Grove (Event 113)
    EOT: Choose one:
      • Gather 3
      • Look at top 3, put an Action into hand, bottom the rest
      • Illuminate 3
    """

    gamestate = ctx.CurrentGameState

    match gamestate:

        # ---------------------------------------------------------
        # ETB — nothing
        # ---------------------------------------------------------
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            # Add the EOT trigger
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_END,
                    name="Magical Grove EOT Choice",
                    card=card,
                    player=card.owner
                )
            )
            if on_complete:
                on_complete()
            return

        # ---------------------------------------------------------
        # EOT — Player chooses one of three effects
        # ---------------------------------------------------------
        case InGameState.TURN_END:

            def _resolve_choice(choice):
                debug(f"[DEBUG] Magical Grove — Player chose: {choice}")

                if choice == "Gather 3":
                    (ai_effects_helpers.ai_gather if _should_use_ai_helpers(ctx) else helpers.gather)(ctx, 3, on_complete=on_complete)
                    return

                if choice == "Illuminate 3":
                    (ai_effects_helpers.ai_illuminate if _should_use_ai_helpers(ctx) else helpers.illuminate)(ctx, 3, on_complete=on_complete)
                    return

                # Otherwise: Top 3 -> Action to hand -> bottom rest
                _top3_action_to_hand(on_complete)

            # -----------------------------------------------------
            # Custom inline helper for the Action‑search mode
            # -----------------------------------------------------
            def _top3_action_to_hand(done_callback):
                deck = ctx.get_active_player().deck
                top_cards = deck.look_at_top_x(3)
                action_cards = [c for c in top_cards if c.card_type == CardType.ACTION]

                # No Actions -> bottom all
                if not action_cards:
                    debug("[DEBUG] Magical Grove — No Actions found, bottoming all 3")
                    helpers.move_cards_to_bottom(ctx, top_cards, message="These cards have been sent to Bottom of Deck.")
                    if done_callback:
                        done_callback()
                    return

                # Exactly one Action -> auto‑take it
                if len(action_cards) == 1:
                    chosen = action_cards[0]
                    debug(f"[DEBUG] Magical Grove — Auto‑taking Action: {chosen.name}")
                    ctx.get_active_player().add_card_to_hand(chosen)
                    ctx.notification_manager.show(
                            "hand",
                            card_list=chosen, 
                            message=f"Card(s) added to Hand."
                        )
                    top_cards.remove(chosen)
                    helpers.move_cards_to_bottom(ctx, top_cards, message="These cards have been sent to Bottom of Deck.")
                    if done_callback:
                        done_callback()
                    return

                # Multiple Actions -> modal choice
                def _pick_action(choice_name):
                    chosen = next((c for c in action_cards if c.name == choice_name), None)
                    if chosen:
                        ctx.get_active_player().add_card_to_hand(chosen)
                        ctx.notification_manager.show(
                            "hand",
                            card_list=chosen, 
                            message=f"Card(s) added to Hand."
                        )
                        top_cards.remove(chosen)

                    helpers.move_cards_to_bottom(ctx, top_cards, message="These cards have been sent to Bottom of Deck.")

                    if done_callback:
                        done_callback()

                if not _should_use_ai_helpers(ctx): #Its not AI, ask us the question
                    ctx.modals.prompt_modal_choice(
                        message="Choose an Action to add to your hand:",
                        options=[c.name for c in action_cards],
                        callback=_pick_action
                    )
                else:
                    #its AI, so we auto pick our action_card and return it.
                    el_chosen = action_cards[0]
                    ctx.get_active_player().add_card_to_hand(el_chosen)
                    top_cards.remove(el_chosen)
                    helpers.move_cards_to_bottom(ctx, top_cards, message="These cards have been sent to Bottom of Deck.")


            # -----------------------------------------------------
            # Show the 3‑way modal
            # -----------------------------------------------------
            (ai_effects_helpers.ai_custom_question_return_choice if _should_use_ai_helpers(ctx) else helpers.custom_question_return_choice)(
                ctx,
                card=card,
                question_text="Choose one:",
                optionsList=[
                    "Gather 3",
                    "Action Search (Top 3)",
                    "Illuminate 3"
                ],
                on_complete=_resolve_choice
            )
            return

        case _:
            return

@register_effect(119) #TESTED choice, effect, tuck, illuminate, dream.
def nightshade_research(card, ctx, on_complete=None):
    """
    Nightshade Research (Event 114)
    ETB: Tuck 1 card of your choice from opponent's USED pile.
    SOT: Choose Illuminate 4 or Dream 4.
    """

    gamestate = ctx.CurrentGameState

    match gamestate:

        # ---------------------------------------------------------
        # ETB — Tuck 1 chosen card from opponent's USED pile
        # ---------------------------------------------------------
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Nightshade Research — ETB: Tuck 1 from opponent USED")

            # Add the SOT trigger
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_START,
                    name="Nightshade Research SOT Illuminate or Dream",
                    card=card,
                    player=card.owner
                )
            )

            # Use your universal impact helper
            helpers.impact_x_card_types_from_state(
                ctx,
                impactChoice="TUCK",
                cardTypes=["HEROINE", "ITEM", "EVENT", "ACTION", "CHARM"],
                fromStates=["USED"],
                whichPlayer="opponent",
                xNum=1,
                isRandom=False,   # player CHOOSES
                on_complete=on_complete
            )
            return

        # ---------------------------------------------------------
        # SOT — Choose Illuminate 4 or Dream 4
        # ---------------------------------------------------------
        case InGameState.TURN_START:
            debug("[DEBUG] Nightshade Research — SOT: Choose Illuminate 4 or Dream 4")

            def _choice(chosen):
                debug(f"[DEBUG] Nightshade Research — Player chose: {chosen}")

                if chosen == "Illuminate 4":
                    (ai_effects_helpers.ai_illuminate if _should_use_ai_helpers(ctx) else helpers.illuminate)(ctx, 4, on_complete=on_complete)
                else:
                    helpers.dream(ctx, 4, on_complete=on_complete)

            (ai_effects_helpers.ai_custom_question_return_choice if _should_use_ai_helpers(ctx) else helpers.custom_question_return_choice)(
                ctx,
                card=card,
                question_text="Choose one:",
                optionsList=["Illuminate 4", "Dream 4"],
                on_complete=_choice
            )
            return

        case _:
            return

@register_effect(120) #TESTED, choice, effect, discard, draw, dream, return item
def twilight_hunt(card, ctx, on_complete=None):
    """
    Twilight Hunt (Event 115)
    ETB: Discard 1, then Draw 3.
    EOT: Choose Dream 2 OR return an Item from your Used Pile to your Hand.
    """

    gamestate = ctx.CurrentGameState

    match gamestate:

        # ---------------------------------------------------------
        # ETB — Discard 1, then Draw 3
        # ---------------------------------------------------------
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Twilight Hunt — ETB: Discard 1, then Draw 3")

            # Add the EOT trigger
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_END,
                    name="Twilight Hunt EOT Choice",
                    card=card,
                    player=card.owner
                )
            )

            # Step 1: Discard 1
            def after_discard():
                # Step 2: Draw 3
                helpers.draw(ctx, 3, on_complete=on_complete)

            helpers.discard(
                ctx,
                xNum=1,
                whichPlayer="self",
                isRandom=False,
                on_complete=after_discard
            )
            return

        # ---------------------------------------------------------
        # EOT — Choose Dream 2 OR Return an Item from USED to HAND
        # ---------------------------------------------------------
        case InGameState.TURN_END:
            debug("[DEBUG] Twilight Hunt — EOT: Choose Dream 2 or Return Item")

            def _choice(chosen):
                debug(f"[DEBUG] Twilight Hunt — Player chose: {chosen}")

                if chosen == "Dream 2":
                    helpers.dream(ctx, 2, on_complete=on_complete)
                    return

                # Otherwise: Return an Item from USED to HAND
                (ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers(ctx) else helpers.impact_x_card_types_from_state)(ctx,
                    impactChoice="HAND",
                    cardTypes=[CardType.ITEM],
                    fromStates=["USED"],
                    whichPlayer="self",
                    xNum=1,
                    isRandom=False,
                    on_complete=on_complete
                )

            (ai_effects_helpers.ai_custom_question_return_choice if _should_use_ai_helpers(ctx) else helpers.custom_question_return_choice)(
                ctx,
                card=card,
                question_text="Choose one:",
                optionsList=["Dream 2", "Return an Item"],
                on_complete=_choice
            )
            return

        case _:
            return

@register_effect(121) #TESTED, 3 sequence Illuminate Draw Shuffle, pluck.
def courtly_diplomacy(card, ctx, on_complete=None):
    """
    Courtly Diplomacy (Event 116)
    ETB: Illuminate 5, then Draw 1, then Shuffle your Deck.
    SOT: Pluck 1 of 4.
    """

    gamestate = ctx.CurrentGameState

    match gamestate:

        # ---------------------------------------------------------
        # ETB — Illuminate 5 -> Draw 1 -> Shuffle Deck
        # ---------------------------------------------------------
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Courtly Diplomacy — ETB: Illuminate 5 -> Draw 1 -> Shuffle")

            # Add the SOT trigger
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_START,
                    name="Courtly Diplomacy SOT Pluck",
                    card=card,
                    player=card.owner
                )
            )

            # Step 1: Illuminate 5
            def after_illuminate():
                # Step 2: Draw 1
                def after_draw():
                    # Step 3: Shuffle deck
                    ctx.get_active_player().deck.shuffle()
                    debug("[DEBUG] Courtly Diplomacy — Deck Shuffled")

                    if on_complete:
                        on_complete()

                helpers.draw(ctx, 1, on_complete=after_draw)

            (ai_effects_helpers.ai_illuminate if _should_use_ai_helpers(ctx) else helpers.illuminate)(ctx, 5, on_complete=after_illuminate)
            return

        # ---------------------------------------------------------
        # SOT — Pluck 1 of 4
        # ---------------------------------------------------------
        case InGameState.TURN_START:
            debug("[DEBUG] Courtly Diplomacy — SOT: Pluck 1 of 4")

            (ai_effects_helpers.ai_pluck if _should_use_ai_helpers(ctx) else helpers.pluck)(
                ctx,
                1,      # xNum = choose 1
                4,      # yNum = from 4 revealed
                on_complete=on_complete
            )
            return

        case _:
            return

@register_effect(122) #TESTED choice, destroy charm, gain mana
def moon_witch_gathering(card, ctx, on_complete=None):
    """
    Moon Witch Gathering (Event 117)
    EOT: You may send up to one CHARM on your field to the Used Pile.
         If you do, gain 1 mana of any color.
    """

    gamestate = ctx.CurrentGameState

    match gamestate:

        # ---------------------------------------------------------
        # ETB — No effect
        # ---------------------------------------------------------
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_END,
                    name="Moon Witch Gathering EOT Charm Sacrifice",
                    card=card,
                    player=card.owner
                )
            )
            if on_complete:
                on_complete()
            return

        # ---------------------------------------------------------
        # EOT — Optional CHARM sacrifice -> gain 1 mana
        # ---------------------------------------------------------
        case InGameState.TURN_END:
            debug("[DEBUG] Moon Witch Gathering — EOT Trigger")

            # Gather CHARMs on field
            charms = [
                c for c in ctx.get_active_player().deck.get_cards_in_state(CurrentState.FIELD)
                if c.card_type == CardType.CHARM
            ]

            # -----------------------------------------------------
            # SHORTCUT: If no CHARMs, do nothing
            # -----------------------------------------------------
            if not charms:
                debug("[DEBUG] No CHARMs on field — skipping choice")
                if on_complete:
                    on_complete()
                return

            # -----------------------------------------------------
            # After CHARM selection
            # -----------------------------------------------------
            def _after_charm_selected(selected_cards):
                if not selected_cards:
                    debug("[DEBUG] No CHARM selected — finishing")
                    if on_complete:
                        on_complete()
                    return

                chosen = selected_cards[0]
                debug(f"[DEBUG] Moon Witch Gathering — Selected CHARM: {chosen.name}")

                # Now gain 1 mana of any color
                (ai_effects_helpers.ai_choose_any_mana if _should_use_ai_helpers(ctx) else helpers.choose_any_mana)(
                    ctx,
                    pCard=card,
                    amount=1,
                    isTemp=False,
                    on_complete=on_complete
                )

            # -----------------------------------------------------
            # Ask: Would you like to sacrifice a CHARM?
            # -----------------------------------------------------
            def _yes_no(choice):
                debug(f"[DEBUG] Moon Witch Gathering — Player chose: {choice}")

                if choice == "No": #player said no.
                    if on_complete:
                        on_complete()
                    return
                else:
                    # Player said YES -> use impact_x scrollbox to pick a CHARM
                    (ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers(ctx) else helpers.impact_x_card_types_from_state)(
                            ctx,
                            impactChoice="DESTROY",
                            cardTypes=[CardType.CHARM],
                            fromStates=["FIELD"],
                            whichPlayer="self",
                            xNum=1,
                            isRandom=False,
                            return_cards=True,
                            on_complete=_after_charm_selected
                    )

            # -----------------------------------------------------
            # Yes/No modal
            # -----------------------------------------------------
            (ai_effects_helpers.ai_custom_question_return_choice if _should_use_ai_helpers(ctx) else helpers.custom_question_return_choice)(
                ctx,
                card=card,
                question_text="Would you like to send a CHARM on your field to the Used Pile?",
                optionsList=["Yes", "No"],
                on_complete=_yes_no
            )
            return

        case _:
            return

@register_effect(123) #TESTED weave, temp mana, flip random card from hand
def royal_expedition(card, ctx, on_complete=None):
    """
    Royal Expedition (Event 118)
    ETB: Weave an Item.
    SOT: You may gain 1 temporary Pink, Green, or Blue mana.
         If you do, Flip a random card from your hand.
    """

    gamestate = ctx.CurrentGameState

    match gamestate:

        # ---------------------------------------------------------
        # ETB — Weave an Item
        # ---------------------------------------------------------
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Royal Expedition — ETB: Weave an Item")

            # Add the SOT trigger
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_START,
                    name="Royal Expedition SOT Mana+Flip",
                    card=card,
                    player=card.owner
                )
            )

            # Weave an Item
            helpers.weave(ctx, xNum=1, yType=[CardType.ITEM], on_complete=on_complete)
            return

        # ---------------------------------------------------------
        # SOT — Optional: Gain 1 temp mana -> Flip random card
        # ---------------------------------------------------------
        case InGameState.TURN_START:
            debug("[DEBUG] Royal Expedition — SOT Trigger")

            # First: ask if they WANT to gain mana
            def _yes_no(choice):
                debug(f"[DEBUG] Royal Expedition — Player chose: {choice}")

                if choice == "No":
                    if on_complete:
                        on_complete()
                    return

                # Player said YES -> choose mana color (temp)
                (ai_effects_helpers.ai_choose_any_mana if _should_use_ai_helpers(ctx) else helpers.choose_any_mana)(
                    ctx,
                    pCard=card,
                    amount=1,
                    isTemp=True,
                    options=["PINK", "GREEN", "BLUE"],
                    on_complete=_after_mana
                )

            # After mana is chosen -> flip random card from hand
            def _after_mana():
                debug("[DEBUG] Royal Expedition — Mana chosen, now flipping random card")

                (ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers(ctx) else helpers.impact_x_card_types_from_state)
                helpers.impact_x_card_types_from_state(
                    ctx,
                    impactChoice="FLIP",
                    cardTypes=["HEROINE", "ITEM", "EVENT", "ACTION", "CHARM"],
                    fromStates=["HAND"],
                    whichPlayer="self",
                    xNum=1,
                    isRandom=True,
                    on_complete=on_complete
                )

            # Yes/No modal
            (ai_effects_helpers.ai_custom_question_return_choice if _should_use_ai_helpers(ctx) else helpers.custom_question_return_choice)
            helpers.custom_question_return_choice(
                ctx,
                card=card,
                question_text="Gain 1 temporary Pink, Green, or Blue mana?",
                optionsList=["Yes", "No"],
                on_complete=_yes_no
            )
            return

        case _:
            return

@register_effect(124) #TESTED custom search, tuck top 4.
def forbidden_alchemy(card, ctx, on_complete=None):
    """
    Forbidden Alchemy (Event 119)
    ETB: You may send this and another Event you control on the Field to the USED Pile.
         If you do, search your Deck for a Heroine and place it 4th from the top of the DECK.
    SOT: You may send this to the Used Pile. If you do, Illuminate 4.
    """

    gamestate = ctx.CurrentGameState

    match gamestate:

        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Forbidden Alchemy — ETB Trigger")

            # Register SOT trigger
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_START,
                    name="Forbidden Alchemy SOT Illuminate",
                    card=card,
                    player=card.owner
                )
            )

            player = ctx.get_active_player()
            other_events = [
                c for c in player.deck.get_cards_in_state(CurrentState.FIELD)
                if c.card_type == CardType.EVENT and c != card
            ]

            if not other_events:
                debug("[DEBUG] Forbidden Alchemy — No other Events to sacrifice; skipping ETB option")
                if on_complete:
                    on_complete()
                return

            def _initial_choice(choice):
                debug(f"[DEBUG] Forbidden Alchemy — ETB choice: {choice}")
                if choice == "No":
                    if on_complete:
                        on_complete()
                    return

                helpers.custom_question_return_choice(
                    ctx,
                    card=card,
                    question_text="Choose another Event you control to send to the Used Pile:",
                    optionsList=[e.name for e in other_events],
                    on_complete=_after_event_selected
                )

            def _after_event_selected(selected_name):
                chosen_event = next((e for e in other_events if e.name == selected_name), None)
                if not chosen_event:
                    debug("[DEBUG] Forbidden Alchemy — Chosen Event not found")
                    if on_complete:
                        on_complete()
                    return

                debug(f"[DEBUG] Forbidden Alchemy — Sacrificing {card.name} and {chosen_event.name}")
                player.deck.move_cards_to_state(card, CurrentState.USED)
                player.deck.move_cards_to_state(chosen_event, CurrentState.USED)

                # Search for Heroine candidates anywhere in the full card list
                heroine_candidates = [
                    c for c in player.deck.get_cards_in_state(CurrentState.DECK)
                    if c.card_type == CardType.HEROINE
                ]

                if not heroine_candidates:
                    debug("[DEBUG] Forbidden Alchemy — No Heroines available in deck")
                    if on_complete:
                        on_complete()
                    return

                def _pick_heroine(name):
                    chosen = next((h for h in heroine_candidates if h.name == name), None)
                    if not chosen:
                        debug("[DEBUG] Forbidden Alchemy — Picked heroine not found")
                        if on_complete:
                            on_complete()
                        return

                    debug(f"[DEBUG] Forbidden Alchemy — Placing {chosen.name} 4th from top of DECK via helper")
                    # Delegate placement to the deck helper
                    insert_pos = player.deck.insert_card_x_from_top(chosen, 4)
                    debug(f"[DEBUG] Forbidden Alchemy — Inserted at DECK index {insert_pos}")

                    if on_complete:
                        on_complete()

                helpers.custom_question_return_choice(
                    ctx,
                    card=card,
                    question_text="Choose a Heroine to place 4th from the top of your deck:",
                    optionsList=[h.name for h in heroine_candidates],
                    on_complete=_pick_heroine
                )

            helpers.custom_question_return_choice(
                ctx,
                card=card,
                question_text="Send this and another Event you control to the Used Pile?",
                optionsList=["Yes", "No"],
                on_complete=_initial_choice
            )
            return

        case InGameState.TURN_START:
            debug("[DEBUG] Forbidden Alchemy — SOT Trigger")

            def _sot_choice(choice):
                debug(f"[DEBUG] Forbidden Alchemy — SOT choice: {choice}")
                if choice == "No":
                    if on_complete:
                        on_complete()
                    return

                ctx.get_active_player().deck.move_cards_to_state(card, CurrentState.USED)
                (ai_effects_helpers.ai_illuminate if _should_use_ai_helpers(ctx) else helpers.illuminate)(ctx, 4, on_complete=on_complete)

            (ai_effects_helpers.ai_custom_question_return_choice if _should_use_ai_helpers(ctx) else helpers.custom_question_return_choice)(
                ctx,
                card=card,
                question_text="Send Forbidden Alchemy to the Used Pile to Illuminate 4?",
                optionsList=["Yes", "No"],
                on_complete=_sot_choice
            )
            return

        case _:
            return

@register_effect(125) #TOTEST
def dealing_with_jealous_royalty(card, ctx, on_complete=None):
    """
    Dealing with Jealous Royalty (Event 120)
    ETB: Return a Heroine you control on the Field to your Hand. If you do, Draw 2.
    SOT: You may Tuck a Heroine you control on the Field (to bottom). If you do, Draw 2 from bot.
    """

    gamestate = ctx.CurrentGameState

    match gamestate:

        # ---------------------------------------------------------
        # ETB — Return a Heroine from FIELD to HAND, then Draw 2
        # ---------------------------------------------------------
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Dealing with Jealous Royalty — ETB Trigger")

            # Register SOT trigger
            ctx.add_effect(
                CardEffect(
                    trigger_time=InGameState.TURN_START,
                    name="Dealing with Jealous Royalty SOT Tuck+Draw",
                    card=card,
                    player=card.owner
                )
            )

            player = ctx.get_active_player()
            heroines_on_field = [
                c for c in player.deck.get_cards_in_state(CurrentState.FIELD)
                if c.card_type == CardType.HEROINE
            ]

            # Shortcut: if no Heroine on field, skip ETB
            if not heroines_on_field:
                debug("[DEBUG] Dealing with Jealous Royalty — No Heroines on field for ETB")
                if on_complete:
                    on_complete()
                return

            # Use impact helper to let player choose a Heroine (scrollbox)
            def _after_pick_etb(selected_cards):
                if not selected_cards:
                    debug("[DEBUG] Dealing with Jealous Royalty — No selection made on ETB")
                    if on_complete:
                        on_complete()
                    return

                chosen = selected_cards[0]
                debug(f"[DEBUG] Dealing with Jealous Royalty — ETB chosen: {chosen.name}")

                # Move chosen Heroine -> HAND
                chosen.owner.deck.move_cards_to_state(chosen, CurrentState.HAND)

                # Draw 2 from top
                helpers.draw(ctx, 2, on_complete=on_complete)

            helpers.impact_x_card_types_from_state(
                ctx,
                impactChoice="HAND",
                cardTypes=[CardType.HEROINE],
                fromStates=["FIELD"],
                whichPlayer="self",
                xNum=1,
                isRandom=False,
                return_cards=True,
                on_complete=_after_pick_etb
            )
            return

        # ---------------------------------------------------------
        # SOT — Optional: Tuck a Heroine from FIELD to bottom, then Draw 2
        # ---------------------------------------------------------
        case InGameState.TURN_START:
            debug("[DEBUG] Dealing with Jealous Royalty — SOT Trigger")

            player = ctx.get_active_player()
            heroines_on_field = [
                c for c in player.deck.get_cards_in_state(CurrentState.FIELD)
                if c.card_type == CardType.HEROINE
            ]

            # Shortcut: if no Heroine on field, skip asking
            if not heroines_on_field:
                debug("[DEBUG] Dealing with Jealous Royalty — No Heroines on field for SOT")
                if on_complete:
                    on_complete()
                return

            # Ask yes/no first
            def _yes_no(choice):
                debug(f"[DEBUG] Dealing with Jealous Royalty — SOT choice: {choice}")
                if choice == "No":
                    if on_complete:
                        on_complete()
                    return

                # Player said YES -> tuck 1 Heroine from FIELD to bottom, then draw 2
                def _after_tuck():
                    debug("[DEBUG] Dealing with Jealous Royalty — Tuck completed, drawing 2")
                    helpers.draw_from_bottom(ctx, 2, on_complete=on_complete)

                (ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers(ctx) else helpers.impact_x_card_types_from_state)(ctx,
                                                       impactChoice="TUCK",
                                                       cardTypes=[CardType.HEROINE],
                                                       fromStates=[CurrentState.FIELD],
                                                       whichPlayer="self",
                                                       xNum=1,
                                                       isRandom=False,
                                                       on_complete=_after_tuck)

            (ai_effects_helpers.ai_custom_question_return_choice if _should_use_ai_helpers(ctx) else helpers.custom_question_return_choice)(
                ctx,
                card=card,
                question_text="Tuck a Heroine you control on the Field to Draw 2 from bot?",
                optionsList=["Yes", "No"],
                on_complete=_yes_no
            )
            return

        case _:
            return
