"""
asset_archive.py — Singleton manager for password-protected .girl ZIP archives.

Two archives:
  game_data.girl   — read-only archive for game assets (XML, media)
  player_data.girl — read-write archive for player data (progress, collection)

Dev mode (no .girl archives present): all methods return None / empty,
allowing game_assets.py to fall through to direct file access.
"""

import os
import shutil
import sys
import tempfile
import zipfile
from typing import Optional


# ── Diagnostics log (written alongside the EXE, survives crashes) ─────────

def _debug_log(msg: str) -> None:
    """Append a diagnostic line to diagnostics.log in the user-data dir.

    Written in ``a`` mode so breadcrumbs accumulate even through crashes.
    Uses ``%APPDATA%/4Queens/`` so it's always writable (unlike Program Files).
    """
    try:
        log_path = os.path.join(get_user_data_dir(), "diagnostics.log")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"{msg}\n")
    except Exception:
        pass  # best-effort never crashes the caller

# ── Password constants ──────────────────────────────────────────────────────
_RO_PASSWORD = b"four_queens_ro_v1"   # game_data.girl (read-only)
_RW_PASSWORD = b"four_queens_rw_v1"   # player_data.girl (read-write)

# ── User-data directory (where player_data.girl lives) ──────────────────────
_USER_DATA_DIR_NAME = "4Queens"
_CACHE_DIR_NAME = "4Queens_cache"


def get_user_data_dir() -> str:
    """Return the path to %APPDATA%/4Queens/ (or ~/.local/share/4Queens on Linux)."""
    if os.name == "nt":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    else:
        base = os.environ.get("XDG_DATA_HOME", os.path.join(os.path.expanduser("~"), ".local", "share"))
    return os.path.join(base, _USER_DATA_DIR_NAME)


def get_temp_cache_dir() -> str:
    """Return the path to %TEMP%/4Queens_cache/."""
    return os.path.join(tempfile.gettempdir(), _CACHE_DIR_NAME)


def _game_data_path() -> str:
    """Return the expected path to game_data.girl alongside the EXE or in the project root."""
    # In PyInstaller, sys.executable is the EXE path
    exe_dir = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
    script_dir = os.path.dirname(os.path.abspath(__file__))
    # Check alongside the EXE first, then alongside this script
    candidates = [
        os.path.join(exe_dir, "game_data.girl"),
        os.path.join(script_dir, "game_data.girl"),
    ]
    _debug_log(f"_game_data_path: sys.frozen={getattr(sys, 'frozen', False)}")
    _debug_log(f"_game_data_path: exe_dir={exe_dir}")
    _debug_log(f"_game_data_path: script_dir={script_dir}")
    for cand in candidates:
        _debug_log(f"_game_data_path: checking {cand} -> exists={os.path.exists(cand)}")
        if os.path.exists(cand):
            return cand
    _debug_log(f"_game_data_path: NO ARCHIVE FOUND, returning {candidates[0]}")
    return candidates[0]


def _player_data_path() -> str:
    """Return the expected path to player_data.girl in the user data dir."""
    return os.path.join(get_user_data_dir(), "player_data.girl")


# ══════════════════════════════════════════════════════════════════════════════
# AssetArchive singleton
# ══════════════════════════════════════════════════════════════════════════════

