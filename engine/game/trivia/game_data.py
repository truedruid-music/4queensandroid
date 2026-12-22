"""Trivia data layer — card loading, matching, chain generation, MC choices.

Shared data access for all trivia game types. Sources card_db.xml.
"""

import os
import random
import xml.etree.ElementTree as ET

import game_assets

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_DEFAULT_CARD_DB = os.path.join(os.path.dirname(__file__), "..", "..", "card_db.xml")

def _safe_int(value, default=0):
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


# ===========================================================================
# Card Loading
# ===========================================================================

def load_all_cards(card_db_path=None):
    """Parse card_db.xml and return a list of card dicts.

    Each dict has keys:
        card_number (int), name (str), card_type (str),
        text (str), flavor_text (str), rarity (str)

    Cards with placeholder names (e.g., '???', 'Unknown', empty) are skipped.

    Returns:
        list[dict]
    """
    cards = []

    try:
        if card_db_path is not None:
            if not os.path.exists(card_db_path):
                print(f"[trivia] Card DB not found: {card_db_path}")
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
            cards.append({
                "card_number": number,
                "name": name,
                "card_type": (card_el.findtext("card_type", "") or "").upper(),
                "text": (card_el.findtext("text", "") or "").strip(),
                "flavor_text": (card_el.findtext("flavor_text", "") or "").strip(),
                "rarity": (card_el.findtext("rarity", "C") or "C").upper(),
            })
    except Exception as e:
        print(f"[trivia] Failed to load card DB: {e}")

    return cards


def _is_placeholder_name(name):
    """Return True if the name looks like a placeholder (e.g., '???')."""
    if not name:
        return True
    stripped = name.strip()
    if stripped == "???" or stripped == "Unknown" or stripped == "":
        return True
    if stripped.replace("?", "").strip() == "":
        return True
    return False


def build_card_name_lookup(cards=None, card_db_path=None):
    """Build a dict of lower-cased name -> card dict for fast lookup.

    Parameters:
        cards (list[dict] or None): Card list from load_all_cards().
        card_db_path (str or None): Used if cards is None.

    Returns:
        dict[str, dict]
    """
    if cards is None:
        cards = load_all_cards(card_db_path)
    lookup = {}
    for c in cards:
        key = c["name"].strip().lower()
        lookup[key] = c
    return lookup


def get_card_categories(cards=None, card_db_path=None):
    """Return the distinct card types present in the database.

    Returns:
        list[str]  (e.g. ["HEROINE", "ITEM", "EVENT", "ACTION", "CHARM"])
    """
    if cards is None:
        cards = load_all_cards(card_db_path)
    seen = set()
    for c in cards:
        ct = c.get("card_type", "")
        if ct:
            seen.add(ct)
    return sorted(seen)


# ===========================================================================
# Name Matching
# ===========================================================================

def name_matches(guess, card_name):
    """Case-insensitive exact match, trimming whitespace.

    Preserves punctuation (commas, apostrophes, etc.).
    "serena, guiding star" matches "Serena, Guiding Star",
    but "serena" does not match "Serena, Guiding Star".

    Parameters:
        guess (str): What the player typed.
        card_name (str): The actual card name from the DB.

    Returns:
        bool
    """
    return guess.strip().lower() == card_name.strip().lower()


def find_matching_card(guess, cards, name_lookup=None):
    """Find a card whose name matches the guess (case-insensitive exact).

    Parameters:
        guess (str): The player's typed guess.
        cards (list[dict]): List of card dicts.
        name_lookup (dict or None): Optional pre-built lookup map.

    Returns:
        dict or None: The matching card dict, or None.
    """
    guess_clean = guess.strip().lower()
    if name_lookup:
        return name_lookup.get(guess_clean)

    for c in cards:
        if c["name"].strip().lower() == guess_clean:
            return c
    return None


def get_cards_with_flavor_text(cards=None, card_db_path=None):
    """Return cards that have non-empty flavor_text.

    Returns:
        list[dict]
    """
    if cards is None:
        cards = load_all_cards(card_db_path)
    return [c for c in cards if c.get("flavor_text", "").strip()]


def get_cards_with_rules_text(cards=None, card_db_path=None):
    """Return cards that have non-empty rules/effect text.

    Returns:
        list[dict]
    """
    if cards is None:
        cards = load_all_cards(card_db_path)
    return [c for c in cards if c.get("text", "").strip()]


# ===========================================================================
# MC Choice Generation (for Flavor Text MC game)
# ===========================================================================

def generate_mc_choices(correct_card, all_cards):
    """Generate 5 multiple-choice options: 1 correct + 4 distractors.

    Distractors:
    - 2 cards of the same card_type (different card_number)
    - 2 random cards of any type (different card_number)

    Parameters:
        correct_card (dict): The card whose name is the correct answer.
        all_cards (list[dict]): The full card database.

    Returns:
        list[dict]: 5 card dicts (shuffled order), or fewer if DB is too small.
    """
    correct_num = correct_card["card_number"]
    correct_type = correct_card["card_type"]

    same_type_pool = [
        c for c in all_cards
        if c["card_type"] == correct_type and c["card_number"] != correct_num
    ]
    other_pool = [
        c for c in all_cards
        if c["card_number"] != correct_num
    ]

    choices = [correct_card]

    # Pick 2 same-type distractors (or as many as available)
    if len(same_type_pool) >= 2:
        choices.extend(random.sample(same_type_pool, 2))
    elif same_type_pool:
        choices.extend(same_type_pool)

    # Fill remaining slots from random pool (need 5 total)
    needed = 5 - len(choices)
    if needed > 0:
        # Exclude already-chosen card numbers
        used_nums = {c["card_number"] for c in choices}
        fill_pool = [c for c in other_pool if c["card_number"] not in used_nums]
        if fill_pool:
            choices.extend(random.sample(fill_pool, min(needed, len(fill_pool))))

    random.shuffle(choices)
    return choices


