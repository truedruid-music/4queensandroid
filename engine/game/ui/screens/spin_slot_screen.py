"""SpinSlotScreen — Golden Key & Silver Key slot machine with 3 decorative reels.

Golden Key mode:
  - Key consumed on Spin button press (not on screen open).
  - Reels cycle through full 94-image pool, all 3 land on winning icon.
  - Prize determined by spin_golden_key() weighted roll (always wins).

Silver Key mode:
  - Key consumed on Spin button press.
  - 3 weight-strip reels (20 positions each) with independent stops.
  - Prize determined by reel stop positions → payline lookup (~73% win).
"""

import os
import random
from kivy.clock import Clock
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.widget import Widget
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.animation import Animation

from game.ui.layouts.spin_slot_screen_layout import SPIN_SLOT_SCREEN_LAYOUT
import game_assets
from card_economy import (
    get_inventory_count, remove_inventory_item, add_inventory_item,
    add_cards_to_collection, add_heroine_affection,
    spin_golden_key, spin_silver_key,
    SILVER_KEY_REEL_STRIPS, SILVER_KEY_SYMBOL_ICONS,
)


# ── Paytable data ──────────────────────────────────────────────────────────

GOLDEN_KEY_PAYTABLE = [
    ("card_art/emojis/inv_pack.png",        "1 Pack",         "21%"),
    ("card_art/emojis/inv_silverkey.png",   "Silver Key",     "17%"),
    ("card_art/emojis/inv_pack.png",        "2 Packs",        "13%"),
    ("card_art/emojis/inv_gift (1).png",    "T1 Gift",        "12%"),
    ("card_art/emojis/inv_gift (32).png",   "T2 Gift",         "9%"),
    ("card_art/emojis/inv_pack.png",        "5 Packs",         "7%"),
    ("card_art/emojis/inv_clickfxtix.png",  "Click-FX Tix",    "5%"),
    ("card_art/emojis/inv_pack.png",        "10 Packs",        "4%"),
    ("card_art/emojis/inv_mixerticket.png", "Mixer Tix",       "5%"),
    ("card_art/emojis/inv_gift (62).png",   "T3 Gift",         "4%"),
    ("card_art/icons/Serena_Icon.png",      "Heroine",         "3%"),
]

SILVER_KEY_PAYTABLE = [
    ("card_art/emojis/inv_pack.png",        "1 Pack",        "40.0%"),
    ("card_art/emojis/inv_pack.png",        "2 Packs",       "16.9%"),
    ("card_art/emojis/inv_gift (1).png",    "T1 Gift",        "7.0%"),
    ("card_art/emojis/inv_gift (32).png",   "T2 Gift",        "4.0%"),
    ("card_art/emojis/inv_silverkey.png",   "Silv Key",       "3.6%"),
    ("card_art/emojis/inv_gift (62).png",   "T3 Gift",        "1.0%"),
    ("card_art/emojis/inv_pack.png",        "5 Packs",        "0.7%"),
    ("card_art/emojis/inv_goldenkey.png",   "Gold Key",      "0.15%"),
    ("card_art/emojis/inv_mixerticket.png", "Mixer Tix",     "0.05%"),
    ("card_art/emojis/inv_clickfxtix.png",  "Click-FX Tix",  "0.01%"),
    ("card_art/icons/Serena_Icon.png",      "Heroine",       "0.01%"),
]


