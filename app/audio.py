"""Sound: the music loop and the short effects.

One place plays everything, so a screen only names a sound:

    from app import audio
    audio.play("card")

The files live in ``assets/audio``. A missing file, or a phone with no audio
device, gives silence: no caller has to guard its call.
"""

from __future__ import annotations

import os

AUDIO_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "audio"
)

# name -> file in assets/audio
EFFECTS = {
    "tap": "menu_select.wav",
    "card": "play_card.wav",
    "phase": "end_phase.wav",
    "mana": "mana_gain.wav",
    "heroine": "heroine_landing.wav",
    "charm": "charm_landing.wav",
    "event": "event_landing.wav",
    "draw": "Card_Draw.wav",
    "shuffle": "Deck_Shuffle.wav",
    "flip": "flip.wav",
    "win": "HTH_Levelup.wav",
    "mana_white": "mana_white.wav",
    "mana_black": "mana_black.wav",
    "mana_blue": "mana_blue.wav",
    "mana_green": "mana_green.wav",
    "mana_pink": "mana_pink.wav",
    "mana_yellow": "mana_yellow.wav",
}

# The seven background songs and the file each one plays from.
MUSIC_FILES = {f"bgm_{number}": f"bg_music{number}.mp3" for number in range(1, 8)}
MUSIC = "bg_music1.mp3"
DEFAULT_TRACK = "bgm_1"

# The music sits under the effects, so a card play still reads.
MUSIC_LEVEL = 0.5
EFFECT_LEVEL = 0.9

DEFAULT_MUSIC = 0.50
DEFAULT_SFX = 0.70


def _path(filename: str) -> str:
    return os.path.join(AUDIO_DIR, filename)


def music_path(track_id: str) -> str:
    """The file for one song ID, or empty when the app does not ship it."""
    filename = MUSIC_FILES.get(str(track_id or ""))
    if not filename:
        return ""
    path = _path(filename)
    return path if os.path.exists(path) else ""


def _load(filename: str):
    """Load one file. Returns None when the file or the device is missing."""
    path = _path(filename)
    if not os.path.exists(path):
        return None
    try:
        from kivy.core.audio import SoundLoader

        return SoundLoader.load(path)
    except Exception as exc:
        print(f"[audio] could not load {filename}: {exc}")
        return None


def _level(value, fallback: float) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return fallback


