"""Trivia hub screen — lists all 7 trivia game types as styled cards.

Game types:
    1: Recall Card Names     — one-time per category
    2: Flavor Text Quiz (MC) — one-time
    3: Flavor Text Quiz (Type)— one-time
    4: Chain Game            — repeatable
    5: Card Text Quiz        — one-time
    6: Hangman               — repeatable
    7: Card Art Quiz         — repeatable
"""

from kivy.uix.screenmanager import Screen
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.image import Image as KivyImage
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.behaviors import ButtonBehavior
from kivy.graphics import Color, RoundedRectangle
from kivy.properties import NumericProperty

from game.ui.menu_button import BackMenuButton
from game.ui.layout_config import TRIVIA_HUB_LAYOUT
from game.ui.layouts.shared_layouts import HEROINE_ICON_DISPLAY
from card_economy import get_trivia_progress
from unlockables_data import get_equipped_icon_path


class _ClickableImage(ButtonBehavior, KivyImage):
    """An Image that responds to taps like a button."""
    pass


# ─── Tappable box (ButtonBehavior + BoxLayout) ──────────────────────────

class _TappableBox(ButtonBehavior, BoxLayout):
    """A BoxLayout that responds to taps like a Button, without the
    Button widget's internal label interference."""
    pass


# ─── Game type definitions ────────────────────────────────────────────────

# Maps game type ID to progress keys used by get_trivia_progress()
_GAME_ID_TO_PROGRESS = {
    1: ["recall_heroines", "recall_items", "recall_events", "recall_charms", "recall_actions"],
}

GAME_DEFS = [
    {
        "id": 1,
        "name": "Recall Card Names",
        "desc": "Type every card name from a chosen category",
        "reward": "300 per category",
        "repeatable": False,
        "categories": ["HEROINE", "ITEM", "EVENT", "ACTION", "CHARM"],
    },
    {
        "id": 2,
        "name": "Flavor Text Quiz (MC)",
        "desc": "Pick the card from 5 choices based on its flavor text",
        "reward": "10 per correct",
        "repeatable": True,
        "difficulties": [("Easy", 10), ("Medium", 20), ("Hard", 30)],
    },
    {
        "id": 3,
        "name": "Flavor Text Quiz (Type)",
        "desc": "Type the card name from its flavor text",
        "reward": "15 per correct",
        "repeatable": True,
        "difficulties": [("Easy", 10), ("Medium", 20), ("Hard", 30)],
    },
    {
        "id": 4,
        "name": "Chain Game",
        "desc": "Name cards where each starts with the last letter of the previous",
        "reward": "200 per play",
        "repeatable": True,
    },
    {
        "id": 5,
        "name": "Card Text Quiz",
        "desc": "Identify cards from their rules / effect text",
        "reward": "15 per correct",
        "repeatable": True,
        "difficulties": [("Easy", 10), ("Medium", 20), ("Hard", 30)],
    },
    {
        "id": 6,
        "name": "Hangman",
        "desc": "Classic hangman — guess card names letter by letter",
        "reward": "25 per card",
        "repeatable": True,
    },
    {
        "id": 7,
        "name": "Card Art Quiz",
        "desc": "Identify cards from a tiny crop of their art",
        "reward": "75–125 per round",
        "repeatable": True,
    },
    {
        "id": 8,
        "name": "Mana Cost Trivia",
        "desc": "Build the mana cost from card info",
        "reward": "50–150 per round",
        "repeatable": True,
        "difficulties": [("Easy", 10), ("Medium", 10), ("Hard", 10)],
    },
]


# ===========================================================================
# Trivia Hub Screen
# ===========================================================================

