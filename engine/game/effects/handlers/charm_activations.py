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

@register_activation(126) #TESTED
def gilded_thyme_leaf(card, ctx, on_complete=None):
    """ 
		Activate: Add 1 mana of any color to your Mana Pool for this turn.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    # Use AI helper if AI is acting
    mana_helper = helpers.choose_any_mana

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activation for Guilded Thyme Leaf - MAIN 1")
            mana_helper(ctx, 
                        pCard = card, 
                        amount = 1, 
                        isTemp=True, 
                        on_complete=on_complete
                        )
            return
        case _:
            return

    return


@register_activation(127) #TESTED
def sproutstone_bud(card, ctx, on_complete=None):
    """
    Activate: Add 1 mana of any color to your Mana Pool for this turn.
    """
    gamestate = ctx.CurrentGameState

    # Use AI helper if AI is acting
    mana_helper = helpers.choose_any_mana

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activation for Sproutstone Bud - MAIN 1")
            mana_helper(ctx, 
                        pCard = card, 
                        amount = 1, 
                        isTemp=True, 
                        on_complete=on_complete
                        )
            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activation for Sproutstone Bud - MAIN 2")
            mana_helper(ctx, 
                        pCard = card, 
                        amount = 1, 
                        isTemp=True, 
                        on_complete=on_complete
                        )
            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activation for Sproutstone Bud - INTERRUPT")
            mana_helper(ctx, 
                        pCard = card, 
                        amount = 1, 
                        isTemp=True, 
                        on_complete=on_complete
                        )
            return
        case _:
            return

    return


@register_activation(128) #TESTED
def verdant_knot_relic(card, ctx, on_complete=None):
    """
    Activate: Return an Item from your Used Pile to your Hand.
    """
    gamestate = ctx.CurrentGameState

    # Use AI helper if AI is acting
    return_helper = ai_effects_helpers.ai_return_from_used_pile if _should_use_ai_helpers(ctx) else helpers.return_from_used_pile

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activation for Verdant Knot Relic - MAIN 1")
            
            return_helper(ctx, 
                          xNumberToHand=1, 
                          cardTypes=["ITEM"], 
                          destination="HAND", 
                          on_complete=on_complete)
            
            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activation for Verdant Knot Relic - MAIN 2")
            return_helper(ctx, 
                          xNumberToHand=1, 
                          cardTypes=["ITEM"], 
                          destination="HAND", 
                          on_complete=on_complete)
            
            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activation for Verdant Knot Relic - INTERRUPT")
            return_helper(ctx, 
                          xNumberToHand=1, 
                          cardTypes=["ITEM"], 
                          destination="HAND", 
                          on_complete=on_complete)
            
            return
        case _:
            return

    return


@register_activation(129) #TESTED
def mosswhisper_token(card, ctx, on_complete=None):
    """
    Activate: Dream 2.
    """
    gamestate = ctx.CurrentGameState

    # Use AI helper if AI is acting
    dream_helper = ai_effects_helpers.ai_dream if _should_use_ai_helpers(ctx) else helpers.dream

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activation for Mosswhisper Token - MAIN 1")
            dream_helper(ctx,
                         xNum=2,
                         on_complete=on_complete
                         )
            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activation for Mosswhisper Token - MAIN 2")
            dream_helper(ctx,
                         xNum=2,
                         on_complete=on_complete
                         )
            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activation for Mosswhisper Token - INTERRUPT")
            dream_helper(ctx,
                         xNum=2,
                         on_complete=on_complete
                         )
            return
        case _:
            return

    return


@register_activation(130) #TESTED
def rootbound_sprig(card, ctx, on_complete=None):
    """
    Activate: Peak 3.
    """
    gamestate = ctx.CurrentGameState

    # Use AI helper if AI is acting
    peak_helper = ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activation for Rootbound Sprig - MAIN 1")
            peak_helper(ctx, 3, on_complete=on_complete)
            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activation for Rootbound Sprig - MAIN 2")
            peak_helper(ctx, 3, on_complete=on_complete)
            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activation for Rootbound Sprig - INTERRUPT")
            peak_helper(ctx, 3, on_complete=on_complete)
            return
        case _:
            return

    return


@register_activation(131) #TESTED
def glowing_cloverbud_branch(card, ctx, on_complete=None):
    """
    Activate: Tuck the Top Card of your Opponent's Deck.
    """
    gamestate = ctx.CurrentGameState

    # Guard: opponent deck may be empty in edge cases
    op = ctx.get_inactive_player()
    deck_cards = op.deck.get_cards_in_state(CurrentState.DECK)
    if not deck_cards:
        debug("[DEBUG] Glowing Cloverbud Branch: Opponent deck empty, cannot tuck")
        if on_complete:
            on_complete()
        return
    top_card = deck_cards[0]

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activation for Glowing Cloverbud Branch - MAIN 1")
            ctx.get_inactive_player().deck.add_cards_to_bottom(top_card)
            ctx.notification_manager.show(
                "center",
                "Tucked OP's Top Card.",
                card_list=card
            )

            if(on_complete):
                on_complete()

            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activation for Glowing Cloverbud Branch - MAIN 2")
            ctx.get_inactive_player().deck.add_cards_to_bottom(top_card)
            ctx.notification_manager.show(
                "center",
                "Tucked OP's Top Card.",
                card_list=card
            )

            if(on_complete):
                on_complete()
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activation for Glowing Cloverbud Branch - INTERRUPT")
            ctx.get_inactive_player().deck.add_cards_to_bottom(top_card)
            ctx.notification_manager.show(
                "center",
                "Tucked OP's Top Card.",
                card_list=card
            )

            if(on_complete):
                on_complete()
        case _:
            return

    return


@register_activation(132) #TESTED
def brilliant_moonpetal_bud(card, ctx, on_complete=None):
    """
    Activate: Add 1 Pink, Green or White Mana to your Mana Pool for this Turn.
    """
    gamestate = ctx.CurrentGameState

    # Use AI helper if AI is acting
    mana_helper = helpers.choose_any_mana

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activation for Brilliant Moonpetal Bud - MAIN 1")
            
            mana_helper(ctx,
                        pCard=card,
                        amount=1,
                        isTemp=True,
                        options=["PINK", "GREEN", "WHITE"],
                        on_complete=on_complete
                        )

            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activation for Brilliant Moonpetal Bud - MAIN 2")
            mana_helper(ctx,
                        pCard=card,
                        amount=1,
                        isTemp=True,
                        options=["PINK", "GREEN", "WHITE"],
                        on_complete=on_complete
                        )

            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activation for Brilliant Moonpetal Bud - INTERRUPT")
            mana_helper(ctx,
                        pCard=card,
                        amount=1,
                        isTemp=True,
                        options=["PINK", "GREEN", "WHITE"],
                        on_complete=on_complete
                        )

            return
        case _:
            return

    return


@register_activation(133) #TESTED
def heartstring_keepsake(card, ctx, on_complete=None):
    """
    Activate: Add 1 White Mana to your Mana Pool for this Turn.
    """
    gamestate = ctx.CurrentGameState

    # Use AI helper if AI is acting
    mana_helper = helpers.choose_any_mana

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activation for Heartstring Keepsake - MAIN 1")
            mana_helper(ctx,
                        pCard=card,
                        amount=1,
                        isTemp=True,
                        options=["WHITE"],
                        on_complete=on_complete
                        )

            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activation for Heartstring Keepsake - MAIN 2")
            mana_helper(ctx,
                        pCard=card,
                        amount=1,
                        isTemp=True,
                        options=["WHITE"],
                        on_complete=on_complete
                        )

            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activation for Heartstring Keepsake - INTERRUPT")
            mana_helper(ctx,
                        pCard=card,
                        amount=1,
                        isTemp=True,
                        options=["WHITE"],
                        on_complete=on_complete
                        )

            return
        case _:
            return

    return


@register_activation(134) #TESTED
def roselight_trinket(card, ctx, on_complete=None):
    """
    Activate: Tuck up to one Event or Charm Card from your Used Pile.
    """
    gamestate = ctx.CurrentGameState

    # Use AI helper if AI is acting
    impact_helper = ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers(ctx) else helpers.impact_x_card_types_from_state

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO |InGameState.COUNTER_OP:
            debug("[DEBUG] Activation for Roselight Trinket - MAIN 1")
            
            impact_helper(ctx,
                          impactChoice="TUCK",
                          cardTypes=["CHARM","EVENT"],
                          fromStates=["USED"],
                          whichPlayer="self",
                          xNum=1,
                          isRandom=False,
                          on_complete=on_complete,
                          mayDecision=True,
                          )

            return
        case _:
            return

    return


@register_activation(135) #TESTED
def ribbon_of_echoes(card, ctx, on_complete=None):
    """
    Activate: Add 1 White, Pink, or Blue Mana to your Mana Pool for this Turn.
    """
    gamestate = ctx.CurrentGameState

    # Use AI helper if AI is acting
    mana_helper = helpers.choose_any_mana

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activation for Ribbon of Echoes - MAIN 1")
            mana_helper(ctx,
                        pCard=card,
                        amount=1,
                        isTemp=True,
                        options=["WHITE", "PINK", "BLUE"],
                        on_complete=on_complete
                        )

            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activation for Ribbon of Echoes - MAIN 2")
            mana_helper(ctx,
                        pCard=card,
                        amount=1,
                        isTemp=True,
                        options=["WHITE", "PINK", "BLUE"],
                        on_complete=on_complete
                        )

            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activation for Ribbon of Echoes - INTERRUPT")
            mana_helper(ctx,
                        pCard=card,
                        amount=1,
                        isTemp=True,
                        options=["WHITE", "PINK", "BLUE"],
                        on_complete=on_complete
                        )

            return
        case _:
            return

    return


@register_activation(136) #TESTED
def blushpetal_relic(card, ctx, on_complete=None):
    """
    Activate: Illuminate 4. You can choose to Shuffle your Deck.
    """
    gamestate = ctx.CurrentGameState
    illuminate_helper = ai_effects_helpers.ai_illuminate if _should_use_ai_helpers(ctx) else helpers.illuminate
    question_helper = ai_effects_helpers.ai_custom_question_return_choice if _should_use_ai_helpers(ctx) else helpers.custom_question_return_choice

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activation for Blushpetal Relic - MAIN 1")

            def _uponIlluminate():

                #we gotta givem a choice to shuffle or not
                def _uponShuffleChoice(choice):
                    if choice == "Yes":
                        #we shuffle!
                        ctx.get_active_player().deck.shuffle()
                        if (on_complete):
                            on_complete()
                        return
                    return #end _uponShuffleChoice
                
                question_helper(ctx,
                                card=card,
                                question_text="Want to Shuffle?",
                                optionsList=["Yes","No"],
                                on_complete=_uponShuffleChoice
                                )
                
                return #end _uponIlluminate

            illuminate_helper(ctx, xNum=4, on_complete=_uponIlluminate)
            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activation for Blushpetal Relic - MAIN 2")
            def _uponIlluminate():

                #we gotta givem a choice to shuffle or not
                def _uponShuffleChoice(choice):
                    if choice == "Yes":
                        #we shuffle!
                        ctx.get_active_player().deck.shuffle()
                        if (on_complete):
                            on_complete()
                        return
                    return #end _uponShuffleChoice
                
                question_helper(ctx,
                                card=card,
                                question_text="Want to Shuffle?",
                                optionsList=["Yes","No"],
                                on_complete=_uponShuffleChoice
                                )
                
                return #end _uponIlluminate

            illuminate_helper(ctx, xNum=4, on_complete=_uponIlluminate)
            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activation for Blushpetal Relic - INTERRUPT")
            def _uponIlluminate():

                #we gotta givem a choice to shuffle or not
                def _uponShuffleChoice(choice):
                    if choice == "Yes":
                        #we shuffle!
                        ctx.get_active_player().deck.shuffle()
                        if (on_complete):
                            on_complete()
                        return
                    return #end _uponShuffleChoice
                
                question_helper(ctx,
                                card=card,
                                question_text="Want to Shuffle?",
                                optionsList=["Yes","No"],
                                on_complete=_uponShuffleChoice
                                )
                
                return #end _uponIlluminate

            illuminate_helper(ctx, xNum=4, on_complete=_uponIlluminate)
            return
        case _:
            return

    return


@register_activation(137) #TESTED
def crystal_dew_bunch(card, ctx, on_complete=None):
    """
    Activate: Add 1 Blue, Black, or White Mana to your Mana Pool for this Turn.
    """
    gamestate = ctx.CurrentGameState

    # Use AI helper if AI is acting
    mana_helper = helpers.choose_any_mana

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activation for Crystal Dew Bunch - MAIN 1")
            mana_helper(ctx,
                        pCard=card,
                        amount=1,
                        isTemp=True,
                        options=["BLUE", "BLACK", "WHITE"],
                        on_complete=on_complete
                        )

            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activation for Crystal Dew Bunch - MAIN 2")
            mana_helper(ctx,
                        pCard=card,
                        amount=1,
                        isTemp=True,
                        options=["BLUE", "BLACK", "WHITE"],
                        on_complete=on_complete
                        )

            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activation for Crystal Dew Bunch - INTERRUPT")
            mana_helper(ctx,
                        pCard=card,
                        amount=1,
                        isTemp=True,
                        options=["BLUE", "BLACK", "WHITE"],
                        on_complete=on_complete
                        )

            return
        case _:
            return

    return


@register_activation(138) #TESTED
def sack_of_tideglass(card, ctx, on_complete=None):
    """
    Activate: Draw a card.
    """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activation for Sack of Tideglass - MAIN 1")
            helpers.draw(ctx, amount=1, on_complete=on_complete)
            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activation for Sack of Tideglass - MAIN 2")
            helpers.draw(ctx, amount=1, on_complete=on_complete)
            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activation for Sack of Tideglass - INTERRUPT")
            helpers.draw(ctx, amount=1, on_complete=on_complete)
            return
        case _:
            return

    return


@register_activation(139) #TESTED pay_colorList_return_bool
def frostwhorl_shard(card, ctx, on_complete=None):
    """
    Activate: You may pay 2 Blue Mana to Weave an Action.
    """
    gamestate = ctx.CurrentGameState

    # Use AI helper if AI is acting
    pay_helper = ai_effects_helpers.ai_pay_colorList_return_bool if _should_use_ai_helpers(ctx) else helpers.pay_colorList_return_bool

    match gamestate:

        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activation for Frostwhorl Shard - MAIN 1")
            
            def _uponChoice(choice):

                if choice == True:
                    #we weave an action
                    helpers.weave(ctx, xNum=1, yType=CardType.ACTION,on_complete=on_complete)

                elif choice == False:
                    #just call on_complete
                    if (on_complete):
                        on_complete()

                return

            pay_helper(ctx,
                       colorList={"BLUE" : 2},
                       on_complete=_uponChoice
                       )
            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activation for Frostwhorl Shard - MAIN 2")
            def _uponChoice(choice):

                if choice == True:
                    #we weave an action
                    helpers.weave(ctx, xNum=1, yType=CardType.ACTION,on_complete=on_complete)

                elif choice == False:
                    #just call on_complete
                    if (on_complete):
                        on_complete()

                return

            pay_helper(ctx,
                       colorList={"BLUE" : 2},
                       on_complete=_uponChoice
                       )
            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activation for Frostwhorl Shard - INTERRUPT")
            def _uponChoice(choice):

                if choice == True:
                    #we weave an action
                    helpers.weave(ctx, xNum=1, yType=CardType.ACTION,on_complete=on_complete)

                elif choice == False:
                    #just call on_complete
                    if (on_complete):
                        on_complete()

                return

            pay_helper(ctx,
                       colorList={"BLUE" : 2},
                       on_complete=_uponChoice
                       )
            return

        case _:
            return

    return


@register_activation(140)
def echoquartz_bloom(card, ctx, on_complete=None):
    """
    Activate: Choose to Shuffle either your Deck or your Opponents Deck.
    """
    gamestate = ctx.CurrentGameState

    # Use AI helper if AI is acting
    question_helper = ai_effects_helpers.ai_custom_question_return_choice if _should_use_ai_helpers(ctx) else helpers.custom_question_return_choice

    match gamestate:
        case InGameState.MAIN_ONE:
            debug("[DEBUG] Activation for Echoquartz Bloom - MAIN 1")

            def _uponChoice(choice):

                if choice == "My Deck":
                    ctx.get_active_player().deck.shuffle()
                    ctx.notification_manager.show(
                        "deck",
                        "Shuffled your Deck.",
                        card_list=card
                    )
                elif choice == "OP's Deck":
                    ctx.get_inactive_player().deck.shuffle()
                    ctx.notification_manager.show(
                        "center",
                        "Shuffled OP's Deck.",
                        card_list=card
                    )
                    
                if (on_complete):
                    on_complete()
            
            question_helper(ctx,
                            card=card,
                            question_text="Shuffle Your Deck or the Opponents?",
                            optionsList=["My Deck","OP's Deck"],
                            on_complete=_uponChoice)

            return
        case InGameState.MAIN_TWO:
            debug("[DEBUG] Activation for Echoquartz Bloom - MAIN 2")
            if (on_complete):
                on_complete()
            return
        case InGameState.COUNTER_OP:
            debug("[DEBUG] Activation for Echoquartz Bloom - INTERRUPT")
            if (on_complete):
                on_complete()
            return
        case _:
            return

    return