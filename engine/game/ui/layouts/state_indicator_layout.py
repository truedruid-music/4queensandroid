import game_assets

# game/ui/layouts/state_indicator_layout.py
# State indicator configurations for card state overlays (Silence, DreamCopy, etc.)
# Consumed by: card_game.py (SI_HAND_CARD, SI_FIELD_CARD, SI_SELECTED_CARD),
#              modal_example.py (SI_MODAL)
# Structure: each config has an "indicators" dict mapping indicator keys to
#            source path and flag_attr, plus positioning properties.

SI_MODAL = {
    "indicators": {
        "silence":     {"source": game_assets.card_art_path("flats/pngs/Silence.png"),    "flag_attr": "is_silenced"},
        "dream_copy": {"source": game_assets.card_art_path("flats/pngs/DreamCopy.png"), "flag_attr": "is_dream_created"},
    },
    "size_ratio_x": 0.28,
    "size_ratio_y": 0.28,
    "margin_right_px": 160,
    "margin_top_px": -45,
    "stack_spacing_px": 5,
}

SI_HAND_CARD = {
    "indicators": {
        "silence":     {"source": game_assets.card_art_path("flats/pngs/Silence.png"),    "flag_attr": "is_silenced"},
        "dream_copy": {"source": game_assets.card_art_path("flats/pngs/DreamCopy.png"), "flag_attr": "is_dream_created"},
    },
    "size_ratio_x": 0.28,
    "size_ratio_y": 0.28,
    "margin_right_px": 160,
    "margin_top_px": -45,
    "stack_spacing_px": 5,
}

SI_FIELD_CARD = {
    "indicators": {
        "silence":     {"source": game_assets.card_art_path("flats/pngs/Silence.png"),    "flag_attr": "is_silenced"},
        "dream_copy": {"source": game_assets.card_art_path("flats/pngs/DreamCopy.png"), "flag_attr": "is_dream_created"},
    },
    "size_ratio_x": 0.28,
    "size_ratio_y": 0.28,
    "margin_right_px": 160,
    "margin_top_px": -45,
    "stack_spacing_px": 5,
}

SI_SELECTED_CARD = {
    "indicators": {
        "silence":     {"source": game_assets.card_art_path("flats/pngs/Silence.png"),    "flag_attr": "is_silenced"},
        "dream_copy": {"source": game_assets.card_art_path("flats/pngs/DreamCopy.png"), "flag_attr": "is_dream_created"},
    },
    "size_ratio_x": 0.28,
    "size_ratio_y": 0.28,
    "margin_right_px": 160,
    "margin_top_px": -45,
    "stack_spacing_px": 5,
}

STATE_INDICATOR_LAYOUT = {
    "indicators": {
        "silence":     {"source": game_assets.card_art_path("flats/pngs/Silence.png"),    "flag_attr": "is_silenced"},
        "dream_copy": {"source": game_assets.card_art_path("flats/pngs/DreamCopy.png"), "flag_attr": "is_dream_created"},
    },
    "size_ratio_x": 0.28,
    "size_ratio_y": 0.28,
    "margin_right_px": 160,
    "margin_top_px": -45,
    "stack_spacing_px": 5,
}
