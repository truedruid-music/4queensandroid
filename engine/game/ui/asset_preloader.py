"""Asset & data preloading helpers for startup/loading screens.

Preloads the card database and player decks into module-level caches so
that screens (DeckBuilder, CardGame, AIOpponent, etc.) can share a single
parsed copy instead of each re-reading ``card_db.xml`` from disk.

Also preloads card art PNGs so Kivy's own internal texture cache is warm
on first use — we no longer try to inject into the ``kv.image`` cache
because Kivy's cache key format (``filename|mipmap|index``) and 60 s
timeout make manual injection unreliable.
"""

import glob
import os
from typing import Dict, Optional

from kivy.core.image import Image as CoreImage
import game_assets

# ---------------------------------------------------------------------------
# Module-level data caches (populated once at startup, shared by all screens)
# ---------------------------------------------------------------------------
_CARD_DB: Optional[Dict] = None  # card_number -> Card
_CARD_DB_ALL: Optional[Dict] = None  # full load_all_sets_db() result
_DECKS: Optional[Dict] = None   # {"player": [...], "default": [...]}

# Hold references so preloaded textures stay warm in Kivy's own cache.
_PRELOADED_CARD_ART: Dict[str, CoreImage] = {}


def _norm_asset_key(path: str) -> str:
    """Normalise a file path into a cache-friendly key (forward-slash, lower, stripped)."""
    return str(path).replace("\\", "/").lower().strip()


# ---------------------------------------------------------------------------
# Data preloading — card database
# ---------------------------------------------------------------------------

def get_card_db() -> Dict:
    """Return the shared card database dictionary (card_number -> Card).

    Lazily loads on first call if not already preloaded, so this is safe
    to call from anywhere at any time.
    """
    global _CARD_DB
    if _CARD_DB is None:
        from net.card_db_loader import load_card_db_lookup
        _CARD_DB = load_card_db_lookup()
    return _CARD_DB


def get_card_db_indexes() -> Dict:
    """Return the shared multi-set card database indexes.

    Returns ``{"by_number": ..., "by_set": ..., "by_id": ..., "sets_loaded": [...]}``
    from ``net.card_db_loader.load_all_sets_db()``, cached at module level.
    """
    global _CARD_DB_ALL
    if _CARD_DB_ALL is None:
        from net.card_db_loader import load_all_sets_db
        _CARD_DB_ALL = load_all_sets_db()
    return _CARD_DB_ALL


def get_card_db_by_set() -> Dict:
    """Return the canonical ``(set_id, card_number) -> Card`` index."""
    return get_card_db_indexes()["by_set"]


def get_card_db_by_id() -> Dict:
    """Return the string-keyed ``"SET2:1" -> Card`` index."""
    return get_card_db_indexes()["by_id"]


def preload_card_db() -> Dict[str, int]:
    """Preload the card database into memory.

    Returns dict with loaded/failed/total counts.
    """
    try:
        db = get_card_db()
        return {"loaded": len(db), "failed": 0, "total": len(db)}
    except Exception as exc:
        print(f"[asset_preloader] Failed to preload card_db: {exc}")
        return {"loaded": 0, "failed": 1, "total": 1}


# ---------------------------------------------------------------------------
# Data preloading — player decks
# ---------------------------------------------------------------------------

def get_decks(force_refresh: bool = False) -> Dict:
    """Return the shared deck data (``{"player": [...], "default": [...]}``).

    Set *force_refresh* to ``True`` after the deck builder saves changes
    so the next call re-reads from disk.
    """
    global _DECKS
    if _DECKS is None or force_refresh:
        from load_player_decks import load_grouped_decks
        _DECKS = load_grouped_decks()
    return _DECKS


def preload_decks() -> Dict[str, int]:
    """Preload player and default deck data into memory.

    Returns dict with counts.
    """
    try:
        decks = get_decks()
        total = len(decks.get("player", [])) + len(decks.get("default", []))
        return {"loaded": total, "failed": 0, "total": total}
    except Exception as exc:
        print(f"[asset_preloader] Failed to preload decks: {exc}")
        return {"loaded": 0, "failed": 1, "total": 1}


# ---------------------------------------------------------------------------
# Image preloading — warm Kivy's own internal texture cache
# ---------------------------------------------------------------------------

def get_preloaded_count() -> int:
    """Return number of currently retained preloaded card textures."""
    return len(_PRELOADED_CARD_ART)


def get_preloaded_card_art(path: str) -> Optional[CoreImage]:
    """Return a preloaded CoreImage if available for this path or basename."""
    if not path:
        return None

    norm = _norm_asset_key(path)
    if norm in _PRELOADED_CARD_ART:
        return _PRELOADED_CARD_ART[norm]

    base = _norm_asset_key(os.path.basename(path))
    return _PRELOADED_CARD_ART.get(base)


