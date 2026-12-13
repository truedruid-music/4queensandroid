from debug_log import debug
from ingame_context import *  # or wherever your context lives
from ingame_effects import * # gives us the modal helper
from kivy.clock import Clock
from PastelColors import PastelColorRGBA


def find_card_by_id(ctx, card_id):
    """
    Searches both players' decks for the card with the given card_id.

    Parameters:
        ctx (GameContext): The game context containing references to both players and their decks.
        card_id (str): The unique identifier of the card to search for.

    Returns:
        Card: The card object if found, or None if no card with the given ID exists in either deck.
    """
    # Check the current player's deck
    for card in ctx.get_active_player().deck.cards:
        if card.card_ingame_identifier == card_id:
            debug(f"[DEBUG] Found card in current player's deck: {card.name} (ID: {card_id})")
            return card

    # Check the opposing player's deck
    for card in ctx.opposing_player.deck.cards:
        if card.card_ingame_identifier == card_id:
            debug(f"[DEBUG] Found card in opposing player's deck: {card.name} (ID: {card_id})")
            return card

    debug(f"[DEBUG] Card with ID {card_id} not found in either player's deck.")
    return None

def draw(ctx, amount, **kwargs):
    """
    Function to draw *amount* cards from the current players deck.
    Params:
        ctx (GameContext): The game context containing references to both players and their decks.
        amount (int): The number of cards to draw.
    """
    #We're gonna make a kwarg for the OP to draw.
    isOP = kwargs.get("op_draw", False)

    if not isOP:
        debug(f"[DEBUG] DRAW EFFECT. Drawing {amount} card(s)!")
        cards = ctx.get_active_player().deck.draw_x_cards(int(amount))
        for icard in cards:
            ctx.notify_card_draw(icard)  # Notify listeners
    elif isOP:
        debug(f"[DEBUG] DRAW EFFECT. OP Drawing {amount} card(s)!")
        ctx.get_inactive_player().deck.draw_x_cards(int(amount))

    #check for the on_complete parameter... if there is one, call it at the end!
    on_complete = kwargs.get("on_complete", None)
    if (on_complete):
        on_complete()
    return True

def draw_from_bottom(ctx, amount, **kwargs):
    """
    Function to draw *amount* cards from the bottom of the deck of the current player.
    Parameters:
        ctx (GameContext): The game context containing references to both players and their decks.
        amount (int): The number of cards to draw.
    """
    debug(f"[DEBUG] DRAW EFFECT. Drawing {amount} card(s)!")
    cards = ctx.get_active_player().deck.draw_x_cards_from_bottom(int(amount))
    for icard in cards:
        ctx.notify_card_draw(icard)  # Notify listeners DONT FORGET TO NOTIFY LISTENERS FOR CARD DRAW!!

    #check for the on_complete parameter... if there is one, call it at the end!
    on_complete = kwargs.get("on_complete", None)
    if (on_complete):
        on_complete()
    return True

def discard(ctx, xNum, whichPlayer="self", isRandom=False, **kwargs):
    """
    Player Choice and Random Discard helper.
    *Does not support the Opponents Choice.*

    Parameters:
      - ctx : game context
      - xNum : number of cards to discard
      - whichPlayer : target player (player object, "self", or "opponent")
      - isRandom : if True, perform random discard using deck.randomly_discard_x_cards(x)
      - kwargs: optional callbacks:
          * on_complete: callable() called after discard finishes
          * on_cancel: callable() called if player cancels modal (when applicable)
    """
    debug(f"[DEBUG] DISCARD EFFECT - xNum={xNum}, whichPlayer={whichPlayer}, isRandom={isRandom}")

    # Resolve target player object
    def _resolve_player(ref):
        if ref == "self":
            return ctx.get_active_player()
        if ref == "opponent":
            return ctx.get_opponent() if hasattr(ctx, "get_opponent") else ctx.other_player
        # assume a player object was passed
        return ref

    target_player = _resolve_player(whichPlayer) #this makes it a player object
    if target_player is None:
        debug("[DEBUG] discard: could not resolve target player")
        on_error = kwargs.get("on_error", None)
        if on_error:
            on_error(Exception("Target player not found"))
        return

    # Guard: non-positive xNum -> nothing to do
    if xNum <= 0:
        debug("[DEBUG] discard: xNum <= 0, nothing to discard")
        on_complete = kwargs.get("on_complete", None)
        if on_complete:
            on_complete()
        return

    # Get hand cards for the target player
    hand_cards = target_player.deck.get_cards_in_state(CurrentState.HAND)
    hand_count = len(hand_cards)
    debug(f"[DEBUG] DISCARD EFFECT - Target hand size: {hand_count}")

    # If random discard requested, use deck helper
    if isRandom:
        # If xNum >= hand_count, let deck handle it or call discard_specific for all
        try:
            # deck method should handle bounds internally
            target_player.deck.randomly_discard_x_cards(xNum)
            debug(f"[DEBUG] Randomly discarded {xNum} cards from target player's hand")
        except Exception as e:
            debug(f"[DEBUG] Random discard failed: {e}")

            #Show error.
            ctx.notification_manager.show(      
                "hand", 
                f"Random discard failed: {e}"
            )

        on_complete = kwargs.get("on_complete", None)
        if on_complete:
            on_complete()
        return

    # Non-random: if xNum >= hand_count, discard all without modal
    if xNum >= hand_count:
        if hand_count == 0:
            debug("[DEBUG] discard: target hand empty, nothing to discard")
            on_complete = kwargs.get("on_complete", None)
            if on_complete:
                on_complete()
            return

        try:
            # discard_specific_cards expects a list of card objects
            target_player.deck.discard_specific_cards(list(hand_cards))
            debug(f"[DEBUG] Discarded all {hand_count} cards from target player's hand")
        except Exception as e:
            debug(f"[DEBUG] discard_specific_cards failed: {e}")

            ctx.notification_manager.show(      
                "center", 
                f"Discard failed: {e}" 
            )

        on_complete = kwargs.get("on_complete", None)
        if on_complete:
            on_complete()
        return

    # Otherwise: prompt the player to pick xNum cards from their hand
    # Build a callback for the modal
    def _modal_callback(selected_cards):
        try:
            if not selected_cards:
                # Player confirmed with zero selection (shouldn't happen if modal enforces count)
                debug("[DEBUG] discard modal returned no cards")
                on_cancel = kwargs.get("on_cancel", None)
                if on_cancel:
                    on_cancel()
                return

            # Use deck helper to discard the selected cards
            try:
                target_player.deck.discard_specific_cards(selected_cards)
                debug(f"[DEBUG] Discarded selected cards: {[c.name for c in selected_cards]}")
            except Exception as e:
                debug(f"[DEBUG] discard_specific_cards failed in callback: {e}")

                ctx.notification_manager.show(      
                    "center", 
                    f"Discard failed: {e}",
                    card_list=selected_cards
                )

            # call on_complete if provided
            on_complete = kwargs.get("on_complete", None)
            if on_complete:
                on_complete()

        except Exception as ex:
            debug(f"[DEBUG] Exception in discard modal callback: {ex}")
            on_error = kwargs.get("on_error", None)
            if on_error:
                on_error(ex)

    # Dismiss handler
    def _on_dismiss():
        debug("[DEBUG] Discard modal dismissed by player")
        on_cancel = kwargs.get("on_cancel", None)
        if on_cancel:
            on_cancel()

    # Open the modal for the target player to choose cards
    # If the target is not the current player, you may want to force a reveal or different UI flow.
    # Here we assume the modal system handles showing the modal to the correct player.
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=hand_cards,
        num_cards=xNum,
        title=f"Discard {xNum} card{'s' if xNum != 1 else ''}.",
        callback=_modal_callback,
        dismissal_callback=_on_dismiss,
        owner_reference=ctx.get_active_player() #to display ownership of cards
    )

def reveal_zone_with_decision(ctx, zone, questionText, optionList, **kwargs):
    """ This function will show a modal with the current contents of the opponents hand. It will ask the player the questionText, with the OptionList as selectable buttons. It will return the chosen Option as a String.
    
    Parameters:
    questionText = String with the question to ask the player.
    optionList = List of strings with text for the option buttons.
    """

    #zone is probably a string, lets make it a CurrentState object
    if isinstance(zone, str):
        zone = CurrentState[zone.upper()]

    #lets get all the cards in the op's zone 
    # Get all cards in the zone
    card_hands = ctx.get_inactive_player().deck.get_cards_in_state(zone)

    is_top = kwargs.get("top_card", False)
    is_bot = kwargs.get("bot_card", False)

    #TODO for card 84
    # Handle bottom-card reveal
    if is_bot:
        if card_hands:
            card_hands = ctx.get_active_player().deck.get_cards_in_state(zone)
            card_hands = [card_hands[-1]]   # keep as a list
        else:
            card_hands = []

    # Handle top-card reveal
    elif is_top:
        if card_hands:
            card_hands = ctx.get_active_player().deck.get_cards_in_state(zone)
            card_hands = [card_hands[0]]    # keep as a list
        else:
            card_hands = []
 
    #heres the callback
    def _weBack(choice):
        if not is_top and not is_bot:
            on_complete = kwargs.get("on_complete", None)
            if (on_complete):
                if len(optionList) > 1:
                    on_complete(choice)
                else:
                    on_complete()
        else: #either is_top or is_bot is true
            on_complete = kwargs.get("on_complete", None)
            if (on_complete):
                on_complete(card_hands[0])
            #if is_top or is_bot, we return the card itself, rather than the choice

    #we're going to use the show_card_list_with_question to accomplish this.
    ctx.modals.show_card_list_with_question(
        message=questionText,
        card_list=card_hands,
        options=optionList,
        callback=_weBack
    )
#end reveal_zone_with_decision

