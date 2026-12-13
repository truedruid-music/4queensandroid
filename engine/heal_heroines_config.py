"""
heal_heroines_config.py — Central configuration for the Heal the Heroines mini-game.

An auto-battler where 4 chosen heroines battle waves of enemies.
The player casts heal/shield spells to keep heroines alive.

All timing, scaling, and stat parameters live here so they can be
tuned without touching game logic.
"""
import os

import game_assets

# ── Round Timing ──
TUTORIAL_OVERLAY_SECONDS = 6.0         # Pre-game instruction overlay duration

# ── Wave Scaling ──
WAVE_BASE_ENEMIES = 3                  # Enemies in wave 1
WAVE_ENEMIES_INCREMENT = 2             # Additional enemies per wave
ENEMY_HP_SCALING = 1.08               # Per-wave HP multiplier
ENEMY_ATK_SCALING = 1.05              # Per-wave ATK multiplier
MAGIC_ENEMIES_START_WAVE = 15         # First wave with magic damage
BOSS_WAVES = [10, 20, 30]            # Elite boss waves
BOSS_HP_MULTIPLIER = 3.0
BOSS_ATK_MULTIPLIER = 1.5
MAX_WAVE = 30                         # Guaranteed wipe point

# ── Play Area Layout ──
HEROINE_Y_POSITIONS = [0.20, 0.40, 0.60, 0.80]  # Y positions as % of play height
ENEMY_AREA_X_RANGE = (0.55, 0.95)    # Enemies spawn in this X range
HEROINE_X_POSITION = 0.10             # Heroines lined up on the left (bumped 0.08→0.10 to fix low-res left-clipping of abilities/CD timers)

# ── Currency ──
PAID_ENTRY_COST = 1000

# ── Spell Upgrade Points ──
# Points awarded per enemy kill (base × 2 for elite/boss)
ENEMY_POINT_VALUES = {
    "skeleton": 1, "goblin": 1, "slime": 1,
    "wolf": 2, "knight": 2,
    "ogre": 3, "berserker": 3,
    "shadow": 3, "apprentice": 3,
    "wizard": 4, "lich": 5, "demon": 6,
}
SPELL_UPGRADE_BASE_COST = 20
SPELL_UPGRADE_COST_INCREMENT = 20    # 20, 40, 60, 80, 100, 120...
SPELL_LEVEL_MIN_BONUS = 0.01         # +1% to min heal per level (levels 1-10)
SPELL_LEVEL_MAX_START = 11           # starting at this level, max also increases

# ── Level-Up after each wave ──
LEVEL_UP_BONUS_PCT = 0.10  # +10% to all stats on level up

