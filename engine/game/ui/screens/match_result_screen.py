"""Match result screen - shows currency earnings after a match ends."""
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.graphics import Color, Rectangle
from os.path import exists
from game.ui.layout_config import UI_FONTS
from game.ui.layouts.match_result_screen_layout import MATCH_RESULT_SCREEN_LAYOUT

FONT_BOLD = UI_FONTS["body_bold"]
FONT_REG  = UI_FONTS["body"]
_C = MATCH_RESULT_SCREEN_LAYOUT  # short alias used throughout this module


class MatchResultScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        # Defaults — overwritten before on_enter by the caller
        self.winner = "OP"
        self.match_result = "loss"
        self.heroines_played = 0
        self.currency_earned = 0

        # Optional item awarded from match roll (set by card_game.py)
        self.item_awarded = None

        # Optional series item awarded from match roll (set by card_game.py)
        self.series_item_awarded = None

        # Secrets completed this match (set by card_game.py)
        self.secrets_completed = []  # list of secret_id strings

        # Optional match stats data from deck_stats_recorder (set by card_game.py)
        self.match_data = None

        # Optional deck name and W/L record from card_game.py
        self.deck_name = ""
        self.deck_wl = None  # dict: {"wins", "losses", "forfeits", "winrate_pct"}

        # Optional — set by caller to override continue navigation (e.g. tournament)
        self._return_screen = None  # e.g. "tournament"
        self._tournament_opponent_name = ""

        self._build_ui()

    # ------------------------------------------------------------------
    # Build
    # ------------------------------------------------------------------

    def _build_ui(self):
        # Background image (loading_screen_bg2.png)
        self._bg_image = Image(
            source=_C["bg_source"],
            allow_stretch=True,
            keep_ratio=False,
            size_hint=(1, 1),
            pos_hint={"x": 0, "y": 0},
        )
        self.add_widget(self._bg_image)

        # Outer centering wrapper
        outer = BoxLayout(
            orientation="vertical",
            padding=[0, 0, 0, 0],
            size_hint=(1, 1),
        )

        # Center panel — horizontal spacers flank the panel
        center_anchor = BoxLayout(
            orientation="horizontal",
            size_hint=(1, 1),
        )

        sp = _C["panel_spacer_x"]
        spacer_l = BoxLayout(size_hint_x=sp)
        spacer_r = BoxLayout(size_hint_x=sp)

        panel = BoxLayout(
            orientation="vertical",
            spacing=_C["panel_spacing"],
            padding=_C["panel_padding"],
            size_hint_x=1.0 - sp * 2,
        )

        # ---- Banner image (YouWin / NiceTry) -- starts hidden, shown in _refresh_ui
        self._banner_image = Image(
            source="",
            size_hint_y=None,
            height=0,
            allow_stretch=True,
            keep_ratio=True,
            opacity=1,
        )
        panel.add_widget(self._banner_image)

        # ---- Result title
        self._title_label = Label(
            text="Victory!",
            font_name=FONT_BOLD,
            font_size=_C["title_font_size"],
            bold=True,
            color=_C["title_color_victory"],
            size_hint_y=None,
            height=_C["title_height"],
            halign="center",
            valign="middle",
        )
        self._title_label.bind(size=self._title_label.setter("text_size"))
        panel.add_widget(self._title_label)

        # ---- Divider label
        divider = Label(
            text="--------------------",
            font_name=FONT_REG,
            font_size=_C["divider_font_size"],
            color=_C["divider_color"],
            size_hint_y=None,
            height=_C["divider_height"],
            halign="center",
        )
        divider.bind(size=divider.setter("text_size"))
        panel.add_widget(divider)

        # ---- Stats row: heroines played
        self._heroines_label = Label(
            text="Heroines Played: 0",
            font_name=FONT_REG,
            font_size=_C["stat_font_size"],
            color=_C["stat_color"],
            size_hint_y=None,
            height=_C["stat_height"],
            halign="center",
        )
        self._heroines_label.bind(size=self._heroines_label.setter("text_size"))
        panel.add_widget(self._heroines_label)

        # ---- Item award label (hidden by default, shown when item_awarded is set)
        self._item_award_label = Label(
            text="",
            font_name=FONT_BOLD,
            font_size=_C["stat_font_size"],
            color=_C["total_color"],  # gold from total_color
            size_hint_y=None,
            height=0,  # hidden initially
            halign="center",
            valign="middle",
        )
        self._item_award_label.bind(size=self._item_award_label.setter("text_size"))
        panel.add_widget(self._item_award_label)

        # ---- Secret completion label (hidden by default, shown when secrets_completed)
        self._secret_label = Label(
            text="",
            font_name=FONT_BOLD,
            font_size=_C["stat_font_size"],
            color=(0.55, 0.25, 0.40, 1.0),  # dark pink for secrets on light bg
            size_hint_y=None,
            height=0,  # hidden initially
            halign="center",
            valign="middle",
        )
        self._secret_label.bind(size=self._secret_label.setter("text_size"))
        panel.add_widget(self._secret_label)

        # ---- Currency breakdown section header
        breakdown_header = Label(
            text="Currency Breakdown",
            font_name=FONT_BOLD,
            font_size=_C["section_header_font_size"],
            bold=True,
            color=_C["section_header_color"],
            size_hint_y=None,
            height=_C["section_header_height"],
            halign="center",
        )
        breakdown_header.bind(size=breakdown_header.setter("text_size"))
        panel.add_widget(breakdown_header)

        # ---- Base reward row
        self._base_row = self._make_row_layout()
        self._base_lbl_left = self._make_row_label_left("Base Reward (Win):")
        self._base_lbl_right = self._make_row_label_right("0")
        self._base_row.add_widget(self._base_lbl_left)
        self._base_row.add_widget(self._base_lbl_right)
        panel.add_widget(self._base_row)

        # ---- Heroine bonus row
        self._heroine_row = self._make_row_layout()
        self._heroine_lbl_left = self._make_row_label_left("Heroine Bonus (0 x 25):")
        self._heroine_lbl_right = self._make_row_label_right("0")
        self._heroine_row.add_widget(self._heroine_lbl_left)
        self._heroine_row.add_widget(self._heroine_lbl_right)
        panel.add_widget(self._heroine_row)

        # ---- Total earned row (highlighted)
        self._total_row = self._make_row_layout()
        self._total_lbl_left = Label(
            text="Total Earned:",
            font_name=FONT_BOLD,
            font_size=_C["total_font_size"],
            bold=True,
            color=_C["total_color"],
            size_hint_x=_C["row_left_size_hint_x"],
            halign="left",
            valign="middle",
        )
        self._total_lbl_left.bind(size=self._total_lbl_left.setter("text_size"))
        self._total_lbl_right = Label(
            text="0",
            font_name=FONT_BOLD,
            font_size=_C["total_font_size"],
            bold=True,
            color=_C["total_color"],
            size_hint_x=_C["row_right_size_hint_x"],
            halign="right",
            valign="middle",
        )
        self._total_lbl_right.bind(size=self._total_lbl_right.setter("text_size"))
        self._total_row.add_widget(self._total_lbl_left)
        self._total_row.add_widget(self._total_lbl_right)
        panel.add_widget(self._total_row)

        # ---- Match Stats divider
        self._stats_divider = Label(
            text="",
            font_name=FONT_REG,
            font_size=_C["divider_font_size"],
            color=_C["divider_color"],
            size_hint_y=None,
            height=0,
            halign="center",
        )
        self._stats_divider.bind(size=self._stats_divider.setter("text_size"))
        panel.add_widget(self._stats_divider)

        # ---- Match Stats section header
        self._stats_header = Label(
            text="Match Stats",
            font_name=FONT_BOLD,
            font_size=_C["section_header_font_size"],
            bold=True,
            color=_C["section_header_color"],
            size_hint_y=None,
            height=0,
            halign="center",
        )
        self._stats_header.bind(size=self._stats_header.setter("text_size"))
        panel.add_widget(self._stats_header)

        # ---- Match stats: turns played
        self._stats_turns_label = Label(
            text="",
            font_name=FONT_REG,
            font_size=_C["match_stats_font_size"],
            color=_C["match_stats_color"],
            size_hint_y=None,
            height=0,
            halign="center",
        )
        self._stats_turns_label.bind(size=self._stats_turns_label.setter("text_size"))
        panel.add_widget(self._stats_turns_label)

        # ---- Match stats: opponent heroines
        self._stats_opp_label = Label(
            text="",
            font_name=FONT_REG,
            font_size=_C["match_stats_font_size"],
            color=_C["match_stats_color"],
            size_hint_y=None,
            height=0,
            halign="center",
        )
        self._stats_opp_label.bind(size=self._stats_opp_label.setter("text_size"))
        panel.add_widget(self._stats_opp_label)

        # ---- Match stats: end-state mana
        self._stats_mana_label = Label(
            text="",
            font_name=FONT_REG,
            font_size=_C["match_stats_font_size"],
            color=_C["match_stats_color"],
            size_hint_y=None,
            height=0,
            halign="center",
        )
        self._stats_mana_label.bind(size=self._stats_mana_label.setter("text_size"))
        panel.add_widget(self._stats_mana_label)

        # ---- Match stats: cards played (scrollable list)
        self._stats_cards_scroll = ScrollView(
            size_hint=(1, None),
            height=0,
            do_scroll_x=False,
            do_scroll_y=True,
            bar_width=6,
        )
        self._stats_cards_layout = GridLayout(
            cols=1,
            spacing=2,
            size_hint_y=None,
        )
        self._stats_cards_layout.bind(minimum_height=self._stats_cards_layout.setter("height"))
        self._stats_cards_scroll.add_widget(self._stats_cards_layout)
        panel.add_widget(self._stats_cards_scroll)

        # ---- Spacer
        panel.add_widget(BoxLayout(size_hint_y=1))

        # ---- Continue button
        continue_btn = Button(
            text="Continue",
            font_name=FONT_BOLD,
            font_size=_C["btn_font_size"],
            size_hint_y=None,
            height=_C["btn_height"],
            background_color=_C["btn_bg_color"],
            color=_C["btn_text_color"],
        )
        continue_btn.bind(on_release=self._on_continue)
        panel.add_widget(continue_btn)

        center_anchor.add_widget(spacer_l)
        center_anchor.add_widget(panel)
        center_anchor.add_widget(spacer_r)
        outer.add_widget(center_anchor)
        self.add_widget(outer)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _make_row_layout(self):
        return BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=_C["row_height"],
            spacing=_C["row_spacing"],
        )

    def _make_row_label_left(self, text):
        lbl = Label(
            text=text,
            font_name=FONT_REG,
            font_size=_C["row_label_font_size"],
            color=_C["row_label_color"],
            size_hint_x=_C["row_left_size_hint_x"],
            halign="left",
            valign="middle",
        )
        lbl.bind(size=lbl.setter("text_size"))
        return lbl

    def _make_row_label_right(self, text):
        lbl = Label(
            text=text,
            font_name=FONT_REG,
            font_size=_C["row_label_font_size"],
            color=_C["row_value_color"],
            size_hint_x=_C["row_right_size_hint_x"],
            halign="right",
            valign="middle",
        )
        lbl.bind(size=lbl.setter("text_size"))
        return lbl

    # ------------------------------------------------------------------
    # Data refresh
    # ------------------------------------------------------------------

    def _refresh_ui(self):
        """Re-populate all labels from current instance attributes."""
        from card_economy import calculate_match_reward

        # Banner image
        if self.winner == "USER":
            banner_src = _C["banner_win_source"]
        else:
            banner_src = _C["banner_loss_source"]
        if banner_src and exists(banner_src):
            self._banner_image.source = banner_src
            self._banner_image.height = _C["banner_height"]
        else:
            self._banner_image.source = ""
            self._banner_image.height = 0

        # Title + color
        if self.winner == "USER":
            self._title_label.text = "Victory!"
            self._title_label.color = _C["title_color_victory"]
        else:
            self._title_label.text = "Defeat"
            self._title_label.color = _C["title_color_defeat"]

        # Heroines played
        self._heroines_label.text = f"Heroines Played: {self.heroines_played}"

        # Base reward (total minus heroine bonus)
        heroine_bonus = self.heroines_played * 25
        base_reward = self.currency_earned - heroine_bonus

        result_label = {
            "win": "Win",
            "loss": "Loss",
            "forfeit": "Forfeit",
        }.get(self.match_result, self.match_result.capitalize())

        self._base_lbl_left.text = f"Base Reward ({result_label}):"
        self._base_lbl_right.text = str(base_reward)

        self._heroine_lbl_left.text = f"Heroine Bonus ({self.heroines_played} x 25):"
        self._heroine_lbl_right.text = str(heroine_bonus)

        self._total_lbl_left.text = "Total Earned:"
        self._total_lbl_right.text = str(self.currency_earned)

        # Item award
        if self.item_awarded:
            name = self.item_awarded.get("item_name", "Item")
            self._item_award_label.text = f"* Bonus: {name} earned!"
            self._item_award_label.height = _C["stat_height"]
        elif self.series_item_awarded:
            sname = self.series_item_awarded.get("series_name", "")
            sid = self.series_item_awarded.get("item_id", "")
            # Extract the letter from item_id (e.g. series_a_y → Y)
            letter = sid.rsplit("_", 1)[-1].upper() if sid else "?"
            self._item_award_label.text = f"* Found: {letter} ({sname}) — Secret Item!"
            self._item_award_label.height = _C["stat_height"]
        else:
            self._item_award_label.text = ""
            self._item_award_label.height = 0

        # Secret completion notification
        secrets = getattr(self, "secrets_completed", None)
        if secrets:
            from secrets_data import get_secret_by_id
            names = []
            for sid in secrets:
                sdef = get_secret_by_id(sid)
                if sdef:
                    names.append(f"{sdef.name}")
            if names:
                self._secret_label.text = f"* Secret Discovered: {', '.join(names)}!"
                self._secret_label.height = _C["stat_height"]
            else:
                self._secret_label.text = ""
                self._secret_label.height = 0
        else:
            self._secret_label.text = ""
            self._secret_label.height = 0

        # Match stats section
        self._refresh_match_stats()

    def _refresh_match_stats(self):
        """Populate the match stats section from self.match_data, or hide it."""
        md = getattr(self, "match_data", None)
        if not md:
            self._stats_divider.height = 0
            self._stats_header.height = 0
            self._stats_turns_label.height = 0
            self._stats_turns_label.text = ""
            self._stats_opp_label.height = 0
            self._stats_opp_label.text = ""
            self._stats_mana_label.height = 0
            self._stats_mana_label.text = ""
            self._stats_cards_scroll.height = 0
            self._stats_cards_layout.clear_widgets()
            return

        # Show the section
        self._stats_divider.text = "--------------------"
        self._stats_divider.height = _C["divider_height"]
        self._stats_header.height = _C["section_header_height"]

        # Deck name + W/L header
        deck_name = getattr(self, "deck_name", "") or "Unknown Deck"
        wl = getattr(self, "deck_wl", None) or {}
        w = wl.get("wins", 0)
        l = wl.get("losses", 0)
        f = wl.get("forfeits", 0)
        pct = wl.get("winrate_pct", 0.0)
        self._stats_header.text = f"{deck_name}  ·  {w}W - {l}L - {f}F  |  {pct}%"

        # Turns played
        turns = md.get("turns_played", 0)
        self._stats_turns_label.text = f"Turns Played: {turns}"
        self._stats_turns_label.height = _C["match_stats_row_height"]

        # Opponent heroines
        opp_heroines = md.get("opponent_heroines", [])
        opp_text = ", ".join(opp_heroines) if opp_heroines else "(none)"
        self._stats_opp_label.text = f"Opponent Heroines: {opp_text}"
        self._stats_opp_label.height = _C["match_stats_row_height"]

        # End-state mana
        end_state = md.get("end_state", {})
        mana_base = end_state.get("mana_base", {})
        mana_parts = []
        for color in ("WHITE", "BLACK", "BLUE", "GREEN", "PINK"):
            val = int(mana_base.get(color, 0))
            if val > 0:
                mana_parts.append(f"{color[0]}{val}")
        mana_text = " / ".join(mana_parts) if mana_parts else "none"
        self._stats_mana_label.text = f"Ending Mana: {mana_text}"
        self._stats_mana_label.height = _C["match_stats_row_height"]

        # Cards played list
        self._stats_cards_layout.clear_widgets()
        cards_played = md.get("cards_played", [])
        if cards_played:
            sorted_cards = sorted(cards_played, key=lambda c: (c.get("turn", 0), c.get("name", "")))
            for cp in sorted_cards:
                name = cp.get("name", "?")
                turn = cp.get("turn", "?")
                ctype = cp.get("type", "")
                row_label = Label(
                    text=f"  T{turn} · {name} ({ctype})",
                    font_name=FONT_REG,
                    font_size=_C["match_stats_font_size"],
                    color=_C["match_stats_color"],
                    size_hint_y=None,
                    height=_C["match_stats_row_height"],
                    halign="left",
                    valign="middle",
                )
                row_label.bind(size=row_label.setter("text_size"))
                self._stats_cards_layout.add_widget(row_label)

            visible_rows = min(len(cards_played), 6)
            self._stats_cards_scroll.height = visible_rows * _C["match_stats_row_height"]
        else:
            empty_label = Label(
                text="  (no cards played)",
                font_name=FONT_REG,
                font_size=_C["match_stats_font_size"],
                color=_C["match_stats_color"],
                size_hint_y=None,
                height=_C["match_stats_row_height"],
                halign="left",
                valign="middle",
            )
            empty_label.bind(size=empty_label.setter("text_size"))
            self._stats_cards_layout.add_widget(empty_label)
            self._stats_cards_scroll.height = _C["match_stats_row_height"]

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def on_enter(self, *args):
        """Called when the screen is entered -- refresh all labels with current data."""
        super().on_enter(*args)
        self._refresh_ui()

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    def _on_continue(self, *args):
        if self.manager:
            # If a return screen is set (e.g. by tournament), navigate there
            target = getattr(self, "_return_screen", None)
            if target:
                self._return_screen = None  # clear for next time
                self.manager.current = target
            else:
                # Always return to the main menu after a match (SP, MP, or
                # Local Skirmish) — never drop the player into the SP menu.
                self.manager.current = "menu"
