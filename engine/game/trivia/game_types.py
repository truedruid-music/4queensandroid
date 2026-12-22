"""Trivia game type logic — per-game mechanics classes.

Each class encapsulates a game type's state, validation, and completion logic.
Instantiated and driven by the puzzle screen UI.

Game types:
    1. RecallCardNamesGame — Type all card names from a chosen category
    2. FlavorMCGame — Multiple choice from flavor text
    3. FlavorTypeGame — Type card name from flavor text
    4. ChainGame — Last-letter-to-first-letter chain
    5. CardTextGame — Identify cards from rules text
    6. HangmanGame — Classic hangman with card names
"""

import random

from game.trivia.game_data import (
    build_card_name_lookup,
    check_hangman_complete,
    find_matching_card,
    generate_chain_path,
    generate_mc_choices,
    get_cards_with_flavor_text,
    get_cards_with_rules_text,
    get_last_letter,
    get_name_display,
    get_revealed_letters,
    load_all_cards,
    name_matches,
    validate_chain_guess,
)


# ===========================================================================
# Base class
# ===========================================================================

class _BaseGame:
    """Shared behavior for trivia game types."""

    def __init__(self, cards=None):
        """Load the card database if not provided."""
        self.all_cards = cards or load_all_cards()
        self.name_lookup = build_card_name_lookup(self.all_cards)

    def check_guess(self, guess):
        """Override in subclasses. Returns (is_correct, message, extra)."""
        raise NotImplementedError

    def advance(self):
        """Override in subclasses. Load the next question/card."""
        raise NotImplementedError

    def get_question_text(self):
        """Override in subclasses. Return the question string for the UI."""
        raise NotImplementedError

    def get_hint_text(self):
        """Override in subclasses. Return the hint string for the UI."""
        raise NotImplementedError

    def get_progress(self):
        """Return (current_count, total_count)."""
        raise NotImplementedError

    def is_complete(self):
        """Return True if the game is finished."""
        raise NotImplementedError

    def get_reward(self):
        """Return the reward amount for completing the game."""
        raise NotImplementedError


# ===========================================================================
# Game 1: Recall Card Names by Category
# ===========================================================================

class RecallCardNamesGame(_BaseGame):
    """Type all card names from a chosen category.

    Category is selected at start. Player types names; correct answers
    populate the checklist.
    """

    def __init__(self, category, cards=None):
        super().__init__(cards)
        self.category = category.upper().strip()
        ct_upper = self.category
        self.category_cards = [c for c in self.all_cards if c.get("card_type", "") == ct_upper]
        self.category_names_set = {
            c["name"].strip().lower() for c in self.category_cards
        }
        self.total = len(self.category_cards)
        self.guessed = set()      # lowercased names correctly guessed
        self.guessed_names = []   # original names in order guessed

    # ------------------------------------------------------------------
    # Game interface
    # ------------------------------------------------------------------

    def check_guess(self, guess):
        """Check if the guess matches an unguessed card in the category.

        Returns:
            tuple[bool, str]:
                (True, f"✓ Correct! {name}") if new correct guess
                (False, "✗ Wrong.") if not in category
                (False, "Already guessed.") if already guessed
        """
        guess_clean = guess.strip().lower()

        if guess_clean in self.guessed:
            return False, "Already guessed."

        # Must be an exact match for a card in the category
        for c in self.category_cards:
            if name_matches(guess, c["name"]):
                self.guessed.add(guess_clean)
                self.guessed_names.append(c["name"])
                return True, f"Correct! ({c['name']})"

        return False, "× Wrong."

    def advance(self):
        """No explicit advance needed for recall game — the checklist is populated."""
        pass

    def get_question_text(self):
        remaining = self.total - len(self.guessed)
        return f"Name all {self.category} cards: {len(self.guessed)} / {self.total} Remaining"

    def get_hint_text(self):
        # Show card number range
        if self.category_cards:
            numbers = sorted(c["card_number"] for c in self.category_cards)
            return f"Card numbers: {numbers[0]}–{numbers[-1]}"
        return ""

    def get_progress(self):
        return len(self.guessed), self.total

    def is_complete(self):
        return len(self.guessed) >= self.total

    def get_reward(self):
        return 300

    # ------------------------------------------------------------------
    # Recall-specific accessors
    # ------------------------------------------------------------------

    def get_guessed_names(self):
        """Return the list of correctly guessed names (original casing)."""
        return self.guessed_names


# ===========================================================================
# Game 2: Flavor Text Quiz (Multiple Choice)
# ===========================================================================

