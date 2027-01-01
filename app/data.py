"""Data the menus read. No widgets, no engine calls that touch Kivy.

Every function returns plain dicts and numbers so a screen can render without
knowing where the value came from.

    from app import data
    data.decks()            -> [{"id","name","cards","power","readonly"}, ...]
    data.overview()         -> {"currency", "owned", "total", "decks", "opponents"}
"""

from __future__ import annotations

import os
import random
import re
import sys
import xml.etree.ElementTree as ET

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE_DIR = os.path.join(APP_DIR, "engine")
HOLO_ASSET_DIR = os.path.join(APP_DIR, "assets", "holofx")
POWER_ICON_DIR = os.path.join(APP_DIR, "assets", "powers")
MATERIAL_ASSET_DIR = os.path.join(APP_DIR, "assets", "materials")
CARDBACK_ASSET_DIR = os.path.join(APP_DIR, "assets", "cardbacks")
DEFAULT_CARDBACK_ASSET = os.path.join(APP_DIR, "assets", "cardback.jpg")
if ENGINE_DIR not in sys.path:
    sys.path.insert(0, ENGINE_DIR)


def _engine():
    """Import the engine modules lazily, so a screen import stays cheap."""
    import card_economy
    import game_assets
    import load_player_decks

    from app import storage

    # On a phone the saved files must leave the read-only APK first.
    storage.install_writable_paths()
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


def _card_key(card: dict) -> str:
    """A card's identity across sets: SET1 and SET2 share card numbers."""
    set_id = str(card.get("set") or "SET1").upper()
    return f"{set_id}:{_int(card.get('number'))}"


def _key_parts(key) -> tuple[str, int]:
    """Split a card key. A bare number is a SET1 card from an old deck."""
    text = str(key)
    if ":" in text:
        set_id, number = text.split(":", 1)
    else:
        set_id, number = "SET1", text
    return set_id.upper(), _int(number)


def decks(include_defaults: bool = True, mode: str | None = None,
          include_ai: bool = False) -> list[dict]:
    """Player decks first, then the built-in ones. Read-only decks are marked.

    ``mode="sp"`` hides MP player decks. Built-in decks stay in the list.
    ``include_ai=True`` also adds the built-in decks made for AI seats, so
    Local Skirmish can use or face any deck.
    """
    _card_economy, _game_assets, loader = _engine()
    try:
        if include_defaults:
            raw = loader.load_all_decks(mode_filter=mode)
            if include_ai:
                raw = list(raw or []) + list(loader.load_ai_default_decks() or [])
        else:
            raw = loader.load_player_decks()
            if str(mode or "").lower() == "sp":
                raw = [deck for deck in raw
                       if str(deck.get("is_Multiplayer", "No")).lower() != "yes"]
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
    """The cards inside one deck, with the type and colours for a preview."""
    _card_economy, _game_assets, loader = _engine()
    catalog = {_card_key(row): row for row in cards(owned_only=False)}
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
        set_id = str(entry.get("set_identifier") or "SET1").upper()
        key = f"{set_id}:{number}"
        card = catalog.get(key, {})
        rows.append({
            "number": number,
            "set": set_id,
            "name": card.get("name") or f"Card {number}",
            "quantity": _int(entry.get("quantity")),
            "type": str(card.get("type") or "ACTION").upper(),
            "costs": card.get("costs") or {},
            "text": card.get("text") or "",
        })
    rows.sort(key=lambda row: (row["name"].lower(), row["number"]))
    return rows


def _card_from_node(node, default_set: str = "") -> dict | None:
    """One card node in the shape the screens use, or None without a number."""
    number = _int(_text(node, "card_number"))
    if not number:
        return None
    costs = {}
    for key in ("white", "black", "pink", "green", "blue", "yellow"):
        amount = _int(_text(node, f"{key}_cost"))
        if amount:
            costs[key.upper()] = amount
    return {
        "number": number,
        "name": _text(node, "name") or f"Card {number}",
        "type": _text(node, "card_type") or "ACTION",
        "rarity": _text(node, "rarity"),
        "text": " ".join(_text(node, "text").split()),
        "costs": costs,
        "girl_cost": _int(_text(node, "girl_cost")),
        "set": _text(node, "set_identifier") or default_set,
        "owned": 0,
    }


def cards(owned_only: bool = True) -> list[dict]:
    """The card pool from every enabled set, with the player's copy counts."""
    _card_economy, game_assets, _loader = _engine()
    pool: dict[str, dict] = {}
    try:
        from net.card_db_loader import SET_DB_FILES, is_set_enabled
    except Exception as exc:
        print(f"[data] set gate read failed: {exc}")
        SET_DB_FILES = [("SET1", "card_db.xml")]

        def is_set_enabled(_set_id):
            return True

    for set_id, file_name in SET_DB_FILES:
        if not is_set_enabled(set_id):
            continue
        try:
            root = ET.fromstring(game_assets.card_db_bytes(file_name))
        except Exception as exc:
            print(f"[data] card pool read failed for {file_name}: {exc}")
            continue
        for node in root.findall("card"):
            number = _int(_text(node, "card_number"))
            if not number:
                continue
            costs = {}
            for key in ("white", "black", "pink", "green", "blue", "yellow"):
                amount = _int(_text(node, f"{key}_cost"))
                if amount:
                    costs[key.upper()] = amount
            key = f"{set_id}:{number}"
            pool[key] = {
                "number": number,
                "name": _text(node, "name") or f"Card {number}",
                "type": _text(node, "card_type") or "ACTION",
                "rarity": _text(node, "rarity"),
                "text": " ".join(_text(node, "text").split()),
                "costs": costs,
                "girl_cost": _int(_text(node, "girl_cost")),
                "set": set_id.upper(),
                "owned": 0,
            }

    owned: dict[tuple[str, int], int] = {}
    try:
        root = ET.fromstring(game_assets.read_collection_xml())
        for node in root.findall("card"):
            number = _int(node.get("card_number"))
            quantity = _int(node.get("quantity"))
            set_id = (node.get("set_identifier") or "SET1").upper()
            if number and quantity > 0:
                key = (set_id, number)
                owned[key] = owned.get(key, 0) + quantity
    except Exception as exc:
        print(f"[data] collection read failed: {exc}")

    rows = []
    for key, card in pool.items():
        count = owned.get((card.get("set") or "SET1", card["number"]), 0)
        if owned_only and not count:
            continue
        row = dict(card)
        row["owned"] = count
        rows.append(row)
    rows.sort(key=lambda row: (row["name"].lower(), row["set"], row["number"]))
    return rows


def _legal_set_files() -> list[tuple[str, str]]:
    """The (set id, card database file) pairs for the sets players can use now."""
    try:
        from net.card_db_loader import SET_DB_FILES, is_set_enabled

        files = [(str(set_id).upper(), file_name)
                 for set_id, file_name in SET_DB_FILES
                 if is_set_enabled(set_id)]
        if files:
            return files
    except Exception as exc:
        print(f"[data] legal set read failed: {exc}")
    return [("SET1", "card_db.xml")]


def legal_sets() -> list[str]:
    """The set ids the game currently allows in play."""
    _card_economy, _game_assets, _loader = _engine()
    return [set_id for set_id, _file_name in _legal_set_files()]


def glossary_cards() -> list[dict]:
    """Every card in the currently legal sets, sorted by name."""
    _card_economy, game_assets, _loader = _engine()
    rows = []
    for set_id, file_name in _legal_set_files():
        try:
            root = ET.fromstring(game_assets.card_db_bytes(file_name))
        except Exception as exc:
            print(f"[data] card set {set_id} read failed: {exc}")
            continue
        for node in root.findall("card"):
            card = _card_from_node(node, set_id)
            if card is not None:
                rows.append(card)
    rows.sort(key=lambda row: (row["name"].lower(), row["set"], row["number"]))
    return rows


def filter_cards(rows: list[dict], query: str) -> list[dict]:
    """Cards whose name or rule text contains every word in the query."""
    terms = str(query or "").lower().split()
    if not terms:
        return list(rows)
    matched = []
    for card in rows:
        text = f"{card.get('name', '')} {card.get('text', '')}".lower()
        if all(term in text for term in terms):
            matched.append(card)
    return matched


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
            claimed = kind != "repeatable" and qid in done
            if kind == "repeatable":
                current = _int(quest.get("progress"))
            elif claimed:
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
                "reward_type": quest.get("reward_type") or "currency",
                "reward_id": quest.get("reward_id") or "",
                "material_rolls": _int(quest.get("material_rolls")),
                "category": quest.get("category") or "",
                "heroine_card_number": _int(quest.get("heroine_card_number")),
                "kind": kind,
                "done": current >= target,
                "claimed": claimed,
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


