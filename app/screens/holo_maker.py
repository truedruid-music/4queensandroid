"""Holo Maker: pick an owned card and apply a holographic style.

The desktop Holo Maker has a live preview, 36 pattern overlays, three
animation styles, a speed slider, opacity controls and an RGB tint for the
Rainbow Cycle. Each Apply spends one Holo Ticket; a card can have one active
style at a time. The same settings are stored on the card's entry in
collection.xml, and the pulled-up card shows the overlay.
"""

from __future__ import annotations

import os

from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.slider import Slider
from kivy.uix.widget import Widget

from app import data, haptics, theme
from app.kit import Chip, Label, Panel, PrimaryButton, Tappable, Title
from app.screens.base import BaseScreen

CARD_RATIO = 360 / 640
CARD_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "assets", "cards",
)

ANIMATIONS = (
    ("opacity_pulse", "PULSE",
     "Overlay fades in and out like breathing."),
    ("scroll_opacity", "SCROLL",
     "Overlay drifts diagonally while pulsing."),
    ("rainbow_cycle", "RAINBOW",
     "Fixed overlay with a rainbow colour tint."),
)

# The opacity controls run from 20% to 90%.
OPACITY_MIN = 0.20
OPACITY_MAX = 0.90


def _opacity(value, fallback: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = fallback
    return max(OPACITY_MIN, min(OPACITY_MAX, number))


def _face_path(number) -> str:
    try:
        path = os.path.join(CARD_DIR, f"{int(number)}.jpg")
    except (TypeError, ValueError):
        return ""
    return path if os.path.exists(path) else ""


class PatternButton(Tappable):
    """One holo pattern cell in the 6-wide grid."""

    def __init__(self, pattern_id, on_tap=None, **kwargs):
        self.pattern_id = str(pattern_id)
        self.on_tap = on_tap
        self._selected = False
        self._locked = False
        kwargs.setdefault("size_hint", (1, None))
        kwargs.setdefault("height", dp(44))
        kwargs.setdefault("padding", [0, 0])
        kwargs.setdefault("colour", theme.BG_SOFT)
        kwargs.setdefault("border", theme.LINE)
        super().__init__(**kwargs)
        self._label = Label(text=self.pattern_id, size=theme.FONT_SMALL,
                            colour=theme.TEXT, halign="center")
        self.add_widget(self._label)

    def set_state(self, selected: bool, locked: bool) -> None:
        self._selected = bool(selected)
        self._locked = bool(locked)
        if self._locked:
            self.set_colour(theme.BG)
            self.set_border(theme.LINE)
            self._label.color = theme.DIM
        elif self._selected:
            self.set_colour(theme.PANEL_2)
            self.set_border(theme.GOLD)
            self._label.color = theme.GOLD
        else:
            self.set_colour(theme.BG_SOFT)
            self.set_border(theme.LINE)
            self._label.color = theme.TEXT

    def press_look(self):
        self.set_colour(theme.PANEL_3)

    def rest_look(self):
        self.set_state(self._selected, self._locked)

    def tap_action(self):
        if self.on_tap:
            self.on_tap(self.pattern_id)


class ApplySheet(Widget):
    """One last question before a Holo Ticket is spent."""

    def __init__(self, on_cancel, on_confirm, **kwargs):
        super().__init__(**kwargs)
        self._on_cancel = on_cancel
        self._on_confirm = on_confirm
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.88)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(16), dp(14)], spacing=dp(8))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(8))
        head.add_widget(Chip(text="APPLY HOLO", colour=theme.GOLD))
        head.add_widget(Label(text="", size=theme.FONT_MICRO))
        close = Chip(text="Cancel", colour=theme.MUTED)
        close.bind(on_touch_down=self._tap_cancel)
        head.add_widget(close)
        self._panel.add_widget(head)

        self._title = Title(text="Spend a Holo Ticket?", size=theme.FONT_HEADING,
                            size_hint_y=None, height=dp(28), shorten=True)
        self._panel.add_widget(self._title)

        self._note = Label(text="", size=theme.FONT_SMALL, colour=theme.MUTED,
                           wrap=True, halign="left", size_hint_y=None,
                           height=dp(54), valign="top")
        self._panel.add_widget(self._note)

        self._panel.add_widget(PrimaryButton(
            text="USE 1 TICKET", on_tap=lambda _b: self._on_confirm()))
        self._panel.add_widget(PrimaryButton(
            text="CANCEL", accent=False, on_tap=lambda _b: self._on_cancel()))

    def show(self, card: dict, pattern_id: str, tickets: int) -> "ApplySheet":
        self._note.text = (
            f"Apply pattern {pattern_id} to {card.get('name', 'this card')} "
            f"(card {card.get('number', '?')})? "
            f"This consumes 1 of your {tickets} Holo Ticket"
            f"{'s' if tickets != 1 else ''}."
        )
        return self

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        height = min(self.height * 0.42, dp(300))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def _tap_cancel(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            self._on_cancel()
        return True

    def on_touch_down(self, touch):
        super().on_touch_down(touch)
        return True


class _ControlGroup(BoxLayout):
    """A group of controls that takes no room and no touch while it is hidden.

    A Kivy BoxLayout does not clip: the children of a 0-height box keep their
    own boxes, so hidden sliders still caught taps meant for the visible rows.
    """

    def on_touch_down(self, touch):
        if self.height <= 0:
            return False
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self.height <= 0:
            return False
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if self.height <= 0:
            return False
        return super().on_touch_up(touch)


def _slider_row(title: str, minimum: float, maximum: float, value: float,
                step: float, on_change):
    """A labelled slider in a panel. Returns (panel, slider, value label)."""
    panel = Panel(size_hint_y=None, height=dp(56), padding=[dp(10), dp(4)],
                  spacing=0)
    row = BoxLayout(orientation="horizontal", spacing=dp(6))
    row.add_widget(Label(text=title, size=theme.FONT_SMALL, colour=theme.MUTED,
                         size_hint_x=None, width=dp(70), shorten=True))
    slider = Slider(min=minimum, max=maximum, value=value, step=step)
    row.add_widget(slider)
    value_label = Label(text="", size=theme.FONT_MICRO, colour=theme.GOLD,
                        size_hint_x=None, width=dp(42), halign="right")
    row.add_widget(value_label)
    panel.add_widget(row)
    slider.bind(value=lambda _s, v: on_change(v, value_label))
    return panel, slider, value_label


class HoloMakerScreen(BaseScreen):
    heading = "Holo Maker"
    back_target = "cards"

    def __init__(self, nav=None, **kwargs):
        self._cards: list[dict] = []
        self._index = 0
        self._patterns: list[dict] = []
        self._pattern_buttons: dict[str, PatternButton] = {}
        self._anim_buttons: dict[str, PrimaryButton] = {}
        self._anim = "opacity_pulse"
        self._color = [1.0, 0.3, 0.6]
        self._speed = 1.0
        self._opacity_min = 0.35
        self._opacity_max = 0.60
        self._opacity_fixed = 0.50
        self._pattern_id = "1"
        self._tickets = 0
        self._loading = False
        self._preview_holo = None
        self._sheet = None
        self._pending_card = None
        super().__init__(nav=nav, **kwargs)

    def prepare(self, card_number=None, **_):
        if card_number is not None:
            try:
                self._pending_card = int(card_number)
            except (TypeError, ValueError):
                pass

    # ── building ───────────────────────────────────────────────────────────
    def build(self) -> None:
        self._loading = True
        self._pattern_buttons = {}
        self._anim_buttons = {}

        # Preview card: the face and the animated overlay in one fixed stage.
        self.section("PREVIEW")
        stage_panel = Panel(size_hint_y=None, height=dp(316),
                            padding=[dp(8), dp(8)])
        self._stage = Widget(size_hint_y=None, height=dp(300))
        self._stage.bind(pos=self._on_stage, size=self._on_stage)
        self._face = Image(fit_mode="contain")
        self._stage.add_widget(self._face)
        stage_panel.add_widget(self._stage)
        self.body.add_widget(stage_panel)

        # Card picker.
        self.section("CARD")
        picker = Panel(size_hint_y=None, height=dp(92), padding=[dp(10), dp(8)],
                       spacing=dp(2))
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        prev = PrimaryButton(text="<", accent=False,
                             on_tap=lambda _b: self._step_card(-1))
        prev.size_hint = (None, None)
        prev.size = (dp(52), dp(48))
        row.add_widget(prev)
        self._card_name = Label(text="", size=theme.FONT_BODY, halign="center",
                                shorten=True)
        row.add_widget(self._card_name)
        nxt = PrimaryButton(text=">", accent=False,
                            on_tap=lambda _b: self._step_card(1))
        nxt.size_hint = (None, None)
        nxt.size = (dp(52), dp(48))
        row.add_widget(nxt)
        picker.add_widget(row)
        self._card_note = Label(text="", size=theme.FONT_MICRO,
                                colour=theme.MUTED, size_hint_y=None,
                                height=dp(18), shorten=True)
        picker.add_widget(self._card_note)
        self.body.add_widget(picker)

        # Pattern grid: 36 cells, 6 wide.
        self.section("PATTERN")
        self._pattern_note = Label(
            text="Patterns 1-6 are free. 7+ come from a heroine reward at 66%.",
            size=theme.FONT_MICRO, colour=theme.MUTED, size_hint_y=None,
            height=dp(18), shorten=True)
        self.body.add_widget(self._pattern_note)
        patterns = data.holo_patterns()
        self._patterns = patterns
        cols = 6
        rows = max(1, (len(patterns) + cols - 1) // cols)
        grid = GridLayout(cols=cols, spacing=dp(4), size_hint_y=None,
                          height=dp(rows * 44 + (rows - 1) * 4))
        for pattern in patterns:
            pid = str(pattern["id"])
            button = PatternButton(pid, on_tap=self._on_pattern)
            button.set_state(pid == self._pattern_id, bool(pattern.get("locked")))
            self._pattern_buttons[pid] = button
            grid.add_widget(button)
        pattern_panel = Panel(size_hint_y=None,
                              height=dp(rows * 44 + (rows - 1) * 4 + 16),
                              padding=[dp(8), dp(8)])
        pattern_panel.add_widget(grid)
        self.body.add_widget(pattern_panel)

        # Animation style.
        self.section("ANIMATION")
        anim_row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(6))
        for key, label, _desc in ANIMATIONS:
            button = PrimaryButton(text=label, accent=False,
                                   on_tap=lambda _b, key=key: self._set_animation(key))
            anim_row.add_widget(button)
            self._anim_buttons[key] = button
        self.body.add_widget(anim_row)
        self._anim_desc = Label(text="", size=theme.FONT_MICRO,
                                colour=theme.MUTED, size_hint_y=None,
                                height=dp(18), shorten=True)
        self.body.add_widget(self._anim_desc)

        # Style controls: speed, opacity, RGB tint.
        self.section("STYLE")
        speed_panel, self._speed_slider, self._speed_value = _slider_row(
            "Speed", 0.25, 3.0, self._speed, 0.01, self._on_speed)
        self.body.add_widget(speed_panel)

        self._opacity_box = _ControlGroup(orientation="vertical",
                                          size_hint_y=None, spacing=dp(6))
        min_panel, self._min_slider, self._min_value = _slider_row(
            "Min", OPACITY_MIN, OPACITY_MAX, self._opacity_min, 0.01,
            self._on_opacity_min)
        max_panel, self._max_slider, self._max_value = _slider_row(
            "Max", OPACITY_MIN, OPACITY_MAX, self._opacity_max, 0.01,
            self._on_opacity_max)
        self._opacity_box.add_widget(min_panel)
        self._opacity_box.add_widget(max_panel)
        self._opacity_box.height = dp(56 * 2 + 6)
        self.body.add_widget(self._opacity_box)

        self._fixed_box = _ControlGroup(orientation="vertical",
                                        size_hint_y=None, spacing=dp(6))
        fixed_panel, self._fixed_slider, self._fixed_value = _slider_row(
            "Opacity", OPACITY_MIN, OPACITY_MAX, self._opacity_fixed, 0.01,
            self._on_opacity_fixed)
        self._fixed_box.add_widget(fixed_panel)
        self.body.add_widget(self._fixed_box)

        self._tint_box = _ControlGroup(orientation="vertical",
                                       size_hint_y=None, spacing=dp(6))
        rgb_sliders = []
        for idx, (title, letter) in enumerate((("Red", "R"), ("Green", "G"),
                                               ("Blue", "B"))):
            panel, slider, value_label = _slider_row(
                title, 0.0, 1.0, self._color[idx], 0.01,
                lambda v, lbl, idx=idx: self._on_color(idx, v, lbl))
            self._tint_box.add_widget(panel)
            rgb_sliders.append((slider, value_label, idx))
        self._rgb_sliders = rgb_sliders
        self._tint_box.height = dp(56 * 3 + 12)
        self.body.add_widget(self._tint_box)

        # Footer: tickets, test grant, Apply.
        footer_panel = Panel(size_hint_y=None, height=dp(112),
                             padding=[dp(10), dp(8)], spacing=dp(6))
        top = BoxLayout(size_hint_y=None, height=dp(28), spacing=dp(8))
        self._ticket_line = Label(text="", size=theme.FONT_SMALL,
                                  colour=theme.MUTED, shorten=True)
        top.add_widget(self._ticket_line)
        test_chip = Chip(text="TEST +1", colour=theme.MUTED,
                         min_height=dp(28))
        test_chip.bind(on_touch_down=self._tap_test)
        top.add_widget(test_chip)
        footer_panel.add_widget(top)
        self._apply = PrimaryButton(text="APPLY HOLO",
                                    on_tap=lambda _b: self._apply_tap())
        footer_panel.add_widget(self._apply)
        self.footer.add_widget(footer_panel)
        self.footer.height = dp(112)
        self._loading = False

    def on_enter(self, *args):
        super().on_enter(*args)
        self._reload()

    def on_leave(self, *args):
        self._cleanup_preview()

    def _reload(self) -> None:
        self._loading = True
        self._tickets = data.holo_tickets()
        self._cards = data.holo_cards()
        self._patterns = data.holo_patterns()
        if self._pending_card is not None:
            match = next((i for i, c in enumerate(self._cards)
                          if c["number"] == self._pending_card), None)
            if match is not None:
                self._index = match
            self._pending_card = None
        if not self._cards:
            self._index = 0
            self._card_name.text = "No owned cards"
            self._card_note.text = "Open packs to collect cards first."
        else:
            self._index = max(0, min(self._index, len(self._cards) - 1))
            self._load_config()
        self._refresh_patterns()
        self._refresh_animation()
        self._refresh_sliders()
        self._loading = False
        self._refresh_apply()
        self._update_preview()

    # ── card and config ────────────────────────────────────────────────────
    def _step_card(self, delta: int) -> None:
        if not self._cards:
            return
        self._index = (self._index + delta) % len(self._cards)
        self._loading = True
        self._load_config()
        self._refresh_sliders()
        self._loading = False
        self._refresh_apply()
        self._update_preview()

    def _load_config(self) -> None:
        card = self._cards[self._index]
        self._card_name.text = card["name"]
        self._card_note.text = (
            f"Card {card['number']}  ·  {self._index + 1} of {len(self._cards)}"
            f"  ·  owned x{card.get('owned', 1)}"
        )
        cfg = data.holo_config(card["number"])
        if cfg:
            self._pattern_id = str(cfg.get("pattern") or "1")
            self._color = [float(cfg.get("color_r", 1.0)),
                           float(cfg.get("color_g", 1.0)),
                           float(cfg.get("color_b", 1.0))]
            self._speed = max(0.25, min(3.0, float(cfg.get("speed", 1.0))))
            animation = str(cfg.get("animation") or "opacity_pulse")
            if animation not in [key for key, _label, _desc in ANIMATIONS]:
                animation = "opacity_pulse"
            self._anim = animation
            self._opacity_min = _opacity(cfg.get("opacity_min", 0.35), 0.35)
            self._opacity_max = _opacity(cfg.get("opacity_max", 0.60), 0.60)
            self._opacity_fixed = _opacity(cfg.get("opacity_fixed", 0.50), 0.50)
            if self._opacity_min > self._opacity_max:
                self._opacity_min = self._opacity_max
        else:
            self._pattern_id = "1"
            self._color = [1.0, 0.3, 0.6]
            self._speed = 1.0
            self._anim = "opacity_pulse"
            self._opacity_min = 0.35
            self._opacity_max = 0.60
            self._opacity_fixed = 0.50

    # ── control state ──────────────────────────────────────────────────────
    def _locked_ids(self) -> set:
        return {str(p["id"]) for p in self._patterns if p.get("locked")}

    def _refresh_patterns(self) -> None:
        locked = self._locked_ids()
        for pid, button in self._pattern_buttons.items():
            button.set_state(pid == self._pattern_id, pid in locked)

    def _refresh_animation(self) -> None:
        for key, button in self._anim_buttons.items():
            button.set_accent(key == self._anim)
        desc = next((d for key, _label, d in ANIMATIONS if key == self._anim), "")
        self._anim_desc.text = desc

    def _refresh_sliders(self) -> None:
        self._speed_slider.value = self._speed
        self._speed_value.text = f"{self._speed:.2f}"
        self._min_slider.value = self._opacity_min
        self._min_value.text = f"{self._opacity_min:.2f}"
        self._max_slider.value = self._opacity_max
        self._max_value.text = f"{self._opacity_max:.2f}"
        self._fixed_slider.value = self._opacity_fixed
        self._fixed_value.text = f"{self._opacity_fixed:.2f}"
        for slider, label, idx in self._rgb_sliders:
            slider.value = self._color[idx]
            label.text = f"{self._color[idx]:.2f}"
        self._set_control_visibility()

    def _set_control_visibility(self) -> None:
        rainbow = self._anim == "rainbow_cycle"
        # Pulse and Scroll use min + max; Rainbow Cycle uses one fixed opacity.
        self._opacity_box.height = 0 if rainbow else dp(56 * 2 + 6)
        self._opacity_box.opacity = 0 if rainbow else 1
        self._opacity_box.disabled = rainbow
        self._fixed_box.height = dp(56) if rainbow else 0
        self._fixed_box.opacity = 1 if rainbow else 0
        self._fixed_box.disabled = not rainbow
        # The RGB tint only tints the Rainbow Cycle.
        self._tint_box.height = dp(56 * 3 + 12) if rainbow else 0
        self._tint_box.opacity = 1 if rainbow else 0
        self._tint_box.disabled = not rainbow

    # ── events ─────────────────────────────────────────────────────────────
    def _on_pattern(self, pattern_id: str) -> None:
        if pattern_id in self._locked_ids():
            self._refresh_apply(
                "Locked: reach 66% affection with a heroine to unlock.")
            return
        if pattern_id == self._pattern_id:
            self._update_preview()
            return
        self._pattern_id = str(pattern_id)
        self._refresh_patterns()
        self._update_preview()

    def _set_animation(self, key: str) -> None:
        if key == self._anim:
            return
        self._anim = key
        self._refresh_animation()
        self._set_control_visibility()
        self._update_preview()

    def _on_speed(self, value, label) -> None:
        self._speed = max(0.25, min(3.0, float(value)))
        label.text = f"{self._speed:.2f}"
        if not self._loading and self._preview_holo is not None:
            self._preview_holo.speed = self._speed

    def _on_opacity_min(self, value, label) -> None:
        self._opacity_min = max(OPACITY_MIN,
                                min(_opacity(value, self._opacity_min),
                                    self._opacity_max))
        label.text = f"{self._opacity_min:.2f}"
        if not self._loading and self._preview_holo is not None:
            self._preview_holo.opacity_min = self._opacity_min

    def _on_opacity_max(self, value, label) -> None:
        self._opacity_max = max(self._opacity_min,
                                _opacity(value, self._opacity_max))
        label.text = f"{self._opacity_max:.2f}"
        if not self._loading and self._preview_holo is not None:
            self._preview_holo.opacity_max = self._opacity_max

    def _on_opacity_fixed(self, value, label) -> None:
        self._opacity_fixed = _opacity(value, self._opacity_fixed)
        label.text = f"{self._opacity_fixed:.2f}"
        if not self._loading and self._preview_holo is not None:
            self._preview_holo.opacity_fixed = self._opacity_fixed

    def _on_color(self, idx: int, value, label) -> None:
        self._color[idx] = max(0.0, min(1.0, float(value)))
        label.text = f"{self._color[idx]:.2f}"
        if (not self._loading and self._preview_holo is not None
                and self._anim == "rainbow_cycle"):
            self._preview_holo.tint_color = tuple(self._color)

    def _tap_test(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            result = data.add_test_holo_ticket()
            if result.get("error"):
                self._refresh_apply(str(result["error"]))
            else:
                self._tickets = int(result.get("tickets", self._tickets + 1))
                self._refresh_apply("Test ticket added.")
            return True
        return False

    def _refresh_apply(self, message: str | None = None) -> None:
        if message:
            self._ticket_line.text = message
        else:
            self._ticket_line.text = (
                f"Cost: 1 Holo Ticket  ·  You have {self._tickets}")
        can = bool(self._cards) and self._tickets > 0
        self._apply.set_accent(can)
        self._apply.set_text("APPLY HOLO" if self._tickets > 0 else "NEED A TICKET")

    # ── preview ────────────────────────────────────────────────────────────
    def _cleanup_preview(self) -> None:
        holo = self._preview_holo
        if holo is not None:
            try:
                holo.cleanup()
            except Exception:
                pass
            if holo.parent is not None:
                holo.parent.remove_widget(holo)
        self._preview_holo = None

    def _preview_rect(self):
        if not hasattr(self, "_stage"):
            return (0, 0, 0, 0)
        width, height = self._stage.width, self._stage.height
        if width <= 1 or height <= 1:
            return (0, 0, 0, 0)
        avail_h = max(dp(40), height - dp(4))
        avail_w = max(dp(20), width - dp(4))
        draw_h = min(avail_h, avail_w / CARD_RATIO)
        draw_w = draw_h * CARD_RATIO
        x = self._stage.x + (width - draw_w) / 2
        y = self._stage.y + (height - draw_h) / 2
        return (x, y, draw_w, draw_h)

    def _on_stage(self, *_):
        self._place_preview()

    def _place_preview(self) -> None:
        x, y, w, h = self._preview_rect()
        if w <= 0 or h <= 0:
            return
        self._face.pos = (x, y)
        self._face.size = (w, h)
        holo = self._preview_holo
        if holo is not None:
            old_w, old_h = holo._card_size
            if abs(old_w - w) > 0.5 or abs(old_h - h) > 0.5:
                # The stage changed size: rebuild so the overlay matches.
                self._update_preview()
                return
            holo.pos = (x, y)
            holo.size = (w, h)

    def _update_preview(self) -> None:
        self._cleanup_preview()
        if not self._cards:
            self._face.source = ""
            return
        card = self._cards[self._index]
        art = _face_path(card["number"])
        self._face.source = art
        x, y, w, h = self._preview_rect()
        if w <= 0 or h <= 0:
            return
        self._face.pos = (x, y)
        self._face.size = (w, h)
        pattern = next((p for p in self._patterns
                        if str(p.get("id")) == self._pattern_id), None)
        asset = (pattern or {}).get("asset") or data.holo_asset_path(self._pattern_id)
        if not asset:
            return
        try:
            from HoloCardWidget import HoloCardWidget
        except Exception as exc:
            print(f"[holo] preview unavailable: {exc}")
            return
        holo = HoloCardWidget(card_number=int(card["number"]),
                              card_size=(w, h), overlay_source=asset)
        holo._speed = self._speed
        holo.opacity_max = self._opacity_max
        holo.opacity_min = self._opacity_min
        holo.opacity_fixed = self._opacity_fixed
        holo.tint_color = tuple(self._color) if self._anim == "rainbow_cycle" else None
        holo.set_style(self._anim)
        holo.pos = (x, y)
        holo.size = (w, h)
        self._stage.add_widget(holo)
        holo._clock = Clock.schedule_interval(holo._tick, 1 / 60.0)
        self._preview_holo = holo

    # ── apply ──────────────────────────────────────────────────────────────
    def _apply_tap(self) -> None:
        if not self._cards:
            self._refresh_apply("No owned cards to holo yet.")
            return
        if self._tickets <= 0:
            self._refresh_apply(
                "You need a Holo Ticket. Claim a heroine reward at 66% affection.")
            return
        card = self._cards[self._index]
        if self._sheet is None:
            self._sheet = ApplySheet(on_cancel=self._cancel_apply,
                                     on_confirm=self._confirm_apply)
        self.show_sheet(self._sheet)
        self._sheet.show(card, self._pattern_id, self._tickets)

    def _cancel_apply(self) -> None:
        self.hide_sheet(self._sheet)

    def _confirm_apply(self) -> None:
        self.hide_sheet(self._sheet)
        if not self._cards:
            return
        card = self._cards[self._index]
        result = data.apply_holo(card["number"], {
            "pattern": self._pattern_id,
            "color_r": self._color[0],
            "color_g": self._color[1],
            "color_b": self._color[2],
            "speed": self._speed,
            "animation": self._anim,
            "opacity_min": self._opacity_min,
            "opacity_max": self._opacity_max,
            "opacity_fixed": self._opacity_fixed,
            "enabled": True,
        })
        if result.get("error"):
            self._refresh_apply(str(result["error"]))
            return
        self._tickets = int(result.get("tickets", self._tickets))
        self._refresh_apply(f"Holo applied to {card['name']}.")

    def demo_apply(self) -> None:
        """Grant a ticket and apply the current style. The check/test uses this."""
        result = data.add_test_holo_ticket()
        self._tickets = int(result.get("tickets", self._tickets))
        self._confirm_apply()
