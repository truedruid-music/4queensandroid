# local_skirmish_setup_layout.py — layout config for LocalSkirmishSetupScreen
# Consumed by: local_skirmish_setup.py

import game_assets
LOCAL_SKIRMISH_SETUP_LAYOUT = {
    'root': {
        'padding': 15,
        'spacing': 10,
        'bg_rgba': (0.08, 0.05, 0.14, 1.0),
    },
    'background': {
        'source':       game_assets.bg_art_path('loading_screen_bg.png'),
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.5},
        'size_hint':    (1.0, 1.0),
        'allow_stretch': True,
        'keep_ratio':   False,
    },
    'header': {
        'text': 'LOCAL SKIRMISH',
        'size_hint_y': 0.14,
        'font_name': game_assets.font_path('Neuton-SC-Bold.ttf'),
        'font_size': 150,
        'bold': True,
        'color': (0.90, 0.82, 0.98, 1.0),
    },
    'title': {
        'text': 'Setup Screen - Choose the Decks',
        'size_hint_y': 0.08,
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': 60,
        'bold': True,
        'color': (1.0, 0.847, 0.760, 1.0),
    },
    'deck_panels': {
        'spacing': 20,
    },
    'deck_panel': {
        'spacing': 8,
        'padding': 10,
    },
    'deck_panel_header': {
        'size_hint_y': 0.16,
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': 48,
        'bold': True,
        'color': (0.804, 0.922, 1.0, 1.0),
    },
    'deck_selection_label': {
        'size_hint_y': 0.20,
        'font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'font_size': 40,
        'color': (0.980, 0.667, 1.0, 1),
    },
    'unselected_label_color': (0.65, 0.63, 0.70, 1.0),
    'selected_label_color': (0.95, 0.92, 1.0, 1.0),
    'deck_button': {
        'size_hint_y': 0.45,
        'height': 55,
        'font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'font_size': 36,
        'bg_color': (0.22, 0.18, 0.38, 1.0),
        'text_color': (0.95, 0.92, 1.0, 1.0),
        'selected_bg_color': (0.35, 0.70, 0.50, 1.0),
    },
    'bottom_buttons': {
        'size_hint_y': 0.12,
        'spacing': 20,
    },
    'play_button': {
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': 52,
        'disabled_bg_color': (0.28, 0.24, 0.34, 1.0),
        'disabled_text_color': (0.50, 0.48, 0.55, 1.0),
        'enabled_bg_color': (0.38, 0.72, 0.50, 1.0),
        'enabled_text_color': (1.0, 1.0, 1.0, 1.0),
    },
    'back_button': {
        'font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'font_size': 50,
        'bg_color': (0.28, 0.22, 0.42, 1.0),
        'text_color': (0.90, 0.85, 0.95, 1.0),
    },
    'deck_scroll_view': {
        'bar_width': 10,
        'scroll_type': ['bars', 'content'],
        'do_scroll_x': False,
        'do_scroll_y': True,
    },
    'deck_grid': {
        'cols': 1,
        'spacing': 10,
        'section_header_height': 35,
        'deck_button_height': 55,
    },
    'title_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.95},
        'size_hint':    (0.8, 0.06),
    },
    'deck_select_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.83},
        'size_hint':    (0.85, 0.10),
    },
    'opponent_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.71},
        'size_hint':    (0.95, 0.50),
    },
    'start_button_area': {
        'pos_hint':     {'center_x': 0.5, 'bottom': 0.04},
        'size_hint':    (0.55, 0.09),
    },
    'back_button_area': {
        'pos_hint':     {'left': 0.02, 'bottom': 0.04},
        'size_hint':    (0.25, 0.08),
    },
}
