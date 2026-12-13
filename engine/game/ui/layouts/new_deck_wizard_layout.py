# new_deck_wizard_layout.py — layout/style config for the New Deck Wizard modal
# Consumed by: game/ui/screens/new_deck_wizard.py

import card_tags
import game_assets

# Tag categories shown in the tag-round chooser and the filter-bar chips row.
# Order matters: it is the on-screen grouping order.
TAG_CATEGORY_ORDER = ("playstyle", "role", "curve", "synergy")
TAG_CATEGORY_LABELS = {
    "playstyle": "Playstyle",
    "role": "Role",
    "curve": "Curve",
    "synergy": "Synergy",
}
# category -> the vocabulary tuple it draws values from (single source of truth).
TAG_CATEGORY_VALUES = {
    "playstyle": card_tags.PLAYSTYLES,
    "role": card_tags.ROLES,
    "curve": card_tags.CURVE,
    "synergy": card_tags.SYNERGIES + card_tags.TRIBES,
}

# Mana-colour palette used by the Step 0 colour chips. Keys match the colour
# names handed out by deck_wizard_logic.MANA_COLORS.
MANA_COLOR_RGBA = {
    "White":  (0.94, 0.93, 0.88, 1.0),
    "Black":  (0.34, 0.31, 0.40, 1.0),
    "Pink":   (0.94, 0.55, 0.72, 1.0),
    "Green":  (0.48, 0.80, 0.48, 1.0),
    "Blue":   (0.46, 0.66, 0.94, 1.0),
    "Yellow": (0.93, 0.83, 0.38, 1.0),
}

# Tag text is italicised everywhere so a tag is visually distinct from a card
# name or rules text.
ITALIC_FONT = game_assets.font_path("Neuton-Italic.ttf")

# Heroine (girl) mana symbol, used by card-tile cost rows for girl_cost.
HEROINE_MANA_ICON = game_assets.card_art_path("flats/pngs/HeroineMana.png")

# Mana symbol PNGs (same art the cards / mana preview use), keyed by colour name.
MANA_ICON_SOURCES = {
    "White":  game_assets.card_art_path("flats/pngs/WhiteMana.png"),
    # The base Black glyph is near-black on transparent, so it is invisible on
    # the dark stats strip; this baked chip composites it over a light square.
    "Black":  game_assets.card_art_path("flats/pngs/BlackMana_Chip.png"),
    "Pink":   game_assets.card_art_path("flats/pngs/PinkMana.png"),
    "Green":  game_assets.card_art_path("flats/pngs/GreenMana.png"),
    "Blue":   game_assets.card_art_path("flats/pngs/BlueMana.png"),
    "Yellow": game_assets.card_art_path("flats/pngs/YellowMana.png"),
}

