"""
deck_wizard_logic.py — Kivy-free state machine, hard gates, and recommendation
scoring for the New Deck Wizard (see new-deck-wizard-spec.md).

The wizard walks a player from an empty deck to a valid 40-card multiplayer
deck:

    Step 0     Pre-pick (colour OR archetype)
    Steps 1-4  Four Heroines, one per step (unique; total printed cost >= 13)
    Step 5     Items -> exactly 16
    Steps 6..  Tag rounds (5 nominal, loop until the deck reaches 40)
    Step FIN   Name + Deck Power + summary + rules checklist -> Save

This module has **zero Kivy imports** so ``test_new_deck_wizard.py`` can run
headless. The modal in ``game/ui/screens/new_deck_wizard.py`` is a thin view
over a :class:`DeckWizard` instance.

The wizard owns no deck class: it works with any object exposing a ``cards``
list plus an ``add_card(card)`` method (``CollectionDeck`` does; tests pass a
tiny stand-in). Cards are added as clones so template quantities are never
mutated.
"""

import copy

import card_tags


# ---------------------------------------------------------------------------
# Tunables / rules (mirror deck_validator rule 2-4 + spec decisions)
# ---------------------------------------------------------------------------

DECK_SIZE_TARGET = 40        # deck size the wizard builds toward
ITEMS_TARGET = 16            # D13/D17: exactly 16 Items
HEROINE_SLOTS = 4            # exactly 4 unique Heroines
HEROINE_MIN_TOTAL_COST = 13  # combined printed cost (girl mana excluded)
MAX_COPIES = 4               # non-Heroine copy cap per (set, number)
NOMINAL_TAG_ROUNDS = 5       # 5 x (1 card x 4 copies) = 20 -> 40 total

# Recommendation weights (spec §6.10; tunable).
W_COLOR = 0.45
W_TAG = 0.55

# Colour discipline for Heroine picks: score subtracted per new mana colour,
# scaled by how many colours the picked Heroines already span. See
# ``DeckWizard.heroine_color_penalty``.
HEROINE_NEW_COLOR_PENALTY = 0.35

# Phases.
PHASE_PREPICK = "prepick"
PHASE_HEROINE = "heroine"
PHASE_ITEMS = "items"
PHASE_TAG_ROUND = "tag_round"
PHASE_FINISH = "finish"

# Pre-pick mana colours (same names as the filter bar / mana preview).
MANA_COLORS = ("White", "Black", "Pink", "Green", "Blue", "Yellow")

_COLOR_ATTRS = {
    "White": "white_cost",
    "Black": "black_cost",
    "Pink": "pink_cost",
    "Green": "green_cost",
    "Blue": "blue_cost",
    "Yellow": "yellow_cost",
}

# Card types a tag round may draw from (D23: Actions / Events / Charms only).
TAG_ROUND_TYPES = ("ACTION", "EVENT", "CHARM")

# Curve tags are a filter dimension, never a recommendation signal (§6.10).
_CURVE = frozenset(card_tags.CURVE)


# ---------------------------------------------------------------------------
# Card helpers (duck-typed; no Card import so the pool can be fakes in tests)
# ---------------------------------------------------------------------------

def card_type_name(card):
    """Upper-case card type name, e.g. ``"HEROINE"``."""
    ctype = getattr(card, "card_type", None)
    if ctype is None:
        return ""
    name = getattr(ctype, "name", None)
    if name:
        return str(name).upper()
    raw = str(ctype)
    if "." in raw:
        raw = raw.rsplit(".", 1)[-1]
    return raw.upper()


def card_identity(card):
    """Canonical ``(set_id, card_number)`` identity (SET1 default)."""
    set_id = (getattr(card, "set_identifier", "") or "SET1")
    try:
        number = int(getattr(card, "card_number", 0) or 0)
    except (TypeError, ValueError):
        number = 0
    return (str(set_id).upper(), number)


def printed_cost(card):
    """Sum of the six printed colour costs (girl mana excluded)."""
    total = 0
    for attr in _COLOR_ATTRS.values():
        try:
            total += int(getattr(card, attr, 0) or 0)
        except (TypeError, ValueError):
            pass
    return total


_COLOR_TEXT_KEYWORDS = {
    "White": "white",
    "Black": "black",
    "Pink": "pink",
    "Green": "green",
    "Blue": "blue",
    "Yellow": "yellow",
}


