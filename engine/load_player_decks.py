import os
import xml.etree.ElementTree as ET

import deck_power_loader
import game_assets


# Default paths for backward-compatible function signatures.
# When called without an explicit path, the functions resolve via game_assets.
PLAYER_DECKS_FILE = game_assets.player_decks_path()
DEFAULT_DECKS_FILE = game_assets.default_decks_path()


def _parse_decks(xml_file, is_readonly=False):
    """Load deck dicts from a single XML file or bytes (packaged mode).

    Args:
        xml_file: Path to the XML file (dev mode) or a sentinel used to
            determine which archive file to read (packaged mode).
        is_readonly: If True, mark every deck as read-only (used for
            default/built-in decks that the player should not edit directly).
    """
    # The default player/default deck files go through game_assets even when
    # a file with that path exists on disk.  On Android the engine folder sits
    # in the read-only APK, and storage.install_writable_paths() points
    # game_assets.read_player_decks_xml() at the app's private copy.  Reading
    # the shipped file here hid every saved deck on the phone.
    resolved = os.path.abspath(str(xml_file))
    player_path = os.path.abspath(game_assets.player_decks_path())
    default_path = os.path.abspath(game_assets.default_decks_path())
    same = os.path.normcase
    if same(resolved) == same(player_path):
        root = ET.fromstring(game_assets.read_player_decks_xml())
    elif same(resolved) == same(default_path):
        root = ET.fromstring(game_assets.default_decks_bytes())
    elif os.path.exists(xml_file):
        tree = ET.parse(xml_file)
        root = tree.getroot()
    else:
        # Packaged mode — determine which archive file to read
        if "default_decks" in str(xml_file):
            data = game_assets.default_decks_bytes()
        elif "player_decks" in str(xml_file):
            data = game_assets.read_player_decks_xml()
        else:
            return []
        root = ET.fromstring(data)
    decks = []

    for deck in root.findall("deck"):
        deck_id = deck.get("deck_id")
        player_id = deck.get("player_id")
        deck_name = deck.get("deck_name")
        is_multiplayer = deck.get("is_Multiplayer", "No")

        # Deck Power: <deck_fx name="Scrounger"/>. Decks written before this
        # feature (or with an unrecognised name) resolve to the default power,
        # so nothing on disk has to be migrated.
        fx_el = deck.find("deck_fx")
        deck_fx = deck_power_loader.resolve_power(
            fx_el.get("name") if fx_el is not None else None
        )

        cards = []
        for card in deck.findall("card"):
            card_number = card.get("card_number")
            quantity = card.get("quantity")
            cards.append(
                {
                    "card_number": card_number,
                    "quantity": int(quantity),
                    # The set id must survive parsing: deck legality and the
                    # set gate are decided per (set, card_number), never by the
                    # bare number (SET1 and SET2 share numbers).
                    "set_identifier": (card.get("set_identifier") or "SET1").upper(),
                }
            )

        decks.append(
            {
                "deck_id": deck_id,
                "player_id": player_id,
                "deck_name": deck_name,
                "is_Multiplayer": is_multiplayer,
                "is_readonly": is_readonly,
                "deck_fx": deck_fx,
                "cards": cards,
            }
        )
    return decks


def deck_uses_disabled_sets(deck) -> bool:
    """True when ``deck`` contains a card from a set gated off by LEGAL_SETS."""
    from net.card_db_loader import is_set_enabled

    for card in deck.get("cards", ()) or ():
        if isinstance(card, dict) and not is_set_enabled(card.get("set_identifier")):
            return True
    return False


def filter_enabled_decks(decks) -> list:
    """Drop saved decks that use a disabled set (see LEGAL_SETS).

    The deck stays in its XML untouched — it is only hidden from the deck
    lists — so re-enabling the set restores every deck.
    """
    return [deck for deck in (decks or ()) if not deck_uses_disabled_sets(deck)]


def load_player_decks(xml_file=PLAYER_DECKS_FILE, include_disabled_sets=False):
    """Backward-compatible API: load player-created decks only.

    Decks using a disabled set (LEGAL_SETS) are hidden unless
    *include_disabled_sets* is True, which is reserved for tools/tests.
    """
    decks = _parse_decks(xml_file)
    return decks if include_disabled_sets else filter_enabled_decks(decks)


def load_default_decks(
    xml_file=DEFAULT_DECKS_FILE,
    available_to_player_id=None,
    include_disabled_sets=False,
):
    """
    Load built-in client decks.

    Default decks are always marked read-only.  If available_to_player_id
    is provided, only return default decks whose player_id matches that
    value in default_decks.xml.  Decks using a disabled set are hidden
    unless *include_disabled_sets* is True.
    """
    decks = _parse_decks(xml_file, is_readonly=True)
    if not include_disabled_sets:
        decks = filter_enabled_decks(decks)
    if available_to_player_id is None:
        return decks
    wanted = str(available_to_player_id)
    return [d for d in decks if str(d.get("player_id")) == wanted]


def load_grouped_decks(player_file=PLAYER_DECKS_FILE, default_file=DEFAULT_DECKS_FILE, mode_filter=None):
    """
    Return grouped deck data used by deckbuilder and selection popups.

    Args:
        player_file: Path to the player-created decks XML.
        default_file: Path to the built-in default decks XML.
        mode_filter: Optional mode filter for player decks:
            - None: return all decks (backward-compatible default).
            - "sp": return only single-player decks (is_Multiplayer != "Yes").
            - "mp": return all decks (multiplayer sees everything).

    Output format:
    {
        "player": [deck_dict, ...],
        "default": [deck_dict, ...],
    }
    """
    player_decks = load_player_decks(player_file)

    # Apply mode filter to player-created decks if requested.
    # Default decks are always included (they are inherently SP for the client).
    if mode_filter == "sp":
        player_decks = [
            d for d in player_decks
            if d["is_Multiplayer"].strip().lower() != "yes"
        ]
    # "mp" or None: no filtering (multiplayer shows all decks)

    return {
        "player": player_decks,
        # Player-facing default decks (available to player_id=1 only).
        "default": load_default_decks(default_file, available_to_player_id="1"),
    }


def load_all_decks(player_file=PLAYER_DECKS_FILE, default_file=DEFAULT_DECKS_FILE, mode_filter=None):
    """Load all decks as a single list with player decks shown first.

    Args:
        mode_filter: Passed through to load_grouped_decks. See that
            function's docstring for details.
    """
    grouped = load_grouped_decks(player_file, default_file, mode_filter=mode_filter)
    return grouped["player"] + grouped["default"]


def load_ai_default_decks(default_file=DEFAULT_DECKS_FILE, include_disabled_sets=False):
    """Load default decks reserved for AI opponents (player_id=2)."""
    return load_default_decks(
        default_file,
        available_to_player_id="2",
        include_disabled_sets=include_disabled_sets,
    )