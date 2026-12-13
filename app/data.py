"""Data the menus read. No widgets, no engine calls that touch Kivy.

Every function returns plain dicts and numbers so a screen can render without
knowing where the value came from.

    from app import data
    data.decks()            -> [{"id","name","cards","power","readonly"}, ...]
    data.overview()         -> {"currency", "owned", "total", "decks", "opponents"}
"""

from __future__ import annotations

import os
import sys
import xml.etree.ElementTree as ET

ENGINE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine")
if ENGINE_DIR not in sys.path:
    sys.path.insert(0, ENGINE_DIR)


def _engine():
    """Import the engine modules lazily, so a screen import stays cheap."""
    import card_economy
    import game_assets
    import load_player_decks

    return card_economy, game_assets, load_player_decks


def _int(value) -> int:
    try:
        return int(str(value or 0).strip() or 0)
    except (TypeError, ValueError):
        return 0


def _text(node, tag: str) -> str:
    child = node.find(tag)
    if child is None or not child.text:
        return ""
    return child.text.strip()


def _count_cards(xml_bytes: bytes | None) -> int:
    if not xml_bytes:
        return 0
    try:
        root = ET.fromstring(xml_bytes)
    except Exception:
        return 0
    return len(root.findall("card"))


def decks(include_defaults: bool = True) -> list[dict]:
    """Player decks first, then the built-in ones. Read-only decks are marked."""
    _card_economy, _game_assets, loader = _engine()
    try:
        raw = loader.load_all_decks() if include_defaults else loader.load_player_decks()
    except Exception as exc:
        print(f"[data] deck load failed: {exc}")
        return []

    rows = []
    for deck in raw or []:
        cards = deck.get("cards") or []
        rows.append({
            "id": str(deck.get("deck_id", "")),
            "name": deck.get("deck_name") or f"Deck {deck.get('deck_id', '?')}",
            "cards": sum(int(c.get("quantity", 0)) for c in cards),
            "kinds": len(cards),
            "power": deck.get("deck_fx") or "",
            "readonly": bool(deck.get("is_readonly")),
            "multiplayer": str(deck.get("is_Multiplayer", "No")).lower() == "yes",
        })
    return rows


def cards(owned_only: bool = True) -> list[dict]:
    """The card pool with the player's copy counts, sorted by name."""
    _card_economy, game_assets, _loader = _engine()
    pool: dict[int, dict] = {}
    try:
        root = ET.fromstring(game_assets.card_db_bytes())
        for node in root.findall("card"):
            number = _int(_text(node, "card_number"))
            if not number:
                continue
            costs = {}
            for key in ("white", "black", "pink", "green", "blue", "yellow"):
                amount = _int(_text(node, f"{key}_cost"))
                if amount:
                    costs[key.upper()] = amount
            pool[number] = {
                "number": number,
                "name": _text(node, "name") or f"Card {number}",
                "type": _text(node, "card_type") or "ACTION",
                "rarity": _text(node, "rarity"),
                "text": _text(node, "text"),
                "costs": costs,
                "set": _text(node, "set_identifier"),
                "owned": 0,
            }
    except Exception as exc:
        print(f"[data] card pool read failed: {exc}")
        return []

    owned: dict[int, int] = {}
    try:
        root = ET.fromstring(game_assets.read_collection_xml())
        for node in root.findall("card"):
            number = _int(node.get("card_number"))
            quantity = _int(node.get("quantity"))
            if number and quantity > 0:
                owned[number] = quantity
    except Exception as exc:
        print(f"[data] collection read failed: {exc}")

    rows = []
    for number, card in pool.items():
        count = owned.get(number, 0)
        if owned_only and not count:
            continue
        row = dict(card)
        row["owned"] = count
        rows.append(row)
    rows.sort(key=lambda row: row["name"].lower())
    return rows


def currency() -> int:
    card_economy, _game_assets, _loader = _engine()
    try:
        return int(card_economy.get_currency())
    except Exception as exc:
        print(f"[data] currency read failed: {exc}")
        return 0


def collection() -> dict:
    """Owned card kinds, copies, and the size of the full card pool."""
    _card_economy, game_assets, _loader = _engine()
    owned_kinds = 0
    copies = 0
    try:
        root = ET.fromstring(game_assets.read_collection_xml())
        for node in root.findall("card"):
            try:
                quantity = int(node.get("quantity", "0"))
            except (TypeError, ValueError):
                continue
            if quantity > 0:
                owned_kinds += 1
                copies += quantity
    except Exception as exc:
        print(f"[data] collection read failed: {exc}")

    total = _count_cards(game_assets.card_db_bytes())
    return {"owned": owned_kinds, "copies": copies, "total": total}


def opponents() -> list[dict]:
    """AI opponents, with the ones already beaten marked."""
    card_economy, game_assets, _loader = _engine()
    try:
        import json

        progress = card_economy.load_player_progress()
        defeated = set(progress.get("defeated_opponents", {}) or {})
        roster = json.loads(game_assets.ai_opponents_bytes()).get("opponents", [])
    except Exception as exc:
        print(f"[data] opponent load failed: {exc}")
        return []

    rows = []
    for opponent in roster or []:
        oid = opponent.get("id")
        rows.append({
            "id": str(oid),
            "name": opponent.get("name", "Opponent"),
            "difficulty": opponent.get("difficulty", ""),
            "deck": str(opponent.get("deck_id", "")),
            "defeated": str(oid) in {str(d) for d in defeated},
        })
    return rows


def overview() -> dict:
    owned = collection()
    return {
        "currency": currency(),
        "owned": owned["owned"],
        "total": owned["total"],
        "decks": len(decks()),
        "opponents": len(opponents()),
    }
