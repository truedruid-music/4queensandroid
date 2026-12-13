"""Journey reward resolvers.

A Journey reward is a one-shot prize taken at the start of the claimer's next
turn. By the time anything here runs, ``ingame_context`` has guaranteed that the
claimer *is* ``ctx.get_active_player()`` -- which is why every handler can use the
plain ``helpers.*`` calls without seat juggling.

Handlers are registered per ``effect.kind`` from ``journeys.json`` and invoked as
``handler(ctx, player, effect, on_complete)``.

Two rules matter here:

* **Every path calls ``on_complete`` exactly once.** The turn loop resumes from
  that callback, so a double call would advance two phases and a miss would stall
  the match.
* **A bot claims must never open a modal in the human's UI.** Interactive
  rewards route through ``ai_effects_helpers`` when the claimer is AI-controlled
  (same rule as ``deck_power_effects._is_ai_controlled``).

An unknown ``kind`` logs and no-ops rather than raising, so adding a reward to the
JSON can never crash an existing match.
"""
import inspect

import journey_loader
from card import CardType, CurrentState
from debug_log import debug

from game.effects import helpers
from game.effects import deck_power_effects as _dp

# kind -> handler(ctx, player, effect, on_complete)
_KIND_REGISTRY = {}


def register_reward_kind(kind):
    """Register the resolver for one ``effect.kind`` value."""
    def decorator(fn):
        _KIND_REGISTRY[kind] = fn
        return fn
    return decorator


def get_kind_handler(kind):
    return _KIND_REGISTRY.get(kind)


def registered_kinds():
    return sorted(_KIND_REGISTRY.keys())


def is_ai_controlled(ctx, player):
    """Whether ``player`` is bot-run (reuses the Deck Power routing rule)."""
    return _dp._is_ai_controlled(ctx, player)


# ---------------------------------------------------------------------------
#  Shared utilities
# ---------------------------------------------------------------------------

def _banner(ctx, text):
    _dp._banner(ctx, text)


def _log(ctx, message, player=None):
    _dp._log(ctx, message, player=player, phase="JOURNEY")


def _cards_in(player, state):
    try:
        return list(player.deck.get_cards_in_state(state))
    except Exception:
        return []


def _call_ai(fn, *args, **kwargs):
    """Call an AI helper, dropping kwargs it does not accept.

    The AI twins are not uniform (some take ``evaluator``, some do not), and a
    TypeError here would abort the reward mid-resolution.
    """
    try:
        params = inspect.signature(fn).parameters
        has_var_kw = any(p.kind == p.VAR_KEYWORD for p in params.values())
        if not has_var_kw:
            kwargs = {key: value for key, value in kwargs.items() if key in params}
    except (TypeError, ValueError):
        pass
    return fn(*args, **kwargs)


def _finish(on_complete, result=True):
    if on_complete:
        on_complete()
    return result


# ---------------------------------------------------------------------------
#  Card selection rewards
# ---------------------------------------------------------------------------

@register_reward_kind("draw")
def _draw(ctx, player, effect, on_complete=None):
    amount = int(effect.get("amount", 1) or 1)
    _banner(ctx, f"Journey: Draw {amount}.")
    _log(ctx, f"{getattr(player, 'name', 'Player')} drew {amount} from the Journey.", player=player)
    return helpers.draw(ctx, amount, on_complete=on_complete)


@register_reward_kind("draw_bottom")
def _draw_bottom(ctx, player, effect, on_complete=None):
    amount = int(effect.get("amount", 1) or 1)
    _banner(ctx, f"Journey: Draw {amount} from the bottom.")
    _log(ctx, f"{getattr(player, 'name', 'Player')} drew {amount} from the bottom.", player=player)
    return helpers.draw_from_bottom(ctx, amount, on_complete=on_complete)


@register_reward_kind("draw_discard")
def _draw_discard(ctx, player, effect, on_complete=None):
    draw_n = int(effect.get("draw", 1) or 0)
    discard_n = int(effect.get("discard", 1) or 0)
    _banner(ctx, f"Journey: Draw {draw_n}, discard {discard_n}.")

    def _discard():
        if discard_n <= 0 or not _cards_in(player, CurrentState.HAND):
            return _finish(on_complete)
        return _dp._discard_for(ctx, discard_n, player, on_complete=on_complete)

    if draw_n <= 0:
        return _discard()
    return helpers.draw(ctx, draw_n, on_complete=_discard)


