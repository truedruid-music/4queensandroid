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

# settings.ini stores volume on the 0..1 scale the engine's VolumeManager uses.
# "50" here read as 5000 percent and wrote 0 back on the first bump.
DEFAULTS = {"volume": "0.50", "sfx": "on", "username": "Player1"}


def _game_assets():
    import game_assets

    return game_assets


def ensure_profile() -> bool:
    """Create PlayerProgress.xml from the shipped default if it is missing."""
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
