"""
MessagesScreen — manage up to 4 equipped emoji chat messages.
"""
import os
import game_assets
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.popup import Popup
from kivy.graphics import Color, Rectangle
from kivy.clock import Clock
import configparser

from card_economy import load_player_progress, add_currency, unlock_item, get_currency
from unlockables_data import EMOJIS, is_unlocked, EQUIPPED_SLOTS
from game.ui.menu_button import BackMenuButton
from game.ui.layouts.messages_screen_layout import MESSAGES_SCREEN_LAYOUT


class MessagesScreen(Screen):
    """Select up to 4 emoji chat messages to equip during matches."""

    MAX_SLOTS = EQUIPPED_SLOTS["max_messages"]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.equipped_ids = []
        self.unlocked_ids = set()

        root = FloatLayout()

        # --- Background ---
        self._cfg = MESSAGES_SCREEN_LAYOUT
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
        self.title_label = Label(
            text="Chat Messages  (0/4 equipped)",
            font_size=title_cfg["font_size"],
            font_name=title_cfg["font_name"],
            color=title_cfg["color"],
            pos_hint=title_area["pos_hint"],
            size_hint=title_area["size_hint"],
            halign="center",
            valign="middle",
        )
        root.add_widget(self.title_label)

        # --- Equipped slots bar ---
        bar_cfg = self._cfg["equip_bar"]
        self.equip_bar = BoxLayout(
            orientation="horizontal",
            pos_hint=bar_cfg["pos_hint"],
            size_hint=bar_cfg["size_hint"],
            spacing=bar_cfg["spacing"],
            padding=bar_cfg["padding"],
        )
        root.add_widget(self.equip_bar)

        # --- Scrollable emoji grid ---
        content_cfg = self._cfg["content_area"]
        grid_cfg = self._cfg["grid"]
        self.scroll_view = ScrollView(
            pos_hint=content_cfg["pos_hint"],
            size_hint=content_cfg["size_hint"],
            do_scroll_x=False,
            do_scroll_y=True,
        )
        self.emoji_grid = GridLayout(
            cols=grid_cfg["cols"],
            spacing=grid_cfg["spacing"],
            padding=grid_cfg["padding"],
            size_hint_y=None,
        )
        self.emoji_grid.bind(minimum_height=self.emoji_grid.setter("height"))
        self.scroll_view.add_widget(self.emoji_grid)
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
        self._refresh()

    @property
    def currency(self):
        """Current currency balance."""
        return self._currency

    def _load_state(self):
        """Load unlocked items and equipped emoji selection."""
        progress = load_player_progress()
        self.unlocked_ids = progress.get("unlocked_items", set())
        self._currency = progress.get("currency", 0)

        config = configparser.ConfigParser()
        if os.path.exists("settings.ini"):
            config.read("settings.ini")
        equipped_raw = config.get("customization", "equipped_messages", fallback="")
        self.equipped_ids = [e.strip() for e in equipped_raw.split(",") if e.strip()]

    def _save_equipped(self):
        """Persist equipped emoji IDs to settings.ini."""
        config = configparser.ConfigParser()
        if os.path.exists("settings.ini"):
            config.read("settings.ini")
        if "customization" not in config:
            config["customization"] = {}
        config["customization"]["equipped_messages"] = ",".join(self.equipped_ids)
        with open("settings.ini", "w") as f:
            config.write(f)

    def _toggle_emoji(self, emoji_id: str):
        """Equip or unequip an emoji."""
        if emoji_id in self.equipped_ids:
            self.equipped_ids.remove(emoji_id)
        else:
            if len(self.equipped_ids) >= self.MAX_SLOTS:
                return  # Silently ignore — equipped slots full
            self.equipped_ids.append(emoji_id)
        self._save_equipped()
        self._refresh()

    def _find_emoji_image_path(self, emoji, index):
        """Find the best image path for an emoji, falling back to card_art/emojis/ folder."""
        data_path = emoji.get("path", "")
        if data_path and os.path.exists(data_path):
            return data_path
        # Fallback to card_art/emojis/emoji_N.png (emoji_1.png through emoji_20.png)
        fallback = game_assets.card_art_path("emojis/emoji_{}.png".format(index + 1))
        if os.path.exists(fallback):
            return fallback
        # Try EXE-compatible path via resolve_media_path
        fallback2 = game_assets.resolve_media_path(game_assets.card_art_path("emojis/emoji_{}.png".format(index + 1)))
        if os.path.exists(fallback2):
            return fallback2
        return ""

    def _refresh(self):
        """Rebuild the equip bar and emoji grid."""
        cfg = self._cfg

        # --- Update title ---
        self.title_label.text = "Chat Messages  ({}/{}) equipped".format(
            len(self.equipped_ids), self.MAX_SLOTS
        )

        # --- Equip bar ---
        bar_cfg = cfg["equip_bar"]
        self.equip_bar.clear_widgets()
        for i in range(self.MAX_SLOTS):
            slot_box = BoxLayout(
                orientation="vertical",
                size_hint=(0.25, 1),
                padding=2,
            )
            if i < len(self.equipped_ids):
                emoji_id = self.equipped_ids[i]
                emoji_def = next((e for e in EMOJIS if e["id"] == emoji_id), None)
                if emoji_def:
                    # Find the index of this emoji in EMOJIS for path resolution
                    emoji_idx = next((idx for idx, e in enumerate(EMOJIS) if e["id"] == emoji_id), 0)
                    img_path = self._find_emoji_image_path(emoji_def, emoji_idx)
                    if img_path:
                        slot_content = Image(
                            source=img_path,
                            size_hint=(1, 1),
                            allow_stretch=True,
                            keep_ratio=True,
                        )
                    else:
                        slot_content = Label(
                            text=emoji_def["name"],
                            font_size=bar_cfg["font_size"],
                            color=bar_cfg["filled_color"],
                            halign="center",
                            valign="middle",
                        )
                else:
                    slot_content = Label(
                        text="???",
                        font_size=bar_cfg["font_size"],
                        color=bar_cfg["filled_color"],
                        halign="center",
                        valign="middle",
                    )
            else:
                slot_content = Label(
                    text="[Empty]",
                    font_size=bar_cfg["font_size"],
                    color=bar_cfg["empty_color"],
                    halign="center",
                    valign="middle",
                )
            slot_box.add_widget(slot_content)
            self.equip_bar.add_widget(slot_box)

        # --- Emoji grid ---
        self.emoji_grid.clear_widgets()
        for idx, emoji in enumerate(EMOJIS):
            item_id = emoji["id"]
            unlocked = is_unlocked(item_id, self.unlocked_ids)
            is_equipped = item_id in self.equipped_ids

            cell_cfg = cfg["cell"]
            cell = BoxLayout(
                orientation="vertical",
                size_hint_y=None,
                height=cell_cfg["height"],
                padding=cell_cfg["padding"],
                spacing=cell_cfg["spacing"],
            )

            # Background colour for equipped
            if is_equipped:
                equipped_bg = cfg["equipped_bg"]
                with cell.canvas.before:
                    Color(*equipped_bg)
                    cell._equip_rect = Rectangle(pos=cell.pos, size=cell.size)

                def _update_equip_bg(inst, val, bg=equipped_bg):
                    inst.canvas.before.clear()
                    with inst.canvas.before:
                        Color(*bg)
                        Rectangle(pos=inst.pos, size=inst.size)

                cell.bind(pos=_update_equip_bg, size=_update_equip_bg)

            # Emoji image preview
            img_cfg = cfg["image"]
            img_path = self._find_emoji_image_path(emoji, idx)
            if img_path:
                preview = Image(
                    source=img_path,
                    size_hint_y=img_cfg["size_hint_y"],
                    allow_stretch=True,
                    keep_ratio=True,
                )
            else:
                name_cfg = cfg["name_label"]
                preview = Label(
                    text=emoji["name"],
                    font_size=name_cfg["font_size"],
                    color=name_cfg["color_unlocked"] if unlocked else name_cfg["color_locked"],
                    halign="center",
                    valign="middle",
                    size_hint_y=img_cfg["size_hint_y"],
                )
            cell.add_widget(preview)

            # Status
            status_cfg = cfg["status_label"]
            if unlocked:
                status = "Equipped" if is_equipped else "Tap to Equip"
                status_color = (
                    status_cfg["color_equipped"] if is_equipped
                    else status_cfg["color_owned"]
                )
            else:
                price = emoji.get("price_currency", 0)
                if price:
                    status = f"{price} coins"
                else:
                    status = "Locked"
                status_color = status_cfg["color_locked"]

            status_label = Label(
                text=status,
                font_size=status_cfg["font_size"],
                color=status_color,
                halign="center",
                valign="middle",
                size_hint_y=0.2,
            )
            cell.add_widget(status_label)

            # Action button row
            if unlocked:
                if is_equipped:
                    # Show unequip button
                    btn = Button(
                        text="Unequip",
                        font_size=cfg["action_button"]["font_size"],
                        size_hint_y=cfg["action_button"]["size_hint_y"],
                        background_normal="",
                        background_color=(0.65, 0.18, 0.20, 0.85),
                        color=(1.0, 1.0, 1.0, 1.0),
                    )
                    btn.bind(on_release=lambda b, eid=item_id: self._toggle_emoji(eid))
                    cell.add_widget(btn)
                else:
                    btn = Button(
                        text="Equip",
                        font_size=cfg["action_button"]["font_size"],
                        size_hint_y=cfg["action_button"]["size_hint_y"],
                        background_normal="",
                        background_color=cfg["action_button"]["bg_color_unequipped"],
                        color=cfg["action_button"]["text_color"],
                    )
                    btn.bind(on_release=lambda b, eid=item_id: self._toggle_emoji(eid))
                    cell.add_widget(btn)
            elif emoji.get("unlock_type") == "store":
                # Purchase button for locked store emojis
                price = emoji.get("price_currency", 5000)
                can_afford = self._currency >= price
                purchase_cfg = cfg["purchase_button"]
                btn = Button(
                    text=f"Purchase ({price} coins)",
                    font_size=purchase_cfg["font_size"],
                    size_hint_y=purchase_cfg["size_hint_y"],
                    background_normal="",
                    background_color=purchase_cfg["bg_color"] if can_afford else purchase_cfg["bg_color_disabled"],
                    color=purchase_cfg["text_color"] if can_afford else purchase_cfg["text_color_disabled"],
                    disabled=not can_afford,
                )
                btn.bind(on_release=lambda b, eid=item_id, p=price: self._show_purchase_confirm(eid, p))
                cell.add_widget(btn)

            self.emoji_grid.add_widget(cell)

    # ---- Purchase flow (mirrors CardbacksScreen) ----

    def _show_purchase_confirm(self, emoji_id: str, price: int):
        """Show confirmation popup before purchasing an emoji."""
        emoji_def = next((e for e in EMOJIS if e["id"] == emoji_id), None)
        popup_cfg = self._cfg["confirmation_popup"]

        content = BoxLayout(
            orientation="vertical",
            padding=popup_cfg["padding"],
            spacing=popup_cfg["spacing"],
        )

        # Confirmation text
        content.add_widget(Label(
            text=f"Buy {emoji_def['name'] if emoji_def else emoji_id} for {price} coins?",
            font_size=popup_cfg["text_font_size"],
            color=popup_cfg["text_color"],
            halign="center",
            valign="middle",
            size_hint_y=None,
            height=50,
        ))

        # Buttons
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
        confirm_btn.bind(on_release=lambda *_: self._purchase_emoji(emoji_id, price, popup))

        buttons.add_widget(cancel_btn)
        buttons.add_widget(confirm_btn)
        content.add_widget(buttons)
        popup.open()

    def _purchase_emoji(self, emoji_id: str, price: int, popup):
        """Execute the purchase: deduct currency, unlock, auto-equip, notify."""
        popup.dismiss()

        # Guard: check currency again
        current_balance = get_currency()
        if current_balance < price:
            self._show_toast("Not enough currency!")
            return

        add_currency(-price)
        unlock_item(emoji_id)

        # Auto-equip into first empty slot
        if len(self.equipped_ids) < self.MAX_SLOTS:
            self.equipped_ids.append(emoji_id)
            self._save_equipped()

        self._show_toast("Emoji unlocked!")
        self._load_state()
        self._refresh()

    def _show_toast(self, message: str):
        """Show a brief floating toast notification at the top of the screen."""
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
        # Simple background via canvas
        with toast.canvas.before:
            Color(*toast_cfg["bg_color"])
            toast._bg_rect = Rectangle(pos=toast.pos, size=toast.size)
            toast.bind(
                pos=lambda inst, _v: setattr(inst._bg_rect, "pos", inst.pos),
                size=lambda inst, _v: setattr(inst._bg_rect, "size", inst.size),
            )

        self.add_widget(toast)
        Clock.schedule_once(lambda dt: self.remove_widget(toast), toast_cfg["duration"])
