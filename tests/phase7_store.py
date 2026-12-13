"""Try the store buy path, then put the profile back.

    KIVY_NO_ARGS=1 PYTHONPATH=. python tests/phase7_store.py

Uses the local PlayerProgress.xml, which git tracks, so it restores the file.
"""

from __future__ import annotations

import shutil
import sys

from app import data

PATH = "engine/PlayerProgress.xml"


def main() -> int:
    shutil.copyfile(PATH, PATH + ".bak")
    try:
        rows = data.store_items()
        print(f"[store] {len(rows)} items, owned {sum(1 for r in rows if r['owned'])}")
        if not rows:
            print("FAIL: the store is empty")
            return 1

        cheap = min((r for r in rows if not r["owned"]), key=lambda r: r["price"])
        poor = data.buy(cheap["id"])
        if "error" not in poor:
            print(f"FAIL: bought {cheap['name']} with {data.currency()} gold")
            return 1
        print(f"[store] refused: {poor['error']}")

        card_economy = sys.modules["card_economy"]
        card_economy.add_currency(cheap["price"])
        before = data.currency()
        answer = data.buy(cheap["id"])
        if answer.get("error"):
            print(f"FAIL: {answer['error']}")
            return 1
        after = data.currency()
        owned = next(r for r in data.store_items() if r["id"] == cheap["id"])["owned"]
        print(f"[store] bought {cheap['name']} for {cheap['price']}: {before} -> {after}, owned={owned}")
        if not owned or before - after != cheap["price"]:
            print("FAIL: the balance or the owned flag is wrong")
            return 1
        if "error" not in data.buy(cheap["id"]):
            print("FAIL: bought the same item twice")
            return 1

        print("PHASE 7 OK: the store refuses, sells and marks the item owned")
        return 0
    finally:
        shutil.move(PATH + ".bak", PATH)


if __name__ == "__main__":
    raise SystemExit(main())
