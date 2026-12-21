from debug_log import debug

# NOTE: do NOT import ingame_context here. Helpers resolve everything they need
# from the ``ctx`` they are handed, so this module has no real dependency on the
# context module. Two reasons it must stay that way (pinned by test_import_order):
#
#   1. It is the far end of the import cycle
#      ingame_context -> game.effects.dispatcher -> ai_dispatcher -> helpers,
#      so a back-edge here re-closes it: any fresh ``import game.effects*`` (or
#      ``import ai_dispatcher``) dies with "partially initialized module".
#   2. ``from ingame_context import *`` bound whatever ingame_context had defined
#      *so far* -- the whole module when the import started inside game.effects,
#      only its first few lines when it started at ingame_context. Since every
#      handler does ``from game.effects.helpers import *``, that made the handler
#      namespace depend on the entry point, leaking dispatcher/VALID_SETS/
#      GameContext into handlers in some orders and not others.
#
# The names the handlers actually read out of this namespace -- CardType,
# CurrentState, CardEffect, debug, random -- are imported from their real homes
# below, which is also where ingame_context got them from.
from card import CardType, CurrentState, MAX_FROZEN_CARDS_PER_HAND
from ingame_effects import * # gives us the modal helper (CardEffect, InGameEffects)
import game_assets
import random  # re-exported to the handler star imports (see above)
from kivy.clock import Clock
from PastelColors import PastelColorRGBA
import uuid
from game.ui.layout_config import TURN_CHANGE_OVERLAY_LAYOUT


def _show_effect_banner(ctx, text, color=None, overlay_color=None, icon_path=None, icon_size=64):
    """Show a large no-frame effect banner using turn-overlay-style settings.

    ``icon_path`` optionally draws a small image above the text (the Deck Power
    icon). Left None by every other caller so existing banners are unchanged.
    """
    overlay_cfg = TURN_CHANGE_OVERLAY_LAYOUT
    pos_hint = overlay_cfg.get("pos_hint", {"center_x": 0.5, "center_y": 0.56})
    ctx.modals.show_text_popup_no_border(
        what_text=text,
        color=color if color is not None else overlay_cfg.get("color", PastelColorRGBA.MAUVE.value),
        font_name=overlay_cfg.get("font_name"),
        font_size=overlay_cfg.get("font_size", "84sp"),
        label_pos_hint={"center_x": pos_hint.get("center_x", 0.5), "center_y": pos_hint.get("center_y", 0.56)},
        fade_in_duration=overlay_cfg.get("fade_in_duration", 0.0),
        hold_duration=overlay_cfg.get("hold_duration", 1.0),
        fade_out_duration=overlay_cfg.get("fade_out_duration", 0.4),
        modal_size=(1000, 460),
        overlay_color=overlay_color,
        icon_path=icon_path,
        icon_size=icon_size,
    )

def _show_opponent_action_banner(ctx, text, color=None, overlay_color=None):
    """Show the opponent-action overlay on the game screen (amber, lower position).

    Falls back to _show_effect_banner if the screen reference is not available.

    In multiplayer, the engine runs on the server (no Kivy screen) so the
    overlay can't be drawn directly. Instead we queue a network event that
    ``net.server.handle_action`` flushes in the same delta as the snapshot,
    so the opponent client renders the banner without waiting for the next
    ticker tick.
    """
    if getattr(ctx, "game_mode", "") == "multiplayer":
        try:
            ctx.queue_network_event("opponent_action_banner", {"text": text})
        except Exception:
            pass
        return
    screen = getattr(ctx, 'screen_ref', None)
    if screen and hasattr(screen, 'show_opponent_action_overlay'):
        screen.show_opponent_action_overlay(text)
    else:
        _show_effect_banner(ctx, text, color=color, overlay_color=overlay_color)



def _send_remote_decision_resolution(ctx, decision_id, target_player, selected_cards, impact_choice):
    """Send a private post-resolution zone state to an opponent chooser."""
    if not decision_id or not selected_cards or target_player is None:
        return
    screen = getattr(ctx, "screen_ref", None)
    network = getattr(screen, "mp", None) if screen is not None else None
    send_resolution = getattr(network, "send_decision_resolution", None)
    target_player_id = getattr(network, "opponent_player_id", "") if network is not None else ""
    sender_player_id = getattr(network, "player_id", "") if network is not None else ""
    deck = getattr(target_player, "deck", None)
    cards = list(getattr(deck, "cards", []) or []) if deck is not None else []
    card_states = []
    for card in cards:
        card_id = str(getattr(card, "card_ingame_identifier", "") or "")
        if not card_id:
            continue
        state = getattr(getattr(card, "current_state", None), "name", None)
        if state is None:
            state = str(getattr(card, "current_state", "")).upper()
        card_states.append({"card_ingame_identifier": card_id, "state": state})
    deck_order = [
        str(getattr(card, "card_ingame_identifier", "") or "")
        for card in cards
        if getattr(getattr(card, "current_state", None), "name", None) == "DECK"
        # String-state fallback (mirrors the card_states loop above). The old
        # expression getattr(CurrentState.X, "") raised AttributeError on the
        # first non-DECK card, killing the resolution ("Exception in modal
        # callback: 'CurrentState' object has no attribute ''").
        or str(getattr(card, "current_state", "")).upper() == "DECK"
    ]
    if not callable(send_resolution) or not target_player_id or not sender_player_id or not card_states:
        return
    send_resolution({
        "decision_id": str(decision_id),

        "player_id": sender_player_id,
        "target_player_id": target_player_id,
        "operation": str(impact_choice).upper(),
        "to_state": "DECK" if str(impact_choice).upper() in {"SHUFFLE", "FLIP", "TUCK"} else (
            "USED" if str(impact_choice).upper() == "DESTROY" else "HAND"
        ),
        "affected_card_ids": [
            str(getattr(card, "card_ingame_identifier", "") or "")
            for card in selected_cards
        ],
        "card_states": card_states,
        "deck_order": deck_order,
    })


def _log_cards(ctx, cards):
    """Format card names for a game-log entry.

    In multiplayer the log is broadcast to BOTH clients via the snapshot, so
    card names from private zones (hand/deck) must not be revealed — fall
    back to a count. Single-player keeps full names for readability.
    """
    is_mp = getattr(ctx, "game_mode", "human") == "multiplayer"
    if is_mp:
        if len(cards) == 1:
            return "a card"
        return f"{len(cards)} cards"
    names = [getattr(c, "name", "?") for c in cards]
    return ", ".join(names)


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
        # Track extra draws for quest progress
        if hasattr(ctx, 'quest_tracker') and ctx.quest_tracker:
            ctx.quest_tracker.on_draw_effect(int(amount))
    elif isOP:
        debug(f"[DEBUG] DRAW EFFECT. OP Drawing {amount} card(s)!")
        cards = ctx.get_inactive_player().deck.draw_x_cards(int(amount))
        _show_opponent_action_banner(ctx, f"OP Draws {amount}")

    # Journey: "draw N cards" counts real deck->hand draws, per seat.
    journey = getattr(ctx, "journey", None)
    if journey is not None:
        draw_player = ctx.get_inactive_player() if isOP else ctx.get_active_player()
        journey.on_cards_drawn(ctx, draw_player, len(cards))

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

    # Journey: a bottom-deck draw is a draw.
    journey = getattr(ctx, "journey", None)
    if journey is not None:
        journey.on_cards_drawn(ctx, ctx.get_active_player(), len(cards))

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

    # --- Remote opponent-decision path (multiplayer only) ---
    # When the discarding seat is the opponent, that client picks the cards.
    # Only this (authoritative) client applies the discard; the opponent gets
    # a display-only list of their hand and returns selected instance IDs.
    is_multiplayer = getattr(ctx, "game_mode", "") == "multiplayer"
    remote_choice = (
        is_multiplayer
        and target_player is not ctx.get_active_player()
        and not isRandom
    )
    if remote_choice:
        screen = getattr(ctx, "screen_ref", None)
        network = getattr(screen, "mp", None) if screen is not None else None
        network_begin = getattr(network, "begin_remote_decision", None)
        opponent_id = getattr(network, "opponent_player_id", "") if network is not None else ""
        if callable(network_begin) and opponent_id:
            card_data = [
                {
                    "card_number": int(getattr(card, "card_number", 0) or 0),
                    "card_ingame_identifier": getattr(card, "card_ingame_identifier", ""),
                    "owner_id": opponent_id,
                }
                for card in hand_cards
            ]
            decision_id = uuid.uuid4().hex
            selection_count = min(max(0, int(xNum)), len(hand_cards))
            request = {
                "decision_id": decision_id,
                "decision_type": "select_cards",
                "decision_player_id": opponent_id,
                "selection_count": selection_count,
                "card_list": card_data,
                "requesting_player_id": getattr(network, "player_id", ""),
                "question": kwargs.get(
                    "question",
                    f"Discard {xNum} card{'s' if xNum != 1 else ''}.",
                ),
                "timeout_seconds": int(kwargs.get("decision_timeout_seconds", 90)),
            }

            def _discard_random():
                try:
                    target_player.deck.randomly_discard_x_cards(xNum)
                    try:
                        target_player.discarded_this_turn = True
                    except Exception:
                        pass
                except Exception as exc:
                    debug(f"[DEBUG] Random discard fallback failed: {exc}")
                on_complete = kwargs.get("on_complete", None)
                if on_complete:
                    on_complete()

            def _remote_response(response):
                selected_ids = set(response.get("selected_cards", []))
                selected = [
                    card for card in hand_cards
                    if getattr(card, "card_ingame_identifier", "") in selected_ids
                ]
                # Cancellation/timeout with no valid eligible card: discard at
                # random so the effect chain cannot hang.
                if response.get("cancelled") and not selected_ids:
                    _discard_random()
                    return
                if len(selected) != selection_count:
                    debug("[DEBUG] Remote discard decision returned an invalid selection")
                    return
                _modal_callback(selected)

            if network_begin(request, _remote_response):
                return
            # Never prompt the caster for the opponent's discard. If the
            # decision channel is busy, discard at random and continue.
            debug("[DEBUG] Remote discard decision unavailable; discarding at random")
            _discard_random()
            return

    # Open the modal for the target player to choose cards
    # If the target is not the current player, you may want to force a reveal or different UI flow.
    # Here we assume the modal system handles showing the modal to the correct player.
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=hand_cards,
        num_cards=xNum,
        title=f"Discard {xNum} card{'s' if xNum != 1 else ''}.",
        callback=_modal_callback,
        dismissal_callback=_on_dismiss,
        owner_reference=target_player,  # to display ownership of cards
        target_player=target_player,    # explicit MP route: the DISCARDING seat must answer
    )

def reveal_zone_with_decision(ctx, zone, questionText, optionList, **kwargs):
    """ This function will show a modal with the current contents of the opponents 'zone'. 
    It will ask the player the questionText, with the OptionList as selectable buttons. It will return the chosen Option as a String.
    
    Parameters:
    questionText = String with the question to ask the player.
    optionList = List of strings with text for the option buttons.
    kwarg top_card reveals the top card
    kwarg bot_card reveals the bot card
    kwarg player reveals the players zone
    """

    #zone is probably a string, lets make it a CurrentState object
    if isinstance(zone, str):
        zone = CurrentState[zone.upper()]

    
    #lets get all the cards in the op's zone 
    # Get all cards in the zone
    card_hands = ctx.get_inactive_player().deck.get_cards_in_state(zone)

    #we should check for kwarg "player" and if that is true, we want to reveal their cards rather than ops
    is_player = kwargs.get("player", False)
    if is_player:
        card_hands = ctx.get_active_player().deck.get_cards_in_state(zone)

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

    # Log revealed opponent hand contents for game-log traceability.
    # Default behavior logs full hand details whenever an effect reveals opponent HAND,
    # unless explicitly disabled by log_hand_reveal=False.
    should_log_hand_reveal = kwargs.get("log_hand_reveal", None)
    if should_log_hand_reveal is None:
        should_log_hand_reveal = (
            zone == CurrentState.HAND
            and not is_player
            and not is_top
            and not is_bot
        )

    if should_log_hand_reveal and hasattr(ctx, "log_game_event"):
        viewer = ctx.get_active_player()
        target = ctx.get_inactive_player()

        if card_hands:
            grouped = {}
            for seen_card in card_hands:
                grouped[seen_card.name] = grouped.get(seen_card.name, 0) + 1
            seen_text = ", ".join(
                f"{name} x{count}" for name, count in sorted(grouped.items(), key=lambda item: item[0])
            )
        else:
            seen_text = "empty"

        ctx.log_game_event(
            f"Looked at {target.name}'s hand: {seen_text}.",
            actor=getattr(viewer, "name", None),
            phase=getattr(ctx.CurrentGameState, "name", str(ctx.CurrentGameState)),
        )

    #we're going to use the show_card_list_with_question to accomplish this.
    ctx.modals.show_card_list_with_question(
        message=questionText,
        card_list=card_hands,
        options=optionList,
        callback=_weBack,
        target_player=ctx.get_active_player(),  # explicit MP route
    )
#end reveal_zone_with_decision

