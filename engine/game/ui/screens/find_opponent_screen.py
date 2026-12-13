"""Find Opponent screen - region map (MINIMAL: background + back button only).
    
Built piece by piece. Currently just renders the background art, back button,
and region title. Headshots will come in a later step.
"""
import json
import os
import sys
import xml.etree.ElementTree as ET
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from game.ui.menu_button import SfxButton as Button
from kivy.uix.relativelayout import RelativeLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.popup import Popup
from kivy.uix.image import Image
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from load_player_decks import load_grouped_decks

_project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from card_economy import (
    get_defeated_count,
    get_match_rewards_summary,
    get_deck_heroines,
    is_opponent_unlocked,
    is_boss_opponent,
    REGION_DISPLAY_NAMES,
    REGION_ORDER,
    is_region_complete,
    get_region_progress,
    get_max_secret_streak,
)
from unlockables_data import get_equipped_cardback_path
from load_player_decks import load_ai_default_decks
from game.ui.layouts.find_opponent_screen_layout import FIND_OPPONENT_SCREEN_LAYOUT
import game_assets

def _load_opponents():
    try:
        raw = game_assets.ai_opponents_bytes()
        data = json.loads(raw)
        opponents = data.get("opponents", [])
        ai_deck_ids = {d["deck_id"] for d in load_ai_default_decks()}
        filtered = [o for o in opponents if str(o.get("deck_id")) in ai_deck_ids]
        dropped = len(opponents) - len(filtered)
        if dropped > 0:
            print(f"[FindOpponentScreen] Skipped {dropped} opponents with missing/invalid AI deck IDs.")
        return filtered
    except Exception as e:
        print(f"[FindOpponentScreen] Could not load opponents: {e}")
        return []


def _load_heroine_names():
    names = {}
    try:
        root = ET.fromstring(game_assets.card_db_bytes())
        for card in root.findall("card"):
            if card.findtext("card_type", "").upper() == "HEROINE":
                try:
                    num = int(card.findtext("card_number", "0"))
                    names[num] = card.findtext("name", f"Card {num}")
                except ValueError:
                    pass
    except Exception as e:
        print(f"[FindOpponentScreen] Could not load card names: {e}")
    return names


# --- Deck Picker Popup (reused from working backup) ---

class _DeckPickerPopup(Popup):
    def __init__(self, on_selected, mode_filter=None, onCreateNewDeck=None,
                 onCreateNewDeckWizard=None, **kwargs):
        kwargs.setdefault("title", "Select Your Deck")
        kwargs.setdefault("size_hint", (0.7, 0.75))
        super().__init__(**kwargs)
        self._on_selected = on_selected
        self._on_create_new_deck = onCreateNewDeck
        self._on_create_new_deck_wizard = onCreateNewDeckWizard
        grouped = load_grouped_decks(mode_filter=mode_filter)
        grid = GridLayout(cols=1, spacing=6, size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))
        # Proportionally sized heights relative to the popup (0.75 of screen height ~810px on 1080p)
        _btn_h = 56
        _lbl_h = 38
        # Create New Deck button at the top
        create_btn = Button(
            text="[b]+  Create New Deck[/b]",
            size_hint_y=None, height=_btn_h,
            markup=True,
            background_color=(0.35, 0.25, 0.50, 1.0),
            color=(1.0, 0.95, 0.85, 1.0),
        )
        create_btn.bind(on_release=self._handle_create_new_deck)
        grid.add_widget(create_btn)
        # New Deck Wizard button — only rendered when the caller supplies the
        # callback. This picker is single-player in the find-opponent flow, so
        # the callback is intentionally not wired here (the wizard is MP-only).
        if self._on_create_new_deck_wizard is not None:
            wizard_btn = Button(
                text="[b]+  New Deck Wizard[/b]",
                size_hint_y=None, height=_btn_h,
                markup=True,
                background_color=(0.24, 0.38, 0.24, 1.0),
                color=(0.95, 1.0, 0.90, 1.0),
            )
            wizard_btn.bind(on_release=self._handle_create_new_deck_wizard)
            grid.add_widget(wizard_btn)
        grid.add_widget(Label(text="Player-Created Decks", size_hint_y=None, height=_lbl_h, bold=True))
        if grouped["player"]:
            for deck in grouped["player"]:
                btn = Button(text=f"{deck['deck_name']}  (ID: {deck['deck_id']})", size_hint_y=None, height=_btn_h)
                btn.bind(on_release=lambda inst, d=deck: self._pick(d))
                grid.add_widget(btn)
        else:
            grid.add_widget(Label(text="(none yet)", size_hint_y=None, height=30))
        grid.add_widget(Label(text="Default Decks", size_hint_y=None, height=_lbl_h, bold=True))
        for deck in grouped["default"]:
            readonly = " (Read Only)" if deck.get("is_readonly") else ""
            btn = Button(text=f"{deck['deck_name']}  (ID: {deck['deck_id']}){readonly}", size_hint_y=None, height=_btn_h)
            btn.bind(on_release=lambda inst, d=deck: self._pick(d))
            grid.add_widget(btn)
        scroll = ScrollView()
        scroll.add_widget(grid)
        layout = BoxLayout(orientation="vertical", spacing=6, padding=6)
        layout.add_widget(scroll)
        cancel = Button(text="Cancel", size_hint_y=None, height=48)
        cancel.bind(on_release=self.dismiss)
        layout.add_widget(cancel)
        self.content = layout

    def _pick(self, deck):
        self.dismiss()
        self._on_selected(deck)

    def _handle_create_new_deck(self, _instance):
        self.dismiss()
        if self._on_create_new_deck:
            self._on_create_new_deck()

    def _handle_create_new_deck_wizard(self, _instance):
        self.dismiss()
        if self._on_create_new_deck_wizard:
            self._on_create_new_deck_wizard()


