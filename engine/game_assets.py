"""
game_assets.py — Central dual-mode path resolution for all asset access.

Dev mode (running from source, no .girl archives):
  - Falls back to direct filesystem paths exactly as the codebase currently uses.
  - No changes to file layout or behavior.

Packaged mode (running from PyInstaller EXE with .girl archives):
  - Routes XML reads through AssetArchive (password-protected ZIP).
  - Routes media reads to temp cache (pre-extracted at startup).
  - Routes writable files through AssetArchive (read-write encrypted ZIP).

Usage:
  import game_assets
  xml_bytes = game_assets.card_db_bytes()
  path = game_assets.card_art_path("card_001.png")
  game_assets.write_progress_xml(data)
"""

import os
import sys

from asset_archive import AssetArchive, get_temp_cache_dir, get_user_data_dir, _debug_log


# ══════════════════════════════════════════════════════════════════════════════
# Mode detection
# ══════════════════════════════════════════════════════════════════════════════

def _is_packaged_mode() -> bool:
    """Return True if running from a PyInstaller EXE with .girl archives."""
    return getattr(sys, 'frozen', False) and AssetArchive.get_instance().is_ro_open()


def _dev_project_root() -> str:
    """Return the project root directory (where card_db.xml, card_art/, etc. live)."""
    return os.path.dirname(os.path.abspath(__file__))


# ══════════════════════════════════════════════════════════════════════════════
# Lifecycle
# ══════════════════════════════════════════════════════════════════════════════

_initialized: bool = False


def initialize() -> None:
    """Called once at startup. Opens archives, seeds writable files if first run,
    extracts all media to temp cache.

    Safe to call multiple times (idempotent after first success).
    In dev mode, this is a no-op.
    """
    global _initialized
    if _initialized:
        print("[game_assets] initialize() called again — already initialized")
        return

    _debug_log(f"initialize() called — sys.frozen={getattr(sys, 'frozen', False)}")

    archive = AssetArchive.get_instance()

    # Try opening the RO archive (game_data.girl)
    _debug_log("Attempting to open RO archive...")
    ro_opened = archive.open_ro()
    _debug_log(f"RO archive opened: {ro_opened}")

    if ro_opened:
        _debug_log("Packaged mode detected — setting up archives")
        user_dir = get_user_data_dir()
        os.makedirs(user_dir, exist_ok=True)
        rw_path = os.path.join(user_dir, "player_data.girl")
        _debug_log(f"RW archive path: {rw_path}")

        was_seeded = archive.seed_writable_files(rw_path)
        _debug_log(f"Seeded: {was_seeded}")

        rw_opened = archive.open_rw()
        _debug_log(f"RW archive opened: {rw_opened}")

        cache_dir = get_temp_cache_dir()
        os.makedirs(cache_dir, exist_ok=True)
        _debug_log(f"Extracting media to {cache_dir}...")
        archive.extract_all_media(cache_dir)
        _debug_log("Media extraction complete")

        if was_seeded:
            _debug_log("First run — created player_data.girl with defaults")
    else:
        _debug_log("Dev mode — using direct filesystem paths")

    _initialized = True
    _debug_log("initialize() complete")


def shutdown() -> None:
    """Called on app exit. Deletes temp cache, closes archives."""
    global _initialized
    if not _initialized:
        return

    archive = AssetArchive.get_instance()
    archive.cleanup()
    _initialized = False


# ══════════════════════════════════════════════════════════════════════════════
# XML file access (read-only from RO archive)
# ══════════════════════════════════════════════════════════════════════════════

def card_db_bytes(set_file_name: str = "card_db.xml") -> bytes:
    """Read a card-set XML file — returns raw bytes for ET.fromstring().

    Defaults to the SET1 database (``card_db.xml``) so existing callers keep
    working unchanged.  Set files are resolved from the RO archive in
    packaged mode, or the project root in dev mode.
    """
    if _is_packaged_mode():
        data = AssetArchive.get_instance().read_xml_bytes(set_file_name)
        if data is not None:
            return data
        # Fallback to dev path if archive read fails
    path = os.path.join(_dev_project_root(), set_file_name)
    with open(path, "rb") as f:
        return f.read()


def card_db_set2_bytes() -> bytes:
    """Read card_db_set2.xml — returns raw bytes (legacy convenience wrapper)."""
    return card_db_bytes("card_db_set2.xml")