def reveal_top_or_bottom_x_with_decision_simple(ctx, x, isTop, questionText, optionList, on_complete=None):
    """
    Reveals the top X or bottom X cards of the ACTIVE player's deck in a modal,
    then presents optionList as selectable buttons. Returns the chosen option
    via on_complete(choice).

    Parameters:
        ctx          – GameContext
        x            – number of cards to reveal
        isTop        – True = reveal top X, False = reveal bottom X
        questionText – text to display above the cards
        optionList   – list of button labels
        on_complete  – callback(choice)
    """

    # Get the deck
    deck = ctx.get_active_player().deck

    # Get all cards in DECK state
    cards_in_deck = deck.get_cards_in_state(CurrentState.DECK)

    # Determine which X cards to reveal
    if isTop:
        reveal_list = cards_in_deck[:x]
    else:
        reveal_list = cards_in_deck[-x:] if x > 0 else []

    # Safety: always a list
    if reveal_list is None:
        reveal_list = []

    # Callback wrapper
    def _return_choice(choice):
        if on_complete:
            on_complete(choice)

    # Show modal with revealed cards + options
    ctx.modals.show_card_list_with_question(
        message=questionText,
        card_list=reveal_list,
        options=optionList,
        callback=_return_choice,
        target_player=ctx.get_active_player(),  # explicit MP route
    )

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
      - impactChoice : STRING one of ["DESTROY", "SHUFFLE", "FLIP", "TUCK", "HAND"]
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

    # ``whichPlayer`` describes whose cards are affected; it does not say who
    # is allowed to choose them. Keep caster-choice as the default so existing
    # opponent-targeting effects remain unchanged.
    decision_player_ref = kwargs.get("decision_player", "self")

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
    decision_players = _resolve_players(decision_player_ref)
    decision_player = decision_players[0] if decision_players else ctx.get_active_player()

    # --- Gather matching cards ---
    matching_cards = []

    for player in target_players:
        for state in parsed_states:
            cards_in_state = player.deck.get_cards_in_state(state)
            for card in cards_in_state:
                if card.card_type in parsed_types:
                    matching_cards.append(card)

    # Optional caller-provided filter (e.g. only cards the opponent controls
    # more than 1-of). Applies to both the local modal and the MP remote list.
    card_filter = kwargs.get("card_filter", None)
    if callable(card_filter):
        matching_cards = [card for card in matching_cards if card_filter(card)]

    # Debug: show card names, IDs, and Python object ids
    cards_debug = [f"{c.name} (id={c.card_ingame_identifier}, obj={id(c)})" for c in matching_cards]
    debug(f"[DEBUG] Matching cards: {cards_debug}")
    debug(f"[DEBUG] Total matching cards: {len(matching_cards)}")

    # --- No matches: popup + on_complete ---
    if not matching_cards:
        debug("[DEBUG] No matching cards found")

        ctx.notification_manager.show(      
            "center", 
            f"No valid cards found for this effect.",
        )

        on_complete = kwargs.get("on_complete", None)
        if on_complete:
            doWeReturn = kwargs.get("return_cards", False)
            if doWeReturn:
                on_complete([])
            else:
                on_complete()
        return

    # --- Impact executor ---
    def _apply_impact(card):
        def _log_impact(verb_text):
            if not hasattr(ctx, "log_game_event"):
                return
            actor = getattr(ctx.get_active_player(), "name", None)
            phase = getattr(ctx.CurrentGameState, "name", str(ctx.CurrentGameState))
            card_ref = _log_cards(ctx, [card])
            owner_name = getattr(getattr(card, "owner", None), "name", "?")
            ctx.log_game_event(
                f"{card_ref} {verb_text} ({owner_name}).",
                actor=actor,
                phase=phase,
            )

        try:
            if impactChoice == "DESTROY":
                card.owner.deck.move_cards_to_state(card, CurrentState.USED)

                ctx.notification_manager.show(      
                    "used", 
                    f"{card.name} Sent to USED Pile.",
                    card_list=card
                )

                debug(f"[DEBUG] Destroyed {card.name} (to USED)")
                _log_impact("sent to the USED pile")

            elif impactChoice == "SHUFFLE":
                # Random-position insert (NOT shuffle_x_into_deck with
                # toShuffle=False, which only flips state in place and leaves
                # the card at its old flat-list index — hand/used cards sit at
                # low indexes, so they'd always land back near the top).
                card.owner.deck.insert_cards_randomly_no_shuffle([card])

                ctx.notification_manager.show(      
                    "deck", 
                    f"{card.name} Shuffled in to DECK.",
                    card_list=card
                )

                debug(f"[DEBUG] Shuffled {card.name} into deck")
                _log_impact("shuffled into the deck")

            elif impactChoice == "FLIP":
                card.owner.deck.add_cards_to_top([card])

                ctx.notification_manager.show(      
                    "deck", 
                    f"{card.name} Put on Top of DECK.",
                    card_list=card
                )

                debug(f"[DEBUG] Flipped {card.name} to top of deck.")
                _log_impact("flipped to the top of the deck")

            elif impactChoice == "HAND":
                card.current_state = CurrentState.HAND

                ctx.notification_manager.show(      
                    "deck", 
                    f"{card.name} Put into HAND.",
                    card_list=card
                )

                debug(f"[DEBUG] Send {card.name} to Hand.")
                _log_impact("returned to hand")

            elif impactChoice == "TUCK":
                card.owner.deck.add_cards_to_bottom([card])

                ctx.notification_manager.show(      
                    "deck", 
                    f"{card.name} Sent to Bottom of DECK.",
                    card_list=card
                )

                debug(f"[DEBUG] Tucked {card.name} to bottom of deck.")
                _log_impact("tucked to the bottom of the deck")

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

    # --- Remote opponent-decision path (multiplayer only) ---
    # The caster remains authoritative: the opponent receives a display-only
    # card list and returns instance IDs; only this client applies the impact.
    is_multiplayer = getattr(ctx, "game_mode", "") == "multiplayer"
    active_player = ctx.get_active_player()
    opponent_player = ctx.get_inactive_player()
    remote_choice = (
        is_multiplayer
        and decision_player is opponent_player
        and not isRandom
    )
    # The opponent cannot select more cards than are actually eligible. This
    # keeps the remote modal satisfiable and preserves the helper's normal
    # clamping behavior for local effects.
    selection_count = min(max(0, int(xNum)), len(matching_cards))

    # --- Modal selection path ---
    def _modal_callback(selected_cards):
        try:
            if not selected_cards:
                debug("[DEBUG] Modal returned no selection")
                on_cancel = kwargs.get("on_cancel", None)
                if on_cancel:
                    on_cancel()
                on_complete = kwargs.get("on_complete", None)
                if on_complete:
                    if doWeReturn:
                        on_complete([])
                    else:
                        on_complete()
                return

            debug(f"[DEBUG] Modal selected: {[c.name for c in selected_cards]}")

            for card in selected_cards:
                _apply_impact(card)

            resolution_callback = kwargs.get("on_remote_resolution")
            if remote_choice and callable(resolution_callback):
                resolution_callback(decision_id, selected_cards)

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

    if remote_choice:
        screen = getattr(ctx, "screen_ref", None)
        network = getattr(screen, "mp", None) if screen is not None else None
        network_begin = getattr(network, "begin_remote_decision", None)
        opponent_id = getattr(network, "opponent_player_id", "") if network is not None else ""
        if callable(network_begin) and opponent_id:
            card_data = [
                {
                    "card_number": int(getattr(card, "card_number", 0) or 0),
                    "card_ingame_identifier": getattr(card, "card_ingame_identifier", ""),
                    "owner_id": opponent_id,
                }
                for card in matching_cards
            ]
            decision_id = uuid.uuid4().hex
            request = {
                "decision_id": decision_id,
                "decision_type": "select_cards",
                "decision_player_id": opponent_id,                    "selection_count": selection_count,
                    "card_list": card_data,
                    "requesting_player_id": getattr(network, "player_id", ""),

                "question": kwargs.get(
                    "question",
                    f"Choose {xNum} card{'s' if xNum != 1 else ''} to {impactChoice.lower()}.",
                ),
                "timeout_seconds": int(kwargs.get("decision_timeout_seconds", 90)),
            }

            def _remote_response(response):
                selected_ids = set(response.get("selected_cards", []))
                selected = [
                    card for card in matching_cards
                    if getattr(card, "card_ingame_identifier", "") in selected_ids
                ]
                # Cancellation/timeout with no valid eligible card is a
                # completed no-op; do not leave the chained effect paused.
                if response.get("cancelled") and not selected_ids:
                    _modal_callback([])
                    return
                if len(selected) != selection_count:
                    debug("[DEBUG] Remote decision returned an invalid selection")
                    return
                _modal_callback(selected)

            if network_begin(request, _remote_response):
                return

            # Never fall back to letting the caster make the opponent's
            # decision. If the decision channel is unavailable, cancel this
            # optional impact and continue the card's remaining effect chain.
            debug("[DEBUG] Remote opponent decision unavailable; skipping impact")
            ctx.notification_manager.show(
                "center", "Opponent decision unavailable; effect step skipped."
            )
            on_complete = kwargs.get("on_complete", None)
            if on_complete:
                on_complete()
            return

    title_prefix = ""
    check = kwargs.get('mayDecision', None)
    if check:
        title_prefix = "up to "

    modal_target_player = kwargs.get("target_player", ctx.get_active_player())
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=matching_cards,
        num_cards=xNum,
        title=f"Select {title_prefix}{xNum} card(s) to {impactChoice}",
        callback=_modal_callback,
        dismissal_callback=_on_dismiss,
        mayDecision=kwargs.get('mayDecision', False),
        owner_reference=modal_target_player,  # to display ownership of cards
        target_player=modal_target_player,    # explicit MP route; can be overridden via kwargs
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
        capacity = kwargs.get("capacity", None)
        if capacity == True:
            ctx.get_active_player().adjust_mana_capacity(choice, value)
        else:
            ctx.get_active_player().adjust_total_mana(choice, value)

        #check for the on_complete parameter... if there is one, call it at the end!
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete()

    # Use a shared instance of Modal_Helper to show the player the options.
    # Pass target_player=ctx.get_active_player() explicitly so the network
    # dispatcher (NetworkModalDispatcher) routes to the correct WebSocket seat
    # even if ctx.get_active_player().name is misaligned by an in-flight snapshot
    # hydration on the client. This is the same actor who played the card.
    ctx.modals.prompt_modal_choice(
        message=f"{colorOne} or {colorTwo} mana?",
        options=[str(colorOne), str(colorTwo)],
        callback=on_choice,
        target_player=ctx.get_active_player(),
    )

# --- Item mana gain (Mira, SET2 #15) ---------------------------------------

ALL_MANA_COLORS = ["WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"]


def mira_any_color_item_active(ctx, card):
    """True when *card* is a Dreamed ITEM whose owner controls Mira and 2+
    Heroines (SET2 #15), so the mana it grants may be any of the six colors.

    Derived from the board every call, so it can never go stale: Mira is
    checked as present *and* the controller must have 2+ heroines.
    """
    if card is None or getattr(card, "card_type", None) != CardType.ITEM:
        return False
    if not getattr(card, "is_dream_created", False):
        return False
    player = getattr(card, "owner", None) or ctx.get_active_player()
    try:
        if player.get_heroines_on_field() < 2:
            return False
    except Exception:
        return False
    return any(
        getattr(c, "current_state", None) == CurrentState.FIELD
        and getattr(c, "name", "") == "Mira, the People's Healer"
        for c in getattr(getattr(player, "deck", None), "cards", [])
    )


def gain_item_mana(ctx, card, options, amount=1, capacity=False, isTemp=False, **kwargs):
    """Gain the mana an ITEM grants when it is played.

    ``options`` are the colors printed on the card (typically one, or two/three
    for "X or Y" items). If the played card is a Dreamed copy and its owner
    has Mira with 2+ Heroines (SET2 #15), the player may choose ANY of the six
    colors instead of the printed option(s).

    Delegates to ``choose_any_mana`` so it inherits the modal, the
    single-option short-circuit, and the AI/sim auto-choose path.
    """
    allowed = list(options)
    if mira_any_color_item_active(ctx, card):
        allowed = list(ALL_MANA_COLORS)
        debug(f"[DEBUG] gain_item_mana: Mira modifier active for Dreamed Item {getattr(card, 'name', '?')}; any color.")
    return choose_any_mana(
        ctx, pCard=card, amount=amount, isTemp=isTemp,
        options=allowed, capacity=capacity, **kwargs,
    )


def choose_any_mana(ctx, pCard, amount, isTemp,
                    options=["WHITE","BLACK","BLUE","GREEN","PINK","YELLOW"],
                    capacity=False,
                    **kwargs):
    """
    FOR CHARMS. Adds mana after the player chooses a color.
    If only one option exists, skip the modal entirely.
    Always calls on_complete if provided.
    """

    on_complete = kwargs.get("on_complete")

    def _callback(c):  # c is a string color
        if capacity:
            ctx.get_active_player().adjust_mana_capacity(c, amount)
        elif isTemp:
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

    # --- AI/SIM MODE: auto-choose (NEVER in multiplayer) ---
    # Multiplayer routes modal choices through NetworkModalDispatcher so
    # the right client receives the WebSocket prompt envelope. Auto-
    # resolving here would silently drain the choice server-side and
    # leave the acting client staring at a stale UI state.
    is_multiplayer = getattr(ctx, 'game_mode', None) == 'multiplayer'
    is_ai_turn = (
        not is_multiplayer
        and hasattr(ctx, 'ai_activating')
        and ctx.ai_activating
        and getattr(ctx, 'WhosTurnIsIt', None) is not None
        and getattr(ctx.WhosTurnIsIt, 'name', None) == 'OP_TURN'
    )
    is_sim_mode = (
        not is_multiplayer
        and getattr(ctx, 'game_mode', None) == 'sim'
    )

    if is_ai_turn or is_sim_mode:
        active_player = ctx.get_active_player()
        hand_cards = active_player.deck.get_cards_in_state(CurrentState.HAND)
        mana_base = dict(getattr(active_player, 'mana', {}))

        required_counts = {str(c).upper(): 0 for c in options}
        demand = {str(c).upper(): 0 for c in options}
        option_map = {str(c).upper(): c for c in options}

        for hand_card in hand_cards:
            mana_cost = getattr(hand_card, 'mana_cost', {}) or {}
            for color in demand:
                try:
                    required = int(mana_cost.get(color, 0))
                except Exception:
                    required = 0

                if required <= 0:
                    continue

                required_counts[color] += 1

                deficit = max(0, required - int(mana_base.get(color, 0)))
                demand[color] += deficit if deficit > 0 else 1

        zero_required = [
            color for color in demand
            if int(mana_base.get(color, 0)) == 0 and required_counts.get(color, 0) > 0
        ]
        if zero_required:
            chosen_key = max(zero_required, key=lambda c: (required_counts[c], demand.get(c, 0)))
            chosen = option_map.get(chosen_key, options[0])
            debug(f"[AI] Auto-choosing mana color: {chosen}")
            _callback(chosen)
            return True

        if any(demand.values()):
            chosen_key = max(demand.keys(), key=lambda c: (demand[c], -int(mana_base.get(c, 0))))
        else:
            chosen_key = min(demand.keys(), key=lambda c: int(mana_base.get(c, 0)))

        chosen = option_map.get(chosen_key, options[0])
        debug(f"[AI] Auto-choosing mana color: {chosen}")
        _callback(chosen)
        return True

    # --- Otherwise show modal ---
    if capacity:
        text = ("Gain which Mana Capacity for this Turn?"
                if isTemp else
                "Gain which Mana Capacity?")
    else:
        text = ("Temporarily Add Which Color of Mana for this Turn?"
                if isTemp else
                "Add Which Color of Mana?")

    custom_question_return_choice(
        ctx,
        card=pCard,
        question_text=text,
        optionsList=options,
        on_complete=_callback,
        target_player=ctx.get_active_player(),  # explicit route for MP
    )

    # Modal path: _callback will fire later and call on_complete
    return True

