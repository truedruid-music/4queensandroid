from debug_log import debug
import game_assets
from kivy.uix.modalview import ModalView
from kivy.uix.label import Label
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.button import Button
from kivy.animation import Animation
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from card import Card
from kivy.uix.image import Image
from kivy.uix.widget import Widget
import os
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.popup import Popup
from kivy.graphics import Color, Rectangle, Line
from kivy.graphics.texture import Texture
from PastelColors import PastelColorRGBA
from game.ui.layouts.state_indicator_layout import SI_MODAL
from unlockables_data import get_equipped_cardback_path
from HoloCardWidget import HoloCardWidget, is_card_holo

# Geometry of the information-table modal. Kept at module level so the panel can be
# sized to its contents before any widget exists (see info_table_modal_height).
INFO_MODAL_PADDING = 15
INFO_MODAL_SPACING = 10
INFO_MODAL_TITLE_HEIGHT = 38
INFO_MODAL_BUTTON_HEIGHT = 40
INFO_MODAL_LINE_HEIGHT = 22
INFO_MODAL_DIVIDER_HEIGHT = 24
INFO_MODAL_MIN_HEIGHT = 150


def is_info_divider(text):
        """Section headers look like ----TIMING---- and get their own label styling."""
        text = str(text)
        return text.startswith("----") and text.endswith("----")


def info_table_modal_height(info_table_list, window_height, max_fraction=0.75):
        """Height (px) that fits `info_table_list` with no empty gap and no scrolling.

        The panel used to be a fixed 0.22 x 0.38 of the window, which leaves a short
        list (a locked Journey is three lines) floating in a mostly empty box. Long
        lists still cap out at `max_fraction` of the window and scroll.
        """
        lines = list(info_table_list or [])
        inner = sum(
                INFO_MODAL_DIVIDER_HEIGHT if is_info_divider(line) else INFO_MODAL_LINE_HEIGHT
                for line in lines
        )
        inner += INFO_MODAL_SPACING * max(0, len(lines) - 1)
        needed = (
                INFO_MODAL_PADDING * 2      # vertical padding
                + INFO_MODAL_TITLE_HEIGHT
                + INFO_MODAL_BUTTON_HEIGHT
                + INFO_MODAL_SPACING * 2    # title|scroll and scroll|button
                + inner
                + 4                         # slack for border rounding
        )
        cap = max(INFO_MODAL_MIN_HEIGHT, window_height * max_fraction)
        return max(INFO_MODAL_MIN_HEIGHT, min(needed, cap))


