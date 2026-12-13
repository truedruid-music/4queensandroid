# inventory_screen_layout.py — layout config for InventoryScreen
# Consumed by: inventory_screen.py

import game_assets
INVENTORY_SCREEN_LAYOUT = {
    'background': {
        'source':       game_assets.bg_art_path('loading_screen_bg.png'),
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.5},
        'size_hint':    (1.0, 1.0),
        'allow_stretch': True,
        'keep_ratio':   False,
    },

    # Title
    'title': {
        'text': 'Inventory',
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': '120sp',
        'color': (0.85, 0.78, 0.65, 1.0),
    },
    'title_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.95},
        'size_hint':    (0.8, 0.07),
    },

    # Subtitle / item count
    'subtitle': {
        'font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'font_size': '22sp',
        'color': (0.75, 0.70, 0.80, 1.0),
    },
    'subtitle_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.88},
        'size_hint':    (0.8, 0.04),
    },

    # Grid area
    'grid_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.84},
        'size_hint':    (0.92, 0.68),
    },

    # Scroll view
    'scroll_view': {
        'bar_width': 10,
        'scroll_type': ['bars', 'content'],
        'do_scroll_x': False,
        'do_scroll_y': True,
    },

    # Item grid
    'grid': {
        'cols': 5,
        'spacing': 12,
        'padding': [8, 8],
    },

    # Individual item cell
    'cell': {
        'width': 140,
        'height': 160,
        'icon_size_hint': (1.0, 0.68),
        'name_height': 28,
        'count_badge_size': (30, 22),
        'bg_color': (0.20, 0.17, 0.28, 0.70),
    },

    # Item name label
    'item_name': {
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': '15sp',
        'color': (0.92, 0.88, 0.95, 1.0),
    },

    # Count badge
    'badge': {
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': '14sp',
        'color': (1.0, 0.95, 0.80, 1.0),
        'bg_color': (0.35, 0.15, 0.45, 0.90),
    },

    # Tier badge colors (border tint)
    'tier_colors': {
        1: (0.60, 0.60, 0.60, 1.0),   # grey
        2: (0.30, 0.60, 0.90, 1.0),   # blue
        3: (0.85, 0.55, 0.15, 1.0),   # gold
    },

    # Context menu popup
    'context_popup': {
        'size_hint': (0.35, 0.30),
        'title_font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'title_font_size': '22sp',
        'button_height': 44,
        'button_font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'button_font_size': '20sp',
        'spacing': 8,
        'padding': 12,
    },

    # Empty state
    'empty': {
        'font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'font_size': '28sp',
        'color': (0.55, 0.52, 0.60, 1.0),
    },

    # Back button
    'back_button_area': {
        'pos_hint':     {'center_x': 0.5, 'bottom': 0.04},
        'size_hint':    (0.35, 0.09),
    },
}
