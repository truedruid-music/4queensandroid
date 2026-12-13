# world_preview_layout.py — layout config for WorldPreviewScreen
# Consumed by: world_preview_screen.py
# All 7 region pos_hint values, preview paths, and styling live here.

import game_assets
WORLD_PREVIEW_LAYOUT = {
    'background': {
        'source':   game_assets.card_art_path('SP/Maps/WorldMap.png'),
        'fallback': game_assets.bg_art_path('loading_screen_bg.png'),
    },

    'back_button': {
        'pos_hint':     {'x': 0.02, 'top': 0.98},
        'size_hint':    (0.10, 0.06),
        'font_name':    game_assets.font_path('Neuton-Regular.ttf'),
        'font_size':    '40sp',
        'bg_color':     (0.30, 0.20, 0.40, 1.0),
        'text_color':   (0.95, 0.90, 0.65, 1.0),
    },

    'title': {
        'font_name':  game_assets.font_path('Neuton-Bold.ttf'),
        'font_size':  '70sp',
        'color':      (0.95, 0.90, 0.65, 1.0),
        'pos_hint':   {'center_x': 0.5, 'top': 0.96},
        'size_hint':  (0.5, 0.08),
        'halign':     'center',
    },

    'region': {
        'size_hint_x':      0.087,  # ~2/3 of 0.13 (~167px on 1080p)
        'font_name':        game_assets.font_path('Neuton-Bold.ttf'),
        'name_font_size':   '22sp',
        'name_color':       (1.0, 1.0, 1.0, 1.0),
        'progress_font_size': '18sp',
        'progress_color':   (0.85, 0.85, 0.90, 1.0),
        'border_width':     2,
        'border_color':     (0.95, 0.90, 0.65, 1.0),
        'locked_opacity':   0.45,
    },

    # All 7 regions — pos_hint, preview image, display name, theme color.
    'regions': {
        'whisperwood': {
            'display_name': 'Whisperwood',
            'theme_color':  (0.30, 0.70, 0.40, 1.0),
            'preview_path': game_assets.card_art_path('SP/Maps/Whisperwood_preview.png'),
            'pos_hint':     {'center_x': 0.25, 'center_y': 0.35}, #{'center_x': 0.25, 'center_y': 0.35}
        },
        'moonlit_archives': {
            'display_name': 'Moonlit\nArchives',
            'theme_color':  (0.35, 0.50, 0.90, 1.0),
            'preview_path': game_assets.card_art_path('SP/Maps/MoonlitArchives_preview.png'),
            'pos_hint':     {'center_x': 0.55, 'center_y': 0.72},
        },
        'radiant_courts': {
            'display_name': 'Radiant\nCourts',
            'theme_color':  (0.95, 0.82, 0.35, 1.0),
            'preview_path': game_assets.card_art_path('SP/Maps/RadiantCourts_preview.png'),
            'pos_hint':     {'center_x': 0.38, 'center_y': 0.52},
        },
        'shadowbound_sanctum': {
            'display_name': 'Shadowbound\nSanctum',
            'theme_color':  (0.45, 0.30, 0.65, 1.0),
            'preview_path': game_assets.card_art_path('SP/Maps/ShadowboundSanctum_preview.png'),
            'pos_hint':     {'center_x': 0.54, 'center_y': 0.12},
        },
        'sapphire_coast': {
            'display_name': 'Sapphire\nCoast',
            'theme_color':  (0.30, 0.75, 0.85, 1.0),
            'preview_path': game_assets.card_art_path('SP/Maps/SapphireCoast_preview.png'),
            'pos_hint':     {'center_x': 0.20, 'center_y': 0.65},
        },
        'verdant_choir': {
            'display_name': 'Verdant\nChoir',
            'theme_color':  (0.95, 0.55, 0.75, 1.0),
            'preview_path': game_assets.card_art_path('SP/Maps/VerdantChoir_preview.png'),
            'pos_hint':     {'center_x': 0.65, 'center_y': 0.35},
        },
        'ember_markets': {
            'display_name': 'Ember\nMarkets',
            'theme_color':  (0.95, 0.50, 0.30, 1.0),
            'preview_path': game_assets.card_art_path('SP/Maps/EmberMarkets_preview.png'),
            'pos_hint':     {'center_x': 0.52, 'center_y': 0.48},
        },
    },
}
