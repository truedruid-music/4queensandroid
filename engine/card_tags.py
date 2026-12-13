"""
card_tags.py — deckbuilding card tag vocabulary, registry loader, and
derived (curve/tribe) tags.

Tags power the New Deck Wizard (round filtering + recommendation scoring)
and the deckbuilder's card details popup / filter-bar chips. They are
deckbuilding/UI metadata only: deck legality, validation, and the multiplayer
bundle hash never read them (removing card_tags.xml must not change any
validation result — see test_card_tags.py).

Storage
-------
``card_tags.xml`` (project root) is the hand-authored registry, keyed by
``(set_identifier, card_number)``:

    <card_tags>
        <card set_identifier="SET1" card_number="1">
            <tag category="playstyle">Engine</tag>
            <tag category="role">Card Draw</tag>
        </card>
    </card_tags>

Categories stored in the file: ``playstyle``, ``role``, ``synergy`` only.
Curve, tribe, and Trio are DERIVED at load time (never stored):

* curve   — from ``printed_cost``: <=3 Early, 4-6 Mid, >6 Late (girl mana
            is an in-game-only cost and does NOT count toward printed cost).
* tribe   — from the card's normalized ``sub_type`` (BUNNYGIRL / KNIGHT /
            HIREDHAND; BASIC is deliberately not a tag).
* Trio    — synergy tag derived from the printed cost: a card whose cost
            touches EXACTLY 3 of the 6 colors (girl mana excluded) is a
            trio card. Card texts never say "Trio", so this is rule-based,
            not a hand lookup (a stored ``<tag category=\"synergy\">Trio</tag>``
            is warned + dropped to keep the rule as single source of truth).

Vocabulary was reviewed and signed off with the user (see
new-deck-wizard-spec.md §5.2).
"""

from lxml import etree

import game_assets


# ---------------------------------------------------------------------------
# Vocabulary — the single source of truth for what may be tagged.
# ---------------------------------------------------------------------------

# Playstyle archetypes (user's own design vocabulary). Required: >=1 per card.
PLAYSTYLES = (
    "Engine",       # builds their own Hand and board to win       (was Builder)
    "Saboteur",     # disrupts the opponent's Hand and board        (was Shaker)
    "Recycler",     # focuses on Used Pile recursion                (was Re-User)
    "Mana Focus",   # focuses on having the perfect mana base       (was Mana Guy)
    "Choices",      # makes as many choices as possible (Pluck, Gather, Peak...)
)

# Functional roles. Required: >=1 per card. Evidence-audited against card
# texts during sign-off (Buff/Sustain/Protection/Utility dropped: no real
# card-text evidence in the 213-card pool).
ROLES = (
    "Removal",              # removes opponent's Heroines/cards
    "Card Draw",            # draws cards / card advantage
    "Disruption",           # forced discards, Silence enters, opponent hindrance
    "Recursion",            # Weave/Recall/bring-back from discard & Used Pile
    "Finisher",             # closes games / alternate-win payoffs
    "Mana Source",          # Items that produce mana
    "Ramp",                 # NON-item card that adds mana to your pool
    "Tutor",                # finds a specific card ("Search")
    "Self-Discard",         # discards your own cards as a cost/engagement
    "Self Manipulation",    # positions own deck/pile: Peak, Tuck, Flip
    "Opponent Manipulation",# positions the opponent's deck/pile/cards
    "Alternate Wincon",
)

# Synergy/mechanic clusters. Optional: 0+ per card.
SYNERGIES = (
    "Weave",
    "Dream",
    "Pluck",
    "Silence",
    "Freeze",         # SET3 hand lock: Freeze X on a random card in a hand
    "Recall",
    "Spark",
    "Surge",
    "Charm",
    "Trio",           # DERIVED (exactly 3 colored costs, girl excluded)
    "Heroine Matters",   # scales with number of Heroines controlled
    "Girl Mana",         # cares about / spends girl cost
    "Bottom Deck",       # Tuck/put-on-bottom enablers + draw-from-bottom payoffs
    "Middle Deck",
    "Top Deck",
    "Beckon",
    "Event",
    "Omen",
)

# Auto-derived from sub_type (BASIC deliberately excluded).
TRIBES = ("BUNNYGIRL", "KNIGHT", "HIREDHAND")

# Auto-derived from printed cost.
CURVE = ("Early", "Mid", "Late")

# category -> allowed values. Curve/tribe included for validation purposes
# even though they are never stored in card_tags.xml.
VOCABULARY = {
    "playstyle": PLAYSTYLES,
    "role": ROLES,
    "synergy": SYNERGIES,
    "curve": CURVE,
    "tribe": TRIBES,
}

# Categories that may appear in the hand-authored registry file.
HAND_CATEGORIES = ("playstyle", "role", "synergy")


# ---------------------------------------------------------------------------
# Derived tags
# ---------------------------------------------------------------------------

def curve_tag(printed_cost):
    """Curve slot from printed mana cost (girl mana excluded).

    <=3 -> Early, 4-6 -> Mid, >6 -> Late  (new-deck-wizard-spec.md D15)
    """
    try:
        cost = int(printed_cost or 0)
    except (TypeError, ValueError):
        cost = 0
    if cost <= 3:
        return "Early"
    if cost <= 6:
        return "Mid"
    return "Late"


def tribe_tag(sub_type):
    """Tribe tag from a card's normalized sub_type, or None (e.g. BASIC)."""
    st = str(sub_type or "").upper()
    return st if st in TRIBES else None