# ===========================================================================
# Chain Game Generation
# ===========================================================================

def _build_letter_graph(cards):
    """Build a directed graph for chain game transitions.

    Each card name's last letter (case-insensitive) -> list of cards whose
    names start with that letter.

    Returns:
        dict[str, list[dict]]
    """
    graph = {}
    for c in cards:
        name = c["name"].strip()
        if not name:
            continue
        start_letter = name[0].lower()
        if start_letter not in graph:
            graph[start_letter] = []
        graph[start_letter].append(c)

    return graph


def get_last_letter(name):
    """Return the last alphabetic character of a card name (lowercase)."""
    stripped = name.strip()
    for ch in reversed(stripped):
        if ch.isalpha():
            return ch.lower()
    # Fallback: return last character lowercased, or empty string
    if stripped:
        return stripped[-1].lower()
    return ""


# Maximum attempts to generate a chain meeting the minimum length requirement.
_MAX_CHAIN_ATTEMPTS = 100


def generate_chain_path(cards, min_length=4):
    """Generate a dynamic chain through the card database.

    1. Pick a random starting card.
    2. Greedily traverse: pick a random valid next card whose first letter
       matches the last letter of the current card.
    3. Never reuse cards. Terminates when no transition exists.

    If *min_length* is specified (default 4), the function retries with
    different random starting cards until a chain of sufficient length is
    found (up to _MAX_CHAIN_ATTEMPTS attempts).  If no chain meets the
    minimum, the longest chain found across all attempts is returned.

    Parameters:
        cards (list[dict]): All available card dicts.
        min_length (int): Minimum desired chain length (inclusive).

    Returns:
        list[dict]: Ordered chain of cards (the answer key).
    """
    if not cards:
        return []

    graph = _build_letter_graph(cards)

    # Identify usable cards (those with names)
    usable = [c for c in cards if c["name"].strip()]
    if not usable:
        return []

    best_chain = []

    for _ in range(_MAX_CHAIN_ATTEMPTS):
        # Pick a random start
        current = random.choice(usable)
        chain = [current]
        visited = {current["card_number"]}

        while True:
            last = get_last_letter(current["name"])
            valid_next = graph.get(last, [])
            # Filter out already-visited cards
            valid_next = [c for c in valid_next if c["card_number"] not in visited]
            if not valid_next:
                break

            next_card = random.choice(valid_next)
            chain.append(next_card)
            visited.add(next_card["card_number"])
            current = next_card

        if len(chain) > len(best_chain):
            best_chain = chain

        if len(chain) >= min_length:
            return chain

    # Couldn't hit the minimum — return the best we found.
    return best_chain


def validate_chain_guess(guess, current_last_letter, cards, name_lookup=None):
    """Check if a guess is a valid chain transition.

    1. The guess must match an actual card name (case-insensitive exact).
    2. The first letter of the guessed card must match the last letter
       of the previous card.

    Parameters:
        guess (str): Player's typed guess.
        current_last_letter (str): Last letter of the previous card (lowercase).
        cards (list[dict]): All available cards.
        name_lookup (dict or None): Pre-built lookup map.

    Returns:
        tuple[bool, dict or None, str]:
            (is_valid, matched_card_or_None, message)
    """
    card = find_matching_card(guess, cards, name_lookup)
    if card is None:
        return False, None, "Card not found."

    name = card["name"].strip()
    first_letter = name[0].lower() if name else ""

    if first_letter != current_last_letter:
        return False, None, (
            f"Must start with '{current_last_letter.upper()}', "
            f"but '{name}' starts with '{first_letter.upper()}'."
        )

    return True, card, "Valid!"


# ===========================================================================
# Hangman Helpers
# ===========================================================================

def get_name_display(card_name, guessed_letters):
    """Build the hangman-style display of a card name.

    Letters guessed correctly are revealed; unguessed letters show '_'.
    Spaces and punctuation are revealed immediately.

    Parameters:
        card_name (str): The full card name.
        guessed_letters (set of str): Letters the player has guessed (lowercase).

    Returns:
        str: e.g. "S _ _ _ _ _ ,  G _ _ _ _ _ _  S _ _ _"
    """
    result = []
    for ch in card_name:
        if ch.isalpha():
            if ch.lower() in guessed_letters:
                result.append(ch)
            else:
                result.append("_")
        else:
            # Spaces and punctuation revealed
            result.append(ch)
    return " ".join(result)


def get_revealed_letters(card_name):
    """Return letters that should be revealed immediately (non-alpha characters).

    For hangman, punctuation and spaces are "revealed" and not guessable.
    """
    return {ch.lower() for ch in card_name if not ch.isalpha()}


def check_hangman_complete(card_name, guessed_letters):
    """Return True if all alphabetic letters in the name have been guessed."""
    alpha = {ch.lower() for ch in card_name if ch.isalpha()}
    return alpha.issubset(guessed_letters)