PACK_ITEM = "pack_standard"
SILVER_KEY_ITEM = "silver_key"
GOLDEN_KEY_ITEM = "golden_key"
SILVER_KEY_PRICE = 150
SPIN_HEROINE_AFFECTION = 10


def pack_count() -> int:
    """How many unopened packs the player holds."""
    card_economy, _game_assets, _loader = _engine()
    try:
        return _int(card_economy.get_inventory_count(PACK_ITEM))
    except Exception as exc:
        print(f"[data] pack read failed: {exc}")
        return 0


def pack_offer() -> dict:
    """The pack the store sells: its price and how many cards are inside."""
    card_economy, _game_assets, _loader = _engine()
    config = getattr(card_economy, "ECONOMY_CONFIG", {}).get("pack", {}) or {}
    return {
        "id": PACK_ITEM,
        "name": "Card Pack",
        "count": _int(config.get("card_count")) or 7,
        "price": _int(config.get("cost")) or 250,
    }


def buy_pack(count: int = 1) -> dict:
    """Buy one or more packs with gold. Returns the new balance, or an error."""
    card_economy, _game_assets, _loader = _engine()
    offer = pack_offer()
    count = max(1, _int(count))
    total = offer["price"] * count
    balance = currency()
    if balance < total:
        return {"error": f"Need {total - balance} more gold."}
    try:
        balance = card_economy.add_currency(-total)
        held = card_economy.add_inventory_item(PACK_ITEM, count)
    except Exception as exc:
        print(f"[data] buy pack failed: {exc}")
        return {"error": str(exc)}
    return {"ok": True, "balance": int(balance), "held": _int(held),
            "name": offer["name"], "price": total, "count": count,
            "unit_price": offer["price"]}


def open_pack() -> dict:
    """Open one unopened pack: the rules pull its cards and add them to the
    collection. Returns ``{"ok": True, "cards": [...], "left": int}`` or an
    error string. Each card carries ``new``: the collection took a copy.
    """
    card_economy, _game_assets, _loader = _engine()
    try:
        left, took = card_economy.remove_inventory_item(PACK_ITEM, 1)
    except Exception as exc:
        print(f"[data] open pack failed: {exc}")
        return {"error": str(exc)}
    if not took:
        return {"error": "You have no packs to open."}
    try:
        pulled = card_economy.PackOpener().open_pack(enforce_owned_limits=True) or []
    except Exception as exc:
        print(f"[data] pack pull failed: {exc}")
        # An unopened pack must not vanish when the pull fails.
        card_economy.add_inventory_item(PACK_ITEM, 1)
        return {"error": "The pack could not be opened. Try again."}

    rows = []
    for card in pulled:
        # Add one at a time so the rules say which cards were new.
        summary = card_economy.add_cards_to_collection([card]) or {}
        cost = dict(card.get("mana_cost") or {})
        rows.append({
            "number": _int(card.get("card_number")),
            "name": str(card.get("name") or "Card"),
            "type": str(card.get("card_type") or "ACTION").upper(),
            "rarity": str(card.get("rarity") or "").upper(),
            "text": " ".join(str(card.get("text") or "").split()),
            "costs": {key: _int(value) for key, value in cost.items()
                      if key != "GIRL" and _int(value)},
            "girl_cost": _int(cost.get("GIRL")),
            "new": _int(summary.get("added")) > 0,
        })
    try:
        card_economy.increment_quest_progress("open_packs", 1)
    except Exception as exc:
        print(f"[data] pack quest failed: {exc}")
    return {"ok": True, "cards": rows, "left": _int(left), "balance": currency()}


MIXER_NAME = "Mixer Bundle"


def mixer_offer() -> dict:
    """The Mixer Bundle the store sells: its price and draft rules."""
    card_economy, _game_assets, _loader = _engine()
    config = getattr(card_economy, "ECONOMY_CONFIG", {}).get("draft", {}) or {}
    return {
        "name": MIXER_NAME,
        "price": _int(config.get("cost")) or 1500,
        "count": _int(config.get("card_count")) or 15,
        "choices": _int(config.get("choices_per_round")) or 3,
        "guaranteed_heroine": bool(config.get("guaranteed_heroine", True)),
    }


def start_mixer() -> dict:
    """Charge for a Mixer Bundle. Returns the new balance, or an error."""
    card_economy, _game_assets, _loader = _engine()
    offer = mixer_offer()
    balance = currency()
    if balance < offer["price"]:
        return {"error": f"Need {offer['price'] - balance} more gold."}
    try:
        balance = card_economy.add_currency(-offer["price"])
    except Exception as exc:
        print(f"[data] start mixer failed: {exc}")
        return {"error": str(exc)}
    return {"ok": True, "balance": int(balance), "price": offer["price"]}


def new_mixer_draft():
    """A fresh Mixer draft session. Cards are added only on finish."""
    card_economy, _game_assets, _loader = _engine()
    offer = mixer_offer()
    return card_economy.DraftState(
        total_picks=offer["count"],
        choices_per_round=offer["choices"],
        guaranteed_heroine=offer["guaranteed_heroine"],
    )


def _owned_counts() -> dict:
    """Collection copy counts keyed by (set id, card number)."""
    _card_economy, game_assets, _loader = _engine()
    counts: dict = {}
    try:
        root = ET.fromstring(game_assets.read_collection_xml())
        for node in root.findall("card"):
            number = _int(node.get("card_number"))
            quantity = _int(node.get("quantity"))
            set_id = (node.get("set_identifier") or "SET1").upper()
            if number and quantity > 0:
                counts[(set_id, number)] = counts.get((set_id, number), 0) + quantity
    except Exception as exc:
        print(f"[data] collection read failed: {exc}")
    return counts


def _mixer_card_row(card: dict) -> dict:
    """One Mixer choice or pick in the shape the phone screens use."""
    cost = dict(card.get("mana_cost") or {})
    return {
        "number": _int(card.get("card_number")),
        "set": str(card.get("set_identifier") or "SET1").upper(),
        "name": str(card.get("name") or "Card"),
        "type": str(card.get("card_type") or "ACTION").upper(),
        "rarity": str(card.get("rarity") or "").upper(),
        "text": " ".join(str(card.get("text") or "").split()),
        "costs": {key: _int(value) for key, value in cost.items()
                  if key != "GIRL" and _int(value)},
        "girl_cost": _int(cost.get("GIRL")),
    }


def mixer_choice_rows(cards: list) -> list[dict]:
    """Normalise offered cards and add the player's copy count."""
    owned = _owned_counts()
    rows = []
    for card in cards or []:
        row = _mixer_card_row(card)
        row["owned"] = owned.get((row["set"], row["number"]), 0)
        rows.append(row)
    return rows


def mixer_pick(state, card_number: int, set_identifier: str,
               choices: list) -> dict | None:
    """Lock one offered card into the draft. Returns the card, or None."""
    try:
        selected = state.pick_choice(int(card_number), choices,
                                     set_identifier=str(set_identifier or "SET1"))
    except Exception as exc:
        print(f"[data] mixer pick failed: {exc}")
        return None
    return _mixer_card_row(selected) if selected else None


def mixer_finish(picks: list) -> dict:
    """Add the picks to the collection, refund maxed copies, count the quest."""
    card_economy, _game_assets, _loader = _engine()
    try:
        summary = card_economy.add_cards_to_collection(list(picks or [])) or {}
        rates = getattr(card_economy, "RARITY_REFUND_RATES", {}) or {}
        refund = 0
        for skipped in summary.get("skipped_cards") or []:
            rarity = str(skipped.get("rarity") or "C").upper()
            refund += _int(rates.get(rarity))
        if refund > 0:
            card_economy.add_currency(refund)
        card_economy.increment_quest_progress("draft_complete", 1)
    except Exception as exc:
        print(f"[data] mixer finish failed: {exc}")
        return {"error": str(exc)}
    return {"ok": True, "added": _int(summary.get("added")),
            "skipped": _int(summary.get("skipped")), "refund": refund,
            "balance": currency()}


def silver_key_offer() -> dict:
    """The Silver Key the store sells: its price in gold."""
    card_economy, _game_assets, _loader = _engine()
    config = getattr(card_economy, "ECONOMY_CONFIG", {}).get("silver_key", {}) or {}
    return {
        "id": SILVER_KEY_ITEM,
        "name": "Silver Key",
        "price": _int(config.get("cost")) or SILVER_KEY_PRICE,
    }


