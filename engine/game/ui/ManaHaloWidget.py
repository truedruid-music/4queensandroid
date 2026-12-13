import game_assets
from kivy.clock import Clock
from kivy.graphics import Color, Line
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ListProperty, NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget


MANA_COLORS = {
    "WHITE": (1.0, 1.0, 1.0, 1.0),
    "BLACK": (0.6, 0.0, 1.0, 1.0),  # Purple for visibility
    "PINK": (0.969, 0.420, 1.0, 1.0),
    "GREEN": (0.122, 0.400, 0.235, 1.0),
    "BLUE": (0.294, 0.298, 0.992, 1.0),
    "YELLOW": (1.0, 0.8, 0.0, 1.0),  # Warm yellow #FFCC00
}

# Two rows of halos: top WHITE/BLACK/PINK, bottom GREEN/BLUE/YELLOW
MANA_ORDER = [
    ["WHITE", "BLACK", "PINK"],
    ["GREEN", "BLUE", "YELLOW"],
]

# Easy-to-edit widget sizing/spacing config
HALO_UI_CONFIG = {
    "min_radius_dp": 8,
    "radius_scale": 0.38,
    "ring_width_scale": 0.24,
    "min_ring_width_dp": 4,
    # Negative value moves rings lower (closer to labels).
    "center_y_offset_px": -30,
    "max_segmented_mana": 60,
    "max_gap_angle": 6.0,
    "gap_ratio": 0.22,
    "min_visible_angle": 1.0,
    # Unlit segments are dimmed individually based on current_mana vs total_mana.
    # Example: 1/3 mana means 1 bright segment + 2 dim segments.
    "spent_alpha": 0.24,
    "lit_alpha": 1.0,
    "separator_width_dp": 1,
    # Marker size controls for split indicators (directly applied below).
    "separator_marker_span_deg": 1.4,
    "segment_start_angle": -90,
}

MANA_HALO_GROUP_CONFIG = {
    "group_spacing_dp": 2,
    "group_padding_dp": 2,
    "grid_spacing_dp": 2,
    "grid_height_ratio": 0.84,
    "header_height_ratio": 0.16,
    "label_font_size_sp": 12,
    "header_font_size_sp": 26,
    "font_name": game_assets.font_path("Neuton-Regular.ttf"),
    "label_color": (245 / 255.0, 235 / 255.0, 210 / 255.0, 1.0),
    "text_color": (58 / 255.0, 36 / 255.0, 21 / 255.0, 1.0),
    "outline_color": (245 / 255.0, 235 / 255.0, 210 / 255.0, 1.0),
    "outline_px": 1,
    "header_text_y_offset_px": 12,
    "update_fps": 5,
}


class OutlinedLabel(FloatLayout):
    """Lightweight outlined text widget using stacked Kivy Labels."""

    text = StringProperty("")
    font_name = StringProperty("")
    font_size = StringProperty("12sp")
    text_color = ListProperty([1, 1, 1, 1])
    outline_color = ListProperty([0, 0, 0, 1])
    outline_px = NumericProperty(1)
    text_y_offset_px = NumericProperty(0)
    bold = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._outline_labels = []
        for _ in range(4):
            outline = Label(halign="center", valign="middle")
            self._outline_labels.append(outline)
            self.add_widget(outline)

        self._main_label = Label(halign="center", valign="middle")
        self.add_widget(self._main_label)

        self.bind(
            pos=self._sync_labels,
            size=self._sync_labels,
            text=self._sync_labels,
            font_name=self._sync_labels,
            font_size=self._sync_labels,
            text_color=self._sync_labels,
            outline_color=self._sync_labels,
            outline_px=self._sync_labels,
            text_y_offset_px=self._sync_labels,
            bold=self._sync_labels,
        )
        self._sync_labels()

    def _sync_labels(self, *args):
        for label in self._outline_labels:
            label.text = self.text
            label.font_name = self.font_name
            label.font_size = self.font_size
            label.bold = self.bold
            label.color = self.outline_color
            label.size = self.size
            label.text_size = self.size

        self._main_label.text = self.text
        self._main_label.font_name = self.font_name
        self._main_label.font_size = self.font_size
        self._main_label.bold = self.bold
        self._main_label.color = self.text_color
        self._main_label.size = self.size
        self._main_label.text_size = self.size

        offset = float(self.outline_px)
        text_y = self.y + float(self.text_y_offset_px)
        offsets = [(-offset, 0.0), (offset, 0.0), (0.0, -offset), (0.0, offset)]
        for outline, (ox, oy) in zip(self._outline_labels, offsets):
            outline.pos = (self.x + ox, text_y + oy)
        self._main_label.pos = (self.x, text_y)