class Audio:
    """Music volume, effects volume, cached effects and the music loop."""

    def __init__(self) -> None:
        self.music_volume = DEFAULT_MUSIC
        self.sfx_volume = DEFAULT_SFX
        self.effects_on = True
        self._effects = {}
        self._music = None
        self._music_started = False
        self.playlist = [DEFAULT_TRACK]
        self._track_id = ""
        self._track_index = 0
        self._running = False
        self._music_clock = None

    # ── settings ───────────────────────────────────────────────────────────
    def configure(self, settings: dict) -> None:
        """Take the music volume, SFX volume and switch from saved settings."""
        self.music_volume = _level(settings.get("volume", DEFAULT_MUSIC),
                                   DEFAULT_MUSIC)
        self.sfx_volume = _level(settings.get("sfx_volume", DEFAULT_SFX),
                                 DEFAULT_SFX)
        self.effects_on = str(settings.get("sfx", "on")).lower() != "off"
        if not self.effects_on:
            self.sfx_volume = 0.0
        self._apply_music()
        self._apply_effects()

    def set_music_volume(self, value: float) -> None:
        """Change the music volume only. Effects keep their own level."""
        self.music_volume = _level(value, DEFAULT_MUSIC)
        self._apply_music()

    def set_sfx_volume(self, value: float) -> None:
        """Change the effects volume only. The music keeps its own level."""
        self.sfx_volume = _level(value, DEFAULT_SFX)
        self.effects_on = self.sfx_volume > 0
        self._apply_effects()

    def set_effects(self, on: bool) -> None:
        self.effects_on = bool(on)

    def _apply_music(self) -> None:
        if self._music is not None:
            try:
                self._music.volume = self.music_volume * MUSIC_LEVEL
            except Exception:
                pass

    def _apply_effects(self) -> None:
        for sound in self._effects.values():
            try:
                sound.volume = self.sfx_volume * EFFECT_LEVEL
            except Exception:
                pass

    # ── effects ────────────────────────────────────────────────────────────
    def play(self, name: str) -> None:
        """Play one effect. A repeat of the same name restarts it."""
        if not self.effects_on or self.sfx_volume <= 0:
            return
        filename = EFFECTS.get(str(name))
        if not filename:
            return
        try:
            sound = self._effects.get(name)
            if sound is None:
                sound = _load(filename)
                if sound is None:
                    return
                self._effects[name] = sound
            sound.volume = self.sfx_volume * EFFECT_LEVEL
            if getattr(sound, "state", "") == "play":
                sound.stop()
            sound.play()
        except Exception as exc:
            print(f"[audio] {name} did not play: {exc}")

    # ── music ──────────────────────────────────────────────────────────────
    def set_playlist(self, track_ids) -> None:
        """Use these songs, in this order. Missing files are left out."""
        cleaned = []
        for track_id in track_ids or []:
            track_id = str(track_id or "").strip()
            if track_id and track_id not in cleaned and music_path(track_id):
                cleaned.append(track_id)
        self.playlist = cleaned
        if not self._running:
            return
        if not cleaned:
            self._stop_current()
            return
        if self._track_id not in cleaned:
            self._play_index(0)

    def current_track(self) -> str:
        """The song ID that is playing now, or empty for silence."""
        return self._track_id

    def start_music(self) -> None:
        """Start the active playlist once. A second call keeps it playing."""
        self._running = True
        if not self.playlist:
            self._stop_current()
            return
        if self._music is not None and self._track_id in self.playlist:
            try:
                self._music.volume = self.music_volume * MUSIC_LEVEL
                if not self._music_started:
                    self._music.play()
                    self._music_started = True
            except Exception as exc:
                print(f"[audio] music did not start: {exc}")
            return
        self._play_index(max(0, min(self._track_index, len(self.playlist) - 1)))

    def _play_index(self, index: int) -> None:
        """Play the song at index, trying the next one when a file will not load."""
        if not self.playlist:
            self._stop_current()
            return
        for step in range(len(self.playlist)):
            pos = (index + step) % len(self.playlist)
            track_id = self.playlist[pos]
            filename = MUSIC_FILES.get(track_id)
            if not filename or not music_path(track_id):
                continue
            sound = _load(filename)
            if sound is None:
                continue
            self._stop_current()
            self._music = sound
            self._track_id = track_id
            self._track_index = pos
            try:
                # One active song loops on its own; a list moves on at the end.
                sound.loop = len(self.playlist) == 1
                sound.volume = self.music_volume * MUSIC_LEVEL
                sound.play()
                self._music_started = True
            except Exception as exc:
                print(f"[audio] {track_id} did not play: {exc}")
                self._music = None
                self._track_id = ""
                self._music_started = False
                continue
            self._ensure_music_clock()
            return
        self._stop_current()

    def _ensure_music_clock(self) -> None:
        if self._music_clock is None:
            from kivy.clock import Clock

            self._music_clock = Clock.schedule_interval(self._poll_music, 0.5)

    def _poll_music(self, _dt=None) -> None:
        """Move to the next song when this one ends."""
        if not self._running or self._music is None:
            return
        try:
            state = getattr(self._music, "state", "")
        except Exception:
            return
        if state != "stop":
            return
        self._music = None
        self._music_started = False
        index = (self._track_index + 1) % max(1, len(self.playlist))
        self._play_index(index)

    def _stop_current(self) -> None:
        if self._music is not None:
            try:
                self._music.stop()
            except Exception:
                pass
        self._music = None
        self._music_started = False
        self._track_id = ""
        clock = self._music_clock
        self._music_clock = None
        if clock is not None:
            try:
                clock.cancel()
            except Exception:
                pass

    def stop_music(self) -> None:
        self._running = False
        try:
            self._stop_current()
        except Exception as exc:
            print(f"[audio] music did not stop: {exc}")


audio = Audio()

__all__ = ["audio", "Audio", "EFFECTS", "MUSIC", "MUSIC_FILES", "music_path"]