# ── Heroine Archetype Stats ──
# Each heroine has: role, atk, atk_speed, hp, armor, dmg_type
# Stat ranges: ATK 8-25, ATK Speed 0.6-2.0, HP 80-250, Armor 0-30
HEROINE_STATS = {
    # Card number -> (role, atk, atk_speed, hp, armor, dmg_type)
    1:  ("Caster", 18, 0.9, 120, 5, "magic"),       # Serena
    2:  ("Balanced", 12, 1.2, 140, 10, "melee"),    # Rosaria
    3:  ("Caster", 20, 0.8, 100, 3, "magic"),       # Aurora
    4:  ("Caster", 22, 0.7, 95, 2, "magic"),        # Luna
    5:  ("Archer", 10, 1.8, 90, 0, "melee"),        # Tuuli
    6:  ("Balanced", 11, 1.3, 130, 8, "melee"),     # Tina
    7:  ("Tank", 8, 1.0, 220, 25, "melee"),         # Cassandra
    8:  ("Balanced", 13, 1.1, 135, 9, "melee"),     # Vivienne
    9:  ("Caster", 16, 1.0, 110, 4, "magic"),       # Elyra
    10: ("Tank", 9, 0.8, 240, 28, "melee"),         # Naomi
    11: ("Caster", 17, 0.9, 115, 5, "magic"),       # Preesh
    12: ("Assassin", 24, 1.7, 85, 0, "melee"),      # Morgana
    13: ("Assassin", 23, 1.8, 80, 0, "melee"),      # Vesper
    14: ("Balanced", 14, 1.2, 145, 12, "melee"),    # Liora
    15: ("Balanced", 12, 1.4, 125, 8, "melee"),     # Amelia
    16: ("Caster", 19, 0.8, 105, 3, "magic"),       # Seraphine
    17: ("Assassin", 25, 2.0, 82, 0, "melee"),      # Anysa
    18: ("Tank", 9, 0.7, 230, 26, "melee"),         # Clara
    19: ("Assassin", 22, 1.9, 88, 0, "melee"),      # Karina
    20: ("Balanced", 13, 1.3, 140, 10, "melee"),    # Elyse
    21: ("Caster", 18, 0.9, 118, 4, "magic"),       # Talia
    22: ("Archer", 10, 1.9, 92, 0, "melee"),        # Freya
    23: ("Tank", 8, 0.6, 250, 30, "melee"),         # Zara
    24: ("Balanced", 14, 1.1, 150, 14, "melee"),    # Elara
    25: ("Caster", 21, 0.7, 98, 2, "magic"),        # Celine
    26: ("Tank", 9, 0.9, 210, 22, "melee"),         # Ulu
    27: ("Archer", 11, 1.8, 95, 0, "melee"),        # Astrid
    28: ("Assassin", 24, 1.6, 90, 0, "melee"),      # Fiora
    29: ("Tank", 8, 0.8, 235, 27, "melee"),         # Celestine
    30: ("Assassin", 25, 1.5, 86, 0, "melee"),      # Vanya
    31: ("Archer", 11, 1.7, 94, 1, "melee"),        # Thalara
    32: ("Caster", 20, 0.8, 102, 3, "magic"),       # Kivvy
    33: ("Balanced", 15, 1.2, 138, 11, "melee"),    # Orlaya
    34: ("Balanced", 13, 1.3, 132, 9, "melee"),     # Eirwyn
    35: ("Assassin", 23, 1.6, 84, 0, "melee"),      # Lixie
}

# ── Enemy Definitions ──
# Fields: base_hp, base_atk, atk_speed, dmg_type, behavior,
#         bullet_scale, burst_count, burst_delay, arc_height, speed_profile
# speed_profiles: constant, ramp_up, jet, slow_down
ENEMY_TYPES = {
    "skeleton":    {"base_hp": 40,  "base_atk": 6,  "atk_speed": 0.8,  "dmg_type": "melee",  "behavior": "random",  "bullet_scale": 1.0, "burst_count": 1,  "burst_delay": 0.0,   "arc_height": 0.0,   "speed_profile": "ramp_up"},
    "goblin":      {"base_hp": 30,  "base_atk": 8,  "atk_speed": 1.0,  "dmg_type": "melee",  "behavior": "random",  "bullet_scale": 0.8, "burst_count": 1,  "burst_delay": 0.0,   "arc_height": 0.0,   "speed_profile": "constant"},
    "slime":       {"base_hp": 50,  "base_atk": 4,  "atk_speed": 0.5,  "dmg_type": "melee",  "behavior": "focus",    "bullet_scale": 1.8, "burst_count": 1,  "burst_delay": 0.0,   "arc_height": 0.08,  "speed_profile": "slow_down"},
    "wolf":        {"base_hp": 35,  "base_atk": 10, "atk_speed": 1.2,  "dmg_type": "melee",  "behavior": "weakest", "bullet_scale": 0.7, "burst_count": 1,  "burst_delay": 0.0,   "arc_height": 0.0,   "speed_profile": "jet"},
    "knight":      {"base_hp": 70,  "base_atk": 7,  "atk_speed": 0.7,  "dmg_type": "melee",  "behavior": "focus",    "bullet_scale": 1.2, "burst_count": 1,  "burst_delay": 0.0,   "arc_height": 0.0,   "speed_profile": "ramp_up"},
    "ogre":        {"base_hp": 90,  "base_atk": 12, "atk_speed": 0.4,  "dmg_type": "melee",  "behavior": "random",  "bullet_scale": 2.2, "burst_count": 1,  "burst_delay": 0.0,   "arc_height": 0.06,  "speed_profile": "slow_down"},
    "berserker":   {"base_hp": 45,  "base_atk": 15, "atk_speed": 1.5,  "dmg_type": "melee",  "behavior": "weakest", "bullet_scale": 0.6, "burst_count": 3,  "burst_delay": 0.12,  "arc_height": 0.03,  "speed_profile": "jet"},
    "shadow":      {"base_hp": 30,  "base_atk": 9,  "atk_speed": 1.8,  "dmg_type": "melee",  "behavior": "weakest", "bullet_scale": 0.5, "burst_count": 2,  "burst_delay": 0.08,  "arc_height": 0.05,  "speed_profile": "switching"},
    "apprentice":  {"base_hp": 35,  "base_atk": 8,  "atk_speed": 0.9,  "dmg_type": "magic",  "behavior": "random",  "bullet_scale": 0.9, "burst_count": 1,  "burst_delay": 0.0,   "arc_height": 0.0,   "speed_profile": "switching"},
    "wizard":      {"base_hp": 50,  "base_atk": 12, "atk_speed": 0.6,  "dmg_type": "magic",  "behavior": "weakest", "bullet_scale": 1.0, "burst_count": 2,  "burst_delay": 0.15,  "arc_height": 0.0,   "speed_profile": "ramp_up"},
    "lich":        {"base_hp": 65,  "base_atk": 14, "atk_speed": 0.5,  "dmg_type": "magic",  "behavior": "focus",    "bullet_scale": 1.5, "burst_count": 1,  "burst_delay": 0.0,   "arc_height": 0.04,  "speed_profile": "slow_down"},
    "demon":       {"base_hp": 80,  "base_atk": 18, "atk_speed": 0.7,  "dmg_type": "magic",  "behavior": "weakest", "bullet_scale": 1.6, "burst_count": 3,  "burst_delay": 0.10,  "arc_height": 0.07,  "speed_profile": "ramp_up"},
}