def default_decks_bytes() -> bytes:
    """Read default_decks.xml — returns raw bytes."""
    if _is_packaged_mode():
        data = AssetArchive.get_instance().read_xml_bytes("default_decks.xml")
        if data is not None:
            return data
    path = os.path.join(_dev_project_root(), "default_decks.xml")
    with open(path, "rb") as f:
        return f.read()


def card_tags_bytes() -> bytes:
    """Read card_tags.xml (deckbuilding tag registry) — returns raw bytes.

    Resolved from the RO archive in packaged mode, or the project root in
    dev mode. See card_tags.py for the schema and vocabulary.
    """
    if _is_packaged_mode():
        data = AssetArchive.get_instance().read_xml_bytes("card_tags.xml")
        if data is not None:
            return data
    path = os.path.join(_dev_project_root(), "card_tags.xml")
    with open(path, "rb") as f:
        return f.read()


# ══════════════════════════════════════════════════════════════════════════════
# Media file path resolution
# ══════════════════════════════════════════════════════════════════════════════

def card_art_path(rel_name: str) -> str:
    """Return absolute path in temp cache (packaged) or project card_art/ (dev).

    rel_name example: 'card_001.png' or 'flats/pngs/Icon_White.png'
    """
    if _is_packaged_mode():
        return os.path.join(get_temp_cache_dir(), "card_art", rel_name)
    # Dev mode
    return os.path.join(_dev_project_root(), "card_art", rel_name)


def bg_art_path(rel_name: str) -> str:
    """Return absolute path to a background art file."""
    if _is_packaged_mode():
        return os.path.join(get_temp_cache_dir(), "bg_art", rel_name)
    return os.path.join(_dev_project_root(), "bg_art", rel_name)


def font_path(rel_name: str) -> str:
    """Return absolute path to a font file."""
    if _is_packaged_mode():
        return os.path.join(get_temp_cache_dir(), "fonts", rel_name)
    return os.path.join(_dev_project_root(), "fonts", rel_name)


def bg_music_path(rel_name: str) -> str:
    """Return absolute path to a background music file."""
    if _is_packaged_mode():
        return os.path.join(get_temp_cache_dir(), "bg_music", rel_name)
    return os.path.join(_dev_project_root(), "bg_music", rel_name)


def heal_art_path(rel_name: str) -> str:
    """Return absolute path to a heal_art file.

    rel_name example: 'Heal1.png' or 'enemy_skeleton.png'
    """
    if _is_packaged_mode():
        return os.path.join(get_temp_cache_dir(), "heal_art", rel_name)
    return os.path.join(_dev_project_root(), "heal_art", rel_name)


# ══════════════════════════════════════════════════════════════════════════════
# Writable file read/write (through RW archive in packaged mode)
# ══════════════════════════════════════════════════════════════════════════════

def read_collection_xml() -> bytes:
    """Read collection.xml from RW archive (packaged) or project root (dev)."""
    if _is_packaged_mode():
        data = AssetArchive.get_instance().read_writable_xml("collection.xml")
        if data is not None:
            return data
    # Dev mode fallback
    path = os.path.join(_dev_project_root(), "collection.xml")
    with open(path, "rb") as f:
        return f.read()


def write_collection_xml(data: bytes) -> None:
    """Write collection.xml to RW archive (packaged) or project root (dev)."""
    if _is_packaged_mode():
        AssetArchive.get_instance().write_writable_xml("collection.xml", data)
    else:
        path = os.path.join(_dev_project_root(), "collection.xml")
        with open(path, "wb") as f:
            f.write(data)


def read_player_decks_xml() -> bytes:
    """Read player_decks.xml from RW archive (packaged) or project root (dev)."""
    if _is_packaged_mode():
        data = AssetArchive.get_instance().read_writable_xml("player_decks.xml")
        if data is not None:
            return data
    path = os.path.join(_dev_project_root(), "player_decks.xml")
    with open(path, "rb") as f:
        return f.read()


def write_player_decks_xml(data: bytes) -> None:
    """Write player_decks.xml to RW archive (packaged) or project root (dev)."""
    if _is_packaged_mode():
        AssetArchive.get_instance().write_writable_xml("player_decks.xml", data)
    else:
        path = os.path.join(_dev_project_root(), "player_decks.xml")
        with open(path, "wb") as f:
            f.write(data)


