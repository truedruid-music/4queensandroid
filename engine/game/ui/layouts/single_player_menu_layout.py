import game_assets
# single_player_menu_layout.py — layout config for the single player hub screen
# Consumed by: single_player_menu.py
# Referenced by: PROGRESS_UNLOCKABLES_LAYOUT, CARD_COLLECTION_LAYOUT, STORE_SCREEN_LAYOUT,
#   DECK_BUILDER_LAYOUT, FIND_OPPONENT_SCREEN_LAYOUT, LOCAL_SKIRMISH_SETUP_LAYOUT,
#   QUESTS_SCREEN_LAYOUT, DRAFT_SCREEN_LAYOUT, MATCH_RESULT_SCREEN_LAYOUT,
#   TUTORIAL_GATE_LAYOUT (all referencing background source)

SINGLE_PLAYER_MENU_LAYOUT = {
    'heroine_icon': {
        'source':       '',
        'pos_hint':     {'right': 0.98, 'top': 0.98},
        'size_hint':    (0.12, 0.10),
        'allow_stretch': True,
        'keep_ratio':   True,
    },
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
        'size_hint':    (0.55, 0.55),
        'padding':      5,
        'spacing':      35,
    },
    'back_button_area': {
        'pos_hint':     {'center_x': 0.5, 'bottom': 0.04},
        'size_hint':    (0.35, 0.09),
    },
}
