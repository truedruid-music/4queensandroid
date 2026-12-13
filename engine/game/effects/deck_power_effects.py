"""Deck Power effect resolvers (deck-powers-spec.md §5-6).

A Deck Power is a deck-attached activated ability. It is NOT a card: it never sits
in a zone, never fires on-play effects, and can be used with an empty hand.

This module owns the per-power behaviour. The activation gate, the mana payment,
the once-per-round latch, the banner and the log entry all live in
``ingame_context.use_deck_power``; everything here assumes those have already run.

Handlers are registered per ``effect.kind`` from ``deck_powers.json`` and invoked
as ``handler(ctx, player, opponent, effect, on_complete)``. Because the activation
gate requires the acting player to *be* ``ctx.get_active_player()``, the established
``helpers.*`` calls (which all resolve ``ctx.get_active_player()``) target the right
seat without any temporary "pretend I'm active" juggling -- but the seat is not
always human: a keyword power the bot activates must resolve through the AI
helpers, or its modal opens in the human's UI (see ``_is_ai_controlled``).

An unknown ``kind`` logs and no-ops rather than raising, so adding a 10th power to
the JSON can never crash an existing match.

Choices are routed by *controller*, not by who is active (spec §6.1a): a power the
bot activates must not open prompts in the human's UI, while a power that makes the
human choose (Scrounger's second discard) must still prompt them. See
``_is_ai_controlled`` and the helpers below it.
"""
from debug_log import debug
from card import CardType, CurrentState

from game.effects import helpers

# kind -> handler(ctx, player, opponent, effect, on_complete)
_KIND_REGISTRY = {}


def register_deck_power_kind(kind):
    """Register the resolver for one ``effect.kind`` value."""
    def decorator(fn):
        _KIND_REGISTRY[kind] = fn
        return fn
    return decorator


def get_kind_handler(kind):
    return _KIND_REGISTRY.get(kind)


def registered_kinds():
    return sorted(_KIND_REGISTRY.keys())


def resolve_deck_power(ctx, player, opponent, effect, on_complete=None):
    """Run a Deck Power's effect. Returns True if a handler was found."""
    kind = (effect or {}).get("kind")
    handler = get_kind_handler(kind)
    if handler is None:
        print(f"[DeckPower] No resolver registered for effect kind {kind!r} - no-op.")

        def _noop():
            if on_complete:
                on_complete()
        _noop()
        return False
    return handler(ctx, player, opponent, effect or {}, on_complete)


# ---------------------------------------------------------------------------
#  Small shared utilities
# ---------------------------------------------------------------------------

def _cards_in(player, state):
    try:
        return list(player.deck.get_cards_in_state(state))
    except Exception:
        return []


def _deck_size(player):
    return len(_cards_in(player, CurrentState.DECK))


def _hand_size(player):
    return len(_cards_in(player, CurrentState.HAND))


def _finish(on_complete, result=True):
    if on_complete:
        on_complete()
    return result


def _log(ctx, message, player=None, phase=None):
    """Best-effort game-log entry; never fatal."""
    try:
        ctx.log_game_event(
            message,
            actor=getattr(player, "name", None),
            phase=(phase or getattr(getattr(ctx, "CurrentGameState", None), "name", None)),
        )
    except Exception:
        pass


def _banner(ctx, text, color=None):
    """Log-only: the single on-screen banner for a Deck Power is the engine's.

    Every activation already fires ``on_deck_power_used``, which draws one
    "Deck Power: <name>" banner. Echoing the resolver's description as a second
    full-screen banner made one activation look like it was announced twice, so
    the description goes to the game log instead.
    """
    logger = getattr(ctx, "log_game_event", None)
    if callable(logger):
        try:
            logger(text, phase="DECK_POWER")
            return
        except TypeError:
            try:
                logger(text)
                return
            except Exception:
                pass
        except Exception:
            pass
    debug(f"[DeckPower] {text}")


def _card_ref(ctx, card):
    """Card name for log lines, reusing the shared formatter when present."""
    formatter = getattr(helpers, "_log_cards", None)
    if callable(formatter):
        try:
            return formatter(ctx, [card])
        except Exception:
            pass
    return getattr(card, "name", "a card")