def impact_x_card_types_from_state(
    ctx,
    impactChoice,
    cardTypes,
    fromStates,
    whichPlayer="both",
    xNum=1,
    isRandom=False,
    **kwargs
):
    """
    Universal card impact helper.

    Parameters:
      - impactChoice : STRING one of ["DESTROY", "SHUFFLE", "FLIP", "TUCK"]
      - cardTypes : LIST of CardType enums OR LIST of strings
      - fromStates : LIST of CurrentState enums OR LIST of strings
      - whichPlayer : STRING "self", "opponent", "both", or Player object
      - xNum : INT number of cards to affect
      - isRandom : BOOL if True, pick xNum random cards; else modal selection
      - kwargs:
          * on_complete()
          * on_cancel()
          * on_error(exception)
          * return_cards: Set this to true if you want the card object(s) to be returned as a list
    """

    debug(f"[DEBUG] IMPACT EFFECT - impactChoice={impactChoice}, cardTypes={cardTypes}, fromStates={fromStates}, whichPlayer={whichPlayer}, xNum={xNum}, isRandom={isRandom}")

    doWeReturn = kwargs.get("return_cards", False)

    # --- Normalize cardTypes ---
    def _parse_card_types(cts):
        parsed = []
        for ct in cts:
            if isinstance(ct, CardType):
                parsed.append(ct)
            else:
                parsed.append(CardType[ct.upper()])
        return parsed

    # --- Normalize states ---
    def _parse_states(sts):
        parsed = []
        for st in sts:
            if isinstance(st, CurrentState):
                parsed.append(st)
            else:
                parsed.append(CurrentState[st.upper()])
        return parsed

    parsed_types = _parse_card_types(cardTypes)
    parsed_states = _parse_states(fromStates)

    # --- Resolve target players ---
    def _resolve_players(ref):
        if ref == "self":
            return [ctx.get_active_player()]
        if ref == "opponent":
            return [ctx.get_inactive_player()]
        if ref == "both":
            return [ctx.get_active_player(), ctx.get_inactive_player()]
        return [ref]  # assume Player object

    target_players = _resolve_players(whichPlayer)

    # --- Gather matching cards ---
    matching_cards = []

    for player in target_players:
        for state in parsed_states:
            cards_in_state = player.deck.get_cards_in_state(state)
            for card in cards_in_state:
                if card.card_type in parsed_types:
                    matching_cards.append(card)

    debug(f"[DEBUG] Matching cards: {[c.name for c in matching_cards]}")

    # --- No matches: popup + on_complete ---
    if not matching_cards:
        debug("[DEBUG] No matching cards found")

        ctx.notification_manager.show(      
            "center", 
            f"No valid cards found for this effect.",
        )

        on_complete = kwargs.get("on_complete", None)
        if on_complete:
            on_complete()
        return

    # --- Impact executor ---
    def _apply_impact(card):
        try:
            if impactChoice == "DESTROY":
                card.owner.deck.move_cards_to_state(card, CurrentState.USED)

                ctx.notification_manager.show(      
                    "used", 
                    f"{card.name} Sent to USED Pile.",
                    card_list=card
                )

                debug(f"[DEBUG] Destroyed {card.name} (to USED)")

            elif impactChoice == "SHUFFLE":
                card.owner.deck.shuffle_x_into_deck([card], toShuffle=False)

                ctx.notification_manager.show(      
                    "deck", 
                    f"{card.name} Shuffled in to DECK.",
                    card_list=card
                )

                debug(f"[DEBUG] Shuffled {card.name} into deck")

            elif impactChoice == "FLIP":
                card.owner.deck.add_cards_to_top([card])

                ctx.notification_manager.show(      
                    "deck", 
                    f"{card.name} Put on Top of DECK.",
                    card_list=card
                )

                debug(f"[DEBUG] Flipped {card.name} to top of deck")

            elif impactChoice == "TUCK":
                card.owner.deck.add_cards_to_bottom([card])

                ctx.notification_manager.show(      
                    "deck", 
                    f"{card.name} Sent to Bottom of DECK.",
                    card_list=card
                )

                debug(f"[DEBUG] Tucked {card.name} to bottom of deck")

            else:
                raise Exception(f"Unknown impactChoice: {impactChoice}")

        except Exception as e:
            debug(f"[DEBUG] Impact failed on {card.name}: {e}")
            on_error = kwargs.get("on_error", None)
            if on_error:
                on_error(e)

    # --- Random selection path ---
    if isRandom:
        import random
        chosen = random.sample(matching_cards, min(xNum, len(matching_cards)))
        debug(f"[DEBUG] Randomly selected: {[c.name for c in chosen]}")

        for card in chosen:
            _apply_impact(card)

        on_complete = kwargs.get("on_complete", None)
        if on_complete:
            if not doWeReturn:
                    on_complete()
            else:
                on_complete(chosen)

        if doWeReturn: #handle returning the cards
            return chosen
        
        return

    # --- Modal selection path ---
    def _modal_callback(selected_cards):
        try:
            if not selected_cards:
                debug("[DEBUG] Modal returned no selection")
                on_cancel = kwargs.get("on_cancel", None)
                if on_cancel:
                    on_cancel()
                return

            debug(f"[DEBUG] Modal selected: {[c.name for c in selected_cards]}")

            for card in selected_cards:
                _apply_impact(card)

            on_complete = kwargs.get("on_complete", None)
            if on_complete:
                if not doWeReturn:
                    on_complete()
                else:
                    on_complete(selected_cards)
            
            if doWeReturn: #handle returning the cards
                return selected_cards

        except Exception as ex:
            debug(f"[DEBUG] Exception in modal callback: {ex}")
            on_error = kwargs.get("on_error", None)
            if on_error:
                on_error(ex)

    def _on_dismiss():
        debug("[DEBUG] Modal dismissed")
        on_cancel = kwargs.get("on_cancel", None)
        if on_cancel:
            on_cancel()

    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=matching_cards,
        num_cards=xNum,
        title=f"Select {xNum} card(s) to {impactChoice}",
        callback=_modal_callback,
        dismissal_callback=_on_dismiss,
        owner_reference=ctx.get_active_player() #to display ownership of cards
    )

def add_mana(ctx, value, color, **kwargs):
    """Function to add mana to the current player's total mana pool.
        Parameters:
        ctx (GameContext): The game context containing references to both players and their decks.
        value (int): The amount of mana to add.
        color (str): The color of mana to add.
    """
    debug(f"[DEBUG] ADD MANA EFFECT. Adding {value} of {color} mana!")
    ctx.get_active_player().adjust_total_mana(color, int(value))

    #check for the on_complete parameter... if there is one, call it at the end!
    on_complete = kwargs.get("on_complete", None)
    if (on_complete):
        on_complete()
    return True

def choose_or_mana(ctx, value, colorOne, colorTwo, **kwargs):
    #Lets open a Modal to ask the player between the two colors.
    """ Function that pops up a Modal with a choice between two colors of mana to add.
    Parameters:
        ctx (GameContext): The game context containing references to both players and their decks.
        value (int): The amount of mana to add.
        colorOne (str): The first color option for mana.
        colorTwo (str): The second color option for mana.
    Prompts the player with a modal asking if they want to add X or Y mana
    If the player chooses "X," it will add Value X mana to their mana pool
    If the player chooses "Y," it will add Value Y mana to their mana pool

    Returns:
        bool: True if the choice was successful, False otherwise.
    """
    debug(f"[DEBUG] choose_or_mana called: Choosing between {value} {colorOne} or {colorTwo} mana.")

    # Callback to handle the player's choice
    def on_choice(choice):

        debug(f"[DEBUG] Player chose: {choice}")
        ctx.get_active_player().adjust_total_mana(choice, value)

        #check for the on_complete parameter... if there is one, call it at the end!
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete()

    #use a shared instance of Modal_Helper to show the player the options.
    ctx.modals.prompt_modal_choice(
        message=f"{colorOne} or {colorTwo} mana?",
        options=[str(colorOne), str(colorTwo)],
        callback=on_choice
    )

def choose_any_mana(ctx, pCard, amount, isTemp,
                    options=["WHITE","BLACK","BLUE","GREEN","PINK"],
                    **kwargs):
    """
    FOR CHARMS. Adds mana after the player chooses a color.
    If only one option exists, skip the modal entirely.
    Always calls on_complete if provided.
    """

    on_complete = kwargs.get("on_complete")

    def _callback(c):  # c is a string color
        if isTemp:
            ctx.get_active_player().add_temporary_mana_to_pool(c, amount)
        else:
            ctx.get_active_player().adjust_total_mana(c, amount)

        # ensure on_complete fires after the callback
        if on_complete:
            on_complete()

    # --- SHORT CIRCUIT: only one option ---
    if len(options) == 1:
        chosen = options[0]
        _callback(chosen)  # this will also call on_complete
        return True

    # --- Otherwise show modal ---
    text = ("Temporarily Add Which Color of Mana for this Turn?"
            if isTemp else
            "Add Which Color of Mana?")

    custom_question_return_choice(
        ctx,
        card=pCard,
        question_text=text,
        optionsList=options,
        on_complete=_callback
    )

    # Modal path: _callback will fire later and call on_complete
    return True

def reduce_next_cost(ctx, role, value, **kwargs):
    """Function to reduce the next cost of a card of a specific role for the current player.
        Parameters:
        ctx (GameContext): The game context containing references to both players and their decks.
        role (str): The role of the card whose cost is to be reduced.
        value (int): The amount by which to reduce the cost.
    """
    debug(f"[DEBUG] REDUCE MANA EFFECT. Reducing the next cost for {role} by {value}")
    ctx.get_active_player().reduce_next_cost(role, int(value))

    #check for the on_complete parameter... if there is one, call it at the end!
    on_complete = kwargs.get("on_complete", None)
    if (on_complete):
        on_complete()

    return True

def move_cards_to_bottom(ctx, cards, message):
    """Moves cards to the bottom of the deck and shows a popup with the list of cards."""

    ctx.notification_manager.show(      
        "deck", 
        message=message,
        card_list=cards
    )

    ctx.get_active_player().deck.add_cards_to_bottom(cards)

