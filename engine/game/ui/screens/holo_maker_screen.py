"""
HoloMakerScreen -- build and apply holographic effects to owned cards.

Players spend Holo Tickets to customize a card's holo style:
pattern (4 overlays), RGB color tint, speed, and animation style.
A live preview updates in real-time as settings change.
"""

import os
import xml.etree.ElementTree as ET
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.slider import Slider
from kivy.uix.popup import Popup
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle

from card_economy import (
    load_player_progress, save_player_progress,
    get_holo_tickets, consume_holo_ticket,
    get_unlocked_items,
)
from holo_patterns_data import (
    HOLO_PATTERNS, HOLO_PATTERNS_BY_ID,
    ANIMATION_STYLES, ANIMATION_STYLES_BY_ID,
    DEFAULT_HOLO_CONFIG,
)
from game.ui.menu_button import BackMenuButton
from game.ui.layouts.holo_maker_layout import HOLO_MAKER_LAYOUT
import game_assets

from HoloAnimationPrototype import HoloOverlayWidget


def _load_owned_cards() -> list[dict]:
    """Return list of {card_number, name} for cards the player owns."""
    owned = {}
    try:
        data = game_assets.read_collection_xml()
        if data is not None:
            root = ET.fromstring(data)
            for node in root.findall("card"):
                qty = int(node.get("quantity", "0"))
                if qty > 0:
                    owned[int(node.get("card_number", "0"))] = qty
    except Exception:
        pass

    result = []
    try:
        root = ET.fromstring(game_assets.card_db_bytes())
        for card in root.findall("card"):
            num = int(card.findtext("card_number", "0"))
            if num in owned:
                name = card.findtext("name", f"Card #{num}")
                result.append({"card_number": num, "name": name})
    except Exception:
        pass

    result.sort(key=lambda c: c["card_number"])
    return result


def _get_card_art_path(card_number: int) -> str:
    """Return the file path for a card's art, or cardback as fallback."""
    path = game_assets.card_art_path(f"card_{card_number:03d}.png")
    if os.path.exists(path):
        return path
    fallback = game_assets.card_art_path("cardback.png")
    return fallback


def _load_existing_holo(card_number: int) -> dict | None:
    """Load existing holo config for a card from collection.xml, or None."""
    try:
        data = game_assets.read_collection_xml()
        if data is None:
            return None
        root = ET.fromstring(data)
        for node in root.findall("card"):
            if node.get("card_number") == str(card_number):
                if node.get("holo_pattern"):
                    return {
                        "pattern": node.get("holo_pattern", "1"),
                        "color_r": float(node.get("holo_color_r", "1.0")),
                        "color_g": float(node.get("holo_color_g", "1.0")),
                        "color_b": float(node.get("holo_color_b", "1.0")),
                        "speed": float(node.get("holo_speed", "1.0")),
                        "animation": node.get("holo_animation", "opacity_pulse"),
                        "opacity_min": float(node.get("holo_opacity_min", "0.35")),
                        "opacity_max": float(node.get("holo_opacity_max", "0.60")),
                        "opacity_fixed": float(node.get("holo_opacity_fixed", "0.50")),
                        "enabled": node.get("holo_enabled", "true").lower() == "true",
                    }
                return None
    except Exception:
        pass
    return None


def _save_holo_config(card_number: int, config: dict) -> None:
    """Write (or update) holo attributes on the card element in collection.xml."""
    import io
    try:
        data = game_assets.read_collection_xml()
        if data is None:
            return
        root = ET.fromstring(data)
        node = None
        for n in root.findall("card"):
            if n.get("card_number") == str(card_number):
                node = n
                break
        if node is None:
            return

        node.set("holo_pattern", config.get("pattern", "1"))
        node.set("holo_color_r", str(config.get("color_r", 1.0)))
        node.set("holo_color_g", str(config.get("color_g", 1.0)))
        node.set("holo_color_b", str(config.get("color_b", 1.0)))
        node.set("holo_speed", str(config.get("speed", 1.0)))
        node.set("holo_animation", config.get("animation", "opacity_pulse"))
        node.set("holo_opacity_min", str(config.get("opacity_min", 0.35)))
        node.set("holo_opacity_max", str(config.get("opacity_max", 0.60)))
        node.set("holo_opacity_fixed", str(config.get("opacity_fixed", 0.50)))
        node.set("holo_enabled", "true" if config.get("enabled", True) else "false")

        tree = ET.ElementTree(root)
        buf = io.BytesIO()
        tree.write(buf, encoding="utf-8", xml_declaration=True)
        game_assets.write_collection_xml(buf.getvalue())
    except Exception as e:
        print(f"[HoloMaker] Failed to save holo config: {e}")


