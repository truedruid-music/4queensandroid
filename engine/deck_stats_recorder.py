"""
Deck Stats Recorder - core data structures and file I/O for deck gameplay statistics.

Stores per-match summaries with turn-level snapshots in JSON files under stats/.
One file per game mode: stats/deck_stats_sp.json (game_mode="ai"),
                       stats/deck_stats_mp.json (game_mode="multiplayer").

Uses atomic writes (write to .tmp, then os.replace) to prevent corruption.
Corrupted files on read are logged and wiped (fresh start).
"""
import json
import os
import hashlib
import uuid
from datetime import datetime, timezone

# Safe to import from card.py since it doesn't import this module
from card import CardType, CurrentState


# ---------------------------------------------------------------------------
#  File paths
# ---------------------------------------------------------------------------

STATS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stats")

MODE_FILE_MAP = {
    "ai":           "deck_stats_sp.json",
    "multiplayer":  "deck_stats_mp.json",
}


def _stats_path(game_mode: str) -> str:
    """Return the absolute path to the stats file for a given game_mode."""
    filename = MODE_FILE_MAP.get(game_mode)
    if filename is None:
        raise ValueError(f"Unknown game_mode for deck stats: {game_mode!r}")
    return os.path.join(STATS_DIR, filename)


# ---------------------------------------------------------------------------
#  Version hashing utility
# ---------------------------------------------------------------------------

def compute_version_canonical(card_list, deck_power=None):
    """Compute the canonical string for a deck's card composition.

    card_list: iterable of (card_number, quantity) tuples.
    deck_power: optional Deck Power name. When supplied it is prepended as
        ``fx:<Name>|`` so swapping a deck's power counts as a new version.
        Omitted/blank keeps the historical card-only canonical string, so
        existing hashes stay stable for card-only callers.
    Returns a compact string like "6:1|36:3|39:3".
    """
    sorted_pairs = sorted(card_list, key=lambda p: int(p[0]))
    canonical = "|".join(f"{cn}:{qty}" for cn, qty in sorted_pairs)
    if deck_power:
        canonical = f"fx:{deck_power}|{canonical}"
    return canonical


def compute_version_hash(card_list, deck_power=None):
    """Compute a short version hash from a deck's composition + Deck Power.

    card_list: iterable of (card_number, quantity) tuples.
    deck_power: optional Deck Power name (see compute_version_canonical).
    Returns first 12 hex chars of SHA-256 of the sorted canonical string.
    """
    canonical = compute_version_canonical(card_list, deck_power)
    full_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return full_hash[:12]


# ---------------------------------------------------------------------------
#  Aggregate computation
# ---------------------------------------------------------------------------

def recompute_aggregate(matches):
    """Recompute aggregate stats from a list of match dicts.

    Returns a dict with matches_played, wins, losses, forfeits, winrate_pct,
    avg_turns, avg_heroines_played, avg_mana_end (per color), card_plays.
    Forfeits are excluded from avg_turns, avg_heroines_played, and avg_mana_end.
    """
    non_forfeit = [m for m in matches if m.get("result") != "forfeit"]
    wins    = sum(1 for m in matches if m.get("result") == "win")
    losses  = sum(1 for m in matches if m.get("result") == "loss")
    forfeits = sum(1 for m in matches if m.get("result") == "forfeit")
    played  = len(matches)

    winrate_pct = round((wins / played) * 100, 1) if played > 0 else 0.0

    # avg_turns
    turns_list = [m["turns_played"] for m in non_forfeit if "turns_played" in m]
    avg_turns = round(sum(turns_list) / len(turns_list), 1) if turns_list else 0.0

    # avg_heroines_played
    hp_list = [m.get("heroines_played", 0) for m in non_forfeit]
    avg_heroines = round(sum(hp_list) / len(hp_list), 1) if hp_list else 0.0

    # avg_mana_end (per color, across non-forfeit matches)
    mana_color_sums = {}
    mana_color_counts = {}
    for m in non_forfeit:
        end_state = m.get("end_state", {})
        mana_base = end_state.get("mana_base", {})
        for color, val in mana_base.items():
            mana_color_sums[color] = mana_color_sums.get(color, 0) + int(val)
            mana_color_counts[color] = mana_color_counts.get(color, 0) + 1
    avg_mana_end = {}
    for color in sorted(mana_color_sums):
        if mana_color_counts[color] > 0:
            avg_mana_end[color] = round(mana_color_sums[color] / mana_color_counts[color], 1)

    # card_plays: aggregate across all matches
    card_plays = {}
    for m in matches:
        for cp in m.get("cards_played", []):
            cn = str(cp["card_number"])
            if cn not in card_plays:
                card_plays[cn] = {
                    "name": cp.get("name", ""),
                    "type": cp.get("type", ""),
                    "set":  cp.get("set", ""),
                    "total_plays": 0,
                    "turns_played": [],
                }
            card_plays[cn]["total_plays"] += 1
            if "turn" in cp:
                card_plays[cn]["turns_played"].append(cp["turn"])

    return {
        "matches_played": played,
        "wins": wins,
        "losses": losses,
        "forfeits": forfeits,
        "winrate_pct": winrate_pct,
        "avg_turns": avg_turns,
        "avg_heroines_played": avg_heroines,
        "avg_mana_end": avg_mana_end,
        "card_plays": card_plays,
    }