def _move_to_used(ctx, player, card):
    """Send a card to its owner's USED pile (sacrifice / discard destination)."""
    card.current_state = CurrentState.USED
    cleanup = getattr(ctx, "silence_cleanup", None)
    if callable(cleanup):
        try:
            cleanup()
        except Exception:
            pass


# ---------------------------------------------------------------------------
#  Controller routing (spec §6.1a)
#
#  A Deck Power can be activated by the AI, and several of them make a player
#  *choose* something. The chooser is not always the activator: Scrounger makes
#  every player discard 1, so the non-activator chooses as well. Routing each
#  choice to whoever controls the choosing seat is what keeps the bot from
#  opening its own prompts in the human's UI — and, for a discard, from handing
#  the player a list of the bot's hand.
# ---------------------------------------------------------------------------

def _is_ai_controlled(ctx, player):
    """Whether ``player`` is run by the bot in this match.

    Mirrors the opponent-choice routing the SET2 handlers use: sim mode is
    AI-vs-AI, and in ``ai`` mode the OP seat is the bot. Multiplayer and
    ``human`` modes have no bot, so every seat answers for itself.

    Deliberately does *not* consult ``ctx.ai_activating``: that flag says who is
    acting, and in Scrounger the non-activator also chooses, so checking it
    would silently auto-resolve the human's discard.
    """
    mode = getattr(ctx, "game_mode", "human")
    if mode == "sim":
        return True
    if mode != "ai":
        return False
    return getattr(player, "name", "") == "OP"


def _ai_helpers():
    """``ai_effects_helpers``, imported lazily.

    That module runs ``from ingame_context import *`` at module scope, and this
    one is reached through ``game.effects`` (which ``ingame_context`` imports),
    so a module-level import here would close the cycle during startup.
    """
    import ai_effects_helpers

    return ai_effects_helpers


def _set2_ai_helpers():
    """``set2_ai_helpers``, imported lazily (same cycle guard as above)."""
    import set2_ai_helpers

    return set2_ai_helpers


def _evaluator(ctx):
    """The card-value ranker the AI dispatcher uses, when there is one."""
    return getattr(getattr(ctx, "ai_opponent", None), "evaluator", None)


def _discard_for(ctx, count, player, on_complete):
    """Discard ``count`` cards from ``player``, chosen by whoever controls them."""
    if _is_ai_controlled(ctx, player):
        return _ai_helpers().ai_discard(
            ctx,
            count,
            whichPlayer=player,
            evaluator=_evaluator(ctx),
            on_complete=on_complete,
        )
    return helpers.discard(ctx, count, whichPlayer=player, on_complete=on_complete)


def _choose_cards(ctx, chooser, card_list, num_cards, purpose, title,
                  on_pick, on_dismiss=None):
    """``chooser`` picks ``num_cards`` from ``card_list``.

    The AI picks programmatically; a human gets the normal modal, which MP
    routes to ``chooser``'s seat. ``purpose`` is the AI's ranking hint —
    ``"take"`` grabs the highest-value card, ``"discard_self"`` the lowest.
    """
    if _is_ai_controlled(ctx, chooser):
        _ai_helpers().ai_choose_card_from_list(
            ctx,
            card_list,
            purpose=purpose,
            xNum=num_cards,
            evaluator=_evaluator(ctx),
            on_complete=on_pick,
        )
        return True

    ctx.modals.pick_x_cards_from_card_list_modal(
        num_cards=num_cards,
        card_list=card_list,
        callback=on_pick,
        dismissal_callback=on_dismiss,
        title=title,
        target_player=chooser,
    )
    return True


# ---------------------------------------------------------------------------
#  Scrounger - "4 of any Mana: Each player draws 1 and discards 1."
#  Sequential, activator first (spec §6.1).
# ---------------------------------------------------------------------------