class HoloMakerScreen(Screen):
    """Full-screen holo customization tool."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._cfg = HOLO_MAKER_LAYOUT

        self._cards = _load_owned_cards()
        self._current_card_index = 0
        self._selected_pattern = "1"
        self._color_r = 1.0
        self._color_g = 0.3
        self._color_b = 0.6
        self._speed = 1.0
        self._animation = "opacity_pulse"
        self._tickets = 0

        # Opacity parameters (live-slider-controlled, max 60%)
        self._opacity_min = 0.35
        self._opacity_max = 0.60
        self._opacity_fixed = 0.50

        self._preview_widget: HoloOverlayWidget | None = None
        self._pattern_buttons: list[tuple[str, Button]] = []
        self._anim_buttons: list[tuple[str, Button]] = []
        self._unlocked_patterns: set = set()

        # Opacity gauge containers (shown/hidden per animation style)
        self._pulse_opacity_box: BoxLayout | None = None
        self._rainbow_opacity_box: BoxLayout | None = None

        self._build_ui()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        self._root = FloatLayout(size_hint=(1, 1), pos=(0, 0))
        root = self._root

        # --- Background ---
        bg_cfg = self._cfg["background"]
        root.add_widget(Image(
            source=bg_cfg["source"], pos_hint=bg_cfg["pos_hint"],
            size_hint=bg_cfg["size_hint"], allow_stretch=bg_cfg["allow_stretch"],
            keep_ratio=bg_cfg["keep_ratio"],
        ))

        # --- Title ---
        title_area = self._cfg["title_area"]
        title_cfg = self._cfg["title"]
        root.add_widget(Label(
            text=title_cfg["text"], font_name=title_cfg["font_name"],
            font_size=title_cfg["font_size"], color=title_cfg["color"],
            pos_hint=title_area["pos_hint"], size_hint=title_area["size_hint"],
            halign="center", valign="middle",
        ))

        # --- Ticket display ---
        tl_cfg = self._cfg["ticket_label"]
        self._ticket_label = Label(
            text="Tickets: 0", font_size=tl_cfg["font_size"],
            color=tl_cfg["color"], pos_hint={"right": 0.95, "top": 0.98},
            size_hint=(0.2, 0.04), halign="right", valign="middle",
        )
        root.add_widget(self._ticket_label)

        # --- Back button ---
        back_area = self._cfg["back_button_area"]
        back_btn = BackMenuButton(
            text="Back", pos_hint=back_area["pos_hint"],
            size_hint=back_area["size_hint"],
        )
        back_btn.bind(on_release=self.go_back)
        root.add_widget(back_btn)

        # --- Preview area: add HoloOverlayWidget placeholder (created in _update_preview) ---
        preview_area = self._cfg["preview_area"]
        self._preview_container = FloatLayout(
            pos_hint=preview_area["pos_hint"],
            size_hint=preview_area["size_hint"],
        )
        root.add_widget(self._preview_container)

        # --- Controls area (right side) ---
        ctrl_area = self._cfg["controls_area"]
        ctrl = BoxLayout(
            orientation="vertical", pos_hint=ctrl_area["pos_hint"],
            size_hint=ctrl_area["size_hint"], spacing=8,
        )
        self._build_controls(ctrl)
        root.add_widget(ctrl)

        self.add_widget(root)

    def _build_controls(self, parent: BoxLayout):
        cfg = self._cfg

        # -- Card selector --
        cs_cfg = cfg["card_selector"]
        self._card_selector_row = BoxLayout(
            orientation="horizontal", spacing=8, size_hint_y=cs_cfg["size_hint_y"],
        )
        self._card_prev_btn = Button(
            text="<", font_size=cs_cfg["font_size"], size_hint_x=0.12,
            background_normal="", background_color=(0.22, 0.22, 0.35, 0.85),
            color=(0.9, 0.88, 0.85, 1),
        )
        self._card_prev_btn.bind(on_release=lambda _: self._change_card(-1))
        self._card_selector_row.add_widget(self._card_prev_btn)

        self._card_name_label = Label(
            text="No cards", font_size=cs_cfg["font_size"],
            color=(0.9, 0.88, 0.85, 1), halign="center", valign="middle",
        )
        self._card_selector_row.add_widget(self._card_name_label)

        self._card_next_btn = Button(
            text=">", font_size=cs_cfg["font_size"], size_hint_x=0.12,
            background_normal="", background_color=(0.22, 0.22, 0.35, 0.85),
            color=(0.9, 0.88, 0.85, 1),
        )
        self._card_next_btn.bind(on_release=lambda _: self._change_card(1))
        self._card_selector_row.add_widget(self._card_next_btn)
        parent.add_widget(self._card_selector_row)

        # -- Pattern selector (scrollable list, extendable to 20+ patterns) --
        pl_cfg = cfg["pattern_label"]
        parent.add_widget(Label(
            text="Pattern:", font_size=pl_cfg["font_size"], color=pl_cfg["color"],
            size_hint_y=0.04, halign="left", valign="bottom",
        ))
        ps_cfg = cfg["pattern_scroll"]
        scroll = ScrollView(
            size_hint=(1, None), size_hint_y=ps_cfg["size_hint_y"],
            do_scroll_x=False, do_scroll_y=True,
            bar_width=8, bar_color=(0.32, 0.45, 0.65, 0.6),
            bar_inactive_color=(0.18, 0.18, 0.28, 0.3),
            scroll_type=["bars", "content"],
        )
        grid = GridLayout(
            cols=ps_cfg["cols"], spacing=ps_cfg["spacing"],
            size_hint_y=None, row_default_height=ps_cfg["row_height"],
            size_hint_x=1,
        )
        grid.bind(minimum_height=grid.setter('height'))
        self._pattern_buttons = []
        for pat in HOLO_PATTERNS:
            pid = pat["id"]
            btn = Button(
                text=pat["name"], font_size=ps_cfg["font_size"],
                background_normal="", background_color=ps_cfg["bg_inactive"],
                color=ps_cfg["text_color"],
                size_hint_y=None, height=ps_cfg["row_height"],
            )
            btn.bind(on_release=lambda _, p=pat["id"]: self._on_pattern_change(p))
            self._pattern_buttons.append((pat["id"], btn))
            grid.add_widget(btn)
        scroll.add_widget(grid)
        parent.add_widget(scroll)

        # -- Color sliders (R/G/B) --
        cl_cfg = cfg["color_label"]
        sl_cfg = cfg["slider_label"]
        parent.add_widget(Label(
            text="Color:", font_size=cl_cfg["font_size"], color=cl_cfg["color"],
            size_hint_y=0.04, halign="left", valign="bottom",
        ))
        for label, attr in [("R", "_color_r"), ("G", "_color_g"), ("B", "_color_b")]:
            row = BoxLayout(orientation="horizontal", spacing=6, size_hint_y=0.06)
            row.add_widget(Label(
                text=label, font_size=sl_cfg["font_size"], color=sl_cfg["color"],
                size_hint_x=0.06, halign="center", valign="middle",
            ))
            slider = Slider(min=0.0, max=1.0, value=getattr(self, attr), step=0.01)
            slider.bind(value=lambda _, v, a=attr: self._on_color_change(a, v))
            setattr(self, f'{attr}_slider', slider)
            row.add_widget(slider)
            val_label = Label(
                text=f"{getattr(self, attr):.2f}", font_size=sl_cfg["font_size"],
                color=sl_cfg["color"], size_hint_x=0.1, halign="right", valign="middle",
            )
            setattr(self, f"_color_label_{attr}", val_label)
            row.add_widget(val_label)
            parent.add_widget(row)

        # -- Speed slider --
        sp_cfg = cfg["speed_label"]
        parent.add_widget(Label(
            text="Speed:", font_size=sp_cfg["font_size"], color=sp_cfg["color"],
            size_hint_y=0.04, halign="left", valign="bottom",
        ))
        speed_row = BoxLayout(orientation="horizontal", spacing=6, size_hint_y=0.06)
        speed_row.add_widget(Label(
            text="Slow", font_size=sl_cfg["font_size"], color=sl_cfg["color"],
            size_hint_x=0.1, halign="left", valign="middle",
        ))
        self._speed_slider = Slider(min=0.25, max=3.0, value=1.0, step=0.01)
        self._speed_slider.bind(value=lambda _, v: self._on_speed_change(v))
        speed_row.add_widget(self._speed_slider)
        speed_row.add_widget(Label(
            text="Fast", font_size=sl_cfg["font_size"], color=sl_cfg["color"],
            size_hint_x=0.1, halign="right", valign="middle",
        ))
        parent.add_widget(speed_row)

        # -- Opacity controls (pulse styles: min/max; rainbow: single, max 60%) --
        # Container for pulse-style opacity (min + max sliders)
        self._pulse_opacity_box = BoxLayout(
            orientation="vertical", spacing=2, size_hint_y=0.13,
        )
        plabel = Label(
            text="Opacity:", font_size=cl_cfg["font_size"], color=cl_cfg["color"],
            size_hint_y=0.25, halign="left", valign="bottom",
        )
        self._pulse_opacity_box.add_widget(plabel)
        pulse_row = BoxLayout(orientation="horizontal", spacing=10)
        # Min slider
        min_col = BoxLayout(orientation="vertical", spacing=1)
        self._opacity_min_label = Label(
            text=f"Min: 0.35", font_size="11sp", size_hint_y=0.3,
            color=(0.7, 0.7, 0.75, 1),
        )
        self._opacity_min_slider = Slider(min=0.0, max=0.60, value=0.35, step=0.01, size_hint_y=0.7)
        self._opacity_min_slider.bind(value=lambda _, v: self._on_opacity_min_change(v))
        min_col.add_widget(self._opacity_min_label)
        min_col.add_widget(self._opacity_min_slider)
        pulse_row.add_widget(min_col)
        # Max slider
        max_col = BoxLayout(orientation="vertical", spacing=1)
        self._opacity_max_label = Label(
            text=f"Max: 0.60", font_size="11sp", size_hint_y=0.3,
            color=(0.7, 0.7, 0.75, 1),
        )
        self._opacity_max_slider = Slider(min=0.0, max=0.60, value=0.60, step=0.01, size_hint_y=0.7)
        self._opacity_max_slider.bind(value=lambda _, v: self._on_opacity_max_change(v))
        max_col.add_widget(self._opacity_max_label)
        max_col.add_widget(self._opacity_max_slider)
        pulse_row.add_widget(max_col)
        self._pulse_opacity_box.add_widget(pulse_row)
        parent.add_widget(self._pulse_opacity_box)

        # Container for rainbow-cycle opacity (single slider, hidden by default)
        self._rainbow_opacity_box = BoxLayout(
            orientation="vertical", spacing=2, size_hint_y=0.13,
            opacity=0, disabled=True,
        )
        rlabel = Label(
            text="Opacity:", font_size=cl_cfg["font_size"], color=cl_cfg["color"],
            size_hint_y=0.4, halign="left", valign="bottom",
        )
        self._rainbow_opacity_box.add_widget(rlabel)
        self._opacity_fixed_label = Label(
            text=f"Opacity: 0.50", font_size="11sp", size_hint_y=0.25,
            color=(0.7, 0.7, 0.75, 1),
        )
        self._opacity_fixed_slider = Slider(min=0.0, max=0.60, value=0.50, step=0.01, size_hint_y=0.35)
        self._opacity_fixed_slider.bind(value=lambda _, v: self._on_opacity_fixed_change(v))
        self._rainbow_opacity_box.add_widget(self._opacity_fixed_label)
        self._rainbow_opacity_box.add_widget(self._opacity_fixed_slider)
        parent.add_widget(self._rainbow_opacity_box)

        # -- Animation style selector --
        al_cfg = cfg["animation_label"]
        parent.add_widget(Label(
            text="Animation:", font_size=al_cfg["font_size"], color=al_cfg["color"],
            size_hint_y=0.04, halign="left", valign="bottom",
        ))
        ab_cfg = cfg["animation_button"]
        anim_row = BoxLayout(orientation="horizontal", spacing=8, size_hint_y=0.07)
        self._anim_buttons = []
        for ani in ANIMATION_STYLES:
            btn = Button(
                text=ani["name"], font_size=ab_cfg["font_size"],
                background_normal="", background_color=ab_cfg["bg_inactive"],
                color=ab_cfg["text_color"],
            )
            btn.bind(on_release=lambda _, a=ani["id"]: self._on_animation_change(a))
            self._anim_buttons.append((ani["id"], btn))
            anim_row.add_widget(btn)
        parent.add_widget(anim_row)

        # -- Apply button --
        ap_cfg = cfg["apply_button"]
        self._apply_btn = Button(
            text="Apply Holo", font_size=ap_cfg["font_size"],
            size_hint_y=0.08, background_normal="",
            background_color=ap_cfg["bg_disabled"],
            color=ap_cfg["text_disabled"], disabled=True,
        )
        self._apply_btn.bind(on_release=lambda _: self._show_apply_confirm())
        parent.add_widget(self._apply_btn)

        # Cost hint
        self._cost_label = Label(
            text="Cost: 1 Holo Ticket  |  You have: 0 tickets",
            font_size="12sp", size_hint_y=0.04,
            color=(0.6, 0.6, 0.65, 1), halign="center", valign="top",
        )
        parent.add_widget(self._cost_label)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def pre_select_card(self, card_number: int) -> None:
        """Queue a card to be selected on the next on_enter.

        Called by other screens (e.g. Card Collection) to navigate here
        with a specific card pre-selected.
        """
        # Refresh cards list
        self._cards = _load_owned_cards()
        for i, card in enumerate(self._cards):
            if card['card_number'] == card_number:
                self._current_card_index = i
                return
        # Card not found — leave at current index

    def _cleanup_preview(self):
        """Stop HoloOverlayWidget's animation clock and clear reference."""
        if self._preview_widget:
            self._preview_widget.cleanup()
            self._preview_widget = None

    def go_back(self, instance):
        self._cleanup_preview()
        self._preview_container.clear_widgets()
        self.manager.current = "progress_unlockables"

    def _is_pattern_locked(self, pattern_id: str) -> bool:
        """Return True if the holo pattern is locked and must be unlocked via gifting."""
        pattern_num = int(pattern_id) if pattern_id.isdigit() else 0
        if pattern_num <= 6:
            return False  # patterns 1-6 are always free
        key = f"holo_pattern_{pattern_id}"
        return key not in self._unlocked_patterns

    def on_enter(self, *args):
        self._tickets = get_holo_tickets()
        self._ticket_label.text = f"Tickets: {self._tickets}"
        self._unlocked_patterns = get_unlocked_items()
        self._cards = _load_owned_cards()
        if not self._cards:
            self._current_card_index = -1
            self._card_name_label.text = "No owned cards"
            self._card_prev_btn.disabled = True
            self._card_next_btn.disabled = True
            self._apply_btn.disabled = True
            return

        self._current_card_index = min(self._current_card_index, len(self._cards) - 1)
        if self._current_card_index < 0:
            self._current_card_index = 0
        self._load_card_config()
        self._update_preview()
        self._update_apply_button()

    def on_leave(self, *args):
        self._cleanup_preview()
        self._preview_container.clear_widgets()

    # ------------------------------------------------------------------
    # Card switching
    # ------------------------------------------------------------------

    def _change_card(self, delta: int):
        if not self._cards:
            return
        self._current_card_index = (self._current_card_index + delta) % len(self._cards)
        self._load_card_config()
        self._update_preview()

    def _load_card_config(self):
        """Load existing holo config for the current card (or defaults)."""
        if not self._cards:
            return
        card = self._cards[self._current_card_index]
        self._card_name_label.text = f"Card #{card['card_number']} — {card['name']}"

        existing = _load_existing_holo(card["card_number"])
        if existing:
            self._selected_pattern = existing.get("pattern", "1")
            self._color_r = existing.get("color_r", 1.0)
            self._color_g = existing.get("color_g", 1.0)
            self._color_b = existing.get("color_b", 1.0)
            self._speed = existing.get("speed", 1.0)
            self._animation = existing.get("animation", "opacity_pulse")
            self._opacity_min = existing.get("opacity_min", 0.35)
            self._opacity_max = existing.get("opacity_max", 0.60)
            self._opacity_fixed = existing.get("opacity_fixed", 0.50)
        else:
            self._selected_pattern = "1"
            self._color_r = 1.0
            self._color_g = 0.3
            self._color_b = 0.6
            self._speed = 1.0
            self._animation = "opacity_pulse"
            self._opacity_min = 0.35
            self._opacity_max = 0.60
            self._opacity_fixed = 0.50

        self._update_controls()
        self._update_opacity_visibility()

    # ------------------------------------------------------------------
    # Control updates
    # ------------------------------------------------------------------

    def _update_controls(self):
        """Sync all UI controls (buttons, sliders, labels) to current state."""
        # Pattern buttons — handle locked/unlocked/selected states
        cfg = self._cfg
        for pid, btn in self._pattern_buttons:
            locked = self._is_pattern_locked(pid)
            # Show LOCKED prefix for locked patterns (keep buttons enabled so clicks register)
            btn.text = f"[LOCKED] {pid}" if locked else pid
            if locked:
                btn.background_color = cfg["pattern_scroll"]["bg_locked"] \
                    if "bg_locked" in cfg.get("pattern_scroll", {}) else (0.12, 0.10, 0.18, 0.70)
                btn.color = (0.88, 0.30, 0.25, 1.0)  # bright red for visibility
                # Not disabled — on_release still fires so _on_pattern_change shows the toast
            elif pid == self._selected_pattern:
                btn.background_color = cfg["pattern_scroll"]["bg_active"]
                btn.color = cfg["pattern_scroll"]["text_color"]
                btn.disabled = False
            else:
                btn.background_color = cfg["pattern_scroll"]["bg_inactive"]
                btn.color = cfg["pattern_scroll"]["text_color"]
                btn.disabled = False
        # Animation buttons
        for aid, btn in self._anim_buttons:
            btn.background_color = (
                self._cfg["animation_button"]["bg_active"] if aid == self._animation
                else self._cfg["animation_button"]["bg_inactive"]
            )
        # Sliders and labels — sync to loaded values
        if hasattr(self, '_speed_slider'):
            self._speed_slider.value = self._speed
        if hasattr(self, '_opacity_min_slider'):
            self._opacity_min_slider.value = self._opacity_min
            self._opacity_min_label.text = f"Min: {self._opacity_min:.2f}"
        if hasattr(self, '_opacity_max_slider'):
            self._opacity_max_slider.value = self._opacity_max
            self._opacity_max_label.text = f"Max: {self._opacity_max:.2f}"
        if hasattr(self, '_opacity_fixed_slider'):
            self._opacity_fixed_slider.value = self._opacity_fixed
            self._opacity_fixed_label.text = f"Opacity: {self._opacity_fixed:.2f}"
        # Color sliders and labels
        for attr, label_attr in [("_color_r", "_color_label__color_r"),
                                  ("_color_g", "_color_label__color_g"),
                                  ("_color_b", "_color_label__color_b")]:
            if hasattr(self, f'{attr}_slider'):
                getattr(self, f'{attr}_slider').value = getattr(self, attr)
            label = getattr(self, label_attr, None)
            if label:
                label.text = f"{getattr(self, attr):.2f}"

    # ------------------------------------------------------------------
    # Preview
    # ------------------------------------------------------------------

    def _update_preview(self):
        """Rebuild the live preview with current settings."""
        if self._preview_widget:
            self._preview_widget.cleanup()
            self._preview_container.clear_widgets()
            self._preview_widget = None

        if self._current_card_index < 0 or not self._cards:
            return

        card = self._cards[self._current_card_index]
        card_art = _get_card_art_path(card["card_number"])
        pattern = HOLO_PATTERNS_BY_ID.get(self._selected_pattern, HOLO_PATTERNS_BY_ID["1"])
        overlay_path = pattern.get("overlay_path", "")
        # Resolve through game_assets so it points to temp cache in packaged builds
        resolved = game_assets.resolve_media_path(overlay_path) if overlay_path else ""
        if not os.path.exists(resolved):
            fallback = HOLO_PATTERNS_BY_ID["1"]["overlay_path"]
            overlay_path = game_assets.resolve_media_path(fallback) if fallback else fallback
        else:
            overlay_path = resolved

        card_size = (640, 860)
        # HoloOverlayWidget now inherits from RelativeLayout (not FloatLayout),
        # so children render relative to the widget's position.  pos_hint works.
        self._preview_widget = HoloOverlayWidget(
            card_source=card_art,
            overlay_source=overlay_path,
            animation_style=self._animation,
            speed=self._speed,
            card_size=card_size,
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )
        # Apply current opacity settings
        self._preview_widget.opacity_min = self._opacity_min
        self._preview_widget.opacity_max = self._opacity_max
        self._preview_widget.opacity_fixed = self._opacity_fixed
        # Apply RGB tint for rainbow cycle
        if self._animation == "rainbow_cycle":
            self._preview_widget.tint_color = (self._color_r, self._color_g, self._color_b)

        self._preview_container.add_widget(self._preview_widget)

    # _preview_tick, _hsv_to_rgb removed — HoloOverlayWidget handles animation now

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------

    def _on_pattern_change(self, pattern_id: str):
        if self._is_pattern_locked(pattern_id):
            self._show_toast("LOCKED: Reach 66% affection with a heroine to unlock!")
            return
        self._selected_pattern = pattern_id
        self._update_controls()
        self._update_preview()

    def _on_color_change(self, attr: str, value: float):
        setattr(self, attr, value)
        label = getattr(self, f"_color_label_{attr}", None)
        if label:
            label.text = f"{value:.2f}"
        # Wire RGB tint to HoloOverlayWidget (rainbow cycle only)
        if self._preview_widget and self._animation == "rainbow_cycle":
            self._preview_widget.tint_color = (self._color_r, self._color_g, self._color_b)

    def _on_speed_change(self, value: float):
        self._speed = value
        if self._preview_widget:
            self._preview_widget.speed = value

    def _on_animation_change(self, anim_id: str):
        self._animation = anim_id
        self._update_controls()
        self._update_opacity_visibility()
        if self._preview_widget:
            self._preview_widget.set_style(anim_id)
            if anim_id == "rainbow_cycle":
                self._preview_widget.tint_color = (self._color_r, self._color_g, self._color_b)
            else:
                self._preview_widget.tint_color = None

    def _on_opacity_min_change(self, value: float):
        self._opacity_min = min(value, self._opacity_max)
        self._opacity_min_label.text = f"Min: {self._opacity_min:.2f}"
        if self._preview_widget:
            self._preview_widget.opacity_min = self._opacity_min

    def _on_opacity_max_change(self, value: float):
        self._opacity_max = max(value, self._opacity_min)
        self._opacity_max_label.text = f"Max: {self._opacity_max:.2f}"
        if self._preview_widget:
            self._preview_widget.opacity_max = self._opacity_max

    def _on_opacity_fixed_change(self, value: float):
        self._opacity_fixed = value
        self._opacity_fixed_label.text = f"Opacity: {self._opacity_fixed:.2f}"
        if self._preview_widget:
            self._preview_widget.opacity_fixed = self._opacity_fixed

    def _update_opacity_visibility(self):
        """Show/hide the correct opacity controls for the current animation style."""
        if self._pulse_opacity_box is None or self._rainbow_opacity_box is None:
            return
        if self._animation == "rainbow_cycle":
            self._pulse_opacity_box.opacity = 0
            self._pulse_opacity_box.disabled = True
            self._pulse_opacity_box.size_hint_y = None
            self._pulse_opacity_box.height = 0
            self._rainbow_opacity_box.opacity = 1
            self._rainbow_opacity_box.disabled = False
            self._rainbow_opacity_box.size_hint_y = 0.13
        else:
            self._pulse_opacity_box.opacity = 1
            self._pulse_opacity_box.disabled = False
            self._pulse_opacity_box.size_hint_y = 0.13
            self._rainbow_opacity_box.opacity = 0
            self._rainbow_opacity_box.disabled = True
            self._rainbow_opacity_box.size_hint_y = None
            self._rainbow_opacity_box.height = 0

    # ------------------------------------------------------------------
    # Apply
    # ------------------------------------------------------------------

    def _update_apply_button(self):
        can_apply = self._tickets > 0 and self._current_card_index >= 0
        ap_cfg = self._cfg["apply_button"]
        self._apply_btn.text = "Apply Holo" if can_apply else "Need Ticket"
        self._apply_btn.background_color = (
            ap_cfg["bg_color"] if can_apply else ap_cfg["bg_disabled"]
        )
        self._apply_btn.color = (
            ap_cfg["text_color"] if can_apply else ap_cfg["text_disabled"]
        )
        self._apply_btn.disabled = not can_apply
        self._cost_label.text = (
            f"Cost: 1 Holo Ticket  |  You have: {self._tickets} ticket"
            f"{'s' if self._tickets != 1 else ''}"
        )

    def _show_apply_confirm(self):
        if self._tickets <= 0 or self._current_card_index < 0:
            return

        card = self._cards[self._current_card_index]
        pattern = HOLO_PATTERNS_BY_ID.get(self._selected_pattern, {})
        popup_cfg = self._cfg["confirmation_popup"]

        content = BoxLayout(
            orientation="vertical", padding=popup_cfg["padding"],
            spacing=popup_cfg["spacing"],
        )
        content.add_widget(Label(
            text=f"Apply {pattern.get('name', 'Holo')} holo to\n"
                 f"Card #{card['card_number']} — {card['name']}?\n\n"
                 f"This will consume 1 Holo Ticket.",
            font_size=popup_cfg["text_font_size"], color=popup_cfg["text_color"],
            halign="center", valign="middle",
        ))

        buttons = BoxLayout(orientation="horizontal", spacing=10, size_hint_y=None, height=55)
        cancel_btn = Button(
            text="Cancel", background_normal="",
            background_color=popup_cfg["cancel_bg"], color=(1, 1, 1, 1),
        )
        confirm_btn = Button(
            text="Confirm", background_normal="",
            background_color=popup_cfg["confirm_bg"], color=(1, 1, 1, 1),
        )
        popup = Popup(
            title=popup_cfg["title"], content=content,
            size_hint=popup_cfg["size_hint"], auto_dismiss=False,
        )
        cancel_btn.bind(on_release=popup.dismiss)
        confirm_btn.bind(on_release=lambda *_: self._apply_holo(card, popup))
        buttons.add_widget(cancel_btn)
        buttons.add_widget(confirm_btn)
        content.add_widget(buttons)
        popup.open()

    def _apply_holo(self, card: dict, popup: Popup):
        popup.dismiss()

        if not consume_holo_ticket():
            self._show_toast("No Holo Tickets available!")
            return

        config = {
            "pattern": self._selected_pattern,
            "color_r": self._color_r,
            "color_g": self._color_g,
            "color_b": self._color_b,
            "speed": self._speed,
            "animation": self._animation,
            "opacity_min": self._opacity_min,
            "opacity_max": self._opacity_max,
            "opacity_fixed": self._opacity_fixed,
            "enabled": True,
        }
        _save_holo_config(card["card_number"], config)

        self._tickets = get_holo_tickets()
        self._ticket_label.text = f"Tickets: {self._tickets}"
        self._update_apply_button()

        self._show_toast(f"Holo applied to Card #{card['card_number']}!")

    def _show_toast(self, message: str):
        toast_cfg = self._cfg["toast"]
        toast = Label(
            text=message, font_size=toast_cfg["font_size"],
            color=toast_cfg["text_color"], size_hint=(None, None),
            height=45, halign="center", valign="middle",
            pos_hint={"center_x": 0.5, "top": 0.9},
        )
        toast.bind(texture_size=lambda inst, val: setattr(inst, "width", val[0] + 30))
        from kivy.graphics import Color as KColor, Rectangle as KRect
        with toast.canvas.before:
            KColor(*toast_cfg["bg_color"])
            toast._toast_bg = KRect(pos=toast.pos, size=toast.size)
            toast.bind(
                pos=lambda i, _v: setattr(i._toast_bg, "pos", i.pos),
                size=lambda i, _v: setattr(i._toast_bg, "size", i.size),
            )
        self.add_widget(toast)
        Clock.schedule_once(lambda dt: self.remove_widget(toast), toast_cfg["duration"])
