"""
ProgressUnlockablesScreen — hub screen for progression & unlockables.

Links to: Card Collection, Quests, Logos, Icons, Messages, Cardbacks.
"""
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.behaviors import ButtonBehavior
from card_economy import is_all_tutorials_complete
from game.ui.tutorial_content import REQUIRED_TUTORIAL_SECTION_IDS
from game_menu import SP_LOCKED_FOR_TESTING
from game.ui.menu_button import FramelessMenuButton, BackMenuButton
from game.ui.layouts.progress_unlockables_layout import PROGRESS_UNLOCKABLES_LAYOUT
from game.ui.layouts.shared_layouts import HEROINE_ICON_DISPLAY
from unlockables_data import get_equipped_icon_path, get_equipped_logo_path, get_equipped_logo_id, LOGOS_BY_ID


class _ClickableImage(ButtonBehavior, Image):
    """An Image that responds to taps like a button."""
    pass


class ProgressUnlockablesScreen(Screen):
    """Hub screen for progress tracking and unlockable cosmetics."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        root = FloatLayout()

        # --- Background ---
        bg_cfg = PROGRESS_UNLOCKABLES_LAYOUT["background"]
        background = Image(
            source=bg_cfg["source"],
            pos_hint=bg_cfg["pos_hint"],
            size_hint=bg_cfg["size_hint"],
            allow_stretch=bg_cfg["allow_stretch"],
            keep_ratio=bg_cfg["keep_ratio"],
        )
        root.add_widget(background)

        # --- Title logo — source refreshed in on_enter ---
        logo_cfg = PROGRESS_UNLOCKABLES_LAYOUT["title_logo"]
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

        # --- Button column ---
        area_cfg = PROGRESS_UNLOCKABLES_LAYOUT["button_area"]

        button_area = BoxLayout(
            orientation="vertical",
            pos_hint=area_cfg["pos_hint"],
            size_hint=area_cfg["size_hint"],
            spacing=area_cfg["spacing"],
        )

        buttons_data = [
            ("Card Collection", self.go_to_card_collection),
            ("Quests", self.go_to_quests),
            ("Logos", self.go_to_logos),
            ("Icons", self.go_to_icons),
            ("Messages", self.go_to_messages),
            ("Cardbacks", self.go_to_cardbacks),
            ("Click Effects", self.go_to_click_effects),
            ("Background Music", self.go_to_music),
            ("Holographic Cards", self.go_to_holo_maker),
        ]

        for text, callback in buttons_data:
            btn = FramelessMenuButton(text=text)
            btn.bind(on_release=callback)
            button_area.add_widget(btn)

        back_btn = BackMenuButton(text="Back")
        back_btn.bind(on_release=self.go_to_single_player_menu)
        button_area.add_widget(back_btn)

        root.add_widget(button_area)
        self.add_widget(root)

        # Store references for dynamic updates
        self._heroine_icon = heroine_icon
        self._title_logo = title_logo
        self._base_logo_size_hint = logo_cfg["size_hint"]

    def _ensure_unlocked_or_redirect(self) -> bool:
        if is_all_tutorials_complete(REQUIRED_TUTORIAL_SECTION_IDS):
            return True
        tutorial_screen = self.manager.get_screen("tutorial_gate")
        tutorial_screen.review_mode = False
        self.manager.current = "tutorial_gate"
        return False

    def on_pre_enter(self, *args):
        self._ensure_unlocked_or_redirect()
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
        pass  # Already on Progress & Unlockables, do nothing

    def go_to_card_collection(self, instance):
        if not self._ensure_unlocked_or_redirect():
            return
        self.manager.current = "card_collection"

    def go_to_quests(self, instance):
        if not self._ensure_unlocked_or_redirect():
            return
        # Beta-test lock: Quests are single-player content, so route back to
        # the Main Menu when Single Player is locked in this build.
        if SP_LOCKED_FOR_TESTING:
            self.manager.current = "menu"
            return
        self.manager.current = "quests"

    def go_to_logos(self, instance):
        if not self._ensure_unlocked_or_redirect():
            return
        self.manager.current = "logos"

    def go_to_icons(self, instance):
        if not self._ensure_unlocked_or_redirect():
            return
        self.manager.current = "icons"

    def go_to_messages(self, instance):
        if not self._ensure_unlocked_or_redirect():
            return
        self.manager.current = "messages"

    def go_to_cardbacks(self, instance):
        if not self._ensure_unlocked_or_redirect():
            return
        self.manager.current = "cardbacks"

    def go_to_music(self, instance):
        if not self._ensure_unlocked_or_redirect():
            return
        self.manager.current = "music"

    def go_to_holo_maker(self, instance):
        if not self._ensure_unlocked_or_redirect():
            return
        self.manager.current = "holo_maker"

    def go_to_click_effects(self, instance):
        if not self._ensure_unlocked_or_redirect():
            return
        self.manager.current = "click_effects"

    def go_to_single_player_menu(self, instance):
        # Beta-test lock: when Single Player is locked, the unlockables hub
        # (reached from the Main Menu icon / quests panel) must return to the
        # Main Menu instead of the SP hub.
        if SP_LOCKED_FOR_TESTING:
            self.manager.current = "menu"
            return
        self.manager.current = "single_player_menu"
