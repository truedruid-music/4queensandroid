"""
sfx.py -- Simple sound effects manager for 4Queens.

Uses pygame.mixer.Sound for short SFX playback. Real WAV files from
bg_music/sfx/ are preferred; synthesized fallbacks are used if files
are missing (e.g. in dev without the asset bundle).

Usage:
    from sfx import SfxManager
    SfxManager.play("click")
    SfxManager.play("card_play")
    SfxManager.play("card_draw")
    SfxManager.play("end_phase")
    SfxManager.play("weave")
"""
from __future__ import annotations

import io
import configparser
import math
import os
import random
import struct
import wave
from typing import Callable, Optional

import pygame
import game_assets


# ---------------------------------------------------------------------------
# Waveform synthesis helpers
# ---------------------------------------------------------------------------

def _generate_sine_wav(
    frequency: float,
    duration_ms: int,
    sample_rate: int = 22050,
    volume: float = 0.6,
    fade_ms: int = 0,
) -> bytes:
    """Generate a sine-wave WAV file in memory, returned as raw bytes."""
    num_samples = int(sample_rate * duration_ms / 1000.0)
    fade_samples = int(sample_rate * fade_ms / 1000.0) if fade_ms > 0 else 0

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = []
        for i in range(num_samples):
            t = i / sample_rate
            sample = math.sin(2.0 * math.pi * frequency * t) * volume
            # Apply fade-in / fade-out
            if fade_samples > 0:
                if i < fade_samples:
                    sample *= i / fade_samples
                elif i >= num_samples - fade_samples:
                    sample *= (num_samples - 1 - i) / fade_samples
            # Clip to 16-bit range
            int_sample = max(-32767, min(32767, int(sample * 32767)))
            frames.append(struct.pack("<h", int_sample))
        wf.writeframes(b"".join(frames))
    return buf.getvalue()


def _generate_noise_wav(
    duration_ms: int,
    sample_rate: int = 22050,
    volume: float = 0.25,
    fade_ms: int = 20,
) -> bytes:
    """Generate a white-noise WAV file in memory, returned as raw bytes."""
    num_samples = int(sample_rate * duration_ms / 1000.0)
    fade_samples = int(sample_rate * fade_ms / 1000.0) if fade_ms > 0 else 0

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = []
        for i in range(num_samples):
            sample = (random.random() * 2.0 - 1.0) * volume
            if fade_samples > 0:
                if i < fade_samples:
                    sample *= i / fade_samples
                elif i >= num_samples - fade_samples:
                    sample *= (num_samples - 1 - i) / fade_samples
            int_sample = max(-32767, min(32767, int(sample * 32767)))
            frames.append(struct.pack("<h", int_sample))
        wf.writeframes(b"".join(frames))
    return buf.getvalue()


def _generate_two_tone_wav(
    freq1: float,
    freq2: float,
    duration_ms: int,
    sample_rate: int = 22050,
    volume: float = 0.5,
) -> bytes:
    """Two-tone chime: freq1 for first half, freq2 for second half."""
    half = duration_ms // 2
    num_samples = int(sample_rate * duration_ms / 1000.0)
    half_samples = num_samples // 2

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = []
        for i in range(num_samples):
            t = i / sample_rate
            freq = freq1 if i < half_samples else freq2
            sample = math.sin(2.0 * math.pi * freq * t) * volume
            # Fade out
            fade_samples = int(sample_rate * 30 / 1000.0)
            if i >= num_samples - fade_samples and fade_samples > 0:
                sample *= (num_samples - 1 - i) / fade_samples
            int_sample = max(-32767, min(32767, int(sample * 32767)))
            frames.append(struct.pack("<h", int_sample))
        wf.writeframes(b"".join(frames))
    return buf.getvalue()


