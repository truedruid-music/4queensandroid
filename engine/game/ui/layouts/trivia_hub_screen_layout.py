# trivia_hub_screen_layout.py — layout config for the Trivia Hub screen
# Consumed by: trivia_hub_screen.py, layout_config.py

import game_assets
TRIVIA_HUB_LAYOUT = {
    'background': {
        'source': game_assets.bg_art_path('loading_screen_bg.png'),
        'pos_hint': {'center_x': 0.5, 'center_y': 0.5},
        'size_hint': (1.0, 1.0),
        'allow_stretch': True,
        'keep_ratio': False,
    },
    'title': {
        'text': 'Trivia',
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': '150sp',
        'color': (0.25, 0.18, 0.35, 0.80),
        'size_hint': (0.6, 0.08),
        'pos_hint': {'center_x': 0.5, 'top': 0.95},
    },
    'game_list_area': {
        'pos_hint': {'center_x': 0.5, 'top': 0.85},
        'size_hint': (0.88, 0.73),
    },
    'back_button_area': {
        'pos_hint': {'center_x': 0.5, 'bottom': 0.04},
        'size_hint': (0.35, 0.07),
    },
    'game_card': {
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'title_font_size': '32sp',
        'desc_font_size': '24sp',
        'status_font_size': '22sp',
        'reward_font_size': '22sp',
        'bg_color': (0.20, 0.15, 0.30, 0.85),
        'title_color': (0.95, 0.90, 0.55, 1.0),
        'desc_color': (0.25, 0.40, 0.75, 1.0),  # royal blue
        'status_complete_color': (0.25, 0.85, 0.35, 1.0),
        'status_incomplete_color': (0.55, 0.50, 0.60, 1.0),
        'reward_color': (1.0, 0.95, 0.80, 1.0),
    },
    'category_row': {
        'font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'font_size': '18sp',
        'bg_color': (0.25, 0.18, 0.35, 0.80),
        'text_color': (0.95, 0.90, 0.65, 1.0),
    },
    'difficulty_row': {
        'font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'font_size': '18sp',
        'bg_color': (0.15, 0.25, 0.45, 0.85),
        'text_color': (0.85, 0.95, 1.0, 1.0),
    },
}
