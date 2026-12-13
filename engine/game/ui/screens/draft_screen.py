"""Mixer Bundle screen - card picking interface."""
import os
import xml.etree.ElementTree as ET

from kivy.uix.image import Image
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.graphics import Color, Rectangle
from card_economy import add_cards_to_collection, increment_quest_progress
from unlockables_data import get_equipped_cardback_path
from game.ui.layouts.draft_screen_layout import MIXER_PICK_LAYOUT
from game.ui.layout_config import RARITY_BUTTON_COLORS
import game_assets


class DraftScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._draft_state = None
        self._current_choices = []
        self._awarded_on_exit = False
        self._collection_counts = {}  # {card_number: owned_quantity}

        root_cfg = MIXER_PICK_LAYOUT["root"]
        title_cfg = MIXER_PICK_LAYOUT["title"]
        info_cfg = MIXER_PICK_LAYOUT["info"]
        row_cfg = MIXER_PICK_LAYOUT["choice_row"]
        col_cfg = MIXER_PICK_LAYOUT["choice_column"]
        image_cfg = MIXER_PICK_LAYOUT["card_image"]
        choice_btn_cfg = MIXER_PICK_LAYOUT["choice_button"]
        skip_cfg = MIXER_PICK_LAYOUT["skip_button"]

        layout = BoxLayout(
            orientation="vertical",
            padding=root_cfg["padding"],
            spacing=root_cfg["spacing"],
        )

        # Purple background
        with layout.canvas.before:
            Color(0.38, 0.20, 0.45, 1.0)  # deep purple
            self._bg_rect = Rectangle(size=layout.size, pos=layout.pos)
        layout.bind(
            size=lambda _inst, val: setattr(self._bg_rect, "size", val),
            pos=lambda _inst, val: setattr(self._bg_rect, "pos", val),
        )

        self.title_label = Label(
            text="Mixer Bundle - Choose Cards (0/15)",
            size_hint_y=title_cfg["size_hint_y"],
            font_name=title_cfg["font_name"],
            font_size=title_cfg["font_size"],
            bold=True,
        )
        layout.add_widget(self.title_label)

        self.info_label = Label(
            text="Start a Mixer Bundle from the Store screen.",
            size_hint_y=info_cfg["size_hint_y"],
            font_name=info_cfg["font_name"],
            font_size=info_cfg["font_size"],
        )
        layout.add_widget(self.info_label)

        self.choice_row = BoxLayout(
            orientation="horizontal",
            size_hint_y=row_cfg["size_hint_y"],
            spacing=row_cfg["spacing"],
        )
        self.choice_images = []
        self.choice_buttons = []
        for _ in range(3):
            choice_column = BoxLayout(orientation="vertical", spacing=col_cfg["spacing"])

            card_image = Image(
                source=get_equipped_cardback_path(),
                allow_stretch=True,
                keep_ratio=True,
                size_hint_y=image_cfg["size_hint_y"],
            )
            self.choice_images.append(card_image)
            choice_column.add_widget(card_image)

            btn = Button(
                text="-",
                disabled=True,
                size_hint_y=choice_btn_cfg["size_hint_y"],
                background_normal="",
                background_down="",
                background_color=choice_btn_cfg["background_color"],
                color=choice_btn_cfg["text_color"],
                font_name=choice_btn_cfg["font_name"],
            )
            btn.bind(on_release=self._on_pick_pressed)
            self.choice_buttons.append(btn)
            choice_column.add_widget(btn)
            self.choice_row.add_widget(choice_column)
        layout.add_widget(self.choice_row)

        self.skip_btn = Button(
            text="Randomize and Skip to Summary",
            size_hint_y=skip_cfg["size_hint_y"],
            font_name=skip_cfg["font_name"],
        )
        self.skip_btn.bind(on_release=self.auto_pick_to_summary)
        layout.add_widget(self.skip_btn)

        self.add_widget(layout)

    def _load_collection_counts(self):
        """Parse collection.xml and build card_number -> owned_quantity map."""
        self._collection_counts = {}
        try:
            data = game_assets.read_collection_xml()
            root = ET.fromstring(data)
            for card_node in root.findall("card"):
                cn = int(card_node.get("card_number", "0") or "0")
                qty = int(card_node.get("quantity", "0") or "0")
                if cn > 0:
                    self._collection_counts[cn] = qty
        except Exception as e:
            print(f"[DraftScreen] Failed to load collection: {e}")

    def begin_draft(self, draft_state):
        """Initialize a new Mixer Bundle draft."""
        self._draft_state = draft_state
        self._awarded_on_exit = False
        self._load_collection_counts()
        self._refresh_choices()

    def on_enter(self, *args):
        super().on_enter(*args)

    def _auto_complete_remaining_picks(self):
        if not self._draft_state:
            return

        while not self._draft_state.is_complete():
            choices = self._draft_state.get_choices()
            if not choices:
                break
            first_choice = choices[0]
            selected = self._draft_state.pick_choice(first_choice.get("card_number"), choices)
            if selected is None:
                break

    def _award_if_needed(self):
        if self._awarded_on_exit or not self._draft_state:
            return

        picked_cards = list(getattr(self._draft_state, "picks", []) or [])
        if not picked_cards:
            return

        add_cards_to_collection(picked_cards)
        increment_quest_progress("draft_complete", 1)
        self._awarded_on_exit = True

    def on_leave(self, *args):
        """
        Safety net: if the player leaves Mixer before normal completion flow,
        auto-complete remaining picks and award cards to collection.
        """
        if not self._draft_state:
            return

        # Normal forward navigation into summary screen should not auto-award here.
        if self.manager and self.manager.current == "draft_result":
            return

        self._auto_complete_remaining_picks()
        self._award_if_needed()

    @staticmethod
    def _resolve_card_image(card: dict) -> str:
        image_source = card.get("picture") or ""
        if image_source and os.path.exists(image_source):
            return image_source
        return get_equipped_cardback_path()

    @staticmethod
    def _rarity_button_color(rarity: str):
        rarity = (rarity or "C").upper()
        return RARITY_BUTTON_COLORS.get(rarity, RARITY_BUTTON_COLORS["default"])

    def _refresh_choices(self):
        if not self._draft_state:
            return

        self._current_choices = self._draft_state.get_choices()
        current = len(self._draft_state.picks)
        total = self._draft_state.total_picks
        self.title_label.text = f"Mixer Bundle - Choose Cards ({current}/{total})"

        if self._draft_state.is_complete():
            self._finish_draft()
            return

        heroine_round = self._draft_state.heroine_round_index
        if heroine_round == len(self._draft_state.picks):
            self.info_label.text = "Heroine round! Choose one heroine."
        else:
            shared_rarity = self._current_choices[0].get("rarity", "?") if self._current_choices else "?"
            self.info_label.text = f"Choose one card. This round shares rarity {shared_rarity} (except lucky S+ spikes)."

        for index, btn in enumerate(self.choice_buttons):
            card_image = self.choice_images[index]
            if index >= len(self._current_choices):
                btn.text = "-"
                btn.disabled = True
                btn.card_number = None
                btn.background_color = MIXER_PICK_LAYOUT["choice_button"]["background_color"]
                card_image.source = get_equipped_cardback_path()
                continue
            card = self._current_choices[index]
            btn.card_number = int(card["card_number"])
            cnum = int(card["card_number"])
            owned = self._collection_counts.get(cnum, 0)
            btn.text = f"Choose {card['name']}\n{card['card_type']} / {card['rarity']}  |  Owned: {owned}"
            btn.background_color = self._rarity_button_color(card.get("rarity", "C"))
            btn.color = (1, 1, 1, 1)
            btn.disabled = False
            card_image.source = self._resolve_card_image(card)

    def _on_pick_pressed(self, button):
        if not self._draft_state:
            return
        number = getattr(button, "card_number", None)
        if number is None:
            return

        selected = self._draft_state.pick_choice(number, self._current_choices)
        if selected is None:
            return

        if self._draft_state.is_complete():
            self._finish_draft()
        else:
            self._refresh_choices()

    def _finish_draft(self):
        result_screen = self.manager.get_screen("draft_result")
        result_screen.set_results(self._draft_state.picks)
        self.manager.current = "draft_result"

    def auto_pick_to_summary(self, instance):
        if not self._draft_state:
            return

        while not self._draft_state.is_complete():
            self._current_choices = self._draft_state.get_choices()
            if not self._current_choices:
                break
            first_choice = self._current_choices[0]
            selected = self._draft_state.pick_choice(first_choice.get("card_number"), self._current_choices)
            if selected is None:
                break

        self._finish_draft()
