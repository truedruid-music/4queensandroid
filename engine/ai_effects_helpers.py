"""
AI-specific effect helpers that make choices programmatically instead of showing modals.

These functions mirror the normal helpers in game/effects/helpers.py but make AI decisions
automatically for card effects that would normally require user input.
"""

from debug_log import debug
from ingame_context import *
from ingame_effects import *
from card import CurrentState, CardType
import random

# ── Item mana color lookup ────────────────────────────────────────────
# Maps item card_number → list of mana colors the item can produce.
# Dual-color items list both options (the actual choice happens at play time).
ITEM_MANA_COLORS = {
    # Single-color items
    31: ["PINK"],           # Flowers
    32: ["BLACK"],          # Skull Ring
    33: ["BLUE"],           # Textbook
    34: ["GREEN"],          # Camping Gear
    35: ["WHITE"],          # Coffee Mug
    # Dual-color items
    36: ["GREEN", "BLACK"],  # Verdant Fetish
    37: ["PINK", "WHITE"],   # Velvet Brew
    38: ["BLUE", "GREEN"],   # Nautical Frond
    39: ["PINK", "BLUE"],    # Rose-Tinted Lenses
    40: ["BLACK", "PINK"],   # Ebon Sash
    41: ["WHITE", "BLACK"],  # Twilight Brooch
    42: ["WHITE", "BLUE"],   # Ivory Study Desk
    43: ["GREEN", "PINK"],   # Floral Necklace
    44: ["BLUE", "BLACK"],   # Shadow Lens
    45: ["WHITE", "GREEN"],  # Verdant Circlet
    # Trio-color capacity items (slow lands)
    51: ["BLACK", "GREEN", "WHITE"],     # Primal Totem
    52: ["BLACK", "PINK", "WHITE"],     # Gleaming Violet Brew
    53: ["BLACK", "BLUE", "GREEN"],     # Radiant Tideleaf
    54: ["BLUE", "PINK", "WHITE"],      # Roselight Ring
    55: ["BLACK", "GREEN", "PINK"],      # Midnight Veil
    56: ["BLACK", "BLUE", "WHITE"],     # Twilight Pendant
    57: ["BLUE", "GREEN", "WHITE"],     # Skywhisper Quill
    58: ["BLUE", "GREEN", "PINK"],     # Meadow Bloom Bouquet
    59: ["BLACK", "BLUE", "PINK"],     # Obsidian Prism
    60: ["GREEN", "PINK", "WHITE"],     # Ezra's Emerald
}

MANA_COLORS = ["WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"]


def _get_missing_colors(player):
    """Analyze which mana colors the player needs but lacks.

    Returns a dict {color: deficit_score} where higher scores mean
    more hand cards urgently need that color.

    Scoring:
      - For each color, sum up: for every hand card that requires that
        color, add max(0, required - current_pool).  Cards that need
        a color the player has zero of get a bonus multiplier.
    """
    mana_pool = dict(getattr(player, "mana_pool", {}))
    hand_cards = player.deck.get_cards_in_state(CurrentState.HAND) if hasattr(player, "deck") else []

    deficit = {c: 0 for c in MANA_COLORS}

    for card in hand_cards:
        mana_cost = getattr(card, "mana_cost", {}) or {}
        for color in MANA_COLORS:
            required = int(mana_cost.get(color, 0))
            if required <= 0:
                continue
            current = int(mana_pool.get(color, 0))
            shortfall = max(0, required - current)
            # Bonus if player has zero of this color — it's a blocker
            bonus = 2 if current == 0 else 1
            deficit[color] += shortfall * bonus

    return deficit


def _score_item_by_missing_colors(item, missing_colors):
    """Score an item card by how well it covers missing mana colors.

    Single-color items get the full deficit score for that color.
    Dual-color items get the max deficit across both colors.
    Non-items or items not in the lookup get 0.

    Returns (score, item) for easy sorting.
    """
    if item.card_type != CardType.ITEM:
        return (0, item)

    colors = ITEM_MANA_COLORS.get(item.card_number, [])
    if not colors:
        return (0, item)

    score = max(missing_colors.get(c, 0) for c in colors)
    return (score, item)


def _needs_heroine_from_used(ctx, player):
    """Check if the AI should prioritize heroines when returning cards from USED pile.

    Returns True if the player has 3 or fewer heroines on the field
    (meaning they still need more to win).
    """
    try:
        field_cards = player.deck.get_cards_in_state(CurrentState.FIELD)
        heroines_on_field = sum(1 for c in field_cards if c.card_type == CardType.HEROINE)
        return heroines_on_field <= 3
    except Exception:
        return False


def ai_discard(ctx, xNum, whichPlayer="self", isRandom=False, evaluator=None, **kwargs):
    """
    AI version of discard.
    - If random: discard random cards.
    - If not random: discard lowest-value **non-heroine** cards using evaluator.
    """
    debug(f"[AI] AI DISCARD: xNum={xNum}, whichPlayer={whichPlayer}, isRandom={isRandom}")

    # Resolve target player
    if whichPlayer == "self":
        target_player = ctx.get_active_player()
    elif whichPlayer == "opponent":
        target_player = ctx.get_inactive_player()
    else:
        target_player = whichPlayer

    hand_cards = target_player.deck.get_cards_in_state(CurrentState.HAND)
    if not hand_cards or xNum <= 0:
        if kwargs.get("on_complete"):
            kwargs["on_complete"]()
        return

    # If discarding all, choose any cards (cannot avoid heroines)
    if xNum >= len(hand_cards):
        chosen = random.sample(hand_cards, min(xNum, len(hand_cards)))
    elif isRandom:
        chosen = random.sample(hand_cards, min(xNum, len(hand_cards)))
    else:
        # Prefer discarding non-Heroine cards by ranking only those
        non_heroine_cards = [c for c in hand_cards if c.card_type != CardType.HEROINE]
        if evaluator and non_heroine_cards:
            ranked = evaluator.rank_cards_by_value([c.card_number for c in non_heroine_cards])
            lowest_ids = [cid for cid, _ in ranked[-xNum:]]
            chosen = [c for c in non_heroine_cards if c.card_number in lowest_ids]
        elif non_heroine_cards:
            chosen = random.sample(non_heroine_cards, min(xNum, len(non_heroine_cards)))
        else:
            chosen = random.sample(hand_cards, xNum)

        if len(chosen) < xNum:
            remaining = [c for c in hand_cards if c not in chosen]
            chosen.extend(random.sample(remaining, xNum - len(chosen)))

    # Perform discard
    target_player.deck.discard_specific_cards(chosen)
    debug(f"[AI] Discarded: {[c.name for c in chosen]}")

    if kwargs.get("on_complete"):
        kwargs["on_complete"]()

def ai_choose_card_from_list(ctx, card_list, purpose="discard", xNum=1, evaluator=None, **kwargs):
    """
    AI chooses cards from a list based on purpose.
    
    Purposes:
    - "discard_self": Choose lowest value cards to discard
    - "discard_opponent": Choose highest value cards to discard
    - "exile": Choose highest value cards
    - "take": Choose highest value cards
    - "pluck": Choose highest value cards to take to hand
    - "random": Random selection
    """
    debug(f"[AI] AI CHOOSE from list: {len(card_list)} cards, purpose={purpose}, xNum={xNum}")
    
    if not card_list:
        on_complete = kwargs.get("on_complete", None)
        if on_complete:
            on_complete([])
        return []
    
    if len(card_list) <= xNum:
        chosen = card_list
    elif purpose == "random":
        chosen = random.sample(card_list, xNum)
    else:
        # Use card values to decide
        if evaluator:
            card_ids = [card.card_number for card in card_list]
            ranked = evaluator.rank_cards_by_value(card_ids)
            if purpose in ["discard_self"]:
                # Choose lowest value — avoid heroines
                non_heroine = [c for c in card_list if c.card_type != CardType.HEROINE]
                if non_heroine:
                    nh_ids = [c.card_number for c in non_heroine]
                    ranked = evaluator.rank_cards_by_value(nh_ids)
                    chosen_ids = [cid for cid, _ in ranked[-xNum:]]  # Last xNum (lowest)
                    chosen = [c for c in non_heroine if c.card_number in chosen_ids]
                else:
                    chosen_ids = [cid for cid, _ in ranked[-xNum:]]
                    chosen = [card for card in card_list if card.card_number in chosen_ids]
            else:
                # Choose highest value for take, exile, etc.
                chosen_ids = [cid for cid, _ in ranked[:xNum]]  # First xNum (highest)
                chosen = [card for card in card_list if card.card_number in chosen_ids]
        else:
            # Fallback to random
            chosen = random.sample(card_list, xNum)
    
    debug(f"[AI] Chose: {[c.name for c in chosen]}")
    
    on_complete = kwargs.get("on_complete", None)
    if on_complete:
        on_complete(chosen)
    
    return chosen