def silver_key_count() -> int:
    """How many Silver Keys the player holds."""
    card_economy, _game_assets, _loader = _engine()
    try:
        return _int(card_economy.get_inventory_count(SILVER_KEY_ITEM))
    except Exception as exc:
        print(f"[data] silver key read failed: {exc}")
        return 0


def golden_key_count() -> int:
    """How many Golden Keys the player holds."""
    card_economy, _game_assets, _loader = _engine()
    try:
        return _int(card_economy.get_inventory_count(GOLDEN_KEY_ITEM))
    except Exception as exc:
        print(f"[data] golden key read failed: {exc}")
        return 0


def buy_silver_key(count: int = 1) -> dict:
    """Buy one or more Silver Keys with gold. Returns the balance, or an error."""
    card_economy, _game_assets, _loader = _engine()
    offer = silver_key_offer()
    count = max(1, _int(count))
    total = offer["price"] * count
    balance = currency()
    if balance < total:
        return {"error": f"Need {total - balance} more gold."}
    try:
        balance = card_economy.add_currency(-total)
        held = card_economy.add_inventory_item(SILVER_KEY_ITEM, count)
    except Exception as exc:
        print(f"[data] buy silver key failed: {exc}")
        return {"error": str(exc)}
    return {"ok": True, "balance": int(balance), "held": _int(held),
            "name": offer["name"], "price": total, "count": count,
            "unit_price": offer["price"]}


def _gift_summary(item_id: str) -> dict | None:
    """Gift details for a spin prize, or None when the item is unknown."""
    try:
        from gifts_data import get_gift_or_fallback, get_vibe_display_name

        gift = get_gift_or_fallback(item_id)
        if not gift:
            return None
        return {
            "id": str(gift.get("id") or item_id),
            "name": str(gift.get("name") or "Lucky Gift"),
            "tier": _int(gift.get("tier")),
            "vibe": get_vibe_display_name(str(gift.get("vibe") or "")),
            "affection": _int(gift.get("affection_pct")),
        }
    except Exception as exc:
        print(f"[data] gift summary failed: {exc}")
        return None


def _settle_spin_prize(card_economy, result: dict, key_item: str,
                       key_name: str) -> dict:
    """Grant one spin result and return the prize details, or an error."""
    item_id = str(result.get("item_id") or "nothing")
    quantity = max(0, _int(result.get("quantity")))
    gift = None
    heroine = None
    if item_id == "nothing" or quantity <= 0:
        quantity = 0
    elif item_id == "material_roll":
        try:
            import crafting
            crafting.grant_roll(result.get("materials") or {})
        except Exception as exc:
            print(f"[data] spin materials failed: {exc}")
    elif item_id.startswith("heroine_"):
        number = _int(item_id.split("_", 1)[1])
        card = next((row for row in cards(owned_only=False)
                     if row["number"] == number), None)
        if card is None:
            card_economy.add_inventory_item(key_item, 1)
            return {"error": f"That heroine card was not found. Your {key_name} was put back."}
        summary = card_economy.add_cards_to_collection([{
            "card_number": number,
            "set_identifier": card.get("set") or "SET1",
            "rarity": card.get("rarity") or "S",
        }]) or {}
        affection = int(card_economy.add_heroine_affection(
            number, SPIN_HEROINE_AFFECTION))
        heroine = {
            "number": number,
            "name": card["name"],
            "added": _int(summary.get("added")) > 0,
            "affection": affection,
        }
    else:
        card_economy.add_inventory_item(item_id, quantity)
        if item_id.startswith("gift_"):
            gift = _gift_summary(item_id)
    return {"item_id": item_id, "quantity": quantity,
            "gift": gift, "heroine": heroine}


def silver_spin() -> dict:
    """Spend one Silver Key on the spin and grant its pack, gift or key."""
    card_economy, _game_assets, _loader = _engine()
    try:
        _left, took = card_economy.remove_inventory_item(SILVER_KEY_ITEM, 1)
    except Exception as exc:
        print(f"[data] silver spin key failed: {exc}")
        return {"error": str(exc)}
    if not took:
        return {"error": "You have no Silver Keys. Buy one in the Store."}

    try:
        result = card_economy.spin_silver_key() or {}
    except Exception as exc:
        print(f"[data] silver spin failed: {exc}")
        try:
            card_economy.add_inventory_item(SILVER_KEY_ITEM, 1)
        except Exception:
            pass
        return {"error": "The Silver Spin could not run. Your key was put back."}

    try:
        settled = _settle_spin_prize(card_economy, result, SILVER_KEY_ITEM, "Silver Key")
    except Exception as exc:
        print(f"[data] silver spin reward failed: {exc}")
        try:
            card_economy.add_inventory_item(SILVER_KEY_ITEM, 1)
        except Exception:
            pass
        return {"error": "The prize could not be saved. Your key was put back."}
    if settled.get("error"):
        return settled

    item_id = settled["item_id"]
    quantity = settled["quantity"]
    return {
        "ok": True,
        "key_type": "silver",
        "item_id": item_id,
        "item_name": str(result.get("item_name") or "Nothing"),
        "quantity": quantity,
        "tier": _int(result.get("tier")),
        "is_win": bool(result.get("is_win")) and item_id != "nothing" and quantity > 0,
        "reels": [str(s) for s in (result.get("reel_symbols") or [])],
        "reel_stops": list(result.get("reel_stops") or []),
        "gift": settled["gift"],
        "heroine": settled["heroine"],
        "keys_left": silver_key_count(),
        "golden_keys_left": golden_key_count(),
        "packs_left": pack_count(),
        "balance": currency(),
    }


def golden_key_spin() -> dict:
    """Spend one Golden Key on a spin. Every Golden Key wins a prize."""
    card_economy, _game_assets, _loader = _engine()
    try:
        _left, took = card_economy.remove_inventory_item(GOLDEN_KEY_ITEM, 1)
    except Exception as exc:
        print(f"[data] golden key spin key failed: {exc}")
        return {"error": str(exc)}
    if not took:
        return {"error": "You have no Golden Keys. Win AI matches or the Court Cup to earn one."}

    try:
        result = card_economy.spin_golden_key() or {}
    except Exception as exc:
        print(f"[data] golden key spin failed: {exc}")
        try:
            card_economy.add_inventory_item(GOLDEN_KEY_ITEM, 1)
        except Exception:
            pass
        return {"error": "The Gold Key Spin could not run. Your key was put back."}

    try:
        settled = _settle_spin_prize(card_economy, result, GOLDEN_KEY_ITEM, "Golden Key")
    except Exception as exc:
        print(f"[data] golden key spin reward failed: {exc}")
        try:
            card_economy.add_inventory_item(GOLDEN_KEY_ITEM, 1)
        except Exception:
            pass
        return {"error": "The prize could not be saved. Your key was put back."}
    if settled.get("error"):
        return settled

    item_id = settled["item_id"]
    quantity = settled["quantity"]
    symbol = _golden_reel_symbol(item_id)
    return {
        "ok": True,
        "key_type": "golden",
        "item_id": item_id,
        "item_name": str(result.get("item_name") or "Nothing"),
        "quantity": quantity,
        "tier": _int(result.get("tier")),
        "is_win": item_id != "nothing" and quantity > 0,
        "reels": [symbol, symbol, symbol],
        "reel_stops": [0, 0, 0],
        "gift": settled["gift"],
        "heroine": settled["heroine"],
        "keys_left": silver_key_count(),
        "golden_keys_left": golden_key_count(),
        "packs_left": pack_count(),
        "balance": currency(),
    }


def _golden_reel_symbol(item_id: str) -> str:
    """The reel symbol the Gold Key Spin shows for its prize."""
    if item_id.startswith("gift_"):
        return "G"
    if item_id.startswith("heroine_"):
        return "H"
    if item_id in (SILVER_KEY_ITEM, GOLDEN_KEY_ITEM):
        return "K"
    if item_id == "mixer_bundle_ticket":
        return "M"
    if item_id in ("inv_clickfxtix", "clickfx_ticket"):
        return "C"
    return "P"


def spend(amount: int) -> int:
    """Take gold. Returns the new balance."""
    card_economy, _game_assets, _loader = _engine()
    return int(card_economy.add_currency(-int(amount)))


def add_gold(amount: int) -> int:
    """Add gold. Returns the new balance."""
    card_economy, _game_assets, _loader = _engine()
    return int(card_economy.add_currency(int(amount)))