def read_progress_xml() -> bytes:
    """Read PlayerProgress.xml from RW archive (packaged) or project root (dev)."""
    if _is_packaged_mode():
        data = AssetArchive.get_instance().read_writable_xml("PlayerProgress.xml")
        if data is not None:
            return data
    path = os.path.join(_dev_project_root(), "PlayerProgress.xml")
    with open(path, "rb") as f:
        return f.read()


def write_progress_xml(data: bytes) -> None:
    """Write PlayerProgress.xml to RW archive (packaged) or project root (dev)."""
    if _is_packaged_mode():
        AssetArchive.get_instance().write_writable_xml("PlayerProgress.xml", data)
    else:
        path = os.path.join(_dev_project_root(), "PlayerProgress.xml")
        with open(path, "wb") as f:
            f.write(data)


def read_settings_ini() -> str:
    """Read settings.ini as text from RW archive (packaged) or project root (dev)."""
    if _is_packaged_mode():
        data = AssetArchive.get_instance().read_writable_xml("settings.ini")
        if data is not None:
            return data.decode("utf-8")
    path = os.path.join(_dev_project_root(), "settings.ini")
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def write_settings_ini(text: str) -> None:
    """Write settings.ini as text to RW archive (packaged) or project root (dev)."""
    data = text.encode("utf-8")
    if _is_packaged_mode():
        AssetArchive.get_instance().write_writable_xml("settings.ini", data)
    else:
        path = os.path.join(_dev_project_root(), "settings.ini")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)


# ══════════════════════════════════════════════════════════════════════════════
# Media path resolution for data dictionary files
# ══════════════════════════════════════════════════════════════════════════════

def resolve_media_path(path: str) -> str:
    """Resolve a relative media path from a data dictionary into an absolute path.

    Handles paths like 'card_art/emojis/inv_pack.png', 'fonts/Neuton-Regular.ttf',
    'bg_art/loading_screen_bg.png', 'bg_music/bg_music1.mp3' by routing through
    the appropriate ``game_assets`` resolver.

    If the path doesn't start with a known prefix, returns it unchanged.
    If the path is already absolute, returns it unchanged.

    Args:
        path: A relative or absolute media path string from a data dictionary.

    Returns:
        Absolute path resolved through the appropriate ``game_assets`` function,
        or the original path if no known prefix matched or path is already absolute.
    """
    if not path:
        return path
    # Normalise backslashes to forward slashes for prefix matching
    normalised = path.replace("\\", "/")

    # Return absolute paths as-is
    if os.path.isabs(normalised):
        return path

    # Map known prefixes to their resolvers and strip the prefix
    if normalised.startswith("card_art/"):
        rel = normalised[len("card_art/"):]
        return card_art_path(rel)
    if normalised.startswith("fonts/"):
        rel = normalised[len("fonts/"):]
        return font_path(rel)
    if normalised.startswith("bg_art/"):
        rel = normalised[len("bg_art/"):]
        return bg_art_path(rel)
    if normalised.startswith("bg_music/"):
        rel = normalised[len("bg_music/"):]
        return bg_music_path(rel)
    if normalised.startswith("heal_art/"):
        rel = normalised[len("heal_art/"):]
        return heal_art_path(rel)

    # Unknown prefix — return unchanged
    return path


# ══════════════════════════════════════════════════════════════════════════════
# Additional helpers (ai_opponents.json, etc.)
# ══════════════════════════════════════════════════════════════════════════════

def ai_opponents_bytes() -> bytes:
    """Read ai_opponents.json — lives in project root / RO archive."""
    if _is_packaged_mode():
        data = AssetArchive.get_instance().read_xml_bytes("ai_opponents.json")
        if data is not None:
            return data
    path = os.path.join(_dev_project_root(), "ai_opponents.json")
    with open(path, "rb") as f:
        return f.read()


def deck_powers_bytes() -> bytes:
    """Read deck_powers.json — lives in project root / RO archive.

    Single source of truth for the Deck Power registry (names, costs, effect
    quantities, display text). Gameplay reads it through deck_power_loader.
    """
    if _is_packaged_mode():
        data = AssetArchive.get_instance().read_xml_bytes("deck_powers.json")
        if data is not None:
            return data
    path = os.path.join(_dev_project_root(), "deck_powers.json")
    with open(path, "rb") as f:
        return f.read()


