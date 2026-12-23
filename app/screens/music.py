"""Music: switch the unlocked background songs on or off.

The list comes from the rules' unlockables. A song that is not unlocked yet
shows as LOCKED with its unlock hint. An unlocked song toggles between ON and
OFF; the choice is saved to settings.ini and the music player switches at once.
"""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout

from app import audio, data, theme
from app.kit import Label, Tappable
from app.screens.base import BaseScreen


class TrackRow(Tappable):
    """One song: its name, a short line and its ON/OFF/LOCKED state."""

    def __init__(self, on_tap=None, **kwargs):
        self.on_tap = on_tap
        self.track: dict = {}
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(72))
        kwargs.setdefault("padding", [dp(12), dp(8)])
        kwargs.setdefault("spacing", dp(2))
        kwargs.setdefault("colour", theme.BG_SOFT)
        kwargs.setdefault("border", theme.LINE)
        super().__init__(**kwargs)

        line = BoxLayout(size_hint_y=None, height=dp(22), spacing=dp(6))
        self._title = Label(text="", size=theme.FONT_BODY, shorten=True)
        line.add_widget(self._title)
        self._state = Label(text="", size=theme.FONT_MICRO, colour=theme.GOLD,
                            size_hint_x=None, width=dp(58), halign="right")
        line.add_widget(self._state)
        self.add_widget(line)

        self._subtitle = Label(text="", size=theme.FONT_SMALL,
                               colour=theme.MUTED, shorten=True,
                               size_hint_y=None, height=dp(18))
        self.add_widget(self._subtitle)

    def set_track(self, track: dict) -> None:
        self.track = dict(track)
        unlocked = bool(track.get("unlocked"))
        on = bool(track.get("active"))
        description = str(track.get("description") or "Background song")
        self._title.text = str(track.get("name") or "Song")
        if unlocked:
            self._title.color = theme.TEXT if on else theme.MUTED
            self._state.text = "ON" if on else "OFF"
            self._state.color = theme.GOLD if on else theme.MUTED
            self._subtitle.text = description
            self._subtitle.text_size = (None, None)
            self.set_border(theme.GOLD_DIM if on else theme.LINE)
            self.set_colour(theme.PANEL_2 if on else theme.BG_SOFT)
        else:
            self._title.color = theme.DIM
            self._state.text = "LOCKED"
            self._state.color = theme.DIM
            self._subtitle.text = f"Locked \u00b7 {description}"
            self.set_border(theme.LINE)
            self.set_colour(theme.BG)

    def press_look(self):
        self.set_colour(theme.PANEL_3)

    def rest_look(self):
        self.set_track(self.track)

    def tap_action(self):
        if self.on_tap:
            self.on_tap(self)


class MusicScreen(BaseScreen):
    heading = "Music"
    back_target = "settings"

    def __init__(self, nav=None, **kwargs):
        self._rows: dict[str, TrackRow] = {}
        self._status = None
        self._note = None
        self._message = ""
        super().__init__(nav=nav, **kwargs)

    def build(self) -> None:
        self._rows = {}
        self.section("SONGS")
        self._status = Label(text="", size=theme.FONT_SMALL,
                             colour=theme.MUTED, size_hint_y=None,
                             height=dp(20), shorten=True)
        self.body.add_widget(self._status)
        self._note = Label(text="", size=theme.FONT_MICRO, colour=theme.GOLD,
                           size_hint_y=None, height=dp(18), shorten=True)
        self.body.add_widget(self._note)
        for track in data.music_tracks():
            row = TrackRow(on_tap=self._toggle)
            self._rows[track["id"]] = row
            self.body.add_widget(row)
        self._refresh()

    def on_enter(self, *args):
        super().on_enter(*args)
        self._message = ""
        self._refresh()

    def _refresh(self) -> None:
        rows = data.music_tracks()
        active = 0
        open_count = 0
        for track in rows:
            row = self._rows.get(track["id"])
            if row is None:
                continue
            row.set_track(track)
            if track.get("unlocked"):
                open_count += 1
                if track.get("active"):
                    active += 1
        if self._status is not None:
            self._status.text = (f"{active} of {open_count} unlocked songs on"
                                 if open_count else "No songs unlocked yet")
        if self._note is not None:
            self._note.text = self._message or "Tap a song to turn it on or off."
            self._note.color = theme.GOLD if self._message else theme.MUTED

    def _toggle(self, row: TrackRow) -> None:
        track = row.track
        if not track:
            return
        name = track.get("name") or "That song"
        if not track.get("unlocked"):
            hint = track.get("description") or "Not unlocked yet."
            self._message = f"{name}: {hint}"
            self._refresh()
            return
        wanted = {item["id"] for item in data.music_tracks()
                  if item.get("active")}
        if track["id"] in wanted:
            wanted.discard(track["id"])
            self._message = f"{name} is off."
        else:
            wanted.add(track["id"])
            self._message = f"{name} is on."
        playlist = data.save_music_playlist(wanted)
        audio.audio.set_playlist(playlist)
        self._refresh()