def add_item(item_id: str, quantity: int = 1) -> int:
    """Put items in the inventory. Returns how many the player holds now."""
    card_economy, _game_assets, _loader = _engine()
    return int(card_economy.add_inventory_item(item_id, int(quantity)))


def power_icon(power_id: str) -> str:
    """Phone asset path for a power's symbol, or "" when it has none."""
    try:
        import deck_power_loader

        filename = deck_power_loader.icon_filename(
            deck_power_loader.resolve_power(power_id))
    except Exception:
        return ""
    if not filename:
        return ""
    path = os.path.join(POWER_ICON_DIR, filename)
    return path if os.path.exists(path) else ""


def deck_powers() -> list[dict]:
    """The deck powers a player deck may use: name, display name, rule text."""
    _card_economy, _game_assets, _loader = _engine()
    try:
        import deck_power_loader

        rows = []
        for name in deck_power_loader.power_names():
            if deck_power_loader.is_ai_only(name):
                continue  # boss powers belong to the AI
            rows.append({
                "id": name,
                "name": deck_power_loader.display_name(name),
                "text": deck_power_loader.text_of(name),
                "icon": power_icon(name),
                # The cost draws as colour-coded rows in the match deck sheet.
                "cost": dict(deck_power_loader.cost_of(name) or {}),
            })
    except Exception as exc:
        print(f"[data] deck power load failed: {exc}")
        return []
    rows.sort(key=lambda row: row["name"].lower())
    return rows


def deck_detail(deck_id: str) -> dict:
    """One deck as the builder edits it: name, power, and card numbers."""
    _card_economy, _game_assets, loader = _engine()
    try:
        decks = loader.load_all_decks()
    except Exception as exc:
        print(f"[data] deck read failed: {exc}")
        return {}
    for deck in decks or []:
        if str(deck.get("deck_id")) != str(deck_id):
            continue
        cards: dict[str, int] = {}
        for entry in deck.get("cards") or []:
            number = _int(entry.get("card_number"))
            quantity = _int(entry.get("quantity"))
            set_id = str(entry.get("set_identifier") or "SET1").upper()
            if number and quantity:
                key = f"{set_id}:{number}"
                cards[key] = cards.get(key, 0) + quantity
        return {
            "id": str(deck.get("deck_id")),
            "name": deck.get("deck_name") or "",
            "power": deck.get("deck_fx") or "",
            "readonly": bool(deck.get("is_readonly")),
            "multiplayer": str(deck.get("is_Multiplayer", "No")).lower() == "yes",
            "cards": cards,
        }
    return {}


def deck_issues(card_counts: dict, mode: str = "sp",
                pool: list[dict] | None = None) -> list[str]:
    """Rule problems with a deck list. SP lists also need owned copies."""
    rows = pool if pool is not None else cards(owned_only=False)
    by_key = {_card_key(row): row for row in rows}
    mp = str(mode or "sp").lower() in ("mp", "multiplayer")
    issues: list[str] = []
    total = sum(max(0, int(qty)) for qty in card_counts.values())
    if total != 40:
        issues.append(f"A deck needs exactly 40 cards. This one has {total}.")
    heroine_count = 0
    heroine_cost = 0
    for key, qty in sorted(card_counts.items(), key=lambda item: str(item[0])):
        qty = int(qty)
        if qty <= 0:
            continue
        set_id, number = _key_parts(key)
        card = by_key.get(f"{set_id}:{number}")
        if card is None:
            issues.append(f"Card {set_id}:{number} is not in the card pool.")
            continue
        name = str(card.get("name") or f"Card {number}")
        kind = str(card.get("type") or "").upper()
        cap = 1 if kind == "HEROINE" else 4
        if qty > cap:
            if cap == 1:
                issues.append(f"{name}: a Heroine can only have 1 copy.")
            else:
                issues.append(f"{name}: at most 4 copies of a card.")
        if not mp:
            owned = int(card.get("owned") or 0)
            if owned <= 0:
                issues.append(f"{name} is not owned in SP.")
            elif qty > owned:
                issues.append(f"{name}: only {owned} owned in SP.")
        if kind == "HEROINE":
            heroine_count += qty
            heroine_cost += sum(int(value or 0)
                                for value in (card.get("costs") or {}).values())
    if heroine_count != 4:
        issues.append(f"Need exactly 4 Heroines. This deck has {heroine_count}.")
    elif heroine_cost < 13:
        issues.append(f"Heroines need at least 13 mana cost in total "
                      f"(this deck has {heroine_cost}).")
    return issues


CARD_TYPE_ORDER = ("HEROINE", "ACTION", "EVENT", "ITEM", "CHARM")
RARITY_ORDER = ("S+", "S", "A", "B", "C")
MANA_CURVE_BINS = ("0", "1", "2", "3", "4", "5", "6+")
HEROINE_COST_MINIMUM = 13

# Words an Item uses to name the mana it makes.
ITEM_MANA_WORDS = (
    ("WHITE", "white"),
    ("BLACK", "black"),
    ("BLUE", "blue"),
    ("GREEN", "green"),
    ("PINK", "pink"),
    ("YELLOW", "yellow"),
    ("VIOLET", "violet"),
)


def item_mana_colours(text: str) -> list[str]:
    """Mana colours an Item's rules text names, in a stable order."""
    lowered = str(text or "").lower()
    return [colour for colour, word in ITEM_MANA_WORDS
            if re.search(rf"\b{word}\b", lowered)]


def item_generated_mana_colours(text: str) -> list[str]:
    """Mana colours an Item adds to the pool, in a stable order.

    A sentence about Mana Capacity does not count: it raises how much mana a
    colour can hold, and gives no mana to spend now.
    """
    clauses = re.split(r"(?<=[.!?])\s+", str(text or ""))
    gives = " ".join(clause for clause in clauses if "capacity" not in clause.lower())
    return item_mana_colours(gives)


def item_capacity_colours(text: str) -> list[str]:
    """Mana colours an Item raises the Capacity of, in a stable order.

    Only a sentence about Mana Capacity counts: it says what the Item holds,
    not what it gives to spend now.
    """
    clauses = re.split(r"(?<=[.!?])\s+", str(text or ""))
    raises = " ".join(clause for clause in clauses if "capacity" in clause.lower())
    return item_mana_colours(raises)


def deck_stats(card_counts: dict, pool: list[dict] | None = None) -> dict:
    """Numbers for the deck builder: types, mana pips, curve and heroines.

    A card with no printed mana cost (an Item or Charm) counts in the 0 cost
    bin. The average cost only counts cards that have a printed mana cost.
    """
    rows = pool if pool is not None else cards(owned_only=False)
    by_key = {_card_key(row): row for row in rows}
    stats = {
        "total": 0,
        "unique": 0,
        "types": {},
        "rarities": {},
        "heroines": 0,
        "heroine_cost": 0,
        "mana": {},
        "mana_cards": {},
        "mana_total": 0,
        "mana_sources": {},
        "mana_source_items": 0,
        "curve": {label: 0 for label in MANA_CURVE_BINS},
        "paid": 0,
        "free": 0,
        "cost_sum": 0,
        "average_cost": 0.0,
        "girl_cards": 0,
        "girl_total": 0,
        "max_girl": 0,
    }
    for key, qty in (card_counts or {}).items():
        qty = _int(qty)
        if qty <= 0:
            continue
        stats["total"] += qty
        stats["unique"] += 1
        set_id, number = _key_parts(key)
        card = by_key.get(f"{set_id}:{number}")
        if card is None:
            stats["curve"]["0"] += qty
            stats["free"] += qty
            continue
        kind = str(card.get("type") or "CARD").upper()
        rarity = str(card.get("rarity") or "").upper()
        stats["types"][kind] = stats["types"].get(kind, 0) + qty
        if rarity:
            stats["rarities"][rarity] = stats["rarities"].get(rarity, 0) + qty
        if kind == "ITEM":
            produced = item_mana_colours(card.get("text"))
            if produced:
                stats["mana_source_items"] += qty
            for colour in produced:
                stats["mana_sources"][colour] = (
                    stats["mana_sources"].get(colour, 0) + qty)
        cost = 0
        for name, amount in (card.get("costs") or {}).items():
            amount = _int(amount)
            if amount <= 0:
                continue
            cost += amount
            colour = str(name).upper()
            stats["mana"][colour] = stats["mana"].get(colour, 0) + amount * qty
            stats["mana_total"] += amount * qty
            stats["mana_cards"][colour] = stats["mana_cards"].get(colour, 0) + qty
        if kind == "HEROINE":
            stats["heroines"] += qty
            stats["heroine_cost"] += cost * qty
        if cost > 0:
            label = "6+" if cost >= 6 else str(cost)
            stats["curve"][label] = stats["curve"].get(label, 0) + qty
            stats["paid"] += qty
            stats["cost_sum"] += cost * qty
        else:
            stats["curve"]["0"] += qty
            stats["free"] += qty
        girl = _int(card.get("girl_cost"))
        if girl > 0:
            stats["girl_cards"] += qty
            stats["girl_total"] += girl * qty
            stats["max_girl"] = max(stats["max_girl"], girl)
    if stats["paid"]:
        stats["average_cost"] = round(stats["cost_sum"] / stats["paid"], 2)
    return stats


