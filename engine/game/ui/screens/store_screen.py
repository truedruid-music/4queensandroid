"""Store screen - pack opening and Mixer Bundle shop."""
import os

from kivy.uix.image import Image
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.widget import Widget
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.popup import Popup
from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem
from card_economy import (
    ECONOMY_CONFIG,
    DraftState,
    PackOpener,
    add_cards_to_collection,
    add_currency,
    add_inventory_item,
    get_currency,
    get_inventory_count,
    increment_quest_progress,
    get_holo_tickets,
    add_holo_tickets,
    get_gift_bonanza_stats,
)
from heal_heroines_economy import get_heal_game_stats
from game.ui.layout_config import RARITY_BUTTON_COLORS
from game.ui.layouts.store_screen_layout import STORE_SCREEN_LAYOUT
from game.ui.layouts.shared_layouts import HEROINE_ICON_DISPLAY
from unlockables_data import get_equipped_icon_path, get_equipped_cardback_path


class _ClickableImage(ButtonBehavior, Image):
    """An Image that responds to taps like a button."""
    pass


class StoreScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._pack_opener = PackOpener()
        self._pack_reveal_popup = None
        self._pack_reveal_cards = []
        self._pack_reveal_index = 0
        self._pack_add_summary = None

        root_cfg = STORE_SCREEN_LAYOUT["root"]
        bg_cfg = STORE_SCREEN_LAYOUT["background"]
        title_cfg = STORE_SCREEN_LAYOUT["title_row"]
        info_cfg = STORE_SCREEN_LAYOUT["info"]
        tab_cfg = STORE_SCREEN_LAYOUT["tabbed_panel"]
        pack_cfg = STORE_SCREEN_LAYOUT["packs"]
        draft_cfg = STORE_SCREEN_LAYOUT["draft"]
        back_cfg = STORE_SCREEN_LAYOUT["back_button"]

        layout = BoxLayout(
            orientation="vertical",
            padding=root_cfg["padding"],
            spacing=root_cfg["spacing"],
        )

        title_row = BoxLayout(orientation="horizontal", size_hint_y=title_cfg["size_hint_y"])

        # Spacer to push title ~120px right
        title_row.add_widget(Widget(size_hint=(None, 1), width=120))

        title = Label(
            text="Store",
            font_name=title_cfg["title_font_name"],
            font_size=title_cfg["title_font_size"],
            color=title_cfg["title_color"],
            bold=True,
        )

        # Gold pile image with currency text overlay
        gold_pile_cfg = title_cfg["gold_pile"]
        currency_text_cfg = title_cfg["currency_text"]

        # Horizontal layout: gold pile image → small gap → currency text
        gold_container = BoxLayout(
            orientation="horizontal",
            size_hint=gold_pile_cfg["size_hint"],
            spacing=gold_pile_cfg["label_gap_px"],
        )

        # Gold pile image
        gold_image = Image(
            source=gold_pile_cfg["source"],
            size_hint=(None, 1),
            width=gold_pile_cfg["height_px"],  # Square image
            allow_stretch=True,
            keep_ratio=True,
        )

        # Currency label right next to gold pile
        self.currency_label = Label(
            text="0",
            font_name=currency_text_cfg["font_name"],
            font_size=currency_text_cfg["font_size"],
            color=currency_text_cfg["color"],
            halign="left",
            valign="middle",
            size_hint=(None, 1),
            width=gold_pile_cfg["width_px"] - gold_pile_cfg["height_px"] - gold_pile_cfg["label_gap_px"],
        )

        gold_container.add_widget(gold_image)
        gold_container.add_widget(self.currency_label)

        title_row.add_widget(title)
        title_row.add_widget(gold_container)
        layout.add_widget(title_row)

        info = Label(
            text="Open packs and start Mixer Bundles to grow your collection.",
            size_hint_y=info_cfg["size_hint_y"],
            font_name=info_cfg["font_name"],
            font_size=info_cfg["font_size"],
            color=info_cfg["color"],
        )
        layout.add_widget(info)

        tabbed = TabbedPanel(
            size_hint_y=tab_cfg["size_hint_y"],
            do_default_tab=False,
        )
        # Kivy TabbedPanel doesn't use background_color natively — apply via canvas
        from kivy.graphics import Color, Rectangle
        with tabbed.canvas.before:
            Color(*tab_cfg["bg_color"])
            tabbed._bg_rect = Rectangle(pos=tabbed.pos, size=tabbed.size)
            tabbed.bind(
                pos=lambda inst, _v: setattr(inst._bg_rect, "pos", inst.pos),
                size=lambda inst, _v: setattr(inst._bg_rect, "size", inst.size),
            )

        packs_tab = TabbedPanelItem(text="Packs")
        packs_layout = BoxLayout(
            orientation="vertical",
            padding=pack_cfg["padding"],
            spacing=pack_cfg["spacing"],
        )
        # Pastel background for packs tab content
        with packs_layout.canvas.before:
            Color(*pack_cfg["content_bg_color"])
            packs_layout._bg_rect = Rectangle(pos=packs_layout.pos, size=packs_layout.size)
            packs_layout.bind(
                pos=lambda inst, _v: setattr(inst._bg_rect, "pos", inst.pos),
                size=lambda inst, _v: setattr(inst._bg_rect, "size", inst.size),
            )
        packs_layout.add_widget(
            Label(
                text="7 cards per pack. Last card guaranteed S+/S/A.",
                size_hint_y=pack_cfg["desc_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )
        self.open_pack_btn = Button(
            text=f"Open Pack ({ECONOMY_CONFIG['pack']['cost']} currency)",
            size_hint_y=pack_cfg["button_size_hint_y"],
            font_name=title_cfg["currency_font_name"],
            font_size=info_cfg["font_size"],
        )
        self.open_pack_btn.bind(on_release=self.open_pack)
        packs_layout.add_widget(self.open_pack_btn)
        packs_layout.add_widget(
            Label(
                text="Tip: Heroine max copies = 1, all others = 4.",
                size_hint_y=pack_cfg["tip_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )
        packs_tab.content = packs_layout
        tabbed.add_widget(packs_tab)

        draft_tab = TabbedPanelItem(text="Mixer Bundle")
        draft_layout = BoxLayout(
            orientation="vertical",
            padding=draft_cfg["padding"],
            spacing=draft_cfg["spacing"],
        )
        # Pastel background for mixer tab content
        with draft_layout.canvas.before:
            Color(*draft_cfg["content_bg_color"])
            draft_layout._bg_rect = Rectangle(pos=draft_layout.pos, size=draft_layout.size)
            draft_layout.bind(
                pos=lambda inst, _v: setattr(inst._bg_rect, "pos", inst.pos),
                size=lambda inst, _v: setattr(inst._bg_rect, "size", inst.size),
            )
        draft_layout.add_widget(
            Label(
                text="15 selections total, 3 choices per round, one guaranteed heroine round.",
                size_hint_y=draft_cfg["desc_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )
        self.start_draft_btn = Button(
            text=f"Start Mixer Bundle ({ECONOMY_CONFIG['draft']['cost']} currency)",
            size_hint_y=draft_cfg["button_size_hint_y"],
            font_name=title_cfg["currency_font_name"],
            font_size=info_cfg["font_size"],
        )
        self.start_draft_btn.bind(on_release=self.start_draft)
        draft_layout.add_widget(self.start_draft_btn)
        draft_layout.add_widget(
            Label(
                text="Mixer Bundle cards are added to collection after completion.",
                size_hint_y=draft_cfg["tip_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )
        draft_tab.content = draft_layout
        tabbed.add_widget(draft_tab)

        # Cardbacks tab
        cardbacks_tab = TabbedPanelItem(text="Cardbacks")
        cardbacks_layout = BoxLayout(
            orientation="vertical",
            padding=draft_cfg["padding"],
            spacing=draft_cfg["spacing"],
        )
        # Pastel background for cardbacks tab content
        with cardbacks_layout.canvas.before:
            Color(*draft_cfg["content_bg_color"])
            cardbacks_layout._bg_rect = Rectangle(pos=cardbacks_layout.pos, size=cardbacks_layout.size)
            cardbacks_layout.bind(
                pos=lambda inst, _v: setattr(inst._bg_rect, "pos", inst.pos),
                size=lambda inst, _v: setattr(inst._bg_rect, "size", inst.size),
            )
        cardbacks_layout.add_widget(
            Label(
                text="Browse and equip cardbacks for your deck.",
                size_hint_y=draft_cfg["desc_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )
        browse_btn = Button(
            text="Browse Cardbacks",
            size_hint_y=draft_cfg["button_size_hint_y"],
            font_name=title_cfg["currency_font_name"],
            font_size=info_cfg["font_size"],
        )
        browse_btn.bind(on_release=lambda *_: setattr(self.manager, 'current', 'cardbacks'))
        cardbacks_layout.add_widget(browse_btn)
        cardbacks_layout.add_widget(
            Label(
                text="Cardbacks are unlocked in the Cardbacks shop.",
                size_hint_y=draft_cfg["tip_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )
        cardbacks_tab.content = cardbacks_layout
        tabbed.add_widget(cardbacks_tab)

        # Inventory tab
        inventory_tab = TabbedPanelItem(text="Inventory")
        inventory_layout = BoxLayout(
            orientation="vertical",
            padding=draft_cfg["padding"],
            spacing=draft_cfg["spacing"],
        )
        with inventory_layout.canvas.before:
            Color(*draft_cfg["content_bg_color"])
            inventory_layout._bg_rect = Rectangle(pos=inventory_layout.pos, size=inventory_layout.size)
            inventory_layout.bind(
                pos=lambda inst, _v: setattr(inst._bg_rect, "pos", inst.pos),
                size=lambda inst, _v: setattr(inst._bg_rect, "size", inst.size),
            )
        inventory_layout.add_widget(
            Label(
                text="View your packs, gifts, and consumable items.",
                size_hint_y=draft_cfg["desc_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )
        open_inv_btn = Button(
            text="Open Inventory",
            size_hint_y=draft_cfg["button_size_hint_y"],
            font_name=title_cfg["currency_font_name"],
            font_size=info_cfg["font_size"],
        )
        open_inv_btn.bind(on_release=lambda *_: setattr(self.manager, 'current', 'inventory'))
        inventory_layout.add_widget(open_inv_btn)
        inventory_layout.add_widget(
            Label(
                text="Open packs and give gifts from your inventory.",
                size_hint_y=draft_cfg["tip_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )
        inventory_tab.content = inventory_layout
        tabbed.add_widget(inventory_tab)

        # Holo Ticket tab
        holo_tab = TabbedPanelItem(text="Holo")
        holo_layout = BoxLayout(
            orientation="vertical",
            padding=draft_cfg["padding"],
            spacing=draft_cfg["spacing"],
        )
        # Pastel background for holo tab content
        with holo_layout.canvas.before:
            Color(*draft_cfg["content_bg_color"])
            holo_layout._bg_rect = Rectangle(pos=holo_layout.pos, size=holo_layout.size)
            holo_layout.bind(
                pos=lambda inst, _v: setattr(inst._bg_rect, "pos", inst.pos),
                size=lambda inst, _v: setattr(inst._bg_rect, "size", inst.size),
            )
        holo_layout.add_widget(
            Label(
                text="Holo Tickets let you apply holographic effects to your cards.\n"
                     "Use the Holo Maker to customize your favorites!",
                size_hint_y=draft_cfg["desc_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )

        # Current ticket count
        self.holo_ticket_label = Label(
            text=f"You have: {get_holo_tickets()} tickets",
            size_hint_y=None,
            height=30,
            font_name=info_cfg["font_name"],
            font_size=info_cfg["font_size"],
            color=(1, 0.84, 0, 1),
        )
        holo_layout.add_widget(self.holo_ticket_label)

        # Buy ticket button
        self._buy_holo_btn = Button(
            text="Buy Holo Ticket (5000 currency)",
            size_hint_y=draft_cfg["button_size_hint_y"],
            font_name=title_cfg["currency_font_name"],
            font_size=info_cfg["font_size"],
        )
        self._buy_holo_btn.bind(on_release=self._buy_holo_ticket)
        holo_layout.add_widget(self._buy_holo_btn)

        holo_layout.add_widget(
            Label(
                text="Apply holographic effects in the Holo Maker.\n"
                     "Each ticket = one card customized.",
                size_hint_y=draft_cfg["tip_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )
        holo_tab.content = holo_layout
        tabbed.add_widget(holo_tab)
        # Store the tab for header styling below
        _holo_tab_ref = holo_tab

        # ── Keys tab ──
        keys_tab = TabbedPanelItem(text="Keys")
        keys_layout = BoxLayout(
            orientation="vertical",
            padding=draft_cfg["padding"],
            spacing=draft_cfg["spacing"],
        )
        # Pastel background
        with keys_layout.canvas.before:
            Color(*draft_cfg["content_bg_color"])
            keys_layout._bg_rect = Rectangle(pos=keys_layout.pos, size=keys_layout.size)
            keys_layout.bind(
                pos=lambda inst, _v: setattr(inst._bg_rect, "pos", inst.pos),
                size=lambda inst, _v: setattr(inst._bg_rect, "size", inst.size),
            )

        # Silver Key purchase section
        keys_layout.add_widget(
            Label(
                text="Silver Key — 200 currency",
                size_hint_y=draft_cfg["desc_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=(1.0, 0.90, 0.50, 1.0),
            )
        )
        keys_layout.add_widget(
            Label(
                text="70%+ chance to win a prize! Real slot reel action.",
                size_hint_y=None,
                height=30,
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )

        self.buy_silver_key_btn = Button(
            text="Buy Silver Key (200 currency)",
            size_hint_y=draft_cfg["button_size_hint_y"],
            font_name=title_cfg["currency_font_name"],
            font_size=info_cfg["font_size"],
        )
        self.buy_silver_key_btn.bind(on_release=self._buy_silver_key)
        keys_layout.add_widget(self.buy_silver_key_btn)

        # Silver key count
        self.silver_key_label = Label(
            text="",
            size_hint_y=None,
            height=30,
            font_name=info_cfg["font_name"],
            font_size=info_cfg["font_size"],
            color=(0.75, 0.70, 0.80, 1.0),
        )
        keys_layout.add_widget(self.silver_key_label)

        keys_layout.add_widget(
            Label(
                text="Golden Keys are earned by winning AI matches (5% drop rate).",
                size_hint_y=draft_cfg["tip_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )
        keys_tab.content = keys_layout
        tabbed.add_widget(keys_tab)
        _keys_tab_ref = keys_tab

        # ── Gift Bonanza tab ──
        bonanza_cfg = STORE_SCREEN_LAYOUT.get("bonanza_tab", draft_cfg)
        bonanza_tab = TabbedPanelItem(text="Gift Bonanza")
        bonanza_layout = BoxLayout(
            orientation="vertical",
            padding=bonanza_cfg["padding"],
            spacing=bonanza_cfg["spacing"],
        )
        with bonanza_layout.canvas.before:
            Color(*bonanza_cfg["content_bg_color"])
            bonanza_layout._bg_rect = Rectangle(pos=bonanza_layout.pos, size=bonanza_layout.size)
            bonanza_layout.bind(
                pos=lambda inst, _v: setattr(inst._bg_rect, "pos", inst.pos),
                size=lambda inst, _v: setattr(inst._bg_rect, "size", inst.size),
            )
        bonanza_layout.add_widget(
            Label(
                text="Click falling gifts before they disappear!\nPlay free or pay 330 currency to win real gift prizes.",
                size_hint_y=bonanza_cfg["desc_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )
        self.free_bonanza_btn = Button(
            text="Play Free (No Prizes)",
            size_hint_y=bonanza_cfg["button_size_hint_y"],
            font_name=title_cfg["currency_font_name"],
            font_size=info_cfg["font_size"],
        )
        self.free_bonanza_btn.bind(on_release=self._start_bonanza_free)
        bonanza_layout.add_widget(self.free_bonanza_btn)

        self.paid_bonanza_btn = Button(
            text="Play for Prizes (330)",
            size_hint_y=bonanza_cfg["button_size_hint_y"],
            font_name=title_cfg["currency_font_name"],
            font_size=info_cfg["font_size"],
        )
        self.paid_bonanza_btn.bind(on_release=self._start_bonanza_paid)
        bonanza_layout.add_widget(self.paid_bonanza_btn)
        bonanza_layout.add_widget(
            Label(
                text="Gifts won are added to your inventory. Give them to heroines!",
                size_hint_y=bonanza_cfg["tip_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )

        # High score display
        gb_stats = get_gift_bonanza_stats()
        high_score = gb_stats.get("high_score", 0)
        games_played = gb_stats.get("games_played", 0)
        self._bonanza_score_label = Label(
            text=f"Best Score: {high_score}  |  Games: {games_played}",
            size_hint_y=None,
            height=26,
            font_name=info_cfg["font_name"],
            font_size=info_cfg["font_size"],
            color=(1, 0.85, 0.2, 1),
            halign="center", valign="middle",
        )
        bonanza_layout.add_widget(self._bonanza_score_label)
        bonanza_tab.content = bonanza_layout
        tabbed.add_widget(bonanza_tab)
        _bonanza_tab_ref = bonanza_tab

        # ── Heal Heroines tab ──
        heal_cfg = STORE_SCREEN_LAYOUT.get("heal_heroines_tab", draft_cfg)
        heal_tab = TabbedPanelItem(text="Heal Heroines")
        heal_layout = BoxLayout(
            orientation="vertical",
            padding=heal_cfg["padding"],
            spacing=heal_cfg["spacing"],
        )
        with heal_layout.canvas.before:
            Color(*heal_cfg["content_bg_color"])
            heal_layout._bg_rect = Rectangle(pos=heal_layout.pos, size=heal_layout.size)
            heal_layout.bind(
                pos=lambda inst, _v: setattr(inst._bg_rect, "pos", inst.pos),
                size=lambda inst, _v: setattr(inst._bg_rect, "size", inst.size),
            )
        heal_layout.add_widget(
            Label(
                text="Keep 4 heroines alive against waves of enemies!\nPlay free or pay 1000 currency for real prizes.",
                size_hint_y=heal_cfg["desc_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )
        self.free_heal_btn = Button(
            text="Play Free (No Prizes)",
            size_hint_y=heal_cfg["button_size_hint_y"],
            font_name=title_cfg["currency_font_name"],
            font_size=info_cfg["font_size"],
        )
        self.free_heal_btn.bind(on_release=self._start_heal_free)
        heal_layout.add_widget(self.free_heal_btn)

        self.paid_heal_btn = Button(
            text="Play for Prizes (1000)",
            size_hint_y=heal_cfg["button_size_hint_y"],
            font_name=title_cfg["currency_font_name"],
            font_size=info_cfg["font_size"],
        )
        self.paid_heal_btn.bind(on_release=self._start_heal_paid)
        heal_layout.add_widget(self.paid_heal_btn)
        heal_layout.add_widget(
            Label(
                text="Survive waves to earn milestone rewards! Gifts, packs, keys & more.",
                size_hint_y=heal_cfg["tip_size_hint_y"],
                font_name=info_cfg["font_name"],
                font_size=info_cfg["font_size"],
                color=info_cfg["color"],
            )
        )

        # Stats display
        hg_stats = get_heal_game_stats()
        high_wave = hg_stats.get("high_wave", 0)
        hg_games = hg_stats.get("games_played", 0)
        self._heal_stats_label = Label(
            text=f"Best Wave: {high_wave}  |  Games: {hg_games}",
            size_hint_y=None,
            height=26,
            font_name=info_cfg["font_name"],
            font_size=info_cfg["font_size"],
            color=(1, 0.85, 0.2, 1),
            halign="center", valign="middle",
        )
        heal_layout.add_widget(self._heal_stats_label)
        heal_tab.content = heal_layout
        tabbed.add_widget(heal_tab)
        _heal_tab_ref = heal_tab

        # Style tab headers with config fonts and colors
        for tab_item in (packs_tab, draft_tab, cardbacks_tab, inventory_tab, _holo_tab_ref, _keys_tab_ref, _bonanza_tab_ref, _heal_tab_ref):
            header = getattr(tab_item, "tab_header", None)
            if header:
                header.font_name = tab_cfg["button_font_name"]
                header.font_size = tab_cfg["button_font_size"]

        layout.add_widget(tabbed)

        back_btn = Button(
            text="Back",
            size_hint_y=back_cfg["size_hint_y"],
            font_name=back_cfg["font_name"],
            font_size=back_cfg["font_size"],
            background_normal="",
            background_down="",
            background_color=back_cfg["bg_color"],
            color=back_cfg["text_color"],
        )
        back_btn.bind(on_release=self.go_back)
        layout.add_widget(back_btn)

        # Wrap layout in FloatLayout so we can add the icon and background on top
        root = FloatLayout()

        # Background image
        bg_image = Image(
            source=bg_cfg["source"],
            pos_hint=bg_cfg["pos_hint"],
            size_hint=bg_cfg["size_hint"],
            allow_stretch=bg_cfg["allow_stretch"],
            keep_ratio=bg_cfg["keep_ratio"],
        )
        root.add_widget(bg_image)
        root.add_widget(layout)

        # --- Heroine icon (top-left corner, overridden from shared config) ---
        icon_cfg = HEROINE_ICON_DISPLAY
        heroine_icon = _ClickableImage(
            source="",
            opacity=0,
            pos_hint={'x': 0.02, 'top': 0.98},
            size_hint=icon_cfg["size_hint"],
            allow_stretch=icon_cfg["allow_stretch"],
            keep_ratio=icon_cfg["keep_ratio"],
        )
        heroine_icon.bind(on_release=self._on_icon_click)
        root.add_widget(heroine_icon)

        self.add_widget(root)
        self._heroine_icon = heroine_icon

    def on_enter(self, *args):
        self.refresh_currency()
        self._refresh_icon()
        # Refresh holo ticket count
        if hasattr(self, 'holo_ticket_label'):
            self.holo_ticket_label.text = f"You have: {get_holo_tickets()} tickets"
        # Refresh silver key count
        if hasattr(self, 'silver_key_label'):
            sk_count = get_inventory_count("silver_key")
            self.silver_key_label.text = f"You own: {sk_count} Silver Key{'s' if sk_count != 1 else ''}"
        # Refresh bonanza stats
        if hasattr(self, '_bonanza_score_label'):
            gb_stats = get_gift_bonanza_stats()
            high_score = gb_stats.get("high_score", 0)
            games_played = gb_stats.get("games_played", 0)
            self._bonanza_score_label.text = f"Best Score: {high_score}  |  Games: {games_played}"

        # Refresh heal stats
        if hasattr(self, '_heal_stats_label'):
            hg_stats = get_heal_game_stats()
            high_wave = hg_stats.get("high_wave", 0)
            hg_games = hg_stats.get("games_played", 0)
            self._heal_stats_label.text = f"Best Wave: {high_wave}  |  Games: {hg_games}"

    def _refresh_icon(self):
        """Load the equipped icon from PlayerProgress.xml and update the display."""
        if hasattr(self, "_heroine_icon"):
            icon_path = get_equipped_icon_path()
            self._heroine_icon.source = icon_path
            self._heroine_icon.opacity = 1 if icon_path else 0
            self._heroine_icon.disabled = not bool(icon_path)

    def _on_icon_click(self, instance):
        self.manager.current = "progress_unlockables"

    def refresh_currency(self):
        balance = get_currency()
        self.currency_label.text = str(balance)
        self.open_pack_btn.disabled = balance < ECONOMY_CONFIG["pack"]["cost"]
        self.start_draft_btn.disabled = balance < ECONOMY_CONFIG["draft"]["cost"]
        # Refresh paid bonanza button state
        if hasattr(self, 'paid_bonanza_btn'):
            self.paid_bonanza_btn.disabled = balance < 330

        # Refresh paid heal button state
        if hasattr(self, 'paid_heal_btn'):
            self.paid_heal_btn.disabled = balance < 1000

        # Refresh holo ticket buy button state
        if hasattr(self, '_buy_holo_btn'):
            self._buy_holo_btn.disabled = balance < 5000

    def _start_bonanza_free(self, *_args):
        """Navigate to Gift Bonanza in free mode."""
        if self.manager and self.manager.has_screen("gift_bonanza"):
            screen = self.manager.get_screen("gift_bonanza")
            screen.paid_mode = False
            self.manager.current = "gift_bonanza"

    def _start_bonanza_paid(self, *_args):
        """Navigate to Gift Bonanza in paid mode."""
        if self.manager and self.manager.has_screen("gift_bonanza"):
            screen = self.manager.get_screen("gift_bonanza")
            screen.paid_mode = True
            self.manager.current = "gift_bonanza"

    def _start_heal_free(self, *_args):
        """Navigate to Heal the Heroines in free mode."""
        if self.manager and self.manager.has_screen("heal_heroines"):
            screen = self.manager.get_screen("heal_heroines")
            screen.paid_mode = False
            self.manager.current = "heal_heroines"

    def _start_heal_paid(self, *_args):
        """Navigate to Heal the Heroines in paid mode."""
        if self.manager and self.manager.has_screen("heal_heroines"):
            screen = self.manager.get_screen("heal_heroines")
            screen.paid_mode = True
            self.manager.current = "heal_heroines"

    def _show_message(self, title: str, message: str):
        cfg = STORE_SCREEN_LAYOUT["message_popup"]
        content = BoxLayout(
            orientation="vertical",
            padding=cfg["content_padding"],
            spacing=cfg["content_spacing"],
        )
        content.add_widget(Label(text=message))
        close_btn = Button(text="OK", size_hint_y=cfg["ok_size_hint_y"])
        popup = Popup(title=title, content=content, size_hint=cfg["size_hint"])
        close_btn.bind(on_release=popup.dismiss)
        content.add_widget(close_btn)
        popup.open()

    @staticmethod
    def _pack_type_order():
        return ["HEROINE", "ACTION", "ITEM", "EVENT", "CHARM"]

    @staticmethod
    def _rarity_button_color(rarity: str):
        rarity = (rarity or "C").upper()
        return RARITY_BUTTON_COLORS.get(rarity, RARITY_BUTTON_COLORS["default"])

    @staticmethod
    def _format_cost_text(card: dict) -> str:
        mana_cost = card.get("mana_cost", {}) or {}
        parts = []
        for color in ["WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"]:
            amount = int(mana_cost.get(color, 0) or 0)
            if amount > 0:
                parts.append(f"{color.title()} {amount}")
        girl_cost = int(mana_cost.get("GIRL", 0) or 0)
        if girl_cost > 0:
            parts.append(f"Girl {girl_cost}")
        return ", ".join(parts) if parts else "0"

    def _resolve_card_image(self, card: dict) -> str:
        image_source = card.get("picture") or ""
        if image_source and os.path.exists(image_source):
            return image_source
        return get_equipped_cardback_path()

    def _show_pack_card_details(self, card: dict):
        cfg = STORE_SCREEN_LAYOUT["card_details_popup"]
        details_popup = Popup(
            title=f"Details: {card.get('name', 'Unknown')}",
            size_hint=cfg["size_hint"],
            auto_dismiss=True,
        )

        details_layout = BoxLayout(
            orientation="vertical",
            padding=cfg["layout_padding"],
            spacing=cfg["layout_spacing"],
        )
        details_layout.add_widget(
            Image(
                source=self._resolve_card_image(card),
                size_hint=cfg["image_size_hint"],
                allow_stretch=True,
                keep_ratio=True,
            )
        )

        details_text = (
            f"[b]Name:[/b] {card.get('name', 'Unknown')}\n"
            f"[b]Type:[/b] {card.get('card_type', 'UNKNOWN')}\n"
            f"[b]Rarity:[/b] {card.get('rarity', 'C')}\n"
            f"[b]Cost:[/b] {self._format_cost_text(card)}\n"
            f"[b]Text:[/b] {card.get('text', '').strip() or 'No rules text.'}"
        )

        details_label = Label(
            text=details_text,
            markup=True,
            halign="center",
            valign="top",
            size_hint_y=None,
        )
        details_label.bind(
            texture_size=lambda inst, val: setattr(inst, "height", val[1]),
            size=lambda inst, val: setattr(inst, "text_size", (val[0], None)),
        )

        scroll = ScrollView(size_hint=(1, 1))
        scroll.add_widget(details_label)
        details_layout.add_widget(scroll)

        close_button = Button(text="Close", size_hint=(1, None), height=cfg["close_height"])
        close_button.bind(on_release=details_popup.dismiss)
        details_layout.add_widget(close_button)

        details_popup.content = details_layout
        details_popup.open()

    def _show_pack_summary(self, pack_cards, add_summary):
        cfg = STORE_SCREEN_LAYOUT["pack_summary_popup"]
        summary_layout = BoxLayout(
            orientation="vertical",
            padding=cfg["layout_padding"],
            spacing=cfg["layout_spacing"],
        )
        summary_layout.add_widget(
            Label(
                text="Pack Summary",
                size_hint_y=None,
                height=cfg["title_height"],
                font_name=cfg["title_font_name"],
                font_size=cfg["title_font_size"],
                bold=True,
            )
        )

        summary_layout.add_widget(
            Label(
                text=f"Added: {add_summary['added']} | Skipped (maxed): {add_summary['skipped']}",
                size_hint_y=None,
                height=cfg["subtitle_height"],
            )
        )

        grouped = {}
        for card in pack_cards:
            grouped.setdefault(card.get("card_type", "UNKNOWN"), []).append(card)

        list_layout = BoxLayout(orientation="vertical", size_hint_y=None, spacing=cfg["list_spacing"])
        list_layout.bind(minimum_height=list_layout.setter("height"))

        for card_type in self._pack_type_order():
            cards = grouped.get(card_type, [])
            if not cards:
                continue

            header = Button(
                text=f"[b]{card_type.title()} ({len(cards)})[/b]",
                markup=True,
                size_hint_y=None,
                height=cfg["type_header_height"],
                background_normal="",
                background_down="",
                background_color=cfg["type_header_bg"],
                color=(1, 1, 1, 1),
                disabled=True,
            )
            list_layout.add_widget(header)

            counts = {}
            ordered_cards = []
            for card in cards:
                card_number = card.get("card_number")
                if card_number not in counts:
                    counts[card_number] = {"card": card, "count": 0}
                    ordered_cards.append(card_number)
                counts[card_number]["count"] += 1

            for card_number in ordered_cards:
                entry = counts[card_number]
                card = entry["card"]
                count = entry["count"]
                guaranteed = " [Guaranteed]" if card.get("guaranteed_slot") else ""
                count_suffix = f" x{count}" if count > 1 else ""
                button = Button(
                    text=f"{card.get('name', 'Unknown')}{count_suffix} [{card.get('rarity', 'C')}] {guaranteed}".strip(),
                    size_hint_y=None,
                    height=cfg["entry_height"],
                    halign="left",
                    valign="middle",
                    background_normal="",
                    background_down="",
                    background_color=self._rarity_button_color(card.get('rarity', 'C')),
                    color=cfg["entry_text_color"],
                )
                button.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - 16, val[1])))
                button.bind(on_release=lambda _btn, card=card: self._show_pack_card_details(card))
                list_layout.add_widget(button)

        scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False)
        scroll.add_widget(list_layout)
        summary_layout.add_widget(scroll)

        close_btn = Button(text="Done", size_hint_y=None, height=cfg["close_height"])
        popup = Popup(title="Pack Summary", content=summary_layout, size_hint=cfg["size_hint"])
        close_btn.bind(on_release=popup.dismiss)
        summary_layout.add_widget(close_btn)
        popup.open()

    def _render_pack_reveal_card(self):
        if not self._pack_reveal_popup:
            return

        cfg = STORE_SCREEN_LAYOUT["pack_reveal_popup"]
        card = self._pack_reveal_cards[self._pack_reveal_index]
        content = self._pack_reveal_popup.content
        content.clear_widgets()

        content.add_widget(
            Label(
                text=f"Card {self._pack_reveal_index + 1} of {len(self._pack_reveal_cards)}",
                size_hint_y=None,
                height=cfg["counter_height"],
                font_name=cfg["counter_font_name"],
                font_size=cfg["counter_font_size"],
                bold=True,
            )
        )

        guaranteed = "Guaranteed Rare Slot" if card.get("guaranteed_slot") else ""
        if guaranteed:
            content.add_widget(Label(text=guaranteed, size_hint_y=None, height=cfg["guaranteed_height"]))

        # Wrap image in FloatLayout so size_hint controls relative size
        image_wrapper = FloatLayout(size_hint=(1, 1))
        image_wrapper.add_widget(
            Image(
                source=self._resolve_card_image(card),
                size_hint=cfg["image_size_hint"],
                pos_hint={'center_x': 0.5, 'center_y': 0.5},
                allow_stretch=True,
                keep_ratio=True,
            )
        )
        content.add_widget(image_wrapper)

        content.add_widget(
            Label(
                text=f"{card.get('name', 'Unknown')}\n{card.get('card_type', 'UNKNOWN')} | {card.get('rarity', 'C')}",
                size_hint_y=None,
                height=cfg["name_height"],
                halign="center",
                valign="middle",
                font_name=cfg["name_font_name"],
                font_size=cfg["name_font_size"],
                bold=True,
            )
        )

        controls = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=cfg["controls_height"],
            spacing=cfg["controls_spacing"],
        )
        detail_btn = Button(text="Details")
        detail_btn.bind(on_release=lambda *_: self._show_pack_card_details(card))
        controls.add_widget(detail_btn)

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

    def _show_pack_reveal(self, pack_cards, add_summary):
        self._pack_reveal_cards = pack_cards
        self._pack_reveal_index = 0
        self._pack_add_summary = add_summary

        cfg = STORE_SCREEN_LAYOUT["pack_reveal_popup"]
        popup_layout = BoxLayout(
            orientation="vertical",
            padding=cfg["layout_padding"],
            spacing=cfg["layout_spacing"],
        )
        self._pack_reveal_popup = Popup(
            title="Pack Opening",
            content=popup_layout,
            size_hint=cfg["size_hint"],
            auto_dismiss=False,
        )
        self._render_pack_reveal_card()
        self._pack_reveal_popup.open()

    def open_pack(self, instance):
        cost = ECONOMY_CONFIG["pack"]["cost"]
        if get_currency() < cost:
            self._show_message("Not Enough Currency", f"You need {cost} currency to open a pack.")
            self.refresh_currency()
            return

        add_currency(-cost)
        pack_cards = self._pack_opener.open_pack(enforce_owned_limits=True)
        add_summary = add_cards_to_collection(pack_cards)
        increment_quest_progress("open_packs", 1)
        self._show_pack_reveal(pack_cards, add_summary)

        self.refresh_currency()

    def start_draft(self, instance):
        cost = ECONOMY_CONFIG["draft"]["cost"]
        if get_currency() < cost:
            self._show_message("Not Enough Currency", f"You need {cost} currency to start a Mixer Bundle.")
            self.refresh_currency()
            return

        add_currency(-cost)
        self.refresh_currency()
        draft_state = DraftState(
            total_picks=ECONOMY_CONFIG["draft"]["card_count"],
            choices_per_round=ECONOMY_CONFIG["draft"]["choices_per_round"],
            guaranteed_heroine=ECONOMY_CONFIG["draft"]["guaranteed_heroine"],
        )

        draft_screen = self.manager.get_screen("draft")
        draft_screen.begin_draft(draft_state)
        self.manager.current = "draft"

    def go_back(self, instance):
        self.manager.current = "single_player_menu"

    def _buy_silver_key(self, *_args):
        """Purchase a Silver Key for 200 currency."""
        SILVER_KEY_COST = 200
        if get_currency() < SILVER_KEY_COST:
            self._show_message(
                "Not Enough Currency",
                f"You need {SILVER_KEY_COST} currency to buy a Silver Key.",
            )
            self.refresh_currency()
            return

        add_currency(-SILVER_KEY_COST)
        new_qty = add_inventory_item("silver_key", 1)
        self.refresh_currency()

        # Update silver key count label
        if hasattr(self, 'silver_key_label'):
            self.silver_key_label.text = f"You own: {new_qty} Silver Key{'s' if new_qty != 1 else ''}"

        self._show_message("Purchased!", "Silver Key added to your inventory!")

    def _buy_holo_ticket(self, *_args):
        """Purchase a Holo Ticket for 5000 currency."""
        HOLO_TICKET_COST = 5000
        if get_currency() < HOLO_TICKET_COST:
            self._show_message(
                "Not Enough Currency",
                f"You need {HOLO_TICKET_COST} currency to buy a Holo Ticket.",
            )
            self.refresh_currency()
            return

        add_currency(-HOLO_TICKET_COST)
        new_balance = add_holo_tickets(1)
        self.refresh_currency()

        # Update holo ticket count label
        if hasattr(self, 'holo_ticket_label'):
            self.holo_ticket_label.text = f"You have: {new_balance} tickets"

        self._show_message("Purchased!", "Holo Ticket added to your account!")

    def _add_dev_tickets(self):
        """Dev/debug: add 5 holo tickets."""
        new_balance = add_holo_tickets(5)
        self.holo_ticket_label.text = f"You have: {new_balance} tickets"
