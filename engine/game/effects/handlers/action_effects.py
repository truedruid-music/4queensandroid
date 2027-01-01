# action_effects.py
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
    Multiplayer matches always use network stubbed prompts so the
    clients receive the modal envelope over WebSocket -- no AI
    shortcuts even when the helper-name is the same as in AI mode.
    """
    try:
        # Multiplayer must NEVER short-circuit to AI helpers -- modals
        # flow through NetworkModalDispatcher to the right WebSocket seat.
        if getattr(ctx, "game_mode", None) == "multiplayer":
            return False
    except Exception:
        pass

    try:
        mode = getattr(ctx, "game_mode", "human")
        # In sim mode, both players are AI — always use AI helpers
        if mode == "sim":
            return True
        # In ai mode, check for OP turn or counter-response windows
        if mode == "ai":
            from WhosTurn import WhosTurn
            if ctx.WhosTurnIsIt == WhosTurn.OP_TURN and ctx.CurrentGameState != InGameState.COUNTER_OP:
                return True
            if ctx.CurrentGameState == InGameState.COUNTER_OP and ctx.WhosTurnIsIt == WhosTurn.PLAYER_TURN:
                return True
    except Exception:
        pass
    return False


def _should_use_ai_helpers_for_card(ctx, card):
    # Mirror Multiplayer exemption from _should_use_ai_helpers --
    # helpers.py:banner and similar sites call THIS function and not
    # the base one when refining per-card ownership, so we MUST
    # mirror the early-return at the top.
    try:
        if getattr(ctx, "game_mode", None) == "multiplayer":
            return False
    except Exception:
        pass
    """
    Decide AI-helper routing based on who controls the resolving card,
    not just current turn/phase.
    In sim mode both players are AI so always use AI helpers.
    """
    try:
        mode = getattr(ctx, "game_mode", "human")
        if mode == "sim":
            return True  # Both players AI-controlled in sim
        return (
            mode == "ai"
            and getattr(getattr(card, "owner", None), "name", "") == "OP"
        )
    except Exception:
        return _should_use_ai_helpers(ctx)

@register_effect(66) #TESTED
def gentle_revisions(card, ctx, on_complete=None):
    """ Draw 1, Tuck 1 (Put 1 card from your hand on the bottom of your Deck). """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Gentle Revisions - MAIN 1")
            
            # Step 1: Draw 1
            def step2():
                # Step 2: Tuck 1 from Hand
                (ai_effects_helpers.ai_tuck if _should_use_ai_helpers(ctx) else helpers.tuck)(
                    ctx, x=1, fromState="HAND", on_complete=on_complete)
            
            helpers.draw(ctx, amount=1, on_complete=step2)
            return

    return

@register_effect(67) #TESTED
def perfect_placement(card, ctx, on_complete=None):
    """ Flip 1 Card from your Hand, then Draw 2 from the bottom of your Deck. """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for perfect_placement - MAIN 1")
            
            # Step 1: Flip 1 from Hand
            def step2():
                # Step 2: Draw 2 from bottom
                helpers.draw_from_bottom(ctx, amount=2, on_complete=on_complete)
            
            (ai_effects_helpers.ai_flip if _should_use_ai_helpers(ctx) else helpers.flip)(
                ctx, xNum=1, fromState="HAND", on_complete=step2)
            return
    return

@register_effect(68) #TESTED
def whimsical_reorder(card, ctx, on_complete=None):
    """ Twirl 2. Pluck 1 of 3.
        (Pluck picks cards randomly from your deck for you to pick from blindly).
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for whimsical_reorder - MAIN 1")

            def stepTwo():
                (ai_effects_helpers.ai_pluck if _should_use_ai_helpers(ctx) else helpers.pluck)(ctx, xNumToHand=1, yNumPluckedFromDeck=3, on_complete=on_complete)

            (ai_effects_helpers.ai_twirl if _should_use_ai_helpers(ctx) else helpers.twirl)(ctx, xNum=2, on_complete=stepTwo)
            return

    return

@register_effect(69) #TESTED
def haunted_shrine_visit(card, ctx, on_complete=None):
    """ Draw 2, discard 1 card randomly. """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for haunted_shrine - MAIN 1")
            
            # Step 1: Draw 2
            def step2():
                # Step 2: Discard 1 randomly
                (ai_effects_helpers.ai_discard if _should_use_ai_helpers(ctx) else helpers.discard)(
                    ctx, xNum=1, whichPlayer="self", isRandom=True, on_complete=on_complete)
            
            helpers.draw(ctx, amount=2, on_complete=step2)
            return

    return

