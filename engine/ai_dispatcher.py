"""AI dispatcher module for non-UI effect resolution.

This is a shared entrypoint for AI card effect execution. It temporarily swaps
normal helpers with AI helpers and runs the card effect handler.
"""

from debug_log import debug
from game.effects.registry import get_effect
import game.effects.helpers as normal_helpers
import ai_effects_helpers as ai_helpers
import set2_ai_helpers


# Normal helpers saved while run_ai_card_logic has AI helpers swapped in.
# Handlers that deliberately give a choice to the human opponent (card 88
# Suppressed Insights, Riva, Aimi, Solstice Voyage) must use these, not the
# swapped ai_* functions.
_ORIGINAL_HELPERS = {}


def normal_helper(name):
    """Return the normal helper, even while an AI card effect is running."""
    return _ORIGINAL_HELPERS.get(name, getattr(normal_helpers, name))


def run_ai_card_logic(card, ctx, evaluator=None, on_complete=None):
    """Run a card effect using AI helpers instead of UI modals.

    Parameters:
        card: Card object
        ctx: GameContext
        evaluator: CardEvaluator instance (optional)
        on_complete: callback to run after effect resolution

    Returns:
        bool/None result of handler
    """


    # NOTE: mirrors game.effects.dispatcher._card_set_id rather than importing
    # it — dispatcher imports this module, so importing back would create a
    # circular import. Keep both in sync (or move to card.py if it grows).
    identity_fn = getattr(card, "identity", None)
    if callable(identity_fn):
        try:
            set_id = identity_fn()[0]
        except (TypeError, ValueError, AttributeError):
            set_id = getattr(card, "set_identifier", "") or "SET1"
    else:
        set_id = getattr(card, "set_identifier", "") or "SET1"
    handler = get_effect(card.card_number, set_id=set_id)
    if not handler:
        debug(f"[AI] No effect registered for card #{card.card_number} ({set_id})")
        if on_complete:
            on_complete()
        return False

    # Mapping of helper names to AI replacements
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
        # ---- SET2 helpers (spec: set2-effect-handlers-spec.md §7 Phase 7) ----
        'surge': set2_ai_helpers.ai_surge,
        'surge_x_spark': set2_ai_helpers.ai_surge_x_spark,
        'choose_any_mana': set2_ai_helpers.ai_choose_any_mana,
        'look_top_x_reveal_subtype_to_hand': set2_ai_helpers.ai_look_top_x_reveal_subtype_to_hand,
        'pay_mana_of_any_color': set2_ai_helpers.ai_pay_mana_of_any_color,
        'illuminate': set2_ai_helpers.ai_illuminate,
        # ---- SET2 trio-action helpers (cards 40-59) ----
        'flip_from_used_to_position': set2_ai_helpers.ai_flip_from_used_to_position,
        'reduce_mana_capacity_choice': set2_ai_helpers.ai_reduce_mana_capacity_choice,
        'discard_exactly_n_items': set2_ai_helpers.ai_discard_exactly_n_items,
        'solstice_caster_choice': set2_ai_helpers.ai_solstice_caster_choice,
    }

    original_functions = {}

    for name, ai_fn in ai_replacements.items():
        if hasattr(normal_helpers, name):
            original_functions[name] = getattr(normal_helpers, name)
            setattr(normal_helpers, name, ai_fn)
    _ORIGINAL_HELPERS.update(original_functions)

    try:
        debug(f"[AI] Running effect for card {card.name} using AI helpers")
        return handler(card, ctx, on_complete=on_complete)
    except Exception as e:
        debug(f"[AI] Error in card effect: {e}")
        import traceback
        traceback.print_exc()
        if on_complete:
            on_complete()
        return False
    finally:
        for name, orig_fn in original_functions.items():
            setattr(normal_helpers, name, orig_fn)
            if _ORIGINAL_HELPERS.get(name) is orig_fn:
                _ORIGINAL_HELPERS.pop(name, None)



def engine_dispatch_card_effect(card, ctx, on_complete=None):
    """Engine-level dispatch: use AI dispatcher for OP-owned cards, otherwise normal flow."""
    card_owner = getattr(card, 'owner', None)
    owner_name = getattr(card_owner, 'name', None)

    # In multiplayer mode, OP is a *human* player -- never route to AI helpers,
    # even if a previous code path or ai_activating flag happens to be True.
    # This was the root cause of Twilight Pendant (and similar trio-color items)
    # crashing with `ai_custom_question_return_choice() got an unexpected
    # keyword argument 'target_player'`: the card handler ran with the
    # helpers.* monkey-patched to ai.* counterparts, so the explicit
    # target_player=ctx.get_active_player() we pass for WebSocket routing
    # landed in a signature that did not accept it.
    if owner_name == 'OP' and getattr(ctx, 'game_mode', None) != 'multiplayer':
        evaluator_obj = None
        if hasattr(ctx, 'ai_opponent') and getattr(ctx, 'ai_opponent', None):
            evaluator_obj = getattr(ctx.ai_opponent, 'evaluator', None)

        return run_ai_card_logic(card, ctx, evaluator=evaluator_obj, on_complete=on_complete)

    # Regular (human) path
    from game.effects.dispatcher import process_card_logic as normal_process
    return normal_process(card=card, ctx=ctx, on_complete=on_complete)
