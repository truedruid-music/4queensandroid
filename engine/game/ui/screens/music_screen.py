"""
MusicScreen — browse and toggle background music tracks.

Shows all music tracks (locked and unlocked) with toggle switches to build
a personal playlist. Includes a now-playing display, volume slider, and
play/pause/next controls.
"""
import os
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.slider import Slider
from kivy.uix.switch import Switch
from kivy.uix.popup import Popup
from kivy.clock import Clock

from card_economy import load_player_progress, add_currency, unlock_item, get_currency
from unlockables_data import MUSIC_TRACKS, MUSIC_TRACKS_BY_ID, is_unlocked
from MusicPlayer import MusicManager
from game.ui.menu_button import BackMenuButton
from game.ui.layouts.music_screen_layout import MUSIC_SCREEN_LAYOUT


class MusicScreen(Screen):
    """Shows all music tracks; allows toggling on/off and playback control."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.unlocked_ids = set()
        self.currency = 0
        self._volume_updating = False  # guard against slider loop

        root = FloatLayout()

        self._cfg = MUSIC_SCREEN_LAYOUT

        # --- Background ---
        bg_cfg = self._cfg["background"]
        background = Image(
            source=bg_cfg["source"],
            pos_hint=bg_cfg["pos_hint"],
            size_hint=bg_cfg["size_hint"],
            allow_stretch=bg_cfg["allow_stretch"],
            keep_ratio=bg_cfg["keep_ratio"],
        )
        root.add_widget(background)

        # --- Title ---
        title_area = self._cfg["title_area"]
        title_cfg = self._cfg["title"]
        title = Label(
            text=title_cfg["text"],
            font_size=title_cfg["font_size"],
            font_name=title_cfg["font_name"],
            color=title_cfg["color"],
            pos_hint=title_area["pos_hint"],
            size_hint=title_area["size_hint"],
            halign="center",
            valign="middle",
        )
        root.add_widget(title)

        # --- Now Playing section ---
        np_area = self._cfg["now_playing_area"]
        self._now_playing_box = BoxLayout(
            orientation="horizontal",
            pos_hint=np_area["pos_hint"],
            size_hint=np_area["size_hint"],
            spacing=6,
            padding=4,
        )

        # Track name label
        np_label_cfg = self._cfg["now_playing_label"]
        self._now_playing_label = Label(
            text="Now Playing: —",
            font_size=np_label_cfg["font_size"],
            color=np_label_cfg["color"],
            halign="left",
            valign="middle",
            size_hint_x=np_label_cfg["size_hint_x"],
        )
        self._now_playing_label.bind(
            texture_size=lambda inst, val: setattr(inst, "text_size", val)
        )
        self._now_playing_box.add_widget(self._now_playing_label)

        # Controls row (play/pause, next, volume)
        controls_cfg = self._cfg["now_playing_controls"]
        controls_box = BoxLayout(
            orientation="horizontal",
            spacing=controls_cfg["spacing"],
            padding=controls_cfg["padding"],
            size_hint_x=controls_cfg["size_hint_x"],
        )

        # Play/Pause button
        pp_cfg = self._cfg["play_pause_button"]
        self._play_pause_btn = Button(
            text="» Play",
            font_size=pp_cfg["font_size"],
            size_hint_x=pp_cfg["size_hint_x"],
            background_normal="",
            background_color=pp_cfg["bg_color_play"],
            color=pp_cfg["text_color"],
        )
        self._play_pause_btn.bind(on_release=self._on_play_pause)
        controls_box.add_widget(self._play_pause_btn)

        # Next button
        next_cfg = self._cfg["next_button"]
        next_btn = Button(
            text="» Next",
            font_size=next_cfg["font_size"],
            size_hint_x=next_cfg["size_hint_x"],
            background_normal="",
            background_color=next_cfg["bg_color"],
            color=next_cfg["text_color"],
        )
        next_btn.bind(on_release=self._on_next_track)
        controls_box.add_widget(next_btn)

        # Volume slider
        slider_cfg = self._cfg["volume_slider"]
        self._volume_slider = Slider(
            min=slider_cfg["min"],
            max=slider_cfg["max"],
            step=slider_cfg["step"],
            size_hint_x=slider_cfg["size_hint_x"],
        )
        self._volume_slider.bind(value=self._on_volume_change)
        controls_box.add_widget(self._volume_slider)

        # Volume label
        vol_label_cfg = self._cfg["volume_label"]
        self._volume_label = Label(
            text="100%",
            font_size=vol_label_cfg["font_size"],
            color=vol_label_cfg["color"],
            halign="center",
            valign="middle",
            size_hint_x=vol_label_cfg["size_hint_x"],
        )
        controls_box.add_widget(self._volume_label)

        self._now_playing_box.add_widget(controls_box)
        root.add_widget(self._now_playing_box)

        # --- Track list area ---
        content_cfg = self._cfg["content_area"]
        self.scroll_view = ScrollView(
            pos_hint=content_cfg["pos_hint"],
            size_hint=content_cfg["size_hint"],
            do_scroll_x=False,
            do_scroll_y=True,
        )
        self._track_list = BoxLayout(
            orientation="vertical",
            spacing=6,
            padding=8,
            size_hint_y=None,
        )
        self._track_list.bind(minimum_height=self._track_list.setter("height"))
        self.scroll_view.add_widget(self._track_list)
        root.add_widget(self.scroll_view)

        # --- Back button ---
        back_cfg = self._cfg["back_button_area"]
        back_btn = BackMenuButton(
            text="Back",
            pos_hint=back_cfg["pos_hint"],
            size_hint=back_cfg["size_hint"],
        )
        back_btn.bind(on_release=self.go_back)
        root.add_widget(back_btn)

        self.add_widget(root)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def go_back(self, instance):
        self.manager.current = "progress_unlockables"

    def on_enter(self, *args):
        self._load_state()
        self._refresh_now_playing()
        self._refresh_volume_slider()
        # Start a periodic refresh for the now-playing label
        self._now_playing_clock = Clock.schedule_interval(
            lambda dt: self._refresh_now_playing(), 2.0
        )
        self._build_track_list()

    def on_leave(self, *args):
        if hasattr(self, "_now_playing_clock") and self._now_playing_clock:
            self._now_playing_clock.cancel()
            self._now_playing_clock = None

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------

    def _load_state(self):
        """Load unlocked items and currency from PlayerProgress.xml."""
        progress = load_player_progress()
        self.unlocked_ids = progress.get("unlocked_items", set())
        self.currency = progress.get("currency", 0)

    # ------------------------------------------------------------------
    # Now Playing display
    # ------------------------------------------------------------------

    def _refresh_now_playing(self):
        """Update the now-playing label and play/pause button."""
        mgr = MusicManager.get_instance()
        if mgr is None:
            self._now_playing_label.text = "Now Playing: —"
            self._play_pause_btn.text = "» Play"
            self._play_pause_btn.background_color = self._cfg["play_pause_button"]["bg_color_play"]
            return

        track_name = mgr.get_current_track_name()
        if track_name and mgr.is_playing:
            self._now_playing_label.text = f"Now Playing: {track_name}"
        elif track_name and not mgr.is_playing:
            self._now_playing_label.text = f"Paused: {track_name}"
        else:
            self._now_playing_label.text = "Now Playing: —"

        pp_cfg = self._cfg["play_pause_button"]
        if mgr.is_playing:
            self._play_pause_btn.text = "Pause"
            self._play_pause_btn.background_color = pp_cfg["bg_color_pause"]
        else:
            self._play_pause_btn.text = "» Play"
            self._play_pause_btn.background_color = pp_cfg["bg_color_play"]

    def _refresh_volume_slider(self):
        """Sync the volume slider with the VolumeManager's current value."""
        mgr = MusicManager.get_instance()
        if mgr is None:
            return
        self._volume_updating = True
        self._volume_slider.value = mgr.volume_manager.volume
        self._volume_updating = False
        self._update_volume_label(mgr.volume_manager.volume)

    def _update_volume_label(self, value: float):
        """Update the volume percentage label."""
        pct = int(value * 100)
        self._volume_label.text = f"{pct}%"

    # ------------------------------------------------------------------
    # Control handlers
    # ------------------------------------------------------------------

    def _on_play_pause(self, instance):
        """Toggle play/pause."""
        mgr = MusicManager.get_instance()
        if mgr is None:
            return
        if mgr.is_playing:
            mgr.pause()
        else:
            if mgr.get_current_track_id() is None and mgr.active_playlist:
                mgr.start()
            else:
                mgr.resume()
        self._refresh_now_playing()

    def _on_next_track(self, instance):
        """Skip to the next track."""
        mgr = MusicManager.get_instance()
        if mgr is not None:
            mgr.play_next()
            self._refresh_now_playing()

    def _on_volume_change(self, instance, value):
        """Handle volume slider change, guarding against update loops."""
        if self._volume_updating:
            return
        mgr = MusicManager.get_instance()
        if mgr is None:
            return
        self._volume_updating = True
        mgr.volume_manager.set_volume(value)
        self._update_volume_label(value)
        self._volume_updating = False

    # ------------------------------------------------------------------
    # Track list
    # ------------------------------------------------------------------

    def _build_track_list(self):
        """Rebuild the scrollable track list."""
        self._track_list.clear_widgets()
        mgr = MusicManager.get_instance()

        for track in MUSIC_TRACKS:
            item_id = track["id"]
            unlocked = is_unlocked(item_id, self.unlocked_ids)
            is_active = mgr is not None and mgr.is_track_active(item_id) if mgr else True

            row_cfg = self._cfg["track_row"]
            row = BoxLayout(
                orientation="horizontal",
                size_hint_y=None,
                height=row_cfg["height"],
                padding=row_cfg["padding"],
                spacing=row_cfg["spacing"],
            )

            # Track name
            name_cfg = self._cfg["track_name"]
            name_label = Label(
                text=track["name"],
                font_size=name_cfg["font_size"],
                color=name_cfg["color_owned"] if unlocked else name_cfg["color_locked"],
                halign="left",
                valign="middle",
                size_hint_x=name_cfg["size_hint_x"],
            )
            name_label.bind(
                texture_size=lambda inst, val: setattr(inst, "text_size", val)
            )
            row.add_widget(name_label)

            # Status label
            status_cfg = self._cfg["track_status"]
            unlock_type = track.get("unlock_type", "default")
            if unlocked:
                status_text = "Default" if unlock_type == "default" else "Owned"
                status_color = (
                    status_cfg["color_default"]
                    if unlock_type == "default"
                    else status_cfg["color_purchased"]
                )
            elif unlock_type == "quest":
                status_text = f"{track.get('description', 'Complete a quest')}"
                status_color = status_cfg["color_locked"]
            else:
                price = track.get("price_currency", 2000)
                status_text = f"{price}¢"
                status_color = status_cfg["color_locked"]

            status_label = Label(
                text=status_text,
                font_size=status_cfg["font_size"],
                color=status_color,
                halign="center",
                valign="middle",
                size_hint_x=status_cfg["size_hint_x"],
            )
            row.add_widget(status_label)

            # Toggle switch (only for unlocked tracks)
            toggle_cfg = self._cfg["toggle_switch"]
            toggle = Switch(
                active=is_active,
                size_hint_x=toggle_cfg["size_hint_x"],
                disabled=not unlocked,
            )
            toggle.bind(active=lambda sw, val, tid=item_id: self._on_toggle(tid, val))
            row.add_widget(toggle)

            # Action button
            btn_cfg = self._cfg["action_button"]
            if unlocked:
                action_btn = Button(
                    text="Play Now",
                    font_size=btn_cfg["font_size"],
                    size_hint_x=btn_cfg["size_hint_x"],
                    background_normal="",
                    background_color=btn_cfg["bg_color"],
                    color=btn_cfg["text_color"],
                )
                action_btn.bind(
                    on_release=lambda b, tid=item_id: self._on_play_now(tid)
                )
                row.add_widget(action_btn)
            elif unlock_type == "store":
                # Purchase button for locked store tracks
                price = track.get("price_currency", 2000)
                can_afford = self.currency >= price
                purchase_cfg = self._cfg["purchase_button"]
                purchase_btn = Button(
                    text=f"Buy ({price}¢)",
                    font_size=purchase_cfg["font_size"],
                    size_hint_x=purchase_cfg["size_hint_x"],
                    background_normal="",
                    background_color=(
                        purchase_cfg["bg_color"]
                        if can_afford
                        else purchase_cfg["bg_color_disabled"]
                    ),
                    color=(
                        purchase_cfg["text_color"]
                        if can_afford
                        else purchase_cfg["text_color_disabled"]
                    ),
                    disabled=not can_afford,
                )
                purchase_btn.bind(
                    on_release=lambda b, tid=item_id, p=price: self._show_purchase_confirm(tid, p)
                )
                row.add_widget(purchase_btn)
            else:
                # Quest-locked: no action button, just spacer
                row.add_widget(Label(size_hint_x=self._cfg["action_button"]["size_hint_x"]))

            self._track_list.add_widget(row)

    # ------------------------------------------------------------------
    # Toggle & playback actions
    # ------------------------------------------------------------------

    def _on_toggle(self, track_id: str, active: bool):
        """Handle toggle switch change for a track."""
        mgr = MusicManager.get_instance()
        if mgr is None:
            return
        mgr.toggle_track(track_id, active)
        # If user just toggled ON and nothing is playing, start playback
        if active and not mgr.is_playing and mgr.active_playlist:
            mgr.start()
        self._refresh_now_playing()

    def _on_play_now(self, track_id: str):
        """Immediately play the selected track."""
        mgr = MusicManager.get_instance()
        if mgr is None:
            return
        # Ensure the track is active in the playlist
        if not mgr.is_track_active(track_id):
            mgr.toggle_track(track_id, True)
        mgr.play_track(track_id)
        mgr.is_playing = True
        mgr._ensure_end_check()
        self._refresh_now_playing()

    # ------------------------------------------------------------------
    # Purchase flow (same pattern as cardbacks_screen)
    # ------------------------------------------------------------------

    def _show_purchase_confirm(self, track_id: str, price: int):
        """Show confirmation popup before purchasing a track."""
        track_data = MUSIC_TRACKS_BY_ID.get(track_id, {})
        popup_cfg = self._cfg["confirmation_popup"]

        content = BoxLayout(
            orientation="vertical",
            padding=popup_cfg["padding"],
            spacing=popup_cfg["spacing"],
        )

        content.add_widget(Label(
            text=f"Buy {track_data.get('name', 'Track')} for {price}¢?",
            font_size=popup_cfg["text_font_size"],
            color=popup_cfg["text_color"],
            halign="center",
            valign="middle",
            size_hint_y=None,
            height=50,
        ))

        buttons = BoxLayout(
            orientation="horizontal",
            spacing=popup_cfg["button_spacing"],
            size_hint_y=None,
            height=60,
        )

        cancel_btn = Button(
            text="Cancel",
            background_normal="",
            background_color=popup_cfg["cancel_bg"],
            color=(1, 1, 1, 1),
        )
        confirm_btn = Button(
            text="Confirm",
            background_normal="",
            background_color=popup_cfg["confirm_bg"],
            color=(1, 1, 1, 1),
        )

        popup = Popup(
            title=popup_cfg["title"],
            content=content,
            size_hint=popup_cfg["size_hint"],
            auto_dismiss=False,
        )
        cancel_btn.bind(on_release=popup.dismiss)
        confirm_btn.bind(
            on_release=lambda *_: self._purchase_track(track_id, price, popup)
        )

        buttons.add_widget(cancel_btn)
        buttons.add_widget(confirm_btn)
        content.add_widget(buttons)
        popup.open()

    def _purchase_track(self, track_id: str, price: int, popup):
        """Execute the purchase: deduct currency, unlock, auto-toggle, notify."""
        popup.dismiss()

        current_balance = get_currency()
        if current_balance < price:
            self._show_toast("Not enough currency!")
            return

        add_currency(-price)
        unlock_item(track_id)
        # Auto-toggle the newly purchased track ON
        mgr = MusicManager.get_instance()
        if mgr is not None:
            mgr.toggle_track(track_id, True)
            if not mgr.is_playing:
                mgr.start()
        self._show_toast(f"{MUSIC_TRACKS_BY_ID.get(track_id, {}).get('name', 'Track')} unlocked!")
        self._load_state()
        self._build_track_list()
        self._refresh_now_playing()

    # ------------------------------------------------------------------
    # Toast notification
    # ------------------------------------------------------------------

    def _show_toast(self, message: str):
        """Show a brief floating toast notification."""
        toast_cfg = self._cfg["toast"]
        toast = Label(
            text=message,
            font_size=toast_cfg["font_size"],
            color=toast_cfg["text_color"],
            size_hint=(None, None),
            height=50,
            halign="center",
            valign="middle",
            pos_hint={"center_x": 0.5, "top": 0.95},
        )
        toast.bind(texture_size=lambda inst, val: setattr(inst, "width", val[0] + 30))

        from kivy.graphics import Color, Rectangle
        with toast.canvas.before:
            Color(*toast_cfg["bg_color"])
            toast._bg_rect = Rectangle(pos=toast.pos, size=toast.size)
            toast.bind(
                pos=lambda inst, _v: setattr(inst._bg_rect, "pos", inst.pos),
                size=lambda inst, _v: setattr(inst._bg_rect, "size", inst.size),
            )

        self.add_widget(toast)
        Clock.schedule_once(lambda dt: self.remove_widget(toast), toast_cfg["duration"])