class FlavorMCGame(_BaseGame):
    """Multiple choice: given flavor text, pick the correct card name from 5 choices.

    Queue-based pool — correct answers are removed permanently;
    wrong answers are shuffled to the back to retry later.
    Win condition: correctly answer all cards (len(completed_cards) == pool_size).

    Replayable — player picks a subset size (10/20/30) per session.
    """

    REWARD_MULTIPLIER = 10

    def __init__(self, cards=None, pool_size=None):
        super().__init__(cards)
        full_pool = get_cards_with_flavor_text(self.all_cards)
        random.shuffle(full_pool)
        if pool_size and pool_size < len(full_pool):
            self.pool = full_pool[:pool_size]
        else:
            self.pool = full_pool
        self.pool_size = len(self.pool)
        self.current_card = None
        self.current_choices = []    # list of 5 card dicts
        self.correct_count = 0
        self.wrong_count = 0
        self._advance_flag = False   # set True when card should advance
        self.completed_cards = []    # cards answered correctly

    # ------------------------------------------------------------------
    # Game interface
    # ------------------------------------------------------------------

    def _load_next(self):
        """Pop the next card from the pool queue."""
        if self.pool:
            self.current_card = self.pool.pop(0)
            self.current_choices = generate_mc_choices(
                self.current_card, self.all_cards
            )
            return True
        self.current_card = None
        self.current_choices = []
        return False

    def start(self):
        """Initialize and load the first card."""
        return self._load_next()

    def check_guess(self, guess):
        """Check if the chosen card number matches the correct answer.

        On correct: the card is permanently removed from the pool
        (added to completed_cards).
        On wrong: the card is shuffled to the back of the pool to
        be attempted again later.

        The guess is a card_number (int) from the choice button.

        Returns:
            tuple[bool, str]: (is_correct, message)
        """
        if self.current_card is None:
            return False, "No active card."

        try:
            guessed_num = int(guess)
        except (ValueError, TypeError):
            return False, "Invalid choice."

        self._advance_flag = True

        if guessed_num == self.current_card["card_number"]:
            self.correct_count += 1
            self.completed_cards.append(self.current_card)
            return True, f"Correct! ({self.current_card['name']})"

        # Wrong — shuffle this card to the back of the pool
        self.wrong_count += 1
        self.pool.append(self.current_card)
        return False, f"× Wrong. The answer was: {self.current_card['name']}"

    def advance(self):
        """Advance to the next card if flagged by check_guess."""
        if not self._advance_flag:
            return self.current_card is not None
        self._advance_flag = False
        return self._load_next()

    def get_question_text(self):
        done = len(self.completed_cards)
        return f"Which card has this flavor text? ({done}/{self.pool_size})"

    def get_hint_text(self):
        if self.current_card:
            return self.current_card.get("flavor_text", "")
        return ""

    def get_progress(self):
        return len(self.completed_cards), self.pool_size

    def is_complete(self):
        return len(self.completed_cards) >= self.pool_size

    def get_reward(self):
        """Flat completion reward based on difficulty tier."""
        return self.pool_size * self.REWARD_MULTIPLIER

    def get_current_choices(self):
        """Return the 5 card dicts for the MC buttons."""
        return self.current_choices


# ===========================================================================
# Game 3: Flavor Text Quiz (Type Name)
# ===========================================================================

class FlavorTypeGame(_BaseGame):
    """Type the card name given flavor text.

    Replayable — player picks a subset size (10/20/30) per session.
    """

    REWARD_MULTIPLIER = 15

    def __init__(self, cards=None, pool_size=None):
        super().__init__(cards)
        full_pool = get_cards_with_flavor_text(self.all_cards)
        random.shuffle(full_pool)
        if pool_size and pool_size < len(full_pool):
            self.pool = full_pool[:pool_size]
        else:
            self.pool = full_pool
        self.pool_size = len(self.pool)
        self.index = 0
        self.current_card = None
        self.completed_cards = []
        self.correct_count = 0
        self.wrong_count = 0

    # ------------------------------------------------------------------
    # Game interface
    # ------------------------------------------------------------------

    def _load_next(self):
        """Load the next card if available."""
        if self.index < len(self.pool):
            self.current_card = self.pool[self.index]
            return True
        self.current_card = None
        return False

    def start(self):
        """Initialize and load the first card."""
        self.index = 0
        return self._load_next()

    def check_guess(self, guess):
        """Check if the guess matches the current card's name.

        Returns:
            tuple[bool, str]: (is_correct, message)
        """
        if self.current_card is None:
            return False, "No active card."

        if name_matches(guess, self.current_card["name"]):
            self.completed_cards.append(self.current_card)
            self.correct_count += 1
            return True, f"Correct! ({self.current_card['name']})"

        self.wrong_count += 1
        return False, "× Wrong."

    def advance(self):
        """Advance to the next card."""
        self.index += 1
        return self._load_next()

    def get_question_text(self):
        done = self.correct_count
        return f"Type the name of the card with this flavor text: ({done}/{self.pool_size})"

    def get_hint_text(self):
        if self.current_card:
            return self.current_card.get("flavor_text", "")
        return ""

    def get_progress(self):
        return len(self.completed_cards), self.pool_size

    def is_complete(self):
        return self.index >= len(self.pool)

    def get_reward(self):
        """Flat completion reward based on difficulty tier."""
        return self.pool_size * self.REWARD_MULTIPLIER


