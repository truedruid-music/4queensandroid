import random
from deck_validator import DeckValidator
from lxml import etree
from card import Card
from typing import List
import copy
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.popup import Popup
from kivy.uix.label import Label
from deck_stats_recorder import compute_version_hash, DeckStatsRecorder
import deck_power_loader
import game_assets
import io

class DisabledSetDeckError(ValueError):
    """A saved deck uses a set that LEGAL_SETS has gated off (see net/card_db_loader)."""


def _reserved_deck_ids(extra_ids=()):
    """Every deck id a new deck must not be given.

    player_decks.xml is read directly instead of through the deck lists: a deck
    hidden by the LEGAL_SETS gate (or by the mode filter) still owns its id.
    Stats files reserve ids of decks that were deleted, because match history is
    keyed by deck id — reusing one hands the new deck someone else's games.
    """
    reserved = set()
    try:
        root = etree.fromstring(game_assets.read_player_decks_xml())
        for node in root.xpath("//deck[@player_id='1']"):
            try:
                reserved.add(int(node.get("deck_id")))
            except (TypeError, ValueError):
                continue
    except Exception:
        pass
    for raw in extra_ids:
        try:
            reserved.add(int(raw))
        except (TypeError, ValueError):
            continue
    try:
        from deck_stats_recorder import DeckStatsFileManager
        file_mgr = DeckStatsFileManager()
        for game_mode in ("ai", "multiplayer"):
            for key in file_mgr.load(game_mode):
                try:
                    reserved.add(int(key))
                except (TypeError, ValueError):
                    continue
    except Exception:
        pass
    return reserved


def allocate_deck_id(existing_ids=()):
    """Return a deck id that no saved or previously-statted deck has used."""
    return str(max(_reserved_deck_ids(existing_ids), default=2000) + 1)


