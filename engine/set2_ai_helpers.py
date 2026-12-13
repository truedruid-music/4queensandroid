"""SET2 AI heuristic helpers (spec: set2-effect-handlers-spec.md §7 Phase 7).

The AI dispatcher (ai_dispatcher.run_ai_card_logic) temporarily swaps named
helpers on ``game.effects.helpers`` with AI replacements while resolving an
OP-owned card. SET2 handlers call ``helpers.*`` directly (matching the SET1
pattern), so every SET2 helper that can open a modal needs an AI counterpart
registered in the dispatcher's ``ai_replacements`` map. This module provides
those counterparts plus the decision heuristics the SET2 mechanics need:

- **Spark thresholds** — always take a non-lossy Spark bonus branch.
- **Surge color** — reuse the mana-demand heuristic (same as choose_any_mana's
  built-in AI branch).
- **Girl credit vs. alternative (33)** — take girl credit when it enables a
  hand heroine, else the silence branch.
- **Tribal tutor targets (65/73)** — pick the first subtype match; prefer one
  whose color identity the hand needs, else top-most.
- **Pay-any-color (66)** — pay from the color with the largest surplus.
"""

from debug_log import debug
import random

from card import CurrentState, CardType


def _active_player(ctx):
    try:
        return ctx.get_active_player()
    except Exception:
        return None


def _hand_cards(player):
    if player is None or not hasattr(player, "deck"):
        return []
    return player.deck.get_cards_in_state(CurrentState.HAND)


def _mana_demand_color(ctx, player, options):
    """Pick the option color with the highest hand deficit (mirrors the
    choose_any_mana AI heuristic so Surge plays like the human heuristic)."""
    if player is None or not options:
        return options[0] if options else None
    mana_base = dict(getattr(player, "mana", {}))
    required = {c: 0 for c in options}
    for card in _hand_cards(player):
        mana_cost = getattr(card, "mana_cost", {}) or {}
        for color in options:
            try:
                need = int(mana_cost.get(color, 0))
            except Exception:
                need = 0
            if need > 0:
                required[color] += max(0, need - int(mana_base.get(color, 0)))
    zero_req = [c for c in required if int(mana_base.get(c, 0)) == 0 and required[c] > 0]
    if zero_req:
        return max(zero_req, key=lambda c: required[c])
    if any(required.values()):
        return max(options, key=lambda c: required[c])
    return min(options, key=lambda c: int(mana_base.get(c, 0)))


# ---------------------------------------------------------------------------
# Surge / choose-any-mana
# ---------------------------------------------------------------------------

def ai_choose_any_mana(ctx, pCard, amount, isTemp,
                       options=None, capacity=False, on_complete=None, **kwargs):
    """AI color picker for gain-X-any-color effects (incl. YELLOW)."""
    if not options:
        options = ["WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"]
    player = _active_player(ctx)
    chosen = _mana_demand_color(ctx, player, list(options))
    debug(f"[AI] SET2 choose_any_mana auto-choosing: {chosen}")
    if capacity:
        player.adjust_mana_capacity(chosen, int(amount))
    elif isTemp:
        player.add_temporary_mana_to_pool(chosen, int(amount))
    else:
        player.adjust_total_mana(chosen, int(amount))
    if on_complete:
        on_complete()
    return True


def ai_surge(ctx, amount, **kwargs):
    """AI Surge X: delegate to the AI color picker for temporary mana."""
    from game.effects import helpers
    on_complete = kwargs.get("on_complete")
    return ai_choose_any_mana(
        ctx, pCard=kwargs.get("pCard"), amount=int(amount), isTemp=True,
        options=["WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"],
        on_complete=on_complete,
    )


def ai_surge_x_spark(ctx, **kwargs):
    """AI Surge X = spark counter."""
    player = _active_player(ctx)
    x = int(getattr(player, "spark_counter", 0))
    return ai_surge(ctx, x, pCard=kwargs.get("pCard"), on_complete=kwargs.get("on_complete"))


# ---------------------------------------------------------------------------
# Top-X subtype tutor (65, 73)
# ---------------------------------------------------------------------------