# ===========================================================================
# Game 4: Chain Game
# ===========================================================================

class ChainGame(_BaseGame):
    """Last-letter-to-first-letter chain game.

    A chain is pre-computed. Player must guess each card in the chain.
    """

    def __init__(self, cards=None):
        super().__init__(cards)
        self.chain = []             # Pre-computed answer chain
        self.index = 0              # Current position in the chain
        self.current_card = None    # The card the player must guess next
        self.previous_card = None   # The previous card in the chain
        self.last_letter = ""       # Last letter requirement
        self.all_guessed = set()    # Card numbers guessed anywhere in chain
        self._advance_flag = False  # Set True when the exact next link was guessed
        self.completed_links = []   # Cards correctly guessed (in any order)

    # ------------------------------------------------------------------
    # Game interface
    # ------------------------------------------------------------------

    def start(self):
        """Generate a chain (min 4 links) and set the first card.

        Returns False if no chain of at least 4 links could be generated.
        """
        self.chain = generate_chain_path(self.all_cards, min_length=4)
        self.index = 0
        self.all_guessed = set()
        self.completed_links = []
        self._advance_flag = False

        if len(self.chain) < 4:
            return False

        # The first card in the chain is given for free (it's the starting point)
        self.previous_card = self.chain[0]
        self.last_letter = get_last_letter(self.previous_card["name"])
        self.all_guessed.add(self.previous_card["card_number"])
        self.completed_links.append(self.previous_card)

        # The player must guess the second card onward
        self.index = 1
        if self.index < len(self.chain):
            self.current_card = self.chain[self.index]
        else:
            self.current_card = None

        return True

    def _find_chain_card(self, guess):
        """Return the card dict if *guess* matches any card in the chain."""
        for c in self.chain:
            if name_matches(guess, c["name"]):
                return c
        return None

    def check_guess(self, guess):
        """Validate the chain guess.

        Any card from the chain that fulfills the first-letter requirement
        is accepted and marked as guessed.  Only the exact *next* link causes
        the chain cursor to advance.

        Returns:
            tuple[bool, str]: (is_correct, message)
        """
        if self.current_card is None:
            return False, "Chain complete."

        is_valid, card, msg = validate_chain_guess(
            guess, self.last_letter, self.all_cards, self.name_lookup
        )

        if not is_valid:
            return False, msg

        # Is the guess somewhere in the chain?
        chain_card = self._find_chain_card(guess)
        if chain_card is None:
            return False, "Not the next card in the chain."

        card_num = chain_card["card_number"]

        # Already guessed?
        if card_num in self.all_guessed:
            return False, "Already guessed."

        # Mark as guessed
        self.all_guessed.add(card_num)
        self.completed_links.append(chain_card)

        # Was it the exact next link?
        if name_matches(guess, self.current_card["name"]):
            self._advance_flag = True
            return True, f"Correct! ({chain_card['name']})"

        # Correct card in the chain, but not the next link
        return True, f"{chain_card['name']} is in the chain! Keep going..."

    def advance(self):
        """Advance the chain cursor, skipping any already-guessed links.

        No-op when the last guess was NOT the exact next link
        (the cursor stays put until the player guesses the right card).
        """
        if not self._advance_flag:
            return self.current_card is not None

        self._advance_flag = False

        # Advance past already-guessed cards
        while True:
            self.index += 1
            if self.index >= len(self.chain):
                self.current_card = None
                return False
            if self.chain[self.index]["card_number"] not in self.all_guessed:
                break

        self.previous_card = self.chain[self.index - 1]
        self.last_letter = get_last_letter(self.previous_card["name"])
        self.current_card = self.chain[self.index]
        return True

    def get_question_text(self):
        remaining = max(0, len(self.chain) - len(self.all_guessed))
        return f"Chain Game — {remaining} links remaining"

    def get_hint_text(self):
        if self.previous_card:
            return (
                f"Previous: {self.previous_card['name']} "
                f"» Next starts with: {self.last_letter.upper()}"
            )
        return "Start the chain!"

    def get_progress(self):
        return len(self.all_guessed), len(self.chain)

    def is_complete(self):
        return len(self.all_guessed) >= len(self.chain)

    def get_reward(self):
        return 200

    def get_chain_links(self):
        """Return the completed chain links (card dicts)."""
        return self.completed_links

    def get_full_chain_status(self):
        """Return list of (card_dict, is_guessed) for every link in the chain."""
        return [
            (c, c["card_number"] in self.all_guessed)
            for c in self.chain
        ]