class CollectionDeck:
    def __init__(self, is_single_player=False):
        self.cards: List[Card] = []  # List of Card objects in the deck
        # Multi-set index: (set_id, card_number) -> Card. Wired by the
        # deckbuilder so SET2 cards resolve to their own templates.
        self.card_db_by_set = None

        # Initialize DeckValidator
        self.deck_validator = DeckValidator(
            game_assets.card_db_path(),
            game_assets.player_decks_path(),
            game_assets.collection_xml_path(),
        )
        self.deck_validator.load_card_db_validator()

        # Initialize the variables
        self.deck_id = None
        self.deck_name = None
        self.is_single_player = is_single_player  # Track if deck is single-player or multiplayer

        # Deck Power (<deck_fx name="..."/>). New decks start on the default
        # power; load_deck() overwrites this from the XML. Always kept as a
        # resolved registry key so writes never emit an unknown name.
        self.deck_fx = deck_power_loader.default_power_name()

        # Initialize popup to None
        self.popup = None

    def validate_deck(self):
        """
        Validates the current IN-MEMORY deck against game rules.
        Enforces collection restrictions if is_single_player=True.
        Returns True if valid, or a list of error strings if invalid.
        """
        errors = []

        # Rule 1: Deck must have exactly 40 cards
        total_cards = sum(int(getattr(c, "quantity", 1) or 1) for c in self.cards)
        if total_cards != 40:
            errors.append(f"Deck must have exactly 40 cards, but has {total_cards}.")

        def _identity(card):
            """Return the set-aware identity tuple for a card."""
            return (
                getattr(card, "set_identifier", "") or "SET1",
                int(getattr(card, "card_number", 0) or 0),
            )

        # Rule 2: Validate card identities exist in the merged card DB.
        # Legacy fallback: a SET1 card without an explicit set attr is still
        # valid if its bare number exists in the flat DB.
        for card in self.cards:
            try:
                cn = int(card.card_number)
            except Exception:
                cn = 0
            cid = _identity(card)
            valid = (
                cid in self.deck_validator.valid_card_ids
                or (cid[0] == "SET1" and cn in self.deck_validator.valid_card_numbers)
            )
            if not valid:
                errors.append(f"Invalid card: {cid}")

        # Rule 3: Exactly 4 Heroine cards, no duplicates, combined mana cost >= 13.
        # Girl mana is an in-game-only (invisible) cost and does NOT count toward
        # a card's total cost.
        heroine_count = 0
        heroine_ids = set()
        heroine_total_cost = 0
        for card in self.cards:
            ctype = str(getattr(card, "card_type", "") or "").strip().upper()
            if "HEROINE" in ctype:
                qty = int(getattr(card, "quantity", 1) or 1)
                heroine_count += qty
                cid = _identity(card)
                if qty > 1:
                    errors.append(f"Heroine card ({cid}) appears more than once.")
                if cid in heroine_ids:
                    errors.append(f"Duplicate heroine: {cid}.")
                heroine_ids.add(cid)

                # Sum printed mana cost (girl_cost deliberately excluded).
                try:
                    heroine_total_cost += (
                        int(getattr(card, "white_cost", 0) or 0)
                        + int(getattr(card, "black_cost", 0) or 0)
                        + int(getattr(card, "pink_cost", 0) or 0)
                        + int(getattr(card, "green_cost", 0) or 0)
                        + int(getattr(card, "blue_cost", 0) or 0)
                        + int(getattr(card, "yellow_cost", 0) or 0)
                    )
                except Exception:
                    pass

        if heroine_count != 4:
            errors.append(f"Deck must have exactly 4 Heroine cards, but has {heroine_count}.")
        elif heroine_total_cost < 13:
            errors.append(
                f"Your 4 Heroines must have a combined mana cost of at least 13, "
                f"but they total {heroine_total_cost}. (Girl mana does not count.)"
            )

        # Rule 4: Non-Heroine cards max 4 copies each (per (set, number))
        card_quantities = {}
        for card in self.cards:
            ctype = str(getattr(card, "card_type", "") or "").strip().upper()
            if "HEROINE" not in ctype:
                cid = _identity(card)
                qty = int(getattr(card, "quantity", 1) or 1)
                card_quantities[cid] = card_quantities.get(cid, 0) + qty
                if card_quantities[cid] > 4:
                    errors.append(
                        f"Non-Heroine card ({cid}) cannot exceed 4 copies, "
                        f"but has {card_quantities[cid]}."
                    )

        # Rule 5: Single-player collection enforcement
        if self.is_single_player:
            self.deck_validator.load_collection("1")
            for card in self.cards:
                cid = _identity(card)
                qty = int(getattr(card, "quantity", 1) or 1)
                if cid not in self.deck_validator.collection_card_counts:
                    errors.append(f"Card ({cid}) is not in your collection.")
                elif qty > self.deck_validator.collection_card_counts.get(cid, 0):
                    errors.append(
                        f"Card ({cid}) exceeds collection quantity. "
                        f"Deck: {qty}, Collection: {self.deck_validator.collection_card_counts[cid]}."
                    )

        if errors:
            for error in errors:
                print(f"Validation error: {error}")
            return errors
        return True
    
    
    def load_deck(self, deck_id, card_db):
        """
        Loads a specific deck by its deck_id and sets it as the Current_Deck in the Builder.
        Takes the card_db lookup dictionary of Cards as a parameter.
        Returns the CollectionDeck object with the loaded deck.
        """
        try:
            player_id = "1"  # Updated player_id
            deck = []
            for decks_data in [game_assets.read_player_decks_xml(), game_assets.default_decks_bytes()]:
                parsed = etree.fromstring(decks_data)
                deck = parsed.xpath(f"//deck[@player_id='{player_id}' and @deck_id='{deck_id}']")
                if deck:
                    break
            if not deck:
                raise ValueError(f"No deck found for deck_id: {deck_id} and player_id: {player_id}")

            pDeck_name = deck[0].get('deck_name')
            pDeck_id = deck_id
            # Get the deck's cards
            pCards = deck[0].xpath('card')

            # Set-gate backstop: a deck whose cards use a disabled set must not
            # load, even when a caller reaches it by id. The deck lists already
            # hide these decks; this is the refusal for every other route.
            from net.card_db_loader import is_set_enabled
            refused_sets = sorted({
                (c.get('set_identifier') or 'SET1').upper()
                for c in pCards
                if not is_set_enabled(c.get('set_identifier'))
            })
            if refused_sets:
                raise DisabledSetDeckError(
                    f"Deck {deck_id} uses disabled set(s): {', '.join(refused_sets)}"
                )

            self.deck_name = pDeck_name #set the Deck Name
            self.deck_id = pDeck_id #set the Deck ID

            # Deck Power: <deck_fx name="..."/>. Missing or unrecognised -> the
            # default power, so pre-feature decks keep working untouched.
            fx_el = deck[0].find('deck_fx')
            self.deck_fx = deck_power_loader.resolve_player_power(
                fx_el.get('name') if fx_el is not None else None
            )

            for iCard in pCards: #foreach card in the deck

                #make a new CARD OBJECT here, rather than just a dictionary.
                #well... Cards from player_deck.xml only have Number, Quantity, and Type anyway... We need to fetch the rest of the card info from card_db.xml
                cardObject = Card()
                cardObject.card_number = iCard.get('card_number')
                cardObject.quantity = iCard.get('quantity') #get the quantity of the card from the player_deck.xml
                cardObject.quantity = int(cardObject.quantity) #convert the quantity to an integer
                cardObject.card_type = iCard.get('type')   #get the type of the card from the player_deck.xml
                card_set_id = (iCard.get('set_identifier') or "SET1").upper()

                print(f"Card: {cardObject.card_number} - {cardObject.quantity} - {cardObject.card_type} ({card_set_id})")  #debug
                number = int(cardObject.card_number)

                # Set-aware resolution: look up the card's set index first so
                # SET2 cards (shared numbers with SET1) get their own template.
                fullCard = None
                if getattr(self, "card_db_by_set", None):
                    fullCard = self.card_db_by_set.get((card_set_id, number))
                if fullCard is None:
                    fullCard = card_db.get(number)  # fallback: SET1-first number lookup

                if fullCard is None:
                    print(f"[CollectionDeck] WARN: unknown card {card_set_id} #{number} — skipped")
                    continue

                fullCard.quantity = cardObject.quantity #set the quantity of the full card to the quantity of the card from the player_deck.xml

                if isinstance(fullCard, Card):
                    self.add_card(fullCard)  # Use the add_card method to add the full card to the deck.
                else:
                    raise TypeError("Only Card objects can be added to the deck.")

            print(f"Deck {deck_id} loaded successfully.")

        except DisabledSetDeckError:
            # Refusal is deliberate: let callers surface it instead of
            # returning a silently empty deck.
            raise
        except Exception as e:
            print(f"Error loading deck: {e}")

        return self

    #Moving this function here from deck_builder.py
    #TODO get it working properly.
    def save_deck(self, instance=None, p_original_deck=None): # instance is the button that called this function
        """
        Saves the current deck to the player_decks.xml file.
        This is only ever called if the deck contains exactly 40 cards.
        It will save the Deck to the XML and make the
        original_deck = the current deck.
        Also, remove the * from the Deck_Name_Label as a result.
        """
        try:

            #Only save the deck if it is not empty, and if it is valid.
            if len(self.cards) == 0:
                print("Deck is empty. Cannot save an empty deck.")
                return

            validation_result = self.validate_deck()
            if validation_result is not True:
                self.show_validation_error(errors=validation_result if validation_result else ["Deck validation failed."])
                return

            p_original_deck = copy.deepcopy(self)

            self.write_deck_to_xml()

            # --- Deck stats version hashing ---
            # After saving, compute a version hash from the current deck composition.
            # Record a new version if the content has changed, so matches played
            # with this deck can be attributed to the correct version.
            if self.deck_id is not None:
                try:
                    card_list = self._getCardNumbersAndQuantity()
                    # The Deck Power is part of a deck's identity: swapping it
                    # counts as a new version in the match history.
                    version_hash = compute_version_hash(
                        card_list,
                        deck_power=deck_power_loader.resolve_player_power(self.deck_fx),
                    )
                    game_mode = "ai" if self.is_single_player else "multiplayer"
                    if DeckStatsRecorder.has_version_changed(game_mode, self.deck_id, version_hash):
                        DeckStatsRecorder.record_new_version(
                            game_mode, self.deck_id, self.deck_name, version_hash, card_list
                        )
                        print(f"[DeckStats] New version {version_hash} recorded for deck {self.deck_id} ({self.deck_name})")
                except Exception as e:
                    print(f"[DeckStats] Version hashing error (non-fatal): {e}")

            self.dismiss_popup()

            return p_original_deck

        except Exception as e:
            print(f"Error saving deck: {e}")
            return False

    #Moving this function here from deck_builder.py
    def write_deck_to_xml(self):
        try:
            # Read player_decks.xml via game_assets (archive bytes or dev filesystem)
            player_decks_data = game_assets.read_player_decks_xml()
            root = etree.fromstring(player_decks_data)
            tree = etree.ElementTree(root)

            # Find the specified deck
            player_id = "1"  # Updated player_id HARDCODED FOR NOW TODO
            deck_id = self.deck_id
            if deck_id is None:
                deck_id = allocate_deck_id()
                self.deck_id = deck_id

            deck = root.xpath(f"//deck[@player_id='{player_id}' and @deck_id='{deck_id}']")
            if not deck:
                deck_name = self.deck_name or f"Custom Deck {deck_id}"
                is_multiplayer = "Yes" if not self.is_single_player else "No"
                new_deck = etree.Element('deck')
                new_deck.set('deck_id', str(deck_id))
                new_deck.set('player_id', player_id)
                new_deck.set('deck_name', deck_name)
                new_deck.set('is_Multiplayer', is_multiplayer)
                root.append(new_deck)
                deck = [new_deck]
            else:
                # Update attributes if deck already exists
                is_multiplayer = "Yes" if not self.is_single_player else "No"
                deck[0].set('is_Multiplayer', is_multiplayer)
                # Also persist the current deck_name so renames stick.
                if self.deck_name:
                    deck[0].set('deck_name', self.deck_name)

            # Deck Power: always exactly one <deck_fx name="..."/> and always the
            # first child of <deck>. Replace whatever was there so a deck can
            # never end up with zero or two; an unknown stored value resolves to
            # the default rather than being written back verbatim.
            power_name = deck_power_loader.resolve_player_power(self.deck_fx)
            self.deck_fx = power_name
            for existing_fx in deck[0].xpath('deck_fx'):
                deck[0].remove(existing_fx)
            fx_element = etree.Element('deck_fx')
            fx_element.set('name', power_name)
            deck[0].insert(0, fx_element)

            # Clear existing cards in the deck
            for card in deck[0].xpath('card'):
                deck[0].remove(card)

            # Add current deck cards to the XML (with optional set_identifier)
            for card in self.cards:
                set_id = getattr(card, "set_identifier", "") or "SET1"
                attrs = {
                    'card_number': str(card.card_number),
                    'quantity': str(card.quantity),
                }
                if set_id != "SET1":
                    attrs['set_identifier'] = set_id
                card_element = etree.Element('card', attrs)
                deck[0].append(card_element)

            # Re-indent the entire tree so the output is legible.
            etree.indent(tree, space="    ")

            # Write the updated XML back via game_assets (archive or dev filesystem)
            buf = io.BytesIO()
            tree.write(buf, pretty_print=True,
                       xml_declaration=True, encoding='UTF-8')
            game_assets.write_player_decks_xml(buf.getvalue())
            print(f"Deck {deck_id} saved successfully to XML.")

        except Exception as e:
            print(f"Error saving deck XML: {e}")

    def remove_card_from_deck(self, card_number):
        """
        Removes a card from the current deck.
        """
        try:
            found = False

            #iterate through the deck until you find the card num you need.
            print("Iterating through deck:")
            for card in self.cards:
                print(card.name)     #debug
                if card.card_number == card_number:

                    found = True
                    if card.quantity > 1:
                        card.quantity -= 1
                        print(f"Removed card 1x {card_number} from the deck. There are now {card.quantity}x {card_number} in the deck.")
                        return
                    else:
                        self.cards.remove(card)
                        print(f"Removed card {card_number} from the deck.")
                        return
                    
            if (not found):
                print(f"Card {card_number} not found in the deck.")
        except Exception as e:
            print(f"Error removing card from deck: {e}")
            
        return

    def add_card(self, card):
        """
        Adds a card to the bottom of the deck.
        
        Parameters:
            card (Card): The card to be added to the deck.
            If it's already in the deck, then we can increment
            otherwise, lets append it to the bottom.
        """
        new_identity = (
            getattr(card, "set_identifier", "") or "SET1",
            int(getattr(card, "card_number", 0) or 0),
        )
        for pCard in self.cards:
            p_identity = (
                getattr(pCard, "set_identifier", "") or "SET1",
                int(getattr(pCard, "card_number", 0) or 0),
            )
            if p_identity == new_identity:
                pCard.quantity += card.quantity
                return
        
        self.cards.append(card)

    def get_number_of_cards(self):
        """
        Returns the current number of cards in the deck.
        
        Returns:
            int: The number of cards in the deck.
        """
        count = 0

        for pCard in self.cards:
            count += pCard.quantity
            
        return count
    
    def contains(self, card_number, set_identifier="SET1"):
        """
        Checks if the deck contains a card with the specified (set, number).
        
        Parameters:
            card_number (int): The card number to check.
            set_identifier (str): The set id (default SET1).
        
        Returns:
            bool: True if the card is in the deck, False otherwise.
        """
        return any(
            (
                (getattr(card, "set_identifier", "") or "SET1") == set_identifier
                and int(card.card_number) == int(card_number)
            )
            for card in self.cards
        )

    def __deepcopy__(self, memo):
        """Custom deepcopy that skips non-picklable Kivy/Cython objects."""
        cls = self.__class__
        result = cls.__new__(cls)
        memo[id(self)] = result
        # Shallow-copy simple attributes
        result.deck_id = self.deck_id
        result.deck_name = self.deck_name
        result.is_single_player = self.is_single_player
        # Deck Power must survive the copy: the deckbuilder diffs current_deck
        # against this original_deck, so losing it would both break the
        # unsaved-changes check and (since __new__ skips __init__) leave the
        # attribute missing entirely.
        result.deck_fx = self.deck_fx
        result.popup = None  # Never deep-copy Kivy widgets
        # Deep-copy the card list (Card objects are pure Python and safe to copy)
        result.cards = [copy.deepcopy(card, memo) for card in self.cards]
        # DeckValidator only holds strings, sets, and dicts — all deepcopy-safe
        result.deck_validator = copy.deepcopy(self.deck_validator, memo)
        return result

    def __str__(self):
        """
        Returns a string representation of the deck.
        
        Returns:
            str: A string representing the number of cards in the deck.
        """
        return f"Deck with {len(self.cards)} cards."
    
    def _getCardNumbersAndQuantity(self):
        """
        Returns a List of tuples with Card Numbers and Quantities.
        Example: [(card_number1, quantity1), (card_number2, quantity2), ...]
        """
        returnList = [(card.card_number, card.quantity) for card in self.cards]
        print(returnList)
        return returnList
    
    def update_deck_name_in_xml(self):
        """Write the current deck_name to the player_decks.xml entry.

        Unlike ``write_deck_to_xml`` this does **not** touch the card list,
        run validation, or require a 40-card deck.  It is intended for the
        "Save Name" button in the deck-stats popup so that a rename is
        persisted immediately without a full deck save.
        """
        if self.deck_id is None:
            return False
        try:
            data = game_assets.read_player_decks_xml()
            root = etree.fromstring(data)
            tree = etree.ElementTree(root)
            player_id = "1"
            deck = root.xpath(
                f"//deck[@player_id='{player_id}' and @deck_id='{self.deck_id}']"
            )
            if not deck:
                return False
            deck[0].set('deck_name', self.deck_name or f"Custom Deck {self.deck_id}")

            # Re-indent the entire tree so the output stays legible.
            etree.indent(tree, space="    ")

            buf = io.BytesIO()
            tree.write(buf, pretty_print=True,
                       xml_declaration=True, encoding='UTF-8')
            game_assets.write_player_decks_xml(buf.getvalue())
            return True
        except Exception as e:
            print(f"Error updating deck name in XML: {e}")
            return False

    def dismiss_popup(self, instance=None):
        if self.popup:
            self.popup.dismiss()
            self.popup = None

    def show_validation_error(self, errors=[]):
        """
        Displays a popup with the validation errors.
        """

        if not errors:
            return

        # Dismiss any existing popup before creating a new one
        self.dismiss_popup()

        errorLabel = Label(text="Validation Error: ")

        for error in errors: 
            print(f"Validation error: {error}")
            errorLabel.text += f"\n{error}"

        content = BoxLayout(orientation='vertical')
        content.add_widget(errorLabel)
        ok_button = Button(text="OK", on_release=self.dismiss_popup)
        content.add_widget(ok_button)
        self.popup = Popup(title="Validation Error", content=content, size_hint=(0.75, 0.5))
        self.popup.open()