def _generate_chirp_wav(
    freq_start: float,
    freq_end: float,
    duration_ms: int,
    sample_rate: int = 22050,
    volume: float = 0.4,
) -> bytes:
    """Generate a chirp that sweeps from freq_start to freq_end."""
    num_samples = int(sample_rate * duration_ms / 1000.0)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = []
        for i in range(num_samples):
            t = i / sample_rate
            frac = i / max(num_samples - 1, 1)
            freq = freq_start + (freq_end - freq_start) * frac
            sample = math.sin(2.0 * math.pi * freq * t) * volume
            # Fade in/out
            fade = min(i / max(num_samples // 6, 1), (num_samples - 1 - i) / max(num_samples // 6, 1), 1.0)
            sample *= fade
            int_sample = max(-32767, min(32767, int(sample * 32767)))
            frames.append(struct.pack("<h", int_sample))
        wf.writeframes(b"".join(frames))
    return buf.getvalue()


# ---------------------------------------------------------------------------
# SFX Manager
# ---------------------------------------------------------------------------

class SfxManager:
    """Singleton that manages short sound effect playback."""

    _instance: Optional[SfxManager] = None
    _sounds: dict[str, pygame.mixer.Sound] = {}
    _muted: bool = False
    _volume: float = 0.7

    def __init__(self):
        if SfxManager._instance is not None:
            return
        SfxManager._instance = self
        self._build_sounds()

    # -- Singleton access --
    @classmethod
    def initialize(cls) -> SfxManager:
        """Create (or return) the singleton instance. Must be called after pygame.init()."""
        if cls._instance is None:
            cls._instance = cls()
            cls._instance._load_volume()
        return cls._instance

    # -- Volume persistence (mirrors VolumeManager in MusicPlayer.py) --
    def _load_volume(self) -> None:
        """Read SFX volume from settings.ini (0-1 scale)."""
        try:
            data = game_assets.read_settings_ini()
            cfg = configparser.ConfigParser()
            cfg.read_string(data)
            stored = cfg.getfloat("Settings", "sfx_volume", fallback=SfxManager._volume)
            SfxManager._apply_volume(stored)
            print(f"[SFX] Loaded volume from settings: {stored:.2f}")
        except Exception as e:
            print(f"[SFX] Could not load volume from settings: {e}")

    @classmethod
    def _apply_volume(cls, volume: float) -> None:
        """Set volume on all loaded sounds without persisting (used at startup)."""
        cls._volume = max(0.0, min(1.0, volume))
        inst = cls._instance
        if inst is None:
            return
        for snd in inst._sounds.values():
            try:
                snd.set_volume(cls._volume)
            except Exception:
                pass

    @classmethod
    def save_volume(cls) -> None:
        """Persist current SFX volume to settings.ini."""
        try:
            data = game_assets.read_settings_ini()
            cfg = configparser.ConfigParser()
            cfg.read_string(data)
            if "Settings" not in cfg:
                cfg["Settings"] = {}
            cfg["Settings"]["sfx_volume"] = str(cls._volume)
            buf = io.StringIO()
            cfg.write(buf)
            game_assets.write_settings_ini(buf.getvalue())
        except Exception as e:
            print(f"[SFX] Warning: could not save volume: {e}")

    @classmethod
    def get_instance(cls) -> SfxManager | None:
        return cls._instance

    # -- SFX file mapping: sound_id -> filename in bg_music/sfx/ --
    _SFX_FILES: dict[str, str] = {
        "card_draw": "Card_Draw.wav",
        "shuffle": "Deck_Shuffle.wav",
        "card_play": "play_card.wav",
        "end_phase": "end_phase.wav",
        "weave": "weave.wav",
        "dream": "Dream.wav",
        "pluck": "Pluck.wav",
        "peak": "peak.wav",
        "twirl": "twirl.wav",
        "gather": "gather.wav",
        "flip": "flip.wav",
        "tuck": "tuck.wav",
        "mana_gain": "mana_gain.wav",
        "mana_gain2": "mana_gain2.wav",
        "heroine_landing": "heroine_landing.wav",
        "charm_landing": "charm_landing.wav",
        "event_landing": "event_landing.wav",
        "click": "menu_select.wav",
        "click2": "menu_select2.wav",
        "pullup_card": "Pullup_Card.wav",
        "hth_levelup": "HTH_Levelup.wav",
        "surge": "surge.wav",
        "spark": "spark.wav",
        "turn_timeout": "turn_end_by_timeout.wav",
        "enter_queue": "enter_queue.wav",
        "queue_pop": "queue_pop.wav",
    }
    _SYNTH_FALLBACKS: dict[str, Callable[[], bytes]] = {
        "card_draw": lambda: _generate_chirp_wav(400, 1200, 80, volume=0.20),
        "shuffle": lambda: _generate_noise_wav(250, volume=0.22, fade_ms=30),
        "click": lambda: _generate_sine_wav(800, 60, volume=0.3, fade_ms=5),
        "click2": lambda: _generate_sine_wav(600, 70, volume=0.28, fade_ms=5),
        "card_play": lambda: _generate_noise_wav(120, volume=0.30, fade_ms=10),
        "end_phase": lambda: _generate_two_tone_wav(600, 900, 180, volume=0.35),
        "weave": lambda: _generate_chirp_wav(800, 2400, 200, volume=0.25),
        "dream": lambda: _generate_chirp_wav(1600, 300, 300, volume=0.18),
        "pluck": lambda: _generate_two_tone_wav(500, 800, 120, volume=0.22),
        "peak": lambda: _generate_chirp_wav(600, 1800, 180, volume=0.20),
        "twirl": lambda: _generate_chirp_wav(300, 1200, 150, volume=0.18),
        "gather": lambda: _generate_chirp_wav(300, 900, 160, volume=0.20),
        "flip": lambda: _generate_chirp_wav(800, 400, 100, volume=0.18),
        "tuck": lambda: _generate_sine_wav(300, 90, volume=0.18, fade_ms=15),
        "mana_gain": lambda: _generate_two_tone_wav(330, 660, 250, volume=0.22),
        "mana_gain2": lambda: _generate_two_tone_wav(440, 880, 220, volume=0.20),
        "heroine_landing": lambda: _generate_sine_wav(220, 200, volume=0.22, fade_ms=40),
        "charm_landing": lambda: _generate_chirp_wav(800, 1600, 150, volume=0.18),
        "event_landing": lambda: _generate_noise_wav(180, volume=0.20, fade_ms=30),
        "pullup_card": lambda: _generate_chirp_wav(200, 800, 100, volume=0.18),
        "hth_levelup": lambda: _generate_two_tone_wav(440, 880, 350, volume=0.30),
        "surge": lambda: _generate_chirp_wav(250, 950, 350, volume=0.22),    # rush of wind
        "spark": lambda: _generate_chirp_wav(1600, 300, 110, volume=0.18),   # zap
        "turn_timeout": lambda: _generate_two_tone_wav(240, 150, 700, volume=0.32),  # low gong
        "enter_queue": lambda: _generate_two_tone_wav(500, 800, 200, volume=0.25),
        "queue_pop": lambda: _generate_two_tone_wav(900, 1300, 180, volume=0.30),
    }

    # -- Variation map: sound_id -> list of variant sound_ids to randomly pick from --
    _VARIATION_MAP: dict[str, list[str]] = {
        "click": ["click", "click2"],
        "mana_gain": ["mana_gain", "mana_gain2"],
    }

    def _sfx_path(self, filename: str) -> str:
        """Resolve an sfx file path via game_assets."""
        return game_assets.bg_music_path(os.path.join("sfx", filename))

    def _try_load_wav(self, sound_id: str, filename: str) -> bool:
        """Attempt to load a WAV file from disk. Returns True on success."""
        path = self._sfx_path(filename)
        if not os.path.exists(path):
            return False
        try:
            snd = pygame.mixer.Sound(path)
            snd.set_volume(self._volume)
            self._sounds[sound_id] = snd
            return True
        except Exception as e:
            print(f"[SFX] Warning: could not load '{path}': {e}")
            return False

    def _build_sounds(self) -> None:
        """Load SFX from real WAV files where available, falling back to synthesis."""
        loaded_real = 0
        loaded_synth = 0

        # 1) Try loading real files from bg_music/sfx/
        for sound_id, filename in self._SFX_FILES.items():
            if self._try_load_wav(sound_id, filename):
                loaded_real += 1
            else:
                # Fall back to synthesized version
                factory = self._SYNTH_FALLBACKS.get(sound_id)
                if factory:
                    try:
                        snd = pygame.mixer.Sound(buffer=factory())
                        snd.set_volume(self._volume)
                        self._sounds[sound_id] = snd
                        loaded_synth += 1
                    except Exception as e:
                        print(f"[SFX] Warning: could not synthesize '{sound_id}': {e}")

        # 2) Synthesize-only sounds (no real file yet)
        for sound_id, factory in self._SYNTH_FALLBACKS.items():
            if sound_id in self._SFX_FILES:
                continue  # Already handled above
            if sound_id not in self._sounds:
                try:
                    snd = pygame.mixer.Sound(buffer=factory())
                    snd.set_volume(self._volume)
                    self._sounds[sound_id] = snd
                    loaded_synth += 1
                except Exception as e:
                    print(f"[SFX] Warning: could not synthesize '{sound_id}': {e}")

        if loaded_real > 0:
            print(f"[SFX] Loaded {loaded_real} real WAV(s) from bg_music/sfx/")
        if loaded_synth > 0:
            print(f"[SFX] Synthesized {loaded_synth} placeholder sound(s)")

    # -- Playback API --
    @classmethod
    def play(cls, sound_id: str) -> None:
        """Play a named sound effect (non-blocking). Safe to call before initialization.

        If sound_id has variants in _VARIATION_MAP, one is chosen at random.
        """
        inst = cls._instance
        if inst is None:
            return
        if cls._muted:
            return
        variants = cls._VARIATION_MAP.get(sound_id)
        if variants is not None:
            sound_id = random.choice(variants)
        snd = inst._sounds.get(sound_id)
        if snd is not None:
            try:
                snd.play()
            except Exception:
                pass

    @classmethod
    def get_volume(cls) -> float:
        """Get current SFX volume (0.0 to 1.0)."""
        return cls._volume

    @classmethod
    def set_volume(cls, volume: float) -> None:
        """Set SFX volume (0.0 to 1.0) and persist to settings.ini."""
        cls._apply_volume(volume)
        cls.save_volume()

    @classmethod
    def set_muted(cls, muted: bool) -> None:
        """Mute or unmute SFX."""
        cls._muted = muted