def ai_pluck(ctx, xNumToHand=1, yNumPluckedFromDeck=3, evaluator=None, **kwargs):
    """
    AI version of pluck - randomly selects from plucked cards.
    """
    debug(f"[AI] AI PLUCK: take {xNumToHand} from {yNumPluckedFromDeck} plucked cards")

    deck = ctx.get_active_player().deck
    cards_in_deck = deck.get_cards_in_state(CurrentState.DECK)

    if len(cards_in_deck) < yNumPluckedFromDeck:
        yNumPluckedFromDeck = len(cards_in_deck)

    if yNumPluckedFromDeck == 0:
        on_complete = kwargs.get("on_complete", None)
        if on_complete:
            on_complete()
        return

    # Randomly select cards to pluck
    plucked_cards = random.sample(cards_in_deck, yNumPluckedFromDeck)

    # AI randomly chooses which ones to take to hand
    chosen_cards = random.sample(plucked_cards, min(xNumToHand, len(plucked_cards)))

    # Move chosen cards to hand
    for card in chosen_cards:
        card.current_state = CurrentState.HAND
        ctx.notify_card_draw(card)

    # Put the rest back (shuffle them back into deck)
    remaining_cards = [c for c in plucked_cards if c not in chosen_cards]
    # For simplicity, just leave them where they are (they're still in DECK state)

    debug(f"[AI] Plucked and chose: {[c.name for c in chosen_cards]}")

    on_complete = kwargs.get("on_complete", None)
    if on_complete:
        on_complete()

def _boss_power_color_demand(ctx, player, options_upper):
    """Required counts for a boss power's cost colours.

    A boss is ramping toward its equipped Deck Power (Sable Bloom is 3 Black),
    so its colour choice must count that need and not just the cards in hand.
    Returns an empty dict for every non-boss seat.
    """
    counts = {}
    try:
        import deck_power_loader
        power = getattr(player, "deck_power", None)
        if not deck_power_loader.is_ai_only(power):
            return counts
        for color, amount in deck_power_loader.cost_items(deck_power_loader.cost_of(power)):
            if color != deck_power_loader.ANY_KEY and color in options_upper:
                counts[color] = int(amount)
    except Exception:
        return {}
    return counts

def ai_choose_any_mana(ctx, pCard, amount, isTemp,
                         options=["WHITE","BLACK","BLUE","GREEN","PINK"],
                         capacity=False,
                         evaluator=None, **kwargs):
    """
    AI version of choose_any_mana.
    FOR CHARMS. Adds mana after the AI chooses a color.
    
    Chooses the best color based on:
    1. Colors with zero current mana but required by hand cards (greatest need)
    2. Colors with highest mana demand (deficit vs. hand requirements)
    3. Fallback to colors with lowest current mana
    
    Parameters:
        ctx (GameContext): The game context containing references to both players
        pCard (Card): The card object (unused but kept for signature parity)
        amount (int): The amount of mana to add
        isTemp (bool): If True, add as temporary mana for this turn
        options (list): List of mana color options to choose from
        evaluator: Optional CardEvaluator for card value ranking
        **kwargs: May include on_complete callback
    """
    debug(f"[AI] AI CHOOSE ANY MANA: {amount} from {options}, isTemp={isTemp}")
    
    on_complete = kwargs.get("on_complete")
    
    try:
        active_player = ctx.get_active_player()
        hand_cards = active_player.deck.get_cards_in_state(CurrentState.HAND)
        mana_base = dict(getattr(active_player, "mana", {}))
        
        # Normalize options to uppercase keys
        option_map = {str(c).upper(): c for c in options}
        options_upper = list(option_map.keys())
        
        required_counts = {c: 0 for c in options_upper}
        demand = {c: 0 for c in options_upper}
        
        # Analyze hand cards' mana costs
        for hand_card in hand_cards:
            mana_cost = getattr(hand_card, "mana_cost", {}) or {}
            for color in options_upper:
                try:
                    required = int(mana_cost.get(color, 0))
                except (ValueError, TypeError):
                    required = 0
                
                if required <= 0:
                    continue
                
                required_counts[color] += 1
                
                current = int(mana_base.get(color, 0))
                deficit = max(0, required - current)
                demand[color] += deficit if deficit > 0 else 1

        # Boss powers count as demand too (see _boss_power_color_demand).
        for color, need in _boss_power_color_demand(ctx, active_player, options_upper).items():
            required_counts[color] += 1
            current = int(mana_base.get(color, 0))
            deficit = max(0, need - current)
            demand[color] += deficit if deficit > 0 else 1

        # Priority 1: Colors with zero mana but needed by hand cards
        zero_required = [
            color for color in options_upper
            if int(mana_base.get(color, 0)) == 0 and required_counts.get(color, 0) > 0
        ]
        if zero_required:
            chosen_key = max(zero_required, key=lambda c: (required_counts[c], demand.get(c, 0)))
            chosen = option_map.get(chosen_key, options[0])
            debug(f"[AI] Choosing mana color (need): {chosen}")
        # Priority 2: Colors with highest demand
        elif any(demand.values()):
            chosen_key = max(options_upper, key=lambda c: (demand[c], -int(mana_base.get(c, 0))))
            chosen = option_map.get(chosen_key, options[0])
            debug(f"[AI] Choosing mana color (demand): {chosen}")
        # Priority 3: Colors with lowest current mana
        else:
            chosen_key = min(options_upper, key=lambda c: int(mana_base.get(c, 0)))
            chosen = option_map.get(chosen_key, options[0])
            debug(f"[AI] Choosing mana color (fallback): {chosen}")
        
        # Apply mana
        if capacity:
            active_player.adjust_mana_capacity(chosen, amount)
        elif isTemp:
            active_player.add_temporary_mana_to_pool(chosen, amount)
        else:
            active_player.adjust_total_mana(chosen, amount)
        
        debug(f"[AI] Added {amount} {chosen} mana (temp={isTemp})")
        
    except Exception as e:
        debug(f"[AI] Error in ai_choose_any_mana: {e}")
        # Fallback: choose first option
        chosen = options[0]
        active_player = ctx.get_active_player()
        if capacity:
            active_player.adjust_mana_capacity(chosen, amount)
        elif isTemp:
            active_player.add_temporary_mana_to_pool(chosen, amount)
        else:
            active_player.adjust_total_mana(chosen, amount)
    
    if on_complete:
        on_complete()


def ai_choose_or_mana(ctx, value, colorOne, colorTwo, evaluator=None, **kwargs):
    """
    AI version of choose_or_mana.
    Chooses the color with the highest current hand demand (mana deficit),
    then falls back to the lower current mana base.
    """
    debug(f"[AI] AI CHOOSE MANA: {value} {colorOne} or {colorTwo}")

    choice = colorOne
    try:
        active_player = ctx.get_active_player()
        hand_cards = active_player.deck.get_cards_in_state(CurrentState.HAND)
        mana_base = dict(getattr(active_player, "mana", {}))

        options = [str(colorOne).upper(), str(colorTwo).upper()]
        option_map = {str(colorOne).upper(): colorOne, str(colorTwo).upper(): colorTwo}
        required_counts = {c: 0 for c in options}
        demand = {c: 0 for c in options}

        for hand_card in hand_cards:
            mana_cost = getattr(hand_card, "mana_cost", {}) or {}
            for color in options:
                raw_cost = mana_cost.get(color, 0)
                try:
                    required = int(raw_cost)
                except Exception:
                    required = 0

                if required <= 0:
                    continue

                required_counts[color] += 1

                current = int(mana_base.get(color, 0))
                deficit = max(0, required - current)
                demand[color] += deficit if deficit > 0 else 1

        # Boss powers count as demand too (see _boss_power_color_demand).
        for color, need in _boss_power_color_demand(ctx, active_player, options).items():
            required_counts[color] += 1
            current = int(mana_base.get(color, 0))
            deficit = max(0, need - current)
            demand[color] += deficit if deficit > 0 else 1

        zero_required = [
            color for color in options
            if int(mana_base.get(color, 0)) == 0 and required_counts.get(color, 0) > 0
        ]
        if zero_required:
            best_color = max(zero_required, key=lambda c: (required_counts[c], demand.get(c, 0)))
            choice = option_map.get(best_color, colorOne)
        elif any(demand.values()):
            best_color = max(options, key=lambda c: (demand[c], -int(mana_base.get(c, 0))))
            choice = option_map.get(best_color, colorOne)
        else:
            best_color = min(options, key=lambda c: int(mana_base.get(c, 0)))
            choice = option_map.get(best_color, colorOne)
    except Exception:
        choice = colorOne

    debug(f"[AI] Chose: {value} {choice} mana")
    ctx.get_active_player().adjust_total_mana(choice, value)

    on_complete = kwargs.get("on_complete", None)
    if on_complete:
        on_complete()