def pay_deck_power_cost(ctx, player, cost, on_complete=None, on_cancel=None):
    """Pay a Deck Power mana cost out of ``player``'s mana pool.

    Coloured requirements are spent directly. The flexible "N of any Mana"
    portion is assigned by **the player** through the mana-allocation modal
    (deck-powers-spec.md §5.3), except when:

    - the actor is the AI or a headless sim (auto: largest pool first), or
    - exactly one allocation is legal, or the pools force the split.

    Dismissing the prompt aborts the payment before anything is spent and fires
    ``on_cancel`` -- a half-paid Deck Power must never be possible.
    Use ``player.spend_mana`` per colour so temp-mana tracking stays correct.
    """
    import deck_power_loader

    cost = dict(cost or {})
    if not deck_power_loader.can_afford(cost, player.mana_pool):
        debug("[DEBUG] pay_deck_power_cost: cannot afford the cost.")
        if on_cancel:
            on_cancel()
        return False

    colored = deck_power_loader.required_colors(cost)
    any_needed = deck_power_loader.any_amount(cost)

    # Computed BEFORE spending the coloured part -- these helpers subtract the
    # coloured requirements from the pool themselves.
    options = deck_power_loader.any_payment_options(cost, player.mana_pool)

    # 1) Coloured portion.
    for color in colored:
        amount = int(cost.get(color, 0) or 0)
        if amount > 0:
            player.spend_mana(color, amount)

    if any_needed <= 0:
        if on_complete:
            on_complete()
        return True

    def _spend_split(split):
        for color, amount in (split or {}).items():
            if amount:
                player.spend_mana(color, int(amount))
        if on_complete:
            on_complete()
        return True

    # 2) Flexible portion -- AI/sim never open a prompt.
    is_multiplayer = getattr(ctx, "game_mode", None) == "multiplayer"
    is_sim_mode = (not is_multiplayer and getattr(ctx, "game_mode", None) == "sim")
    player_is_ai = (
        not is_multiplayer
        and (
            getattr(player, "name", None) == "OP"
            or bool(getattr(ctx, "ai_activating", False))
            or is_sim_mode
        )
    )

    forced = (not options) or len(options) == 1 or sum(options.values()) == any_needed
    if player_is_ai or forced:
        # Assign from `options` (already net of the coloured part) rather than
        # re-deriving from the pool, which no longer holds the spent mana.
        split = _greedy_from_options(options, any_needed)
        return _spend_split(split)

    def _chosen(allocation):
        total = sum(int(v) for v in (allocation or {}).values())
        if total != any_needed:
            debug(
                f"[DEBUG] pay_deck_power_cost: allocation {allocation} does not "
                f"cover {any_needed}; aborting."
            )
            if on_cancel:
                on_cancel()
            return
        _spend_split(allocation)

    ctx.modals.pick_mana_allocation_modal(
        needed=any_needed,
        available=options,
        callback=_chosen,
        dismissal_callback=on_cancel,
        title="Assign your Mana",
        target_player=player,
    )
    return True


def _greedy_from_options(options, needed):
    """Assign ``needed`` mana across ``options`` largest-pool-first.

    Ties break on the canonical colour order for determinism. Returns None if
    the options cannot cover the cost (caller has already verified affordability).
    """
    from deck_power_loader import MANA_COLORS

    remaining = int(needed)
    allocation = {}
    for color, cap in sorted(
        ((c, int(a or 0)) for c, a in (options or {}).items() if int(a or 0) > 0),
        key=lambda pair: (
            -pair[1],
            MANA_COLORS.index(pair[0]) if pair[0] in MANA_COLORS else len(MANA_COLORS),
        ),
    ):
        if remaining <= 0:
            break
        take = min(cap, remaining)
        allocation[color] = take
        remaining -= take
    return allocation if remaining <= 0 else None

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

        # Track search effect for quest progress
        if hasattr(ctx, 'quest_tracker') and ctx.quest_tracker:
            ctx.quest_tracker.on_search_effect(1)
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

        # Track search effect for quest progress
        if hasattr(ctx, 'quest_tracker') and ctx.quest_tracker:
            ctx.quest_tracker.on_search_effect(1)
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
        may_Choice=True,
        target_player=ctx.get_active_player(),  # explicit MP route
    )

    # We return True to indicate the effect opened a modal.
    return True

def peak(ctx, x, **kwargs):
    """
    Look at the top `x` cards, let the player choose whether to put each one on the top or bottom,
    then orders the piles if they have more than 1 card.
    """
    debug(f"[DEBUG] PEAK EFFECT: Looking at the top {x} cards of the deck.")

    top_cards_list = ctx.get_active_player().deck.look_at_top_x(x)

    final_top_cards_list = []
    final_bot_cards_list = []

    on_complete = kwargs.get("on_complete")

    # -----------------------------
    # Step 1: Process each card TOP/BOT
    # -----------------------------
    def process_card(index=0):
        if index >= len(top_cards_list):
            finalize_top_ordering()
            return

        card = top_cards_list[index]
        choice_made = {"value": False}

        def _log_peak_decision(card, dest):
            if not hasattr(ctx, "log_game_event"):
                return
            card_ref = _log_cards(ctx, [card])
            actor = getattr(ctx.get_active_player(), "name", None)
            phase = getattr(ctx.CurrentGameState, "name", str(ctx.CurrentGameState))
            if dest == "TOP":
                ctx.log_game_event(f"Peaked: kept {card_ref} on top.", actor=actor, phase=phase)
            else:
                ctx.log_game_event(f"Peaked: sent {card_ref} to bottom.", actor=actor, phase=phase)

        def on_choice(choice):
            choice_made["value"] = True
            if choice == "TOP":
                final_top_cards_list.append(card)
            else:
                final_bot_cards_list.append(card)
            _log_peak_decision(card, choice)
            process_card(index + 1)

        def on_dismiss():
            if not choice_made["value"]:
                debug("[DEBUG] Modal dismissed, defaulting to TOP.")
                final_top_cards_list.append(card)
                _log_peak_decision(card, "TOP")
            process_card(index + 1)

        ctx.modals.prompt_modal_choice_with_card(
            card=card,
            message=f"Iterating through Top {x}. {index+1} of {x}. "
                    f"\nKeep {card.name} on Top or send to Bottom?",
            options=["TOP", "BOT"],
            callback=on_choice,
            dismissal_callback=on_dismiss,
            target_player=ctx.get_active_player(),  # explicit MP route
        )

    # -----------------------------
    # Step 2: Order TOP cards (async)
    # -----------------------------
    def finalize_top_ordering():
        if len(final_top_cards_list) > 1:
            def on_top_ordered(ordered):
                final_top_cards_list[:] = ordered
                finalize_bot_ordering()

            ctx.modals.show_order_cards_modal(
                card_list=final_top_cards_list,
                callback=on_top_ordered,
                title="Order TOP cards",
                target_player=ctx.get_active_player(),  # explicit MP route
            )
        else:
            finalize_bot_ordering()

    # -----------------------------
    # Step 3: Order BOT cards (async)
    # -----------------------------
    def finalize_bot_ordering():
        if len(final_bot_cards_list) > 1:
            def on_bot_ordered(ordered):
                final_bot_cards_list[:] = ordered
                finalize_move_cards()

            ctx.modals.show_order_cards_modal(
                card_list=final_bot_cards_list,
                callback=on_bot_ordered,
                title="Order BOTTOM cards",
                target_player=ctx.get_active_player(),  # explicit MP route
            )
        else:
            finalize_move_cards()

    # -----------------------------
    # Step 4: Move cards + complete
    # -----------------------------
    def finalize_move_cards():
        if final_top_cards_list:
            ctx.get_active_player().deck.add_cards_to_top(final_top_cards_list)
            ctx.notification_manager.show(
                "deck",
                card_list=final_top_cards_list,
                message="Cards sent to Top of DECK."
            )

        if final_bot_cards_list:
            ctx.get_active_player().deck.add_cards_to_bottom(final_bot_cards_list)
            ctx.notification_manager.show(
                "deck",
                card_list=final_bot_cards_list,
                message="Cards sent to Bottom of DECK."
            )

        if on_complete:
            on_complete()

        # Track search effect for quest progress
        if hasattr(ctx, 'quest_tracker') and ctx.quest_tracker:
            ctx.quest_tracker.on_search_effect(1)
    # Start the chain
    process_card()