# ── Enemy Wave Pools ──
ENEMY_POOLS = [
    (1, 4,   ["skeleton", "goblin", "slime"]),
    (5, 8,   ["wolf", "knight"]),
    (9, 14,  ["ogre", "berserker"]),
    (15, 20, ["apprentice", "wizard"]),
    (21, 26, ["shadow", "lich"]),
    (27, 30, ["demon"]),
]

# ── Spell Definitions ──
SPELLS = {
    "minor_heal": {
        "name": "Minor Heal",
        "hotkey": "Q",
        "cooldown": 2.0,
        "heal_min_pct": 0.15,
        "heal_max_pct": 0.25,
        "targets": 1,
        "unlock_wave": 0,
        "effect_type": "heal",
        "fx": {
            "primary_color": (1.0, 1.0, 0.4, 1.0),
            "secondary_color": (1.0, 0.95, 0.7, 0.8),
            "particle_count": 20,
            "lifespan": 0.5,
            "fade_start": 0.25,
            "speed": 100,
        },
    },
    "major_heal": {
        "name": "Major Heal",
        "hotkey": "W",
        "cooldown": 10.0,
        "heal_min_pct": 0.35,
        "heal_max_pct": 0.50,
        "adjacent_heal_min_pct": 0.20,
        "adjacent_heal_max_pct": 0.30,
        "targets": 3,  # primary + up to 2 adjacent
        "unlock_wave": 0,
        "effect_type": "heal",
        "fx": {
            "primary_color": (1.0, 1.0, 0.4, 1.0),
            "secondary_color": (1.0, 0.95, 0.7, 0.8),
            "particle_count": 50,
            "lifespan": 0.6,
            "fade_start": 0.3,
            "speed": 130,
        },
    },
    "healing_rain": {
        "name": "Healing Rain",
        "hotkey": "E",
        "cooldown": 7.2,
        "hot_min_pct": 0.30,
        "hot_max_pct": 0.40,
        "hot_duration": 4.0,
        "targets": 1,
        "unlock_wave": 5,
        "effect_type": "hot",
        "fx": {
            "effect_type": "rain_down",
            "primary_color": (0.25, 0.50, 0.95, 1.0),
            "secondary_color": (0.35, 0.65, 1.0, 0.8),
            "particle_count": 8,
            "lifespan": 1.0,
            "fade_start": 0.7,
            "speed": 80,
        },
    },
    "melee_shield": {
        "name": "Melee Shield",
        "hotkey": "R",
        "cooldown": 10.0,
        "shield_pct": 0.25,
        "shield_duration": 5.0,
        "targets": 1,
        "unlock_wave": 10,
        "effect_type": "shield_melee",
        "fx": {
            "primary_color": (1.0, 0.55, 0.1, 1.0),
            "secondary_color": (1.0, 0.7, 0.3, 0.8),
            "particle_count": 15,
            "lifespan": 0.5,
            "fade_start": 0.2,
            "speed": 80,
        },
    },
    "magic_shield": {
        "name": "Magic Shield",
        "hotkey": "T",
        "cooldown": 10.0,
        "shield_pct": 0.25,
        "shield_duration": 5.0,
        "targets": 1,
        "unlock_wave": 15,
        "effect_type": "shield_magic",
        "fx": {
            "primary_color": (0.3, 0.4, 1.0, 1.0),
            "secondary_color": (0.5, 0.6, 1.0, 0.8),
            "particle_count": 15,
            "lifespan": 0.5,
            "fade_start": 0.2,
            "speed": 80,
        },
    },
}

