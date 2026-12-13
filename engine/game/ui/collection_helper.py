"""collection_helper.py — shared utility for querying collection.xml state.

Provides functions to check and set full_art_enabled toggles, resolve card
art paths (normal vs. full art vs. secret variant art), and preload the full
art cache for performance-sensitive code paths (e.g. card_game match loop).
"""

import io
import os
import xml.etree.ElementTree as ET

import game_assets


def _read_collection_root() -> ET.Element | None:
    """Parse collection.xml via game_assets and return the root Element.

    Returns None if collection doesn't exist or can't be parsed.
    """
    try:
        data = game_assets.read_collection_xml()
        if data is None:
            return None
        return ET.fromstring(data)
    except Exception as e:
        print(f"[collection_helper] Failed to read collection: {e}")
        return None


def _write_collection(root: ET.Element) -> None:
    """Serialize and persist collection.xml via game_assets."""
    try:
        tree = ET.ElementTree(root)
        buf = io.BytesIO()
        tree.write(buf, encoding="utf-8", xml_declaration=True)
        game_assets.write_collection_xml(buf.getvalue())
    except Exception as e:
        print(f"[collection_helper] Failed to write collection: {e}")


# ── Secret reward → card mapping ──────────────────────────────────────
# Each secret cosmetic reward maps to a heroine card number, the alternate
# art filename, and a display name for the toggle button.
SECRET_REWARD_TO_CARD: dict[str, tuple[int, str, str]] = {
    # ── Opponent-sequence secrets ──
    "card_018_fullart_crown": (18, "card_018_fullart_crown.png", "Clara Crown Art"),
    "card_004_fullart_maid":   (4,  "card_004_fullart_maid.png",   "Anara Maid Art"),
    "card_027_fullart_mask":   (27, "card_027_fullart_mask.png",   "Astrid Mask Art"),
    "card_019_fullart_cheer":  (14, "card_019_fullart_cheer.png",  "Yuki Cheer Art"),
    # ── Series collection secrets ──
    "card_012_fullart_pirate": (12, "card_012_fullart_pirate.png", "Serena Pirate Art"),
    "card_019_fullart_spa":    (19, "card_019_fullart_spa.png",    "Karina Spa Art"),
    "card_024_fullart_angel":  (24, "card_024_fullart_angel.png",  "Elara Angel Art"),
    # ── Heal the Heroines secret ──
    "card_015_fullart_castle": (15, "card_015_fullart_castle.png", "Amelia Castle Art"),
}


def is_full_art_enabled(card_number: int) -> bool:
    """Check if full art is toggled on for a card in collection.xml.

    Returns False if the card has no entry or full_art_enabled is not set.
    """
    root = _read_collection_root()
    if root is None:
        return False
    try:
        for node in root.findall("card"):
            if node.get("card_number") == str(card_number):
                return node.get("full_art_enabled", "false").lower() == "true"
    except Exception:
        pass
    return False


def resolve_card_art_path(card_number: int, base_picture: str) -> str:
    """Resolve a card image path, swapping to full art or alt art if enabled.

    Priority order:
      1. Alt Art ON (secret-earned, e.g. card_018_fullart_crown.png)
      2. Full Art ON (affection-earned, e.g. card_018_fullart.png)
      3. Base picture (unchanged)

    Args:
        card_number: The card's number (1-35 for heroines).
        base_picture: The base picture path from card_db.xml (e.g. "card_art/card_001.png").

    Returns:
        str: The path to use.
    """
    if 1 <= card_number <= 35:
        # 1. Alt Art (secret) — takes priority over standard full art
        if is_alt_art_enabled(card_number):
            variant = get_full_art_variant(card_number)
            if variant:
                variant_path = game_assets.card_art_path(variant)
                if os.path.exists(variant_path):
                    return variant_path
        # 2. Standard full art (affection-earned)
        if is_full_art_enabled(card_number):
            base, ext = os.path.splitext(base_picture)
            fullart_path = f"{base}_fullart{ext}"
            if os.path.exists(fullart_path):
                return fullart_path
    return base_picture


