# card_game_layout.py — layout configs specific to the CardGame screen
# Separate file so sizes are easy to find and tweak without digging through layout_config.py

import game_assets

# --- OPPONENT ACTION OVERLAY ---
# Shows when the AI/opponent plays a card or triggers an effect.
# Vertical layout: large card image on top, action text underneath.
OPPONENT_ACTION_OVERLAY_LAYOUT = {
    "pos_hint": {"center_x": 0.50, "center_y": 0.60},
    "spacing_px": 16,             # gap between card image and text underneath
    "fade_in_duration": 0.0,
    "hold_duration": 1.8,
    "fade_out_duration": 0.8,
    "font_name": game_assets.font_path("Neuton-Regular.ttf"),
    "font_size": "46sp",
    "color": (0.706, 0.275, 1.0, 1.0),
    "card_image_height_px": 400,  # scaled for 1920x1080 baseline
    "card_image_width_px": 0,   # 1080/1920 * 860, or 0 to auto-calc from aspect ratio
}

# --- OPPONENT FIELD CLOUD (top strip clickable cloud with icon+count layout) ---
# Shown in the top GridLayout column for opponent field card counts.
# All pixel values are 1920x1080 baseline (scaled by CardGame._scale_px).
OP_FIELD_CLOUD_LAYOUT = {
    "icon_row_height_px": 48,          # height of the icon+count row (bumped for visibility)
    "icon_row_pos_hint": {"center_x": 0.65, "center_y": 0.45},
    "icon_row_spacing": -150,            # raw pixel gap between icon groups (negative = overlap)
    "icon_width_px": 36,               # width of each small icon (Heroine/Event/Charm)
    "group_width_px": 80,              # baseline-scaled width of each icon+label group
    "group_spacing": 1,                # raw pixel gap between icon and count label (applied dynamically)
    "label_font_name": game_assets.font_path("Neuton-Bold.ttf"),
    "label_font_size": "16sp",
    "label_color": (0.25, 0.41, 0.88, 1),  # royal blue
    # Red warning line under the icon row, shown once the opponent controls
    # enough Heroines to threaten the 4-Heroine win condition.
    "warning_threshold": 3,
    "warning_text": "Your Opponent Controls {count} Heroines.",
    "warning_font_size": "14sp",
    "warning_color": (0.85, 0.08, 0.08, 1.0),  # red
    "warning_height_px": 22,
    "warning_pos_hint": {"center_x": 0.5, "center_y": 0.10},
}


# --- OPPONENT PILE-COUNT FLOAT ---
# Small "+2" / "-1" that drifts down from the opponent's Deck / Hand / Used
# cloud whenever that pile changes size -- the pile equivalent of the
# "+1 Mana" float. Counts are sampled on a timer rather than hooked into the
# deck so every path (effects, AI helpers, MP snapshots) is covered.
OP_PILE_FLOAT_LAYOUT = {
    "enabled": True,
    "poll_interval": 0.25,          # seconds between pile-count samples
    "duration": 1.1,                # float-down + fade length
    "drop_px": 70,                  # vertical travel, baseline-scaled
    "size": (90, 30),
    "font_name": game_assets.font_path("Neuton-Bold.ttf"),
    "font_size": "20sp",
    "gain_color": (0.18, 0.62, 0.32, 1.0),   # green
    "loss_color": (0.85, 0.25, 0.30, 1.0),   # red
}
