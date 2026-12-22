"""Mana Cost Trivia — Game 8: assemble mana cost from color palette.

Provides card data loading (with per-color mana costs), round management
(shuffle-back on wrong guesses), difficulty-based hint content, and
time-bonus reward calculation.
"""

import random
import xml.etree.ElementTree as ET
import os

import game_assets

# ---------------------------------------------------------------------------
# Mana Color Constants
# ---------------------------------------------------------------------------

MANA_COLORS = ["WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW", "GIRL"]

# XML element tags for each color
MANA_COLOR_TAGS = {
    "WHITE": "white_cost",
    "BLACK": "black_cost",
    "PINK": "pink_cost",
    "GREEN": "green_cost",
    "BLUE": "blue_cost",
    "YELLOW": "yellow_cost",
    "GIRL": "girl_cost",
}

# Icon filenames (in card_art/flats/pngs/)
MANA_COLOR_FILES = {
    "WHITE": "WhiteMana.png",
    "BLACK": "BlackMana.png",
    "PINK": "PinkMana.png",
    "GREEN": "GreenMana.png",
    "BLUE": "BlueMana.png",
    "YELLOW": "YellowMana.png",
    "GIRL": "HeroineMana.png",
}

# ---------------------------------------------------------------------------
# Timer & Reward
# ---------------------------------------------------------------------------

TIMER_SECONDS = 300  # 5 minutes (matches art quiz)


def load_cards_with_mana_costs(card_db_path=None):
    """Load cards with mana cost data from card_db.xml.

    Extends the base card dicts with:
        'mana_cost': dict of {COLOR: int, ...} for each of 6 colors
        'total_cost': int (sum of all 6)

    Cards with placeholder names are excluded.
    Cards may have total_cost == 0 (those are filtered at game start).

    Returns:
        list[dict]
    """
    cards = []

    try:
        if card_db_path is not None:
            if not os.path.exists(card_db_path):
                print(f"[mana_cost_trivia] Card DB not found: {card_db_path}")
                return cards
            root = ET.parse(card_db_path).getroot()
        else:
            root = ET.fromstring(game_assets.card_db_bytes())
        for card_el in root.findall("card"):
            number = _safe_int(card_el.findtext("card_number", "0"))
            if number <= 0:
                continue
            name = (card_el.findtext("name", "Unknown") or "Unknown").strip()
            if _is_placeholder_name(name):
                continue

            # Extract per-color mana costs
            mana_cost = {}
            total = 0
            for color, tag in MANA_COLOR_TAGS.items():
                elem = card_el.find(tag)
                val = int(elem.text.strip()) if elem is not None and elem.text and elem.text.strip() else 0
                mana_cost[color] = val
                total += val

            cards.append({
                "card_number": number,
                "name": name,
                "card_type": (card_el.findtext("card_type", "") or "").upper(),
                "text": (card_el.findtext("text", "") or "").strip(),
                "flavor_text": (card_el.findtext("flavor_text", "") or "").strip(),
                "rarity": (card_el.findtext("rarity", "C") or "C").upper(),
                "mana_cost": mana_cost,
                "total_cost": total,
            })
    except Exception as e:
        print(f"[mana_cost_trivia] Failed to load card DB: {e}")

    return cards


def _safe_int(value, default=0):
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


def _is_placeholder_name(name):
    if not name:
        return True
    stripped = name.strip()
    if stripped in ("???", "Unknown", ""):
        return True
    if stripped.replace("?", "").strip() == "":
        return True
    return False


# ===========================================================================
# Mana Cost Trivia Game
# ===========================================================================

