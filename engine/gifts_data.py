"""
gifts_data.py — Central definitions for the Tamagachi gifting system.

Contains:
  • GIFTS — 15 gift items (3 tiers × 5 colour vibes)
  • HEROINE_VIBES — pre-computed primary mana colour for each heroine (1–35)
  • Affection helper functions (calculate_affection, is_vibe_match, etc.)

Gift tiers:
  - Tier 1 (C-equivalent): 5% base affection
  - Tier 2 (B-equivalent): 10% base affection
  - Tier 3 (A-equivalent): 20% base affection

Vibe match (gift vibe == heroine's primary mana colour): 2× multiplier.

Heroine vibe tiebreak: White > Black > Pink > Green > Blue > Girl
"""

from typing import Optional
import game_assets

# ============================================================================
# GIFT DEFINITIONS — 15 gifts (3 tiers × 5 colour vibes)
# ============================================================================

GIFTS = [
    # ── Tier 1 (C-equivalent): 5% base ──
    {"id": "gift_flowers_c",      "name": "Flowers",               "tier": 1, "vibe": "pink",  "affection_pct": 5,
     "icon_hint": game_assets.card_art_path('emojis/inv_flower_gift.png')},
    {"id": "gift_skullring_c",    "name": "Skull Ring",            "tier": 1, "vibe": "black", "affection_pct": 5,
     "icon_hint": game_assets.card_art_path('emojis/inv_skullring_gift.png')},
    {"id": "gift_textbook_c",     "name": "Textbook",              "tier": 1, "vibe": "blue",  "affection_pct": 5,
     "icon_hint": game_assets.card_art_path('emojis/inv_textbook_gift.png')},
    {"id": "gift_campinggear_c",  "name": "Camping Gear",          "tier": 1, "vibe": "green", "affection_pct": 5,
     "icon_hint": game_assets.card_art_path('emojis/inv_campinggear_gift.png')},
    {"id": "gift_coffeemug_c",    "name": "Coffee Mug",            "tier": 1, "vibe": "white", "affection_pct": 5,
     "icon_hint": game_assets.card_art_path('emojis/inv_coffee_gift.png')},

    # ── Tier 2 (B-equivalent): 10% base ──
    {"id": "gift_redrose_b",          "name": "Red Rose",              "tier": 2, "vibe": "pink",  "affection_pct": 10,
     "icon_hint": game_assets.card_art_path('card_036.png')},
    {"id": "gift_onyxring_b",         "name": "Onyx Ring",             "tier": 2, "vibe": "black", "affection_pct": 10,
     "icon_hint": game_assets.card_art_path('card_037.png')},
    {"id": "gift_tomeofsecrets_b",    "name": "Tome of Secrets",       "tier": 2, "vibe": "blue",  "affection_pct": 10,
     "icon_hint": game_assets.card_art_path('card_038.png')},
    {"id": "gift_explorerskit_b",     "name": "Explorer's Kit",        "tier": 2, "vibe": "green", "affection_pct": 10,
     "icon_hint": game_assets.card_art_path('card_039.png')},
    {"id": "gift_silverchalice_b",    "name": "Silver Chalice",        "tier": 2, "vibe": "white", "affection_pct": 10,
     "icon_hint": game_assets.card_art_path('card_040.png')},

    # ── Tier 3 (A-equivalent): 20% base ──
    {"id": "gift_bouquetwhiteroses_a", "name": "Bouquet of White Roses", "tier": 3, "vibe": "pink",  "affection_pct": 20,
     "icon_hint": game_assets.card_art_path('card_036.png')},
    {"id": "gift_crownofshadows_a",    "name": "Crown of Shadows",       "tier": 3, "vibe": "black", "affection_pct": 20,
     "icon_hint": game_assets.card_art_path('card_037.png')},
    {"id": "gift_arcaneencyclopedia_a","name": "Arcane Encyclopedia",    "tier": 3, "vibe": "blue",  "affection_pct": 20,
     "icon_hint": game_assets.card_art_path('card_038.png')},
    {"id": "gift_wildernesscompass_a", "name": "Wilderness Compass",     "tier": 3, "vibe": "green", "affection_pct": 20,
     "icon_hint": game_assets.card_art_path('card_039.png')},
    {"id": "gift_celestialtiara_a",    "name": "Celestial Tiara",        "tier": 3, "vibe": "white", "affection_pct": 20,
     "icon_hint": game_assets.card_art_path('card_040.png')},

    # ── Gift Bonanza rewards (generic, one per tier) ──
    {"id": "gift_bonanza_t1", "name": "T1 Gift", "tier": 1, "vibe": "white", "affection_pct": 5,
     "icon_hint": game_assets.card_art_path('emojis/inv_gift (1).png')},
    {"id": "gift_bonanza_t2", "name": "T2 Gift", "tier": 2, "vibe": "white", "affection_pct": 10,
     "icon_hint": game_assets.card_art_path('emojis/inv_gift (32).png')},
    {"id": "gift_bonanza_t3", "name": "T3 Gift", "tier": 3, "vibe": "white", "affection_pct": 20,
     "icon_hint": game_assets.card_art_path('emojis/inv_gift (62).png')},
]

