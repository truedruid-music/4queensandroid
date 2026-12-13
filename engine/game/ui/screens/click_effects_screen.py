"""
ClickEffectsScreen — browse, purchase, and equip click-effect cosmetics.
"""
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

from card_economy import (
    load_player_progress, save_equipped_click_effect,
    add_currency, unlock_item, get_currency,
    get_inventory_count, remove_inventory_item,
)
from click_effects_data import CLICK_EFFECTS, CLICK_EFFECTS_BY_ID, DEFAULT_CLICK_EFFECT_ID
from unlockables_data import is_unlocked
from quest_definitions import BASE_QUESTS
from game.ui.menu_button import BackMenuButton
from game.ui.layouts.click_effects_screen_layout import CLICK_EFFECTS_SCREEN_LAYOUT


class ClickEffectsScreen(Screen):
    """Shows all click effects; allows equipping owned ones."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.equipped_id = DEFAULT_CLICK_EFFECT_ID
        self.unlocked_ids: set[str] = set()

        root = FloatLayout()

        # --- Background ---
        self._cfg = CLICK_EFFECTS_SCREEN_LAYOUT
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
        self.effect_grid = GridLayout(
            cols=grid_cfg["cols"],
            spacing=grid_cfg["spacing"],
            padding=grid_cfg["padding"],
            size_hint_y=None,
        )
        self.effect_grid.bind(minimum_height=self.effect_grid.setter("height"))
        self.scroll_view.add_widget(self.effect_grid)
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
        """Load unlocked items, equipped effect, currency, and quest progress from PlayerProgress.xml."""
        progress = load_player_progress()
        self.unlocked_ids = progress.get("unlocked_items", set())
        self.equipped_id = progress.get("current_click_effect", DEFAULT_CLICK_EFFECT_ID)
        self.currency = progress.get("currency", 0)
        self.quest_progress = progress.get("quest_progress", {})

    def _save_equipped(self, effect_id: str):
        """Save the equipped click effect to PlayerProgress.xml."""
        save_equipped_click_effect(effect_id)
        self.equipped_id = effect_id
        self._build_grid()

    def _unequip(self, instance):
        """Unequip the current click effect (no effect will show on clicks)."""
        self._save_equipped(DEFAULT_CLICK_EFFECT_ID)

    def _show_purchase_confirm(self, effect_id: str, price: int):
        """Show confirmation popup before purchasing a click effect."""
        effect_data = CLICK_EFFECTS_BY_ID.get(effect_id, {})
        popup_cfg = self._cfg["confirmation_popup"]

        content = BoxLayout(
            orientation="vertical",
            padding=popup_cfg["padding"],
            spacing=popup_cfg["spacing"],
        )

        # Confirmation text
        content.add_widget(Label(
            text=f"Buy {effect_data.get('name', 'Effect')} for {price}¢?",
            font_size=popup_cfg["text_font_size"],
            color=popup_cfg["text_color"],
            halign="center",
            valign="middle",
            size_hint_y=None,
            height=50,
        ))

        # Description
        desc = effect_data.get("description", "")
        content.add_widget(Label(
            text=desc,
            font_size="18sp",
            color=(0.7, 0.7, 0.75, 1.0),
            halign="center",
            valign="middle",
            size_hint_y=None,
            height=40,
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
        confirm_btn.bind(on_release=lambda *_: self._purchase_effect(effect_id, price, popup))

        buttons.add_widget(cancel_btn)
        buttons.add_widget(confirm_btn)
        content.add_widget(buttons)
        popup.open()

    def _purchase_effect(self, effect_id: str, price: int, popup):
        """Execute the purchase: deduct currency, unlock, auto-equip, notify."""
        popup.dismiss()

        # Guard: check currency again
        current_balance = get_currency()
        if current_balance < price:
            self._show_toast("Not enough currency!")
            return

        add_currency(-price)
        unlock_item(effect_id)
        save_equipped_click_effect(effect_id)
        self._show_toast("Click effect unlocked!")
        self._load_state()
        self._build_grid()

    def _unlock_with_ticket(self, effect_id: str):
        """
        Consume 1 click-fx ticket to unlock the specific clicked effect.
        """
        # Guard: ensure we have a ticket
        ticket_count = get_inventory_count("inv_clickfxtix")
        if ticket_count < 1:
            self._show_toast("No Click-FX Tickets available!")
            return

        # Guard: make sure this effect isn't already unlocked
        if effect_id in self.unlocked_ids:
            self._show_toast("Already unlocked!")
            return

        # Consume the ticket
        new_qty, success = remove_inventory_item("inv_clickfxtix", 1)
        if not success:
            self._show_toast("Failed to consume ticket!")
            return

        # Unlock the specific clicked effect and auto-equip
        effect_def = CLICK_EFFECTS_BY_ID.get(effect_id, {})
        effect_name = effect_def.get("name", effect_id)
        unlock_item(effect_id)
        save_equipped_click_effect(effect_id)

        self._show_toast(f"Unlocked {effect_name}!")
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

    def _add_quest_progress_row(self, cell: BoxLayout, effect: dict):
        """Add a progress bar + X/Y text for a quest-unlockable effect."""
        quest_id = effect.get("quest_id", "")
        quest_def = next((q for q in BASE_QUESTS if q.get("id") == quest_id), None)
        if not quest_def:
            # Fallback: show the description text
            qdesc = Label(
                text=effect.get("description", ""),
                font_size=self._cfg["quest_description"]["font_size"],
                color=self._cfg["quest_description"]["color"],
                halign="center",
                valign="middle",
                size_hint_y=0.12,
            )
            cell.add_widget(qdesc)
            return

        target = quest_def.get("target", 1)
        current = self.quest_progress.get(quest_id, 0)
        progress_ratio = min(current / max(target, 1), 1.0)

        bar_cfg = self._cfg["progress_bar"]
        prog_text_cfg = self._cfg["progress_text"]

        # Horizontal row: progress bar + X/Y text
        row = BoxLayout(
            orientation="horizontal",
            size_hint_y=0.12,
            spacing=6,
        )

        # Progress bar background
        bar = BoxLayout(
            size_hint_y=None,
            height=bar_cfg["height"],
            size_hint_x=bar_cfg["size_hint_x"],
        )

        fill_color = bar_cfg["fill_color"]
        bg_color = bar_cfg["bg_color"]

        def _draw_bar(inst, _v):
            try:
                from kivy.graphics import Color, Rectangle
                inst.canvas.before.clear()
                with inst.canvas.before:
                    Color(*bg_color)
                    Rectangle(pos=inst.pos, size=inst.size)
                    Color(*fill_color)
                    fill_w = inst.width * progress_ratio
                    Rectangle(pos=inst.pos, size=(fill_w, inst.height))
            except Exception:
                pass

        bar.bind(pos=_draw_bar, size=_draw_bar)
        Clock.schedule_once(lambda dt: _draw_bar(bar, None))
        row.add_widget(bar)

        # X/Y progress text
        prog_lbl = Label(
            text="{}/{}".format(current, target),
            font_size=prog_text_cfg["font_size"],
            color=prog_text_cfg["color"],
            halign="center",
            valign="middle",
        )
        row.add_widget(prog_lbl)

        cell.add_widget(row)

    def _build_grid(self):
        """Rebuild the effect grid."""
        self.effect_grid.clear_widgets()

        for effect in CLICK_EFFECTS:
            item_id = effect["id"]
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

            # Pattern preview text (replaces image)
            pattern_cfg = self._cfg["pattern_label"]
            etype = effect.get("effect_type", "burst")
            direction = effect.get("pattern_direction", "")
            pattern_text = f"[{etype.capitalize()} / {direction}]"
            pattern_label = Label(
                text=pattern_text,
                font_size=pattern_cfg["font_size"],
                color=pattern_cfg["color"],
                halign="center",
                valign="middle",
                size_hint_y=0.25,
            )
            cell.add_widget(pattern_label)

            # Name
            name_cfg = self._cfg["name_label"]
            name_label = Label(
                text=effect["name"],
                font_size=name_cfg["font_size"],
                color=name_cfg["color"],
                halign="center",
                valign="middle",
                size_hint_y=0.18,
            )
            cell.add_widget(name_label)

            # Status
            status_cfg = self._cfg["status_label"]
            unlock_type = effect.get("unlock_type", "store")
            if unlocked:
                if is_equipped:
                    status_text = "Equipped"
                    status_color = status_cfg["color_equipped"]
                else:
                    status_text = "Owned"
                    status_color = status_cfg["color_owned"]
            elif unlock_type == "quest":
                status_text = f"{effect.get('description', 'Complete a quest to unlock')}"
                status_color = status_cfg["color_locked"]
            elif unlock_type == "ticket":
                status_text = "1 Ticket"
                status_color = status_cfg["color_locked"]
            else:
                status_text = f"{effect.get('price_currency', 15000)}¢"
                status_color = status_cfg["color_locked"]

            status_label = Label(
                text=status_text,
                font_size=status_cfg["font_size"],
                color=status_color,
                halign="center",
                valign="middle",
                size_hint_y=0.18,
            )
            cell.add_widget(status_label)

            # Action button row
            if unlocked:
                if is_equipped and item_id != DEFAULT_CLICK_EFFECT_ID:
                    # Show Unequip button for non-default equipped effects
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
            elif unlock_type == "ticket":
                # Ticket-unlockable effects
                ticket_count = get_inventory_count("inv_clickfxtix")
                # Check if any ticket effects remain unowned
                ticket_effect_ids = [
                    e["id"] for e in CLICK_EFFECTS if e.get("unlock_type") == "ticket"
                ]
                unowned_ticket_effects = [eid for eid in ticket_effect_ids if eid not in self.unlocked_ids]
                has_unowned = len(unowned_ticket_effects) > 0

                ticket_cfg = self._cfg["ticket_button"]
                if not has_unowned:
                    # All ticket effects unlocked
                    btn = Button(
                        text="All Unlocked",
                        font_size=ticket_cfg["font_size"],
                        size_hint_y=ticket_cfg["size_hint_y"],
                        background_normal="",
                        background_color=ticket_cfg["bg_color_all_unlocked"],
                        color=ticket_cfg["text_color_disabled"],
                        disabled=True,
                    )
                elif ticket_count >= 1:
                    btn = Button(
                        text=f"Unlock (1 Ticket) — [{ticket_count}]",
                        font_size=ticket_cfg["font_size"],
                        size_hint_y=ticket_cfg["size_hint_y"],
                        background_normal="",
                        background_color=ticket_cfg["bg_color"],
                        color=ticket_cfg["text_color"],
                    )
                    btn.bind(on_release=lambda b, cid=item_id: self._unlock_with_ticket(cid))
                else:
                    btn = Button(
                        text="Need 1 Ticket",
                        font_size=ticket_cfg["font_size"],
                        size_hint_y=ticket_cfg["size_hint_y"],
                        background_normal="",
                        background_color=ticket_cfg["bg_color_disabled"],
                        color=ticket_cfg["text_color_disabled"],
                        disabled=True,
                    )
                cell.add_widget(btn)
            elif unlock_type == "store":
                # Purchase button for locked store effects
                price = effect.get("price_currency", 15000)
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
            elif unlock_type == "quest":
                # Quest locked — show progress bar + progress text
                self._add_quest_progress_row(cell, effect)

            self.effect_grid.add_widget(cell)
