import game_assets
# multiplayer_menu_layout.py — layout config for the multiplayer queue screen
# Consumed by: multiplayer_screen.py

MULTIPLAYER_MENU_LAYOUT = {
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
    'button_area': {
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.50},
        'size_hint':    (0.65, 0.60),
        'spacing':      10,
    },
    'back_button_area': {
        'pos_hint':     {'center_x': 0.5, 'bottom': 0.04},
        'size_hint':    (0.35, 0.09),
    },
}