@register_deck_power_kind("scrounge")
def _scrounge(ctx, player, opponent, effect, on_complete=None):
    draw_n = int(effect.get("draw", 1) or 0)
    discard_n = int(effect.get("discard", 1) or 0)

    def _opponent_discards():
        if discard_n <= 0 or not _cards_in(opponent, CurrentState.HAND):
            _log(ctx, f"{getattr(opponent, 'name', 'Opponent')} discards nothing (empty hand).",
                 player=opponent)
            return _finish(on_complete)
        _log(ctx, f"{getattr(opponent, 'name', 'Opponent')} discards {discard_n}.", player=opponent)
        return _discard_for(ctx, discard_n, opponent, on_complete=on_complete)

    def _activator_discards():
        if discard_n <= 0 or not _cards_in(player, CurrentState.HAND):
            _log(ctx, f"{getattr(player, 'name', 'Player')} discards nothing (empty hand).",
                 player=player)
            return _opponent_discards()
        _log(ctx, f"{getattr(player, 'name', 'Player')} discards {discard_n}.", player=player)
        return _discard_for(ctx, discard_n, player, on_complete=_opponent_discards)

    def _opponent_draws():
        if draw_n <= 0 or _deck_size(opponent) == 0:
            _log(ctx, f"{getattr(opponent, 'name', 'Opponent')} cannot draw (empty deck).",
                 player=opponent)
            return _activator_discards()
        # op_draw=True targets the non-active player without touching priority.
        return helpers.draw(ctx, draw_n, op_draw=True, on_complete=_activator_discards)

    def _activator_draws():
        if draw_n <= 0 or _deck_size(player) == 0:
            _log(ctx, f"{getattr(player, 'name', 'Player')} cannot draw (empty deck).",
                 player=player)
            return _opponent_draws()
        return helpers.draw(ctx, draw_n, on_complete=_opponent_draws)

    _banner(ctx, "Scrounger: each player draws 1 and discards 1.")
    return _activator_draws()


# ---------------------------------------------------------------------------
#  Keyword parity powers - Surge / Dream / Peak / Gather.
#  These ARE the keyword: existing "when you Surge/Dream/Peak/Gather" card
#  effects fire exactly as they would off a card (spec §2 #7).
# ---------------------------------------------------------------------------

@register_deck_power_kind("surge")
def _surge(ctx, player, opponent, effect, on_complete=None):
    amount = int(effect.get("amount", 1) or 0)
    _banner(ctx, f"Builder: Surge {amount}.")
    if _is_ai_controlled(ctx, player):
        return _set2_ai_helpers().ai_surge(ctx, amount, on_complete=on_complete)
    return helpers.surge(ctx, amount, on_complete=on_complete)


@register_deck_power_kind("dream")
def _dream(ctx, player, opponent, effect, on_complete=None):
    amount = int(effect.get("amount", 1) or 0)
    _banner(ctx, f"Dreamer: Dream {amount}.")
    return helpers.dream(ctx, amount, on_complete=on_complete)


@register_deck_power_kind("peak")
def _peak(ctx, player, opponent, effect, on_complete=None):
    amount = int(effect.get("amount", 1) or 0)
    _banner(ctx, f"Planner: Peak {amount}.")
    if _is_ai_controlled(ctx, player):
        # ai_peak answers for the bot and returns None; report the activation
        # as accepted so the AI turn loop keeps going (see card_game).
        _ai_helpers().ai_peak(
            ctx, amount, evaluator=_evaluator(ctx), on_complete=on_complete,
        )
        return True
    return helpers.peak(ctx, amount, on_complete=on_complete)


@register_deck_power_kind("gather")
def _gather(ctx, player, opponent, effect, on_complete=None):
    amount = int(effect.get("amount", 2) or 0)
    _banner(ctx, f"Gatherer: Gather {amount}.")
    if _is_ai_controlled(ctx, player):
        # ai_gather answers for the bot and returns None; report the activation
        # as accepted so the AI turn loop keeps going (see card_game).
        _ai_helpers().ai_gather(
            ctx, amount, evaluator=_evaluator(ctx), on_complete=on_complete,
        )
        return True
    return helpers.gather(ctx, amount, on_complete=on_complete)