def ai_look_top_x_reveal_subtype_to_hand(ctx, x, subtype, on_complete=None, **kwargs):
    """AI: reveal the first subtype match in the top X; add it to hand; rest to bottom."""
    slug = "".join(ch for ch in str(subtype or "").upper() if ch.isalnum())
    player = _active_player(ctx)
    if player is None:
        if on_complete:
            on_complete()
        return
    deck_cards = player.deck.get_cards_in_state(CurrentState.DECK)
    x = min(int(x), len(deck_cards))
    top_cards = deck_cards[:x]
    matches = [
        c for c in top_cards
        if "".join(ch for ch in str(getattr(c, "sub_type", "") or "").upper() if ch.isalnum()) == slug
    ]
    chosen = None
    if matches:
        # Prefer a match that helps the hand's weakest color; else first match.
        hand_needs = _mana_demand_color(ctx, player, ["WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"])
        scored = sorted(
            matches,
            key=lambda c: (
                0 if (getattr(c, "mana_cost", {}) or {}).get(hand_needs, 0) > 0 else 1,
            ),
        )
        chosen = scored[0]
        chosen.current_state = CurrentState.HAND
        ctx.notify_card_draw(chosen)
        debug(f"[AI] SET2 top-X tutor: revealed {chosen.name} to hand.")
    leftovers = [c for c in top_cards if c is not chosen]
    player.deck.add_cards_to_bottom(leftovers)
    if on_complete:
        on_complete()
    return


# ---------------------------------------------------------------------------
# Pay mana of any color (66 SOT)
# ---------------------------------------------------------------------------

def ai_pay_mana_of_any_color(ctx, amount, on_complete=None, **kwargs):
    """AI: pay from the color with the largest surplus pool."""
    player = _active_player(ctx)
    if player is None:
        if on_complete:
            on_complete()
        return
    affordable = [
        c for c in ("WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW")
        if player.mana_pool.get(c, 0) >= int(amount)
    ]
    if not affordable:
        if on_complete:
            on_complete()
        return
    chosen = max(affordable, key=lambda c: int(player.mana_pool.get(c, 0)))
    player.spend_mana(chosen, int(amount))
    debug(f"[AI] SET2 pay_any_color: paid {amount} {chosen}.")
    if on_complete:
        on_complete()
    return


# ---------------------------------------------------------------------------
# Girl credit vs. alternative (33)
# ---------------------------------------------------------------------------

def ai_vote_choose(ctx, card, on_complete=None):
    """AI decision for Vote for your Favorite (33): take the girl credit branch
    when it enables a hand heroine; else silence an Event."""
    from game.effects import helpers
    player = _active_player(ctx)
    credit = int(getattr(player, "temporary_girl_credit", 0))
    heroines = player.get_heroines_on_field() if player is not None else 0
    hand = _hand_cards(player)
    enables = any(
        getattr(c, "girl_cost", 0) > 0 and (heroines + credit) < int(getattr(c, "girl_cost", 0))
        for c in hand
    )
    if enables or credit + heroines < 4:
        helpers.add_temporary_girl_credit(ctx, player, 1)
        if on_complete:
            on_complete()
        return
    helpers.silence(ctx, xNum=1, cardTypes=["EVENT"], duration=6, mayDecision=False,
                    on_complete=on_complete)


# ---------------------------------------------------------------------------
# Illuminate (used by SET2 cards 2, 9, 32)
# ---------------------------------------------------------------------------

def ai_illuminate(ctx, xNum, on_complete=None, **kwargs):
    """AI Illuminate: keep top X in current order (no reorder modal)."""
    player = _active_player(ctx)
    if player is None:
        if on_complete:
            on_complete()
        return
    debug(f"[AI] SET2 Illuminate {xNum}: keeping top-of-deck order.")
    if on_complete:
        on_complete()
    return


# ---------------------------------------------------------------------------
# SET2 trio-action AI counterparts (cards 40-59)
# ---------------------------------------------------------------------------

def _card_power(card):
    """Power (p) parsed from a card's <logic> tag (e.g. 'p=8;d=0;')."""
    import re
    logic = str(getattr(card, "logic", None) or "")
    m = re.search(r"p\s*=\s*(\d+)", logic)
    return int(m.group(1)) if m else 0