@register_effect(70) #TODO test with some way to get EVENT into USED
def nightmares_imprint(card, ctx, on_complete=None):
    """ Recall 5.
        (Bring back an EVENT with cost 5 or less to the FIELD from the USED Pile.)
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Gentle Revisions - MAIN 1")

            def _stepDeux(choice):
                if choice == "Recall 5":
                    helpers.recall(ctx, 5, on_complete=on_complete)
                else:
                    helpers.randomly_insert_x_to_y_deck_from_zone(ctx,
                                                                  xNum=1,
                                                                  yPlayer="ACTIVE",
                                                                  fromZone=CurrentState.USED,
                                                                  mayDecision=True,
                                                                  randomSelect=False,
                                                                  on_complete=on_complete)

            helpers.custom_question_return_choice(ctx,card,
                                                  question_text="Randomly Insert up to 1 Heroine or Recall 5?",
                                                  optionsList=["Random Insert","Recall 5"],
                                                  on_complete=_stepDeux)

            return

    return

@register_effect(71) #TESTED
def cycle_of_decay(card, ctx, on_complete=None):
    """ Dream 2, then Tuck one card randomly from your USED pile. """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for cycle_of_decay - MAIN 1")
            
            # Step 1: Dream 2
            def step2():
                # Step 2: Tuck 1 random from USED pile
                (ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers(ctx) else helpers.impact_x_card_types_from_state)(
                    ctx,
                    impactChoice="TUCK",
                    cardTypes=["HEROINE","ITEM","ACTION","EVENT","CHARM"],
                    fromStates=["USED"],
                    whichPlayer="self",
                    xNum=1,
                    isRandom=True,
                    on_complete=on_complete
                )
            
            (ai_effects_helpers.ai_dream if _should_use_ai_helpers(ctx) else helpers.dream)(
                ctx, xNum=2, on_complete=step2
            )
            return

    return

@register_effect(72) #TESTED
def glimpse_of_destiny(card, ctx, on_complete=None):
    """ Draw 1, Peak 1. """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for glimpse_of_destiny - MAIN 1")
            
            # Step 1: Draw 1
            def step2():
                # Step 2: Peak 1
                (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(
                    ctx, x=1, on_complete=on_complete)
            
            helpers.draw(ctx, amount=1, on_complete=step2)
            return

    return

@register_effect(73) #TESTED
def divine_vision(card, ctx, on_complete=None):
    """ Peak 3. Draw 2 cards. """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for divine_vision - MAIN 1")
            
            # Step 1: Peak 3
            def step2():
                # Step 2: Draw 2
                helpers.draw(ctx, amount=2, on_complete=on_complete)
            
            (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(
                ctx, x=3, on_complete=step2)
            return

    return

@register_effect(74) #TESTED
def forethought(card, ctx, on_complete=None):
    """Weave an Event to the Top of your Deck. 
        You may Tuck up to 1 Card from your USED pile."""
    
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState
    use_ai_helpers = _should_use_ai_helpers_for_card(ctx, card)
    question_helper = ai_effects_helpers.ai_custom_question_return_choice if use_ai_helpers else helpers.custom_question_return_choice
    tuck_helper = ai_effects_helpers.ai_tuck if use_ai_helpers else helpers.tuck

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Forethought - MAIN 1")

            # Ask tuck decision after the weave-to-top step resolves.
            def ask_tuck_decision():
                question_text = "Do you want to Tuck 1 card from your USED pile?"
                optionsList = ["Yes", "No"]

                def after_decision(choice):
                    if choice == "Yes":
                        tuck_helper(ctx, 1, "USED", on_complete=on_complete)
                    elif on_complete:
                        on_complete()

                question_helper(ctx, card, question_text, optionsList, on_complete=after_decision)

            # First, weave an Event and place it on top of deck.
            helpers.weave(ctx, xNum=1, yType="EVENT", Top=True, on_complete=ask_tuck_decision)

            return

    return

@register_effect(75) #TESTED
def ripple_in_time(card, ctx, on_complete=None):
    """ Draw 1, then shuffle 1 card from your hand into your deck. """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for ripple_in_time - MAIN 1")
            
            # Step 1: Draw 1
            def step2():
                # Step 2: Shuffle 1 card from Hand
                (ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers(ctx) else helpers.impact_x_card_types_from_state)(
                    ctx, impactChoice="SHUFFLE",
                    cardTypes=["HEROINE","ITEM","ACTION","EVENT","CHARM"],
                    fromStates=["HAND"],
                    whichPlayer="self",
                    xNum=1,
                    isRandom=False,
                    on_complete=on_complete)
            
            helpers.draw(ctx, amount=1, on_complete=step2)
            return

    return

@register_effect(76) #TESTED
def tidal_rethink(card, ctx, on_complete=None):
    """ Draw 3, Discard 2, Weave an Action. """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for tidal_rethink - MAIN 1")
            
            # Step 1: Draw 3
            def step2():
                # Step 2: Discard 2
                def step3():
                    # Step 3: Weave an Action
                    helpers.weave(ctx, xNum=1, yType="ACTION", on_complete=on_complete)
                
                (ai_effects_helpers.ai_discard if _should_use_ai_helpers(ctx) else helpers.discard)(
                    ctx, xNum=2, whichPlayer="self", isRandom=False, on_complete=step3)
            
            helpers.draw(ctx, amount=3, on_complete=step2)
            return

    return

@register_effect(77) #TESTED
def mental_cascade(card, ctx, on_complete=None):
    """2 Mana Blue Spell: Pluck 1 of 2. Pluck 1 of 3. Discard a card."""
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for mental_cascade - MAIN 1")
            
            # Step 1: Pluck 1 of 2
            def step2():
                # Step 2: Pluck 1 of 3
                def step3():
                    # Step 3: Discard 1
                    (ai_effects_helpers.ai_discard if _should_use_ai_helpers(ctx) else helpers.discard)(
                        ctx, xNum=1, whichPlayer="self", isRandom=False, on_complete=on_complete)
                
                (ai_effects_helpers.ai_pluck if _should_use_ai_helpers(ctx) else helpers.pluck)(
                    ctx, xNumToHand=1, yNumPluckedFromDeck=3, on_complete=step3)
            
            (ai_effects_helpers.ai_pluck if _should_use_ai_helpers(ctx) else helpers.pluck)(
                ctx, xNumToHand=1, yNumPluckedFromDeck=2, on_complete=step2)
            return

    return

@register_effect(78) #TESTED
def forage_the_wilds(card, ctx, on_complete=None):
    """ Gather 3. """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Gentle Revisions - MAIN 1")
            helpers.gather(ctx, 3, on_complete=on_complete)
            return

    return

@register_effect(79) #TESTED
def harvest_into_goods(card, ctx, on_complete=None):
    """ Gather 4, then Weave a Card. """
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for harvest_into_goods - MAIN 1")
            
            # Step 1: Gather 4
            def step2():
                # Step 2: Weave a Card
                helpers.weave(ctx, xNum=1, yType="ANY", on_complete=on_complete)
            
            helpers.gather(ctx, 4, on_complete=step2)
            return

    return

@register_effect(80) #TESTED (weave)
def natural_instincts(card, ctx, on_complete=None):
    """Weave an Item. If there are no Items left in your Deck, Draw 2. """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Gentle Revisions - MAIN 1")
            if helpers.weave(ctx, xNum=1,yType="ITEM"):
                #we got true back, we should not draw. just call on_complete.
                if (on_complete):
                    on_complete()
            else:
                #we got a false back! Draw 4 and call on_complete
                helpers.draw(ctx, 2, on_complete=on_complete)
            return

    return

@register_effect(81) #TESTED (impact)
def elegant_misdirection(card, ctx, on_complete=None):
    """ Your Opponent reveals their hand. You choose a card. They Flip that card. 
        (Put it on the top of their Deck)."""
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState
    impact_helper = ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers_for_card(ctx, card) else helpers.impact_x_card_types_from_state

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Gentle Revisions - MAIN 1")
            impact_helper(
                ctx,
                impactChoice="FLIP",
                cardTypes=["ITEM", "HEROINE", "ACTION","EVENT","CHARM"],
                fromStates=["HAND"],
                whichPlayer="opponent",
                xNum=1,
                isRandom=False,
                on_complete=on_complete
            )
            return

    return

@register_effect(82) #TESTED (impact)
def sinister_allure(card, ctx, on_complete=None):
    """ Shuffle 1 non-Heroine card chosen randomly from opponent’s hand into their deck. """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for sinister_allure - MAIN 1")
            helpers.impact_x_card_types_from_state(
                ctx,
                impactChoice="SHUFFLE",
                cardTypes=["ITEM","ACTION","EVENT","CHARM"],
                fromStates=["HAND"],
                whichPlayer="opponent",
                xNum=1,
                isRandom=True,
                on_complete=on_complete
            )
            return

    return

@register_effect(83) #TESTED (question)
def harvested_plans(card, ctx, on_complete=None):
    """ Gain 1 Mana of any color. Weave an Item or Heroine. """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState
    question_helper = ai_effects_helpers.ai_custom_question_return_choice if _should_use_ai_helpers_for_card(ctx, card) else helpers.custom_question_return_choice

    _text = "Choose a Color of Mana to Add to your Total Pool."
    _options=["WHITE","BLACK","PINK","BLUE","GREEN","YELLOW"]

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Gentle Revisions - MAIN 1")

            #We may want to instead do helpers.iterate_through_effects here... but lets test it.. Seemd to work.
            def after_decision(choice):
                def after_mana():
                    helpers.weave(ctx, xNum=1,yType=["ITEM","HEROINE"], on_complete=on_complete)
                helpers.add_mana(ctx, value=1, color=choice, on_complete=after_mana)

            question_helper(ctx, card, _text, _options, on_complete=after_decision)
            
            return

    return

@register_effect(84) #TESTED (impact)
def results_of_desire(card, ctx, on_complete=None):
    """ Shuffle 2 cards chosen randomly from opponent’s hand into their deck. 
    They draw 1 card. """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for Results of Desire - MAIN 1")
            #call draw with the op_draw flag set to True after the Shuffle 2 randomly
            def _on_shuffle():
                helpers.draw(ctx, 1, op_draw=True, on_complete=on_complete) #EXAMPLE OP Draw

            helpers.impact_x_card_types_from_state(
                ctx,
                impactChoice="SHUFFLE",
                cardTypes=["HEROINE","ITEM","ACTION","EVENT","CHARM"],
                fromStates=["HAND"], #ensure this is a List
                whichPlayer="opponent",
                xNum=2,
                isRandom=True,
                on_complete=_on_shuffle
            )
            return

    return

@register_effect(85) #TESTED
def rootbound_shadows(card, ctx, on_complete=None):
    """ Gather 3, then Discard 1. Recall 6.
    (Return an Event with cost 6 of less from your Used Pile to the Field)."""
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for rootbound_shadows - MAIN 1")
            
            # Step 1: Gather 3
            def step2():
                # Step 2: Discard 1
                def step3():
                    # Step 3: Recall 6
                    helpers.recall(ctx, max_cost=6, on_complete=on_complete)
                
                (ai_effects_helpers.ai_discard if _should_use_ai_helpers(ctx) else helpers.discard)(
                    ctx, xNum=1, whichPlayer="self", isRandom=False, on_complete=step3)
            
            helpers.gather(ctx, 3, on_complete=step2)
            return

    return

@register_effect(86) #TESTED (reveal, question, impact)
def judgment_of_the_mind(card, ctx, on_complete=None):

    """ Look at your opponent’s hand. 
        You may choose up to 1 non-Heroine card. 
        The opponent shuffles the chosen card into their deck.
        If you don't choose a card, Draw 2"""
    
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState
    # This effect's choices belong to the card controller (caster),
    # so AI-helper routing follows card owner, not turn owner.
    caster_is_ai = _should_use_ai_helpers_for_card(ctx, card)
    reveal_helper = (
        ai_effects_helpers.ai_reveal_zone_with_decision
        if caster_is_ai else helpers.reveal_zone_with_decision
    )
    impact_helper = ai_effects_helpers.ai_impact_x_card_types_from_state if caster_is_ai else helpers.impact_x_card_types_from_state

    twoChoices = ["OP Shuffles In","Draw 2 cards"]
    questionTxt = "Judgment of the Mind effect: \nWould you like to make the opponent shuffle in a non-Heroine card from their hand, or Draw 2 cards?"

    def _onDecision(choice):
        match choice:
            case "OP Shuffles In":
                impact_helper(ctx,
                              impactChoice="SHUFFLE",
                              cardTypes=["ITEM","ACTION","EVENT","CHARM"],
                              fromStates=["HAND"],
                              whichPlayer="opponent",
                              xNum=1,
                              isRandom=False,
                              on_complete=on_complete
                              )
            case "Draw 2 cards":
                helpers.draw(ctx, 
                                2, 
                                on_complete=on_complete
                                )

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for judgment_of_the_mind - MAIN 1")
            #EXAMPLE of REVEAL_ZONE_WITH_DECISION
            reveal_helper(ctx,
                          zone="HAND",
                          questionText=questionTxt,
                          optionList=twoChoices,
                          on_complete=_onDecision
                          )

            return

    return

