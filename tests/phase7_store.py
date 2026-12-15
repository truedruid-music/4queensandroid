"""Try the pack store: gold buys a pack, and a pack opens into cards.

    KIVY_NO_ARGS=1 PYTHONPATH='.;engine' python tests/phase7_store.py

Uses the local PlayerProgress.xml and collection.xml, which git tracks, so it
restores both files.
"""

from __future__ import annotations

import shutil
import sys

from app import data

PROGRESS = "engine/PlayerProgress.xml"
COLLECTION = "engine/collection.xml"


def main() -> int:
    shutil.copyfile(PROGRESS, PROGRESS + ".bak")
    shutil.copyfile(COLLECTION, COLLECTION + ".bak")
    try:
        offer = data.pack_offer()
        print(f"[store] {offer['name']}: {offer['count']} cards for {offer['price']} gold")
        if offer["price"] <= 0 or offer["count"] <= 0:
            print("FAIL: the pack offer is empty")
            return 1

        card_economy = sys.modules["card_economy"]
        # Start with no gold: the buy must refuse.
        card_economy.add_currency(-data.currency())
        poor = data.buy_pack()
        if "error" not in poor:
            print("FAIL: bought a pack with no gold")
            return 1
        print(f"[store] refused: {poor['error']}")
        if data.pack_count() != 0:
            print("FAIL: a refused buy still gave a pack")
            return 1

        card_economy.add_currency(offer["price"])
        before = data.currency()
        answer = data.buy_pack()
        if answer.get("error"):
            print(f"FAIL: {answer['error']}")
            return 1
        after = data.currency()
        held = data.pack_count()
        print(f"[store] bought for {offer['price']}: {before} -> {after}, packs {held}")
        if before - after != offer["price"] or held != 1:
            print("FAIL: the balance or the pack count is wrong")
            return 1

        cards_before = data.collection()["copies"]
        opened = data.open_pack()
        if opened.get("error"):
            print(f"FAIL: {opened['error']}")
            return 1
        cards = opened["cards"]
        fresh = sum(1 for card in cards if card["new"])
        print(f"[store] opened: {len(cards)} cards, {fresh} new, "
              f"{opened['left']} packs left")
        if len(cards) != offer["count"]:
            print(f"FAIL: a pack gave {len(cards)} cards, not {offer['count']}")
            return 1
        if any(not card["name"] for card in cards):
            print("FAIL: a card came back with no name")
            return 1
        if opened["left"] != 0:
            print("FAIL: the opened pack is still counted")
            return 1
        if data.collection()["copies"] != cards_before + fresh:
            print("FAIL: the collection does not hold the new cards")
            return 1
        if "error" not in data.open_pack():
            print("FAIL: opened a pack the player does not hold")
            return 1

        print("PHASE 7 OK: the store refuses, sells a pack, and the pack opens into cards")
        return 0
    finally:
        shutil.move(PROGRESS + ".bak", PROGRESS)
        shutil.move(COLLECTION + ".bak", COLLECTION)


if __name__ == "__main__":
    raise SystemExit(main())
