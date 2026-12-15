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
}

MUSIC = "bg_music1.mp3"

# The music sits under the effects, so a card play still reads.
MUSIC_LEVEL = 0.5
EFFECT_LEVEL = 0.9


def _path(filename: str) -> str:
    return os.path.join(AUDIO_DIR, filename)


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


class Audio:
    """The volume, the on/off switch, the cached effects and the music loop."""

    def __init__(self) -> None:
        self.volume = 0.5
        self.effects_on = True
        self._effects = {}
        self._music = None
        self._music_started = False

    # ── settings ───────────────────────────────────────────────────────────
    def configure(self, settings: dict) -> None:
        """Take the volume and the SFX switch from the saved settings."""
        try:
            self.volume = max(0.0, min(1.0, float(settings.get("volume", 0.5))))
        except (TypeError, ValueError):
            self.volume = 0.5
        self.effects_on = str(settings.get("sfx", "on")).lower() != "off"
        for sound in self._effects.values():
            sound.volume = self.volume * EFFECT_LEVEL
        if self._music is not None:
            self._music.volume = self.volume * MUSIC_LEVEL

    def set_volume(self, value: float) -> None:
        """Change the volume for everything that is playing."""
        self.volume = max(0.0, min(1.0, float(value)))
        for sound in self._effects.values():
            sound.volume = self.volume * EFFECT_LEVEL
        if self._music is not None:
            self._music.volume = self.volume * MUSIC_LEVEL

    def set_effects(self, on: bool) -> None:
        self.effects_on = bool(on)

    # ── effects ────────────────────────────────────────────────────────────
    def play(self, name: str) -> None:
        """Play one effect. A repeat of the same name restarts it."""
        if not self.effects_on or self.volume <= 0:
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
            sound.volume = self.volume * EFFECT_LEVEL
            if getattr(sound, "state", "") == "play":
                sound.stop()
            sound.play()
        except Exception as exc:
            print(f"[audio] {name} did not play: {exc}")

    # ── music ──────────────────────────────────────────────────────────────
    def start_music(self) -> None:
        """Start the loop once. A second call only raises the volume again."""
        try:
            if self._music is None:
                self._music = _load(MUSIC)
            if self._music is None:
                return
            self._music.loop = True
            self._music.volume = self.volume * MUSIC_LEVEL
            if not self._music_started:
                self._music.play()
                self._music_started = True
        except Exception as exc:
            print(f"[audio] music did not start: {exc}")

    def stop_music(self) -> None:
        try:
            if self._music is not None and self._music_started:
                self._music.stop()
                self._music_started = False
        except Exception as exc:
            print(f"[audio] music did not stop: {exc}")


audio = Audio()

__all__ = ["audio", "Audio", "EFFECTS", "MUSIC"]
