# draft_result_screen_layout.py — layout configs for DraftResultScreen
#   MIXER_RESULT_LAYOUT — root, title, summary, scroll, grid, buttons, popup

import game_assets
MIXER_RESULT_LAYOUT = {
    "root": {
        "padding": 20,
        "spacing": 12,
    },
    "title": {
        "size_hint_y": 0.08,
        "font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "font_size": "40sp",
    },
    "summary": {
        "size_hint_y": 0.08,
        "font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "font_size": "22sp",
    },
    "scroll": {
        "size_hint_y": 0.75,
    },
    "grid": {
        "cols": 1,
        "spacing": 6,
        "padding": (10, 5),
    },
    "confirm_button": {
        "size_hint_y": 0.08,
        "font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "font_size": "22sp",
        "background_normal": "",
        "background_down": "",
        "background_color": (0.35, 0.40, 0.60, 0.90),
        "text_color": (0.92, 0.88, 0.98, 1.0),
    },
    "back_button": {
        "size_hint_y": 0.08,
        "font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "font_size": "20sp",
        "background_normal": "",
        "background_down": "",
        "background_color": (0.32, 0.30, 0.50, 0.75),
        "text_color": (0.85, 0.82, 0.92, 1.0),
    },
    "card_details_popup": {
        "size_hint": (0.9, 0.92),
        "layout_padding": 15,
        "layout_spacing": 10,
        "image_size_hint": (0.92, 0.65),
        "close_height": 48,
    },
    "summary_list": {
        "spacing": 4,
        # Type headers
        "type_header_height": 48,
        "type_header_font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "type_header_font_size": "22sp",
        "type_header_bg": (0.35, 0.30, 0.50, 1.0),
        # Card entries
        "entry_height": 46,
        "entry_font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "entry_font_size": "18sp",
        "entry_text_color": (1.0, 1.0, 1.0, 1.0),
        # Rarity sort order (highest to lowest within each section)
        "rarity_order": ["S+", "S", "A", "B", "C"],
        # Rarity-to-pastel-color mapping
        "rarity_colors": {
            "S+": (0.95, 0.85, 0.50, 1.0),
            "S":  (0.80, 0.70, 0.95, 1.0),
            "A":  (0.60, 0.75, 0.95, 1.0),
            "B":  (0.70, 0.85, 0.70, 1.0),
            "C":  (0.60, 0.60, 0.60, 1.0),
            "default": (0.50, 0.50, 0.55, 1.0),
        },
    },
}
