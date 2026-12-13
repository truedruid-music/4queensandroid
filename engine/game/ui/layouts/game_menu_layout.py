import game_assets
# game_menu_layout.py — layout config for the in-game menu (GameMenu screen)
# Consumed by: game_menu.py

GAME_MENU_LAYOUT = {
    'background': {
        'source':       game_assets.card_art_path('banners/Logo3.png'),
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.5},
        'size_hint':    (1.0, 1.0),
        'allow_stretch': True,
        'keep_ratio':   False,
    },
    'title_logo': {
        'source':       game_assets.card_art_path('banners/Logo3.png'),
        'pos_hint':     {'center_x': 0.5, 'top': 0.94},
        'size_hint':    (0.65, 0.14),
        'allow_stretch': True,
        'keep_ratio':   True,
    },
    'subtitle': {
        'text':         'MENU',
        'font_size':    24,
        'pos_hint':     {'center_x': 0.5, 'top': 0.84},
        'size_hint':    (0.4, 0.06),
        'color':        (0.9, 0.85, 0.55, 1),
        'halign':       'center',
    },
    'button_area': {
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.52},
        'size_hint':    (0.65, 0.60),
        'spacing':      10,
    },
    'back_button_area': {
        'pos_hint':     {'center_x': 0.5, 'bottom': 0.04},
        'size_hint':    (0.4, 0.1),
    },
}
