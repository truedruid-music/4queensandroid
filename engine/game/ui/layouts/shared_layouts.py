# shared_layouts.py — cross-screen layout configs used by multiple consumers
# Located in game/ui/layouts/ — imports resolved at import time since
# all constants are defined locally within this module.

# ─── Base cosmetic sub-screen layout (Logos / Icons / Messages / Cardbacks) ─────
# Used by: cardbacks_screen.py, icons_screen.py, logos_screen.py, messages_screen.py
import game_assets
COSMETIC_SUBSCREEN_LAYOUT = {
    'background': {
        'source':       game_assets.bg_art_path('loading_screen_bg.png'),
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

# ─── Shared menu button-area config ────────────────────────────────────────────
# Used by: game_menu.py, single_player_menu.py, multiplayer_screen.py, menu_button.py
MENU_LAYOUT = {
    'button_area': {
        'pos_hint':  {'center_x': 0.5, 'y': 0.05},
        'size_hint': (0.55, 0.55),
        'padding':   5,
        'spacing':   30,
    },
    'button': {
        'font_size': '72sp',
        'font_name': game_assets.font_path('GramophoneShadedNF.ttf'),
        'text_color': (0.30, 0.50, 0.95, 1.0),
        'hover_color': (0.45, 0.65, 1.0, 1.0),
        'press_color': (0.15, 0.30, 0.70, 0.85),
        'size_hint': (1.0, None),
        'height':    62,
        'background_normal': '',
        'background_color': (0.35, 0.15, 0.45, 0.95),
        'color':     (0.95, 0.90, 0.65, 1.0),
        'halign':    'center',
        'valign':    'middle',
    },
    'button_compact': {
        'font_size': '72sp',
    },
}

# ─── Shared heroine icon display config ──────────────────────────────────────
# Used by: game_menu.py, single_player_menu.py, multiplayer_screen.py,
#          trivia_hub_screen.py, store_screen.py, progress_unlockables_screen.py
HEROINE_ICON_DISPLAY = {
    'pos_hint':     {'right': 0.98, 'top': 0.98},
    'size_hint':    (0.24, 0.20),
    'allow_stretch': True,
    'keep_ratio':   True,
}
