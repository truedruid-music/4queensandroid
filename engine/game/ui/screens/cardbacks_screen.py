"""
CardbacksScreen — browse and equip card-back skins.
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
from kivy.uix.popup import Popup
from kivy.clock import Clock

import game_assets
from card_economy import load_player_progress, save_equipped_cardback, add_currency, unlock_item, get_currency
from unlockables_data import CARDBACKS, is_unlocked, CARDBACKS_BY_ID
from game.ui.menu_button import BackMenuButton
from game.ui.layouts.cardbacks_screen_layout import CARDBACKS_SCREEN_LAYOUT


class CardbacksScreen(Screen):
    """Shows all cardback skins; allows equipping owned ones."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.equipped_id = None
        self.unlocked_ids = set()

        root = FloatLayout()

        # --- Background ---
        self._cfg = CARDBACKS_SCREEN_LAYOUT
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
        self.cardback_grid = GridLayout(
            cols=grid_cfg["cols"],
            spacing=grid_cfg["spacing"],
            padding=grid_cfg["padding"],
            size_hint_y=None,
        )
        self.cardback_grid.bind(minimum_height=self.cardback_grid.setter("height"))
        self.scroll_view.add_widget(self.cardback_grid)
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
        """Load unlocked items, equipped cardback, and currency from PlayerProgress.xml."""
        progress = load_player_progress()
        self.unlocked_ids = progress.get("unlocked_items", set())
        self.equipped_id = progress.get("current_cardback", "cb_default")
        self.currency = progress.get("currency", 0)

    def _save_equipped(self, cardback_id: str):
        """Save the equipped cardback to PlayerProgress.xml."""
        save_equipped_cardback(cardback_id)
        self.equipped_id = cardback_id
        self._build_grid()

    def _unequip(self, instance):
        """Unequip: reset to the default cardback."""
        self._save_equipped("cb_default")

    def _show_purchase_confirm(self, cardback_id: str, price: int):
        """Show confirmation popup before purchasing a cardback."""
        cb_data = CARDBACKS_BY_ID.get(cardback_id, {})
        popup_cfg = self._cfg["confirmation_popup"]

        content = BoxLayout(
            orientation="vertical",
            padding=popup_cfg["padding"],
            spacing=popup_cfg["spacing"],
        )

        # Cardback image preview
        cb_path = cb_data.get("path", "")
        if os.path.exists(cb_path):
            content.add_widget(Image(
                source=cb_path,
                allow_stretch=True,
                keep_ratio=True,
            ))

        # Confirmation text
        content.add_widget(Label(
            text=f"Buy {cb_data.get('name', 'Cardback')} for {price}¢?",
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
        confirm_btn.bind(on_release=lambda *_: self._purchase_cardback(cardback_id, price, popup))

        buttons.add_widget(cancel_btn)
        buttons.add_widget(confirm_btn)
        content.add_widget(buttons)
        popup.open()

    def _purchase_cardback(self, cardback_id: str, price: int, popup):
        """Execute the purchase: deduct currency, unlock, auto-equip, notify."""
        popup.dismiss()

        # Guard: check currency again
        current_balance = get_currency()
        if current_balance < price:
            self._show_toast("Not enough currency!")
            return

        add_currency(-price)
        unlock_item(cardback_id)
        save_equipped_cardback(cardback_id)
        self._show_toast("Cardback unlocked!")
        self._load_state()
        self._build_grid()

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

    def _build_grid(self):
        """Rebuild the cardback grid."""
        self.cardback_grid.clear_widgets()

        for cb in CARDBACKS:
            item_id = cb["id"]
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

            # Cardback image preview (dim if locked)
            img_cfg = self._cfg["image"]
            cb_path = cb.get("path", "")
            resolved_path = game_assets.resolve_media_path(cb_path)
            if os.path.exists(resolved_path):
                preview = Image(
                    source=resolved_path,
                    size_hint_y=img_cfg["size_hint_y"],
                    allow_stretch=True,
                    keep_ratio=True,
                    color=(0.4, 0.4, 0.4, 0.5) if not unlocked else (1, 1, 1, 1),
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
                text=cb["name"],
                font_size=name_cfg["font_size"],
                color=name_cfg["color"],
                halign="center",
                valign="middle",
                size_hint_y=0.15,
            )
            cell.add_widget(name_label)

            # Status
            status_cfg = self._cfg["status_label"]
            unlock_type = cb.get("unlock_type", "store")
            if unlocked:
                if is_equipped:
                    if item_id == "cb_default":
                        status_text = "Default"
                        status_color = status_cfg["color_equipped"]
                    else:
                        status_text = "Equipped"
                        status_color = status_cfg["color_equipped"]
                else:
                    status_text = "Owned"
                    status_color = status_cfg["color_owned"]
            elif unlock_type == "quest":
                status_text = cb.get('description', 'Complete a quest to unlock')
                status_color = status_cfg["color_locked"]
            else:
                status_text = f"{cb.get('price_currency', 1000)}¢"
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

            # Action button row
            if unlocked:
                if is_equipped and item_id != "cb_default":
                    # Show Unequip button for non-default equipped cardbacks
                    btn_cfg = self._cfg["action_button"]
                    btn = Button(
                        text="Unequip",
                        font_size=btn_cfg["font_size"],
                        size_hint_y=btn_cfg["size_hint_y"],
                        background_normal="",
                        background_color=(0.65, 0.18, 0.20, 0.85),
                        color=(1.0, 1.0, 1.0, 1.0),
                    )
                    btn.bind(on_release=lambda b, cid=item_id: self._unequip(cid))
                    cell.add_widget(btn)
                elif not is_equipped:
                    btn_cfg = self._cfg["action_button"]
                    btn = Button(
                        text="Equip",
                        font_size=btn_cfg["font_size"],
                        size_hint_y=btn_cfg["size_hint_y"],
                        background_normal="",
                        background_color=btn_cfg["bg_color"],
                        color=btn_cfg["text_color"],
                    )
                    btn.bind(on_release=lambda b, cid=item_id: self._save_equipped(cid))
                    cell.add_widget(btn)
            elif unlock_type == "store":
                # Purchase button for locked store cardbacks
                price = cb.get("price_currency", 1000)
                can_afford = self.currency >= price
                purchase_cfg = self._cfg["purchase_button"]
                btn = Button(
                    text=f"Purchase ({price}¢)",
                    font_size=purchase_cfg["font_size"],
                    size_hint_y=purchase_cfg["size_hint_y"],
                    background_normal="",
                    background_color=purchase_cfg["bg_color"] if can_afford else purchase_cfg["bg_color_disabled"],
                    color=purchase_cfg["text_color"] if can_afford else purchase_cfg["text_color_disabled"],
                    disabled=not can_afford,
                )
                btn.bind(on_release=lambda b, cid=item_id, p=price: self._show_purchase_confirm(cid, p))
                cell.add_widget(btn)

            self.cardback_grid.add_widget(cell)