# Quick lookup
GIFTS_BY_ID: dict[str, dict] = {g["id"]: g for g in GIFTS}

# Group gifts by vibe for filtered pickers
GIFTS_BY_VIBE: dict[str, list[dict]] = {}
for _g in GIFTS:
    GIFTS_BY_VIBE.setdefault(_g["vibe"], []).append(_g)

# Group gifts by tier
GIFTS_BY_TIER: dict[int, list[dict]] = {}
for _g in GIFTS:
    GIFTS_BY_TIER.setdefault(_g["tier"], []).append(_g)

# ============================================================================
# HEROINE PRIMARY VIBE (mana colour) — pre-computed from card_db.xml
# ============================================================================
# Tiebreak: White > Black > Pink > Green > Blue > Girl
#
# Card 1  Serena     W1,B0,P3,G0,B2,G0  → pink
# Card 2  Rosaria    W1,B0,P3,G0,B1,G1  → pink
# Card 3  Aurora     W1,B1,P0,G0,B2,G1  → blue
# Card 4  Luna       W3,B0,P0,G0,B3,G0  → white (tie: white > blue)
# Card 5  Tuuli      W1,B0,P0,G1,B1,G0  → white (tie: white > green/blue)
# Card 6  Tina       W0,B0,P1,G1,B0,G0  → pink  (tie: pink > green)
# Card 7  Cassandra  W3,B2,P0,G0,B3,G0  → white (tie: white > blue)
# Card 8  Vivienne   W0,B0,P2,G2,B0,G1  → pink  (tie: pink > green)
# Card 9  Elyra      W1,B0,P0,G2,B1,G0  → green
# Card 10 Naomi      W1,B3,P0,G0,B2,G0  → black
# Card 11 Preesh     W1,B1,P0,G0,B1,G0  → white (tie)
# Card 12 Morgana    W0,B2,P1,G2,B0,G0  → black (tie: black > green)
# Card 13 Vesper     W1,B2,P0,G0,B2,G0  → black (tie: black > blue)
# Card 14 Liora      W2,B2,P0,G1,B0,G1  → white (tie: white > black)
# Card 15 Amelia     W0,B0,P1,G0,B0,G0  → pink
# Card 16 Seraphine  W0,B1,P2,G1,B0,G1  → pink
# Card 17 Nysa       W0,B2,P0,G2,B0,G0  → black (tie: black > green)
# Card 18 Clara      W0,B0,P3,G0,B2,G1  → pink
# Card 19 Karina     W0,B2,P1,G2,B0,G0  → black (tie: black > green)
# Card 20 Elyse      W3,B0,P1,G0,B0,G0  → white
# Card 21 Talia      W1,B1,P0,G0,B2,G0  → blue
# Card 22 Freya      W1,B0,P1,G1,B0,G0  → white (tie: white > pink/green)
# Card 23 Zara       W0,B3,P0,G2,B2,G2  → black
# Card 24 Elara      W1,B0,P0,G3,B0,G0  → green
# Card 25 Celine     W0,B3,P0,G1,B2,G2  → black
# Card 26 Ulu        W2,B2,P1,G0,B0,G0  → white (tie: white > black)
# Card 27 Astrid     W0,B1,P0,G1,B1,G0  → black (tie: black > green/blue)
# Card 28 Fiora      W0,B0,P2,G1,B2,G0  → pink  (tie: pink > blue)
# Card 29 Celestine  W2,B0,P2,G0,B1,G1  → white (tie: white > pink)
# Card 30 Vanya      W0,B3,P1,G0,B1,G0  → black
# Card 31 Thalara    W0,B0,P0,G4,B0,G0  → green
# Card 32 Kivvy      W0,B2,P3,G0,B2,G0  → pink
# Card 33 Orlaya     W3,B0,P1,G4,B0,G0  → green
# Card 34 Eirwyn     W2,B2,P0,G3,B0,G0  → green
# Card 35 Lixie      W1,B2,P1,G0,B0,G0  → black

