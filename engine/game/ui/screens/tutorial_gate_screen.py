"""Tutorial gate screen for unlocking single-player content."""
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.graphics import Color, Rectangle
from kivy.core.window import Window

import game_assets
from card_economy import (
    load_player_progress,
    save_player_progress,
    mark_tutorial_complete,
    is_all_tutorials_complete,
)
from game.ui.tutorial_content import REQUIRED_TUTORIAL_SECTION_IDS, TUTORIAL_SECTIONS
from game.ui.layouts.tutorial_gate_layout import TUTORIAL_GATE_LAYOUT
import os
from card_economy import add_cards_to_collection
from game.ui.asset_preloader import get_decks, get_card_db


_CFG = TUTORIAL_GATE_LAYOUT


class TutorialGateScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.review_mode = False
        self.skip_to_starter_deck = False  # True → skip tutorial, go straight to starter deck
        self._section_index = 0
        self._slide_index = 0
        self._question_index = 0
        self._in_questions = False

        self._build_ui()

    def _build_ui(self):
        with self.canvas.before:
            Color(*_CFG["bg_rgba"])
            self._bg_rect = Rectangle(pos=self.pos, size=self.size)

        self.bind(pos=self._update_bg, size=self._update_bg)

        root = BoxLayout(
            orientation="vertical",
            padding=_CFG["root_padding"],
            spacing=_CFG["root_spacing"],
        )

        top_row = BoxLayout(
            orientation="horizontal",
            spacing=_CFG["top_row"]["spacing"],
            size_hint_y=_CFG["top_row"]["size_hint_y"],
        )

        self.mode_label = Label(
            text="Tutorial Gate",
            size_hint=(1, 1),
            font_name=_CFG["mode_label"]["font_name"],
            font_size=_CFG["mode_label"]["font_size"],
            color=_CFG["mode_label"]["color"],
            bold=True,
            halign="left",
            valign="middle",
        )
        self.mode_label.bind(size=lambda instance, value: setattr(instance, "text_size", value))
        top_row.add_widget(self.mode_label)

        self.main_menu_btn = Button(
            text="Main Menu",
            size_hint=(None, 1),
            width=_CFG["main_menu_button"]["width"],
            font_name=_CFG["main_menu_button"]["font_name"],
            font_size=_CFG["main_menu_button"]["font_size"],
            background_normal="",
            background_down="",
            background_color=_CFG["main_menu_button"]["bg_color"],
            color=_CFG["main_menu_button"]["text_color"],
        )
        self.main_menu_btn.bind(on_release=self._go_to_main_menu)
        top_row.add_widget(self.main_menu_btn)

        root.add_widget(top_row)

        self.section_progress_label = Label(
            text="Section 1/1",
            size_hint_y=_CFG["section_progress_label"]["size_hint_y"],
            font_name=_CFG["section_progress_label"]["font_name"],
            font_size=_CFG["section_progress_label"]["font_size"],
            color=_CFG["section_progress_label"]["color"],
        )
        root.add_widget(self.section_progress_label)

        self.section_title_label = Label(
            text="",
            size_hint_y=_CFG["section_title_label"]["size_hint_y"],
            font_name=_CFG["section_title_label"]["font_name"],
            font_size=_CFG["section_title_label"]["font_size"],
            color=_CFG["section_title_label"]["color"],
            bold=True,
        )
        root.add_widget(self.section_title_label)

        self.slide_image = Image(
            size_hint_y=_CFG["slide_image"]["size_hint_y"],
            allow_stretch=_CFG["slide_image"]["allow_stretch"],
            keep_ratio=_CFG["slide_image"]["keep_ratio"],
            opacity=0,
        )
        root.add_widget(self.slide_image)

        self.question_progress_label = Label(
            text="",
            size_hint_y=_CFG["question_progress_label"]["size_hint_y"],
            font_name=_CFG["question_progress_label"]["font_name"],
            font_size=_CFG["question_progress_label"]["font_size"],
            color=_CFG["question_progress_label"]["color"],
        )
        root.add_widget(self.question_progress_label)

        self.body_label = Label(
            text="",
            size_hint_y=_CFG["body_label"]["size_hint_y"],
            font_name=_CFG["body_label"]["font_name"],
            font_size=_CFG["body_label"]["font_size"],
            color=_CFG["body_label"]["color"],
            halign="center",
            valign="middle",
        )
        self.body_label.bind(size=self._sync_body_text)
        root.add_widget(self.body_label)

        self.choices_layout = BoxLayout(
            orientation="vertical",
            spacing=_CFG["choices"]["spacing"],
            size_hint_y=_CFG["choices"]["size_hint_y"],
        )
        self.choice_buttons = []
        for idx in range(int(_CFG["choices"]["button_count"])):
            btn = Button(
                text="",
                disabled=True,
                font_name=_CFG["choices"]["button_font_name"],
                font_size=_CFG["choices"]["button_font_size"],
                background_normal="",
                background_down="",
                background_color=_CFG["choices"]["button_bg_color"],
                color=_CFG["choices"]["button_text_color"],
            )
            btn.bind(on_release=lambda instance, i=idx: self._on_choice_selected(i))
            self.choice_buttons.append(btn)
            self.choices_layout.add_widget(btn)
        root.add_widget(self.choices_layout)

        self.feedback_label = Label(
            text="",
            size_hint_y=_CFG["feedback_label"]["size_hint_y"],
            font_name=_CFG["feedback_label"]["font_name"],
            font_size=_CFG["feedback_label"]["font_size"],
            color=_CFG["feedback_label"]["color"],
        )
        root.add_widget(self.feedback_label)

        nav = BoxLayout(
            orientation="horizontal",
            spacing=_CFG["nav"]["spacing"],
            size_hint_y=_CFG["nav"]["size_hint_y"],
        )
        self.back_btn = Button(
            text="Back",
            disabled=True,
            font_name=_CFG["nav"]["button_font_name"],
            font_size=_CFG["nav"]["button_font_size"],
            background_normal="",
            background_down="",
            background_color=_CFG["nav"]["button_bg_color"],
            color=_CFG["nav"]["button_text_color"],
        )
        self.back_btn.bind(on_release=self._on_back)
        self.next_btn = Button(
            text="Next",
            font_name=_CFG["nav"]["button_font_name"],
            font_size=_CFG["nav"]["button_font_size"],
            background_normal="",
            background_down="",
            background_color=_CFG["nav"]["button_bg_color"],
            color=_CFG["nav"]["button_text_color"],
        )
        self.next_btn.bind(on_release=self._on_next)
        nav.add_widget(self.back_btn)
        nav.add_widget(self.next_btn)

        root.add_widget(nav)
        self.add_widget(root)

    def _sync_body_text(self, *_args):
        self.body_label.text_size = self.body_label.size

    def _update_bg(self, *_args):
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size

    def on_pre_enter(self, *args):
        if self.skip_to_starter_deck:
            return  # skip tutorial UI rendering, going straight to starter deck
        self.reset_flow()

    def on_enter(self, *args):
        Window.bind(on_key_down=self._on_key_down_tutorial)
        # If skip_to_starter_deck flag is set, go straight to starter deck picker
        if self.skip_to_starter_deck:
            self.skip_to_starter_deck = False
            self._show_starter_deck_picker(self._on_starter_deck_applied)
            return
        # Auto-show starter deck picker if player has completed tutorials but no collection yet
        from kivy.clock import Clock
        Clock.schedule_once(self._check_show_starter_picker, 0.1)

    def on_leave(self, *args):
        try:
            Window.unbind(on_key_down=self._on_key_down_tutorial)
        except Exception:
            pass

    def _on_key_down_tutorial(self, _window, key, _scancode, _codepoint, _modifiers):
        # ESC should never close the app; in tutorial screen it returns to main menu.
        if key == 27:
            self._go_to_main_menu()
            return True
        return False

    def reset_flow(self):
        self._section_index = 0
        self._slide_index = 0
        self._question_index = 0
        self._in_questions = False
        self.feedback_label.text = ""
        self._render_current_state()

    def _current_section(self):
        return TUTORIAL_SECTIONS[self._section_index]

    def _render_current_state(self):
        total_sections = len(TUTORIAL_SECTIONS)
        self.section_progress_label.text = f"Section {self._section_index + 1}/{total_sections}"

        section = self._current_section()
        self.section_title_label.text = section.get("title", "Tutorial")
        self.mode_label.text = "Tutorial Review" if self.review_mode else "Tutorial Gate"

        for btn in self.choice_buttons:
            btn.disabled = True
            btn.opacity = 0
            btn.text = ""

        slides = section.get("slides", [])
        questions = section.get("questions", [])

        if not self._in_questions:
            slide = slides[self._slide_index] if slides else {"text": "No tutorial slide."}
            # Show image if path provided, hide question progress label
            img_path = slide.get("image", "")
            if img_path:
                self.slide_image.source = game_assets.resolve_media_path(img_path)
                self.slide_image.opacity = 1
                self.question_progress_label.text = ""
            else:
                self.slide_image.opacity = 0
                self.question_progress_label.text = "Instruction"
            self.body_label.text = slide.get("text", "")
            self.back_btn.disabled = self._slide_index == 0
            self.next_btn.disabled = False
            self.next_btn.text = "Start Questions" if self._slide_index >= len(slides) - 1 else "Next"
            return

        # Hide image during questions, show question progress
        self.slide_image.opacity = 0

        question = questions[self._question_index] if questions else {
            "prompt": "No tutorial question.",
            "choices": ["Continue"],
            "correct_index": 0,
        }

        self.question_progress_label.text = f"Question {self._question_index + 1}/{len(questions)}"
        self.body_label.text = question.get("prompt", "")
        choices = question.get("choices", [])
        for idx, choice in enumerate(choices):
            if idx >= len(self.choice_buttons):
                break
            self.choice_buttons[idx].text = str(choice)
            self.choice_buttons[idx].disabled = False
            self.choice_buttons[idx].opacity = 1

        self.back_btn.disabled = self._question_index == 0
        self.next_btn.disabled = True
        self.next_btn.text = "Next"

    def _on_back(self, *_args):
        self.feedback_label.text = ""
        if self._in_questions:
            if self._question_index > 0:
                self._question_index -= 1
            else:
                self._in_questions = False
                section = self._current_section()
                self._slide_index = max(0, len(section.get("slides", [])) - 1)
        else:
            if self._slide_index > 0:
                self._slide_index -= 1
        self._render_current_state()

    def _on_next(self, *_args):
        self.feedback_label.text = ""
        section = self._current_section()
        slides = section.get("slides", [])

        if not self._in_questions:
            if self._slide_index < len(slides) - 1:
                self._slide_index += 1
            else:
                self._in_questions = True
                self._question_index = 0
            self._render_current_state()

    def _on_choice_selected(self, selected_index: int):
        section = self._current_section()
        questions = section.get("questions", [])
        if not questions:
            self._complete_section_and_advance()
            return

        question = questions[self._question_index]
        if selected_index != int(question.get("correct_index", -1)):
            self.feedback_label.text = "Incorrect. Try again."
            return

        self.feedback_label.text = "Correct!"
        if self._question_index < len(questions) - 1:
            self._question_index += 1
            self._render_current_state()
            return

        self._complete_section_and_advance()

    # ------------------------------------------------------------------ 
    # Starter Deck Picker — shown once after first tutorial completion
    # ------------------------------------------------------------------

    def _get_starter_decks_info(self):
        """Parse the 4 starter decklist files and return heroine preview data.

        Returns a list of dicts:
            {
                "label": str,          # display name e.g. "UBG — Mystic Depths"
                "filepath": str,       # path to the decklist txt
                "heroines": [          # list of dicts with name, cost_str, card_number
                    {"name": "Astrid, Verdant Recycler", "cost_str": "1U, 2G", "card_number": 1},
                    ...
                ],
                "motto": str,          # one-liner theme description
            }
        """
        base_dir = os.path.dirname(os.path.abspath(__file__))
        decklists_dir = os.path.join(base_dir, "..", "..", "..", "decklists")

        starter_files = [
            "Starter_Deck_UBG.txt",
            "Starter_Deck_WBG.txt",
            "Starter_Deck_WPG.txt",
            "Starter_Deck_WUP.txt",
        ]

        results = []

        for filename in starter_files:
            filepath = os.path.join(decklists_dir, filename)
            if not os.path.exists(filepath):
                continue

            heroines = []
            with open(filepath, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    parts = line.split("|")
                    if len(parts) < 7:
                        continue
                    card_type = parts[3].strip().upper()
                    if "HEROINE" in card_type:
                        card_number = int(parts[0].strip())
                        name = parts[1].strip()
                        w = int(parts[4]) if parts[4] else 0
                        b = int(parts[5]) if parts[5] else 0
                        u = int(parts[6]) if parts[6] else 0
                        g = int(parts[7]) if len(parts) > 7 and parts[7] else 0
                        p = int(parts[8]) if len(parts) > 8 and parts[8] else 0
                        h = int(parts[9]) if len(parts) > 9 and parts[9] else 0
                        costs = []
                        if w: costs.append(f"{w}W")
                        if b: costs.append(f"{b}B")
                        if u: costs.append(f"{u}U")
                        if g: costs.append(f"{g}G")
                        if p: costs.append(f"{p}P")
                        if h: costs.append(f"{h}H")
                        cost_str = ", ".join(costs) if costs else "0"
                        heroines.append({
                            "name": name,
                            "cost_str": cost_str,
                            "card_number": card_number,
                        })

            # Derive a display label from the filename
            label_map = {
                "Starter_Deck_UBG.txt": "UBG — Mystic Depths",
                "Starter_Deck_WBG.txt": "WBG — Verdant Cycle",
                "Starter_Deck_WPG.txt": "WPG — Blossom Garden",
                "Starter_Deck_WUP.txt": "WUP — Royal Court",
            }
            motto_map = {
                "Starter_Deck_UBG.txt": "Blue-Black-Green.",
                "Starter_Deck_WBG.txt": "White-Black-Green.",
                "Starter_Deck_WPG.txt": "White-Pink-Green.",
                "Starter_Deck_WUP.txt": "White-Blue-Pink.",
            }
            label = label_map.get(filename, filename.replace("_", " "))
            motto = motto_map.get(filename, "")

            results.append({
                "label": label,
                "filepath": filepath,
                "heroines": heroines,
                "motto": motto,
            })

        return results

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
            return True  # If we can't read the collection, assume empty

    def _show_heroine_detail_popup(self, card_number):
        """Show a popup with the full card art and details for a heroine.
        Matches the deck builder's _show_card_details formatting."""
        card_db = get_card_db()
        card = card_db.get(card_number)
        if card is None:
            return

        from kivy.uix.popup import Popup as _Popup
        from kivy.uix.label import Label as _Label
        from kivy.uix.boxlayout import BoxLayout as _BoxLayout
        from kivy.uix.button import Button as _Button
        from kivy.uix.image import Image as _Image
        from kivy.uix.gridlayout import GridLayout as _GridLayout
        from kivy.uix.scrollview import ScrollView as _ScrollView

        content = _BoxLayout(orientation="vertical", spacing=8, padding=10)

        # Full-size card art at top (~70% of modal content area, scaled to screen)
        art_path = game_assets.card_art_path(card.picture)
        if art_path and os.path.exists(art_path):
            art_height = int(Window.height * 0.55)
            art = _Image(
                source=art_path,
                size_hint_y=None,
                height=art_height,
                allow_stretch=True,
                keep_ratio=True,
            )
            content.add_widget(art)

        # Title
        content.add_widget(_Label(
            text=f"[b]{card.name}[/b]",
            markup=True,
            size_hint_y=None,
            height=40,
            font_size="20sp",
            color=(0.95, 0.90, 0.85, 1),
            halign="center",
            valign="middle",
        ))

        # Card info scroll
        scroll = _ScrollView()
        info_layout = _GridLayout(cols=1, spacing=4, size_hint_y=None)
        info_layout.bind(minimum_height=info_layout.setter("height"))

        # Build details text matching deck builder format
        details_text = f"Card #: {card.card_number}\n"
        details_text += f"Type: {card.card_type}\n"
        details_text += f"Rarity: {card.rarity}\n\n"

        # Mana costs
        costs = []
        if card.white_cost > 0:
            costs.append(f"White: {card.white_cost}")
        if card.black_cost > 0:
            costs.append(f"Black: {card.black_cost}")
        if card.pink_cost > 0:
            costs.append(f"Pink: {card.pink_cost}")
        if card.green_cost > 0:
            costs.append(f"Green: {card.green_cost}")
        if card.blue_cost > 0:
            costs.append(f"Blue: {card.blue_cost}")
        if card.girl_cost > 0:
            costs.append(f"Girl: {card.girl_cost}")

        if costs:
            details_text += "Mana: " + ", ".join(costs) + "\n\n"

        details_text += f"Text: {card.text or '(no text)'}\n\n"
        details_text += f"Flavor: {card.flavor_text or '(no flavor text)'}"

        details_label = _Label(
            text=details_text,
            markup=True,
            size_hint_y=None,
            color=(0.85, 0.82, 0.90, 1),
            font_size="14sp",
            halign="left",
            valign="top",
        )
        details_label.bind(texture_size=details_label.setter("size"))
        info_layout.add_widget(details_label)

        scroll.add_widget(info_layout)
        content.add_widget(scroll)

        # Close button
        close_btn = _Button(
            text="Close",
            size_hint_y=None,
            height=40,
            background_color=(0.30, 0.28, 0.35, 0.90),
            color=(0.85, 0.80, 0.90, 1),
        )

        popup_ref = [None]

        def _dismiss(btn):
            if popup_ref[0]:
                popup_ref[0].dismiss()

        close_btn.bind(on_press=_dismiss)
        content.add_widget(close_btn)

        popup = _Popup(
            title=card.name,
            content=content,
            size_hint=(0.7, 0.8),
            background_color=(0.08, 0.06, 0.16, 0.95),
            auto_dismiss=True,
        )
        popup_ref[0] = popup
        popup.open()

    def _apply_starter_deck(self, filepath):
        """Add cards to collection & make the chosen starter deck visible as a default deck."""
        cards_to_add = []

        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split("|")
                if len(parts) < 3:
                    continue
                try:
                    card_number = int(parts[0].strip())
                    quantity = int(parts[2].strip())
                except (ValueError, IndexError):
                    continue

                for _ in range(quantity):
                    cards_to_add.append({"card_number": card_number})

        # Add cards to collection
        summary = add_cards_to_collection(cards_to_add)
        print(f"[StarterDeck] Collection update: {summary}")

        # Map filename to the deck_id in default_decks.xml
        deck_id_map = {
            "Starter_Deck_UBG.txt": "200",
            "Starter_Deck_WBG.txt": "201",
            "Starter_Deck_WPG.txt": "202",
            "Starter_Deck_WUP.txt": "203",
        }
        filename = os.path.basename(filepath)
        target_deck_id = deck_id_map.get(filename)

        if target_deck_id:
            # Flip the chosen deck from player_id=2 (AI-only) to player_id=1 (player-visible)
            try:
                from lxml import etree as _etree
                import io

                # Read default_decks.xml via its dev-mode file path
                default_path = game_assets.default_decks_path()
                if os.path.exists(default_path):
                    with open(default_path, "rb") as f:
                        data = f.read()
                    root = _etree.fromstring(data)

                    for deck_node in root.xpath(f"//deck[@deck_id='{target_deck_id}']"):
                        old_pid = deck_node.get("player_id", "2")
                        deck_node.set("player_id", "1")
                        print(f"[StarterDeck] Flipped deck {target_deck_id} from player_id={old_pid} to 1")

                    tree = _etree.ElementTree(root)
                    _etree.indent(tree, space="    ")
                    buf = io.BytesIO()
                    tree.write(buf, encoding="utf-8", xml_declaration=True)
                    with open(default_path, "wb") as f:
                        f.write(buf.getvalue())
                    print(f"[StarterDeck] default_decks.xml updated.")
            except Exception as e:
                print(f"[StarterDeck] Failed to update default_decks.xml: {e}")

        deck_name = os.path.splitext(filename)[0]
        deck_name = deck_name.replace("Starter_Deck_", "Starter ")
        return deck_name

    def _confirm_apply_starter_deck(self, filepath, on_selected):
        """Show a confirmation popup before applying the starter deck."""
        from kivy.uix.popup import Popup as _Popup
        from kivy.uix.label import Label as _Label
        from kivy.uix.boxlayout import BoxLayout as _BoxLayout
        from kivy.uix.button import Button as _Button

        # Count total cards in the deck
        card_count = 0
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    parts = line.split("|")
                    if len(parts) >= 3:
                        try:
                            card_count += int(parts[2].strip())
                        except ValueError:
                            card_count += 1
        except Exception:
            pass

        content = _BoxLayout(orientation="vertical", spacing=12, padding=20)
        content.add_widget(_Label(
            text=f"This will add {card_count} cards to your collection\nand unlock it as a playable default deck.\n\nThis cannot be undone.",
            font_size="16sp",
            color=(0.95, 0.90, 0.85, 1),
            halign="center",
            valign="middle",
        ))

        btn_row = _BoxLayout(orientation="horizontal", spacing=12, size_hint_y=None, height=46)

        def on_confirm(_btn):
            popup.dismiss()
            self._on_starter_deck_chosen(filepath, on_selected)

        def on_cancel(_btn):
            popup.dismiss()

        confirm_btn = _Button(
            text="Confirm",
            background_color=(0.28, 0.52, 0.28, 0.90),
            color=(1, 1, 1, 1),
        )
        confirm_btn.bind(on_press=on_confirm)
        btn_row.add_widget(confirm_btn)

        cancel_btn = _Button(
            text="Cancel",
            background_color=(0.30, 0.28, 0.35, 0.90),
            color=(0.85, 0.80, 0.90, 1),
        )
        cancel_btn.bind(on_press=on_cancel)
        btn_row.add_widget(cancel_btn)

        content.add_widget(btn_row)

        popup = _Popup(
            title="Confirm Starter Deck",
            content=content,
            size_hint=(0.45, 0.28),
            background_color=(0.08, 0.06, 0.16, 0.95),
            auto_dismiss=False,
        )
        popup.open()

    def _show_starter_deck_picker(self, on_selected):
        """Show a modal for the player to choose their starter deck.

        Args:
            on_selected: Callback invoked when a deck is chosen (receives filepath).
        """
        from kivy.uix.popup import Popup as _Popup
        from kivy.uix.label import Label as _Label
        from kivy.uix.boxlayout import BoxLayout as _BoxLayout
        from kivy.uix.button import Button as _Button
        from kivy.uix.scrollview import ScrollView as _ScrollView
        from kivy.uix.gridlayout import GridLayout as _GridLayout

        decks_info = self._get_starter_decks_info()
        if not decks_info:
            on_selected(None)
            return

        content = _BoxLayout(orientation="vertical", spacing=10, padding=[14, 10, 14, 10])

        # Title
        content.add_widget(_Label(
            text="Choose Your Starter Deck!",
            font_size="22sp",
            bold=True,
            color=(0.95, 0.90, 0.55, 1),
            halign="center",
            valign="middle",
            size_hint_y=None,
            height=40,
        ))
        content.add_widget(_Label(
            text="Pick the deck that matches your playstyle:",
            font_size="14sp",
            color=(0.78, 0.80, 0.86, 1),
            halign="center",
            valign="middle",
            size_hint_y=None,
            height=30,
        ))

        # Scrollable list of deck choices
        scroll = _ScrollView(size_hint=(1, 1), bar_width=8)
        deck_list = _GridLayout(cols=1, spacing=8, size_hint_y=None)
        deck_list.bind(minimum_height=deck_list.setter("height"))

        for deck in decks_info:
            # Inner box for each deck card
            deck_box = _BoxLayout(
                orientation="vertical",
                size_hint_y=None,
                height=230,
                padding=[14, 10, 14, 10],
                spacing=4,
            )
            with deck_box.canvas.before:
                from kivy.graphics import Color as _Color, RoundedRectangle as _RR
                _Color(0.12, 0.10, 0.20, 0.92)
                deck_box._bg = _RR(pos=deck_box.pos, size=deck_box.size, radius=[8])
                deck_box.bind(
                    pos=lambda inst, _v: setattr(inst._bg, "pos", inst.pos),
                    size=lambda inst, _v: setattr(inst._bg, "size", inst.size),
                )

            # Deck label + motto
            deck_box.add_widget(_Label(
                text=deck["label"],
                font_size="17sp",
                bold=True,
                color=(0.85, 0.82, 0.90, 1),
                halign="center",
                valign="middle",
                size_hint_y=None,
                height=28,
            ))
            deck_box.add_widget(_Label(
                text=deck["motto"],
                font_size="11sp",
                color=(0.65, 0.62, 0.55, 0.85),
                halign="center",
                valign="middle",
                size_hint_y=None,
                height=18,
            ))

            # Heroine preview row — clickable individual heroine labels
            heroine_section = _BoxLayout(
                orientation="vertical",
                size_hint_y=None,
                height=110,
                spacing=2,
            )
            heroine_section.add_widget(_Label(
                text="Heroines (click for details):",
                font_size="12sp",
                color=(0.90, 0.85, 0.75, 1),
                halign="left",
                valign="middle",
                size_hint_y=None,
                height=16,
                bold=True,
            ))
            for h in deck["heroines"]:
                h_name = h["name"]
                h_cost = h["cost_str"]
                h_card_number = h["card_number"]
                h_btn = _Button(
                    text=f"  \u2022 {h_name} ({h_cost})",
                    font_size="12sp",
                    color=(0.85, 0.90, 1.0, 1),
                    background_normal="",
                    background_color=(0, 0, 0, 0),
                    halign="left",
                    valign="middle",
                    size_hint_y=None,
                    height=20,
                    padding=[0, 0],
                )
                # Hover-like underline on touch
                h_btn.bind(on_press=lambda _btn, cn=h_card_number: self._show_heroine_detail_popup(cn))
                heroine_section.add_widget(h_btn)
            deck_box.add_widget(heroine_section)

            # Choose button
            choose_btn = _Button(
                text="Choose This Deck",
                size_hint_y=None,
                height=36,
                font_size="14sp",
                background_color=(0.28, 0.52, 0.28, 0.90),
                color=(1, 1, 1, 1),
            )
            filepath = deck["filepath"]
            choose_btn.bind(on_press=lambda _btn, fp=filepath: self._confirm_apply_starter_deck(fp, on_selected))
            deck_box.add_widget(choose_btn)

            deck_list.add_widget(deck_box)

        scroll.add_widget(deck_list)
        content.add_widget(scroll)

        popup = _Popup(
            title="Starter Deck",
            content=content,
            size_hint=(0.60, 0.85),
            background_color=(0.08, 0.06, 0.16, 0.95),
            auto_dismiss=False,
        )
        self._starter_popup = popup
        popup.open()

    def _check_show_starter_picker(self, dt):
        """Auto-show the starter deck picker if tutorials complete and collection empty."""
        try:
            if not self.review_mode and is_all_tutorials_complete(REQUIRED_TUTORIAL_SECTION_IDS) and self._is_collection_empty():
                self._show_starter_deck_picker(self._on_starter_deck_applied)
        except Exception:
            pass

    def _on_starter_deck_chosen(self, filepath, on_selected):
        """Handle a starter deck choice and close the popup."""
        if hasattr(self, "_starter_popup") and self._starter_popup:
            self._starter_popup.dismiss()
            self._starter_popup = None
        on_selected(filepath)

    def _complete_section_and_advance(self):
        section = self._current_section()
        section_id = section.get("id", "")

        if not self.review_mode and section_id:
            mark_tutorial_complete(section_id)

        if self._section_index < len(TUTORIAL_SECTIONS) - 1:
            self._section_index += 1
            self._slide_index = 0
            self._question_index = 0
            self._in_questions = False
            self.feedback_label.text = ""
            self._render_current_state()
            return

        if not self.review_mode:
            progress = load_player_progress()
            tutorials_all_done = is_all_tutorials_complete(REQUIRED_TUTORIAL_SECTION_IDS)
            progress["tutorials_completed"] = tutorials_all_done
            save_player_progress(progress)

            # After first-time tutorial completion, offer starter deck if collection is empty
            if tutorials_all_done and self._is_collection_empty():
                self._show_starter_deck_picker(self._on_starter_deck_applied)
                return  # navigation happens after deck is chosen

        if self.manager:
            self.manager.current = "single_player_menu"

    def _on_starter_deck_applied(self, filepath):
        """Callback after starter deck is chosen: apply it, then navigate."""
        if filepath:
            self._apply_starter_deck(filepath)
            # Refresh deck cache so other screens see the new deck
            get_decks(force_refresh=True)
        if self.manager:
            self.manager.current = "single_player_menu"

    def _go_to_main_menu(self, *_args):
        if self.manager:
            self.manager.current = "menu"
