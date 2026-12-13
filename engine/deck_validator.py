import os
from lxml import etree
from enum import Enum
from typing import List

"""
DeckValidator Class

This class is responsible for validating player decks against the rules of the game. It ensures:
1. Card Validation:
   - Each card in the deck must exist in the global card database (`card_db.xml`).
   - The deck adheres to all type and quantity restrictions defined by the game's rules:
     - Exactly 30 cards in the deck.
     - Exactly 4 Heroine cards with no duplicates.
     - Non-Heroine cards (Action, Item, Event) cannot exceed 3 copies each.

2. Collection Validation:
   - The deck is validated against the player's collection (`collection.xml`) to confirm:
     - The player owns all cards referenced in the deck.
     - The player has enough copies of each card to meet the deck's requirements.

3. Player-Specific Validation:
   - The validation is tailored to a specific `player_id`, ensuring that decks and collections are correctly matched.

How It Works:
- The class provides methods to load data from `card_db.xml` and `collection.xml`.
- The `validate_player_deck` method performs all the validations and returns a list of errors if any rules are violated.

Usage:
- Create an instance of the `DeckValidator` class, specifying paths to `card_db.xml`, `player_decks.xml`, and `collection.xml`.
- Call `load_card_db` to initialize the global card database.
- Call `load_collection(player_id)` to initialize the player's collection.
- Call `validate_player_deck(player_id)` to validate the specified player's deck.

This class is modular and reusable, making it easy to integrate into larger systems or extend for additional game rules.
"""

import game_assets


