"""Every menu screen is a top bar plus a scrolling column of panels."""

from __future__ import annotations

from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView

from app import data, haptics, theme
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
        self._currency_chip = Chip(text=str(data.currency()), colour=theme.GOLD, filled=True)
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

        self.build()

    def _sync_bg(self, *_):
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size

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
        """Pull a sheet up over the screen and clear the text behind it."""
        self._shown_sheet = sheet
        sheet.pos = self.pos
        sheet.size = self.size
        self.body.opacity = 0
        if sheet.parent is not self:
            self.add_widget(sheet)

    def hide_sheet(self, sheet) -> None:
        if sheet is not None and hasattr(sheet, "cleanup_holo"):
            sheet.cleanup_holo()
        if sheet is not None and sheet.parent is self:
            self.remove_widget(sheet)
        if sheet is self._shown_sheet:
            self._shown_sheet = None
        self.body.opacity = 1

    # ── helpers ──
    def section(self, text: str) -> None:
        self.body.add_widget(Section(text=text))

    def reload(self) -> None:
        """Rebuild the body from fresh data (a deck or a purchase changed)."""
        self.body.clear_widgets()
        self.build()

    def set_currency(self, value: int) -> None:
        if self._currency_chip:
            self._currency_chip.text = str(value)
