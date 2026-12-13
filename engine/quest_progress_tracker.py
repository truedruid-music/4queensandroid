"""
QuestProgressTracker — subscribes to in-game events and updates quest progress.

Only tracks events for the human player ('USER'), not the AI opponent.
Call the appropriate on_* method from ingame_context.py at each game event.
"""

from card_economy import increment_quest_progress
from card import CardType


class QuestProgressTracker:
    """
    Increments quest progress counters in PlayerProgress.xml in response to
    game events. Plug-in: instantiate once in GameContext and call the hook
    methods at the right moments.

    Tracks:
      - Card plays (heroines, items, events, actions, charms)
      - Card plays by mana colour (for logo-unlock quests)
      - Specific heroine plays (for icon-unlock quests)
      - Card discards
      - Win conditions
      - Special effect usages (search, draw, weave, pluck)
      - Mana gains and capacity
      - Match statistics (field control, color diversity)
    """

    def __init__(self):
        """Initialize per-match trackers."""
        self.enabled = True  # Disabled during sim runs to avoid polluting quest progress
        self.match_heroines_played = 0
        self.match_max_heroines_on_field = 0
        self.match_mana_colors_used = set()

    # ------------------------------------------------------------------
    # Match Lifecycle
    # ------------------------------------------------------------------

    def on_match_start(self) -> None:
        """Called at the start of a new match. Reset per-match counters."""
        if not self.enabled:
            return
        self.match_heroines_played = 0
        self.match_max_heroines_on_field = 0
        self.match_mana_colors_used = set()

    def on_field_changed(self, heroines_on_field: int) -> None:
        """
        Called when the field composition changes.
        Track max heroines on field for field_heroines quests.
        """
        if not self.enabled:
            return
        if heroines_on_field > self.match_max_heroines_on_field:
            self.match_max_heroines_on_field = heroines_on_field

    # ------------------------------------------------------------------
    # Card played
    # ------------------------------------------------------------------

    def on_card_played(self, card, owner_name: str) -> None:
        """
        Called after a card is successfully played.

        Increments:
          - play_cards            (all played cards by USER)
          - play_heroines, play_heroines_match (if card_type == HEROINE)
          - play_items            (if card_type == ITEM)
          - play_events           (if card_type == EVENT)
          - play_actions          (if card_type == ACTION)
          - play_charm            (if card_type == CHARM)
          - play_<color>_cards    (per mana cost colour of the card)
          - play_specific_heroine (if card_type == HEROINE, by card_number)
        """
        if not self.enabled:
            return
        if owner_name != "USER":
            return

        increment_quest_progress("play_cards", 1)

        card_type = getattr(card, "card_type", None)

        # ── Track colour-card play for logo quests ──
        mana_cost = getattr(card, "mana_cost", {}) or {}
        for colour_key, colour_name in [
            ("WHITE", "white"),
            ("BLACK", "black"),
            ("PINK", "pink"),
            ("BLUE", "blue"),
            ("GREEN", "green"),
            ("GIRL", "girl"),
        ]:
            amount = mana_cost.get(colour_key, 0)
            if amount is not None and amount > 0:
                increment_quest_progress(f"play_{colour_name}_cards", amount)

        # ── Card-type-specific quests ──
        if card_type == CardType.HEROINE:
            increment_quest_progress("play_heroines", 1)
            self.match_heroines_played += 1
            increment_quest_progress("play_heroines_match", 1)

            # Track specific heroine play for icon-unlock quests
            card_number = getattr(card, "card_number", None)
            if card_number is not None:
                self._increment_specific_heroine(card_number)

        elif card_type == CardType.ITEM:
            increment_quest_progress("play_items", 1)
        elif card_type == CardType.EVENT:
            increment_quest_progress("play_events", 1)
        elif card_type == CardType.ACTION:
            increment_quest_progress("play_actions", 1)
        elif card_type == CardType.CHARM:
            increment_quest_progress("play_charm", 1)

    def _increment_specific_heroine(self, card_number: int) -> None:
        """
        Increment progress for the quest that unlocks the icon for this heroine.

        Uses the 'play_specific_heroine' category (which is shared by all
        heroine-specific quests) but filters by ``heroine_card_number`` via
        the new ``increment_specific_heroine_progress`` helper.
        """
        from card_economy import increment_specific_heroine_progress
        increment_specific_heroine_progress(card_number)

    # ------------------------------------------------------------------
    # Card discarded
    # ------------------------------------------------------------------

    def on_card_discarded(self, count: int = 1) -> None:
        """Called when the human player discards cards."""
        if not self.enabled:
            return
        if count > 0:
            increment_quest_progress("discard_cards", count)

    # ------------------------------------------------------------------
    # Special Effects Usage
    # ------------------------------------------------------------------

    def on_search_effect(self, count: int = 1) -> None:
        if not self.enabled:
            return
        if count > 0:
            increment_quest_progress("search_effects", count)

    def on_draw_effect(self, cards_drawn: int = 1) -> None:
        if not self.enabled:
            return
        if cards_drawn > 0:
            increment_quest_progress("draw_effects", cards_drawn)

    def on_weave_effect(self, count: int = 1) -> None:
        if not self.enabled:
            return
        if count > 0:
            increment_quest_progress("weave_effects", count)

    def on_pluck_effect(self, count: int = 1) -> None:
        if not self.enabled:
            return
        if count > 0:
            increment_quest_progress("pluck_effects", count)

    # ------------------------------------------------------------------
    # Mana Tracking
    # ------------------------------------------------------------------

    def on_mana_gained(self, color: str, amount: int = 1) -> None:
        """Track mana gained by colour."""
        if not self.enabled:
            return
        if amount <= 0:
            return

        color_lower = color.lower()
        self.match_mana_colors_used.add(color_lower)
        category = f"gain_mana_{color_lower}"
        increment_quest_progress(category, amount)

    def on_mana_capacity_gained(self, amount: int = 1) -> None:
        if not self.enabled:
            return
        if amount > 0:
            increment_quest_progress("gain_mana_capacity", amount)

    # ------------------------------------------------------------------
    # Match end
    # ------------------------------------------------------------------

    def on_match_end(self, winner_name: str) -> None:
        """Called when the match ends."""
        if not self.enabled:
            return
        if winner_name == "USER":
            increment_quest_progress("win_match", 1)

        # Check field control quests
        if self.match_max_heroines_on_field >= 3:
            increment_quest_progress("field_heroines", 1)
        if self.match_max_heroines_on_field >= 5:
            increment_quest_progress("field_heroines", 1)
        if self.match_max_heroines_on_field >= 4:
            increment_quest_progress("field_heroines", 1)

        # Check mana colour diversity
        if len(self.match_mana_colors_used) >= 6:
            increment_quest_progress("mana_colors", 1)
            increment_quest_progress("mana_colors_multi", 1)
