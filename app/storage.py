"""Files the app writes: the player profile and settings.ini.

The desktop game ships ``PlayerProgress_default.xml`` and creates
``PlayerProgress.xml`` on first run. Do the same here, through the engine's own
asset helpers, so the paths stay correct in both dev and packaged mode.
"""

from __future__ import annotations

import configparser
import os
import sys

ENGINE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine")
if ENGINE_DIR not in sys.path:
    sys.path.insert(0, ENGINE_DIR)

# settings.ini stores volume and sfx_volume on the 0..1 scale the engine uses.
# "50" here read as 5000 percent and wrote 0 back on the first bump.
DEFAULTS = {"volume": "0.50", "sfx_volume": "0.70", "sfx": "on",
            "username": "Player1"}


def _game_assets():
    import game_assets

    return game_assets


# The four files the rules save. A phone cannot write the engine folder, which
# sits inside the APK, so on a phone each one is pointed at the app's private
# folder instead. Each entry is (file, read function, write function, is text).
_WRITABLE = (
    ("PlayerProgress.xml", "read_progress_xml", "write_progress_xml", False),
    ("collection.xml", "read_collection_xml", "write_collection_xml", False),
    ("player_decks.xml", "read_player_decks_xml", "write_player_decks_xml", False),
    ("settings.ini", "read_settings_ini", "write_settings_ini", True),
)

_patched = False


def _private_dir() -> str:
    """The folder the app may write, or "" when this is not a phone."""
    base = os.environ.get("ANDROID_PRIVATE") or os.environ.get("ANDROID_APP_PATH")
    if not base:
        return ""
    try:
        os.makedirs(base, exist_ok=True)
    except OSError as exc:
        print(f"[storage] no writable folder: {exc}")
        return ""
    return base


def _reader(path: str, text: bool):
    def read():
        with open(path, "rb") as handle:
            data = handle.read()
        return data.decode("utf-8") if text else data

    return read


def _writer(path: str):
    def write(data) -> None:
        if isinstance(data, str):
            data = data.encode("utf-8")
        with open(path, "wb") as handle:
            handle.write(data)

    return write


def install_writable_paths() -> bool:
    """Point the rules' saved files at a folder the phone can write.

    Without this every save failed inside the APK: a card play still resolved,
    but the quest counter it wrote never reached PlayerProgress.xml, so quests
    looked unwired. Each file is copied out of the shipped tree once.
    """
    global _patched
    if _patched:
        return True
    base = _private_dir()
    if not base:
        return False
    game_assets = _game_assets()
    for name, read_name, write_name, is_text in _WRITABLE:
        target = os.path.join(base, name)
        if not os.path.exists(target):
            try:
                seed = getattr(game_assets, read_name)()
                if isinstance(seed, str):
                    seed = seed.encode("utf-8")
                with open(target, "wb") as handle:
                    handle.write(seed)
            except Exception as exc:
                print(f"[storage] no copy of {name} to start from: {exc}")
                continue
        setattr(game_assets, read_name, _reader(target, is_text))
        setattr(game_assets, write_name, _writer(target))
    _patched = True
    print(f"[storage] saved files now live in {base}")
    return True


def ensure_profile() -> bool:
    """Create PlayerProgress.xml from the shipped default if it is missing."""
    if install_writable_paths():
        return False
    game_assets = _game_assets()
    if os.path.exists(os.path.join(ENGINE_DIR, "PlayerProgress.xml")):
        return False
    try:
        default_path = os.path.join(ENGINE_DIR, "PlayerProgress_default.xml")
        with open(default_path, "rb") as handle:
            game_assets.write_progress_xml(handle.read())
        return True
    except Exception as exc:
        print(f"[storage] could not create the profile: {exc}")
        return False


def read_json(name: str) -> dict | None:
    """Read one small state file the app keeps beside the profile."""
    import json

    try:
        with open(_state_path(name), "r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return None


def write_json(name: str, payload) -> bool:
    """Write one small state file. Returns False when the folder is read-only."""
    import json

    try:
        with open(_state_path(name), "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=1)
        return True
    except Exception as exc:
        print(f"[storage] could not write {name}: {exc}")
        return False


def _state_path(name: str) -> str:
    """Where a state file lives: the app's private folder, or engine/ in dev."""
    base = os.environ.get("ANDROID_PRIVATE") or os.environ.get("ANDROID_APP_PATH")
    if base:
        try:
            os.makedirs(base, exist_ok=True)
        except OSError:
            pass
        return os.path.join(base, name)
    return os.path.join(ENGINE_DIR, name)


def read_settings() -> dict[str, str]:
    game_assets = _game_assets()
    config = configparser.ConfigParser()
    try:
        config.read_string(game_assets.read_settings_ini())
    except Exception:
        return dict(DEFAULTS)
    section = config["Settings"] if config.has_section("Settings") else {}
    return {key: section.get(key, value) for key, value in DEFAULTS.items()}


def write_settings(values: dict[str, str]) -> None:
    game_assets = _game_assets()
    config = configparser.ConfigParser()
    try:
        config.read_string(game_assets.read_settings_ini())
    except Exception:
        pass
    if not config.has_section("Settings"):
        config.add_section("Settings")
    for key, value in values.items():
        config.set("Settings", key, str(value))
    from io import StringIO

    buffer = StringIO()
    config.write(buffer)
    try:
        game_assets.write_settings_ini(buffer.getvalue())
    except Exception as exc:
        print(f"[storage] could not save settings: {exc}")
