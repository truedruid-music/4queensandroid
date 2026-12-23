"""Settings: audio sliders that write to settings.ini, plus an about panel."""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.slider import Slider

from app import audio, storage, theme
from app.kit import Label, ListRow, Panel
from app.screens.base import BaseScreen


class SettingsScreen(BaseScreen):
    heading = "Settings"

    def build(self) -> None:
        self._values = storage.read_settings()
        self._loading = True

        self.section("AUDIO")
        self._music_slider, self._music_value = self._volume_row(
            "Music volume", self._percent("volume", audio.DEFAULT_MUSIC),
            self._set_music,
        )
        self._sfx_slider, self._sfx_value = self._volume_row(
            "Sound effects", self._sfx_percent(), self._set_sfx,
        )
        self._loading = False

        self.section("MUSIC")
        self.body.add_widget(ListRow(
            title="Music",
            subtitle="Turn unlocked songs on or off",
            on_tap=lambda _row: self.nav and self.nav("music"),
        ))

        self.section("ABOUT")
        about = Panel(size_hint_y=None, height=dp(96))
        about.add_widget(Label(text="4Queens for Android", size=theme.FONT_BODY))
        about.add_widget(Label(text="No keys. Zones open as you win.",
                               size=theme.FONT_SMALL, colour=theme.MUTED))
        about.add_widget(Label(text="Free build \u00b7 version 0.1",
                               size=theme.FONT_MICRO, colour=theme.DIM))
        self.body.add_widget(about)

    def _volume_row(self, title: str, percent: int, on_change):
        """A labelled volume slider. Returns (slider, value label)."""
        panel = Panel(size_hint_y=None, height=dp(72),
                      padding=[dp(10), dp(8)], spacing=dp(4))
        head = BoxLayout(orientation="horizontal", size_hint_y=None,
                         height=dp(20), spacing=dp(6))
        head.add_widget(Label(text=title, size=theme.FONT_SMALL,
                              colour=theme.TEXT))
        value_label = Label(text=f"{percent}%", size=theme.FONT_SMALL,
                            colour=theme.GOLD, halign="right",
                            size_hint_x=None, width=dp(48))
        head.add_widget(value_label)
        panel.add_widget(head)
        slider = Slider(min=0, max=100, value=percent, step=5,
                        size_hint_y=None, height=dp(32))
        slider.bind(value=lambda _slider, value: on_change(value, value_label))
        panel.add_widget(slider)
        self.body.add_widget(panel)
        return slider, value_label

    def _percent(self, key: str, fallback: float) -> int:
        """settings.ini stores volume on the 0..1 scale the engine uses."""
        try:
            value = float(self._values.get(key, fallback))
        except (TypeError, ValueError):
            value = fallback
        return max(0, min(100, round(value * 100)))

    def _sfx_percent(self) -> int:
        if str(self._values.get("sfx", "on")).lower() == "off":
            return 0
        return self._percent("sfx_volume", audio.DEFAULT_SFX)

    def _set_music(self, value, label) -> None:
        if self._loading:
            return
        percent = int(round(float(value)))
        label.text = f"{percent}%"
        self._values["volume"] = f"{percent / 100:.2f}"
        storage.write_settings(self._values)
        audio.audio.set_music_volume(percent / 100)

    def _set_sfx(self, value, label) -> None:
        if self._loading:
            return
        percent = int(round(float(value)))
        label.text = f"{percent}%"
        self._values["sfx_volume"] = f"{percent / 100:.2f}"
        self._values["sfx"] = "on" if percent > 0 else "off"
        storage.write_settings(self._values)
        audio.audio.set_sfx_volume(percent / 100)