class TriviaHubScreen(Screen):
    """Hub screen listing all trivia game types."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        # ── Root ──
        root = FloatLayout()

        # Background
        bg_cfg = TRIVIA_HUB_LAYOUT["background"]
        background = KivyImage(
            source=bg_cfg["source"],
            pos_hint=bg_cfg["pos_hint"],
            size_hint=bg_cfg["size_hint"],
            allow_stretch=bg_cfg["allow_stretch"],
            keep_ratio=bg_cfg["keep_ratio"],
        )
        root.add_widget(background)

        # Title
        tc = TRIVIA_HUB_LAYOUT["title"]
        title = Label(
            text=tc["text"],
            font_name=tc["font_name"],
            font_size=tc["font_size"],
            color=tc["color"],
            size_hint=tc["size_hint"],
            pos_hint=tc["pos_hint"],
        )
        root.add_widget(title)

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
        self._heroine_icon = heroine_icon

        # Game list (ScrollView)
        gl_area = TRIVIA_HUB_LAYOUT["game_list_area"]
        scroll = ScrollView(
            size_hint=gl_area["size_hint"],
            pos_hint=gl_area["pos_hint"],
            do_scroll_x=False,
            do_scroll_y=True,
        )
        self._game_list = BoxLayout(
            orientation="vertical",
            spacing=10,
            padding=10,
            size_hint_y=None,
        )
        self._game_list.bind(minimum_height=self._game_list.setter("height"))
        scroll.add_widget(self._game_list)
        root.add_widget(scroll)

        # Back button
        ba = TRIVIA_HUB_LAYOUT["back_button_area"]
        back_btn = BackMenuButton(
            text="Back",
            size_hint=ba["size_hint"],
            pos_hint=ba["pos_hint"],
        )
        back_btn.bind(on_release=self._go_back)
        root.add_widget(back_btn)

        self.add_widget(root)

    # ──────────────────────────────────────────────────────────────────
    # Lifecycle
    # ──────────────────────────────────────────────────────────────────

    def on_pre_enter(self, *args):
        """Build game cards each time the screen is shown."""
        self._build_game_cards()
        self._refresh_icon()

    def _refresh_icon(self):
        """Load the equipped icon from PlayerProgress.xml and update the display."""
        if hasattr(self, "_heroine_icon"):
            icon_path = get_equipped_icon_path()
            self._heroine_icon.source = icon_path
            self._heroine_icon.opacity = 1 if icon_path else 0
            self._heroine_icon.disabled = not bool(icon_path)

    def _on_icon_click(self, instance):
        self.manager.current = "progress_unlockables"

    def _build_game_cards(self):
        """Build one card per game type."""
        self._game_list.clear_widgets()

        gc = TRIVIA_HUB_LAYOUT["game_card"]
        trivia_progress = get_trivia_progress()

        for gdef in GAME_DEFS:
            gid = gdef["id"]
            has_cats = bool(gdef.get("categories"))
            has_diffs = bool(gdef.get("difficulties"))

            # ── Card outer: tappable BoxLayout (no Button interference) ──
            card_wrapper = _TappableBox(
                orientation="vertical",
                padding=12,
                spacing=4,
                size_hint_y=None,
                height=220 if has_cats or has_diffs else 190,
            )
            # Apply background via canvas
            with card_wrapper.canvas.before:
                card_wrapper._bg_c = Color(*gc["bg_color"])
                card_wrapper._bg_r = RoundedRectangle(
                    size=card_wrapper.size, pos=card_wrapper.pos, radius=[8])
            card_wrapper.bind(
                size=lambda w, s: setattr(w._bg_r, "size", s),
                pos=lambda w, p: setattr(w._bg_r, "pos", p),
            )

            # Name row
            name_lbl = Label(
                text=f"Game {gid}: {gdef['name']}",
                font_name=gc["font_name"],
                font_size=gc["title_font_size"],
                color=gc["title_color"],
                size_hint=(1, 0.3),
                halign="left",
                valign="middle",
                shorten=True,
                shorten_from="right",
            )
            name_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            card_wrapper.add_widget(name_lbl)

            # Description row
            desc_lbl = Label(
                text=gdef["desc"],
                font_name=gc["font_name"],
                font_size=gc["desc_font_size"],
                color=gc["desc_color"],
                size_hint=(1, 0.25),
                halign="left",
                valign="middle",
                shorten=True,
                shorten_from="right",
            )
            desc_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            card_wrapper.add_widget(desc_lbl)

            # Status + Reward row
            sr_row = BoxLayout(
                orientation="horizontal",
                size_hint=(1, 0.25),
                spacing=12,
            )

            if gdef["repeatable"]:
                status_lbl = Label(
                    text="Replayable",
                    font_name=gc["font_name"],
                    font_size=gc["status_font_size"],
                    color=gc["status_complete_color"],
                    size_hint=(0.4, 1),
                    halign="left",
                    valign="middle",
                    shorten=True,
                    shorten_from="right",
                )
            else:
                progress_ids = _GAME_ID_TO_PROGRESS.get(gid, [])
                if progress_ids and all(trivia_progress.get(pid, False) for pid in progress_ids):
                    status_lbl = Label(
                        text="COMPLETED",
                        font_name=gc["font_name"],
                        font_size=gc["status_font_size"],
                        color=gc["status_complete_color"],
                        size_hint=(0.4, 1),
                        halign="left",
                        valign="middle",
                        shorten=True,
                        shorten_from="right",
                    )
                else:
                    status_lbl = Label(
                        text="One-time",
                        font_name=gc["font_name"],
                        font_size=gc["status_font_size"],
                        color=gc["status_incomplete_color"],
                        size_hint=(0.4, 1),
                        halign="left",
                        valign="middle",
                        shorten=True,
                        shorten_from="right",
                    )
            status_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))

            reward_lbl = Label(
                text=gdef["reward"],
                font_name=gc["font_name"],
                font_size=gc["reward_font_size"],
                color=gc["reward_color"],
                size_hint=(0.6, 1),
                halign="right",
                valign="middle",
                shorten=True,
                shorten_from="right",
            )
            reward_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))

            sr_row.add_widget(status_lbl)
            sr_row.add_widget(reward_lbl)
            card_wrapper.add_widget(sr_row)

            # Category buttons for game 1
            if has_cats:
                cat_row = BoxLayout(
                    orientation="horizontal",
                    spacing=4,
                    size_hint=(1, 0.2),
                )
                cr = TRIVIA_HUB_LAYOUT["category_row"]
                for cat in gdef["categories"]:
                    cat_key_map = {
                        "HEROINE": "recall_heroines",
                        "ITEM": "recall_items",
                        "EVENT": "recall_events",
                        "ACTION": "recall_actions",
                        "CHARM": "recall_charms",
                    }
                    cat_key = cat_key_map.get(cat.upper(), "")
                    is_cat_done = trivia_progress.get(cat_key, False)

                    check_mark = "· " if is_cat_done else ""
                    cat_btn = Button(
                        text=f"{check_mark}{cat}",
                        font_name=cr["font_name"],
                        font_size=cr["font_size"],
                        background_normal="",
                        background_color=(
                            (0.20, 0.50, 0.25, 0.85) if is_cat_done
                            else cr["bg_color"]
                        ),
                        color=cr["text_color"],
                        size_hint=(1, 1),
                    )
                    cat_btn.bind(on_release=self._make_start_game(gid, cat))
                    cat_row.add_widget(cat_btn)
                card_wrapper.add_widget(cat_row)
            elif has_diffs:
                # Difficulty buttons for games 2, 3, 5
                diff_row = BoxLayout(
                    orientation="horizontal",
                    spacing=4,
                    size_hint=(1, 0.2),
                )
                dr = TRIVIA_HUB_LAYOUT["difficulty_row"]
                for diff_label, diff_size in gdef["difficulties"]:
                    diff_btn = Button(
                        text=diff_label,
                        font_name=dr["font_name"],
                        font_size=dr["font_size"],
                        background_normal="",
                        background_color=dr["bg_color"],
                        color=dr["text_color"],
                        size_hint=(1, 1),
                    )
                    diff_btn.bind(on_release=self._make_start_game(
                        gid, pool_size=diff_size, difficulty=diff_label.lower()
                    ))
                    diff_row.add_widget(diff_btn)
                card_wrapper.add_widget(diff_row)
            else:
                # Entire card is tappable for non-category/non-difficulty games
                card_wrapper.bind(on_release=self._make_start_game(gid))

            self._game_list.add_widget(card_wrapper)

    def _make_start_game(self, game_id, category=None, pool_size=0, difficulty=""):
        """Return a callback that starts the given game."""
        def start(instance):
            puzzle = self.manager.get_screen("trivia_puzzle")
            puzzle.game_type_id = game_id
            puzzle.category = category or ""
            puzzle.pool_size = pool_size
            puzzle.difficulty = difficulty or "easy"
            self.manager.current = "trivia_puzzle"
        return start

    # ──────────────────────────────────────────────────────────────────
    # Navigation
    # ──────────────────────────────────────────────────────────────────

    def _go_back(self, instance):
        self.manager.current = "single_player_menu"
