# find_opponent_screen_layout.py — layout config for FindOpponentScreen
# Consumed by: find_opponent_screen.py
# Headshot positions use pos_hint (fractional) for window-resize support.

import game_assets
FIND_OPPONENT_SCREEN_LAYOUT = {
    'root': {
        'bg_rgba': (0.05, 0.05, 0.10, 1.0),
        'padding': 0,
        'spacing': 0,
    },

    'title': {
        'font_name':    game_assets.font_path('Neuton-Bold.ttf'),
        'font_size':    '145sp',
        'bold':         True,
        'size_hint_y':  0.09,
        'color':        (0.95, 0.90, 0.65, 1.0),
        'halign':       'center',
    },
    'back_button': {
        'size_hint_y':  0.06,
        'font_name':    game_assets.font_path('Neuton-Regular.ttf'),
        'font_size':    '40sp',
        'bg_color':     (0.30, 0.20, 0.40, 1.0),
        'text_color':   (0.95, 0.90, 0.65, 1.0),
    },

    'difficulty_colors': {
        'easy':   (0.50, 0.80, 0.50, 1.0),
        'medium': (0.90, 0.75, 0.40, 1.0),
        'hard':   (0.90, 0.45, 0.45, 1.0),
    },
    'defeated_badge': {
        'bg_color': (0.20, 0.35, 0.25, 1.0),
        'text_color': (0.95, 0.90, 0.65, 1.0),
    },

    'region_map': {
        'backgrounds': {
            'whisperwood':         game_assets.card_art_path('SP/Maps/Whisperwood.png'),
            'moonlit_archives':    game_assets.card_art_path('SP/Maps/MoonlitArchives.png'),
            'radiant_courts':      game_assets.card_art_path('SP/Maps/RadiantCourts.png'),
            'shadowbound_sanctum': game_assets.card_art_path('SP/Maps/ShadowboundSanctum.png'),
            'sapphire_coast':      game_assets.card_art_path('SP/Maps/SapphireCoast.png'),
            'verdant_choir':       game_assets.card_art_path('SP/Maps/VerdantChoir.png'),
            'ember_markets':       game_assets.card_art_path('SP/Maps/EmberMarkets.png'),
        },
        'default_background': game_assets.card_art_path('SP/Maps/Whisperwood.png'),
    },

    'region_progress': {
        'font_name':     game_assets.font_path('Neuton-Regular.ttf'),
        'font_size':     '32sp',
        'color':         (0.95, 0.90, 0.65, 1.0),
        'size_hint_y':   0.05,
        'halign':        'center',
        'bg_rgba':       (0.10, 0.08, 0.16, 0.85),
    },

    'headshot': {
        'size_hint':          (0.07, 0.13),
        'initials_font_name': game_assets.font_path('LibraSerifModern-Regular.otf'),
        'initials_font_size': '36sp',
        'initials_color':     (1.0, 1.0, 1.0, 1.0),
        'bg_color':           (0.22, 0.20, 0.30, 1.0),
        'bg_opacity':         0.85,
        'name_label_font_name': game_assets.font_path('LibraSerifModern-Regular.otf'),
        'name_label_font_size': '24sp',
        'name_label_color':   (1.0, 1.0, 1.0, 1.0),
        # Per-region overrides for name label colour (bright map art needs dark text).
        'name_label_color_by_region': {
            'radiant_courts': (0.15, 0.12, 0.10, 1.0),
        },
        'name_label_width': 300,
        # Regional bosses (the seven ai_only Deck Powers) get a pill above the
        # headshot so the map shows which enemies are bosses before the match.
        'boss_badge': {
            'text':          'BOSS',
            'font_name':     game_assets.font_path('Neuton-Bold.ttf'),
            'font_size':     '20sp',
            'color':         (1.0, 0.86, 0.45, 1.0),
            'bg_color':      (0.16, 0.10, 0.24, 0.92),
            'border_color':  (0.85, 0.70, 0.35, 0.9),
            'border_width':  1.5,
            'radius':        6,
            'padding_x':     8,
            'padding_y':     2,
            'edge_inset':    2,   # px gap above the headshot's top edge
        },
        # Already-defeated opponents get the shield stamp on the lower-right of the
        # portrait: far enough off the face to stay readable, close enough to read
        # as a marker on that opponent.
        'defeated_stamp': {
            'source':    game_assets.card_art_path('flats/pngs/Defeated.png'),
            'size_hint': (0.55, 0.55),
            'pos_hint':  {'center_x': 0.72, 'center_y': 0.32},
            'opacity':   0.95,
        },
    },
    'headshot_dir': game_assets.card_art_path('SP/HS'),
    # Headshot files are Headshot01.png through Headshot42.png, matched by opponent ID.
    # Removed: old headshot_icon_files (heroine icons) — replaced by SP headshots.


    # Headshot pos_hint (fractional) within region container.
    'headshot_positions': {
        'whisperwood': {
            1:  {'center_x': 0.30, 'center_y': 0.65},
            2:  {'center_x': 0.55, 'center_y': 0.72},
            3:  {'center_x': 0.70, 'center_y': 0.55},
            5:  {'center_x': 0.25, 'center_y': 0.40},
            6:  {'center_x': 0.50, 'center_y': 0.32},
            7:  {'center_x': 0.70, 'center_y': 0.25},
        },
        'moonlit_archives': {
            8:  {'center_x': 0.30, 'center_y': 0.65},
            10: {'center_x': 0.55, 'center_y': 0.72},
            12: {'center_x': 0.70, 'center_y': 0.55},
            15: {'center_x': 0.25, 'center_y': 0.40},
            36: {'center_x': 0.50, 'center_y': 0.32},
            38: {'center_x': 0.70, 'center_y': 0.25},
        },
        'radiant_courts': {
            4:  {'center_x': 0.30, 'center_y': 0.65},
            14: {'center_x': 0.55, 'center_y': 0.72},
            17: {'center_x': 0.70, 'center_y': 0.55},
            18: {'center_x': 0.25, 'center_y': 0.40},
            28: {'center_x': 0.50, 'center_y': 0.32},
            29: {'center_x': 0.70, 'center_y': 0.25},
        },
        'shadowbound_sanctum': {
            9:  {'center_x': 0.30, 'center_y': 0.65},
            16: {'center_x': 0.55, 'center_y': 0.72},
            19: {'center_x': 0.70, 'center_y': 0.55},
            26: {'center_x': 0.25, 'center_y': 0.40},
            31: {'center_x': 0.50, 'center_y': 0.32},
            34: {'center_x': 0.70, 'center_y': 0.25},
        },
        'sapphire_coast': {
            13: {'center_x': 0.30, 'center_y': 0.65},
            21: {'center_x': 0.55, 'center_y': 0.72},
            22: {'center_x': 0.70, 'center_y': 0.55},
            25: {'center_x': 0.25, 'center_y': 0.40},
            27: {'center_x': 0.50, 'center_y': 0.32},
            30: {'center_x': 0.70, 'center_y': 0.25},
        },
        'verdant_choir': {
            23: {'center_x': 0.30, 'center_y': 0.65},
            24: {'center_x': 0.55, 'center_y': 0.72},
            33: {'center_x': 0.70, 'center_y': 0.55},
            35: {'center_x': 0.25, 'center_y': 0.40},
            37: {'center_x': 0.50, 'center_y': 0.32},
            40: {'center_x': 0.70, 'center_y': 0.25},
        },
        'ember_markets': {
            11: {'center_x': 0.30, 'center_y': 0.65},
            20: {'center_x': 0.55, 'center_y': 0.72},
            32: {'center_x': 0.70, 'center_y': 0.55},
            39: {'center_x': 0.25, 'center_y': 0.40},
            41: {'center_x': 0.50, 'center_y': 0.32},
            42: {'center_x': 0.70, 'center_y': 0.25},
        },
    },

    'detail_popup': {
        'size_hint':    (0.6, 0.78),
        'bg_rgba':      (0.08, 0.06, 0.14, 0.96),
        'title_padding': 8,
    },
    'detail_popup_name': {
        'font_name':    game_assets.font_path('Neuton-Bold.ttf'),
        'font_size':    '44sp',
        'color':        (0.20, 0.08, 0.28, 1.0),
        'halign':       'center',
        'size_hint_y':  0.10,
    },
    'detail_popup_difficulty': {
        'font_name':    game_assets.font_path('Neuton-Regular.ttf'),
        'font_size':    '30sp',
        'size_hint_y':  0.05,
        'halign':       'center',
        'color':        (0.18, 0.18, 0.22, 1.0),
    },
    'detail_popup_description': {
        'font_name':    game_assets.font_path('Neuton-Regular.ttf'),
        'font_size':    '26sp',
        'color':        (0.15, 0.15, 0.18, 1.0),
        'halign':       'center',
        'size_hint_y':  0.18,
    },
    'detail_popup_heroine_grid': {
        'cols':         4,
        'spacing':      6,
        'padding':      4,
        'size_hint_y':  0.42,
    },
    'detail_popup_heroine_card': {
        'font_name':    game_assets.font_path('Neuton-Regular.ttf'),
        'font_size':    '24sp',
        'text_color':   (0.12, 0.12, 0.16, 1.0),
    },
    'detail_popup_rewards': {
        'font_name':    game_assets.font_path('Neuton-Regular.ttf'),
        'font_size':    '22sp',
        'color':        (0.15, 0.15, 0.20, 1.0),
        'size_hint_y':  0.09,
        'halign':       'center',
    },
    'detail_popup_button_row': {
        'size_hint_y':  0.10,
        'spacing':      12,
        'padding':      8,
    },
    'detail_popup_button': {
        'font_name':    game_assets.font_path('Neuton-Bold.ttf'),
        'font_size':    '34sp',
        'play_enabled_bg':   (0.35, 0.25, 0.50, 1.0),
        'play_enabled_text': (1.0, 0.95, 0.85, 1.0),
        'play_disabled_bg':  (0.30, 0.30, 0.40, 1.0),
        'play_disabled_text':(0.60, 0.60, 0.70, 1.0),
        'back_bg':           (0.40, 0.30, 0.30, 1.0),
        'back_text':         (1.0, 0.95, 0.85, 1.0),
    },
}