@register_effect(87) #TESTED
def natures_flow(card, ctx, on_complete=None):
    """ Draw 2. Shuffle your opponent’s Used Pile into their Deck."""
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for natures_flow - MAIN 1")
            
            # Step 1: Draw 2
            def step2():
                # Step 2: Shuffle opponent's USED pile into their deck
                helpers.shuffle_in_used_pile(ctx, whichPlayer="opponent", on_complete=on_complete)
            
            helpers.draw(ctx, amount=2, on_complete=step2)
            return

    return

@register_effect(88) #TESTED
def suppressed_insights(card, ctx, on_complete=None):
    """ Look at your opponents hand, then your opponent shuffles a card of their choice from their hand into their deck.
    Weave a Non-Heroine card.
    """
    gamestate = ctx.CurrentGameState
    
    # Determine AI helpers based on who is acting
    reveal_helper = ai_effects_helpers.ai_reveal_zone_with_decision if _should_use_ai_helpers_for_card(ctx, card) else helpers.reveal_zone_with_decision
    
    # Opponent's choice step - route based on opponent being AI
    _mode = getattr(ctx, "game_mode", "human")
    opponent_chooser_is_ai = (
        _mode == "sim" or 
        (_mode == "ai" and getattr(ctx.get_inactive_player(), "name", "") == "OP")
    )
    if opponent_chooser_is_ai:
        impact_helper = ai_effects_helpers.ai_impact_x_card_types_from_state
    else:
        # The AI dispatcher swaps helpers.* to ai_* while the OP bot plays.
        # Use the unswapped helper so the human opponent gets the modal.
        from ai_dispatcher import normal_helper
        impact_helper = normal_helper("impact_x_card_types_from_state")

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for suppressed_insights - MAIN 1")
            
            # Step 1: Reveal opponent's hand
            resolution = {"decision_id": None, "selected_cards": []}

            def remember_resolution(decision_id, selected_cards):
                resolution["decision_id"] = decision_id
                resolution["selected_cards"] = list(selected_cards or [])

            def finish_card_88():
                # Send the targeted state only after the complete Card 88 chain
                # (including Weave) has finished mutating the authoritative deck.
                _send = getattr(helpers, "_send_remote_decision_resolution", None)
                if callable(_send) and resolution["decision_id"]:
                    _send(
                        ctx,
                        resolution["decision_id"],
                        ctx.get_inactive_player(),
                        resolution["selected_cards"],
                        "SHUFFLE",
                    )
                if on_complete:
                    on_complete()

            def step2():
                # Step 2: Opponent shuffles a card from their hand
                impact_helper(
                    ctx, impactChoice="SHUFFLE",
                    cardTypes=["ITEM","ACTION","EVENT","HEROINE","CHARM"],
                    fromStates=["HAND"],
                    whichPlayer="opponent",
                    xNum=1,
                    isRandom=False,
                    decision_player="opponent",
                    target_player=ctx.get_inactive_player(),
                    question="Choose a card to shuffle into your Deck.",
                    on_remote_resolution=remember_resolution,
                    on_complete=step3
                )
            
            # Step 3: Weave a Non-Heroine card
            def step3():
                helpers.weave(ctx, xNum=1, yType=["ITEM","ACTION","EVENT"], on_complete=finish_card_88)
            
            reveal_helper(ctx, zone="HAND", questionText="Suppressed Insights effect: Look at your opponents Hand.", optionList=["OK"], on_complete=step2)
            return

    return