def save_deck(deck_id: str | None, name: str, power: str,
              cards: dict[int, int], multiplayer: bool = False) -> dict:
    """Write one player deck. Returns ``{"ok": True, "id": ...}`` or an error."""
    _card_economy, game_assets, _loader = _engine()
    total = sum(int(qty) for qty in cards.values())
    if total != 40:
        return {"error": f"A deck needs exactly 40 cards. This one has {total}."}
    if not str(name or "").strip():
        return {"error": "Give the deck a name first."}
    issues = deck_issues(cards, "mp" if multiplayer else "sp")
    if issues:
        return {"error": issues[0]}
    try:
        import deck_power_loader

        power_name = deck_power_loader.resolve_player_power(power)
        root = ET.fromstring(game_assets.read_player_decks_xml())
        wanted = str(deck_id) if deck_id else _next_deck_id(root)
        node = None
        for deck in root.findall("deck"):
            if str(deck.get("deck_id")) == wanted and str(deck.get("player_id")) == "1":
                node = deck
                break
        if node is None:
            node = ET.SubElement(root, "deck")  # a new deck, appended last
        node.set("deck_id", wanted)
        node.set("player_id", "1")
        node.set("deck_name", str(name).strip()[:24])
        node.set("is_Multiplayer", "Yes" if multiplayer else "No")
        for child in list(node):
            node.remove(child)
        ET.SubElement(node, "deck_fx", {"name": power_name})
        for key in sorted(cards, key=str):
            quantity = int(cards[key])
            if quantity <= 0:
                continue
            set_id, number = _key_parts(key)
            ET.SubElement(node, "card", {"card_number": str(number),
                                         "quantity": str(quantity),
                                         "set_identifier": set_id})
        game_assets.write_player_decks_xml(
            ET.tostring(root, encoding="utf-8", xml_declaration=True))
    except Exception as exc:
        print(f"[data] deck save failed: {exc}")
        return {"error": f"The deck could not be saved: {exc}"}
    return {"ok": True, "id": wanted}


def _next_deck_id(root) -> str:
    """A deck id no saved deck uses. Player decks start at 2001."""
    used = []
    for node in root.findall("deck"):
        try:
            used.append(int(node.get("deck_id") or 0))
        except (TypeError, ValueError):
            continue
    return str(max(max(used, default=0), 2000) + 1)


def match_reward(deck_id: str, opponent: dict, won: bool, heroines_played: int,
                 sp_progress: bool = True) -> dict:
    """Pay a finished match: gold for the result, and a drop after a win.

    The rules decide the numbers; this only calls them in the order the desktop
    does. ``sp_progress=False`` keeps the gold, item and quest progress, but
    skips the zone progress that marks an SP opponent defeated.
    Returns ``{"gold": int, "item": dict | None, "balance": int}``.
    """
    card_economy, _game_assets, loader = _engine()
    result = "win" if won else "loss"
    gold = 0
    try:
        gold = int(card_economy.calculate_match_reward(result, max(0, int(heroines_played))))
        card_economy.add_currency(gold)
    except Exception as exc:
        print(f"[data] match gold failed: {exc}")

    item = None
    golden_key = 0
    opponent = opponent or {}
    if won:
        try:
            all_decks = list(loader.load_all_decks()) + list(
                loader.load_ai_default_decks())
            deck = next((d for d in all_decks
                         if str(d.get("deck_id")) == str(deck_id)), None)
            if deck:
                rolled = card_economy.roll_match_item(deck, opponent)
                if rolled:
                    card_economy.add_inventory_item(rolled["item_id"],
                                                    int(rolled.get("quantity", 1) or 1))
                    item = rolled
        except Exception as exc:
            print(f"[data] match drop failed: {exc}")
        if sp_progress:
            # A small chance at a Golden Key after a single-player win.
            try:
                drop_rate = float(getattr(card_economy, "KEY_DROP_RATE", 0.05) or 0.05)
                if random.random() < drop_rate:
                    card_economy.add_inventory_item(GOLDEN_KEY_ITEM, 1)
                    golden_key = 1
            except Exception as exc:
                print(f"[data] golden key drop failed: {exc}")
            try:
                opponent_id = opponent.get("id")
                if opponent_id not in (None, ""):
                    card_economy.mark_opponent_defeated(int(opponent_id))
            except Exception as exc:
                print(f"[data] defeat record failed: {exc}")
        else:
            # A skirmish win still counts for defeat quests, but it does not
            # beat a zone rival or open the next zone.
            try:
                card_economy.increment_quest_progress("defeat_opponents", 1)
            except Exception as exc:
                print(f"[data] skirmish quest progress failed: {exc}")
    materials = None
    try:
        import crafting
        # Single Player uses the opponent's two colours; skirmish is random.
        opponent_id = (opponent or {}).get("id") if sp_progress else None
        display = crafting.roll_and_grant(opponent_id=opponent_id)
        if display.get("items"):
            materials = display
    except Exception as exc:
        print(f"[data] match materials failed: {exc}")
    return {"gold": gold, "item": item, "golden_key": golden_key,
            "balance": currency(), "materials": materials}


def deck_cards_for_network(deck_id: str) -> list[dict]:
    """Cards in one deck in the shape the relay sends to an opponent: number, count, set."""
    _card_economy, game_assets, _loader = _engine()
    blobs = []
    try:
        blobs.append(game_assets.read_player_decks_xml())
    except Exception:
        pass
    try:
        blobs.append(game_assets.default_decks_bytes())
    except Exception:
        pass
    for blob in blobs:
        try:
            root = ET.fromstring(blob)
        except Exception:
            continue
        for node in root.iter("deck"):
            if str(node.get("deck_id", "")) != str(deck_id):
                continue
            rows = []
            for card in node.findall("card"):
                number = _int(card.get("card_number"))
                quantity = _int(card.get("quantity")) or 1
                if number > 0:
                    rows.append({
                        "card_number": number,
                        "quantity": max(1, quantity),
                        "set_identifier": str(card.get("set_identifier") or "SET1").upper(),
                    })
            if rows:
                return rows
    return []


def current_icon() -> str:
    """The equipped player icon id, or empty if none is set."""
    card_economy, _game_assets, _loader = _engine()
    try:
        return str(card_economy.load_player_progress().get("current_icon", "") or "")
    except Exception:
        return ""


# ── Card backs ──────────────────────────────────────────────────────────────

def _cardback_asset_path(cardback_id: str) -> str:
    """Phone art for one card back, falling back to the default back."""
    if cardback_id:
        path = os.path.join(CARDBACK_ASSET_DIR, f"{cardback_id}.jpg")
        if os.path.exists(path):
            return path
    if os.path.exists(DEFAULT_CARDBACK_ASSET):
        return DEFAULT_CARDBACK_ASSET
    return ""


def cardbacks() -> list[dict]:
    """Every card back the rules know, with owned/equipped state and price."""
    card_economy, _game_assets, _loader = _engine()
    try:
        import unlockables_data

        progress = card_economy.load_player_progress()
        unlocked = set(progress.get("unlocked_items") or set())
        equipped = str(progress.get("current_cardback") or "cb_default")
    except Exception as exc:
        print(f"[data] cardback read failed: {exc}")
        return []
    rows = []
    for item in unlockables_data.CARDBACKS:
        item_id = str(item.get("id") or "")
        if not item_id:
            continue
        asset = os.path.join(CARDBACK_ASSET_DIR, f"{item_id}.jpg")
        if not os.path.exists(asset):
            # No phone art yet (cb_ug8 has no source art upstream).
            continue
        rows.append({
            "id": item_id,
            "name": str(item.get("name") or "Card Back"),
            "unlock_type": str(item.get("unlock_type") or "store"),
            "price": _int(item.get("price_currency")) or 1000,
            "description": str(item.get("description") or ""),
            "owned": unlockables_data.is_unlocked(item_id, unlocked),
            "equipped": item_id == equipped,
            "asset": asset,
        })
    return rows


