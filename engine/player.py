from debug_log import debug
from ingame_deck import InGameDeck
from card import Card
from card import CurrentState
from card import CardType
from modal_example import Modal_Helper

import deck_power_loader

# Ultimate fallback if deck_powers.json cannot be read at all.
DECK_POWER_DEFAULT = deck_power_loader.FALLBACK_POWER

# Global debug toggle used by gameplay/UI gates.
DEBUG_MODE = False

class Player:
    """
    Represents a player in the game, managing their deck, mana, heroines, and turn
    """

    def __init__(self, name):
        self.name = name
        self.deck = InGameDeck()  # Single point of card management

        # Mana and Heroines remain for tracking purposes
        self.mana = {
            "WHITE": 0,
            "BLACK": 0,
            "PINK": 0,
            "GREEN": 0,
            "BLUE": 0,
            "YELLOW": 0
        }
        self.mana_pool = self.mana.copy() # Temporary mana pool for the turn

        self.played_item_this_turn = False

        # Bonus Item plays for this turn (SET2 trio actions: Verdant Horizons 47,
        # Sunset Picnic 57). Each grant allows one additional Item play beyond
        # the normal once-per-turn limit. Reset at the owner's turn start.
        self.extra_item_plays = 0

        # Spark Counter (SET2): starts at 0, +1 every time this player plays a card.
        self.spark_counter = 0

        # Surge / temporary-mana trackers (SET2): reset at the owner's turn start.
        self.temp_mana_gained_this_turn = 0
        self.temp_mana_spent_this_turn = 0

        # Temporary Girl Mana credit (SET2): "Temporarily Gain 1 Girl Mana" adds
        # to this for the turn; girl_cost is satisfied by heroines + credit.
        self.temporary_girl_credit = 0

        # Effect-lock counter (SET2 Security Keycard): while > 0, this player's
        # next triggered effect is skipped instead of resolving.
        self.effect_lock_remaining = 0

        # Deck Power (deck-powers-spec.md): the deck-attached activated ability.
        # `deck_power` is resolved from the loaded deck's <deck_fx> at match setup;
        # `deck_power_used_this_round` is the once-per-round latch, cleared at the
        # owner's turn start (see process_sot_effects).
        self.deck_power = DECK_POWER_DEFAULT
        self.deck_power_used_this_round = False

        self.next_cost_adjustments = {
                                        "HEROINE": 0,
                                        "ACTION": 0,
                                        "ITEM": 0,
                                        "EVENT": 0,
                                        "CHARM": 0
                                    }

        self.num_heroines = 0  # Default number of heroines
        self.repeat_factor = 0 #initial repeat factor, to be incremented by effects

        self.hand_limit = 7 #Max cards in Hand at end of turn. this can get changed by card effects.

        # Optional callbacks for quest progress tracking
        self._on_mana_gained_hook = None
        self._on_mana_capacity_gained_hook = None
        self._on_temp_mana_gained_hook = None

    def process_sot_effects(self):
        """
        Processing Things that happen at the Start of a Players turn.
        #1 Refills the Mana.
        #2 Sets Played Item this turn to FALSE
        """
        #Process all the effects in the SOT effects; not related to Cards
        debug(f"[DEBUG] Player {self.name} processing player-specific SOT Effects...")

        #The first thing we should do is Refill our Mana at the start of turn, 
        self.refill_mana()
        #Reset the Item played variable.
        self.played_item_this_turn = False
        #Reset the bonus Item-play grants (SET2 trio actions 47/57).
        self.extra_item_plays = 0
        #Reset per-turn SET2 state: surge trackers, temporary girl credit, and
        #decrement the effect-lock counter (it expires at the owner's turn start).
        self.temp_mana_gained_this_turn = 0
        self.temp_mana_spent_this_turn = 0
        self.temporary_girl_credit = 0
        # Spark Counter (SET2): "Spark is how many cards you've played this
        # turn" — reset to 0 at the owner's turn start so the threshold is
        # per-turn, not match-long. Cards that grant +1/+2 Spark at SOT run
        # AFTER this reset (via the SOT effect queue).
        self.spark_counter = 0
        # Deck Power: once per round, refreshed at the owner's turn start. This is
        # the only reset point, which is correct whether the player spent it on
        # their own turn or during the opponent's COUNTER_OP.
        self.deck_power_used_this_round = False
        if self.effect_lock_remaining > 0:
            self.effect_lock_remaining -= 1
            if self.effect_lock_remaining <= 0:
                debug(f"[DEBUG] {self.name}'s effect lock expired.")
        

    def process_eot_effects(self):
        """ Currently only checks to see if the player has more than 7 cards in hand, and if so, prompts them to discard down to 7."""
        debug(f"[DEBUG] {self.name} processing EOT Effects...")

        #implement code to process any EOT effects specific to a player here.. Not related to a card.

        #we should check if we have any temporary mana, and remove it. We can do this by seeing if any of our mana_pool values are greater than the mana values

        #LASTLY We should check and discard cards if we have more than self.hand_limit
        self.cleanup_mana() 
        self.cleanup_discard()

    def refill_mana(self):
        """
        Initializes the mana pool at the start of a turn based on current available mana.
        """
        self.mana_pool = self.mana.copy()  # Create a temporary mana pool from current mana
        debug(f"[DEBUG] Mana pool refilled for the turn: {self.mana_pool}")

    def cleanup_mana(self):
        """we should check if we have any temporary mana, and remove it. We can do this by seeing if any of our mana_pool values are greater than the mana values"""
        for color in self.mana:
            if self.mana_pool[color] > self.mana[color]:
                self.mana_pool[color] = self.mana[color]
        return
    #end cleanup_mana

    def cleanup_discard(self):
        """ Function to call at the end of the turn to check for any discards.
            Fires after all other effects.
        """
        num_cards_in_hand = self.deck.get_number_of_cards_in_state(CurrentState.HAND)
        if num_cards_in_hand < self.hand_limit+1:
            debug(f"[DEBUG] {self.name} has {num_cards_in_hand} cards in hand, no need to discard.")
            return 
        else:
            num_to_discard = num_cards_in_hand - self.hand_limit
            # open up the modal with the cards in hand, and have them select num_to_discard cards
            if not self.name == "OP":
                # Use the shared game modal helper when available so phase-advance
                # logic can correctly detect that a modal is still open.
                modals = getattr(self, "modals", None) or Modal_Helper()
                cards_in_hand = self.deck.get_cards_in_state(CurrentState.HAND)
                debug(f"[DEBUG] {self.name} has {num_cards_in_hand} cards in hand, need to discard {num_to_discard}.")

                modals.pick_x_cards_from_card_list_modal(
                    num_cards=num_to_discard,
                    card_list=cards_in_hand,
                    title=f"Cleanup Phase.\nDiscard {num_to_discard} cards.",
                    callback=self._make_discard_callback()
                    )
            else:
                # AI player: discard automatically without showing a modal
                from ai_effects_helpers import ai_discard

                class _AIPlayerContext:
                    def __init__(self, player):
                        self._player = player

                    def get_active_player(self):
                        return self._player

                    def get_inactive_player(self):
                        return None

                ai_ctx = _AIPlayerContext(self)
                ai_discard(ai_ctx, num_to_discard, whichPlayer="self", isRandom=False)
                return
    #end cleanup_discard

    def _make_discard_callback(self):
        """Return a discard callback that also notifies any registered discard hook."""
        def _discard(cards):
            self.deck.discard_specific_cards(cards)
            hook = getattr(self, "_on_discard_hook", None)
            if hook and cards:
                hook(len(cards))
        return _discard

    def spend_mana(self, color, amount):
        """
        Spends mana from the temporary mana pool during the turn.

        Parameters:
            color (str): The color of mana to spend.
            amount (int): The amount of mana to spend.

        Returns:
            bool: True if the mana was successfully spent, False otherwise.
        """
        if self.mana_pool.get(color, 0) >= amount:
            # Track how much of this spend came from TEMPORARY mana (pool above
            # the base capacity) so SET2 Surge-spent effects can read it.
            temp_portion = max(0, self.mana_pool[color] - self.mana.get(color, 0))
            self.temp_mana_spent_this_turn += min(amount, temp_portion)
            self.mana_pool[color] -= amount  # Deduct mana from the pool
            debug(f"[DEBUG] Spent {amount} {color} mana. Remaining in pool: {self.mana_pool[color]}")
            return True
        else:
            debug(f"[DEBUG] Insufficient {color} mana to spend {amount}.")
            return False

    def draw_card(self):
        """
        Draws the top card from the deck (cards in DECK state) and updates its state to HAND.
        """
        card = self.deck.draw_x_cards(1)  # Use InGameDeck logic to draw cards
        #if card:
            #debug(f"[DEBUG] {self.name} drew card: {card[0].name}")
        #else:
           #debug(f"[DEBUG] Deck is empty.")
        return card
    
    def add_card_to_hand(self, card):
        """
        Changes a cards state to HAND, effectively adding it to the player's hand.
        """
        #change the state to HAND
        card.current_state = CurrentState.HAND

        return card
    
    def check_next_cost_and_adjust(self, card, base_costs, on_complete):
        """
        Async/modal-gated cost adjustment handler for NEXT-cost effects.

        Parameters
        ----------
        card : Card
            The card being played.

        base_costs : dict
            The original mana cost of the card.

        on_complete : callable(adjusted_costs)
            Callback invoked once the adjusted costs are finalized.
            adjusted_costs is a dict of color → cost.
        """
        modals = Modal_Helper()
        pRole = card.card_type
        adjustment = self.next_cost_adjustments.get(pRole.value, 0)
        # ------------------------------------------------------------
        # No adjustment? Just return base costs immediately.
        # ------------------------------------------------------------
        if adjustment <= 0:
            on_complete(base_costs)
            return

        # Identify which colors CAN be reduced (cost > 0)
        valid_colors = [c for c, v in base_costs.items() if v > 0]

        # If no valid colors, adjustment cannot apply
        if not valid_colors:
            on_complete(base_costs)
            return

        # ------------------------------------------------------------
        # PREVIEW: compute all possible adjusted cost sets
        # ------------------------------------------------------------
        possible_costs = {}
        for color in valid_colors:
            preview = base_costs.copy()
            preview[color] = max(0, preview[color] - adjustment)
            possible_costs[color] = preview

        # ------------------------------------------------------------
        # Determine which choices make the card affordable
        # ------------------------------------------------------------
        affordable_choices = []
        for color, preview in possible_costs.items():
            if self.can_afford_cost(preview, card.girl_cost):
                affordable_choices.append(color)

        # ------------------------------------------------------------
        # If NO choices make the card playable → do NOT consume adjustment
        # ------------------------------------------------------------
        if not affordable_choices:
            debug(f"[DEBUG] No affordable adjusted costs for {card.name}.")
            on_complete(base_costs)
            return

        # ------------------------------------------------------------
        # If EXACTLY ONE choice works → auto-apply it
        # ------------------------------------------------------------
        if len(affordable_choices) == 1:
            chosen = affordable_choices[0]
            final_costs = possible_costs[chosen]
            debug(f"[DEBUG] Auto-applying cost adjustment to {chosen}.")
            self.next_cost_adjustments[pRole.value] = 0
            on_complete(final_costs)
            return

        # ------------------------------------------------------------
        # MULTIPLE valid choices → ask the player
        # ------------------------------------------------------------
        def callback(chosen_color):
            if chosen_color not in affordable_choices:
                chosen_color = affordable_choices[0]  # fallback

            final_costs = possible_costs[chosen_color]
            debug(f"[DEBUG] Player chose {chosen_color} for cost adjustment.")
            self.next_cost_adjustments[pRole.value] = 0
            on_complete(final_costs)

        def on_dismiss():
            # fallback to first affordable choice
            chosen_color = affordable_choices[0]
            final_costs = possible_costs[chosen_color]
            debug(f"[DEBUG] Modal dismissed. Defaulting to {chosen_color}.")
            self.next_cost_adjustments[pRole.value] = 0
            on_complete(final_costs)

        modals.prompt_modal_choice(
            message=f"Select a color to reduce by {adjustment}",
            options=affordable_choices,
            callback=callback,
            dismissal_callback=on_dismiss
        )

    def reduce_next_cost(self, pRole, pValue):
        """
        Reduces the next cost adjustment for the given card type (pRole)
        by subtracting pValue from its current adjustment value.

        Parameters:
            pRole (str): The card type for which the cost is to be reduced. Options are: "HEROINE","ACTION","ITEM",or "EVENT"
            pValue (int): The value to adjust from the cost adjustment. A positive value increases, a negative decreases.

        Returns:
            bool: True if the adjustment was made successfully, False otherwise.
        """
        debug(f"[DEBUG] Reduce Next Cost called with {pRole} for {pValue}")

        current_adj = self.next_cost_adjustments[pRole]
        new_adj = current_adj + pValue
        self.next_cost_adjustments[pRole] = new_adj
        debug(f"[DEBUG] Cost adjustment for {pRole} updated from {current_adj} to {new_adj}.")
        return True

    def can_afford_cost(self, costs, girl_cost):
        # Check girl requirement first (heroines on field + temporary girl credit)
        if girl_cost > 0 and (self.get_heroines_on_field() + self.temporary_girl_credit) < girl_cost:
            return False

        # Check mana
        for color, amount in costs.items():
            if self.mana_pool.get(color, 0) < amount:
                return False

        return True

    def play_card(self, card, on_complete=None, **kwargs):
        """
        Async/modal-gated card play function.
        Returns play success via on_complete(True/False).

        Handles:
            - item limit
            - girl cost
            - mana cost
            - next-cost adjustments (Option B logic)
            - DEBUG_MODE bypass
        """

        modals = Modal_Helper()
        # ------------------------------------------------------------
        # DEBUG MODE — bypass everything
        # ------------------------------------------------------------
        if DEBUG_MODE:
            debug(f"[DEBUG] DEBUG_MODE: Playing {card.name} without checks.")
            if on_complete:
                on_complete(True)
            return True

        # ------------------------------------------------------------
        # ITEM LIMIT CHECK
        # ------------------------------------------------------------
        if card.card_type == CardType.ITEM:
            #already played one?
            if self.played_item_this_turn:
                if int(getattr(self, "extra_item_plays", 0)) <= 0:
                    debug(f"[DEBUG] Already played an ITEM this turn.")
                    modals.show_text_popup_no_border(what_text="Already played an ITEM this turn.")
                    if on_complete:
                        on_complete(False)
                    return False
                # Consume one bonus Item play (Verdant Horizons / Sunset Picnic).
                self.extra_item_plays -= 1

            # ITEM cards have NO mana cost — only girl_cost
            if card.girl_cost > 0 and (self.get_heroines_on_field() + self.temporary_girl_credit) < card.girl_cost:
                debug(f"[DEBUG] Insufficient Girls to play {card.name}.")
                modals.show_text_popup_no_border(what_text="Insufficient Girls.")
                if on_complete:
                    on_complete(False)
                return False

            # ITEM cards succeed immediately
            debug(f"[DEBUG] ITEM card {card.name} played.")
            self.played_item_this_turn = True
            if on_complete:
                on_complete(True)
            return True

        # ------------------------------------------------------------
        # GIRL COST CHECK (non-item)
        # ------------------------------------------------------------
        if card.girl_cost > 0:
            if (self.get_heroines_on_field() + self.temporary_girl_credit) < card.girl_cost:
                debug(f"[DEBUG] Insufficient Girls to play {card.name}.")
                modals.show_text_popup_no_border(what_text="Insufficient Girls.")
                if on_complete:
                    on_complete(False)
                return False

        # ------------------------------------------------------------
        # BASE COSTS
        # ------------------------------------------------------------
        base_costs = card.mana_cost.copy()

        # ------------------------------------------------------------
        # ASYNC: handle cost adjustments
        # ------------------------------------------------------------
        def after_adjustment(adjusted_costs):
            """
            Called once cost adjustments are finalized.
            adjusted_costs is a dict of color → cost.
            """

            # Check affordability with adjusted costs
            if not self.can_afford_cost(adjusted_costs, card.girl_cost):
                debug(f"[DEBUG] Cannot afford adjusted costs for {card.name}.")
                modals.show_text_popup_no_border(what_text="Insufficient Mana.")
                if on_complete:
                    on_complete(False)
                return False

            # NOTE: Mira's SET2 #15 modifier is NOT a payment override — she
            # changes the COLOR OF MANA GAINED when a Dreamed Item is played
            # (see helpers.gain_item_mana / mira_any_color_item_active). Items
            # are free to play, so the old any-color payment block here was
            # both wrong and unreachable.

            # Spend mana
            for color, amount in adjusted_costs.items():
                if amount > 0:
                    self.spend_mana(color, amount)
                    debug(f"[DEBUG] Spent {amount} {color} mana for {card.name}.")

            debug(f"[DEBUG] Player {self.name} successfully played {card.name}.")

            if on_complete:
                on_complete(True)
            return True

        # Kick off cost adjustment flow
        self.check_next_cost_and_adjust(
            card=card,
            base_costs=base_costs,
            on_complete=after_adjustment
        )
    
    def adjust_total_mana(self, color, amount):
        """
        Adjusts the player's total mana and mana pool for a specific color and amount
        If the amount is negative, it reduces the mana; if positive, it increases the mana.
        """
        if color in self.mana:
            self.mana[color] += amount
            self.mana_pool[color] += amount
            debug(f"[DEBUG] Mana adjusted: {color} -> {self.mana[color]}")
            # Notify quest tracker if mana was gained (not spent)
            if amount > 0 and self._on_mana_gained_hook:
                self._on_mana_gained_hook(color, amount)
        else:
            debug(f"[DEBUG] Invalid mana type: {color}")
    
    def adjust_mana_capacity(self, color, amount):
        """
        Adjusts the player's mana capacity for a specific color and amount
        If the amount is negative, it reduces the mana; if positive, it increases the mana.
        This differs in that it does not increase their mana pool, only total mana.
        """
        if color in self.mana:
            self.mana[color] += amount
            debug(f"[DEBUG] Mana Capacity adjusted: {color} -> {self.mana[color]}")
            # Notify quest tracker if capacity was gained (not reduced)
            if amount > 0 and self._on_mana_capacity_gained_hook:
                self._on_mana_capacity_gained_hook(color, amount)
        else:
            debug(f"[DEBUG] Invalid mana type: {color}")

    def add_temporary_mana_to_pool(self, color, amount):
        if color in self.mana_pool:
            self.mana_pool[color] += amount
            # Track temporary mana gained this turn (Surge trackers).
            self.temp_mana_gained_this_turn += amount
            debug(f"[DEBUG] Mana Pool adjusted for this turn: {color} -> {self.mana[color]}")
            # Notify listeners if temp mana was gained
            if amount > 0 and self._on_temp_mana_gained_hook:
                self._on_temp_mana_gained_hook(color, amount)
        else:
            debug(f"[DEBUG] Invalid mana type: {color}")

    def get_heroines_on_field(self):
        """
        Counts the number of Heroine cards currently in the FIELD state.
        We need this for the GAME_OVER determination and check.
        """
        self.num_heroines = self.deck.get_number_of_cards_in_state_with_type(CurrentState.FIELD, CardType.HEROINE)
        #debug(f"[DEBUG] Number of Heroines on the FIELD: {self.num_heroines}")
        return self.num_heroines
    
    def get_mana(self):
        """ Prints a nice string of mana amounts for debugging purposes."""
        # Update this function to show current mana (self.mana_pool) out of "/" total mana (self.mana)
        mana_str = ", ".join(
            f"\n{color}: {self.mana_pool[color]}/{amount}" for color, amount in self.mana.items()
        )

        return (f"Mana: {mana_str}")
    
    def __str__(self):
        mana_str = ", ".join(f"{color}: {amount}" for color, amount in self.mana.items())
        return (f"{self.name} with deck state: {self.deck}, "
                f"Mana: [{mana_str}], Heroines: {self.num_heroines}")