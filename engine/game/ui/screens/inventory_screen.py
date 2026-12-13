"""
InventoryScreen — shows owned packs and gifts in a scrollable grid.

Accessed from:
  • Single Player Menu → "Inventory" button
  • Store screen → "Inventory" link/tab

Items are displayed as icon + name + count badges.
Clicking an item opens a context menu with actions:
  • "Open Pack" → uses standard pack opening UI
  • "Give Gift" → placeholder (wired in Phase D)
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
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.popup import Popup
from kivy.graphics import Color, RoundedRectangle

from card_economy import (
    load_inventory,
    get_inventory_count,
    remove_inventory_item,
    add_cards_to_collection,
    add_currency,
    get_currency,
    increment_quest_progress,
    PackOpener,
    DraftState,
    ECONOMY_CONFIG,
    unlock_item,
)
from gifts_data import get_gift_or_fallback, _is_lucky_gift
from series_data import get_series_for_item, is_series_complete, is_series_reward_already_unlocked, SERIES_BY_ID, SERIES_REGISTRY
from game.ui.layouts.inventory_screen_layout import INVENTORY_SCREEN_LAYOUT
from game.ui.menu_button import BackMenuButton


class _ClickableCell(ButtonBehavior, BoxLayout):
    """A BoxLayout that responds to taps — used for inventory cells.

    Uses ``on_release`` rather than overriding ``on_touch_down`` so that
    the parent ScrollView can still receive touch-move events for scrolling.
    """

    def __init__(self, on_tap_callback, **kwargs):
        super().__init__(**kwargs)
        if on_tap_callback:
            self.bind(on_release=lambda inst: on_tap_callback())


class InventoryScreen(Screen):
    """Grid-based inventory showing packs and gifts with context menus."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._cfg = INVENTORY_SCREEN_LAYOUT
        self._pack_opener = PackOpener()
        self._pack_reveal_popup = None
        self._pack_reveal_cards = []
        self._pack_reveal_index = 0
        self._pack_add_summary = None
        self._build_ui()

    # ------------------------------------------------------------------
    # Build UI
    # ------------------------------------------------------------------

    def _build_ui(self):
        cfg = self._cfg
        root = FloatLayout()

        # Background
        bg_cfg = cfg["background"]
        root.add_widget(Image(
            source=bg_cfg["source"],
            pos_hint=bg_cfg["pos_hint"],
            size_hint=bg_cfg["size_hint"],
            allow_stretch=bg_cfg["allow_stretch"],
            keep_ratio=bg_cfg["keep_ratio"],
        ))

        # Title
        title_cfg = cfg["title"]
        title = Label(
            text=title_cfg["text"],
            font_name=title_cfg["font_name"],
            font_size=title_cfg["font_size"],
            color=title_cfg["color"],
            pos_hint=cfg["title_area"]["pos_hint"],
            size_hint=cfg["title_area"]["size_hint"],
            halign="center", valign="middle",
        )
        root.add_widget(title)

        # Subtitle (item count)
        sub_cfg = cfg["subtitle"]
        self._subtitle = Label(
            text="",
            font_name=sub_cfg["font_name"],
            font_size=sub_cfg["font_size"],
            color=sub_cfg["color"],
            pos_hint=cfg["subtitle_area"]["pos_hint"],
            size_hint=cfg["subtitle_area"]["size_hint"],
            halign="center", valign="middle",
        )
        root.add_widget(self._subtitle)

        # Scrollable vertical list
        gc = cfg["grid_area"]
        gsc = cfg["scroll_view"]
        scroll = ScrollView(
            pos_hint=gc["pos_hint"],
            size_hint=gc["size_hint"],
            bar_width=gsc["bar_width"],
            scroll_type=gsc["scroll_type"],
            do_scroll_x=gsc["do_scroll_x"],
            do_scroll_y=gsc["do_scroll_y"],
        )
        self._item_grid = BoxLayout(
            orientation="vertical",
            spacing=8,
            padding=[10, 8],
            size_hint_y=None,
            size_hint_x=1,
        )
        self._item_grid.bind(minimum_height=self._item_grid.setter("height"))
        scroll.add_widget(self._item_grid)
        root.add_widget(scroll)

        # Back button
        bc = cfg["back_button_area"]
        back_btn = BackMenuButton(
            text="Back",
            pos_hint=bc["pos_hint"],
            size_hint=bc["size_hint"],
        )
        back_btn.bind(on_release=self.go_back)
        root.add_widget(back_btn)

        self.add_widget(root)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def on_enter(self, *args):
        self._refresh()

    def _refresh(self):
        """Reload inventory and rebuild as vertical sections."""
        cfg = self._cfg
        self._item_grid.clear_widgets()
        inventory = load_inventory()

        # Filter to only items we can display (packs + gifts)
        pack_items = {}
        gift_items = {}
        for item_id, qty in inventory.items():
            if qty <= 0:
                continue
            if item_id.startswith("pack_"):
                pack_items[item_id] = qty
            elif item_id.startswith("gift_"):
                gift_items[item_id] = qty
            elif item_id == "golden_key":
                pass  # handled separately
            elif item_id == "silver_key":
                pass  # handled separately
            elif item_id == "mixer_bundle_ticket":
                pass  # handled separately
            elif item_id == "inv_clickfxtix":
                pass  # handled separately
            elif get_series_for_item(item_id):
                pass  # handled in the Series section below

        # Key counts
        golden_key_qty = inventory.get("golden_key", 0) or 0
        silver_key_qty = inventory.get("silver_key", 0) or 0
        mixer_ticket_qty = inventory.get("mixer_bundle_ticket", 0) or 0
        clickfx_ticket_qty = inventory.get("inv_clickfxtix", 0) or 0

        total_items = sum(pack_items.values()) + sum(gift_items.values()) + golden_key_qty + silver_key_qty + mixer_ticket_qty + clickfx_ticket_qty
        self._subtitle.text = f"{total_items} item{'s' if total_items != 1 else ''}"

        # Empty state
        if total_items == 0:
            ec = cfg["empty"]
            self._item_grid.add_widget(Label(
                text="Your inventory is empty.\nOpen packs in the Store or win tournaments to collect items!",
                font_name=ec["font_name"],
                font_size=ec["font_size"],
                color=ec["color"],
                size_hint_y=None,
                size_hint_x=1,
                height=120,
                halign="center",
                valign="middle",
            ))
            return

        # Keys section
        if golden_key_qty > 0 or silver_key_qty > 0:
            self._add_section_header("— Keys —")
            key_row = BoxLayout(
                orientation="horizontal",
                size_hint_y=None,
                height=self._cfg["cell"]["height"],
                spacing=8,
                padding=[0, 2],
            )
            if golden_key_qty > 0:
                key_cell = self._build_item_cell(
                    "golden_key", "Golden Key", golden_key_qty,
                    icon_source=game_assets.card_art_path("emojis/inv_goldenkey.png"),
                )
                key_row.add_widget(key_cell)
            if silver_key_qty > 0:
                silver_cell = self._build_item_cell(
                    "silver_key", "Silver Key", silver_key_qty,
                    icon_source=game_assets.card_art_path("emojis/inv_silverkey.png"),
                )
                key_row.add_widget(silver_cell)
            self._item_grid.add_widget(key_row)

        # Tickets section
        if mixer_ticket_qty > 0 or clickfx_ticket_qty > 0:
            self._add_section_header("— Tickets —")
            ticket_row = BoxLayout(
                orientation="horizontal",
                size_hint_y=None,
                height=self._cfg["cell"]["height"],
                spacing=8,
                padding=[0, 2],
            )
            if mixer_ticket_qty > 0:
                mixer_cell = self._build_item_cell(
                    "mixer_bundle_ticket", "Mixer Bundle Ticket", mixer_ticket_qty,
                    icon_source=game_assets.card_art_path("emojis/inv_mixerticket.png"),
                )
                ticket_row.add_widget(mixer_cell)
            if clickfx_ticket_qty > 0:
                clickfx_cell = self._build_item_cell(
                    "inv_clickfxtix", "Click-FX Ticket", clickfx_ticket_qty,
                    icon_source=game_assets.card_art_path("emojis/inv_clickfxtix.png"),
                )
                ticket_row.add_widget(clickfx_cell)
            self._item_grid.add_widget(ticket_row)

        # Packs section
        if pack_items:
            self._add_section_header("— Packs —")
            pack_row = self._build_item_row(pack_items, is_gift=False)
            self._item_grid.add_widget(pack_row)

        # Gifts section
        if gift_items:
            self._add_section_header("— Gifts —")
            gift_row = self._build_item_row(gift_items, is_gift=True)
            self._item_grid.add_widget(gift_row)

        # Series items section
        series_items = {}
        for item_id, qty in inventory.items():
            if qty <= 0:
                continue
            if get_series_for_item(item_id):
                series_items[item_id] = qty
        if series_items:
            self._add_section_header("— Secret Series Items —")
            series_row = self._build_item_row(series_items, is_gift=False)
            self._item_grid.add_widget(series_row)

        # Already-unlocked series rewards (items consumed / never had items)
        # Detect and display so players know they've completed these secrets.
        completed_series = []
        for sdef in SERIES_REGISTRY:
            # Only show if reward is already unlocked AND the series is NOT
            # already represented by items in inventory (avoids duplicates)
            has_items = any(
                inventory.get(item_id, 0) > 0 for item_id in sdef.items
            )
            if has_items:
                continue
            is_unlocked, display_name = is_series_reward_already_unlocked(sdef.series_id)
            if is_unlocked:
                completed_series.append((sdef.series_name, display_name))

        if completed_series:
            self._add_section_header("— Completed Secret Series —")
            for series_name, display_name in completed_series:
                completed_lbl = Label(
                    text=f"  · {series_name} — {display_name}",
                    font_name=game_assets.font_path("Neuton-Regular.ttf"),
                    font_size="20sp",
                    size_hint_y=None,
                    size_hint_x=1,
                    height=30,
                    color=(0.35, 0.80, 0.35, 1.0),
                    halign="left",
                    valign="middle",
                )
                self._item_grid.add_widget(completed_lbl)

    def _build_item_row(self, items, is_gift=False):
        """Build a horizontal row of item cells for a category."""
        gg = self._cfg["grid"]
        row = GridLayout(
            cols=gg["cols"],
            spacing=gg["spacing"],
            padding=[0, 2],
            size_hint_y=None,
            size_hint_x=1,
        )
        row.bind(minimum_height=row.setter("height"))

        for item_id, qty in sorted(items.items()):
            if is_gift:
                gift = get_gift_or_fallback(item_id)
                name = gift["name"] if gift else item_id
                tier = gift["tier"] if gift else 1
                # Determine icon: Lucky Gifts use the numbered gift image from their spin result
                if _is_lucky_gift(item_id):
                    try:
                        idx = int(item_id.rsplit("_", 1)[-1])
                        icon = game_assets.card_art_path(f"emojis/inv_gift ({idx}).png")
                    except (ValueError, IndexError):
                        icon = game_assets.card_art_path("emojis/inv_pack.png")
                else:
                    raw_hint = gift.get("icon_hint", "") if gift else ""
                    icon = game_assets.resolve_media_path(raw_hint) if raw_hint else game_assets.card_art_path("emojis/inv_pack.png")
                cell = self._build_item_cell(
                    item_id, name, qty,
                    icon_source=icon,
                    tier=tier,
                    vibe=gift.get("vibe", "") if gift else "",
                )
            else:
                cell = self._build_item_cell(
                    item_id, "Pack", qty,
                    icon_source=game_assets.card_art_path("emojis/inv_pack.png"),
                )
            row.add_widget(cell)

        return row

    def _add_section_header(self, text):
        """Add a full-width section header label."""
        lbl = Label(
            text=text,
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="24sp",
            size_hint_y=None,
            size_hint_x=1,
            height=34,
            color=(0.65, 0.55, 0.75, 1.0),
            halign="left",
            valign="middle",
        )
        self._item_grid.add_widget(lbl)

    def _build_item_cell(self, item_id, name, quantity, icon_source="", tier=0, vibe=""):
        """Build a single inventory item cell (icon + name + count badge)."""
        cfg = self._cfg
        cell_cfg = cfg["cell"]
        total_h = cell_cfg["height"]
        icon_frac = cell_cfg["icon_size_hint"][1]

        # Use _ClickableCell so taps work properly
        cell = _ClickableCell(
            on_tap_callback=lambda: self._show_context_menu(item_id, name),
            orientation="vertical",
            size_hint_y=None,
            height=total_h,
            spacing=2,
            padding=[4, 2],
        )

        # Draw background
        bg_color = cell_cfg["bg_color"]
        cell.bind(
            pos=lambda inst, v: self._draw_cell_bg(inst, bg_color),
            size=lambda inst, v: self._draw_cell_bg(inst, bg_color),
        )

        # Icon area
        icon_area = FloatLayout(size_hint=(1, icon_frac))
        if icon_source:
            img = Image(
                source=icon_source,
                size_hint=(0.85, 0.85),
                pos_hint={"center_x": 0.5, "center_y": 0.5},
                allow_stretch=True,
                keep_ratio=True,
            )
            icon_area.add_widget(img)

        # Tier border (for gifts) — closure captures border_rect by reference
        if tier > 0:
            tier_color = cfg["tier_colors"].get(tier, (0.60, 0.60, 0.60, 1.0))
            with icon_area.canvas.before:
                Color(*tier_color[:3], 0.6)
                border_rect = RoundedRectangle(
                    pos=icon_area.pos, size=icon_area.size, radius=[6, 6, 6, 6],
                )
            icon_area.bind(
                pos=lambda inst, v, r=border_rect: setattr(r, "pos", inst.pos),
                size=lambda inst, v, r=border_rect: setattr(r, "size", inst.size),
            )
            # Tier label
            tier_label = Label(
                text=f"T{tier}",
                font_size="12sp",
                color=(1, 1, 1, 0.9),
                size_hint=(None, None),
                size=(30, 16),
                pos_hint={"right": 0.98, "top": 0.98},
                halign="right",
                valign="middle",
            )
            icon_area.add_widget(tier_label)

        cell.add_widget(icon_area)

        # Count badge (top-right of cell) — store rect in closure
        badge_cfg = cfg["badge"]
        count_label = Label(
            text=f"x{quantity}",
            font_name=badge_cfg["font_name"],
            font_size=badge_cfg["font_size"],
            color=badge_cfg["color"],
            size_hint=(None, None),
            size=cell_cfg["count_badge_size"],
            pos_hint={"right": 0.98, "top": 0.98},
            halign="center",
            valign="middle",
        )
        with count_label.canvas.before:
            Color(*badge_cfg["bg_color"])
            badge_rect = RoundedRectangle(
                pos=count_label.pos, size=count_label.size, radius=[4, 4, 4, 4],
            )
        count_label.bind(
            pos=lambda inst, v, r=badge_rect: setattr(r, "pos", inst.pos),
            size=lambda inst, v, r=badge_rect: setattr(r, "size", inst.size),
        )
        cell.add_widget(count_label)

        # Name
        name_cfg = cfg["item_name"]
        name_label = Label(
            text=name,
            font_name=name_cfg["font_name"],
            font_size=name_cfg["font_size"],
            color=name_cfg["color"],
            size_hint_y=None,
            height=cell_cfg["name_height"],
            halign="center",
            valign="middle",
            text_size=(cell_cfg["width"] - 8, None),
            shorten=True,
            shorten_from="right",
        )
        cell.add_widget(name_label)

        return cell

    @staticmethod
    def _draw_cell_bg(instance, color):
        """Draw a rounded background rectangle on a cell's canvas."""
        try:
            instance.canvas.before.clear()
            with instance.canvas.before:
                Color(*color)
                RoundedRectangle(pos=instance.pos, size=instance.size, radius=[8, 8, 8, 8])
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Item interaction
    # ------------------------------------------------------------------

    def _show_context_menu(self, item_id, name):
        """Show a popup with actions for the selected item."""
        cfg = self._cfg["context_popup"]
        qty = get_inventory_count(item_id)

        content = BoxLayout(
            orientation="vertical",
            spacing=cfg["spacing"],
            padding=cfg["padding"],
        )

        # Item info header — extra height to keep it from overlapping buttons
        header = Label(
            text=f"[b]{name}[/b]\nOwned: {qty}",
            markup=True,
            font_size=cfg["title_font_size"],
            size_hint_y=None,
            height=100,
            halign="center",
            valign="middle",
        )
        content.add_widget(header)

        # Action buttons
        is_pack = item_id.startswith("pack_")
        is_gift = item_id.startswith("gift_")
        is_golden_key = item_id == "golden_key"
        is_silver_key = item_id == "silver_key"
        is_mixer_ticket = item_id == "mixer_bundle_ticket"
        is_clickfx_ticket = item_id == "inv_clickfxtix"
        is_series_item = get_series_for_item(item_id) is not None

        if is_series_item:
            sdef = get_series_for_item(item_id)
            # Check if reward already unlocked (e.g. redeemed previously or via other means)
            already_unlocked, unlocked_name = is_series_reward_already_unlocked(sdef.series_id)
            if already_unlocked:
                # Already completed — show status only
                done_lbl = Label(
                    text=f"Series Complete!\n{unlocked_name} already unlocked.",
                    font_size="14sp",
                    size_hint_y=None,
                    height=50,
                    halign="center",
                    valign="middle",
                    color=(0.35, 0.80, 0.35, 1),
                )
                content.add_widget(done_lbl)
            else:
                complete = is_series_complete(sdef.series_id, load_inventory())
                if complete:
                    redeem_btn = Button(
                        text=f"Redeem Series: {sdef.reward_display_name}",
                        font_size=cfg["button_font_size"],
                        size_hint_y=None,
                        height=cfg["button_height"],
                        background_normal="",
                        background_color=(0.65, 0.45, 0.08, 0.90),
                        color=(1, 1, 1, 1),
                    )
                    redeem_btn.bind(on_release=lambda _, sid=sdef.series_id: (
                        popup.dismiss(), self._redeem_series(sid)
                    ))
                    content.add_widget(redeem_btn)
                else:
                    # Show which letters are owned/missing
                    owned = []
                    missing = []
                    inv = load_inventory()
                    for i, itm in enumerate(sdef.items):
                        lbl = sdef.item_labels[i]
                        if inv.get(itm, 0) > 0:
                            owned.append(lbl)
                        else:
                            missing.append(lbl)
                    status_text = f"Owned: {', '.join(owned) if owned else 'none'} | Missing: {', '.join(missing)}"
                    status_lbl = Label(
                        text=status_text,
                        font_size="14sp",
                        size_hint_y=None,
                        height=30,
                        halign="center",
                        valign="middle",
                        color=(0.7, 0.65, 0.5, 1),
                    )
                    content.add_widget(status_lbl)
        elif is_clickfx_ticket:
            go_btn = Button(
                text="Go to Click Effects",
                font_size=cfg["button_font_size"],
                size_hint_y=None,
                height=cfg["button_height"],
                background_normal="",
                background_color=(0.55, 0.40, 0.75, 0.90),
                color=(1, 1, 1, 1),
            )
            go_btn.bind(on_release=lambda _: (popup.dismiss(), self._go_to_click_effects()))
            content.add_widget(go_btn)
        elif is_golden_key or is_silver_key:
            key_label = "Golden Key" if is_golden_key else "Silver Key"
            spin_btn = Button(
                text="Spin!",
                font_size=cfg["button_font_size"],
                size_hint_y=None,
                height=cfg["button_height"],
                background_normal="",
                background_color=(0.85, 0.65, 0.08, 0.95),
                color=(1, 1, 1, 1),
            )
            spin_btn.bind(on_release=lambda _, k=key_label: (popup.dismiss(), self._use_key(k)))
            content.add_widget(spin_btn)
        elif is_mixer_ticket:
            use_btn = Button(
                text="Start Mixer Bundle",
                font_size=cfg["button_font_size"],
                size_hint_y=None,
                height=cfg["button_height"],
                background_normal="",
                background_color=(0.55, 0.35, 0.70, 0.90),
                color=(1, 1, 1, 1),
            )
            use_btn.bind(on_release=lambda _: (popup.dismiss(), self._use_mixer_ticket()))
            content.add_widget(use_btn)
        elif is_pack:
            def open_pack_and_update():
                self._open_pack(item_id)
                new_qty = get_inventory_count(item_id)
                header.text = f"[b]{name}[/b]\nOwned: {new_qty}"
                if new_qty <= 0:
                    popup.dismiss()

            open_btn = Button(
                text="Open Pack",
                font_size=cfg["button_font_size"],
                size_hint_y=None,
                height=cfg["button_height"],
                background_normal="",
                background_color=(0.28, 0.52, 0.28, 0.90),
                color=(1, 1, 1, 1),
            )
            open_btn.bind(on_release=lambda _: open_pack_and_update())
            content.add_widget(open_btn)
        elif is_gift:
            give_btn = Button(
                text="Give Gift",
                font_size=cfg["button_font_size"],
                size_hint_y=None,
                height=cfg["button_height"],
                background_normal="",
                background_color=(0.55, 0.30, 0.65, 0.90),
                color=(1, 1, 1, 1),
            )
            give_btn.bind(on_release=lambda _: (popup.dismiss(), self._give_gift(item_id, name)))
            content.add_widget(give_btn)

        # Close button
        close_btn = Button(
            text="Close",
            font_size=cfg["button_font_size"],
            size_hint_y=None,
            height=cfg["button_height"],
            background_normal="",
            background_color=(0.30, 0.28, 0.35, 0.90),
            color=(0.85, 0.80, 0.90, 1.0),
        )
        content.add_widget(close_btn)

        popup = Popup(
            title=name,
            content=content,
            size_hint=cfg["size_hint"],
        )
        close_btn.bind(on_release=popup.dismiss)
        popup.open()

    # ------------------------------------------------------------------
    # Pack opening
    # ------------------------------------------------------------------

    def _open_pack(self, item_id):
        """Remove one pack from inventory and open it."""
        new_qty, success = remove_inventory_item(item_id, 1)
        if not success:
            self._show_message("Error", "Not enough packs!")
            self._refresh()
            return

        pack_cards = self._pack_opener.open_pack(enforce_owned_limits=True)
        add_summary = add_cards_to_collection(pack_cards)
        increment_quest_progress("open_packs", 1)

        self._show_pack_reveal(pack_cards, add_summary)
        self._refresh()

    def _show_pack_reveal(self, pack_cards, add_summary):
        """Show pack reveal popup — same flow as StoreScreen."""
        self._pack_reveal_cards = pack_cards
        self._pack_reveal_index = 0
        self._pack_add_summary = add_summary

        popup_layout = BoxLayout(orientation="vertical", padding=15, spacing=5)
        self._pack_reveal_popup = Popup(
            title="Pack Opening",
            content=popup_layout,
            size_hint=(0.6, 0.83),
            auto_dismiss=False,
        )
        self._render_pack_reveal_card()
        self._pack_reveal_popup.open()

    def _render_pack_reveal_card(self):
        """Render the current card in the pack reveal sequence."""
        if not self._pack_reveal_popup:
            return
        card = self._pack_reveal_cards[self._pack_reveal_index]
        content = self._pack_reveal_popup.content
        content.clear_widgets()

        content.add_widget(Label(
            text=f"Card {self._pack_reveal_index + 1} of {len(self._pack_reveal_cards)}",
            size_hint_y=None, height=20,
            font_name=game_assets.font_path("Neuton-Bold.ttf"), font_size="20sp", bold=True,
        ))

        if card.get("guaranteed_slot"):
            content.add_widget(Label(
                text="Guaranteed Rare Slot",
                size_hint_y=None, height=30,
            ))

        # Card image
        image_src = card.get("picture", "") or game_assets.card_art_path("cardback.png")
        if image_src and not os.path.exists(image_src):
            image_src = game_assets.card_art_path("cardback.png")
        content.add_widget(Image(
            source=image_src,
            size_hint=(1, 1),
            allow_stretch=True,
            keep_ratio=True,
        ))

        content.add_widget(Label(
            text=f"{card.get('name', 'Unknown')}\n{card.get('card_type', 'UNKNOWN')} | {card.get('rarity', 'C')}",
            size_hint_y=None, height=80,
            halign="center", valign="middle",
            font_name=game_assets.font_path("Neuton-Bold.ttf"), font_size="24sp", bold=True,
        ))

        controls = BoxLayout(
            orientation="horizontal",
            size_hint_y=None, height=30, spacing=5,
        )
        skip_btn = Button(text="Skip To Summary")
        skip_btn.bind(on_release=lambda *_: self._finish_pack_reveal())
        controls.add_widget(skip_btn)

        if self._pack_reveal_index < len(self._pack_reveal_cards) - 1:
            next_btn = Button(text="Reveal Next")
            next_btn.bind(on_release=lambda *_: self._advance_pack_reveal())
        else:
            next_btn = Button(text="View Summary")
            next_btn.bind(on_release=lambda *_: self._finish_pack_reveal())
        controls.add_widget(next_btn)
        content.add_widget(controls)

        # Heroine celebration — pixel explosions across the screen!
        if card.get("card_type", "") == "HEROINE":
            from click_effect_burst import spawn_heroine_celebration
            spawn_heroine_celebration()

    def _advance_pack_reveal(self):
        if self._pack_reveal_index >= len(self._pack_reveal_cards) - 1:
            self._finish_pack_reveal()
            return
        self._pack_reveal_index += 1
        self._render_pack_reveal_card()

    def _finish_pack_reveal(self):
        # Celebrate any skipped heroine cards
        skipped = self._pack_reveal_cards[self._pack_reveal_index + 1:]
        for card in skipped:
            if card.get("card_type", "") == "HEROINE":
                from click_effect_burst import spawn_heroine_celebration
                spawn_heroine_celebration()

        if self._pack_reveal_popup:
            self._pack_reveal_popup.dismiss()
            self._pack_reveal_popup = None

        if self._pack_reveal_cards and self._pack_add_summary:
            self._show_pack_summary(self._pack_reveal_cards, self._pack_add_summary)

        self._pack_reveal_cards = []
        self._pack_reveal_index = 0
        self._pack_add_summary = None

    def _show_pack_summary(self, pack_cards, add_summary):
        """Show a summary popup after the pack is opened."""
        summary_layout = BoxLayout(orientation="vertical", padding=15, spacing=10)
        summary_layout.add_widget(Label(
            text="Pack Summary",
            size_hint_y=None, height=40,
            font_name=game_assets.font_path("Neuton-Bold.ttf"), font_size="24sp", bold=True,
        ))
        summary_layout.add_widget(Label(
            text=f"Added: {add_summary['added']} | Skipped (maxed): {add_summary['skipped']}",
            size_hint_y=None, height=30,
        ))

        grouped = {}
        for card in pack_cards:
            grouped.setdefault(card.get("card_type", "UNKNOWN"), []).append(card)

        list_layout = BoxLayout(orientation="vertical", size_hint_y=None, spacing=6)
        list_layout.bind(minimum_height=list_layout.setter("height"))

        type_order = ["HEROINE", "ACTION", "ITEM", "EVENT", "CHARM"]
        for ct in type_order:
            cards = grouped.get(ct, [])
            if not cards:
                continue
            list_layout.add_widget(Label(
                text=f"[b]{ct.title()} ({len(cards)})[/b]",
                markup=True,
                size_hint_y=None, height=30,
                color=(0.549, 0.157, 0.784, 1.0),
            ))
            for card in cards:
                btn = Button(
                    text=f"  {card.get('name', 'Unknown')} [{card.get('rarity', 'C')}]",
                    size_hint_y=None, height=30,
                    halign="left", valign="middle",
                    background_normal="",
                    background_color=(0.25, 0.22, 0.35, 0.80),
                    color=(1, 1, 1, 1),
                    disabled=True,
                )
                list_layout.add_widget(btn)

        scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False)
        scroll.add_widget(list_layout)
        summary_layout.add_widget(scroll)

        close_btn = Button(text="Done", size_hint_y=None, height=50)
        summary_popup = Popup(
            title="Pack Summary",
            content=summary_layout,
            size_hint=(0.75, 0.8),
        )
        close_btn.bind(on_release=summary_popup.dismiss)
        summary_layout.add_widget(close_btn)
        summary_popup.open()

    # ------------------------------------------------------------------
    # Give Gift (placeholder — wired in Phase D)
    # ------------------------------------------------------------------

    def _use_key(self, key_label="Golden Key"):
        """Navigate to spin slot screen with appropriate key type."""
        if self.manager:
            spin_screen = self.manager.get_screen("spin_slot")
            if spin_screen:
                spin_screen.key_type = "golden" if key_label == "Golden Key" else "silver"
            self.manager.current = "spin_slot"

    def _go_to_click_effects(self):
        """Navigate to the Click Effects screen to redeem tickets."""
        if self.manager and self.manager.has_screen("click_effects"):
            self.manager.current = "click_effects"

    def _use_mixer_ticket(self):
        """Consume a Mixer Bundle Ticket and start a free draft."""
        ticket_qty = get_inventory_count("mixer_bundle_ticket")
        if ticket_qty <= 0:
            self._show_message("No Tickets", "You don't have any Mixer Bundle Tickets!")
            self._refresh()
            return

        # Confirm
        self._show_confirm_popup(
            "Use Mixer Bundle Ticket?",
            "Start a free 15-pick Mixer Bundle? Ticket will be consumed.",
            on_confirm=self._start_free_draft,
        )

    def _start_free_draft(self):
        """Consume ticket and start free Mixer Bundle draft."""
        new_qty, success = remove_inventory_item("mixer_bundle_ticket", 1)
        if not success:
            self._show_message("Error", "Failed to consume ticket.")
            self._refresh()
            return

        draft_state = DraftState(
            total_picks=ECONOMY_CONFIG["draft"]["card_count"],
            choices_per_round=ECONOMY_CONFIG["draft"]["choices_per_round"],
            guaranteed_heroine=ECONOMY_CONFIG["draft"]["guaranteed_heroine"],
        )

        draft_screen = self.manager.get_screen("draft")
        draft_screen.begin_draft(draft_state)
        self.manager.current = "draft"

    def _show_confirm_popup(self, title, message, on_confirm=None):
        """Show a yes/no confirmation popup."""
        content = BoxLayout(orientation="vertical", padding=15, spacing=10)
        content.add_widget(Label(text=message, halign="center", valign="middle"))

        buttons = BoxLayout(orientation="horizontal", size_hint_y=None, height=44, spacing=10)

        no_btn = Button(
            text="Cancel",
            background_normal="",
            background_color=(0.30, 0.28, 0.35, 0.90),
            color=(0.85, 0.80, 0.90, 1.0),
        )
        yes_btn = Button(
            text="Yes!",
            background_normal="",
            background_color=(0.55, 0.35, 0.70, 0.90),
            color=(1, 1, 1, 1),
        )

        popup = Popup(title=title, content=content, size_hint=(0.5, 0.35))
        no_btn.bind(on_release=popup.dismiss)
        yes_btn.bind(on_release=lambda _: (popup.dismiss(), on_confirm and on_confirm()))

        buttons.add_widget(no_btn)
        buttons.add_widget(yes_btn)
        content.add_widget(buttons)
        popup.open()

    def _give_gift(self, item_id, name):
        """Open the heroine picker to gift this item."""
        from game.ui.screens.heroine_gifting_popup import HeroinePicker
        picker = HeroinePicker(
            gift_id=item_id,
            gift_name=name,
            on_complete=self._refresh,
        )
        picker.open()

    # ------------------------------------------------------------------
    # Series redemption
    # ------------------------------------------------------------------

    def _redeem_series(self, series_id: str):
        """Redeem a complete series: consume all items, unlock alt art."""
        sdef = SERIES_BY_ID.get(series_id)
        if not sdef:
            return

        # Guard: don't let someone double-redeem if the reward is already unlocked
        already_unlocked, unlocked_name = is_series_reward_already_unlocked(series_id)
        if already_unlocked:
            self._show_message(
                "Already Complete",
                f"{unlocked_name} is already unlocked!\nNo items were consumed.",
            )
            self._refresh()
            return

        inv = load_inventory()
        if not is_series_complete(series_id, inv):
            self._show_message("Incomplete", "You don't have all items for this series!")
            self._refresh()
            return

        # Confirm
        self._show_confirm_popup(
            f"Redeem {sdef.series_name}?",
            f"Consume all {len(sdef.items)} items to unlock:\n{sdef.reward_display_name}\n\nThis cannot be undone.",
            on_confirm=lambda: self._do_redeem_series(sdef),
        )

    def _do_redeem_series(self, sdef):
        """Consume all series items, grant full art reward."""
        for item_id in sdef.items:
            remove_inventory_item(item_id, 1)

        # Unlock the full art as an alt art variant
        unlock_item(sdef.reward_unlock_id)
        # Mark the secret as completed for the Secrets menu
        if sdef.secret_id:
            from card_economy import mark_secret_completed
            mark_secret_completed(sdef.secret_id)
        from game.ui.collection_helper import set_full_art_variant, set_alt_art_enabled
        set_full_art_variant(sdef.reward_card_number, sdef.reward_variant_file)
        set_alt_art_enabled(sdef.reward_card_number, True)

        self._show_message(
            "Series Complete!",
            f"You unlocked: {sdef.reward_display_name}!\n\nToggle it on from the Card Collection screen.",
        )
        self._refresh()

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    def _show_message(self, title, message):
        """Show a simple message popup."""
        content = BoxLayout(orientation="vertical", padding=15, spacing=10)
        content.add_widget(Label(text=message))
        close_btn = Button(text="OK", size_hint_y=0.3)
        popup = Popup(title=title, content=content, size_hint=(0.6, 0.4))
        close_btn.bind(on_release=popup.dismiss)
        content.add_widget(close_btn)
        popup.open()

    def go_back(self, instance):
        self.manager.current = "single_player_menu"