def tuck(ctx, x, fromState, **kwargs):
    """
    THIS FUNCTION PRIMARILY IS USED FOR THE PLAYER TO TUCK THEIR OWN CARDS.

    To Tuck is to take a card from your Hand and place it on the bottom of your Deck.
    """

    # Normalize state
    if isinstance(fromState, str):
        fromState = CurrentState[fromState.upper()]

    # Get cards from the chosen zone
    from_cards = ctx.get_active_player().deck.get_cards_in_state(fromState)
    debug(f"[DEBUG] TUCK EFFECT - {fromState} cards: {[card.name for card in from_cards]}")

    # Clamp X to available cards
    available = len(from_cards)
    if available == 0:
        debug("[DEBUG] No cards available to tuck. Skipping modal.")
        on_complete = kwargs.get("on_complete")
        if on_complete:
            on_complete()
        return True

    if x > available:
        debug(f"[DEBUG] Requested tuck {x}, but only {available} available. Clamping.")
        x = available

    # If clamped X is now 0, skip
    if x == 0:
        debug("[DEBUG] After clamping, tuck count is 0. Skipping modal.")
        on_complete = kwargs.get("on_complete")
        if on_complete:
            on_complete()
        return True

    # Callback after modal selection
    def callback_funnnc(cards_to_add):
        ctx.get_active_player().deck.add_cards_to_bottom(cards_to_add)

        ctx.notification_manager.show(
            "deck",
            card_list=cards_to_add,
            message=f"Card(s) Tucked to Bottom of DECK:"
        )

        if hasattr(ctx, "log_game_event"):
            actor = getattr(ctx.get_active_player(), "name", None)
            phase = getattr(ctx.CurrentGameState, "name", str(ctx.CurrentGameState))
            ctx.log_game_event(
                f"Tucked {_log_cards(ctx, cards_to_add)} to the bottom of the deck.",
                actor=actor,
                phase=phase,
            )

        on_complete = kwargs.get("on_complete")
        if on_complete:
            on_complete()

    # Open modal to select X cards
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=from_cards,
        num_cards=x,
        title=f"Tuck {x} Cards from Hand.",
        callback=callback_funnnc,
        owner_reference=ctx.get_active_player(),
        target_player=ctx.get_active_player(),  # explicit MP route
    )

    return True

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

        if hasattr(ctx, "log_game_event"):
            actor = getattr(ctx.get_active_player(), "name", None)
            phase = getattr(ctx.CurrentGameState, "name", str(ctx.CurrentGameState))
            ctx.log_game_event(
                f"Flipped {_log_cards(ctx, cards_to_add)} to the top of the deck.",
                actor=actor,
                phase=phase,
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
        owner_reference=ctx.get_active_player(),  # to display ownership of cards
        target_player=ctx.get_active_player(),    # explicit MP route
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
    is_Top = kwargs.get("Top", None)

    #lets check if yType is "ANY" if so, we just get all cards from the deck.
    if yType == "ANY":
        #for now, lets make a modal announcement.
        _show_effect_banner(ctx, f"Weave {xNum}", color=PastelColorRGBA.MAUVE.value, overlay_color=(0, 0, 0, 0.12))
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
        _show_effect_banner(ctx, f"Weave {xNum}", color=PastelColorRGBA.MAUVE.value, overlay_color=(0, 0, 0, 0.12))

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
                if not is_Top:
                    ctx.get_active_player().add_card_to_hand(card)
                    ctx.notify_card_draw(card)
                else:
                    ctx.get_active_player().deck.add_cards_to_top(card)
            else:
                ctx.get_inactive_player().add_card_to_hand(card)
        # Only the opponent's weave gets the "OP Weaves" banner; the local
        # player's weave already announced itself with the banner above.
        if is_OP:
            _show_opponent_action_banner(ctx, f"OP Weaves {xNum}")
        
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
            if not is_Top:
                ctx.get_active_player().add_card_to_hand(card)
                ctx.notify_card_draw(card)
            else:
                ctx.get_active_player().deck.add_cards_to_top(card)
        else:
            ctx.get_inactive_player().add_card_to_hand(card)

    # One banner per weave, and only for the opponent (was announced once per
    # card for every weave, local or not).
    if is_OP:
        _show_opponent_action_banner(ctx, f"OP Weaves {xNum}")

    if not is_OP:
        if not is_Top:
            ctx.notification_manager.show(
                    "hand",
                    card_list=chosen_cards, 
                    message=f"Card(s) Weaved to Hand:"
                )
        else:
            ctx.notification_manager.show(
                        "deck",
                        card_list=chosen_cards, 
                        message=f"Card(s) Weaved to Top:"
                    )

        # Track weave effect for quest progress
        if hasattr(ctx, 'quest_tracker') and ctx.quest_tracker and not is_OP:
            ctx.quest_tracker.on_weave_effect(1)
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
            # Use while loop to remove ALL occurrences (handles duplicates)
            while c in plucked_cards:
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

        # Track pluck effect for quest progress
        if hasattr(ctx, 'quest_tracker') and ctx.quest_tracker:
            ctx.quest_tracker.on_pluck_effect(1)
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
        owner_reference=ctx.get_active_player(),  # to display ownership of cards
        target_player=ctx.get_active_player(),    # explicit MP route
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
        #first, remove the top X cards from the deck. Use a safe removal that doesn't skip cards during iteration.
        cards_to_remove = [card for card in ctx.get_active_player().deck.cards if card in top_cards]
        for card in cards_to_remove:
            while card in ctx.get_active_player().deck.cards:
                ctx.get_active_player().deck.cards.remove(card)
            debug(f"[DEBUG] ILLUMINATE: Removed {card.name} (id={card.card_ingame_identifier}) from deck")

        #next, insert the ordered cards back to the top of the deck, they're in the correct order.
        for card in reversed(ordered_cards):
            ctx.get_active_player().deck.cards.insert(0, card)
            debug(f"[DEBUG] ILLUMINATE: Reinserted {card.name} (id={card.card_ingame_identifier}) at top of deck")

        # Track search effect for quest progress
        if hasattr(ctx, 'quest_tracker') and ctx.quest_tracker:
            ctx.quest_tracker.on_search_effect(1)
        #check for the on_complete parameter... if there is one, call it at the end!
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete()

    ctx.modals.show_order_cards_modal(
        top_cards,
        on_ordered,
        title=f"ILLUMINATE {xNum}!",
        target_player=ctx.get_active_player(),  # explicit MP route
    )
#end illuminate function.

def twirl(ctx, xNum, **kwargs):
    """
    Pink version of ILLUMINATE.
    Lets the player reorder the BOTTOM X cards of their deck.
    """

    debug(f"[DEBUG] TWIRL EFFECT: Reordering the bottom {xNum} cards of the deck.")

    # Get deck cards
    deck_cards = ctx.get_active_player().deck.get_cards_in_state(CurrentState.DECK)

    # Clamp X to deck size
    if xNum > len(deck_cards):
        xNum = len(deck_cards)

    # Get the bottom X cards
    bottom_cards = deck_cards[-xNum:]  # slice from the end

    def on_ordered(ordered_cards):
        # Safe removal: create a list copy first to avoid iterator issues
        # Use while loop to remove ALL occurrences of each card (handles duplicates)
        cards_to_remove = [card for card in ctx.get_active_player().deck.cards if card in bottom_cards]
        for card in cards_to_remove:
            while card in ctx.get_active_player().deck.cards:
                ctx.get_active_player().deck.cards.remove(card)
            debug(f"[DEBUG] TWIRL: Removed {card.name} (id={card.card_ingame_identifier}) from deck")

        # Insert the ordered cards back at the bottom in the correct order
        # The first card in ordered_cards should be closest to the bottom
        for card in ordered_cards:
            ctx.get_active_player().deck.cards.append(card)
            debug(f"[DEBUG] TWIRL: Reinserted {card.name} (id={card.card_ingame_identifier}) at bottom of deck")

        # Fire on_complete if provided
        on_complete = kwargs.get("on_complete", None)
        if on_complete:
            on_complete()

    # Open modal to reorder the bottom X cards
    ctx.modals.show_order_cards_modal(
        card_list=bottom_cards,
        callback=on_ordered,
        title=f"TWIRL {xNum}!",
        target_player=ctx.get_active_player(),  # explicit MP route
    )

def freeze_card(ctx, card, freeze_value, **kwargs):
    """Freeze one specific card (primitive behind :func:`freeze_random_card`).

    Freezing an already-Frozen card does not add a second lock: it raises that
    card's existing Freeze value by ``freeze_value``.  Returns the card, or
    ``None`` when there is nothing to do.
    """
    if card is None:
        return None
    amount = int(freeze_value or 0)
    if amount <= 0:
        return None
    card.freeze(amount, kwargs.get("originator"))
    if card not in ctx.frozen_cards:
        ctx.frozen_cards.append(card)
    debug(f"[DEBUG] FREEZE EFFECT: {card.name} now Frozen ({card.freeze_value}).")
    return card


def thaw_frozen_card(ctx, card):
    """Clear a Freeze early. Leaving HAND thaws automatically via Card."""
    if card is None:
        return None
    card.thaw_freeze()
    if card in ctx.frozen_cards:
        ctx.frozen_cards.remove(card)
    debug(f"[DEBUG] FREEZE EFFECT: {card.name} thawed.")
    return card


def freeze_random_card(ctx, target_player, freeze_value, **kwargs):
    """FREEZE X - choose a random card in ``target_player``'s hand and Freeze it.

    Parameters
    ----------
    ctx : GameContext
    target_player : Player
        Whose hand is frozen. Either seat is legal ("a player's Hand").
    freeze_value : int
        Freeze value to apply. Re-freezing a Frozen card ADDS to its value.
    **kwargs
        originator : Card | None - the card that caused the Freeze.
        on_complete : callable | None - fired after resolution.

    Behavior
    --------
    - Picks at random from the target's HAND. The frozen card's identity is
      NOT announced: the caster learns only that a card is locked, and the
      owner sees the badge on their own card.
    - No stacking guard beyond the hand cap: a hand that already holds
      ``MAX_FROZEN_CARDS_PER_HAND`` Frozen cards is still a legal target, but
      the random pick is limited to those Frozen cards so the Freeze simply
      raises their value instead of locking a fourth.
    - An empty hand fizzles (returns ``None``); ``on_complete`` still runs.
    """
    hand = []
    deck_obj = getattr(target_player, "deck", None)
    if deck_obj is not None:
        hand = deck_obj.get_cards_in_state(CurrentState.HAND)

    on_complete = kwargs.get("on_complete", None)

    if not hand:
        debug("[DEBUG] FREEZE EFFECT: target hand is empty - fizzling.")
        if on_complete:
            on_complete()
        return None

    frozen = [c for c in hand if getattr(c, "is_frozen", False)]
    candidates = frozen if len(frozen) >= MAX_FROZEN_CARDS_PER_HAND else list(hand)
    card = random.choice(candidates)
    freeze_card(ctx, card, freeze_value, originator=kwargs.get("originator"))

    notification_manager = getattr(ctx, "notification_manager", None)
    if notification_manager is not None:
        notification_manager.show(
            "center",
            message=f"Card Frozen (Freeze {int(freeze_value or 0)})."
        )
    ctx.log_game_event(
        f"Froze a random card in {getattr(target_player, 'name', 'a')} hand "
        f"for Freeze {int(freeze_value or 0)}.",
        actor=getattr(ctx.get_active_player(), "name", None),
    )

    if on_complete:
        on_complete()
    return card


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

    #TODO check matching_cards for any duplicate 'card_ingame_identifier' and remove from list
    #or dont add them in the first place if they're already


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

            #add the card to the ctx.silenced_cards list for tracking (avoid duplicates).
            if card not in ctx.silenced_cards:
                ctx.silenced_cards.append(card)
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
        owner_reference=ctx.get_active_player(),  # to display ownership of cards
        target_player=ctx.get_active_player(),    # explicit MP route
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

    # Distinguish player vs opponent dream for correct overlay
    # Multiplayer: always show as player action (never an opponent banner) --
    # the server runs the player's effect on behalf of their seat.
    is_opponent = (
        getattr(ctx, 'game_mode', '') != 'multiplayer'
        and getattr(ctx, 'game_mode', '') in ('ai', 'sim')
        and hasattr(ctx, 'WhosTurnIsIt')
        and ctx.WhosTurnIsIt.name == 'OP_TURN'
    )
    if is_opponent:
        _show_opponent_action_banner(ctx, f"OP Dreams {xNum}")
    else:
        _show_effect_banner(ctx, f"Dream {xNum}", color=PastelColorRGBA.PERIWINKLE.value)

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

        # Track search effect for quest progress
        if hasattr(ctx, 'quest_tracker') and ctx.quest_tracker:
            ctx.quest_tracker.on_search_effect(1)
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
            # Track search effect for quest progress
            if hasattr(ctx, 'quest_tracker') and ctx.quest_tracker:
                ctx.quest_tracker.on_search_effect(1)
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
        owner_reference=ctx.get_active_player(),  # to display ownership of cards
        target_player=ctx.get_active_player(),    # explicit MP route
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
                callback=_order_and_finish,
                target_player=ctx.get_active_player(),  # explicit MP route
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
        callback=_on_pick,
        target_player=ctx.get_active_player(),  # explicit MP route
    )

