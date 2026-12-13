"""4Queens for Android: the app entry point.

    python app/main.py                 # run it
    KIVY_NO_ARGS=1 python app/main.py --shot home   # screenshot to app/_shot.png

Portrait, menu first. The match view arrives in Phase 4.
"""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from kivy.config import Config  # noqa: E402
from kivy.metrics import Metrics  # noqa: E402

# Window.size is in dp on Windows (it reports pixels back), so ask for a phone
# in dp and let the desktop clamp the height to its screen.
WIDTH_DP, HEIGHT_DP = 412, 916
Config.set("graphics", "resizable", "1")
if "--shot" not in sys.argv:
    Config.set("input", "mouse", "mouse,multitouch_on_demand")

from kivy.app import App  # noqa: E402
from kivy.clock import Clock  # noqa: E402
from kivy.core.window import Window  # noqa: E402
from kivy.uix.screenmanager import NoTransition, ScreenManager  # noqa: E402

from app import storage, theme  # noqa: E402
from app.screens import HomeScreen, PlayScreen, SettingsScreen  # noqa: E402


class QueensApp(App):
    title = "4Queens"

    def __init__(self, shot: str | None = None, **kwargs):
        super().__init__(**kwargs)
        self.shot = shot

    def build(self):
        Window.clearcolor = theme.BG
        # Window.size takes physical pixels and reports logical units back, so
        # divide by the density to get a canvas of exactly WIDTH_DP x HEIGHT_DP.
        Clock.schedule_once(lambda *_: self._resize(), 0.2)
        storage.ensure_profile()

        self.manager = ScreenManager(transition=NoTransition())
        for name, factory in (
            ("home", HomeScreen),
            ("play", PlayScreen),
            ("settings", SettingsScreen),
        ):
            self.manager.add_widget(factory(name=name, nav=self.go))

        if self.shot:
            self.manager.current = self.shot if self.shot in self.manager.screen_names else "home"
            Clock.schedule_once(self._save_shot, 2.4)
        return self.manager

    def _resize(self) -> None:
        Window.size = (int(WIDTH_DP / Metrics.density), int(HEIGHT_DP / Metrics.density))

    def go(self, name: str) -> None:
        if name and name in self.manager.screen_names:
            self.manager.current = name

    def _save_shot(self, _dt):
        target = os.path.join(ROOT, "app", "_shot.png")
        # Window.screenshot() crops to the physical size and misses the DPI
        # scale; the widget export renders the screen at its own size.
        self.manager.current_screen.export_to_png(target)
        print(f"[app] wrote {target}")
        Clock.schedule_once(lambda *_: self.stop(), 0.2)


def _parse_shot(argv: list[str]) -> str | None:
    if "--shot" in argv:
        index = argv.index("--shot")
        if index + 1 < len(argv):
            return argv[index + 1]
        return "home"
    return None


if __name__ == "__main__":
    QueensApp(shot=_parse_shot(sys.argv)).run()