def ai_impact_x_card_types_from_state(ctx, impactChoice, cardTypes, fromStates, whichPlayer="both", xNum=1, isRandom=False, evaluator=None, **kwargs):
    """
    AI version of impact_x_card_types_from_state - makes selections automatically.
    """
    debug(f"[AI] AI IMPACT: {impactChoice} {xNum} cards of types {cardTypes} from {fromStates}")

    def _normalize_card_types(cts):
        raw = cts if isinstance(cts, (list, tuple)) else [cts]
        parsed = []
        for ct in raw:
            if isinstance(ct, CardType):
                parsed.append(ct)
            else:
                parsed.append(CardType[str(ct).upper()])
        return parsed

    def _normalize_states(sts):
        raw = sts if isinstance(sts, (list, tuple)) else [sts]
        parsed = []
        for st in raw:
            if isinstance(st, CurrentState):
                parsed.append(st)
            else:
                parsed.append(CurrentState[str(st).upper()])
        return parsed

    def _resolve_players(ref):
        if ref == "self":
            return [ctx.get_active_player()]
        if ref == "opponent":
            return [ctx.get_inactive_player()]
        if ref == "both":
            return [ctx.get_active_player(), ctx.get_inactive_player()]
        return [ref]

    parsed_types = _normalize_card_types(cardTypes)
    parsed_states = _normalize_states(fromStates)
    target_players = _resolve_players(whichPlayer)

    matching_cards = []
    for player in target_players:
        for state in parsed_states:
            for card in player.deck.get_cards_in_state(state):
                if card.card_type in parsed_types:
                    matching_cards.append(card)

    # Rule: When removing from field (DESTROY/SHUFFLE/FLIP) and both players are targeted,
    # prefer opponent's cards (don't remove your own if the opponent has eligible targets)
    is_adverse = impactChoice in ("DESTROY", "SHUFFLE", "FLIP")
    if is_adverse and whichPlayer == "both":
        active_player = ctx.get_active_player()
        inactive_player = ctx.get_inactive_player()
        opponent_cards = [c for c in matching_cards if c.owner == inactive_player]
        if opponent_cards:
            matching_cards = opponent_cards

    if not matching_cards:
        if kwargs.get("on_complete"):
            if kwargs.get("return_cards", False):
                kwargs["on_complete"]([])
            else:
                kwargs["on_complete"]()
        return [] if kwargs.get("return_cards", False) else None

    pick_count = min(xNum, len(matching_cards))
    if pick_count <= 0:
        if kwargs.get("on_complete"):
            if kwargs.get("return_cards", False):
                kwargs["on_complete"]([])
            else:
                kwargs["on_complete"]()
        return [] if kwargs.get("return_cards", False) else None

    # Rule: When operating FROM HAND on the active player's own cards, avoid heroines
    is_return_from_hand = (
        any(s == CurrentState.HAND for s in parsed_states) and
        whichPlayer in ("self", "both") and
        impactChoice in ("FLIP", "TUCK", "HAND", "DESTROY", "SHUFFLE")
    )
    # Rule: When returning FROM USED to deck, prioritize heroines if we need them
    is_return_from_used = (
        any(s == CurrentState.USED for s in parsed_states) and
        whichPlayer in ("self", "both") and
        impactChoice in ("FLIP", "TUCK", "HAND")
    )

    if isRandom or pick_count == len(matching_cards):
        chosen = random.sample(matching_cards, pick_count)
    elif evaluator:
        # Rule 1: When returning FROM USED to deck and we need heroines, prioritize them
        if is_return_from_used and _needs_heroine_from_used(ctx, ctx.get_active_player()):
            heroines = [c for c in matching_cards if c.card_type == CardType.HEROINE]
            others = [c for c in matching_cards if c.card_type != CardType.HEROINE]
            chosen = list(heroines[:pick_count])
            if len(chosen) < pick_count and others:
                # Fill rest using original logic
                if impactChoice in ("FLIP", "HAND") and any(c.card_type == CardType.ITEM for c in others):
                    target_player = ctx.get_active_player()
                    missing = _get_missing_colors(target_player)
                    scored = [(
                        _score_item_by_missing_colors(c, missing)[0],
                        evaluator.get_card_value(c.card_number) if hasattr(evaluator, "get_card_value") else 0,
                        c
                    ) for c in others]
                    scored.sort(key=lambda x: (-x[0], -x[1], x[2].name))
                    fill = [c for _, _, c in scored[:pick_count - len(chosen)]]
                    chosen.extend(fill)
                else:
                    ranked = evaluator.rank_cards_by_value([c.card_number for c in others])
                    best_ids = [cid for cid, _ in ranked[:pick_count - len(chosen)]]
                    fill = [c for c in others if c.card_number in best_ids]
                    chosen.extend(fill)
        # Rule 2: When operating FROM HAND, avoid heroines (only if not explicitly targeting them)
        elif is_return_from_hand and CardType.HEROINE not in parsed_types:
            non_heroine = [c for c in matching_cards if c.card_type != CardType.HEROINE]
            if non_heroine:
                matching_cards = non_heroine
                pick_count = min(xNum, len(matching_cards))
            # For ITEM cards being flipped/returned from USED, prefer those
            # that produce mana colors the player is missing.
            if impactChoice in ("FLIP", "HAND") and any(c.card_type == CardType.ITEM for c in matching_cards):
                target_player = ctx.get_active_player()
                missing = _get_missing_colors(target_player)
                scored = [(
                    _score_item_by_missing_colors(c, missing)[0],
                    evaluator.get_card_value(c.card_number) if hasattr(evaluator, "get_card_value") else 0,
                    c
                ) for c in matching_cards]
                scored.sort(key=lambda x: (-x[0], -x[1], x[2].name))
                chosen = [c for _, _, c in scored[:pick_count]]
            else:
                ranked = evaluator.rank_cards_by_value([c.card_number for c in matching_cards])
                chosen_ids = [cid for cid, _ in ranked[:pick_count]]
                chosen = [c for c in matching_cards if c.card_number in chosen_ids][:pick_count]
        else:
            # Normal path: ITEM color-scoring for FLIP/HAND from USED, or plain evaluator
            if impactChoice in ("FLIP", "HAND") and any(c.card_type == CardType.ITEM for c in matching_cards):
                target_player = ctx.get_active_player()
                missing = _get_missing_colors(target_player)
                scored = [(
                    _score_item_by_missing_colors(c, missing)[0],
                    evaluator.get_card_value(c.card_number) if hasattr(evaluator, "get_card_value") else 0,
                    c
                ) for c in matching_cards]
                scored.sort(key=lambda x: (-x[0], -x[1], x[2].name))
                chosen = [c for _, _, c in scored[:pick_count]]
            else:
                ranked = evaluator.rank_cards_by_value([c.card_number for c in matching_cards])
                chosen_ids = [cid for cid, _ in ranked[:pick_count]]
                chosen = [c for c in matching_cards if c.card_number in chosen_ids][:pick_count]
    else:
        chosen = matching_cards[:pick_count]

    for card in chosen:
        try:
            if impactChoice == "DESTROY":
                card.owner.deck.move_cards_to_state(card, CurrentState.USED)
            elif impactChoice == "SHUFFLE":
                # Random-position insert (NOT shuffle_x_into_deck toShuffle=False,
                # which leaves the card at its old flat-list index and so almost
                # always puts it back near the top of the deck).
                card.owner.deck.insert_cards_randomly_no_shuffle([card])
            elif impactChoice == "FLIP":
                card.owner.deck.add_cards_to_top([card])
            elif impactChoice == "HAND":
                card.current_state = CurrentState.HAND
            elif impactChoice == "TUCK":
                card.owner.deck.add_cards_to_bottom([card])
            else:
                debug(f"[AI] Unknown impactChoice: {impactChoice}")
        except Exception as ex:
            on_error = kwargs.get("on_error")
            if on_error:
                on_error(ex)

    on_complete = kwargs.get("on_complete")
    if on_complete:
        if kwargs.get("return_cards", False):
            on_complete(chosen)
        else:
            on_complete()

    if kwargs.get("return_cards", False):
        return chosen
    return None

def _ai_pick_cards_modal(ctx, modal_kwargs, xNum, isRandom, evaluator=None):
    """
    AI version of the card picking modal - makes selection automatically.
    """
    card_list = modal_kwargs.get('card_list', [])
    callback = modal_kwargs.get('callback', None)

    if not card_list or not callback:
        return

    if isRandom or len(card_list) <= xNum:
        # Take all or random sample
        chosen = random.sample(card_list, min(xNum, len(card_list))) if isRandom else card_list[:xNum]
    else:
        # AI logic: use evaluator to choose based on impact type
        if evaluator:
            card_ids = [card.card_number for card in card_list]
            ranked = evaluator.rank_cards_by_value(card_ids)
            # For most impacts (shuffle, exile, etc.), choose highest value cards to remove from opponent
            # For taking to hand, would choose highest, but here it's for impact
            chosen_ids = [cid for cid, _ in ranked[:xNum]]  # Highest value first
            chosen = [card for card in card_list if card.card_number in chosen_ids]
        else:
            # Fallback: take first xNum
            chosen = card_list[:xNum]

    debug(f"[AI] Auto-selected cards: {[c.name for c in chosen]}")
    callback(chosen)