def gather(ctx, value, **kwargs):
    """
    Look at the top `value` cards, let the player optionally pick an ITEM,
    then in one place (on_dismiss) move leftovers and call on_complete.
    """

    # Extract the optional callback
    on_complete = kwargs.get("on_complete")

    # 1) Clamp `value` to deck size
    deck = ctx.get_active_player().deck
    deck_cards = deck.get_cards_in_state(CurrentState.DECK)
    if value > len(deck_cards):
        value = len(deck_cards)

    # 2) Peek at the top `value` cards
    top_cards = deck.look_at_top_x(value)
    item_cards = [c for c in top_cards if c.card_type == CardType.ITEM]

    # 3) If no ITEM cards, send everything to bottom, finish immediately
    if not item_cards:
        move_cards_to_bottom(
            ctx,
            cards=top_cards,
            message="No Items found. These cards are moving to the bottom of your deck."
        )
        if on_complete:
            on_complete()
        ctx.modals.IsModalOpen = False #indicate the Modal is closed.
        return False

    # 4) Closure to store the player's pick
    chosen = {"card": None}

    def on_choice(choice_name):
        """
        Called when player picks a card name.
        We only record it; actual processing happens in on_dismiss.
        """
        chosen_card = next(
            (c for c in item_cards if c.name == choice_name),
            None
        )
        if chosen_card:
            chosen["card"] = chosen_card

        # If they picked something, give it to them
        if chosen["card"]:
            ctx.get_active_player().add_card_to_hand(chosen["card"])
            ctx.notify_card_draw(chosen["card"])
            top_cards.remove(chosen["card"])

        # Move any remaining cards to bottom
        move_cards_to_bottom(
            ctx,
            cards=top_cards,
            message="These cards are moving to the bottom of your deck.",
        )
        ctx.modals.IsModalOpen = False #indicate the Modal is closed.

        # Finally, fire the external callback, if any.
        if on_complete:
            on_complete()        

    def on_dismiss():
        """
        Only runs when the modal closes by dismissal.
        
        Handles:
        - Moving leftover cards to bottom
        - Invoking on_complete exactly once
        """
        # Move any remaining cards to bottom
        move_cards_to_bottom(
            ctx,
            cards=top_cards,
            message="These cards are moving to the bottom of your deck.",
        )
        ctx.modals.IsModalOpen = False #indicate the Modal is closed.

        # Finally, fire the external callback, if any.
        if on_complete:
            on_complete()

    # 5) Prompt the modal; dismissal_callback always fires last
    ctx.modals.prompt_modal_choice(
        #self=ctx.modals,
        message="Choose an ITEM card to add to your hand:",
        options=[c.name for c in item_cards],
        callback=on_choice,
        dismissal_callback=on_dismiss,
        may_Choice=True
    )

    # We return True to indicate the effect opened a modal.
    return True

def peak(ctx, x, **kwargs):
    """
    Lets the player look at the top X cards of their deck, and put decide whether to put it on top/bot.

    Parameters:
        ctx (GameContext): The game context containing references to both players and their decks.
        x (int): The number of cards to look at from the top of the deck.

    Returns:
        bool: True if the player successfully looked at the cards, False otherwise.
    """
    debug(f"[DEBUG] PEAK EFFECT: Looking at the top {x} cards of the deck.")

    top_cards_list = ctx.get_active_player().deck.look_at_top_x(x)  # Call the peak_x_cards method

    final_top_cards_list = []
    final_bot_cards_list = []
    unordered = False

    # Process each card sequentially with modals
    def process_card(index=0):

        if index >= len(top_cards_list):  # All cards processed
            finalize_ordering()  # Handle ordering for top and bottom groups
            return

        card = top_cards_list[index]
        choice_made = False

        def on_top_choice(choice):
            if choice == "TOP":
                debug("[DEBUG] Player chose to top the card.")
                final_top_cards_list.append(card)
                choice_made = True
            elif choice == "BOT":
                debug("[DEBUG] Player chose to bottom the card.")
                final_bot_cards_list.append(card)
                choice_made = True
            process_card(index + 1)  # Continue to the next card

        def on_dismiss():
            if not choice_made:
                # If the modal was dismissed without a choice, apply default behavior
                print("Modal was dismissed! Applying default behavior - TOPing the card.")
                final_top_cards_list.append(card)
                process_card(index + 1)  # Continue to the next card
        
        # Prompt modal for top/bottom choice
        ctx.modals.prompt_modal_choice_with_card(
            card=card,
            message=f"Iterating through Top {x}. {index+1} of {x}. \nKeep {card.name} on Top or send to Bottom?",
            options=["TOP", "BOT"],
            callback=on_top_choice
        )

    # Handle ordering for top and bottom groups
    def finalize_ordering():

        def handle_ordered_cards(group, group_name):

            if len(group) > 1:  # Needs ordering
                nonlocal unordered
                unordered = True
                def on_order_confirmed(ordered_cards):
                    debug(f"[DEBUG] Ordered {group_name} Cards:")
                    for card in ordered_cards:
                        print(f"- {card.name}")
                    group[:] = ordered_cards  # Update the group with ordered cards
                    nonlocal unordered
                    unordered = False

                #this doesn't hold priority, it goes right to on_complete after opening. TODO fix.
                ctx.modals.show_order_cards_modal(card_list=group, callback=on_order_confirmed, title=f"PEAK ordering")

        handle_ordered_cards(final_top_cards_list, "TOP")
        handle_ordered_cards(final_bot_cards_list, "BOT")

        # Move cards to top/bottom
        if final_top_cards_list:
            ctx.get_active_player().deck.add_cards_to_top(final_top_cards_list)
            ctx.notification_manager.show(
                "deck",
                card_list=final_top_cards_list, 
                message=f"Cards sent to Top of DECK."
            )
        if final_bot_cards_list:
            ctx.get_active_player().deck.add_cards_to_bottom(final_bot_cards_list)
            ctx.notification_manager.show(
                "deck",
                card_list=final_bot_cards_list, 
                message=f"Cards sent to Bottom of DECK."
            )

        #check for the on_complete parameter... if there is one, call it at the end!
        on_complete = kwargs.get("on_complete", None)
        if (on_complete): #this should only fire off if unordered = False, otherwise it should check on a wait loop
            on_complete()

    #end Finalize_Ordering function.

    # Start processing cards
    process_card()

def tuck(ctx, x, fromState, **kwargs):
    """
    THIS FUNCTION PRIMARILY IS USED FOR THE PLAYER TO TUCK THEIR OWN CARDS.

    To Tuck is to take a card from your Hand and place it on the bottom of your Deck.
    In the case of coding, we need to give the player a Modal to select X cards from their hand to tuck.
    If X is greather than 1, we need to give the player a Modal to order the cards they selected.
    """
    #lets change this to take from a given State.
    if isinstance(fromState, str):
        fromState = CurrentState[fromState.upper()]

    #First lets get the cards in our hand.
    from_cards = ctx.get_active_player().deck.get_cards_in_state(fromState)
    debug(f"[DEBUG] TUCK EFFECT - {fromState} cards: {[card.name for card in from_cards]}")

    #this gets called once we hear back from the modal
    def callback_funnnc(cards_to_add):
        ctx.get_active_player().deck.add_cards_to_bottom(cards_to_add)

        ctx.notification_manager.show(
                "deck",
                card_list=cards_to_add, 
                message=f"Card(s) Tucked to Bottom of DECK:"
            )

        #check for the on_complete parameter... if there is one, call it at the end!
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete()

    #then lets open the modal to let the player select X cards from their hand.
    #we need to pass the tuck_x function to the modal so it can be called when the player makes their selection.
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=from_cards,
        num_cards=x,
        title=f"Tuck {x} Cards from Hand.",
        callback=callback_funnnc,
        owner_reference=ctx.get_active_player() #to display ownership of cards
    )

def flip(ctx, xNum, fromState, **kwargs):
    """
    To Flip is to take a card from the fromState State and place it on the Top of your Deck.
    In the case of coding, we need to give the player a Modal to select X cards from fromState to tuck.
    If X is greather than 1, we need to give the player a Modal to order the cards they selected.

    Parameters:
    xNum = the number of cards that are being flipped.
    fromState = a GameState or String from where the card is being Flipped from, for us to select the card.
    """

    #we can use the pick_x_cards_from_card_list_modal function to let the player select X cards from their hand.

    #we need to use the add_cards_to_top function from the .deck module to flip the cards returned from the modal.

    #first, we need to make sure fromState is a GameState
    #yType might be a string... convert it to CardType enum if needed.
    if isinstance(fromState, str):
        fromState = CurrentState[fromState.upper()]

    #Now lets get the cards in our fromstate.
    state_cards = ctx.get_active_player().deck.get_cards_in_state(fromState)
    debug(f"[DEBUG] FLIP EFFECT - {fromState.value} cards: {[card.name for card in state_cards]}")

    #this gets called once we hear back from the modal
    def callback_funnnc(cards_to_add):
        ctx.get_active_player().deck.add_cards_to_top(cards_to_add)
        
        ctx.notification_manager.show(
                "deck",
                card_list=cards_to_add, 
                message=f"Card(s) Flipped to Top of DECK:"
            )

        #check for the on_complete parameter... if there is one, call it at the end!
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete()

    #then lets open the modal to let the player select X cards from their hand.
    #we need to pass the tuck_x function to the modal so it can be called when the player makes their selection.
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=state_cards,
        num_cards=xNum,
        title=f"Choose {xNum} Cards to Flip from {fromState.value}.",
        flip=True,
        callback=callback_funnnc,
        owner_reference=ctx.get_active_player() #to display ownership of cards
    )

def weave(ctx, xNum, yType, **kwargs):
    """
        WEAVE Keyword 🧵
        WEAVE Event
        Effect: Choose xNum random yType card from your deck and put it into your hand.
        Rules notes:
        - Do not reveal any cards.
        - Do not shuffle the deck.
        - If no yType exists in your deck, nothing happens.
        - A unique animation should play to indicate the WEAVE effect differs from a draw.

        Parameters:
            ctx (GameContext): The game context containing references to both players and their decks.
            xNum (int): The number of cards to choose.
            yType (CardType): The type of cards to choose, or "ANY"
            OP (KWARG): Set to True if you want the Weave to be for the OP instead.
            on_complete is called through most paths.
    """
    debug(f"[DEBUG] WEAVE EFFECT: Choosing {xNum} random {yType} card(s) from deck to hand.")

    matching_cards = [] #empty list
    is_OP = kwargs.get("OP", None)

    #lets check if yType is "ANY" if so, we just get all cards from the deck.
    if yType == "ANY":
        #for now, lets make a modal announcement.
        ctx.modals.show_text_popup_no_border(
                what_text=f"Weaving {xNum} card{'s' if xNum > 1 else ''} of any type.",
                color=PastelColorRGBA.MAUVE.value
        )
        matching_cards = ctx.get_active_player().deck.get_cards_in_state(CurrentState.DECK)

    #otherwise, we do the below:
    else:
        
        #it might be a list, but if not, we should make it one
        if not isinstance(yType, list):
            yType = [yType]

        for tType in yType:
            #the items might be strings... convert it to CardType enum if needed.
            if isinstance(tType, str):
                tType = CardType[tType.upper()]

        #Should play an animation here to indicate the WEAVE effect is happening.
        #for now, lets make a modal announcement.
        ctx.modals.show_text_popup_no_border(
            what_text=f"Weaving {xNum} {yType} card(s)...", 
            color=PastelColorRGBA.MAUVE.value)

        # Get all cards of the specified type from the current player's deck
        for vvType in yType:
            if not is_OP:
                matching_cards += ctx.get_active_player().deck.get_all_card_type_from_state(vvType, card_state=CurrentState.DECK) #this appends a list to another list
            else:
                matching_cards += ctx.get_inactive_player().deck.get_all_card_type_from_state(vvType, card_state=CurrentState.DECK)

    #there are no matching cards... exit early, still call on_complete if it exists so we can proceed to the next effect.
    if not matching_cards:
        debug(f"[DEBUG] No cards of type {yType} found in the deck.")
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete()
        return False
    
    #next, we're going to RNG between the options and pick one. If there is only one, we return it.
    if len(matching_cards) <= xNum:
        #add all matching cards to hand
        for card in matching_cards:
            if not is_OP:
                ctx.get_active_player().add_card_to_hand(card)
                ctx.notify_card_draw(card)
            else:
                ctx.get_inactive_player().add_card_to_hand(card)
        
        debug(f"[DEBUG] Added all {len(matching_cards)} matching card(s) to hand.")
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete()
        return True

    #if we made it there, we have more matching cards than xNum, so we need to randomly select xNum cards.
    import random
    chosen_cards = random.sample(matching_cards, min(xNum, len(matching_cards)))

    #add the chosen cards to hand
    for card in chosen_cards:
        if not is_OP:
            ctx.get_active_player().add_card_to_hand(card)
            ctx.notify_card_draw(card)
        else:
            ctx.get_inactive_player().add_card_to_hand(card)

    if not is_OP:
        ctx.notification_manager.show(
                    "hand",
                    card_list=chosen_cards, 
                    message=f"Card(s) Weaved to Hand:"
                )

    #check for the on_complete parameter... if there is one, call it at the end!
    on_complete = kwargs.get("on_complete", None)
    if (on_complete):
        on_complete()

    return True