class ManaHalo(Widget):
    """Single segmented mana ring: total mana = segments, current mana = lit segments."""

    total_mana = NumericProperty(0)
    current_mana = NumericProperty(0)
    color = ListProperty([1, 1, 1, 1])
    color_name = StringProperty("WHITE")

    def __init__(self, color_name="WHITE", **kwargs):
        super().__init__(**kwargs)
        self.color_name = color_name
        self.color = list(MANA_COLORS.get(color_name, (1, 1, 1, 1)))

        self.bind(total_mana=self._redraw)
        self.bind(current_mana=self._redraw)
        self.bind(size=self._redraw)
        self.bind(pos=self._redraw)

    def _redraw(self, *args):
        self.canvas.clear()

        # Hide halo entirely unless there is capacity for this color.
        if self.total_mana <= 0:
            return

        cx = self.center_x
        cy = self.center_y + HALO_UI_CONFIG["center_y_offset_px"]

        # Keep ring size responsive to widget size.
        radius = max(
            dp(HALO_UI_CONFIG["min_radius_dp"]),
            min(self.width, self.height) * HALO_UI_CONFIG["radius_scale"],
        )
        ring_width = max(
            dp(HALO_UI_CONFIG["min_ring_width_dp"]),
            radius * HALO_UI_CONFIG["ring_width_scale"],
        )

        # Clamp current to [0, total] for stable rendering.
        current = max(0, min(int(self.current_mana), int(self.total_mana)))
        self._draw_segmented_ring(
            cx,
            cy,
            radius,
            ring_width,
            total_segments=int(self.total_mana),
            lit_segments=current,
        )

    def _draw_segmented_ring(self, cx, cy, radius, ring_width, total_segments, lit_segments):
        if total_segments <= 0:
            return

        segment_angle = 360.0 / float(total_segments)
        gap_angle = min(HALO_UI_CONFIG["max_gap_angle"], segment_angle * HALO_UI_CONFIG["gap_ratio"])
        visible_angle = max(HALO_UI_CONFIG["min_visible_angle"], segment_angle - gap_angle)

        with self.canvas:
            # Pass 1: draw ALL total-mana segments in dim state.
            # This guarantees visible per-segment capacity even when current_mana > 0.
            r, g, b, _ = self.color
            Color(r, g, b, HALO_UI_CONFIG["spent_alpha"])
            for i in range(total_segments):
                start = HALO_UI_CONFIG["segment_start_angle"] + i * segment_angle + gap_angle / 2.0
                end = start + visible_angle
                Line(
                    ellipse=(cx - radius, cy - radius, radius * 2, radius * 2, start, end),
                    width=ring_width,
                )

            # Pass 2: overlay lit segments for current mana.
            if lit_segments > 0:
                Color(r, g, b, HALO_UI_CONFIG["lit_alpha"])
                for i in range(lit_segments):
                    start = HALO_UI_CONFIG["segment_start_angle"] + i * segment_angle + gap_angle / 2.0
                    end = start + visible_angle
                    Line(
                        ellipse=(cx - radius, cy - radius, radius * 2, radius * 2, start, end),
                        width=ring_width,
                    )

            # Draw high-contrast split markers at segment boundaries.
            # Use tiny arc slices on the same ellipse primitive so marker placement
            # always matches arc angle rendering exactly.
            separator_color = (0, 0, 0, 1) if self.color_name == "WHITE" else (1, 1, 1, 1)
            Color(*separator_color)

            marker_span = HALO_UI_CONFIG["separator_marker_span_deg"]
            marker_width = dp(HALO_UI_CONFIG["separator_width_dp"])
            for i in range(total_segments):
                boundary = HALO_UI_CONFIG["segment_start_angle"] + i * segment_angle
                Line(
                    ellipse=(
                        cx - radius,
                        cy - radius,
                        radius * 2,
                        radius * 2,
                        boundary - marker_span,
                        boundary + marker_span,
                    ),
                    width=marker_width,
                )