@register_reward_kind("filter_draw")
def _filter_draw(ctx, player, effect, on_complete=None):
    discard_n = int(effect.get("discard", 1) or 0)
    draw_n = int(effect.get("draw", 1) or 0)
    _banner(ctx, f"Journey: Discard {discard_n}, draw {draw_n}.")

    def _draw():
        if draw_n <= 0:
            return _finish(on_complete)
        return helpers.draw(ctx, draw_n, on_complete=on_complete)

    if discard_n <= 0 or not _cards_in(player, CurrentState.HAND):
        return _draw()
    return _dp._discard_for(ctx, discard_n, player, on_complete=_draw)


@register_reward_kind("peak")
def _peak(ctx, player, effect, on_complete=None):
    amount = int(effect.get("amount", 1) or 1)
    _banner(ctx, f"Journey: Peak {amount}.")
    if is_ai_controlled(ctx, player):
        _call_ai(_dp._ai_helpers().ai_peak, ctx, amount,
                 evaluator=_dp._evaluator(ctx), on_complete=on_complete)
        return True
    return helpers.peak(ctx, amount, on_complete=on_complete)


@register_reward_kind("illuminate")
def _illuminate(ctx, player, effect, on_complete=None):
    amount = int(effect.get("amount", 1) or 1)
    _banner(ctx, f"Journey: Illuminate {amount}.")
    if is_ai_controlled(ctx, player):
        _call_ai(_dp._ai_helpers().ai_illuminate, ctx, amount,
                 evaluator=_dp._evaluator(ctx), on_complete=on_complete)
        return True
    return helpers.illuminate(ctx, amount, on_complete=on_complete)


@register_reward_kind("pluck")
def _pluck(ctx, player, effect, on_complete=None):
    to_hand = int(effect.get("to_hand", 1) or 1)
    from_deck = int(effect.get("from_deck", 3) or 1)
    _banner(ctx, f"Journey: Pluck {to_hand} of {from_deck}.")
    if is_ai_controlled(ctx, player):
        _call_ai(_dp._ai_helpers().ai_pluck, ctx,
                 xNumToHand=to_hand, yNumPluckedFromDeck=from_deck,
                 evaluator=_dp._evaluator(ctx), on_complete=on_complete)
        return True
    return helpers.pluck(ctx, to_hand, from_deck, on_complete=on_complete)


@register_reward_kind("gather")
def _gather(ctx, player, effect, on_complete=None):
    look = int(effect.get("look", effect.get("amount", 4)) or 1)
    _banner(ctx, f"Journey: Gather {look}.")
    if is_ai_controlled(ctx, player):
        _call_ai(_dp._ai_helpers().ai_gather, ctx, look,
                 evaluator=_dp._evaluator(ctx), on_complete=on_complete)
        return True
    return helpers.gather(ctx, look, on_complete=on_complete)


@register_reward_kind("weave")
def _weave(ctx, player, effect, on_complete=None):
    """Weave N cards of one type from deck to hand.

    ``helpers.weave`` is fully automatic (random sample, no decision), so it needs
    no AI twin. It returns False and calls ``on_complete`` when nothing matches,
    so the fallback has to be decided *before* calling -- doing it afterwards
    would fire ``on_complete`` twice.
    """
    amount = int(effect.get("amount", 1) or 1)
    type_name = str(effect.get("card_type", "ITEM") or "ITEM").upper()
    card_type = getattr(CardType, type_name, None)
    _banner(ctx, f"Journey: Weave {amount} {type_name.title()}.")

    has_target = True
    deck = getattr(player, "deck", None)
    if card_type is not None and deck is not None:
        try:
            has_target = bool(
                deck.get_all_card_type_from_state(card_type, card_state=CurrentState.DECK)
            )
        except Exception:
            has_target = True

    if not has_target:
        _log(ctx, f"No {type_name.title()} left to Weave - drawing 1 instead.", player=player)
        return helpers.draw(ctx, 1, on_complete=on_complete)

    _log(ctx, f"{getattr(player, 'name', 'Player')} Weaved {amount} {type_name.title()}.", player=player)
    return helpers.weave(ctx, amount, [card_type], on_complete=on_complete)


# ---------------------------------------------------------------------------
#  Used-pile rewards
# ---------------------------------------------------------------------------

