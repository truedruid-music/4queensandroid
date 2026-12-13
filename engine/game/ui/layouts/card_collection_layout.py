# card_collection_layout.py — layout config for the Card Collection screen
# Consumed by: card_collection_screen.py

import game_assets
CARD_COLLECTION_LAYOUT = {
    'background': {
        'source':       game_assets.bg_art_path('loading_screen_bg.png'),
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.5},
        'size_hint':    (1.0, 1.0),
        'allow_stretch': True,
        'keep_ratio':   False,
    },
    'title_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.96},
        'size_hint':    (0.8, 0.06),
    },
    'summary_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.88},
        'size_hint':    (0.95, 0.06),
    },
    'filter_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.82},
        'size_hint':    (0.95, 0.06),
    },
    'grid_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.726},   # moved down 35px more (was 0.796)
        'size_hint':    (0.95, 0.65),
    },
    'back_button_area': {
        'pos_hint':     {'center_x': 0.5, 'bottom': 0.04},
        'size_hint':    (0.35, 0.09),
    },

    # Title label
    'title': {
        'text': 'Card Collection - Set 1',
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': 43,
        'color': (0.68, 0.85, 0.92, 1.0),
    },

    # Summary label
    'summary': {
        'font_size': 33,
        'color': (0.75, 0.75, 0.75, 1.0),
    },

    # Filter buttons
    'filter_button': {
        'font_size': 29,
        'size_hint': (0.30, 1.0),
        'bg_color': (0.30, 0.30, 0.50, 0.80),
        'text_color': (1.0, 1.0, 1.0, 1.0),
    },

    # Grid layout
    'grid': {
        'cols': 5,
        'spacing': 12,
        'padding': 14,
    },

    # Each card cell
    'cell': {
        'img_height': 880,
        'name_height': 60,
    },

    # Count badge overlay
    'badge': {
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': 48,
        'height': 60,
        'size_hint_x': 0.35,
    },

    # Card name label
    'card_name': {
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': 36,
        'text_size': (200, None),
    },

    # No-results placeholder
    'no_results': {
        'font_size': 33,
        'color': (0.70, 0.70, 0.70, 1.0),
        'height': 70,
    },

    # Scroll view
    'scroll_view': {
        'bar_width': 10,
        'scroll_type': ['bars', 'content'],
        'do_scroll_x': False,
        'do_scroll_y': True,
    },
}