# ── Rewards ──
REWARD_MILESTONES = [
    (5,  "gift_bonanza_t1",       1, "T1 Gift"),
    (10, "gift_bonanza_t2",       1, "T2 Gift"),
    (15, "pack_standard",         1, "Card Pack"),
    (20, "silver_key",            1, "Silver Key"),
    (25, "golden_key",            1, "Golden Key"),
    (30, "mixer_bundle_ticket",   1, "Mixer Bundle Ticket"),
]

# ── Visual Config ──
HEROINE_ICON_SIZE = 170              # Pixel size for heroine icons (1.7x original)
HEROINE_HEALTH_BAR_WIDTH = 255       # Width of health bar (1.7x original)
HEROINE_HEALTH_BAR_HEIGHT = 28       # Height of health bar (1.7x original)
HP_BAR_GREEN = (0.2, 0.85, 0.3, 1.0)
HP_BAR_ORANGE = (1.0, 0.65, 0.0, 1.0)
HP_BAR_YELLOW = (1.0, 0.85, 0.2, 1.0)
HP_BAR_RED = (1.0, 0.15, 0.15, 1.0)

# ── Enemy Health Bar ──
ENEMY_HEALTH_BAR_WIDTH = 60
ENEMY_HEALTH_BAR_HEIGHT = 6
ENEMY_HP_BAR_BG = (0.12, 0.10, 0.15, 0.85)

# ── Heroine Names (card_number -> short name) ──
HEROINE_NAMES = {
    1: "Serena", 2: "Rosaria", 3: "Aurora", 4: "Luna", 5: "Tuuli",
    6: "Tina", 7: "Cassandra", 8: "Vivienne", 9: "Elyra", 10: "Naomi",
    11: "Preesh", 12: "Morgana", 13: "Vesper", 14: "Liora", 15: "Amelia",
    16: "Seraphine", 17: "Anysa", 18: "Clara", 19: "Karina", 20: "Elyse",
    21: "Talia", 22: "Freya", 23: "Zara", 24: "Elara", 25: "Celine",
    26: "Ulu", 27: "Astrid", 28: "Fiora", 29: "Celestine", 30: "Vanya",
    31: "Thalara", 32: "Kivvy", 33: "Orlaya", 34: "Eirwyn", 35: "Lixie",
}

# ── Heroine Class Abilities ──
# Each role gets a unique ability that fires when the player clicks the heroine.
# Cooldowns are tracked per HeroineUnit (not shared).
HEROINE_ABILITIES = {
    "Tank": {
        "name": "Taunt",
        "cooldown": 15.0,
        "duration": 3.0,
        "description": "Forces all enemies to target this heroine for 3s.",
        "fx_color": (1.0, 0.55, 0.1, 0.8),   # orange
        "fx_type": "shield_flash",
    },
    "Assassin": {
        "name": "Backstab",
        "cooldown": 12.0,
        "dmg_pct": 2.0,  # 200% of ATK
        "description": "Deals 200% ATK as direct damage to the weakest enemy.",
        "fx_color": (0.60, 0.25, 0.85, 0.9),  # purple
        "fx_type": "slash",
    },
    "Caster": {
        "name": "Mana Surge",
        "cooldown": 20.0,
        "heal_min_pct": 0.15,
        "heal_max_pct": 0.25,
        "description": "Restores 15-25% HP to all heroines.",
        "fx_color": (0.2, 0.35, 1.0, 0.8),     # blue
        "fx_type": "pulse",
    },
    "Archer": {
        "name": "Volley",
        "cooldown": 8.0,
        "volley_count": 3,
        "dmg_pct": 4.0,  # 400% of ATK per arrow
        "description": "Fires 3 quick projectiles at random enemies.",
        "fx_color": (0.35, 0.80, 0.25, 0.9),    # green arrows
        "fx_type": "triple_arrow",
    },
    "Balanced": {
        "name": "Rally",
        "cooldown": 18.0,
        "duration": 5.0,
        "atk_bonus_pct": 0.20,  # +20% ATK
        "description": "Increases ATK of all heroines by 20% for 5s.",
        "fx_color": (1.0, 0.85, 0.15, 0.8),     # golden
        "fx_type": "glow",
    },
}