# --- Opponent Detail Popup ---

class _OpponentDetailPopup(Popup):
    """Modal popup showing opponent details, heroine preview, and Play/Back buttons."""

    def __init__(self, opponent, heroine_names, on_play, **kwargs):
        cfg = FIND_OPPONENT_SCREEN_LAYOUT
        popup_cfg = cfg["detail_popup"]
        kwargs.setdefault("title", "")
        kwargs.setdefault("size_hint", popup_cfg["size_hint"])
        kwargs.setdefault("auto_dismiss", True)
        kwargs.setdefault("background", "")
        kwargs.setdefault("separator_height", 0)
        kwargs.setdefault("background_color", (1.0, 0.75, 0.80, 1.0))  # pink fallback
        super().__init__(**kwargs)
        self._opponent = opponent
        self._heroine_names = heroine_names
        self._on_play = on_play

        # Background: try loading_screen.png, fallback to pink (set above)
        self._bg_image_path = game_assets.bg_art_path("loading_screen_bg.png")
        self._use_bg_image = os.path.exists(self._bg_image_path)
        if self._use_bg_image:
            self.background = self._bg_image_path
            self.background_color = (1, 1, 1, 1)

        root = BoxLayout(orientation="vertical", padding=popup_cfg["title_padding"], spacing=10)

        # Name
        name_cfg = cfg["detail_popup_name"]
        name_lbl = Label(
            text=opponent.get("name", "Unknown"),
            font_name=name_cfg["font_name"], font_size=name_cfg["font_size"],
            color=name_cfg["color"], halign=name_cfg["halign"],
            size_hint_y=name_cfg["size_hint_y"], bold=True,
        )
        name_lbl.bind(size=name_lbl.setter("text_size"))
        root.add_widget(name_lbl)

        # Times Defeated (replaces old Difficulty label)
        diff_cfg = cfg["detail_popup_difficulty"]
        opp_id = opponent.get("id", 0)
        defeated_count = get_defeated_count(opp_id)
        defeated_lbl = Label(
            text=f"Defeated: {defeated_count} times",
            font_name=diff_cfg["font_name"], font_size=diff_cfg["font_size"],
            color=diff_cfg["color"], halign=diff_cfg["halign"],
            size_hint_y=diff_cfg["size_hint_y"],
        )
        defeated_lbl.bind(size=defeated_lbl.setter("text_size"))
        root.add_widget(defeated_lbl)

        # Heroine cards
        hg_cfg = cfg["detail_popup_heroine_grid"]
        hc_cfg = cfg["detail_popup_heroine_card"]
        heroine_grid = GridLayout(
            cols=hg_cfg["cols"], spacing=hg_cfg["spacing"],
            size_hint_y=hg_cfg["size_hint_y"], padding=hg_cfg["padding"],
        )
        for card_num in get_deck_heroines(opponent.get("deck_id", "")):
            name = heroine_names.get(card_num, f"Card {card_num}")
            image_path = game_assets.card_art_path(f"card_{card_num:03d}.png")
            if not os.path.exists(image_path):
                image_path = get_equipped_cardback_path()
            cell = BoxLayout(orientation="vertical", padding=4, size_hint=(1, 1))
            card_img = Image(
                source=image_path, size_hint=(1, 0.85),
                allow_stretch=False, keep_ratio=True,
            )
            n = Label(
                text=name, size_hint_y=0.15,
                font_name=hc_cfg["font_name"], font_size=hc_cfg["font_size"],
                halign="center", valign="middle", color=hc_cfg["text_color"],
            )
            n.bind(size=n.setter("text_size"))
            cell.add_widget(card_img)
            cell.add_widget(n)
            heroine_grid.add_widget(cell)
        root.add_widget(heroine_grid)

        # Description
        desc_cfg = cfg["detail_popup_description"]
        desc_lbl = Label(
            text=opponent.get("description", ""),
            font_name=desc_cfg["font_name"], font_size=desc_cfg["font_size"],
            color=desc_cfg["color"], halign=desc_cfg["halign"],
            size_hint_y=desc_cfg["size_hint_y"],
        )
        desc_lbl.bind(size=desc_lbl.setter("text_size"))
        root.add_widget(desc_lbl)

        # Rewards breakdown + drop rates
        rew_cfg = cfg["detail_popup_rewards"]
        r = get_match_rewards_summary(opponent)
        difficulty = opponent.get("difficulty", "easy")
        if difficulty == "hard":
            drop_text = "Drop: Pack 15% | Gift: 12% (T3: 2%)"
        else:
            drop_text = "Drop: Pack 15% | Gift: 10%"
        if r["already_defeated"]:
            reward_text = (
                f"Win: {r['max_win_total']}  |  Loss: {r['loss_total']}\n"
                f"{drop_text}"
            )
        else:
            reward_text = (
                f"Win: {r['max_win_total']}  |  Loss: {r['loss_total']}  "
                f"+ First: {r['first_defeat_bonus']}\n"
                f"{drop_text}"
            )
        rewards_lbl = Label(
            text=reward_text,
            font_name=rew_cfg["font_name"], font_size=rew_cfg["font_size"],
            color=rew_cfg["color"], halign=rew_cfg["halign"],
            size_hint_y=rew_cfg["size_hint_y"],
        )
        rewards_lbl.bind(size=rewards_lbl.setter("text_size"))
        root.add_widget(rewards_lbl)

        # Buttons
        br_cfg = cfg["detail_popup_button_row"]
        btn_cfg = cfg["detail_popup_button"]
        button_row = BoxLayout(
            orientation="horizontal",
            size_hint_y=br_cfg["size_hint_y"],
            spacing=br_cfg["spacing"], padding=br_cfg["padding"],
        )
        self._play_btn = Button(
            text="", font_name=btn_cfg["font_name"], font_size=btn_cfg["font_size"],
        )
        opp_id = opponent.get("id", 0)
        if not is_opponent_unlocked(opp_id):
            batch = opponent.get("batch", 1)
            self._play_btn.text = f"Complete Batch {batch - 1} first to unlock"
            self._play_btn.disabled = True
            self._play_btn.background_color = btn_cfg["play_disabled_bg"]
            self._play_btn.color = btn_cfg["play_disabled_text"]
        else:
            self._play_btn.text = f"Play vs {opponent.get('name', '?')}"
            self._play_btn.disabled = False
            self._play_btn.background_color = btn_cfg["play_enabled_bg"]
            self._play_btn.color = btn_cfg["play_enabled_text"]
        self._play_btn.bind(on_release=self._handle_play)
        button_row.add_widget(self._play_btn)

        back_btn = Button(
            text="Back",
            font_name=btn_cfg["font_name"], font_size=btn_cfg["font_size"],
            background_color=btn_cfg["back_bg"], color=btn_cfg["back_text"],
        )
        back_btn.bind(on_release=self.dismiss)
        button_row.add_widget(back_btn)
        root.add_widget(button_row)

        self.content = root

    def _handle_play(self, _instance):
        self.dismiss()
        self._on_play()


