from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.scrollview import ScrollView
from kivy.uix.screenmanager import Screen
from kivy.app import App
from kivy.uix.popup import Popup
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from datetime import datetime
from kivy.uix.floatlayout import FloatLayout
from kivy.clock import Clock
from kivy.core.window import Window
import game_assets
from game.ui.asset_preloader import get_decks
from card_economy import (
    is_all_tutorials_complete,
    load_player_progress,
    save_player_progress,
    refresh_daily_quests_if_needed,
    get_today_daily_quests,
    BASE_QUESTS,
    claim_quest_reward,
    get_active_repeatable_quests,
    claim_repeatable_quest,
    is_secrets_unlocked,
)
from game.ui.tutorial_content import REQUIRED_TUTORIAL_SECTION_IDS
from kivy.uix.image import Image
from kivy.uix.behaviors import ButtonBehavior
from game.ui.menu_button import FramelessMenuButton
from game.ui.layouts.shared_layouts import MENU_LAYOUT, HEROINE_ICON_DISPLAY
from game.ui.layouts.main_menu_layout import MAIN_MENU_LAYOUT
from unlockables_data import get_equipped_icon_path, get_equipped_logo_path, get_equipped_logo_id, LOGOS_BY_ID

# ------------------------------------------------------------------
# BETA-TEST LOCK
# ------------------------------------------------------------------
# When True, Single Player is disabled on the Main Menu (button grayed out
# and non-interactive). Set to True only when shipping a temporary build to
# beta testers that should be restricted to Multiplayer + Local Skirmish.
SP_LOCKED_FOR_TESTING = False


# Friendly names for quest reward display (gift/key items)
_REWARD_DISPLAY_NAMES = {
    "golden_key": "Golden Key",
    "silver_key": "Silver Key",
    "mixer_bundle_ticket": "Mixer Tix",
    "gift_flowers_c": "Flowers",
    "gift_skullring_c": "Skull Ring",
    "gift_textbook_c": "Textbook",
    "gift_campinggear_c": "Camp Gear",
    "gift_coffeemug_c": "Coffee Mug",
}


class _ClickableImage(ButtonBehavior, Image):
    """An Image that responds to taps like a button."""
    pass

class GameModeSelectionPopup(Popup):
    def __init__(self, on_game_mode_selected, decks, **kwargs):
        super().__init__(**kwargs)
        self.on_game_mode_selected = on_game_mode_selected
        self.decks = decks
        self.title = "Select Game Mode"
        self.size_hint = (0.8, 0.6)
        
        layout = BoxLayout(orientation='vertical', padding=10, spacing=10)
        
        # Game mode buttons
        mode_layout = BoxLayout(orientation='vertical', spacing=10)
        mode_label = Label(text="Choose Game Mode:", font_size=24, size_hint_y=0.2)
        mode_layout.add_widget(mode_label)
        
        human_button = Button(text='Play vs Human', font_size=20, size_hint_y=0.3)
        human_button.bind(on_release=lambda x: self.select_mode("human"))
        
        ai_button = Button(text='Play vs AI', font_size=20, size_hint_y=0.3)
        ai_button.bind(on_release=lambda x: self.select_mode("ai"))
        
        mode_layout.add_widget(human_button)
        mode_layout.add_widget(ai_button)
        layout.add_widget(mode_layout)
        
        # Deck selection will be handled after mode selection
        self.selected_mode = None
        
        self.add_widget(layout)
    
    def select_mode(self, mode):
        self.selected_mode = mode
        self.dismiss()
        # Now open deck selection
        deck_popup = DeckSelectionPopup(self.decks, self.on_deck_selected)
        deck_popup.open()
    
    def on_deck_selected(self, selected_deck):
        if self.selected_mode:
            self.on_game_mode_selected(self.selected_mode, selected_deck)

class DeckSelectionPopup(Popup):
    def __init__(self, decks, on_deck_selected, **kwargs):
        """
        Modal popup for deck selection.

        :param decks: List of decks to display.
        :param on_deck_selected: Callback for when a deck is selected.
        """
        super().__init__(**kwargs)
        grouped = get_decks()
        self.decks = grouped["player"] + grouped["default"]
        self.on_deck_selected = on_deck_selected
        self.title = "Select Your Deck"
        self.size_hint = (0.8, 0.8)

        # Layout for displaying deck options
        layout = GridLayout(cols=1, padding=10, spacing=10, size_hint=(1, None))
        layout.bind(minimum_height=layout.setter('height'))
        rows = 0

        def add_section_header(text):
            header = Label(text=text, size_hint_y=None, height=36, bold=True)
            layout.add_widget(header)

        add_section_header("Player-Created Decks")
        rows += 1
        if grouped["player"]:
            for deck in grouped["player"]:
                btn = Button(
                    text=f"{deck['deck_name']} (ID: {deck['deck_id']})",
                    size_hint_y=None,
                    height=50
                )
                btn.bind(on_press=lambda instance, d=deck: self.select_deck(d))
                layout.add_widget(btn)
                rows += 1
        else:
            layout.add_widget(Label(text="(none yet)", size_hint_y=None, height=30))
            rows += 1

        add_section_header("Default Decks")
        rows += 1
        for deck in grouped["default"]:
            btn = Button(
                text=f"{deck['deck_name']} (ID: {deck['deck_id']})",
                size_hint_y=None,
                height=50
            )
            btn.bind(on_press=lambda instance, d=deck: self.select_deck(d))
            layout.add_widget(btn)
            rows += 1

        layout.height = max(1, rows) * 50

        # Scrollable area
        scroll = ScrollView(size_hint=(1, 1))
        scroll.add_widget(layout)

        # Final popup content
        popup_layout = GridLayout(cols=1)
        popup_layout.add_widget(scroll)
        self.content = popup_layout

    def select_deck(self, selected_deck):
        """
        Handle deck selection, pass it to the callback, and dismiss the popup.
        """
        self.on_deck_selected(selected_deck)
        self.dismiss()