def set_full_art_enabled(card_number: int, enabled: bool) -> None:
    """Toggle full_art_enabled for a card in collection.xml.

    Creates the card entry if it doesn't exist yet.
    """
    root = _read_collection_root()
    if root is None:
        return
    try:
        for node in root.findall("card"):
            if node.get("card_number") == str(card_number):
                node.set("full_art_enabled", "true" if enabled else "false")
                _write_collection(root)
                return
        # Card not in collection yet — create entry
        node = ET.SubElement(root, "card", {"card_number": str(card_number), "quantity": "0"})
        node.set("full_art_enabled", "true" if enabled else "false")
        _write_collection(root)
    except Exception as e:
        print(f"[collection_helper] Failed to set full_art_enabled: {e}")


def load_full_art_cache() -> dict[int, bool]:
    """Preload the full art AND alt art enabled state for all cards into a dict.

    Returns a dict mapping card_number -> bool (True if ANY art toggle is on).
    Use this for performance-sensitive paths like card_game where you don't
    want to parse XML on every frame.
    """
    cache: dict[int, bool] = {}
    root = _read_collection_root()
    if root is None:
        return cache
    try:
        for node in root.findall("card"):
            try:
                cn = int(node.get("card_number", "0"))
                fa = node.get("full_art_enabled", "false").lower() == "true"
                aa = node.get("alt_art_enabled", "false").lower() == "true"
                if fa or aa:
                    cache[cn] = True
            except (ValueError, TypeError):
                pass
    except Exception:
        pass
    return cache


def get_full_art_variant(card_number: int) -> str:
    """Return the variant art filename for a card, or empty string if none.

    The variant is stored as ``full_art_variant`` on the card node in
    collection.xml.  Secret rewards (CROWN, MAIDS, MASKS, CHEER) use
    this to point to their specific alternate art file.
    """
    root = _read_collection_root()
    if root is None:
        return ""
    try:
        for node in root.findall("card"):
            if node.get("card_number") == str(card_number):
                return node.get("full_art_variant", "") or ""
    except Exception:
        pass
    return ""


def set_full_art_variant(card_number: int, variant_filename: str) -> None:
    """Store a variant art filename for a card in collection.xml.

    Used by secret rewards to record which specific alternate art file
    should be used when alt_art_enabled is toggled on.
    """
    root = _read_collection_root()
    if root is None:
        return
    try:
        for node in root.findall("card"):
            if node.get("card_number") == str(card_number):
                node.set("full_art_variant", variant_filename)
                _write_collection(root)
                return
        # Card not in collection yet — create entry
        node = ET.SubElement(root, "card", {"card_number": str(card_number), "quantity": "0"})
        node.set("full_art_variant", variant_filename)
        _write_collection(root)
    except Exception as e:
        print(f"[collection_helper] Failed to set full_art_variant: {e}")


def is_secret_art_unlocked_for_card(card_number: int) -> tuple[bool, str]:
    """Check whether a secret alternate art has been unlocked for this card.

    Returns (unlocked: bool, display_name: str).
    """
    try:
        from card_economy import load_player_progress
        progress = load_player_progress()
        unlocked = progress.get("unlocked_items", set())
        for reward_id, (cn, _variant, display_name) in SECRET_REWARD_TO_CARD.items():
            if cn == card_number and reward_id in unlocked:
                return True, display_name
    except Exception:
        pass
    return False, ""


# ── Alt Art toggle (secret-earned alternate art) ─────────────────────


def is_alt_art_enabled(card_number: int) -> bool:
    """Check if secret alternate art is toggled on for a card.

    Returns False if the card has no entry or alt_art_enabled is not set.
    """
    root = _read_collection_root()
    if root is None:
        return False
    try:
        for node in root.findall("card"):
            if node.get("card_number") == str(card_number):
                return node.get("alt_art_enabled", "false").lower() == "true"
    except Exception:
        pass
    return False


def set_alt_art_enabled(card_number: int, enabled: bool) -> None:
    """Toggle alt_art_enabled for a card in collection.xml.

    Creates the card entry if it doesn't exist yet.
    """
    root = _read_collection_root()
    if root is None:
        return
    try:
        for node in root.findall("card"):
            if node.get("card_number") == str(card_number):
                node.set("alt_art_enabled", "true" if enabled else "false")
                _write_collection(root)
                return
        # Card not in collection yet — create entry
        node = ET.SubElement(root, "card", {"card_number": str(card_number), "quantity": "0"})
        node.set("alt_art_enabled", "true" if enabled else "false")
        _write_collection(root)
    except Exception as e:
        print(f"[collection_helper] Failed to set alt_art_enabled: {e}")
