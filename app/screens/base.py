"""Every menu screen is a top bar plus a scrolling column of panels."""

from __future__ import annotations

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView

from app import data, haptics, theme
from app.fx import BurstOverlay, slide_in
from app.kit import Chip, Label, Rule, Section, Title


class BaseScreen(Screen):
    """Top bar (back, title, currency) over a scrolling body."""

    heading = ""
    show_back = True
    back_target = "home"

    def __init__(self, nav=None, **kwargs):
        super().__init__(**kwargs)
        self.nav = nav
        self._currency_chip = None
        self._shown_sheet = None
        self._currency_value = None
        self._currency_event = None
        self._currency_start = 0
        self._currency_elapsed = 0.0

        # The export and the phone both need an opaque surface of their own;
        # Window.clearcolor does not reach an exported screen.
        with self.canvas.before:
            self._bg = Color(*theme.BG)
            self._bg_rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync_bg, size=self._sync_bg)

        outer = BoxLayout(orientation="vertical",
                          padding=[dp(theme.MARGIN), dp(10)],
                          spacing=dp(theme.GAP))
        self.add_widget(outer)

        bar = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        if self.show_back:
            back = Chip(text="Back", colour=theme.GOLD)
            back.bind(on_touch_down=self._on_back)
            bar.add_widget(back)
        self._title = Title(text=self.heading, size=theme.FONT_TITLE + 2)
        bar.add_widget(self._title)
        gold = data.currency()
        self._currency_chip = Chip(text=str(gold), colour=theme.GOLD, filled=True)
        self._currency_value = gold
        bar.add_widget(self._currency_chip)
        outer.add_widget(bar)
        outer.add_widget(Rule(colour=theme.rgba(theme.GOLD_DIM, 0.45)))

        self.body = BoxLayout(orientation="vertical", size_hint_y=None,
                              spacing=dp(theme.GAP))
        self.body.bind(minimum_height=self.body.setter("height"))
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                            bar_color=(*theme.GOLD_DIM[:3], 0.6))
        scroll.add_widget(self.body)
        outer.add_widget(scroll)

        # A screen can pin one action below the scroll (Play does), so the next
        # step never scrolls out of reach. Height 0 until a screen fills it.
        self.footer = BoxLayout(orientation="vertical", size_hint_y=None, height=0)
        outer.add_widget(self.footer)

        # A small gold spark when the currency chip changes value.
        self._spark_fx = BurstOverlay()
        self._spark_fx.pos = self.pos
        self._spark_fx.size = self.size
        self.add_widget(self._spark_fx)

        self.build()

    def _sync_bg(self, *_):
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size
        spark = getattr(self, "_spark_fx", None)
        if spark is not None:
            spark.pos = self.pos
            spark.size = self.size

    def on_enter(self, *args):
        # A match can pay gold, so the chip is re-read every time a screen opens.
        self.set_currency(data.currency())

    # ── hooks ──
    def build(self) -> None:
        """Fill self.body. Called once, after the shell exists."""

    def _on_back(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            self.on_back_pressed()
        return False

    def on_back_pressed(self) -> bool:
        """Go back one step: close an open sheet, else open the parent menu."""
        sheet = self._shown_sheet
        if sheet is not None and sheet.parent is self:
            self.hide_sheet(sheet)
            return True
        target = self.back_target
        if target and self.nav:
            self.nav(target)
        return True

    # ── sheets ──
    def show_sheet(self, sheet) -> None:
        """Slide a sheet up over the screen and fade the text behind it."""
        self._shown_sheet = sheet
        sheet.pos = self.pos
        sheet.size = self.size
        if sheet.parent is not self:
            self.add_widget(sheet)
        slide_in(sheet)
        Animation.cancel_all(self.body, "opacity")
        Animation(opacity=0, d=0.12).start(self.body)

    def hide_sheet(self, sheet) -> None:
        if sheet is not None:
            Animation.cancel_all(sheet, "y", "opacity")
        if sheet is not None and hasattr(sheet, "cleanup_holo"):
            sheet.cleanup_holo()
        if sheet is not None and sheet.parent is self:
            self.remove_widget(sheet)
        if sheet is self._shown_sheet:
            self._shown_sheet = None
        Animation.cancel_all(self.body, "opacity")
        self.body.opacity = 1

    # ── helpers ──
    def section(self, text: str) -> None:
        self.body.add_widget(Section(text=text))

    def reload(self) -> None:
        """Rebuild the body from fresh data (a deck or a purchase changed)."""
        self.body.clear_widgets()
        self.build()

    def set_currency(self, value: int) -> None:
        """Count the chip to its new value and throw a small gold spark."""
        chip = self._currency_chip
        if chip is None:
            return
        try:
            target = int(value)
        except (TypeError, ValueError):
            target = 0
        if self._currency_value is None:
            self._currency_value = target
            chip.text = str(target)
            return
        if target == self._currency_value:
            return
        try:
            shown = int(str(chip.text).strip() or 0)
        except (TypeError, ValueError):
            shown = int(self._currency_value or 0)
        self._currency_value = target
        if self._currency_event is not None:
            self._currency_event.cancel()
            self._currency_event = None
        if shown == target:
            chip.text = str(target)
            return
        self._spark_at_currency()
        self._currency_start = shown
        self._currency_elapsed = 0.0
        self._currency_event = Clock.schedule_interval(self._tick_currency, 1 / 60)

    def _tick_currency(self, dt) -> None:
        self._currency_elapsed += dt
        share = min(1.0, self._currency_elapsed / 0.36)
        eased = 1.0 - (1.0 - share) ** 3
        target = int(self._currency_value or 0)
        shown = int(round(self._currency_start
                          + (target - self._currency_start) * eased))
        self._currency_chip.text = str(shown)
        if share >= 1.0:
            self._currency_chip.text = str(target)
            if self._currency_event is not None:
                self._currency_event.cancel()
                self._currency_event = None

    def _spark_at_currency(self) -> None:
        chip = self._currency_chip
        spark = getattr(self, "_spark_fx", None)
        if chip is None or spark is None:
            return
        try:
            cx, cy = self.to_widget(*chip.to_window(chip.center_x, chip.center_y))
            spark.burst((cx, cy),
                        colours=[theme.GOLD[:3], (1.0, 0.84, 0.36),
                                 theme.SILVER[:3]],
                        count=12, life=0.55, gravity=-dp(70),
                        upward=dp(80), speed=(dp(30), dp(110)))
        except Exception:
            pass