# ---------------------------------------------------------------------------
#  Cleaner - "4 Blue Mana: Shuffle in a card from a USED pile to its owner's deck."
#  Either pile, either owner (spec §6.6). With both piles empty the cost is
#  still spent and the activation consumes its once-per-round use.
# ---------------------------------------------------------------------------

@register_deck_power_kind("recycle_used")
def _recycle_used(ctx, player, opponent, effect, on_complete=None):
    count = int(effect.get("count", 1) or 1)

    pools = []
    for owner in (player, opponent):
        for card in _cards_in(owner, CurrentState.USED):
            pools.append((owner, card))

    _banner(ctx, "Cleaner: recycle a card from a USED pile.")

    if not pools:
        _log(ctx, "Cleaner fizzled - no cards in any USED pile.", player=player)
        return _finish(on_complete)

    def _after_pick(selected):
        cards = selected if isinstance(selected, list) else [selected]
        cards = [c for c in cards if c is not None]
        for card in cards:
            owner = getattr(card, "owner", None) or player
            card.current_state = CurrentState.DECK
            deck = getattr(owner, "deck", None)
            if deck is None:
                continue
            if card not in deck.cards:
                deck.cards.append(card)
            shuffle = getattr(deck, "shuffle", None)
            if callable(shuffle):
                shuffle()
            _log(
                ctx,
                f"Cleaner shuffled {_card_ref(ctx, card)} into "
                f"{getattr(owner, 'name', 'its owner')}'s deck.",
                player=player,
            )
        _finish(on_complete)

    def _on_dismiss():
        # Cannot happen with mayDecision=False, but never leave the chain hung.
        _finish(on_complete)

    # "take": the AI recycles the highest-value card available in either pile.
    return _choose_cards(
        ctx,
        chooser=player,
        card_list=[card for _owner, card in pools],
        num_cards=count,
        purpose="take",
        title="Recycle a card from a USED pile",
        on_pick=_after_pick,
        on_dismiss=_on_dismiss,
    )


# ---------------------------------------------------------------------------
#  Scrapper - "5 of any Mana: Sacrifice a Charm, Draw a Card."
#  Gated on controlling a Charm (spec §6.7); the gate lives in the caller.
# ---------------------------------------------------------------------------

@register_deck_power_kind("sacrifice_and_draw")
def _sacrifice_and_draw(ctx, player, opponent, effect, on_complete=None):
    draw_n = int(effect.get("draw", 1) or 0)
    sacrifice_n = int(effect.get("sacrifice", 1) or 1)

    charms = [c for c in _cards_in(player, CurrentState.FIELD) if c.card_type == CardType.CHARM]
    _banner(ctx, "Scrapper: sacrifice a Charm and draw a card.")

    if not charms:
        # Guard only: the activation gate disables this power without a Charm.
        _log(ctx, "Scrapper fizzled - no Charm to sacrifice.", player=player)
        if draw_n > 0:
            return helpers.draw(ctx, draw_n, on_complete=on_complete)
        return _finish(on_complete)

    def _after_sacrifice(selected):
        cards = selected if isinstance(selected, list) else [selected]
        cards = [c for c in cards if c is not None][:sacrifice_n]
        for card in cards:
            _move_to_used(ctx, player, card)
            _log(ctx, f"Scrapper sacrificed {_card_ref(ctx, card)}.", player=player)
        if draw_n > 0:
            return helpers.draw(ctx, draw_n, on_complete=on_complete)
        return _finish(on_complete)

    def _on_dismiss():
        _finish(on_complete)

    # "discard_self": the AI gives up its *least* valuable Charm — the ranking
    # helper already skips Heroines, and Charms are never Heroines anyway.
    return _choose_cards(
        ctx,
        chooser=player,
        card_list=charms,
        num_cards=min(sacrifice_n, len(charms)),
        purpose="discard_self",
        title="Sacrifice a Charm",
        on_pick=_after_sacrifice,
        on_dismiss=_on_dismiss,
    )


# ---------------------------------------------------------------------------
#  Sprinter - "2 Yellow Mana: Increase your Spark Counter by 1 this turn."
# ---------------------------------------------------------------------------

