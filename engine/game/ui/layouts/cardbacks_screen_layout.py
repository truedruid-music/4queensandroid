import game_assets
"""CARDBACKS_SCREEN_LAYOUT — cardbacks screen layout configuration."""

from game.ui.layouts.shared_layouts import COSMETIC_SUBSCREEN_LAYOUT

CARDBACKS_SCREEN_LAYOUT = {
    # Shared structural areas — use same pos/size as COSMETIC_SUBSCREEN_LAYOUT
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
    'content_area': {
        'pos_hint':     COSMETIC_SUBSCREEN_LAYOUT['content_area']['pos_hint'],
        'size_hint':    COSMETIC_SUBSCREEN_LAYOUT['content_area']['size_hint'],
    },
    'back_button_area': {
        'pos_hint':     COSMETIC_SUBSCREEN_LAYOUT['back_button_area']['pos_hint'],
        'size_hint':    COSMETIC_SUBSCREEN_LAYOUT['back_button_area']['size_hint'],
    },

    # Title label
    'title': {
        'text': 'Cardbacks',
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': 150,
        'color': (0.68, 0.85, 0.92, 1.0),
    },

    # Grid layout
    'grid': {
        'cols': 4,
        'spacing': 10,
        'padding': 10,
    },

    # Each cardback cell
    'cell': {
        'height': 420,
        'padding': 8,
        'spacing': 6,
    },

    # Cardback preview image
    'image': {
        'size_hint_y': 1,
    },

    # Placeholder text when art missing
    'placeholder': {
        'font_size': 16,
        'color': (0.35, 0.33, 0.40, 1.0),
    },

    # Cardback name label
    'name_label': {
        'font_size': 36,
        'color': (0.82, 0.68, 0.35, 1.0),
    },

    # Status label
    'status_label': {
        'font_size': 30,
        'color_equipped': (0.18, 0.75, 0.25, 1.0),
        'color_owned': (0.35, 0.65, 0.88, 1.0),
        'color_locked': (0.42, 0.40, 0.48, 1.0),
    },

    # Equip button
    'action_button': {
        'font_size': 32,
        'size_hint_y': 0.16,
        'bg_color': (0.22, 0.52, 0.25, 0.85),
        'text_color': (1.0, 1.0, 1.0, 1.0),
    },

    # Purchase button for locked store cardbacks
    'purchase_button': {
        'font_size': 28,
        'size_hint_y': 0.16,
        'bg_color': (0.22, 0.52, 0.65, 0.85),
        'bg_color_disabled': (0.30, 0.28, 0.35, 0.60),
        'text_color': (1.0, 1.0, 1.0, 1.0),
        'text_color_disabled': (0.45, 0.42, 0.50, 0.70),
    },

    # Confirmation popup for purchase
    'confirmation_popup': {
        'size_hint': (0.45, 0.55),
        'title': 'Confirm Purchase',
        'button_size_hint_y': 0.25,
        'button_spacing': 10,
        'padding': 15,
        'spacing': 10,
        'text_font_size': '24sp',
        'text_color': (0.95, 0.93, 0.88, 1.0),
        'confirm_bg': (0.22, 0.52, 0.25, 0.85),
        'cancel_bg': (0.55, 0.30, 0.30, 0.85),
    },

    # Toast notification config
    'toast': {
        'font_size': '22sp',
        'bg_color': (0.15, 0.12, 0.22, 0.92),
        'text_color': (0.68, 0.85, 0.92, 1.0),
        'duration': 2.0,
    },

    # Quest unlock description label
    'quest_description': {
        'font_size': '18sp',
        'color': (0.55, 0.52, 0.65, 1.0),
        'size_hint_y': 0.12,
    },
}