@register_reward_kind("flip_used")
def _flip_used(ctx, player, effect, on_complete=None):
    amount = int(effect.get("amount", 1) or 1)
    if not _cards_in(player, CurrentState.USED):
        _log(ctx, "Used pile is empty - nothing to Flip.", player=player)
        return helpers.draw(ctx, 1, on_complete=on_complete)
    _banner(ctx, f"Journey: Flip {amount} from the Used pile.")
    if is_ai_controlled(ctx, player):
        _call_ai(_dp._ai_helpers().ai_flip, ctx, amount, fromState="USED",
                 evaluator=_dp._evaluator(ctx), on_complete=on_complete)
        return True
    return helpers.flip(ctx, amount, "USED", on_complete=on_complete)


@register_reward_kind("used_to_hand")
def _used_to_hand(ctx, player, effect, on_complete=None):
    _banner(ctx, "Journey: Return a card from the Used pile.")
    if not _cards_in(player, CurrentState.USED):
        _log(ctx, "Used pile is empty - drawing 1 instead.", player=player)
        return helpers.draw(ctx, 1, on_complete=on_complete)
    return helpers.return_random_from_used_to_hand(ctx, player, on_complete=on_complete)


@register_reward_kind("recycle_used")
def _recycle_used(ctx, player, effect, on_complete=None):
    _banner(ctx, "Journey: Shuffle the Used pile back in.")
    return helpers.shuffle_in_used_pile(ctx, "self", on_complete=on_complete)


@register_reward_kind("recover_used")
def _recover_used(ctx, player, effect, on_complete=None):
    """Shuffle one random card from Used back into the deck.

    Implemented locally rather than through
    ``helpers.randomly_insert_x_to_y_deck_from_zone`` so the destination and the
    shuffle are explicit; the pile is already empty-checked by the eligibility
    filter, but the guard keeps headless runs safe.
    """
    count = int(effect.get("count", 1) or 1)
    _banner(ctx, "Journey: Recover a card from the Used pile.")
    used = _cards_in(player, CurrentState.USED)
    if not used:
        _log(ctx, "Used pile is empty - drawing 1 instead.", player=player)
        return helpers.draw(ctx, 1, on_complete=on_complete)

    import random

    chosen = random.sample(used, min(count, len(used)))
    deck = player.deck
    for card in chosen:
        card.current_state = CurrentState.DECK
        if card not in deck.cards:
            deck.cards.append(card)
    shuffle = getattr(deck, "shuffle", None)
    if callable(shuffle):
        shuffle()
    _log(ctx, f"{getattr(player, 'name', 'Player')} recovered {len(chosen)} card(s) from Used.", player=player)
    return _finish(on_complete)


@register_reward_kind("fresh_hand")
def _fresh_hand(ctx, player, effect, on_complete=None):
    _banner(ctx, "Journey: Fresh hand.")
    _log(ctx, f"{getattr(player, 'name', 'Player')} refreshed their hand.", player=player)
    return helpers.shuffle_hand_to_deck_draw_n_plus_1(ctx, on_complete=on_complete)


# ---------------------------------------------------------------------------
#  Entry point
# ---------------------------------------------------------------------------

def resolve_journey_reward(ctx, player, reward, on_complete=None):
    """Resolve a reward for ``player``.

    ``reward`` may be a reward id or the reward dict. Returns True when a handler
    ran. ``on_complete`` is always called exactly once.
    """
    if isinstance(reward, str):
        reward_id = reward
        effect = journey_loader.effect_of(reward_id)
        label = journey_loader.text_of_reward(reward_id) or reward_id
    elif isinstance(reward, dict):
        reward_id = reward.get("id")
        effect = reward.get("effect") or {}
        label = reward.get("text") or reward_id or "a reward"
    else:
        effect, reward_id, label = {}, None, "a reward"

    kind = (effect or {}).get("kind")
    handler = get_kind_handler(kind)
    if handler is None:
        print(f"[Journey] No resolver registered for reward effect kind {kind!r} - no-op.")
        _log(ctx, f"Journey reward {label!r} fizzled (unknown kind).", player=player)
        _finish(on_complete)
        return False

    debug(f"[Journey] Resolving reward {reward_id!r} ({kind}) for "
          f"{getattr(player, 'name', 'Player')}")
    return handler(ctx, player, effect or {}, on_complete)
