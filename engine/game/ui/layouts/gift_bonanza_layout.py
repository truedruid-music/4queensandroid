# gift_bonanza_layout.py — layout config for GiftBonanzaScreen
# Consumed by: gift_bonanza_screen.py

GIFT_BONANZA_LAYOUT = {
    # Screen background — solid dark
    'background_color': (0.05, 0.03, 0.10, 1.0),

    # HUD bar at top of screen
    'hud': {
        'pos_hint': {'x': 0, 'top': 1.0},
        'size_hint': (1.0, 0.07),
        'bg_color': (0.08, 0.05, 0.16, 0.85),
        'spacing': 20,
        'padding': [16, 4],
    },

    # Timer label (top-left)
    'timer': {
        'font_name_key': 'Neuton-Bold.ttf',
        'font_size': '28sp',
        'color': (1.0, 1.0, 1.0, 0.9),
        'color_warning': (1.0, 0.25, 0.25, 0.9),
        'warning_at': 10.0,
    },

    # Score label (top-right)
    'score': {
        'font_name_key': 'Neuton-Bold.ttf',
        'font_size': '28sp',
        'color': (1.0, 0.85, 0.2, 0.9),
    },

    # Play area (where gifts appear)
    'play_area': {
        'pos_hint': {'x': 0, 'y': 0},
        'size_hint': (1.0, 0.93),
    },

    # Arrival modal (choose free vs paid)
    'arrival_modal': {
        'size_hint': (0.5, 0.35),
        'title_font_size': '22sp',
        'body_font_size': '14sp',
        'button_font_size': '16sp',
        'button_height': 44,
        'bg_color': (0.08, 0.06, 0.16, 0.97),
        'spacing': 8,
        'padding': 14,
    },

    # Tutorial overlay
    'tutorial_overlay': {
        'bg_color': (0.0, 0.0, 0.0, 0.7),
        'title_font_size': '28sp',
        'subtitle_font_size': '40sp',
        'title_color': (1.0, 1.0, 1.0, 0.95),
        'subtitle_color': (1.0, 0.85, 0.2, 0.95),
    },

    # Results modal
    'results_modal': {
        'size_hint': (0.5, 0.45),
        'title_font_size': '22sp',
        'body_font_size': '15sp',
        'button_font_size': '16sp',
        'button_height': 44,
        'bg_color': (0.08, 0.06, 0.16, 0.97),
        'spacing': 8,
        'padding': 14,
        'score_font_size': '24sp',
        'tier_font_size': '18sp',
        'reward_font_size': '14sp',
    },
}
