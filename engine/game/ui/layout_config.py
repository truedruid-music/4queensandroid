# layout_config.py — screen layout configurations for the Harem Card Game UI
# Consumed by: Screen classes, layout setup helpers
# Structure: each key is a SCREEN_NAME_LAYOUT dict with named areas


# SINGLE_PLAYER_MENU_LAYOUT imported from layouts package (used by remaining configs)
from game.ui.layouts.single_player_menu_layout import SINGLE_PLAYER_MENU_LAYOUT
from game.ui.layouts.trivia_hub_screen_layout import TRIVIA_HUB_LAYOUT
from game.ui.layouts.trivia_puzzle_screen_layout import TRIVIA_PUZZLE_LAYOUT
import game_assets

# ─── UI Font Map ───────────────────────────────────────────────────────────────
UI_FONTS = {
    # Display / Title fonts
    'display':   game_assets.font_path('Neuton-SC-Bold.ttf'),
    # Body text fonts
    'body':      game_assets.font_path('Neuton-Regular.ttf'),
    'body_bold': game_assets.font_path('Neuton-Bold.ttf'),
    # Numeric fonts
    'number':    game_assets.font_path('Neuton-Regular.ttf'),
}


# ─── Generic sub-screen layout (Logos / Icons / Messages / Cardbacks) ─────────
COSMETIC_SUBSCREEN_LAYOUT = {
    'background': {
        'source':       SINGLE_PLAYER_MENU_LAYOUT['background']['source'],
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.5},
        'size_hint':    (1.0, 1.0),
        'allow_stretch': True,
        'keep_ratio':   False,
    },
    'title_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.95},
        'size_hint':    (0.8, 0.07),
    },
    'subtitle_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.87},
        'size_hint':    (0.8, 0.05),
    },
    'item_grid_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.81},
        'size_hint':    (0.95, 0.66),
    },
    'content_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.80},
        'size_hint':    (0.95, 0.70),
    },
    'back_button_area': {
        'pos_hint':     {'center_x': 0.5, 'bottom': 0.04},
        'size_hint':    (0.35, 0.09),
    },
}






# =============================================================================
# CARD GAME LAYOUT CONFIGS
# Used by card_game.py
# =============================================================================

# --- TURN CHANGE OVERLAY ---
TURN_CHANGE_OVERLAY_LAYOUT = {
    "size_hint": (5, 5),
    "pos_hint": {"center_x": 0.5, "center_y": 0.6},
    "fade_in_duration": 0.2,
    "hold_duration": 0.9,
    "fade_out_duration": 0.35,
    "text_map": {
        "PLAYER_TURN": "Your Turn",
        "OP_TURN": "Opponent's Turn",
        "COUNTER_OP": "YOUR COUNTER OPPORTUNITY!",
    },
    "font_name": game_assets.font_path("Neuton-Regular.ttf"),
    # 201sp filled most of the board width and read as a screen takeover.
    "font_size": "150sp",
    # Optional second line under the turn text (Journey countdown), same Label.
    "sub_font_size": "44sp",
    "color": (1.0, 0.745, 0.863, 1),
    "overrides": {
        "COUNTER_OP": {
            "font_name": game_assets.font_path("Neuton-Bold.ttf"),
            "font_size": "72sp",
            "color": (1.0, 0.80, 0.35, 1.0),
        },
    },
}

# (moved to game/ui/card_game_layout.py)

# --- OVERLAY INDICATOR CONFIG (deck/hand/log buttons) ---
OVERLAY_INDICATOR_CONFIG = {
    "size": (44, 44),
    "spacing": 8,
    "offset_x_pct": 0.80,
    "offset_x_adjust": -75,
    "y_pos": 14,
    "dim_opacity": 0.35,
    "normal_opacity": 1.0,
    # Deck Power emblem: the circular power medallion anchored beside the deck
    # pile's top-right corner (deck-powers-spec.md §8.1).
    # Half the original 110: the pile is a full card (~142x339 at 1400x1050) and
    # the medallion only needs to be a glanceable accent beside it. The anchor is
    # the pile's top edge, so halving the side shrinks it around the same centre.
    "power_emblem_size": 55,
    "power_emblem_gap": 16,       # px right of the pile's right edge
    # Negative = down from the pile's top edge. At 0 the medallion centred on
    # the pile's top edge and its upper half rose into the field, where it sat
    # over the "Play Card" button (x 237-333, y 373-401 at baseline). -100 puts
    # it at y 242-297: beside the pile's upper half, still under the button and
    # clear of the hand fan (whose leftmost card starts at x ~563).
    "power_emblem_y_nudge": -100,
    "power_emblem_border": 3,     # ring thickness (scaled with the side)
    "power_emblem_symbol_scale": 0.74,
}