def get_preloaded_texture(path: str):
    """Return just the Texture from a preloaded CoreImage, or None."""
    img = get_preloaded_card_art(path)
    if img is not None:
        return img.texture
    return None


def preload_card_art_generator(
    card_art_dir: str | None = None,
    batch_size: int = 8,
    max_images: Optional[int] = None,
):
    """Generator that loads card art in batches, yielding progress after each.

    Yields ``(loaded, total)`` after every *batch_size* images so the
    caller can update a progress bar and then schedule the next batch
    via ``Clock.schedule_once`` — keeping the UI responsive.

    Already-loaded images (present in ``_PRELOADED_CARD_ART``) are
    skipped, making this function idempotent — safe to call even if
    some cards were loaded by a prior ``ensure_card_art_loaded`` call.

    Args:
        card_art_dir: Directory containing card PNG files.
            Defaults to ``game_assets.card_art_path("")`` (dev: project card_art/,
            packaged: temp cache).
        batch_size: Number of images per batch.
        max_images: Optional cap on total images loaded.

    Yields:
        ``(loaded_count, total_count)`` after each batch.
    """
    if card_art_dir is None:
        card_art_dir = game_assets.card_art_path("")
    pattern = os.path.join(card_art_dir, "card_*.png")
    image_paths = sorted(glob.glob(pattern))

    if max_images is not None:
        image_paths = image_paths[: max(0, int(max_images))]

    total = len(image_paths)
    loaded = 0
    failed = 0

    for start in range(0, total, batch_size):
        batch = image_paths[start : start + batch_size]
        for image_path in batch:
            norm_key = _norm_asset_key(image_path)
            base_key = _norm_asset_key(os.path.basename(image_path))
            # Skip images already loaded (idempotent)
            if norm_key in _PRELOADED_CARD_ART or base_key in _PRELOADED_CARD_ART:
                loaded += 1
                continue
            try:
                img = CoreImage(image_path)
                _ = img.texture
                _PRELOADED_CARD_ART[norm_key] = img
                _PRELOADED_CARD_ART[base_key] = img
                loaded += 1
            except Exception:
                failed += 1
                loaded += 1  # still count toward progress

        yield loaded, total


# ---------------------------------------------------------------------------
# Lazy-loading helpers
# ---------------------------------------------------------------------------

def get_card_art_load_status() -> Dict[str, int]:
    """Return how many card art images are loaded vs. total available.

    Useful for deciding whether background trickle-loading is still needed,
    or for showing a status message in the deckbuilder.
    """
    pattern = os.path.join(game_assets.card_art_path(""), "card_*.png")
    image_paths = sorted(glob.glob(pattern))
    total = len(image_paths)
    loaded = sum(
        1 for p in image_paths
        if _norm_asset_key(p) in _PRELOADED_CARD_ART
    )
    return {"loaded": loaded, "total": total}


def is_card_art_fully_loaded() -> bool:
    """Return True if all card_*.png images have been preloaded."""
    status = get_card_art_load_status()
    return status["loaded"] >= status["total"]


def ensure_card_art_loaded() -> bool:
    """Synchronously load any remaining card art images.

    Called before entering the deckbuilder to guarantee all 135 card images
    are in ``_PRELOADED_CARD_ART``.  Skips already-loaded images
    (idempotent), so if background loading already completed this returns
    immediately.

    Returns ``True`` if any new images were loaded, ``False`` if all were
    already present.
    """
    if is_card_art_fully_loaded():
        return False

    pattern = os.path.join(game_assets.card_art_path(""), "card_*.png")
    image_paths = sorted(glob.glob(pattern))
    any_loaded = False

    for image_path in image_paths:
        norm_key = _norm_asset_key(image_path)
        base_key = _norm_asset_key(os.path.basename(image_path))
        if norm_key in _PRELOADED_CARD_ART or base_key in _PRELOADED_CARD_ART:
            continue
        try:
            img = CoreImage(image_path)
            _ = img.texture
            _PRELOADED_CARD_ART[norm_key] = img
            _PRELOADED_CARD_ART[base_key] = img
            any_loaded = True
        except Exception:
            pass

    return any_loaded


def preload_extra_images(paths: list) -> Dict[str, int]:
    """Preload additional images (e.g. cardback) into memory.

    Returns dict with loaded/failed/total counts.
    """
    loaded = 0
    failed = 0
    for image_path in paths:
        if not image_path or not os.path.exists(image_path):
            continue
        try:
            img = CoreImage(image_path)
            _ = img.texture
            norm_key = _norm_asset_key(image_path)
            base_key = _norm_asset_key(os.path.basename(image_path))
            _PRELOADED_CARD_ART[norm_key] = img
            _PRELOADED_CARD_ART[base_key] = img
            loaded += 1
        except Exception:
            failed += 1
    return {"loaded": loaded, "failed": failed, "total": len(paths)}