@register_deck_power_kind("spark")
def _spark(ctx, player, opponent, effect, on_complete=None):
    amount = int(effect.get("amount", 1) or 0)
    if amount:
        try:
            player.spark_counter = int(getattr(player, "spark_counter", 0) or 0) + amount
        except Exception:
            pass
    _banner(ctx, f"Sprinter: Spark +{amount} this turn.")
    _log(
        ctx,
        f"Sprinter raised {getattr(player, 'name', 'Player')}'s Spark Counter by {amount} "
        f"(now {getattr(player, 'spark_counter', 0)}).",
        player=player,
    )
    return _finish(on_complete)


# ---------------------------------------------------------------------------
#  Chanter - "3 Pink Mana: Silence a Charm until your next turn."
#  duration=2 is the established "until the Start of your next turn" token
#  (card 96, Keep the Order). Either player's Charm is a legal target.
# ---------------------------------------------------------------------------

@register_deck_power_kind("silence_charm")
def _silence_charm(ctx, player, opponent, effect, on_complete=None):
    targets = int(effect.get("targets", 1) or 1)
    duration = int(effect.get("duration", 2) or 2)
    _banner(ctx, "Chanter: silence a Charm until your next turn.")

    if not _silence_targets(ctx):
        _log(ctx, "Chanter fizzled - no Charm to silence.", player=player)
        return _finish(on_complete)

    if _is_ai_controlled(ctx, player):
        return _ai_helpers().ai_silence(
            ctx,
            xNum=targets,
            cardTypes=["CHARM"],
            duration=duration,
            mayDecision=False,
            # helpers.silence() gathers candidates from *both* fields, so "both"
            # keeps the AI's candidate set identical to the human's.
            whichPlayer="both",
            evaluator=_evaluator(ctx),
            on_complete=on_complete,
        )

    return helpers.silence(
        ctx,
        xNum=targets,
        cardTypes=["CHARM"],
        duration=duration,
        mayDecision=False,
        on_complete=on_complete,
    )


def _silence_targets(ctx):
    """Charms currently on either player's FIELD."""
    out = []
    for wanted in (getattr(ctx, "current_player", None), getattr(ctx, "opposing_player", None)):
        if wanted is None:
            continue
        for card in _cards_in(wanted, CurrentState.FIELD):
            if card.card_type == CardType.CHARM:
                out.append(card)
    return out


# ---------------------------------------------------------------------------
#  Boss powers (ai_only) -- boss-deck-powers-spec.md §4
#
#  These belong to regional boss opponents only. They still run through the same
#  activation gate and mana payment as every other power; nothing here assumes
#  the activator is the human. Every choice is made by the *boss*, so each
#  resolver routes its pick through _choose_cards / its own AI helper and never
#  opens a prompt in the player's UI.
# ---------------------------------------------------------------------------

def _notify_hand(ctx, player, card):
    """Best-effort "card added to hand" notification (helpers may vary)."""
    try:
        player.add_card_to_hand(card)
    except Exception:
        card.current_state = CurrentState.HAND
    try:
        ctx.notify_card_draw(card)
    except Exception:
        pass


def _pick_best(ctx, cards, count):
    """The boss's pick: highest-value cards first, registry order as a tie-break."""
    evaluator = _evaluator(ctx)
    if evaluator is not None:
        try:
            ranked = sorted(
                cards,
                key=lambda c: evaluator.get_card_value(c.card_number),
                reverse=True,
            )
            return ranked[:count]
        except Exception:
            pass
    return list(cards)[:count]