@register_effect(89)#TESTED (branching decisions)
def petal_bloom_ceremony(card, ctx, on_complete=None):
    """ Reveal the Bottom Card of your Deck. 
        If it is an Event or Heroine, you may put it on the Field.
        If you do not reveal an Event or Heroine, or do not put it on the Field, 
        you may choose to Draw the revealed card.
        """
    
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    if _should_use_ai_helpers_for_card(ctx, card):
        debug("[DEBUG] Activating effect for petal_bloom_ceremony - AI path")
        ai_effects_helpers.ai_petal_bloom_ceremony(ctx, on_complete=on_complete)
        return

    oneChoice = ["OK"]
    questionTxt = "Petal Bloom Ceremony effect: \nThis is the Bottom Card of your Deck."

    gotTheCard = None #gets the object during _onDecisionOne

    def _onDecisionTwo(choice):
        match choice:
            case "FIELD":
                ctx.play_from_zone_without_cost(gotTheCard,"DECK")
                if on_complete:
                    on_complete()
                return
            case "DRAW":
                helpers.draw_from_bottom(ctx,1,on_complete=on_complete)
                return
            case "BOTTOM":
                if on_complete:
                    on_complete()
                return
        return

    def _onDecisionOne(returnedCard):
        #every choice is OK
        nonlocal gotTheCard
        gotTheCard = returnedCard
        #so we've got the Card now, lets check if it's a Event or Heroine...
        if returnedCard.card_type.value == "EVENT" or returnedCard.card_type.value == "HEROINE":
            #if it is, we want to ask whether they want to a) put it on field b) draw it c) leave it on bot.
            helpers.custom_question_return_choice(ctx,
                                                  card=returnedCard,
                                                  question_text=f"You've revealed a {returnedCard.card_type.value}! Put it on the Field, Draw it, or keep it on the Bottom?", optionsList=["FIELD","DRAW","BOTTOM"],on_complete=_onDecisionTwo)            
        #if it isn't an EVENT or HEROINE, they can a) Draw or B) Leave it on Bot.
        else:  
            helpers.custom_question_return_choice(ctx,
                                                  card=returnedCard,
                                                  question_text=f"You've revealed a {returnedCard.card_type.value}! Draw it, or keep it on the Bottom?", optionsList=["DRAW","BOTTOM"],on_complete=_onDecisionTwo)
        return

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for petal_bloom_ceremony - MAIN 1")
            #EXAMPLE of REVEAL_ZONE_WITH_DECISION
            helpers.reveal_zone_with_decision(ctx,          
                                            zone="DECK",
                                            questionText=questionTxt,
                                            optionList=oneChoice,
                                            bot_card=True,
                                            on_complete=_onDecisionOne
                                            )

            return

    return