HEROINE_VIBES: dict[int, str] = {
    1:  "pink",
    2:  "pink",
    3:  "blue",
    4:  "white",
    5:  "white",
    6:  "pink",
    7:  "white",
    8:  "pink",
    9:  "green",
    10: "black",
    11: "white",
    12: "black",
    13: "black",
    14: "white",
    15: "pink",
    16: "pink",
    17: "black",
    18: "pink",
    19: "black",
    20: "white",
    21: "blue",
    22: "white",
    23: "black",
    24: "green",
    25: "black",
    26: "white",
    27: "black",
    28: "pink",
    29: "white",
    30: "black",
    31: "green",
    32: "pink",
    33: "green",
    34: "green",
    35: "black",
}

# ============================================================================
# REWARD THRESHOLDS — % of meter at which rewards unlock
# ============================================================================

AFFECTION_THRESHOLDS = [
    {"pct": 33,  "reward_id": "bg_track",     "label": "Custom BG Track"},
    {"pct": 66,  "reward_id": "holo_style",   "label": "Holo Style / Click Effect"},
    {"pct": 100, "reward_id": "full_art",      "label": "Full Art Card"},
]

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================


def get_heroine_vibe(card_number: int) -> str:
    """Return the primary mana colour (vibe) for a heroine card number.

    Returns ``"white"`` for unknown card numbers.
    """
    return HEROINE_VIBES.get(card_number, "white")


def is_vibe_match(gift_id: str, heroine_card_number: int) -> bool:
    """Check whether a gift's vibe matches the heroine's favourite colour."""
    gift = GIFTS_BY_ID.get(gift_id)
    if not gift:
        return False
    heroine_vibe = get_heroine_vibe(heroine_card_number)
    return gift["vibe"] == heroine_vibe


def calculate_affection(gift_id: str, heroine_card_number: int) -> int:
    """Calculate how much affection (percentage points) a gift grants to a heroine.

    Base affection from the gift tier, doubled if the vibes match.
    """
    gift = GIFTS_BY_ID.get(gift_id)
    if not gift:
        return 0
    base = gift["affection_pct"]
    if is_vibe_match(gift_id, heroine_card_number):
        base *= 2
    return base


def get_unclaimed_rewards(current_pct: int, already_claimed: set[int]) -> list[dict]:
    """Return thresholds that have been reached but not yet claimed."""
    unclaimed = []
    for threshold in AFFECTION_THRESHOLDS:
        if current_pct >= threshold["pct"] and threshold["pct"] not in already_claimed:
            unclaimed.append(threshold)
    return unclaimed


def get_next_threshold(current_pct: int) -> Optional[dict]:
    """Return the next un-reached threshold, or None if all are reached."""
    for threshold in AFFECTION_THRESHOLDS:
        if current_pct < threshold["pct"]:
            return threshold
    return None