# --- OVERLAY LAYOUT (game log, hand inspector panels) ---
OVERLAY_LAYOUT = {
    "game_log": {
        "open_pos_hint": {"right": 0.995, "y": 0.16},
        "closed_pos_hint": {"x": 1.02, "y": 0.16},
        "size_hint": (0.18, 0.74),
    },
    "hand_inspector": {
        "open_pos_hint": {"x": 0.30, "y": 0.02},
        "closed_pos_hint": {"x": -0.45, "y": 0.02},
        "size_hint": (0.40, 0.33),
    },
    "mana_pool": {
        "size_hint": (0.15, 0.30),
    },
    "decklist": {
        # Widened from (0.22, 0.80): the Deck Power panel now occupies its own
        # column to the right of the card list. The left column keeps the old
        # width, so the left edge stays where it was and the modal grows rightward.
        "size_hint": (0.44, 0.80),
        "pos_hint": {"center_x": 0.29, "center_y": 0.5},
        # Share of the modal width given to the card list; the rest is the panel.
        "card_list_width": 0.50,
    },
}

# --- SECTION LAYOUT (top/field/middle/bottom grid) ---
SECTION_LAYOUT = {
    "top": {
        "top_grid_cols": 5,
        "size_hint": (1.0, 0.12),
        "pos_hint": {"top": 1.0},
    },
    "field": {
        "size_hint": (1.0, 0.53),
        "pos_hint": {"top": 0.88},
    },
    "middle": {
        "size_hint": (1.0, 0.30),
        "pos_hint": {"top": 0.35},
    },
    "bottom": {
        "size_hint": (1.0, 0.35),
        "pos_hint": {"y": 0.0},
    },
}

# --- LABEL STYLES ---
LABEL_STYLES = {
    "turn_change_overlay": {
        "font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "font_size": "52sp",
        "color": (0.95, 0.90, 0.60, 1.0),
    },
    "opponent_action_overlay": {
        "font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "font_size": "36sp",
        "color": (0.95, 0.85, 0.55, 1.0),
    },
    "top_strip": {
        "font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "font_size": "20sp",
        "color": (0.55, 0.27, 0.07, 1.0),
    },
    "gameplay": {
        "font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "font_size": "18sp",
        "color": (0.55, 0.27, 0.07, 1.0),
    },
    "phase_indicator": {
        "font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "font_size": "22sp",
        "color": (0.25, 0.41, 0.88, 1.0),  # royal blue
    },
    "spark_counter": {
        "font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "font_size": "22sp",
        "color": (1.0, 0.8, 0.0, 1.0),  # warm yellow #FFCC00
    },
    "card_details": {
        "font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "font_size": "16sp",
        "color": (0.55, 0.27, 0.07, 1.0),
    },
    "field_zone": {
        "font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "font_size": "16sp",
        "color": (0.55, 0.27, 0.07, 0.80),
    },
    "bottom_pile": {
        "font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "font_size": "18sp",
        "color": (0.55, 0.27, 0.07, 1.0),
    },
}

# --- TOOLTIP LAYOUT ---
TOOLTIP_LAYOUT = {
    "bg_rgba": (0.05, 0.05, 0.10, 0.95),
    "border_rgba": (0.80, 0.75, 0.60, 0.90),
    "border_width": 1.2,
    "font_name": game_assets.font_path("Neuton-Regular.ttf"),
    "font_size": "14sp",
    "text_color": (0.95, 0.93, 0.88, 1.0),
    "padding_px": 10,
    "size_hint": (0.13, 0.20),
    "x_offset_px": 0,
    "above_heroine_offset_px": 16,
}