class ManaHaloGroup(BoxLayout):
    """Container with 5 halos, [current/total] labels, and centered Mana Pool header."""

    def __init__(self, player=None, **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("spacing", dp(MANA_HALO_GROUP_CONFIG["group_spacing_dp"]))
        padding_dp = dp(MANA_HALO_GROUP_CONFIG["group_padding_dp"])
        kwargs.setdefault("padding", (padding_dp, padding_dp, padding_dp, padding_dp))
        super().__init__(**kwargs)

        self.player = player
        self.halos = {}
        self.halo_labels = {}
        self._update_event = None

        self._build_layout()
        self._update_halos(0)
        self._start_auto_update()

    def _build_layout(self):
        # 2 halo rows (top 3 colors, bottom 3 colors) + 2 matching label rows.
        top_grid = GridLayout(
            cols=3,
            rows=4,
            spacing=dp(MANA_HALO_GROUP_CONFIG["grid_spacing_dp"]),
            size_hint=(1, MANA_HALO_GROUP_CONFIG["grid_height_ratio"]),
        )

        for row in MANA_ORDER:
            for color_name in row:
                halo = ManaHalo(color_name=color_name)
                self.halos[color_name] = halo
                top_grid.add_widget(halo)

        for row in MANA_ORDER:
            for color_name in row:
                label = Label(
                    text="[0/0]",
                    font_size=f"{MANA_HALO_GROUP_CONFIG['label_font_size_sp']}sp",
                    bold=True,
                    font_name=MANA_HALO_GROUP_CONFIG["font_name"],
                    color=MANA_HALO_GROUP_CONFIG["label_color"],
                    halign="center",
                    valign="middle",
                )
                label.bind(size=lambda instance, value: setattr(instance, "text_size", value))
                self.halo_labels[color_name] = label
                top_grid.add_widget(label)

        self.add_widget(top_grid)

        header = OutlinedLabel(
            text="Mana Pool",
            size_hint=(1, MANA_HALO_GROUP_CONFIG["header_height_ratio"]),
            font_size=f"{MANA_HALO_GROUP_CONFIG['header_font_size_sp']}sp",
            bold=True,
            font_name=MANA_HALO_GROUP_CONFIG["font_name"],
            text_color=MANA_HALO_GROUP_CONFIG["text_color"],
            outline_color=MANA_HALO_GROUP_CONFIG["outline_color"],
            outline_px=MANA_HALO_GROUP_CONFIG["outline_px"],
            text_y_offset_px=MANA_HALO_GROUP_CONFIG["header_text_y_offset_px"],
        )
        self.add_widget(header)

    def _start_auto_update(self):
        if self._update_event is None:
            self._update_event = Clock.schedule_interval(
                self._update_halos,
                1.0 / float(MANA_HALO_GROUP_CONFIG["update_fps"]),
            )

    def on_parent(self, instance, parent):
        if parent is None and self._update_event is not None:
            self._update_event.cancel()
            self._update_event = None

    def update_halos(self):
        self._update_halos(0)

    def _update_halos(self, dt):
        if self.player is None:
            return True

        for row in MANA_ORDER:
            for color_name in row:
                base_total = int(self.player.mana.get(color_name, 0))
                current = int(self.player.mana_pool.get(color_name, 0))
                # Temporary mana can exceed base capacity (e.g., item effects).
                # Render against an effective total so the halo remains visible.
                total = max(base_total, current)

                halo = self.halos.get(color_name)
                if halo is not None:
                    halo.total_mana = total
                    halo.current_mana = current

                label = self.halo_labels.get(color_name)
                if label is not None:
                    label.text = f"[{current}/{total}]"

        return True