# The six colored cost fields. ``girl_cost`` is deliberately absent: girl
# mana is an in-game-only gate and never counts toward color identity here.
COLORED_COST_ATTRS = (
    "white_cost", "black_cost", "pink_cost",
    "green_cost", "blue_cost", "yellow_cost",
)


def trio_tag(card):
    """``"Trio"`` if the printed cost touches exactly 3 of the 6 colors,
    else None. Girl cost excluded (user rule: exactly-3-colors = trio card)."""
    distinct = 0
    for attr in COLORED_COST_ATTRS:
        try:
            if int(getattr(card, attr, 0) or 0) > 0:
                distinct += 1
        except (TypeError, ValueError):
            pass
    return "Trio" if distinct == 3 else None


def _printed_cost(card):
    """Card's printed cost: prefer the precomputed attribute, else sum the
    six colored costs. Girl mana never counts."""
    cost = getattr(card, "printed_cost", None)
    if cost is None:
        cost = 0
        for attr in COLORED_COST_ATTRS:
            try:
                cost += int(getattr(card, attr, 0) or 0)
            except (TypeError, ValueError):
                pass
    return int(cost or 0)


# ---------------------------------------------------------------------------
# Registry loading
# ---------------------------------------------------------------------------

_CACHE_DATA = None   # raw bytes the current cache was built from
_CACHE = {}          # (set_id, card_number) -> frozenset[str] (hand tags)


def load_card_tags(force_reload=False):
    """Parse card_tags.xml into ``{(set_id, card_number): frozenset(tags)}``.

    Cached against the raw file bytes, so a re-read only re-parses when the
    file actually changed (keeps test runs honest after an edit).

    Never raises: a missing/corrupt registry warns loudly and returns an
    empty dict — cards still get their derived curve/tribe/Trio tags, and the
    wizard degrades to color-only recommendations (see spec §12).
    Only hand-authored ``playstyle``/``role``/``synergy`` tags are returned
    here; curve, tribe, and Trio are added by :func:`tags_for`.
    """
    global _CACHE_DATA, _CACHE
    try:
        data = game_assets.card_tags_bytes()
    except Exception as exc:
        print(f"[card_tags] WARN: card_tags.xml unavailable ({exc}); "
              f"using empty registry (cards keep derived tags only)")
        _CACHE_DATA = None
        _CACHE = {}
        return _CACHE
    if not force_reload and data == _CACHE_DATA:
        return _CACHE

    registry = {}
    try:
        root = etree.fromstring(data)
        for card_elem in root.xpath("//card"):
            set_id = (card_elem.get("set_identifier") or "SET1").upper()
            raw_number = card_elem.get("card_number")
            if raw_number is None or not str(raw_number).strip().isdigit():
                print(f"[card_tags] WARN: <card> without a numeric "
                      f"card_number (set={set_id}) — skipped")
                continue
            identity = (set_id, int(raw_number))
            tags = set()
            for tag_elem in card_elem.xpath("tag"):
                category = (tag_elem.get("category") or "").strip().lower()
                value = (tag_elem.text or "").strip()
                if category not in HAND_CATEGORIES:
                    print(f"[card_tags] WARN: {identity}: category "
                          f"'{category}' not storable — dropped '{value}' "
                          f"(curve/tribe are derived at load)")
                    continue
                if value not in VOCABULARY[category]:
                    print(f"[card_tags] WARN: {identity}: '{value}' is not "
                          f"in vocabulary[{category}] — dropped")
                    continue
                if value == "Trio":
                    print(f"[card_tags] WARN: {identity}: 'Trio' is derived "
                          f"(exactly 3 colored costs) — stored value dropped")
                    continue
                tags.add(value)
            registry[identity] = frozenset(tags)
        print(f"[card_tags] Loaded tags for {len(registry)} cards")
    except Exception as exc:
        print(f"[card_tags] WARN: failed to parse card_tags.xml ({exc}); "
              f"using empty registry")
        registry = {}

    _CACHE_DATA = data
    _CACHE = registry
    return registry


def tags_for(card, registry=None):
    """Full tag set for a card: hand tags (registry) + derived curve/tribe/Trio.

    ``registry`` may be passed to reuse an already-loaded copy (the loader's
    byte-cache makes repeat calls cheap either way).
    """
    if registry is None:
        registry = load_card_tags()
    set_id = (getattr(card, "set_identifier", "") or "SET1").upper()
    try:
        number = int(getattr(card, "card_number", 0) or 0)
    except (TypeError, ValueError):
        number = 0
    hand = registry.get((set_id, number), frozenset())

    derived = {curve_tag(_printed_cost(card))}
    tribe = tribe_tag(getattr(card, "sub_type", ""))
    if tribe:
        derived.add(tribe)
    trio = trio_tag(card)
    if trio:
        derived.add(trio)
    return frozenset(hand) | derived


def apply_tags(cards):
    """Set ``card.tags`` on every card in an iterable of Card templates.

    Used by the card DB loader so every consumer (deckbuilder, details
    popup, wizard, filter chips) sees tags with zero extra lookups.
    """
    registry = load_card_tags()
    for card in cards:
        try:
            card.tags = tags_for(card, registry=registry)
        except Exception as exc:
            print(f"[card_tags] WARN: could not tag "
                  f"{getattr(card, 'card_number', '?')}: {exc}")
            card.tags = frozenset()