@register_deck_power_kind("boss_dream_recall")
def _boss_dream_recall(ctx, player, opponent, effect, on_complete=None):
    """Sable Bloom -- "Dream 2, return 1 random Dreamed card to hand."

    The recall pool is every Dreamed card in his own USED pile, not only the
    clones this activation just made: the power compounds the longer he lives.
    """
    import random

    amount = int(effect.get("amount", 2) or 0)
    return_n = int(effect.get("return", 1) or 0)

    def _recall():
        dreamed = [
            c for c in _cards_in(player, CurrentState.USED)
            if getattr(c, "is_dream_created", False)
        ]
        if return_n <= 0 or not dreamed:
            _log(ctx, "Sable Bloom found no Dreamed card to return.", player=player)
            return _finish(on_complete)

        picks = random.sample(dreamed, min(return_n, len(dreamed)))
        for card in picks:
            player.deck.move_cards_to_state(card, CurrentState.HAND)
            _log(ctx, f"Sable Bloom returned {_card_ref(ctx, card)} to hand.", player=player)
        return _finish(on_complete)

    _banner(ctx, f"Sable Bloom: Dream {amount}, return a Dreamed card.")
    if amount <= 0:
        return _recall()
    return helpers.dream(ctx, amount, on_complete=_recall)


@register_deck_power_kind("boss_hand_tuck")
def _boss_hand_tuck(ctx, player, opponent, effect, on_complete=None):
    """Archive Seal -- look at the player's hand, tuck one non-Heroine."""
    count = int(effect.get("count", 1) or 1)
    excluded = {str(t).upper() for t in (effect.get("exclude") or [])}

    candidates = [
        c for c in _cards_in(opponent, CurrentState.HAND)
        if getattr(getattr(c, "card_type", None), "name", "").upper() not in excluded
    ]
    _banner(ctx, "Archive Seal: tuck a card from the player's hand.")

    if not candidates:
        _log(ctx, "Archive Seal found no legal card in hand.", player=player)
        return _finish(on_complete)

    def _after_pick(selected):
        cards = selected if isinstance(selected, list) else [selected]
        for card in [c for c in cards if c is not None][:count]:
            deck = getattr(getattr(card, "owner", None), "deck", None) or opponent.deck
            deck.add_cards_to_bottom([card])
            _log(
                ctx,
                f"Archive Seal tucked {_card_ref(ctx, card)} to the bottom of "
                f"{getattr(card.owner, 'name', 'their')}'s deck.",
                player=player,
            )
        return _finish(on_complete)

    # "discard_self": the boss takes the player's least valuable legal card.
    return _choose_cards(
        ctx,
        chooser=player,
        card_list=candidates,
        num_cards=min(count, len(candidates)),
        purpose="discard_self",
        title="Tuck a card from your hand",
        on_pick=_after_pick,
        on_dismiss=lambda: _finish(on_complete),
    )


@register_deck_power_kind("boss_bounce_charm")
def _boss_bounce_charm(ctx, player, opponent, effect, on_complete=None):
    """Threadbind -- bounce one of the player's Charms, then the boss draws."""
    count = int(effect.get("count", 1) or 1)
    draw_n = int(effect.get("draw", 1) or 0)

    charms = [c for c in _cards_in(opponent, CurrentState.FIELD) if c.card_type == CardType.CHARM]
    _banner(ctx, "Threadbind: return a Charm to hand.")

    def _draw():
        if draw_n <= 0 or _deck_size(player) == 0:
            return _finish(on_complete)
        return helpers.draw(ctx, draw_n, on_complete=on_complete)

    if not charms:
        # Mirrors Scrounger's empty-hand rule: the draw still happens.
        _log(ctx, "Threadbind found no Charm to return.", player=player)
        return _draw()

    def _after_pick(selected):
        cards = selected if isinstance(selected, list) else [selected]
        for card in [c for c in cards if c is not None][:count]:
            card.current_state = CurrentState.HAND
            _log(ctx, f"Threadbind returned {_card_ref(ctx, card)} to hand.", player=player)
            try:
                ctx.notify_card_draw(card)
            except Exception:
                pass
        return _draw()

    # "take": the boss takes away the player's most valuable Charm.
    return _choose_cards(
        ctx,
        chooser=player,
        card_list=charms,
        num_cards=min(count, len(charms)),
        purpose="take",
        title="Return a Charm to hand",
        on_pick=_after_pick,
        on_dismiss=_draw,
    )