def cost_entries(card):
    """Ordered ``(colour, amount)`` pairs for a card's printed mana cost.

    Colours follow ``MANA_COLORS`` order and the Heroine (girl) cost comes last.
    Zero costs are omitted, so a cost-less card (e.g. most Items) returns ``[]``.
    UI renders these as a mana symbol followed by ``x<amount>``.
    """
    entries = []
    for color in MANA_COLORS:
        amount = int(getattr(card, f"{color.lower()}_cost", 0) or 0)
        if amount > 0:
            entries.append((color, amount))
    girl = int(getattr(card, "girl_cost", 0) or 0)
    if girl > 0:
        entries.append(("Heroine", girl))
    return entries


def total_cost(card):
    """A card's full cost: the six colour costs plus the Heroine (girl) cost."""
    total = printed_cost(card)
    try:
        total += int(getattr(card, "girl_cost", 0) or 0)
    except (TypeError, ValueError):
        pass
    return total


def color_signature(card):
    """Colours a card costs as a sorted tuple of ``MANA_COLORS`` indices.

    Cards sharing a colour combination (say Black/Green) produce the same
    signature regardless of field order, so they sort side by side. A
    cost-less card returns ``()``.
    """
    return tuple(
        index for index, color in enumerate(MANA_COLORS)
        if int(getattr(card, f"{color.lower()}_cost", 0) or 0) > 0
    )


def pool_sort_key(card):
    """Order pool cards by mana cost, then colour grouping, then identity.

    Primary key is :func:`total_cost` ascending (Heroines cost their girl
    mana, Items are all 0). Equal-cost cards are grouped by
    :func:`color_signature` so same-colour cards sit together, and
    ``card_identity`` (set + number) is the stable final tie-break.
    """
    set_id, number = card_identity(card)
    return (total_cost(card), color_signature(card), set_id, number)


def card_color_pips(card):
    """Colours a card concerns, as a set of display names.

    For most cards these are the printed cost colours. Items have no cost
    fields — their produced mana lives in the text — so an Item with no
    printed colours falls back to scanning its text for colour words
    (mirrors deck_builder's item-produced-colour logic).
    """
    pips = {
        color for color, attr in _COLOR_ATTRS.items()
        if int(getattr(card, attr, 0) or 0) > 0
    }
    if pips:
        return pips
    if card_type_name(card) == "ITEM":
        text = (getattr(card, "text", "") or "").lower()
        return {
            color for color, keyword in _COLOR_TEXT_KEYWORDS.items()
            if keyword in text
        }
    return pips


def produced_colors(card):
    """Colours an Item produces, in ``MANA_COLORS`` order (text scan)."""
    pips = card_color_pips(card)
    return [color for color in MANA_COLORS if color in pips]


def mana_preview_entries(card):
    """``(colour, amount)`` rows for a card tile's mana preview.

    Costed cards show their printed cost (see :func:`cost_entries`). Items have
    no cost fields, so instead they list the colours they *produce* (scanned
    from their rules text) with ``amount`` left as ``None`` — a produced colour
    may be a choice, so no single count is printed. An Item with neither
    produced colours nor a cost yields ``[]``.
    """
    if card_type_name(card) == "ITEM":
        colors = produced_colors(card)
        if colors:
            return [(color, None) for color in colors]
    return cost_entries(card)


def card_tags_without_curve(card):
    """A card's tags minus the curve tag (curve is not a synergy signal)."""
    tags = getattr(card, "tags", None) or frozenset()
    return frozenset(t for t in tags if t not in _CURVE)


def _clone_for_deck(template, quantity):
    """Clone a pool card for insertion into the deck.

    Pool cards are shared database templates, so we always clone: the wizard
    must never mutate a template's quantity. Falls back to ``copy.deepcopy``
    for duck-typed test cards without ``clone``.
    """
    if hasattr(template, "clone"):
        clone = template.clone(quantity=quantity)
        return clone
    clone = copy.copy(template)
    clone.quantity = quantity
    return clone


# ---------------------------------------------------------------------------
# Deck-wizard state machine
# ---------------------------------------------------------------------------

