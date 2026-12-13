"""Single source of truth for the game version string.

Bump this before each release build. Both package_builder.py and the
game client import this value so there's only one place to edit.
"""
import hashlib
import sys

GAME_VERSION = "0.0.85"

# Cached EXE hash — computed once at runtime when the player first queues
# for multiplayer.  Used by the relay server to reject tampered clients.
_cached_exe_hash: str | None = None


def get_runtime_exe_hash() -> str:
    """Compute SHA-256 of the running executable.

    Cached after the first call so we only hash the ~150 MB EXE once
    per session. On non-PyInstaller environments (e.g. running from Thonny or
    ``python main.py``), the hash is intentionally empty because
    ``sys.executable`` is the Python interpreter, not the game client.
    The relay server skips the EXE check for an empty client hash. Frozen
    PyInstaller builds hash their own ``4Queens.exe`` and remain strictly
    validated.


    Returns:
        ``"sha256:..."`` on success, ``""`` on failure or dev mode.
    """
    global _cached_exe_hash
    if _cached_exe_hash is not None:
        return _cached_exe_hash

    # In source/Thonny mode, sys.executable is the Python interpreter rather
    # than the game client. Never report that interpreter hash as a 4Queens
    # EXE hash; the relay treats an empty value as development mode. Frozen
    # PyInstaller builds are the only clients that have a real game EXE to
    # validate.
    if not getattr(sys, "frozen", False):
        _cached_exe_hash = ""
        return _cached_exe_hash

    try:
        exe_path = sys.executable
        sha = hashlib.sha256()
        with open(exe_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                sha.update(chunk)
        _cached_exe_hash = f"sha256:{sha.hexdigest()}"
    except Exception:
        _cached_exe_hash = ""

    return _cached_exe_hash