def ai_tuck(ctx, x, fromState="HAND", evaluator=None, **kwargs):
    debug(f"[AI] AI TUCK: {x} cards from {fromState}")

    player = ctx.get_active_player()

    if isinstance(fromState, CurrentState):
        state_enum = fromState
    elif isinstance(fromState, str):
        state_enum = CurrentState[fromState.upper()]
    else:
        state_enum = CurrentState[fromState]

    cards = player.deck.get_cards_in_state(state_enum)

    if len(cards) <= x:
        cards_to_tuck = cards
    else:
        # Rule 1: When tucking FROM HAND, never pick heroines
        if state_enum == CurrentState.HAND:
            non_heroine = [c for c in cards if c.card_type != CardType.HEROINE]
            if non_heroine:
                cards = non_heroine

        if evaluator:
            # Rule 2: When returning FROM USED to deck and we need heroines, prioritize them
            if state_enum == CurrentState.USED and _needs_heroine_from_used(ctx, player):
                heroines_in_cards = [c for c in cards if c.card_type == CardType.HEROINE]
                non_heroines = [c for c in cards if c.card_type != CardType.HEROINE]

                take_heroines = heroines_in_cards[:x]  # Take all available heroines up to x
                if len(take_heroines) < x and non_heroines:
                    # Fill remaining slots with lowest-value non-heroines
                    nh_ranked = evaluator.rank_cards_by_value([c.card_number for c in non_heroines])
                    fill_needed = x - len(take_heroines)
                    fill_ids = [cid for cid, _ in nh_ranked[-fill_needed:]]
                    fill_cards = [c for c in non_heroines if c.card_number in fill_ids]
                    cards_to_tuck = list(take_heroines) + list(fill_cards)
                else:
                    cards_to_tuck = list(take_heroines[:x])
            else:
                ranked = evaluator.rank_cards_by_value([c.card_number for c in cards])
                lowest_ids = [cid for cid, _ in ranked[-x:]]
                cards_to_tuck = [c for c in cards if c.card_number in lowest_ids]
        else:
            cards_to_tuck = random.sample(cards, x)

    # Move to bottom
    for card in cards_to_tuck:
        player.deck.add_cards_to_bottom(card)

    debug(f"[AI] Tucked: {[c.name for c in cards_to_tuck]}")

    if kwargs.get("on_complete"):
        kwargs["on_complete"]()

def ai_pay_or_shuffle_in(ctx, x, color, card, evaluator=None, **kwargs):
    """
    AI version of pay_or_shuffle_in.

    Parameters
    - ctx: GameContext
    - x: amount of mana to pay (int)
    - color: mana color string (e.g., "WHITE", "BLACK")
    - card: Card object that would be shuffled in if not paid for
    - evaluator: optional CardEvaluator to rank card value
    - kwargs: may include on_complete callback

    Behavior
    - If the active player is the AI (OP) and game_mode indicates AI, decide automatically:
        * If cannot afford -> shuffle card into deck
        * If can afford -> decide to pay if card value justifies it or paying won't leave AI with zero usable mana
    - Calls on_complete() when finished.
    - Returns True on completion.
    """
    debug(f"[AI] ai_pay_or_shuffle_in: {x} {color} for {getattr(card, 'name', '<unknown>')}")

    on_complete = kwargs.get("on_complete", None)

    # Resolve active player
    player = ctx.get_active_player()

    # Only run AI path in AI/sim mode; otherwise fallback to human flow (caller should handle)
    if not (hasattr(ctx, "game_mode") and ctx.game_mode in ("ai", "sim")):
        # Not AI path — caller should use normal helper
        if on_complete:
            on_complete()
        return False

    # Check affordability
    mana_available = player.mana_pool.get(color, 0)
    can_afford = mana_available >= int(x)

    # Evaluate card value (p+d) if evaluator provided
    card_value = 0
    if evaluator and hasattr(evaluator, "get_card_value"):
        try:
            card_value = evaluator.get_card_value(getattr(card, "card_number", None))
        except Exception:
            card_value = 0

    # Heuristic decision rules:
    # - If cannot afford -> shuffle
    # - If card_value is high relative to cost -> pay
    # - If paying would leave AI with zero total mana and there are playable cards in hand, prefer shuffle
    # - Otherwise pay
    decision_pay = False

    if not can_afford:
        decision_pay = False
        debug(f"[AI] Cannot afford {x} {color} mana (have {mana_available}) -> will shuffle {card.name}")
    else:
        # compute total mana left if pay
        total_mana_before = sum(player.mana_pool.values())
        total_mana_after = total_mana_before - int(x)

        # cheap threshold: prefer paying if card_value >= x (value per cost)
        if card_value >= int(x):
            decision_pay = True
            debug(f"[AI] Card value {card_value} >= cost {x} -> choose to pay")
        else:
            # check if paying leaves at least 1 mana of any color (so AI can still play something)
            if total_mana_after <= 0:
                # check if AI has any zero-cost or item plays that would be lost by paying
                # if there are playable cards that require mana, be conservative and shuffle
                playable_candidates = []
                try:
                    from card import CardType
                    from card import CurrentState
                    hand_cards = player.deck.get_cards_in_state(CurrentState.HAND)
                    for c in hand_cards:
                        # ignore items (they may be free) and check if any card requires mana > 0
                        if getattr(c, "card_type", None) != CardType.ITEM:
                            # sum of costs
                            cost_sum = sum(getattr(c, "mana_cost", {}).values()) if getattr(c, "mana_cost", None) else 0
                            if cost_sum > 0:
                                playable_candidates.append(c)
                except Exception:
                    playable_candidates = []

                if playable_candidates:
                    decision_pay = False
                    debug("[AI] Paying would leave zero mana and there are mana-cost cards in hand -> shuffle")
                else:
                    decision_pay = True
                    debug("[AI] No mana-cost cards in hand; paying is acceptable")
            else:
                # otherwise pay if small cost or small card_value penalty
                # prefer paying if cost is small relative to total mana or card_value is non-zero
                if int(x) <= 1 or card_value > 0:
                    decision_pay = True
                    debug("[AI] Cost small or card has some value -> choose to pay")
                else:
                    # conservative fallback: shuffle
                    decision_pay = False
                    debug("[AI] Conservative choice -> shuffle")

    # Execute decision
    if decision_pay:
        success = False
        try:
            success = player.spend_mana(color, int(x))
        except Exception as e:
            debug(f"[AI] Error spending mana: {e}")
            success = False

        if success:
            debug(f"[AI] Paid {x} {color} mana for {card.name}")
        else:
            # If spend_mana failed unexpectedly, shuffle as fallback
            debug(f"[AI] Failed to spend mana for {card.name}; shuffling back")
            try:
                player.deck.shuffle_x_into_deck(card, toShuffle=True)
            except Exception as e:
                debug(f"[AI] Error shuffling card back: {e}")
    else:
        # Shuffle the card back into deck
        try:
            player.deck.shuffle_x_into_deck(card, toShuffle=True)
            debug(f"[AI] Shuffled {card.name} back into deck")
        except Exception as e:
            debug(f"[AI] Error shuffling card back: {e}")

    if on_complete:
        on_complete()

    return True

def _already_silenced(card, duration):
    """True when ``card``'s current Silence already outlasts ``duration``.

    The AI must not pick a card that is already silenced: re-silencing it
    wastes the effect and overwrites a longer ``silence_timer`` with a shorter
    one.  A card whose Silence is about to expire stays eligible, because
    re-silencing it extends the lock instead of shortening it.
    """
    if not getattr(card, "is_silenced", False):
        return False
    try:
        remaining = int(getattr(card, "silence_timer", 0) or 0)
    except (TypeError, ValueError):
        remaining = 0
    try:
        wanted = int(duration or 0)
    except (TypeError, ValueError):
        wanted = 0
    return remaining >= wanted


