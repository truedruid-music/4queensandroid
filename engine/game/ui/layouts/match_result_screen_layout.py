import game_assets
"""MATCH_RESULT_SCREEN_LAYOUT — match result screen layout configuration."""

MATCH_RESULT_SCREEN_LAYOUT = {
    'background': {
        'source':       game_assets.bg_art_path('loading_screen_bg.png'),
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.5},
        'size_hint':    (1.0, 1.0),
        'allow_stretch': True,
        'keep_ratio':   False,
    },

    # Background color for the screen (fallback behind image)
    'bg_rgba': (0.05, 0.04, 0.08, 1.0),

    # Background image source
    'bg_source': game_assets.bg_art_path('loading_screen_bg2.png'),

    # Panel layout config
    'panel_spacer_x': 0.10,
    'panel_spacing': 0,
    'panel_padding': [20, 60, 20, 30],  # [left, top, right, bottom] - Kivy order

    # Banner image (victory/loss) at top of panel
    'banner_height': 480,
    'banner_win_source': game_assets.card_art_path('banners/YouWin.png'),
    'banner_loss_source': game_assets.card_art_path('banners/NiceTry.png'),

    # Title (victory/defeat label)
    'title_font_size': 144,
    'title_height': 200,
    'title_color_victory': (0.55, 0.35, 0.05, 1.0),   # dark gold
    'title_color_defeat': (0.25, 0.20, 0.30, 1.0),   # dark gray

    # Divider line
    'divider_font_size': 42,
    'divider_height': 56,
    'divider_color': (0.25, 0.20, 0.30, 1.0),

    # Heroines played stat
    'heroines_label_font_size': 26,
    'heroines_label_color': (0.85, 0.85, 0.90, 1.0),
    'heroines_label_height': 48,

    # Currency earned stat
    'currency_label_font_size': 32,
    'currency_label_color': (1.0, 0.95, 0.85, 1.0),
    'currency_label_height': 56,

    # Stats labels
    'stat_font_size': 46,
    'stat_color': (0.12, 0.08, 0.15, 1.0),
    'stat_height': 68,

    # Section header (e.g., "Currency Breakdown")
    'section_header_font_size': 44,
    'section_header_color': (0.45, 0.25, 0.05, 1.0),
    'section_header_height': 62,

    # Row layout for stats
    'row_height': 75,
    'row_spacing': 10,
    'row_label_font_size': 44,
    'row_label_color': (0.12, 0.08, 0.15, 1.0),
    'row_left_size_hint_x': 0.6,
    'row_right_size_hint_x': 0.4,
    'row_value_color': (0.15, 0.10, 0.20, 1.0),

    # Total row (currency summary)
    'total_font_size': 50,
    'total_height': 80,
    'total_color': (0.45, 0.25, 0.05, 1.0),

    # Continue button config (fallback for continue_button_height already added)
    'btn_font_size': 46,
    'btn_bg_color': (0.35, 0.25, 0.15, 1.0),
    'btn_text_color': (0.95, 0.90, 0.80, 1.0),
    'btn_height': 85,

    # Continue button
    'continue_button_text': 'Continue',
    'continue_button_font_name': game_assets.font_path('Neuton-Bold.ttf'),
    'continue_button_font_size': 26,
    'continue_button_bg_color': (0.25, 0.20, 0.35, 1.0),
    'continue_button_text_color': (1.0, 0.95, 0.85, 1.0),
    'continue_button_height': 65,

    'title_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.92},
        'size_hint':    (0.8, 0.08),
    },
    'result_message_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.82},
        'size_hint':    (0.8, 0.08),
    },
    'reward_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.72},
        'size_hint':    (0.8, 0.08),
    },
    'stats_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.62},
        'size_hint':    (0.9, 0.32),
    },
    'continue_button_area': {
        'pos_hint':     {'center_x': 0.5, 'bottom': 0.06},
        'size_hint':    (0.45, 0.10),
    },

    # ── Match Stats section (shown when match_data is provided) ──
    'match_stats_font_size': 30,
    'match_stats_color': (0.20, 0.18, 0.25, 1),
    'match_stats_row_height': 38,
}
