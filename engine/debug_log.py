"""
debug_log.py — Gated debug printing for 4Queens.

In development mode (running from source), ``debug()`` prints to stdout
as usual.  In production/packaged EXE builds (``sys.frozen``), debug
prints are **silenced** so that the terminal (if visible) or crash log
does not leak sensitive game state (opponent hands, deck contents, etc.).

Usage:
    from debug_log import debug
    debug(f"[AI] AI hand has {item_count} items")
"""

import sys
from datetime import datetime

# When running from a PyInstaller bundle, sys.frozen is set.
# In that case we silence debug prints to avoid leaking opponent info.
_DEBUG_ENABLED: bool = not getattr(sys, "frozen", False)


def debug(*args, **kwargs) -> None:
    """Print only when running from source (not in a packaged EXE).

    Accepts the same arguments as the built-in ``print()``.
    """
    if _DEBUG_ENABLED:
        print(*args, **kwargs)


def set_debug(enabled: bool) -> None:
    """Explicitly enable or disable debug output at runtime."""
    global _DEBUG_ENABLED
    _DEBUG_ENABLED = enabled


def timestamp() -> str:
    """Return local time formatted as HH:MM:SS:MS."""
    now = datetime.now()
    return f"{now:%H:%M:%S}:{now.microsecond // 1000:03d}"


def tprint(*args, **kwargs) -> None:
    """Print with a leading HH:MM:SS:MS timestamp (for communication logs)."""
    print(timestamp(), *args, **kwargs)