# ===========================================================================
# Game 5: Card Text Quiz
# ===========================================================================

class CardTextGame(_BaseGame):
    """Identify cards from their rules/effect text.

    Replayable — player picks a subset size (10/20/30) per session.
    """

    REWARD_MULTIPLIER = 15

    def __init__(self, cards=None, pool_size=None):
        super().__init__(cards)
        full_pool = get_cards_with_rules_text(self.all_cards)
        random.shuffle(full_pool)
        if pool_size and pool_size < len(full_pool):
            self.pool = full_pool[:pool_size]
        else:
            self.pool = full_pool
        self.pool_size = len(self.pool)
        self.index = 0
        self.current_card = None
        self.completed_cards = []
        self.correct_count = 0
        self.wrong_count = 0

    # ------------------------------------------------------------------
    # Game interface
    # ------------------------------------------------------------------

    def _load_next(self):
        """Load the next card if available."""
        if self.index < len(self.pool):
            self.current_card = self.pool[self.index]
            return True
        self.current_card = None
        return False

    def start(self):
        """Initialize and load the first card."""
        self.index = 0
        return self._load_next()

    def check_guess(self, guess):
        """Check if the guess matches the current card's name.

        Returns:
            tuple[bool, str]: (is_correct, message)
        """
        if self.current_card is None:
            return False, "No active card."

        if name_matches(guess, self.current_card["name"]):
            self.completed_cards.append(self.current_card)
            self.correct_count += 1
            return True, f"Correct! ({self.current_card['name']})"

        self.wrong_count += 1
        return False, "× Wrong."

    def advance(self):
        """Advance to the next card."""
        self.index += 1
        return self._load_next()

    def get_question_text(self):
        done = self.correct_count
        return f"Which card has this effect text? ({done}/{self.pool_size})"

    def get_hint_text(self):
        if self.current_card:
            return self.current_card.get("text", "")
        return ""

    def get_progress(self):
        return len(self.completed_cards), self.pool_size

    def is_complete(self):
        return self.index >= len(self.pool)

    def get_reward(self):
        """Flat completion reward based on difficulty tier."""
        return self.pool_size * self.REWARD_MULTIPLIER


# ===========================================================================
# Game 6: Hangman
# ===========================================================================

