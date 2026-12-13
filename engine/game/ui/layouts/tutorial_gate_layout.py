# tutorial_gate_layout.py — layout config for the tutorial gate screen
# Consumed by: tutorial_gate_screen.py

import game_assets
TUTORIAL_GATE_LAYOUT = {
    'background': {
        'source':       game_assets.bg_art_path('loading_screen_bg.png'),
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.5},
        'size_hint':    (1.0, 1.0),
        'allow_stretch': True,
        'keep_ratio':   False,
    },

    'bg_rgba': (0.32, 0.22, 0.42, 1.0),  # dark lavender purple
    'root_padding': 15,
    'root_spacing': 12,

    'top_row': {
        'spacing': 15,
        'size_hint_y': 0.10,
    },

    'mode_label': {
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': 41,
        'color': (1.0, 0.95, 0.85, 1.0),
    },

    'main_menu_button': {
        'width': 200,
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': 33,
        'bg_color': (0.20, 0.18, 0.28, 1.0),
        'text_color': (0.90, 0.85, 0.95, 1.0),
    },

    'section_progress_label': {
        'size_hint_y': 0.06,
        'font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'font_size': 33,
        'color': (0.75, 0.75, 0.80, 1.0),
    },

    'section_title_label': {
        'size_hint_y': 0.10,
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': 43,
        'color': (1.0, 0.95, 0.85, 1.0),
    },

    'title_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.95},
        'size_hint':    (0.8, 0.06),
    },
    'subtitle_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.88},
        'size_hint':    (0.7, 0.05),
    },
    'tutorial_list_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.80},
        'size_hint':    (0.90, 0.60),
    },
    'back_button_area': {
        'pos_hint':     {'center_x': 0.5, 'bottom': 0.04},
        'size_hint':    (0.35, 0.09),
    },

    # Question/choices UI
    'slide_image': {
        'size_hint_y': 0.30,
        'allow_stretch': True,
        'keep_ratio': True,
    },

    'question_progress_label': {
        'size_hint_y': 0.05,
        'font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'font_size': 31,
        'color': (0.65, 0.65, 0.70, 1.0),
    },

    'body_label': {
        'size_hint_y': 0.12,
        'font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'font_size': 35,
        'color': (0.90, 0.90, 0.95, 1.0),
    },

    'choices': {
        'spacing': 10,
        'size_hint_y': 0.22,
        'button_count': 4,
        'button_font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'button_font_size': 33,
        'button_height': 65,
        'button_spacing': 10,
        'button_bg_color': (0.20, 0.18, 0.30, 1.0),
        'button_text_color': (0.90, 0.85, 0.95, 1.0),
        'button_selected_bg_color': (0.35, 0.30, 0.50, 1.0),
        'button_selected_text_color': (1.0, 0.95, 0.85, 1.0),
    },

    'feedback_label': {
        'size_hint_y': 0.05,
        'font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'font_size': 33,
        'color': (0.85, 0.85, 0.90, 1.0),
    },

    'nav': {
        'spacing': 10,
        'size_hint_y': 0.12,
        'button_bg_color': (0.20, 0.18, 0.28, 1.0),
        'button_text_color': (0.90, 0.85, 0.95, 1.0),
        'button_font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'button_font_size': 35,
        'button_spacing': 20,
        'back_btn_text': 'Back',
        'next_btn_text': 'Next',
    },
}