def look_top_x_add_y_TYPE_to_hand_rest_shuffle(ctx, xTopCards, yNumberToHand, cardTypes, **kwargs):
    """
    Look at the top X cards of your deck, let the player choose Y cards of
    the specified type(s) to add to hand, then shuffle the leftovers back
    into the deck (no ordering modal).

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

    # Convert strings to CardType enums
    for i in range(len(types)):
        if isinstance(types[i], str):
            types[i] = CardType[types[i].upper()]

    # 4) Filter eligible TYPE cards
    eligible = [c for c in top_cards if c.card_type in types]

    # 5) If no eligible cards, shuffle everything back
    if not eligible:
        deck.shuffle_x_into_deck(top_cards, toShuffle=True)
        ctx.notification_manager.show(
            "deck",
            message=f"No {types} found — shuffling {len(top_cards)} cards back into deck.",
            card_list=top_cards
        )
        if on_complete:
            on_complete()
        return True

    # 6) If eligible count ≤ Y, auto-add them all
    if len(eligible) <= yNumberToHand:
        for card in eligible:
            ctx.get_active_player().add_card_to_hand(card)
            top_cards.remove(card)

        # Shuffle leftovers (if any)
        if top_cards:
            deck.shuffle_x_into_deck(top_cards, toShuffle=True)
            ctx.notification_manager.show(
                "deck",
                card_list=top_cards,
                message="Remaining cards shuffled back into deck."
            )

        if on_complete:
            on_complete()
        return True

    # 7) Otherwise, let the player pick Y from eligible
    def _on_pick(chosen_cards):
        # Add chosen cards to hand
        for c in chosen_cards:
            ctx.get_active_player().add_card_to_hand(c)
            top_cards.remove(c)

        # Shuffle leftovers
        if top_cards:
            deck.shuffle_x_into_deck(top_cards, toShuffle=True)
            ctx.notification_manager.show(
                "deck",
                card_list=top_cards,
                message="Remaining cards shuffled back into deck."
            )

        if on_complete:
            on_complete()
        return True

    # 8) Fire the pick-X modal
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=eligible,
        num_cards=yNumberToHand,
        callback=_on_pick,
        target_player=ctx.get_active_player(),  # explicit MP route
    )

    return True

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
                        callback=_order_and_finish,
                        target_player=ctx.get_active_player(),  # explicit MP route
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
                        callback=_order_and_finish,
                        target_player=ctx.get_active_player(),  # explicit MP route
                    )
            
            if on_complete:
                on_complete()
            return True

        #There are more Eligible Cards for us to choose from, so we gotta pick with a Modal!        

        # 8) Fire the pick-X modal on the eligible cards
        ctx.modals.pick_x_cards_from_card_list_modal(
            card_list=eligible,
            num_cards=yNumberToHand,
            callback=_on_pick,
            target_player=ctx.get_active_player(),  # explicit MP route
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
    on_complete = kwargs.get("on_complete", None)

    # Get all cards of the specified type from the player's deck
    matching_cards = ctx.get_active_player().deck.get_all_card_type_from_state(cardType, card_state=CurrentState.DECK)

    if not matching_cards:
        debug(f"[DEBUG] No cards of type {cardType} found in the deck.")
        if on_complete:
            on_complete()
        return False

    # Callback to handle the player's choice
    def on_choice(chosen_card):
        if chosen_card is None:
            if on_complete:
                on_complete()
            return

        ctx.get_active_player().add_card_to_hand(chosen_card)
        ctx.notify_card_draw(chosen_card)
        ctx.get_active_player().deck.shuffle()
        debug(f"[DEBUG] {chosen_card.name} added to hand and deck shuffled.")

        if on_complete:
            on_complete()

    # AI/sim handling: choose best card automatically.
    # Multiplayer must NEVER auto-pick -- the user receives a modal envelope
    # over WebSocket via NetworkModalDispatcher and chooses themselves.
    game_mode = getattr(ctx, 'game_mode', None)
    active_name = getattr(ctx.get_active_player(), 'name', None)
    is_multiplayer = game_mode == 'multiplayer'
    auto_pick = (
        not is_multiplayer
        and ((game_mode == "sim") or (game_mode == "ai" and active_name == "OP"))
    )

    if auto_pick:
        debug(f"[AI] Handling tutor for {cardType}")
        # Choose the card with highest p+d value
        def get_card_value(card):
            logic = card.logic or ""
            p = 0
            d = 0
            for part in logic.split(';'):
                part = part.strip()
                if part.startswith('p='):
                    try:
                        p = int(part[2:])
                    except:
                        pass
                elif part.startswith('d='):
                    try:
                        d = int(part[2:])
                    except:
                        pass
            return p + d
        
        best_card = max(matching_cards, key=get_card_value)
        debug(f"[AI] Chose {best_card.name} for tutor")
        on_choice(best_card)
        return True

    # Build a descriptive title for the modal based on cardType
    if isinstance(cardType, (list, tuple)):
        type_names = []
        for ct in cardType:
            raw = str(ct)
            if hasattr(ct, 'value'):
                raw = raw.replace("CardType.", "").title().replace("_", " ")
            else:
                raw = raw.title()
            type_names.append(raw)
        if len(type_names) == 2:
            type_str = " or ".join(type_names)
        else:
            type_str = ", ".join(type_names[:-1]) + f", or {type_names[-1]}"
    else:
        raw = str(cardType)
        if hasattr(cardType, 'value'):
            raw = raw.replace("CardType.", "").title().replace("_", " ")
        else:
            raw = raw.title()
        type_str = raw

    title = kwargs.get("title", f"Search Deck for {xNumberToHand} {type_str}")

    # Human handling: open modal
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=matching_cards,
        num_cards=xNumberToHand,
        title=title,
        callback=lambda cards: on_choice(cards[0] if cards else None),
        target_player=ctx.get_active_player(),  # explicit MP route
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
    #TODO fix the above, it currently assumes the active player is the one who owns the effect. we should pass it the card object, or the owner, so we know for true who owns this tutor effect.

    if not matching_cards:
        debug(f"[DEBUG] No cards of type {cardType} found in the deck.")
        on_complete = kwargs.get("on_complete", None)
        if on_complete:
            on_complete() #always call on_complete on any escape route
        return False

    # Callback to handle the player's choice.
    def on_choice(chosen_card):
        ctx.get_active_player().deck.add_cards_to_top(chosen_card)
        debug(f"[DEBUG] {chosen_card.name} added to top of deck.")
        #call on_complete if it exists
        on_complete = kwargs.get("on_complete", None)
        if (on_complete):
            on_complete()

    # AI handling: choose best card automatically
    if hasattr(ctx, 'game_mode') and ctx.game_mode == "ai" and ctx.get_active_player().name == "OP":
        debug(f"[AI] Handling tutor put top for {cardType}")
        # Choose the card with highest p+d value
        def get_card_value(card):
            logic = card.logic or ""
            p = 0
            d = 0
            for part in logic.split(';'):
                part = part.strip()
                if part.startswith('p='):
                    try:
                        p = int(part[2:])
                    except:
                        pass
                elif part.startswith('d='):
                    try:
                        d = int(part[2:])
                    except:
                        pass
            return p + d
        
        best_card = max(matching_cards, key=get_card_value)
        debug(f"[AI] Chose {best_card.name} for tutor put top")
        on_choice(best_card)
        return True

    # Human handling: open modal
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=matching_cards,
        num_cards=xNumberToTop,
        callback=lambda cards: on_choice(cards[0]) if cards else None,
        target_player=ctx.get_active_player(),  # explicit MP route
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

    on_complete = kwargs.get("on_complete", None)

    if not matching_cards:
        debug(f"[DEBUG] No cards of type {cardTypes} found in the Used Pile.")
        if (on_complete):
            on_complete() 
        return False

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
    if destination == "HAND":
        pTitle = f"Return {xNumberToHand} card{'s' if xNumberToHand > 1 else ''} to your {destination}."
    else:
        pTitle = f"Return {xNumberToHand} card{'s' if xNumberToHand > 1 else ''} to the top of your {destination}."

    if 'mayDecision' in kwargs and kwargs['mayDecision'] == True:
        pMayDecision = True
        if destination == "HAND":
            pTitle = f"Return up to {xNumberToHand} card{'s' if xNumberToHand > 1 else ''} to your {destination}."
        else:
            pTitle = f"Return up to {xNumberToHand} card{'s' if xNumberToHand > 1 else ''} to the top of your {destination}."

    # Open a modal to let the player choose cards
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=matching_cards,
        num_cards=xNumberToHand,
        callback=on_choice,
        mayDecision = pMayDecision,
        title=pTitle,
        target_player=ctx.get_active_player(),  # explicit MP route
    )

def randomly_insert_x_to_y_deck_from_zone(ctx, xNum, yPlayer="BOTH", fromZone=CurrentState.USED,
                                          mayDecision=False,
                                          randomSelect=False,
                                          **kwargs):
    """
    Moves up to X cards from a given zone of the chosen player (yPlayer)
    into random positions in that same player's deck.

    Modes:
        - randomSelect=True:
              Randomly selects exactly X cards (or fewer if zone has fewer)
        - mayDecision=True:
              Player may choose 0 to X cards
        - otherwise:
              Player MUST choose exactly X cards

    No shuffle is performed after insertion.

    Parameters:
        ctx         – GameContext
        xNum        – number of cards to move (max)
        yPlayer     – "ACTIVE" or "INACTIVE"
        fromZone    – CurrentState enum
        mayDecision – allow choosing fewer than X
        randomSelect– skip modal, auto-pick randomly
        on_complete – optional callback
    """

    on_complete = kwargs.get("on_complete")

    # Read optional card_type filter
    card_type_filter = kwargs.get("card_type", None)
    if card_type_filter is not None and not isinstance(card_type_filter, (list, tuple)):
        card_type_filter = [card_type_filter]

    # Determine which player we are affecting
    if yPlayer == "ACTIVE":
        player = ctx.get_active_player()
        cards_in_zone = player.deck.get_cards_in_state(fromZone)
        #deck = player.deck
    elif yPlayer == "INACTIVE":
        player = ctx.get_inactive_player()
        cards_in_zone = player.deck.get_cards_in_state(fromZone)
        #deck = player.deck
    else:
        player = "both"
        cards_in_zone = ctx.get_active_player().deck.get_cards_in_state(fromZone)
        cards_in_zone += ctx.get_inactive_player().deck.get_cards_in_state(fromZone)

    if not cards_in_zone:
        debug("[DEBUG] No cards available in zone; nothing to insert.")
        if on_complete:
            on_complete()
        return True

    # Clamp X to available cards
    max_pick = min(xNum, len(cards_in_zone))

    # Filter by card_type if provided
    if card_type_filter is not None:
        cards_in_zone = [c for c in cards_in_zone if c.card_type in card_type_filter]
        if not cards_in_zone:
            debug("[DEBUG] No cards of matching type available; nothing to insert.")
            if on_complete:
                on_complete()
            return True
        max_pick = min(xNum, len(cards_in_zone))

    # ---------------------------------------------------------
    # MODE 1: Random selection (no modal)
    # ---------------------------------------------------------
    if randomSelect:
        import random

        chosen = random.sample(cards_in_zone, max_pick)
        if max_pick > 1:
            #iterate through and randomly insert them
            for zCard in chosen:
                deck = zCard.owner.deck
                deck.insert_cards_randomly_no_shuffle([zCard])
        elif max_pick == 1:
            deck=chosen[0].owner.deck
            deck.insert_cards_randomly_no_shuffle(chosen)
        
        debug(f"[DEBUG] Randomly inserted {len(chosen)} card(s) into random positions in deck.")

        if on_complete:
            on_complete()
        return True

    # ---------------------------------------------------------
    # MODE 2 & 3: Modal selection
    # ---------------------------------------------------------
    def _on_pick(chosen_cards):
        """
        Player has chosen cards (either exactly X or up to X).
        Insert each into a random position in the deck.
        """
        #deck.insert_cards_randomly_no_shuffle(chosen_cards)
        if len(chosen_cards) > 1:
            #iterate through and randomly insert them
            for zCard in chosen_cards:
                deck = zCard.owner.deck
                deck.insert_cards_randomly_no_shuffle([zCard])
        elif len(chosen_cards) == 1:
            deck=chosen_cards[0].owner.deck
            deck.insert_cards_randomly_no_shuffle(chosen_cards)

        debug(f"[DEBUG] Inserted {len(chosen_cards)} card(s) into random positions in deck.")

        if on_complete:
            on_complete()
        return True

    # Player must choose exactly X cards
    if not mayDecision:
        ctx.modals.pick_x_cards_from_card_list_modal(
            card_list=cards_in_zone,
            num_cards=max_pick,
            mayDecision=False,   # must pick exactly X
            title=f"Choose {xNum} card(s) to randomly insert.",
            callback=_on_pick,
            target_player=ctx.get_active_player(),  # explicit MP route
        )
        return True

    # Player may choose 0 to X cards
    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=cards_in_zone,
        num_cards=max_pick,
        mayDecision=True,      # may pick fewer than X
        title=f"Choose up to {xNum} card(s) to randomly insert.",
        callback=_on_pick,
        target_player=ctx.get_active_player(),  # explicit MP route
    )

    return True

def shuffle_in_used_pile(ctx, whichPlayer, **kwargs):
    """ Function to shuffle in all of whichPlayer's USED PILE into their Deck. Simple as that. calls on_complete if there is one.
    
    Parameters:
        whichPlayer : STRING "self" or "opponent" or "both"
    """
    tracker = getattr(ctx, "journey", None)
    if tracker is not None:
        # Count sends before this pile is recycled: once the cards are back in the
        # Deck a pile diff can no longer see that they were ever sent.
        tracker.sync_used_piles(ctx)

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

    def wait_for_modal_then_advance(*_args, **_kwargs):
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

    # AI handling: no modal, just decide
    if hasattr(ctx, 'game_mode') and ctx.game_mode == "ai" and ctx.get_active_player().name == "OP":
        debug(f"[AI] Handling pay_or_shuffle for {card.name}")
        if ctx.get_active_player().spend_mana(color, x):
            debug(f"[AI] Paid {x} {color} mana for {card.name}")
        else:
            debug(f"[AI] Cannot pay {x} {color} mana for {card.name}, shuffling back")
            ctx.get_active_player().deck.shuffle_x_into_deck(card, toShuffle=True)
        
        on_complete = kwargs.get("on_complete", None)
        if on_complete:
            on_complete()
        return

    # Human handling: open modal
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
                    card_list=card
                )

            #result["value"] = True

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
        dismissal_callback=on_dismiss,
        target_player=ctx.get_active_player(),  # explicit MP route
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
        dismissal_callback=on_dismiss,
        target_player=ctx.get_active_player(),  # explicit MP route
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

    # Forward target_player (if supplied) so NetworkModalDispatcher routes the
    # WebSocket prompt envelope to the right seat in multiplayer. This is a
    # pass-through: callers (e.g. choose_any_mana) can pin the modals target
    # even when ctx.get_active_player().name hydration is in flight.
    forwarded_target_player = kwargs.pop("target_player", None)
    ctx.modals.prompt_modal_choice_with_card(
        message=question_text,
        options=optionsList,
        card=card,
        callback=on_choice,
        dismissal_callback=on_dismiss,
        target_player=forwarded_target_player,
    )

def dream_copy_card(ctx, card_number, target_player="self", target_state=CurrentState.HAND, **kwargs):
    """
    Create a Dreamed copy of a specific card (by its global card_number) and
    place it into *target_player*'s *target_state*.

    The clone has ``is_dream_created = True`` and a fresh ingame identifier.

    Parameters:
        ctx          - GameContext
        card_number  - int: the global card number to clone (looked up from card_db)
        target_player- "self", "opponent", or a Player object (default "self")
        target_state - CurrentState or string, e.g. HAND, DECK, USED, FIELD (default HAND)
        **kwargs     - on_complete() and on_error(exception)
    """
    from game.ui.asset_preloader import get_card_db

    on_complete = kwargs.get("on_complete")
    on_error = kwargs.get("on_error")

    # --- Resolve target player ---
    if isinstance(target_player, str):
        if target_player == "self":
            player = ctx.get_active_player()
        elif target_player == "opponent":
            player = ctx.get_inactive_player()
        else:
            player = ctx.get_active_player()  # fallback
    else:
        player = target_player  # assume Player object

    # --- Normalise target state ---
    if isinstance(target_state, str):
        state_enum = CurrentState[target_state.upper()]
    else:
        state_enum = target_state

    # --- Look up the card template from the database ---
    try:
        db = get_card_db()
        # Keys may be int or str depending on loader - try both
        template = db.get(card_number) or db.get(str(card_number))
    except Exception as e:
        debug(f"[DEBUG] dream_copy_card: failed to load card_db: {e}")
        if on_error:
            on_error(e)
        if on_complete:
            on_complete()
        return

    if template is None:
        debug(f"[DEBUG] dream_copy_card: card #{card_number} not found in database")
        if on_complete:
            on_complete()
        return

    # --- Clone and mark as Dream-created ---
    try:
        clone = template.clone()
        clone.is_dream_created = True
        clone.owner = player

        # Place into target state
        if state_enum == CurrentState.HAND:
            player.deck.cards.append(clone) #add it to the deck first!
            player.add_card_to_hand(clone)
            ctx.notify_card_draw(clone)
        elif state_enum == CurrentState.DECK:
            # Random-position insert (matches insert_named_dreamed_into_deck).
            player.deck.insert_cards_randomly_no_shuffle([clone])
        elif state_enum == CurrentState.USED:
            player.deck.move_cards_to_state(clone, CurrentState.USED)
        elif state_enum == CurrentState.FIELD:
            # Move to field - set state and add to deck cards
            player.deck.cards.append(clone)
            clone.current_state = CurrentState.FIELD
            debug(f"[DEBUG] dream_copy_card: placed {clone.name} on FIELD for {player.name}")
        else:
            debug(f"[DEBUG] dream_copy_card: unhandled target_state {state_enum}")

        debug(f"[DEBUG] dream_copy_card: created dreamed copy of {clone.name} (#{card_number}) for {getattr(player, 'name', '?')} -> {state_enum.value}")

        _show_effect_banner(ctx, f"Dreamed {clone.name}", color=PastelColorRGBA.PERIWINKLE.value)

    except Exception as e:
        debug(f"[DEBUG] dream_copy_card: clone/place failed: {e}")
        if on_error:
            on_error(e)

    # --- Done ---
    if on_complete:
        on_complete()

def reveal_single_card_with_choice(ctx, card, question_text, optionsList, **kwargs):
    """Show a single revealed card in a modal with choice buttons.

    Styled consistently with other game modals (dark pastel purple bg,
    Neuton fonts, rounded border).

    Parameters:
        ctx        - GameContext
        card       - the Card object to reveal
        question_text - text to display BELOW the card image
        optionsList   - list of button labels
        kwargs:
            on_complete(choice) - called with chosen option string
            on_cancel()         - called if modal dismissed
    """
    on_complete = kwargs.get("on_complete")
    on_cancel = kwargs.get("on_cancel")

    from kivy.uix.modalview import ModalView
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.label import Label
    from kivy.uix.button import Button
    from kivy.uix.floatlayout import FloatLayout
    from kivy.uix.image import Image as KivyImage
    from kivy.graphics import Color, Rectangle, Line
    from kivy.metrics import dp
    import os

    # -- Card art resolution --
    card_pic = getattr(card, "picture", "") or ""
    cn = getattr(card, "card_number", 0)
    if 1 <= cn <= 35:
        from game.ui.collection_helper import resolve_card_art_path
        card_pic = resolve_card_art_path(cn, card_pic)
    if card_pic and os.path.exists(card_pic):
        image_source = card_pic
    else:
        from unlockables_data import get_equipped_cardback_path
        image_source = get_equipped_cardback_path()

    # -- Modal with dark pastel purple background --
    # Required choice: NOT dismissable by clicking outside. The buttons
    # dismiss explicitly via modal.dismiss() below, so auto_dismiss=False
    # only blocks the click-away path (which would otherwise stall the
    # effect chain with no on_complete/on_cancel callback).
    modal = ModalView(size_hint=(0.55, 0.62), auto_dismiss=False)
    modal.background = ""
    modal.background_color = (0, 0, 0, 0)

    with modal.canvas.before:
        Color(0.30, 0.28, 0.40, 0.95)
        modal._bg_rect = Rectangle(size=modal.size, pos=modal.pos)
        Color(0.55, 0.50, 0.70, 0.90)
        modal._border = Line(rounded_rectangle=(0, 0, 0, 0, 18), width=1.2)

    def _sync_bg(inst, *args):
        inst._bg_rect.size = inst.size
        inst._bg_rect.pos = inst.pos
        inst._border.rounded_rectangle = (inst.x, inst.y, inst.width, inst.height, 18)
    modal.bind(size=_sync_bg, pos=_sync_bg)

    # -- Main layout --
    main_layout = BoxLayout(
        orientation="vertical",
        spacing=8,
        padding=[14, 14, 14, 14],
    )

    # -- Title: card name --
    title_label = Label(
        text=f"[b]{card.name}[/b]",
        markup=True,
        font_name=game_assets.font_path("Neuton-Bold.ttf"),
        font_size="24sp",
        color=(0.85, 0.80, 1.0, 1),
        halign="center",
        valign="middle",
        size_hint_y=None,
        height=36,
    )
    title_label.bind(size=title_label.setter("text_size"))
    main_layout.add_widget(title_label)

    # -- Card image (centered, keep aspect ratio) --
    card_float = FloatLayout(size_hint=(1, 1))
    card_image = KivyImage(
        source=image_source,
        size_hint=(1, 1),
        pos_hint={"x": 0.0, "y": 0.0},
        allow_stretch=True,
        keep_ratio=True,
    )
    card_float.add_widget(card_image)
    main_layout.add_widget(card_float)

    # -- Holo overlay if applicable --
    from HoloCardWidget import is_card_holo, HoloCardWidget
    _holo = None
    if is_card_holo(card.card_number):
        _holo = HoloCardWidget(card_number=card.card_number, card_size=(1, 1))
        card_float.add_widget(_holo)
        def _try_holo(dt, retries=0):
            if _holo.parent is None:
                return
            nw, nh = card_image.norm_image_size
            if nw > 0 and nh > 0:
                _holo._card_size = (nw, nh)
                _holo.size = (nw, nh)
                _holo.pos = (card_image.center_x - nw / 2, card_image.center_y - nh / 2)
                _holo.load_and_start(start_clock=True)
            elif retries < 30:
                from kivy.clock import Clock
                Clock.schedule_once(lambda d, r=retries+1: _try_holo(d, r), 0.05)
        from kivy.clock import Clock
        Clock.schedule_once(_try_holo, 0)

    # -- Question text below card --
    q_label = Label(
        text=question_text,
        font_name=game_assets.font_path("Neuton-Regular.ttf"),
        font_size="22sp",
        color=(0.92, 0.90, 0.96, 1),
        halign="center",
        valign="middle",
        size_hint_y=None,
        height=44,
    )
    q_label.bind(size=lambda s, _: setattr(s, "text_size", (s.width, None)))
    main_layout.add_widget(q_label)

    # -- Buttons --
    btn_layout = BoxLayout(
        orientation="horizontal",
        size_hint_y=None,
        height=52,
        spacing=10,
    )

    for opt_text in optionsList:
        btn = Button(
            text=opt_text,
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="20sp",
            size_hint=(1, 1),
            background_normal="",
            background_down="",
            background_color=(0.80, 0.60, 0.70, 1),
            color=(0.1, 0.1, 0.3, 1),
        )
        def make_handler(choice_text):
            def handler(instance):
                modal._dismissed_by_choice = True
                modal.dismiss()
                if on_complete:
                    on_complete(choice_text)
            return handler
        btn.bind(on_press=make_handler(opt_text))
        btn_layout.add_widget(btn)

    main_layout.add_widget(btn_layout)
    modal.add_widget(main_layout)
    modal.open()

    # -- Handle modal dismiss (buttons only; click-outside is locked via
    #    auto_dismiss=False, so _dismissed_by_choice is always True here) --
    modal._dismissed_by_choice = False
    def _on_modal_dismiss(instance):
        if _holo:
            _holo.cleanup()
        if not getattr(instance, "_dismissed_by_choice", False) and on_cancel:
            on_cancel()
    modal.bind(on_dismiss=_on_modal_dismiss)


# ===========================================================================
# SET2 helpers (spec: set2-effect-handlers-spec.md §4)
# ===========================================================================

# --- Subtype / tribal ------------------------------------------------------

def _normalize_subtype(subtype):
    """Normalize a subtype string to the canonical uppercase-no-separator slug."""
    return "".join(ch for ch in str(subtype or "").upper() if ch.isalnum())


def controls_subtype(ctx, player, subtype):
    """True if *player* controls any FIELD-state card with the given subtype."""
    slug = _normalize_subtype(subtype)
    if not slug:
        return False
    return any(
        card.current_state == CurrentState.FIELD
        and _normalize_subtype(getattr(card, "sub_type", "")) == slug
        for card in getattr(player.deck, "cards", [])
    )


def count_subtype_in_zone(ctx, player, subtype, state=CurrentState.DECK):
    """Count cards with the given subtype in a player's zone."""
    slug = _normalize_subtype(subtype)
    if not slug:
        return 0
    if isinstance(state, str):
        state = CurrentState[state.upper()]
    return sum(
        1
        for card in player.deck.get_cards_in_state(state)
        if _normalize_subtype(getattr(card, "sub_type", "")) == slug
    )


