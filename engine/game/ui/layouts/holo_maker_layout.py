import game_assets
"""HOLO_MAKER_LAYOUT -- holo maker screen layout configuration."""

from game.ui.layouts.shared_layouts import COSMETIC_SUBSCREEN_LAYOUT

HOLO_MAKER_LAYOUT = {
    # Shared structural areas
    "background": {
        "source": COSMETIC_SUBSCREEN_LAYOUT["background"]["source"],
        "pos_hint": COSMETIC_SUBSCREEN_LAYOUT["background"]["pos_hint"],
        "size_hint": COSMETIC_SUBSCREEN_LAYOUT["background"]["size_hint"],
        "allow_stretch": True,
        "keep_ratio": False,
    },
    "back_button_area": {
        "pos_hint": COSMETIC_SUBSCREEN_LAYOUT["back_button_area"]["pos_hint"],
        "size_hint": COSMETIC_SUBSCREEN_LAYOUT["back_button_area"]["size_hint"],
    },

    # Title
    "title": {
        "text": "Holo Maker",
        "font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "font_size": 120,
        "color": (0.68, 0.85, 0.92, 1.0),
    },
    "title_area": {
        "pos_hint": {"center_x": 0.5, "top": 0.96},
        "size_hint": (0.6, 0.08),
    },

    # Ticket display
    "ticket_label": {
        "font_size": "22sp",
        "color": (0.9, 0.85, 0.6, 1.0),
    },

    # Live preview area (card + holo) — centered in left-middle of screen
    "preview_area": {
        "pos_hint": {"center_x": 0.30, "center_y": 0.55},
        "size_hint": (0.42, 0.86),
    },

    # Controls area (right side)
    "controls_area": {
        "pos_hint": {"x": 0.68, "center_y": 0.50},
        "size_hint": (0.28, 0.58),
    },

    # Card selector dropdown
    "card_selector": {
        "font_size": "16sp",
        "size_hint_y": 0.08,
    },

    # Pattern selector (scrollable, extendable to 20+ patterns)
    "pattern_label": {
        "font_size": "15sp",
        "color": (0.8, 0.8, 0.85, 1.0),
    },
    "pattern_scroll": {
        "font_size": "12sp",
        "bg_inactive": (0.18, 0.18, 0.28, 0.85),
        "bg_active": (0.32, 0.45, 0.65, 0.95),
        "text_color": (0.9, 0.88, 0.85, 1.0),
        "size_hint_y": 0.18,
        "cols": 2,
        "spacing": 4,
        "row_height": 34,
    },

    # Color sliders
    "color_label": {
        "font_size": "14sp",
        "color": (0.8, 0.8, 0.85, 1.0),
    },
    "slider_label": {
        "font_size": "12sp",
        "color": (0.7, 0.7, 0.75, 1.0),
    },

    # Speed slider
    "speed_label": {
        "font_size": "14sp",
        "color": (0.8, 0.8, 0.85, 1.0),
    },

    # Animation style selector
    "animation_label": {
        "font_size": "14sp",
        "color": (0.8, 0.8, 0.85, 1.0),
    },
    "animation_button": {
        "font_size": "12sp",
        "bg_inactive": (0.18, 0.18, 0.28, 0.85),
        "bg_active": (0.32, 0.45, 0.65, 0.95),
        "text_color": (0.9, 0.88, 0.85, 1.0),
    },

    # Apply button
    "apply_button": {
        "font_size": "16sp",
        "bg_color": (0.22, 0.52, 0.25, 0.85),
        "bg_disabled": (0.30, 0.28, 0.35, 0.60),
        "text_color": (1.0, 1.0, 1.0, 1.0),
        "text_disabled": (0.45, 0.42, 0.50, 0.70),
    },

    # Confirmation popup
    "confirmation_popup": {
        "size_hint": (0.45, 0.45),
        "title": "Apply Holo",
        "padding": 15,
        "spacing": 10,
        "text_font_size": "20sp",
        "text_color": (0.95, 0.93, 0.88, 1.0),
        "confirm_bg": (0.22, 0.52, 0.25, 0.85),
        "cancel_bg": (0.55, 0.30, 0.30, 0.85),
    },

    # Toast
    "toast": {
        "font_size": "20sp",
        "bg_color": (0.15, 0.12, 0.22, 0.92),
        "text_color": (0.68, 0.85, 0.92, 1.0),
        "duration": 2.5,
    },
}
