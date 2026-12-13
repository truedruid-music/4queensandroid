# main_menu_layout.py — layout config for the top-level game menu
# Consumed by: game_menu.py

import game_assets
MAIN_MENU_LAYOUT = {
    'background': {
        'source':       game_assets.bg_art_path('loading_screen_bg.png'),
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.5},
        'size_hint':    (1.0, 1.0),
        'allow_stretch': True,
        'keep_ratio':   False,
    },
    'version_label': {
        'text':         'v1.0.0',
        'font_size':    14,
        'pos_hint':     {'x': 0.02, 'top': 0.98},
        'size_hint':    (0.1, 0.04),
        'halign':       'left',
        'color':        (0.8, 0.75, 0.6, 0.8),
    },
    'center_button_area': {
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.5},
        'size_hint':    (0.5, 0.7),
        'spacing':      8,
    },
    'bottom_button_area': {
        'pos_hint':     {'center_x': 0.5, 'y': 0.04},
        'size_hint':    (0.9, 0.15),
        'spacing':      12,
    },
    'bg_overlay': {
        'rgb':          (0.08, 0.04, 0.12, 1.0),
        'alpha':        0.30,
    },
    # title_logo — used by game_menu.py (lines 147-154)
    'title_logo': {
        'source':       game_assets.card_art_path('banners/Logo1.png'),
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.74},
        'size_hint':    (0.78, 0.42),
        'allow_stretch': True,
        'keep_ratio':   True,
    },
    # sages_logo — small brand mark in the bottom-right corner of the main menu
    'sages_logo': {
        'source':       game_assets.card_art_path('flats/pngs/SagesLogo.png'),
        'pos_hint':     {'right': 0.985, 'y': 0.015},
        'size_hint':    (0.13, 0.19),
        'allow_stretch': True,
        'keep_ratio':   True,
    },
    # heroine_icon — now loaded dynamically via HEROINE_ICON_DISPLAY in shared_layouts.py
    'heroine_icon': {
        'source':       '',
        'pos_hint':     {'right': 0.98, 'top': 0.98},
        'size_hint':    (0.24, 0.20),
        'allow_stretch': True,
        'keep_ratio':   True,
    },
    # quest_panel — left-side daily quests panel on the main menu
    # All heights scale with the panel's size_hint_y (0.42 of screen height).
    # On a 1080p screen → ~450px panel, ~140px cards fit 3 comfortably.
    'quest_panel': {
        'panel': {
            'pos_hint':     {'x': 0.01, 'y': 0.06},
            'size_hint':    (0.24, 0.42),
            'padding':      [10, 8],
            'spacing':      5,
            'bg_color':     (0.78, 0.90, 1.00, 0.7),
        },
        'section_header': {
            'text':         '\u2014 Daily Quests \u2014',
            'font_size':    24,
            'font_name':    game_assets.font_path('GramophoneNF.ttf'),
            'size_hint_y':  None,
            'height':       32,
            'color':        (0.549, 0.157, 0.784, 1.0),
        },
        'card': {
            'height':       140,
            'padding':      [8, 6],
            'spacing':      6,
            'bg_color':     (0.20, 0.17, 0.28, 0.70),
        },
        'quest_name_label': {
            'font_size':    18,
            'font_name':    game_assets.font_path('GramophoneNF.ttf'),
            'color':        (0.95, 0.90, 0.85, 1.0),
            'size_hint_y':  None,
            'height':       32,
        },
        'progress_bar': {
            'height':       12,
            'fill_color':   (0.549, 0.157, 0.784, 1.0),
            'bg_color':     (0.12, 0.10, 0.18, 0.80),
        },
        'progress_text': {
            'font_size':    16,
            'font_name':    game_assets.font_path('GramophoneNF.ttf'),
            'color':        (0.75, 0.70, 0.80, 1.0),
            'size_hint_y':  None,
            'height':       24,
        },
        'reward_label': {
            'font_size':    16,
            'font_name':    game_assets.font_path('GramophoneNF.ttf'),
            'color':        (1.0, 0.95, 0.80, 1.0),
            'size_hint_y':  None,
            'height':       24,
        },
        'claim_button': {
            'font_size':    18,
            'font_name':    game_assets.font_path('GramophoneNF.ttf'),
            'bg_color':     (0.28, 0.52, 0.28, 0.90),
            'text_color':   (1.0, 1.0, 1.0, 1.0),
            'size_hint_x':  0.35,
            'size_hint_y':  None,
            'height':       42,
        },
        'status_label': {
            'font_size':    16,
            'font_name':    game_assets.font_path('GramophoneNF.ttf'),
            'color_done':   (0.25, 0.85, 0.35, 1.0),
            'color_progress': (0.55, 0.52, 0.60, 1.0),
            'size_hint_x':  0.35,
            'size_hint_y':  None,
            'height':       42,
        },
    },
    # new_quests_popup — layout config for the daily rotation notification popup
    'new_quests_popup': {
        'size_hint':        (0.55, 0.30),
        'title_font_size':  36,
        'title_font_name':  game_assets.font_path('GramophoneNF.ttf'),
        'title_color':      (0.549, 0.157, 0.784, 1.0),
        'subtitle_font_size': 24,
        'subtitle_color':   (0.85, 0.78, 0.65, 1.0),
        'quest_font_size':  20,
        'quest_color':      (0.75, 0.70, 0.80, 1.0),
        'button_text':      "Let's Go!",
        'button_bg_color':  (0.28, 0.52, 0.28, 0.90),
        'button_text_color': (1.0, 1.0, 1.0, 1.0),
        'bg_color':         (0.12, 0.08, 0.20, 0.95),
    },
}
