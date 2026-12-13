# game/effects/dispatcher.py
from debug_log import debug
from game.effects.registry import get_effect, get_activation

# NOTE: ``run_ai_card_logic`` is imported lazily, inside the branch that needs it.
# ai_dispatcher imports game.effects.registry and game.effects.helpers, so importing
# it at module scope here means a fresh ``import ai_dispatcher`` deadlocks: it
# reaches back into this module before ``run_ai_card_logic`` exists.


def _card_set_id(card) -> str:
    """Resolve a card's set id, defaulting to SET1 when unset.

    Delegates to ``Card.identity()`` (card.py) so there is a single source
    of truth for identity resolution.
    """
    identity_fn = getattr(card, "identity", None)
    if callable(identity_fn):
        try:
            return identity_fn()[0]
        except (TypeError, ValueError, AttributeError):
            pass
    return getattr(card, "set_identifier", "") or "SET1"


def _get_set_fallback_handler(card, set_id):
    """Return the fallback handler for a card with no registered effect.

    Per spec §4.4:
    - ``set_id == SET1``: no fallback handler — legacy behavior (log + on_complete).
    - ``set_id != SET1``: a stub that logs and completes. A SET2 card with no
      SET2 handler must NEVER run a SET1 handler of the same number.
    """
    if set_id == "SET1":
        return None

    def _stub(card, ctx, on_complete=None):
        print(
            f"[DEBUG] No {set_id} handler registered for card #{card.card_number} "
            f"({card.name}) — stub (effect not yet implemented)."
        )
        if on_complete:
            on_complete()
        return False

    return _stub


def process_card_logic(card, ctx, on_complete=None):
    """Dispatch card logic.

    AI-owned cards route through the AI dispatcher so they avoid UI popups.
    Human-owned cards use the regular registered handler path.
    """
    card_owner = getattr(card, 'owner', None)
    owner_name = getattr(card_owner, 'name', None)

    # Multiplayer must NEVER route to AI helpers. In MP both seats are human
    # controlled; the AI branch monkey-patches helpers.* and the effect
    # handler crashes on the explicit target_player=ctx.get_active_player()
    # that helpers.* now pass for WebSocket routing. Fall through to the
    # regular handler path, which is MP-safe.
    is_multiplayer = getattr(ctx, 'game_mode', None) == 'multiplayer'

    if owner_name == 'OP' and not is_multiplayer:
        from ai_dispatcher import run_ai_card_logic
        evaluator = None
        if hasattr(ctx, 'ai_opponent') and ctx.ai_opponent:
            evaluator = getattr(ctx.ai_opponent, 'evaluator', None)
        return run_ai_card_logic(card, ctx, evaluator=evaluator, on_complete=on_complete)

    set_id = _card_set_id(card)
    handler = get_effect(card.card_number, set_id=set_id)

    if handler is None:
        handler = _get_set_fallback_handler(card, set_id)

    if not handler:
        debug(f"[DEBUG] No effect registered for card #{card.card_number}")
        # Call on_complete even if there's no effect (zone update needed)
        if on_complete:
            on_complete()
        return False

    return handler(card, ctx, on_complete=on_complete)

def process_activation_logic(card, ctx, on_complete=None):

    set_id = _card_set_id(card)
    handler = get_activation(card.card_number, set_id=set_id)

    if not handler:
        debug(f"[DEBUG] No activation registered for card #{card.card_number}")
        return False

    return handler(card, ctx, on_complete=on_complete)