@register_deck_power_kind("boss_silence_charms")
def _boss_silence_charms(ctx, player, opponent, effect, on_complete=None):
    """Frostbite -- silence every Charm the player controls (no modal).

    helpers.silence() is modal and capped at xNum, so this applies the same
    mutations directly: is_silenced / silence_timer / ctx.silenced_cards.
    """
    duration = int(effect.get("duration", 2) or 2)
    charms = [c for c in _cards_in(opponent, CurrentState.FIELD) if c.card_type == CardType.CHARM]
    _banner(ctx, f"Frostbite: silence {len(charms)} Charm(s).")

    if not charms:
        _log(ctx, "Frostbite found no Charm to silence.", player=player)
        return _finish(on_complete)

    silenced = getattr(ctx, "silenced_cards", None)
    if silenced is None:
        silenced = ctx.silenced_cards = []

    for card in charms:
        card.is_silenced = True
        card.silence_timer = duration
        try:
            card.silence_originator = None
        except Exception:
            pass
        if card not in silenced:
            silenced.append(card)
        _log(ctx, f"Frostbite silenced {_card_ref(ctx, card)} for {duration}.", player=player)

    try:
        ctx.notification_manager.show("center", card_list=charms, message="Charms Silenced:")
    except Exception:
        pass
    return _finish(on_complete)


@register_deck_power_kind("boss_tutor_heroine")
def _boss_tutor_heroine(ctx, player, opponent, effect, on_complete=None):
    """Coronation -- search his deck for a Heroine, into hand, then shuffle.

    No modal: the boss picks its own best Heroine, so the player never sees the
    deck and the activation resolves in one step.
    """
    count = int(effect.get("count", 1) or 1)
    heroines = [c for c in _cards_in(player, CurrentState.DECK) if c.card_type == CardType.HEROINE]
    _banner(ctx, "Coronation: search for a Heroine.")

    if not heroines:
        _log(ctx, "Coronation fizzled - no Heroine left in the deck.", player=player)
        return _finish(on_complete)

    for card in _pick_best(ctx, heroines, min(count, len(heroines))):
        _notify_hand(ctx, player, card)
        _log(ctx, f"Coronation added {_card_ref(ctx, card)} to hand.", player=player)

    try:
        player.deck.shuffle()
    except Exception:
        pass
    return _finish(on_complete)


@register_deck_power_kind("boss_copy_last_card")
def _boss_copy_last_card(ctx, player, opponent, effect, on_complete=None):
    """Encore -- repeat the last card the boss played this turn.

    The engine records the played card object on the context (`_last_play_card`,
    reset on every turn flip), and only Action/Item/Event cards end up in the
    USED pile, so a repeat can never re-enter a Heroine. `max_effects` guards
    against the repeat chaining into another Encore.
    """
    max_effects = int(effect.get("max_effects", 1) or 1)
    last = getattr(ctx, "_last_play_card", None)
    _banner(ctx, "Encore: repeat his last card this turn.")

    if last is None or getattr(last, "owner", None) is not player:
        _log(ctx, "Encore fizzled - no card played this turn.", player=player)
        return _finish(on_complete)
    if getattr(last, "current_state", None) != CurrentState.USED:
        _log(ctx, f"Encore fizzled - {_card_ref(ctx, last)} is no longer in the USED pile.",
             player=player)
        return _finish(on_complete)

    depth = int(getattr(ctx, "_boss_encore_depth", 0) or 0)
    if depth >= max_effects:
        _log(ctx, "Encore fizzled - it cannot repeat itself.", player=player)
        return _finish(on_complete)

    ctx._boss_encore_depth = depth + 1

    def _done(*_args, **_kwargs):
        ctx._boss_encore_depth = depth
        _log(ctx, f"Encore repeated {_card_ref(ctx, last)}.", player=player)
        return _finish(on_complete)

    try:
        from game.effects import dispatcher
        dispatcher.process_card_logic(card=last, ctx=ctx, on_complete=_done)
    except Exception as exc:
        debug(f"[DeckPower] Encore failed to repeat {getattr(last, 'name', '?')}: {exc}")
        ctx._boss_encore_depth = depth
        return _finish(on_complete)
    return True