# --- FIELD UI LAYOUT ---
FIELD_UI_LAYOUT = {
    "effects_button": {
        "size_hint": (0.10, 0.10),
        "pos_hint": {"right": 0.98, "top": 0.98},
    },
    "phase_indicator": {
        "text": "Main Phase",
        "size_hint": (0.10, 0.10),
        "pos_hint": {"right": 0.98, "top": 0.885},
        "frame": {
            "bg_rgba": (0.0, 0.0, 0.0, 0.0),
            "border_rgba": (0.0, 0.0, 0.0, 0.0),
            "radius_px": 8,
            "border_width": 0.0,
        },
    },
    "spark_counter": {
        "source": game_assets.card_art_path('flats/pngs/Spark_Symbol.png'),
        # Tucked right up against the turn/phase label (phase_indicator sits at
        # right 0.98 with width 0.10, so its left edge is 0.88).
        "size_hint": (0.085, 0.06),
        "pos_hint": {"right": 0.900, "center_y": 0.835},
        "spacing_px": 0,
    },
    "selected_card": {
        "size_hint": (0.9, 0.9),
        "pos_hint": {"center_x": 0.1, "center_y": 0.5},
    },
    "endturn_button": {
        "size_hint": (0.10, 0.10),
        "pos_hint": {"right": 0.98, "y": 0.01},
    },
    # --- PHASE DISPLAY (one strip PNG per turn state) ---
    # Replaces the single Phase_Pole.png. The pole block below is *kept* and
    # still fully wired in card_game.py: set mode to "pole" to render it again.
    # Six turn states share five PNGs -- DRAW reuses the Start-of-turn art.
    "phase_display": {
        "mode": "images",   # "images" | "pole"
        "states": {
            # Same slot as the pole, so the swap does not move the indicator.
            "size_hint": (0.4, 0.70),
            "pos_hint": {"center_x": 0.917, "top": 0.80},
            "fallback": "TURN_START",
            "sources": {
                "TURN_START": game_assets.card_art_path('flats/pngs/SOT_Blossom.png'),
                "DRAW":       game_assets.card_art_path('flats/pngs/SOT_Blossom.png'),
                "MAIN_ONE":   game_assets.card_art_path('flats/pngs/M1_Blossom.png'),
                "COUNTER_OP": game_assets.card_art_path('flats/pngs/INT_Blossom.png'),
                "MAIN_TWO":   game_assets.card_art_path('flats/pngs/M2_Blossom.png'),
                "TURN_END":   game_assets.card_art_path('flats/pngs/EOT_Blossom.png'),
            },
        },
    },
    # --- LIGHT POLE (original renderer, mode="pole") ---
    "phase_pole": {
        "source": game_assets.card_art_path('flats/pngs/Phase_Pole.png'),
        "size_hint": (0.4, 0.70),
        "pos_hint": {"center_x": 0.917, "top": 0.80},
        "glow": {
            "halo_rgba": (1.0, 1.0, 0.8, 0.35),
            "core_rgba": (1.0, 1.0, 0.85, 0.95),
            "core_diameter_ratio": 0.095,
            "halo_scale": 2.3,
            "phase_x_ratio": {
                "TURN_START":    0.50,
                "DRAW":          0.50,
                "MAIN_ONE":      0.46,
                "COUNTER_OP":    0.54,
                "MAIN_TWO":      0.46,
                "TURN_END":      0.54,
            },
            "phase_y_ratio": {
                "TURN_START":    0.88,
                "DRAW":          0.88,
                "MAIN_ONE":      0.70,
                "COUNTER_OP":    0.53,
                "MAIN_TWO":      0.35,
                "TURN_END":      0.20,
            },
        },
    },
    "selected_controls": {
        "put_back": {
            "size_hint": (0.05, 0.05),
            "pos_hint": {"x": 0.025, "y": -0.01},
        },
        "play_card": {
            "size_hint": (0.05, 0.05),
            "pos_hint": {"x": 0.13, "y": -0.01},
        },
    },
}

# --- STACK LAYOUT (deck and used pile) ---
STACK_LAYOUT = {
    "deck": {
        "card_width_divisor": 5.5,
        "card_height_divisor": 5.5,
        "overlap_divisor": 250,
        "left_margin_px": 30,
        "bottom_margin_px": 20,
    },
    "used": {
        "card_width_divisor": 5.5,
        "card_height_divisor": 5.5,
        "overlap_divisor": 250,
        "right_margin_px": 30,
        "bottom_margin_px": 20,
    },
}

# --- BOTTOM UI LAYOUT ---
BOTTOM_UI_LAYOUT = {
    "background_rgba": (0.0, 0.0, 0.0, 0.0),
    "deck_label": {
        "text": "Your Deck",
        "size_hint": (0.20, 0.06),
        "pos_hint": {"x": -0.04, "top": 0.97},
    },
    "used_label": {
        "text": "Used Pile",
        "size_hint": (0.20, 0.06),
        "pos_hint": {"right": 1.04, "top": 0.97},
    },
    "hand": {
        "card_width_divisor": 5.6,
        "card_height_divisor": 5.6,
        "spread_px": 150,
        "arc_height_px": 180,
        "base_y_px": -260,
        "fan_offset_x_px": -150,
        "fan_offset_y_px": 0,
        "max_angle_deg": 9.0,
        "fan_invert": True,
    },
}