class GameMenu(Screen):
    def __init__(self, **kwargs):
        super(GameMenu, self).__init__(**kwargs)

        # Root is a FloatLayout so we can layer background, logo, and buttons.
        root = FloatLayout()

        # --- Background image (upper portion) ---
        bg_cfg = MAIN_MENU_LAYOUT["background"]
        background = Image(
            source=bg_cfg["source"],
            pos_hint=bg_cfg["pos_hint"],
            size_hint=bg_cfg["size_hint"],
            allow_stretch=bg_cfg["allow_stretch"],
            keep_ratio=bg_cfg["keep_ratio"],
        )
        root.add_widget(background)

        # --- Title logo (centered near top) — source refreshed in on_enter ---
        logo_cfg = MAIN_MENU_LAYOUT["title_logo"]
        title_logo = Image(
            source=logo_cfg["source"],
            pos_hint=logo_cfg["pos_hint"],
            size_hint=logo_cfg["size_hint"],
            allow_stretch=logo_cfg["allow_stretch"],
            keep_ratio=logo_cfg["keep_ratio"],
        )
        root.add_widget(title_logo)

        # --- Sages brand logo (small, bottom-right corner) ---
        sages_cfg = MAIN_MENU_LAYOUT.get("sages_logo")
        if sages_cfg:
            sages_logo = Image(
                source=sages_cfg["source"],
                pos_hint=sages_cfg["pos_hint"],
                size_hint=sages_cfg["size_hint"],
                allow_stretch=sages_cfg["allow_stretch"],
                keep_ratio=sages_cfg["keep_ratio"],
            )
            root.add_widget(sages_logo)

        # --- Optional heroine icon (top-right corner) ---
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

        # --- Lower 60 %: button column ---
        area_cfg = MENU_LAYOUT["button_area"]
        btn_cfg = MENU_LAYOUT["button"]

        button_area = BoxLayout(
            orientation='vertical',
            pos_hint=area_cfg["pos_hint"],
            size_hint=area_cfg["size_hint"],
            padding=area_cfg["padding"],
            spacing=area_cfg["spacing"],
        )

        # Navigation buttons — frameless, number-font
        single_player_button = FramelessMenuButton(text='Single Player')
        if SP_LOCKED_FOR_TESTING:
            # Beta-test build: gray out and disable Single Player.
            single_player_button.disabled = True
            _locked_gray = [0.45, 0.43, 0.40, 0.55]
            single_player_button.text_color = _locked_gray
            single_player_button.hover_color = _locked_gray
            single_player_button.press_color = _locked_gray
            single_player_button.color = list(_locked_gray)
        else:
            single_player_button.bind(on_release=self.go_to_single_player)

        multiplayer_button = FramelessMenuButton(text='Multiplayer')
        multiplayer_button.bind(on_release=self.go_to_multiplayer)

        build_button = FramelessMenuButton(text='MP Deckbuilder')
        build_button.bind(on_release=self.go_to_deckbuilder)

        local_skirmish_button = FramelessMenuButton(text='Local Skirmish')
        local_skirmish_button.bind(on_release=self.go_to_local_skirmish)

        ai_sim_button = FramelessMenuButton(text='AI Simulator')
        ai_sim_button.bind(on_release=self.go_to_ai_sim)

        settings_button = FramelessMenuButton(text='Settings')
        settings_button.bind(on_release=self.go_to_settings)

        self._secrets_button = FramelessMenuButton(text='Secrets')
        self._secrets_button.bind(on_release=self.go_to_secrets)
        self._secrets_button.opacity = 0
        self._secrets_button.disabled = True

        exit_button = FramelessMenuButton(text='Exit')
        exit_button.bind(on_release=self.exit_app)

        button_area.add_widget(single_player_button)
        button_area.add_widget(multiplayer_button)
        button_area.add_widget(build_button)
        button_area.add_widget(local_skirmish_button)
        button_area.add_widget(ai_sim_button)
        button_area.add_widget(settings_button)
        button_area.add_widget(self._secrets_button)
        button_area.add_widget(exit_button)

        root.add_widget(button_area)

        # Build the quest side panel (added to root)
        self._build_quest_panel(root)

        self.add_widget(root)

        # Store references for dynamic updates
        self._heroine_icon = heroine_icon
        self._title_logo = title_logo
        self._base_logo_size_hint = logo_cfg["size_hint"]

        # Quest panel state
        self._new_quests_popup_shown = False

    # ── Lifecycle ──
    def on_enter(self, *args):
        self._refresh_icon()
        self._refresh_logo()

        # Show/hide the Secrets button based on whether any secret has been completed
        secrets_visible = is_secrets_unlocked()
        if hasattr(self, '_secrets_button'):
            self._secrets_button.opacity = 1 if secrets_visible else 0
            self._secrets_button.disabled = not secrets_visible

        # Daily quest rotation — refreshes if a new day
        was_refreshed = refresh_daily_quests_if_needed()

        # Show new-quests popup once per session after rotation
        # (skipped when Single Player is locked — quests are SP content)
        if was_refreshed and not self._new_quests_popup_shown and not SP_LOCKED_FOR_TESTING:
            self._new_quests_popup_shown = True
            self._show_new_quests_popup()

        # Refresh the quest side panel
        self._refresh_quest_panel()

        # Bind Escape key for exit confirm modal
        Window.bind(on_key_down=self._on_key_down_menu)

    def on_leave(self, *args):
        try:
            Window.unbind(on_key_down=self._on_key_down_menu)
        except Exception:
            pass

    def _on_key_down_menu(self, window, key, scancode, codepoint, modifiers):
        if key == 27:  # Escape
            self._show_exit_confirm_modal()
            return True
        return False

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

    def _build_quest_panel(self, root):
        """Build the daily quest side panel on the left side of the Main Menu."""
        qp_cfg = MAIN_MENU_LAYOUT.get("quest_panel", {})
        panel_cfg = qp_cfg.get("panel", {})

        # Outer panel container
        panel = BoxLayout(
            orientation="vertical",
            pos_hint=panel_cfg.get("pos_hint", {"x": 0.01, "y": 0.16}),
            size_hint=panel_cfg.get("size_hint", (0.22, 0.65)),
            padding=panel_cfg.get("padding", [10, 8]),
            spacing=panel_cfg.get("spacing", 6),
        )

        # Section header
        header_cfg = qp_cfg.get("section_header", {})
        header = Label(
            text=header_cfg.get("text", ""),
            font_size=header_cfg.get("font_size", 22),
            font_name=header_cfg.get("font_name", game_assets.font_path("Neuton-Bold.ttf")),
            size_hint_y=header_cfg.get("size_hint_y", None),
            height=header_cfg.get("height", 30),
            color=header_cfg.get("color", (0.549, 0.157, 0.784, 1.0)),
            halign="center",
            valign="middle",
        )
        panel.add_widget(header)

        # Scrollable area for quest cards (compact panel with scrollable content)
        quest_scroll = ScrollView(size_hint_y=1.0)
        quest_scroll.bar_width = 4

        # Grid for quest cards
        self._quest_grid = GridLayout(
            cols=1,
            spacing=4,
            size_hint_y=None,
        )
        self._quest_grid.bind(minimum_height=self._quest_grid.setter("height"))
        quest_scroll.add_widget(self._quest_grid)
        panel.add_widget(quest_scroll)

        # Store reference to the panel container
        self._quest_panel_container = panel

        # Semi-transparent dark panel background
        panel_bg_color = panel_cfg.get("bg_color", (0.08, 0.04, 0.12, 0.70))
        panel.bind(pos=lambda inst, v: self._draw_widget_bg(inst, panel_bg_color, radius=0),
                    size=lambda inst, v: self._draw_widget_bg(inst, panel_bg_color, radius=0))
        Clock.schedule_once(lambda dt: self._draw_widget_bg(panel, panel_bg_color, radius=0))

        root.add_widget(panel)

    # ------------------------------------------------------------------
    # Quest Panel — Refresh & Card Building
    # ------------------------------------------------------------------

    def _refresh_quest_panel(self):
        """Refresh the side panel with dailies (or achievements) + repeatable quests."""
        if self._quest_grid is None:
            return

        self._quest_grid.clear_widgets()
        progress = load_player_progress()
        dailies = get_today_daily_quests()

        # Check if all dailies are completed
        all_dailies_done = all(
            q["id"] in progress["completed_quests"] for q in dailies
        ) if dailies else True

        had_quests = False
        showing_dailies = dailies and not all_dailies_done

        if showing_dailies:
            had_quests = True
            for quest in dailies:
                self._add_quest_card(quest, progress)

        # Repeatable quests — shown between dailies and achievements
        repeatable = get_active_repeatable_quests(progress)
        if repeatable:
            had_quests = True
            # Quick separator line
            sep = Label(
                text="\u2014 Repeatable \u2014",
                font_size=16,
                font_name=game_assets.font_path("Neuton-Bold.ttf"),
                color=(0.549, 0.157, 0.784, 1.0),
                size_hint_y=None,
                height=22,
                halign="center",
                valign="middle",
            )
            self._quest_grid.add_widget(sep)
            for quest in repeatable:
                self._add_quest_card(quest, progress, is_repeatable=True)

        if not showing_dailies:
            # Fall back to uncompleted achievement quests
            uncompleted_achievements = [
                q for q in BASE_QUESTS
                if q["id"] not in progress["completed_quests"]
            ]
            def _completion_ratio(q):
                cur = progress["quest_progress"].get(q["id"], 0)
                target = q.get("target", 1)
                return cur / max(target, 1)
            uncompleted_achievements.sort(key=_completion_ratio, reverse=True)

            # Replace header text for achievement mode
            if self._quest_panel_container and len(self._quest_panel_container.children) > 0:
                header_widget = self._quest_panel_container.children[-1]
                if hasattr(header_widget, "text"):
                    header_widget.text = "\u2014 Achievements \u2014"

            if uncompleted_achievements:
                had_quests = True
                for quest in uncompleted_achievements[:4]:
                    self._add_quest_card(quest, progress)

        if not had_quests:
            empty_lbl = Label(
                text="All quests completed!",
                font_size=18,
                font_name=game_assets.font_path("Neuton-Regular.ttf"),
                color=(0.55, 0.52, 0.60, 1.0),
                size_hint_y=None,
                height=40,
                halign="center",
                valign="middle",
            )
            self._quest_grid.add_widget(empty_lbl)

    def _add_quest_card(self, quest, progress, is_repeatable=False):
        """Build a compact quest card for the side panel."""
        qp_cfg = MAIN_MENU_LAYOUT.get("quest_panel", {})
        card_cfg = qp_cfg.get("card", {})
        qid = quest["id"]
        if is_repeatable:
            current = quest.get("progress", 0)
            completed = False  # Repeatable quests never stay "completed"
        else:
            current = progress["quest_progress"].get(qid, 0)
            completed = qid in progress["completed_quests"]
        target = quest["target"]
        reward = quest.get("reward", 0)

        # Card container
        card = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            height=card_cfg.get("height", 85),
            padding=card_cfg.get("padding", [6, 4]),
            spacing=card_cfg.get("spacing", 4),
        )

        # Make the entire card clickable (except claim button)
        card.bind(on_touch_down=self._on_card_touch)

        # Card background
        card_bg_color = card_cfg.get("bg_color", (0.20, 0.17, 0.28, 0.70))
        card.bind(pos=lambda inst, v: self._draw_widget_bg(inst, card_bg_color, radius=6),
                   size=lambda inst, v: self._draw_widget_bg(inst, card_bg_color, radius=6))

        # Row 1: Quest name (left) + Claim/Done button (right)
        row1 = BoxLayout(orientation="horizontal", size_hint_y=None, height=32, spacing=6)

        name_cfg = qp_cfg.get("quest_name_label", {})
        name_lbl = Label(
            text=quest["name"],
            font_size=name_cfg.get("font_size", 20),
            font_name=name_cfg.get("font_name", game_assets.font_path("Neuton-Bold.ttf")),
            color=name_cfg.get("color", (0.95, 0.90, 0.85, 1.0)),
            size_hint_x=0.65 if not completed else 1.0,
            halign="left",
            valign="middle",
            text_size=(None, None),
            shorten=True,
            shorten_from="right",
        )
        name_lbl.bind(size=name_lbl.setter("text_size"))
        row1.add_widget(name_lbl)

        if completed:
            status_cfg = qp_cfg.get("status_label", {})
            done_lbl = Label(
                text="Done!",
                font_size=status_cfg.get("font_size", 16),
                font_name=status_cfg.get("font_name", game_assets.font_path("Neuton-Regular.ttf")),
                color=status_cfg.get("color_done", (0.25, 0.85, 0.35, 1.0)),
                size_hint_x=status_cfg.get("size_hint_x", 0.35),
                halign="center",
                valign="middle",
            )
            row1.add_widget(done_lbl)
        elif current >= target:
            claim_cfg = qp_cfg.get("claim_button", {})
            claim_btn = Button(
                text="Claim!",
                font_size=claim_cfg.get("font_size", 18),
                font_name=claim_cfg.get("font_name", game_assets.font_path("Neuton-Bold.ttf")),
                background_normal="",
                background_color=claim_cfg.get("bg_color", (0.28, 0.52, 0.28, 0.90)),
                color=claim_cfg.get("text_color", (1.0, 1.0, 1.0, 1.0)),
                size_hint_x=claim_cfg.get("size_hint_x", 0.35),
                size_hint_y=claim_cfg.get("size_hint_y", None),
                height=claim_cfg.get("height", 36),
            )
            if is_repeatable:
                claim_btn.bind(on_release=lambda inst, q=quest: self._claim_repeatable_from_menu(q))
            else:
                claim_btn.bind(on_release=lambda inst, q=quest: self._claim_quest_from_menu(q))
            row1.add_widget(claim_btn)
        else:
            status_cfg = qp_cfg.get("status_label", {})
            prog_lbl = Label(
                text="In Progress",
                font_size=status_cfg.get("font_size", 16),
                font_name=status_cfg.get("font_name", game_assets.font_path("Neuton-Regular.ttf")),
                color=status_cfg.get("color_progress", (0.55, 0.52, 0.60, 1.0)),
                size_hint_x=status_cfg.get("size_hint_x", 0.35),
                halign="center",
                valign="middle",
            )
            row1.add_widget(prog_lbl)

        card.add_widget(row1)

        # Row 2: Progress bar + text
        row2 = BoxLayout(orientation="horizontal", size_hint_y=None, height=28, spacing=6)

        # Progress bar — draw both fill + background as rectangles on bar's own canvas
        bar_cfg = qp_cfg.get("progress_bar", {})
        progress_ratio = min(current / max(target, 1), 1.0)
        bar = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=bar_cfg.get("height", 10),
            size_hint_x=0.4,
        )
        fill_color = bar_cfg.get("fill_color", (0.549, 0.157, 0.784, 1.0))
        bg_color = bar_cfg.get("bg_color", (0.12, 0.10, 0.18, 0.80))

        def _draw_bar(inst, _v):
            try:
                from kivy.graphics import Color, Rectangle
                inst.canvas.before.clear()
                with inst.canvas.before:
                    # Background (full width)
                    Color(*bg_color)
                    Rectangle(pos=inst.pos, size=inst.size)
                    # Fill (proportional)
                    Color(*fill_color)
                    fill_w = inst.width * progress_ratio
                    Rectangle(pos=inst.pos, size=(fill_w, inst.height))
            except Exception:
                pass

        bar.bind(pos=_draw_bar, size=_draw_bar)
        # Ensure initial draw after layout
        Clock.schedule_once(lambda dt: _draw_bar(bar, None))
        row2.add_widget(bar)

        # Progress text
        progress_cfg = qp_cfg.get("progress_text", {})
        prog_text = Label(
            text="{}/{}".format(current, target),
            font_size=progress_cfg.get("font_size", 16),
            font_name=progress_cfg.get("font_name", game_assets.font_path("Neuton-Regular.ttf")),
            color=progress_cfg.get("color", (0.75, 0.70, 0.80, 1.0)),
            size_hint_x=0.25,
            halign="center",
            valign="middle",
        )
        row2.add_widget(prog_text)

        # Reward text
        reward_cfg = qp_cfg.get("reward_label", {})
        reward_text = self._format_reward_text(quest)
        reward_lbl = Label(
            text=reward_text,
            font_size=reward_cfg.get("font_size", 16),
            font_name=reward_cfg.get("font_name", game_assets.font_path("Neuton-Regular.ttf")),
            color=reward_cfg.get("color", (1.0, 0.95, 0.80, 1.0)),
            size_hint_x=0.35,
            halign="right",
            valign="middle",
        )
        row2.add_widget(reward_lbl)

        card.add_widget(row2)

        self._quest_grid.add_widget(card)

    def _draw_widget_bg(self, instance, color, radius=0):
        """Draw a filled background rectangle on a widget's canvas.before."""
        try:
            if not hasattr(instance, 'canvas'):
                return
            from kivy.graphics import Color, RoundedRectangle
            instance.canvas.before.clear()
            with instance.canvas.before:
                Color(*color)
                r = [radius] if radius else [0]
                RoundedRectangle(pos=instance.pos, size=instance.size, radius=r)
        except Exception:
            pass

    def _on_card_touch(self, instance, touch):
        """Navigate to quests screen when a quest card is tapped outside claim button."""
        if SP_LOCKED_FOR_TESTING:
            return True  # Quests are single-player content; locked in this build
        if not instance.collide_point(*touch.pos):
            return False
        # If the touch is on a Button child (e.g. "Claim!"), let it handle the event
        def _is_on_button(widget):
            for child in widget.children:
                if isinstance(child, Button) and child.collide_point(*touch.pos):
                    return True
                if _is_on_button(child):
                    return True
            return False
        if _is_on_button(instance):
            return False  # Don't intercept button taps
        self._open_quests_screen()
        return True

    # ------------------------------------------------------------------
    # Reward Formatting
    # ------------------------------------------------------------------

    @staticmethod
    def _format_reward_text(quest):
        """Format a human-readable reward string for a quest.

        Handles currency, gift (keys, items), logo, icon, cardback, emoji,
        and click_effect reward types.
        """
        reward_type = quest.get("reward_type", "currency")
        reward_amount = quest.get("reward", 0)

        if reward_type == "currency":
            return f"Reward: {reward_amount}"

        reward_id = quest.get("reward_id", "")
        quantity = quest.get("quantity", 1)

        if reward_type == "gift":
            name = _REWARD_DISPLAY_NAMES.get(reward_id, "Gift")
            if quantity > 1:
                return f"Reward: {quantity}x {name}"
            return f"Reward: {name}"

        if reward_type == "logo":
            name = reward_id.replace("logo_", "").title() + " Logo"
            return f"Reward: {name}"
        if reward_type == "icon":
            name = reward_id.replace("icon_", "").title() + " Icon"
            return f"Reward: {name}"
        if reward_type == "cardback":
            return f"Reward: Cardback"
        if reward_type == "emoji":
            return f"Reward: Emoji"
        if reward_type == "click_effect":
            return f"Reward: Click FX"

        return f"Reward: {reward_amount}"

    # ------------------------------------------------------------------
    # Claim & Navigation
    # ------------------------------------------------------------------

    def _claim_quest_from_menu(self, quest):
        """Claim a quest reward directly from the Main Menu panel."""
        if SP_LOCKED_FOR_TESTING:
            print("[MainMenu] Quest rewards are locked in this build (SP_LOCKED_FOR_TESTING=True).")
            return
        qid = quest["id"]
        result = claim_quest_reward(qid)
        if not result.get("already_claimed", True):
            reward_type = result.get("reward_type", "currency")
            reward_val = result.get("reward_value", 0)
            if reward_type == "currency":
                print(f"[MainMenu] Claimed {reward_val} currency from quest {qid}")
            else:
                print(f"[MainMenu] Claimed {reward_type} {reward_val} from quest {qid}")
            # Particle celebration at mouse cursor
            from kivy.core.window import Window
            from click_effect_burst import spawn_quest_celebration
            spawn_quest_celebration(pos=Window.mouse_pos)
        else:
            print(f"[MainMenu] Quest {qid} was already claimed.")
        self._refresh_quest_panel()

    def _claim_repeatable_from_menu(self, quest):
        """Claim a repeatable quest reward directly from the Main Menu panel."""
        if SP_LOCKED_FOR_TESTING:
            print("[MainMenu] Quest rewards are locked in this build (SP_LOCKED_FOR_TESTING=True).")
            return
        slot_index = quest.get("slot_index", 0)
        result = claim_repeatable_quest(slot_index)
        if not result.get("already_claimed", True):
            print(f"[MainMenu] Claimed 50 currency from repeatable quest slot {slot_index}.")
            # Particle celebration at mouse cursor
            from kivy.core.window import Window
            from click_effect_burst import spawn_quest_celebration
            spawn_quest_celebration(pos=Window.mouse_pos)
        else:
            print(f"[MainMenu] Repeatable quest slot {slot_index} was not completable.")
        self._refresh_quest_panel()

    def _open_quests_screen(self):
        """Navigate to the full Quests screen."""
        if SP_LOCKED_FOR_TESTING:
            print("[MainMenu] Quests are locked in this build (SP_LOCKED_FOR_TESTING=True).")
            return
        if self.manager and "quests" in [s.name for s in self.manager.screens]:
            self.manager.current = "quests"

    # ------------------------------------------------------------------
    # New Quests Popup
    # ------------------------------------------------------------------

    def _show_new_quests_popup(self):
        """Show a popup detailing today's newly rotated daily quests."""
        popup_cfg = MAIN_MENU_LAYOUT.get("new_quests_popup", {})
        today_quests = get_today_daily_quests()
        weekday_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        weekday = weekday_names[datetime.now().weekday()]

        content = BoxLayout(orientation="vertical", padding=20, spacing=8)

        # Title
        title = Label(
            text="New Daily Quests!",
            font_size=popup_cfg.get("title_font_size", 36),
            font_name=popup_cfg.get("title_font_name", game_assets.font_path("Neuton-Bold.ttf")),
            color=popup_cfg.get("title_color", (0.549, 0.157, 0.784, 1.0)),
            size_hint_y=None,
            height=50,
            halign="center",
            valign="middle",
        )
        content.add_widget(title)

        # Subtitle
        subtitle = Label(
            text=f"{weekday}'s quests are ready!",
            font_size=popup_cfg.get("subtitle_font_size", 24),
            color=popup_cfg.get("subtitle_color", (0.85, 0.78, 0.65, 1.0)),
            size_hint_y=None,
            height=36,
            halign="center",
            valign="middle",
        )
        content.add_widget(subtitle)

        # Quest list
        quest_font = popup_cfg.get("quest_font_size", 20)
        quest_color = popup_cfg.get("quest_color", (0.75, 0.70, 0.80, 1.0))
        for q in today_quests:
            reward_text = self._format_reward_text(q)
            q_label = Label(
                text="\u00b7 {}: {}\n  \u00bb {}".format(
                    q["name"], q["description"], reward_text
                ),
                font_size=quest_font,
                color=quest_color,
                size_hint_y=None,
                height=50,
                halign="left",
                valign="middle",
            )
            q_label.bind(size=q_label.setter("text_size"))
            content.add_widget(q_label)

        # Spacer
        content.add_widget(Label(size_hint_y=None, height=10))

        # Let's Go button
        btn = Button(
            text=popup_cfg.get("button_text", "Let's Go!"),
            font_size=22,
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            background_normal="",
            background_color=popup_cfg.get("button_bg_color", (0.28, 0.52, 0.28, 0.90)),
            color=popup_cfg.get("button_text_color", (1.0, 1.0, 1.0, 1.0)),
            size_hint_y=None,
            height=50,
        )

        popup = Popup(
            title="",
            content=content,
            size_hint=popup_cfg.get("size_hint", (0.55, 0.65)),
            background_color=popup_cfg.get("bg_color", (0.12, 0.08, 0.20, 0.95)),
            separator_height=0,
            auto_dismiss=False,
        )
        btn.bind(on_release=popup.dismiss)
        content.add_widget(btn)

        popup.open()

    def _on_icon_click(self, instance):
        self.manager.current = "progress_unlockables"

    #NAVIGATIONAL FUNCTIONS
    def go_to_deckbuilder(self, instance):
        db = self.manager.get_screen('deckbuilder')
        db._source_screen = 'multiplayer'
        db._return_to_screen = 'multiplayer'
        self.manager.current = 'deckbuilder'
    
    def _is_collection_empty(self):
        """Return True if the player's collection has no cards with quantity > 0."""
        try:
            from lxml import etree
            data = game_assets.read_collection_xml()
            if data is None:
                return True
            root = etree.fromstring(data)
            for card_node in root.xpath("//card"):
                try:
                    qty = int(card_node.get("quantity", "0") or "0")
                    if qty > 0:
                        return False
                except (ValueError, TypeError):
                    continue
            return True
        except Exception:
            return True

    def go_to_single_player(self, instance):
        # Defense-in-depth: never allow entry when Single Player is locked.
        if SP_LOCKED_FOR_TESTING:
            print("[MainMenu] Single Player is locked in this build (SP_LOCKED_FOR_TESTING=True).")
            return
        if is_all_tutorials_complete(REQUIRED_TUTORIAL_SECTION_IDS):
            # If tutorials are done but no collection, redirect to pick a starter deck
            if self._is_collection_empty():
                self.manager.current = 'tutorial_gate'
                return
            self.manager.current = 'single_player_menu'
            return

        # Tutorials incomplete — show pre-tutorial gate with 3 choices
        self._show_pre_tutorial_gate()

    def _show_pre_tutorial_gate(self):
        """Show a pre-tutorial gate popup with 3 choices before entering tutorial."""
        content = BoxLayout(orientation="vertical", spacing=14, padding=[24, 20])

        # Title
        content.add_widget(Label(
            text="Welcome to 4 Queens!",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="28sp",
            color=(0.95, 0.90, 0.55, 1),
            size_hint_y=None, height=42,
            halign="center", valign="middle",
        ))
        content.add_widget(Label(
            text="Before you begin, would you like to:",
            font_size="18sp",
            color=(0.85, 0.82, 0.90, 1),
            size_hint_y=None, height=30,
            halign="center", valign="middle",
        ))

        # Button 1: Go to Tutorial Quiz
        btn1 = Button(
            text="Go to Tutorial Quiz",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="20sp",
            size_hint_y=None, height=50,
            background_normal="",
            background_color=(0.28, 0.52, 0.28, 0.90),
            color=(1, 1, 1, 1),
        )
        content.add_widget(btn1)

        # Button 2: View Game Rules
        btn2 = Button(
            text="View the short-form Game Rules",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="20sp",
            size_hint_y=None, height=50,
            background_normal="",
            background_color=(0.25, 0.35, 0.55, 0.90),
            color=(1, 1, 1, 1),
        )
        content.add_widget(btn2)

        # Button 3: Choose Starter Deck
        btn3 = Button(
            text="Skip the Tutorial - Choose Starter Deck!",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="20sp",
            size_hint_y=None, height=50,
            background_normal="",
            background_color=(0.55, 0.35, 0.70, 0.90),
            color=(1, 1, 1, 1),
        )
        content.add_widget(btn3)

        popup = Popup(
            title="",
            content=content,
            size_hint=(0.50, 0.50),
            background_color=(0.08, 0.06, 0.16, 0.97),
            auto_dismiss=False,
        )

        # Option 1: Go to Tutorial Quiz
        def _on_tutorial_quiz(btn):
            popup.dismiss()
            tutorial_screen = self.manager.get_screen('tutorial_gate')
            tutorial_screen.review_mode = False
            self.manager.current = 'tutorial_gate'

        # Option 2: View Game Rules → show rules modal, then re-show pre-tutorial gate
        def _on_view_rules(btn):
            popup.dismiss()
            self._show_game_rules_modal(on_close=lambda: self._show_pre_tutorial_gate())

        # Option 3: Choose Starter Deck → mark tutorials complete, go to starter deck picker
        def _on_starter_deck(btn):
            popup.dismiss()
            # Mark all tutorial sections as complete in one batch save
            progress = load_player_progress()
            for section_id in REQUIRED_TUTORIAL_SECTION_IDS:
                progress["tutorials"][section_id] = {"completed": True, "completed_on": ""}
            progress["tutorials_completed"] = True
            save_player_progress(progress)
            # Set flag so tutorial_gate skips straight to starter deck picker
            tutorial_screen = self.manager.get_screen('tutorial_gate')
            tutorial_screen.review_mode = False
            tutorial_screen.skip_to_starter_deck = True
            self.manager.current = 'tutorial_gate'

        btn1.bind(on_release=_on_tutorial_quiz)
        btn2.bind(on_release=_on_view_rules)
        btn3.bind(on_release=_on_starter_deck)

        popup.open()

    def _show_game_rules_modal(self, on_close=None):
        """Show the game rules modal (reused from Deckbuilder)."""
        from kivy.graphics import Color, Rectangle

        rules_text = (
            "1. Decks must contain exactly 40 cards.\n\n"
            "2. Exactly 4 unique Heroines (no duplicates).\n\n"
            "3. Max 4 copies of each non-Heroine card.\n\n"
            "4. Your 4 Heroines must total at least 13 mana cost (Girl mana excluded).\n\n"
            "5. Girl Mana is paid by having Heroines on the field.\n\n"
            "6. Hand limit: 7 cards; discard down at end of turn.\n\n"
            "7. Mana refreshes each turn.\n\n"
            "8. Win by controlling 4 Heroines at end of your turn."
        )

        content = BoxLayout(orientation="vertical", spacing=12, padding=[20, 16])
        with content.canvas.before:
            Color(0.10, 0.08, 0.18, 0.95)
            content._bg = Rectangle(pos=content.pos, size=content.size)
            content.bind(
                pos=lambda i, v: setattr(i._bg, "pos", i.pos),
                size=lambda i, v: setattr(i._bg, "size", i.size),
            )

        content.add_widget(Label(
            text="Deckbuilding Rules",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="26sp",
            color=(0.95, 0.90, 0.55, 1),
            size_hint_y=None, height=42,
            halign="center", valign="middle",
        ))

        scroll = ScrollView(size_hint=(1, 1), bar_width=6)
        rules_label = Label(
            text=rules_text,
            font_size="17sp",
            color=(0.85, 0.82, 0.90, 1),
            halign="left", valign="top",
            size_hint_y=None,
        )
        rules_label.bind(texture_size=rules_label.setter("size"))
        scroll.add_widget(rules_label)
        content.add_widget(scroll)

        close_btn = Button(
            text="Close",
            font_name=game_assets.font_path("Neuton-Bold.ttf"),
            font_size="18sp",
            size_hint_y=None, height=46,
            background_normal="",
            background_color=(0.30, 0.28, 0.35, 0.90),
            color=(0.85, 0.80, 0.90, 1),
        )

        popup = Popup(
            title="",
            content=content,
            size_hint=(0.55, 0.60),
            background_color=(0, 0, 0, 0),
            auto_dismiss=False,
        )

        def _close_and_callback(btn):
            popup.dismiss()
            if on_close:
                on_close()

        close_btn.bind(on_release=_close_and_callback)
        content.add_widget(close_btn)
        popup.open()
    
    def go_to_local_skirmish(self, instance):
        self.manager.current = 'local_skirmish_setup'

    def go_to_ai_sim(self, instance):
        self.manager.current = 'ai_sim'

    def go_to_multiplayer(self, instance):
        self.manager.current = 'multiplayer'
    
    def go_to_cardgame(self, instance):
        self.manager.current = 'cardgame'
    
    def go_to_settings(self, instance):
        self.manager.current = 'settings'
    
    def go_to_secrets(self, instance):
        self.manager.current = 'secrets'
    
    def _show_exit_confirm_modal(self):
        """Show a confirm-exit modal when Escape is pressed on the main menu."""
        # Guard against opening multiple modals if Escape is pressed again
        if getattr(self, '_exit_modal_open', False):
            return
        self._exit_modal_open = True

        content = BoxLayout(orientation="vertical", padding=16, spacing=12)

        label = Label(
            text="Are you sure you want to exit?",
            font_size="18sp",
            color=(0.95, 0.90, 0.85, 1),
            size_hint=(1, 0.5),
            halign="center",
            valign="middle",
        )
        content.add_widget(label)

        exit_btn = Button(
            text="Yes Exit",
            background_normal="",
            background_color=(0.55, 0.20, 0.20, 0.90),
            color=(1, 1, 1, 1),
            size_hint=(1, 0.25),
        )
        back_btn = Button(
            text="Back to Menu",
            background_normal="",
            background_color=(0.30, 0.28, 0.35, 0.90),
            color=(0.85, 0.80, 0.90, 1),
            size_hint=(1, 0.25),
        )

        popup = Popup(
            title="Exit Game?",
            content=content,
            size_hint=(0.45, 0.30),
            background_color=(0.08, 0.06, 0.16, 0.95),
            auto_dismiss=False,
        )

        def _on_modal_close(*_):
            self._exit_modal_open = False

        popup.bind(on_dismiss=_on_modal_close)
        exit_btn.bind(on_release=lambda _: (popup.dismiss(), App.get_running_app().stop()))
        back_btn.bind(on_release=popup.dismiss)

        content.add_widget(exit_btn)
        content.add_widget(back_btn)
        popup.open()

    def exit_app(self, instance):
        App.get_running_app().stop()

    def on_deck_selected(self, selected_deck):
        print(f"Selected Deck: {selected_deck['deck_name']} ID: {selected_deck['deck_id']}")
        self.manager.get_screen("cardgame").selected_deck = selected_deck #sets the selected deck for the cardgame screen
        self.manager.current = "cardgame"

    def open_deck_selection(self, instance):
        grouped = get_decks()
        decks = grouped["player"] + grouped["default"]
        
        # Create game mode selection popup first
        popup = GameModeSelectionPopup(self.on_game_mode_selected, decks)
        popup.open()
    
    def on_game_mode_selected(self, game_mode, selected_deck):
        print(f"Selected Mode: {game_mode}, Deck: {selected_deck['deck_name']}")
        cardgame_screen = self.manager.get_screen("cardgame")
        cardgame_screen.selected_deck = selected_deck
        cardgame_screen.game_mode = game_mode  # Store game mode to be referenced in cardgame
        cardgame_screen.game_context.game_mode = game_mode
        self.manager.current = "cardgame"