class DeckValidator:
    def __init__(self, card_db_path, player_decks_path, collection_path):
        """
        Initializes the DeckValidator with paths to card_db.xml, player_decks.xml, and collection.xml.

        :param card_db_path: Path to card_db.xml
        :param player_decks_path: Path to player_decks.xml
        :param collection_path: Path to collection.xml
        """
        self.card_db_path = card_db_path
        self.player_decks_path = player_decks_path
        self.collection_path = collection_path
        self.valid_card_numbers = set()      # Legacy: SET1-first flat numbers
        self.valid_card_ids = set()          # Set-aware: (set_id, card_number) tuples
        self.collection_card_counts = {}     # (set_id, card_number) -> quantity
        self.card_type_map = {}              # Legacy: card_number -> type (SET1-first)
        self.card_type_map_by_set = {}       # Set-aware: (set_id, card_number) -> type
        self.card_db_by_set = {}             # Set-aware: (set_id, card_number) -> Card template

    def load_card_db_validator(self):
        """
        Loads ALL loaded sets (card_db.xml + card_db_set2.xml) and extracts
        valid card numbers and card types for validation.

        Tries archive bytes first (packaged mode), then falls back to filesystem (dev mode).
        """
        try:
            from net.card_db_loader import load_all_sets_db
            all_sets = load_all_sets_db()
            # Legacy flat numbers: first-set (SET1) wins, so existing checks
            # against ``valid_card_numbers`` keep working unchanged.
            self.valid_card_numbers = set(all_sets["by_number"].keys())
            # Set-aware identity index for (set_id, card_number) validation.
            self.valid_card_ids = set(all_sets["by_set"].keys())
            # Card type maps (both keyed forms).
            self.card_type_map_by_set = {}
            self.card_db_by_set = {}
            for (set_id, number), card_obj in all_sets["by_set"].items():
                ctype = (
                    card_obj.card_type.name
                    if hasattr(card_obj.card_type, "name")
                    else str(card_obj.card_type)
                )
                self.card_type_map_by_set[(set_id, number)] = ctype
                self.card_db_by_set[(set_id, number)] = card_obj
                if number not in self.card_type_map:
                    self.card_type_map[number] = ctype
            print(
                f"Loaded {len(self.valid_card_numbers)} valid card numbers "
                f"({len(self.valid_card_ids)} set-aware ids) from card DB."
            )
        except Exception as e:
            raise RuntimeError(f"Error loading card_db: {e}")

    def load_collection(self, player_id):
        """
        Loads the collection.xml and extracts the cards and quantities for the given player_id.

        :param player_id: The ID of the player whose collection we are validating against.
        """
        try:
            try:
                data = game_assets.read_collection_xml()
                collection = etree.fromstring(data)
            except (FileNotFoundError, IOError, Exception):
                collection = etree.parse(self.collection_path)
            player_collection = collection.xpath(f"//collection[@player_id='{player_id}']")
            if not player_collection:
                raise ValueError(f"No collection found for player_id: {player_id}")

            # Extract card_number / quantity (+ optional set_identifier, default SET1)
            self.collection_card_counts = {}
            for card in player_collection[0].xpath('card'):
                set_id = card.get('set_identifier') or "SET1"
                self.collection_card_counts[(set_id, int(card.get('card_number')))] = int(card.get('quantity'))
            print(f"Loaded collection for player_id {player_id}: {self.collection_card_counts}")
        except Exception as e:
            raise RuntimeError(f"Error loading collection for player_id {player_id}: {e}")

    def validate_deck_id(self):
        """
        Ensures each deck_id is unique per player.
        """
        try:
            try:
                data = game_assets.read_player_decks_xml()
                player_decks = etree.fromstring(data)
            except (FileNotFoundError, IOError, Exception):
                player_decks = etree.parse(self.player_decks_path)
            # Group decks by player_id
            decks_by_player = {}
            for deck in player_decks.xpath('//deck'):
                player_id = deck.get('player_id')
                deck_id = deck.get('deck_id')

                if player_id not in decks_by_player:
                    decks_by_player[player_id] = set()

                # Check if the deck_id is already used by this player
                if deck_id in decks_by_player[player_id]:
                    raise ValueError(
                        f"Player {player_id} has multiple decks with the same deck_id: {deck_id}"
                    )

                decks_by_player[player_id].add(deck_id)

            print("All deck IDs are unique per player.")
        except Exception as e:
            raise RuntimeError(f"Error validating deck IDs: {e}")

    def validate_player_deck(self, player_id, deck_id, is_single_player=False):
        """
        Validates a specific deck (by deck_id) against card_db.xml, collection.xml, and game rules.
        Enforces collection.xml restrictions only if is_single_player=True.

        :param player_id: The ID of the player whose deck we are validating.
        :param deck_id: The ID of the specific deck to validate.
        :param is_single_player: If True, validates against collection.xml. If False, allows any valid card.
        :return: A list of validation errors, if any.
        """
        errors = []

        try:
            # Search player_decks.xml first, then default_decks.xml as fallback.
            deck = None
            for xml_data in [game_assets.read_player_decks_xml(), game_assets.default_decks_bytes()]:
                tree = etree.fromstring(xml_data)
                deck = tree.xpath(f"//deck[@player_id='{player_id}' and @deck_id='{deck_id}']")
                if deck:
                    break
            if not deck:
                raise ValueError(f"No deck found for player_id: {player_id} and deck_id: {deck_id}")

            deck_elem = deck[0]
            # Extract all card elements from the specified deck
            cards = deck_elem.xpath('card')

            # Rule 1: Validate deck has exactly 40 cards
            total_cards = sum(int(card.get('quantity', 1)) for card in cards)
            if total_cards != 40:
                errors.append(f"Deck must have exactly 40 cards, but has {total_cards}.")

            def _card_identity(card_el):
                """Return the (set_id, card_number) identity for a deck card element."""
                return (card_el.get('set_identifier') or "SET1", int(card_el.get('card_number')))

            # Rule 2: Validate card identities exist in the merged card DB.
            # Legacy fallback: a SET1 card without an explicit set attr is
            # still valid if its bare number exists in the flat DB.
            for card in cards:
                card_identity = _card_identity(card)
                set_id, card_number = card_identity
                valid = (
                    card_identity in self.valid_card_ids
                    or (set_id == "SET1" and card_number in self.valid_card_numbers)
                )
                if not valid:
                    errors.append(f"Invalid card: {card_identity}")

            # Rule 3: Validate exactly 4 Heroine cards (no duplicates per (set, number))
            # NOTE: duplicate detection is per (set_id, number) identity so a
            # SET1 heroine and a SET2 heroine sharing a number stay distinct.
            # Combined printed mana cost must be >= 13; girl mana does NOT count.
            heroine_count = 0
            heroine_ids = set()
            heroine_total_cost = 0
            for card in cards:
                card_identity = _card_identity(card)
                card_number = card_identity[1]
                card_type = self.card_type_map_by_set.get(card_identity) or self.card_type_map.get(card_number, 'Unknown')
                if card_type == 'HEROINE':
                    quantity = int(card.get('quantity', 1))
                    heroine_count += quantity
                    if quantity > 1:
                        errors.append(f"Heroine card ({card_identity}) cannot have more than 1 copy.")
                    if card_identity in heroine_ids:
                        errors.append(f"Duplicate heroine: {card_identity}")
                    heroine_ids.add(card_identity)
                    # Sum printed mana cost from the card DB template (girl excluded)
                    template = self.card_db_by_set.get(card_identity)
                    if template is not None:
                        heroine_total_cost += (
                            int(getattr(template, "white_cost", 0) or 0)
                            + int(getattr(template, "black_cost", 0) or 0)
                            + int(getattr(template, "pink_cost", 0) or 0)
                            + int(getattr(template, "green_cost", 0) or 0)
                            + int(getattr(template, "blue_cost", 0) or 0)
                            + int(getattr(template, "yellow_cost", 0) or 0)
                        )

            if heroine_count != 4:
                errors.append(f"Deck must have exactly 4 Heroine cards, but has {heroine_count}.")
            elif heroine_total_cost < 13:
                errors.append(
                    f"Your 4 Heroines must have a combined mana cost of at least 13, "
                    f"but they total {heroine_total_cost}. (Girl mana does not count.)"
                )

            # Rule 4: Validate non-Heroine cards don't exceed 4 copies each (per (set, number))
            card_quantities = {}
            for card in cards:
                card_identity = _card_identity(card)
                card_number = card_identity[1]
                card_type = self.card_type_map_by_set.get(card_identity) or self.card_type_map.get(card_number, 'Unknown')
                quantity = int(card.get('quantity', 1))
                
                if card_type != 'HEROINE':
                    if card_identity not in card_quantities:
                        card_quantities[card_identity] = 0
                    card_quantities[card_identity] += quantity
                    
                    if card_quantities[card_identity] > 4:
                        errors.append(f"Non-Heroine card ({card_identity}) cannot exceed 4 copies, but has {card_quantities[card_identity]}.")

            # Rule 5: Single-player only - validate cards exist in collection and player has enough copies
            if is_single_player and self.collection_card_counts:
                for card in cards:
                    card_identity = _card_identity(card)
                    quantity = int(card.get('quantity', 1))

                    # Check if the card exists in the player's collection
                    if card_identity not in self.collection_card_counts:
                        errors.append(
                            f"Card ({card_identity}) is not in the player's collection.")
                    # Check if the player has enough copies of the card
                    elif quantity > self.collection_card_counts[card_identity]:
                        errors.append(
                            f"Card ({card_identity}) exceeds collection quantity. "
                            f"Deck: {quantity}, Collection: {self.collection_card_counts[card_identity]}."
                        )

            # Debugging output
            if errors:
                print(f"Validation failed for deck_id {deck_id} with the following errors:")
                for error in errors:
                    print(f"  - {error}")
            else:
                print(f"Validation successful! Deck {deck_id} meets all rules.")

        except Exception as e:
            raise RuntimeError(f"Error validating player_deck for player_id {player_id} and deck_id {deck_id}: {e}")

        return errors




# Example usage
if __name__ == "__main__":
    # Paths to your XML files
    player_id = "1" #the player_id to check
    deck_id = "101" #the deck_id to check
    validator = DeckValidator(
        game_assets.dev_project_root() + "/card_db.xml",
        game_assets.dev_project_root() + "/player_decks.xml",
        game_assets.dev_project_root() + "/collection.xml",
    )
    validator.load_card_db()
    validator.validate_deck_id()
    validator.load_collection(player_id)
    validation_errors = validator.validate_player_deck(player_id, deck_id)

    if validation_errors:
        print("Validation failed. Please review the errors listed above.")
    else:
        print("Validation successful! The player deck is valid.")