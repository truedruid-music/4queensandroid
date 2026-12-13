"""Single Player menu screen."""
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.behaviors import ButtonBehavior
from card_economy import is_all_tutorials_complete
from game.ui.tutorial_content import REQUIRED_TUTORIAL_SECTION_IDS
from game_menu import SP_LOCKED_FOR_TESTING
from game.ui.menu_button import FramelessMenuButton, BackMenuButton
from game.ui.layouts.shared_layouts import MENU_LAYOUT, HEROINE_ICON_DISPLAY
from game.ui.layouts.single_player_menu_layout import SINGLE_PLAYER_MENU_LAYOUT
from unlockables_data import get_equipped_icon_path, get_equipped_logo_path, get_equipped_logo_id, LOGOS_BY_ID


class _ClickableImage(ButtonBehavior, Image):
    """An Image that responds to taps like a button."""
    pass


class SinglePlayerMenu(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        # Root is a FloatLayout so we can layer background, logo, and buttons.
        root = FloatLayout()

        # --- Background image (full screen) ---
        bg_cfg = SINGLE_PLAYER_MENU_LAYOUT["background"]
        background = Image(
            source=bg_cfg["source"],
            pos_hint=bg_cfg["pos_hint"],
            size_hint=bg_cfg["size_hint"],
            allow_stretch=bg_cfg["allow_stretch"],
            keep_ratio=bg_cfg["keep_ratio"],
        )
        root.add_widget(background)

        # --- Title logo (centered near top) — source refreshed in on_enter ---
        logo_cfg = SINGLE_PLAYER_MENU_LAYOUT["title_logo"]
        title_logo = Image(
            source=logo_cfg["source"],
            pos_hint=logo_cfg["pos_hint"],
            size_hint=logo_cfg["size_hint"],
            allow_stretch=logo_cfg["allow_stretch"],
            keep_ratio=logo_cfg["keep_ratio"],
        )
        root.add_widget(title_logo)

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

        # --- Lower portion: button column ---
        area_cfg = SINGLE_PLAYER_MENU_LAYOUT["button_area"]
        compact_cfg = MENU_LAYOUT["button_compact"]

        button_area = BoxLayout(
            orientation='vertical',
            pos_hint=area_cfg["pos_hint"],
            size_hint=area_cfg["size_hint"],
            padding=area_cfg["padding"],
            spacing=area_cfg["spacing"],
        )

        find_opponent_btn = FramelessMenuButton(
            text='Find Opponent',
            font_size=compact_cfg["font_size"],
        )
        find_opponent_btn.bind(on_release=self.go_to_find_opponent)

        tournament_btn = FramelessMenuButton(
            text='Tournament',
            font_size=compact_cfg["font_size"],
        )
        tournament_btn.bind(on_release=self.go_to_tournament)

        deckbuilder_btn = FramelessMenuButton(
            text='Deckbuilder',
            font_size=compact_cfg["font_size"],
        )
        deckbuilder_btn.bind(on_release=self.go_to_deckbuilder)

        store_btn = FramelessMenuButton(
            text='Store',
            font_size=compact_cfg["font_size"],
        )
        store_btn.bind(on_release=self.go_to_store)

        inventory_btn = FramelessMenuButton(
            text='Inventory',
            font_size=compact_cfg["font_size"],
        )
        inventory_btn.bind(on_release=self.go_to_inventory)

        # -- Replaced "Quests" with "Progress & Unlockables" --
        progress_btn = FramelessMenuButton(
            text='Progress & Unlockables',
            font_size=compact_cfg["font_size"],
        )
        progress_btn.bind(on_release=self.go_to_progress)

        # -- Trivia button --
        trivia_btn = FramelessMenuButton(
            text='Trivia',
            font_size=compact_cfg["font_size"],
        )
        trivia_btn.bind(on_release=self.go_to_trivia)

        ai_sim_btn = FramelessMenuButton(
            text='AI Simulator',
            font_size=compact_cfg["font_size"],
        )
        ai_sim_btn.bind(on_release=self.go_to_ai_sim)

        review_tutorials_btn = FramelessMenuButton(
            text='Review Tutorials',
            font_size=compact_cfg["font_size"],
        )
        review_tutorials_btn.bind(on_release=self.go_to_tutorials)


        back_btn = BackMenuButton(text='Back')
        back_btn.bind(on_release=self.go_to_main_menu)

        button_area.add_widget(find_opponent_btn)
        button_area.add_widget(tournament_btn)
        button_area.add_widget(deckbuilder_btn)
        button_area.add_widget(store_btn)
        button_area.add_widget(inventory_btn)
        button_area.add_widget(progress_btn)
        button_area.add_widget(trivia_btn)
        button_area.add_widget(ai_sim_btn)
        button_area.add_widget(review_tutorials_btn)
        button_area.add_widget(back_btn)

        root.add_widget(button_area)
        self.add_widget(root)

        # Store references for dynamic updates
        self._heroine_icon = heroine_icon
        self._title_logo = title_logo
        self._base_logo_size_hint = logo_cfg["size_hint"]

    # ── Lifecycle ──
    def on_enter(self, *args):
        # Beta-test lock: never allow landing on the SP hub in locked builds.
        # (Redirect on on_enter — NOT on_pre_enter, which risks transition loops.)
        if SP_LOCKED_FOR_TESTING:
            print("[SinglePlayerMenu] Single Player is locked in this build (SP_LOCKED_FOR_TESTING=True).")
            self.manager.current = "menu"
            return
        self._refresh_icon()
        self._refresh_logo()


    def _refresh_logo(self):
        """Load the equipped logo from settings.ini and update the display."""
        if hasattr(self, "_title_logo"):
            logo_id = get_equipped_logo_id()
            logo_data = LOGOS_BY_ID.get(logo_id, {})
            scale = logo_data.get("size_scale", 1.0)
            base = self._base_logo_size_hint
            self._title_logo.size_hint = (base[0] * scale, base[1] * scale)
            self._title_logo.source = get_equipped_logo_path()

    def _refresh_icon(self):
        """Load the equipped icon from PlayerProgress.xml and update the display."""
        if hasattr(self, "_heroine_icon"):
            icon_path = get_equipped_icon_path()
            self._heroine_icon.source = icon_path
            self._heroine_icon.opacity = 1 if icon_path else 0
            self._heroine_icon.disabled = not bool(icon_path)

    def _on_icon_click(self, instance):
        self.manager.current = "progress_unlockables"

    def _ensure_unlocked_or_redirect(self) -> bool:
        if is_all_tutorials_complete(REQUIRED_TUTORIAL_SECTION_IDS):
            return True
        tutorial_screen = self.manager.get_screen('tutorial_gate')
        tutorial_screen.review_mode = False
        self.manager.current = 'tutorial_gate'
        return False

    def on_pre_enter(self, *args):
        # Each button handler individually calls _ensure_unlocked_or_redirect.
        # Do NOT redirect here — doing so during on_pre_enter can cause
        # ScreenManager transition loops where completing the tutorial gate
        # immediately bounces back, resetting to step 1.
        pass
    
    def go_to_find_opponent(self, instance):
        if not self._ensure_unlocked_or_redirect():
            return
        self.manager.current = 'world_preview'

    def go_to_tournament(self, instance):
        if not self._ensure_unlocked_or_redirect():
            return
        self.manager.current = 'tournament'
    
    def go_to_deckbuilder(self, instance):
        """Navigate to the deckbuilder in single-player mode."""
        db = self.manager.get_screen('deckbuilder')
        if db:
            db._source_screen = 'single_player_menu'
            db._return_to_screen = 'single_player_menu'
        self.manager.current = 'deckbuilder'
    
    def go_to_store(self, instance):
        if not self._ensure_unlocked_or_redirect():
            return
        self.manager.current = 'store'

    def go_to_inventory(self, instance):
        if not self._ensure_unlocked_or_redirect():
            return
        self.manager.current = 'inventory'
    
    def go_to_progress(self, instance):
        if not self._ensure_unlocked_or_redirect():
            return
        self.manager.current = 'progress_unlockables'

    def go_to_trivia(self, instance):
        self.manager.current = 'trivia_hub'

    def go_to_ai_sim(self, instance):
        self.manager.current = 'ai_sim'

    def go_to_tutorials(self, instance):
        tutorial_screen = self.manager.get_screen('tutorial_gate')
        tutorial_screen.review_mode = True
        self.manager.current = 'tutorial_gate'
    
    def go_to_main_menu(self, instance):
        self.manager.current = 'menu'

