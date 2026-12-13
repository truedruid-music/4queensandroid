"""Mixer Bundle result screen - review picks and add them to collection."""
import os

from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.uix.popup import Popup
from card_economy import add_cards_to_collection, add_currency, increment_quest_progress, RARITY_REFUND_RATES
from unlockables_data import get_equipped_cardback_path
from game.ui.layouts.draft_result_screen_layout import MIXER_RESULT_LAYOUT


class DraftResultScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._draft_cards = []
        self._saved_to_collection = False

        root_cfg = MIXER_RESULT_LAYOUT["root"]
        title_cfg = MIXER_RESULT_LAYOUT["title"]
        summary_cfg = MIXER_RESULT_LAYOUT["summary"]
        scroll_cfg = MIXER_RESULT_LAYOUT["scroll"]
        grid_cfg = MIXER_RESULT_LAYOUT["grid"]
        confirm_cfg = MIXER_RESULT_LAYOUT["confirm_button"]
        back_cfg = MIXER_RESULT_LAYOUT["back_button"]

        layout = BoxLayout(
            orientation="vertical",
            padding=root_cfg["padding"],
            spacing=root_cfg["spacing"],
        )

        self.title = Label(
            text="Mixer Bundle Summary",
            font_name=title_cfg["font_name"],
            font_size=title_cfg["font_size"],
            bold=True,
            size_hint_y=title_cfg["size_hint_y"],
        )
        layout.add_widget(self.title)

        self.summary_label = Label(
            text="No Mixer Bundle complete yet.",
            size_hint_y=summary_cfg["size_hint_y"],
            font_name=summary_cfg["font_name"],
            font_size=summary_cfg["font_size"],
        )
        layout.add_widget(self.summary_label)

        self.scroll = ScrollView(size_hint_y=scroll_cfg["size_hint_y"])
        self.grid = GridLayout(cols=grid_cfg["cols"], spacing=grid_cfg["spacing"], size_hint_y=None)
        self.grid.bind(minimum_height=self.grid.setter("height"))
        self.scroll.add_widget(self.grid)
        layout.add_widget(self.scroll)

        self.confirm_btn = Button(
            text="Confirm and Add to Collection",
            size_hint_y=confirm_cfg["size_hint_y"],
            disabled=True,
            font_name=confirm_cfg["font_name"],
            font_size=confirm_cfg.get("font_size", "20sp"),
            background_normal=confirm_cfg.get("background_normal", ""),
            background_down=confirm_cfg.get("background_down", ""),
            background_color=confirm_cfg["background_color"],
            color=confirm_cfg["text_color"],
        )
        self.confirm_btn.bind(on_release=self.confirm_add)
        layout.add_widget(self.confirm_btn)

        back_btn = Button(
            text="Back to Single Player",
            size_hint_y=back_cfg["size_hint_y"],
            font_name=back_cfg["font_name"],
            font_size=back_cfg.get("font_size", "18sp"),
            background_normal=back_cfg.get("background_normal", ""),
            background_down=back_cfg.get("background_down", ""),
            background_color=back_cfg["background_color"],
            color=back_cfg["text_color"],
        )
        back_btn.bind(on_release=self.go_back)
        layout.add_widget(back_btn)

        self.add_widget(layout)

    @staticmethod
    def _type_order():
        return ["HEROINE", "ACTION", "ITEM", "EVENT", "CHARM"]

    @staticmethod
    def _rarity_sort_key(card: dict) -> int:
        rarity = ((card.get("rarity") or "C").upper())[:2]
        order = MIXER_RESULT_LAYOUT["summary_list"]["rarity_order"]
        try:
            return order.index(rarity)
        except ValueError:
            return len(order)  # unknown rarities go last

    @staticmethod
    def _rarity_button_color(rarity: str):
        rarity = (rarity or "C").upper()
        colors = MIXER_RESULT_LAYOUT["summary_list"]["rarity_colors"]
        return colors.get(rarity, colors["default"])

    @staticmethod
    def _format_cost_text(card: dict) -> str:
        mana_cost = card.get("mana_cost", {}) or {}
        parts = []
        for color in ["WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW"]:
            amount = int(mana_cost.get(color, 0) or 0)
            if amount > 0:
                parts.append(f"{color.title()} {amount}")
        girl_cost = int(mana_cost.get("GIRL", 0) or 0)
        if girl_cost > 0:
            parts.append(f"Girl {girl_cost}")
        return ", ".join(parts) if parts else "0"

    @staticmethod
    def _resolve_card_image(card: dict) -> str:
        image_source = card.get("picture") or ""
        if image_source and os.path.exists(image_source):
            return image_source
        return get_equipped_cardback_path()

    def _show_card_details(self, card: dict):
        cfg = MIXER_RESULT_LAYOUT["card_details_popup"]
        details_popup = Popup(
            title=f"Details: {card.get('name', 'Unknown')}",
            size_hint=cfg["size_hint"],
            auto_dismiss=True,
        )

        details_layout = BoxLayout(
            orientation="vertical",
            padding=cfg["layout_padding"],
            spacing=cfg["layout_spacing"],
        )
        details_layout.add_widget(
            Image(
                source=self._resolve_card_image(card),
                size_hint=cfg["image_size_hint"],
                allow_stretch=True,
                keep_ratio=True,
            )
        )

        details_text = (
            f"[b]Name:[/b] {card.get('name', 'Unknown')}\n"
            f"[b]Type:[/b] {card.get('card_type', 'UNKNOWN')}\n"
            f"[b]Rarity:[/b] {card.get('rarity', 'C')}\n"
            f"[b]Cost:[/b] {self._format_cost_text(card)}\n"
            f"[b]Text:[/b] {card.get('text', '').strip() or 'No rules text.'}"
        )

        details_label = Label(
            text=details_text,
            markup=True,
            halign="left",
            valign="top",
            size_hint_y=None,
        )
        details_label.bind(
            texture_size=lambda inst, val: setattr(inst, "height", val[1]),
            size=lambda inst, val: setattr(inst, "text_size", (val[0], None)),
        )

        scroll = ScrollView(size_hint=(1, 1))
        scroll.add_widget(details_label)
        details_layout.add_widget(scroll)

        close_button = Button(text="Close", size_hint=(1, None), height=cfg["close_height"])
        close_button.bind(on_release=details_popup.dismiss)
        details_layout.add_widget(close_button)

        details_popup.content = details_layout
        details_popup.open()

    def set_results(self, cards):
        self._draft_cards = list(cards or [])
        self._saved_to_collection = False
        self.grid.clear_widgets()
        list_cfg = MIXER_RESULT_LAYOUT["summary_list"]

        grouped = {}
        for card in self._draft_cards:
            grouped.setdefault(card.get("card_type", "UNKNOWN"), []).append(card)

        for card_type in self._type_order():
            cards_for_type = grouped.get(card_type, [])
            if not cards_for_type:
                continue

            header = Button(
                text=f"[b]{card_type.title()} ({len(cards_for_type)})[/b]",
                markup=True,
                size_hint_y=None,
                height=list_cfg["type_header_height"],
                font_name=list_cfg["type_header_font_name"],
                font_size=list_cfg["type_header_font_size"],
                background_normal="",
                background_down="",
                background_color=list_cfg["type_header_bg"],
                color=(1, 1, 1, 1),
                disabled=True,
            )
            self.grid.add_widget(header)

            cards_for_type.sort(key=self._rarity_sort_key)

            for card in cards_for_type:
                rarity_bg = self._rarity_button_color(card.get('rarity', 'C'))
                button = Button(
                    text=f"{card['name']}  [{card['rarity']}]",
                    size_hint_y=None,
                    height=list_cfg["entry_height"],
                    halign="left",
                    valign="middle",
                    font_name=list_cfg["entry_font_name"],
                    font_size=list_cfg["entry_font_size"],
                    background_normal="",
                    background_down="",
                    background_color=rarity_bg,
                    color=list_cfg["entry_text_color"],
                )
                button.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - 16, val[1])))
                button.bind(on_release=lambda _btn, card=card: self._show_card_details(card))
                self.grid.add_widget(button)

        self.summary_label.text = f"Mixer Bundle complete: {len(self._draft_cards)} selections"
        self.confirm_btn.disabled = len(self._draft_cards) == 0

    def confirm_add(self, instance):
        if self._saved_to_collection:
            return

        summary = add_cards_to_collection(self._draft_cards)
        increment_quest_progress("draft_complete", 1)

        # Compute refund for excess cards
        refund_total = 0
        for skipped_card in summary.get("skipped_cards", []):
            rarity = skipped_card.get("rarity", "C")
            refund_total += RARITY_REFUND_RATES.get(rarity, 0)

        if refund_total > 0:
            add_currency(refund_total)
            self.summary_label.text = (
                f"Added {summary['added']} cards to collection. "
                f"Skipped {summary['skipped']} (maxed). "
                f"Refunded {refund_total} currency."
            )
        else:
            self.summary_label.text = (
                f"Added {summary['added']} cards to collection. "
                f"Skipped {summary['skipped']} (maxed)."
            )
        self.confirm_btn.disabled = True
        self._saved_to_collection = True

    def on_leave(self, *args):
        # Safety net: if user exits summary without pressing confirm, still award cards.
        if self._draft_cards and not self._saved_to_collection:
            self.confirm_add(None)

    def go_back(self, instance):
        if self._draft_cards and not self._saved_to_collection:
            self.confirm_add(None)
        self.manager.current = "single_player_menu"
