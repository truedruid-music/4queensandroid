"""Card DB loader for multiplayer server."""
import hashlib
import os
from lxml import etree

try:
    from card import Card
except ModuleNotFoundError:
    # Support running server from inside the net/ directory.
    import os
    import sys

    _THIS_DIR = os.path.dirname(os.path.abspath(__file__))
    _PROJECT_ROOT = os.path.dirname(_THIS_DIR)
    if _PROJECT_ROOT not in sys.path:
        sys.path.insert(0, _PROJECT_ROOT)
    from card import Card
import game_assets
import card_tags


# ---------------------------------------------------------------------------
# Set registration table — THE single place a new set gets added.
# Order matters: it is the load order AND the bundle-hash order.
# ---------------------------------------------------------------------------
SET_DB_FILES = [
    ("SET1", "card_db.xml"),
    ("SET2", "card_db_set2.xml"),
]

# THE SET GATE — the single switch that ships a set to players.
#
# Every content path reads this list: the card pools (single- and
# multiplayer deckbuilder, new-deck wizard), pack / draft / mixer pulls,
# and the multiplayer "Queue Match" legality check. A set that is absent
# here is fully dormant: none of its cards are awarded, offered or
# deckbuildable. Its data on disk (card DB, existing collection entries)
# is left untouched, so flipping the switch back restores it.
#
# To ship a set: append its id (e.g. ["SET1", "SET2"]).
# OB build: only SET1 is enabled (all SET2 content blocked until launch).
LEGAL_SETS = ["SET1"]


def is_set_enabled(set_id) -> bool:
    """Return True when ``set_id`` is shipped and may appear to the player."""
    return (set_id or "SET1").upper() in {s.upper() for s in LEGAL_SETS}


def filter_enabled_sets(card_db_by_set: dict) -> dict:
    """Return a ``(set_id, card_number) -> Card`` index without disabled sets."""
    return {
        key: card
        for key, card in (card_db_by_set or {}).items()
        if is_set_enabled(key[0])
    }


def load_all_sets_db():
    """Load the card databases of ALL valid sets into indexed lookups.

    Returns a dict with:
      by_number   : dict[int, Card]  — legacy flat lookup. Colliding numbers
                    resolve to the FIRST set (SET1) so existing
                    ``dict.get(number)`` call sites keep working.
      by_set      : dict[tuple[str, int], Card] — canonical set-aware index
                    ``(set_id, card_number) -> Card``.
      by_id       : dict[str, Card] — string-keyed ``"SET2:1" -> Card`` for
                    wire/log/debug convenience.
      sets_loaded : list[str] — the resolved set ids in load order.
    """
    by_number = {}
    by_set = {}
    by_id = {}
    sets_loaded = []
    for set_id, file_name in SET_DB_FILES:
        try:
            data = game_assets.card_db_bytes(file_name)
            card_db_xml = etree.fromstring(data)
        except Exception as exc:
            raise RuntimeError(
                f"Failed to load card set {set_id} from {file_name}: {exc}"
            )
        parsed = _parse_card_lookup(card_db_xml, default_set_identifier=set_id)
        sets_loaded.append(set_id)
        for card_number, card_obj in parsed.items():
            # Legacy flat dict: first set wins (SET1-first semantics).
            if card_number not in by_number:
                by_number[card_number] = card_obj
            # Canonical set-aware indexes: every set gets its own entry.
            by_set[(set_id, card_number)] = card_obj
            by_id[f"{set_id}:{card_number}"] = card_obj
    return {
        "by_number": by_number,
        "by_set": by_set,
        "by_id": by_id,
        "sets_loaded": sets_loaded,
    }


def load_card_db_lookup(card_db_path=None):
    if card_db_path is None:
        # In packaged mode, load from archive; in dev mode, use project root.
        try:
            data = game_assets.card_db_bytes()
            card_db_xml = etree.fromstring(data)
            return _parse_card_lookup(card_db_xml)
        except Exception as e:
            raise RuntimeError(f"Failed to load card DB from game_assets: {e}")

    this_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(this_dir)

    # Make lookup independent of the current working directory.
    resolved_path = card_db_path
    if not os.path.isabs(resolved_path):
        if not os.path.exists(resolved_path):
            candidate = os.path.join(project_root, card_db_path)
            if os.path.exists(candidate):
                resolved_path = candidate

    if not os.path.exists(resolved_path):
        raise FileNotFoundError(
            f"Could not find card DB XML: '{card_db_path}' "
            f"(resolved path: '{resolved_path}')"
        )

    card_db_xml = etree.parse(resolved_path).getroot()
    return _parse_card_lookup(card_db_xml)


