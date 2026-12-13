import game_assets
"""QUESTS_SCREEN_LAYOUT — quests screen layout configuration."""

QUESTS_SCREEN_LAYOUT = {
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
    'currency_bar_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.87},
        'size_hint':    (0.85, 0.06),
    },
    'filter_bar_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.80},
        'size_hint':    (0.92, 0.06),
    },
    'quest_list_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.73},
        'size_hint':    (0.95, 0.56),
    },
    'back_button_area': {
        'pos_hint':     {'center_x': 0.5, 'bottom': 0.04},
        'size_hint':    (0.35, 0.09),
    },

    # Title label
    'title': {
        'text': 'Quests',
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': 150,
        'color': (0.85, 0.78, 0.65, 1.0),
    },

    # Currency label
    'currency_label': {
        'font_size': 42,
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'color': (1.0, 0.95, 0.80, 1.0),
    },

    # Section header (— Today's Daily Quests —  /  — Achievement Quests —)
    'section_header': {
        'font_size': 36,
        'height': 52,
        'color': (0.549, 0.157, 0.784, 1.0), #Darker
    },

    # Filter toggle buttons (All / In-Progress / Completed)
    'filter_button': {
        'font_size': 32,
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'spacing': 8,
        'size_hint_x': 0.23,
        'bg_active': (0.38, 0.28, 0.55, 0.90),
        'bg_inactive': (0.20, 0.17, 0.28, 0.70),
        'text_active': (1.0, 0.95, 0.80, 1.0),
        'text_inactive': (0.55, 0.52, 0.60, 1.0),
    },

    # Quest card row
    'quest_row': {
        'height': 120,
        'spacing': 6,
        'padding': [10, 6],
        'card_bg_color': (0.20, 0.17, 0.28, 0.70),
    },

    # Quest info text
    'quest_info': {
        'font_size': 26,
        'size_hint_x': 0.72,
        'color': (0.78, 0.90, 1.00, 1.0),
    },

    # Progress bar (same canvas-based approach as main menu)
    'progress_bar': {
        'height': 14,
        'size_hint_x': 0.55,
        'fill_color': (0.549, 0.157, 0.784, 1.0),
        'bg_color': (0.12, 0.10, 0.18, 0.80),
    },

    # Progress text (e.g. "3/5")
    'progress_text': {
        'font_size': 22,
        'color': (0.75, 0.70, 0.80, 1.0),
    },

    # Quest grid
    'quest_grid': {
        'cols': 1,
        'spacing': 8,
        'padding': [6, 6],
    },

    # Status/Claim button area
    'quest_action_label': {
        'font_size': 26,
        'color_completed': (0.25, 0.85, 0.35, 1.0),
        'color_in_progress': (0.55, 0.52, 0.60, 1.0),
    },

    # Claim button
    'claim_button': {
        'font_size': 28,
        'bg_color': (0.28, 0.52, 0.28, 0.90),
        'text_color': (1.0, 1.0, 1.0, 1.0),
    },

    # Back button
    'back_button': {
        'font_size': 44,
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'bg_color': (0.20, 0.18, 0.28, 1.0),
        'text_color': (0.90, 0.85, 0.95, 1.0),
    },

    # Scroll view
    'scroll_view': {
        'bar_width': 10,
        'scroll_type': ['bars', 'content'],
        'do_scroll_x': False,
        'do_scroll_y': True,
    },
}