def pluck(ctx, xNumToHand, yNumPluckedFromDeck, **kwargs):
    """
    Pluck X cards randomly from your Deck, present them to the player in a face-down selection
    Then let the player choose Y cards to add to their hand, using pick_x_cards_from_card_list_modal
    The unchosen cards are first shown to the player, then randomly inserted each unchosen card back into the deck. (using insert_cards_randomly_no_shuffle)
    We should also show a popup indicating which cards were unchosen and returned to the deck.

    **Parameters:**
        ctx (GameContext): The game context containing references to both players and their decks.
        xNumToHand (int): The number of cards the player can choose to add to their hand.
        yNumPluckedFromDeck (int): The number of cards to pluck randomly from the deck.
    """
    #First, we need to pluck X cards from the deck.
    import random

    #get all cards in deck
    deck_cards = ctx.get_active_player().deck.get_cards_in_state(CurrentState.DECK)
    if len(deck_cards) == 0:
        debug("[DEBUG] PLUCK EFFECT: No cards in deck to pluck.")
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete()
        return False #shortcut out if no cards in deck.

    #make a list to hold the plucked cards.
    plucked_cards = []

    #if the length of the deck is less than yNumPluckedFromDeck, we need to adjust yNumPluckedFromDeck to the length of the deck.
    if len(deck_cards) < yNumPluckedFromDeck:
        yNumPluckedFromDeck = len(deck_cards)

    #if the length of the deck is less than xNumToHand, we need to adjust xNumToHand to the length of the deck.
    if len(deck_cards) < xNumToHand:
        xNumToHand = len(deck_cards)

    for i in range(yNumPluckedFromDeck):
        plucked_card = random.choice(deck_cards)
        deck_cards.remove(plucked_card)
        plucked_cards.append(plucked_card)

    #with the deck cards, we can now open the modal to let the player choose Y cards to add to their hand.
    def on_pick(chosen_cards):
        """
        Callback after player selects Y cards. We:
        1) Add each to hand & notify
        2) Remove from plucked_cards
        3) Show unchosen cards to player, then randomly insert back into deck
        4) Fire on_complete
        """
        # 1) add picks
        for c in chosen_cards:
            ctx.get_active_player().add_card_to_hand(c)
            ctx.notify_card_draw(c)
            plucked_cards.remove(c)

        ctx.notification_manager.show(
                "hand",
                card_list=chosen_cards, 
                message=f"Card(s) Plucked to Hand:"
            )

        # 2) handle unchosen cards
        if plucked_cards:
            
            # Show unchosen cards to player
            ctx.notification_manager.show(      
                "deck", 
                message="The following unchosen cards will be returned to your deck:",
                card_list=plucked_cards
            )

            # Randomly insert unchosen cards back into deck
            ctx.get_active_player().deck.insert_cards_randomly_no_shuffle(plucked_cards)

        # 3) Fire on_complete
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete()
        
    # 3) Fire the pick-X modal on the plucked cards
    ctx.modals.pick_x_cards_from_card_list_modal(
        xNumToHand,
        plucked_cards, 
        on_pick, 
        pluck=True, 
        title=f"Pluck {xNumToHand} of {yNumPluckedFromDeck}.",
        owner_reference=ctx.get_active_player() #to display ownership of cards
    )
#end pluck function.

def illuminate(ctx, xNum, **kwargs):
    """ Function to implement the ILLUMINATE effect. Let's the player reorder the top X cards.
    """
    #lets use the show_order_cards_modal function to let the player reorder the top X cards of their deck.
    debug(f"[DEBUG] ILLUMINATE EFFECT: Reordering the top {xNum} cards of the deck.")

    #first, clamp xNum to the size of the deck.
    deck_cards = ctx.get_active_player().deck.get_cards_in_state(CurrentState.DECK)
    if xNum > len(deck_cards):
        xNum = len(deck_cards)

    #next, loop at the top X cards and call show_order_cards_modal
    top_cards = deck_cards[:xNum] #now top_cards holds the top X cards of the deck.

    def on_ordered(ordered_cards):
        #with the ordered cards, we need to now place them back on top of the deck in the new order.
        #there is no helper in ingame_deck, so we need to do it manually.
        #we can use the ingame_identifier
        #the problem is, ingame_deck has cards as a list in all states. we need it iterate through that list and reorder the top X cards in CurrentState.DECK
        #first, remove the top X cards from the deck.
        for card in ctx.get_active_player().deck.cards:
            if card in top_cards:
                ctx.get_active_player().deck.cards.remove(card)

        #next, insert the ordered cards back to the top of the deck, they're in the correct order.
        for card in reversed(ordered_cards):
            ctx.get_active_player().deck.cards.insert(0, card)

        #check for the on_complete parameter... if there is one, call it at the end!
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete()

    ctx.modals.show_order_cards_modal(top_cards, on_ordered, title=f"ILLUMINATE {xNum}!")
#end illuminate function.

def silence(ctx, xNum, cardTypes, duration, mayDecision, **kwargs):
    """
    Apply the SILENCE effect to cards currently on the field.

    This helper opens a modal allowing the player to select up to `xNum`
    cards of the specified type(s). Selected cards become silenced for
    `duration` turns, disabling their triggered effects until the timer expires.

    Parameters
    ----------
    ctx : GameContext
        The active game context. Provides access to players, decks, modals,
        notification manager, and global state.

    xNum : int
        Maximum number of cards the player may silence. If `mayDecision` is True,
        the player may choose anywhere from 0 to xNum cards.

    cardTypes : str | list[str] | list[CardType]
        One or more card types eligible to be silenced.
        Accepts:
            - a single string  ("HEROINE", "EVENT")
            - a list of strings
            - a list of CardType enums
        All values are normalized internally into a list of CardType enums.

    duration : int
        Number of turns the silence effect should last. Each turn, the silence
        timer is decremented automatically by the engine.

    mayDecision : bool
        If True, the modal allows selecting fewer than xNum cards (including zero).
        If False, the player must select exactly xNum cards.

    **kwargs : dict
        Optional keyword arguments:
        
        originator : Card | None
            The card responsible for creating the silence effect. If provided,
            each silenced card will store a reference in `card.silence_originator` for later interaction or cleanup logic. The originator applies like a "banisher" effect from MTG, where after the originator is gone, so is the Silence.

        on_complete : callable | None
            A callback invoked after the silence effect has finished applying
            and the modal has closed. Useful for sequencing effects.

    Behavior
    --------
    - Gathers all cards on the FIELD belonging to either player that match
      the specified card types.
    - Opens a modal allowing the player to choose up to xNum of them.
    - For each chosen card:
        * Sets `is_silenced = True`
        * Sets `silence_timer = duration`
        * Stores `originator` if provided
        * Adds the card to `ctx.silenced_cards` for turn‑based tracking
    - Displays a notification listing the silenced cards.
    - Calls `on_complete()` if supplied.

    Notes
    -----
    - Silence prevents the card from triggering SOT/EOT effects.
    - Silence automatically expires when `silence_timer` reaches zero.
    - Cards removed from the field early will still have their silence timer
      decremented but will not trigger effects regardless.
    """

    #toggle the silenced status on the target_card for the specified duration.
    debug(f"[DEBUG] SILENCE EFFECT: Silencing {xNum} {cardTypes} cards for {duration} turns.")

    #cardTypes should be a list of acceptable card types (either HEROINE or EVENTS can be silenced.)
    #It will be passed as a string or a list of strings, we need to make sure its a list of CardType enums.
    if isinstance(cardTypes, list): #Its a List - so there is more than one type
        for i in range(len(cardTypes)):
            if isinstance(cardTypes[i], str):
                cardTypes[i] = CardType[cardTypes[i].upper()]
    else: #its a single string, convert it to a CardType so we can work with it.
        if isinstance(cardTypes, str):
            cardTypes = [CardType[cardTypes.upper()]] #make it a list with one item.

    #get all cards in play that match the specified card types.
    matching_cards = []
    #we can use get_number_of_cards_in_state_with_type to get the cards in play of the specified types for both players, and add them to matching_cards.
    for ctype in cardTypes:
        matching_cards.extend(
            ctx.get_active_player().deck.get_all_card_type_from_state(
                card_type=ctype, 
                card_state=CurrentState.FIELD))
        matching_cards.extend(
            ctx.get_inactive_player().deck.get_all_card_type_from_state(
                card_type=ctype, 
                card_state=CurrentState.FIELD))

    #now, we have the matching cards, so we let the player choose (up to) X from them.
    #If its a mayDecision, we need to let the player choose 0 to X cards (handled in modal).
    def on_pick(chosen_cards):
        #with the chosen cards, we set their silenced status to True for the specified duration.
        for card in chosen_cards:
            card.is_silenced = True
            card.silence_timer = duration

            #if there is keyword ('originator'), we have to set the card.silence_originator to the card passed as the originator
            originator = kwargs.get("originator", None)
            if (originator):
                card.silence_originator=originator

            #add the card to the ctx.silenced_cards list for tracking.
            ctx.silenced_cards.append(card) #add the card to the ctx.silenced_cards list for tracking.
            debug(f"[DEBUG] SILENCE EFFECT: Silencing card {card.name} for {duration} turns.")
            
        ctx.notification_manager.show(
                "center",
                card_list=chosen_cards, 
                message=f"Card(s) Silenced:"
            )

        #check for the on_complete parameter... if there is one, call it at the end!
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete()

    #lets set the title, which depends on a couple things.
    title_text = "SILENCE\n"
    if mayDecision:
        title_text = title_text + " up to "
    title_text = title_text + f"{xNum} "
    for x in cardTypes:
        title_text = title_text + f"{x.value}"
        if len(cardTypes)>1:
            title_text = title_text + " or "
            
    ctx.modals.pick_x_cards_from_card_list_modal(
        num_cards=xNum,
        card_list=matching_cards,
        mayDecision=mayDecision,
        title=title_text,
        callback=on_pick,
        owner_reference=ctx.get_active_player() #to display ownership of cards
        )
