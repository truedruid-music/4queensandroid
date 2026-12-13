# messages_screen_layout.py — layout config for the Messages (emoji) screen
# Consumed by: messages_screen.py
# References COSMETIC_SUBSCREEN_LAYOUT for shared structural areas

from game.ui.layouts.shared_layouts import COSMETIC_SUBSCREEN_LAYOUT
import game_assets


MESSAGES_SCREEN_LAYOUT = {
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
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.45},
        'size_hint':    (0.88, 0.62),
    },
    'back_button_area': {
        'pos_hint':     COSMETIC_SUBSCREEN_LAYOUT['back_button_area']['pos_hint'],
        'size_hint':    COSMETIC_SUBSCREEN_LAYOUT['back_button_area']['size_hint'],
    },

    # Title label (shows "Chat Messages  (0/4 equipped)")
    'title': {
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': 100,
        'color': (0.68, 0.85, 0.92, 1.0),
    },

    # Equipped slots bar
    'equip_bar': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.86},
        'size_hint':    (0.7, 0.07),
        'spacing':      10,
        'padding':      5,
        'font_size':    24,
        'filled_color': (0.8, 0.9, 1, 1),
        'empty_color':  (0.45, 0.42, 0.50, 1.0),
    },

    # Emoji grid
    'grid': {
        'cols':      4,
        'spacing':   14,
        'padding':   10,
    },

    # Each emoji cell
    'cell': {
        'height':  170,
        'padding': 6,
        'spacing': 4,
    },

    # Emoji image preview
    'image': {
        'size_hint_y': 0.55,
    },

    # Emoji name label
    'name_label': {
        'font_size': 24,
        'color_unlocked': (1.0, 1.0, 1.0, 1.0),
        'color_locked':   (0.55, 0.52, 0.60, 1.0),
    },

    # Status label
    'status_label': {
        'font_size': 20,
        'color_equipped': (0.18, 0.75, 0.25, 1.0),
        'color_owned':    (0.35, 0.65, 0.88, 1.0),
        'color_locked':   (0.50, 0.48, 0.55, 1.0),
    },

    # Toggle button
    'action_button': {
        'font_size': 28,
        'size_hint_y': 0.25,
        'bg_color_unequipped': (0.28, 0.25, 0.50, 0.85),
        'text_color': (1.0, 1.0, 1.0, 1.0),
    },

    # Purchase button for locked store emojis
    'purchase_button': {
        'font_size': 22,
        'size_hint_y': 0.28,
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

    # Equipped cell highlight
    'equipped_bg': (0.2, 0.5, 0.2, 0.4),
}
