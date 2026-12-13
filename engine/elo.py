"""ELO rating system for ranked multiplayer matches.

Pure math — no external dependencies. Implements standard chess ELO
with K-factor tiers based on games played and rating thresholds.
"""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass
class EloResult:
    """Result of an ELO calculation between two players."""
    winner_new_rating: int
    loser_new_rating: int
    winner_delta: int
    loser_delta: int


class EloSystem:
    """Standard chess ELO with tiered K-factors.

    Usage:
        result = EloSystem.calculate_new_ratings(
            winner_rating=1500, loser_rating=1500,
            winner_games=30, loser_games=30,
        )
        print(f"Winner: {result.winner_new_rating} ({result.winner_delta:+d})")
    """

    # -- K-factors --
    K_PROVISIONAL = 32       # Fewer than 30 games
    K_REGULAR = 16           # Established players
    K_HIGH = 24              # Players above 2200
    K_ELITE = 10             # Players above 2400

    # -- Tiers (display only) --
    TIERS: list[tuple[int, str, str]] = [
        (0,     "Bronze",    "#CD7F32"),
        (1100,  "Silver",    "#C0C0C0"),
        (1200,  "Gold",      "#FFD700"),
        (1400,  "Platinum",  "#E5E4E2"),
        (1600,  "Diamond",   "#B9F2FF"),
        (1800,  "Master",    "#9370DB"),
        (2000,  "Grandmaster", "#FFD700"),
    ]

    DEFAULT_RATING = 1500
    MIN_RATING = 100
    STARTING_K = 32

    @staticmethod
    def expected_score(player_rating: float, opponent_rating: float) -> float:
        """Probability that *player* beats *opponent* (0.0–1.0)."""
        return 1.0 / (1.0 + math.pow(10.0, (opponent_rating - player_rating) / 400.0))

    @classmethod
    def calculate_new_ratings(
        cls,
        winner_rating: int,
        loser_rating: int,
        winner_games: int,
        loser_games: int,
    ) -> EloResult:
        """Return updated ratings after a single match."""
        k_winner = cls._get_k_factor(winner_rating, winner_games)
        k_loser = cls._get_k_factor(loser_rating, loser_games)
        expected_winner = cls.expected_score(float(winner_rating), float(loser_rating))
        winner_delta = round(k_winner * (1.0 - expected_winner))
        return EloResult(
            winner_new_rating=max(cls.MIN_RATING, winner_rating + winner_delta),
            loser_new_rating=max(cls.MIN_RATING, loser_rating - winner_delta),
            winner_delta=winner_delta,
            loser_delta=-winner_delta,
        )

    @classmethod
    def _get_k_factor(cls, rating: int, games_played: int) -> int:
        if games_played < 30:
            return cls.K_PROVISIONAL
        if rating > 2400:
            return cls.K_ELITE
        if rating > 2200:
            return cls.K_HIGH
        return cls.K_REGULAR

    @classmethod
    def get_tier(cls, rating: int) -> tuple[str, str]:
        """Return (tier_name, hex_color) for a rating."""
        result = (cls.TIERS[0][1], cls.TIERS[0][2])
        for threshold, name, color in cls.TIERS:
            if rating >= threshold:
                result = (name, color)
            else:
                break
        return result