def journeys_bytes() -> bytes:
    """Read journeys.json — lives in project root / RO archive.

    Single source of truth for the Journey + reward pools. Gameplay reads it
    through journey_loader.
    """
    if _is_packaged_mode():
        data = AssetArchive.get_instance().read_xml_bytes("journeys.json")
        if data is not None:
            return data
    path = os.path.join(_dev_project_root(), "journeys.json")
    with open(path, "rb") as f:
        return f.read()


def crafting_bytes() -> bytes:
    """Read crafting_data.json — lives in project root / RO archive."""
    if _is_packaged_mode():
        data = AssetArchive.get_instance().read_xml_bytes("crafting_data.json")
        if data is not None:
            return data
    path = os.path.join(_dev_project_root(), "crafting_data.json")
    with open(path, "rb") as f:
        return f.read()


# ══════════════════════════════════════════════════════════════════════════════
# Server URL (from settings.ini)
# ══════════════════════════════════════════════════════════════════════════════

_DEFAULT_SERVER_URL = "https://4queens-relay.4queens.workers.dev"


def _is_dead_relay_url(url: str) -> bool:
    """Return True for the old Deno Deploy relay hosts (now dead)."""
    low = url.lower()
    return ".deno.net" in low or ".deno.dev" in low


def get_server_url() -> str:
    """Read multiplayer server URL from settings.ini, falling back to default.

    A phone keeps its own settings.ini in app storage from the first install,
    so an updated APK can still read an old relay URL there. Migrate old Deno
    relay URLs to the current default so existing installs keep working.
    """
    try:
        import configparser
        config = configparser.ConfigParser()
        data = read_settings_ini()
        config.read_string(data)
        url = config.get("Multiplayer", "server_url", fallback=_DEFAULT_SERVER_URL).strip()
        if not url or _is_dead_relay_url(url):
            return _DEFAULT_SERVER_URL
        return url
    except Exception:
        return _DEFAULT_SERVER_URL


# ══════════════════════════════════════════════════════════════════════════════
# Path helpers (for files that aren't in archives)
# ══════════════════════════════════════════════════════════════════════════════

def sim_results_path() -> str:
    """Return the directory for simulation results (never in archive)."""
    return os.path.join(_dev_project_root(), "sim-results")


def replay_path() -> str:
    """Return the directory for game replay logs (never in archive)."""
    return os.path.join(_dev_project_root(), "replay")


def mixer_pending_path() -> str:
    """Return the path for pending_mixer_rewards.xml (runtime temp state)."""
    return os.path.join(_dev_project_root(), "pending_mixer_rewards.xml")


def default_decks_path() -> str:
    """Return absolute path to default_decks.xml for tools that need a file path.

    NOTE: In packaged mode, this file lives inside the RO archive and won't be
    directly accessible as a file path. If called in packaged mode, use
    default_decks_bytes() instead and parse from bytes. This helper is primarily
    for dev-mode tools (DeckValidator, etc.) that require a filesystem path.
    """
    return os.path.join(_dev_project_root(), "default_decks.xml")


def collection_xml_path() -> str:
    """Return absolute path to collection.xml for tools that need a file path.

    NOTE: In packaged mode, this file lives inside the RW archive and won't be
    directly accessible as a file path. If called in packaged mode, use
    read_collection_xml() / write_collection_xml() instead. This helper is
    primarily for dev-mode tools (DeckValidator, get_filtered_cards_from_collection)
    that require a filesystem path.
    """
    return os.path.join(_dev_project_root(), "collection.xml")


def player_decks_path() -> str:
    """Return absolute path to player_decks.xml for tools that need a file path.

    NOTE: In packaged mode, this file lives inside the RW archive and won't be
    directly accessible as a file path. Use read_player_decks_xml() /
    write_player_decks_xml() instead. This helper is primarily for dev-mode
    tools that require a filesystem path.
    """
    return os.path.join(_dev_project_root(), "player_decks.xml")


def card_db_path() -> str:
    """Return absolute path to card_db.xml for tools that need a file path.

    NOTE: In packaged mode, this file lives inside the RO archive and won't be
    directly accessible as a file path. Use card_db_bytes() instead. This
    helper is primarily for dev-mode tools that require a filesystem path.
    """
    return os.path.join(_dev_project_root(), "card_db.xml")
