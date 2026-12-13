"""Quests screen - daily and achievement quest display."""
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.clock import Clock
from kivy.graphics import Color, RoundedRectangle

from card_economy import (
    get_today_daily_quests,
    BASE_QUESTS,
    load_player_progress,
    refresh_daily_quests_if_needed,
    claim_quest_reward,
    get_active_repeatable_quests,
    claim_repeatable_quest,
)
from game.ui.layouts.quests_screen_layout import QUESTS_SCREEN_LAYOUT


class QuestsScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._cfg = QUESTS_SCREEN_LAYOUT
        self._filter_mode = "all"  # all | in_progress | not_started | completed
        self._filter_buttons = {}
        self._build_ui()

    # ------------------------------------------------------------------
    # Build UI — called once; refreshed on on_enter
    # ------------------------------------------------------------------

    def _build_ui(self):
        cfg = self._cfg
        root = FloatLayout()

        # --- Background ---
        bg_cfg = cfg["background"]
        background = Image(
            source=bg_cfg["source"],
            pos_hint=bg_cfg["pos_hint"],
            size_hint=bg_cfg["size_hint"],
            allow_stretch=bg_cfg["allow_stretch"],
            keep_ratio=bg_cfg["keep_ratio"],
        )
        root.add_widget(background)

        # --- Title ---
        title_area = cfg["title_area"]
        title_cfg = cfg["title"]
        title = Label(
            text=title_cfg["text"],
            font_size=title_cfg["font_size"],
            font_name=title_cfg["font_name"],
            color=title_cfg["color"],
            pos_hint=title_area["pos_hint"],
            size_hint=title_area["size_hint"],
            halign="center",
            valign="middle",
        )
        root.add_widget(title)

        # --- Currency label ---
        curr_area = cfg["currency_bar_area"]
        curr_cfg = cfg["currency_label"]
        self._currency_label = Label(
            text="",
            font_size=curr_cfg["font_size"],
            font_name=curr_cfg["font_name"],
            color=curr_cfg["color"],
            pos_hint=curr_area["pos_hint"],
            size_hint=curr_area["size_hint"],
            halign="center",
            valign="middle",
        )
        root.add_widget(self._currency_label)

        # --- Filter bar (All / In-Progress / Completed) ---
        filter_area = cfg["filter_bar_area"]
        filter_cfg = cfg["filter_button"]
        filter_bar = BoxLayout(
            orientation="horizontal",
            pos_hint=filter_area["pos_hint"],
            size_hint=filter_area["size_hint"],
            spacing=filter_cfg["spacing"],
        )
        for mode_key, label in [("all", "All"), ("in_progress", "Active"), ("not_started", "New"), ("completed", "Done")]:
            btn = Button(
                text=label,
                font_size=filter_cfg["font_size"],
                font_name=filter_cfg["font_name"],
                size_hint_x=filter_cfg["size_hint_x"],
                background_normal="",
            )
            btn.bind(on_release=lambda inst, m=mode_key: self._set_filter(m))
            filter_bar.add_widget(btn)
            self._filter_buttons[mode_key] = btn
        self._update_filter_buttons()
        root.add_widget(filter_bar)

        # --- Scrollable quest list ---
        list_area = cfg["quest_list_area"]
        scroll_cfg = cfg["scroll_view"]
        scroll = ScrollView(
            pos_hint=list_area["pos_hint"],
            size_hint=list_area["size_hint"],
            bar_width=scroll_cfg["bar_width"],
            scroll_type=scroll_cfg["scroll_type"],
            do_scroll_x=scroll_cfg["do_scroll_x"],
            do_scroll_y=scroll_cfg["do_scroll_y"],
        )
        grid_cfg = cfg["quest_grid"]
        self._quest_grid = GridLayout(
            cols=grid_cfg["cols"],
            spacing=grid_cfg["spacing"],
            size_hint_y=None,
            padding=grid_cfg["padding"],
        )
        self._quest_grid.bind(minimum_height=self._quest_grid.setter("height"))
        scroll.add_widget(self._quest_grid)
        root.add_widget(scroll)

        # --- Back button ---
        back_area = cfg["back_button_area"]
        back_cfg = cfg["back_button"]
        back_btn = Button(
            text="Back",
            font_size=back_cfg["font_size"],
            font_name=back_cfg["font_name"],
            background_normal="",
            background_color=back_cfg["bg_color"],
            color=back_cfg["text_color"],
            pos_hint=back_area["pos_hint"],
            size_hint=back_area["size_hint"],
        )
        back_btn.bind(on_release=self.go_back)
        root.add_widget(back_btn)

        self.add_widget(root)

    def on_enter(self, *args):
        self._refresh()

    def _refresh(self):
        cfg = self._cfg
        self._quest_grid.clear_widgets()
        refresh_daily_quests_if_needed()
        progress = load_player_progress()
        curr_cfg = cfg["currency_label"]
        self._currency_label.text = "Currency: {}".format(progress["currency"])

        section_cfg = cfg["section_header"]
        mode = self._filter_mode

        dailies = get_today_daily_quests()
        if mode == "in_progress":
            dailies = [q for q in dailies if q["id"] not in progress["completed_quests"]
                       and progress["quest_progress"].get(q["id"], 0) > 0]
        elif mode == "not_started":
            dailies = [q for q in dailies if q["id"] not in progress["completed_quests"]
                       and progress["quest_progress"].get(q["id"], 0) == 0]
        elif mode == "completed":
            dailies = [q for q in dailies if q["id"] in progress["completed_quests"]]

        achievements = BASE_QUESTS
        if mode == "in_progress":
            achievements = [q for q in achievements if q["id"] not in progress["completed_quests"]
                            and progress["quest_progress"].get(q["id"], 0) > 0]
        elif mode == "not_started":
            achievements = [q for q in achievements if q["id"] not in progress["completed_quests"]
                            and progress["quest_progress"].get(q["id"], 0) == 0]
        elif mode == "completed":
            achievements = [q for q in achievements if q["id"] in progress["completed_quests"]]

        if dailies:
            self._add_section_header(u"\u2014 Today's Daily Quests \u2014")
            for quest in dailies:
                self._add_quest_row(quest, progress)

        # Repeatable quests — always shown (not affected by filter mode)
        repeatable = get_active_repeatable_quests(progress)
        if repeatable:
            self._add_section_header(u"\u2014 Repeatable Quests \u2014")
            for quest in repeatable:
                self._add_quest_row(quest, progress, is_repeatable=True)

        if achievements:
            self._add_section_header(u"\u2014 Achievement Quests \u2014")
            for quest in achievements:
                self._add_quest_row(quest, progress)

        if not dailies and not achievements and not repeatable:
            nr = cfg["quest_info"]
            empty = Label(
                text="No quests match this filter.",
                font_size=nr["font_size"],
                size_hint_y=None,
                height=cfg["quest_row"]["height"],
                color=nr["color"],
                halign="center",
                valign="middle",
            )
            self._quest_grid.add_widget(empty)

    def _add_section_header(self, text):
        cfg = self._cfg["section_header"]
        lbl = Label(
            text=text,
            bold=True,
            font_size=cfg["font_size"],
            size_hint_y=None,
            height=cfg["height"],
            color=cfg["color"],
        )
        self._quest_grid.add_widget(lbl)

    def _add_quest_row(self, quest, progress, is_repeatable=False):
        cfg = self._cfg
        qid = quest["id"]
        # Repeatable quests carry their own progress (merged by get_active_repeatable_quests)
        if is_repeatable:
            current = quest.get("progress", 0)
            # Repeatable quests are never "completed" in the traditional sense —
            # they show a claim button when progress >= target
            completed = False
        else:
            current = progress["quest_progress"].get(qid, 0)
            completed = qid in progress["completed_quests"]
        target = quest["target"]
        # Determine reward display text
        reward_type = quest.get("reward_type", "currency")
        if reward_type == "currency":
            reward_display = str(quest.get("reward", 0))
        elif reward_type == "gift":
            gift_id = quest.get("reward_id", "")
            quantity = quest.get("quantity", 1)
            if gift_id == "golden_key":
                name = "Golden Key"
            else:
                from gifts_data import get_gift_or_fallback
                gift = get_gift_or_fallback(gift_id)
                name = gift["name"] if gift else gift_id
            reward_display = f"{quantity}× {name}" if quantity > 1 else name
        else:
            reward_id = quest.get("reward_id", "")
            reward_display = reward_id if reward_id else reward_type

        row_cfg = cfg["quest_row"]
        # Card container — vertical so we stack info + progress bar
        card = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            height=row_cfg["height"],
            spacing=row_cfg["spacing"],
            padding=row_cfg["padding"],
        )

        # Card background
        card_bg = row_cfg.get("card_bg_color", (0.20, 0.17, 0.28, 0.70))
        card.bind(pos=lambda inst, v: self._draw_card_bg(inst, card_bg),
                   size=lambda inst, v: self._draw_card_bg(inst, card_bg))

        # --- Row 1: Info text (top) ---
        info_text = "[b]{}[/b]  \u2013  {}   |   Reward: {}".format(
            quest["name"], quest["description"], reward_display
        )
        info_cfg = cfg["quest_info"]
        info_lbl = Label(
            text=info_text,
            markup=True,
            font_size=info_cfg["font_size"],
            size_hint_y=0.5,
            color=info_cfg["color"],
            halign="left",
            valign="middle",
        )
        info_lbl.bind(size=info_lbl.setter("text_size"))
        card.add_widget(info_lbl)

        # --- Row 2: Progress bar + claim/status (bottom) ---
        bottom_row = BoxLayout(orientation="horizontal", size_hint_y=0.5, spacing=8)

        # Progress bar
        bar_cfg = cfg.get("progress_bar", {})
        progress_ratio = min(current / max(target, 1), 1.0) if not completed else 1.0
        bar = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=bar_cfg.get("height", 14),
            size_hint_x=bar_cfg.get("size_hint_x", 0.55),
        )
        fill_color = bar_cfg.get("fill_color", (0.549, 0.157, 0.784, 1.0))
        bg_color = bar_cfg.get("bg_color", (0.12, 0.10, 0.18, 0.80))

        def _draw_bar(inst, _v):
            try:
                from kivy.graphics import Color, Rectangle
                inst.canvas.before.clear()
                with inst.canvas.before:
                    Color(*bg_color)
                    Rectangle(pos=inst.pos, size=inst.size)
                    Color(*fill_color)
                    fill_w = inst.width * progress_ratio
                    Rectangle(pos=inst.pos, size=(fill_w, inst.height))
            except Exception:
                pass

        bar.bind(pos=_draw_bar, size=_draw_bar)
        Clock.schedule_once(lambda dt: _draw_bar(bar, None))
        bottom_row.add_widget(bar)

        # Progress text (X/Y)
        prog_cfg = cfg.get("progress_text", {})
        prog_lbl = Label(
            text="{}/{}".format(current, target),
            font_size=prog_cfg.get("font_size", 22),
            color=prog_cfg.get("color", (0.75, 0.70, 0.80, 1.0)),
            size_hint_x=0.17,
            halign="center",
            valign="middle",
        )
        bottom_row.add_widget(prog_lbl)

        # Claim button / status
        action_cfg = cfg["quest_action_label"]
        if completed:
            bottom_row.add_widget(Label(
                text="Done",
                size_hint_x=0.28,
                font_size=action_cfg["font_size"],
                color=action_cfg["color_completed"],
            ))
        elif current >= target:
            claim_cfg = cfg["claim_button"]
            claim_btn = Button(
                text="Claim!",
                size_hint_x=0.28,
                font_size=claim_cfg["font_size"],
                background_normal="",
                background_color=claim_cfg["bg_color"],
                color=claim_cfg["text_color"],
            )
            if is_repeatable:
                claim_btn.bind(on_release=lambda inst, q=quest: self._claim_repeatable(q))
            else:
                claim_btn.bind(on_release=lambda inst, q=quest: self._claim(q))
            bottom_row.add_widget(claim_btn)
        else:
            bottom_row.add_widget(Label(
                text="In Progress",
                size_hint_x=0.28,
                font_size=action_cfg["font_size"],
                color=action_cfg["color_in_progress"],
            ))

        card.add_widget(bottom_row)
        self._quest_grid.add_widget(card)

    def _draw_card_bg(self, instance, color):
        """Draw a rounded background rectangle on a quest card's canvas."""
        try:
            instance.canvas.before.clear()
            with instance.canvas.before:
                Color(*color)
                RoundedRectangle(pos=instance.pos, size=instance.size, radius=[8, 8, 8, 8])
        except Exception:
            pass

    def _claim_repeatable(self, quest):
        """Claim a repeatable quest reward (awards 50 currency, re-randomizes)."""
        slot_index = quest.get("slot_index", 0)
        result = claim_repeatable_quest(slot_index)
        if not result.get("already_claimed", True):
            print(f"[Quests] Claimed 50 currency from repeatable quest slot {slot_index}.")
            # Particle celebration at mouse cursor
            from kivy.core.window import Window
            from click_effect_burst import spawn_quest_celebration
            spawn_quest_celebration(pos=Window.mouse_pos)
        else:
            print(f"[Quests] Repeatable quest slot {slot_index} was not completable.")
        self._refresh()

    def _claim(self, quest):
        qid = quest["id"]
        result = claim_quest_reward(qid)
        if not result.get("already_claimed", True):
            # Show brief feedback for non-currency rewards
            rtype = result.get("reward_type", "currency")
            if rtype == "currency":
                print(f"[Quests] Claimed {result.get('reward_value', 0)} currency from quest {qid}.")
            else:
                print(f"[Quests] Unlocked {rtype}: {result.get('reward_value', '')} from quest {qid}.")
            # Particle celebration at mouse cursor
            from kivy.core.window import Window
            from click_effect_burst import spawn_quest_celebration
            spawn_quest_celebration(pos=Window.mouse_pos)
        self._refresh()

    def _set_filter(self, mode):
        self._filter_mode = mode
        self._update_filter_buttons()
        self._refresh()

    def _update_filter_buttons(self):
        cfg = self._cfg["filter_button"]
        for mode_key, btn in self._filter_buttons.items():
            if mode_key == self._filter_mode:
                btn.background_color = cfg["bg_active"]
                btn.color = cfg["text_active"]
            else:
                btn.background_color = cfg["bg_inactive"]
                btn.color = cfg["text_inactive"]

    def go_back(self, instance):
        self.manager.current = "progress_unlockables"
