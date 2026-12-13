"""
gift_bonanza_config.py — Central configuration for the Gift Bonanza mini-game.

All timing, scoring, and spawning parameters live here so they can be
tuned without touching game logic.
"""

# ── Round Timing ──
ROUND_DURATION_SECONDS = 30.0          # Total game round length
TUTORIAL_OVERLAY_SECONDS = 3.5         # Pre-game instruction overlay duration

# ── Spawn Timing ──
SPAWN_INTERVAL_MIN_START = 0.4         # Min seconds between spawns (round start)
SPAWN_INTERVAL_MAX_START = 1.5         # Max seconds between spawns (round start)
SPAWN_INTERVAL_MIN_END = 0.2           # Min seconds between spawns (round end)
SPAWN_INTERVAL_MAX_END = 1.2           # Max seconds between spawns (round end)
MAX_CONCURRENT_GIFTS = 5               # Max gifts on screen at once

# ── Gift Lifespan ──
GIFT_LIFESPAN_MIN_START = 2.0          # Min lifespan in seconds (round start)
GIFT_LIFESPAN_MAX_START = 4.0          # Max lifespan in seconds (round start)
GIFT_LIFESPAN_MIN_END = 1.2            # Min lifespan in seconds (round end)
GIFT_LIFESPAN_MAX_END = 3.0            # Max lifespan in seconds (round end)

# ── Gift Appearance ──
GIFT_SCALE_MIN = 1.2                   # Minimum scale multiplier
GIFT_SCALE_MAX = 2.5                   # Maximum scale multiplier
GIFT_BASE_SIZE_PX = 80                 # Base pixel size before scale
GIFT_MIN_DISTANCE_PX = 100             # Minimum distance between gift centers
GIFT_FADE_IN_SECONDS = 0.15            # Duration of appear fade-in
GIFT_SHRINK_TO_SCALE = 0.05             # Final scale when disappearing

# ── Scoring ──
BASE_SCORE_PER_CLICK = 20              # Base points for any click
SPEED_BONUS_MAX = 10                   # Max bonus for instant click
# Formula: score = BASE + int(remaining_life_pct * SPEED_BONUS_MAX)

# ── Currency ──
PAID_ENTRY_COST = 330                  # Currency deducted for paid play

# ── Reward Tiers (percentage of max possible score) ──
REWARD_TIERS = [
    # (min_pct, max_pct, label, rewards: [(tier, count), ...])
    # max_pct is exclusive for all but the last tier
    {"min_pct": 0,   "max_pct": 25,  "label": "No Reward",
     "rewards": []},
    {"min_pct": 25,  "max_pct": 50,  "label": "Nice!",
     "rewards": [("tier1", 1)]},
    {"min_pct": 50,  "max_pct": 75,  "label": "Great!",
     "rewards": [("tier1", 2)]},
    {"min_pct": 75,  "max_pct": 100, "label": "Amazing!",
     "rewards": [("tier1", 2), ("tier2", 1)]},
    {"min_pct": 100, "max_pct": 101, "label": "PERFECT!",
     "rewards": [("tier2", 3)]},
]

# ── Particle FX ──
HIT_EFFECT = {
    "primary_color": (0.2, 0.9, 0.3, 1.0),            # green
    "secondary_color": (0.5, 1.0, 0.4, 0.8),          # light green sparkles
    "particle_count": 30,
    "lifespan": 0.5,
    "fade_start": 0.3,
    "speed": 180,
}

MISS_EFFECT = {
    "primary_color": (1.0, 0.15, 0.15, 1.0),          # red
    "secondary_color": (0.9, 0.3, 0.1, 0.8),           # dark orange
    "particle_count": 24,
    "lifespan": 0.6,
    "fade_start": 0.3,
    "speed": 150,
}

# Gift images range
GIFT_IMAGE_MIN = 1
GIFT_IMAGE_MAX = 91