class SpinSlotScreen(Screen):
    """Slot machine screen — dual-mode golden/silver key with paytable."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._cfg = SPIN_SLOT_SCREEN_LAYOUT
        self._spinning = False
        self._reel_clock = None
        self._pending_clocks = []  # track Clock.schedule_once events for cleanup
        self._reel_states = ["", "", ""]  # current image source per reel
        self._stopped_reels = [False, False, False]  # which reels have finished their stop animation
        self._prize_result = None
        self._prize_icon_path = ""
        # Mode: "golden" or "silver" — set by inventory screen before navigating here
        self.key_type = "golden"
        # Full pool of all possible reel images for golden key cycling
        self._full_pool = self._build_full_pool()
        self._build_ui()

    # ------------------------------------------------------------------
    # UI Build
    # ------------------------------------------------------------------

    def _build_ui(self):
        root = FloatLayout()

        # Background
        with root.canvas.before:
            Color(*self._cfg["bg_rgba"])
            self._bg_rect = Rectangle(size=root.size, pos=root.pos)
        root.bind(size=self._update_bg, pos=self._update_bg)

        # Title
        t_cfg = self._cfg["title"]
        self._title = Label(
            text="* SPIN *",
            font_name=t_cfg["font_name"],
            font_size=t_cfg["font_size"],
            color=t_cfg["color"],
            pos_hint=t_cfg["pos_hint"],
            size_hint=t_cfg["size_hint"],
            height=t_cfg["height"],
            halign="center", valign="middle",
        )
        self._title.bind(size=self._title.setter("text_size"))
        root.add_widget(self._title)

        # Slot machine image — resolve source at runtime (module-level is too early in packaged mode)
        sm_cfg = self._cfg["slot_machine"]
        machine_src = sm_cfg.get("source_relative", "")
        if machine_src:
            machine_src = game_assets.resolve_media_path(machine_src)
        else:
            machine_src = sm_cfg["source"]
        self._machine_img = Image(
            source=machine_src,
            size_hint=sm_cfg["size_hint"],
            size=sm_cfg["size"],
            pos_hint=sm_cfg["pos_hint"],
            allow_stretch=True,
            keep_ratio=True,
        )
        root.add_widget(self._machine_img)

        # Reel container — positioned same as machine image
        self._reel_container = FloatLayout(
            size_hint=(None, None),
            size=sm_cfg["size"],
            pos_hint=sm_cfg["pos_hint"],
        )
        root.add_widget(self._reel_container)

        # Reel images (3)
        r_cfg = self._cfg["reels"]
        reel_w, reel_h = r_cfg["size"]
        self._reel_images = []
        for reel_idx in range(3):
            pos_info = r_cfg["positions"][reel_idx]
            initial_src = random.choice(self._full_pool)
            reel_img = Image(
                source=initial_src,
                size_hint=(None, None),
                size=(reel_w, reel_h),
                pos_hint={'x': pos_info["x"], 'y': pos_info["y"]},
                allow_stretch=True,
                keep_ratio=True,
            )
            self._reel_container.add_widget(reel_img)
            self._reel_images.append(reel_img)
            self._reel_states[reel_idx] = initial_src

        # Spin button
        sb_cfg = self._cfg["spin_button"]
        self._spin_btn = Button(
            text="SPIN! (1 Key)",
            font_name=sb_cfg["font_name"],
            font_size=sb_cfg["font_size"],
            background_normal="",
            background_color=sb_cfg["bg_color"],
            color=sb_cfg["text_color"],
            size_hint=sb_cfg["size_hint"],
            height=sb_cfg["height"],
            pos_hint=sb_cfg["pos_hint"],
        )
        self._spin_btn.bind(on_release=self._on_spin)
        root.add_widget(self._spin_btn)

        # Key counter
        kc_cfg = self._cfg["key_counter"]
        self._key_counter = Label(
            text="",
            font_name=kc_cfg["font_name"],
            font_size=kc_cfg["font_size"],
            color=kc_cfg["color"],
            pos_hint=kc_cfg["pos_hint"],
            size_hint=kc_cfg["size_hint"],
            height=kc_cfg["height"],
            halign="center", valign="middle",
        )
        self._key_counter.bind(size=self._key_counter.setter("text_size"))
        root.add_widget(self._key_counter)

        # Prize reveal — FloatLayout container at center_x=0.5, icon+label inside
        pr_cfg = self._cfg["prize_reveal"]
        self._prize_container = FloatLayout(
            size_hint=pr_cfg["container_size_hint"],
            height=pr_cfg["container_height"],
            pos_hint=pr_cfg["container_pos_hint"],
            opacity=0,
        )
        self._prize_icon = Image(
            source="",
            size_hint=(None, None),
            size=pr_cfg["icon_size"],
            pos_hint=pr_cfg["icon_inner_pos"],
            allow_stretch=True,
            keep_ratio=True,
        )
        self._prize_label = Label(
            text="",
            font_name=pr_cfg["font_name"],
            font_size=pr_cfg["font_size"],
            color=pr_cfg["color"],
            size_hint=(None, None),
            size=pr_cfg["label_size"],
            pos_hint=pr_cfg["label_inner_pos"],
            halign="left", valign="middle",
        )
        self._prize_container.add_widget(self._prize_icon)
        self._prize_container.add_widget(self._prize_label)
        root.add_widget(self._prize_container)

        # Close button
        cl_cfg = self._cfg["close_button"]
        close_btn = Button(
            text="Close",
            font_name=cl_cfg["font_name"],
            font_size=cl_cfg["font_size"],
            background_normal="",
            background_color=cl_cfg["bg_color"],
            color=cl_cfg["text_color"],
            size_hint=cl_cfg["size_hint"],
            height=cl_cfg["height"],
            pos_hint=cl_cfg["pos_hint"],
        )
        close_btn.bind(on_release=self.go_back)
        root.add_widget(close_btn)

        # ── Paytable panel (right side) ──
        self._build_paytable(root)

        self.add_widget(root)

    def _build_paytable(self, root):
        """Build the paytable panel on the right side of the screen."""
        pt_cfg = self._cfg["paytable"]

        # Panel container — FloatLayout positioned on the right
        self._paytable_panel = FloatLayout(
            size_hint=pt_cfg["size_hint"],
            pos_hint=pt_cfg["pos_hint"],
        )

        # Panel background
        with self._paytable_panel.canvas.before:
            Color(*pt_cfg["bg_color"])
            self._pt_bg_rect = RoundedRectangle(
                pos=self._paytable_panel.pos,
                size=self._paytable_panel.size,
                radius=[pt_cfg["corner_radius"]] * 4,
            )
        # Border
        with self._paytable_panel.canvas.after:
            Color(*pt_cfg["border_color"])
            self._pt_border_rect = RoundedRectangle(
                pos=self._paytable_panel.pos,
                size=self._paytable_panel.size,
                radius=[pt_cfg["corner_radius"]] * 4,
                width=pt_cfg["border_width"],
            )

        self._paytable_panel.bind(
            pos=lambda inst, _: self._update_pt_bg(inst),
            size=lambda inst, _: self._update_pt_bg(inst),
        )

        # Header label
        self._pt_header = Label(
            text="GOLDEN KEY",
            font_name=pt_cfg["header_font_name"],
            font_size=pt_cfg["header_font_size"],
            color=pt_cfg["header_color"],
            size_hint=(1, None),
            height=pt_cfg["header_height"],
            pos_hint={"center_x": 0.5, "top": 1.0},
            halign="center", valign="middle",
        )
        self._pt_header.bind(size=self._pt_header.setter("text_size"))
        self._paytable_panel.add_widget(self._pt_header)

        # Divider — draw as a canvas line on the panel itself
        header_h = pt_cfg["header_height"]
        self._pt_header.bind(
            pos=lambda inst, _: self._update_divider_y(inst),
            size=lambda inst, _: self._update_divider_y(inst),
        )
        with self._paytable_panel.canvas.after:
            Color(*pt_cfg["divider_color"])
            self._pt_div_line = Rectangle(
                pos=(0, 0), size=(0, pt_cfg["divider_width"]),
            )

        # Rows container — vertical BoxLayout
        padding = pt_cfg.get("padding", [12, 10, 12, 10])
        row_spacing = pt_cfg.get("row_spacing", 4)

        rows_area = BoxLayout(
            orientation="vertical",
            spacing=row_spacing,
            padding=[padding[0], padding[1], padding[2], padding[3]],
            size_hint=(1, None),
            pos_hint={"x": 0, "y": 0},
        )
        self._pt_rows_area = rows_area
        self._paytable_panel.add_widget(rows_area)

        # Footer label (right-aligned under rate column)
        footer_cfg = pt_cfg
        self._pt_footer = Label(
            text="100% win rate",
            font_size=footer_cfg["footer_font_size"],
            color=footer_cfg["footer_color"],
            size_hint=(None, None),
            height=footer_cfg["footer_height"],
            pos_hint={"right": 0.96, "y": 0},
            halign="right", valign="middle",
        )
        self._pt_footer.bind(size=self._pt_footer.setter("text_size"))
        self._paytable_panel.add_widget(self._pt_footer)

        root.add_widget(self._paytable_panel)

    def _update_pt_bg(self, inst):
        if hasattr(self, "_pt_bg_rect"):
            self._pt_bg_rect.pos = inst.pos
            self._pt_bg_rect.size = inst.size
        if hasattr(self, "_pt_border_rect"):
            self._pt_border_rect.pos = inst.pos
            self._pt_border_rect.size = inst.size
        self._update_divider_y(None)

    def _update_divider_y(self, _header_widget=None):
        """Position the divider line just below the header label."""
        if not hasattr(self, "_pt_div_line") or not hasattr(self, "_pt_header"):
            return
        panel = self._paytable_panel
        if panel.size[1] <= 0:
            return
        header_h = self._cfg["paytable"]["header_height"]
        # Divider y = panel.top - header_height
        divider_y = panel.pos[1] + panel.size[1] - header_h
        divider_w = panel.size[0] * 0.9
        divider_x = panel.pos[0] + panel.size[0] * 0.05
        self._pt_div_line.pos = (divider_x, divider_y)
        self._pt_div_line.size = (divider_w, self._cfg["paytable"]["divider_width"])

    def _refresh_paytable(self):
        """Refresh the paytable panel based on current key_type."""
        pt_cfg = self._cfg["paytable"]
        is_golden = self.key_type == "golden"

        # Update header
        self._pt_header.text = "GOLDEN KEY" if is_golden else "SILVER KEY"

        # Update footer
        self._pt_footer.text = "100% win rate" if is_golden else "73.3% win rate"

        # Clear and rebuild rows
        self._pt_rows_area.clear_widgets()

        data = GOLDEN_KEY_PAYTABLE if is_golden else SILVER_KEY_PAYTABLE
        row_h = pt_cfg["row_height"]
        icon_size = pt_cfg["icon_size"]
        icon_pad = pt_cfg.get("icon_padding_right", 6)
        name_color = pt_cfg["row_name_color"]
        rate_color = pt_cfg["row_rate_color"]
        row_fs = pt_cfg["row_font_size"]

        for icon_path, name, rate in data:
            row = BoxLayout(
                orientation="horizontal",
                size_hint_y=None,
                height=row_h,
                spacing=icon_pad,
            )

            # Icon — resolve path for packaged mode
            resolved_icon = game_assets.resolve_media_path(icon_path) if not os.path.isabs(icon_path) else icon_path
            if os.path.exists(resolved_icon):
                img = Image(
                    source=resolved_icon,
                    size_hint=(None, None),
                    size=icon_size,
                    allow_stretch=True,
                    keep_ratio=True,
                )
            else:
                img = Widget(size_hint=(None, None), size=icon_size)
            row.add_widget(img)

            # Name
            name_lbl = Label(
                text=name,
                font_size=row_fs,
                color=name_color,
                size_hint_x=1,
                halign="left", valign="middle",
                shorten=True,
                shorten_from="right",
            )
            # text_size must track the widget for halign/valign to apply
            name_lbl.bind(size=name_lbl.setter("text_size"))
            row.add_widget(name_lbl)

            # Rate — text_size width only (height None) so a long value like
            # "0.01%" can never wrap and get clipped vertically.
            rate_w = pt_cfg.get("rate_width", 72)
            rate_lbl = Label(
                text=rate,
                font_size=row_fs,
                color=rate_color,
                size_hint=(None, 1),
                width=rate_w,
                halign="right", valign="middle",
                text_size=(rate_w, None),
            )
            row.add_widget(rate_lbl)

            self._pt_rows_area.add_widget(row)

        # Adjust rows area height
        total_rows_h = len(data) * (row_h + pt_cfg.get("row_spacing", 4))
        padding = pt_cfg.get("padding", [12, 10, 12, 10])
        total_h = padding[1] + padding[3] + total_rows_h
        self._pt_rows_area.height = total_h

        # Position rows area and footer
        footer_h = pt_cfg["footer_height"]
        self._pt_footer.pos_hint = {"right": 0.96, "y": 0.02}
        self._pt_rows_area.pos_hint = {
            "x": 0,
            "y": footer_h / max(self._paytable_panel.size[1], 1),
        }

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def on_enter(self, *_args):
        """Refresh key count and paytable when entering the screen."""
        # key_type should already be set by inventory screen before navigation
        if not hasattr(self, "key_type") or self.key_type not in ("golden", "silver"):
            self.key_type = "golden"
        self._update_key_count()
        self._reset_ui()
        self._refresh_paytable()

    def on_leave(self, *_args):
        """Cancel any pending clocks when leaving mid-spin."""
        if self._reel_clock:
            self._reel_clock.cancel()
            self._reel_clock = None
        for ev in self._pending_clocks:
            try:
                ev.cancel()
            except Exception:
                pass
        self._pending_clocks.clear()
        self._spinning = False

    def _update_bg(self, *args):
        if hasattr(self, "_bg_rect"):
            self._bg_rect.size = self.size
            self._bg_rect.pos = self.pos

    # ------------------------------------------------------------------
    # UI State
    # ------------------------------------------------------------------

    def _build_full_pool(self):
        """Build the full pool of all possible reel images: 91 gifts + pack + heroine + keys."""
        pool = []
        for i in range(1, 92):
            pool.append(game_assets.resolve_media_path(f"card_art/emojis/inv_gift ({i}).png"))
        pool.append(game_assets.resolve_media_path("card_art/emojis/inv_pack.png"))
        pool.append(game_assets.resolve_media_path("card_art/icons/Serena_Icon.png"))
        pool.append(game_assets.resolve_media_path("card_art/emojis/inv_goldenkey.png"))
        pool.append(game_assets.resolve_media_path("card_art/emojis/inv_silverkey.png"))
        pool.append(game_assets.resolve_media_path("card_art/emojis/inv_mixerticket.png"))
        return pool

    def _reset_ui(self):
        """Reset to ready state."""
        if self._reel_clock:
            self._reel_clock.cancel()
            self._reel_clock = None
        for ev in self._pending_clocks:
            try:
                ev.cancel()
            except Exception:
                pass
        self._pending_clocks.clear()
        self._spinning = False
        self._prize_container.opacity = 0
        self._stopped_reels = [False, False, False]
        self._spin_btn.disabled = False
        is_golden = self.key_type == "golden"
        key_name = "Golden Key" if is_golden else "Silver Key"
        self._spin_btn.text = f"SPIN! (1 {key_name})"
        # Reset reels to random images
        if is_golden:
            for i, reel_img in enumerate(self._reel_images):
                src = random.choice(self._full_pool)
                reel_img.source = src
                reel_img.reload()
                self._reel_states[i] = src
        else:
            # Silver key: pick random stops from strips
            for i, reel_img in enumerate(self._reel_images):
                strip = SILVER_KEY_REEL_STRIPS[i]
                sym = random.choice(strip)
                raw_src = SILVER_KEY_SYMBOL_ICONS.get(sym, "card_art/emojis/inv_pack.png")
                src = game_assets.resolve_media_path(raw_src)
                reel_img.source = src
                reel_img.reload()
                self._reel_states[i] = src
        self._check_keys()

    def _update_key_count(self):
        """Update the key counter label."""
        item_id = "golden_key" if self.key_type == "golden" else "silver_key"
        count = get_inventory_count(item_id)
        suffix = "s" if count != 1 else ""
        key_name = "Golden Keys" if self.key_type == "golden" else "Silver Keys"
        self._key_counter.text = f"{key_name}: {count}"

    def _check_keys(self):
        """Disable spin button if no keys."""
        item_id = "golden_key" if self.key_type == "golden" else "silver_key"
        count = get_inventory_count(item_id)
        if count <= 0:
            self._spin_btn.disabled = True
            self._spin_btn.text = "No Keys!"
            self._spin_btn.background_color = self._cfg["spin_button"]["disabled_color"]
        else:
            self._spin_btn.disabled = False
            self._spin_btn.background_color = self._cfg["spin_button"]["bg_color"]
            key_name = "Golden Key" if self.key_type == "golden" else "Silver Key"
            self._spin_btn.text = f"SPIN! (1 {key_name})"

    # ------------------------------------------------------------------
    # Spin Logic
    # ------------------------------------------------------------------

    def _on_spin(self, *_args):
        """Handle spin button press — dispatches to golden or silver mode."""
        if self._spinning:
            return

        item_id = "golden_key" if self.key_type == "golden" else "silver_key"
        if get_inventory_count(item_id) <= 0:
            self._check_keys()
            return

        # Consume the key
        remove_inventory_item(item_id, 1)
        self._update_key_count()

        # Reset reel state
        self._stopped_reels = [False, False, False]

        # Lock UI
        self._spinning = True
        self._spin_btn.disabled = True
        self._spin_btn.text = "Spinning..."
        self._prize_container.opacity = 0

        if self.key_type == "golden":
            self._spin_golden()
        else:
            self._spin_silver()

    # ── Golden Key spin ──────────────────────────────────────────────────

    def _spin_golden(self):
        """Golden Key: backend roll, all 3 reels land on winning icon."""
        self._prize_result = spin_golden_key()
        self._award_prize(self._prize_result)
        self._prize_icon_path = self._prize_result.get("icon_path", "")
        # Resolve at runtime (prize result may contain raw relative path from module-level constants)
        if self._prize_icon_path and not os.path.isabs(self._prize_icon_path):
            self._prize_icon_path = game_assets.resolve_media_path(self._prize_icon_path)

        timing = self._cfg["timing"]
        self._pending_clocks.clear()

        # All reels cycle through full pool
        self._reel_clock = Clock.schedule_interval(
            lambda dt: self._tick_reels(0, 1, 2, pool=self._full_pool),
            timing["reel_interval"],
        )

        # All 3 stop on the winning icon
        prize_src = self._prize_icon_path or ""
        ev = Clock.schedule_once(lambda dt: self._stop_reel(0, prize_src), timing["spin_duration"])
        self._pending_clocks.append(ev)
        ev = Clock.schedule_once(
            lambda dt: self._stop_reel(1, prize_src),
            timing["spin_duration"] + timing["reel_stagger"],
        )
        self._pending_clocks.append(ev)
        ev = Clock.schedule_once(
            lambda dt: self._stop_reel(2, prize_src),
            timing["spin_duration"] + 2 * timing["reel_stagger"],
        )
        self._pending_clocks.append(ev)

        # Reveal
        total_anim = timing["spin_duration"] + 2 * timing["reel_stagger"] + timing["reveal_delay"]
        ev = Clock.schedule_once(lambda dt: self._show_reveal(), total_anim)
        self._pending_clocks.append(ev)

    # ── Silver Key spin ──────────────────────────────────────────────────

    def _spin_silver(self):
        """Silver Key: reel stops drive the result; payline lookup."""
        # Determine prize and reel stops via backend math
        result = spin_silver_key()
        self._prize_result = result
        self._reel_stops = result.get("reel_stops", [0, 0, 0])
        self._reel_symbols = result.get("reel_symbols", ["P", "P", "P"])

        # Award prize if won
        if result.get("is_win"):
            self._award_prize(result)
        self._prize_icon_path = result.get("icon_path", "")

        timing = self._cfg["timing"]
        self._pending_clocks.clear()

        # Start reels cycling through their OWN strips
        self._reel_clock = Clock.schedule_interval(
            self._tick_silver_reels,
            timing["reel_interval"],
        )

        # Schedule stops: left → middle → right
        ev = Clock.schedule_once(
            lambda dt: self._stop_silver_reel(0),
            timing["spin_duration"],
        )
        self._pending_clocks.append(ev)
        ev = Clock.schedule_once(
            lambda dt: self._stop_silver_reel(1),
            timing["spin_duration"] + timing["reel_stagger"],
        )
        self._pending_clocks.append(ev)
        ev = Clock.schedule_once(
            lambda dt: self._stop_silver_reel(2),
            timing["spin_duration"] + 2 * timing["reel_stagger"],
        )
        self._pending_clocks.append(ev)

        # Reveal
        total_anim = timing["spin_duration"] + 2 * timing["reel_stagger"] + timing["reveal_delay"]
        ev = Clock.schedule_once(lambda dt: self._show_reveal(), total_anim)
        self._pending_clocks.append(ev)

    def _tick_silver_reels(self, dt):
        """Cycle silver key reels — each picks random symbol from its OWN strip."""
        for idx in range(3):
            if self._stopped_reels[idx]:
                continue
            strip = SILVER_KEY_REEL_STRIPS[idx]
            sym = random.choice(strip)
            raw_src = SILVER_KEY_SYMBOL_ICONS.get(sym, "card_art/emojis/inv_pack.png")
            src = game_assets.resolve_media_path(raw_src)
            self._reel_images[idx].source = src
            self._reel_images[idx].reload()
            self._reel_states[idx] = src

    def _stop_silver_reel(self, reel_idx):
        """Stop a silver key reel at its predetermined position."""
        stop_pos = self._reel_stops[reel_idx]
        sym = SILVER_KEY_REEL_STRIPS[reel_idx][stop_pos]
        raw_src = SILVER_KEY_SYMBOL_ICONS.get(sym, "card_art/emojis/inv_pack.png")
        src = game_assets.resolve_media_path(raw_src)
        self._reel_images[reel_idx].source = src
        self._reel_images[reel_idx].reload()
        self._reel_states[reel_idx] = src
        self._stopped_reels[reel_idx] = True

        if all(self._stopped_reels):
            if self._reel_clock:
                self._reel_clock.cancel()
                self._reel_clock = None

    # ── Shared reel helpers ──────────────────────────────────────────────

    def _tick_reels(self, *reel_indices, pool):
        """Cycle images only on non-stopped reels."""
        for idx in reel_indices:
            if idx < len(self._stopped_reels) and self._stopped_reels[idx]:
                continue
            src = random.choice(pool)
            self._reel_images[idx].source = src
            self._reel_images[idx].reload()
            self._reel_states[idx] = src

    def _stop_reel(self, reel_idx, prize_src):
        """Stop a golden key reel on the winning icon."""
        src = prize_src or ""
        if src:
            self._reel_images[reel_idx].source = src
            self._reel_images[reel_idx].reload()
        self._reel_states[reel_idx] = src
        self._stopped_reels[reel_idx] = True

        if all(self._stopped_reels):
            if self._reel_clock:
                self._reel_clock.cancel()
                self._reel_clock = None

    def _show_reveal(self):
        """Animate the prize reveal below the reels."""
        result = self._prize_result
        if not result:
            self._spinning = False
            self._spin_btn.disabled = False
            self._check_keys()
            return

        is_win = result.get("is_win", True)  # golden key always wins

        # Set icon and text
        if is_win:
            icon_path = result.get("icon_path", "")
            # Resolve icon path at runtime (module-level paths may be wrong in packaged mode)
            if icon_path and not os.path.isabs(icon_path):
                icon_path = game_assets.resolve_media_path(icon_path)
            if icon_path and os.path.exists(icon_path):
                self._prize_icon.source = icon_path
                self._prize_icon.opacity = 1
                self._prize_icon.reload()
            else:
                self._prize_icon.source = ""
                self._prize_icon.opacity = 0

            name = result.get("item_name", "Prize!")
            self._prize_label.text = f"You won: {name}!"
            self._prize_label.color = self._cfg["prize_reveal"]["color"]
        else:
            self._prize_icon.source = ""
            self._prize_icon.opacity = 0
            self._prize_label.text = "Better luck next time!"
            self._prize_label.color = (0.75, 0.70, 0.80, 1.0)

        # Fade in
        self._prize_container.opacity = 0
        fade_dur = self._cfg["timing"]["reveal_fade_in"]
        anim = Animation(opacity=1, duration=fade_dur, t="out_quad")
        anim.start(self._prize_container)

        # Unlock UI
        self._spinning = False
        self._spin_btn.disabled = False
        self._check_keys()

    # ------------------------------------------------------------------
    # Prize Awarding
    # ------------------------------------------------------------------

    def _award_prize(self, result):
        """Award the prize to the player. Handles multi-packs, keys, tickets."""
        item_id = result["item_id"]
        quantity = result.get("quantity", 1)
        tier = result.get("tier", 0)

        if item_id == "pack_standard":
            # Multi-pack awards: quantity is the number of packs
            add_inventory_item("pack_standard", quantity)

        elif item_id.startswith("gift_tier"):
            # Lucky Gift — add to inventory
            add_inventory_item(item_id, quantity)

        elif item_id == "silver_key":
            add_inventory_item("silver_key", quantity)

        elif item_id == "golden_key":
            add_inventory_item("golden_key", quantity)

        elif item_id == "mixer_bundle_ticket":
            add_inventory_item("mixer_bundle_ticket", quantity)

        elif item_id.startswith("heroine_"):
            try:
                cn = int(item_id.split("_")[1])
            except (ValueError, IndexError):
                cn = 0
            if cn > 0:
                add_cards_to_collection([cn])
                add_heroine_affection(cn, 10)

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    def go_back(self, *_args):
        """Return to inventory screen."""
        if self.manager:
            self.manager.current = "inventory"
