import game_assets
"""
click_effects_data.py — Central definitions for all click-effect cosmetics.

Each click effect produces a one-shot particle burst on every user click.
Effects are unlockable via default (always owned), quest, or store.
"""

# ============================================================================
# CLICK EFFECTS — on-click particle burst cosmetics
# ============================================================================

CLICK_EFFECTS = [
    # ── Starter effects (purchasable for 500¢ each) ──
    {
        "id": "ce_spark",
        "name": "Spark Burst",
        "effect_type": "burst",
        "pattern_direction": "outward",
        "primary_color": (1, 0.4, 0.2, 1),          # orange-red
        "secondary_color": (1, 1, 1, 0.9),           # white sparkles
        "symbol_path": "",
        "particle_count": 10,
        "lifespan": 0.8,
        "fade_start": 0.3,
        "speed": 180,
        "unlock_type": "store",
        "price_currency": 500,
        "description": "A quick burst of orange-red sparks — purchase for 500¢.",
    },
    {
        "id": "ce_heart_rise",
        "name": "Heart Rise",
        "effect_type": "rise",
        "pattern_direction": "upward",
        "primary_color": (1, 0.3, 0.6, 1),          # pink
        "secondary_color": (1, 0.7, 0.9, 0.8),       # light pink
        "symbol_path": game_assets.card_art_path('flats/pngs/PinkMana.png'),
        "particle_count": 8,
        "lifespan": 1.2,
        "fade_start": 0.4,
        "speed": 120,
        "unlock_type": "store",
        "price_currency": 500,
        "description": "Gentle pink particles and hearts floating upward — purchase for 500¢.",
    },

    # ── Quest-unlockable — Mana Symbol "Devotion" Effects (1000 cards of that colour) ──
    {
        "id": "ce_radiant",
        "name": "Radiant Devotion",
        "effect_type": "rise",
        "pattern_direction": "upward",
        "primary_color": (1, 0.95, 0.8, 1),          # warm white/gold
        "secondary_color": (1, 1, 1, 0.9),            # white sparkles
        "symbol_path": game_assets.card_art_path('flats/pngs/WhiteMana.png'),
        "particle_count": 10,
        "lifespan": 1.0,
        "fade_start": 0.35,
        "speed": 140,
        "unlock_type": "quest",
        "quest_id": "play_white_cards_1000",
        "description": "Play 1000 White cards to earn this effect.",
    },
    {
        "id": "ce_shadowbound",
        "name": "Shadowbound Devotion",
        "effect_type": "spiral",
        "pattern_direction": "spiral",
        "primary_color": (0.5, 0.0, 0.5, 1),          # dark purple
        "secondary_color": (0.7, 0.5, 0.9, 0.7),       # lavender sparkles
        "symbol_path": game_assets.card_art_path('flats/pngs/BlackMana.png'),
        "particle_count": 12,
        "lifespan": 1.1,
        "fade_start": 0.35,
        "speed": 160,
        "unlock_type": "quest",
        "quest_id": "play_black_cards_1000",
        "description": "Play 1000 Black cards to earn this effect.",
    },
    {
        "id": "ce_moonlit",
        "name": "Moonlit Devotion",
        "effect_type": "rain_down",
        "pattern_direction": "downward",
        "primary_color": (0.3, 0.5, 1.0, 1),          # soft blue
        "secondary_color": (0.7, 0.9, 1.0, 0.8),       # pale blue sparkles
        "symbol_path": game_assets.card_art_path('flats/pngs/BlueMana.png'),
        "particle_count": 12,
        "lifespan": 1.2,
        "fade_start": 0.4,
        "speed": 130,
        "unlock_type": "quest",
        "quest_id": "play_blue_cards_1000",
        "description": "Play 1000 Blue cards to earn this effect.",
    },
    {
        "id": "ce_whisperwood",
        "name": "Whisperwood Devotion",
        "effect_type": "burst",
        "pattern_direction": "outward",
        "primary_color": (0.2, 0.7, 0.3, 1),          # forest green
        "secondary_color": (0.6, 1.0, 0.6, 0.8),       # light green sparkles
        "symbol_path": game_assets.card_art_path('flats/pngs/GreenMana.png'),
        "particle_count": 10,
        "lifespan": 1.0,
        "fade_start": 0.35,
        "speed": 140,
        "unlock_type": "quest",
        "quest_id": "play_green_cards_1000",
        "description": "Play 1000 Green cards to earn this effect.",
    },
    {
        "id": "ce_verdant",
        "name": "Verdant Devotion",
        "effect_type": "inward_spiral",
        "pattern_direction": "inward",
        "primary_color": (1, 0.3, 0.6, 1),            # pink
        "secondary_color": (1, 0.7, 0.9, 0.8),         # light pink sparkles
        "symbol_path": game_assets.card_art_path('flats/pngs/PinkMana.png'),
        "particle_count": 12,
        "lifespan": 1.0,
        "fade_start": 0.35,
        "speed": 160,
        "unlock_type": "quest",
        "quest_id": "play_pink_cards_1000",
        "description": "Play 1000 Pink cards to earn this effect.",
    },

    # ── Store-unlockable — Premium Coloured Effects (15,000 currency each) ──
    {
        "id": "ce_frost_spiral",
        "name": "Frost Spiral",
        "effect_type": "spiral",
        "pattern_direction": "spiral",
        "primary_color": (0.4, 0.7, 1.0, 1),          # ice blue
        "secondary_color": (1, 1, 1, 0.9),             # white sparkles
        "symbol_path": "",                              # particles only, no symbol
        "particle_count": 14,
        "lifespan": 1.0,
        "fade_start": 0.3,
        "speed": 160,
        "unlock_type": "store",
        "price_currency": 15000,
        "description": "Icy blue-white particles swirling in a spiral — purchase for 15,000¢.",
    },
    {
        "id": "ce_wildfire",
        "name": "Wildfire Burst",
        "effect_type": "burst",
        "pattern_direction": "outward",
        "primary_color": (1, 0.3, 0.0, 1),            # bright orange
        "secondary_color": (1, 0.9, 0.2, 0.8),         # golden-yellow sparkles
        "symbol_path": "",                              # particles only, no symbol
        "particle_count": 14,
        "lifespan": 0.9,
        "fade_start": 0.25,
        "speed": 200,
        "unlock_type": "store",
        "price_currency": 15000,
        "description": "A fiery explosion of orange-red sparks — purchase for 15,000¢.",
    },

    # ── Quest-unlockable — New ClickFX Symbols ──
    {
        "id": "ce_midnight_stars",
        "name": "Midnight Stars",
        "effect_type": "burst",
        "pattern_direction": "outward",
        "primary_color": (0.1, 0.1, 0.2, 1),           # dark navy
        "secondary_color": (0.3, 0.3, 0.5, 0.7),        # subdued blue sparkles
        "symbol_path": game_assets.card_art_path('clickfx/black_stars.png'),
        "particle_count": 10,
        "lifespan": 1.0,
        "fade_start": 0.3,
        "speed": 160,
        "unlock_type": "quest",
        "quest_id": "gain_mana_black_100",
        "description": "Gain 100 Black Mana to earn this effect.",
    },
    {
        "id": "ce_sky_stars",
        "name": "Sky Stars",
        "effect_type": "burst",
        "pattern_direction": "outward",
        "primary_color": (0.5, 0.7, 1.0, 1),           # sky blue
        "secondary_color": (0.8, 0.9, 1.0, 0.8),        # pale blue sparkles
        "symbol_path": game_assets.card_art_path('clickfx/lightblue_stars.png'),
        "particle_count": 10,
        "lifespan": 1.0,
        "fade_start": 0.3,
        "speed": 160,
        "unlock_type": "quest",
        "quest_id": "gain_mana_blue_100",
        "description": "Gain 100 Blue Mana to earn this effect.",
    },
    {
        "id": "ce_cat_paw",
        "name": "Cat Paw",
        "effect_type": "burst",
        "pattern_direction": "outward",
        "primary_color": (1.0, 0.5, 0.7, 1),           # pink
        "secondary_color": (1.0, 0.8, 0.9, 0.8),        # light pink sparkles
        "symbol_path": game_assets.card_art_path('clickfx/pink_cat.png'),
        "particle_count": 10,
        "lifespan": 1.0,
        "fade_start": 0.3,
        "speed": 160,
        "unlock_type": "quest",
        "quest_id": "gain_mana_pink_100",
        "description": "Gain 100 Pink Mana to earn this effect.",
    },
    {
        "id": "ce_golden_stars",
        "name": "Golden Stars",
        "effect_type": "burst",
        "pattern_direction": "outward",
        "primary_color": (1.0, 0.85, 0.2, 1),          # gold
        "secondary_color": (1.0, 1.0, 0.8, 0.9),        # pale yellow sparkles
        "symbol_path": game_assets.card_art_path('clickfx/golden_stars.png'),
        "particle_count": 10,
        "lifespan": 1.0,
        "fade_start": 0.3,
        "speed": 160,
        "unlock_type": "quest",
        "quest_id": "collect_currency_10000",
        "description": "Earn a total of 10,000 currency to unlock this effect.",
    },
    {
        "id": "ce_lightning_bolt",
        "name": "Lightning Bolt",
        "effect_type": "burst",
        "pattern_direction": "outward",
        "primary_color": (1.0, 0.9, 0.2, 1),           # yellow
        "secondary_color": (1.0, 1.0, 0.7, 0.8),        # pale yellow sparkles
        "symbol_path": game_assets.card_art_path('clickfx/yellow_lightning.png'),
        "particle_count": 10,
        "lifespan": 1.0,
        "fade_start": 0.3,
        "speed": 160,
        "unlock_type": "quest",
        "quest_id": "play_actions_100",
        "description": "Play 100 Action cards to unlock this effect.",
    },

    # ── Ticket-unlockable — ClickFX Symbols from Ticket Pool ──
    {
        "id": "ce_amber_star",
        "name": "Amber Star",
        "effect_type": "sparkle_ring",
        "pattern_direction": "outward",
        "primary_color": (1.0, 0.7, 0.0, 1),           # amber orange
        "secondary_color": (1.0, 0.9, 0.5, 0.8),        # pale gold sparkles
        "symbol_path": game_assets.card_art_path('clickfx/blackyellow_star.png'),
        "particle_count": 10,
        "lifespan": 0.9,
        "fade_start": 0.25,
        "speed": 160,
        "unlock_type": "ticket",
        "description": "An amber star burst — unlock with 1 Click-FX Ticket.",
    },
    {
        "id": "ce_paw_print",
        "name": "Paw Print",
        "effect_type": "burst",
        "pattern_direction": "outward",
        "primary_color": (0.6, 0.75, 1.0, 1),          # soft blue
        "secondary_color": (0.85, 0.9, 1.0, 0.8),       # pale blue-white sparkles
        "symbol_path": game_assets.card_art_path('clickfx/lightblue_dog.png'),
        "particle_count": 10,
        "lifespan": 1.0,
        "fade_start": 0.3,
        "speed": 160,
        "unlock_type": "ticket",
        "description": "A blue paw print burst — unlock with 1 Click-FX Ticket.",
    },
    {
        "id": "ce_pink_shine",
        "name": "Pink Shine",
        "effect_type": "sparkle_ring",
        "pattern_direction": "outward",
        "primary_color": (1.0, 0.4, 0.7, 1),           # hot pink
        "secondary_color": (1.0, 0.8, 0.9, 0.8),        # light pink sparkles
        "symbol_path": game_assets.card_art_path('clickfx/pinkshine_star.png'),
        "particle_count": 10,
        "lifespan": 0.9,
        "fade_start": 0.25,
        "speed": 160,
        "unlock_type": "ticket",
        "description": "A pink sparkle ring — unlock with 1 Click-FX Ticket.",
    },
    {
        "id": "ce_sparkle_1",
        "name": "Sparkle 1",
        "effect_type": "sparkle_ring",
        "pattern_direction": "outward",
        "primary_color": (1.0, 0.9, 0.3, 1),           # golden yellow
        "secondary_color": (1.0, 1.0, 0.8, 0.8),        # cream sparkles
        "symbol_path": game_assets.card_art_path('clickfx/yellow_sparkling1.png'),
        "particle_count": 10,
        "lifespan": 0.9,
        "fade_start": 0.25,
        "speed": 160,
        "unlock_type": "ticket",
        "description": "A golden sparkle ring — unlock with 1 Click-FX Ticket.",
    },
    {
        "id": "ce_sparkle_3",
        "name": "Sparkle 3",
        "effect_type": "sparkle_ring",
        "pattern_direction": "outward",
        "primary_color": (1.0, 0.9, 0.4, 1),           # warm yellow
        "secondary_color": (1.0, 1.0, 0.8, 0.8),        # cream sparkles
        "symbol_path": game_assets.card_art_path('clickfx/yellow_sparkling3.png'),
        "particle_count": 10,
        "lifespan": 0.9,
        "fade_start": 0.25,
        "speed": 160,
        "unlock_type": "ticket",
        "description": "A warm sparkle ring — unlock with 1 Click-FX Ticket.",
    },
    {
        "id": "ce_sparkle_7",
        "name": "Sparkle 7",
        "effect_type": "sparkle_ring",
        "pattern_direction": "outward",
        "primary_color": (1.0, 0.85, 0.5, 1),          # amber yellow
        "secondary_color": (1.0, 1.0, 0.8, 0.8),        # cream sparkles
        "symbol_path": game_assets.card_art_path('clickfx/yellow_sparkling7.png'),
        "particle_count": 10,
        "lifespan": 0.9,
        "fade_start": 0.25,
        "speed": 160,
        "unlock_type": "ticket",
        "description": "An amber sparkle ring — unlock with 1 Click-FX Ticket.",
    },
    {
        "id": "ce_solar_stars",
        "name": "Solar Stars",
        "effect_type": "sparkle_ring",
        "pattern_direction": "outward",
        "primary_color": (1.0, 0.8, 0.1, 1),           # gold
        "secondary_color": (1.0, 0.95, 0.6, 0.8),       # pale yellow sparkles
        "symbol_path": game_assets.card_art_path('clickfx/yellow_stars.png'),
        "particle_count": 10,
        "lifespan": 0.9,
        "fade_start": 0.25,
        "speed": 160,
        "unlock_type": "ticket",
        "description": "A solar star sparkle ring — unlock with 1 Click-FX Ticket.",
    },
]

# Quick lookup
CLICK_EFFECTS_BY_ID: dict[str, dict] = {e["id"]: e for e in CLICK_EFFECTS}

# Default effect ID — empty string means "no effect equipped"
# Players start without any click effect and must purchase their first one.
DEFAULT_CLICK_EFFECT_ID = ""

# Quick lookup
CLICK_EFFECTS_BY_ID: dict[str, dict] = {e["id"]: e for e in CLICK_EFFECTS}

# Default effect ID — empty string means "no effect equipped"
# Players start without any click effect and must purchase their first one.
DEFAULT_CLICK_EFFECT_ID = ""
