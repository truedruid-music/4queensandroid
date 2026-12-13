from kivy.uix.modalview import ModalView
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.boxlayout import BoxLayout
from kivy.clock import Clock
from kivy.uix.slider import Slider
import pygame
import os
import configparser

pygame.mixer.init()

class VolumeManager:
    """A shared manager for controlling the volume."""
    def __init__(self):

        import game_assets
        # Initialize the configparser to read and write settings
        self.config = configparser.ConfigParser()

        # Read settings via game_assets (dev mode: filesystem; packaged: RW archive)
        try:
            data = game_assets.read_settings_ini()
            self.config.read_string(data)
        except (FileNotFoundError, IOError):
            self.config["DEFAULT"] = {}

        self.volume = float(self.config.get('Settings', 'volume', fallback=0.0))    #get the volume from the settings file
        print(f"Volume set to: {self.volume}")  # Debugging line
        pygame.mixer.music.set_volume(self.volume)  # Set the volume for the music player

    def set_volume(self, value):
        """Set the volume, update the music, and persist to settings.ini."""
        self.volume = value
        pygame.mixer.music.set_volume(value)
        print(f"Setting volume to: {value}")  # Debugging line
        self.config.set('Settings', 'volume', str(value))
        # Persist to disk so the value survives app restarts
        import io
        buf = io.StringIO()
        self.config.write(buf)
        import game_assets
        game_assets.write_settings_ini(buf.getvalue())