def equipped_cardback_id() -> str:
    """The equipped card back id, defaulting to cb_default."""
    card_economy, _game_assets, _loader = _engine()
    try:
        return str(card_economy.load_equipped_cardback() or "cb_default")
    except Exception:
        return "cb_default"


def equipped_cardback_name() -> str:
    """The name of the equipped card back, for menu subtitles."""
    equipped = equipped_cardback_id()
    for row in cardbacks():
        if row["id"] == equipped:
            return row["name"]
    return "Default Cardback"


def equipped_cardback_path() -> str:
    """Image of the equipped card back, ready for the board's deck pile."""
    return _cardback_asset_path(equipped_cardback_id())


def buy_cardback(cardback_id: str) -> dict:
    """Buy one card back with gold and equip it. Returns ok/balance, or error."""
    card_economy, _game_assets, _loader = _engine()
    item = next((row for row in cardbacks() if row["id"] == cardback_id), None)
    if item is None:
        return {"error": "That card back is not in the store."}
    if item["owned"]:
        return {"error": f"{item['name']} is already owned."}
    if item["unlock_type"] != "store":
        return {"error": f"{item['name']} is a quest reward."}
    price = int(item["price"])
    balance = currency()
    if balance < price:
        return {"error": f"Need {price - balance} more gold."}
    try:
        balance = card_economy.add_currency(-price)
        card_economy.unlock_item(cardback_id)
        card_economy.save_equipped_cardback(cardback_id)
    except Exception as exc:
        print(f"[data] cardback buy failed: {exc}")
        try:
            card_economy.add_currency(price)
        except Exception:
            pass
        return {"error": f"The card back could not be bought: {exc}"}
    return {"ok": True, "balance": int(balance), "id": cardback_id,
            "name": item["name"], "price": price}


def equip_cardback(cardback_id: str) -> dict:
    """Equip a card back the player owns. Returns ok, or an error string."""
    card_economy, _game_assets, _loader = _engine()
    item = next((row for row in cardbacks() if row["id"] == cardback_id), None)
    if item is None:
        return {"error": "That card back was not found."}
    if not item["owned"]:
        return {"error": f"Buy {item['name']} first."}
    try:
        card_economy.save_equipped_cardback(cardback_id)
    except Exception as exc:
        print(f"[data] cardback equip failed: {exc}")
        return {"error": f"The card back could not be equipped: {exc}"}
    return {"ok": True, "id": cardback_id, "name": item["name"]}


def network_match_reward(won: bool, heroines_played: int,
                          allow_materials: bool = True) -> dict:
    """Pay gold for an online match. No item drops or rival records are touched.

    A completed match also rolls random-colour crafting materials, unless it
    ended in a forfeit or surrender (`allow_materials=False`).
    """
    card_economy, _game_assets, _loader = _engine()
    gold = 0
    try:
        gold = int(card_economy.calculate_match_reward(
            "win" if won else "loss", max(0, int(heroines_played))))
        card_economy.add_currency(gold)
    except Exception as exc:
        print(f"[data] network match gold failed: {exc}")
    materials = None
    if allow_materials:
        try:
            import crafting
            display = crafting.roll_and_grant(opponent_id=None)
            if display.get("items"):
                materials = display
        except Exception as exc:
            print(f"[data] network match materials failed: {exc}")
    return {"gold": gold, "balance": currency(), "materials": materials}


def material_icon(material_id: str) -> str:
    """Path to a material icon on the phone, or empty when the file is missing."""
    try:
        import crafting_loader
        filename = crafting_loader.icon_filename(material_id)
    except Exception:
        filename = ""
    if not filename:
        return ""
    path = os.path.join(MATERIAL_ASSET_DIR, filename)
    return path if os.path.exists(path) else ""


def crafting_state() -> dict:
    """Everything the Crafting screen needs: counts, recipes, unlocks, held gifts."""
    card_economy, _game_assets, _loader = _engine()
    try:
        import crafting
        import crafting_loader
        from gifts_data import get_gift_or_fallback
    except Exception as exc:
        print(f"[data] crafting rules missing: {exc}")
        return {"materials": [], "recipes": [], "tiers": [], "gifts": []}
    try:
        counts = crafting.material_counts()
    except Exception as exc:
        print(f"[data] material counts failed: {exc}")
        counts = {}
    materials = []
    for material in crafting_loader.materials():
        materials.append({
            "id": material["id"],
            "name": material["name"],
            "short": crafting.short_name(material["id"]),
            "kind": material["kind"],
            "colour": material.get("colour") or "",
            "count": _int(counts.get(material["id"], 0)),
            "icon": material_icon(material["id"]),
        })
    recipes = []
    for recipe in crafting.recipes():
        try:
            max_qty = int(crafting.max_craftable(recipe["gift_id"]))
            ok, reason = crafting.can_craft(recipe["gift_id"], 1)
            unlocked = bool(crafting.tier_unlocked(recipe["tier"]))
            lock_text = "" if unlocked else crafting.locked_reason(recipe["tier"])
        except Exception as exc:
            print(f"[data] recipe state failed: {exc}")
            max_qty, ok, reason, unlocked, lock_text = 0, False, "", False, ""
        recipes.append({
            "id": recipe["gift_id"],
            "name": recipe["name"],
            "tier": recipe["tier"],
            "colour": recipe["colour"],
            "base_cost": recipe["cost"]["base"],
            "colour_cost": recipe["cost"]["colour"],
            "held": 0,
            "max": max_qty,
            "ok": bool(ok),
            "reason": reason,
            "unlocked": unlocked,
            "lock_text": lock_text,
            "icon": material_icon(recipe["colour_id"]),
        })
    try:
        inventory = card_economy.load_inventory() or {}
    except Exception:
        inventory = {}
    for recipe in recipes:
        recipe["held"] = _int(inventory.get(recipe["id"], 0))
    try:
        gifts = [g for g in inventory if str(g).startswith("gift_") and _int(inventory.get(g)) > 0]
    except Exception:
        gifts = []
    held = []
    for item_id in sorted(gifts):
        gift = get_gift_or_fallback(item_id)
        if not gift or gift.get("tier") not in crafting_loader.TIERS:
            continue
        returns = crafting_loader.dismantle_return(gift["tier"])
        held.append({
            "id": item_id,
            "name": gift["name"],
            "tier": gift["tier"],
            "colour": gift.get("vibe", "white"),
            "quantity": _int(inventory.get(item_id, 0)),
            "base_return": _int(returns.get("base", 0)),
            "colour_return": _int(returns.get("colour", 0)),
        })
    tiers = []
    for tier in crafting_loader.TIERS:
        try:
            unlocked = bool(crafting.tier_unlocked(tier))
            lock_text = "" if unlocked else crafting.locked_reason(tier)
        except Exception:
            unlocked, lock_text = False, ""
        tiers.append({"tier": tier, "unlocked": unlocked, "lock_text": lock_text})
    return {"materials": materials, "recipes": recipes, "tiers": tiers, "gifts": held}


def craft_gift(gift_id: str, quantity: int = 1) -> dict:
    """Craft a gift. Returns the engine result dict."""
    _card_economy, _game_assets, _loader = _engine()
    try:
        import crafting
        return crafting.craft(gift_id, max(1, _int(quantity))) or {}
    except Exception as exc:
        print(f"[data] craft failed: {exc}")
        return {"ok": False, "reason": str(exc)}


def dismantle_gift(gift_id: str, quantity: int = 1) -> dict:
    """Dismantle a held gift. Returns the engine result dict."""
    _card_economy, _game_assets, _loader = _engine()
    try:
        import crafting
        return crafting.dismantle(gift_id, max(1, _int(quantity))) or {}
    except Exception as exc:
        print(f"[data] dismantle failed: {exc}")
        return {"ok": False, "reason": str(exc)}


def swap_materials(source_colour: str, target_colour: str, quantity: int = 1) -> dict:
    """Swap colour materials. Returns the engine result dict."""
    _card_economy, _game_assets, _loader = _engine()
    try:
        import crafting
        return crafting.swap_colour(source_colour, target_colour,
                                    max(1, _int(quantity))) or {}
    except Exception as exc:
        print(f"[data] swap failed: {exc}")
        return {"ok": False, "reason": str(exc)}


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
        claimed_pcts = []
        for value in entry.get("rewards_claimed") or ():
            try:
                claimed_pcts.append(int(value))
            except (TypeError, ValueError):
                continue
        claimed_pcts = sorted(set(claimed_pcts))
        rows.append({
            "number": number,
            "name": card["name"],
            "text": card["text"],
            "type": card["type"],
            "vibe": vibe,
            "progress": _int(entry.get("progress")),
            "claimed": len(claimed_pcts),
            "claimed_pcts": claimed_pcts,
        })
    rows.sort(key=lambda row: (-row["progress"], row["number"]))
    return rows