# --- Main screen ---

class FindOpponentScreen(Screen):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._opponents = _load_opponents()
        self._heroine_names = _load_heroine_names()
        self._selected_opponent = None
        self._current_region_id = REGION_ORDER[0]
        self._headshot_widgets = {}
        self._build_ui()

    def set_region_id(self, region_id):
        if region_id in REGION_ORDER:
            self._current_region_id = region_id

    def _build_ui(self):
        cfg = FIND_OPPONENT_SCREEN_LAYOUT
        root = FloatLayout()

        # Background root colour
        with root.canvas.before:
            Color(*cfg["root"]["bg_rgba"])
            self._root_bg = Rectangle(size=root.size, pos=root.pos)
        root.bind(size=self._update_root_bg, pos=self._update_root_bg)

        # Main vertical layout
        main_layout = BoxLayout(
            orientation="vertical",
            padding=cfg["root"]["padding"],
            spacing=cfg["root"]["spacing"],
            size_hint=(1.0, 1.0),
        )

        # Top row: back button + region title
        title_cfg = cfg["title"]
        back_cfg = cfg["back_button"]
        top_row = BoxLayout(
            orientation="horizontal",
            size_hint_y=0.15,
            spacing=10, padding=[10, 6, 10, 6],
        )
        back_btn = Button(
            text="Back", size_hint_x=0.18,
            font_name=back_cfg["font_name"], font_size=back_cfg["font_size"],
            background_color=back_cfg["bg_color"], color=back_cfg["text_color"],
        )
        back_btn.bind(on_release=self.go_back)
        top_row.add_widget(back_btn)

        # Region title label (wrapped in BoxLayout to nudge it down 15px)
        title_wrap = BoxLayout(orientation="vertical", padding=[0, 15, 0, 0])
        self._region_title = Label(
            text=REGION_DISPLAY_NAMES.get(self._current_region_id, ""),
            font_name=title_cfg["font_name"], font_size=title_cfg["font_size"],
            bold=title_cfg.get("bold", True), color=title_cfg["color"], halign="center",
        )
        self._region_title.bind(size=self._region_title.setter("text_size"))
        title_wrap.add_widget(self._region_title)
        top_row.add_widget(title_wrap)
        top_row.add_widget(BoxLayout(size_hint_x=0.18))  # spacer for symmetry
        main_layout.add_widget(top_row)

        # Region art area — FloatLayout with region map background + headshots
        self._region_container = FloatLayout()
        self._region_container.bind(size=self._update_region_bg, pos=self._update_region_bg)
        main_layout.add_widget(self._region_container)

        # Headshots are rebuilt in on_enter based on current region

        # Region progress label
        progress_cfg = cfg["region_progress"]
        self._region_progress_label = Label(
            text="0/0 defeated",
            font_name=progress_cfg["font_name"], font_size=progress_cfg["font_size"],
            color=progress_cfg["color"], halign=progress_cfg["halign"],
            size_hint_y=progress_cfg.get("size_hint_y", 0.05),
        )
        self._region_progress_label.bind(size=self._region_progress_label.setter("text_size"))
        main_layout.add_widget(self._region_progress_label)

        # Streak asterisk indicator (bottom-right, subtle)
        self._streak_label = Label(
            text="",
            font_name=game_assets.font_path("Neuton-Regular.ttf"), font_size="28sp",
            size_hint=(0.04, None), height=36,
            pos_hint={'right': 0.99, 'y': 0.005},
            color=(0.55, 0.52, 0.60, 0.6),
            halign="right", valign="bottom",
        )
        root.add_widget(self._streak_label)

        root.add_widget(main_layout)
        self.add_widget(root)

    def _build_headshot(self, opp_id):
        """Add a headshot for the given opponent ID to the region container."""
        cfg = FIND_OPPONENT_SCREEN_LAYOUT
        hs_cfg = cfg["headshot"]
        size_hint = hs_cfg["size_hint"]

        # Headshot path: card_art/SP/HS/Headshot{opp_id:02d}.png
        headshot_dir = cfg.get("headshot_dir", game_assets.card_art_path("SP/HS"))
        headshot_filename = f"Headshot{opp_id:02d}.png"
        icon_path = os.path.join(headshot_dir, headshot_filename)
        if not os.path.exists(icon_path):
            icon_path = ""

        # Position from config for this opponent in the current region
        region_positions = cfg["headshot_positions"].get(self._current_region_id, {})
        pos = region_positions.get(opp_id, {})

        # Clickable container: RelativeLayout with Image + transparent Button overlay
        container = RelativeLayout(
            size_hint=size_hint,
            pos_hint=pos,
        )

        if icon_path:
            img = Image(
                source=icon_path,
                size_hint=(1, 1),
                pos=(0, 0),
                allow_stretch=True,
                keep_ratio=True,
            )
        else:
            # Fallback: coloured circle with initials
            from kivy.graphics import Color as GfxColor, RoundedRectangle
            img = Image(size_hint=(1, 1), pos=(0, 0))
            # Defer circle drawing until container has a size
            def _draw_fallback_circle(inst, _v):
                inst.canvas.before.clear()
                sz = inst.size
                if sz[0] <= 0 or sz[1] <= 0:
                    return
                with inst.canvas.before:
                    GfxColor(*hs_cfg.get("bg_color", (0.3, 0.3, 0.4)),
                             hs_cfg.get("bg_opacity", 1.0))
                    RoundedRectangle(size=sz, pos=(0, 0), radius=[sz[0] / 8])
            img.bind(size=_draw_fallback_circle)
            Clock.schedule_once(lambda dt: _draw_fallback_circle(img, None))
            initials = f"{opp_id:02d}"
            lbl = Label(
                text=initials,
                font_name=hs_cfg.get("initials_font_name", game_assets.font_path("Neuton-Bold.ttf")),
                font_size=hs_cfg.get("initials_font_size", "36sp"),
                color=hs_cfg.get("initials_color", (1, 1, 1, 1)),
                bold=True, size_hint=(1, 1), pos=(0, 0),
                halign="center", valign="middle",
            )
            lbl.bind(size=lbl.setter("text_size"))
            img.add_widget(lbl)
        container.add_widget(img)

        # Cleared opponents carry the shield stamp over the portrait. Added
        # before the click overlay so the transparent button stays on top.
        if get_defeated_count(opp_id) > 0:
            stamp_cfg = hs_cfg.get("defeated_stamp", {})
            container.add_widget(Image(
                source=stamp_cfg.get(
                    "source", game_assets.card_art_path("flats/pngs/Defeated.png"),
                ),
                size_hint=stamp_cfg.get("size_hint", (0.78, 0.78)),
                pos_hint=stamp_cfg.get(
                    "pos_hint", {"center_x": 0.5, "center_y": 0.5},
                ),
                allow_stretch=True,
                keep_ratio=True,
                opacity=stamp_cfg.get("opacity", 0.95),
            ))

        # Transparent click overlay
        click_btn = Button(
            size_hint=(1, 1), pos=(0, 0),
            background_normal="", background_color=(0, 0, 0, 0), text="",
        )
        click_btn.bind(on_release=lambda _inst, oid=opp_id: self._on_headshot_click(oid))
        container.add_widget(click_btn)

        # Name label below the headshot — fixed pixel width, centered via
        # negative-x offset so it can be wider than the headshot container.
        opponent = next((o for o in self._opponents if o.get("id") == opp_id), None)
        opp_name = opponent.get("name", "Unknown") if opponent else "Unknown"
        name_cfg_width = hs_cfg["name_label_width"]
        name_color = hs_cfg.get("name_label_color_by_region", {}).get(
            self._current_region_id, hs_cfg["name_label_color"]
        )
        name_lbl = Label(
            text=opp_name,
            font_name=hs_cfg["name_label_font_name"],
            font_size=hs_cfg["name_label_font_size"],
            color=name_color,
            size_hint=(None, None), width=name_cfg_width,
            halign="center", valign="middle",
        )
        name_lbl.text_size = (name_cfg_width, None)
        name_lbl.texture_update()
        name_lbl.size = (name_cfg_width, name_lbl.texture_size[1] + 4)
        # Center below container — negative x when label wider than headshot
        name_lbl.x = (container.width - name_cfg_width) / 2
        name_lbl.y = -name_lbl.height - 4
        # Reposition on container resize
        def _repos_name_lbl(*_args):
            name_lbl.x = (container.width - name_cfg_width) / 2
            name_lbl.y = -name_lbl.height - 4
        container.bind(size=_repos_name_lbl, pos=_repos_name_lbl)
        container.add_widget(name_lbl)

        if is_boss_opponent(opp_id):
            self._add_boss_badge(container, hs_cfg)

        self._region_container.add_widget(container)
        self._headshot_widgets[opp_id] = container

    def _add_boss_badge(self, container, hs_cfg):
        """Float a small 'BOSS' pill above a regional boss's headshot.

        Rides on the container's size binding, so it stays centred after a
        window resize or a region rebuild, mirroring the name label below. It sits
        outside the portrait so the
        click overlay underneath stays fully tappable.
        """
        from kivy.graphics import Color as GfxColor, Line, RoundedRectangle

        bcfg = hs_cfg.get("boss_badge", {})
        radius = bcfg.get("radius", 6)
        pad_x = bcfg.get("padding_x", 8)
        pad_y = bcfg.get("padding_y", 2)

        badge = Label(
            text=bcfg.get("text", "BOSS"),
            font_name=bcfg.get("font_name", game_assets.font_path("Neuton-Bold.ttf")),
            font_size=bcfg.get("font_size", "20sp"),
            bold=True,
            color=bcfg.get("color", (1.0, 0.86, 0.45, 1.0)),
            size_hint=(None, None),
            halign="center", valign="middle",
        )
        badge.texture_update()
        tex_w, tex_h = badge.texture_size
        badge.size = (tex_w + 2 * pad_x, tex_h + 2 * pad_y)
        badge.text_size = badge.size

        with badge.canvas.before:
            GfxColor(*bcfg.get("bg_color", (0.16, 0.10, 0.24, 0.92)))
            pill = RoundedRectangle(radius=[radius])
        with badge.canvas.after:
            GfxColor(*bcfg.get("border_color", (0.85, 0.70, 0.35, 0.9)))
            outline = Line(
                rounded_rectangle=(0, 0, 0, 0, radius),
                width=bcfg.get("border_width", 1.5),
            )

        def _sync_pill(*_args):
            pill.pos = badge.pos
            pill.size = badge.size
            outline.rounded_rectangle = (
                badge.x, badge.y, badge.width, badge.height, radius,
            )

        badge.bind(pos=_sync_pill, size=_sync_pill)
        _sync_pill()

        inset = bcfg.get("edge_inset", 2)

        def _place_badge(*_args):
            badge.center_x = container.width / 2
            badge.y = container.height + inset

        container.bind(size=_place_badge)
        _place_badge()
        container.add_widget(badge)

    def _on_headshot_click(self, opp_id):
        """Open the detail popup for the given opponent ID."""
        opponent = next((o for o in self._opponents if o.get("id") == opp_id), None)
        if opponent is None:
            return
        self._selected_opponent = opponent
        popup = _OpponentDetailPopup(
            opponent=opponent,
            heroine_names=self._heroine_names,
            on_play=self._open_deck_picker,
        )
        popup.open()

    def _update_root_bg(self, instance, *_args):
        self._root_bg.size = instance.size
        self._root_bg.pos = instance.pos

    def _rebuild_headshots(self):
        """Clear old headshots and build new ones for the current region."""
        cfg = FIND_OPPONENT_SCREEN_LAYOUT
        region_positions = cfg["headshot_positions"].get(self._current_region_id, {})
        opp_ids = sorted(region_positions.keys())
        # Remove old headshot widgets
        for wid in list(self._headshot_widgets.values()):
            self._region_container.remove_widget(wid)
        self._headshot_widgets.clear()
        # Build new ones
        for opp_id in opp_ids:
            self._build_headshot(opp_id)

    def on_enter(self):
        """Update title, background, headshots, and progress when entering the screen."""
        self._region_title.text = REGION_DISPLAY_NAMES.get(self._current_region_id, "")
        self._load_region_background()
        self._rebuild_headshots()
        self._update_region_progress()
        self._update_streak_indicator()

    def _load_region_background(self):
        """Set the region map art as the _region_container background."""
        cfg = FIND_OPPONENT_SCREEN_LAYOUT
        map_cfg = cfg["region_map"]
        bg_path = map_cfg["backgrounds"].get(
            self._current_region_id, map_cfg["default_background"]
        )
        if not os.path.exists(bg_path):
            bg_path = map_cfg["default_background"]

        # Clear old background, draw new one
        self._region_container.canvas.before.clear()
        with self._region_container.canvas.before:
            Color(1, 1, 1, 1)
            self._region_bg_rect = Rectangle(
                source=bg_path,
                size=self._region_container.size,
                pos=self._region_container.pos,
            )
        # Ensure it follows container resize
        self._update_region_bg(self._region_container)

    def _update_region_bg(self, instance, *_args):
        if hasattr(self, "_region_bg_rect") and self._region_bg_rect is not None:
            self._region_bg_rect.size = instance.size
            self._region_bg_rect.pos = instance.pos

    def _update_region_progress(self):
        if not hasattr(self, "_region_progress_label") or self._region_progress_label is None:
            return
        defeated, total = get_region_progress(self._current_region_id)
        suffix = "  (Complete!)" if is_region_complete(self._current_region_id) else ""
        self._region_progress_label.text = f"Region progress: {defeated}/{total} defeated{suffix}"

    def _update_streak_indicator(self):
        """Show asterisks for active secret streaks (bottom-right corner)."""
        if not hasattr(self, "_streak_label") or self._streak_label is None:
            return
        streak = get_max_secret_streak()
        if streak > 0:
            self._streak_label.text = "*" * streak
        else:
            self._streak_label.text = ""

    def _open_deck_picker(self, _instance=None):
        popup = _DeckPickerPopup(
            on_selected=self._launch_match,
            mode_filter="sp",
            onCreateNewDeck=self._navigate_to_deckbuilder,
        )
        popup.open()

    def _navigate_to_deckbuilder(self):
        deckbuilder = self.manager.get_screen("deckbuilder")
        deckbuilder._source_screen = "find_opponent"  # signals single-player mode
        self.manager.current = "deckbuilder"

    def _launch_match(self, player_deck):
        if not self._selected_opponent:
            return
        cardgame = self.manager.get_screen("cardgame")
        cardgame.selected_deck = player_deck
        cardgame.opponent_deck_id = self._selected_opponent["deck_id"]
        cardgame.current_ai_opponent_id = self._selected_opponent.get("id", 0)
        cardgame.current_ai_opponent_data = self._selected_opponent
        cardgame._opponent_defeat_recorded = False
        cardgame.game_mode = "ai"
        cardgame.game_context.game_mode = "ai"
        # A world-map match is never a tournament match; the flag is sticky
        # otherwise, and would suppress boss powers after any tournament.
        cardgame._tournament_mode = False
        self.manager.current = "cardgame"

    def go_back(self, _instance):
        target = "single_player_menu"
        if self.manager and self.manager.has_screen("world_preview"):
            target = "world_preview"
        self.manager.current = target