@register_effect(90)#TESTED (count num of heroines for weave effect)
def twilight_reversal(card, ctx, on_complete=None):
    """ Weave an Event. 
        Repeat this for each Heroine you control with a Black Mana symbol.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    numberOfWeaves = 0

    def _secondaryWeaves():
        nonlocal numberOfWeaves

        #calculate the number of additional weaves to perform.
        fieldHeroines = ctx.get_active_player().deck.get_all_card_type_from_state(CardType.HEROINE,CurrentState.FIELD)

        if len(fieldHeroines) == 0:
            if (on_complete):
                on_complete() #shortcut out if there are no more weaves.

        elif len(fieldHeroines) > 0:
            for h in fieldHeroines:
                if h.black_cost > 0:
                    numberOfWeaves += 1
        #otherwise, count then number of black heroines

        if numberOfWeaves > 0:
            #we do a number of weaves!
            match numberOfWeaves:
                case 1:
                    helpers.weave(ctx, xNum=1, yType="EVENT", on_complete=on_complete)
                case 2:
                    helpers.weave(ctx, xNum=1, yType="EVENT")
                    helpers.weave(ctx, xNum=1, yType="EVENT", on_complete=on_complete)
                case 3:
                    helpers.weave(ctx, xNum=1, yType="EVENT")
                    helpers.weave(ctx, xNum=1, yType="EVENT")
                    helpers.weave(ctx, xNum=1, yType="EVENT", on_complete=on_complete)
                case 4:
                    helpers.weave(ctx, xNum=1, yType="EVENT")
                    helpers.weave(ctx, xNum=1, yType="EVENT")
                    helpers.weave(ctx, xNum=1, yType="EVENT")
                    helpers.weave(ctx, xNum=1, yType="EVENT", on_complete=on_complete)
        else:
            if (on_complete):
                on_complete() #shortcut out if there are no black heroines

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for twilight_reversal - MAIN 1")
            helpers.weave(ctx, xNum=1, yType="EVENT", on_complete=_secondaryWeaves)
            return

    return

@register_effect(91)#TESTED (impact remove field event)
def ruin_the_moment(card, ctx, on_complete=None):
    """ Remove an Event from the Field and send it to the Used Pile. """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState
    impact_helper = ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers_for_card(ctx, card) else helpers.impact_x_card_types_from_state

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for ruin_the_moment - MAIN 1")
            impact_helper(ctx,
                          impactChoice="DESTROY",
                          cardTypes=["EVENT"],
                          fromStates=["FIELD"],
                          whichPlayer="both",
                          xNum=1,
                          isRandom=False,
                          on_complete=on_complete)
            return

    return

@register_effect(92)#TESTED (impact into weave with card owner)
def forest_escapade(card, ctx, on_complete=None):
    """ Remove an Event from the Field and send it to the Used Pile.
        It's owner Weaves an Item.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState
    impact_helper = ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers_for_card(ctx, card) else helpers.impact_x_card_types_from_state

    def _uponRemoval(cardList):

        if len(cardList) == 0: #shortcut out with no weave.
            if(on_complete):
                on_complete()
        elif len(cardList) > 0:
            # Guard: card owner may be None in edge cases
            destroyed_card = cardList[0]
            destroyed_owner = getattr(destroyed_card, 'owner', None)
            caster_owner = getattr(card, 'owner', None)
            
            # Determine if the weave should be for the opponent
            weave_for_op = (destroyed_owner is not None 
                           and caster_owner is not None 
                           and destroyed_owner != caster_owner)
            
            try:
                if weave_for_op:
                    helpers.weave(ctx, xNum=1, yType="ITEM", OP=True, on_complete=on_complete)
                else:
                    helpers.weave(ctx, xNum=1, yType="ITEM", on_complete=on_complete)
            except Exception as e:
                debug(f"[DEBUG] Forest Escapade weave failed: {e}")
                if on_complete:
                    on_complete()
        return
    
    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for forest_escapade - MAIN 1")
            #call impact
            impact_helper(ctx,
                          impactChoice="DESTROY",
                          cardTypes=["EVENT"],
                          fromStates=["FIELD"],
                          whichPlayer="both",
                          isRandom=False,
                          return_cards=True, #toggle this to true to get the cards back
                          on_complete=_uponRemoval)
            return

    return