def gifts() -> list[dict]:
    """The gifts the player holds: name, vibe, affection and how many."""
    card_economy, _game_assets, _loader = _engine()
    try:
        from gifts_data import get_gift_or_fallback

        inventory = card_economy.load_inventory()
    except Exception as exc:
        print(f"[data] gift load failed: {exc}")
        return []
    rows = []
    for item_id, quantity in inventory.items():
        if not str(item_id).startswith("gift") or _int(quantity) <= 0:
            continue
        gift = get_gift_or_fallback(item_id) or {}
        rows.append({
            "id": str(item_id),
            "name": gift.get("name") or str(item_id),
            "vibe": str(gift.get("vibe") or ""),
            "affection": _int(gift.get("affection_pct")),
            "tier": _int(gift.get("tier")),
            "quantity": _int(quantity),
        })
    rows.sort(key=lambda row: (-row["affection"], row["name"].lower()))
    return rows


def give_gift(heroine_number: int, gift_id: str) -> dict:
    """Give one gift to one heroine. Returns the gain, or an error string."""
    card_economy, _game_assets, _loader = _engine()
    try:
        from gifts_data import calculate_affection, is_vibe_match

        inventory = card_economy.load_inventory()
        if _int(inventory.get(gift_id)) <= 0:
            return {"error": "You do not hold that gift."}
        gain = int(calculate_affection(gift_id, int(heroine_number)))
        if gain <= 0:
            return {"error": "That gift does nothing for her."}
        _left, given = card_economy.remove_inventory_item(gift_id, 1)
        if not given:
            return {"error": "You do not hold that gift."}
        progress = int(card_economy.add_heroine_affection(int(heroine_number), gain))
        matched = bool(is_vibe_match(gift_id, int(heroine_number)))
    except Exception as exc:
        print(f"[data] gift failed: {exc}")
        return {"error": f"The gift could not be given: {exc}"}
    return {"ok": True, "gain": gain, "progress": progress, "matched": matched}


def claim_affection(heroine_number: int, threshold: int) -> dict:
    """Mark one affection milestone as claimed. The rules do the bookkeeping."""
    card_economy, _game_assets, _loader = _engine()
    try:
        claimed = card_economy.claim_affection_reward(int(heroine_number), int(threshold))
    except Exception as exc:
        print(f"[data] affection claim failed: {exc}")
        return {"error": str(exc)}
    if not claimed:
        return {"error": "That milestone is not ready."}
    return {"ok": True}


def affection_milestones(heroine: dict) -> list[dict]:
    """The three affection milestones: reached, claimed, and what each pays."""
    try:
        from gifts_data import AFFECTION_THRESHOLDS
    except Exception:
        return []
    progress = int(heroine.get("progress") or 0)
    claimed = int(heroine.get("claimed") or 0)
    claimed_pcts = heroine.get("claimed_pcts")
    rows = []
    for index, threshold in enumerate(AFFECTION_THRESHOLDS):
        pct = int(threshold["pct"])
        if claimed_pcts is not None:
            # Exact thresholds let a player claim 66% before 33%.
            taken = pct in claimed_pcts
        else:
            # Older callers only carry the count of claimed milestones.
            taken = index < claimed
        rows.append({
            "pct": pct,
            "label": threshold.get("label", f"{pct}%"),
            "reward_id": threshold.get("reward_id", ""),
            "reached": progress >= pct,
            "claimed": taken,
        })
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


# ── Holo Maker ──────────────────────────────────────────────────────────────


