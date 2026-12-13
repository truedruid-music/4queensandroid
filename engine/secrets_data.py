"""Secret definitions and registry for the Secrets system.

Each secret is a hidden challenge: defeat specific opponents in exact order
to unlock a reward.  Secrets are never explained — players must share discoveries
or stumble upon them.

See secrets_spec.md §2 for the full data model.
"""

from dataclasses import dataclass
from typing import List, Optional


@dataclass
class SecretDef:
    secret_id: str          # e.g. "secret_keys"
    name: str               # e.g. "KEYS" — the word spelled by opponent initials
    description: str        # Displayed text when discovered
    opponent_ids: List[int]  # Ordered list of opponent IDs to defeat
    reward_type: str        # "golden_key", "cosmetic"
    reward_id: str          # e.g. "golden_key" or "card_018_fullart_crown"
    reward_quantity: int    # e.g. 1
    reward_display_name: str  # e.g. "1 Golden Key"
    repeatable: bool        # Can be completed multiple times?


# ── Registry ────────────────────────────────────────────────────────────

SECRET_REGISTRY: List[SecretDef] = [
    SecretDef(
        secret_id="secret_keys",
        name="KEYS",
        description="A hidden sequence of four… they guard the keys.",
        opponent_ids=[4, 7, 29, 28],    # Kael→Elian→Yara→Skarn (regions 1-3)
        reward_type="golden_key",
        reward_id="golden_key",
        reward_quantity=1,
        reward_display_name="1 Golden Key",
        repeatable=True,
    ),
    SecretDef(
        secret_id="secret_crown",
        name="CROWN",
        description="Five nobles, one crown. Only the worthy may wear it.",
        opponent_ids=[38, 15, 12, 36, 5],  # Chime→Rowan→Orin→Whisper→Norgrim (regions 1-2)
        reward_type="cosmetic",
        reward_id="card_018_fullart_crown",
        reward_quantity=1,
        reward_display_name="Clara Crown Art",
        repeatable=False,
    ),
    SecretDef(
        secret_id="secret_maids",
        name="MAIDS",
        description="Service and silence — the maidens' covenant.",
        opponent_ids=[26, 9, 31, 34, 16],  # Marina→Andrea→Ivor→Dawn→Sabine (regions 1,4)
        reward_type="cosmetic",
        reward_id="card_004_fullart_maid",
        reward_quantity=1,
        reward_display_name="Maid Art (Anara)",
        repeatable=False,
    ),
    SecretDef(
        secret_id="secret_masks",
        name="MASKS",
        description="Behind every mask, a truth. Behind every truth, a shadow.",
        opponent_ids=[27, 25, 40, 30, 33],  # Moss→Aria→Star→Kira→Shade (regions 5-6)
        reward_type="cosmetic",
        reward_id="card_027_fullart_mask",
        reward_quantity=1,
        reward_display_name="Masked Art (Shade)",
        repeatable=False,
    ),
    SecretDef(
        secret_id="secret_cheer",
        name="CHEER",
        description="A chorus of hope that echoes across the bridges.",
        opponent_ids=[42, 32, 7, 11, 20],  # Cross→Halorin→Elian→Echo→Raven (regions 1,7)
        reward_type="cosmetic",
        reward_id="card_019_fullart_cheer",
        reward_quantity=1,
        reward_display_name="Cheer Art (Yuki)",
        repeatable=False,
    ),
    # ── Series collection secrets ──
    SecretDef(
        secret_id="secret_pirate",
        name="PIRATE",
        description="Three treasures from the deep… Y, A, R.",
        opponent_ids=[],  # earned via series item collection
        reward_type="cosmetic",
        reward_id="card_012_fullart_pirate",
        reward_quantity=1,
        reward_display_name="Serena Pirate Art",
        repeatable=False,
    ),
    SecretDef(
        secret_id="secret_spa",
        name="SPA",
        description="A day of relaxation… S, P, A.",
        opponent_ids=[],  # earned via series item collection
        reward_type="cosmetic",
        reward_id="card_019_fullart_spa",
        reward_quantity=1,
        reward_display_name="Karina Spa Art",
        repeatable=False,
    ),
    SecretDef(
        secret_id="secret_angel",
        name="ANGEL",
        description="A divine blessing descends… H, A, L, O.",
        opponent_ids=[],  # earned via series item collection
        reward_type="cosmetic",
        reward_id="card_024_fullart_angel",
        reward_quantity=1,
        reward_display_name="Elara Angel Art",
        repeatable=False,
    ),
    # ── Heal the Heroines secrets ──
    SecretDef(
        secret_id="secret_castle",
        name="CASTLE",
        description="Four heroines stood together at the walls. Cas, Tina, Liora, Elyse.",
        opponent_ids=[],  # earned via Heal the Heroines minigame
        reward_type="cosmetic",
        reward_id="card_015_fullart_castle",
        reward_quantity=1,
        reward_display_name="Amelia Castle Art",
        repeatable=False,
    ),
    # NOTE: The deckbuilder secret (6 heroines added in order -> Spark Burst
    # click effect) is deliberately NOT registered here. ce_spark is a legacy
    # default owned by every player, so the retroactive scan in
    # card_economy.is_secrets_unlocked() would auto-complete it for everyone.
    # The secret lives entirely in deck_builder.py (sequence tracking + the
    # acknowledgement popup with ProfileID + verification code).
]


# ── Helpers ─────────────────────────────────────────────────────────────

def get_secret_by_id(secret_id: str) -> Optional[SecretDef]:
    for secret in SECRET_REGISTRY:
        if secret.secret_id == secret_id:
            return secret
    return None