class ManaCostTriviaGame:
    """Mana Cost Trivia — 10 cards, reassemble mana cost from palette.

    Replayable, per-session.  Difficulty controls hint content.
    Wrong guesses shuffle card to back (like art quiz).
    Correct guesses remove the card permanently.
    """

    MANA_COLORS = MANA_COLORS
    BASE_REWARDS = {"easy": 50, "medium": 75, "hard": 100}
    MAX_TIME_BONUS = 50

    def __init__(self, cards=None, pool_size=10, difficulty="easy"):
        self.all_cards = cards or load_cards_with_mana_costs()
        eligible = [c for c in self.all_cards if c.get("total_cost", 0) > 0]
        random.shuffle(eligible)

        self.pool = eligible[:min(pool_size, len(eligible))]
        self.pool_size = len(self.pool)
        self.completed_cards = []
        self.current_card = None
        self.difficulty = difficulty.lower()
        self._advance_flag = False

    # ------------------------------------------------------------------
    # Round lifecycle
    # ------------------------------------------------------------------

    def _load_next(self):
        """Pop the next card from the pool queue."""
        if self.pool:
            self.current_card = self.pool.pop(0)
            return True
        self.current_card = None
        return False

    def start_round(self):
        """Initialize and load the first card."""
        return self._load_next()

    # ------------------------------------------------------------------
    # Guessing
    # ------------------------------------------------------------------

    def check_guess(self, submitted_costs):
        """Compare submitted_costs dict to current card's actual costs.

        On correct: the card is permanently removed from the pool
        (added to completed_cards).
        On wrong: the card is shuffled to the back of the pool to
        be attempted again later.

        Parameters:
            submitted_costs (dict): {COLOR: int, ...} for all 6 colors,
                or None to treat as all-zero.

        Returns:
            tuple[bool, str]: (is_correct, message)
        """
        if self.current_card is None:
            return False, "No active card."

        actual = self.current_card.get("mana_cost", {})
        if not actual:
            return False, "No mana cost data."

        if submitted_costs is None:
            submitted_costs = {c: 0 for c in self.MANA_COLORS}

        if submitted_costs == actual:
            # Correct!
            self.completed_cards.append(self.current_card)
            self._advance_flag = True
            return True, "Correct!"

        # Wrong — shuffle to back
        self._advance_flag = True
        self.pool.append(self.current_card)
        return False, "× Wrong mana cost."

    def advance(self):
        """Advance to the next card in the pool queue."""
        if not self._advance_flag:
            return self.current_card is not None
        self._advance_flag = False
        return self._load_next()

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------

    def get_question_text(self):
        difficulty_label = self.difficulty.title()
        return (
            f"Mana Cost Trivia — {difficulty_label} "
            f"({len(self.completed_cards)}/{self.pool_size})"
        )

    def get_hint_text(self):
        """Return card info based on difficulty tier."""
        if self.current_card is None:
            return ""
        card = self.current_card
        diff = self.difficulty

        if diff == "easy":
            # Name + rules text
            text = card.get("text", "")
            name = card.get("name", "?")
            return f"{name}\n{text}" if text else name
        elif diff == "medium":
            # Just the card name
            return card.get("name", "?")
        else:
            # Hard — type + flavor text (hardest: least actionable info)
            flavor = card.get("flavor_text", "")
            ctype = card.get("card_type", "?")
            return f"{ctype}: {flavor}" if flavor else ctype

    def get_current_card_name(self):
        if self.current_card:
            return self.current_card.get("name", "?")
        return "?"

    def get_current_card_type(self):
        if self.current_card:
            return self.current_card.get("card_type", "?")
        return "?"

    def get_current_card_costs(self):
        """Return the mana cost dict for the current card, or all-zeros."""
        if self.current_card:
            return self.current_card.get("mana_cost", {})
        return {}

    def get_progress(self):
        return len(self.completed_cards), self.pool_size

    def is_round_complete(self):
        return len(self.completed_cards) >= self.pool_size

    def is_complete(self):
        """Alias for is_round_complete — used by the puzzle screen."""
        return self.is_round_complete()

    # ------------------------------------------------------------------
    # Results / Reward
    # ------------------------------------------------------------------

    def get_results(self, remaining_seconds):
        """Build a results dict with reward breakdown.

        Parameters:
            remaining_seconds (float): Seconds left on the 5-min timer.

        Returns:
            dict with keys: total_correct, total_count, accuracy,
                            base_reward, time_bonus, total_reward
        """
        total_correct = len(self.completed_cards)
        base_reward = self.BASE_REWARDS.get(self.difficulty, 50)
        time_bonus = int((remaining_seconds / TIMER_SECONDS) * self.MAX_TIME_BONUS)
        time_bonus = min(time_bonus, self.MAX_TIME_BONUS)
        total_reward = base_reward + time_bonus

        return {
            "total_correct": total_correct,
            "total_count": self.pool_size,
            "accuracy": total_correct / self.pool_size if self.pool_size > 0 else 0,
            "base_reward": base_reward,
            "time_bonus": time_bonus,
            "total_reward": total_reward,
        }