class DeckWizard:
    """Pure state machine for the New Deck Wizard.

    Parameters
    ----------
    card_pool:
        Iterable of card templates (all loaded sets). The wizard filters this
        pool for every step; the pool itself is never mutated.
    deck:
        Optional deck object exposing ``.cards`` and ``.add_card(card)``. When
        omitted a minimal internal deck is created (handy for tests/headless).
    is_single_player:
        MP-only in v1; kept so the FIN checklist can mirror validation rules.
    valid_card_ids:
        Optional set of ``(set_id, number)`` tuples for the FIN existence
        check. Defaults to every identity present in ``card_pool``.
    """

    def __init__(self, card_pool, deck=None, is_single_player=False,
                 valid_card_ids=None):
        self.card_pool = list(card_pool or [])
        self.deck = deck if deck is not None else _SimpleDeck()
        self.is_single_player = is_single_player

        # Pre-pick selection.
        self.chosen_colors = set()
        self.chosen_archetypes = set()

        # Heroines, one per slot (0-based). Each entry is a pool card or None.
        self.heroines = [None] * HEROINE_SLOTS

        # Tag rounds: list of ``{"tag": str|None, "picked": bool}``.
        self.tag_rounds = [{"tag": None, "picked": False}]
        self.tag_round_index = 0

        # FIN state.
        self.deck_name = ""
        self.deck_power = None

        self.phase = PHASE_PREPICK
        self.heroine_index = 0

        if valid_card_ids is None:
            valid_card_ids = {card_identity(c) for c in self.card_pool}
        self.valid_card_ids = set(valid_card_ids)

    # ------------------------------------------------------------------
    # Deck primitives
    # ------------------------------------------------------------------

    def _cards(self):
        return getattr(self.deck, "cards", [])

    def total_cards(self):
        """Deck size including quantities."""
        total = 0
        for card in self._cards():
            total += int(getattr(card, "quantity", 1) or 1)
        return total

    def copies_of(self, card):
        """Copies of a card identity currently in the deck."""
        identity = card_identity(card)
        count = 0
        for existing in self._cards():
            if card_identity(existing) == identity:
                count += int(getattr(existing, "quantity", 1) or 1)
        return count

    def _add_card(self, template, quantity):
        if quantity <= 0:
            return
        clone = _clone_for_deck(template, quantity)
        add = getattr(self.deck, "add_card", None)
        if callable(add):
            add(clone)
        else:  # pragma: no cover - only for exotic duck-typed decks
            self._cards().append(clone)

    def remove_card(self, card, quantity=1):
        """Remove up to ``quantity`` copies of an identity (non-Heroine)."""
        identity = card_identity(card)
        for index in range(len(self._cards()) - 1, -1, -1):
            existing = self._cards()[index]
            if card_identity(existing) != identity:
                continue
            have = int(getattr(existing, "quantity", 1) or 1)
            if have <= quantity:
                quantity -= have
                self._cards().pop(index)
            else:
                existing.quantity = have - quantity
                quantity = 0
            if quantity <= 0:
                return
            break

    def _remove_identity(self, identity):
        cards = self._cards()
        for index in range(len(cards) - 1, -1, -1):
            if card_identity(cards[index]) == identity:
                cards.pop(index)

    # ------------------------------------------------------------------
    # Step 0 — pre-pick
    # ------------------------------------------------------------------

    def set_color(self, color, enabled):
        """Toggle a pre-pick mana colour."""
        color = str(color).title()
        if enabled:
            self.chosen_colors.add(color)
        else:
            self.chosen_colors.discard(color)

    def set_archetype(self, tag, enabled):
        """Toggle a pre-pick playstyle archetype."""
        if enabled:
            self.chosen_archetypes.add(tag)
        else:
            self.chosen_archetypes.discard(tag)

    def clear_prepick(self):
        self.chosen_colors.clear()
        self.chosen_archetypes.clear()

    @property
    def player_chosen_tags(self):
        """Pre-pick selections carried through the wizard (colours + playstyles)."""
        return set(self.chosen_colors) | set(self.chosen_archetypes)

    def heroine_passes_prepick(self, card):
        """Pre-pick filter for the Heroine pool (spec §6.5)."""
        if self.chosen_colors and not (card_color_pips(card) & self.chosen_colors):
            return False
        if self.chosen_archetypes:
            tags = getattr(card, "tags", None) or frozenset()
            if not (tags & self.chosen_archetypes):
                return False
        return True

    def available_heroines(self):
        """Heroine pool: all Heroines minus picks, minus pre-pick filter."""
        picked = {card_identity(h) for h in self.heroines if h is not None}
        pool = []
        for card in self.card_pool:
            if card_type_name(card) != "HEROINE":
                continue
            if card_identity(card) in picked:
                continue
            if not self.heroine_passes_prepick(card):
                continue
            pool.append(card)
        return _sorted_pool(pool)

    def prepick_is_empty(self):
        """True when the pre-pick filter leaves no pickable Heroine."""
        return not self.available_heroines()

    # ------------------------------------------------------------------
    # Steps 1-4 — Heroines
    # ------------------------------------------------------------------

    def pick_heroine(self, card):
        """Place a Heroine in the current slot (replacing any prior pick)."""
        if card_type_name(card) != "HEROINE":
            raise ValueError("pick_heroine expects a Heroine card")
        identity = card_identity(card)
        if identity in {card_identity(h) for i, h in enumerate(self.heroines)
                        if h is not None and i != self.heroine_index}:
            raise ValueError(f"Heroine {identity} is already in the deck")

        current = self.heroines[self.heroine_index]
        if current is not None:
            _remove_heroine(self._cards(), card_identity(current))
        self.heroines[self.heroine_index] = card
        self._add_card(card, 1)

    def heroine_total_cost(self):
        """Combined printed cost of the picked Heroines (girl mana excluded)."""
        return sum(printed_cost(h) for h in self.heroines if h is not None)

    # ------------------------------------------------------------------
    # Step 5 — Items
    # ------------------------------------------------------------------

    def item_count(self):
        """Total Items in the deck (all quantities)."""
        return sum(
            int(getattr(c, "quantity", 1) or 1)
            for c in self._cards()
            if card_type_name(c) == "ITEM"
        )

    def max_addable(self, card):
        """Largest legal quantity of ``card`` the deck can still take.

        ``min(4, 4 - copies already in deck, 40 - deck size)`` (spec §6.7/§6.8).
        Returns 0 when the card is not addable for structural reasons (at the
        4-copy cap, or the deck is full).
        """
        by_copies = MAX_COPIES - self.copies_of(card)
        by_size = DECK_SIZE_TARGET - self.total_cards()
        return max(0, min(MAX_COPIES, by_copies, by_size))

    def items_remaining(self):
        """Item slots still needed to reach the 16-item target (never negative)."""
        return max(0, ITEMS_TARGET - self.item_count())

    def max_addable_items(self, card):
        """Like ``max_addable``, but also bounded by the Items target (D13/D17).

        Without the item bound the deck-size clamp alone lets the player add
        past 16 Items, which the step gate then refuses to advance.
        """
        return max(0, min(self.max_addable(card), self.items_remaining()))

    def items_pool(self):
        """All Items not yet at the 4-copy cap."""
        pool = [
            c for c in self.card_pool
            if card_type_name(c) == "ITEM" and self.copies_of(c) < MAX_COPIES
        ]
        return _sorted_pool(pool)

    def add_items(self, card, quantity):
        """Add Items (clamped to the copy cap, deck space and the 16 target)."""
        if card_type_name(card) != "ITEM":
            raise ValueError("add_items expects an Item card")
        allowed = max(0, min(int(quantity), self.max_addable_items(card)))
        self._add_card(card, allowed)
        return allowed

    def add_items_or_advance(self, card, quantity):
        """Add Items, then advance to the tag round once the 16 target is met.

        Returns the number of copies actually added. Doing the advance here
        means the player does not have to press Next after the 16th Item
        (spec §6.6); the tag-round gate is still respected, so this only moves
        when the target is genuinely satisfied.
        """
        allowed = self.add_items(card, quantity)
        if self.item_count() >= ITEMS_TARGET and self.can_advance():
            self.advance()
        return allowed

    # ------------------------------------------------------------------
    # Steps 6.. — tag rounds
    # ------------------------------------------------------------------

    def current_round(self):
        if not self.tag_rounds:
            self.tag_rounds.append({"tag": None, "picked": False})
            self.tag_round_index = 0
        if self.tag_round_index >= len(self.tag_rounds):
            self.tag_round_index = len(self.tag_rounds) - 1
        return self.tag_rounds[self.tag_round_index]

    @property
    def current_tag(self):
        return self.current_round()["tag"]

    def choose_tag(self, tag):
        """Select the tag for the current round (Action/Event/Charm pool)."""
        self.current_round()["tag"] = tag

    def tag_pool(self, tag):
        """Eligible cards for ``tag``: Action/Event/Charm, carrying the tag,
        below the 4-copy cap (D23/§6.8)."""
        pool = []
        for card in self.card_pool:
            if card_type_name(card) not in TAG_ROUND_TYPES:
                continue
            if self.copies_of(card) >= MAX_COPIES:
                continue
            if tag not in (getattr(card, "tags", None) or frozenset()):
                continue
            pool.append(card)
        return _sorted_pool(pool)

    def current_tag_pool(self):
        tag = self.current_tag
        return self.tag_pool(tag) if tag else []

    def tag_pool_counts(self):
        """``{tag: eligible count}`` for every vocabulary tag (chip labels)."""
        counts = {tag: 0 for tag in _all_vocabulary_tags()}
        for card in self.card_pool:
            if card_type_name(card) not in TAG_ROUND_TYPES:
                continue
            if self.copies_of(card) >= MAX_COPIES:
                continue
            for tag in (getattr(card, "tags", None) or frozenset()):
                if tag in counts:
                    counts[tag] += 1
        return counts

    def add_tag_card(self, card, quantity):
        """Add the current round's card (clamped) and mark the round picked."""
        tag = self.current_tag
        if tag and tag not in (getattr(card, "tags", None) or frozenset()):
            raise ValueError(f"{card!r} does not carry the round tag {tag!r}")
        allowed = max(0, min(int(quantity), self.max_addable(card)))
        self._add_card(card, allowed)
        if allowed > 0:
            self.current_round()["picked"] = True
        return allowed

    # ------------------------------------------------------------------
    # Recommendation scoring (§6.10)
    # ------------------------------------------------------------------

    def deck_colors(self):
        """Union of chosen Heroine pips and pre-pick colours."""
        colors = set(self.chosen_colors)
        for heroine in self.heroines:
            if heroine is not None:
                colors |= card_color_pips(heroine)
        return colors

    def context_tags(self):
        """Heroine tags union pre-pick selections, curve excluded."""
        tags = set(self.chosen_archetypes) | set(self.chosen_colors)
        for heroine in self.heroines:
            if heroine is not None:
                tags |= card_tags_without_curve(heroine)
        return tags

    def score_card(self, card):
        """Recommendation score in [0, 1] (spec §6.10)."""
        pips = card_color_pips(card)
        deck_colors = self.deck_colors()
        if pips:
            color_fit = len(pips & deck_colors) / len(pips)
        else:
            color_fit = 1.0

        tags = card_tags_without_curve(card)
        context = self.context_tags()
        tag_overlap = (len(tags & context) / max(1, len(tags))) if tags else 0.0

        return W_COLOR * color_fit + W_TAG * tag_overlap

    def heroine_color_penalty(self, card):
        """Score penalty for splashing a *new* mana colour onto the Heroines.

        ``color_fit`` already zeroes the colour half for an off-colour card, but
        a splashy Heroine can still win on tags. A deck that already spans
        several colours pays a real cost for each extra one, so subtract a
        growing penalty: nothing for the first colour, then more the wider the
        picked Heroines already are. This only reorders recommendations - the
        player may still select any legal Heroine (spec §6.10).
        """
        pips = card_color_pips(card)
        if not pips:
            return 0.0
        established = self.deck_colors()
        newcomers = len(pips - established)
        if newcomers == 0:
            return 0.0
        return (HEROINE_NEW_COLOR_PENALTY * newcomers
                * max(0, len(established) - 1))

    def heroine_score(self, card):
        """``score_card`` with the Heroine colour-discipline penalty applied."""
        return max(0.0, self.score_card(card) - self.heroine_color_penalty(card))

    def recommendations(self, cards, limit=8, heroine=False):
        """Top ``limit`` cards by score; ties broken by card_number then set.

        ``heroine=True`` scores with :meth:`heroine_score` so later Heroine
        picks prefer cards that stay within the mana colours already chosen
        instead of adding yet another one.
        """
        score = self.heroine_score if heroine else self.score_card
        scored = list(cards)
        scored.sort(key=lambda c: (
            -score(c),
            int(getattr(c, "card_number", 0) or 0),
            card_identity(c)[0],
        ))
        return scored[:limit]

    # ------------------------------------------------------------------
    # Gates & navigation
    # ------------------------------------------------------------------

    def can_advance(self):
        """Whether the current step's hard gate is satisfied."""
        return self._can_advance()[0]

    def advance_hint(self):
        """Short player-facing hint for the current step's gate."""
        return self._can_advance()[1]

    def _can_advance(self):
        if self.phase == PHASE_PREPICK:
            ok = bool(self.chosen_colors or self.chosen_archetypes)
            return ok, "Select at least one colour or archetype"
        if self.phase == PHASE_HEROINE:
            if self.heroines[self.heroine_index] is None:
                return False, "Pick a Heroine"
            if self.heroine_index == HEROINE_SLOTS - 1:
                if self.heroine_total_cost() < HEROINE_MIN_TOTAL_COST:
                    return (False,
                            "Your 4 Heroines must total "
                            f">= {HEROINE_MIN_TOTAL_COST} "
                            "(girl mana doesn't count)")
            return True, ""
        if self.phase == PHASE_ITEMS:
            count = self.item_count()
            # Adds are clamped to the target, so ``==`` would also work; ``>=``
            # keeps a deck that was somehow already over the target advancing.
            return (count >= ITEMS_TARGET,
                    f"Items {count}/{ITEMS_TARGET}")
        if self.phase == PHASE_TAG_ROUND:
            if not self.current_round()["picked"]:
                return False, "Confirm a card for this tag round"
            return True, ""
        if self.phase == PHASE_FINISH:
            ready = self.save_ready()
            return ready, "" if ready else "Resolve the checklist to save"
        return False, ""

    def advance(self):
        """Move forward one step when the gate passes. Returns True on move."""
        if not self.can_advance():
            return False

        if self.phase == PHASE_PREPICK:
            self.phase = PHASE_HEROINE
            self.heroine_index = 0
        elif self.phase == PHASE_HEROINE:
            if self.heroine_index < HEROINE_SLOTS - 1:
                self.heroine_index += 1
            else:
                self.phase = PHASE_ITEMS
        elif self.phase == PHASE_ITEMS:
            self.phase = PHASE_TAG_ROUND
            self.tag_round_index = 0
        elif self.phase == PHASE_TAG_ROUND:
            if self.total_cards() >= DECK_SIZE_TARGET:
                self.phase = PHASE_FINISH
            else:
                if self.tag_round_index + 1 < len(self.tag_rounds):
                    self.tag_round_index += 1
                else:
                    self.tag_rounds.append({"tag": None, "picked": False})
                    self.tag_round_index = len(self.tag_rounds) - 1
        elif self.phase == PHASE_FINISH:
            return False
        return True

    def back(self):
        """Move back one step. Returns True on move (False on Step 0)."""
        if self.phase == PHASE_PREPICK:
            return False
        if self.phase == PHASE_HEROINE:
            if self.heroine_index > 0:
                self.heroine_index -= 1
            else:
                self.phase = PHASE_PREPICK
        elif self.phase == PHASE_ITEMS:
            self.phase = PHASE_HEROINE
            self.heroine_index = HEROINE_SLOTS - 1
        elif self.phase == PHASE_TAG_ROUND:
            if self.tag_round_index > 0:
                self.tag_round_index -= 1
            else:
                self.phase = PHASE_ITEMS
        elif self.phase == PHASE_FINISH:
            self.phase = PHASE_TAG_ROUND
            self.tag_round_index = len(self.tag_rounds) - 1
        return True

    @property
    def is_finish(self):
        """True when the deck is complete and the FIN step is active."""
        return self.phase == PHASE_FINISH

    @property
    def next_label(self):
        """Button label for the forward action: Finish on the last tag round."""
        if (self.phase == PHASE_TAG_ROUND
                and self.total_cards() >= DECK_SIZE_TARGET):
            return "Finish"
        return "Next"

    def tag_round_number(self):
        """1-based tag-round number for the header."""
        return self.tag_round_index + 1

    def cards_to_go(self):
        return max(0, DECK_SIZE_TARGET - self.total_cards())

    # ------------------------------------------------------------------
    # FIN — name / power / summary / rules checklist
    # ------------------------------------------------------------------

    def set_deck_name(self, name):
        self.deck_name = str(name or "")[:24]

    def set_deck_power(self, power_name):
        self.deck_power = power_name

    def type_counts(self):
        """``{CardTypeName: count}`` including quantities."""
        counts = {}
        for card in self._cards():
            key = card_type_name(card) or "Unknown"
            counts[key] = counts.get(key, 0) + int(getattr(card, "quantity", 1) or 1)
        return counts

    def curve_counts(self):
        """``{"Early": n, "Mid": n, "Late": n}`` by printed cost."""
        counts = {"Early": 0, "Mid": 0, "Late": 0}
        for card in self._cards():
            counts[card_tags.curve_tag(printed_cost(card))] += int(
                getattr(card, "quantity", 1) or 1
            )
        return counts

    def mana_sources(self):
        """Item-produced mana ``{ColorName: count}`` (text scan)."""
        sources = {color: 0 for color in MANA_COLORS}
        for card in self._cards():
            if card_type_name(card) != "ITEM":
                continue
            for color in card_color_pips(card):
                if color in sources:
                    sources[color] += int(getattr(card, "quantity", 1) or 1)
        return sources

    def color_needs(self):
        """Non-Item colour costs ``{ColorName: count}`` including girl mana."""
        needs = {color: 0 for color in MANA_COLORS}
        needs["Girl"] = 0
        for card in self._cards():
            if card_type_name(card) == "ITEM":
                continue
            qty = int(getattr(card, "quantity", 1) or 1)
            for color, attr in _COLOR_ATTRS.items():
                needs[color] += int(getattr(card, attr, 0) or 0) * qty
            needs["Girl"] += int(getattr(card, "girl_cost", 0) or 0) * qty
        return needs

    def rules_checklist(self):
        """Green/red rows mirroring CollectionDeck.validate_deck (MP rules 1-4).

        Returns a list of ``(label, passed)`` tuples.
        """
        total = self.total_cards()

        heroines = [h for h in self.heroines if h is not None]
        heroine_ids = [card_identity(h) for h in heroines]
        unique_heroines = (
            len(heroines) == HEROINE_SLOTS
            and len(set(heroine_ids)) == HEROINE_SLOTS
        )

        over_copies = []
        for card in self._cards():
            if card_type_name(card) == "HEROINE":
                continue
            if int(getattr(card, "quantity", 1) or 1) > MAX_COPIES:
                over_copies.append(card)

        missing = [
            c for c in self._cards() if card_identity(c) not in self.valid_card_ids
        ]

        return [
            (f"Exactly {DECK_SIZE_TARGET} cards", total == DECK_SIZE_TARGET),
            (f"Exactly {HEROINE_SLOTS} unique Heroines", unique_heroines),
            (f"Heroine combined printed cost >= {HEROINE_MIN_TOTAL_COST}",
             self.heroine_total_cost() >= HEROINE_MIN_TOTAL_COST),
            (f"No card above {MAX_COPIES} copies", not over_copies),
            ("All cards exist in the merged card DB", not missing),
        ]

    def save_ready(self):
        """True when every checklist row is green."""
        return all(passed for _label, passed in self.rules_checklist())


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _all_vocabulary_tags():
    tags = []
    for values in card_tags.VOCABULARY.values():
        tags.extend(values)
    seen = set()
    ordered = []
    for tag in tags:
        if tag not in seen:
            seen.add(tag)
            ordered.append(tag)
    return ordered


def _sorted_pool(cards):
    return sorted(
        cards,
        key=lambda c: (card_identity(c)[0], int(getattr(c, "card_number", 0) or 0)),
    )


def _remove_heroine(cards, identity):
    for index in range(len(cards) - 1, -1, -1):
        if card_identity(cards[index]) == identity:
            cards.pop(index)
            return


class _SimpleDeck:
    """Minimal deck used when the caller does not supply one (tests/headless).

    Mirrors ``CollectionDeck.add_card`` merge-by-identity semantics.
    """

    def __init__(self):
        self.cards = []

    def add_card(self, card):
        identity = card_identity(card)
        for existing in self.cards:
            if card_identity(existing) == identity:
                existing.quantity = int(getattr(existing, "quantity", 1) or 1) + int(
                    getattr(card, "quantity", 1) or 1
                )
                return
        self.cards.append(card)

    def get_number_of_cards(self):
        return sum(int(getattr(c, "quantity", 1) or 1) for c in self.cards)