@register_effect(93) #TESTED gain control
def shadow_usurpation(card, ctx, on_complete=None):
    """ Gain control of an Event on the Field.
        It enters as though you cast it from your Hand, and now belongs to your Deck.
    """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState
    control_helper = ai_effects_helpers.ai_gain_control_of_x_type_from_state_and_play if _should_use_ai_helpers_for_card(ctx, card) else helpers.gain_control_of_x_type_from_state_and_play

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for shadow_usurpation - MAIN 1")
            control_helper(ctx,
                           card_type="EVENT",
                           from_state="FIELD",
                           outcome_state="FIELD",
                           xNum=1,
                           on_complete=on_complete)
            return

    return

@register_effect(94) #TESTED repeat next effect
def enduring_harmony(card, ctx, on_complete=None):
    """ The next time a triggered event occurs at the start or end of your turn, it triggers twice."""
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for enduring_harmony - MAIN 1")
            card.owner.repeat_factor += 1
            ctx.notification_manager.show(      
                "center", 
                f"Repeat Factor is now {card.owner.repeat_factor}!" 
            )
            if (on_complete):
                on_complete()
            return

    return

@register_effect(95) #TESTED impact FLIP event
def graceful_interruption(card, ctx, on_complete=None):
    """ Flip up to one Event on the Field. (Put it on top of it's owners Deck). """
    #Check the game context for which part of the turn we're in...
    gamestate = ctx.CurrentGameState
    impact_helper = ai_effects_helpers.ai_impact_x_card_types_from_state if _should_use_ai_helpers_for_card(ctx, card) else helpers.impact_x_card_types_from_state

    match gamestate:
        case InGameState.MAIN_ONE | InGameState.MAIN_TWO | InGameState.COUNTER_OP:
            debug("[DEBUG] Activating effect for graceful_interruption - MAIN 1")
            impact_helper(ctx,
                          impactChoice="FLIP",
                          cardTypes=["EVENT"],
                          fromStates=["FIELD"],
                          whichPlayer="both",
                          xNum=1,
                          isRandom=False,
                          on_complete=on_complete)
            return

    return