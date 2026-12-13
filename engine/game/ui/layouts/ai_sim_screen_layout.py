import game_assets
"""Layout config for the AI Simulator screen.

Consumed by: ai_sim_screen.py
"""

_NEUTON = game_assets.font_path("Neuton-Regular.ttf")
_NEUTON_BOLD = game_assets.font_path("Neuton-Bold.ttf")
_BG = game_assets.bg_art_path('loading_screen_bg.png')

AI_SIM_SCREEN_LAYOUT = {
    "background": {
        "source": _BG,
        "pos_hint": {"center_x": 0.5, "center_y": 0.5},
        "size_hint": (1.0, 1.0),
        "allow_stretch": True,
        "keep_ratio": False,
    },
    "title_area": {
        "pos_hint": {"center_x": 0.5, "top": 0.96},
        "size_hint": (0.8, 0.06),
    },
    "config_area": {
        "pos_hint": {"center_x": 0.5, "top": 0.89},
        "size_hint": (0.55, 0.48),
        "row_height": 42,
        "spacing": 8,
    },
    "dropdown_button": {
        "font_name": _NEUTON,
        "font_size": "17sp",
        "background_normal": "",
        "background_color": (0.82, 0.78, 0.72, 0.92),
        "color": (0.12, 0.10, 0.18, 1),
        "halign": "left",
        "valign": "middle",
        "size_hint": (1.0, None),
        "height": 38,
    },
    "spinner": {
        "font_name": _NEUTON,
        "font_size": "17sp",
        "background_normal": "",
        "background_color": (0.88, 0.85, 0.78, 0.90),
        "color": (0.12, 0.10, 0.18, 1),
        "size_hint": (0.5, None),
        "height": 38,
        "halign": "center",
    },
    "label_row": {
        "font_name": _NEUTON,
        "font_size": "16sp",
        "color": (0.10, 0.08, 0.16, 1),
        "size_hint": (1.0, None),
        "height": 38,
        "halign": "left",
        "valign": "middle",
    },
    "run_button": {
        "font_name": _NEUTON_BOLD,
        "font_size": "20sp",
        "background_normal": "",
        "background_color": (0.32, 0.60, 0.40, 0.95),
        "color": (0.95, 0.97, 0.93, 1),
        "size_hint": (0.45, None),
        "height": 48,
    },
    "cancel_button": {
        "font_name": _NEUTON_BOLD,
        "font_size": "20sp",
        "background_normal": "",
        "background_color": (0.82, 0.35, 0.35, 0.95),
        "color": (0.97, 0.93, 0.93, 1),
        "size_hint": (0.45, None),
        "height": 48,
    },
    "progress_area": {
        "pos_hint": {"center_x": 0.5, "top": 0.48},
        "size_hint": (0.55, 0.12),
    },
    "progress_label": {
        "font_name": _NEUTON,
        "font_size": "15sp",
        "color": (0.10, 0.08, 0.16, 1),
        "halign": "center",
        "valign": "middle",
    },
    "summary_area": {
        "pos_hint": {"center_x": 0.5, "top": 0.35},
        "size_hint": (0.55, 0.22),
    },
    "summary_label": {
        "font_name": _NEUTON,
        "font_size": "15sp",
        "color": (0.08, 0.06, 0.14, 1),
        "halign": "left",
        "valign": "top",
    },
    "back_button_area": {
        "pos_hint": {"center_x": 0.5, "bottom": 0.04},
        "size_hint": (0.35, 0.09),
    },

    # ── Checklist overlay ──
    "checklist": {
        "overlay_size": (0.72, 0.78),
        "title_font_size": "20sp",
        "title_color": (0.06, 0.04, 0.12, 1),
        "deck_button": {
            "font_name": _NEUTON,
            "font_size": "14sp",
            "height": 36,
            "selected_bg": (0.38, 0.62, 0.42, 0.92),
            "unselected_bg": (0.78, 0.76, 0.72, 0.85),
            "selected_color": (0.97, 0.98, 0.95, 1),
            "unselected_color": (0.20, 0.18, 0.25, 0.85),
            "halign": "left",
            "valign": "middle",
        },
        "select_all_button": {
            "font_name": _NEUTON,
            "font_size": "14sp",
            "height": 34,
            "background_color": (0.82, 0.78, 0.72, 0.92),
            "color": (0.12, 0.10, 0.18, 1),
        },
        "done_button": {
            "font_name": _NEUTON_BOLD,
            "font_size": "16sp",
            "height": 40,
            "background_color": (0.32, 0.60, 0.40, 0.95),
            "color": (0.95, 0.97, 0.93, 1),
        },
    },
}
