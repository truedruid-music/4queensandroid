"""Multiplayer queue screen."""
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.textinput import TextInput
from kivy.uix.behaviors import ButtonBehavior
from kivy.clock import Clock
import uuid

import game_assets
from version import GAME_VERSION
from game.ui.asset_preloader import get_decks
from net.relay_client import RelayClient
from game.ui.menu_button import FramelessMenuButton, BackMenuButton
from game.ui.layouts.shared_layouts import MENU_LAYOUT, HEROINE_ICON_DISPLAY
from unlockables_data import get_equipped_icon_path
from elo import EloSystem
from sfx import SfxManager


class _ClickableImage(ButtonBehavior, Image):
    """An Image that responds to taps like a button."""
    pass


class _DeckPickerPopup(Popup):
    def __init__(self, on_select, on_create_wizard=None, **kwargs):
        super().__init__(**kwargs)
        self.on_select = on_select
        self.on_create_wizard = on_create_wizard
        self.title = "Select Ranked Deck"
        self.size_hint = (0.8, 0.8)

        grouped = get_decks()
        all_decks = grouped["player"] + grouped["default"]

        # Separate into MP and SP decks
        mp_decks = [d for d in all_decks
                    if str(d.get("is_Multiplayer", "No")).strip().lower() == "yes"]
        sp_decks = [d for d in all_decks
                    if str(d.get("is_Multiplayer", "No")).strip().lower() != "yes"]

        layout = GridLayout(cols=1, spacing=6, size_hint_y=None)
        layout.bind(minimum_height=layout.setter("height"))

        # ── New Deck Wizard (additive entry point; MP-only screen) ──
        if self.on_create_wizard is not None:
            wizard_btn = Button(
                text="[b]+  New Deck Wizard[/b]",
                markup=True,
                size_hint_y=None,
                height=48,
                background_color=(0.24, 0.38, 0.24, 1.0),
                color=(0.95, 1.0, 0.90, 1.0),
            )
            wizard_btn.bind(on_release=self._create_wizard)
            layout.add_widget(wizard_btn)

        # ── Multiplayer Decks section ──
        if mp_decks:
            layout.add_widget(Label(
                text="[b]—— Multiplayer Decks ——[/b]",
                markup=True,
                size_hint_y=None,
                height=40,
                font_size="16sp",
                color=(0.75, 0.60, 0.25, 1.0),
                halign="center",
                valign="middle",
            ))
            for deck in mp_decks:
                button = Button(
                    text=f"{deck['deck_name']} (ID: {deck['deck_id']})",
                    size_hint_y=None,
                    height=48,
                )
                button.bind(on_release=lambda _btn, d=deck: self._choose(d))
                layout.add_widget(button)

        # ── Divider (only when both sections have decks) ──
        if mp_decks and sp_decks:
            layout.add_widget(Label(
                text="·" * 48,
                size_hint_y=None,
                height=12,
                font_size="10sp",
                color=(0.40, 0.38, 0.35, 0.50),
                halign="center",
                valign="middle",
            ))

        # ── Single Player Decks section ──
        if sp_decks:
            layout.add_widget(Label(
                text="[b]—— Single Player Decks ——[/b]",
                markup=True,
                size_hint_y=None,
                height=40,
                font_size="16sp",
                color=(0.35, 0.65, 0.35, 1.0),
                halign="center",
                valign="middle",
            ))
            for deck in sp_decks:
                button = Button(
                    text=f"{deck['deck_name']} (ID: {deck['deck_id']})",
                    size_hint_y=None,
                    height=48,
                )
                button.bind(on_release=lambda _btn, d=deck: self._choose(d))
                layout.add_widget(button)

        scroll = ScrollView()
        scroll.add_widget(layout)
        self.content = scroll

    def _choose(self, deck):
        self.dismiss()
        self.on_select(deck)

    def _create_wizard(self, _instance):
        self.dismiss()
        if self.on_create_wizard:
            self.on_create_wizard()


class MultiplayerScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.selected_deck = None
        self.server_url = game_assets.get_server_url()
        self.net_client = None
        self.player_id = None
        self.auth_token = None
        self.match_id = None
        self._seat = None  # 1 = player_a, 2 = player_b (assigned on match_found)
        self.expected_state_version = 0
        self._has_initial_snapshot = False
        self._latest_snapshot_payload = None
        self._queue_poll_ev = None
        self._transitioning_to_game = False
        self._leaving_for_deckbuilder = False
        self._slow_poll_active = False

        # Pending ranked match offer modal state. The server owns the offer;
        # this UI only sends accept/decline intents and waits for match_found.
        self._match_offer_modal = None
        self._match_offer_timer_ev = None
        self._match_offer_countdown = 0
        self._match_offer_id = ""
        # True when the current offer is a DIRECT match (no ELO).
        self._match_offer_is_direct = False
        # True while participating in the ranked queue (blocks double-queue).
        self._in_queue = False

        # Ladder / active-players state
        self._ladder_data = []

        # Restore persistent player_id from settings.ini (if any)
        self._load_persistent_player_id()

        # Relay model match params (from match_found).
        self._rng_seed: int = 0
        self._opponent_deck_id: str = "001"
        self._opponent_deck_cards: list = []
        self._opponent_player_id: str = ""

        # Mulligan hand data (passed to card_game on transition)
        self._pending_mulligan_hand_data = None
        self._pending_mulligan_count = 0

        # Opponent's equipped icon (from match_found)
        self._opponent_icon_id: str = ""
        self._match_player_ids_sorted = None

        # Server connection state: "disconnected", "connecting", "connected"
        self._server_status = "disconnected"
        self._ever_received_message = False

        # General enqueue debounce: ignore rapid clicks on Find Match (2s window)
        self._last_enqueue_time = 0.0

        # Root is a FloatLayout — upper 40 % reserved for background art.
        root = FloatLayout()

        # Background image (matches Main Menu / SP Menu, no logo here)
        bg_path = game_assets.bg_art_path('loading_screen_bg.png')
        if bg_path:
            background = Image(
                source=bg_path,
                pos_hint={'center_x': 0.5, 'center_y': 0.5},
                size_hint=(1.0, 1.0),
                allow_stretch=True,
                keep_ratio=False,
            )
            root.add_widget(background)

        # --- Heroine icon (top-right corner) ---
        icon_cfg = HEROINE_ICON_DISPLAY
        heroine_icon = _ClickableImage(
            source="",
            opacity=0,
            pos_hint=icon_cfg["pos_hint"],
            size_hint=icon_cfg["size_hint"],
            allow_stretch=icon_cfg["allow_stretch"],
            keep_ratio=icon_cfg["keep_ratio"],
        )
        heroine_icon.bind(on_release=self._on_icon_click)
        root.add_widget(heroine_icon)

        # --- Lower 60 %: button column (centered, ladder on the right) ---
        area_cfg = MENU_LAYOUT["button_area"]
        compact_cfg = MENU_LAYOUT["button_compact"]

        button_area = BoxLayout(
            orientation="vertical",
            pos_hint={"center_x": 0.50, "y": 0.06},
            size_hint=(0.36, 0.42),
            padding=area_cfg["padding"],
            spacing=area_cfg["spacing"],
        )

        # Status label — scrollable, multi-line status messages
        self._status_scroll = ScrollView(
            size_hint_y=0.55,
            bar_width=6,
            do_scroll_x=False,
            do_scroll_y=True,
        )
        self.status_label = Label(
            text="Select a deck to queue.",
            font_name=compact_cfg.get("font_name", game_assets.font_path("GramophoneNF.ttf")),
            font_size="28sp",
            color=(0.70, 0.68, 0.62, 0.90),
            halign="center",
            valign="top",
            size_hint_y=None,
            text_size=(None, None),
        )
        self.status_label.bind(
            texture_size=lambda *a: setattr(
                self.status_label, 'height',
                max(self._status_scroll.height, self.status_label.texture_size[1] + 8)
            )
        )
        self._status_scroll.add_widget(self.status_label)
        # Enable text wrapping after the first frame (layout resolves width by then)
        Clock.schedule_once(lambda dt: setattr(
            self.status_label, 'text_size',
            (max(1, self._status_scroll.width - 12), None)
        ), 0)
        # Keep text_size synced with scroll width on resize
        self._status_scroll.bind(
            width=lambda *a: setattr(
                self.status_label, 'text_size',
                (max(1, self._status_scroll.width - 12), None)
            )
        )
        # Schedule scrolling to bottom on text changes
        self._scroll_status_to_latest = lambda *_: setattr(self._status_scroll, 'scroll_y', 0)

        choose_deck_button = FramelessMenuButton(
            text="Choose Deck",
            font_size=compact_cfg["font_size"],
        )
        choose_deck_button.bind(on_release=self.open_deck_picker)

        deckbuilder_button = FramelessMenuButton(
            text="Deckbuilder",
            font_size=compact_cfg["font_size"],
        )
        deckbuilder_button.bind(on_release=self.go_to_deckbuilder)

        start_button = FramelessMenuButton(
            text="FIND MATCH",
            font_size="42sp",
            background_color=(0.28, 0.52, 0.28, 0.90),
        )
        start_button.bind(on_release=self.start_matchmaking)

        direct_button = FramelessMenuButton(
            text="DIRECT MATCH",
            font_size="28sp",
            background_color=(0.45, 0.38, 0.22, 0.90),
        )
        direct_button.bind(on_release=self.open_direct_match)

        profile_button = FramelessMenuButton(
            text="Profile",
            font_size=compact_cfg["font_size"],
        )
        profile_button.bind(on_release=self._open_profile_popup)

        back_button = BackMenuButton(text="Back")
        back_button.bind(on_release=lambda *_: setattr(self.manager, "current", "menu"))

        # Button order: Find Match prominent first, then secondary actions
        button_area.add_widget(start_button)
        button_area.add_widget(direct_button)
        button_area.add_widget(self._status_scroll)
        button_area.add_widget(choose_deck_button)
        button_area.add_widget(deckbuilder_button)
        button_area.add_widget(profile_button)
        button_area.add_widget(back_button)

        root.add_widget(button_area)

        # --- Active Players counter (top-right, below the server status) ---
        self._active_players_label = Label(
            text="Active Players: \u2014",
            font_name=compact_cfg.get("font_name", game_assets.font_path("GramophoneNF.ttf")),
            font_size="16sp",
            color=(0.60, 0.58, 0.52, 0.85),
            halign="center",
            valign="middle",
            size_hint=(0.12, None),
            height=22,
            pos_hint={"center_x": 0.50, "top": 0.93},
        )
        root.add_widget(self._active_players_label)

        # --- ELO / Tier card (top-right, below active-players) ---
        font_name = compact_cfg.get("font_name", game_assets.font_path("GramophoneNF.ttf"))

        self._main_elo_card = BoxLayout(
            orientation="vertical", spacing=1, size_hint=(0.22, None),
            height=120,
            pos_hint={"center_x": 0.50, "top": 0.82},
            padding=[14, 10, 14, 10],
        )
        with self._main_elo_card.canvas.before:
            from kivy.graphics import Color as GfxColor, RoundedRectangle
            GfxColor(0.08, 0.06, 0.14, 0.92)
            card_bg = RoundedRectangle(pos=self._main_elo_card.pos, size=self._main_elo_card.size, radius=[10, 10, 10, 10])
        def _update_elo_bg(*_):
            card_bg.pos = self._main_elo_card.pos
            card_bg.size = self._main_elo_card.size
        self._main_elo_card.bind(pos=_update_elo_bg, size=_update_elo_bg)

        # Tier label
        self._main_elo_tier = Label(
            text="—", font_size="14sp", bold=True,
            color=(0.85, 0.82, 0.90, 1), halign="center", valign="middle",
            size_hint_y=None, height=20,
            font_name=font_name,
        )
        self._main_elo_card.add_widget(self._main_elo_tier)

        # Big ELO number
        self._main_elo_number = Label(
            text="—", font_size="44sp", bold=True,
            color=(1, 1, 1, 1), halign="center", valign="middle",
            size_hint_y=None, height=48,
            font_name=font_name,
        )
        self._main_elo_card.add_widget(self._main_elo_number)

        # W/L / Streak / Win rate
        self._main_elo_stats = Label(
            text="", font_size="12sp",
            color=(0.70, 0.68, 0.62, 0.80), halign="center", valign="middle",
            size_hint_y=None, height=18,
            font_name=font_name,
        )
        self._main_elo_card.add_widget(self._main_elo_stats)

        # Clickable overlay to open full profile popup
        elo_click = Button(
            size_hint=(1, 1), pos_hint={"center_x": 0.5, "center_y": 0.5},
            background_normal="", background_color=(0, 0, 0, 0.01), text="",
        )
        elo_click.bind(on_release=self._open_profile_popup)
        self._main_elo_card.add_widget(elo_click)
        root.add_widget(self._main_elo_card)

        # --- Ladder scroll-box (right side, moved down ~1/3 of screen) ---
        self._ladder_layout = BoxLayout(orientation="vertical", size_hint_y=None, spacing=4)
        self._ladder_layout.bind(minimum_height=self._ladder_layout.setter("height"))

        self._ladder_scroll = ScrollView(
            size_hint=(0.28, 0.42),
            pos_hint={"right": 0.97, "top": 0.45},
            do_scroll_x=False,
            do_scroll_y=True,
            bar_width=10,
        )
        self._ladder_scroll.add_widget(self._ladder_layout)
        root.add_widget(self._ladder_scroll)

        # --- Server status icon (top-left corner, opposite side from ladder) ---
        self._server_status_icon = Image(
            source=game_assets.card_art_path('flats/pngs/server_disconnected.png'),
            size_hint=(0.0375, 0.0625),  # 2.5x larger
            pos_hint={"x": 0.015, "top": 0.97},
            allow_stretch=True,
            keep_ratio=True,
            opacity=0.85,
        )
        root.add_widget(self._server_status_icon)

        # Status label next to the icon
        self._server_status_label = Label(
            text="Disconnected",
            font_name=compact_cfg.get("font_name", game_assets.font_path("9thyssen.ttf")),
            font_size="28sp",  # 2.5x larger
            color=(0.25, 0.28, 0.45, 0.90),  # darker
            halign="left",
            valign="middle",
            size_hint=(0.15, None),  # 2.5x wider
            height=55,  # 2.5x taller
            pos_hint={"x": 0.058, "top": 0.97},
        )
        root.add_widget(self._server_status_label)

        self.add_widget(root)

        # Store reference for dynamic icon updates
        self._heroine_icon = heroine_icon

    def _transition_to_cardgame_relay(self):
        """Transition to card_game for relay-model match (client-authoritative).

        Passes rng_seed and opponent info so the cardgame screen can
        initialize the local game engine deterministically.
        """
        cardgame_screen = self.manager.get_screen("cardgame")
        cardgame_screen.selected_deck = self.selected_deck
        cardgame_screen.game_mode = "multiplayer"
        cardgame_screen.game_context.game_mode = "multiplayer"

        cardgame_screen.mp.start_session(
            server_url=self.server_url,
            net_client=self.net_client,
            player_id=self.player_id,
            auth_token=self.auth_token,
            match_id=self.match_id,
            seat=self._seat,
            expected_state_version=self.expected_state_version,
            pending_snapshot=None,
            pending_mulligan_hand=None,
            pending_mulligan_count=0,
            rng_seed=getattr(self, '_rng_seed', 0),
            opponent_deck_id=getattr(self, '_opponent_deck_id', '001'),
            opponent_deck_cards=getattr(self, '_opponent_deck_cards', []),
            opponent_player_id=getattr(self, '_opponent_player_id', ''),
            opponent_icon_id=getattr(self, '_opponent_icon_id', ''),
            player_ids_sorted=getattr(self, '_match_player_ids_sorted', None),
        )

        self.net_client = None
        self._stop_queue_poll()
        self.manager.current = "cardgame"

    def _transition_to_cardgame_mulligan(self):
        """Transition to card_game in mulligan mode (pre-game, showing mulligan modal)."""
        cardgame_screen = self.manager.get_screen("cardgame")
        cardgame_screen.selected_deck = self.selected_deck
        cardgame_screen.game_mode = "multiplayer"
        cardgame_screen.game_context.game_mode = "multiplayer"

        # Hand off active session so card_game does not re-enqueue.
        # All network state lives on cardgame_screen.mp (see
        # game/ui/screens/network_manager.py). Single call instead of
        # nine individual attr writes.
        cardgame_screen.mp.start_session(
            server_url=self.server_url,
            net_client=self.net_client,
            player_id=self.player_id,
            auth_token=self.auth_token,
            match_id=self.match_id,
            seat=self._seat,  # 1 = player_a, 2 = player_b
            expected_state_version=self.expected_state_version,
            pending_snapshot=None,
            pending_mulligan_hand=self._pending_mulligan_hand_data,
            pending_mulligan_count=self._pending_mulligan_count,
            opponent_deck_id=getattr(self, '_opponent_deck_id', '001'),
            opponent_deck_cards=getattr(self, '_opponent_deck_cards', []),
            opponent_icon_id=getattr(self, '_opponent_icon_id', ''),
        )

        # Ownership moved to card_game.
        self.net_client = None
        self._stop_queue_poll()
        self.manager.current = "cardgame"

    def on_enter(self, *args):
        super().on_enter(*args)
        self._transitioning_to_game = False
        self._leaving_for_deckbuilder = False
        # Reset status label on re-entry
        self.status_label.text = "Select a deck to queue."
        # Reset server-contact flag so ELO/ladder fetches re-trigger "Connected"
        self._ever_received_message = False
        # Restore fast poll if returning from deckbuilder.
        if self._slow_poll_active and self.net_client:
            self._stop_queue_poll()
            self._queue_poll_ev = Clock.schedule_interval(self._poll_queue_messages, 1 / 15)
            self._slow_poll_active = False
        # Start idle polling (if needed) so DIRECT MATCH challenges can arrive
        # while sitting on this screen — also marks us "connected" to the server.
        self._ensure_idle_client()
        # Fetch active-players count immediately on entry (one-shot, lightweight)
        Clock.schedule_once(lambda dt: self._fetch_active_players(), 0.5)
        # Fetch ladder data (2s delay, non-urgent)
        Clock.schedule_once(lambda dt: self._poll_ladder_data(), 2)
        # Refresh equipped icon
        self._refresh_icon()
        # Fetch own ELO data for the main-screen card
        Clock.schedule_once(self._fetch_main_elo, 0.5)

    def _refresh_icon(self):
        """Load the equipped icon from PlayerProgress.xml and update the display."""
        if hasattr(self, "_heroine_icon"):
            icon_path = get_equipped_icon_path()
            self._heroine_icon.source = icon_path
            self._heroine_icon.opacity = 1 if icon_path else 0
            self._heroine_icon.disabled = not bool(icon_path)

    def _on_icon_click(self, instance):
        self._leave_queue()
        self.manager.current = "progress_unlockables"

    def open_deck_picker(self, *_):
        popup = _DeckPickerPopup(
            self._on_deck_selected,
            on_create_wizard=self._open_new_deck_wizard,
        )
        popup.open()

    def _open_new_deck_wizard(self):
        """Open the MP deckbuilder with the New Deck Wizard already up."""
        db = self.manager.get_screen("deckbuilder")
        db._open_wizard_on_enter = True
        self.go_to_deckbuilder(None)

    def _on_deck_selected(self, deck):
        self.selected_deck = deck
        self.status_label.text = f"Selected: {deck['deck_name']} (ID: {deck['deck_id']})"

    def start_matchmaking(self, *_):
        if not self.selected_deck:
            self.status_label.text = "Please select a deck first."
            return
        if self._in_queue:
            return  # silently ignore — already in the ranked queue
        if self._match_offer_modal:
            self.status_label.text = "Resolve the current match offer first."
            return

        import time
        now = time.time()

        # General enqueue debounce: ignore rapid clicks
        if now - self._last_enqueue_time < 2.0:
            return


        self._last_enqueue_time = now

        self.player_id = self.player_id or uuid.uuid4().hex[:12]
        self.auth_token = self.auth_token or f"local-{self.player_id}"
        self.expected_state_version = 0
        self.match_id = None
        self._has_initial_snapshot = False
        self._latest_snapshot_payload = None
        self._transitioning_to_game = False
        self._ever_received_message = False
        self.status_label.text = "Queueing for ranked match..."

        # Load equipped icon for the opponent to see
        current_icon = ""
        try:
            from card_economy import load_player_progress
            progress = load_player_progress()
            current_icon = progress.get("current_icon", "") or ""
        except Exception:
            pass

        # Extract deck cards for opponent to build
        deck_cards = self._extract_deck_cards(str(self.selected_deck["deck_id"]))

        # Client-side format legality check: block queueing if the selected
        # deck contains cards from a set that is not legal (see LEGAL_SETS
        # in net/card_db_loader — rotate formats by editing that list).
        from net.card_db_loader import LEGAL_SETS
        illegal_sets = sorted({
            c.get("set_identifier", "SET1")
            for c in deck_cards
            if c.get("set_identifier", "SET1") not in LEGAL_SETS
        })
        if illegal_sets:
            self.status_label.text = (
                "This deck contains cards from a set that isn't legal in the "
                f"current format ({', '.join(illegal_sets)}). Edit the deck in "
                "the Deckbuilder and try again."
            )
            self._last_enqueue_time = 0  # allow an immediate retry after fixing
            return

        # Reuse the idle client if present (start_idle does not enqueue);
        # otherwise create a fresh client that enqueues immediately.
        SfxManager.play("enter_queue")
        if self.net_client is None:
            self.net_client = RelayClient()
            self.net_client.start(
                server_url=self.server_url,
                player_id=self.player_id,
                token=self.auth_token,
                deck_id=str(self.selected_deck["deck_id"]),
                current_icon=current_icon,
                deck_cards=deck_cards,
                version=GAME_VERSION,
            )
        else:
            self.net_client.enqueue(
                player_id=self.player_id,
                token=self.auth_token,
                deck_id=str(self.selected_deck["deck_id"]),
                current_icon=current_icon,
                deck_cards=deck_cards,
                version=GAME_VERSION,
            )
        if self._queue_poll_ev is None:
            self._queue_poll_ev = Clock.schedule_interval(self._poll_queue_messages, 1 / 15)
        # Persist player_id so it survives a restart
        self._save_persistent_player_id()

    def _ensure_idle_client(self):
        """Start idle polling (no enqueue) so direct challenges can arrive.

        The RelayClient polls /poll_queue; the server only returns a pending
        match offer when someone challenges this player — otherwise it just
        keeps the player marked as active/connected.
        """
        if self.net_client is not None:
            return
        self.player_id = self.player_id or uuid.uuid4().hex[:12]
        self.auth_token = self.auth_token or f"local-{self.player_id}"
        self.net_client = RelayClient()
        self.net_client.start_idle(
            server_url=self.server_url,
            player_id=self.player_id,
            token=self.auth_token,
            display_name="",
        )
        self._save_persistent_player_id()
        if self._queue_poll_ev is None:
            self._queue_poll_ev = Clock.schedule_interval(self._poll_queue_messages, 1 / 15)

    def open_direct_match(self, _instance):
        """Open the Direct Match modal: enter an opponent's Player ID."""
        if not self.selected_deck:
            self.status_label.text = "Please select a deck first."
            return
        # Client-side legality check on the selected deck (same as queueing).
        deck_cards = self._extract_deck_cards(str(self.selected_deck["deck_id"]))
        from net.card_db_loader import LEGAL_SETS
        illegal_sets = sorted({
            c.get("set_identifier", "SET1")
            for c in deck_cards
            if c.get("set_identifier", "SET1") not in LEGAL_SETS
        })
        if illegal_sets:
            self.status_label.text = (
                "This deck contains cards from a set that isn't legal in the "
                f"current format ({', '.join(illegal_sets)}). Edit the deck in "
                "the Deckbuilder and try again."
            )
            return
        if self._in_queue or self._match_offer_modal:
            self.status_label.text = "Resolve your current queue/offer first."
            return

        self._ensure_idle_client()
        self._show_direct_match_modal(deck_cards)

    def _show_direct_match_modal(self, deck_cards):
        """Modal asking for the opponent's Player ID, then send a challenge."""
        from kivy.uix.popup import Popup as KivyPopup
        from kivy.uix.textinput import TextInput

        content = BoxLayout(orientation="vertical", spacing=12, padding=16)

        info = Label(
            text=(
                f"Your Player ID: [b]{self.player_id}[/b]\n"
                "Share it with a friend so they can challenge you.\n\n"
                "Enter their Player ID below to challenge them.\n"
                "[i]Direct matches do not affect ELO.[/i]"
            ),
            markup=True,
            font_size="16sp",
            halign="center",
            valign="middle",
        )
        content.add_widget(info)

        opponent_input = TextInput(
            text="",
            hint_text="Opponent Player ID",
            multiline=False,
            size_hint_y=None,
            height=56,
            background_color=(0.12, 0.10, 0.18, 1),
            foreground_color=(0.95, 0.90, 0.85, 1),
            cursor_color=(0.85, 0.80, 0.90, 1),
            padding=[8, 10],
        )
        content.add_widget(opponent_input)

        btn_row = BoxLayout(orientation="horizontal", spacing=12, size_hint_y=None, height=48)

        def do_challenge(_btn):
            opp_id = opponent_input.text.strip()
            if not opp_id:
                opponent_input.hint_text = "Enter the opponent's Player ID"
                return
            if opp_id == self.player_id:
                self.status_label.text = "You can't challenge yourself!"
                return
            current_icon = ""
            try:
                from card_economy import load_player_progress
                progress = load_player_progress()
                current_icon = progress.get("current_icon", "") or ""
            except Exception:
                pass
            self.status_label.text = f"Sending direct match challenge to {opp_id[:8]}..."
            self.net_client.send_challenge(
                opponent_id=opp_id,
                deck_id=str(self.selected_deck["deck_id"]),
                deck_cards=deck_cards,
                current_icon=current_icon,
                version=GAME_VERSION,
                display_name="",
            )
            popup.dismiss()

        challenge_btn = Button(
            text="Challenge",
            background_color=(0.45, 0.38, 0.22, 0.95),
            color=(1, 1, 1, 1),
        )
        challenge_btn.bind(on_release=do_challenge)
        btn_row.add_widget(challenge_btn)

        cancel_btn = Button(
            text="Cancel",
            background_color=(0.30, 0.28, 0.35, 0.90),
            color=(0.85, 0.80, 0.90, 1),
        )
        cancel_btn.bind(on_release=lambda _b: popup.dismiss())
        btn_row.add_widget(cancel_btn)
        content.add_widget(btn_row)

        popup = KivyPopup(
            title="Direct Match",
            content=content,
            size_hint=(0.55, 0.52),
            background_color=(0.08, 0.06, 0.16, 0.95),
            auto_dismiss=False,
        )
        popup.open()

    def _update_server_status_display(self):
        """Update the server status icon and label based on connection state.

        States:
            connected    — at least one server response has been received (HTTP or WS)
            connecting   — net_client exists, connection attempt in progress
            disconnected — no net_client and no server contact
        """
        had_status = self._server_status
        if self._ever_received_message:
            new_status = "connected"
        elif self.net_client is not None:
            new_status = "connecting"
        else:
            new_status = "disconnected"

        if new_status == had_status:
            return

        self._server_status = new_status
        sources = {
            "disconnected": game_assets.card_art_path('flats/pngs/server_disconnected.png'),
            "connecting":   game_assets.card_art_path('flats/pngs/server_connecting.png'),
            "connected":    game_assets.card_art_path('flats/pngs/server_connected.png'),
        }
        labels = {
            "disconnected": "Disconnected",
            "connecting":   "Connecting...",
            "connected":    "Connected",
        }
        icon_src = sources.get(new_status, sources["disconnected"])
        self._server_status_icon.source = icon_src
        self._server_status_icon.opacity = 0.90 if new_status == "connected" else 0.70
        self._server_status_label.text = labels.get(new_status, "Disconnected")
        alpha = 0.90 if new_status == "connected" else 0.70
        self._server_status_label.color = (0.25, 0.28, 0.45, alpha)  # darker

    def _poll_queue_messages(self, _dt):
        if not self.net_client:
            self._update_server_status_display()
            return

        for msg in self.net_client.pop_messages():
            # Any received message means the websocket connection is live
            if not self._ever_received_message:
                self._ever_received_message = True
                self._update_server_status_display()

            msg_type = msg.get("type")
            payload = msg.get("payload", {}) or {}

            # ── Message dispatch ──

            if msg_type == "queue_ack":
                self._in_queue = True
                self.status_label.text = "Queued! Searching for opponent..."

            elif msg_type == "match_offer":
                # A match popped up — offer ding for both the lobby and
                # deckbuilder accept/decline modals.
                SfxManager.play("queue_pop")
                if self.manager and self.manager.current == "deckbuilder":
                    if payload.get("match_type") == "direct":
                        self.status_label.text = "Direct match challenge!"
                    else:
                        self.status_label.text = "Match found! Waiting for acceptance..."
                    self.manager.get_screen("deckbuilder").show_match_found_modal(payload)
                else:
                    self._show_match_offer_modal(payload)

            elif msg_type == "match_found":
                self._dismiss_match_offer_modal()
                if self.manager and self.manager.has_screen("deckbuilder"):
                    self.manager.get_screen("deckbuilder")._dismiss_match_modal()
                self.match_id = payload.get("match_id")
                self._seat = payload.get("seat")  # 1 = player_a, 2 = player_b
                self._rng_seed = payload.get("rng_seed", 0)
                self._opponent_deck_id = payload.get("opponent_deck_id", "001")
                self._opponent_deck_cards = payload.get("opponent_deck_cards", [])
                self._opponent_player_id = payload.get("opponent_player_id", "")
                self._opponent_icon_id = payload.get("opponent_icon_id", "") or ""
                self._match_player_ids_sorted = payload.get("player_ids_sorted")
                self.status_label.text = "Match accepted. Joining..."
                # The server only emits match_found after both players accept.
                # This is safe from either the lobby or deckbuilder.
                self._transition_to_cardgame_relay()

            elif msg_type == "mulligan_prompt":
                self._pending_mulligan_hand_data = payload.get("hand", [])
                self._pending_mulligan_count = payload.get("mulligan_count", 0)
                self._has_initial_snapshot = False
                self._transition_to_cardgame_mulligan()

            elif msg_type == "snapshot":
                self.status_label.text = "Opponent ready. Entering match..."
                self._latest_snapshot_payload = payload
                self.expected_state_version = int(payload.get("state_version", self.expected_state_version))
                self._has_initial_snapshot = True
                self._enter_cardgame_when_ready()

            elif msg_type == "dequeue_ack":
                self._in_queue = False
                self.status_label.text = "Left the queue."

            elif msg_type == "accept_ack":
                self.status_label.text = "Accepted. Waiting for opponent..."

            elif msg_type == "decline_ack":
                was_direct = self._match_offer_is_direct
                self._dismiss_match_offer_modal()
                if was_direct:
                    self.status_label.text = "You declined the direct match."
                    # Restart idle polling so future challenges can arrive.
                    Clock.schedule_once(lambda dt: self._ensure_idle_client(), 0.2)
                else:
                    self.status_label.text = "You declined the match."
                    self._teardown_net_client()

            elif msg_type == "match_cancelled":
                was_direct = self._match_offer_is_direct
                self._dismiss_match_offer_modal()
                if self.manager and self.manager.has_screen("deckbuilder"):
                    self.manager.get_screen("deckbuilder")._dismiss_match_modal()
                reason = payload.get("reason", "")
                if was_direct:
                    if reason in {"opponent_declined", "opponent_left"}:
                        self.status_label.text = "Your direct match opponent declined."
                    else:
                        self.status_label.text = "Direct match offer expired."
                elif reason in {"opponent_declined", "opponent_left", "requeued"}:
                    self.status_label.text = "Opponent declined. Re-queued..."
                else:
                    self.status_label.text = "Match offer expired."

            elif msg_type == "active_players":
                window_mins = payload.get("window_seconds", 900) // 60
                self._active_players_label.text = f"Active Players: {payload.get('count', 0)} (last {window_mins}m)"

            elif msg_type == "ladder_data":
                self._ladder_data = payload.get("ladder", [])
                self._refresh_ladder_display()

            elif msg_type == "player_profile":
                elo = payload.get("elo", 1500)
                tier, _color = EloSystem.get_tier(elo)
                name = payload.get("display_name", "Player")
                self.status_label.text = f"{name} — {tier} ({elo})"
                # If the profile popup is open and waiting for data, feed it
                if hasattr(self, '_profile_popup') and self._profile_popup:
                    popup = self._profile_popup
                    if getattr(popup, '_profile_pending', False) and hasattr(popup, '_profile_handler'):
                        popup._profile_handler(payload)

            elif msg_type == "display_name_ack":
                self.status_label.text = f"Display name updated to: {payload.get('display_name', '')}"

            elif msg_type == "display_name_error":
                self.status_label.text = payload.get("message", "Failed to update display name.")
                # Re-open the profile popup so the user can try again
                if getattr(self, "_profile_popup", None) is None:
                    Clock.schedule_once(lambda dt: self._open_profile_popup(None), 0.3)

            elif msg_type == "match_result":
                self.status_label.text = "Match ended. Returning to menu..."
                # Pass match result to cardgame if active
                cardgame = self.manager.get_screen("cardgame") if self.manager else None
                if cardgame and hasattr(cardgame, 'on_match_result'):
                    cardgame.on_match_result(payload)

            elif msg_type == "error":
                error_code = payload.get("code", "")
                error_msg = (payload.get("message", "") or "").lower()
                if error_code == "challenge_failed":
                    self.status_label.text = self._friendly_challenge_error(payload.get("message", ""))
                else:
                    self.status_label.text = payload.get("message", "Network error.")

    def _enter_cardgame_when_ready(self):
        if self._transitioning_to_game or not self._has_initial_snapshot:
            return
        if not self.manager:
            return

        self._transitioning_to_game = True
        cardgame_screen = self.manager.get_screen("cardgame")
        cardgame_screen.selected_deck = self.selected_deck
        cardgame_screen.game_mode = "multiplayer"
        cardgame_screen.game_context.game_mode = "multiplayer"

        # Hand off active session so card_game does not re-enqueue.
        # Single mp.start_session call replaces nine attr writes.
        cardgame_screen.mp.start_session(
            server_url=self.server_url,
            net_client=self.net_client,
            player_id=self.player_id,
            auth_token=self.auth_token,
            match_id=self.match_id,
            seat=self._seat,  # 1 = player_a, 2 = player_b
            expected_state_version=self.expected_state_version,
            pending_snapshot=self._latest_snapshot_payload,
            opponent_deck_id=getattr(self, '_opponent_deck_id', '001'),
            opponent_deck_cards=getattr(self, '_opponent_deck_cards', []),
            opponent_icon_id=getattr(self, '_opponent_icon_id', ''),
        )

        # Ownership moved to card_game.
        self.net_client = None
        self._stop_queue_poll()
        self.manager.current = "cardgame"

    def _leave_queue(self):
        """Explicitly dequeue from the server and tear down the net client."""
        if self.net_client:
            # Send explicit dequeue/abandon message before disconnecting.
            # The relay treats a pending-offer departure as an abandonment
            # and requeues the unaffected player (ranked) or cancels it
            # (direct matches).
            self.net_client.send_dequeue()
            self._dismiss_match_offer_modal()
            self.net_client.stop()
            self.net_client = None
        self._stop_queue_poll()
        # Reset matchmaking state so a fresh queue can start later.
        self.match_id = None
        self.expected_state_version = 0
        self._has_initial_snapshot = False
        self._latest_snapshot_payload = None
        self._transitioning_to_game = False
        self._slow_poll_active = False
        self._ever_received_message = False
        self._in_queue = False

    def _teardown_net_client(self):
        """Stop the net client and reset state WITHOUT sending a dequeue message.

        Used when the server already knows we're leaving (e.g. after decline_match).
        """
        if self.net_client:
            self.net_client.stop()
            self.net_client = None
        self._stop_queue_poll()
        self.match_id = None
        self.expected_state_version = 0
        self._seat = None
        self._has_initial_snapshot = False
        self._latest_snapshot_payload = None
        self._transitioning_to_game = False
        self._slow_poll_active = False
        self._ever_received_message = False
        self._in_queue = False
        self._dismiss_match_offer_modal()

    # ── Persistent player_id (survives app restarts) ──────────────────────

    def _load_persistent_player_id(self) -> None:
        """Restore player_id from settings.ini [Multiplayer] section if available."""
        import configparser
        try:
            data = game_assets.read_settings_ini()
            config = configparser.ConfigParser()
            config.read_string(data)
            stored = config.get("Multiplayer", "player_id", fallback="").strip()
            if stored:
                self.player_id = stored
        except Exception:
            pass

    def _save_persistent_player_id(self) -> None:
        """Save the current player_id to settings.ini so it survives restarts."""
        if not self.player_id:
            return
        import configparser
        import io
        try:
            data = game_assets.read_settings_ini()
            config = configparser.ConfigParser()
            config.read_string(data)
            if not config.has_section("Multiplayer"):
                config.add_section("Multiplayer")
            config.set("Multiplayer", "player_id", self.player_id)
            buf = io.StringIO()
            config.write(buf)
            game_assets.write_settings_ini(buf.getvalue())
        except Exception:
            pass

    def _fetch_main_elo(self, _dt=None):
        """Fetch the player's own profile and populate the main-screen ELO card.

        Uses a direct HTTP GET to /profile/{player_id} — works without a net_client.
        If the server is unreachable, the card retains its placeholder state.
        """
        import json
        import ssl
        import urllib.request
        import urllib.error
        from uuid import uuid4

        if not self.player_id:
            self.player_id = uuid4().hex[:12]
            self._save_persistent_player_id()
        url = f"{self.server_url.rstrip('/')}/profile/{self.player_id}"

        data = None
        try:
            with urllib.request.urlopen(url, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError:
            # Fallback: skip SSL verification (server cert may be expired in dev)
            ctx = ssl._create_unverified_context()
            try:
                with urllib.request.urlopen(url, timeout=8, context=ctx) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except Exception:
                pass
        except Exception:
            pass

        if data is None:
            return  # Card stays with placeholder ("—")

        # Server responded — mark as connected even without a WS net_client
        self._ever_received_message = True
        self._update_server_status_display()

        elo = data.get("elo", 1500)
        tier_name, tier_color = EloSystem.get_tier(elo)
        wins = data.get("wins", 0)
        losses = data.get("losses", 0)
        games = data.get("games_played", 0)
        streak = data.get("streak", "")

        def _update():
            self._main_elo_tier.text = f"[{tier_name}]"
            self._main_elo_tier.color = tier_color
            self._main_elo_number.text = str(elo)
            stats = (
                f"W/L: {wins}-{losses} ({wins / games * 100:.0f}%)" if games > 0
                else "No games played yet"
            )
            if streak:
                stats += f"  \u2022  Streak: {streak}"
            self._main_elo_stats.text = stats
        Clock.schedule_once(lambda dt: _update(), 0)

    def _open_profile_popup(self, _instance):
        """Open a profile popup showing ELO, tier, W/L, streak, and name change.

        Works standalone (without needing to be in the queue) by making a direct
        HTTP GET to the relay server's /profile endpoint.
        """
        import json
        import urllib.request
        import urllib.error
        from uuid import uuid4

        from kivy.uix.popup import Popup as KivyPopup
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.label import Label
        from kivy.uix.textinput import TextInput
        from kivy.uix.button import Button

        content = BoxLayout(orientation="vertical", spacing=6, padding=[14, 10, 14, 10])

        # ── Your Player ID (share with friends for Direct Matches) ──
        if not self.player_id:
            self.player_id = uuid4().hex[:12]
            self._save_persistent_player_id()
        pid_row = BoxLayout(orientation="horizontal", spacing=8, size_hint_y=None, height=44)
        pid_label = Label(
            text=f"Player ID: [b]{self.player_id}[/b]",
            markup=True,
            font_size="15sp",
            color=(0.95, 0.90, 0.85, 1),
            halign="center",
            valign="middle",
        )
        pid_row.add_widget(pid_label)

        def _copy_pid(_btn):
            from kivy.core.clipboard import Clipboard
            if self.player_id:
                Clipboard.copy(self.player_id)
                pid_label.text = f"Player ID: [b]{self.player_id}[/b]  (copied!)"

        copy_btn = Button(
            text="Copy",
            size_hint=(None, 1),
            width=110,
            background_color=(0.30, 0.38, 0.55, 0.90),
            color=(1, 1, 1, 1),
        )
        copy_btn.bind(on_release=_copy_pid)
        pid_row.add_widget(copy_btn)
        content.add_widget(pid_row)

        content.add_widget(Label(
            text="Share your Player ID so friends can challenge you to a Direct Match.",
            font_size="11sp",
            color=(0.55, 0.52, 0.48, 0.70),
            halign="center",
            valign="middle",
            size_hint_y=None,
            height=18,
        ))

        # ── ELO / Tier card ──
        elo_card = BoxLayout(orientation="vertical", spacing=2, size_hint_y=None, height=110,
                             padding=[12, 8, 12, 8])
        with elo_card.canvas.before:
            from kivy.graphics import Color, RoundedRectangle
            Color(0.08, 0.06, 0.14, 0.95)
            elo_card._bg = RoundedRectangle(pos=elo_card.pos, size=elo_card.size, radius=[10, 10, 10, 10])
        def _update_bg(*_):
            if hasattr(elo_card, '_bg'):
                elo_card._bg.pos = elo_card.pos
                elo_card._bg.size = elo_card.size
        elo_card.bind(pos=_update_bg, size=_update_bg)

        # Tier badge row
        self._ptier = Label(
            text="—", font_size="16sp", bold=True,
            color=(0.85, 0.82, 0.90, 1), halign="center", valign="middle",
            size_hint_y=None, height=24,
        )
        elo_card.add_widget(self._ptier)

        # Big ELO number
        self._pelo = Label(
            text="—", font_size="52sp", bold=True,
            color=(1, 1, 1, 1), halign="center", valign="middle",
            size_hint_y=None, height=54,
        )
        elo_card.add_widget(self._pelo)

        # W/L / Streak / Win rate
        self._pstats = Label(
            text="", font_size="13sp",
            color=(0.70, 0.68, 0.62, 0.80), halign="center", valign="middle",
            size_hint_y=None, height=20,
        )
        elo_card.add_widget(self._pstats)

        content.add_widget(elo_card)

        # ── Name change section ──
        sep = Label(
            text="·· Display Name ··", font_size="11sp",
            color=(0.50, 0.48, 0.42, 0.60), halign="center", valign="middle",
            size_hint_y=None, height=20,
        )
        content.add_widget(sep)

        name_input = TextInput(
            text="", hint_text="Enter new display name / player ID",
            multiline=False, size_hint_y=None, height=60,
            background_color=(0.12, 0.10, 0.18, 1),
            foreground_color=(0.95, 0.90, 0.85, 1),
            cursor_color=(0.85, 0.80, 0.90, 1),
            padding=[8, 10],
        )
        content.add_widget(name_input)

        btn_row = BoxLayout(orientation="horizontal", spacing=12, size_hint_y=None, height=46, padding=[0, 4, 0, 0])

        def do_save(_btn):
            """Save the display name via WebSocket (if connected) or direct HTTP POST."""
            new_name = name_input.text.strip()
            if not new_name:
                return
            # ── Length check (max 18 chars) ──
            MAX_NAME_LENGTH = 18
            if len(new_name) > MAX_NAME_LENGTH:
                self.status_label.text = f"Name is too long ({len(new_name)}/{MAX_NAME_LENGTH} characters). Please choose a shorter name."
                return

            # ── Client-side profanity check ──
            if not self._is_name_appropriate(new_name):
                self.status_label.text = "Name contains inappropriate language. Please choose another."
                return

            def _save_success():
                self.status_label.text = f"Display name: {new_name}"
                self._profile_popup = None
                popup.dismiss()

            def _save_failed(message):
                self.status_label.text = message
                name_input.hint_text = "Try a different name"

            if self.net_client:
                # Relay client will put ack/error in the message queue;
                # _poll_queue_messages handles both display_name_ack
                # and display_name_error.
                self.net_client.send_set_display_name(new_name)
                # Optimistically show success; the error handler in
                # _poll_queue_messages will overwrite if the server rejects.
                _save_success()
            else:
                # Direct HTTP POST when not connected
                import json as _json
                import ssl as _ssl
                payload = _json.dumps({
                    "player_id": self.player_id or "",
                    "display_name": new_name,
                }).encode("utf-8")
                url = f"{self.server_url.rstrip('/')}/set_display_name"
                error_msg = None
                try:
                    req = urllib.request.Request(url, data=payload,
                                                  headers={"Content-Type": "application/json"})
                    with urllib.request.urlopen(req, timeout=8) as resp:
                        _json.loads(resp.read().decode("utf-8"))
                except urllib.error.HTTPError as http_e:
                    if http_e.code == 409:
                        try:
                            err_body = _json.loads(http_e.read().decode("utf-8"))
                            if err_body.get("error") == "name_taken":
                                error_msg = "That name is already taken. Please choose another."
                        except Exception:
                            pass
                    if not error_msg:
                        error_msg = "Server rejected the name. Please try another."
                except urllib.error.URLError:
                    ctx = _ssl._create_unverified_context()
                    req2 = urllib.request.Request(url, data=payload,
                                                   headers={"Content-Type": "application/json"})
                    try:
                        with urllib.request.urlopen(req2, timeout=8, context=ctx) as resp2:
                            _json.loads(resp2.read().decode("utf-8"))
                    except urllib.error.HTTPError as http_e2:
                        if http_e2.code == 409:
                            try:
                                err_body = _json.loads(http_e2.read().decode("utf-8"))
                                if err_body.get("error") == "name_taken":
                                    error_msg = "That name is already taken. Please choose another."
                            except Exception:
                                pass
                        if not error_msg:
                            error_msg = "Server rejected the name. Please try another."
                    except Exception:
                        error_msg = "Could not reach the server. Please try again later."
                except Exception:
                    error_msg = "Could not reach the server. Please try again later."

                if error_msg:
                    _save_failed(error_msg)
                else:
                    _save_success()

        def do_close(_btn):
            self._profile_popup = None
            popup.dismiss()

        save_btn = Button(
            text="Save",
            background_color=(0.28, 0.52, 0.28, 0.90),
            color=(1, 1, 1, 1),
        )
        save_btn.bind(on_release=do_save)
        btn_row.add_widget(save_btn)

        close_btn = Button(
            text="Close",
            background_color=(0.30, 0.28, 0.35, 0.90),
            color=(0.85, 0.80, 0.90, 1),
        )
        close_btn.bind(on_release=do_close)
        btn_row.add_widget(close_btn)
        content.add_widget(btn_row)

        # ── Build popup ──
        popup = KivyPopup(
            title="Player Profile",
            content=content,
            size_hint=(0.52, 0.40),
            background_color=(0.08, 0.06, 0.16, 0.95),
            auto_dismiss=False,
        )

        def _populate_from_profile(payload):
            elo = payload.get("elo", 1500)
            tier_name, tier_color = EloSystem.get_tier(elo)
            display_name = payload.get("display_name", "Player")
            wins = payload.get("wins", 0)
            losses = payload.get("losses", 0)
            games = payload.get("games_played", 0)
            streak = payload.get("streak", "")

            self._ptier.text = f"[{tier_name}]"
            self._ptier.color = tier_color
            self._pelo.text = str(elo)
            self._pstats.text = (
                f"W/L: {wins}-{losses} ({wins / games * 100:.0f}%)" if games > 0
                else "No games played yet"
            )
            if streak:
                self._pstats.text += f"  •  Streak: {streak}"

            # Pre-fill name input with display name for editing
            name_input.text = display_name
            name_input.hint_text = "Enter new display name"

        def _fetch_profile():
            """Make a direct HTTP GET to /profile/{player_id}."""
            import ssl
            # Ensure we have a player_id (generate one if this is a first visit)
            if not self.player_id:
                self.player_id = uuid4().hex[:12]
            url = f"{self.server_url.rstrip('/')}/profile/{self.player_id}"

            data = None
            try:
                with urllib.request.urlopen(url, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except urllib.error.URLError:
                # Fallback: skip SSL verification (server cert may be expired)
                ctx = ssl._create_unverified_context()
                try:
                    with urllib.request.urlopen(url, timeout=10, context=ctx) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                except Exception:
                    pass
            except Exception:
                pass

            if data is None:
                err_msg = "Could not load profile (server unreachable)"
                Clock.schedule_once(lambda dt: setattr(
                    self._ptier, 'text', err_msg
                ), 0)
                return

            # Schedule population on the UI thread
            Clock.schedule_once(lambda dt: _populate_from_profile(data), 0)

        self._profile_popup = popup
        popup.open()

        # Fetch profile data in background (Kivy won't freeze since
        # urlopen is called from the main thread, but it's fast enough
        # for a simple GET that the brief blocking is acceptable)
        _fetch_profile()

    def _show_match_offer_modal(self, payload):
        """Show the server-backed accept/decline prompt on the lobby."""
        match_id = payload.get("match_id", "")
        if not match_id or self._match_offer_modal:
            return

        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.label import Label
        from kivy.uix.button import Button
        from kivy.uix.popup import Popup as KivyPopup

        self._match_offer_id = match_id
        self._match_offer_is_direct = payload.get("match_type") == "direct"
        is_direct = self._match_offer_is_direct
        self._match_offer_countdown = max(
            0, int(payload.get("expires_at", 0) - __import__("time").time())
        ) or (60 if is_direct else 15)
        content = BoxLayout(orientation="vertical", spacing=12, padding=16)

        if is_direct:
            opp_name = (
                payload.get("opponent_display_name", "") or ""
            ) or f"Player {str(payload.get('opponent_player_id', ''))[:6]}"
            if payload.get("direct_challenger_id") == self.player_id:
                text = f"Direct match sent to {opp_name}!\nAccept to start the game."
            else:
                text = f"{opp_name} has challenged you to a DIRECT MATCH!\nAccept to start the game."
            text += "\n[i](No ELO is affected.)[/i]"
        else:
            text = "A ranked match has been found!\nAccept to join."
        content.add_widget(Label(
            text=text,
            markup=True,
            font_size="18sp", halign="center",
        ))
        timer_label = Label(
            text=str(self._match_offer_countdown), font_size="28sp", bold=True,
        )
        content.add_widget(timer_label)
        buttons = BoxLayout(orientation="horizontal", spacing=12,
                            size_hint_y=None, height=48)

        def accept(_button):
            if self.net_client and self._match_offer_id:
                if is_direct and not self.selected_deck:
                    # A direct match needs a deck to be selected first. Decline
                    # so the challenger is freed immediately instead of the
                    # offer lingering until it expires.
                    offer_id = self._match_offer_id
                    self.status_label.text = "Select a deck first — the direct match was declined."
                    self._dismiss_match_offer_modal()
                    self.net_client.send_decline_match(offer_id)
                    self.open_deck_picker()
                    return
                if is_direct:
                    # The challenged player must supply their deck info so
                    # the server can build their seat once both accept.
                    deck_cards = self._extract_deck_cards(str(self.selected_deck["deck_id"]))
                    current_icon = ""
                    try:
                        from card_economy import load_player_progress
                        current_icon = load_player_progress().get("current_icon", "") or ""
                    except Exception:
                        pass
                    self.net_client.send_accept_match(
                        self._match_offer_id,
                        deck_id=str(self.selected_deck["deck_id"]),
                        deck_cards=deck_cards,
                        current_icon=current_icon,
                    )
                else:
                    self.net_client.send_accept_match(self._match_offer_id)
                timer_label.text = "Waiting for opponent..."
                accept_btn.disabled = True
                decline_btn.disabled = True
                if self._match_offer_timer_ev:
                    self._match_offer_timer_ev.cancel()
                    self._match_offer_timer_ev = None
                self.status_label.text = "Accepted. Waiting for opponent..."

        def decline(_button=None):
            offer_id = self._match_offer_id
            self._dismiss_match_offer_modal()
            if self.net_client and offer_id:
                self.net_client.send_decline_match(offer_id)
            self.status_label.text = "Declining match..."

        accept_btn = Button(text="Accept", background_color=(0.2, 0.6, 0.2, 1))
        decline_btn = Button(text="Deny", background_color=(0.7, 0.2, 0.2, 1))
        accept_btn.bind(on_release=accept)
        decline_btn.bind(on_release=decline)
        buttons.add_widget(accept_btn)
        buttons.add_widget(decline_btn)
        content.add_widget(buttons)

        self._match_offer_modal = KivyPopup(
            title="Match Found!", content=content, size_hint=(0.6, 0.45),
            auto_dismiss=False,
        )
        self._match_offer_modal.open()

        def tick(_dt):
            self._match_offer_countdown -= 1
            if self._match_offer_countdown <= 0:
                decline()
            elif not accept_btn.disabled:
                timer_label.text = str(self._match_offer_countdown)

        self._match_offer_timer_ev = Clock.schedule_interval(tick, 1)

    def _dismiss_match_offer_modal(self):
        if self._match_offer_timer_ev:
            self._match_offer_timer_ev.cancel()
            self._match_offer_timer_ev = None
        if self._match_offer_modal:
            self._match_offer_modal.dismiss()
            self._match_offer_modal = None
        self._match_offer_countdown = 0
        self._match_offer_id = ""
        self._match_offer_is_direct = False

    @staticmethod
    def _friendly_challenge_error(message: str) -> str:
        """Map relay /challenge error strings to friendly status text."""
        m = (message or "").lower()
        if "opponent_offline" in m:
            return "That player is offline right now. Ask them to open the Multiplayer screen, then try again."
        if "opponent_in_match" in m:
            return "That player is already in a match."
        if "opponent_in_queue" in m:
            return "That player is currently in matchmaking — try again once they're free."
        if "leave the ranked queue" in m:
            return "Leave the ranked queue before sending a direct challenge."
        if "challenge yourself" in m:
            return "You can't challenge yourself!"
        return message or "Direct match challenge failed."

    def go_to_deckbuilder(self, _instance):
        """Navigate to the deckbuilder in multiplayer mode, keeping the queue alive."""
        self._leaving_for_deckbuilder = True
        db = self.manager.get_screen("deckbuilder")
        db._source_screen = "multiplayer"
        db._return_to_screen = "multiplayer"
        # Switch to slow poll while in deckbuilder.
        if self._queue_poll_ev is not None:
            self._queue_poll_ev.cancel()
            self._queue_poll_ev = Clock.schedule_interval(self._poll_queue_messages, 0.5)
            self._slow_poll_active = True
        self.manager.current = "deckbuilder"

    def on_leave(self, *args):
        super().on_leave(*args)
        # If we are leaving for any destination other than the card game
        # or the deckbuilder, explicitly dequeue and tear down the net client.
        if not self._transitioning_to_game and not self._leaving_for_deckbuilder:
            self._leave_queue()

    def _fetch_active_players(self, _dt=None):
        """Fetch active-players count from the relay server (one-shot, lightweight)."""
        if self.net_client:
            self.net_client.request_active_players()
            return

        import json
        import ssl
        import urllib.request
        import urllib.error

        url = f"{self.server_url.rstrip('/')}/active_players"
        try:
            with urllib.request.urlopen(url, timeout=8) as resp:
                ap = json.loads(resp.read().decode("utf-8"))
                self._active_players_label.text = f"Active Players: {ap.get('count', 0)} (last {ap.get('window_seconds', 900) // 60}m)"
                self._ever_received_message = True
                self._update_server_status_display()
        except urllib.error.URLError:
            ctx = ssl._create_unverified_context()
            try:
                with urllib.request.urlopen(url, timeout=8, context=ctx) as resp:
                    ap = json.loads(resp.read().decode("utf-8"))
                    self._active_players_label.text = f"Active Players: {ap.get('count', 0)} (last {ap.get('window_seconds', 900) // 60}m)"
                    self._ever_received_message = True
                    self._update_server_status_display()
            except Exception:
                pass
        except Exception:
            pass

    def _poll_ladder_data(self, _dt=None):
        """Request ladder data from the server.

        If a net_client (active queue session) is available, uses it to
        fetch via the existing message queue.  Otherwise falls back to a
        direct HTTP GET — the /ladder endpoint is public and does not
        require enqueuing.
        """
        self._update_server_status_display()
        if self.net_client:
            self.net_client.request_ladder(top_n=20)
            return

        # No active queue session — fetch ladder directly via HTTP
        import json
        import ssl
        import urllib.request
        import urllib.error

        url = f"{self.server_url.rstrip('/')}/ladder?top_n=20"
        data = None
        try:
            with urllib.request.urlopen(url, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError:
            ctx = ssl._create_unverified_context()
            try:
                with urllib.request.urlopen(url, timeout=8, context=ctx) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except Exception:
                pass
        except Exception:
            pass

        if data is not None:
            self._ever_received_message = True
            self._update_server_status_display()

            self._ladder_data = data.get("ladder", [])
            Clock.schedule_once(lambda dt: self._refresh_ladder_display(), 0)

    def _refresh_ladder_display(self):
        """Rebuild the ladder scroll-box from cached _ladder_data."""
        self._ladder_layout.clear_widgets()

        if not self._ladder_data:
            self._ladder_layout.add_widget(
                Label(
                    text="No ladder data yet.",
                    size_hint_y=None,
                    height=28,
                    font_size="18sp",
                    color=(0.55, 0.55, 0.55, 1),
                    halign="center",
                )
            )
            return

        # Header row — "Rankings" replaces the old "Streak" column
        header = Label(
            text="[b]Rank   Name               ELO     W/L       Ladder   Rank[/b]",
            markup=True,
            size_hint_y=None,
            height=36,
            font_size="14sp",
            color=(0.10, 0.18, 0.50, 1),  # dark royal blue
            halign="left",
            valign="middle",
        )
        header.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        self._ladder_layout.add_widget(header)

        for i, entry in enumerate(self._ladder_data):
            rank = i + 1
            name = entry.get("display_name", "??")[:18]
            elo = entry.get("elo", 1500)
            wins = entry.get("wins", 0)
            losses = entry.get("losses", 0)
            streak = entry.get("streak", "")
            wl = f"{wins}-{losses}" if (wins + losses) > 0 else "-"
            s_text = f" ({streak})" if streak else ""

            row = Label(
                text=f"#{rank:<4} {name:<18} {elo:<6} {wl:<8}{s_text:<12}",
                size_hint_y=None,
                height=36,
                font_size="13sp",
                color=(0.10, 0.16, 0.43, 0.95),  # dark royal blue
                halign="left",
                valign="middle",
            )
            row.bind(size=lambda inst, val: setattr(inst, "text_size", val))
            self._ladder_layout.add_widget(row)

    @staticmethod
    def _is_name_appropriate(name: str) -> bool:
        """Check if a display name passes the client-side profanity filter.

        Returns True if the name is acceptable, False if it contains
        blocked language (case-insensitive, with basic leet-speak
        normalisation).

        Most words use raw substring matching so compounds like "CuntBalls"
        and "KidFucker" are caught.  Only "ass" and "ho" use word-boundary
        matching to avoid false positives like "class", "assassin", "show".
        """
        import re

        # Normalise: lowercase, and strip common leet substitutions so
        # "f*ck" and "fuck" both match.
        leet = name.lower().strip()
        leet = leet.replace("0", "o").replace("1", "i").replace("3", "e")
        leet = leet.replace("4", "a").replace("5", "s").replace("6", "g")
        leet = leet.replace("7", "t").replace("8", "b").replace("9", "g")
        leet = leet.replace("@", "a").replace("$", "s").replace("!", "i")
        leet = leet.replace("*", "").replace("_", "").replace("-", "")
        leet = leet.replace(".", "").replace(",", "")

        # Words that use WORD-BOUNDARY matching (\b) to avoid false
        # positives like "class" (contains "ass"), "show" (contains "ho"),
        # or "phoenix" (contains "hoe").
        _WORD_BOUNDARY_WORDS = ["ass", "ho", "hoe"]

        for word in _WORD_BOUNDARY_WORDS:
            pattern = r"\b" + re.escape(word) + r"\b"
            if re.search(pattern, leet):
                return False

        # Words that use raw SUBSTRING matching — catches compounds like
        # "CuntBalls", "KidFucker", "Shithead", etc.
        _SUBSTRING_WORDS = [
            # F-word family
            "fuck", "fucking", "fucker", "fucked", "fuk", "fcuk", "fukr",
            # S-word family
            "shit", "shitting", "sh1t", "shat", "bullshit",
            # A-word family
            "arse", "asshole",
            # B-word family
            "bitch", "bitching", "bitchy", "b1tch",
            # D-word family
            "dick", "dickhead", "d1ck",
            # C-word family
            "cock", "c0ck",
            "cunt", "cnt",
            "balls",
            # Misc
            "piss", "pissing",
            "bastard", "bastards",
            "slut", "slutty",
            "whore",
            # Racial/homophobic slurs
            "nigger", "nigga", "n1gger", "n1gga",
            "faggot", "fag",
            # Ableist slurs
            "retard", "r3tard",
            # Other
            "kys",  # "kill yourself"
            "nazi",
        ]

        for word in _SUBSTRING_WORDS:
            if word in leet:
                return False

        return True

    def _extract_deck_cards(self, deck_id: str) -> list:
        """Extract card numbers+quantities from local player_decks.xml.

        Returns a list of {"card_number": int, "quantity": int} dicts.
        """
        try:
            from lxml import etree
            for decks_data in [game_assets.read_player_decks_xml(), game_assets.default_decks_bytes()]:
                parsed = etree.fromstring(decks_data)
                deck_nodes = parsed.xpath(f"//deck[@player_id='1' and @deck_id='{deck_id}']")
                if deck_nodes:
                    cards = []
                    for iCard in deck_nodes[0].xpath('card'):
                        card_number = int(iCard.get('card_number', 0))
                        quantity = int(iCard.get('quantity', 1))
                        if card_number > 0:
                            cards.append({
                                "card_number": card_number,
                                "quantity": quantity,
                                "set_identifier": (iCard.get('set_identifier') or "SET1").upper(),
                            })
                    return cards
        except Exception as e:
            print(f"[MultiplayerScreen] Failed to extract deck cards: {e}")
        return []

    def _stop_queue_poll(self):
        if self._queue_poll_ev is not None:
            self._queue_poll_ev.cancel()
            self._queue_poll_ev = None