# Ability cooldown ring visual
ABILITY_RING_SIZE = 28   # radius in pixels
ABILITY_RING_COLOR = (1.0, 0.85, 0.2, 0.9)       # gold ring
ABILITY_RING_COOLDOWN = (0.4, 0.38, 0.42, 0.6)   # gray when on cooldown

# Ability icon visual (positioned to the left of heroines)
ABILITY_ICON_SIZE = (82, 82)  # (width, height) in pixels (1.7x original)
HEROINE_ABILITY_ICONS = {
    "Tank":     "hth_taunt.png",
    "Assassin": "hth_backstab.png",
    "Caster":   "hth_manasurge.png",
    "Archer":   "hth_volley.png",
    "Balanced": "hth_rally.png",
}

# Projectile colors
MELEE_PROJECTILE_COLOR = (1.0, 0.35, 0.1, 0.9)    # Red-orange
MAGIC_PROJECTILE_COLOR = (0.3, 0.5, 1.0, 0.9)     # Blue-purple
SWITCH_PROJECTILE_COLOR = (1.0, 0.15, 0.85, 0.95)  # Hot pink — switching fakes
SWITCH_SWAP_POINT = 0.65                            # When switching projectiles change direction
PROJECTILE_SPEED = 300                             # Pixels per second
PROJECTILE_SIZE = (8, 8)

# Enemy representation
ENEMY_BLOCK_SIZE = (112, 112)  # 2x the previous (56, 56)
ENEMY_NAMES = {
    "skeleton": "Skeleton",
    "goblin": "Goblin",
    "slime": "Slime",
    "wolf": "Wolf",
    "knight": "Knight",
    "ogre": "Ogre",
    "berserker": "Berserker",
    "shadow": "Shadow",
    "apprentice": "Apprentice",
    "wizard": "Wizard",
    "lich": "Lich",
    "demon": "Demon",
}

# ── Spell Image Mapping ──
# Maps spell IDs to their image files in heal_art/
SPELL_IMAGES = {
    "minor_heal":   "Heal1.png",
    "major_heal":   "Heal2.png",
    "healing_rain": "Heal3.png",
    "melee_shield": "Heal4.png",
    "magic_shield": "Heal5.png",
}


def get_spell_image_path(spell_id: str) -> str:
    """Return the absolute path to a spell's image file."""
    filename = SPELL_IMAGES.get(spell_id)
    if not filename:
        return ""
    return game_assets.heal_art_path(filename)


def get_heroine_idle_path(card_number: int) -> str:
    """Return the absolute path to a heroine's idle image file.

    Looks for heal_art/{HeroineName}_Idle.png. Returns empty string if not found.
    """
    name = HEROINE_NAMES.get(card_number)
    if not name:
        return ""
    path = game_assets.heal_art_path(f"{name}_Idle.png")
    return path if os.path.exists(path) else ""


def get_ability_icon_path(role: str) -> str:
    """Return the absolute path to a role's ability icon file."""
    filename = HEROINE_ABILITY_ICONS.get(role)
    if not filename:
        return ""
    path = game_assets.heal_art_path(filename)
    return path if os.path.exists(path) else ""


def get_enemy_image_path(enemy_type: str) -> str:
    """Return the absolute path to an enemy's image file."""
    path = game_assets.heal_art_path(f"enemy_{enemy_type}.png")
    return path if os.path.exists(path) else ""

