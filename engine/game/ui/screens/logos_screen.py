"""
LogosScreen — browse and equip main menu title logos.
"""
import os
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.button import Button
import configparser

import game_assets
from card_economy import load_player_progress
from unlockables_data import LOGOS, is_unlocked, get_default_id, clear_logo_cache
from game.ui.menu_button import BackMenuButton
from game.ui.layouts.logos_screen_layout import LOGOS_SCREEN_LAYOUT


class LogosScreen(Screen):
    """Shows all logos; allows equipping unlocked ones."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.equipped_id = None
        self.unlocked_ids = set()

        root = FloatLayout()

        # --- Background ---
        self._cfg = LOGOS_SCREEN_LAYOUT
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

        # --- Scrollable grid ---
        content_cfg = self._cfg["content_area"]
        grid_cfg = self._cfg["grid"]
        self.scroll_view = ScrollView(
            pos_hint=content_cfg["pos_hint"],
            size_hint=content_cfg["size_hint"],
            do_scroll_x=False,
            do_scroll_y=True,
        )
        self.logo_grid = GridLayout(
            cols=grid_cfg["cols"],
            spacing=grid_cfg["spacing"],
            padding=grid_cfg["padding"],
            size_hint_y=None,
        )
        self.logo_grid.bind(minimum_height=self.logo_grid.setter("height"))
        self.scroll_view.add_widget(self.logo_grid)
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

    def go_back(self, instance):
        self.manager.current = "progress_unlockables"

    def on_enter(self, *args):
        """Refresh data and rebuild the list."""
        self._load_state()
        self._build_grid()

    def _load_state(self):
        """Load unlocked items from PlayerProgress and equipped from settings.ini."""
        progress = load_player_progress()
        self.unlocked_ids = progress.get("unlocked_items", set())

        config = configparser.ConfigParser()
        if os.path.exists("settings.ini"):
            config.read("settings.ini")
        self.equipped_id = config.get("customization", "current_logo",
                                       fallback=get_default_id("logo"))

    def _save_equipped(self, logo_id: str):
        """Save the equipped logo to settings.ini."""
        config = configparser.ConfigParser()
        if os.path.exists("settings.ini"):
            config.read("settings.ini")
        if "customization" not in config:
            config["customization"] = {}
        config["customization"]["current_logo"] = logo_id
        with open("settings.ini", "w") as f:
            config.write(f)
        self.equipped_id = logo_id
        clear_logo_cache()
        self._build_grid()

    def _build_grid(self):
        """Rebuild the logo grid."""
        self.logo_grid.clear_widgets()

        for logo in LOGOS:
            item_id = logo["id"]
            unlocked = is_unlocked(item_id, self.unlocked_ids)
            is_equipped = (item_id == self.equipped_id)

            cell_cfg = self._cfg["cell"]
            cell = BoxLayout(
                orientation="vertical",
                size_hint_y=None,
                height=cell_cfg["height"],
                padding=cell_cfg["padding"],
                spacing=cell_cfg["spacing"],
            )

            # Logo image preview
            img_cfg = self._cfg["image"]
            preview_path = logo.get("path", "")
            resolved_path = game_assets.resolve_media_path(preview_path)
            if os.path.exists(resolved_path):
                preview = Image(
                    source=resolved_path,
                    size_hint_y=img_cfg["size_hint_y"],
                    allow_stretch=True,
                    keep_ratio=True,
                )
            else:
                ph_cfg = self._cfg["placeholder"]
                preview = Label(
                    text="[No Art]",
                    font_size=ph_cfg["font_size"],
                    color=ph_cfg["color"],
                    size_hint_y=img_cfg["size_hint_y"],
                )
            cell.add_widget(preview)

            # Name
            name_cfg = self._cfg["name_label"]
            name_label = Label(
                text=logo["name"],
                font_size=name_cfg["font_size"],
                color=name_cfg["color"],
                halign="center",
                valign="middle",
                size_hint_y=0.15,
            )
            cell.add_widget(name_label)

            # Status
            status_cfg = self._cfg["status_label"]
            if unlocked:
                if is_equipped:
                    status_text = "Equipped"
                    status_color = status_cfg["color_equipped"]
                else:
                    status_text = "Owned"
                    status_color = status_cfg["color_owned"]
            else:
                unlock_hint = logo.get("quest_id", "").replace("_", " ").title()
                status_text = unlock_hint
                status_color = status_cfg["color_locked"]

            status_label = Label(
                text=status_text,
                font_size=status_cfg["font_size"],
                color=status_color,
                halign="center",
                valign="middle",
                size_hint_y=0.15,
            )
            cell.add_widget(status_label)

            # Action button
            if unlocked and not is_equipped:
                btn_cfg = self._cfg["action_button"]
                btn = Button(
                    text="Equip",
                    font_size=btn_cfg["font_size"],
                    size_hint_y=btn_cfg["size_hint_y"],
                    background_normal="",
                    background_color=btn_cfg["bg_color"],
                    color=btn_cfg["text_color"],
                )
                btn.bind(on_release=lambda b, lid=item_id: self._save_equipped(lid))
                cell.add_widget(btn)
            else:
                # Placeholder to keep layout consistent
                cell.add_widget(Label(size_hint_y=0.16))

            self.logo_grid.add_widget(cell)