def _holo_float(value, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def holo_asset_path(pattern_id) -> str:
    """The phone-size overlay picture for one holo pattern, or empty."""
    try:
        name = f"Holo{int(str(pattern_id))}.jpg"
    except (TypeError, ValueError):
        return ""
    path = os.path.join(HOLO_ASSET_DIR, name)
    return path if os.path.exists(path) else ""


def holo_patterns() -> list[dict]:
    """The 36 holo patterns, with a locked flag for the ones not earned yet."""
    card_economy, _game_assets, _loader = _engine()
    try:
        import holo_patterns_data

        meta = list(holo_patterns_data.HOLO_PATTERNS)
    except Exception as exc:
        print(f"[data] holo pattern definitions read failed: {exc}")
        return []
    try:
        unlocked = set(card_economy.get_unlocked_items() or set())
    except Exception as exc:
        print(f"[data] holo unlocks read failed: {exc}")
        unlocked = set()
    rows = []
    for item in meta:
        pid = str(item.get("id", ""))
        number = _int(pid)
        free = 1 <= number <= 6
        rows.append({
            "id": pid,
            "asset": holo_asset_path(pid),
            "default_color": tuple(item.get("default_color") or (1.0, 1.0, 1.0)),
            "locked": (not free) and f"holo_pattern_{pid}" not in unlocked,
        })
    return rows


def holo_cards() -> list[dict]:
    """Owned cards the Holo Maker can pick, in card-number order."""
    _card_economy, game_assets, _loader = _engine()
    owned: dict[int, int] = {}
    try:
        root = ET.fromstring(game_assets.read_collection_xml())
        for node in root.findall("card"):
            number = _int(node.get("card_number"))
            quantity = _int(node.get("quantity"))
            if number and quantity > 0:
                owned[number] = owned.get(number, 0) + quantity
    except Exception as exc:
        print(f"[data] holo collection read failed: {exc}")
        return []
    rows = []
    try:
        root = ET.fromstring(game_assets.card_db_bytes())
        for node in root.findall("card"):
            number = _int(_text(node, "card_number"))
            if number not in owned:
                continue
            rows.append({
                "number": number,
                "name": _text(node, "name") or f"Card {number}",
                "owned": owned[number],
            })
    except Exception as exc:
        print(f"[data] holo card pool read failed: {exc}")
        return []
    rows.sort(key=lambda row: row["number"])
    return rows


def _holo_node(root, card_number):
    """The collection node for a card: the first owned copy, else the first."""
    first = None
    for node in root.findall("card"):
        if node.get("card_number") != str(card_number):
            continue
        if first is None:
            first = node
        if _int(node.get("quantity")) > 0:
            return node
    return first


def holo_config(card_number: int) -> dict | None:
    """The saved holo style of a card, or None when it has no holo."""
    _card_economy, game_assets, _loader = _engine()
    try:
        root = ET.fromstring(game_assets.read_collection_xml())
    except Exception as exc:
        print(f"[data] holo config read failed: {exc}")
        return None
    node = _holo_node(root, card_number)
    if node is None:
        return None
    pattern = node.get("holo_pattern") or ""
    if not pattern:
        return None
    return {
        "pattern": pattern,
        "color_r": _holo_float(node.get("holo_color_r"), 1.0),
        "color_g": _holo_float(node.get("holo_color_g"), 1.0),
        "color_b": _holo_float(node.get("holo_color_b"), 1.0),
        "speed": _holo_float(node.get("holo_speed"), 1.0),
        "animation": node.get("holo_animation") or "opacity_pulse",
        "opacity_min": _holo_float(node.get("holo_opacity_min"), 0.35),
        "opacity_max": _holo_float(node.get("holo_opacity_max"), 0.60),
        "opacity_fixed": _holo_float(node.get("holo_opacity_fixed"), 0.50),
        "enabled": (node.get("holo_enabled", "false") or "").lower() == "true",
    }


def holo_tickets() -> int:
    """How many Holo Tickets the player holds."""
    card_economy, _game_assets, _loader = _engine()
    try:
        return _int(card_economy.get_holo_tickets())
    except Exception as exc:
        print(f"[data] holo ticket read failed: {exc}")
        return 0


def add_test_holo_ticket() -> dict:
    """Test-only grant: add one Holo Ticket. Returns the new balance."""
    card_economy, _game_assets, _loader = _engine()
    try:
        balance = _int(card_economy.add_holo_tickets(1))
    except Exception as exc:
        print(f"[data] holo ticket grant failed: {exc}")
        return {"error": str(exc)}
    return {"ok": True, "tickets": balance}


def toggle_holo_enabled(card_number: int) -> dict:
    """Flip the free holo on/off switch for a card. No ticket is spent."""
    _card_economy, game_assets, _loader = _engine()
    try:
        root = ET.fromstring(game_assets.read_collection_xml())
    except Exception as exc:
        print(f"[data] holo toggle read failed: {exc}")
        return {"error": f"The collection could not be read: {exc}"}
    node = _holo_node(root, card_number)
    if node is None:
        return {"error": "That card is not in your collection."}
    if not (node.get("holo_pattern") or ""):
        return {"error": "This card has no holo yet. Apply one in the Holo Maker."}
    enabled = (node.get("holo_enabled", "false") or "").lower() == "true"
    new_enabled = not enabled
    node.set("holo_enabled", "true" if new_enabled else "false")
    try:
        game_assets.write_collection_xml(
            ET.tostring(root, encoding="utf-8", xml_declaration=True))
    except Exception as exc:
        print(f"[data] holo toggle save failed: {exc}")
        return {"error": f"The holo switch could not be saved: {exc}"}
    return {"ok": True, "enabled": new_enabled}


def apply_holo(card_number: int, config: dict) -> dict:
    """Spend one Holo Ticket and write the style on the card in collection.xml."""
    card_economy, game_assets, _loader = _engine()
    try:
        root = ET.fromstring(game_assets.read_collection_xml())
    except Exception as exc:
        print(f"[data] holo save read failed: {exc}")
        return {"error": f"The collection could not be read: {exc}"}
    node = _holo_node(root, card_number)
    if node is None:
        return {"error": "That card is not in your collection."}
    try:
        if not card_economy.consume_holo_ticket():
            return {"error": "You need a Holo Ticket. Claim a heroine reward at 66% affection to earn one."}
    except Exception as exc:
        print(f"[data] holo ticket use failed: {exc}")
        return {"error": str(exc)}
    node.set("holo_pattern", str(config.get("pattern", "1")))
    node.set("holo_color_r", str(config.get("color_r", 1.0)))
    node.set("holo_color_g", str(config.get("color_g", 1.0)))
    node.set("holo_color_b", str(config.get("color_b", 1.0)))
    node.set("holo_speed", str(config.get("speed", 1.0)))
    node.set("holo_animation", str(config.get("animation", "opacity_pulse")))
    node.set("holo_opacity_min", str(config.get("opacity_min", 0.35)))
    node.set("holo_opacity_max", str(config.get("opacity_max", 0.60)))
    node.set("holo_opacity_fixed", str(config.get("opacity_fixed", 0.50)))
    node.set("holo_enabled", "true" if config.get("enabled", True) else "false")
    try:
        game_assets.write_collection_xml(
            ET.tostring(root, encoding="utf-8", xml_declaration=True))
    except Exception as exc:
        print(f"[data] holo save failed: {exc}")
        try:
            card_economy.add_holo_tickets(1)
        except Exception:
            pass
        return {"error": f"The holo could not be saved: {exc}"}
    return {"ok": True, "tickets": holo_tickets()}


def currency() -> int:
    card_economy, _game_assets, _loader = _engine()
    try:
        return int(card_economy.get_currency())
    except Exception as exc:
        print(f"[data] currency read failed: {exc}")
        return 0


def collection() -> dict:
    """Owned card kinds, copies, and the size of the full card pool."""
    rows = cards(owned_only=False)
    owned = [row for row in rows if int(row.get("owned") or 0) > 0]
    copies = sum(int(row.get("owned") or 0) for row in owned)
    return {"owned": len(owned), "copies": copies, "total": len(rows)}


def _opponent_data() -> tuple[list[dict], list[dict]]:
    """All rivals and the zone list. Zones follow the rules' region order.

    A zone opens when every rival in the zone before it has been beaten once.
    """
    card_economy, game_assets, _loader = _engine()
    try:
        import json

        progress = card_economy.load_player_progress()
        defeated = progress.get("defeated_opponents", {}) or {}
        roster = json.loads(game_assets.ai_opponents_bytes()).get("opponents", []) or []
        order = list(getattr(card_economy, "REGION_ORDER", []) or [])
        names = dict(getattr(card_economy, "REGION_DISPLAY_NAMES", {}) or {})
    except Exception as exc:
        print(f"[data] opponent load failed: {exc}")
        return [], []

    if not order:
        for opponent in roster:
            region = str(opponent.get("region") or "whisperwood")
            if region not in order:
                order.append(region)

    zone_unlocked: dict[str, bool] = {}
    for index, region in enumerate(order):
        try:
            zone_unlocked[region] = bool(card_economy.is_region_unlocked(region))
        except Exception:
            zone_unlocked[region] = index == 0

    rows = []
    for opponent in roster:
        oid = opponent.get("id")
        region = str(opponent.get("region") or (order[0] if order else "whisperwood"))
        if region not in zone_unlocked:
            zone_unlocked[region] = False
            order.append(region)
        rows.append({
            "id": str(oid),
            "name": opponent.get("name", "Opponent"),
            "difficulty": opponent.get("difficulty", ""),
            "deck": str(opponent.get("deck_id", "")),
            "description": opponent.get("description", ""),
            "region": region,
            "zone": names.get(region, region.replace("_", " ").title()),
            "unlocked": bool(zone_unlocked.get(region, False)),
            "boss": bool(opponent.get("is_boss")),
            "boss_power": opponent.get("boss_power", ""),
            "defeated": _int(defeated.get(str(oid), 0)) > 0,
        })

    zones = []
    for position, region in enumerate(order):
        enemies = [row for row in rows if row["region"] == region]
        if not enemies:
            continue
        defeated_count = sum(1 for row in enemies if row["defeated"])
        previous = ""
        for earlier in reversed(order[:position]):
            if any(row["region"] == earlier for row in rows):
                previous = names.get(earlier, earlier.replace("_", " ").title())
                break
        zones.append({
            "id": region,
            "order": len(zones) + 1,
            "name": names.get(region, region.replace("_", " ").title()),
            "unlocked": bool(zone_unlocked.get(region, False)),
            "complete": defeated_count >= len(enemies),
            "defeated": defeated_count,
            "total": len(enemies),
            "requires": previous,
            "enemies": enemies,
        })
    return rows, zones


def opponents() -> list[dict]:
    """AI opponents, with zone and beaten state marked."""
    rows, _zones = _opponent_data()
    return rows


def zones() -> list[dict]:
    """Single-player zones in unlock order, each with its rivals."""
    _rows, zones = _opponent_data()
    return zones


def overview() -> dict:
    owned = collection()
    return {
        "currency": currency(),
        "owned": owned["owned"],
        "total": owned["total"],
        "decks": len(decks()),
        "opponents": len(opponents()),
    }


# ── Music ───────────────────────────────────────────────────────────────────

def music_tracks() -> list[dict]:
    """The background songs, with unlocked and on/off state for each one."""
    card_economy, _game_assets, _loader = _engine()
    try:
        import unlockables_data

        tracks = list(unlockables_data.MUSIC_TRACKS)
    except Exception as exc:
        print(f"[data] music list failed: {exc}")
        return []
    try:
        unlocked = set(card_economy.get_unlocked_items() or set())
    except Exception as exc:
        print(f"[data] music unlocks failed: {exc}")
        unlocked = set()
    try:
        saved = set(card_economy.load_active_playlist() or [])
    except Exception as exc:
        print(f"[data] music playlist read failed: {exc}")
        saved = set()
    from app.audio import music_path

    rows = []
    for item in tracks:
        track_id = str(item.get("id") or "")
        path = music_path(track_id)
        is_open = bool(path) and unlockables_data.is_unlocked(track_id, unlocked)
        rows.append({
            "id": track_id,
            "name": str(item.get("name") or track_id),
            "description": str(item.get("description") or ""),
            "unlock_type": str(item.get("unlock_type") or "default"),
            "unlocked": is_open,
            "active": is_open and track_id in saved,
            "path": path,
        })
    return rows


def music_playlist() -> list[str]:
    """The song IDs to play now: unlocked and switched on."""
    return [row["id"] for row in music_tracks() if row.get("active")]


def save_music_playlist(active_ids) -> list[str]:
    """Save the toggles. Locked songs keep their old saved state."""
    card_economy, _game_assets, _loader = _engine()
    wanted = {str(track_id) for track_id in (active_ids or [])}
    try:
        old = set(card_economy.load_active_playlist() or [])
    except Exception:
        old = set()
    rows = music_tracks()
    saved = []
    for row in rows:
        track_id = row["id"]
        if row.get("unlocked"):
            if track_id in wanted:
                saved.append(track_id)
        elif track_id in old:
            saved.append(track_id)
    try:
        card_economy.save_active_playlist(saved)
    except Exception as exc:
        print(f"[data] music save failed: {exc}")
    return music_playlist()