def ai_silence(ctx, xNum=1, cardTypes=None, duration=1, mayDecision=False, originator=None, fromStates="FIELD", whichPlayer="opponent", evaluator=None, **kwargs):
    """
    AI version of a SILENCE effect.

    Mirrors the normal helpers.silence() signature so the AI dispatcher's
    monkey-patch works correctly.  Sets silence_timer, silence_originator,
    and adds silenced cards to ctx.silenced_cards so the turn-based
    decrement loop can manage expiry.

    Parameters
    - ctx: GameContext
    - xNum: number of cards to silence
    - cardTypes: CardType or list of CardType/strings to filter (None = any)
    - duration: number of turns the silence lasts (passed from card effect call)
    - mayDecision: ignored for AI (AI always silences up to xNum)
    - originator: optional card whose FIELD presence keeps the silence active
    - fromStates: CurrentState or list/str of states to search (default "FIELD")
    - whichPlayer: "self", "opponent", "both", or Player object
    - evaluator: optional CardEvaluator for ranking choices
    - kwargs: optional on_complete/on_error callbacks

    Cards that are already silenced for at least ``duration`` turns are skipped
    (see ``_already_silenced``), so the AI never re-silences a locked card or
    shortens its timer.
    """
    debug(f"[AI] AI SILENCE: xNum={xNum}, cardTypes={cardTypes}, duration={duration}, fromStates={fromStates}, whichPlayer={whichPlayer}")

    # Normalize whichPlayer to list of player objects
    def _resolve_players(ref):
        if ref == "self":
            return [ctx.get_active_player()]
        if ref == "opponent":
            return [ctx.get_inactive_player()]
        if ref == "both":
            return [ctx.get_active_player(), ctx.get_inactive_player()]
        return [ref]  # assume Player object or list handled by caller

    target_players = _resolve_players(whichPlayer)

    # Normalize states to list of CurrentState enums
    def _normalize_states(s):
        if isinstance(s, (list, tuple)):
            return [CurrentState[st.upper()] if isinstance(st, str) else st for st in s]
        if isinstance(s, str):
            return [CurrentState[s.upper()]]
        if isinstance(s, CurrentState):
            return [s]
        return []

    states = _normalize_states(fromStates)

    # Normalize cardTypes to CardType enums if provided
    types = None
    if cardTypes:
        if isinstance(cardTypes, (list, tuple)):
            types = [CardType[t.upper()] if isinstance(t, str) else t for t in cardTypes]
        elif isinstance(cardTypes, str):
            types = [CardType[cardTypes.upper()]]
        else:
            types = [cardTypes]

    # Gather eligible cards, skipping anything that is already silenced.
    eligible = []
    skipped_silenced = 0
    for player in target_players:
        for st in states:
            try:
                cards_in_state = player.deck.get_cards_in_state(st)
            except Exception:
                cards_in_state = []
            for c in cards_in_state:
                if types is not None and c.card_type not in types:
                    continue
                if _already_silenced(c, duration):
                    skipped_silenced += 1
                    continue
                eligible.append((player, c))

    if not eligible:
        if skipped_silenced:
            debug(f"[AI] ai_silence: No eligible cards found ({skipped_silenced} already silenced)")
        else:
            debug("[AI] ai_silence: No eligible cards found")
        on_complete = kwargs.get("on_complete")
        if on_complete:
            on_complete()
        return

    # Flatten to card list for ranking
    card_list = [c for (_, c) in eligible]

    # Decide selection strategy:
    # - If targeting opponent(s): silence highest-value cards (maximize disruption)
    # - If targeting self: silence lowest-value non-heroine cards (if any), else random
    is_targeting_opponent = (whichPlayer == "opponent" or whichPlayer == "both" and ctx.get_inactive_player() in target_players)

    chosen = []
    if evaluator:
        ranked = evaluator.rank_cards_by_value([c.card_number for c in card_list])
        if is_targeting_opponent:
            best_ids = [cid for cid, _ in ranked[:xNum]]
            chosen = [c for c in card_list if c.card_number in best_ids]
        else:
            lowest_ids = [cid for cid, _ in ranked[-xNum:]]
            chosen = [c for c in card_list if c.card_number in lowest_ids]
    else:
        if not is_targeting_opponent:
            non_heroine = [c for c in card_list if c.card_type != CardType.HEROINE]
            if non_heroine:
                chosen = random.sample(non_heroine, min(xNum, len(non_heroine)))
            else:
                chosen = random.sample(card_list, min(xNum, len(card_list)))
        else:
            chosen = random.sample(card_list, min(xNum, len(card_list)))

    if len(chosen) > xNum:
        chosen = chosen[:xNum]

    # Apply silence effect — mirrors normal helpers.silence()
    for card in chosen:
        try:
            card.is_silenced = True
            card.silence_timer = duration
            if originator is not None:
                card.silence_originator = originator
            # Avoid duplicate entries in ctx.silenced_cards
            if card not in ctx.silenced_cards:
                ctx.silenced_cards.append(card)
            debug(f"[AI] Silenced: {card.name} for {duration} turn(s)")
            try:
                ctx.notification_manager.show(
                    "center",
                    f"{card.name} has been silenced.",
                    card_list=card
                )
            except Exception:
                pass
        except Exception as e:
            debug(f"[AI] Failed to silence {getattr(card, 'name', '<unknown>')}: {e}")

    on_complete = kwargs.get("on_complete")
    if on_complete:
        on_complete()

    return chosen

def ai_pay_colorList_return_bool(ctx, colorList, on_complete=None, **kwargs):
    """
    AI version of pay_colorList_return_bool.
    Decides automatically whether to pay a multi-color mana cost.
    
    Decision logic:
    - If cannot afford -> return False (don't pay)
    - If can afford and there are good plays to make -> return True (pay)
    - If can afford but paying would leave AI with no mana -> return False
    
    NOTE: This function returns the decision via on_complete(True/False).
    The actual mana payment is handled by the callback in the calling code.
    """
    debug(f"[AI] AI PAY_COLOR_LIST: {colorList}")
    
    active_player = ctx.get_active_player()
    
    # Check affordability first
    can_afford = True
    for color, amt in colorList.items():
        if active_player.mana_pool.get(color, 0) < amt:
            can_afford = False
            break
    
    if not can_afford:
        debug(f"[AI] Cannot afford cost -> choose not to pay")
        if on_complete:
            on_complete(False)
        return
    
    # Check if paying would leave us with zero mana and no plays
    total_mana_before = sum(active_player.mana_pool.values())
    total_cost = sum(colorList.values())
    total_mana_after = total_mana_before - total_cost
    
    # Check if there are playable actions with the remaining mana
    # For weaving, we specifically want to weave good actions
    try:
        from card import CardType, CurrentState
        hand_cards = active_player.deck.get_cards_in_state(CurrentState.HAND)
        actions_in_hand = [c for c in hand_cards if c.card_type == CardType.ACTION]
        
        if actions_in_hand:
            # Weaving is worth it if we have good actions
            debug(f"[AI] Has {len(actions_in_hand)} actions to weave -> choose to pay")
            if on_complete:
                on_complete(True)
        elif total_mana_after <= 0:
            # No actions and would lose all mana -> don't pay
            debug(f"[AI] No actions and would lose all mana -> choose not to pay")
            if on_complete:
                on_complete(False)
        else:
            # No actions but would still have mana -> don't pay
            debug(f"[AI] No actions to weave -> choose not to pay")
            if on_complete:
                on_complete(False)
    except Exception as e:
        debug(f"[AI] Error in ai_pay_colorList_return_bool: {e}")
        if on_complete:
            on_complete(False)


def ai_custom_question_return_choice(ctx, card, question_text, optionsList, on_complete=None, evaluator=None, **kwargs):
    """
    AI version of custom_question_return_choice - makes decisions automatically.

    Accepts arbitrary **kwargs so that callers passing routing hints like
    target_player do not raise TypeError when this AI helper is selected by
    ai_dispatcher.run_ai_card_logic. Routing hints are silently ignored by
    this AI path (the caller has already committed to AI behaviour).
    """
    """
    AI version of custom_question_return_choice - makes decisions automatically.
    """
    debug(f"[AI] Question: {question_text}")
    debug(f"[AI] Options: {optionsList}")
    
    # For "may" questions, choose "Yes"
    if "Do you want" in question_text or "may" in question_text.lower():
        choice = "Yes" if "Yes" in optionsList else optionsList[0]
    else:
        # Default to first option
        choice = optionsList[0]
    
    debug(f"[AI] Chose: {choice}")
    
    if on_complete:
        on_complete(choice)

def ai_search_deck(ctx, card_types, xNum=1, to_top=True, evaluator=None, **kwargs):
    """
    AI version of search deck:
    - Filters by type
    - Chooses highest-value cards using evaluator
    - Places them on top or bottom
    """
    debug(f"[AI] AI SEARCH DECK: {xNum} {card_types}, to_top={to_top}")

    deck = ctx.get_active_player().deck
    cards_in_deck = deck.get_cards_in_state(CurrentState.DECK)

    # Filter by type
    if card_types:
        filtered = [c for c in cards_in_deck if c.card_type.name in card_types]
    else:
        filtered = cards_in_deck

    if not filtered:
        if kwargs.get("on_complete"):
            kwargs["on_complete"]()
        return

    # Choose best cards
    if evaluator:
        ranked = evaluator.rank_cards_by_value([c.card_number for c in filtered])
        best_ids = [cid for cid, _ in ranked[:xNum]]
        chosen = [c for c in filtered if c.card_number in best_ids]
    else:
        chosen = random.sample(filtered, min(xNum, len(filtered)))

    # Move chosen cards
    for card in chosen:
        deck.cards.remove(card)
        if to_top:
            deck.cards.append(card)
        else:
            deck.cards.insert(0, card)

    debug(f"[AI] Searched and arranged: {[c.name for c in chosen]}")

    if kwargs.get("on_complete"):
        kwargs["on_complete"]()

