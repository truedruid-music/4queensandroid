"""Settings: rows that write to settings.ini, plus an about panel."""

from __future__ import annotations

from kivy.metrics import dp

from app import audio, storage, theme
from app.kit import Label, ListRow, MeterBar, Panel
from app.screens.base import BaseScreen


class SettingsScreen(BaseScreen):
    heading = "Settings"

    def build(self) -> None:
        self._values = storage.read_settings()

        self.section("AUDIO")
        self._volume_row = ListRow(title="Music volume", subtitle="Tap to change",
                                   on_tap=lambda _row: self._bump_volume())
        self.body.add_widget(self._volume_row)
        self._volume_meter = MeterBar(value=0.5)
        self.body.add_widget(self._volume_meter)

        self._sound_row = ListRow(title="Sound effects", subtitle="Tap to switch",
                                  on_tap=lambda _row: self._toggle_sound())
        self.body.add_widget(self._sound_row)

        self.section("ABOUT")
        about = Panel(size_hint_y=None, height=dp(96))
        about.add_widget(Label(text="4Queens for Android", size=theme.FONT_BODY))
        about.add_widget(Label(text="No keys. Zones open as you win.",
                               size=theme.FONT_SMALL, colour=theme.MUTED))
        about.add_widget(Label(text="Free build \u00b7 version 0.1",
                               size=theme.FONT_MICRO, colour=theme.DIM))
        self.body.add_widget(about)

        self._refresh()

    def _percent(self) -> int:
        """settings.ini stores volume on the 0..1 scale the VolumeManager uses."""
        try:
            return max(0, min(100, round(float(self._values["volume"]) * 100)))
        except (TypeError, ValueError):
            return 50

    def _refresh(self) -> None:
        percent = self._percent()
        self._volume_row.set_subtitle(f"{percent}%")
        self._volume_meter.set_value(percent / 100.0)
        self._sound_row.set_subtitle("On" if self._values["sfx"] == "on" else "Off")

    def _bump_volume(self) -> None:
        percent = (self._percent() + 25) % 125
        self._values["volume"] = f"{percent / 100:.2f}"
        storage.write_settings(self._values)
        # The change is heard at once: the loop rises or falls with the tap.
        audio.audio.configure(self._values)
        self._refresh()

    def _toggle_sound(self) -> None:
        self._values["sfx"] = "off" if self._values["sfx"] == "on" else "on"
        storage.write_settings(self._values)
        audio.audio.configure(self._values)
        self._refresh()
