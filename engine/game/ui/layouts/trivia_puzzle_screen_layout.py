# trivia_puzzle_screen_layout.py — layout config for the Trivia Puzzle screen
# Consumed by: trivia_puzzle_screen.py, layout_config.py

import game_assets
TRIVIA_PUZZLE_LAYOUT = {
    'background': {
        'source': game_assets.bg_art_path('loading_screen_bg.png'),
        'pos_hint': {'center_x': 0.5, 'center_y': 0.5},
        'size_hint': (1.0, 1.0),
        'allow_stretch': True,
        'keep_ratio': False,
    },
    'question_area': {
        'pos_hint': {'center_x': 0.5, 'top': 0.96},
        'size_hint': (0.9, 0.10),
    },
    'question_label': {
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': '60sp',
        'color': (0.25, 0.18, 0.35, 0.80),
        'halign': 'center',
    },
    'hint_area': {
        'pos_hint': {'center_x': 0.5, 'top': 0.85},
        'size_hint': (0.9, 0.08),
    },
    'hint_label': {
        'font_name': game_assets.font_path('Neuton-Italic.ttf'),
        'font_size': '50sp',
        'color': (0.25, 0.40, 0.75, 1.0),  # royal blue
        'halign': 'center',
    },
    'timer_area': {
        'pos_hint': {'center_x': 0.5, 'top': 0.76},
        'size_hint': (0.4, 0.05),
    },
    'timer_label': {
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': '30sp',
        'color_normal': (0.25, 0.18, 0.35, 0.80),
        'color_warning': (1.0, 0.68, 0.22, 1),
        'color_critical': (1.0, 0.3, 0.3, 1.0),
    },
    'answer_area': {
        'pos_hint': {'center_x': 0.5, 'top': 0.70},
        'size_hint': (0.8, 0.15),
    },
    'text_input': {
        'font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'font_size': '32sp',
        'foreground_color': (1.0, 0.68, 0.22, 1),
        'cursor_color': (1.0, 0.68, 0.22, 1),
        'halign': 'center',
        'multiline': False,
        'background_normal': '',
        'background_active': '',
    },
    'mc_button': {
        'font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'font_size': '26sp',
        'bg_color': (0.25, 0.18, 0.35, 0.90),
        'text_color': (0.95, 0.90, 0.65, 1.0),
        'size_hint_y': 0.18,
        'spacing': 8,
    },
    'letter_button': {
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': '45sp',
        'bg_color_unused': (0.20, 0.15, 0.30, 0.85),
        'bg_color_used': (0.10, 0.10, 0.15, 0.40),
        'text_color': (0.95, 0.90, 0.65, 1.0),
        'row_size_hint_y': 0.28,
    },
    'hangman_display': {
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': '48sp',
        'color': (0.70, 0.60, 0.35, 1.0),
    },
    'hangman': {
        'answer_area': {
            'pos_hint': {'center_x': 0.5, 'top': 0.48},
            'size_hint': (0.8, 0.40),
        },
        'checklist_area': {
            'pos_hint': {'center_x': 0.5, 'top': 0.75},
            'size_hint': (0.95, 0.25),
        },
        'keyboard_layout': ['QWERTYUIOP', 'ASDFGHJKL', 'ZXCVBNM'],
        'spacing': 5,
        'row_spacing': 4,
        'display_size_hint_y': 0.24,
        'grid_size_hint_y': 0.68,
        'input_size_hint_y': 0.08,
    },
    'checklist_area': {
        'pos_hint': {'center_x': 0.5, 'top': 0.50},
        'size_hint': (0.95, 0.56),
    },
    'checklist_header': {
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': '48sp',
        'color': (0.25, 0.18, 0.35, 0.80),
    },
    'checklist_item': {
        'font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'font_size': '20sp',
        'color_correct': (0.25, 0.85, 0.35, 1.0),
        'color_empty': (0.40, 0.38, 0.42, 1.0),
        'height': 32,
    },
    'back_button_area': {
        'pos_hint': {'center_x': 0.5, 'bottom': 0.04},
        'size_hint': (0.20, 0.06),
    },
    'completion_popup': {
        'size_hint': (0.6, 0.4),
        'title_font_size': '36sp',
        'detail_font_size': '24sp',
        'button_font_size': '22sp',
    },
    'art_quiz': {
        'answer_area': {
            'pos_hint': {'center_x': 0.5, 'top': 1},
            'size_hint': (0.8, 0.8),
        },
        'image': {
            'pos_hint': {'center_x': 0.5, 'top': 0.70},
            'size_hint': (0.95, 0.35),
        },
        'timer': {
            'font_name': game_assets.font_path('Neuton-Bold.ttf'),
            'font_size': '48sp',
            'color': (0.25, 0.18, 0.35, 0.80),
            'pos_hint': {'center_x': 0.5, 'top': 0.25},
            'size_hint': (0.4, 0.10),
        },
        'text_input': {
            'pos_hint': {'center_x': 0.5, 'top': -0.05},
            'size_hint': (0.8, 0.10),
        },
    },
    'mana_palette': {
        'slot_size_hint_y': 1,
        'answer_area': {
            'pos_hint': {'center_x': 0.5, 'top': 0.65},
            'size_hint': (0.9, 0.40),
        },
        'slot': {
            'icon_size': (60, 60),
            'counter_font_name': game_assets.font_path('Neuton-Bold.ttf'),
            'counter_font_size': '18sp',
            'counter_color': (0.95, 0.90, 0.65, 1.0),
            'minus_bg': (0.6, 0.2, 0.2, 0.85),
            'plus_bg': (0.2, 0.6, 0.2, 0.85),
            'btn_color': (1, 1, 1, 1),
        },
        'total_display': {
            'font_name': game_assets.font_path('Neuton-Bold.ttf'),
            'font_size': '28sp',
            'color': (0.95, 0.90, 0.55, 1.0),
            'size_hint': (0.5, 0.10),
            'pos_hint': {'center_x': 0.5, 'center_y': 0.15},
            'mini_icon_size': (24, 24),
            'item_width': 80,
            'label_width': 54,
        },
        'ok_button': {
            'font_name': game_assets.font_path('Neuton-Bold.ttf'),
            'font_size': '26sp',
            'bg_color': (0.25, 0.55, 0.30, 1.0),
            'text_color': (1, 1, 1, 1),
            'size_hint': (0.3, 0.12),
            'pos_hint': {'center_x': 0.5, 'center_y': 0.05},
        },
        'timer': {
            'font_name': game_assets.font_path('Neuton-Bold.ttf'),
            'font_size': '36sp',
            'color': (0.25, 0.18, 0.35, 0.80),
            'size_hint': (0.4, 0.06),
            'pos_hint': {'center_x': 0.5, 'top': 0.95},
        },
    },
    'wrong_flash_color': (1.0, 0.3, 0.3, 1.0),
    'wrong_flash_duration': 0.5,
    'already_guessed_flash_color': (1.0, 0.9, 0.3, 1.0),
    'already_guessed_flash_duration': 0.5,
}