# --- Spark Counter ---------------------------------------------------------

def add_spark(ctx, player, n):
    """Add n to a player's Spark Counter (never negative)."""
    player.spark_counter = max(0, int(getattr(player, "spark_counter", 0)) + int(n))
    debug(f"[DEBUG] SPARK EFFECT: {getattr(player, 'name', '?')} Spark Counter -> {player.spark_counter}")


def get_spark(ctx, player):
    """Return a player's current Spark Counter value."""
    return int(getattr(player, "spark_counter", 0))


def spark_at_exact(ctx, player, n, on_true, on_false=None, **kwargs):
    """Branch a Spark threshold: ``on_true()`` only when spark is EXACTLY n.

    Spark N is a precision trigger ("if your Spark Counter is at N after
    playing this") — a counter of N+1 or N-1 does NOT fire the N bonus.

    Both branches receive the remaining kwargs (on_complete etc.) so a card
    handler can chain ``spark_at_exact(ctx, card.owner, 3, ...)`` directly.
    """
    if get_spark(ctx, player) == int(n):
        if on_true:
            on_true(**kwargs)
    else:
        if on_false:
            on_false(**kwargs)
        else:
            on_complete = kwargs.get("on_complete")
            if on_complete:
                on_complete()


# --- Girl mana credit ------------------------------------------------------

def add_temporary_girl_credit(ctx, player, n):
    """Temporarily add n Girl Mana credit to the player for this turn."""
    player.temporary_girl_credit = max(
        0, int(getattr(player, "temporary_girl_credit", 0)) + int(n)
    )
    debug(f"[DEBUG] GIRL CREDIT EFFECT: {getattr(player, 'name', '?')} temporary girl credit -> {player.temporary_girl_credit}")


# --- Surge / temp-mana -----------------------------------------------------

def current_temp_mana(player):
    """Sum of temporary mana in the player's pool (pool above base capacity)."""
    return sum(
        max(0, int(player.mana_pool.get(c, 0)) - int(player.mana.get(c, 0)))
        for c in set(list(player.mana_pool.keys()) + list(player.mana.keys()))
    )


def surge(ctx, amount, **kwargs):
    """Surge X: gain X temporary mana of any color (incl. YELLOW) for this turn."""
    debug(f"[DEBUG] SURGE EFFECT: Surge {amount} temporary mana.")
    try:
        from sfx import SfxManager
        SfxManager.play("surge")
    except Exception:
        pass
    choose_any_mana(
        ctx,
        pCard=kwargs.get("pCard"),
        amount=int(amount),
        isTemp=True,
        capacity=False,
        options=["WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"],
        on_complete=kwargs.get("on_complete"),
        target_player=kwargs.get("target_player", ctx.get_active_player()),
    )
    return True


def surge_x_spark(ctx, **kwargs):
    """Surge X where X equals the acting player's Spark Counter."""
    x = get_spark(ctx, ctx.get_active_player())
    return surge(ctx, x, pCard=kwargs.get("pCard"), on_complete=kwargs.get("on_complete"))


def shuffle_hand_to_deck_draw_n_plus_1(ctx, **kwargs):
    """Shuffle the active player's Hand into their Deck, then draw len(hand)+1."""
    player = ctx.get_active_player()
    hand_cards = player.deck.get_cards_in_state(CurrentState.HAND)
    n = len(hand_cards)
    for card in hand_cards:
        card.current_state = CurrentState.DECK
    player.deck.shuffle()
    debug(f"[DEBUG] Shuffled {n} hand cards into deck; drawing {n + 1}.")

    def _draw_all(idx=0):
        if idx >= n + 1:
            on_complete = kwargs.get("on_complete")
            if on_complete:
                on_complete()
            return
        ctx.draw_card_for_player(player)
        _draw_all(idx + 1)

    _draw_all()


# --- Top-of-deck conditional draws -----------------------------------------

def look_top_conditional_draw(ctx, cardTypes, **kwargs):
    """Look at the top card; if it matches cardTypes, draw it. Rest stays."""
    player = ctx.get_active_player()
    deck_cards = player.deck.get_cards_in_state(CurrentState.DECK)
    if not deck_cards:
        on_complete = kwargs.get("on_complete")
        if on_complete:
            on_complete()
        return
    top_card = deck_cards[0]

    if isinstance(cardTypes, str):
        cardTypes = [cardTypes]
    wanted = {CardType[ct.upper()] if isinstance(ct, str) else ct for ct in cardTypes}

    if top_card.card_type in wanted:
        debug(f"[DEBUG] Top card {top_card.name} matches; drawing it.")
        ctx.draw_card_for_player(player)
        on_complete = kwargs.get("on_complete")
        if on_complete:
            on_complete()
        return

    debug(f"[DEBUG] Top card {top_card.name} does not match; leaving it.")
    on_complete = kwargs.get("on_complete")
    if on_complete:
        on_complete()


def reveal_until_type_to_hand(ctx, cardTypes, **kwargs):
    """Reveal cards from the top until a card of cardTypes is found; put it in
    hand, then shuffle the rest of the deck back."""
    player = ctx.get_active_player()
    if isinstance(cardTypes, str):
        cardTypes = [cardTypes]
    wanted = {CardType[ct.upper()] if isinstance(ct, str) else ct for ct in cardTypes}

    deck_cards = player.deck.get_cards_in_state(CurrentState.DECK)
    if not deck_cards:
        on_complete = kwargs.get("on_complete")
        if on_complete:
            on_complete()
        return

    revealed = []
    target = None
    for card in list(deck_cards):
        revealed.append(card)
        if card.card_type in wanted:
            target = card
            break

    if target is None:
        # No matching card anywhere in the deck: reveal the whole deck, then shuffle it back.
        debug("[DEBUG] reveal_until_type_to_hand: no match found in deck.")
        player.deck.shuffle()
        on_complete = kwargs.get("on_complete")
        if on_complete:
            on_complete()
        return

    debug(f"[DEBUG] reveal_until_type_to_hand found {target.name}; putting it in hand.")
    for card in revealed:
        if card is target:
            continue
        card.current_state = CurrentState.DECK
    target.current_state = CurrentState.HAND
    player.deck.shuffle()
    ctx.notify_card_draw(target)
    ctx.notification_manager.show("deck", message="Revealed from Deck:", card_list=revealed)
    on_complete = kwargs.get("on_complete")
    if on_complete:
        on_complete()


# --- Named-card helpers ----------------------------------------------------

def _get_set_aware_db(ctx):
    """Return the set-aware (set_id, number) -> Card index, or None."""
    index = getattr(ctx, "card_db_by_set", None)
    if index is None:
        try:
            from game.ui.asset_preloader import get_card_db_by_set
            index = get_card_db_by_set()
        except Exception:
            index = None
    return index


def find_named_card_template(ctx, name, set_id=None):
    """Find the first DB template matching *name* (case-insensitive) for set_id."""
    name_lower = str(name or "").lower().replace("-", " ").strip()
    index = _get_set_aware_db(ctx)
    if index:
        for (s_id, _num), template in index.items():
            if set_id and s_id != set_id:
                continue
            if str(template.name or "").lower().replace("-", " ").strip() == name_lower:
                return template
    # Fallback: flat db by name
    db = getattr(ctx, "card_db_dictionary", {}) or {}
    for template in db.values():
        if set_id and getattr(template, "set_identifier", "SET1") != set_id:
            continue
        if str(template.name or "").lower().replace("-", " ").strip() == name_lower:
            return template
    return None


def add_named_card_to_hand(ctx, name, set_id=None, **kwargs):
    """Add a fresh (non-dreamed) copy of a named DB card to the active player's hand."""
    template = find_named_card_template(ctx, name, set_id=set_id)
    on_complete = kwargs.get("on_complete")
    if template is None:
        debug(f"[DEBUG] add_named_card_to_hand: card '{name}' not found in DB.")
        if on_complete:
            on_complete()
        return
    clone = template.clone()
    clone.is_dream_created = False
    clone.owner = ctx.get_active_player()
    ctx.get_active_player().deck.cards.append(clone)
    ctx.get_active_player().add_card_to_hand(clone)
    ctx.notify_card_draw(clone)
    debug(f"[DEBUG] add_named_card_to_hand: added {clone.name} to hand.")
    if on_complete:
        on_complete()


def add_named_card_to_deck_bottom(ctx, name, set_id=None, count=1, shuffle=False, **kwargs):
    """Add fresh copies of a named DB card to the bottom of the active player's deck.

    When ``shuffle`` is True the deck is shuffled afterwards, which is the
    correct semantics for "shuffle a card into your Deck" (e.g. SET2 #30
    Friendly Encounter) as opposed to a literal bottom placement.
    """
    template = find_named_card_template(ctx, name, set_id=set_id)
    on_complete = kwargs.get("on_complete")
    if template is None:
        debug(f"[DEBUG] add_named_card_to_deck_bottom: card '{name}' not found in DB.")
        if on_complete:
            on_complete()
        return
    player = ctx.get_active_player()
    clones = []
    for _ in range(max(0, int(count))):
        clone = template.clone()
        clone.is_dream_created = False
        clone.owner = player
        clone.current_state = CurrentState.DECK
        clones.append(clone)
    player.deck.add_cards_to_bottom(clones)
    if shuffle:
        player.deck.shuffle()
    debug(f"[DEBUG] add_named_card_to_deck_bottom: added {len(clones)}x {template.name} to deck bottom (shuffle={shuffle}).")
    if on_complete:
        on_complete()


# --- Top-X subtype tutor ---------------------------------------------------

def look_top_x_reveal_subtype_to_hand(ctx, x, subtype, **kwargs):
    """Look at the top X cards; you may reveal one card of *subtype* to your hand.
    The rest go to the bottom (order preserved)."""
    slug = _normalize_subtype(subtype)
    player = ctx.get_active_player()
    on_complete = kwargs.get("on_complete")
    deck_cards = player.deck.get_cards_in_state(CurrentState.DECK)
    x = min(int(x), len(deck_cards))
    if x <= 0:
        if on_complete:
            on_complete()
        return
    top_cards = deck_cards[:x]
    matches = [c for c in top_cards if _normalize_subtype(getattr(c, "sub_type", "")) == slug]

    if not matches:
        debug("[DEBUG] look_top_x_reveal_subtype_to_hand: no subtype match; leaving deck.")
        if on_complete:
            on_complete()
        return

    def _choose(chosen):
        if chosen is not None:
            chosen.current_state = CurrentState.HAND
            ctx.notify_card_draw(chosen)
        # Leftovers to bottom, order preserved.
        leftovers = [c for c in top_cards if c is not chosen]
        player.deck.add_cards_to_bottom(leftovers)
        ctx.notification_manager.show("deck", message="Looked at top cards:", card_list=top_cards)
        if on_complete:
            on_complete()

    if len(matches) == 1:
        _choose(matches[0])
        return

    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=matches,
        num_cards=1,
        title=f"Reveal a {subtype} card to your hand?",
        may_choice=True,
        callback=lambda chosen_list: _choose(chosen_list[0] if chosen_list else None),
        target_player=player,
    )


# --- Field -> Hand return wrapper ------------------------------------------