# --- ZONE LAYOUT (heroine/event/charm field zones) ---
ZONE_LAYOUT = {
    "heroine": { #underneath scrollable tooltip box
        "outline_radius": 14,
        "bounds_hint": (0.20, 0.02),  # x0 (horizontal anchor), y0 (vertical anchor)
        "card_divisor": 6.3,
        "overlap_x": 0.10,
        "overlap_y": 0.22,
        "label_size": (140, 32),
        "label_offset_px": (-5, -30),
    },
    "event": { #to the right of scrollable tooltip box
        "outline_radius": 12,
        "bounds_hint": (0.4, 0.7, 0.54, 0.84), #left, right, bottom, top
        "card_divisor": 7,
        "overlap_x": 0.20,
        "overlap_y": 0.12,
        "label_size": (120, 28),
        "label_offset_px": (-5, 5),
    },
    "charm": { #to the right of Heroine box, under event box
        "outline_radius": 12,
        "bounds_hint": (0.4, 0.7, 0.0, 0.45), #left, right, bottom, top
        "card_divisor": 7,
        "overlap_x": 0.22,
        "overlap_y": 0.12,
        "label_size": (120, 28),
        "label_offset_px": (-5, -30),
    },
}

# --- JOURNEY CHIP LAYOUT ---
# The Journey button is the same circular medallion as the Deck Power button
# (DeckPowerEmblem). It pins itself directly on top of that button -- bottom
# left, right of the deck pile -- reading the button's live rect, so ``pos_hint``
# is only the fallback used before the medallion exists. A short pill under it
# carries the countdown/progress; the full text opens in the info modal.
JOURNEY_CHIP_LAYOUT = {
    "emblem_px": 55,              # overridden with the Deck Power button's width
    "symbol_scale": 0.74,
    "min_width_px": 62,
    "badge_height_px": 16,
    "font_size_badge": "12sp",
    "pos_hint": {"x": 0.02, "y": 0.30},
    "anchor_gap_px": 8,           # px between the Deck Power button's top and this one
    "chip_icon": "flats/pngs/Journey_Chip.png",
    "claim_fx": {
        "source": "flats/pngs/Journey_Claim.png",
        "size_px": 190,
        "duration_seconds": 0.9,
    },
}

# --- MANA UI LAYOUT ---
MANA_UI_LAYOUT = {
    "player": {
        "width_px": 300,
        "height_px": 300,
        "right_margin_px": 0,
        "bottom_margin_px": 50,
        "shift_left_px": 230,
    },
    "opponent": {
        "width_px": 350,
        "height_px": 200,
        "right_margin_px": 390,
        "top_margin_px": 0, #this should be 0 so it doesnt get clipped
    },
}

# --- SECTION DIVIDERS ---
SECTION_DIVIDERS = {
    "rgba": (0.60, 0.55, 0.45, 0.50),
    "boundaries": [0.88, 0.35],
    "line_width": 0.0,
    "line_gap_px": 4,
}

# --- HAND MANA INDICATOR LAYOUT ---
HAND_MANA_INDICATOR_LAYOUT = {
    "enabled": True,
    "icon_size_px": 22,
    "icon_text_gap_px": 3,
    "count_width_px": 28,
    "group_spacing_px": 6,
    "x_offset_px": 0,
    "y_offset_px": 6,
    "glow_padding_px": 4,
    "font_name": game_assets.font_path("Neuton-Bold.ttf"),
    "font_size": "16sp",
    "font_color": (1.0, 1.0, 0.8, 1.0),
    "font_color_met": (0.90, 1.0, 0.80, 1.0),
    "font_color_unmet": (1.0, 0.60, 0.60, 1.0),
    "glow_alpha_met": 0.30,
    "glow_alpha_unmet": 0.0,
    "glow_colors": {
        "WHITE": (1.0, 1.0, 1.0),
        "BLACK": (0.5, 0.5, 0.6),
        "BLUE": (0.3, 0.5, 1.0),
        "GREEN": (0.3, 0.8, 0.4),
        "PINK": (1.0, 0.5, 1.0),
        "GIRL": (1.0, 0.75, 0.85),
    },
}

# --- BASELINE DIMENSIONS ---
BASELINE_WIDTH = 1920
BASELINE_HEIGHT = 1080
CARD_ART_WIDTH = 1080
CARD_ART_HEIGHT = 1920


# Alias for backward compat — deck_builder.py uses both spellings

# Alias for backward compat — find_opponent_screen.py imports FIND_OPPONENT_SCREEN

# Alias for backward compat — local_skirmish_setup.py imports LOCAL_SKIRMISH_SETUP




# RARITY_BUTTON_COLORS — used by store_screen.py, draft_screen.py, draft_result_screen.py
# Usage: RARITY_BUTTON_COLORS.get(rarity, RARITY_BUTTON_COLORS["default"])
# Keys match card rarity values: S+, S, A, B, C
RARITY_BUTTON_COLORS = {
    "S+":        (0.95, 0.85, 0.50, 1.0),  # gold
    "S":         (0.80, 0.70, 0.95, 1.0),  # purple
    "A":         (0.60, 0.75, 0.95, 1.0),  # blue
    "B":         (0.70, 0.85, 0.70, 1.0),  # green
    "C":         (0.60, 0.60, 0.60, 1.0),  # grey
    "default":   (0.60, 0.60, 0.60, 1.0),
}