def get_gift_by_id(gift_id: str) -> Optional[dict]:
    """Look up a gift by its ID. Returns None if not found."""
    return GIFTS_BY_ID.get(gift_id)


# ---- Lucky Gift (spin wheel) support ----
# These use numbered icon files at card_art/emojis/inv_gift (N).png
# Split: T1 = 1-31, T2 = 32-61, T3 = 62-91
# Color: (index - 1) % 5 -> [white, black, pink, green, blue]

LUCKY_GIFT_COLORS = ["white", "black", "pink", "green", "blue"]

_LUCKY_GIFT_TIER_INFO = {
    "gift_tier1": {"tier": 1, "affection_pct": 5},
    "gift_tier2": {"tier": 2, "affection_pct": 10},
    "gift_tier3": {"tier": 3, "affection_pct": 20},
}


def get_lucky_gift_vibe(item_id: str) -> str:
    """Determine the deterministic color (vibe) for a lucky gift from its item_id.

    Color is determined by ``(icon_index - 1) % 5``, giving a stable colour
    for each icon number.  Players can learn which icons match their heroines.

    Returns ``"white"`` for unrecognised item_id patterns.
    """
    try:
        parts = item_id.rsplit("_", 1)
        idx = int(parts[-1])
        return LUCKY_GIFT_COLORS[(idx - 1) % 5]
    except (ValueError, IndexError):
        return "white"


def _is_lucky_gift(item_id: str) -> bool:
    """Check if an item_id matches the lucky gift pattern (gift_tierN_idx)."""
    for prefix in _LUCKY_GIFT_TIER_INFO:
        if item_id.startswith(prefix + "_"):
            return True
    return False


def get_gift_or_fallback(item_id: str) -> Optional[dict]:
    """Look up a gift by ID, supporting both named gifts and Lucky Gifts.

    For Lucky Gifts (``gift_tierN_idx`` pattern), returns a synthetic
    gift dict with the correct tier, name, vibe, and affection value.

    Returns ``None`` only if the item_id is completely unrecognised.
    """
    # First try named gifts
    named = GIFTS_BY_ID.get(item_id)
    if named:
        return named

    # Then try lucky gift pattern
    for prefix, info in _LUCKY_GIFT_TIER_INFO.items():
        if item_id.startswith(prefix + "_"):
            vibe = get_lucky_gift_vibe(item_id)
            return {
                "id": item_id,
                "name": "Lucky Gift",
                "tier": info["tier"],
                "vibe": vibe,
                "affection_pct": info["affection_pct"],
                "icon_hint": "",  # determined dynamically from icon_path
            }
    return None


def is_vibe_match(gift_id: str, heroine_card_number: int) -> bool:
    """Check whether a gift's vibe matches the heroine's favourite colour.

    Supports both named gifts (from :py:data:`GIFTS_BY_ID`) and
    Lucky Gifts (``gift_tierN_idx`` pattern).
    """
    gift = get_gift_or_fallback(gift_id)
    if not gift:
        return False
    heroine_vibe = get_heroine_vibe(heroine_card_number)
    return gift["vibe"] == heroine_vibe


def calculate_affection(gift_id: str, heroine_card_number: int) -> int:
    """Calculate how much affection (percentage points) a gift grants to a heroine.

    Base affection from the gift tier, doubled if the vibes match.
    Supports both named gifts and Lucky Gifts.
    """
    gift = get_gift_or_fallback(gift_id)
    if not gift:
        return 0
    base = gift["affection_pct"]
    if is_vibe_match(gift_id, heroine_card_number):
        base *= 2
    return base


def get_vibe_display_name(vibe: str) -> str:
    """Return a human-readable colour name for a vibe code."""
    names = {
        "white": "White",
        "black": "Black",
        "pink": "Pink",
        "green": "Green",
        "blue": "Blue",
    }
    return names.get(vibe, vibe.capitalize())


def get_reward_label_for_threshold(pct: int) -> str:
    """Get the human-readable label for a threshold."""
    for threshold in AFFECTION_THRESHOLDS:
        if threshold["pct"] == pct:
            return threshold["label"]
    return ""
