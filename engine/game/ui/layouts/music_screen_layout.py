import game_assets
"""MUSIC_SCREEN_LAYOUT — background music screen layout configuration."""

from game.ui.layouts.shared_layouts import COSMETIC_SUBSCREEN_LAYOUT

MUSIC_SCREEN_LAYOUT = {
    # --- Shared structural areas ---
    'background': {
        'source':       COSMETIC_SUBSCREEN_LAYOUT['background']['source'],
        'pos_hint':     COSMETIC_SUBSCREEN_LAYOUT['background']['pos_hint'],
        'size_hint':    COSMETIC_SUBSCREEN_LAYOUT['background']['size_hint'],
        'allow_stretch': True,
        'keep_ratio':   False,
    },
    'title_area': {
        'pos_hint':     COSMETIC_SUBSCREEN_LAYOUT['title_area']['pos_hint'],
        'size_hint':    COSMETIC_SUBSCREEN_LAYOUT['title_area']['size_hint'],
    },
    'back_button_area': {
        'pos_hint':     COSMETIC_SUBSCREEN_LAYOUT['back_button_area']['pos_hint'],
        'size_hint':    COSMETIC_SUBSCREEN_LAYOUT['back_button_area']['size_hint'],
    },

    # --- Title ---
    'title': {
        'text': 'Background Music',
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': 130,
        'color': (0.68, 0.85, 0.92, 1.0),
    },

    # --- Now Playing section (fixed area below title) ---
    'now_playing_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.82},
        'size_hint':    (0.95, 0.10),
    },
    'now_playing_label': {
        'font_size': 32,
        'color': (0.82, 0.68, 0.35, 1.0),
        'size_hint_x': 0.40,
    },
    'now_playing_controls': {
        'spacing': 8,
        'padding': 6,
        'size_hint_x': 0.60,
    },
    'play_pause_button': {
        'font_size': 28,
        'size_hint_x': 0.16,
        'bg_color_play': (0.22, 0.52, 0.25, 0.85),
        'bg_color_pause': (0.55, 0.45, 0.15, 0.85),
        'text_color': (1.0, 1.0, 1.0, 1.0),
    },
    'next_button': {
        'font_size': 28,
        'size_hint_x': 0.16,
        'bg_color': (0.22, 0.42, 0.62, 0.85),
        'text_color': (1.0, 1.0, 1.0, 1.0),
    },
    'volume_slider': {
        'min': 0,
        'max': 1,
        'step': 0.01,
        'size_hint_x': 0.35,
    },
    'volume_label': {
        'font_size': 24,
        'color': (0.7, 0.7, 0.75, 1.0),
        'size_hint_x': 0.10,
    },

    # --- Track list area (below now-playing) ---
    'content_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.68},
        'size_hint':    (0.95, 0.56),
    },

    # Each track row (horizontal bar)
    'track_row': {
        'height': 72,
        'padding': 10,
        'spacing': 10,
    },
    'track_name': {
        'font_size': 32,
        'color_owned': (0.88, 0.82, 0.72, 1.0),
        'color_locked': (0.45, 0.42, 0.50, 0.70),
        'size_hint_x': 0.42,
    },
    'track_status': {
        'font_size': 24,
        'color_default': (0.35, 0.65, 0.88, 1.0),
        'color_purchased': (0.25, 0.72, 0.35, 1.0),
        'color_locked': (0.42, 0.40, 0.48, 0.85),
        'size_hint_x': 0.14,
    },
    'toggle_switch': {
        'size_hint_x': 0.08,
    },
    'action_button': {
        'font_size': 24,
        'size_hint_x': 0.12,
        'bg_color': (0.22, 0.52, 0.25, 0.85),
        'text_color': (1.0, 1.0, 1.0, 1.0),
    },
    'purchase_button': {
        'font_size': 22,
        'size_hint_x': 0.14,
        'bg_color': (0.22, 0.52, 0.65, 0.85),
        'bg_color_disabled': (0.30, 0.28, 0.35, 0.60),
        'text_color': (1.0, 1.0, 1.0, 1.0),
        'text_color_disabled': (0.45, 0.42, 0.50, 0.70),
    },

    # --- Confirmation popup ---
    'confirmation_popup': {
        'size_hint': (0.35, 0.30),
        'title': 'Purchase Track',
        'button_spacing': 10,
        'padding': 15,
        'spacing': 10,
        'text_font_size': '22sp',
        'text_color': (0.95, 0.93, 0.88, 1.0),
        'confirm_bg': (0.22, 0.52, 0.25, 0.85),
        'cancel_bg': (0.55, 0.30, 0.30, 0.85),
    },

    # --- Toast notification ---
    'toast': {
        'font_size': '22sp',
        'bg_color': (0.15, 0.12, 0.22, 0.92),
        'text_color': (0.68, 0.85, 0.92, 1.0),
        'duration': 2.0,
    },
}