def ai_peak(ctx, x, evaluator=None, **kwargs):
    """
    AI version of PEAK:
    - Look at top X cards
    - Keep highest-value cards on top
    - Send lowest-value cards to bottom
    """
    debug(f"[AI] AI PEAK: Looking at top {x} cards")

    deck = ctx.get_active_player().deck
    top_cards = deck.look_at_top_x(x)

    if not top_cards:
        if kwargs.get("on_complete"):
            kwargs["on_complete"]()
        return

    player = ctx.get_active_player()

    if evaluator:
        ranked = evaluator.rank_cards_by_value([c.card_number for c in top_cards])
        # Best half stay on top
        half = max(1, len(ranked) // 2)
        high_ids = {cid for cid, _ in ranked[:half]}
    else:
        # Fallback: random split
        high_ids = {c.card_number for c in random.sample(top_cards, len(top_cards)//2)}

    top_list = []
    bottom_list = []

    for card in top_cards:
        if card.card_number in high_ids:
            top_list.append(card)
        else:
            bottom_list.append(card)

    # Heroine priority: if we need heroines (<=3 on field), keep them on top
    if _needs_heroine_from_used(ctx, player):
        rescued = []
        for card in bottom_list:
            if card.card_type == CardType.HEROINE:
                top_list.append(card)
                rescued.append(card)
        for card in rescued:
            bottom_list.remove(card)
        if rescued:
            debug(f"[AI] PEAK: Rescued heroines to top: {[c.name for c in rescued]}")

    if top_list:
        deck.add_cards_to_top(top_list)
        debug(f"[AI] Sent to top: {[c.name for c in top_list]}")

    if bottom_list:
        deck.add_cards_to_bottom(bottom_list)
        debug(f"[AI] Sent to bottom: {[c.name for c in bottom_list]}")

    if kwargs.get("on_complete"):
        kwargs["on_complete"]()

def ai_gather(ctx, value, evaluator=None, **kwargs):
    """
    AI version of gather - chooses the best ITEM if available.
    """
    debug(f"[AI] AI GATHER: Looking at top {value} cards")
    
    deck = ctx.get_active_player().deck
    deck_cards = deck.get_cards_in_state(CurrentState.DECK)
    if value > len(deck_cards):
        value = len(deck_cards)
    
    top_cards = deck.look_at_top_x(value)
    item_cards = [c for c in top_cards if c.card_type == CardType.ITEM]
    
    if item_cards:
        if evaluator:
            # Choose highest value item
            item_ids = [c.card_number for c in item_cards]
            ranked = evaluator.rank_cards_by_value(item_ids)
            best_item_id = ranked[0][0]
            chosen = next(c for c in item_cards if c.card_number == best_item_id)
        else:
            # Random
            chosen = random.choice(item_cards)
        
        ctx.get_active_player().add_card_to_hand(chosen)
        ctx.notify_card_draw(chosen)
        top_cards.remove(chosen)
        debug(f"[AI] Gathered: {chosen.name}")
    
    # Move remaining to bottom
    if top_cards:
        deck.add_cards_to_bottom(top_cards)
        debug(f"[AI] Sent to bottom: {[c.name for c in top_cards]}")
    
    on_complete = kwargs.get("on_complete")
    if on_complete:
        on_complete()

def ai_look_top_X_add_Y_TYPE_to_ZONE(ctx, xTopCards, yNumberToHand, cardTypes, destination="HAND", 
                                      move_leftovers_to_bottom=True, evaluator=None, **kwargs):
    """
    AI version of look_top_X_add_Y_TYPE_to_ZONE.
    - Peeks at top X cards
    - Automatically selects highest-value TYPE cards to send to destination
    - Handles leftovers based on move_leftovers_to_bottom flag
    
    Parameters:
        ctx: GameContext
        xTopCards: Number of cards to peek at
        yNumberToHand: How many TYPE cards to select
        cardTypes: Card types to filter for (CardType or list)
        destination: "HAND", "USED", or "FIELD"
        move_leftovers_to_bottom: If True, move leftovers to bottom; if False, return to top
        evaluator: AI evaluator for card value ranking
        on_complete: Callback when done
    """
    on_complete = kwargs.get("on_complete")
    
    debug(f"[AI] AI LOOK_TOP_X_ADD_Y: Looking at top {xTopCards}, selecting {yNumberToHand} {cardTypes} to {destination}")
    
    # 1) Peek at top X cards
    deck = ctx.get_active_player().deck
    all_deck_cards = deck.get_cards_in_state(CurrentState.DECK)
    x = min(xTopCards, len(all_deck_cards))
    
    top_cards = deck.look_at_top_x(x)
    
    # 2) Normalize cardTypes to list
    types = cardTypes if isinstance(cardTypes, (list, tuple)) else [cardTypes]
    for i in range(len(types)):
        if isinstance(types[i], str):
            types[i] = CardType[types[i].upper()]
    
    # 3) Filter eligible TYPE cards
    eligible = [c for c in top_cards if c.card_type in types]
    
    debug(f"[AI] Found {len(eligible)} eligible cards out of {len(top_cards)}")
    
    # 4) No eligible cards - just handle leftovers and finish
    if not eligible:
        if move_leftovers_to_bottom and top_cards:
            deck.add_cards_to_bottom(top_cards)
            debug(f"[AI] No eligible cards - moved {len(top_cards)} to bottom")
        if on_complete:
            on_complete()
        return
    
    # 5) Determine which cards to select
    if len(eligible) <= yNumberToHand:
        selected = eligible
    else:
        # Use evaluator to choose highest-value cards
        if evaluator:
            ranked = evaluator.rank_cards_by_value([c.card_number for c in eligible])
            best_ids = [cid for cid, _ in ranked[:yNumberToHand]]
            selected = [c for c in eligible if c.card_number in best_ids]
        else:
            # Fallback: random selection
            selected = random.sample(eligible, yNumberToHand)
    
    # 6) Send selected cards to destination
    for card in selected:
        if destination == "HAND":
            ctx.get_active_player().add_card_to_hand(card)
            debug(f"[AI] Added to hand: {card.name}")
        elif destination == "USED":
            card.current_state = CurrentState.USED
            debug(f"[AI] Sent to used: {card.name}")
        elif destination == "FIELD":
            try:
                ctx.play_from_zone_without_cost(card, CurrentState.DECK)
                debug(f"[AI] Played to field: {card.name}")
            except Exception as e:
                debug(f"[AI] Error playing {card.name} to field: {e}")
                card.current_state = destination
        
        # Remove from top_cards (for leftover handling)
        if card in top_cards:
            top_cards.remove(card)
    
    # 7) Handle leftovers
    if top_cards:
        if move_leftovers_to_bottom:
            deck.add_cards_to_bottom(top_cards)
            debug(f"[AI] Moved {len(top_cards)} leftovers to bottom")
        # If move_leftovers_to_bottom=False, they stay at top (already there)
    
    if on_complete:
        on_complete()

def ai_look_top_x_add_y_TYPE_to_hand_rest_bottom(ctx, xTopCards, yNumberToHand, cardTypes, evaluator=None, **kwargs):
    """
    AI version of look_top_x_add_y_TYPE_to_hand_rest_bottom.
    Automatically selects highest-value TYPE cards.
    """
    return ai_look_top_X_add_Y_TYPE_to_ZONE(
        ctx, 
        xTopCards=xTopCards, 
        yNumberToHand=yNumberToHand, 
        cardTypes=cardTypes, 
        destination="HAND",
        move_leftovers_to_bottom=True, 
        evaluator=evaluator, 
        **kwargs
    )

def ai_look_top_x_add_y_TYPE_to_hand_rest_shuffle(ctx, xTopCards, yNumberToHand, cardTypes, evaluator=None, **kwargs):
    """
    AI version of look_top_x_add_y_TYPE_to_hand_rest_shuffle.
    Automatically selects highest-value TYPE cards.
    """
    return ai_look_top_X_add_Y_TYPE_to_ZONE(
        ctx, 
        xTopCards=xTopCards, 
        yNumberToHand=yNumberToHand, 
        cardTypes=cardTypes, 
        destination="HAND",
        move_leftovers_to_bottom=False,  # Shuffle back to deck (don't reorder)
        evaluator=evaluator, 
        **kwargs
    )

def ai_recall(ctx, max_cost, evaluator=None, **kwargs):
    """
    AI version of recall - automatically selects best Event to recall.
    Recall X: Choose 1 Event from USED with printed cost <= max_cost.
    """
    debug(f"[AI] AI RECALL: max_cost={max_cost}")
    
    current_player = ctx.get_active_player()
    used_cards = current_player.deck.get_cards_in_state(CurrentState.USED)
    
    # Filter to Events with cost <= max_cost
    eligible = [
        card for card in used_cards
        if card.card_type == CardType.EVENT and card.printed_cost <= max_cost
    ]
    
    debug(f"[AI] Eligible events for recall: {[c.name for c in eligible]}")
    
    if not eligible:
        debug("[AI] No eligible events to recall")
        if kwargs.get("on_complete"):
            kwargs["on_complete"]()
        return
    
    # Choose best event
    if evaluator:
        ranked = evaluator.rank_cards_by_value([c.card_number for c in eligible])
        best_id = ranked[0][0]
        chosen = next(c for c in eligible if c.card_number == best_id)
    else:
        # Random if no evaluator
        chosen = random.choice(eligible)
    
    debug(f"[AI] Recalling: {chosen.name}")
    
    # Move to field and play
    chosen.current_state = CurrentState.FIELD
    current_player.play_card(chosen)
    
    if kwargs.get("on_complete"):
        kwargs["on_complete"]()

def ai_gain_control_of_x_type_from_state_and_play(ctx, card_type, from_state, outcome_state, xNum, 
                                                   evaluator=None, **kwargs):
    """
    AI version of gain_control_of_x_type_from_state_and_play.
    Automatically selects highest-value cards to take control of.
    """
    debug(f"[AI] AI GAIN_CONTROL: up to {xNum} {card_type} from {from_state} to {outcome_state}")
    
    inactive_player = ctx.get_inactive_player()
    
    # Normalize types and states
    def normalize_types(t):
        if isinstance(t, str):
            return [CardType[t.upper()]]
        elif isinstance(t, CardType):
            return [t]
        else:
            return list(t) if isinstance(t, (list, tuple)) else [t]
    
    def normalize_states(s):
        if isinstance(s, str):
            return [CurrentState[s.upper()]]
        elif isinstance(s, CurrentState):
            return [s]
        else:
            return list(s) if isinstance(s, (list, tuple)) else [s]
    
    normalized_types = normalize_types(card_type)
    normalized_from_states = normalize_states(from_state)
    normalized_outcome_states = normalize_states(outcome_state)
    
    # Gather eligible cards from inactive player
    all_cards = []
    for state in normalized_from_states:
        all_cards.extend(inactive_player.deck.get_cards_in_state(state))
    
    eligible = [c for c in all_cards if c.card_type in normalized_types]
    
    debug(f"[AI] Eligible cards: {[c.name for c in eligible]}")
    
    if not eligible:
        if kwargs.get("on_complete"):
            kwargs["on_complete"]()
        return
    
    # Select up to xNum highest-value cards
    if len(eligible) <= xNum:
        selected = eligible
    else:
        if evaluator:
            ranked = evaluator.rank_cards_by_value([c.card_number for c in eligible])
            best_ids = [cid for cid, _ in ranked[:xNum]]
            selected = [c for c in eligible if c.card_number in best_ids]
        else:
            selected = random.sample(eligible, xNum)
    
    # Move selected cards to outcome state(s)
    for i, card in enumerate(selected):
        outcome_st = normalized_outcome_states[i] if i < len(normalized_outcome_states) else normalized_outcome_states[-1]
        
        if outcome_st == CurrentState.FIELD:
            try:
                ctx.play_from_zone_without_cost(card, card.current_state)
            except Exception as e:
                debug(f"[AI] Error playing {card.name}: {e}")
                card.current_state = outcome_st
        else:
            card.current_state = outcome_st
        
        debug(f"[AI] Took control of: {card.name}")
    
    if kwargs.get("on_complete"):
        kwargs["on_complete"]()

def ai_flip(ctx, xNum, fromState="HAND", evaluator=None, **kwargs):
    """
    AI version of flip - moves cards from fromState to top of deck.
    AI picks high-value cards to flip (heroines > actions > charms > items > events).
    """
    debug(f"[AI] AI FLIP: Moving {xNum} cards from {fromState} to top of deck")
    
    from card import CurrentState, CardType
    
    if isinstance(fromState, str):
        fromState = CurrentState[fromState.upper()]
    
    state_cards = ctx.get_active_player().deck.get_cards_in_state(fromState)
    
    if xNum > len(state_cards):
        xNum = len(state_cards)
    
    if xNum == 0:
        on_complete = kwargs.get("on_complete", None)
        if on_complete:
            on_complete()
        return
    
    # AI picks lowest-value cards to flip (keep high-value cards in hand)
    # Value order: heroines (keep), actions (keep), charms (keep), items (flip), events (flip)
    def card_value(card):
        values = {
            CardType.HEROINE: 100,
            CardType.ACTION: 80,
            CardType.CHARM: 60,
            CardType.EVENT: 40,
            CardType.ITEM: 20,
        }
        return values.get(card.card_type, 50)
    
    # Sort by value ascending - flip lowest value first
    sorted_cards = sorted(state_cards, key=card_value)
    cards_to_flip = sorted_cards[:xNum]
    
    ctx.get_active_player().deck.add_cards_to_top(cards_to_flip)
    ctx.notification_manager.show(
        "deck",
        card_list=cards_to_flip, 
        message=f"[AI] Card(s) Flipped to Top of DECK:"
    )
    
    on_complete = kwargs.get("on_complete", None)
    if on_complete:
        on_complete()


def ai_dream(ctx, xNum, evaluator=None, **kwargs):
    """
    AI version of dream - creates random cards into USED pile.
    Dream is pure RNG, so AI just accepts the result.
    """
    debug(f"[AI] AI DREAM: Creating {xNum} cards")
    
    on_complete = kwargs.get("on_complete")
    if on_complete:
        on_complete()


def ai_twirl(ctx, xNum, evaluator=None, **kwargs):
    """
    AI version of twirl.
    Reorders the bottom xNum cards of the deck.
    Twirl is just reordering - no strategic advantage to changing order for AI.
    """
    debug(f"[AI] AI TWIRL: Keeping bottom {xNum} cards in order")
    
    from card import CurrentState
    
    deck_cards = ctx.get_active_player().deck.get_cards_in_state(CurrentState.DECK)
    
    if xNum > len(deck_cards):
        xNum = len(deck_cards)
    
    # For AI, just keep the bottom cards in their current order
    bottom_cards = deck_cards[-xNum:]
    ordered_cards = list(bottom_cards)
    
    on_complete = kwargs.get("on_complete", None)
    
    # Directly reorder without modal
    player = ctx.get_active_player()
    cards_to_remove = [card for card in player.deck.cards if card in bottom_cards]
    for card in cards_to_remove:
        while card in player.deck.cards:
            player.deck.cards.remove(card)
    
    for card in ordered_cards:
        player.deck.cards.append(card)
    
    debug(f"[AI] Twirl complete")
    
    if on_complete:
        on_complete()


def ai_illuminate(ctx, xNum, evaluator=None, **kwargs):
    """
    AI version of illuminate.
    Reorders the top X cards of the active player's deck using AI priorities.
    """
    debug(f"[AI] AI ILLUMINATE: Reordering top {xNum} cards")

    active_player = ctx.get_active_player()
    deck_cards = active_player.deck.get_cards_in_state(CurrentState.DECK)

    if not deck_cards or xNum <= 0:
        if kwargs.get("on_complete"):
            kwargs["on_complete"]()
        return

    xNum = min(xNum, len(deck_cards))
    top_cards = deck_cards[:xNum]

    ordered = None

    ai_obj = getattr(ctx, "ai_opponent", None)
    if ai_obj and hasattr(ai_obj, "rank_cards_for_illuminate"):
        try:
            ordered = ai_obj.rank_cards_for_illuminate(top_cards, ctx, player=active_player)
        except Exception as ex:
            debug(f"[AI] rank_cards_for_illuminate failed, using fallback ordering: {ex}")

    if ordered is None:
        if evaluator:
            ranked = evaluator.rank_cards_by_value([c.card_number for c in top_cards])
            rank_lookup = {cid: score for cid, score in ranked}
            ordered = sorted(top_cards, key=lambda c: rank_lookup.get(c.card_number, 0), reverse=True)
        else:
            ordered = list(top_cards)

    for card in list(active_player.deck.cards):
        if card in top_cards:
            active_player.deck.cards.remove(card)

    for card in reversed(ordered):
        active_player.deck.cards.insert(0, card)

    debug(f"[AI] Illuminate order: {[c.name for c in ordered]}")

    if kwargs.get("on_complete"):
        kwargs["on_complete"]()


def ai_return_from_used_pile(ctx, xNumberToHand, cardTypes, destination="DECK",
                             mayDecision=False, evaluator=None, **kwargs):
    """
    AI version of return_from_used_pile.
    Automatically selects highest-value cards to return.
    If mayDecision=True, AI always chooses to return (greedy play).
    """
    debug(f"[AI] AI RETURN_FROM_USED: {xNumberToHand} {cardTypes} to {destination}")
    
    current_player = ctx.get_active_player()
    used_cards = current_player.deck.get_cards_in_state(CurrentState.USED)
    
    # Normalize cardTypes
    types = cardTypes if isinstance(cardTypes, (list, tuple)) else [cardTypes]
    for i in range(len(types)):
        if isinstance(types[i], str):
            types[i] = CardType[types[i].upper()]
    
    # Filter by type
    eligible = [c for c in used_cards if c.card_type in types]
    
    if not eligible:
        debug(f"[AI] No {cardTypes} cards in used pile")
        if kwargs.get("on_complete"):
            kwargs["on_complete"]()
        return
    
    # When returning to DECK and we need heroines, prioritize them
    needs_heroine = (destination == "DECK" and _needs_heroine_from_used(ctx, current_player))
    
    # Choose which cards to return
    if evaluator and len(eligible) > xNumberToHand:
        if needs_heroine:
            # Prioritize heroines, fill with highest-value non-heroines
            heroines = [c for c in eligible if c.card_type == CardType.HEROINE]
            others = [c for c in eligible if c.card_type != CardType.HEROINE]
            if heroines:
                chosen = list(heroines[:xNumberToHand])
                if len(chosen) < xNumberToHand and others:
                    fill_needed = xNumberToHand - len(chosen)
                    ranked = evaluator.rank_cards_by_value([c.card_number for c in others])
                    best_ids = [cid for cid, _ in ranked[:fill_needed]]
                    fill = [c for c in others if c.card_number in best_ids]
                    chosen.extend(fill)
            else:
                # No heroines — fall through to normal logic below
                pass
        
        if not needs_heroine or not heroines:
            # Normal logic: highest-value, with ITEM color-scoring
            if any(c.card_type == CardType.ITEM for c in eligible):
                missing = _get_missing_colors(current_player)
                scored = [(
                    _score_item_by_missing_colors(c, missing)[0],
                    evaluator.get_card_value(c.card_number) if hasattr(evaluator, "get_card_value") else 0,
                    c
                ) for c in eligible]
                scored.sort(key=lambda x: (-x[0], -x[1], x[2].name))
                chosen = [c for _, _, c in scored[:xNumberToHand]]
            else:
                ranked = evaluator.rank_cards_by_value([c.card_number for c in eligible])
                best_ids = [cid for cid, _ in ranked[:xNumberToHand]]
                chosen = [c for c in eligible if c.card_number in best_ids]
    else:
        chosen = random.sample(eligible, min(xNumberToHand, len(eligible)))
    
    # Return chosen cards to destination
    for card in chosen:
        if destination == "DECK":
            card.current_state = CurrentState.DECK
            current_player.deck.add_cards_to_top([card])
        elif destination == "HAND":
            card.current_state = CurrentState.HAND
            current_player.add_card_to_hand(card)
        else:
            card.current_state = CurrentState[destination.upper()]
        
        debug(f"[AI] Returned to {destination}: {card.name}")
    
    if kwargs.get("on_complete"):
        kwargs["on_complete"]()

def ai_reveal_zone_with_decision(ctx, zone, questionText, optionList, evaluator=None, **kwargs):
    """
    AI version of reveal_zone_with_decision.
    AI auto-confirms viewing zones and makes strategic decisions based on the question.
    """
    debug(f"[AI] Viewing zone: {zone}")
    debug(f"[AI] Question: {questionText}")
    debug(f"[AI] Options: {optionList}")
    
    # Get the zone cards
    if zone.upper() == "HAND":
        if "opponent" in questionText.lower() or "your opponent" in questionText:
            target_player = ctx.get_inactive_player()
        else:
            target_player = ctx.get_active_player()
        zone_cards = target_player.deck.get_cards_in_state(CurrentState.HAND)
    else:
        # For other zones, default behavior
        zone_cards = []
    
    # Make decision based on question
    choice = optionList[0]  # Default to first option
    
    if "judgment of the mind" in questionText.lower():
        # Judgment of the Mind: choose between shuffle or draw
        non_heroine_cards = [c for c in zone_cards if c.card_type != CardType.HEROINE]
        if non_heroine_cards:
            # If opponent has non-Heroine cards, shuffle one in
            choice = "OP Shuffles In"
        else:
            # Otherwise, draw 2
            choice = "Draw 2 cards"
    # Add more decision logic for other cards as needed
    
    debug(f"[AI] Chose: {choice}")
    
    if kwargs.get("on_complete"):
        # Mirror helpers.reveal_zone_with_decision behavior:
        # - pass choice only when multiple options exist
        # - no-arg callback when this is effectively an OK/ack flow
        if len(optionList) > 1:
            kwargs["on_complete"](choice)
        else:
            kwargs["on_complete"]()


def ai_petal_bloom_ceremony(ctx, evaluator=None, **kwargs):
    """
    AI version of Petal Bloom Ceremony.

    Reveal the bottom card of DECK:
    - If EVENT or HEROINE: AI chooses FIELD.
    - Otherwise: AI chooses DRAW.
    """
    on_complete = kwargs.get("on_complete", None)

    active_player = ctx.get_active_player()
    deck_cards = active_player.deck.get_cards_in_state(CurrentState.DECK)

    if not deck_cards:
        debug("[AI] Petal Bloom Ceremony: deck is empty, no action.")
        if on_complete:
            on_complete()
        return False

    bottom_card = deck_cards[-1]
    drew = 0
    debug(f"[AI] Petal Bloom Ceremony reveals bottom card: {bottom_card.name} ({bottom_card.card_type.value})")

    # Prefer cheating EVENT/HEROINE directly onto the field.
    if bottom_card.card_type in (CardType.EVENT, CardType.HEROINE):
        played = ctx.play_from_zone_without_cost(bottom_card, "DECK")
        if played:
            debug(f"[AI] Petal Bloom Ceremony chose FIELD for {bottom_card.name}")
        else:
            debug(f"[AI] Petal Bloom Ceremony FIELD failed for {bottom_card.name}, fallback to DRAW")
            drawn = active_player.deck.draw_x_cards_from_bottom(1)
            for card in drawn:
                ctx.notify_card_draw(card)
            drew += len(drawn)
    else:
        drawn = active_player.deck.draw_x_cards_from_bottom(1)
        for card in drawn:
            ctx.notify_card_draw(card)
        drew += len(drawn)
        debug(f"[AI] Petal Bloom Ceremony chose DRAW for {bottom_card.name}")

    # Journey tally: this bottom-deck draw bypasses helpers.draw_from_bottom.
    journey = getattr(ctx, "journey", None)
    if journey is not None and drew:
        journey.on_cards_drawn(ctx, active_player, drew)

    if on_complete:
        on_complete()

    return True


def ai_reveal_top_or_bottom_x_with_decision_simple(ctx, x, isTop, questionText, optionList, on_complete=None, **kwargs):
    """
    AI version of reveal_top_or_bottom_x_with_decision_simple.
    Skips the reveal modal and immediately proceeds with the first option (auto-confirm).
    """
    debug(f"[AI] Auto-confirming reveal preview: '{questionText}'")
    choice = optionList[0] if isinstance(optionList, list) and optionList else "OK."
    if on_complete:
        on_complete(choice)


def ai_randomly_insert_x_to_y_deck_from_zone(ctx, xNum, yPlayer, fromZone,
                                              mayDecision=False,
                                              randomSelect=False,
                                              evaluator=None, **kwargs):
    """
    AI version of randomly_insert_x_to_y_deck_from_zone.
    For mayDecision=True: AI always chooses to insert (greedy).
    For non-random selection: AI picks randomly from available cards.
    """
    debug(f"[AI] AI RANDOMLY_INSERT: {xNum} card(s) from {fromZone} for player {yPlayer}")

    on_complete = kwargs.get("on_complete")

    if yPlayer == "ACTIVE":
        player = ctx.get_active_player()
    else:
        player = ctx.get_inactive_player()

    deck = player.deck
    cards_in_zone = deck.get_cards_in_state(fromZone)

    if not cards_in_zone:
        debug("[AI] No cards available in zone; skipping insert.")
        if on_complete:
            on_complete()
        return True

    max_pick = min(xNum, len(cards_in_zone))

    # Normalize fromZone to enum for consistent comparison
    if isinstance(fromZone, str):
        fromZone = CurrentState[fromZone.upper()]

    # For the AI's own deck, prefer items that produce missing mana colors.
    # Never help the opponent — only use color-awareness when yPlayer == "ACTIVE".
    if not randomSelect and yPlayer == "ACTIVE":
        # NEW: When returning from USED and we need heroines, prioritize them
        if fromZone == CurrentState.USED and _needs_heroine_from_used(ctx, player):
            heroines = [c for c in cards_in_zone if c.card_type == CardType.HEROINE]
            others = [c for c in cards_in_zone if c.card_type != CardType.HEROINE]

            chosen = list(heroines[:max_pick])  # Take all heroines up to max
            if len(chosen) < max_pick and others:
                # Fill rest with items that fix missing colors, then highest-value
                missing = _get_missing_colors(player)
                scored = [(
                    _score_item_by_missing_colors(c, missing)[0],
                    evaluator.get_card_value(c.card_number) if evaluator and hasattr(evaluator, "get_card_value") else 0,
                    c
                ) for c in others]
                scored.sort(key=lambda x: (-x[0], -x[1], x[2].name))
                fill = [c for _, _, c in scored[:max_pick - len(chosen)]]
                chosen.extend(fill)
        else:
            missing = _get_missing_colors(player)
            # Tuple: (missing_color_score, evaluator_value, card)
            scored = [(
                _score_item_by_missing_colors(c, missing)[0],
                evaluator.get_card_value(c.card_number) if evaluator and hasattr(evaluator, "get_card_value") else 0,
                c
            ) for c in cards_in_zone]
            scored.sort(key=lambda x: (-x[0], -x[1], x[2].name))
            chosen = [c for _, _, c in scored[:max_pick]]
    else:
        chosen = random.sample(cards_in_zone, max_pick)

    deck.insert_cards_randomly_no_shuffle(chosen)
    debug(f"[AI] Randomly inserted {len(chosen)} card(s) into deck.")

    if on_complete:
        on_complete()
    return True