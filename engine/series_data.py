"""
series_data.py — Collectible item series definitions.

Each series is a set of letter-themed items that drop from match wins.
Collecting all items in a series allows the player to redeem them
from their inventory for an alternate art card.

Series A: Y-A-R → card_012_fullart_pirate.png  (Serena Pirate Art)
Series B: S-P-A → card_019_fullart_spa.png     (Karina Spa Art)
Series C: H-A-L-O → card_024_fullart_angel.png  (Elara Angel Art)
"""

from dataclasses import dataclass
from typing import List, Optional


@dataclass
class SeriesDef:
    series_id: str           # e.g. "series_a"
    series_name: str         # e.g. "Series A"
    items: List[str]         # item IDs in this series, e.g. ["series_a_y", "series_a_a", "series_a_r"]
    item_labels: List[str]   # display labels, e.g. ["Y", "A", "R"]
    reward_card_number: int  # e.g. 12 (for card_012)
    reward_variant_file: str # e.g. "card_012_fullart_pirate.png"
    reward_unlock_id: str    # e.g. "card_012_fullart_pirate" (used in SECRET_REWARD_TO_CARD)
    reward_display_name: str # e.g. "Serena Pirate Art"
    secret_id: str = ""      # e.g. "secret_pirate" (maps to secrets_data.py SecretDef)


# ── Registry ────────────────────────────────────────────────────────────

SERIES_REGISTRY: List[SeriesDef] = [
    SeriesDef(
        series_id="series_a",
        series_name="Series A",
        items=["series_a_y", "series_a_a", "series_a_r"],
        item_labels=["Y", "A", "R"],
        reward_card_number=12,
        reward_variant_file="card_012_fullart_pirate.png",
        reward_unlock_id="card_012_fullart_pirate",
        reward_display_name="Serena Pirate Art",
        secret_id="secret_pirate",
    ),
    SeriesDef(
        series_id="series_b",
        series_name="Series B",
        items=["series_b_s", "series_b_p", "series_b_a"],
        item_labels=["S", "P", "A"],
        reward_card_number=19,
        reward_variant_file="card_019_fullart_spa.png",
        reward_unlock_id="card_019_fullart_spa",
        reward_display_name="Karina Spa Art",
        secret_id="secret_spa",
    ),
    SeriesDef(
        series_id="series_c",
        series_name="Series C",
        items=["series_c_h", "series_c_a", "series_c_l", "series_c_o"],
        item_labels=["H", "A", "L", "O"],
        reward_card_number=24,
        reward_variant_file="card_024_fullart_angel.png",
        reward_unlock_id="card_024_fullart_angel",
        reward_display_name="Elara Angel Art",
        secret_id="secret_angel",
    ),
]

# Quick lookup
SERIES_BY_ID: dict[str, SeriesDef] = {s.series_id: s for s in SERIES_REGISTRY}

# Map item_id → series_id for quick lookups
_SERIES_ITEM_LOOKUP: dict[str, str] = {}
for s in SERIES_REGISTRY:
    for item in s.items:
        _SERIES_ITEM_LOOKUP[item] = s.series_id


# ── Helpers ─────────────────────────────────────────────────────────────

def get_series_for_item(item_id: str) -> Optional[SeriesDef]:
    """Return the SeriesDef that contains the given item_id, or None."""
    sid = _SERIES_ITEM_LOOKUP.get(item_id)
    if sid:
        return SERIES_BY_ID.get(sid)
    return None


def get_incomplete_series_items(inventory: dict) -> List[tuple[str, str]]:
    """Return list of (item_id, series_name) for items the player doesn't own
    from series they haven't completed yet.

    Only returns items from series where the player doesn't already have
    all items (so completed series stop dropping).
    """
    candidates = []
    for sdef in SERIES_REGISTRY:
        owned = sum(1 for item in sdef.items if inventory.get(item, 0) > 0)
        if owned >= len(sdef.items):
            continue  # series already complete, stop dropping
        for item_id in sdef.items:
            if inventory.get(item_id, 0) <= 0:
                candidates.append((item_id, sdef.series_name))
    return candidates


def is_series_complete(series_id: str, inventory: dict) -> bool:
    """Return True if the player owns all items in the given series."""
    sdef = SERIES_BY_ID.get(series_id)
    if not sdef:
        return False
    return all(inventory.get(item, 0) > 0 for item in sdef.items)


def is_series_reward_already_unlocked(series_id: str) -> tuple[bool, str]:
    """Check if the reward for this series was already unlocked.

    This covers cases where:
    - The player already redeemed the series items (they get consumed)
    - The reward was unlocked via another mechanism (e.g. dev tools)
    - The player had the secret before the series system was added

    Returns (is_unlocked: bool, display_name: str).
    """
    sdef = SERIES_BY_ID.get(series_id)
    if not sdef:
        return False, ""
    try:
        from card_economy import load_player_progress
        progress = load_player_progress()
        unlocked = progress.get("unlocked_items", set())
        if sdef.reward_unlock_id in unlocked:
            return True, sdef.reward_display_name
    except Exception as e:
        print(f"[series_data] Failed to check series unlock status: {e}")
    return False, ""