# ---------------------------------------------------------------------------
#  File manager
# ---------------------------------------------------------------------------

class DeckStatsFileManager:
    """Handles reading and writing the deck stats JSON files with atomic writes."""

    def __init__(self):
        os.makedirs(STATS_DIR, exist_ok=True)

    def load(self, game_mode: str) -> dict:
        """Load the stats dict for a game_mode. Returns {} if file missing or corrupt."""
        path = _stats_path(game_mode)
        if not os.path.exists(path):
            return {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("Stats file root is not a JSON object")
            return data
        except (json.JSONDecodeError, ValueError, OSError) as e:
            print(f"[DeckStats] Corrupted stats file {path!r}: {e} — wiping and restarting.")
            # Remove the corrupt file so we start fresh
            try:
                os.remove(path)
            except OSError:
                pass
            return {}

    def save(self, game_mode: str, data: dict):
        """Atomically write the stats dict to disk.

        Writes to a .tmp file first, then os.replace() for atomic swap.
        """
        path = _stats_path(game_mode)
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, path)

    def delete_deck(self, deck_id):
        """Drop a deleted deck's stats from both mode files.

        Match history is keyed by deck id, so leaving the entry behind lets a
        later deck that is given the same id inherit the old deck's games.
        """
        key = str(deck_id)
        for game_mode in MODE_FILE_MAP:
            data = self.load(game_mode)
            if key in data:
                del data[key]
                self.save(game_mode, data)


# ---------------------------------------------------------------------------
#  Main recorder
# ---------------------------------------------------------------------------