class MusicManager:
    """Singleton managing background music lifecycle.

    Created once in main.py ``_finalize_setup()`` via ``MusicManager.initialize()``.
    Uses the active playlist from settings.ini to determine which tracks play,
    cycling to the next track automatically when the current one ends.
    """

    _instance = None
    _END_CHECK_INTERVAL = 0.5  # seconds between end-of-track polls

    def __init__(self):
        self.volume_manager = VolumeManager()
        self.active_playlist: list[str] = []
        self.current_index: int = 0
        self.is_playing: bool = False
        self._end_check_event = None  # Clock interval for end-of-track polling
        self._current_track_id: str | None = None

    # ------------------------------------------------------------------
    # Singleton lifecycle
    # ------------------------------------------------------------------

    @classmethod
    def initialize(cls) -> "MusicManager":
        """Create the singleton and load the active playlist from disk."""
        if cls._instance is None:
            cls._instance = cls()
            cls._instance._load_playlist()
        return cls._instance

    @classmethod
    def get_instance(cls) -> "MusicManager | None":
        """Return the singleton instance, or None if not yet initialized."""
        return cls._instance

    # ------------------------------------------------------------------
    # Playlist persistence
    # ------------------------------------------------------------------

    def _load_playlist(self) -> None:
        """Reload the active playlist from settings.ini."""
        from card_economy import load_active_playlist
        self.active_playlist = load_active_playlist()

    def _save_playlist(self) -> None:
        """Persist the current active playlist to settings.ini."""
        from card_economy import save_active_playlist
        save_active_playlist(self.active_playlist)

    # ------------------------------------------------------------------
    # Playback control
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Begin playing from the first active track. Safe to call multiple times."""
        if not self.active_playlist:
            return
        self.current_index = 0
        self.is_playing = True
        self._play_current()
        self._ensure_end_check()

    def stop(self) -> None:
        """Stop playback and cancel end-of-track polling."""
        self.is_playing = False
        self._cancel_end_check()
        pygame.mixer.music.stop()
        self._current_track_id = None

    def pause(self) -> None:
        """Pause music without cancelling end-of-track polling."""
        self.is_playing = False
        pygame.mixer.music.pause()

    def resume(self) -> None:
        """Resume paused music."""
        self.is_playing = True
        pygame.mixer.music.unpause()
        self._ensure_end_check()

    def play_track(self, track_id: str) -> None:
        """Load and play a specific track by ID once (no loop).

        End-of-track polling advances to the next track automatically.
        """
        import game_assets
        from unlockables_data import MUSIC_TRACKS_BY_ID

        track = MUSIC_TRACKS_BY_ID.get(track_id)
        if not track:
            return
        file_path = game_assets.resolve_media_path(track["file"])
        if not os.path.exists(file_path):
            print(f"[MusicManager] Track file not found: {file_path}")
            return
        self._current_track_id = track_id
        pygame.mixer.music.load(file_path)
        pygame.mixer.music.play()  # play once — end-of-track detector advances

    def play_next(self, dt=None) -> None:
        """Advance to the next track immediately. Resets the end-of-track timer."""
        if not self.active_playlist or not self.is_playing:
            return
        self.current_index = (self.current_index + 1) % len(self.active_playlist)
        # Reset end-check timer so manual advance doesn't get double-triggered
        self._cancel_end_check()
        self._play_current()
        self._ensure_end_check()

    # ------------------------------------------------------------------
    # Playlist management (for the music sub-screen)
    # ------------------------------------------------------------------

    def toggle_track(self, track_id: str, active: bool) -> None:
        """Add or remove a track from the active playlist. Persists to settings.ini.

        If the currently playing track is toggled off, advances to the next
        active track or stops if none remain.
        """
        if active and track_id not in self.active_playlist:
            self.active_playlist.append(track_id)
        elif not active and track_id in self.active_playlist:
            self.active_playlist.remove(track_id)
            # If we removed the currently playing track, skip forward.
            if track_id == self._current_track_id and self.is_playing:
                if self.active_playlist:
                    self.current_index = self.current_index % len(self.active_playlist)
                    self._play_current()
                else:
                    self.stop()
        self._save_playlist()

    def refresh_playlist(self) -> None:
        """Reload the active playlist from disk (called when external changes occur)."""
        from card_economy import load_active_playlist
        new_playlist = load_active_playlist()
        if new_playlist == self.active_playlist:
            return
        self.active_playlist = new_playlist
        # If the current track was removed, reset to first track.
        if self._current_track_id not in self.active_playlist:
            self.current_index = 0
            if self.is_playing and self.active_playlist:
                self._play_current()
            elif not self.active_playlist:
                self.stop()

    # ------------------------------------------------------------------
    # Query helpers
    # ------------------------------------------------------------------

    def get_current_track_id(self) -> str | None:
        """Return the ID of the currently playing track, or None."""
        return self._current_track_id

    def get_current_track_name(self) -> str:
        """Return the display name of the currently playing track, or empty string."""
        from unlockables_data import MUSIC_TRACKS_BY_ID
        if self._current_track_id:
            track = MUSIC_TRACKS_BY_ID.get(self._current_track_id)
            if track:
                return track["name"]
        return ""

    def is_track_active(self, track_id: str) -> bool:
        """Return True if the track is in the active playlist."""
        return track_id in self.active_playlist

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _play_current(self) -> None:
        """Play the track at ``self.current_index``."""
        if not self.active_playlist:
            return
        track_id = self.active_playlist[self.current_index]
        self.play_track(track_id)

    def _ensure_end_check(self) -> None:
        """Start the 0.5s end-of-track polling if not already running.

        When a track finishes naturally (pygame.mixer.music.get_busy() returns
        False), the poller calls play_next() to advance to the next track.
        Resetting this timer on manual advances prevents double-triggers.
        """
        if self._end_check_event is None:
            self._end_check_event = Clock.schedule_interval(
                self._poll_track_end, self._END_CHECK_INTERVAL,
            )

    def _cancel_end_check(self) -> None:
        """Cancel end-of-track polling if running."""
        if self._end_check_event is not None:
            self._end_check_event.cancel()
            self._end_check_event = None

    def _poll_track_end(self, dt) -> None:
        """Check if the current track has finished playing."""
        if not self.is_playing:
            return  # paused or stopped — don't advance
        if not self.active_playlist:
            return
        if not pygame.mixer.music.get_busy():
            # Track ended naturally — advance to next
            self.play_next()


class MusicPlayer(ModalView):
    def __init__(self, p_volume_manager, **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (0.2, 0.1)  # Pop-up size, can be adjusted
        self.pos_hint = {'center_x': 0.1, 'center_y': 0.9}  # Pop-up position
        self.auto_dismiss = True     # Allows the user to dismiss by tapping outside
        self.opacity = 0.5            # Make the pop-up semi-transparent

        # Initialize the volume manager
        self.volume_manager = p_volume_manager

        import game_assets
        # Initialize the configparser to read and write settings
        self.config = configparser.ConfigParser()

        # Read settings via game_assets (dev mode: filesystem; packaged: RW archive)
        try:
            data = game_assets.read_settings_ini()
            self.config.read_string(data)
        except (FileNotFoundError, IOError):
            self.config["DEFAULT"] = {}

        self.current_track = 1  # Track number to start with
        # Initialize pygame mixer and load the background music
        #pygame.mixer.init()
        #Start from track1 by default
        self.current_track_filename = game_assets.bg_music_path("bg_music1.mp3")

        # Create layout for the music player
        layout = BoxLayout(orientation='vertical', spacing=10, padding=10)

        # Now Playing label
        self.track_label = Label(text="Now Playing: Track Name", font_size=18, halign="center", valign="middle")
        self.track_label.bind(size=self.track_label.setter('text_size'))  # Auto-wrap text
        layout.add_widget(self.track_label)

        # Create a label and slider for volume control
        volume_label = Label(text='Volume')
        # Volume slider
        self.volume_slider = Slider(min=0, max=1, value=self.volume_manager.volume, step=0.01)
        self.volume_slider.bind(value=self.on_slider_value_change)  # Bind slider value to adjust_volume method
        self.volume_slider.size_hint = (0.5, 1)
        # Control buttons
        control_layout = BoxLayout(orientation='horizontal', spacing=10)
        self.play_button = Button(text="Play", size_hint=(0.5, 1))
        self.stop_button = Button(text="Stop", size_hint=(0.5, 1))
        self.stop_button.bind(on_release=self.stop_music)   # Stop the music player
        self.next_button = Button(text="Next", size_hint=(0.5, 1))
        self.next_button.bind(on_release=self.update_track)   # Skip to the next track

        # Add buttons to control layout
        control_layout.add_widget(self.play_button)
        control_layout.add_widget(self.stop_button)
        control_layout.add_widget(self.next_button)
        control_layout.add_widget(volume_label)
        control_layout.add_widget(self.volume_slider)

        layout.add_widget(control_layout)

        # Add the layout to the ModalView
        self.add_widget(layout)

        pygame.mixer.music.load(self.current_track_filename)
        #p_volume_manager.set_volume(self.config.get("volume",))  # Set the volume from the slider
        pygame.mixer.music.play(-1)  # Play the music in a loop

        Clock.schedule_interval(self.update_track, 120) #every 2 minutes, update to a new bg track.

    def next_track(self, instance=None):
        """Increase the current track number. 
        This first checks to see if the next track exists, 
        if not, it loops back to the first
        Returns the new track number."""

        self.current_track += 1

        if self.current_track > 7:  # loop back after all available tracks
            self.current_track = 1

        return self.current_track
    
    def play_music(self, dt=None, input=None):
        """Play the music player."""
        #check to see if pygame has a track loaded
        if not pygame.mixer.music.get_busy() or input == None:
            pygame.mixer.music.load(self.current_track_filename)
            pygame.mixer.music.play(-1)
            return
        if (pygame.mixer.music.get_busy()):
            pygame.mixer.music.pause()
        else:
            pygame.mixer.music.unpause()

    def update_track(self, dt=None, track_number=None):
        """Update the displayed track name to the track_number inserted as a parameter 
        and play it on a loop.
        if None is passed, it will play the next track in the sequence."""

        #First thing, check if the current track entered is None
        if (track_number == None):
            track_number = self.next_track()    #if it is, get the next_track number

        self.track_label.text = f"Now Playing: Track {track_number}!"
        import game_assets
        self.current_track_filename = game_assets.bg_music_path(f"bg_music{track_number}.mp3")
        self.current_track = track_number

        #lets fade the music out for 3 seconds, then start the new track
        fadeout_time = 3000 #time in milliseconds
        pygame.mixer.music.fadeout(fadeout_time)
        print(f"Fading Out @ {Clock.get_time()}")

        #schedule the new track to play after 3 seconds, the same as the fadeout time
        Clock.schedule_once(self.play_music, fadeout_time/1000) #convert milliseconds to seconds

    def show_for_duration(self, duration=5):
        """
        Show the modal view for a specific duration, then auto-dismiss.
        :param duration: How long the modal should stay open (seconds).
        """
        self.open()
        #if the current screen is not being hovered on, close the modal after the duration
        if not self.collide_point(*self.to_widget(*self._window.mouse_pos)):
            Clock.schedule_once(lambda dt: self.dismiss(), duration)
        else:
            Clock.schedule_once(lambda dt: self.show_for_duration(duration), 1)

    def stop_music(self, instance=None):
        """Stop the music player and dismiss the pop-up."""
        pygame.mixer.music.stop()
        #should also stop the clock schedule for the next track
        Clock.unschedule(self.update_track)
        self.dismiss()


    def on_slider_value_change(self, instance, value):
        """Update the shared volume manager."""
        self.volume_manager.set_volume(value)
