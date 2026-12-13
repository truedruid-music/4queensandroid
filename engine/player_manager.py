"""Player profile manager — CRUD for player identities.

Stores per-player JSON files in a `players/` directory with an index
for quick lookups by player_id. Tracks ELO, match stats, display name,
and activity timestamps for the "active players" counter.
"""
from __future__ import annotations

import json
import os
import time
from typing import Optional

from elo import EloSystem, EloResult


# ── Default profile (used when a new player first connects) ──────────

DEFAULT_PROFILE: dict = {
    "display_name": "",
    "created_at": 0.0,
    "last_activity": 0.0,
    "ranked": {
        "elo_rating": EloSystem.DEFAULT_RATING,
        "games_played": 0,
        "games_won": 0,
        "games_lost": 0,
        "current_streak": "",       # "W3" or "L2" or ""
        "longest_streak": 0,
        "highest_elo": EloSystem.DEFAULT_RATING,
        "lowest_elo": EloSystem.DEFAULT_RATING,
        "elo_history": [],          # list of {delta, opponent_id, timestamp, result}
    },
    "unranked": {
        "games_played": 0,
        "games_won": 0,
        "games_lost": 0,
    },
}


# ── Manager ──────────────────────────────────────────────────────────

class PlayerManager:
    """Manages player profiles on disk under *base_path*/players/."""

    def __init__(self, base_path: str = "."):
        self._dir = os.path.join(base_path, "players")
        os.makedirs(self._dir, exist_ok=True)
        self._index_path = os.path.join(self._dir, "players_index.json")
        self._index: dict[str, str] = {}  # player_id → filename
        self._load_index()
        # In-memory cache for ladder + active-players (invalidated on writes)
        self._ladder_cache: Optional[list] = None
        self._active_cache: Optional[int] = None
        self._cache_dirty = True
        # In-memory activity timestamps (no disk write on touch_activity)
        self._last_activity_map: dict[str, float] = {}

    # ── Index ──────────────────────────────────────────────────────

    def _load_index(self) -> None:
        if os.path.isfile(self._index_path):
            try:
                with open(self._index_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._index = data.get("steam_ids", {})
            except (json.JSONDecodeError, IOError):
                self._index = {}
        else:
            self._index = {}

    def _save_index(self) -> None:
        try:
            with open(self._index_path, "w", encoding="utf-8") as f:
                json.dump({"schema_version": 1, "steam_ids": self._index, "total_players": len(self._index)}, f)
        except IOError:
            pass  # Best-effort index persistence

    # ── Player CRUD ────────────────────────────────────────────────

    def get_or_create_player(self, player_id: str, display_name: str = "") -> dict:
        """Return existing profile or create a new default one."""
        profile = self._load_player(player_id)
        if profile is None:
            profile = dict(DEFAULT_PROFILE)  # shallow copy of top-level keys
            profile["display_name"] = display_name or f"Player_{player_id[:6]}"
            profile["created_at"] = time.time()
            profile["ranked"] = dict(DEFAULT_PROFILE["ranked"])
            profile["unranked"] = dict(DEFAULT_PROFILE["unranked"])
            self.save_player(player_id, profile)
        return profile

    def get_player(self, player_id: str) -> Optional[dict]:
        """Return profile or None if not found."""
        return self._load_player(player_id)

    def save_player(self, player_id: str, profile: dict) -> None:
        """Persist a player profile to disk."""
        path = self._player_path(player_id)
        profile["last_activity"] = time.time()
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(profile, f, indent=2)
        except IOError:
            pass
        # Ensure index is up to date
        filename = os.path.basename(path)
        if self._index.get(player_id) != filename:
            self._index[player_id] = filename
            self._save_index()
        self._invalidate_cache()

    # ── Ranked match recording ─────────────────────────────────────

    def record_ranked_match(self, winner_id: str, loser_id: str) -> Optional[EloResult]:
        """Update both players' profiles after a ranked match. Returns ELO result."""
        winner = self.get_or_create_player(winner_id)
        loser = self.get_or_create_player(loser_id)

        w_rating = winner["ranked"]["elo_rating"]
        l_rating = loser["ranked"]["elo_rating"]
        w_games = winner["ranked"]["games_played"]
        l_games = loser["ranked"]["games_played"]

        result = EloSystem.calculate_new_ratings(
            winner_rating=w_rating, loser_rating=l_rating,
            winner_games=w_games, loser_games=l_games,
        )

        # Winner updates
        winner["ranked"]["elo_rating"] = result.winner_new_rating
        winner["ranked"]["games_played"] += 1
        winner["ranked"]["games_won"] += 1
        winner["ranked"]["highest_elo"] = max(winner["ranked"]["highest_elo"], result.winner_new_rating)
        self._update_streak(winner, "W")
        self._record_elo_history(winner, result.winner_delta, loser_id, "win")

        # Loser updates
        loser["ranked"]["elo_rating"] = result.loser_new_rating
        loser["ranked"]["games_played"] += 1
        loser["ranked"]["games_lost"] += 1
        loser["ranked"]["lowest_elo"] = min(loser["ranked"]["lowest_elo"], result.loser_new_rating)
        self._update_streak(loser, "L")
        self._record_elo_history(loser, result.loser_delta, winner_id, "loss")

        self.save_player(winner_id, winner)
        self.save_player(loser_id, loser)
        return result

    # ── Activity tracking ──────────────────────────────────────────

    def touch_activity(self, player_id: str) -> None:
        """Update last_activity in-memory only — no disk I/O at all.
        
        count_active_players() reads the in-memory map for activity tracking.
        Disk persistence happens only on record_ranked_match, save_player 
        (set_display_name, get_or_create_player), and match-end flows."""
        self._last_activity_map[player_id] = time.time()

    def count_active_players(self, window_seconds: int = 900) -> int:
        """Return cached count of active players — purely in-memory, no disk I/O."""
        if not self._cache_dirty and self._active_cache is not None:
            return self._active_cache
        now = time.time()
        count = 0
        for player_id, last_activity in self._last_activity_map.items():
            if now - last_activity <= window_seconds:
                count += 1
        self._active_cache = count
        return count

    def get_ladder(self, top_n: int = 20) -> list[dict]:
        """Return cached top *top_n* players, rebuilt when cache is dirty."""
        if not self._cache_dirty and self._ladder_cache is not None:
            return self._ladder_cache[:top_n]
        players = []
        for filename in os.listdir(self._dir):
            if filename.endswith(".json") and filename != "players_index.json":
                path = os.path.join(self._dir, filename)
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    players.append({
                        "player_id": data.get("_player_id", filename.replace(".json", "").replace("p_", "")),
                        "display_name": data.get("display_name", ""),
                        "elo": data["ranked"]["elo_rating"],
                        "wins": data["ranked"]["games_won"],
                        "losses": data["ranked"]["games_lost"],
                        "games_played": data["ranked"]["games_played"],
                        "streak": data["ranked"]["current_streak"],
                    })
                except (json.JSONDecodeError, IOError, KeyError):
                    continue

        players.sort(key=lambda p: p["elo"], reverse=True)
        self._ladder_cache = players
        self._cache_dirty = False
        self._active_cache = None  # force active re-count too
        return players[:top_n]

    # ── Cache invalidation ────────────────────────────────────────

    def _invalidate_cache(self) -> None:
        """Mark the ladder and active-players cache as dirty (must rebuild)."""
        self._cache_dirty = True
        self._ladder_cache = None
        self._active_cache = None

    # ── Helpers ────────────────────────────────────────────────────

    def _player_path(self, player_id: str) -> str:
        filename = self._index.get(player_id, f"p_{player_id}.json")
        return os.path.join(self._dir, filename)

    def _load_player(self, player_id: str) -> Optional[dict]:
        path = self._player_path(player_id)
        if not os.path.isfile(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return None

    @staticmethod
    def _update_streak(profile: dict, result: str) -> None:
        """result is 'W' or 'L'."""
        current = profile["ranked"]["current_streak"]
        if current.startswith(result):
            try:
                count = int(current[1:]) + 1
            except (ValueError, IndexError):
                count = 1
            profile["ranked"]["current_streak"] = f"{result}{count}"
        else:
            profile["ranked"]["current_streak"] = f"{result}1"
        # Update longest streak
        streak_val = profile["ranked"]["current_streak"]
        try:
            streak_count = int(streak_val[1:])
        except (ValueError, IndexError):
            streak_count = 0
        profile["ranked"]["longest_streak"] = max(profile["ranked"]["longest_streak"], streak_count)

    @staticmethod
    def _record_elo_history(profile: dict, delta: int, opponent_id: str, result: str) -> None:
        history = profile["ranked"]["elo_history"]
        history.append({
            "delta": delta,
            "opponent_id": opponent_id,
            "timestamp": time.time(),
            "result": result,
        })
        # Keep last 50 entries to avoid unbounded growth
        if len(history) > 10:
            profile["ranked"]["elo_history"] = history[-10:]
