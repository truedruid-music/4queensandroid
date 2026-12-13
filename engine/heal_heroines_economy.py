"""
heal_heroines_economy.py — Standalone economy & stats for the Heal the Heroines mini-game.

Kept separate from card_economy.py so the card-game and healing-game
logistics don't tangle.

Uses its own JSON file (heal_heroines_stats.json) for persistence,
stored alongside other user data.
"""
import json
import os
from typing import Optional

from card_economy import (
    add_currency,
    get_currency,
    add_inventory_item,
    add_cards_to_collection,
)
from card_economy import PackOpener
from heal_heroines_config import (
    PAID_ENTRY_COST,
    REWARD_MILESTONES,
)

# ============================================================================
# JSON persistence — separate file from card_economy's XML
# ============================================================================

import game_assets


def _stats_filepath() -> str:
    """Return the path to heal_heroines_stats.json."""
    user_dir = game_assets.get_user_data_dir()
    return os.path.join(user_dir, "heal_heroines_stats.json")


_STAT_DEFAULTS = {
    "games_played": 0,
    "games_paid": 0,
    "high_wave": 0,
    "total_kills": 0,
    "total_healing": 0,
    "perfect_games": 0,
}


def _load_stats() -> dict:
    """Load heal game stats from the standalone JSON file."""
    path = _stats_filepath()
    if not os.path.exists(path):
        return dict(_STAT_DEFAULTS)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        # Merge with defaults to handle any missing keys
        result = dict(_STAT_DEFAULTS)
        result.update(data)
        return result
    except Exception as e:
        print(f"[HealEconomy] Failed to load stats: {e}")
        return dict(_STAT_DEFAULTS)


def _save_stats(stats: dict) -> None:
    """Save heal game stats to the standalone JSON file."""
    path = _stats_filepath()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(stats, f, indent=2)
    except Exception as e:
        print(f"[HealEconomy] Failed to save stats: {e}")


# ============================================================================
# STATS — public API
# ============================================================================


def get_heal_game_stats() -> dict:
    """Return Heal the Heroines mini-game stats."""
    return _load_stats()


def increment_heal_game_stat(stat_name: str, amount: int = 1) -> None:
    """Increment a Heal the Heroines stat counter and persist."""
    stats = _load_stats()
    stats[stat_name] = stats.get(stat_name, 0) + amount
    _save_stats(stats)


def update_heal_game_high_wave(wave: int) -> bool:
    """Update high wave if *wave* exceeds current. Returns True if new high."""
    stats = _load_stats()
    current_high = stats.get("high_wave", 0)
    if wave > current_high:
        stats["high_wave"] = wave
        _save_stats(stats)
        return True
    return False


# ============================================================================
# ENTRY — currency deduction / validation
# ============================================================================


def can_afford_paid_entry() -> bool:
    """Check if the player has enough currency for a paid game."""
    return get_currency() >= PAID_ENTRY_COST


def deduct_paid_entry() -> int:
    """Deduct the paid entry cost. Returns the new balance."""
    return add_currency(-PAID_ENTRY_COST)


# ============================================================================
# REWARDS — milestone payouts at specific waves
# ============================================================================


def grant_milestone_rewards(wave_reached: int) -> list[dict]:
    """Grant all cumulative milestone rewards up to *wave_reached*.

    Rewards are cumulative — reaching Wave 25 grants Wave 5, 10, 15, 20, AND 25 rewards.

    Returns a list of dicts describing what was granted.
    """
    granted = []

    for wave, item_id, qty, label in REWARD_MILESTONES:
        if wave_reached < wave:
            continue

        if item_id == "pack_standard":
            try:
                opener = PackOpener()
                pack_cards = opener.open_pack(enforce_owned_limits=True)
                add_cards_to_collection(pack_cards)
            except Exception:
                pass
            granted.append({
                "item_id": item_id,
                "quantity": qty,
                "label": f"{qty}x {label}" if qty > 1 else label,
            })
        elif item_id in ("silver_key", "golden_key", "mixer_bundle_ticket"):
            add_inventory_item(item_id, qty)
            granted.append({
                "item_id": item_id,
                "quantity": qty,
                "label": f"{qty}x {label}" if qty > 1 else label,
            })
        elif item_id.startswith("gift_bonanza_"):
            add_inventory_item(item_id, qty)
            granted.append({
                "item_id": item_id,
                "quantity": qty,
                "label": f"{qty}x {label}" if qty > 1 else label,
            })
        else:
            try:
                add_inventory_item(item_id, qty)
            except Exception:
                pass
            granted.append({
                "item_id": item_id,
                "quantity": qty,
                "label": f"{qty}x {label}" if qty > 1 else label,
            })

    return granted