class Modal_Helper:
        # Class-level flag: when True, ALL UI-opening methods become no-ops.
        # Set by headless_utils.apply_headless_patches() for sim runs.
        _headless_sim = False

        def __init__(self):

                self = self
                self.IsModalOpen = False
                self.IsInfoTableOpen = False
                self._gradient_texture_cache = {}

        def _get_card_mana_gradient_colors(self, card):
                """Return ordered RGBA colors used to tint card-choice buttons by mana identity."""
                mana_palette = {
                        "WHITE": (0.95, 0.95, 0.95, 0.95),
                        "BLACK": (0.17, 0.17, 0.20, 0.95),
                        "PINK": (0.93, 0.47, 0.95, 0.95),
                        "GREEN": (0.24, 0.72, 0.39, 0.95),
                        "BLUE": (0.33, 0.49, 0.96, 0.95),
                        "YELLOW": (1.0, 0.8, 0.0, 0.95),
                }

                mana_cost = getattr(card, "mana_cost", {}) or {}
                colors = [mana_palette[key] for key in ("WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW") if int(mana_cost.get(key, 0)) > 0]

                return colors

        def _create_horizontal_gradient_texture(self, rgba_colors, width=160):
                """Build and cache a 1px-high horizontal gradient texture for button backgrounds."""
                if not rgba_colors:
                        rgba_colors = [(0.2, 0.2, 0.2, 1.0)]

                if len(rgba_colors) == 1:
                        rgba_colors = [rgba_colors[0], rgba_colors[0]]

                cache_key = tuple(tuple(round(channel, 4) for channel in color) for color in rgba_colors)
                if cache_key in self._gradient_texture_cache:
                        return self._gradient_texture_cache[cache_key]

                texture = Texture.create(size=(width, 1), colorfmt="rgba")
                steps = len(rgba_colors) - 1
                gradient_bytes = bytearray()

                for x in range(width):
                        t = x / float(width - 1)
                        segment_index = min(int(t * steps), steps - 1)
                        segment_start = segment_index / float(steps)
                        local_t = (t - segment_start) * steps
                        c0 = rgba_colors[segment_index]
                        c1 = rgba_colors[segment_index + 1]
                        blended = (
                                c0[0] + (c1[0] - c0[0]) * local_t,
                                c0[1] + (c1[1] - c0[1]) * local_t,
                                c0[2] + (c1[2] - c0[2]) * local_t,
                                c0[3] + (c1[3] - c0[3]) * local_t,
                        )
                        gradient_bytes.extend(int(max(0, min(255, channel * 255))) for channel in blended)

                texture.blit_buffer(bytes(gradient_bytes), colorfmt="rgba", bufferfmt="ubyte")
                texture.wrap = "clamp_to_edge"
                self._gradient_texture_cache[cache_key] = texture
                return texture

        def _apply_button_mana_gradient(self, button, gradient_colors, fallback_color):
                """Apply a mana-themed gradient to a button background (or fallback solid color)."""
                if not gradient_colors:
                        button.background_normal = ""
                        button.background_down = ""
                        button.background_color = fallback_color
                        luma = (fallback_color[0] * 0.299) + (fallback_color[1] * 0.587) + (fallback_color[2] * 0.114)
                        text_color = (0.1, 0.1, 0.1, 1) if luma > 0.63 else (0.98, 0.98, 0.98, 1)
                        button.color = text_color
                        button.disabled_color = text_color
                        return

                texture = self._create_horizontal_gradient_texture(gradient_colors)
                button.background_normal = ""
                button.background_down = ""
                button.background_color = (1, 1, 1, 0)

                with button.canvas.before:
                        Color(1, 1, 1, 1)
                        gradient_rect = Rectangle(texture=texture, pos=button.pos, size=button.size)

                def _sync_gradient_rect(instance, *_args):
                        gradient_rect.pos = instance.pos
                        gradient_rect.size = instance.size

                button.bind(pos=_sync_gradient_rect, size=_sync_gradient_rect)
                _sync_gradient_rect(button)

                avg_luma = sum(((c[0] * 0.299) + (c[1] * 0.587) + (c[2] * 0.114)) for c in gradient_colors) / len(gradient_colors)
                text_color = (0.1, 0.1, 0.1, 1) if avg_luma > 0.63 else (0.98, 0.98, 0.98, 1)
                button.color = text_color
                button.disabled_color = text_color

        @staticmethod
        def _format_card_detail_text(card):
                """Build formatted card detail text for popups.

                Trims CardType enum prefix, formats mana costs to only show
                colors with cost > 0, e.g. '2 White, 1 Pink' or 'Free'.
                """
                type_str = card.card_type.name if hasattr(card.card_type, 'name') else str(card.card_type)
                mana_parts = []
                for color, amount in (card.mana_cost or {}).items():
                        if int(amount) > 0:
                                mana_parts.append(f"{amount} {color.capitalize()}")
                girl = int(getattr(card, "girl_cost", 0) or 0)
                if girl > 0:
                        mana_parts.append(f"+{girl} Heroine{'s' if girl > 1 else ''}")
                mana_str = ", ".join(mana_parts) if mana_parts else "Free"
                text = (
                        f"[b]Name:[/b] {card.name}\n"
                        f"[b]Type:[/b] {type_str}\n"
                        f"[b]Cost:[/b] {mana_str}\n"
                        f"[b]Text:[/b] {card.text}"
                )
                if getattr(card, "is_silenced", False):
                        text += "\n[i][u]SILENCED[/u][/i]"
                if getattr(card, "is_dream_created", False):
                        text += "\n[i][u]DREAM COPY[/u][/i]"
                return text

        def _shade_variant(self, rgba_color, lighten=0.14, darken=0.14):
                """Return a nearby shade for selected state while preserving alpha."""
                r, g, b, a = rgba_color
                luma = (r * 0.299) + (g * 0.587) + (b * 0.114)

                if luma >= 0.62:
                        # Brighter colors get a subtle darken so selected cards are obvious.
                        return (
                                max(0.0, r * (1.0 - darken)),
                                max(0.0, g * (1.0 - darken)),
                                max(0.0, b * (1.0 - darken)),
                                a,
                        )

                # Darker colors get a subtle lighten for clear contrast.
                return (
                        min(1.0, r + (1.0 - r) * lighten),
                        min(1.0, g + (1.0 - g) * lighten),
                        min(1.0, b + (1.0 - b) * lighten),
                        a,
                )

        def show_text_popup_no_border(
                self,
                what_text="",
                color=None,
                font_name=None,
                font_size='48sp',
                label_pos_hint=None,
                hold_duration=0.0,
                fade_in_duration=0.0,
                fade_out_duration=2.0,
                modal_size=(400, 200),
                overlay_color=None,
                icon_path=None,
                icon_size=64,
        ):
                if Modal_Helper._headless_sim:
                        return
                """
                Displays a modal message "what_text" centered on the screen,
                positioned about 30% up the screen, and fades out after 2 seconds.

                Parameters:
                        what_text (str): The message to display.
                        color (tuple): Optional RGBA color for the text.
                        font_name (str): Optional font path.
                        font_size (str): Label font size.
                        label_pos_hint (dict): Optional position hint for text label.
                        hold_duration (float): Time to keep full opacity before fading.
                        fade_in_duration (float): Fade-in duration.
                        fade_out_duration (float): Fade-out duration.
                        modal_size (tuple): Optional modal size.
                """
                # Create a ModalView
                modal = ModalView(size_hint=(None, None), size=modal_size)

                # Make the ModalView background invisible
                modal.background = ""  # Remove the background texture
                modal.background_color = (0, 0, 0, 0)  # Fully transparent background
                if overlay_color is not None:
                        modal.overlay_color = overlay_color

                # Add a Label with the message
                message_label = Label(
                        text=what_text,
                        font_size=font_size,
                        color=PastelColorRGBA.ROSE.value,  # Rose text color for emphasis
                        size_hint=(None, None),
                        pos_hint=label_pos_hint or {"center_x": 0.5, "center_y": 0.2}
                )

                if font_name is not None:
                        message_label.font_name = font_name

                # If a color is provided, set the label color
                if color is not None:
                        message_label.color = color

                modal.add_widget(message_label)

                # Optional inline image above the text (Deck Power icon). Added as
                # a sibling rather than wrapped in a layout so the existing
                # centred-anchor positioning of the Label is untouched.
                icon_widget = None
                if icon_path:
                        icon_widget = Image(
                                source=icon_path,
                                size_hint=(None, None),
                                size=(icon_size, icon_size),
                                allow_stretch=True,
                                keep_ratio=True,
                                opacity=0,
                        )
                        icon_widget.pos_hint = dict(
                                label_pos_hint or {"center_x": 0.5, "center_y": 0.2}
                        )
                        modal.add_widget(icon_widget)
                        # Ride the label's fade so icon and text appear together.
                        message_label.bind(
                                opacity=lambda inst, val: setattr(icon_widget, "opacity", val)
                        )

                # Function to dismiss the modal after fade-out
                def dismiss_modal(*args):
                        modal.dismiss()

                # Build an optional fade-in -> hold -> fade-out animation chain.
                fade_in = Animation(opacity=1, duration=fade_in_duration)
                hold = Animation(opacity=1, duration=hold_duration)
                fade_out = Animation(opacity=0, duration=fade_out_duration)
                sequence = fade_in + hold + fade_out
                sequence.bind(on_complete=dismiss_modal)

                modal.open()
                message_label.opacity = 0 if fade_in_duration > 0 else 1
                sequence.start(message_label)

                if icon_widget is not None:
                        # AnchorLayout resolves the label geometry during open(), so
                        # sit the icon directly on top of the text once that lands.
                        def _place_icon(*_args):
                                icon_widget.center_x = message_label.center_x
                                icon_widget.y = message_label.top + 12

                        Clock.schedule_once(_place_icon, 0)

        def prompt_modal_choice(self, message, options, callback=None, dismissal_callback=None, may_Choice=False, **kwargs):
                """
                Displays a modal dialog with the given message and a dynamic list of option buttons.
                When the user selects an option, the modal dismisses and the callback is invoked with the chosen option.
                
                Parameters:
                message (str): The text to display.
                options (list of str): The options for the user to choose from.
                callback (function): A function that takes one argument—the chosen option.

                # of Exits... 3.
                1) User chooses a Card String. Returns the chosen string to call_back function.
                2) User chooses Dismiss (if its a May_choice). Chances are we don't return anything, dont call the call_back
                3) User clicks away from the modal (if its dismissable). It shouldn't be dismissable if its not a MAY_choice.                                
                """
                                # Create a ModalView with a transparent background
                modal = ModalView(size_hint=(0.8, 0.5), background_color=(0, 0, 0, 0))
                decision_id = kwargs.get("decision_id")
                if decision_id:
                        if not hasattr(self, "_decision_modals"):
                                self._decision_modals = {}
                        self._decision_modals[str(decision_id)] = modal

                # mark modal as not dismissed by a choice initially
                modal._dismissed_by_choice = False
                
                #check if its a may_choice
                if may_Choice == False:
                        modal.auto_dismiss = False #if it isn't, set the auto-dismiss to False.
                
                # Main layout: vertical BoxLayout to hold message and buttons
                main_layout = BoxLayout(orientation='vertical', spacing=10, padding=10)
                
                # Message label, centered on screen
                message_label = Label(
                text=message,
                font_size='20sp',
                halign='center',
                valign='middle',
                size_hint_y=0.4  # 40% of modal height for the message
                )
                # Ensure the label wraps its text
                message_label.bind(size=message_label.setter('text_size'))
                main_layout.add_widget(message_label)

                # Button layout: use GridLayout to allow multiple options.
                # We'll use up to 3 columns for a neat display.
                cols = min(3, len(options))
                button_layout = GridLayout(cols=cols, spacing=10, size_hint_y=0.6)
                
                # Define your colors once
                COLOR_MAP = {
                "PINK":  (247/255, 107/255, 255/255, 1),
                "GREEN": (31/255, 102/255, 60/255, 1),
                "BLUE":  (75/255, 76/255, 253/255, 1),
                "BLACK": (0, 0, 0, 1),
                "WHITE": (1, 1, 1, 1),
                "YELLOW": (255/255, 204/255, 0, 1),
                }

                for option in options:
                        btn = Button(text=option)

                        if option in COLOR_MAP:
                                r, g, b, a = COLOR_MAP[option]

                                # Background color
                                btn.background_color = (r, g, b, a)

                                # Text color rule:
                                btn.color = (1, 1, 1, 1)

                        # Bind callback
                        btn.bind(on_release=lambda _inst, opt=option: 
                                 self._choice_callback(modal, callback, opt))

                        button_layout.add_widget(btn)
                
                #Create a button at the bottom of the screen for dismissing without a choice, which is fine.
                #Only if we get passed a True may_choice parameter.
                if may_Choice == True:
                        dismiss_button = Button(text="Dimiss")
                        # use bind instead of assigning attribute
                        dismiss_button.bind(on_release=lambda instance: modal.dismiss())
                        button_layout.add_widget(dismiss_button)

                                # Always bind a dismiss handler so IsModalOpen is reset even when
                # no dismissal_callback is provided (avoids a stuck-open flag).
                def _on_modal_dismiss(instance, *args):
                        if decision_id and hasattr(self, "_decision_modals"):
                                self._decision_modals.pop(str(decision_id), None)
                        # only call the dismissal_callback if the modal was NOT dismissed by a choice
                        if not getattr(instance, '_dismissed_by_choice', False):
                                if dismissal_callback:
                                        dismissal_callback() #this doesn't get called if we choose an option.
                        # always update state flag
                        self.IsModalOpen = False

                modal.bind(on_dismiss=_on_modal_dismiss)

                main_layout.add_widget(button_layout)
                modal.add_widget(main_layout)
                modal.auto_dismiss = False
                modal.open()
                self.IsModalOpen = True

                # Debug statement
                debug(f"[DEBUG] Modal opened with message: '{message}' and options: {options}")

        def prompt_modal_choice_with_card(self, message, options, card, callback, dismissal_callback=None, **kwargs):
                """
                Displays a modal dialog with a message, card image, card information,
                and a dynamic list of option buttons. When the user selects an option,
                the modal dismisses and the callback is invoked with the chosen option.

                Parameters:
                message (str): The text to display.
                options (list of str): The options for the user to choose from.
                card (Card): The Card object to display. May be None for effects
                    with no card context (e.g. Surge mana choice); the modal then
                    falls back to the plain message+options layout.
                callback (function): A function that takes one argument—the chosen option.
                dismissal_callback (function): A function to call if the modal is dismissed (optional).
                """
                # Some effects (e.g. Surge mana choices) have no card to display.
                # Fall back to the plain message+options modal so the choice still
                # renders and resolves instead of crashing on card.card_number.
                if card is None:
                        return self.prompt_modal_choice(
                                message=message,
                                options=options,
                                callback=callback,
                                dismissal_callback=dismissal_callback,
                                **kwargs,
                        )

                # Create a ModalView with a transparent background
                modal = ModalView(size_hint=(0.9, 0.7), background_color=(0, 0, 0, 0))

                # mark modal as not dismissed by a choice initially
                modal._dismissed_by_choice = False

                # Main layout: vertical BoxLayout to hold all components
                main_layout = BoxLayout(orientation='vertical', spacing=10, padding=10)

                #First check to see if we have the card.picture, if not, use cardback.png
                # Check if the card has a picture and if it exists
                card_pic = getattr(card, "picture", "") or ""
                cn = getattr(card, "card_number", 0)
                if 1 <= cn <= 35:
                    from game.ui.collection_helper import resolve_card_art_path
                    card_pic = resolve_card_art_path(cn, card_pic)
                if os.path.exists(card_pic):
                        source_image = card_pic
                else:
                        source_image = get_equipped_cardback_path()

                # Display the card image (wrapped in FloatLayout for holo overlay)
                card_float = FloatLayout(size_hint=(1, 0.5))
                card_image = Image(
                        source=source_image,
                        size_hint=(1, 1),
                        allow_stretch=True,
                        keep_ratio=True
                        )
                card_image.pos_hint = {"x": 0.0, "y": 0.0}
                card_float.add_widget(card_image)
                main_layout.add_widget(card_float)

                # Holo overlay
                _holo = self._add_holo_to_card_image(card, card_image, card_float)
                if _holo:
                        modal.bind(on_dismiss=lambda *a, h=_holo: h.cleanup())

                # Use resolve_card_art_path for full art check
                card_pic2 = getattr(card, "picture", "") or ""
                cn2 = getattr(card, "card_number", 0)
                if 1 <= cn2 <= 35:
                    from game.ui.collection_helper import resolve_card_art_path
                    card_pic2 = resolve_card_art_path(cn2, card_pic2)
                card_image_path = str(card_pic2)

                if os.path.exists(card_image_path):
                        print(f"WE HAVE THIS IMAGE {card_image_path} PATH EXISTS!")
                        card_image_path = card_image_path
                else:
                        print(f"{card_pic2} Does not Exist! Using equipped cardback")
                        card_image_path = get_equipped_cardback_path()

                card_image.source = card_image_path

                # Display card text (description or other details)
                card_text_label = Label(
                        text=f"[b]{card.name}[/b]\n\n[i]{card.text}[/i]",
                        markup=True,  # Enable markup for bold/formatting
                        font_size='16sp',
                        halign='center',
                        valign='middle',
                        size_hint=(1, 0.2)  # 20% of modal height
                        )
                card_text_label.bind(size=card_text_label.setter('text_size'))  # Ensure text wraps properly
                main_layout.add_widget(card_text_label)

                # Message label
                message_label = Label(
                        text=message,
                        font_size='20sp',
                        halign='center',
                        valign='middle',
                        size_hint=(1, None),
                        height=70
                        )
                main_layout.add_widget(message_label)

                # Button layout: use GridLayout to display option buttons
                cols = min(3, len(options))  # Up to 3 columns for neat display
                button_layout = GridLayout(cols=cols, spacing=10, size_hint=(1, 0.2))

                # Define your colors once
                COLOR_MAP = {
                "PINK":  (247/255, 107/255, 255/255, 1),
                "GREEN": (31/255, 102/255, 60/255, 1),
                "BLUE":  (75/255, 76/255, 253/255, 1),
                "BLACK": (0, 0, 0, 1),
                "WHITE": (1, 1, 1, 1),
                "YELLOW": (255/255, 204/255, 0, 1),
                }

                for option in options:
                        btn = Button(text=option)

                        if option in COLOR_MAP:
                                r, g, b, a = COLOR_MAP[option]

                                # Background color
                                btn.background_color = (r, g, b, a)

                                # Text color rule:
                                btn.color = (1, 1, 1, 1)

                        # fix: don't pass self=self, call centralized handler with modal instance
                        btn.bind(on_release=lambda inst, opt=option: self._choice_callback(modal=modal, callback=callback, choice=opt))
                        button_layout.add_widget(btn)

                main_layout.add_widget(button_layout)

                # Always bind a dismiss handler so IsModalOpen is reset even when
                # no dismissal_callback is provided (avoids a stuck-open flag).
                def _on_modal_dismiss_with_card(instance, *args):
                        if not getattr(instance, '_dismissed_by_choice', False):
                                if dismissal_callback:
                                        dismissal_callback()
                        self.IsModalOpen = False

                modal.bind(on_dismiss=_on_modal_dismiss_with_card)

                # Finalize the modal setup
                modal.auto_dismiss = False # Prevent dismissal by clicking outside
                modal.add_widget(main_layout)
                modal.open()
                self.IsModalOpen = True

                # Debug statement
                debug(f"[DEBUG] Modal with card opened: '{message}', card: '{card.name}', options: {options}")

        def show_order_cards_modal(self, card_list, callback, **kwargs):
                """
                Displays a modal to allow the player to order cards.

                Parameters:
                card_list (list): List of Card objects to reorder.
                callback (function): Function to call with the ordered list of cards.
                """
                # Track the chosen order
                chosen_order = []

                # Create the modal
                modal = ModalView(size_hint=(0.4, 0.4), auto_dismiss=False)
                layout = BoxLayout(orientation="vertical", padding=10, spacing=10)


                #before we add the instruction, cehck if there is a title keyword
                if 'title' in kwargs:
                        title_txt = f"[b]{kwargs['title']}[/b]"
                        Title_label = Label(
                                text=title_txt,
                                halign='center',
                                valign='middle',
                                size_hint_y=0.1,
                                markup=True,
                                font_size=60.0
                        )
                        layout.add_widget(Title_label)

                # Instruction label with a 40pt font
                instruction_label = Label(
                        text="Click the cards in the order you want them.\nThe first card you click will be the top-most.",
                        font_size=40.0
                        )
                layout.add_widget(instruction_label)

                # Buttons for each card
                button_layout = BoxLayout(orientation="vertical", size_hint=(1, None), spacing=10)
                card_buttons = []

                for card in card_list:
                        button = Button(
                                text=card.name,
                                size_hint=(1, None),
                                height=50,
                                on_release=lambda instance, card=card: update_order(instance, card)
                        )
                        card_buttons.append(button)
                        button_layout.add_widget(button)

                layout.add_widget(button_layout)

                # Labels to display the order
                order_layout = BoxLayout(size_hint=(1, None), height=30, spacing=10, padding=[10, 0])
                order_labels = []

                for _ in range(len(card_list)):
                        label = Label(
                                text="",
                                size_hint=(None, 1),
                                width=100,
                                halign="center",
                                valign="middle"
                        )
                        label.bind(size=label.setter("text_size"))  # Adjust text alignment

                        order_labels.append(label)
                        order_layout.add_widget(label)

                layout.add_widget(order_layout)

                # Add reset and confirm buttons
                control_layout = BoxLayout(size_hint=(1, None), height=50, spacing=10)
                reset_button = Button(
                        text="Reset",
                        size_hint=(1, None),
                        on_release=lambda instance: reset_order()
                        )
                confirm_button = Button(
                        text="Confirm",
                        size_hint=(1, None),
                        on_release=lambda instance: confirm_order()
                        )
                control_layout.add_widget(reset_button)
                control_layout.add_widget(confirm_button)
                layout.add_widget(control_layout)

                # Add the layout to the modal
                modal.add_widget(layout)
                modal.open()
                self.IsModalOpen = True

                # --- Helper Functions ---

                def update_order(button, card):
                        """
                        Updates the chosen order when a card button is clicked.

                        Parameters:
                                button (Button): The button associated with the card.
                                card (Card): The card object being ordered.
                        """
                        if card in chosen_order:
                                return  # Ignore if the card is already chosen

                        chosen_order.append(card)
                        index = len(chosen_order) - 1
                        order_labels[index].text = card.name
                        button.disabled = True  # Disable the button after it's clicked
                        #can we also update the instruction label to show progress?
                        instruction_label.text = f"Chosen {len(chosen_order)}/{len(card_list)} cards."
                        #and append the Chosen # beside the button text?
                        button.text = f"{button.text} (Chosen {len(chosen_order)})"

                def reset_order():
                        """Resets the chosen order and enables all buttons."""
                        chosen_order.clear()
                        for label in order_labels:
                                label.text = ""
                        for button in card_buttons:
                                button.disabled = False
                                button.text = button.text.split(" (Chosen")[0]  # Reset button text
                        instruction_label.text = "Click the cards in the order you want them.\nThe first card you click will be the top-most."

                def confirm_order():
                        """Confirms the chosen order and calls the callback with the ordered list."""
                        if len(chosen_order) == len(card_list):
                                callback(chosen_order)  # Pass the ordered list to the callback
                                modal.dismiss()
                                self.IsModalOpen = False
                        else:
                                instruction_label.text = "Please choose an order for all cards before confirming."

        def _add_state_indicators_to_popup(self, card, card_image_widget, card_float_layout):
                """Add state indicator (Silence/DreamCopy) overlay images to a card details popup.

                card_float_layout is a FloatLayout that wraps the card_image_widget.
                Since both the card image and the indicator Images share the same
                FloatLayout parent, their coordinate systems align perfectly.
                """
                indicators = []
                cfg = SI_MODAL
                for _key, _icfg in cfg.get("indicators", {}).items():
                        _src = _icfg.get("source", "")
                        flag_attr = _icfg.get("flag_attr", "")
                        is_active = bool(getattr(card, flag_attr, False))
                        if _src and os.path.exists(_src):
                                _ind = Image(
                                        source=_src,
                                        size_hint=(None, None),
                                        allow_stretch=True,
                                        keep_ratio=True,
                                        opacity=1 if is_active else 0,
                                )
                                card_float_layout.add_widget(_ind)
                                indicators.append((_key, _icfg, _ind))

                def _update_indicator_positions(*_args):
                        ci = card_image_widget
                        if ci is None:
                                return
                        size_ratio_x = cfg.get("size_ratio_x", 0.28)
                        size_ratio_y = cfg.get("size_ratio_y", 0.28)
                        margin_right = cfg.get("margin_right_px", 4)
                        margin_top = cfg.get("margin_top_px", 4)
                        stack_spacing = cfg.get("stack_spacing_px", 2)
                        ind_w = max(1, int(ci.width * size_ratio_x))
                        ind_h = max(1, int(ci.height * size_ratio_y))
                        y_cursor = ci.top - margin_top - ind_h
                        for _key, _icfg, _ind in indicators:
                                _ind.size = (ind_w, ind_h)
                                if _ind.opacity > 0:
                                        _ind.pos = (ci.right - margin_right - ind_w, y_cursor)
                                        y_cursor -= ind_h + stack_spacing
                                else:
                                        _ind.pos = (-100, -100)

                ci = card_image_widget
                ci.bind(pos=_update_indicator_positions, size=_update_indicator_positions)
                # Schedule an initial position update after the popup is laid out
                Clock.schedule_once(lambda dt: _update_indicator_positions(), 0.05)
                #should we move the card image float here? 
                #card_float_layout.pos_hint=

        def _add_holo_to_card_image(self, card, card_image_widget, parent_layout):
                """Add a holo overlay for a card image in a popup, if the card has one.
                Returns the HoloCardWidget or None.  Caller must clean up via cleanup().
                """
                if not is_card_holo(card.card_number):
                        return None
                holo = HoloCardWidget(card_number=card.card_number, card_size=(1, 1))
                parent_layout.add_widget(holo)
                ci = card_image_widget
                def _try(dt, retries=0):
                        if holo.parent is None:
                                return
                        nw, nh = ci.norm_image_size
                        if nw > 0 and nh > 0:
                                holo._card_size = (nw, nh)
                                holo.size = (nw, nh)
                                holo.pos = (ci.center_x - nw / 2, ci.center_y - nh / 2)
                                holo.load_and_start(start_clock=True)
                        elif retries < 30:
                                Clock.schedule_once(lambda d, r=retries+1: _try(d, r), 0.05)
                Clock.schedule_once(_try, 0)
                return holo

        def show_card_details_popup(self, card):
                if Modal_Helper._headless_sim:
                        return
                """Show the standard card details popup used by list/modals and hand inspector."""
                details_popup = Popup(
                        title=f"Details: {card.name}",
                        size_hint=(0.25, 0.55),
                        auto_dismiss=True
                )
                details_popup.background = ""
                details_popup.background_color = (0.30, 0.28, 0.40, 0.95)
                details_popup.title_color = (0.85, 0.80, 1.0, 1)

                details_layout = BoxLayout(orientation="vertical", padding=5, spacing=5)

                card_pic = getattr(card, "picture", "") or ""
                cn = getattr(card, "card_number", 0)
                if 1 <= cn <= 35:
                    from game.ui.collection_helper import resolve_card_art_path
                    card_pic = resolve_card_art_path(cn, card_pic)
                image_source = card_pic if os.path.exists(card_pic) else get_equipped_cardback_path()
                card_image = Image(
                        source=image_source,
                )
                # Wrap in FloatLayout for absolute positioning of state indicators
                card_float = FloatLayout(size_hint=(1, 1.85))
                card_image.size_hint = (1, 1)
                card_image.pos_hint = {"x": 0.0, "y": 0.0}
                card_float.add_widget(card_image)
                details_layout.add_widget(card_float)

                # Add state indicator overlays
                self._add_state_indicators_to_popup(card=card, card_image_widget=card_image, card_float_layout=card_float)

                # Add holo overlay if card has one
                _holo = self._add_holo_to_card_image(card, card_image, card_float)
                if _holo:
                        details_popup.bind(on_dismiss=lambda *a, h=_holo: h.cleanup())

                text = self._format_card_detail_text(card)

                card_text = Label(
                        text=text,
                        markup=True,
                        halign="left",
                        valign="top",
                        size_hint_y=None,
                        font_name=game_assets.font_path('Neuton-Regular.ttf'),
                        font_size='18sp',
                        color=(0.92, 0.90, 0.96, 1),
                )

                card_text.bind(
                        texture_size=lambda inst, val: setattr(inst, "height", val[1]),
                        size=lambda inst, val: setattr(inst, "text_size", (val[0], None))
                )

                scroll = ScrollView(size_hint=(1, 1))
                scroll.add_widget(card_text)
                details_layout.add_widget(scroll)

                close_button = Button(
                        text="Close",
                        size_hint=(1, None),
                        height=40,
                        background_normal="",
                        background_down="",
                        background_color=(0.80, 0.60, 0.70, 1),
                        color=(0.1, 0.1, 0.3, 1),
                        font_name=game_assets.font_path('Neuton-Bold.ttf'),
                        font_size='18sp',
                        on_release=lambda *args: details_popup.dismiss()
                )
                details_layout.add_widget(close_button)

                details_popup.content = details_layout
                details_popup.open()

        def show_card_list_modal(self, card_list, callback=None, on_dismiss=None, **kwargs):
                """
                Displays a modal to show a list of given cards, with the ability to click and see the card details.
                No selections happen within this modal, aside from viewing.

                Parameters:
                card_list (list): List of Card objects.
                callback (function): Function to call with the selected card... Useful in some scenarios.
                on_dismiss (function): Function to call when the modal is dismissed.
                """
                # Create the modal
                size_hint = kwargs.get('size_hint', (0.5, 0.5))
                modal = ModalView(size_hint=size_hint)
                modal.background = ""
                modal.background_color = (0, 0, 0, 0)
                if 'pos_hint' in kwargs:
                        modal.pos_hint = kwargs['pos_hint']

                # Dark pastel purple background canvas
                with modal.canvas.before:
                        Color(0.30, 0.28, 0.40, 0.95)
                        modal._modal_bg_rect = Rectangle(size=modal.size, pos=modal.pos)
                        Color(0.55, 0.50, 0.70, 0.90)
                        modal._modal_border = Line(rounded_rectangle=(0, 0, 0, 0, 18), width=1.2)
                def _sync_modal_bg(inst, *args):
                        inst._modal_bg_rect.size = inst.size
                        inst._modal_bg_rect.pos = inst.pos
                        inst._modal_border.rounded_rectangle = (inst.x, inst.y, inst.width, inst.height, 18)
                modal.bind(size=_sync_modal_bg, pos=_sync_modal_bg)

                layout = BoxLayout(orientation="vertical", padding=10, spacing=10)

                #before we add the instruction, check if there is a title keyword
                if 'title' in kwargs:
                        title_row = BoxLayout(orientation="horizontal", size_hint_y=0.1, spacing=6)
                        title_txt = f"[b]{kwargs['title']}[/b]"
                        Title_label = Label(
                                text=title_txt,
                                halign='center',
                                valign='middle',
                                size_hint=(1, 1),
                                markup=True,
                                font_name=game_assets.font_path('Neuton-Bold.ttf'),
                                font_size='24sp',
                                color=(0.85, 0.80, 1.0, 1),
                        )
                        Title_label.bind(size=lambda inst, val: setattr(inst, "text_size", val))
                        title_row.add_widget(Title_label)

                        if kwargs.get('show_close_x', False):
                                x_button = Button(
                                        text="X",
                                        size_hint=(None, 1),
                                        width=38,
                                        background_normal="",
                                        background_down="",
                                        background_color=(0.86, 0.40, 0.44, 0.95),
                                        color=(1, 1, 1, 1),
                                )
                                x_button.bind(on_release=lambda *_args: _do_release())
                                title_row.add_widget(x_button)

                        layout.add_widget(title_row)

                # Optional caller-supplied panel. When present it gets its own
                # column to the RIGHT of the card list -- so the list keeps its
                # full height instead of being pushed down -- and the caller widens
                # the modal to make room. `card_area` is whatever holds the list:
                # the modal itself when there is no panel, the left column when
                # there is.
                extra_panel = kwargs.get("extra_panel")
                card_area = layout
                if extra_panel is not None:
                        card_list_width = kwargs.get("card_list_width", 0.5)
                        body = BoxLayout(orientation="horizontal", spacing=10, size_hint=(1, 1))
                        card_area = BoxLayout(
                                orientation="vertical",
                                spacing=10,
                                size_hint=(card_list_width, 1),
                        )
                        panel_col = BoxLayout(
                                orientation="vertical",
                                spacing=10,
                                size_hint=(max(0.0, 1.0 - card_list_width), 1),
                        )
                        panel_col.add_widget(extra_panel)
                        # Keeps the panel top-aligned rather than vertically stretched.
                        panel_col.add_widget(Widget(size_hint=(1, 1)))
                        body.add_widget(card_area)
                        body.add_widget(panel_col)
                        layout.add_widget(body)

                def _is_section_header(entry):
                        return isinstance(entry, dict) and "section_header" in entry

                list_size = sum(1 for entry in card_list if not _is_section_header(entry))
                # Instruction label
                instruction_label = Label(
                        text=f"[{list_size} unique Cards]. Click on a card to view its details.",
                        size_hint=(1, None),
                        height=60,
                        font_name=game_assets.font_path('Neuton-Regular.ttf'),
                        font_size='22sp',
                        color=(0.92, 0.90, 0.96, 1),
                )
                card_area.add_widget(instruction_label)

                ## Add a ScrollView to display the list of cards
                scroll_view = ScrollView(size_hint=(1, 1), do_scroll_x=False, do_scroll_y=True)
                card_list_layout = BoxLayout(orientation="vertical", size_hint_y=None, spacing=10)
                card_list_layout.bind(minimum_height=card_list_layout.setter("height"))  # Dynamic height for scrolling

                #helper function to show the selected cards details
                def show_card_details(card):
                        details_popup = Popup(
                                title=f"Details: {card.name}",
                                size_hint=(0.25, 0.55),
                                auto_dismiss=True
                        )
                        details_popup.background = ""
                        details_popup.background_color = (0.30, 0.28, 0.40, 0.95)
                        details_popup.title_color = (0.85, 0.80, 1.0, 1)

                        details_layout = BoxLayout(orientation="vertical", padding=5, spacing=5)

                        # Image (scaled down)
                        card_pic4 = getattr(card, "picture", "") or ""
                        cn4 = getattr(card, "card_number", 0)
                        if 1 <= cn4 <= 35:
                            from game.ui.collection_helper import resolve_card_art_path
                            card_pic4 = resolve_card_art_path(cn4, card_pic4)
                        image_source = card_pic4 if os.path.exists(card_pic4) else get_equipped_cardback_path()
                        card_image = Image(
                                source=image_source
                        )

                        # Wrap in FloatLayout for absolute positioning of state indicators
                        card_float = FloatLayout(size_hint=(1, 1.85))
                        card_image.size_hint = (1, 1)
                        card_image.pos_hint = {"x": 0.0, "y": 0.0}
                        card_float.add_widget(card_image)
                        details_layout.add_widget(card_float)

                        # Add state indicator overlays
                        self._add_state_indicators_to_popup(card=card, card_image_widget=card_image, card_float_layout=card_float)

                        # Holo overlay
                        _holo = self._add_holo_to_card_image(card, card_image, card_float)
                        if _holo:
                                details_popup.bind(on_dismiss=lambda *a, h=_holo: h.cleanup())

                        # Text label
                        text = self._format_card_detail_text(card)

                        card_text = Label(
                                text=text,
                                markup=True,
                                halign="left",
                                valign="top",
                                size_hint_y=None,
                                font_name=game_assets.font_path('Neuton-Regular.ttf'),
                                font_size='18sp',
                                color=(0.92, 0.90, 0.96, 1),
                        )

                        # Proper wrapping
                        card_text.bind(
                                texture_size=lambda inst, val: setattr(inst, "height", val[1]),
                                size=lambda inst, val: setattr(inst, "text_size", (val[0], None))
                        )

                        # Scrollable text
                        scroll = ScrollView(size_hint=(1, 1))
                        scroll.add_widget(card_text)
                        details_layout.add_widget(scroll)

                        # Close button
                        close_button = Button(
                                text="Close",
                                size_hint=(1, None),
                                height=40,
                                background_normal="",
                                background_down="",
                                background_color=(0.80, 0.60, 0.70, 1),
                                color=(0.1, 0.1, 0.3, 1),
                                font_name=game_assets.font_path('Neuton-Bold.ttf'),
                                font_size='18sp',
                                on_release=lambda *args: details_popup.dismiss()
                        )
                        details_layout.add_widget(close_button)

                        details_popup.content = details_layout
                        details_popup.open()

                # Create a button for each card in the list
                for entry in card_list:
                        if _is_section_header(entry):
                                header_text = entry.get("section_header", "")
                                header_button = Button(
                                        text=f"[b]{header_text}[/b]",
                                        markup=True,
                                        size_hint=(1, None),
                                        height=44,
                                        background_normal="",
                                        background_down="",
                                        background_color=(0.20, 0.22, 0.30, 0.95),
                                        color=(0.95, 0.95, 1.0, 1.0),
                                        font_name=game_assets.font_path('Neuton-Bold.ttf'),
                                        font_size='20sp',
                                        disabled=True,
                                )
                                card_list_layout.add_widget(header_button)
                                continue

                        if isinstance(entry, tuple) and len(entry) == 2:
                                card, count = entry
                        else:
                                card, count = entry, 1

                        button_text = card.name if count == 1 else f"{card.name} x{count}"
                        button = Button(
                        text=button_text,
                        size_hint=(1, None),
                        height=55,
                        font_name=game_assets.font_path('Neuton-Regular.ttf'),
                        font_size='22sp',
                        on_release=lambda instance, card=card: show_card_details(card)
                        )
                        # Apply mana gradient if card has mana cost
                        mana_gradient_colors = self._get_card_mana_gradient_colors(card)
                        fallback = (0.75, 0.80, 0.90, 0.95)
                        self._apply_button_mana_gradient(button, mana_gradient_colors, fallback)
                        card_list_layout.add_widget(button)

                # Add the ScrollView with the card list to the modal
                scroll_view.add_widget(card_list_layout)
                card_area.add_widget(scroll_view)

                def _do_release(zodal=None):
                        modal.dismiss()
                        # Don't call on_dismiss() here - the on_dismiss binding handles it
                        return
                ## Add a dismiss button (optional when caller provides top-right X close).
                if not kwargs.get('hide_dismiss_button', False):
                        dismiss_button = Button(
                                text="Dismiss",
                                size_hint=(0.15, None),
                                height=40,
                                background_normal="",
                                background_down="",
                                background_color=(0.80, 0.60, 0.70, 1),
                                color=(0.1, 0.1, 0.3, 1),
                                font_name=game_assets.font_path('Neuton-Bold.ttf'),
                                font_size='20sp',
                        )
                        dismiss_button.bind(on_release=_do_release)  # Close the modal when clicked
                        layout.add_widget(dismiss_button)

                # Add the layout to the modal
                modal.add_widget(layout)

                # Bind on_dismiss to call the callback (for click-outside dismissal)
                if on_dismiss:
                    def _on_dismiss_callback(instance):
                        on_dismiss()
                    modal.bind(on_dismiss=_on_dismiss_callback)

                modal.open()
                return modal

        def show_card_list_with_question(
                self,
                message,
                card_list,
                options,
                callback=None,
                dismissal_callback=None,
                may_choice=False,
                option_display_text=None,
                option_colors=None,
                **kwargs
        ):
                """
                Shows a modal with:
                - A message/question at the top
                - A scrollable list of cards (click to view details)
                - A row of option buttons at the bottom
                - Returns ONLY the chosen option string to callback(option)

                Parameters:
                        message (str): The question or prompt text.
                        card_list (list[Card]): Cards to display for inspection.
                        options (list[str]): Option strings to choose from.
                        callback (function): Called with the chosen option.
                        dismissal_callback (function): Called if dismissed without choosing.
                        may_choice (bool): If True, modal can be dismissed without choosing.
                        option_display_text (dict[str, str] | None): Optional display text by option value.
                        option_colors (dict[str, tuple] | None): Optional RGBA button colors by option value.
                        **kwargs: Optional 'title' (str) for a header label.
                """

                # Modal with dark pastel purple background
                modal = ModalView(size_hint=(0.8, 0.8))
                modal.background = ""
                modal.background_color = (0, 0, 0, 0)
                modal._dismissed_by_choice = False

                # Dark pastel purple background canvas
                with modal.canvas.before:
                        Color(0.30, 0.28, 0.40, 0.95)
                        modal._modal_bg_rect = Rectangle(size=modal.size, pos=modal.pos)
                        Color(0.55, 0.50, 0.70, 0.90)
                        modal._modal_border = Line(rounded_rectangle=(0, 0, 0, 0, 18), width=1.2)
                def _sync_modal_bg(inst, *args):
                        inst._modal_bg_rect.size = inst.size
                        inst._modal_bg_rect.pos = inst.pos
                        inst._modal_border.rounded_rectangle = (inst.x, inst.y, inst.width, inst.height, 18)
                modal.bind(size=_sync_modal_bg, pos=_sync_modal_bg)

                if not may_choice:
                        modal.auto_dismiss = False

                # Main vertical layout
                main_layout = BoxLayout(orientation="vertical", spacing=10, padding=10)

                # Optional title label
                if 'title' in kwargs:
                        title_label = Label(
                                text=f"[b]{kwargs['title']}[/b]",
                                markup=True,
                                font_name=game_assets.font_path('Neuton-Bold.ttf'),
                                font_size='24sp',
                                color=(0.85, 0.80, 1.0, 1),
                                halign='center',
                                valign='middle',
                                size_hint_y=None,
                                height=40
                        )
                        title_label.bind(size=title_label.setter("text_size"))
                        main_layout.add_widget(title_label)

                # Message label
                message_label = Label(
                        text=message,
                        font_name=game_assets.font_path('Neuton-Regular.ttf'),
                        font_size="24sp",
                        color=(0.92, 0.90, 0.96, 1),
                        halign="center",
                        valign="middle",
                        size_hint_y=None,
                        height=60
                )
                message_label.bind(size=message_label.setter("text_size"))
                main_layout.add_widget(message_label)

                # Scrollable card list
                scroll_view = ScrollView(size_hint=(1, 1), do_scroll_x=False, do_scroll_y=True)
                card_list_layout = BoxLayout(orientation="vertical", size_hint_y=None, spacing=10)
                card_list_layout.bind(minimum_height=card_list_layout.setter("height"))

                # Card detail popup helper
                def show_card_details(card):
                        details_popup = Popup(
                        title=f"Details: {card.name}",
                        size_hint=(0.25, 0.55),
                        auto_dismiss=True
                        )
                        details_popup.background = ""
                        details_popup.background_color = (0.30, 0.28, 0.40, 0.95)
                        details_popup.title_color = (0.85, 0.80, 1.0, 1)

                        details_layout = BoxLayout(orientation="vertical", padding=5, spacing=5)

                        # Card image
                        card_pic3 = getattr(card, "picture", "") or ""
                        cn3 = getattr(card, "card_number", 0)
                        if 1 <= cn3 <= 35:
                            from game.ui.collection_helper import resolve_card_art_path
                            card_pic3 = resolve_card_art_path(cn3, card_pic3)
                        image_source = card_pic3 if os.path.exists(card_pic3) else get_equipped_cardback_path()
                        card_image = Image(source=image_source)

                        # Wrap in FloatLayout for absolute positioning of state indicators
                        card_float = FloatLayout(size_hint=(1, 1.85))
                        card_image.size_hint = (1, 1)
                        card_image.pos_hint = {"x": 0.0, "y": 0.0}
                        card_float.add_widget(card_image)
                        details_layout.add_widget(card_float)

                        # Add state indicator overlays
                        self._add_state_indicators_to_popup(card, card_image, card_float)

                        # Holo overlay
                        _holo = self._add_holo_to_card_image(card, card_image, card_float)
                        if _holo:
                                details_popup.bind(on_dismiss=lambda *a, h=_holo: h.cleanup())

                        # Card text
                        text = (
                        f"[b]Name:[/b] {card.name}\n"
                        f"[b]Type:[/b] {card.card_type}\n"
                        f"[b]Cost:[/b] {card.mana_cost}\n"
                        f"[b]Text:[/b] {card.text}"
                        f"[b]Name:[/b] {card.name}\n"
                        f"[b]Type:[/b] {card.card_type}\n"
                        f"[b]Cost:[/b] {card.mana_cost}\n"
                        f"[b]Text:[/b] {card.text}"
                        )
                        if getattr(card, "is_silenced", False):
                                text += "\n[i][u]SILENCED[/u][/i]"

                        if getattr(card, "is_dream_created", False):
                                text += "\n[i][u]DREAM COPY[/u][/i]"

                        card_text = Label(
                                text=text,
                                markup=True,
                                halign="left",
                                valign="top",
                                size_hint_y=None,
                                font_name=game_assets.font_path('Neuton-Regular.ttf'),
                                font_size='18sp',
                                color=(0.92, 0.90, 0.96, 1),
                        )
                        card_text.bind(
                                texture_size=lambda inst, val: setattr(inst, "height", val[1]),
                                size=lambda inst, val: setattr(inst, "text_size", (val[0], None))
                        )

                        scroll = ScrollView(size_hint=(1, 1))
                        scroll.add_widget(card_text)
                        details_layout.add_widget(scroll)

                        close_button = Button(
                                text="Close",
                                size_hint=(1, None),
                                height=40,
                                background_normal="",
                                background_down="",
                                background_color=(0.80, 0.60, 0.70, 1),
                                color=(0.1, 0.1, 0.3, 1),
                                font_name=game_assets.font_path('Neuton-Bold.ttf'),
                                font_size='18sp',
                                on_release=lambda *args: details_popup.dismiss()
                        )
                        details_layout.add_widget(close_button)

                        details_popup.content = details_layout
                        details_popup.open()

                # Add card buttons with mana gradient
                for card in card_list:
                        btn = Button(
                        text=card.name,
                        size_hint=(1, None),
                        height=55,
                        font_name=game_assets.font_path('Neuton-Regular.ttf'),
                        font_size='22sp',
                        on_release=lambda inst, c=card: show_card_details(c)
                        )
                        mana_gradient_colors = self._get_card_mana_gradient_colors(card)
                        fallback = (0.75, 0.80, 0.90, 0.95)
                        self._apply_button_mana_gradient(btn, mana_gradient_colors, fallback)
                        card_list_layout.add_widget(btn)

                scroll_view.add_widget(card_list_layout)
                main_layout.add_widget(scroll_view)

                # Option buttons (bottom)
                cols = min(3, len(options))
                button_layout = GridLayout(cols=cols, spacing=10, size_hint_y=None, height=60)

                for opt in options:
                        btn_text = option_display_text.get(opt, opt) if option_display_text else opt
                        btn = Button(
                                text=btn_text,
                                font_name=game_assets.font_path('Neuton-Bold.ttf'),
                                font_size='20sp',
                                background_normal="",
                                background_down="",
                        )

                        if option_colors and opt in option_colors:
                                # background_color only shows reliably when background_normal is empty.
                                btn.background_normal = ""
                                btn.background_color = option_colors[opt]
                        else:
                                btn.background_color = (0.80, 0.60, 0.70, 1)
                                btn.color = (0.1, 0.1, 0.3, 1)

                        btn.bind(on_release=lambda inst, choice=opt: self._choice_callback(
                        modal=modal, callback=callback, choice=choice
                        ))
                        button_layout.add_widget(btn)

                # Optional dismiss button
                if may_choice:
                        dismiss_btn = Button(
                                text="Dismiss",
                                background_normal="",
                                background_down="",
                                background_color=(0.80, 0.60, 0.70, 1),
                                color=(0.1, 0.1, 0.3, 1),
                                font_name=game_assets.font_path('Neuton-Bold.ttf'),
                                font_size='20sp',
                        )
                        dismiss_btn.bind(on_release=lambda inst: modal.dismiss())
                        button_layout.add_widget(dismiss_btn)

                main_layout.add_widget(button_layout)

                # Always bind a dismiss handler so IsModalOpen is reset even when
                # no dismissal_callback is provided (avoids a stuck-open flag).
                def _on_modal_dismiss(instance, *args):
                        if not getattr(instance, "_dismissed_by_choice", False):
                                if dismissal_callback:
                                        dismissal_callback()
                        self.IsModalOpen = False

                modal.bind(on_dismiss=_on_modal_dismiss)

                modal.add_widget(main_layout)
                modal.open()
                self.IsModalOpen = True

        def dismiss_decision_modal(self, decision_id):
                """Dismiss a tracked multiplayer decision modal, if open."""
                modals = getattr(self, "_decision_modals", {})
                modal = modals.pop(str(decision_id), None)
                if modal is not None:
                        modal.dismiss()

        def pick_x_cards_from_card_list_modal(self, num_cards, card_list, callback=None, **kwargs):
                """
                Displays a modal to allow the player to pick cards from a given card list.
                The confirm button is enabled only after selecting the required number of cards.
                """
                # Track the chosen cards
                chosen_cards = []

                # Create the modal
                modal = ModalView(size_hint=(0.5, 0.5))
                
                modal.auto_dismiss=False
                decision_id = kwargs.get("decision_id")
                if decision_id:
                        if not hasattr(self, "_decision_modals"):
                                self._decision_modals = {}
                        self._decision_modals[str(decision_id)] = modal
                dismissed_by_choice = False

                def _on_modal_dismiss(*_args):
                        self.IsModalOpen = False
                        if decision_id and hasattr(self, "_decision_modals"):
                                self._decision_modals.pop(str(decision_id), None)
                        if not dismissed_by_choice:
                                dismissal_callback = kwargs.get("dismissal_callback")
                                if callable(dismissal_callback):
                                        dismissal_callback()

                modal.bind(on_dismiss=_on_modal_dismiss)

                layout = BoxLayout(orientation="vertical", padding=10, spacing=10)

                # Instruction label
                instruction_label = Label(
                        text=f"Click on {num_cards} cards from the list. They'll be used in the order selected.",
                        size_hint=(1, 0.05),
                        height=60
                )

                #if we have a 'pluck' kwarg, change the instruction label to reflect that
                if 'pluck' in kwargs and kwargs['pluck'] == True:
                        instruction_label.text = f"Click on {num_cards} cards from the list to pluck them from your deck. \nTheir names are hidden for now, but they'll be revealed in your hand."
                
                if 'flip' in kwargs and kwargs['flip'] == True:
                        instruction_label.text = f"Click on {num_cards} cards from the list to Flip them. \nThey'll be put on Top in the order chosen."

                #before we add the instruction, cehck if there is a title keyword
                if 'title' in kwargs:
                        title_txt = f"[b]{kwargs['title']}[/b]"
                        Title_label = Label(
                                text=title_txt,
                                halign='center',
                                valign='middle',
                                size_hint_y=0.1,
                                markup=True,
                                font_size=60.0
                        )
                        layout.add_widget(Title_label)

                layout.add_widget(instruction_label)

                # Add a ScrollView to display the list of cards
                scroll_view = ScrollView(size_hint=(1, 1), do_scroll_x=False, do_scroll_y=True)
                card_list_layout = BoxLayout(orientation="vertical", size_hint_y=None, spacing=10)
                card_list_layout.bind(minimum_height=card_list_layout.setter("height"))

                # Helper function to update instruction text and confirm button state
                def update_ui():
                        instruction_label.text = f"Selected {len(chosen_cards)}/{num_cards} cards."
                        #we need to handle a mayDecision here... if we have a 'mayDecision' kwarg, we allow the confirm button to be enabled even if we have less than num_cards selected.
                        if 'mayDecision' in kwargs and kwargs['mayDecision'] == True:
                                confirm_button.disabled = False
                        else:
                                confirm_button.disabled = len(chosen_cards) < num_cards

                #owner_reference = kwargs.get("owner_reference", None)
                button_style_map = {}

                # Separate cards by owner
                player_cards = []
                opponent_cards = []
                
                for card in card_list:
                        if card.owner.name == "OP":
                                opponent_cards.append(card)
                        else:
                                player_cards.append(card)

                def _make_section_header(text):
                        """Create a section header button styled as a label divider."""
                        btn = Button(
                                text=f"[b]{text}[/b]",
                                markup=True,
                                size_hint=(1, None),
                                height=44,
                                background_normal="",
                                background_down="",
                                background_color=(0.20, 0.22, 0.30, 0.95),
                                color=(0.95, 0.95, 1.0, 1.0),
                                disabled=True,
                        )
                        return btn

                def _create_card_button(card, idx, bg_color, icon):
                        """Create a styled card button with selection support."""
                        button = Button(
                                text=f"{icon}{card.name} [{card.card_type.value}]\n{card.text}",
                                background_color=bg_color,
                                halign='center',
                                valign='middle',
                                size_hint=(1, None),
                                height=40,
                                on_release=lambda instance, card=card: select_card(card, instance)
                        )

                        mana_gradient_colors = self._get_card_mana_gradient_colors(card)
                        selected_bg_color = self._shade_variant(bg_color)
                        selected_gradient_colors = [self._shade_variant(color) for color in mana_gradient_colors]

                        button_style_map[button] = {
                                "default_bg_color": bg_color,
                                "default_gradient_colors": mana_gradient_colors,
                                "selected_bg_color": selected_bg_color,
                                "selected_gradient_colors": selected_gradient_colors,
                        }

                        self._apply_button_mana_gradient(button, mana_gradient_colors, bg_color)
                        mana_cost = getattr(card, "mana_cost", {}) or {}
                        if int(mana_cost.get("WHITE", 0)) > 0:
                                button.color = (0.08, 0.08, 0.08, 1)
                                button.disabled_color = (0.08, 0.08, 0.08, 1)

                        # pluck mode: hide card identity
                        if kwargs.get('pluck') is True:
                                button.text = f"OPTION {idx + 1}"

                        # 1) when width changes, update text_size so wrapping can happen
                        def _update_text_size(btn, width):
                                btn.text_size = (width - 20, None)

                        button.bind(width=_update_text_size)

                        # 2) when texture_size changes, update height to fit text
                        def _update_height(btn, texture_size):
                                btn.height = texture_size[1] + 20

                        button.bind(texture_size=_update_height)

                        # 3) make halign/valign actually apply
                        button.text_size = (button.width - 20, None)
                        button.padding_y = 10

                        return button

                # Add section headers and cards
                if player_cards:
                        header_text = "\u25c0 Your Cards"
                        card_list_layout.add_widget(_make_section_header(header_text))
                for idx, card in enumerate(player_cards):
                        button = _create_card_button(card, idx, (0.85, 0.9, 1, 1), "*")
                        card_list_layout.add_widget(button)

                if opponent_cards:
                        card_list_layout.add_widget(_make_section_header("\u25b6 Opponents Cards"))
                for idx, card in enumerate(opponent_cards):
                        button = _create_card_button(card, idx, (1, 0.85, 0.85, 1), "")
                        card_list_layout.add_widget(button)

                scroll_view.add_widget(card_list_layout)
                layout.add_widget(scroll_view)

                # Add control buttons (Confirm and Clear)
                control_layout = BoxLayout(size_hint=(1, None), height=50, spacing=10)

                confirm_button = Button(
                        text="Confirm",
                        size_hint=(1, None),
                        height=50,
                        disabled=True,  # Initially disabled
                        on_release=lambda instance: confirm_selection()
                )
                #check if there is a may_decision kwarg, if so, we enable the confirm button from the start.
                if 'mayDecision' in kwargs and kwargs['mayDecision'] == True:
                        confirm_button.disabled = False

                clear_button = Button(
                        text="Clear",
                        size_hint=(1, None),
                        height=50,
                        on_release=lambda instance: clear_selection()
                )

                control_layout.add_widget(confirm_button)
                control_layout.add_widget(clear_button)
                layout.add_widget(control_layout)

                # Add the layout to the modal and open it
                modal.add_widget(layout)
                modal.open()
                self.IsModalOpen = True

                # --- Helper Functions ---
                def select_card(card, button):
                        """Add a card to the chosen list and update UI."""
                        if card not in chosen_cards and len(chosen_cards) < num_cards:
                                chosen_cards.append(card)
                                style = button_style_map.get(button, {})
                                self._apply_button_mana_gradient(
                                        button,
                                        style.get("selected_gradient_colors", []),
                                        style.get("selected_bg_color", (0.85, 0.85, 0.85, 1)),
                                )
                                button.disabled = True  # Disable the button after selection
                                button.text = f"{button.text} (Chosen)"
                        #button.markup=True #allows underlines/strikeout "[u]Underlined[/u] and [s]Struck[/s]"
                        update_ui()

                def clear_selection():
                        """Clear all selected cards and reset the UI."""
                        chosen_cards.clear()
                        for child in card_list_layout.children:
                                child.disabled = False  # Re-enable all buttons
                                child.text = child.text.split(" (Chosen")[0]  # Reset button text
                                style = button_style_map.get(child, {})
                                self._apply_button_mana_gradient(
                                        child,
                                        style.get("default_gradient_colors", []),
                                        style.get("default_bg_color", (0.85, 0.85, 0.85, 1)),
                                )
                        update_ui()

                def confirm_selection():
                        """Pass the chosen cards to the callback and close the modal."""
                        nonlocal dismissed_by_choice
                        dismissed_by_choice = True
                        if len(chosen_cards) == num_cards: 
                                if callback:
                                        callback(chosen_cards)
                        elif 'mayDecision' in kwargs and kwargs['mayDecision'] == True:
                                if callback:
                                        callback(chosen_cards)
                        self.IsModalOpen = False;
                        modal.dismiss()

        def pick_mana_allocation_modal(self, needed, available, callback=None, **kwargs):
                """Prompt the player to split a flexible "any mana" cost across colours.

                needed    -- total mana that must be assigned
                available -- {COLOR: max_amount}; only colours with a positive cap
                             are offered at all, so the player can see why.
                callback  -- called with {COLOR: amount} whose amounts sum to `needed`

                Optional kwargs: title, decision_id, dismissal_callback.
                Dismissing aborts before any mana is spent -- a half-paid Deck Power
                must never be possible.
                """
                if Modal_Helper._headless_sim:
                        return

                from deck_power_loader import MANA_COLORS as _COLOR_KEYS, COLOR_LABELS
                from game.ui.ManaHaloWidget import MANA_COLORS as _COLOR_RGBA

                needed = int(needed)
                caps = {}
                for color in _COLOR_KEYS:
                        amount = int((available or {}).get(color, 0) or 0)
                        if amount > 0:
                                caps[color] = amount

                if needed <= 0 or not caps:
                        if callback:
                                callback({})
                        return

                allocation = {color: 0 for color in caps}
                dismissed_by_choice = False

                modal = ModalView(size_hint=(0.38, 0.52))
                modal.auto_dismiss = False
                modal.background = ""
                modal.background_color = (0, 0, 0, 0)

                decision_id = kwargs.get("decision_id")
                if decision_id:
                        if not hasattr(self, "_decision_modals"):
                                self._decision_modals = {}
                        self._decision_modals[str(decision_id)] = modal

                def _on_dismiss(*_args):
                        self.IsModalOpen = False
                        if decision_id and hasattr(self, "_decision_modals"):
                                self._decision_modals.pop(str(decision_id), None)
                        if not dismissed_by_choice:
                                dismissal = kwargs.get("dismissal_callback")
                                if callable(dismissal):
                                        dismissal()

                modal.bind(on_dismiss=_on_dismiss)

                with modal.canvas.before:
                        Color(0.30, 0.28, 0.40, 0.97)
                        _bg = Rectangle(size=modal.size, pos=modal.pos)
                        Color(0.55, 0.50, 0.70, 0.90)
                        _border = Line(rounded_rectangle=(0, 0, 0, 0, 18), width=1.2)

                def _sync_bg(inst, *_args):
                        _bg.size = inst.size
                        _bg.pos = inst.pos
                        _border.rounded_rectangle = (inst.x, inst.y, inst.width, inst.height, 18)

                modal.bind(size=_sync_bg, pos=_sync_bg)
                _sync_bg(modal)

                root = BoxLayout(orientation="vertical", padding=14, spacing=8)
                root.add_widget(Label(
                        text=kwargs.get("title", "Pay Mana"),
                        size_hint_y=None, height=44, bold=True, markup=True,
                        font_name=game_assets.font_path("Neuton-Bold.ttf"),
                        font_size="30sp", color=(0.95, 0.90, 0.65, 1.0),
                ))

                remaining_label = Label(
                        text="", size_hint_y=None, height=34,
                        font_name=game_assets.font_path("Neuton-Regular.ttf"),
                        font_size="24sp", color=(0.95, 0.93, 0.88, 1.0),
                )
                root.add_widget(remaining_label)

                rows = BoxLayout(orientation="vertical", spacing=6, size_hint=(1, 1))
                root.add_widget(rows)

                confirm_button = Button(
                        text="Confirm", size_hint_y=None, height=48, disabled=True,
                        font_name=game_assets.font_path("Neuton-Regular.ttf"), font_size="26sp",
                )
                cancel_button = Button(
                        text="Cancel", size_hint_y=None, height=42,
                        font_name=game_assets.font_path("Neuton-Regular.ttf"), font_size="24sp",
                )

                counter_labels = {}

                def _total():
                        return sum(allocation.values())

                def _refresh():
                        assigned = _total()
                        remaining_label.text = (
                                f"Assign {needed - assigned} more"
                                if assigned < needed else "Ready"
                        )
                        for color, label in counter_labels.items():
                                label.text = str(allocation[color])
                        confirm_button.disabled = _total() != needed

                def _make_row(color):
                        row = BoxLayout(orientation="horizontal", size_hint_y=None,
                                        height=44, spacing=6)
                        swatch = Label(
                                text=f"{COLOR_LABELS.get(color, color)}  (max {caps[color]})",
                                size_hint_x=0.55, halign="left", valign="middle",
                                color=_COLOR_RGBA.get(color, (1, 1, 1, 1)),
                                font_name=game_assets.font_path("Neuton-Regular.ttf"),
                                font_size="22sp",
                        )
                        swatch.bind(size=lambda inst, sz: setattr(inst, "text_size", sz))

                        minus = Button(text="-", size_hint_x=0.12)
                        count = Label(text="0", size_hint_x=0.11, font_size="24sp")
                        plus = Button(text="+", size_hint_x=0.12)
                        counter_labels[color] = count

                        def _add(_btn, c=color):
                                if _total() >= needed or allocation[c] >= caps[c]:
                                        return
                                allocation[c] += 1
                                _refresh()

                        def _sub(_btn, c=color):
                                if allocation[c] <= 0:
                                        return
                                allocation[c] -= 1
                                _refresh()

                        plus.bind(on_release=_add)
                        minus.bind(on_release=_sub)
                        row.add_widget(swatch)
                        row.add_widget(minus)
                        row.add_widget(count)
                        row.add_widget(plus)
                        return row

                for color in caps:
                        rows.add_widget(_make_row(color))
                rows.add_widget(Label(size_hint_y=1))

                def _confirm(*_args):
                        nonlocal dismissed_by_choice
                        if _total() != needed:
                                return
                        dismissed_by_choice = True
                        if callback:
                                callback({c: a for c, a in allocation.items() if a > 0})
                        self.IsModalOpen = False
                        modal.dismiss()

                def _cancel(*_args):
                        self.IsModalOpen = False
                        modal.dismiss()

                confirm_button.bind(on_release=_confirm)
                cancel_button.bind(on_release=_cancel)
                root.add_widget(confirm_button)
                root.add_widget(cancel_button)
                modal.add_widget(root)

                _refresh()
                self.IsModalOpen = True
                modal.open()

        def toggle_information_table_modal(self, info_table_list, title, callback=None):
                if Modal_Helper._headless_sim:
                        return
                """ Function to toggle an information table modal on or off.
                To start with, this will be used for the effects list.

                If the IsInfoTableOpen flag is False, it creates and opens the modal.
                If the flag is True, it closes the modal.

                The Modal should not take the focus of the window, and should be dismissable by clicking outside of it or pressing a dismiss button.

                Parameters:
                        info_table_list (list): List of strings to display in the information table.
                        isOpen (bool): Flag indicating whether to open or close the modal.
                        callback (function): Function to call when the modal is closed (optional).
                """

                # If modal is already open, close it
                if getattr(self, "IsInfoTableOpen", False):
                        if hasattr(self, "info_modal"):
                                self.info_modal.dismiss()
                        return

                # Create the modal, tall enough for exactly what it is about to show
                modal_height = info_table_modal_height(info_table_list, Window.height)
                self.info_modal = ModalView(
                                        size_hint=(0.22, None),
                                        height=modal_height,
                                        pos_hint={"x": 0.0, "y": 0.32},
                                        auto_dismiss=True
                                        )
                self.info_modal.overlay_color = (0, 0, 0, 0.15)   # light dim
                # Dark pastel purple background (matches pastel menu aesthetic)
                with self.info_modal.canvas.before:
                    from kivy.graphics import Color, Rectangle
                    Color(0.30, 0.28, 0.40, 0.95)  # Dark pastel purple RGBA
                    self.info_modal._bg_rect = Rectangle(size=self.info_modal.size, pos=self.info_modal.pos)
                def _update_info_bg(inst, *args):
                    inst._bg_rect.size = inst.size
                    inst._bg_rect.pos = inst.pos
                self.info_modal.bind(size=_update_info_bg, pos=_update_info_bg)

                layout = BoxLayout(
                        orientation="vertical",
                        padding=INFO_MODAL_PADDING,
                        spacing=INFO_MODAL_SPACING,
                )

                # Title label - larger, bold, lighter pastel
                title_label = Label(
                        text=f"[b]{str(title)}[/b]",
                        markup=True,
                        font_size="16sp",
                        color=(0.75, 0.82, 1.0, 1),  # Lighter pastel blue
                        size_hint=(1, None),
                        height=INFO_MODAL_TITLE_HEIGHT,
                        halign="center",
                        valign="middle"
                )
                title_label.bind(size=lambda inst, val: setattr(inst, "text_size", val))
                layout.add_widget(title_label)

                # Add a ScrollView to display the information table
                scroll_view = ScrollView(
                        size_hint=(1, 1), 
                        do_scroll_x=False, 
                        do_scroll_y=True
                )        
                info_layout = BoxLayout(orientation="vertical", size_hint_y=None, spacing=10)
                info_layout.bind(minimum_height=info_layout.setter("height"))

                # Create a label for each item in the info table
                for info in info_table_list:
                    # Check if this is a section header (starts with ---- and ends with ----)
                    if is_info_divider(info):
                        label = Label(
                                text=f"[i]{str(info)}[/i]",
                                markup=True,
                                color=(0.65, 0.65, 0.88, 1),  # Lighter purple-blue for dividers
                                size_hint=(1, None),
                                height=INFO_MODAL_DIVIDER_HEIGHT,
                                halign="center",
                                valign="middle"
                        )
                    else:
                        label = Label(
                                text=str(info),
                                color=(0.78, 0.85, 1.0, 1),  # Lighter pastel blue font
                                size_hint=(1, None),
                                height=INFO_MODAL_LINE_HEIGHT,
                                halign="left",
                                valign="middle"
                        )
                    label.bind(size=lambda inst, val: setattr(inst, "text_size", val))
                    info_layout.add_widget(label)

                scroll_view.add_widget(info_layout)
                layout.add_widget(scroll_view)

                # Add a dismiss button - styled
                dismiss_button = Button(
                        text="Dismiss",
                        size_hint=(0.35, None),
                        height=INFO_MODAL_BUTTON_HEIGHT,
                        background_normal="",
                        background_down="",
                        background_color=(0.8, 0.6, 0.7, 1),
                        color=(0.1, 0.1, 0.3, 1),
                        on_release=lambda btn: self.info_modal.dismiss()
                )
                layout.add_widget(dismiss_button)

                # Add the layout to the modal
                self.info_modal.add_widget(layout)
                self.IsInfoTableOpen = True

                # on_dismiss handler: clear flag and call optional callback
                def _on_dismiss(instance):
                        self.IsInfoTableOpen = False
                        if callable(callback):
                                callback()

                self.info_modal.bind(on_dismiss=_on_dismiss)
                self.info_modal.open()
        #end toggle_information_table_modal() function

        def show_floating_cardsleft_text(self, num_cards, state="DECK", touch_pos=None):
                if Modal_Helper._headless_sim:
                        return
                # Create a floating label with a custom background
                class FloatingLabel(Label):
                        def __init__(self, **kwargs):
                                super().__init__(**kwargs)
                                with self.canvas.before:
                                        Color(1, 0.75, 0.8, 0.85)  # Pink semi-transparent

                                        self.rect = Rectangle(size=self.size, pos=self.pos)
                                self.bind(pos=self.update_rect, size=self.update_rect)

                        def update_rect(self, *args):
                                self.rect.size = self.size
                                self.rect.pos = self.pos

                # Create and configure the floating label
                label = FloatingLabel(
                        text=f"{num_cards} cards left in the {state}",
                        color = [101 / 255, 67 / 255, 33 / 255, 1],  # Includes full opacity, BROWN
                        size_hint=(None, None),
                        size=(200, 100),
                        font_size=18
                )

                # Set position relative to touch
                adjusted_x = max(0, min(touch_pos[0] - label.width / 2, Window.width - label.width))
                adjusted_y = max(0, min(touch_pos[1] - label.height / 2, Window.height - label.height))
                label.pos = (adjusted_x, adjusted_y)

                # Add the label to the root window
                Window.add_widget(label)

                # Remove the label after 2 seconds
                Clock.schedule_once(lambda dt: Window.remove_widget(label), 2)

        def show_floating_any_text(self, text, touch_pos):
                if Modal_Helper._headless_sim:
                        return
                # Create a floating label with a custom background
                class FloatingLabel(Label):
                        def __init__(self, **kwargs):
                                super().__init__(**kwargs)
                                with self.canvas.before:
                                        Color(1, 0.75, 0.8, 0.85)  # Pink semi-transparent

                                        self.rect = Rectangle(size=self.size, pos=self.pos)
                                self.bind(pos=self.update_rect, size=self.update_rect)

                        def update_rect(self, *args):
                                self.rect.size = self.size
                                self.rect.pos = self.pos

                # Create and configure the floating label
                label = FloatingLabel(
                        text=f"{text}",
                        color = [101 / 255, 67 / 255, 33 / 255, 1],  # Includes full opacity, BROWN
                        size_hint=(None, None),
                        size=(400, 200),
                        font_size=24
                )

                # Set position relative to touch
                adjusted_x = max(0, min(touch_pos[0] - label.width / 2, Window.width - label.width))
                adjusted_y = max(0, min(touch_pos[1] - label.height / 2, Window.height - label.height))
                label.pos = (adjusted_x, adjusted_y)

                # Add the label to the root window
                Window.add_widget(label)

                # Remove the label after 2 seconds
                Clock.schedule_once(lambda dt: Window.remove_widget(label), 2)

        def _choice_callback(self, modal, callback, choice):
                """
                Helper function called when an option is selected.
                It marks the modal as dismissed-by-choice, dismisses it, and calls the option callback.
                """
                # mark modal so the on_dismiss handler won't treat this as a plain dismissal
                try:
                        modal._dismissed_by_choice = True
                except Exception:
                        # defensive: ensure attribute set even if modal is unusual
                        setattr(modal, "_dismissed_by_choice", True)

                # dismiss the modal (this will trigger on_dismiss, but the handler checks the flag)
                modal.dismiss()

                debug(f"[DEBUG] Modal choice: {choice}")
                self.IsModalOpen = False
                if callback:
                        callback(choice)