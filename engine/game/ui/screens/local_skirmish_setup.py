"""Local Skirmish setup screen - choose player and opponent decks before starting."""
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.graphics import Color, Rectangle
from game.ui.asset_preloader import get_decks
from game.ui.layout_config import UI_FONTS
from game.ui.layouts.local_skirmish_setup_layout import LOCAL_SKIRMISH_SETUP_LAYOUT


class LocalSkirmishSetupScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._player_deck = None
        self._opponent_deck = None
        self._player_scroll = None
        self._opponent_scroll = None
        self._selected_player_btn = None  # Track selected player deck button
        self._selected_opponent_btn = None  # Track selected opponent deck button
        self._build_ui()

    def _build_ui(self):
        cfg = LOCAL_SKIRMISH_SETUP_LAYOUT

        root = BoxLayout(
            orientation='vertical',
            padding=cfg["root"]["padding"],
            spacing=cfg["root"]["spacing"]
        )

        # Background using config bg_rgba (violent purple)
        with root.canvas.before:
            Color(*cfg["root"]["bg_rgba"])
            Rectangle(size=root.size, pos=root.pos)
        root.bind(size=self._update_bg, pos=self._update_bg)

        # Header using config
        header_cfg = cfg["header"]
        header = Label(
            text=header_cfg["text"],
            size_hint_y=header_cfg["size_hint_y"],
            font_name=header_cfg["font_name"],
            font_size=header_cfg["font_size"],
            bold=header_cfg["bold"],
            color=header_cfg["color"],
            halign='center',
            valign='middle',
        )
        root.add_widget(header)

        # Title using config
        title_cfg = cfg["title"]
        title = Label(
            text=title_cfg.get("text", "Local Skirmish Setup"),
            size_hint_y=title_cfg["size_hint_y"],
            font_name=title_cfg["font_name"],
            font_size=title_cfg["font_size"],
            bold=title_cfg["bold"],
            color=title_cfg["color"],
        )
        root.add_widget(title)

        # Two-column deck selector using config
        panels_cfg = cfg["deck_panels"]
        columns = BoxLayout(orientation='horizontal', spacing=panels_cfg["spacing"])

        # --- Player deck panel ---
        self._player_selection_label = self._make_deck_panel(
            columns, cfg, "Your Deck", is_player=True
        )

        # --- Opponent deck panel ---
        self._opponent_selection_label = self._make_deck_panel(
            columns, cfg, "Opponent Deck", is_player=False
        )

        root.add_widget(columns)

        # Bottom buttons using config
        bottom_cfg = cfg["bottom_buttons"]
        bottom = BoxLayout(
            orientation='horizontal',
            size_hint_y=bottom_cfg["size_hint_y"],
            spacing=bottom_cfg["spacing"]
        )

        self._play_button = Button(
            text='Play!',
            disabled=True,
            font_name=cfg["play_button"]["font_name"],
            font_size=cfg["play_button"]["font_size"],
        )
        self._play_button.bind(on_release=self._start_game)
        bottom.add_widget(self._play_button)

        # Apply initial disabled state styling
        self._update_play_button_state()

        create_deck_btn = Button(
            text='Create New Deck',
            font_name=cfg["back_button"]["font_name"],
            font_size=cfg["back_button"]["font_size"],
            background_color=cfg["back_button"]["bg_color"],
            color=cfg["back_button"]["text_color"],
        )
        create_deck_btn.bind(on_release=self._go_to_deckbuilder)
        bottom.add_widget(create_deck_btn)

        # New Deck Wizard button — additive entry point (spec D25). This screen
        # routes to the MP deckbuilder, so the MP-only gate holds.
        wizard_btn = Button(
            text='New Deck Wizard',
            font_name=cfg["back_button"]["font_name"],
            font_size=cfg["back_button"]["font_size"],
            background_color=cfg["back_button"]["bg_color"],
            color=cfg["back_button"]["text_color"],
        )
        wizard_btn.bind(on_release=self._go_to_deckbuilder_wizard)
        bottom.add_widget(wizard_btn)

        back_btn = Button(
            text='Back',
            font_name=cfg["back_button"]["font_name"],
            font_size=cfg["back_button"]["font_size"],
            background_color=cfg["back_button"]["bg_color"],
            color=cfg["back_button"]["text_color"],
        )
        back_btn.bind(on_release=lambda *_: setattr(self.manager, 'current', 'menu'))
        bottom.add_widget(back_btn)

        root.add_widget(bottom)
        self.add_widget(root)

    def _make_deck_panel(self, columns, cfg, header_text, is_player):
        """Create a deck selection panel (player or opponent)."""
        panel_cfg = cfg["deck_panel"]
        panel = BoxLayout(
            orientation='vertical',
            spacing=panel_cfg["spacing"],
            padding=panel_cfg["padding"],
        )

        # Header
        header_cfg = cfg["deck_panel_header"]
        header = Label(
            text=header_text,
            size_hint_y=header_cfg["size_hint_y"],
            font_name=header_cfg["font_name"],
            font_size=header_cfg["font_size"],
            bold=header_cfg["bold"],
            color=header_cfg["color"],
        )
        panel.add_widget(header)

        # Selection label
        label_cfg = cfg["deck_selection_label"]
        selection_label = Label(
            text='None selected',
            size_hint_y=label_cfg["size_hint_y"],
            font_name=label_cfg["font_name"],
            font_size=label_cfg["font_size"],
            color=cfg["unselected_label_color"],
        )
        panel.add_widget(selection_label)

        # Scroll view with deck grid
        scroll = self._make_deck_scroll(is_player)
        panel.add_widget(scroll)

        if is_player:
            self._player_scroll = scroll
        else:
            self._opponent_scroll = scroll

        columns.add_widget(panel)
        return selection_label

    def _update_bg(self, instance, value):
        """Update background rectangle to fill the root."""
        instance.canvas.before.clear()
        with instance.canvas.before:
            Color(*LOCAL_SKIRMISH_SETUP_LAYOUT["root"]["bg_rgba"])
            Rectangle(size=instance.size, pos=instance.pos)

    def _make_deck_grid(self, is_player):
        """Create just the deck grid (no scroll wrapper)."""
        cfg = LOCAL_SKIRMISH_SETUP_LAYOUT
        grid_cfg = cfg["deck_grid"]
        btn_cfg = cfg["deck_button"]

        grid = GridLayout(cols=grid_cfg["cols"], spacing=grid_cfg["spacing"], size_hint_y=None)
        grid.bind(minimum_height=grid.setter('height'))
        grouped = get_decks()

        # Player-Created Decks section header
        header = Label(
            text='Player-Created Decks',
            size_hint_y=None,
            height=grid_cfg["section_header_height"],
            font_name=btn_cfg["font_name"],
            font_size=btn_cfg["font_size"],
            bold=True,
            color=btn_cfg["text_color"],
        )
        grid.add_widget(header)

        if grouped['player']:
            for deck in grouped['player']:
                btn = Button(
                    text=f"{deck['deck_name']}  (ID: {deck['deck_id']})",
                    size_hint_y=None,
                    height=grid_cfg["deck_button_height"],
                    font_name=btn_cfg["font_name"],
                    font_size=btn_cfg["font_size"],
                    background_color=btn_cfg["bg_color"],
                    color=btn_cfg["text_color"],
                )
                btn.bind(on_release=lambda inst, d=deck, p=is_player, b=btn: self._select_deck(d, p, b))
                grid.add_widget(btn)
        else:
            grid.add_widget(Label(
                text='(none yet)',
                size_hint_y=None,
                height=28,
                font_name=btn_cfg["font_name"],
                font_size=btn_cfg["font_size"],
                color=btn_cfg["text_color"],
            ))

        # Default Decks section header
        default_header = Label(
            text='Default Decks',
            size_hint_y=None,
            height=grid_cfg["section_header_height"],
            font_name=btn_cfg["font_name"],
            font_size=btn_cfg["font_size"],
            bold=True,
            color=btn_cfg["text_color"],
        )
        grid.add_widget(default_header)

        for deck in grouped['default']:
            btn = Button(
                text=f"{deck['deck_name']}  (ID: {deck['deck_id']})",
                size_hint_y=None,
                height=grid_cfg["deck_button_height"],
                font_name=btn_cfg["font_name"],
                font_size=btn_cfg["font_size"],
                background_color=btn_cfg["bg_color"],
                color=btn_cfg["text_color"],
            )
            btn.bind(on_release=lambda inst, d=deck, p=is_player, b=btn: self._select_deck(d, p, b))
            grid.add_widget(btn)

        # For the opponent panel, also show AI-specific default decks (player_id="2")
        if not is_player:
            from load_player_decks import load_ai_default_decks
            ai_decks = load_ai_default_decks()
            if ai_decks:
                ai_header = Label(
                    text='AI Decks',
                    size_hint_y=None,
                    height=grid_cfg["section_header_height"],
                    font_name=btn_cfg["font_name"],
                    font_size=btn_cfg["font_size"],
                    bold=True,
                    color=btn_cfg["text_color"],
                )
                grid.add_widget(ai_header)
                for deck in ai_decks:
                    btn = Button(
                        text=f"{deck['deck_name']}  (ID: {deck['deck_id']})",
                        size_hint_y=None,
                        height=grid_cfg["deck_button_height"],
                        font_name=btn_cfg["font_name"],
                        font_size=btn_cfg["font_size"],
                        background_color=btn_cfg["bg_color"],
                        color=btn_cfg["text_color"],
                    )
                    btn.bind(on_release=lambda inst, d=deck, p=is_player, b=btn: self._select_deck(d, p, b))
                    grid.add_widget(btn)

        return grid

    def _make_deck_scroll(self, is_player):
        """Create a scroll view with deck grid inside."""
        scroll_cfg = LOCAL_SKIRMISH_SETUP_LAYOUT["deck_scroll_view"]
        grid = self._make_deck_grid(is_player)
        scroll = ScrollView(
            size_hint=(1, 1),
            bar_width=scroll_cfg["bar_width"],
            scroll_type=scroll_cfg["scroll_type"],
            do_scroll_x=scroll_cfg["do_scroll_x"],
            do_scroll_y=scroll_cfg["do_scroll_y"],
        )
        scroll.add_widget(grid)
        return scroll

    def _select_deck(self, deck, is_player, btn=None):
        cfg = LOCAL_SKIRMISH_SETUP_LAYOUT
        btn_cfg = cfg["deck_button"]
        
        # Reset previously selected button (if any) back to default color
        if is_player and self._selected_player_btn:
            self._selected_player_btn.background_color = btn_cfg["bg_color"]
        elif not is_player and self._selected_opponent_btn:
            self._selected_opponent_btn.background_color = btn_cfg["bg_color"]
        
        # Apply green selected color to the clicked button
        if btn:
            btn.background_color = btn_cfg["selected_bg_color"]
            if is_player:
                self._selected_player_btn = btn
            else:
                self._selected_opponent_btn = btn
        
        if is_player:
            self._player_deck = deck
            self._player_selection_label.text = deck['deck_name']
            self._player_selection_label.color = cfg["selected_label_color"]
        else:
            self._opponent_deck = deck
            self._opponent_selection_label.text = deck['deck_name']
            self._opponent_selection_label.color = cfg["selected_label_color"]
        self._play_button.disabled = not (self._player_deck and self._opponent_deck)
        self._update_play_button_state()

    def on_enter(self, *args):
        """Refresh deck list when entering the screen."""
        super().on_enter(*args)
        cfg = LOCAL_SKIRMISH_SETUP_LAYOUT

        # Reset selected decks
        self._player_deck = None
        self._opponent_deck = None
        self._selected_player_btn = None
        self._selected_opponent_btn = None
        self._player_selection_label.text = 'None selected'
        self._player_selection_label.color = cfg["unselected_label_color"]
        self._opponent_selection_label.text = 'None selected'
        self._opponent_selection_label.color = cfg["unselected_label_color"]
        self._play_button.disabled = True
        self._update_play_button_state()

        # Refresh both scroll views with fresh deck lists
        self._refresh_scroll(self._player_scroll, is_player=True)
        self._refresh_scroll(self._opponent_scroll, is_player=False)

    def _update_play_button_state(self):
        """Update play button appearance based on whether decks are selected."""
        cfg = LOCAL_SKIRMISH_SETUP_LAYOUT
        if self._play_button.disabled:
            self._play_button.background_color = cfg["play_button"]["disabled_bg_color"]
            self._play_button.color = cfg["play_button"]["disabled_text_color"]
        else:
            self._play_button.background_color = cfg["play_button"]["enabled_bg_color"]
            self._play_button.color = cfg["play_button"]["enabled_text_color"]
    
    def _refresh_scroll(self, scroll_view, is_player):
        """Replace the content of a scroll view with fresh deck list."""
        if scroll_view is None:
            return
        
        # Clear existing content
        scroll_view.clear_widgets()
        
        # Create new grid with fresh decks (directly, not via _make_deck_scroll)
        new_grid = self._make_deck_grid(is_player)
        scroll_view.add_widget(new_grid)
        
    def _go_to_deckbuilder(self, instance):
        """Navigate to the MP deckbuilder (full card pool)."""
        db = self.manager.get_screen('deckbuilder')
        if db and hasattr(db, '_source_screen'):
            db._source_screen = 'multiplayer'
            db._return_to_screen = 'local_skirmish_setup'
        self.manager.current = 'deckbuilder'

    def _go_to_deckbuilder_wizard(self, instance):
        """Open the MP deckbuilder with the New Deck Wizard already up."""
        db = self.manager.get_screen('deckbuilder')
        # Set the flag before navigating: on_enter fires on the switch.
        db._open_wizard_on_enter = True
        self._go_to_deckbuilder(instance)

    def _start_game(self, instance):
        cardgame = self.manager.get_screen('cardgame')
        cardgame.selected_deck = self._player_deck
        cardgame.opponent_deck_id = self._opponent_deck['deck_id']
        cardgame.game_mode = 'ai'
        cardgame.game_context.game_mode = 'ai'
        cardgame._tournament_mode = False  # local skirmish is not a tournament
        self.manager.current = 'cardgame'
