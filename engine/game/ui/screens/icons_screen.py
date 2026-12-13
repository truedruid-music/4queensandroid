"""
IconsScreen — browse and equip player portrait icons (heroine avatars).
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

import game_assets
from card_economy import load_player_progress, save_equipped_icon
from unlockables_data import ICONS, is_unlocked
from game.ui.menu_button import BackMenuButton
from game.ui.layouts.icons_screen_layout import ICONS_SCREEN_LAYOUT


class IconsScreen(Screen):
    """Shows all heroine icons; allows equipping unlocked ones."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.equipped_id = None
        self.unlocked_ids = set()
        self.completed_quests = set()
        self.quest_progress = {}

        root = FloatLayout()

        # --- Background ---
        self._cfg = ICONS_SCREEN_LAYOUT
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
        self.icon_grid = GridLayout(
            cols=grid_cfg["cols"],
            spacing=grid_cfg["spacing"],
            padding=grid_cfg["padding"],
            size_hint_y=None,
        )
        self.icon_grid.bind(minimum_height=self.icon_grid.setter("height"))
        self.scroll_view.add_widget(self.icon_grid)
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
        self._load_state()
        self._build_grid()

    def _load_state(self):
        """Load unlocked items, equipped icon, quest completion data."""
        progress = load_player_progress()
        self.unlocked_ids = progress.get("unlocked_items", set())
        self.completed_quests = progress.get("completed_quests", set())
        self.quest_progress = progress.get("quest_progress", {})
        self.equipped_id = progress.get("current_icon", "")

    def _save_equipped(self, icon_id: str):
        save_equipped_icon(icon_id)
        self.equipped_id = icon_id
        self._build_grid()

    def _build_grid(self):
        """Rebuild the icon grid."""
        self.icon_grid.clear_widgets()

        for icon in ICONS:
            item_id = icon["id"]
            unlocked = is_unlocked(item_id, self.unlocked_ids)
            is_equipped = (item_id == self.equipped_id)
            has_art = icon.get("has_art", False)

            cell_cfg = self._cfg["cell"]
            cell = BoxLayout(
                orientation="vertical",
                size_hint_y=None,
                height=cell_cfg["height"],
                padding=cell_cfg["padding"],
                spacing=cell_cfg["spacing"],
            )

            # Icon preview image
            img_cfg = self._cfg["image"]
            icon_path = icon.get("path", "")
            if has_art:
                resolved_path = game_assets.resolve_media_path(icon_path)
                if os.path.exists(resolved_path):
                    preview = Image(
                        source=resolved_path,
                        size_hint_y=img_cfg["size_hint_y"],
                        allow_stretch=True,
                        keep_ratio=True,
                    )
                    # Dimmed gray / colorless for locked icons
                    if not unlocked:
                        preview.color = (0.4, 0.4, 0.4, 0.5)
                else:
                    ph_cfg = self._cfg["placeholder"]
                    preview = Label(
                        text="?",
                        font_size=ph_cfg["font_size"],
                        color=ph_cfg["color"],
                        size_hint_y=img_cfg["size_hint_y"],
                    )
            else:
                ph_cfg = self._cfg["placeholder"]
                preview = Label(
                    text=u"\U0001F3A8",
                    font_size=ph_cfg["font_size"],
                    color=ph_cfg["color"],
                    size_hint_y=img_cfg["size_hint_y"],
                )
            cell.add_widget(preview)

            # Name
            name_cfg = self._cfg["name_label"]
            name_label = Label(
                text=icon["name"],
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
                # Check quest progress
                quest_id = icon.get("quest_id", "")
                target = icon.get("target", 25)
                category = icon.get("category", "")
                current_progress = self.quest_progress.get(quest_id, 0)
                
                if category == "trivia_completion":
                    status_text = "Complete the Heroine Card Name Trivia"
                else:
                    status_text = "Play {} {} times \u2014 {}/{}".format(
                        icon["name"], target, current_progress, target
                    )
                status_color = status_cfg["color_locked"]

            status_label = Label(
                text=status_text,
                font_size=status_cfg["font_size"],
                color=status_color,
                halign="center",
                valign="middle",
                size_hint_y=0.22,
                text_size=(220, None),
            )
            cell.add_widget(status_label)

            # Action button
            btn_cfg = self._cfg["action_button"]
            if unlocked and not is_equipped:
                btn = Button(
                    text="Equip",
                    font_size=btn_cfg["font_size"],
                    size_hint_y=btn_cfg["size_hint_y"],
                    background_normal="",
                    background_color=btn_cfg["bg_color"],
                    color=btn_cfg["text_color"],
                )
                btn.bind(on_release=lambda b, iid=item_id: self._save_equipped(iid))
                cell.add_widget(btn)
            elif unlocked and is_equipped:
                unequip_btn = Button(
                    text="Unequip",
                    font_size=btn_cfg["font_size"],
                    size_hint_y=btn_cfg["size_hint_y"],
                    background_normal="",
                    background_color=(0.7, 0.3, 0.3, 0.85),
                    color=(1, 0.9, 0.9, 1),
                )
                unequip_btn.bind(on_release=lambda b: self._save_equipped(""))
                cell.add_widget(unequip_btn)
            else:
                # Placeholder to keep layout consistent
                cell.add_widget(Label(size_hint_y=0.16))

            self.icon_grid.add_widget(cell)