#end silence function

def dream(ctx, xNum, cardTypes=None, **kwargs):
    """
    Dream X:
    Randomly select X cards (with replacement) from both players' DECK states.
    Clone each selected card and place the clone into the Dream user's USED pile.

    Parameters:
      - ctx: game context
      - xNum: number of cards to Dream (number of clones created)
      - cardTypes: optional list of CardType enums or strings; if None, all types allowed
      - kwargs:
          * on_complete()
          * on_error(exception)
    """

    debug(f"[DEBUG] DREAM EFFECT - xNum={xNum}, cardTypes={cardTypes}")

    dreamer = ctx.get_active_player()

    # --- Normalize cardTypes if provided ---
    def _parse_card_types(cts):
        parsed = []
        for ct in cts:
            if isinstance(ct, CardType):
                parsed.append(ct)
            else:
                parsed.append(CardType[ct.upper()])
        return parsed

    parsed_types = _parse_card_types(cardTypes) if cardTypes else None

    # --- Gather all cards in DECK from both players ---
    deck_cards = []
    for player in [ctx.get_active_player(), ctx.get_inactive_player()]:
        cards = player.deck.get_cards_in_state(CurrentState.DECK)
        for card in cards:
            if parsed_types is None or card.card_type in parsed_types:
                deck_cards.append(card)

    debug(f"[DEBUG] Dream pool: {[c.name for c in deck_cards]}")

    # --- No cards available: fizzle + popup + on_complete ---
    if not deck_cards:
        debug("[DEBUG] Dream fizzled: no cards in DECK match criteria")

        ctx.notification_manager.show(      
                "deck", 
                message="No cards available to Dream."
            )

        on_complete = kwargs.get("on_complete", None)
        if on_complete:
            on_complete()
        return

    # --- Perform X random selections WITH replacement ---
    import random
    chosen_cards = [random.choice(deck_cards) for _ in range(xNum)]
    debug(f"[DEBUG] Dream selected: {[c.name for c in chosen_cards]}")

    ctx.notification_manager.show(      #EXAMPLE of notification_manager.show
        "used", 
        f"DREAM created {xNum} cards:", 
        card_list=chosen_cards
        )

    # --- Clone and place into Dreamer's USED pile ---
    for card in chosen_cards:
        try:
            clone = card.clone()
            clone.is_dream_created = True
            clone.owner = dreamer
            dreamer.deck.move_cards_to_state(clone, CurrentState.USED)
            debug(f"[DEBUG] Dream created clone of {card.name} -> USED")
        except Exception as e:
            debug(f"[DEBUG] Dream clone failed for {card.name}: {e}")
            on_error = kwargs.get("on_error", None)
            if on_error:
                on_error(e)

    # --- Done ---
    on_complete = kwargs.get("on_complete", None)
    if on_complete:
        on_complete()

def recall(ctx, max_cost, **kwargs):
    """
    Recall X:
    Choose 1 Event from USED with printed cost <= max_cost.
    Move it to FIELD and call current_player.play_card(card_obj).

    Parameters:
      - ctx : game context
      - max_cost : maximum printed cost allowed for the recalled Event
      - kwargs :
          * on_complete: callable() after recall finishes
          * on_cancel: callable() if modal is dismissed
          * on_error: callable(exception)
    """

    debug(f"[DEBUG] RECALL EFFECT - max_cost={max_cost}")

    current_player = ctx.get_active_player()

    # 1. Get all USED cards
    used_cards = current_player.deck.get_cards_in_state(CurrentState.USED)
    debug(f"[DEBUG] Recall - USED pile: {[c.name for c in used_cards]}")

    # 2. Filter to Events with printed cost <= max_cost
    eligible = [
        card for card in used_cards
        if card.card_type == CardType.EVENT and card.printed_cost <= max_cost
    ]

    debug(f"[DEBUG] Recall - Eligible Events: {[c.name for c in eligible]}")

    # 3. No eligible cards -> fizzle but still call on_complete
    if not eligible:
        debug("[DEBUG] Recall fizzled: no eligible Events")

        #show a modal popup to inform the player there we no events.
        ctx.notification_manager.show(      
            "center", 
            f"No Eligible Events in USED Pile." 
            #card_list=chosen_cards, 
            #color=(0.8,0.9,1,1)
        )

        on_complete = kwargs.get("on_complete", None)
        if on_complete:
            on_complete()
        return

    # 4. Only one eligible card -> auto recall it
    if len(eligible) == 1:
        chosen = eligible[0]
        debug(f"[DEBUG] Recall auto-select: {chosen.name}")

        # Move USED -> FIELD and play it
        try:

            #Have to make another function to play without considering cost/zone
            ctx.play_from_zone_without_cost(chosen, "USED")

            debug(f"[DEBUG] Recall played: {chosen.name}")

        except Exception as e:
            debug(f"[DEBUG] Recall play_card failed: {e}")
            on_error = kwargs.get("on_error", None)
            if on_error:
                on_error(e)

        on_complete = kwargs.get("on_complete", None)
        if on_complete:
            on_complete()
        return

    # 5. Multiple eligible cards -> open modal to choose 1
    def _modal_callback(selected_cards):
        try:
            if not selected_cards:
                debug("[DEBUG] Recall modal returned no selection")
                on_cancel = kwargs.get("on_cancel", None)
                if on_cancel:
                    on_cancel()
                return

            chosen = selected_cards[0]
            debug(f"[DEBUG] Recall modal selected: {chosen.name}")

            # Play the card (moves it to FIELD and resolves it)
            ctx.play_from_zone_without_cost(chosen, "USED")

            debug(f"[DEBUG] Recall played: {chosen.name}")

            on_complete = kwargs.get("on_complete", None)
            if on_complete:
                on_complete()

        except Exception as ex:
            debug(f"[DEBUG] Recall modal exception: {ex}")
            on_error = kwargs.get("on_error", None)
            if on_error:
                on_error(ex)

    def _on_dismiss():
        debug("[DEBUG] Recall modal dismissed")
        on_cancel = kwargs.get("on_cancel", None)
        if on_cancel:
            on_cancel()

    # Open modal to pick exactly 1 Event
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=eligible,
        num_cards=1,
        title=f"Recall an Event (Cost ≤ {max_cost})",
        callback=_modal_callback,
        dismissal_callback=_on_dismiss,
        owner_reference=ctx.get_active_player() #to display ownership of cards
    )

