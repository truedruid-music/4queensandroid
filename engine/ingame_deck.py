from debug_log import debug
import random
from card import Card
from card import CurrentState
from card import CardType
from lxml import etree
from typing import List
import copy

import deck_power_loader

class InGameDeck:
    def __init__(self):
        self.cards: List[Card] = []  # List of Card objects in the deck
        self.deck_name = ""
        self.deck_id = ""
        # Deck Power key chosen in the deckbuilder (<deck_fx name="..."/>).
        # Always a resolved registry key; see deck_power_loader. default_power_name()
        # cannot raise, so construction is always safe.
        self.deck_fx = deck_power_loader.default_power_name()
        self.deck_owner = None
        # Multi-set index: {(set_id, card_number): Card} used to resolve deck
        # entries that carry an explicit set_identifier. Wired by callers that
        # have a set-aware card DB (see ingame_context.setup_game_state*).
        self._set_index = None

    #AKA TUCK_X
    def add_cards_to_bottom(self, cards):
        """
        Moves multiple cards to the bottom of the deck in the order they are provided.

        Parameters:
            cards (list of Card): The cards to be moved to the bottom of the deck.
        """

        if isinstance(cards, Card):
            cards = [cards]

        for card in cards:  # Iterate through the provided cards
            card.current_state = CurrentState.DECK  # Update the state to DECK to remove it from HAND.
            
            #Then check if its in our list of cards in our ingame_deck object.
            if card in self.cards: #if its already there, we remove it so we can move it to the bot.
                self.cards.remove(card) #is this good enough or do we have to check the card_ingame_identifier?
            
            # Append the card to the bottom of the list
            self.cards.append(card)
            print(f"{card} moved to the bottom of the deck.")

    #AKA FLIP_X
    def add_cards_to_top(self, cards):
        """
        Moves multiple cards to the top of the deck in the order they are provided.

        Parameters:
            cards (list of Card): The cards to be moved to the top of the deck.
        """
        #we have to make sure cards is a list
        if not isinstance(cards, list):
            cards = [cards]

        for card in reversed(cards):  # Reverse the order to preserve the input order at the top
            card.current_state = CurrentState.DECK  # Update the state to DECK
            
            # Remove the card from its current position if it's already in the deck
            if card in self.cards:
                self.cards.remove(card)
            
            # Insert the card at the top of the list (index 0)
            self.cards.insert(0, card)
            print(f"{card} moved to the top of the deck.")

    def draw_x_cards(self, x):
        """
        Draws the top x cards from the deck and moves them to the player's hand.

        Parameters:
            x (int): The number of cards to draw.

        Returns:
            list of Card: The top x cards, or an empty list if the deck is empty.
        """
        # Create an empty list to hold the drawn cards
        returnCards = []

        # Get cards in the DECK state (as the top of the deck)
        deck_cards = [card for card in self.cards if card.current_state == CurrentState.DECK]
        
        # Loop through the desired number of cards and update their state
        for i in range(x):
            if deck_cards:  # Ensure there are cards left to draw
                card = deck_cards.pop(0)  # Get the top card (physical top of the list)
                card.current_state = CurrentState.HAND  # Update its state to HAND
                returnCards.append(card)  # Add the card to the return list

        print(f"Drawing: {returnCards}")
        return returnCards  # Return the drawn cards for access
    
    def draw_x_cards_from_bottom(self, x):
        """
        Draws the bottom x cards from the deck and moves them to the player's hand.

        Parameters:
            x (int): The number of cards to draw.

        Returns:
            list of Card: The bottom x cards, or an empty list if the deck is empty.
        """
        # Create an empty list to hold the drawn cards
        returnCards = []

        # Get cards in the DECK state (as the entire deck) as a seperate list as to not disturb the original
        deck_cards = [card for card in self.cards if card.current_state == CurrentState.DECK]

        return_card_text = ""

        # Loop through the desired number of cards and update their state
        for i in range(x):
            if deck_cards:  # Ensure there are cards left to draw
                card = deck_cards.pop(-1)  # Get the bottom card (last in the list)
                card.current_state = CurrentState.HAND  # Update its state to HAND
                returnCards.append(card)  # Add the card to the return list
                return_card_text = return_card_text + f"{card.name}"
                if i < (x-1):
                    return_card_text = return_card_text + " and "

        print(f"Drawing from the bottom: {return_card_text}")
        return returnCards  # Return the drawn cards for access
    
    def shuffle(self):
        """
        Shuffles the cards in the DECK state, leaving cards in other states untouched.
        """
        # Filter cards in the DECK state
        deck_cards = [card for card in self.cards if card.current_state == CurrentState.DECK]
        
        # Shuffle only the cards in the DECK state
        random.shuffle(deck_cards)

        # Replace the deck portion of self.cards with shuffled deck cards, maintaining the order of other cards
        non_deck_cards = [card for card in self.cards if card.current_state != CurrentState.DECK]
        self.cards = deck_cards + non_deck_cards
        print("Shuffled the Deck!")

    def shuffle_x_into_deck(self, cards_to_shuffle, toShuffle=True):
        """
        Shuffles specified cards into the deck. The cards can be from any state.
        
        WARNING: with ``toShuffle=False`` this only flips the cards' state to DECK
        IN PLACE — it does NOT move them. Since ``self.cards`` is one flat list of
        all cards and draw order = DECK-state cards in list order, a card coming
        from HAND/USED (low list index) will land right back near the TOP of the
        deck. For "random position in deck" semantics use
        ``insert_cards_randomly_no_shuffle`` instead.
        
        Parameters:
            cards_to_shuffle (list of Card): The cards to shuffle into the deck.
            toShuffle (bool): Whether to shuffle the deck after adding the cards. Default is True.
        """
        # Debug: Log the function call and the number of cards being shuffled
        #This could be just 1 card, or a list of cards.
        debug(f"[DEBUG] shuffle_x_into_deck called with {(cards_to_shuffle)}.")

        #check if its 1 card, or a list
        if isinstance(cards_to_shuffle, Card):
            cards_to_shuffle = [cards_to_shuffle]  # Convert single card to list

        for card in cards_to_shuffle:
            if card in self.cards:  # Ensure the card is part of the game's cards
                card.current_state = CurrentState.DECK  # Update the state to DECK
                debug(f"[DEBUG] Card {card.name} updated to DECK state.")
            else:
                # If the card isn't already part of the game's cards, add it to the deck
                self.cards.append(card)
                card.current_state = CurrentState.DECK
                debug(f"[DEBUG] Card {card.name} added to deck and updated to DECK state.")

        # Filter out all cards in DECK state and shuffle them, if toShuffle is true
        if toShuffle:
            self.shuffle()  # Shuffle the deck

        # Debug: Log the shuffle action
        debug("[DEBUG] Deck shuffled after adding specified cards.")

    def insert_card_top_x(self, card, x):
        """
        Randomly inserts a given card into the top X cards of the deck, 
        while updating its state to DECK.

        Parameters:
            card (Card): The card to be inserted.
            x (int): The number of top cards to consider for insertion.
        """
        # Debug: Log the function entry and parameters
        debug(f"[DEBUG] insert_card_top_x called with card: {card.name}, x: {x}")

        # Update the card's state to DECK
        card.current_state = CurrentState.DECK
        debug(f"[DEBUG] Updated {card.name} state to DECK.")

        # Get the current deck cards to determine valid positions
        deck_cards_count = len([c for c in self.cards if c.current_state == CurrentState.DECK])
        debug(f"[DEBUG] Current number of cards in DECK state: {deck_cards_count}")

        # Calculate a random position within the top X cards of the deck
        position = random.randint(0, min(x, deck_cards_count))
        debug(f"[DEBUG] Calculated random position for insertion: {position}")

        # Insert the card into the appropriate position
        self.cards.insert(position, card)
        debug(f"[DEBUG] {card.name} inserted into position {position} in the deck.")

    def insert_card_x_from_top(self, card, x_from_top):
        """
        Insert `card` so that it is the Xth card from the top among cards
        currently in the DECK state.

        Parameters
        - card: Card instance to place into the deck.
        - x_from_top: 1-based position from the top (1 = top, 4 = 4th from top).

        Behavior
        - If the card already exists in deck.cards it will be removed first.
        - The card's current_state will be set to CurrentState.DECK.
        - The insertion is performed among the subset of cards whose
          current_state == CurrentState.DECK, preserving their relative order.
        - Non-DECK cards keep their original relative order and remain in the
          global deck.cards list; the DECK-state block is replaced with the
          new ordering.
        - If x_from_top is greater than the number of DECK-state cards + 1,
          the card is placed at the bottom of the DECK (i.e., appended).
        - Returns the 0-based index within the DECK-state ordering where the
          card was inserted.
        """
        # Defensive normalize
        if x_from_top < 1:
            x_from_top = 1

        # Remove card if present anywhere in the global list
        if card in self.cards:
            self.cards.remove(card)

        # Ensure card is marked as DECK
        card.current_state = CurrentState.DECK

        # Extract current DECK-state cards in their existing relative order
        deck_state_cards = [c for c in self.cards if c.current_state == CurrentState.DECK]

        # Compute insertion index among DECK-state cards (0-based)
        insert_index = min(x_from_top - 1, len(deck_state_cards))

        # Insert the card into the DECK-state ordering
        deck_state_cards.insert(insert_index, card)

        # Preserve non-DECK cards in their original relative order
        non_deck_cards = [c for c in self.cards if c.current_state != CurrentState.DECK]

        # Rebuild global card list: keep non-DECK cards in original order,
        # then append the newly ordered DECK-state cards.
        self.cards = non_deck_cards + deck_state_cards

        return insert_index

    def get_number_of_cards_in_state(self, state="DECK"):
        """
        Returns the current number of cards in the specified state.
        This gets called 30 fps, its inside the main game loop, so keep it efficient.

        Parameters:
            state (CurrentState): The state to filter cards by (e.g., DECK, HAND, USED, EXILE).

        Returns:
            int: The number of cards in the specified state.
        """
        #handle whether state is passed as a string or CurrentState
        if isinstance(state, str):
            state = CurrentState[state.upper()] 

        # Filter cards by the provided state and return their count
        count = len([card for card in self.cards if card.current_state == state])
        
        # Debug: Log the count of cards in the specified state
        #debug(f"[DEBUG] Number of cards in {state.value} state: {count}")
        
        return count
    
    def get_number_of_cards_in_state_with_type(self, state, type):
        """
        Returns the current number of cards in the specified state, given a type.

        Parameters:
            state (CurrentState): The state to filter cards by (e.g., DECK, HAND, USED, EXILE).
            type (CardType): The type to filter cards by (e.g., HEROINE, ACTION, EVENT, ITEM, CHARM).

        Returns:
            int: The number of cards in the specified state.
        """
        # Filter cards by the provided state and type, then return their count
        
        count = len([card for card in self.cards if card.current_state == state and card.card_type == type])
        
        # Debug: Log the count of cards in the specified state
        #debug(f"[DEBUG] Number of cards in {state.value} of state, with type {type.value}: {count}")
        
        return count

    def look_at_top_x(self, numOfCards):
        """
        Returns a list of the top x cards in the DECK state for the player to view and interact with.

        Parameters:
            numOfCards (int): The number of cards to retrieve.

        Returns:
            list of Card: The top x cards in the DECK state.
        """
        # Filter only cards in the DECK state
        deck_cards = [card for card in self.cards if card.current_state == CurrentState.DECK]

        # Debug: Log the number of cards available in the DECK state
        debug(f"[DEBUG] Number of cards in DECK state: {len(deck_cards)}")
        
        # Slice the top x cards from the filtered deck list
        returnCards = deck_cards[:numOfCards]

        # Debug: Log the cards being returned
        debug(f"[DEBUG] Returning the top {len(returnCards)} card(s) from the DECK:")
        for card in returnCards:
            print(f"    - {card.name}")

        return returnCards
    
    def randomly_discard_x_cards(self, x):
        """
        Randomly discards up to X cards from the player's HAND and moves them to the USED pile.

        Parameters:
            x (int): The number of cards to discard.

        Returns:
            list of Card: The discarded cards, or an empty list if no cards are in HAND.
        """
        # Filter cards in HAND state
        hand_cards = [card for card in self.cards if card.current_state == CurrentState.HAND]

        # Debug: Log the number of cards available in HAND
        debug(f"[DEBUG] Number of cards in HAND: {len(hand_cards)}")

        if not hand_cards:  # No cards in HAND to discard
            debug("[DEBUG] No cards in HAND to discard.")
            return []

        # Determine the actual number of cards to discard
        discard_count = min(x, len(hand_cards))
        debug(f"[DEBUG] Attempting to discard {discard_count} card(s).")

        # Randomly select the cards to discard
        discarded_cards = random.sample(hand_cards, discard_count)

        # Update the state of each discarded card to USED
        for card in discarded_cards:
            card.current_state = CurrentState.USED
            debug(f"[DEBUG] Discarded card: {card.name} moved to USED pile.")

        return discarded_cards
    
    def discard_specific_cards(self, cards_to_discard):
        """
        Discards specific cards from the player's HAND and moves them to the USED pile.

        Parameters:
            cards_to_discard (list of Card): The specific cards to be discarded.

        Returns:
            list of Card: The cards that were successfully discarded.
        """
        # Debug: Log the function entry and parameters
        debug(f"[DEBUG] discard_specific_cards called with {len(cards_to_discard)} card(s).")

        discarded_cards = []

        for card in cards_to_discard:
            if card in self.cards and card.current_state == CurrentState.HAND:
                # Update the card's state to USED
                card.current_state = CurrentState.USED
                discarded_cards.append(card)
                debug(f"[DEBUG] Card discarded: {card.name} moved to USED pile.")
            else:
                debug(f"[DEBUG] Card {card.name} not in HAND and could not be discarded.")

        # Debug: Log summary of discarded cards
        debug(f"[DEBUG] {len(discarded_cards)} card(s) successfully discarded.")

        return discarded_cards
    
    def get_cards_in_state(self, *states):
        """
        Retrieves all cards whose current_state matches any of the given states.
        Accepts enum members, strings, lists, or mixed input.
        """

        # Flatten lists inside *states
        flat_states = []
        for st in states:
            if isinstance(st, list) or isinstance(st, tuple) or isinstance(st, set):
                flat_states.extend(st)
            else:
                flat_states.append(st)

        # Normalize
        normalized_states = set()

        for st in flat_states:
            if st is None:
                continue

            if hasattr(st, "value"):
                normalized_states.add(st.value)
            elif isinstance(st, str):
                normalized_states.add(st.upper())
            else:
                normalized_states.add(st)

        matching_cards = []

        for card in self.cards:
            cs = card.current_state

            if hasattr(cs, "value"):
                cs_norm = cs.value
            elif isinstance(cs, str):
                cs_norm = cs.upper()
            else:
                cs_norm = cs

            if cs_norm in normalized_states:
                matching_cards.append(card)

        # Debug: if we're returning more than 1 card with the same name, warn
        name_counts = {}
        for card in matching_cards:
            name_counts[card.card_ingame_identifier] = name_counts.get(card.card_ingame_identifier, 0) + 1
        duplicates = {cid: count for cid, count in name_counts.items() if count > 1}
        if duplicates:
            print(f"[WARNING] get_cards_in_state found duplicate card IDs: {duplicates}")

        return matching_cards

    def insert_cards_randomly_no_shuffle(self, cards_to_insert):
        """
        Randomly inserts specified cards into the deck without shuffling the deck.

        Each card lands uniformly across every gap of the current list (including
        top and bottom). Cards already in the deck are removed from their old
        position before the roll, so the range is exactly the number of remaining
        cards.

        Parameters:
            cards_to_insert (list of Card): The cards to insert into the deck.
        """
        import random

        # Accept single Card for convenience (match add_cards_to_bottom/shuffle_x_into_deck)
        if isinstance(cards_to_insert, Card):
            cards_to_insert = [cards_to_insert]

        # Debug: Log the function call and the number of cards to insert
        debug(f"[DEBUG] insert_cards_randomly called with {len(cards_to_insert)} card(s).")

        for card in cards_to_insert:
            # Update the state of the card to DECK
            card.current_state = CurrentState.DECK
            debug(f"[DEBUG] Card {card.name} updated to DECK state.")

            # Remove the card from its current position FIRST, then roll, so the
            # roll range is exactly the number of remaining cards. (Rolling before
            # removal included the card's own slot in the range, skewing the
            # distribution and making the bottom slot slightly more likely.)
            if card in self.cards:
                self.cards.remove(card)

            # Determine a random position in the deck (0..len inclusive = every
            # gap including top and bottom)
            random_position = random.randint(0, len(self.cards))
            debug(f"[DEBUG] Random position for {card.name}: {random_position}")

            # Insert the card at the random position
            self.cards.insert(random_position, card)
            debug(f"[DEBUG] Card {card.name} inserted into position {random_position}.")

        # Debug: Log completion
        debug(f"[DEBUG] All {len(cards_to_insert)} card(s) successfully inserted into the deck.")
    
    def return_x_from_used_to_hand(self, x):
        """
        Returns X specified cards from the USED pile to the player's HAND.

        Parameters:
            x (list of cards): The cards to return to the HAND state

        Returns:
            list of Card: The cards returned to the HAND, or an empty list if no cards are in USED.
        """
        # Update the state of each card to HAND
        for card in x:
            card.current_state = CurrentState.HAND
            debug(f"[DEBUG] Card returned to HAND: {card.name}")

        return x
    
    def move_cards_to_state(self, cards, targetState):
        """
        Moves multiple cards to the top of the deck in the order they are provided.

        Parameters:
            cards (list of Card): The cards to be moved to the top of the deck.
        """
        #we have to make sure cards is a list
        if not isinstance(cards, list):
            cards = [cards]

        #and handle the state being a string
        if isinstance(targetState,str):
            targetState=CurrentState[targetState.upper()]

        for card in reversed(cards):  # Reverse the order to preserve the input order at the top
            #then make sure its in the deck array already, if not, add it.
            card_already_in_deck = card in self.cards
            if not card_already_in_deck:
                self.cards.append(card) #add it to the DECK!
                debug(f"[DEBUG] Card {card.name} was not in deck.cards; ADDING IT. New total: {len(self.cards)}")
            else:
                debug(f"[DEBUG] Card {card.name} already in deck.cards; just updating state")

            card.current_state = targetState  # Update the state to TARGET
            
            debug(f"[DEBUG] {card.name} moved to the {targetState}.")

    def get_all_card_type_from_state(self, card_type, card_state=CurrentState.DECK):
        """
        Returns a list of all cards of the specified type that are currently in the DECK state.

        Parameters:
            card_type (CardType): The type of cards to filter for (e.g., HEROINE, ACTION, EVENT, ITEM). Can be a list.

        Returns:
            list of Card: A list of all cards of the specified type in the DECK state.
        """
        # Filter cards by both type and requested state
        matching_cards = []

        #first, handle whether card_state is a proper CurrentState enum.
        if isinstance(card_state, str):
            card_state = CurrentState[card_state.upper()]

        # Normalize card_type to a list of CardType enums
        def normalize_card_types(ct):
            if isinstance(ct, str):
                return [CardType[ct.upper()]]
            elif isinstance(ct, CardType):
                return [ct]
            elif isinstance(ct, list):
                result = []
                for c in ct:
                    if isinstance(c, str):
                        result.append(CardType[c.upper()])
                    elif isinstance(c, CardType):
                        result.append(c)
                    # Ignore invalid types silently or raise error if needed
                return result
            else:
                raise ValueError(f"Invalid card_type: {ct}")

        _theTypes = normalize_card_types(card_type)

        #now, if _theTypes is only len = 1, we can do a simple filter
        if len(_theTypes) == 1:
            matching_cards = [card for card in self.cards if card.current_state == card_state and card.card_type == _theTypes[0]]
        elif len(_theTypes) > 1:
            matching_cards = [card for card in self.cards if card.current_state == card_state and card.card_type in _theTypes]
        elif len(_theTypes) == 0:
            debug("[DEBUG] No card types provided to match.")
            return []  #no types to match, return empty list

        # Debug: Log the number of matching cards
        debug(f"[DEBUG] Found {len(matching_cards)} card(s) of type {card_type} in {card_state} state.")

        return matching_cards
    
    def get_all_card_type_and_color_from_state(self, card_type, color, card_state=CurrentState.DECK):
        """
        Returns all cards of the specified type(s) AND containing the specified color
        in their mana cost fields.

        Parameters:
            card_type : CardType, str, or list of either
            color : str (e.g., "BLACK", "GREEN")
            card_state : CurrentState or str

        Returns:
            list[Card] : matching cards
        """

        # -----------------------------
        # Normalize card_state
        # -----------------------------
        if isinstance(card_state, str):
            card_state = CurrentState[card_state.upper()]

        # -----------------------------
        # Normalize card_type(s)
        # -----------------------------
        def normalize_card_types(ct):
            if isinstance(ct, str):
                return [CardType[ct.upper()]]
            elif isinstance(ct, CardType):
                return [ct]
            elif isinstance(ct, list):
                result = []
                for c in ct:
                    if isinstance(c, str):
                        result.append(CardType[c.upper()])
                    elif isinstance(c, CardType):
                        result.append(c)
                return result
            else:
                raise ValueError(f"Invalid card_type: {ct}")

        type_list = normalize_card_types(card_type)

        # -----------------------------
        # Normalize color
        # -----------------------------
        if not isinstance(color, str):
            raise ValueError("color must be a string like 'BLACK' or 'GREEN'")

        color = color.upper()

        # Map color → card attribute
        color_attr_map = {
            "WHITE": "white_cost",
            "BLACK": "black_cost",
            "PINK":  "pink_cost",
            "GREEN": "green_cost",
            "BLUE":  "blue_cost",
        }

        if color not in color_attr_map:
            raise ValueError(f"Invalid color '{color}'. Must be one of: {list(color_attr_map.keys())}")

        cost_attr = color_attr_map[color]

        # -----------------------------
        # Filter cards
        # -----------------------------
        matching_cards = []

        for card in self.cards:
            if card.current_state != card_state:
                continue

            # Type check
            if card.card_type not in type_list:
                continue

            # Color check (must have cost > 0)
            if getattr(card, cost_attr, 0) > 0:
                matching_cards.append(card)

        debug(f"[DEBUG] Found {len(matching_cards)} card(s) of type {card_type} "
            f"with color {color} in state {card_state}.")

        return matching_cards

    def tutor_card_by_id(self, card_id):
        """
        Searches for a specific card in the DECK state by its unique card_ingame_identifier 
        and moves it to the HAND state.

        Parameters:
            card_id (str): The unique identifier of the card to be tutored.

        Returns:
            Card: The tutored card if found, or None if no matching card is in the DECK state.
        """
        # Debug: Log the function call and the ID being searched
        debug(f"[DEBUG] tutor_card_by_id called with card_id: {card_id}")

        # Search for the card in DECK state
        for card in self.cards:
            if card.current_state == CurrentState.DECK and card.card_ingame_identifier == card_id:
                # Update the state to HAND
                card.current_state = CurrentState.HAND
                debug(f"[DEBUG] Card found and tutored: {card.name} moved to HAND state.")
                return card

        # Debug: Log if no matching card is found
        debug(f"[DEBUG] No card with ID {card_id} found in DECK state.")
        return None
    
    def tutor_card_by_number(self, card_number):
        """
        Searches for a specific card in the DECK state by its unique card_number 
        and moves it to the HAND state.

        Parameters:
            card_number (int): The unique number of the card to be tutored.

        Returns:
            Card: The tutored card if found, or None if no matching card is in the DECK state.
        """
        # Debug: Log the function call and the number being searched
        debug(f"[DEBUG] tutor_card_by_number called with card_number: {card_number}")

        # Search for the card in DECK state
        for card in self.cards:
            if card.current_state == CurrentState.DECK and card.card_number == card_number:
                # Update the state to HAND
                card.current_state = CurrentState.HAND
                debug(f"[DEBUG] Card found and tutored: {card.name} moved to HAND state.")
                return card

        # Debug: Log if no matching card is found
        debug(f"[DEBUG] No card with number {card_number} found in DECK state.")
        return None

    def toggle_silence_card(self, card):
        """
        Toggles the is_silenced field of a card in the FIELD state.

        Parameters:
            card (Card): The card to toggle silence for.

        Returns:
            bool: The updated value of the is_silenced field.
        """
        # Check if the card is in the FIELD state
        if card.current_state == CurrentState.FIELD:
            # Toggle the is_silenced field
            card.is_silenced = not card.is_silenced

            # Debug: Log the change
            debug(f"[DEBUG] Card {card.name} in FIELD state toggled to is_silenced={card.is_silenced}.")
            
            # Return the updated value
            return card.is_silenced
        else:
            # Debug: Log error if card is not in FIELD state
            debug(f"[DEBUG] Card {card.name} is not in FIELD state. Current state: {card.current_state.value}.")
            return None

    def __str__(self):
        """
        Returns a string representation of the deck.
        
        Returns:
            str: A string representing the number of cards in the deck.
        """
        return f"Deck with {len(self.cards)} cards."

    def build_from_card_numbers(self, card_numbers, card_db, player_owner):
        """Build a deck from a list of (card_number, quantity) tuples.

        This is used by the multiplayer client to construct the opponent's
        deck from card data received over the wire, avoiding the need to
        read the opponent's local player_decks.xml.

        Parameters:
            card_numbers (list of tuple): [(card_number, quantity), ...]
            card_db (dict): A dictionary mapping card numbers to Card objects.
            player_owner (Player): The player who owns this deck.
        """
        try:
            self.deck_owner = player_owner
            self.deck_name = "Opponent's Deck"
            self.deck_id = "network"

            for card_number, quantity in card_numbers:
                card_number = int(card_number)
                quantity = int(quantity)

                if card_number not in card_db:
                    raise KeyError(f"Card number {card_number} not found in card_db")

                template = card_db[card_number]
                if not isinstance(template, Card):
                    raise TypeError("card_db entries must be Card instances.")

                for _ in range(quantity):
                    new_card = template.clone(quantity=1)
                    new_card.owner = player_owner
                    self.cards.append(new_card)

            print(f"Network deck built with {len(self.cards)} cards.")

        except Exception as e:
            print(f"Error building network deck: {e}")

        return self

    def load_deck(self, deck_id, card_db, player_owner, deck_player_id='1'):
        """ Loads the players deck from a given deck id and the card_db dictionary.
        It creates clones of the card templates in card_db to populate the deck's cards list.
        Parameters:
            deck_id (str): The ID of the deck to load.
            card_db (dict): A dictionary mapping card numbers to Card objects (templates)."""
        try:
            self.deck_owner = player_owner
            player_id = str(deck_player_id)
            deck_nodes = []
            import game_assets
            # Try player decks bytes first, then default decks bytes
            for decks_data in [game_assets.read_player_decks_xml(), game_assets.default_decks_bytes()]:
                parsed = etree.fromstring(decks_data)
                deck_nodes = parsed.xpath(f"//deck[@player_id='{player_id}' and @deck_id='{deck_id}']")
                if deck_nodes:
                    break
            if not deck_nodes and player_id != '1':
                # Backward compatibility for legacy decks stored as player_id=1.
                for decks_data in [game_assets.read_player_decks_xml(), game_assets.default_decks_bytes()]:
                    parsed = etree.fromstring(decks_data)
                    deck_nodes = parsed.xpath(f"//deck[@player_id='1' and @deck_id='{deck_id}']")
                    if deck_nodes:
                        break
            if not deck_nodes:
                raise ValueError(f"No deck found for deck_id: {deck_id} and player_id: {player_id}")

            deck_node = deck_nodes[0]
            self.deck_name = deck_node.get('deck_name', '')
            self.deck_id = deck_id

            # Deck Power: <deck_fx name="..."/>. Missing or unrecognised values
            # fall back to the default so pre-feature decks keep working.
            fx_node = deck_node.find('deck_fx')
            self.deck_fx = deck_power_loader.resolve_power(
                fx_node.get('name') if fx_node is not None else None
            )

            for iCard in deck_node.xpath('card'):
                card_number_str = iCard.get('card_number')
                qty_str = iCard.get('quantity', '1')
                card_type_str = iCard.get('type', '')
                set_id_str = iCard.get('set_identifier', '')

                if card_number_str is None:
                    raise ValueError("card_number missing in player_deck.xml")

                number = int(card_number_str)
                quantity = int(qty_str)

                # Multi-set deck support: when a card entry carries an explicit
                # set_identifier, resolve the template set-aware (so SET2 cards
                # with colliding numbers never fall through to SET1). Entries
                # without one keep the legacy flat (SET1-first) lookup.
                template = None
                if set_id_str and hasattr(self, "_set_index") and self._set_index:
                    template = self._set_index.get((set_id_str.upper(), number))
                if template is None:
                    if number not in card_db:
                        raise KeyError(f"Card number {number} not found in card_db")
                    template = card_db[number]
                if not isinstance(template, Card):
                    raise TypeError("card_db entries must be Card instances. You fucked up.")

                # Do not mutate the template; use a local variable for quantity
                for _ in range(quantity):
                    new_card = template.clone(quantity=1)
                    # If you need to set runtime-only fields from the player_deck entry:
                    new_card.card_type = CardType(card_type_str.upper()) if card_type_str else new_card.card_type
                    new_card.owner = player_owner
                    self.cards.append(new_card)

            print(f"Deck {deck_id} loaded successfully.")

        except Exception as e:
            print(f"Error loading deck: {e}")

        return self
    #end load_deck function()

#end ingame_deck.py