class AssetArchive:
    """Singleton that manages both game_data.girl and player_data.girl."""

    _instance: Optional["AssetArchive"] = None

    def __init__(self) -> None:
        if AssetArchive._instance is not None:
            raise RuntimeError("AssetArchive is a singleton; use AssetArchive.get_instance()")
        self._ro_archive: Optional[zipfile.ZipFile] = None
        self._rw_archive: Optional[zipfile.ZipFile] = None
        self._rw_path: Optional[str] = None

    # ── Lifecycle ────────────────────────────────────────────────────────

    @classmethod
    def get_instance(cls) -> "AssetArchive":
        """Lazy singleton initializer."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def open_ro(self) -> bool:
        """Open game_data.girl read-only archive. Returns True if successful."""
        path = _game_data_path()
        _debug_log(f"open_ro: path={path}, exists={os.path.exists(path)}")
        if not os.path.exists(path):
            _debug_log("open_ro: game_data.girl NOT FOUND")
            return False
        try:
            self._ro_archive = zipfile.ZipFile(path, "r")
            # Verify password by attempting to read a member
            namelist = self._ro_archive.namelist()
            _debug_log(f"open_ro: archive opened, {len(namelist)} entries")
            if namelist:
                try:
                    self._ro_archive.read(namelist[0], pwd=_RO_PASSWORD)
                    _debug_log("open_ro: password verified OK")
                except RuntimeError:
                    # Wrong password — close and bail
                    self._ro_archive.close()
                    self._ro_archive = None
                    _debug_log(f"open_ro: WRONG PASSWORD for {path}")
                    return False
            return True
        except Exception as e:
            _debug_log(f"open_ro: FAILED to open {path}: {e}")
            self._ro_archive = None
            return False

    def open_rw(self) -> bool:
        """Open player_data.girl read-write archive. Returns True if successful."""
        path = _player_data_path()
        if not os.path.exists(path):
            return False
        try:
            self._rw_archive = zipfile.ZipFile(path, "a")
            self._rw_path = path
            return True
        except Exception as e:
            print(f"[AssetArchive] Failed to open {path}: {e}")
            self._rw_archive = None
            self._rw_path = None
            return False

    def close(self) -> None:
        """Close both archive handles."""
        if self._ro_archive is not None:
            try:
                self._ro_archive.close()
            except Exception:
                pass
            self._ro_archive = None
        if self._rw_archive is not None:
            try:
                self._rw_archive.close()
            except Exception:
                pass
            self._rw_archive = None
            self._rw_path = None

    def cleanup(self) -> None:
        """Delete temp cache directory. Call on app exit."""
        self.close()
        cache_dir = get_temp_cache_dir()
        if os.path.exists(cache_dir):
            try:
                shutil.rmtree(cache_dir)
                print(f"[AssetArchive] Deleted temp cache: {cache_dir}")
            except Exception as e:
                print(f"[AssetArchive] Failed to delete temp cache: {e}")

    # ── Read-only archive methods ────────────────────────────────────────

    def is_ro_open(self) -> bool:
        return self._ro_archive is not None

    def read_xml_bytes(self, filename: str) -> Optional[bytes]:
        """Read raw XML bytes from RO archive. Returns None on failure."""
        if self._ro_archive is None:
            return None
        try:
            return self._ro_archive.read(filename, pwd=_RO_PASSWORD)
        except KeyError:
            print(f"[AssetArchive] '{filename}' not found in RO archive")
            return None
        except Exception as e:
            print(f"[AssetArchive] Failed to read '{filename}': {e}")
            return None

    def read_media_bytes(self, rel_path: str) -> Optional[bytes]:
        """Read raw media bytes (PNG, TTF, MP3) from RO archive."""
        if self._ro_archive is None:
            return None
        try:
            return self._ro_archive.read(rel_path.replace("\\", "/"), pwd=_RO_PASSWORD)
        except KeyError:
            return None
        except Exception as e:
            print(f"[AssetArchive] Failed to read media '{rel_path}': {e}")
            return None

    def extract_all_media(self, cache_dir: str) -> None:
        """Extract all card_art/, fonts/, bg_music/, bg_art/ to temp cache.

        Called once at startup during the loading screen.
        Only extracts files that don't already exist in the cache.
        """
        if self._ro_archive is None:
            return

        media_prefixes = ["card_art/", "fonts/", "bg_music/", "bg_art/", "heal_art/"]
        extracted = 0
        skipped = 0

        for name in self._ro_archive.namelist():
            # Normalize path separators
            norm_name = name.replace("\\", "/")
            # Check if this path belongs to a media prefix
            is_media = any(norm_name.startswith(prefix) for prefix in media_prefixes)
            if not is_media:
                continue
            # Skip directories
            if norm_name.endswith("/"):
                continue

            target_path = os.path.join(cache_dir, norm_name)
            if os.path.exists(target_path):
                skipped += 1
                continue

            try:
                data = self._ro_archive.read(name, pwd=_RO_PASSWORD)
                os.makedirs(os.path.dirname(target_path), exist_ok=True)
                with open(target_path, "wb") as f:
                    f.write(data)
                extracted += 1
            except Exception as e:
                print(f"[AssetArchive] Failed to extract '{name}': {e}")

        if extracted > 0 or skipped > 0:
            print(f"[AssetArchive] Extracted {extracted} media files ({skipped} already cached)")

    def seed_writable_files(self, rw_archive_path: str) -> bool:
        """On first run, extract default files from RO archive into a new player_data.girl.

        Returns True if first run (seeded), False if player_data.girl already exists.
        """
        if os.path.exists(rw_archive_path):
            return False  # Already exists — not first run

        if self._ro_archive is None:
            print("[AssetArchive] Cannot seed — RO archive not open")
            return False

        # Default files to seed from RO archive
        seed_mapping = {
            "collection_default.xml": "collection.xml",
            "PlayerProgress_default.xml": "PlayerProgress.xml",
            "player_decks_default.xml": "player_decks.xml",
            "settings_default.ini": "settings.ini",
        }

        os.makedirs(os.path.dirname(rw_archive_path), exist_ok=True)

        try:
            with zipfile.ZipFile(rw_archive_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for src_name, dst_name in seed_mapping.items():
                    data = self.read_xml_bytes(src_name)
                    if data is None:
                        # Create empty default if seed file not in RO archive
                        data = self._empty_default_for(dst_name)
                    zf.writestr(dst_name, data)
            print(f"[AssetArchive] Seeded {rw_archive_path} with default files")
            return True
        except Exception as e:
            print(f"[AssetArchive] Failed to seed {rw_archive_path}: {e}")
            return False

    @staticmethod
    def _empty_default_for(filename: str) -> bytes:
        """Return a minimal XML/text default for a writable file."""
        if filename == "collection.xml":
            return b'<?xml version="1.0" encoding="utf-8"?>\n<collection xsi:noNamespaceSchemaLocation="collection.xsd" player_id="1">\n</collection>\n'
        elif filename == "PlayerProgress.xml":
            return b'<?xml version="1.0" encoding="utf-8"?>\n<player_progress>\n    <currency>250</currency>\n    <quest_refresh_date>2025-01-01</quest_refresh_date>\n    <completed_quests></completed_quests>\n    <quest_progress></quest_progress>\n    <opponent_defeat_count>0</opponent_defeat_count>\n</player_progress>\n'
        elif filename == "player_decks.xml":
            return b'<?xml version="1.0" encoding="utf-8"?>\n<player_decks xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="player_decks.xsd">\n</player_decks>\n'
        elif filename == "settings.ini":
            return b"[DEFAULT]\n[Settings]\nvolume = 50\nusername = Player1\n[customization]\nactive_playlist = bgm_1,bgm_2,bgm_3\n"
        return b""

    # ── Read-Write archive methods ───────────────────────────────────────

    def is_rw_open(self) -> bool:
        return self._rw_archive is not None

    def read_writable_xml(self, filename: str) -> Optional[bytes]:
        """Read XML from RW archive. Returns None on failure."""
        if self._rw_archive is None:
            return None
        try:
            data = self._rw_archive.read(filename, pwd=_RW_PASSWORD)
            return data
        except KeyError:
            return None
        except RuntimeError:
            # Wrong password — try without (some archives may not be encrypted)
            try:
                return self._rw_archive.read(filename)
            except Exception:
                return None
        except Exception as e:
            print(f"[AssetArchive] Failed to read writable '{filename}': {e}")
            return None

    def write_writable_xml(self, filename: str, data: bytes) -> bool:
        """Write XML into RW archive.

        Decrypts entire archive, updates the file, re-encrypts, and writes back
        atomically (write to temp, then rename).

        On Windows the RW archive handle MUST be closed before os.replace().
        """
        rw_path = self._rw_path
        if rw_path is None or not os.path.exists(rw_path):
            print(f"[AssetArchive] Cannot write '{filename}' — no RW archive open")
            return False

        # Close the RW handle FIRST — Windows cannot os.replace() an open file
        if self._rw_archive is not None:
            try:
                self._rw_archive.close()
            except Exception:
                pass
            self._rw_archive = None

        try:
            # Read all existing entries into memory
            entries: dict[str, bytes] = {}
            with zipfile.ZipFile(rw_path, "r") as zf:
                for name in zf.namelist():
                    try:
                        entries[name] = zf.read(name, pwd=_RW_PASSWORD)
                    except RuntimeError:
                        try:
                            entries[name] = zf.read(name)
                        except Exception:
                            entries[name] = b""
                    except Exception:
                        entries[name] = b""

            # Update the file
            entries[filename] = data

            # Write new archive to temp location
            fd, tmp_path = tempfile.mkstemp(suffix=".girl", dir=os.path.dirname(rw_path))
            os.close(fd)
            try:
                with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zf:
                    for name, content in entries.items():
                        zf.writestr(name, content)
                # Atomically replace (handle is closed, so this works on Windows)
                os.replace(tmp_path, rw_path)
            except Exception:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
                raise

            # Re-open the RW archive for subsequent reads
            self._rw_archive = zipfile.ZipFile(rw_path, "a")
            return True

        except Exception as e:
            # Ensure handle is re-opened even after failure
            if self._rw_archive is None and os.path.exists(rw_path):
                try:
                    self._rw_archive = zipfile.ZipFile(rw_path, "a")
                except Exception:
                    pass
            print(f"[AssetArchive] Failed to write '{filename}' to RW archive: {e}")
            return False

    def list_writable_files(self) -> list[str]:
        """List all filenames in the RW archive."""
        if self._rw_archive is None:
            return []
        try:
            return self._rw_archive.namelist()
        except Exception:
            return []

    def has_writable_file(self, filename: str) -> bool:
        """Check if a file exists in the RW archive."""
        if self._rw_archive is None:
            return False
        try:
            self._rw_archive.getinfo(filename)
            return True
        except KeyError:
            return False
        except Exception:
            return False