def gain_control_of_x_type_from_state_and_play(ctx, card_type, from_state, outcome_state, xNum, **kwargs):
    """
    Generalized effect:
    Gain control of up to X cards of given TYPE(s) from given STATE(s),
    then redirect each card to the specified outcome_state(s).

    If outcome_state == FIELD → play the card for free.
    Otherwise → move it to the destination zone.

    Parameters:
        ctx : game context
        card_type : CardType OR string OR list of either
        from_state : CurrentState OR string OR list of either
        outcome_state : CurrentState OR string OR list of either
        xNum : maximum number of cards the player may choose
        kwargs:
            * on_complete: callable()
            * on_cancel: callable()
            * on_error: callable(exception)
    """

    debug(f"[DEBUG] gain_control_of_x_type_from_state_and_play - type={card_type}, from={from_state}, to={outcome_state}, xNum={xNum}")

    # ----------------------------------------------------------------------
    # NORMALIZATION HELPERS
    # ----------------------------------------------------------------------

    def normalize_types(t):
        """Accepts CardType, string, list, tuple, set → returns set of CardType."""
        result = set()
        if isinstance(t, (list, tuple, set)):
            for item in t:
                result.update(normalize_types(item))
            return result
        if hasattr(t, "value"):  # enum
            return {t}
        if isinstance(t, str):
            return {CardType[t.upper()]}
        raise ValueError(f"Invalid card_type: {t}")

    def normalize_states(s):
        """Accepts CurrentState, string, list, tuple, set → returns set of CurrentState."""
        result = set()
        if isinstance(s, (list, tuple, set)):
            for item in s:
                result.update(normalize_states(item))
            return result
        if hasattr(s, "value"):  # enum
            return {s}
        if isinstance(s, str):
            return {CurrentState[s.upper()]}
        raise ValueError(f"Invalid state: {s}")

    normalized_types = normalize_types(card_type)
    normalized_from_states = normalize_states(from_state)
    normalized_outcome_states = list(normalize_states(outcome_state))  # list for indexing

    debug(f"[DEBUG] Normalized types: {[t.value for t in normalized_types]}")
    debug(f"[DEBUG] Normalized from-states: {[s.value for s in normalized_from_states]}")
    debug(f"[DEBUG] Normalized outcome-states: {[s.value for s in normalized_outcome_states]}")

    inactive_player = ctx.get_inactive_player()
    active_player = ctx.get_active_player()

    # ----------------------------------------------------------------------
    # GATHER ELIGIBLE CARDS
    # ----------------------------------------------------------------------

    all_cards_in_state = []
    for st in normalized_from_states:
        cards_here = inactive_player.deck.get_cards_in_state(st) #this should find cards from both players.
        cards_here += active_player.deck.get_cards_in_state(st)
        debug(f"[DEBUG] Found {len(cards_here)} cards in state {st.value}")
        all_cards_in_state.extend(cards_here)

    eligible = [c for c in all_cards_in_state if c.card_type in normalized_types]
    debug(f"[DEBUG] Eligible cards: {[c.name for c in eligible]}")

    # ----------------------------------------------------------------------
    # NO ELIGIBLE CARDS
    # ----------------------------------------------------------------------

    if not eligible:
        debug("[DEBUG] No eligible cards to gain control of")

        ctx.notification_manager.show(
            "center",
            f"No eligible {', '.join(t.value for t in normalized_types)} cards "
            f"in {', '.join(s.value for s in normalized_from_states)}."
        )

        if (cb := kwargs.get("on_complete")):
            cb()
        return

    # ----------------------------------------------------------------------
    # EXACTLY ONE ELIGIBLE CARD → AUTO-SELECT
    # ----------------------------------------------------------------------

    if len(eligible) == 1:
        chosen = eligible[0]
        debug(f"[DEBUG] Auto-selecting single eligible card: {chosen.name}")

        # --- Transfer ownership properly ---
        old_owner = chosen.owner
        chosen.owner = active_player

        # Remove from old owner's deck
        if chosen in old_owner.deck.cards:
            old_owner.deck.cards.remove(chosen)

        # Add to new owner's deck
        active_player.deck.cards.append(chosen)

        #refresh the effect queues
        ctx.refresh_effect_queues()

        debug(f"[DEBUG] Ownership transferred: {chosen.name} from {old_owner.name} -> {active_player.name}")

        # Determine outcome state (first in list)
        dest_state = normalized_outcome_states[0]

        # FIELD → play
        if dest_state == CurrentState.FIELD:
            try:
                ctx.play_from_zone_without_cost(chosen, chosen.current_state.value)
                debug(f"[DEBUG] Played card: {chosen.name}")
            except Exception as e:
                debug(f"[DEBUG] Error playing card {chosen.name}: {e}")
                if (err := kwargs.get("on_error")):
                    err(e)
        else:
            # Move to destination zone
            debug(f"[DEBUG] Moving {chosen.name} to {dest_state.value}")
            ctx.move_card_to_state(chosen, dest_state)

        if (cb := kwargs.get("on_complete")):
            cb()
        return

    # ----------------------------------------------------------------------
    # MULTIPLE ELIGIBLE CARDS → MODAL SELECTION (UP TO X)
    # ----------------------------------------------------------------------

    def _modal_callback(selected_cards):
        debug(f"[DEBUG] Modal returned: {[c.name for c in selected_cards]}")

        if not selected_cards:
            debug("[DEBUG] Modal returned no selection")
            if (cancel := kwargs.get("on_cancel")):
                cancel()
            return

        # For each selected card, assign outcome_state[i] or fallback to last
        for i, card in enumerate(selected_cards):
            dest_state = normalized_outcome_states[min(i, len(normalized_outcome_states) - 1)]

            try:
                # --- Transfer ownership properly ---
                old_owner = card.owner
                card.owner = active_player

                # Remove from old owner's deck
                if card in old_owner.deck.cards:
                    old_owner.deck.cards.remove(card)

                # Add to new owner's deck
                active_player.deck.cards.append(card)

                #refresh the effect queues
                ctx.refresh_effect_queues()

                debug(f"[DEBUG] Ownership transferred: {card.name} from {old_owner.name} -> {active_player.name}")

                if dest_state == CurrentState.FIELD:
                    debug(f"[DEBUG] Playing {card.name} from {card.current_state.value}")
                    ctx.play_from_zone_without_cost(card, card.current_state.value)
                else:
                    debug(f"[DEBUG] Moving {card.name} to {dest_state.value}")
                    ctx.move_card_to_state(card, dest_state)

            except Exception as ex:
                debug(f"[DEBUG] Error processing {card.name}: {ex}")
                if (err := kwargs.get("on_error")):
                    err(ex)
                # continue to next card

        if (cb := kwargs.get("on_complete")):
            cb()

    def _on_dismiss():
        debug("[DEBUG] Modal dismissed without selection")
        if (cancel := kwargs.get("on_cancel")):
            cancel()

    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=eligible,
        num_cards=xNum,
        title=f"Choose up to {xNum} "
              f"{', '.join(t.value for t in normalized_types)} "
              f"from {', '.join(s.value for s in normalized_from_states)}",
        callback=_modal_callback,
        dismissal_callback=_on_dismiss,
        owner_reference=ctx.get_active_player() #to display ownership of cards
    )

def look_top_x_add_y_TYPE_to_hand_rest_bottom(ctx, xTopCards, yNumberToHand, cardTypes, **kwargs):
    """
    Look at the top X cards of your deck, let the player choose Y cards of
    the specified type(s) to add to hand, then send the leftovers to the
    bottom of the deck (ordering them if there’s more than one).

    Parameters:
        ctx               – GameContext
        xTopCards (int)   – number of cards to peek at
        yNumberToHand (int)– how many TYPE cards to add to hand
        cardTypes (CardType or [CardType,…]) – which types are eligible
        on_complete       – optional callback when all is done

    Returns:
        bool: True if the modal opened (even if zero cards added);
            False only if there were no eligible cards.
    """
    on_complete = kwargs.get("on_complete")

    # 1) Clamp peek count to deck size
    deck = ctx.get_active_player().deck
    all_deck_cards = deck.get_cards_in_state(CurrentState.DECK)
    x = min(xTopCards, len(all_deck_cards))

    # 2) Peek at top X
    top_cards = deck.look_at_top_x(x)

    # 3) Normalize cardTypes to a list
    types = cardTypes if isinstance(cardTypes, (list, tuple)) else [cardTypes]

    #The card types might be strings... convert them to CardType enums.
    for i in range(len(types)):
        if isinstance(types[i], str):
            types[i] = CardType[types[i].upper()]

    # 4) Filter the eligible TYPE cards
    eligible = [c for c in top_cards if c.card_type in types]

    # 5) If no eligible cards, just send everything to bottom and finish
    if not eligible:
        move_cards_to_bottom(
            ctx,
            cards=top_cards,
            message=f"No {types} found—moving all {len(top_cards)} cards to bottom."
        )
        if on_complete:
            on_complete()
        return True  # Effect complete, even though it didn't find anything.

    # 6) If eligible count ≤ Y, auto-add them all
    if len(eligible) <= yNumberToHand:
        # Add each eligible to hand
        for card in eligible:
            ctx.get_active_player().add_card_to_hand(card)
            top_cards.remove(card)

        # Send the leftovers (if any) to bottom, ordering if needed
        if len(top_cards) > 1:
            def _order_and_finish(ordered):
                # place in chosen order
                ctx.get_active_player().deck.add_cards_to_bottom(ordered)
                if on_complete:
                    on_complete()

            ctx.modals.show_order_cards_modal(
                card_list=top_cards,
                callback=_order_and_finish
            )
        else:
            # zero or one card left
            ctx.get_active_player().deck.add_cards_to_bottom(top_cards)
            if on_complete:
                on_complete()

        return True # Effect complete

    # 7) Otherwise, let the player pick Y from eligible
    def _on_pick(chosen_cards):
        """
        Callback after player selects Y cards. We:
        1) Add each to hand & notify
        2) Remove from top_cards
        3) Order/send leftovers to bottom
        4) Fire on_complete
        """
        # 1) add picks
        for c in chosen_cards:
            ctx.get_active_player().add_card_to_hand(c)
            top_cards.remove(c)

        # 2) handle leftovers
        if len(top_cards) > 1:
            def _order_and_finish(ordered):
                ctx.get_active_player().deck.add_cards_to_bottom(ordered)
                if on_complete:
                    on_complete()
                return True

            ctx.modals.show_order_cards_modal(
                card_list=top_cards,
                callback=_order_and_finish
            )
        else:
            ctx.get_active_player().deck.add_cards_to_bottom(top_cards)
            if on_complete:
                on_complete()
            return True

    # 8) Fire the pick-X modal on the eligible cards
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=eligible,
        num_cards=yNumberToHand,
        callback=_on_pick
    )

