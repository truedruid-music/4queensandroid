import game_assets
# progress_unlockables_layout.py — layout config for the Progress & Unlockables hub screen
# Consumed by: progress_unlockables_screen.py

PROGRESS_UNLOCKABLES_LAYOUT = {
    'background': {
        'source':       game_assets.bg_art_path('loading_screen_bg.png'),
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.5},
        'size_hint':    (1.0, 1.0),
        'allow_stretch': True,
        'keep_ratio':   False,
    },
    'title_logo': {
        'source':       game_assets.card_art_path('banners/SPLogo1.png'),
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.74},
        'size_hint':    (0.78, 0.42),
        'allow_stretch': True,
        'keep_ratio':   True,
    },
    'button_area': {
        'pos_hint':     {'center_x': 0.5, 'y': 0.05},
        'size_hint':    (0.65, 0.55),
        'spacing':      35,
    },
    'back_button_area': {
        'pos_hint':     {'center_x': 0.5, 'bottom': 0.04},
        'size_hint':    (0.35, 0.09),
    },
}