def ai_flip_from_used_to_position(ctx, position, on_complete=None, **kwargs):
    """AI Flip-from-Used-to-Nth-from-top (40, 53): flip the highest-power card
    in the AI's USED pile to *position* from the top of its deck."""
    from game.effects import helpers
    player = _active_player(ctx)
    if player is None:
        if on_complete:
            on_complete()
        return
    used = player.deck.get_cards_in_state(CurrentState.USED)
    if not used:
        if on_complete:
            on_complete()
        return
    chosen = max(used, key=_card_power)
    helpers.flip_card_to_position(ctx, chosen, int(position), on_complete=on_complete)
    return


def ai_reduce_mana_capacity_choice(ctx, player=None, on_complete=None, **kwargs):
    """AI reduce-Mana-Capacity-by-1 (59): reduce the color with the largest
    capacity (least damaging to the AI's curve)."""
    if player is None:
        player = _active_player(ctx)
    if player is None:
        if on_complete:
            on_complete()
        return
    colors = ["WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"]
    chosen = max(colors, key=lambda c: int(getattr(player, "mana", {}).get(c, 0)))
    player.adjust_mana_capacity(chosen, -1)
    debug(f"[AI] SET2 reduce capacity: {getattr(player, 'name', '?')} -1 {chosen}.")
    if on_complete:
        on_complete()
    return


def ai_discard_exactly_n_items(ctx, player=None, n=3, on_complete=None, **kwargs):
    """AI discard-exactly-n-Items (59): discard the first n ITEM cards from the
    target player's Hand (fizzles when they hold fewer than n Items)."""
    if player is None:
        player = _active_player(ctx)
    if player is None:
        if on_complete:
            on_complete()
        return
    items = [c for c in player.deck.get_cards_in_state(CurrentState.HAND) if c.card_type == CardType.ITEM]
    if len(items) < int(n):
        debug(f"[AI] SET2 discard_exactly_n_items: only {len(items)} Items in hand (need {n}).")
        if on_complete:
            on_complete()
        return
    for card in items[:int(n)]:
        card.current_state = CurrentState.USED
    debug(f"[AI] SET2 discard_exactly_n_items: discarded {int(n)} Items.")
    if on_complete:
        on_complete()
    return


def ai_solstice_caster_choice(ctx, card, has_3_items, on_complete=None, **kwargs):
    """AI decision for Solstice Voyage (59) caster step: prefer flipping the
    dreamed Hired-Hand Heroine (reduce capacity) when the heroine's value is
    high, else put it in Hand by discarding 3 Items; otherwise pass to the
    opponent. Returns "REDUCE", "DISCARD", or "PASS" via on_complete."""
    from game.effects import helpers
    player = _active_player(ctx)
    if player is None:
        if on_complete:
            on_complete("PASS")
        return
    deck_cards = player.deck.get_cards_in_state(CurrentState.DECK)
    # Value the top card we'd flip: power + toughness of the dreamed heroine is
    # unknown, so value the play by board state — reduce capacity only when the
    # AI has a capacity surplus (>= 2 in some color).
    surplus = any(int(getattr(player, "mana", {}).get(c, 0)) >= 2 for c in ("WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"))
    if surplus:
        choice = "REDUCE"
    elif has_3_items:
        choice = "DISCARD"
    else:
        choice = "PASS"
    debug(f"[AI] SET2 Solstice caster choice: {choice}")
    if on_complete:
        on_complete(choice)
    return


def ai_solstice_opponent_choice(ctx, opponent, has_3_items, on_complete=None, **kwargs):
    """AI decision for Solstice Voyage (59) when the caster passes: the
    OPPONENT gets the same two options. The AI (as opponent) takes the flip
    option when it has a capacity surplus, else discards 3 Items if able,
    else declines. Returns "REDUCE", "DISCARD", or "PASS"."""
    if opponent is None:
        if on_complete:
            on_complete("PASS")
        return
    surplus = any(int(getattr(opponent, "mana", {}).get(c, 0)) >= 2 for c in ("WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"))
    if surplus:
        choice = "REDUCE"
    elif has_3_items:
        choice = "DISCARD"
    else:
        choice = "PASS"
    debug(f"[AI] SET2 Solstice opponent choice: {choice}")
    if on_complete:
        on_complete(choice)
    return
