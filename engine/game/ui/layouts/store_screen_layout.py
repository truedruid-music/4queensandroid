# store_screen_layout.py — layout config for StoreScreen
# Consumed by: store_screen.py

import game_assets
STORE_SCREEN_LAYOUT = {
    'background': {
        'source':       game_assets.bg_art_path('loading_screen_bg.png'),
        'pos_hint':     {'center_x': 0.5, 'center_y': 0.5},
        'size_hint':    (1.0, 1.0),
        'allow_stretch': True,
        'keep_ratio':   False,
    },

    # Root container config for the main BoxLayout
    'root': {
        'padding': 10,
        'spacing': 10,
    },

    # Title row config
    'title_row': {
        'size_hint_y': 0.12,
        'title_font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'title_font_size': '150sp',
        'title_color': (0.25, 0.18, 0.35, 0.80),
        'currency_font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'gold_pile': {
            'source': game_assets.card_art_path('flats/pngs/GoldPile.png'),
            'size_hint': (0.5, 1.0),
            'width_px': 280,
            'height_px': 120,
            'label_gap_px': 8,
        },
        'currency_text': {
            'font_name': game_assets.font_path('Neuton-Bold.ttf'),
            'font_size': 36,
            'color': (0.55, 0.45, 0.20, 1.0),
        },
    },

    # Info row config
    'info': {
        'font_name': game_assets.font_path('Neuton-Regular.ttf'),
        'font_size': 22,
        'color': (0.92, 0.88, 0.95, 1.0),
        'size_hint_y': 0.07,
        'spacing': 5,
        'padding': 5,
    },

    # Tabbed panel config
    'tabbed_panel': {
        'size_hint_y': 0.52,
        'bg_color': (0.18, 0.15, 0.28, 1.0),
        'active_text_color': (1.0, 0.90, 0.75, 1.0),
        'inactive_text_color': (0.60, 0.55, 0.65, 1.0),
        'button_height': 50,
        'button_spacing': 8,
        'button_font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'button_font_size': 20,
    },

    # Packs tab config
    'packs': {
        'cols': 3,
        'spacing': 15,
        'padding': 10,
        'desc_size_hint_y': 0.15,
        'button_size_hint_y': 0.15,
        'tip_size_hint_y': 0.12,
        'card_size_hint': (0.28, 0.45),
        'card_spacing': 10,
        'content_bg_color': (0.22, 0.18, 0.32, 1.0),
    },

    # Draft tab config
    'draft': {
        'spacing': 10,
        'padding': 10,
        'cols': 4,
        'desc_size_hint_y': 0.10,
        'button_size_hint_y': 0.12,
        'tip_size_hint_y': 0.12,
        'header_font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'header_font_size': 18,
        'header_color': (1.0, 0.9, 0.7, 1.0),
        'content_bg_color': (0.22, 0.18, 0.32, 1.0),
    },

    # Back button config
    'back_button': {
        'size_hint_y': 0.09,
        'font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'font_size': 22,
        'bg_color': (0.28, 0.24, 0.40, 1.0),
        'text_color': (0.85, 0.80, 0.90, 1.0),
    },

    'title_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.95},
        'size_hint':    (0.8, 0.06),
    },
    'balance_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.87},
        'size_hint':    (0.7, 0.05),
    },
    'tab_bar_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.81},
        'size_hint':    (0.95, 0.06),
    },
    'store_item_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.74},
        'size_hint':    (0.95, 0.55),
    },
    'purchase_button_area': {
        'pos_hint':     {'center_x': 0.5, 'top': 0.17},
        'size_hint':    (0.6, 0.08),
    },
    'back_button_area': {
        'pos_hint':     {'center_x': 0.5, 'bottom': 0.04},
        'size_hint':    (0.35, 0.09),
    },

    'message_popup': {
        'content_padding': 15,
        'content_spacing': 10,
        'ok_size_hint_y': 0.3,
        'size_hint': (0.6, 0.4),
    },
    'pack_summary_popup': {
        'layout_padding': 15,
        'layout_spacing': 10,
        'title_height': 40,
        'title_font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'title_font_size': '24sp',
        'subtitle_height': 40,
        'list_spacing': 6,
        'type_header_height': 40,
        'type_header_bg': (0.35, 0.30, 0.50, 1.0),
        'entry_height': 38,
        'entry_text_color': (1.0, 1.0, 1.0, 1.0),
        'close_height': 50,
        'size_hint': (0.75, 0.8),
    },
    'pack_reveal_popup': {
        'layout_padding': 15,
        'layout_spacing': 5,
        'counter_height': 20,
        'counter_font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'counter_font_size': '20sp',
        'guaranteed_height': 30,
        'image_size_hint': (0.82, 0.82),
        'name_height': 120,
        'name_font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'name_font_size': '24sp',
        'controls_height': 30,
        'controls_spacing': 5,
        'size_hint': (0.6, 0.83),
    },
    'card_details_popup': {
        'size_hint': (0.7, 0.7),
        'layout_padding': 15,
        'layout_spacing': 10,
        'image_size_hint': (1, 2),
        'close_height': 40,
    },

    # Gift Bonanza tab config
    'bonanza_tab': {
        'spacing': 8,
        'padding': [16, 12],
        'desc_size_hint_y': 0.10,
        'button_size_hint_y': 0.12,
        'tip_size_hint_y': 0.12,
        'content_bg_color': (0.22, 0.18, 0.32, 1.0),
    },

    # Heal Heroines tab config
    'heal_heroines_tab': {
        'spacing': 8,
        'padding': [16, 12],
        'desc_size_hint_y': 0.10,
        'button_size_hint_y': 0.12,
        'tip_size_hint_y': 0.12,
        'content_bg_color': (0.22, 0.18, 0.32, 1.0),
    },
}