def return_cards_to_hand(ctx, which_player, cardTypes, xNum, isRandom=False, **kwargs):
    """Return X cards of cardTypes from a player's FIELD to their HAND.
    Thin wrapper over impact_x_card_types_from_state with HAND impact.
    """
    impact_x_card_types_from_state(
        ctx,
        impactChoice="HAND",
        cardTypes=cardTypes,
        fromStates=[CurrentState.FIELD],
        whichPlayer=which_player,
        xNum=xNum,
        isRandom=isRandom,
        on_complete=kwargs.get("on_complete"),
        target_player=kwargs.get("target_player", ctx.get_active_player()),
        card_filter=kwargs.get("card_filter"),
    )


# --- Dream variants --------------------------------------------------------

def dream_to_zone(ctx, xNum, zone, cardTypes=None, pool=None, **kwargs):
    """Extended Dream: randomly Dream X cards into *zone*.

    zone: "USED" (default), "HAND", "FIELD", or "OPPONENT_DECK".
    pool: optional list of card names to restrict the dream pool to.
    """
    dreamer = ctx.get_active_player()
    target_zone = str(zone).upper()
    if target_zone == "OPPONENT_DECK":
        dest_player = ctx.get_inactive_player()
        state = CurrentState.DECK
    else:
        dest_player = dreamer
        state = {
            "USED": CurrentState.USED,
            "HAND": CurrentState.HAND,
            "FIELD": CurrentState.FIELD,
        }.get(target_zone, CurrentState.USED)

    on_complete = kwargs.get("on_complete")

    # Build pool: all DECK-state cards from both players, optionally filtered by name.
    deck_cards = []
    for player in [ctx.get_active_player(), ctx.get_inactive_player()]:
        for card in player.deck.get_cards_in_state(CurrentState.DECK):
            if cardTypes is not None:
                cts = [CardType[ct.upper()] if isinstance(ct, str) else ct for ct in cardTypes]
                if card.card_type not in cts:
                    continue
            if pool is not None and card.name not in pool:
                continue
            deck_cards.append(card)

    if not deck_cards:
        debug("[DEBUG] dream_to_zone fizzled: no valid dream pool.")
        if on_complete:
            on_complete()
        return

    import random
    chosen = [random.choice(deck_cards) for _ in range(int(xNum))]
    clones = []
    for card in chosen:
        clone = card.clone()
        clone.is_dream_created = True
        clone.owner = dest_player
        if target_zone == "OPPONENT_DECK":
            # Random-position insert (matches insert_named_dreamed_into_deck).
            dest_player.deck.insert_cards_randomly_no_shuffle([clone])
        elif state == CurrentState.HAND:
            dest_player.deck.cards.append(clone)
            dest_player.add_card_to_hand(clone)
            ctx.notify_card_draw(clone)
        else:
            dest_player.deck.move_cards_to_state(clone, state)
        clones.append(clone)

    ctx.notification_manager.show("used", f"Dreamed {len(clones)} cards:", card_list=clones)
    debug(f"[DEBUG] dream_to_zone: dreamed {len(clones)} cards to {target_zone}.")
    if on_complete:
        on_complete()


def dream_named_card_to_zone(ctx, name, set_id=None, target_zone="HAND", which_player="self", **kwargs):
    """Create a Dreamed copy of a named DB card into a zone (regardless of
    whether the card currently exists in either player's deck)."""
    template = find_named_card_template(ctx, name, set_id=set_id)
    on_complete = kwargs.get("on_complete")
    if template is None:
        debug(f"[DEBUG] dream_named_card_to_zone: '{name}' not found.")
        if on_complete:
            on_complete()
        return
    if which_player == "opponent":
        player = ctx.get_inactive_player()
    else:
        player = ctx.get_active_player()
    zone = str(target_zone).upper()
    clone = template.clone()
    clone.is_dream_created = True
    clone.owner = player
    if zone == "HAND":
        player.deck.cards.append(clone)
        player.add_card_to_hand(clone)
        ctx.notify_card_draw(clone)
    elif zone == "FIELD":
        player.deck.cards.append(clone)
        clone.current_state = CurrentState.FIELD
    else:
        player.deck.move_cards_to_state(clone, CurrentState.USED)
    ctx.notification_manager.show("used", f"Dreamed {clone.name}:", card_list=[clone])
    debug(f"[DEBUG] dream_named_card_to_zone: dreamed {clone.name} to {zone} for {getattr(player, 'name', '?')}.")
    if on_complete:
        on_complete()


def insert_named_dreamed_into_deck(ctx, name, set_id=None, count=1, which_player="opponent", **kwargs):
    """Randomly insert *count* dreamed copies of a named card into a deck."""
    template = find_named_card_template(ctx, name, set_id=set_id)
    on_complete = kwargs.get("on_complete")
    if template is None:
        debug(f"[DEBUG] insert_named_dreamed_into_deck: '{name}' not found.")
        if on_complete:
            on_complete()
        return
    if which_player == "opponent":
        player = ctx.get_inactive_player()
    else:
        player = ctx.get_active_player()
    clones = []
    for _ in range(max(0, int(count))):
        clone = template.clone()
        clone.is_dream_created = True
        clone.owner = player
        clone.current_state = CurrentState.DECK
        clones.append(clone)
    player.deck.insert_cards_randomly_no_shuffle(clones)
    debug(f"[DEBUG] insert_named_dreamed_into_deck: inserted {len(clones)}x {template.name} into {getattr(player, 'name', '?')} deck.")
    if on_complete:
        on_complete()


def count_dreamed_in_zone(ctx, player, state, cardTypes=None):
    """Count dreamed cards (is_dream_created) in a player's zone, optionally by type."""
    if isinstance(state, str):
        state = CurrentState[state.upper()]
    cts = None
    if cardTypes is not None:
        cts = [CardType[ct.upper()] if isinstance(ct, str) else ct for ct in cardTypes]
    return sum(
        1
        for card in player.deck.get_cards_in_state(state)
        if card.is_dream_created and (cts is None or card.card_type in cts)
    )


def flip_card_to_position(ctx, card, position_from_top, **kwargs):
    """Flip a card (e.g. from USED) to the Nth-from-top position of the owner's deck."""
    owner = getattr(card, "owner", None) or ctx.get_active_player()
    on_complete = kwargs.get("on_complete")
    card.current_state = CurrentState.DECK
    owner.deck.insert_card_x_from_top(card, int(position_from_top))
    ctx.notification_manager.show("deck", message="Flipped card into Deck:", card_list=[card])
    if hasattr(ctx, "log_game_event"):
        actor = getattr(ctx.get_active_player(), "name", None)
        phase = getattr(ctx.CurrentGameState, "name", str(ctx.CurrentGameState))
        ctx.log_game_event(
            f"Flipped {_log_cards(ctx, [card])} into {owner.name}'s deck "
            f"({position_from_top}-from-top).",
            actor=actor,
            phase=phase,
        )
    debug(f"[DEBUG] flip_card_to_position: {card.name} to {position_from_top}-from-top.")
    if on_complete:
        on_complete()


def return_random_from_used_to_hand(ctx, player, **kwargs):
    """Return one random card from *player*'s USED pile to their HAND."""
    used = player.deck.get_cards_in_state(CurrentState.USED)
    on_complete = kwargs.get("on_complete")
    if not used:
        if on_complete:
            on_complete()
        return
    import random
    card = random.choice(used)
    card.current_state = CurrentState.HAND
    ctx.notify_card_draw(card)
    debug(f"[DEBUG] return_random_from_used_to_hand: {card.name} -> hand.")
    if on_complete:
        on_complete()


def tuck_random_from_hand_or_used(ctx, player, **kwargs):
    """Tuck one random card from *player*'s Hand OR Used pile to the bottom of
    their Deck (per card 47: one combined random array)."""
    hand = player.deck.get_cards_in_state(CurrentState.HAND)
    used = player.deck.get_cards_in_state(CurrentState.USED)
    pool = hand + used
    on_complete = kwargs.get("on_complete")
    if not pool:
        if on_complete:
            on_complete()
        return
    import random
    card = random.choice(pool)
    card.current_state = CurrentState.DECK
    player.deck.add_cards_to_bottom([card])
    ctx.notification_manager.show("deck", message="Tucked to bottom of Deck:", card_list=[card])
    if hasattr(ctx, "log_game_event"):
        actor = getattr(ctx.get_active_player(), "name", None)
        phase = getattr(ctx.CurrentGameState, "name", str(ctx.CurrentGameState))
        ctx.log_game_event(
            f"Tucked {_log_cards(ctx, [card])} to the bottom of {player.name}'s deck.",
            actor=actor,
            phase=phase,
        )
    debug(f"[DEBUG] tuck_random_from_hand_or_used: {card.name} tucked to deck bottom.")
    if on_complete:
        on_complete()


# --- Effect lock (Security Keycard, 52) ------------------------------------

def effect_silence_lock(ctx, opponent, turns, **kwargs):
    """Lock the opponent's next triggered effect for *turns*."""
    opponent.effect_lock_remaining = max(int(getattr(opponent, "effect_lock_remaining", 0)), int(turns))
    debug(f"[DEBUG] EFFECT LOCK: {getattr(opponent, 'name', '?')} effect lock for {turns} turns.")
    on_complete = kwargs.get("on_complete")
    if on_complete:
        on_complete()


# --- Alternate win (Praise the Sun!, 42) -----------------------------------

def count_dreamed_items_in_deck(ctx, player):
    """Count dreamed ITEM cards in *player*'s Deck (used by Praise the Sun!)."""
    return sum(
        1
        for card in player.deck.get_cards_in_state(CurrentState.DECK)
        if card.is_dream_created and card.card_type == CardType.ITEM
    )


# --- Search top half of deck (Street Run-in, 35) ---------------------------

def search_top_half_deck_for_subtype(ctx, subtype, **kwargs):
    """Search the top half of the active player's Deck for a *subtype* card and
    put it on the bottom of the Deck."""
    slug = _normalize_subtype(subtype)
    player = ctx.get_active_player()
    on_complete = kwargs.get("on_complete")
    deck_cards = player.deck.get_cards_in_state(CurrentState.DECK)
    half = (len(deck_cards) + 1) // 2
    top_half = deck_cards[:half]
    matches = [c for c in top_half if _normalize_subtype(getattr(c, "sub_type", "")) == slug]

    if not matches:
        debug("[DEBUG] search_top_half_deck_for_subtype: no match in top half.")
        if on_complete:
            on_complete()
        return

    chosen = matches[0]
    chosen.current_state = CurrentState.DECK
    player.deck.add_cards_to_bottom([chosen])
    ctx.notification_manager.show("deck", message="Searched top half; card to bottom:", card_list=[chosen])
    debug(f"[DEBUG] search_top_half_deck_for_subtype: {chosen.name} to bottom.")
    if on_complete:
        on_complete()


# --- Pay mana of any color (Big Game Luncheon, 46 SOT) ---------------------

def pay_mana_of_any_color(ctx, amount, **kwargs):
    """Modal: choose a color and spend *amount* mana of it from the pool."""
    player = ctx.get_active_player()
    on_complete = kwargs.get("on_complete")
    colors = [c for c in ("WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW") if player.mana_pool.get(c, 0) >= int(amount)]

    if not colors:
        debug("[DEBUG] pay_mana_of_any_color: cannot afford any color.")
        if on_complete:
            on_complete()
        return

    def _pay(color):
        player.spend_mana(color, int(amount))
        debug(f"[DEBUG] pay_mana_of_any_color: paid {amount} {color}.")
        if on_complete:
            on_complete()

    if len(colors) == 1:
        _pay(colors[0])
        return

    ctx.modals.prompt_modal_choice(
        message=f"Pay {amount} Mana of which color?",
        options=colors,
        callback=_pay,
        target_player=player,
    )


# --- Tutor and play items immediately (Big Game Luncheon, 66 enter) --------

def search_and_play_x_items_immediately(ctx, x, **kwargs):
    """Search the active player's Deck for up to X ITEM cards and play each
    immediately (free, no cost) via play_from_zone_without_cost.

    The searching player chooses which Items to take via a pick modal (the
    deck order is hidden), rather than taking the first cards found.
    """
    player = ctx.get_active_player()
    on_complete = kwargs.get("on_complete")
    deck_cards = player.deck.get_cards_in_state(CurrentState.DECK)
    items = [c for c in deck_cards if c.card_type == CardType.ITEM]

    if not items:
        debug("[DEBUG] search_and_play_x_items_immediately: no items found.")
        if on_complete:
            on_complete()
        return

    def _play_chosen(chosen):
        chosen = [c for c in (chosen or []) if c in items][: int(x)]
        if not chosen:
            player.deck.shuffle()
            if on_complete:
                on_complete()
            return

        ctx.notification_manager.show("deck", message="Playing items immediately:", card_list=chosen)

        def _play_next(idx=0):
            if idx >= len(chosen):
                player.deck.shuffle()
                if on_complete:
                    on_complete()
                return
            ctx.play_from_zone_without_cost(chosen[idx], "DECK")
            _play_next(idx + 1)

        _play_next()

    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=items,
        num_cards=min(int(x), len(items)),
        title=f"Search your Deck for {min(int(x), len(items))} Item(s) to play.",
        callback=_play_chosen,
        target_player=player,
    )

# ===========================================================================
# SET2 trio-action shared helpers (cards 40-59)
# ===========================================================================

def total_mana_cost(card):
    """Sum of a card's colored mana cost (Girl Mana is NOT included)."""
    costs = getattr(card, "mana_cost", {}) or {}
    return sum(max(0, int(v)) for v in costs.values())


def roll_d6():
    """Roll a 6-sided die, returning 1-6."""
    import random
    return random.randint(1, 6)


def insert_dreamed_into_top_n(ctx, clone, player, n, **kwargs):
    """Place *clone* at a random position within the top N cards of *player*'s deck."""
    deck_cards = player.deck.get_cards_in_state(CurrentState.DECK)
    max_pos = min(max(1, int(n)), len(deck_cards) + 1)
    import random
    pos = random.randint(1, max_pos)
    player.deck.insert_card_x_from_top(clone, pos)
    ctx.notification_manager.show("deck", f"Inserted into the top {int(n)} of the deck:", card_list=[clone])
    on_complete = kwargs.get("on_complete")
    if on_complete:
        on_complete()
    return clone


