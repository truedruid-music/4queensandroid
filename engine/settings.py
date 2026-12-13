import configparser
import io
import pygame
import os
from kivy.uix.boxlayout import BoxLayout
from game.ui.menu_button import SfxButton as Button
from kivy.uix.label import Label
from kivy.uix.slider import Slider
from kivy.uix.screenmanager import Screen
from kivy.core.window import Window
from MusicPlayer import VolumeManager
from sfx import SfxManager
import game_assets

class Settings(Screen):
    def __init__(self, p_volume_manager, **kwargs):
        super(Settings, self).__init__(**kwargs)
        
        # Initialize the configparser to read and write settings
        self.config = configparser.ConfigParser()

        # Read settings via game_assets (dev mode: filesystem; packaged: RW archive)
        try:
            data = game_assets.read_settings_ini()
            self.config.read_string(data)
        except (FileNotFoundError, IOError):
            # First run — apply defaults
            self.config["DEFAULT"] = {}
            self.config["Settings"] = {"volume": "50", "username": "Player1"}
        
        self._volume_updating = False  # guard against slider update loops

        layout = BoxLayout(orientation='vertical', padding=10, spacing=10)

        # Create a label and slider for music volume control
        music_label = Label(text='Music Volume')
        # Read volume from the shared VolumeManager (which persists in 0-1 scale),
        # then convert to the 0-100 scale the slider uses internally.
        self.volume_manager = p_volume_manager
        initial_music = int(self.volume_manager.volume * 100)
        self.volume_slider = Slider(min=0, max=100, value=initial_music)
        self.volume_slider.bind(value=self.on_music_slider_value_change)

        # Create a label and slider for SFX volume control
        sfx_label = Label(text='SFX Volume')
        initial_sfx = int(SfxManager.get_volume() * 100)
        self._sfx_volume_updating = False
        self.sfx_volume_slider = Slider(min=0, max=100, value=initial_sfx)
        self.sfx_volume_slider.bind(value=self.on_sfx_slider_value_change)

        # Create a back button to return to the main menu
        back_button = Button(text='Back', on_release=self.go_back)
        
        # Add widgets to the layout
        layout.add_widget(music_label)
        layout.add_widget(self.volume_slider)
        layout.add_widget(sfx_label)
        layout.add_widget(self.sfx_volume_slider)
        layout.add_widget(back_button)
        
        self.add_widget(layout)
        
    def on_enter(self, *args):
        """Refresh sliders from their managers when screen is shown."""
        self._volume_updating = True
        self._sfx_volume_updating = True
        self.volume_slider.value = int(self.volume_manager.volume * 100)
        self.sfx_volume_slider.value = int(SfxManager.get_volume() * 100)
        self._volume_updating = False
        self._sfx_volume_updating = False

    def go_back(self, instance):
        # Save the settings when the user goes back to the main menu
        self.save_settings()
        self.manager.current = 'menu'

    def save_settings(self):
        # Save the current settings to the config file
        # Volume is stored as 0-1 float (consistent with VolumeManager),
        # but the slider displays 0-100, so convert appropriately.
        if 'Settings' not in self.config:
            self.config['Settings'] = {}
        self.config['Settings'].update({
            'volume': str(self.volume_manager.volume),
            'sfx_volume': str(SfxManager.get_volume()),
        })
        buf = io.StringIO()
        self.config.write(buf)
        game_assets.write_settings_ini(buf.getvalue())

    def on_music_slider_value_change(self, instance, value):
        """Update the shared music volume manager and persist."""
        if self._volume_updating:
            return
        self._volume_updating = True
        self.volume_manager.set_volume(value/100)
        self._volume_updating = False

    def on_sfx_slider_value_change(self, instance, value):
        """Update the SFX volume and persist."""
        if self._sfx_volume_updating:
            return
        self._sfx_volume_updating = True
        SfxManager.set_volume(value/100)
        self._sfx_volume_updating = False
