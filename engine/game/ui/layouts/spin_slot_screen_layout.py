# spin_slot_screen_layout.py — layout config for SpinSlotScreen (golden key slot machine)
# Reel positions are relative to the slot machine image (512x768).
# Tweak these values in the editor to reposition the reels.

import game_assets
SPIN_SLOT_SCREEN_LAYOUT = {
    # ── Background ──
    'bg_rgba': (0.08, 0.04, 0.14, 1.0),  # deep royal purple

    # ── Slot machine image ──
    # NOTE: 'source' is set at runtime in spin_slot_screen.py _build_ui()
    # because module-level path resolution is too early in packaged mode.
    'slot_machine': {
        'source_relative': 'card_art/emojis/slotmachine_nobg_noreels.png',
        'source':  game_assets.card_art_path('emojis/slotmachine_nobg_noreels.png'),  # fallback
        'size_hint':  (None, None),
        'size':        (512, 768),
        'pos_hint':    {'center_x': 0.5, 'center_y': 0.58},
    },

    # ── Reel symbols ──
    # Each reel is an Image widget overlaid on the slot machine cutout.
    # Positions are pos_hint fractions relative to the slot machine container
    # (512x768).  X values match the cutout centres from the machine art
    # (~52, ~200, ~350 px → 0.10, 0.39, 0.68).
    # Size is the pixel dimensions of each reel window.
    'reels': {
        'size': (110, 130),  # width, height of each reel image
        # Note: the cycling image pool is generated dynamically in
        # spin_slot_screen.py _build_full_pool() (91 gifts + pack + Serena).
        'positions': {
            # Each entry: pos_hint {'x': fraction, 'y': fraction}
            # within the reel container (which matches the machine image 1:1).
            # Reel cutouts on slotmachine_nobg_noreels.png at ~52, 200, 350 (left->right).
            # y=0.42 is an estimate — tweak if reels don't align with machine cutouts.
            0: {'x': 0.21, 'y': 0.42},
            1: {'x': 0.39, 'y': 0.42},
            2: {'x': 0.59, 'y': 0.42},
        },
    },


    # ── Title ──
    'title': {
        'font_name':  game_assets.font_path('Neuton-Bold.ttf'),
        'font_size':  '48sp',
        'color':      (1.0, 0.90, 0.50, 1.0),  # gold
        'pos_hint':   {'center_x': 0.5, 'top': 0.97},
        'size_hint':  (1, None),
        'height':      60,
    },

    # ── Key counter ──
    'key_counter': {
        'font_name':  game_assets.font_path('Neuton-Regular.ttf'),
        'font_size':  '26sp',
        'color':      (1.0, 1.0, 1.0, 1.0),
        'pos_hint':   {'center_x': 0.5, 'y': 0.06},
        'size_hint':  (1, None),
        'height':      34,
    },

    # ── Spin button ──
    'spin_button': {
        'font_name':       game_assets.font_path('Neuton-Bold.ttf'),
        'font_size':       '36sp',
        'bg_color':        (0.85, 0.65, 0.20, 1.0),  # gold
        'text_color':      (0.08, 0.04, 0.14, 1.0),  # dark purple
        'disabled_color':  (0.40, 0.38, 0.42, 1.0),
        'size_hint':       (0.42, None),
        'height':          60,
        'pos_hint':        {'center_x': 0.5, 'center_y': 0.12},
    },

    # ── Prize reveal (FloatLayout container at center_x=0.5, icon+label inside) ──
    'prize_reveal': {
        'font_name':         game_assets.font_path('Neuton-Bold.ttf'),
        'font_size':         '32sp',
        'color':             (1.0, 0.90, 0.50, 1.0),  # gold
        'icon_size':          (64, 64),
        'label_size':         (400, 50),
        'container_pos_hint': {'center_x': 0.5, 'center_y': 0.35},
        'container_size_hint': (0.42, None),
        'container_height':    80,
        'icon_inner_pos':     {'x': 0.05, 'center_y': 0.5},
        'label_inner_pos':    {'x': 0.25, 'center_y': 0.5},
    },

    # ── Close button ──
    'close_button': {
        'font_name':       game_assets.font_path('Neuton-Regular.ttf'),
        'font_size':       '28sp',
        'bg_color':        (0.35, 0.30, 0.38, 0.90),
        'text_color':      (0.85, 0.80, 0.90, 1.0),
        'size_hint':       (0.14, None),
        'height':          48,
        'pos_hint':        {'center_x': 0.5, 'y': 0.01},
    }, 

    # ── Timing (seconds) ──
    'timing': {
        'spin_duration':    2.0,   # total spin animation (longer spectacle)
        'reel_stagger':     0.35,  # delay between reels stopping (dramatic)
        'reel_interval':    0.04,  # faster symbol cycling during spin
        'reveal_delay':     0.5,   # pause after reels stop before showing result
        'reveal_fade_in':   0.3,   # fade-in duration for prize reveal
    },

    # ── Paytable panel ──
    'paytable': {
        # Panel positioning (right side of screen)
        # Sized to hug the 11 rows of content rather than leaving empty space.
        'pos_hint': {'right': 0.98, 'top': 0.90},
        'size_hint': (0.19, 0.585),

        # Panel style
        'bg_color': (0.05, 0.02, 0.10, 0.85),
        'border_color': (1.0, 0.85, 0.20, 0.6),
        'border_width': 1.5,
        'corner_radius': 8,
        'padding': [12, 10, 12, 10],

        # Header
        'header_font_name': game_assets.font_path('Neuton-Bold.ttf'),
        'header_font_size': '20sp',
        'header_color': (1.0, 0.90, 0.50, 1.0),
        'header_height': 32,

        # Divider
        'divider_color': (1.0, 0.85, 0.20, 0.3),
        'divider_width': 1,

        # One row per paytable entry — row height tracks the label text
        'icon_size': (34, 34),
        'icon_padding_right': 10,
        'row_font_size': '18sp',
        'row_name_color': (0.90, 0.85, 0.90, 1.0),
        'row_rate_color': (1.0, 0.90, 0.50, 1.0),
        'row_spacing': 6,
        'row_height': 42,
        'rate_width': 72,

        # Footer
        'footer_font_size': '14sp',
        'footer_color': (0.70, 0.65, 0.75, 1.0),
        'footer_height': 24,
    },

}
