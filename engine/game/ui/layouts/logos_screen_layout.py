# logos_screen_layout.py — layout config for the Logos screen
# Consumed by: logos_screen.py
# References COSMETIC_SUBSCREEN_LAYOUT for shared structural areas

from game.ui.layouts.shared_layouts import COSMETIC_SUBSCREEN_LAYOUT
import game_assets


LOGOS_SCREEN_LAYOUT = {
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
        'text': 'Logos',
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': 150,
        'color': (0.68, 0.85, 0.92, 1.0),
    },

    # Grid layout (logos shown as a scrollable grid, not rows)
    'grid': {
        'cols': 2,
        'spacing': 10,
        'padding': 10,
    },

    # Each logo cell
    'cell': {
        'height': 320,
        'padding': 8,
        'spacing': 6,
    },

    # Logo preview image
    'image': {
        'size_hint_y': 1.0,
    },

    # Placeholder text when art missing
    'placeholder': {
        'font_size': 16,
        'color': (0.35, 0.33, 0.40, 1.0),
    },

    # Logo name label
    'name_label': {
        'font_size': 36,
        'color': (0.95, 0.88, 0.75, 1.0),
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
}
