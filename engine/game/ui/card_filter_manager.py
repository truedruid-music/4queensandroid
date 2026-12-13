"""
CardFilterManager - Handles real-time filtering and searching of card collections.

Supports filtering by:
- Card type (HEROINE, ACTION, EVENT, ITEM, CHARM)
- Mana color (white, black, pink, green, blue, girl)
- Mana cost (1-9)
- Text search on card name and card text
"""

from card import Card, CardType

# Map filter color keys to Card cost attribute names
_COLOR_COST_MAP = {
    "white": "white_cost",
    "black": "black_cost",
    "pink": "pink_cost",
    "green": "green_cost",
    "blue": "blue_cost",
    "yellow": "yellow_cost",
    "girl": "girl_cost",
}


class CardFilterManager:
    """Manages filtering and searching of card lists."""

    def __init__(self, card_db_dictionary, card_db_by_set=None):
        """
        Initialize the filter manager.
        
        Args:
            card_db_dictionary: Dict of card_number -> Card object
            card_db_by_set: Optional dict of (set_id, card_number) -> Card for
                set-aware collection resolution (SET2 cards).
        """
        self.card_db = card_db_dictionary
        self.card_db_by_set = card_db_by_set
        self.active_filters = {
            "types": set(),  # Set of CardType values
            "colors": set(),  # Set of mana color strings
            "costs": set(),  # Set of mana costs (1-9)
            "search_text": "",  # Search string for name/text
            "tags": set(),  # Set of deckbuilding tag strings (AND semantics)
        }
        self.color_mode = "all"  # "all" = inclusive (any selected), "only" = exclusive (exact match)

    def reset_filters(self):
        """Clear all active filters."""
        self.active_filters = {
            "types": set(),
            "colors": set(),
            "costs": set(),
            "search_text": "",
            "tags": set(),
        }
        self.color_mode = "all"

    def set_type_filter(self, card_types, enabled):
        """
        Toggle card type filter.
        
        Args:
            card_types: str or list of card type strings (e.g., "ACTION", "HEROINE")
            enabled: bool - True to add filter, False to remove
        """
        if isinstance(card_types, str):
            card_types = [card_types]

        for card_type in card_types:
            if enabled:
                self.active_filters["types"].add(card_type)
            else:
                self.active_filters["types"].discard(card_type)

    def set_color_filter(self, colors, enabled):
        """
        Toggle mana color filter.
        
        Args:
            colors: str or list of color strings (white, black, pink, green, blue, girl)
            enabled: bool - True to add filter, False to remove
        """
        if isinstance(colors, str):
            colors = [colors]

        for color in colors:
            if enabled:
                self.active_filters["colors"].add(color)
            else:
                self.active_filters["colors"].discard(color)

    def set_color_mode(self, mode):
        """Set color filter mode: 'all' (inclusive, any selected) or 'only' (exclusive, exact match)."""
        if mode in ("all", "only"):
            self.color_mode = mode

    def set_cost_filter(self, costs, enabled):
        """
        Toggle mana cost filter.
        
        Args:
            costs: int or list of costs (1-9)
            enabled: bool - True to add filter, False to remove
        """
        if isinstance(costs, int):
            costs = [costs]

        for cost in costs:
            if enabled:
                self.active_filters["costs"].add(cost)
            else:
                self.active_filters["costs"].discard(cost)

    def set_search_text(self, text):
        """Set text search filter."""
        self.active_filters["search_text"] = text.lower()

    def set_tag_filter(self, tags, enabled=True):
        """Toggle deckbuilding tag filter(s).

        ``tags`` may be a single tag string or an iterable of tags. Unlike the
        colour filter there is no ``only``/``all`` mode: a card must match
        **every** selected tag (AND), because tags are meant to narrow hard
        (spec §7.2). Tag membership reads ``card.tags`` (set at DB load from
        card_tags.xml + derived curve/tribe tags).
        """
        if isinstance(tags, str):
            tags = [tags]
        for tag in tags:
            if enabled:
                self.active_filters["tags"].add(tag)
            else:
                self.active_filters["tags"].discard(tag)

    def filter_cards(self, card_list):
        """
        Filter a list of cards based on active filters.
        
        Args:
            card_list: List of Card objects
            
        Returns:
            Filtered list of Card objects
        """
        result = []

        for card in card_list:
            if not self._passes_filters(card):
                continue
            result.append(card)

        return result

    def _passes_filters(self, card):
        """Check if a card passes all active filters."""
        # Type filter
        if self.active_filters["types"]:
            card_type_str = str(card.card_type).split(".")[-1]  # Extract type name from enum
            if card_type_str not in self.active_filters["types"]:
                return False

        # Color filter
        if self.active_filters["colors"]:
            if self.color_mode == "only":
                # "Only" mode: card must have EXACTLY the selected colors and no others
                if not self._passes_only_color_filter(card):
                    return False
            else:
                # "All" mode: card must have at least one of the selected colors
                if not self._passes_any_color_filter(card):
                    return False

        # Cost filter - card must have total mana cost matching one of the selected costs
        if self.active_filters["costs"]:
            total_cost = self._get_total_mana_cost(card)
            if total_cost not in self.active_filters["costs"]:
                return False

        # Search text filter
        if self.active_filters["search_text"]:
            search_text = self.active_filters["search_text"]
            name_match = search_text in card.name.lower()
            text_match = search_text in (card.text or "").lower()

            if not (name_match or text_match):
                return False

        # Tag filter: the card must carry ALL selected tags (AND).
        if self.active_filters.get("tags"):
            card_tags = getattr(card, "tags", None) or frozenset()
            if not set(self.active_filters["tags"]).issubset(card_tags):
                return False

        return True

    def _passes_any_color_filter(self, card):
        """Check if card has at least one of the selected colors (inclusive / 'all' mode).
        For Item cards (no costs), fall back to text search."""
        for color in self.active_filters["colors"]:
            cost = self._get_color_cost(card, color)
            if cost > 0:
                return True
            # Fallback: Item cards mention their produced colors in text
            ctype = str(getattr(card, "card_type", "") or "").lower()
            if "item" in ctype and self._card_text_mentions_color(card, color):
                return True
        return False

    def _passes_only_color_filter(self, card):
        """Check if card has EXACTLY the selected colors and no others (exclusive / 'only' mode).
        The card's colors (those with cost > 0, or mentioned in text for Items) must
        match the selected set exactly."""
        # Determine which colors this card has (use same keys as _get_color_cost)
        all_colors = list(_COLOR_COST_MAP.keys())
        card_colors = set()
        ctype = str(getattr(card, "card_type", "") or "").lower()
        for color in all_colors:
            cost = self._get_color_cost(card, color)
            if cost > 0:
                card_colors.add(color)
            # Also check text mentions for Item cards
            if "item" in ctype and self._card_text_mentions_color(card, color):
                card_colors.add(color)
        # Card must have exactly the selected colors and no others
        return card_colors == self.active_filters["colors"]

    def _get_color_cost(self, card, color):
        """Get the cost for a specific mana color."""
        attr = _COLOR_COST_MAP.get(color)
        if attr and hasattr(card, attr):
            return getattr(card, attr, 0)
        return 0

    def _card_text_mentions_color(self, card, color):
        """Check if a card's text mentions a specific mana color.

        Useful for Item cards that produce mana (no cost fields).
        E.g. 'add 1 White Mana' matches 'White'.
        """
        card_text = (getattr(card, "text", None) or "").lower()
        if not card_text:
            return False

        # Map filter color keys to words found in card text
        color_keywords = {
            "white": ["white"],
            "black": ["black"],
            "pink": ["pink"],
            "green": ["green"],
            "blue": ["blue"],
            "yellow": ["yellow"],
            "girl": ["girl"],
        }

        keywords = color_keywords.get(color, [color])
        for kw in keywords:
            if kw in card_text:
                return True
        return False

    def _get_total_mana_cost(self, card):
        """Calculate total mana cost of a card."""
        return (
            card.white_cost
            + card.black_cost
            + card.pink_cost
            + card.green_cost
            + card.blue_cost
            + card.yellow_cost
            + card.girl_cost
        )

    def get_filtered_cards_from_db(self):
        """Get a filtered list from the entire card database."""
        card_list = list(self.card_db.values())
        return self.filter_cards(card_list)

    def get_filtered_cards_from_sets(self, card_db_by_set):
        """Get a filtered list from a multi-set ``(set_id, number) -> Card`` index.

        Includes every card from every loaded set (SET1, SET2, ...) so the
        deckbuilder card pool spans all sets. Falls back to the single-set
        pool if no multi-set index is provided.
        """
        if not card_db_by_set:
            return self.get_filtered_cards_from_db()
        return self.filter_cards(list(card_db_by_set.values()))

    def get_filtered_cards_from_collection(self, collection_xml_path, player_id="1"):
        """
        Get filtered cards from a player's collection.
        
        Args:
            collection_xml_path: Path to collection.xml (dev mode fallback)
            player_id: Player ID to filter by
            
        Returns:
            Filtered list of Card objects from collection
        """
        from lxml import etree
        import game_assets

        collection = None
        # Try archive bytes first (packaged mode)
        try:
            data = game_assets.read_collection_xml()
            collection = etree.fromstring(data)
        except (FileNotFoundError, IOError):
            pass  # Fall back to filesystem path below

        # Fallback: parse from filesystem path (dev mode)
        if collection is None:
            try:
                collection = etree.parse(collection_xml_path)
            except Exception:
                print(f"Error: collection.xml not found at {collection_xml_path}")
                return []

        try:
            player_collection = collection.xpath(f"//collection[@player_id='{player_id}']")
            if not player_collection:
                return []

            collection_cards = []
            card_db_by_set = getattr(self, "card_db_by_set", None)
            for card_elem in player_collection[0].xpath("card"):
                card_number = int(card_elem.get("card_number"))
                set_id = (card_elem.get("set_identifier") or "SET1").upper()
                template = None
                if card_db_by_set:
                    template = card_db_by_set.get((set_id, card_number))
                if template is None:
                    template = self.card_db.get(card_number)
                if template is not None:
                    collection_cards.append(template)

            return self.filter_cards(collection_cards)

        except Exception as e:
            print(f"Error loading collection cards: {e}")
            return []
