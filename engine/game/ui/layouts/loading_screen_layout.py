import game_assets
# loading_screen_layout.py — layout config for the startup loading screen
# Consumed by: loading_screen.py (via UI_FONTS from layout_config, layout constants inline)

LOADING_SCREEN_LAYOUT = {
    'background': {
        'source':       game_assets.bg_art_path('loading_screen_bg.png'),
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.5},
        'size_hint':    (1.0, 1.0),
        'allow_stretch': True,
        'keep_ratio':   False,
    },
    'title_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.92},
        'size_hint':    (0.7, 0.07),
    },
    'progress_bar_area': {
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.50},
        'size_hint':    (0.7, 0.08),
    },
    'status_label_area': {
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.40},
        'size_hint':    (0.8, 0.06),
    },
}
