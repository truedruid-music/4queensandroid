"""Keep the fork's engine copy in step with the desktop repo.

The Android fork copies the game rules from the desktop project. Both repos keep
working, so the copies drift. This script compares them with a hash manifest.

Usage (from the fork root):
    python tools/sync_engine.py --init     # record the current state
    python tools/sync_engine.py --check    # report what changed and where
    python tools/sync_engine.py --pull     # copy desktop files into the fork
    python tools/sync_engine.py --push     # copy fork files back to desktop

A file changed on both sides is reported and never copied. Resolve it by hand.

Path layout assumed:
    Desktop repo:  <this script>/../../            (the Thonny project folder)
    Fork root:     <this script>/../
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

FORK_ROOT = Path(__file__).resolve().parents[1]
DESKTOP_ROOT = FORK_ROOT.parent
MANIFEST = FORK_ROOT / "tools" / "sync_manifest.json"

# Files and folders copied from the desktop repo into engine/.
ENGINE_FILES = [
    "card.py", "card_tags.py", "WhosTurn.py", "ingame_state.py",
    "ingame_context.py", "ingame_effects.py", "player.py", "player_manager.py",
    "ai_opponent.py", "ai_dispatcher.py", "ai_effects_helpers.py",
    "set2_ai_helpers.py", "ai_opponents.json",
    "card_economy.py", "collection_deck.py", "load_player_decks.py",
    "ingame_deck.py", "deck_wizard_logic.py", "deck_power_loader.py",
    "deck_powers.json",
    "quest_definitions.py", "quest_progress_tracker.py", "unlockables_data.py",
    "series_data.py", "secrets_data.py",     "journey_loader.py",
    "journey_tracker.py", "journeys.json",
    "crafting_loader.py", "crafting.py", "crafting_data.json",
    "version.py", "game_logging.py", "settings.py", "sfx.py", "MusicPlayer.py",
    "game_assets.py", "asset_archive.py", "modal_example.py",
    "click_effect_burst.py", "debug_log.py",
]

ENGINE_DIRS = [
    "game/effects",
    "net",
]

DATA_FILES = [
    "card_db.xml", "card_db_set2.xml", "card_db_set3.xml", "card_tags.xml",
    "default_decks.xml", "collection_default.xml", "PlayerProgress_default.xml",
    "player_decks.xml", "collection.xml", "settings.ini",
]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _pairs() -> list[tuple[str, Path, Path]]:
    """Return (key, desktop path, fork path) for every synced file."""
    out: list[tuple[str, Path, Path]] = []

    for name in ENGINE_FILES + DATA_FILES:
        out.append((name, DESKTOP_ROOT / name, FORK_ROOT / "engine" / name))

    for rel in ENGINE_DIRS:
        src_dir = DESKTOP_ROOT / rel
        if not src_dir.is_dir():
            continue
        for src in sorted(src_dir.rglob("*.py")):
            if "__pycache__" in src.parts:
                continue
            inner = src.relative_to(DESKTOP_ROOT).as_posix()
            out.append((inner, src, FORK_ROOT / "engine" / inner))

    return out


def _load_manifest() -> dict[str, str]:
    if MANIFEST.is_file():
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {}


def _save_manifest(data: dict[str, str]) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")


def _copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def cmd_init() -> int:
    data = {}
    for key, src, _dst in _pairs():
        if src.is_file():
            data[key] = _sha256(src)
    _save_manifest(data)
    print(f"Manifest written with {len(data)} files -> {MANIFEST}")
    return 0


def cmd_check() -> int:
    base = _load_manifest()
    if not base:
        print("No manifest yet. Run: python tools/sync_engine.py --init")
        return 2

    same, desk_only, fork_only, both, missing = [], [], [], [], []
    for key, src, dst in _pairs():
        old = base.get(key)
        d = _sha256(src) if src.is_file() else None
        f = _sha256(dst) if dst.is_file() else None
        if d is None and f is None:
            missing.append((key, "neither side has it"))
        elif f is None:
            desk_only.append(key)  # not in the fork yet
        elif d is None:
            fork_only.append(key)
        elif d == f:
            same.append(key)
        elif old == d:
            fork_only.append(key)  # fork changed
        elif old == f:
            desk_only.append(key)  # desktop changed
        else:
            both.append(key)       # changed on both sides

    print(f"identical: {len(same)}")
    print(f"changed in desktop only: {len(desk_only)}")
    for k in desk_only:
        print(f"  D {k}")
    print(f"changed in fork only: {len(fork_only)}")
    for k in fork_only:
        print(f"  F {k}")
    print(f"changed in BOTH (resolve by hand): {len(both)}")
    for k in both:
        print(f"  ! {k}")
    if missing:
        print(f"missing: {len(missing)}")
        for k, why in missing:
            print(f"  ? {k} ({why})")
    return 0


def _sync(direction: str) -> int:
    base = _load_manifest()
    if not base:
        print("No manifest yet. Run: python tools/sync_engine.py --init")
        return 2

    copied, skipped = 0, []
    for key, src, dst in _pairs():
        old = base.get(key)
        d = _sha256(src) if src.is_file() else None
        f = _sha256(dst) if dst.is_file() else None

        if direction == "pull":
            if d is None:
                continue
            if f == d:
                continue
            if f is not None and old is not None and f != old:
                skipped.append(key)
                continue
            _copy(src, dst)
        else:  # push
            if f is None:
                continue
            if d == f:
                continue
            if d is not None and old is not None and d != old:
                skipped.append(key)
                continue
            _copy(dst, src)

        base[key] = _sha256(dst if direction == "pull" else src)
        copied += 1

    _save_manifest(base)
    print(f"{direction}: copied {copied} file(s)")
    if skipped:
        print(f"skipped {len(skipped)} file(s) changed on both sides:")
        for k in skipped:
            print(f"  ! {k}")
    return 0


def main() -> int:
    args = set(sys.argv[1:])
    if "--init" in args:
        return cmd_init()
    if "--check" in args:
        return cmd_check()
    if "--pull" in args:
        return _sync("pull")
    if "--push" in args:
        return _sync("push")
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