def look_top_X_add_Y_TYPE_to_ZONE(ctx, xTopCards, yNumberToHand, cardTypes, destination="HAND", *,
                                  move_leftovers_to_bottom=True, **kwargs): #TODO test
    """
    Look at the top X cards of the active player's deck, let the player choose up to Y
    cards of the specified type(s) to send to a destination zone (HAND, USED, or FIELD),
    then optionally move the remaining cards either to the bottom of the deck (default)
    or return them to the top in the same order.

    Parameters
    ----------
    ctx : GameContext
        The current game context (used to access active player, modals, etc).
    xTopCards : int
        Number of cards to peek at from the top of the deck.
    yNumberToHand : int
        How many TYPE cards the player may choose to send to the destination.
    cardTypes : CardType or [CardType,...] or str(s)
        Which card types are eligible for selection.
    destination : str
        One of "HAND", "USED", "FIELD" (case-insensitive). Default "HAND".
    move_leftovers_to_bottom : bool
        If True (default) move leftover cards to the bottom (ordering if >1).
        If False, return leftovers to the top of the deck in the same order.
    on_complete : callable (optional, passed via kwargs)
        Callback invoked when the whole effect finishes.

    Returns
    -------
    bool
        True if the modal opened or the effect completed (even if zero cards were moved).
        False only if there were no eligible cards and no action was required.
    """
    on_complete = kwargs.get("on_complete")

    # Normalize destination
    dest = str(destination).upper()
    if dest not in ("HAND", "USED", "FIELD"):
        raise ValueError("destination must be one of 'HAND', 'USED', or 'FIELD'")

    # 1) Clamp peek count to deck size
    deck = ctx.get_active_player().deck
    all_deck_cards = deck.get_cards_in_state(CurrentState.DECK)
    x = min(xTopCards, len(all_deck_cards))

    # 2) Peek at top X (assumes look_at_top_x returns a list of card objects without changing deck)
    top_cards = deck.look_at_top_x(x)

    def proceed_after_view(modal=None):
        # 3) Normalize cardTypes to a list of CardType enums
        types = cardTypes if isinstance(cardTypes, (list, tuple)) else [cardTypes]
        for i in range(len(types)):
            if isinstance(types[i], str):
                types[i] = CardType[types[i].upper()]

        # 4) Filter eligible TYPE cards
        eligible = [c for c in top_cards if c.card_type in types]

        # 5) If no eligible cards, either move leftovers (if requested) or return them to top, then finish
        if not eligible:
            if move_leftovers_to_bottom:
                move_cards_to_bottom(
                    ctx,
                    cards=top_cards,
                    message=f"No {types} found—moving all {len(top_cards)} cards to bottom."
                )
            #this is a short-circuit because there were no eligible cards.
            debug("[DEBUG] Short-cicuit for no eligible cards.")
            if on_complete:
                on_complete()
            return False

        # Helper: perform destination action for a single card
        def _send_card_to_destination(card):
            if dest == "HAND":
                ctx.get_active_player().add_card_to_hand(card)
                ctx.notification_manager.show(
                    "hand",
                    card_list=card, 
                    message=f"Card sent to Hand."
                )
            elif dest == "USED":
                # Simple approach as requested: set state to USED
                card.current_state = CurrentState.USED
                ctx.notification_manager.show(
                    "used",
                    card_list=card, 
                    message=f"Card sent to Used."
                )
            elif dest == "FIELD":
                # Play from deck to field without cost. We assume the function signature:
                # ctx.play_from_zone_without_cost(card, fromZone)
                # Cards are coming from the top of the deck, so fromZone is CurrentState.DECK
                try:
                    # Some implementations may expect (card, fromZone)
                    ctx.play_from_zone_without_cost(card, CurrentState.DECK)
                    ctx.notification_manager.show(
                    "center",
                    card_list=card, 
                    message=f"Card Played to Field!"
                )
                except TypeError:
                    print(TypeError)
            else:
                # Should not happen
                raise RuntimeError("Unhandled destination in _send_card_to_destination")

        #There are Eligible Cards, How Many?

        # 6) If eligible count <= Y, auto-send them all
        if len(eligible) <= yNumberToHand:

            for card in list(eligible): #add each eligible card to their destination.
                debug("[DEBUG] inside Eligible <= number to Hand")
                #We should notify via the Notification Dispatcher
                _send_card_to_destination(card)

                # remove from the peeked list so leftovers are correct
                if card in top_cards:
                    top_cards.remove(card)
                
                
            # Handle leftovers
            if len(top_cards) > 1:
                # If we are moving leftovers to bottom, allow ordering
                if move_leftovers_to_bottom:
                    def _order_and_finish(ordered):
                        ctx.get_active_player().deck.add_cards_to_bottom(ordered)
                        if on_complete:
                            on_complete()

                    ctx.modals.show_order_cards_modal(
                        card_list=top_cards,
                        callback=_order_and_finish
                    )
                else:
                    if on_complete:
                        on_complete()
                    return True
            else: #len of top_cards <= 1

                # zero or one card left
                if len(top_cards) == 1:
                    if move_leftovers_to_bottom:
                        ctx.get_active_player().deck.add_cards_to_bottom(top_cards)

                if on_complete:
                    on_complete()
                return True

            if (on_complete):
                on_complete()
            return True

        # 7) Otherwise, let the player pick Y from eligible
        def _on_pick(chosen_cards):
            """
            Callback after player selects Y cards. We:
            1) Send each chosen card to destination
            2) Remove chosen from top_cards
            3) Order/send leftovers according to move_leftovers_to_bottom
            4) Fire on_complete
            """
            # 1) send picks
            for c in chosen_cards:
                _send_card_to_destination(c)
                if c in top_cards:
                    top_cards.remove(c)

            # 2) handle leftovers after PICK CHOICE
            if len(top_cards) >= 1:
                if move_leftovers_to_bottom: #move em to the bottom!
                    def _order_and_finish(ordered):
                        ctx.get_active_player().deck.add_cards_to_bottom(ordered)
                        if on_complete:
                            on_complete()
                        return True

                    ctx.modals.show_order_cards_modal(
                        card_list=top_cards,
                        callback=_order_and_finish
                    )
            
            if on_complete:
                on_complete()
            return True

        #There are more Eligible Cards for us to choose from, so we gotta pick with a Modal!        

        # 8) Fire the pick-X modal on the eligible cards
        ctx.modals.pick_x_cards_from_card_list_modal(
            card_list=eligible,
            num_cards=yNumberToHand,
            callback=_on_pick
        )

    # Show the viewing modal first
    ctx.modals.show_card_list_modal(card_list=top_cards, callback=None, on_dismiss=proceed_after_view)

def tutor_for_X_card_type_shuffle_deck(ctx, cardType, xNumberToHand, **kwargs):
    """
    Function that allows the player to search their deck for a card of a specific type,
    add it to their hand, and then shuffle their deck.

    Parameters:
        ctx (GameContext): The game context containing references to both players and their decks.
        cardType (CardType): The type of card to search for in the deck.

    Returns:
        bool: True if the player successfully added a card to their hand, False otherwise.
    """
    debug(f"[DEBUG] TUTOR EFFECT: Searching for {xNumberToHand} {cardType}(s) card in the deck.")

    # Get all cards of the specified type from the player's deck
    matching_cards = ctx.get_active_player().deck.get_all_card_type_from_state(cardType, card_state=CurrentState.DECK)

    if not matching_cards:
        debug(f"[DEBUG] No cards of type {cardType} found in the deck.")
        return False

    # Callback to handle the player's choice
    def on_choice(chosen_card):
        ctx.get_active_player().add_card_to_hand(chosen_card)
        ctx.notify_card_draw(chosen_card)
        ctx.get_active_player().deck.shuffle()
        debug(f"[DEBUG] {chosen_card.name} added to hand and deck shuffled.")

    # Open a modal to let the player choose a card
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=matching_cards,
        num_cards=xNumberToHand,
        callback=lambda cards: on_choice(cards[0]) if cards else None
    )

    return True

def tutor_for_X_card_type_put_top(ctx, cardType, xNumberToTop, **kwargs):
    """
    Function that allows the player to search their deck for a card of a specific type,
    add it to their hand, and then shuffle their deck.

    Parameters:
        ctx (GameContext): The game context containing references to both players and their decks.
        cardType (CardType): The type of card to search for in the deck.

    Returns:
        bool: True if the player successfully added a card to their hand, False otherwise.
    """
    debug(f"[DEBUG] TUTOR EFFECT: Searching for {xNumberToTop} {cardType}(s) card in the deck, Putting on Top of Deck.")

    # Get all cards of the specified type from the player's deck
    matching_cards = ctx.get_active_player().deck.get_all_card_type_from_state(cardType, card_state=CurrentState.DECK)

    if not matching_cards:
        debug(f"[DEBUG] No cards of type {cardType} found in the deck.")
        return False

    # Callback to handle the player's choice.
    def on_choice(chosen_card):
        ctx.get_active_player().deck.add_cards_to_top(chosen_card)
        debug(f"[DEBUG] {chosen_card.name} added to top of deck.")
        #call on_complete if it exists
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete()

    # Open a modal to let the player choose a card
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=matching_cards,
        num_cards=xNumberToTop,
        callback=lambda cards: on_choice(cards[0]) if cards else None
    )

    return True

def return_from_used_pile(ctx, xNumberToHand, cardTypes, destination, **kwargs):
    """
    Function that allows the player to return X cards of specified types from their Used Pile
    to a specified destination (Hand or Deck).

    Parameters:
        ctx (GameContext): The game context containing references to both players and their decks.
        xNumberToHand (int): The number of cards to return.
        cardTypes (CardType or [CardType,…]): The type(s) of cards to return.
        destination (str): The destination to return the cards to ("HAND" or "DECK").
        *mayDecision (bool): if you want it to be a May decision.
        *on_complete (function): if you want to call a function on completion
        
    Returns:
        bool: True if the player successfully returned cards, False otherwise.
    """
    debug(f"[DEBUG] RETURN EFFECT: Returning {xNumberToHand} {cardTypes} card(s) from Used Pile to {destination}.")

    # Get all cards of the specified types from the player's Used Pile
    matching_cards = ctx.get_active_player().deck.get_all_card_type_from_state(cardTypes, card_state=CurrentState.USED)

    if not matching_cards:
        debug(f"[DEBUG] No cards of type {cardTypes} found in the Used Pile.")
        return False

    on_complete = kwargs.get("on_complete", None)
      
    # Callback to handle the player's choice
    def on_choice(chosen_cards):
        for card in chosen_cards:
            if destination.upper() == "HAND":
                ctx.get_active_player().add_card_to_hand(card)
            elif destination.upper() == "DECK":
                ctx.get_active_player().deck.add_cards_to_top(card)
        
        debug(f"[DEBUG] {len(chosen_cards)} card{'s' if len(chosen_cards) > 1 else ''} returned to {destination}.")
        if (on_complete):
            on_complete()   

    pMayDecision = False
    pTitle = f"Return {xNumberToHand} card{'s' if xNumberToHand > 1 else ''} to your {destination}."

    if 'mayDecision' in kwargs and kwargs['mayDecision'] == True:
        pMayDecision = True
        pTitle = f"Return up to {xNumberToHand} card{'s' if xNumberToHand > 1 else ''} to your {destination}."

    # Open a modal to let the player choose cards
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=matching_cards,
        num_cards=xNumberToHand,
        callback=on_choice,
        mayDecision = pMayDecision,
        title=pTitle
    )

def shuffle_in_used_pile(ctx, whichPlayer, **kwargs):
    """ Function to shuffle in all of whichPlayer's USED PILE into their Deck. Simple as that. calls on_complete if there is one.
    
    Parameters:
        whichPlayer : STRING "self" or "opponent" or "both"
    """
    all_cards = []

    #get all cards in USED for whichPlayer
    if whichPlayer == "self":
        all_cards = ctx.get_active_player().deck.get_cards_in_state("USED")
    elif whichPlayer == "opponent":
        all_cards = ctx.get_inactive_player().deck.get_cards_in_state("USED")
    elif whichPlayer == "both":
        all_cards = ctx.get_active_player().deck.get_cards_in_state("USED")
        all_cards += ctx.get_inactive_player().deck.get_cards_in_state("USED")
    else:   
        print("ERROR IN HELPERS->shuffle_in_used_pile. INCORRECT ARGUMENT")
        return False
    
    #now iterate through and make em all in DECK state, then - shuffle the deck.
    for iCard in all_cards:
        iCard.current_state = CurrentState.DECK
    
    if whichPlayer == "self":
        ctx.get_active_player().deck.shuffle()
    elif whichPlayer == "opponent":
        ctx.get_inactive_player().deck.shuffle()
    elif whichPlayer == "both":
        ctx.get_active_player().deck.shuffle()
        ctx.get_inactive_player().deck.shuffle()

    on_complete = kwargs.get("on_complete", None)
    if (on_complete):
        on_complete()  
#end shuffle_in_used_pile