def compute_card_db_hash() -> str:
    """Compute SHA-256 hex digest of the SET1 card database XML bytes.

    Legacy single-set hash. Kept for backward compatibility; new code
    should prefer :func:`compute_sets_bundle_hash` which covers all sets.

    Returns:
        A 64-char hex string (or any str that both sides agree on).
    """
    data = game_assets.card_db_bytes()
    return "sha256:" + hashlib.sha256(data).hexdigest()


def compute_sets_bundle_hash() -> str:
    """Compute SHA-256 over the combined bytes of every loaded set.

    Concatenates each set file's raw bytes in ``SET_DB_FILES`` order, so
    adding a new set (or editing any set XML) changes the hash. Both the
    client and server compute this independently to verify they agree on
    the full multi-set card database before a match begins.

    Returns:
        A ``"sha256:"``-prefixed hex digest.
    """
    hasher = hashlib.sha256()
    for _set_id, file_name in SET_DB_FILES:
        hasher.update(game_assets.card_db_bytes(file_name))
    return "sha256:" + hasher.hexdigest()


def _parse_card_lookup(card_db_xml, default_set_identifier="SET1"):
    """Parse an lxml Element/ElementTree into a card_number -> Card dict.

    Cards whose XML lacks a ``<set_identifier>`` tag are assigned
    *default_set_identifier* (SET1 unless the caller says otherwise).
    """
    if hasattr(card_db_xml, 'getroot'):
        card_db_xml = card_db_xml.getroot()
    # Deckbuilding tags: hand registry (card_tags.xml) + derived curve/tribe.
    # The registry loader never raises and caches against file bytes; a
    # missing/corrupt file degrades to derived-only tags (spec §12).
    # Tags are UI/deckbuilding metadata only — never used for legality.
    tag_registry = card_tags.load_card_tags()
    card_lookup_dict = {}
    for card in card_db_xml.xpath("//card"):
        card_number = int(card.find("card_number").text) if card.find("card_number") is not None else None
        if not card_number:
            continue
        card_obj = Card(
            name=card.find("name").text if card.find("name") is not None else "",
            white_cost=int(card.find("white_cost").text) if card.find("white_cost") is not None else 0,
            black_cost=int(card.find("black_cost").text) if card.find("black_cost") is not None else 0,
            pink_cost=int(card.find("pink_cost").text) if card.find("pink_cost") is not None else 0,
            green_cost=int(card.find("green_cost").text) if card.find("green_cost") is not None else 0,
            blue_cost=int(card.find("blue_cost").text) if card.find("blue_cost") is not None else 0,
            yellow_cost=int(card.find("yellow_cost").text) if card.find("yellow_cost") is not None else 0,
            girl_cost=int(card.find("girl_cost").text) if card.find("girl_cost") is not None else 0,
            text=card.find("text").text if card.find("text") is not None else "",
            flavor_text=card.find("flavor_text").text if card.find("flavor_text") is not None else "",
            picture=card.find("picture").text if card.find("picture") is not None else "",
            logic=card.find("logic").text if card.find("logic") is not None else "",
            card_type=card.find("card_type").text if card.find("card_type") is not None else "ACTION",
            rarity=card.find("rarity").text if card.find("rarity") is not None else "C",
            card_number=card_number,
            set_identifier=card.find("set_identifier").text if (card.find("set_identifier") is not None and card.find("set_identifier").text) else default_set_identifier,
            sub_type=card.find("sub_type").text if card.find("sub_type") is not None else "",
            is_revealed=(card.find("is_revealed").text.lower() == "true") if card.find("is_revealed") is not None else False,
            current_state=card.find("current_state").text if card.find("current_state") is not None else "DECK",
        )
        card_obj.tags = card_tags.tags_for(card_obj, registry=tag_registry)
        card_lookup_dict[card_number] = card_obj
    return card_lookup_dict