class DeckStatsRecorder:
    """Tracks a single match's stats in memory and persists to JSON at match end."""

    def __init__(self):
        self._file_mgr = DeckStatsFileManager()
        self._match = None       # current in-memory match dict
        self._game_mode = None   # "ai" or "multiplayer"

    # ── lifecycle ──────────────────────────────────────────────────────────

    def match_start(self, deck_id, deck_name, opponent_deck_id, game_mode):
        """Begin recording a new match. Call once at match start."""
        self._game_mode = game_mode
        self._match = {
            "match_id":           uuid.uuid4().hex[:12],
            "timestamp":          datetime.now(timezone.utc).isoformat(),
            "result":             "unknown",
            "opponent_deck_id":   str(opponent_deck_id) if opponent_deck_id is not None else "",
            "opponent_heroines":  [],
            "heroines_played":    0,
            "turns_played":       0,
            "deck_version":       "",
            "cards_played":       [],
            "end_state":          {},
            "turn_snapshots":     [],
            "was_forfeit":        False,
        }
        # Store per-deck metadata for the aggregate write
        self._deck_id   = str(deck_id)
        self._deck_name = deck_name or ""

    def record_card_play(self, card, turn, phase):
        """Record a card being played by the USER."""
        if self._match is None:
            return
        cn = getattr(card, "card_number", 0)
        self._match["cards_played"].append({
            "card_number": int(cn),
            "name":        str(getattr(card, "name", "") or ""),
            "type":        _card_type_str(card),
            "set":         str(getattr(card, "set_identifier", "") or ""),
            "turn":        int(turn),
            "phase":       str(phase),
        })

    def record_turn_snapshot(self, turn, game_context):
        """Capture both players' mana pools, heroines on field, and cards in hand."""
        if self._match is None or game_context is None:
            return
        player   = game_context.current_player
        opponent = game_context.opposing_player
        snapshot = {
            "turn": int(turn),
            "player_mana_pool":      _copy_mana_dict(getattr(player, "mana_pool", {})),
            "player_heroines_field": _count_heroines_on_field(player),
            "player_cards_hand":     _count_cards_in_hand(player),
            "opponent_mana_pool":    _copy_mana_dict(getattr(opponent, "mana_pool", {})),
            "opponent_heroines_field": _count_heroines_on_field(opponent),
            "opponent_cards_hand":   _count_cards_in_hand(opponent),
        }
        self._match["turn_snapshots"].append(snapshot)

    def match_end(self, result, game_context, forfeit=False):
        """Finalize the match, write to JSON, and recompute aggregate."""
        if self._match is None or self._game_mode is None:
            return

        player   = game_context.current_player
        opponent = game_context.opposing_player

        # Count heroines played by the user
        heroines = _get_heroines_on_field_for_player(player)
        self._match["heroines_played"]    = len(heroines)
        self._match["turns_played"]       = int(getattr(game_context, "CurrentTurn", 0) or 0)
        self._match["opponent_heroines"]  = _get_heroine_names_on_field(opponent)
        self._match["result"]             = str(result)
        self._match["was_forfeit"]        = bool(forfeit)

        # End state
        self._match["end_state"] = {
            "mana_base":   _copy_mana_dict(getattr(player, "mana", {})),
            "mana_pool":   _copy_mana_dict(getattr(player, "mana_pool", {})),
            "heroines_on_field": len(heroines),
            "cards_in_hand": _count_cards_in_hand(player),
            "deck_remaining": _count_cards_in_deck(player),
        }

        # Persist
        data = self._file_mgr.load(self._game_mode)
        deck_key = self._deck_id
        if deck_key not in data:
            data[deck_key] = {
                "deck_name":        self._deck_name,
                "current_version":  "",
                "versions":         {},
                "aggregate":        {},
                "matches":          [],
            }
        deck_data = data[deck_key]
        deck_data["deck_name"] = self._deck_name  # keep name current

        # Attach the deck version from the stats file (set by save hook)
        self._match["deck_version"] = deck_data.get("current_version", "")

        deck_data["matches"].append(self._match)
        deck_data["aggregate"] = recompute_aggregate(deck_data["matches"])

        self._file_mgr.save(self._game_mode, data)

        # Return match dict for caller (e.g. to show on result screen), then clear
        completed_match = dict(self._match)
        self._match = None
        self._game_mode = None
        return completed_match

    # ── version management (called from collection_deck.py) ──────────────

    @staticmethod
    def has_version_changed(game_mode, deck_id, new_hash):
        """Check if the version hash differs from the stored current_version.

        Returns True if the version has changed (or deck doesn't exist yet),
        False if the hash matches the stored current_version.
        """
        fm = DeckStatsFileManager()
        data = fm.load(game_mode)
        deck_data = data.get(str(deck_id))
        if deck_data is None:
            return True  # new deck — create first version
        return deck_data.get("current_version", "") != new_hash

    @staticmethod
    def record_new_version(game_mode, deck_id, deck_name, version_hash, card_list):
        """Create a new version entry in the stats file.

        Called after save_deck detects a content change.
        card_list is stored as a compact canonical string (e.g. "6:1|36:3|39:3").
        """
        fm = DeckStatsFileManager()
        data = fm.load(game_mode)
        deck_key = str(deck_id)
        if deck_key not in data:
            data[deck_key] = {
                "deck_name":        "",
                "current_version":  "",
                "versions":         {},
                "aggregate":        {},
                "matches":          [],
            }
        deck_data = data[deck_key]
        deck_data["deck_name"] = deck_name or ""  # always keep name current
        deck_data["current_version"] = version_hash
        deck_data["versions"][version_hash] = {
            "hash":      version_hash,
            "saved_at":  datetime.now(timezone.utc).isoformat(),
            "card_list": compute_version_canonical(card_list),
        }
        fm.save(game_mode, data)


# ---------------------------------------------------------------------------
#  Internal helpers
# ---------------------------------------------------------------------------

def _card_type_str(card):
    """Return a normalized type string for a card (e.g. 'ACTION', 'HEROINE')."""
    ct = getattr(card, "card_type", None)
    if ct is None:
        return "UNKNOWN"
    # CardType Enum -> use .value for the short form
    return str(getattr(ct, "value", ct))


def _copy_mana_dict(mana_dict):
    """Return a copy of a mana dict with string keys and int values."""
    if not mana_dict:
        return {}
    return {str(k): int(v) for k, v in mana_dict.items()}


def _count_heroines_on_field(player):
    """Count heroines on field for a player."""
    if player is None:
        return 0
    try:
        return int(player.get_heroines_on_field())
    except Exception:
        return 0


def _count_cards_in_hand(player):
    """Count cards in hand for a player."""
    if player is None or not hasattr(player, "deck"):
        return 0
    try:
        return player.deck.get_number_of_cards_in_state("HAND")
    except Exception:
        return 0


def _count_cards_in_deck(player):
    """Count cards remaining in deck for a player."""
    if player is None or not hasattr(player, "deck"):
        return 0
    try:
        return player.deck.get_number_of_cards_in_state("DECK")
    except Exception:
        return 0


def _get_heroines_on_field_for_player(player):
    """Return list of heroine card objects on the field for a player."""
    if player is None or not hasattr(player, "deck"):
        return []
    try:
        field_cards = player.deck.get_cards_in_state(CurrentState.FIELD)
        return [c for c in field_cards if _card_type_str(c) == "HEROINE"]
    except Exception:
        return []


def _get_heroine_names_on_field(player):
    """Return list of heroine names on the field for the opponent."""
    heroines = _get_heroines_on_field_for_player(player)
    return [str(getattr(h, "name", "") or "") for h in heroines]
