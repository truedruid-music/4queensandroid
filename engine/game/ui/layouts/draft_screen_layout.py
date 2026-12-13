# draft_screen_layout.py — layout configs for DraftScreen
#   DRAFT_SCREEN_LAYOUT — background/title/pack/action areas
#   MIXER_PICK_LAYOUT  — card-picking sub-layout (root, title, info, choice_row, etc.)

import game_assets
DRAFT_SCREEN_LAYOUT = {
    'background': {
        'source':       game_assets.bg_art_path('loading_screen_bg.png'),
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.5},
        'size_hint':    (1.0, 1.0),
        'allow_stretch': True,
        'keep_ratio':   False,
    },
    'title_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.95},
        'size_hint':    (0.8, 0.06),
    },
    'draft_status_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.87},
        'size_hint':    (0.7, 0.05),
    },
    'pack_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.78},
        'size_hint':    (0.75, 0.50),
    },
    'draft_pool_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.26},
        'size_hint':    (0.95, 0.40),
    },
    'action_button_area': {
        'pos_hint':     {'center_x': 0.5, 'bottom': 0.04},
        'size_hint':    (0.45, 0.08),
    },
}

MIXER_PICK_LAYOUT = {
    "root": {
        "padding": 20,
        "spacing": 10,
    },
    "title": {
        "size_hint_y": 0.08,
        "font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "font_size": "38sp",
    },
    "info": {
        "size_hint_y": 0.06,
        "font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "font_size": "22sp",
    },
    "choice_row": {
        "size_hint_y": 0.70,
        "spacing": 8,
    },
    "choice_column": {
        "spacing": 6,
    },
    "card_image": {
        "size_hint_y": 0.65,
    },
    "choice_button": {
        "size_hint_y": 0.18,
        "background_color": (0.45, 0.55, 0.80, 1.0),
        "text_color": (1.0, 1.0, 1.0, 1.0),
        "font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "font_size": "16sp",
    },
    "skip_button": {
        "size_hint_y": 0.06,
        "font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "font_size": "22sp",
    },
}