class HangmanGame(_BaseGame):
    """Classic hangman with card names.

    Random cards, 6 wrong guesses allowed, replayable.
    Vowels (A, E, I, O, U) cost 2 wrong guesses each.
    """

    MAX_WRONG = 6
    VOWELS = set('aeiou')

    def __init__(self, cards=None):
        super().__init__(cards)
        # Use all cards (including those without flavor/text)
        self.pool = list(self.all_cards)
        random.shuffle(self.pool)
        self.index = 0
        self.current_card = None
        self.guessed_letters = set()   # Lowercase letters guessed
        self.wrong_guesses = 0
        self.completed_cards = []
        self.game_over = False
        self.total_correct = 0

    # ------------------------------------------------------------------
    # Game interface
    # ------------------------------------------------------------------

    def _load_next(self):
        """Load the next card if available."""
        if self.index < len(self.pool):
            self.current_card = self.pool[self.index]
            self.guessed_letters = set()
            self.wrong_guesses = 0
            # Auto-reveal non-alphabetic characters
            self.guessed_letters.update(get_revealed_letters(self.current_card["name"]))
            return True
        self.current_card = None
        return False

    def start(self):
        """Initialize and load the first card."""
        self.index = 0
        self.total_correct = 0
        self.completed_cards = []
        self.game_over = False
        return self._load_next()

    def check_guess(self, guess):
        """Process a letter guess or full-name guess.

        Returns:
            tuple[bool, str, dict]:
                (is_result, message, extra)
                extra has: {'type': 'letter_guess'|'name_guess',
                             'correct': bool, 'game_over': bool, ...}
        """
        if self.current_card is None or self.game_over:
            return False, "No active game.", {"type": "error"}

        guess_clean = guess.strip()

        # Allow full-name guesses (bonus)
        if len(guess_clean) > 1:
            return self._handle_name_guess(guess_clean)

        # Single letter guess
        if len(guess_clean) == 1 and guess_clean.isalpha():
            return self._handle_letter_guess(guess_clean)

        return False, "Enter a single letter.", {"type": "error"}

    def _handle_letter_guess(self, letter):
        """Process a single-letter guess."""
        letter_lower = letter.lower()

        if letter_lower in self.guessed_letters:
            return False, "Already guessed.", {
                "type": "letter_guess",
                "letter": letter_lower,
                "correct": False,
                "already_guessed": True,
            }

        # Vowels cost 2 picks — unchoosable with only 1 guess left
        remaining = self.MAX_WRONG - self.wrong_guesses
        if letter_lower in self.VOWELS and remaining < 2:
            return False, "Vowels cost 2 guesses. Need at least 2 remaining.", {
                "type": "letter_guess",
                "letter": letter_lower,
                "correct": False,
                "vowel_blocked": True,
            }

        self.guessed_letters.add(letter_lower)

        card_name = self.current_card["name"].lower()
        if letter_lower in card_name:
            # Check if the card is now complete
            complete = check_hangman_complete(
                self.current_card["name"], self.guessed_letters
            )
            if complete:
                self.completed_cards.append(self.current_card)
                self.total_correct += 1
                return True, f"Correct! ({self.current_card['name']})", {
                    "type": "letter_guess",
                    "letter": letter_lower,
                    "correct": True,
                    "complete": True,
                }
            return True, f"'{letter.upper()}' is in the name.", {
                "type": "letter_guess",
                "letter": letter_lower,
                "correct": True,
                "complete": False,
            }
        else:
            # Wrong guess — vowels cost 2, consonants cost 1
            cost = 2 if letter_lower in self.VOWELS else 1
            self.wrong_guesses += cost
            remaining = self.MAX_WRONG - self.wrong_guesses
            game_over = self.wrong_guesses >= self.MAX_WRONG
            if game_over:
                self.game_over = True
            return False, f"Wrong! {remaining} guesses left.", {
                "type": "letter_guess",
                "letter": letter_lower,
                "correct": False,
                "guesses_remaining": remaining,
                "game_over": game_over,
            }

    def _handle_name_guess(self, full_guess):
        """Process a full-name guess (bonus completion)."""
        if name_matches(full_guess, self.current_card["name"]):
            self.completed_cards.append(self.current_card)
            self.total_correct += 1
            return True, f"Correct! ({self.current_card['name']})", {
                "type": "name_guess",
                "correct": True,
                "complete": True,
            }
        else:
            self.wrong_guesses += 1
            remaining = self.MAX_WRONG - self.wrong_guesses
            game_over = self.wrong_guesses >= self.MAX_WRONG
            if game_over:
                self.game_over = True
            return False, f"Wrong! {remaining} guesses left.", {
                "type": "name_guess",
                "correct": False,
                "guesses_remaining": remaining,
                "game_over": game_over,
            }

    def advance(self):
        """Advance to the next card."""
        self.index += 1
        return self._load_next()

    def get_question_text(self):
        remaining = self.MAX_WRONG - self.wrong_guesses
        return f"Hangman — Guesses remaining: {remaining}"

    def get_hint_text(self):
        if self.current_card:
            ct = self.current_card.get("card_type", "")
            name = self.current_card["name"]
            word_count = len(name.split())
            alpha_guessed = sorted(
                ch for ch in self.guessed_letters
                if ch.isalpha()
            )
            return (
                f"Card Type: {ct}   |   {word_count} word"
                f"{'s' if word_count != 1 else ''}   "
                f"|   Letters guessed: {', '.join(alpha_guessed)}\n"
                f"Rule: Vowels (A,E,I,O,U) cost 2 guesses. "
                f"Remaining: {self.MAX_WRONG - self.wrong_guesses}"
            )
        return ""

    def get_display_name(self):
        """Return the hangman display string for the current card."""
        if self.current_card:
            return get_name_display(self.current_card["name"], self.guessed_letters)
        return ""

    def get_progress(self):
        # Hangman is infinite replay — show cards guessed so far, no total
        return self.total_correct, 0

    def is_complete(self):
        return False  # Hangman is never "complete" — played until quit

    def is_game_over(self):
        """Return True if the player ran out of guesses on the current card."""
        return self.game_over

    def get_reward(self):
        return 25  # Per card