NEW_DECK_WIZARD_LAYOUT = {
    # ── Modal shell ─────────────────────────────────────────────────────────
    "shell": {
        "size_hint": (0.97, 0.95),
        "auto_dismiss": False,
        "background_color": (0.05, 0.04, 0.08, 1.0),
        "padding": (20, 18),
        "spacing": 14,
        "title": "New Deck Wizard",
        "title_font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "title_font_size": "46sp",
        "title_color": (0.95, 0.90, 0.65, 1.0),
        "subtitle_color": (0.62, 0.62, 0.72, 1.0),
        # Tall enough for a 46sp title line box (which is what was clipping).
        "header_height": 116,
        # (horizontal, vertical) inset; the pill is centred in the usable band.
        "header_padding": (0, 16),
        "footer_height": 68,
        "divider_color": (0.60, 0.55, 0.45, 0.26),
        # Content column inset so text/grids do not touch the modal edge.
        "content_padding": (4, 8, 4, 8),
        "content_spacing": 16,
        # Accent bar drawn to the left of every section header.
        "accent_color": (0.88, 0.75, 0.20, 1.0),
        "accent_width": 5,
        "accent_radius": 2,
        "rule_color": (0.60, 0.55, 0.45, 0.20),
    },
    # ── Right-hand selections sidebar ───────────────────────────────────────
    "sidebar": {
        "width": 330,
        "spacing": 8,
        "padding": (10, 12),
        "bg": (0.07, 0.06, 0.10, 1.0),
        "radius": 10,
        "title": "Your Deck",
        "title_font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "title_font_size": "24sp",
        "title_color": (0.95, 0.90, 0.65, 1.0),
        "title_height": 34,
        "count_color": (0.72, 0.84, 0.96, 1.0),
        "empty_text": "Nothing picked yet.\n\nYour choices appear here\nas you build the deck.",
        "empty_font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "empty_font_size": "17sp",
        "empty_color": (0.58, 0.58, 0.68, 1.0),
        "group_font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "group_font_size": "18sp",
        "group_color": (0.82, 0.90, 0.98, 1.0),
        "group_height": 28,
        # Tile height is the padding plus the two explicit line heights below,
        # so the name/quantity text always fits instead of being clipped by a
        # proportional split of a too-short tile.
        # Tall enough for the name + sub lines plus the mana cost row.
        "tile_height": 78,
        "tile_padding": (10, 6),
        "tile_name_height": 28,
        "tile_sub_height": 18,
        "tile_spacing": 5,
        "tile_radius": 6,
        "tile_bg": (0.18, 0.15, 0.26, 1.0),
        "tile_bg_selected": (0.88, 0.75, 0.20, 1.0),
        "tile_text": (0.95, 0.93, 0.88, 1.0),
        "tile_text_selected": (0.12, 0.10, 0.06, 1.0),
        "tile_font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "tile_font_size": "16sp",
        "tile_sub_font_size": "13sp",
        "tile_sub_color": (0.72, 0.74, 0.84, 1.0),
    },
    # ── Header counters ─────────────────────────────────────────────────────
    "header": {
        "font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "font_size": "22sp",
        "deck_counter_color": (0.95, 0.90, 0.65, 1.0),
        "step_color": (0.80, 0.82, 0.90, 1.0),
        "hint_color": (0.96, 0.72, 0.34, 1.0),
        "cost_ok_color": (0.60, 0.86, 0.62, 1.0),
        "cost_bad_color": (0.96, 0.72, 0.34, 1.0),
        # Deck progress pill to the right of the title.
        "counter_pill": {
            "font_name": game_assets.font_path("Neuton-Bold.ttf"),
            "font_size": "24sp",
            "bg": (0.16, 0.13, 0.24, 1.0),
            "text": (0.95, 0.90, 0.65, 1.0),
            "radius": 10,
            "padding": (24, 0, 24, 0),
            "min_width": 260,
            "height": 60,
        },
        # Persistent stat strip under the header.
        "stats_font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "stats_font_size": "16sp",
        "stats_height": 34,
        "stats_label_color": (0.60, 0.62, 0.72, 1.0),
        "stats_value_color": (0.86, 0.88, 0.94, 1.0),
        "stats_mana_color": (0.72, 0.84, 0.96, 1.0),
        # Mana sources/needs use the symbol PNGs rather than letters.
        "mana_caption": "Mana",
        "mana_icon_size": 24,
        "mana_icon_spacing": 4,
        "mana_group_spacing": 10,
        "mana_count_font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "mana_count_font_size": "14sp",
        "mana_count_color": (0.72, 0.84, 0.96, 1.0),
        # Fixed slot wide enough for the widest source/need pair (e.g. 13/13)
        # at this font size, so the count never clips (and is never sized from
        # its own texture_size, which would create a layout loop).
        "mana_count_width": 64,
    },
    # ── Generic chips ───────────────────────────────────────────────────────
    "chips": {
        "font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "italic_font_name": ITALIC_FONT,
        "font_size": "21sp",
        "height": 56,
        "cols": 5,
        "spacing": 10,
        "bg_off": (0.15, 0.12, 0.22, 1.0),
        "bg_on": (0.88, 0.75, 0.20, 1.0),
        "text_off": (0.95, 0.90, 0.65, 1.0),
        "text_on": (0.10, 0.08, 0.05, 1.0),
        # Mana colour chips dim their own colour when unselected.
        "mana_off_mix": 0.34,
        "mana_text_on": (0.09, 0.08, 0.10, 1.0),
        "mana_text_off": (0.93, 0.92, 0.90, 1.0),
    },
    # ── Section labels / recommended strip ──────────────────────────────────
    "section_label": {
        "font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "font_size": "25sp",
        "color": (0.82, 0.90, 0.98, 1.0),
        "height": 42,
        "gap": 12,
        "rule_height": 1,
    },
    "recommended": {
        "label": "Recommended for your deck",
        # Strip viewport, sized for the taller card-shaped tiles below.
        "height": 292,
        "limit": 8,
        "card_width": 184,
        "card_height": 262,
        "spacing": 12,
    },
    # ── Card pool grid ──────────────────────────────────────────────────────
    "card_grid": {
        "cols": 5,
        "spacing": 10,
        "button_height": 116,
        "radius": 8,
        # Tag line shows at most this many tags (long lists wrapped/clipped).
        "max_tags": 2,
        "font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "font_size": "20sp",
        "italic_font_name": ITALIC_FONT,
        "hint_font_size": "15sp",
        # Mana cost row on every card tile: each colour's symbol followed by
        # "x<count>" (e.g. White x2, Black x1), plus the Heroine cost if any.
        "cost_icon_size": 16,
        "cost_height": 20,
        "cost_spacing": 3,
        "cost_count_width": 32,
        "cost_font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "cost_font_size": "14sp",
        "cost_color": (0.86, 0.88, 0.94, 1.0),
        "cost_color_selected": (0.30, 0.24, 0.10, 1.0),
        "bg": (0.20, 0.16, 0.30, 1.0),
        "text": (0.95, 0.93, 0.88, 1.0),
        "hint_color": (0.72, 0.74, 0.84, 1.0),
        "bg_recommended": (0.22, 0.30, 0.20, 1.0),
        "text_recommended": (0.88, 0.95, 0.82, 1.0),
        # Card currently chosen for the active step (e.g. the Heroine you just
        # picked) stays in the pool, drawn gold so it is obvious what is
        # selected before pressing Next.
        "bg_selected": (0.88, 0.75, 0.20, 1.0),
        "text_selected": (0.10, 0.08, 0.05, 1.0),
        "hint_selected": (0.30, 0.24, 0.10, 1.0),
        "selected_marker": "SELECTED",
    },
    "search": {
        "height": 54,
        "font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "font_size": "22sp",
        "bg_color": (0.15, 0.12, 0.20, 1.0),
        "text_color": (0.95, 0.93, 0.88, 1.0),
        "hint_color": (0.58, 0.58, 0.68, 1.0),
        "hint": "Search cards...",
        "padding": (14, 10, 14, 10),
    },
    # ── Footer buttons ──────────────────────────────────────────────────────
    "buttons": {
        "font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "font_size": "22sp",
        "height": 56,
        "width": 240,
        "nav_width": 210,
        "bg": (0.30, 0.20, 0.40, 1.0),
        "text": (0.95, 0.90, 0.65, 1.0),
        "bg_disabled": (0.15, 0.12, 0.18, 0.50),
        "text_disabled": (0.45, 0.42, 0.40, 0.60),
        "bg_next": (0.32, 0.46, 0.24, 1.0),
        "bg_exit": (0.50, 0.18, 0.20, 1.0),
        "back_text": "Back",
        "next_text": "Next",
        "finish_text": "Finish",
        "exit_text": "Exit and Discard",
        "return_text": "Return with Deck",
        "save_text": "Save Deck",
    },
    # ── Card detail popup ───────────────────────────────────────────────────
    "card_detail": {
        "size_hint": (0.74, 0.94),
        "panel_bg": (0.07, 0.06, 0.10, 0.98),
        "separator_color": (0.60, 0.55, 0.45, 0.40),
        "title_color": (0.95, 0.90, 0.65, 1.0),
        "meta_font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "meta_font_size": "18sp",
        "meta_color": (0.72, 0.74, 0.84, 1.0),
        "body_font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "body_font_size": "21sp",
        "body_color": (0.94, 0.94, 0.96, 1.0),
        "flavor_color": (0.66, 0.66, 0.78, 1.0),
        "tags_color": (0.82, 0.90, 0.98, 1.0),
        "italic_font_name": ITALIC_FONT,
        # Card art is sized as a fraction of the popup height (clamped) so it
        # fills the panel on big screens without overflowing small ones.
        "art_height_frac": 0.62,
        "art_min": 260,
        "art_max": 1000,
        "art_height": 430,
        "button_height": 56,
        "button_font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "button_font_size": "21sp",
        "button_bg": (0.30, 0.20, 0.40, 1.0),
        "button_text": (0.95, 0.90, 0.65, 1.0),
        "action_bg": (0.32, 0.46, 0.24, 1.0),
        "action_disabled_bg": (0.20, 0.24, 0.18, 0.60),
        "action_disabled_text": (0.55, 0.58, 0.52, 0.70),
        "select_text": "Select this Heroine",
        "selected_text": "Selected",
        "add_text": "Add to Deck",
        "remove_text": "Remove from Deck",
        "remove_bg": (0.50, 0.18, 0.20, 1.0),
        "close_text": "Close",
    },
    # ── Quantity picker ─────────────────────────────────────────────────────
    "quantity_popup": {
        "title": "Add copies",
        "size_hint": (0.46, 0.44),
        "panel_bg": (0.09, 0.07, 0.13, 0.98),
        "font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "font_size": "24sp",
        "title_color": (0.95, 0.90, 0.65, 1.0),
        "spinner_height": 56,
        "spinner_font_size": "24sp",
        "button_height": 54,
        "button_font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "button_font_size": "22sp",
        "button_bg": (0.30, 0.20, 0.40, 1.0),
        "button_text": (0.95, 0.90, 0.65, 1.0),
        "confirm_bg": (0.32, 0.46, 0.24, 1.0),
    },
    # ── FIN step ────────────────────────────────────────────────────────────
    "finish": {
        "font_name": game_assets.font_path("Neuton-Regular.ttf"),
        "bold_font_name": game_assets.font_path("Neuton-Bold.ttf"),
        "input_font_size": "26sp",
        "input_bg": (0.18, 0.20, 0.26, 0.98),
        "input_text": (0.96, 0.96, 0.96, 1.0),
        "input_height": 58,
        "name_max_length": 24,
        "ok_color": (0.45, 0.85, 0.50, 1.0),
        "bad_color": (0.95, 0.42, 0.42, 1.0),
        "check_font_size": "22sp",
        "check_height": 36,
        "check_ok_bg": (0.16, 0.28, 0.18, 1.0),
        "check_bad_bg": (0.30, 0.15, 0.16, 1.0),
        "power_button_height": 56,
        "power_cols": 3,
        "power_spacing": 10,
        "summary_font_size": "19sp",
        "summary_color": (0.80, 0.82, 0.88, 1.0),
        "summary_height": 30,
    },
}