def iterate_through_effects(ctx, list_of_functions, list_of_arguments, list_of_numArgs, **kwargs):
    """
    Function to iterate through a list of effect functions and execute them sequentially.
    Each function is expected to accept the game context and an optional on_complete callback.
    The args in the list must match the type required by the function exactly.

    Parameters:
        ctx (GameContext): The game context containing references to both players and their decks.
        list_of_functions (list): A list of effect functions to execute.
        list_of_arguments (list): A list of arguments corresponding to each function.
        list_of_numArgs (list): A list of integers indicating the number of arguments for each function.
        on_complete (function, optional): A callback function to be called after all effects have been processed.
    """
    debug(f"[DEBUG] Processing a list of Function Effects...")

    iteratorX:int  = -1 #set this to -1 so that the first call to advance() sets it to 0.

    def advance():
        nonlocal iteratorX
        iteratorX = iteratorX + 1
        if iteratorX < len(list_of_functions): #if iterator is less than the length of the list, we have more effects to process.

            effect = "" #in this case, effect will hold a function reference.

            effect = list_of_functions[iteratorX] #get the function reference from the list.

            #to get the effect args, we need to see how many args this effect takes.
            numArgs = list_of_numArgs[iteratorX]

            effect_args = [] #this will hold the arguments for the effect.
            for argIndex in range(numArgs): #for each argument this effect takes.
                effect_args.append(list_of_arguments[argIndex]) #get the argument from the list.            

            debug(f"[DEBUG] Advancing to effect {iteratorX + 1} of {len(list_of_functions)}: {effect.__name__} with args: {effect_args}")

            #call the FUNCTION (not an effect), passing in the context, and a callback to advance to the next effect when done.
            #we have to unpack the effect_args list to pass them as individual arguments.
            if numArgs < 2:
                #we need to handle the situation when we've used 2 arguments for the current effect, 
                #So we need to remove them from the list_of_arguments.
                #this way, the next effect will get the correct arguments.
                for _ in range(numArgs):
                    list_of_arguments.pop(0) #remove the first argument from the list.

                effect(ctx, 
                       effect_args[0], 
                       on_complete=wait_for_modal_then_advance) #ctx, int, on_complete=advance
                
            elif numArgs == 2:
                for _ in range(numArgs):
                    list_of_arguments.pop(0) #remove the first argument from the list.

                effect(ctx, 
                       effect_args[0], 
                       effect_args[1], 
                       on_complete=wait_for_modal_then_advance) #ctx, int, str, on_complete=advance
                
            elif numArgs == 3:
                for _ in range(numArgs):
                    list_of_arguments.pop(0) #remove the first argument from the list.

                effect(ctx, 
                       effect_args[0], 
                       effect_args[1], 
                       effect_args[2], 
                       on_complete=wait_for_modal_then_advance) #ctx, int, str, str, on_complete=advance
            
            elif numArgs == 4:
                for _ in range(numArgs):
                    list_of_arguments.pop(0) #remove the first argument from the list.

                effect(ctx, 
                       effect_args[0], 
                       effect_args[1], 
                       effect_args[2],
                       effect_args[3], 
                       on_complete=wait_for_modal_then_advance) #ctx, int, str, str, on_complete=advance
                
            elif numArgs == 5:
                for _ in range(numArgs):
                    list_of_arguments.pop(0) #remove the first argument from the list.

                effect(ctx, 
                       effect_args[0], 
                       effect_args[1], 
                       effect_args[2],
                       effect_args[3], 
                       effect_args[4],
                       on_complete=wait_for_modal_then_advance) #ctx, int, str, str, on_complete=advance
            
            elif numArgs == 6:
                for _ in range(numArgs):
                    list_of_arguments.pop(0) #remove the first argument from the list.

                effect(ctx, 
                       effect_args[0], 
                       effect_args[1], 
                       effect_args[2],
                       effect_args[3], 
                       effect_args[4],
                       effect_args[5],
                       on_complete=wait_for_modal_then_advance) #ctx, int, str, str, on_complete=advance
                

        if iteratorX >= len(list_of_functions) and not ctx.modals.IsModalOpen:
            debug("[DEBUG] All helper function effects processed.")
            on_complete = kwargs.get("on_complete", None)
            if (on_complete):
                on_complete()
    #end advance() function  

    def wait_for_modal_then_advance():
        if ctx.modals.IsModalOpen:
            debug("[DEBUG] helper Modal is still open. Waiting...")
            Clock.schedule_once(lambda dt: wait_for_modal_then_advance(), 0.1) # check again in 100ms
        else:
            debug("[DEBUG] helper Modal closed. Advancing...")
            Clock.schedule_once(lambda dt: advance(), 0.5) # advance in 1/2 second
    #end iterate_through_effects function.

    advance() #have to call this to start the chain...
    
def pay_or_shuffle_in(ctx, x, color, card, **kwargs):
    """
    Prompts the player with a modal asking if they want to pay x mana of the specified color.
    If the player chooses "Pay," it will attempt to spend the mana.
    If the player chooses "Shuffle In," it will shuffle the card into their deck.

    Parameters:
    x : the amount of mana they have to pay
    color : the color of mana they have to pay
    card : the card object that will be shuffled in
    on_complete : a kwarg for the function to be called upon completion.
    """
    debug(f"[DEBUG] pay_x_or_shuffle_in called: Paying {x} {color} mana or shuffling the card in.")

    # Callback to handle the player's choice
    def on_choice(choice):
        if choice == "Pay":

            if ctx.get_active_player().spend_mana(color, x):
                debug(f"[DEBUG] {x} {color} mana paid successfully!")

                on_complete = kwargs.get("on_complete", None)
                if (on_complete):
                    on_complete()
                return
            else:
                debug(f"[DEBUG] Failed to pay {x} {color} mana.")
                ctx.get_active_player().deck.shuffle_x_into_deck(card, toShuffle=True)
                debug("[DEBUG] Card shuffled back into the deck.")

                #show a modal popup to inform the player they couldn't pay the mana.
                ctx.notification_manager.show(      
                    zone="deck", 
                    message=f"Insufficient {color} mana to pay the cost. \nThe card has been shuffled back into your deck.",
                    card_list=card
                )

                on_complete = kwargs.get("on_complete", None)
                if (on_complete):
                    on_complete()
                return

        elif choice == "Shuffle In":

            ctx.get_active_player().deck.shuffle_x_into_deck(card, toShuffle=True)
            debug("[DEBUG] Card shuffled back into the deck.")
            
            #show a modal popup to inform the player they couldn't pay the mana.
            ctx.notification_manager.show(      
                    zone="deck", 
                    message=f"The card has been shuffled back into your deck.",
                    card_list=card_in_question
                )

            result["value"] = True

            on_complete = kwargs.get("on_complete", None)
            if (on_complete):
                on_complete()
            return

    def on_dismiss(): #This is called when a modal is closed.

        print("Modal was dismissed! Applying default behavior.")
        ctx.get_active_player().deck.shuffle_x_into_deck(card, toShuffle=True)

        #check for the on_complete parameter... if there is one, call it at the end!
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete()
        return

    # Create an instance of ModalHelper (or use a shared instance)
    ctx.modals.prompt_modal_choice(
        message=f"Do you want to pay {x} {color} mana?",
        options=["Pay", "Shuffle In"],
        callback=on_choice,
        dismissal_callback=on_dismiss
    )

def pay_colorList_return_bool(ctx, colorList, **kwargs):
    """
    Prompts the player with a modal asking if they want to pay a multi-color mana cost.
    If they choose "Yes, Pay", the function attempts to pay the entire cost atomically.
    If payment succeeds -> on_complete(True)
    If payment fails or they choose not to pay -> on_complete(False)

    Parameters:
        ctx : GameContext
        colorList : dict { "COLOR": amount, ... }
        on_complete : optional callback(bool)
    """

    on_complete = kwargs.get("on_complete")

    # Build readable cost text
    cost_lines = []
    for color, amt in colorList.items():
        cost_lines.append(f"{amt} {color}")
    cost_text = "\n".join(cost_lines)

    debug(f"[DEBUG] pay_colorList_return_bool called with cost:\n{cost_text}")

    # --- Internal helper: attempt atomic payment ---
    def attempt_payment():
        player = ctx.get_active_player()

        # First pass: check affordability
        for color, amt in colorList.items():
            if player.mana_pool.get(color, 0) < amt:
                debug(f"[DEBUG] Cannot afford {amt} {color}. Payment fails.")
                ctx.notification_manager.show(
                    zone="mana",
                    message=f"Insufficient mana to pay:\n{cost_text}",
                    card_list=None
                )
                if on_complete:
                    on_complete(False)
                return

        # Second pass: actually spend the mana
        for color, amt in colorList.items():
            success = player.spend_mana(color, amt)
            if not success:
                # Should never happen because we pre-checked, but safe fallback
                debug(f"[DEBUG] Unexpected failure spending {amt} {color}.")
                ctx.notification_manager.show(
                    zone="mana",
                    message=f"Unexpected mana failure while paying:\n{cost_text}",
                    card_list=None
                )
                if on_complete:
                    on_complete(False)
                return

        debug("[DEBUG] All mana paid successfully.")
        if on_complete:
            on_complete(True)
        return

    # --- Modal callbacks ---
    def on_choice(choice):
        if choice == "Yes, Pay":
            attempt_payment()
            return

        # Player chose "No, Don't Pay"
        debug("[DEBUG] Player declined to pay.")
        if on_complete:
            on_complete(False)
        return

    def on_dismiss():
        # They MUST answer — treat dismissal as refusal
        debug("[DEBUG] Modal dismissed without choice. Treating as No.")
        if on_complete:
            on_complete(False)
        return

    # --- Show modal ---
    ctx.modals.prompt_modal_choice(
        message=f"Do you want to pay the following mana cost?\n\n{cost_text}",
        options=["Yes, Pay", "No, Don't Pay"],
        callback=on_choice,
        dismissal_callback=on_dismiss
    )

def custom_question_return_choice(ctx, card, question_text, optionsList, **kwargs):
    """
    Function that pops up a Modal with a yes/no question and triggers effects based on the player's choice.
    Parameters:
        ctx (GameContext): The game context containing references to both players and their decks.
        question_text (str): The question to ask the player.
        optionsList (list): A list of option strings to present to the player.
    Returns:
        The chosen option from the optionsList.
    """
    debug(f"[DEBUG] custom_question_return_choice called: {question_text}")

    # Callback to handle the player's choice
    def on_choice(choice):
        debug(f"[DEBUG] Player chose: {choice}")
        #check for the on_complete parameter... if there is one, call it at the end!
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete(choice)
        return choice

    def on_dismiss(): #This is called when a modal is closed.

        print("Modal was dismissed! No action taken.")
        
        #check for the on_complete parameter... if there is one, call it at the end!
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete()

        return optionsList[0] #return the first option as default.

    # Create an instance of ModalHelper (or use a shared instance)
    ctx.modals.prompt_modal_choice_with_card(
        message=question_text,
        options=optionsList,
        card=card,
        callback=on_choice,
        dismissal_callback=on_dismiss
    )
