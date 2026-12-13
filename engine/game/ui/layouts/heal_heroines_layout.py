# heal_heroines_layout.py — layout config for HealHeroinesScreen
# Consumed by: heal_heroines_screen.py

HEAL_HEROINES_LAYOUT = {
    # Screen background (semi-transparent overlay over BG image)
    'background_color': (0.04, 0.03, 0.10, 0.45),

    # HUD bar at top
    'hud': {
        'pos_hint': {'x': 0, 'top': 1.0},
        'size_hint': (1.0, 0.06),
        'bg_color': (0.06, 0.04, 0.14, 0.90),
        'spacing': 16,
        'padding': [12, 2],
    },

    'hud_label': {
        'font_name_key': 'Neuton-Bold.ttf',
        'font_size': '22sp',
        'color': (1.0, 1.0, 1.0, 0.9),
    },

    # Play area (between HUD and spell bar)
    'play_area': {
        'pos_hint': {'x': 0, 'y': 0.12},
        'size_hint': (1.0, 0.82),
    },

    # Spell bar at bottom
    'spell_bar': {
        'pos_hint': {'x': 0, 'y': 0},
        'size_hint': (1.0, 0.12),
        'bg_color': (0.06, 0.04, 0.14, 0.95),
        'spacing': 8,
        'padding': [16, 6],
    },

    'spell_button': {
        'width_pct': 0.15,
        'available_color': (0.22, 0.18, 0.32, 0.95),
        'cooldown_color': (0.15, 0.12, 0.18, 0.85),
        'locked_color': (0.10, 0.08, 0.12, 0.70),
        'selected_color': (0.35, 0.28, 0.50, 0.95),
        'targeting_color': (0.45, 0.35, 0.55, 1.0),
        'font_name': 'Neuton-Bold.ttf',
        'title_font_size': '14sp',
        'cd_font_size': '18sp',
        'hotkey_font_size': '20sp',
    },

    # Health bar
    'health_bar': {
        'width': 150,
        'height': 14,
        'green': (0.2, 0.85, 0.3, 1.0),
        'orange': (1.0, 0.65, 0.0, 1.0),
        'yellow': (1.0, 0.85, 0.2, 1.0),
        'red': (1.0, 0.15, 0.15, 1.0),
        'bg_color': (0.12, 0.10, 0.15, 0.85),
    },

    # Heroine selection modal
    'selection_modal': {
        'size_hint': (0.88, 0.85),
        'bg_color': (0.08, 0.06, 0.16, 0.97),
        'title_font_size': '28sp',
        'subtitle_font_size': '18sp',
        'button_font_size': '18sp',
        'button_height': 48,
        'cols': 5,
        'spacing': 6,
        'padding': [10, 6],
        'cell_height': 160,
    },

    # Tutorial overlay
    'tutorial_overlay': {
        'bg_color': (0.0, 0.0, 0.0, 0.75),
        'title_font_size': '30sp',
        'subtitle_font_size': '18sp',
        'countdown_font_size': '48sp',
        'title_color': (1.0, 1.0, 1.0, 0.95),
        'subtitle_color': (0.82, 0.78, 0.72, 0.9),
        'countdown_color': (1.0, 0.85, 0.2, 0.95),
    },

    # Arrival modal
    'arrival_modal': {
        'size_hint': (0.50, 0.35),
        'bg_color': (0.08, 0.06, 0.16, 0.97),
        'title_font_size': '22sp',
        'body_font_size': '14sp',
        'button_font_size': '16sp',
        'button_height': 44,
        'spacing': 8,
        'padding': 14,
    },

    # Results modal
    'results_modal': {
        'size_hint': (0.55, 0.65),
        'bg_color': (0.08, 0.06, 0.16, 0.97),
        'title_font_size': '26sp',
        'body_font_size': '16sp',
        'button_font_size': '16sp',
        'button_height': 44,
        'spacing': 8,
        'padding': 14,
    },
}