def dream_random_from_db(ctx, xNum, sets=None, cardTypes=None, colors=None,
                         subtype=None, target_zone="USED", position=None,
                         which_player="self", **kwargs):
    """Dream X random cards drawn from the FULL card database (not just the
    cards currently in either deck), filtered by set / type / color / subtype.

    Parameters:
        ctx         - game context
        xNum        - number of clones to create (with replacement)
        sets        - list of set ids to draw from, e.g. ["SET1", "SET2"] (None = all)
        cardTypes   - list of CardType enums/strings to restrict to (None = any)
        colors      - list of colors; a card qualifies if it costs at least one
                      of these colors (OR semantics), e.g. ["PINK","GREEN","YELLOW"]
        subtype     - required sub_type (e.g. "HIREDHAND")
        target_zone - "USED" (default), "HAND", "FIELD", or "DECK"
        position    - when target_zone == "DECK": insert within the top N (random slot)
        which_player- "self", "opponent", or a Player object (recipient)
        on_complete - called after delivery
    """
    import random
    on_complete = kwargs.get("on_complete")
    reveal = kwargs.get("reveal", True)
    index = _get_set_aware_db(ctx)
    if not index:
        debug("[DEBUG] dream_random_from_db: no set-aware DB index available.")
        if on_complete:
            on_complete()
        return []

    if cardTypes is not None:
        cts = [CardType[ct.upper()] if isinstance(ct, str) else ct for ct in cardTypes]
    else:
        cts = None
    color_set = {str(c).upper() for c in (colors or [])}
    subtype_slug = "".join(ch for ch in str(subtype or "").upper() if ch.isalnum())

    pool = []
    for (s_id, _num), template in index.items():
        if sets is not None and s_id not in sets:
            continue
        if cts is not None and template.card_type not in cts:
            continue
        if color_set:
            costs = getattr(template, "mana_cost", {}) or {}
            if not any(int(costs.get(c, 0)) > 0 for c in color_set):
                continue
        if subtype_slug:
            t_sub = "".join(ch for ch in str(getattr(template, "sub_type", "") or "").upper() if ch.isalnum())
            if t_sub != subtype_slug:
                continue
        pool.append(template)

    if not pool:
        debug("[DEBUG] dream_random_from_db: no DB templates match the filters.")
        if on_complete:
            on_complete()
        return []

    if which_player == "opponent":
        player = ctx.get_inactive_player()
    elif isinstance(which_player, str):
        player = ctx.get_active_player()
    else:
        player = which_player

    clones = []
    zone = str(target_zone).upper()
    pending_deck = []  # batch top-N delivery (sequential inserts would shift earlier clones)
    for _ in range(max(0, int(xNum))):
        clone = random.choice(pool).clone()
        clone.is_dream_created = True
        clone.owner = player
        if zone == "HAND":
            player.deck.cards.append(clone)
            player.add_card_to_hand(clone)
            ctx.notify_card_draw(clone)
        elif zone == "FIELD":
            player.deck.cards.append(clone)
            clone.current_state = CurrentState.FIELD
        elif zone == "DECK":
            clone.current_state = CurrentState.DECK
            pending_deck.append(clone)
        else:
            player.deck.move_cards_to_state(clone, CurrentState.USED)
        clones.append(clone)

    if zone == "DECK" and pending_deck:
        # Place all clones at DISTINCT random slots within the top-N window in one
        # pass, so later placements never push earlier ones out of the window.
        for cl in pending_deck:
            if cl in player.deck.cards:
                player.deck.cards.remove(cl)
        deck_state = [c for c in player.deck.cards if c.current_state == CurrentState.DECK]
        window = max(1, min(int(position or 1), len(deck_state) + len(pending_deck)))
        slots = sorted(random.sample(range(window), len(pending_deck)))
        for cl, slot in zip(pending_deck, slots):
            cl.current_state = CurrentState.DECK
            deck_state.insert(slot, cl)
        non_deck = [c for c in player.deck.cards if c.current_state != CurrentState.DECK]
        player.deck.cards = non_deck + deck_state
        for cl in pending_deck:
            ctx.notification_manager.show("deck", f"Inserted into the top {int(position or 1)} of the deck:", card_list=[cl])

    if reveal:
        ctx.notification_manager.show("used", f"Dreamed {len(clones)} card(s) from the collection:", card_list=clones)
    else:
        ctx.notification_manager.show("center", f"Dreamed {len(clones)} card(s) from the collection (face-down).")
    debug(f"[DEBUG] dream_random_from_db: dreamed {len(clones)} card(s) to {target_zone}.")
    if on_complete:
        on_complete()
    return clones


def dream_copy_of_card(ctx, card_obj, target_player="self", target_zone="USED", **kwargs):
    """Create a Dreamed copy of an existing in-game card object into a zone.

    Unlike dream_copy_card (which looks up the DB by a flat card_number), this
    clones the actual card object so per-set numbering is never ambiguous.
    """
    on_complete = kwargs.get("on_complete")
    if card_obj is None:
        if on_complete:
            on_complete()
        return None
    if target_player == "opponent":
        player = ctx.get_inactive_player()
    elif isinstance(target_player, str):
        player = ctx.get_active_player()
    else:
        player = target_player

    clone = card_obj.clone()
    clone.is_dream_created = True
    clone.owner = player
    zone = str(target_zone).upper()
    if zone == "HAND":
        player.deck.cards.append(clone)
        player.add_card_to_hand(clone)
        ctx.notify_card_draw(clone)
    elif zone == "FIELD":
        player.deck.cards.append(clone)
        clone.current_state = CurrentState.FIELD
    elif zone == "DECK":
        clone.current_state = CurrentState.DECK
        player.deck.cards.append(clone)
        player.deck.insert_cards_randomly_no_shuffle([clone])
    else:
        player.deck.move_cards_to_state(clone, CurrentState.USED)
    ctx.notification_manager.show("used", f"Dreamed a copy of {clone.name}:", card_list=[clone])
    if on_complete:
        on_complete()
    return clone


def weave_excluding(ctx, xNum, excluded_types, **kwargs):
    """WEAVE variant: put xNum random cards from your Deck into your Hand,
    excluding any of *excluded_types* (list of CardType/str)."""
    import random
    player = ctx.get_active_player()
    excluded = {CardType[ct.upper()] if isinstance(ct, str) else ct for ct in (excluded_types or [])}
    on_complete = kwargs.get("on_complete")
    is_OP = kwargs.get("OP", False)
    target = ctx.get_inactive_player() if is_OP else player
    deck_cards = target.deck.get_cards_in_state(CurrentState.DECK)
    matching = [c for c in deck_cards if c.card_type not in excluded]

    _show_effect_banner(ctx, f"Weave {xNum}", color=PastelColorRGBA.MAUVE.value, overlay_color=(0, 0, 0, 0.12))

    if not matching:
        debug("[DEBUG] weave_excluding: no matching cards.")
        if on_complete:
            on_complete()
        return False

    chosen = random.sample(matching, min(int(xNum), len(matching)))
    for card in chosen:
        target.add_card_to_hand(card)
        if not is_OP:
            ctx.notify_card_draw(card)
    if not is_OP:
        ctx.notification_manager.show("hand", card_list=chosen, message="Card(s) Weaved to Hand:")
    if hasattr(ctx, 'quest_tracker') and ctx.quest_tracker and not is_OP:
        ctx.quest_tracker.on_weave_effect(1)
    if on_complete:
        on_complete()
    return True


def flip_from_used_to_position(ctx, position, **kwargs):
    """Pick one card from the active player's USED pile and Flip it to the
    Nth-from-top position of their Deck."""
    player = ctx.get_active_player()
    on_complete = kwargs.get("on_complete")
    used_cards = player.deck.get_cards_in_state(CurrentState.USED)
    if not used_cards:
        if on_complete:
            on_complete()
        return False

    def _on_pick(chosen_cards):
        if not chosen_cards:
            if on_complete:
                on_complete()
            return
        flip_card_to_position(ctx, chosen_cards[0], int(position), on_complete=on_complete)

    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=used_cards,
        num_cards=1,
        title=f"Choose 1 Card to Flip to {position}-from-top.",
        callback=_on_pick,
        flip=True,
        target_player=player,
    )
    return True


def remote_choice_prompt(ctx, target_player, message, options, on_complete, **kwargs):
    """Ask *target_player* to choose one option, routing to their client in MP."""
    options = [str(option) for option in (options or []) if str(option)]
    if not options:
        if on_complete:
            on_complete()
        return False
    fallback = kwargs.get("fallback_option")
    if fallback not in options:
        fallback = options[-1]
    is_multiplayer = getattr(ctx, "game_mode", "") == "multiplayer"
    target_is_remote = (
        target_player is not None
        and target_player is not ctx.get_active_player()
    )
    if not (is_multiplayer and target_is_remote):
        ctx.modals.prompt_modal_choice(
            message=message,
            options=options,
            callback=on_complete,
            target_player=target_player,
        )
        return True

    screen = getattr(ctx, "screen_ref", None)
    network = getattr(screen, "mp", None) if screen is not None else None
    network_begin = getattr(network, "begin_remote_decision", None)
    opponent_id = getattr(network, "opponent_player_id", "") if network is not None else ""
    if not callable(network_begin) or not opponent_id:
        debug("[DEBUG] Remote choice unavailable; using fallback option")
        if on_complete:
            on_complete(fallback)
        return False

    decision_id = uuid.uuid4().hex
    request = {
        "decision_id": decision_id,
        "decision_type": "choice",
        "decision_player_id": opponent_id,
        "options": list(options),
        "fallback_option": fallback,
        "requesting_player_id": getattr(network, "player_id", ""),
        "question": str(message or "Choose an option."),
        "timeout_seconds": int(kwargs.get("decision_timeout_seconds", 90)),
    }

    def _remote_response(response):
        choice = response.get("selected_option")
        if choice not in options:
            choice = fallback
        if on_complete:
            on_complete(choice)

    if network_begin(request, _remote_response):
        return True
    debug("[DEBUG] Remote choice request rejected; using fallback option")
    if on_complete:
        on_complete(fallback)
    return False


def reduce_mana_capacity_choice(ctx, player=None, **kwargs):
    """Prompt *player* to choose one color and reduce that Mana Capacity by 1."""
    if player is None:
        player = ctx.get_active_player()
    on_complete = kwargs.get("on_complete")
    colors = ["WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"]

    def _apply(color):
        if color not in colors:
            color = colors[0]
        player.adjust_mana_capacity(color, -1)
        ctx.notification_manager.show("center", f"{getattr(player, 'name', '?')} reduced their {color} Mana Capacity by 1.")
        if on_complete:
            on_complete()

    remote_choice_prompt(
        ctx,
        player,
        f"{getattr(player, 'name', 'Player')}: choose a Mana Capacity to reduce by 1.",
        colors,
        _apply,
        fallback_option=colors[0],
        decision_timeout_seconds=kwargs.get("decision_timeout_seconds", 90),
    )
    return True


def solstice_caster_choice(ctx, card, has_3_items, **kwargs):
    """Caster decision for Solstice Voyage (59): reduce a Mana Capacity, or
    discard exactly 3 Items, or pass to the opponent.

    Swappable helper so the AI dispatcher can replace it with
    ``ai_solstice_caster_choice``. Returns "REDUCE" / "DISCARD" / "PASS"
    via on_complete."""
    on_complete = kwargs.get("on_complete")
    options = ["Reduce a Mana Capacity by 1", "Pass to your Opponent"]
    if has_3_items:
        options.insert(1, "Discard exactly 3 Items")

    def _choose(choice):
        if "Reduce" in choice:
            on_complete("REDUCE")
        elif "Discard" in choice:
            on_complete("DISCARD")
        else:
            on_complete("PASS")

    ctx.modals.prompt_modal_choice(
        message="Solstice Voyage: reduce a Mana Capacity by 1 to Flip the dreamed Heroine to your Deck, discard exactly 3 Items to take it into your Hand, or pass?",
        options=options,
        callback=_choose,
        target_player=card.owner,
    )
    return True


def discard_exactly_n_items(ctx, player=None, n=3, **kwargs):
    """Discard exactly n ITEM cards from *player*'s Hand (fizzles if they
    cannot — fewer than n Items in hand)."""
    if player is None:
        player = ctx.get_active_player()
    on_complete = kwargs.get("on_complete")
    items = [c for c in player.deck.get_cards_in_state(CurrentState.HAND) if c.card_type == CardType.ITEM]
    if len(items) < int(n):
        debug(f"[DEBUG] discard_exactly_n_items: only {len(items)} Items in hand (need {n}).")
        if on_complete:
            on_complete()
        return False

    def _on_pick(chosen_cards):
        for card in chosen_cards:
            card.current_state = CurrentState.USED
        ctx.notification_manager.show("used", f"Discarded exactly {int(n)} Item(s):", card_list=chosen_cards)
        if on_complete:
            on_complete()

    is_multiplayer = getattr(ctx, "game_mode", "") == "multiplayer"
    remote_choice = is_multiplayer and player is not ctx.get_active_player()
    if remote_choice:
        screen = getattr(ctx, "screen_ref", None)
        network = getattr(screen, "mp", None) if screen is not None else None
        network_begin = getattr(network, "begin_remote_decision", None)
        opponent_id = getattr(network, "opponent_player_id", "") if network is not None else ""
        if callable(network_begin) and opponent_id:
            card_data = [
                {
                    "card_number": int(getattr(card, "card_number", 0) or 0),
                    "card_ingame_identifier": getattr(card, "card_ingame_identifier", ""),
                    "owner_id": opponent_id,
                }
                for card in items
            ]
            decision_id = uuid.uuid4().hex
            request = {
                "decision_id": decision_id,
                "decision_type": "select_cards",
                "decision_player_id": opponent_id,
                "selection_count": int(n),
                "card_list": card_data,
                "requesting_player_id": getattr(network, "player_id", ""),
                "question": f"Discard exactly {int(n)} Item cards.",
                "timeout_seconds": 90,
            }

            def _remote_finish(chosen_cards):
                _on_pick(chosen_cards)
                _send_remote_decision_resolution(
                    ctx, decision_id, player, chosen_cards, "DESTROY"
                )

            def _remote_fallback():
                chosen_cards = random.sample(items, min(int(n), len(items)))
                _remote_finish(chosen_cards)

            def _remote_response(response):
                selected_ids = set(response.get("selected_cards", []) or [])
                selected = [
                    card for card in items
                    if getattr(card, "card_ingame_identifier", "") in selected_ids
                ]
                if response.get("cancelled") and not selected_ids:
                    _remote_fallback()
                    return
                if len(selected) != int(n):
                    _remote_fallback()
                    return
                _remote_finish(selected)

            if network_begin(request, _remote_response):
                return True
        debug("[DEBUG] Remote item discard unavailable; discarding at random")
        _on_pick(random.sample(items, min(int(n), len(items))))
        return True

    ctx.modals.pick_x_cards_from_card_list_modal(
        card_list=items,
        num_cards=int(n),
        title=f"Discard exactly {int(n)} Item cards.",
        callback=_on_pick,
        target_player=player,
    )
    return True
