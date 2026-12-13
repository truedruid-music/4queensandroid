"""Kitchen sink: every kit widget on one phone-sized screen.

    PYTHONPATH=. python app/kitchen_sink.py
    # writes app/_kitchen_sink.png
"""

from __future__ import annotations

import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from kivy.config import Config  # noqa: E402  must be set before Window exists
from kivy.metrics import Metrics  # noqa: E402

# Config takes pixels, the layout is written in dp. Scale by the screen density
# so a 412x916 dp phone window really is 412x916 dp inside Kivy.
PHONE_W, PHONE_H = 412, 916
Config.set("graphics", "width", str(int(PHONE_W * Metrics.density)))
Config.set("graphics", "height", str(int(PHONE_H * Metrics.density)))
Config.set("graphics", "resizable", "0")

from kivy.app import App  # noqa: E402
from kivy.clock import Clock  # noqa: E402
from kivy.core.window import Window  # noqa: E402
from kivy.metrics import dp  # noqa: E402
from kivy.uix.boxlayout import BoxLayout  # noqa: E402
from kivy.uix.gridlayout import GridLayout  # noqa: E402
from kivy.uix.scrollview import ScrollView  # noqa: E402

from app import theme  # noqa: E402
from app.kit import Chip, Label, ListRow, MeterBar, Panel, PrimaryButton, Tile  # noqa: E402


def section(text: str) -> Label:
    return Label(text=text, size=theme.FONT_MICRO, colour=theme.GOLD,
                 size_hint_y=None, height=dp(18))


class KitchenSink(App):
    def build(self):
        Window.clearcolor = theme.BG

        base = ScrollView(do_scroll_x=False)
        root = BoxLayout(orientation="vertical", size_hint_y=None,
                         padding=[dp(theme.MARGIN), dp(12)],
                         spacing=dp(theme.GAP))
        root.bind(minimum_height=root.setter("height"))
        base.add_widget(root)

        # ── top bar ──
        bar = BoxLayout(size_hint_y=None, height=dp(theme.BAR_HEIGHT))
        bar.add_widget(Label(text="4Queens", size=theme.FONT_TITLE))
        bar.add_widget(Label(text="1,250", size=theme.FONT_SMALL, colour=theme.GOLD,
                             halign="right"))
        root.add_widget(bar)

        # ── tiles: 2 x 2 ──
        root.add_widget(section("MODES"))
        grid = GridLayout(cols=2, spacing=dp(theme.GAP),
                          size_hint_y=None, height=dp(188))
        for glyph, title, status in [
            (">", "Play", "12 new cards"),
            ("#", "Deck", "4 decks"),
            ("*", "Collection", "213 of 423"),
            ("+", "Store", "1 pack ready"),
        ]:
            grid.add_widget(Tile(glyph=glyph, title=title, status=status))
        root.add_widget(grid)

        # ── rows ──
        root.add_widget(section("YOUR FIELD"))
        rows = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        rows.bind(minimum_height=rows.setter("height"))
        for title, subtitle, chips in [
            ("Card name goes here", "2 cost \u00b7 Heroine", ["Gather", "Peak"]),
            ("Another card", "4 cost \u00b7 Action", ["Tuck"]),
            ("Third card", "1 cost \u00b7 Item", []),
        ]:
            rows.add_widget(ListRow(title=title, subtitle=subtitle, chips=chips))
        root.add_widget(rows)

        # ── mana panel ──
        panel = Panel(size_hint_y=None, height=dp(96))
        panel.add_widget(section("MANA"))
        panel.add_widget(MeterBar(value=0.6))
        chip_row = BoxLayout(size_hint_y=None, height=dp(24), spacing=dp(6))
        for name in ("WHITE", "BLACK", "PINK", "GREEN"):
            chip_row.add_widget(Chip(text=name[0], colour=theme.MANA[name]))
        chip_row.add_widget(Chip(text="3 left", colour=theme.GOLD))
        panel.add_widget(chip_row)
        root.add_widget(panel)

        root.add_widget(PrimaryButton(text="END TURN"))

        Clock.schedule_once(self._shot, 0.8)
        return base

    def _shot(self, _dt):
        Window.screenshot(name=os.path.join(ROOT, "app", "_ks.png"))
        Clock.schedule_once(self._rename, 0.3)

    def _rename(self, _dt):
        made = sorted(glob.glob(os.path.join(ROOT, "app", "_ks*.png")))
        if made:
            target = os.path.join(ROOT, "app", "_kitchen_sink.png")
            os.replace(made[-1], target)
            print(f"[kitchen sink] wrote {target}")
        else:
            print("[kitchen sink] no screenshot produced")
        self.stop()


if __name__ == "__main__":
    KitchenSink().run()
