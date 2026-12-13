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


def deck_cards(deck_id: str) -> list[dict]:
    """The cards inside one deck: name and how many copies, sorted by name."""
    _card_economy, _game_assets, loader = _engine()
    names = {row["number"]: row["name"] for row in cards(owned_only=False)}
    try:
        raw = loader.load_all_decks()
    except Exception as exc:
        print(f"[data] deck load failed: {exc}")
        return []
    deck = next((d for d in raw or [] if str(d.get("deck_id")) == str(deck_id)), None)
    if deck is None:
        return []
    rows = []
    for entry in deck.get("cards") or []:
        number = _int(entry.get("card_number"))
        rows.append({
            "number": number,
            "name": names.get(number, f"Card {number}"),
            "quantity": _int(entry.get("quantity")),
        })
    rows.sort(key=lambda row: (row["name"].lower(), row["number"]))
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
                "text": " ".join(_text(node, "text").split()),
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


def quests() -> dict:
    """Daily, milestone and repeatable quests with the player's progress."""
    card_economy, _game_assets, _loader = _engine()
    from quest_definitions import BASE_QUESTS, get_today_daily_quests

    try:
        card_economy.refresh_daily_quests_if_needed()
        progress = card_economy.load_player_progress()
    except Exception as exc:
        print(f"[data] quest progress read failed: {exc}")
        return {"daily": [], "milestones": [], "repeatable": []}

    done = set(progress.get("completed_quests") or [])
    counters = dict(progress.get("quest_progress") or {})

    def rows(items, kind: str) -> list[dict]:
        out = []
        for quest in items:
            qid = str(quest.get("id", ""))
            target = max(1, _int(quest.get("target")))
            if kind == "repeatable":
                current = _int(quest.get("progress"))
            elif qid in done:
                current = target
            else:
                current = _int(counters.get(qid, 0))
            out.append({
                "id": qid,
                "slot": _int(quest.get("slot_index")),
                "name": quest.get("name") or qid,
                "description": quest.get("description") or "",
                "target": target,
                "current": min(current, target),
                "reward": _int(quest.get("reward")),
                "kind": kind,
                "done": current >= target,
            })
        return out

    try:
        daily = rows(get_today_daily_quests(), "daily")
        repeatable = rows(card_economy.get_active_repeatable_quests(progress), "repeatable")
    except Exception as exc:
        print(f"[data] daily quest read failed: {exc}")
        daily, repeatable = [], []
    milestones = rows(BASE_QUESTS, "milestone")
    return {"daily": daily, "milestones": milestones, "repeatable": repeatable}


def claim(quest: dict) -> dict:
    """Claim a finished quest. Returns the rules' answer, or an error string."""
    card_economy, _game_assets, _loader = _engine()
    try:
        if quest.get("kind") == "repeatable":
            return card_economy.claim_repeatable_quest(int(quest.get("slot", 0))) or {}
        return card_economy.claim_quest_reward(str(quest.get("id", ""))) or {}
    except Exception as exc:
        print(f"[data] claim failed for {quest.get('id')}: {exc}")
        return {"error": str(exc)}


def store_items() -> list[dict]:
    """Cosmetics the store sells, with the price and whether they are owned."""
    card_economy, _game_assets, _loader = _engine()
    try:
        import unlockables_data
        from click_effects_data import CLICK_EFFECTS

        unlocked = set(card_economy.get_unlocked_items())
        groups = (
            ("Cardbacks", unlockables_data.CARDBACKS),
            ("Emoji", unlockables_data.EMOJIS),
            ("Logos", unlockables_data.LOGOS),
            ("Effects", CLICK_EFFECTS),
        )
    except Exception as exc:
        print(f"[data] store load failed: {exc}")
        return []

    rows = []
    for kind, items in groups:
        for item in items or []:
            if item.get("unlock_type") != "store":
                continue
            item_id = str(item.get("id", ""))
            if not item_id:
                continue
            rows.append({
                "id": item_id,
                "name": item.get("name") or item_id,
                "kind": kind,
                "price": _int(item.get("price_currency")),
                "owned": unlockables_data.is_unlocked(item_id, unlocked),
            })
    rows.sort(key=lambda row: (row["owned"], row["kind"], row["price"], row["name"].lower()))
    return rows


def buy(item_id: str) -> dict:
    """Buy one store item. Returns the new balance, or an error string."""
    card_economy, _game_assets, _loader = _engine()
    item = next((row for row in store_items() if row["id"] == item_id), None)
    if item is None:
        return {"error": f"No store item {item_id}."}
    if item["owned"]:
        return {"error": f"{item['name']} is already yours."}
    balance = currency()
    if balance < item["price"]:
        return {"error": f"Need {item['price'] - balance} more gold."}
    try:
        balance = card_economy.add_currency(-item["price"])
        card_economy.unlock_item(item_id)
    except Exception as exc:
        print(f"[data] buy failed for {item_id}: {exc}")
        return {"error": str(exc)}
    return {"ok": True, "balance": balance, "name": item["name"]}


def heroines() -> list[dict]:
    """The 35 heroines: name, vibe and how far their affection has come."""
    card_economy, game_assets, _loader = _engine()
    try:
        from gifts_data import get_heroine_vibe, get_vibe_display_name

        affection = card_economy.load_heroine_affection()
        root = ET.fromstring(game_assets.card_db_bytes())
    except Exception as exc:
        print(f"[data] heroine load failed: {exc}")
        return []

    cards = {}
    for node in root.findall("card"):
        number = _int(_text(node, "card_number"))
        if 1 <= number <= 35:
            cards[number] = {
                "name": _text(node, "name") or f"Card {number:03d}",
                "text": " ".join(_text(node, "text").split()),
                "type": _text(node, "card_type") or "HEROINE",
            }

    rows = []
    for number in range(1, 36):
        card = cards.get(number, {"name": f"Card {number:03d}", "text": "", "type": "HEROINE"})
        entry = affection.get(number) or {}
        try:
            vibe = get_vibe_display_name(get_heroine_vibe(number))
        except Exception:
            vibe = get_heroine_vibe(number).title()
        rows.append({
            "number": number,
            "name": card["name"],
            "text": card["text"],
            "type": card["type"],
            "vibe": vibe,
            "progress": _int(entry.get("progress")),
            "claimed": len(entry.get("rewards_claimed") or ()),
        })
    rows.sort(key=lambda row: (-row["progress"], row["number"]))
    return rows


def gift_count() -> int:
    """How many gifts the player holds, ready to give."""
    card_economy, _game_assets, _loader = _engine()
    try:
        inventory = card_economy.load_inventory()
    except Exception as exc:
        print(f"[data] gift count failed: {exc}")
        return 0
    return sum(_int(qty) for item_id, qty in inventory.items() if str(item_id).startswith("gift_"))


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
