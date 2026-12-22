"""Card Art Quiz — data and logic layer.

Provides card data loading, flat art mapping, random crop generation,
round management (card selection, shuffling on wrong guesses, timer
tracking), and the time-bonus reward formula.
"""

import os
import random
import xml.etree.ElementTree as ET

import game_assets

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ROUND_SIZE = 4
TIMER_SECONDS = 300  # 5 minutes
BASE_REWARD = 75
MAX_TIME_BONUS = 50


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _safe_int(value, default=0):
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


# ===========================================================================
# Card Data Loading
# ===========================================================================

def load_card_data(card_db_path=None):
    """Parse card_db.xml and return a dict of card_number -> {name, card_type}.

    Returns:
        dict[int, {"name": str, "card_type": str}]
    """
    cards = {}

    try:
        if card_db_path is not None:
            if not os.path.exists(card_db_path):
                print(f"[art_quiz] Card DB not found: {card_db_path}")
                return cards
            root = ET.parse(card_db_path).getroot()
        else:
            root = ET.fromstring(game_assets.card_db_bytes())
        for card_el in root.findall("card"):
            number = _safe_int(card_el.findtext("card_number", "0"))
            if number <= 0:
                continue
            cards[number] = {
                "name": (card_el.findtext("name", "Unknown") or "Unknown").strip(),
                "card_type": (card_el.findtext("card_type", "") or "").upper(),
            }
    except Exception as e:
        print(f"[art_quiz] Failed to load card DB: {e}")

    return cards


# ===========================================================================
# Flat Art File Mapping
# ===========================================================================

def build_flat_art_mapping():
    """Build a mapping of card_number -> flat art file path.

    Flat art files live inside the .girl archive in packaged mode and are
    extracted on demand. Instead of scanning a directory (which would be empty),
    this derives card numbers from the card database and checks each candidate
    path via ``game_assets.card_art_path()`` which triggers extraction.

    Supports .png, .jpg, .jpeg extensions.

    Returns:
        dict[int, str]: card_number -> absolute path to flat art file
    """
    mapping = {}

    card_data = load_card_data()
    if not card_data:
        print("[art_quiz] No card data available for flat art mapping.")
        return mapping

    for cn in sorted(card_data.keys()):
        for ext in (".png", ".jpg", ".jpeg"):
            path = game_assets.card_art_path(f"flats/Card{cn}{ext}")
            if os.path.exists(path):
                mapping[cn] = path
                break

    if not mapping:
        print(f"[art_quiz] No flat art files found (checked {len(card_data)} card entries)")
    else:
        print(f"[art_quiz] Found {len(mapping)} flat art files")

    return mapping


def get_available_card_numbers(flat_mapping, card_data=None):
    """Return sorted list of card numbers that have flat art available.

    If card_data is provided, also excludes cards with placeholder names
    (e.g., '???' or 'Unknown') that would be unguessable.
    """
    result = sorted(flat_mapping.keys())
    if card_data:
        result = [
            n for n in result
            if n in card_data and not _is_placeholder_name(card_data[n].get("name", ""))
        ]
    return result


def _is_temp_file(path):
    """Return True if the path is in the system temp directory."""
    import tempfile
    tmp_dir = os.path.realpath(tempfile.gettempdir())
    path_dir = os.path.realpath(os.path.dirname(path))
    return path_dir == tmp_dir or path_dir.startswith(tmp_dir + os.sep)


def _is_placeholder_name(name):
    """Return True if the name looks like a placeholder (e.g., '???')."""
    if not name:
        return True
    stripped = name.strip()
    if stripped == "???" or stripped == "Unknown" or stripped == "":
        return True
    # Also catch anything that's just question marks or obvious placeholders
    if stripped.replace("?", "").strip() == "":
        return True
    return False


# ===========================================================================
# Crop Algorithm
# ===========================================================================

def crop_flat_art(flat_path, crop_fraction_min=0.10, crop_fraction_max=0.20):
    """Load a flat art image and return a randomly cropped region.

    Uses Pillow (PIL) for the image manipulation.

    Parameters:
        flat_path (str): Path to the flat art file.
        crop_fraction_min (float): Minimum fraction of image to crop (0.0–1.0).
        crop_fraction_max (float): Maximum fraction of image to crop (0.0–1.0).

    Returns:
        tuple[str, (int,int)] or tuple[None, None]:
            - Absolute path to the temporary cropped PNG file.
            - Original image dimensions as (width, height).
        Returns (None, None) if the image can't be loaded.
    """
    try:
        from PIL import Image
    except ImportError:
        # Can't crop — caller should fall back to showing the full flat art
        return flat_path, None

    try:
        img = Image.open(flat_path)
        img_width, img_height = img.size
    except Exception as e:
        print(f"[art_quiz] Failed to open image {flat_path}: {e}")
        return None, None

    # Handle very small images — show the full image
    if img_width < 100 or img_height < 100:
        crop_path = _save_crop_temp(img, flat_path)
        return crop_path, (img_width, img_height)

    # Determine random crop size
    fraction = random.uniform(crop_fraction_min, crop_fraction_max)
    crop_w = max(40, int(img_width * fraction))
    crop_h = max(40, int(img_height * fraction))

    # Random position within bounds
    x_offset = random.randint(0, max(0, img_width - crop_w))
    y_offset = random.randint(0, max(0, img_height - crop_h))

    # Perform the crop
    cropped = img.crop((x_offset, y_offset, x_offset + crop_w, y_offset + crop_h))

    crop_path = _save_crop_temp(cropped, flat_path)
    return crop_path, (img_width, img_height)


def _save_crop_temp(pil_image, source_path):
    """Save a PIL Image to a temporary file and return its path."""
    import tempfile
    import hashlib

    # Use a hash of source path + random suffix for uniqueness
    seed = f"{source_path}_{random.randint(0, 999999)}"
    name_hash = hashlib.md5(seed.encode()).hexdigest()[:12]
    tmp_dir = tempfile.gettempdir()
    out_path = os.path.join(tmp_dir, f"artquiz_crop_{name_hash}.png")

    try:
        pil_image.save(out_path, "PNG")
    except Exception as e:
        print(f"[art_quiz] Failed to save cropped image: {e}")
        return None

    return out_path


# ===========================================================================
# Time Bonus
# ===========================================================================

def calculate_time_bonus(remaining_seconds):
    """Calculate the time bonus reward.

    Linear scaling: bonus = int((remaining / 300) * 50), capped at 50.

    Parameters:
        remaining_seconds (float): Seconds remaining on the 5-min timer.

    Returns:
        int: Time bonus in currency (0–50).
    """
    if remaining_seconds <= 0:
        return 0
    bonus = int((remaining_seconds / TIMER_SECONDS) * MAX_TIME_BONUS)
    return min(bonus, MAX_TIME_BONUS)


def calculate_total_reward(remaining_seconds):
    """Calculate total reward: base (75) + time bonus.

    Parameters:
        remaining_seconds (float): Seconds remaining on the timer.

    Returns:
        tuple[int, int, int]: (base_reward, time_bonus, total)
    """
    bonus = calculate_time_bonus(remaining_seconds)
    return BASE_REWARD, bonus, BASE_REWARD + bonus


# ===========================================================================
# Art Quiz Round
# ===========================================================================

class ArtQuizRound:
    """Manages a single Card Art Quiz round.

    Functionality:
    - Randomly selects 10 cards from available flats
    - Tracks current card and shuffle-back-on-wrong behavior
    - Records all guesses per card (correct and incorrect)
    - Computes rewards on completion/timeout

    Usage:
        round = ArtQuizRound(card_data, flat_mapping)
        card_id, flat_path = round.start_round()
        crop_path = round.get_current_crop()
        correct = round.submit_guess("Serena, Guiding Star")
        if correct:
            card_id, flat_path = round.next_card()
        else:
            # Card is shuffled to back, next card pops from front
            card_id, flat_path = round.advance_to_next()
    """

    def __init__(self, card_data, flat_mapping):
        """
        Parameters:
            card_data (dict): card_number -> {"name", "card_type"} from load_card_data()
            flat_mapping (dict): card_number -> flat_art_path from build_flat_art_mapping()
        """
        self.card_data = card_data
        self.flat_mapping = flat_mapping

        # Available card numbers: must have flat art, be in card_data, and have a real name
        raw_available = get_available_card_numbers(flat_mapping, card_data=card_data)
        self.available = [n for n in raw_available if n in card_data]
        if not self.available:
            raise ValueError("No cards with both flat art and card data available.")

        # Round state
        self.round_cards = []          # Ordered list of card_numbers for this round
        self.pending_queue = []        # Cards still to be shown (may re-add on wrong)
        self.completed_cards = set()   # Card numbers guessed correctly this round
        self.current_card = None       # Current card number being shown
        self.current_crop = None       # Path to the current crop/temp image
        self._crop_is_temp = False      # True if current_crop is a temp file (safe to delete)
        self.current_flat_path = None  # Path to the current flat source

        # Guessing history: card_number -> list of (guess_text, was_correct)
        self.guess_history = {}

        # Round lifecycle
        self.round_active = False
        self.round_complete = False

        # Total cards to guess
        self.target_count = min(ROUND_SIZE, len(self.available))

    # ------------------------------------------------------------------
    # Round lifecycle
    # ------------------------------------------------------------------

    def start_round(self):
        """Initialize and start the round. Returns the first card to display.

        Returns:
            tuple[int, str, str] or tuple[None, None, None]:
                (card_number, crop_path, flat_path) for the first card.
                (None, None, None) if no cards available.
        """
        if len(self.available) < 1:
            self.round_active = False
            return None, None, None

        # Pick random cards for the round
        self.round_cards = random.sample(
            self.available,
            min(self.target_count, len(self.available)),
        ) if len(self.available) >= self.target_count else list(self.available)

        random.shuffle(self.round_cards)

        self.pending_queue = list(self.round_cards)
        self.completed_cards = set()
        self.guess_history = {}
        self.round_active = True
        self.round_complete = False

        return self._load_next_card()

    def _load_next_card(self):
        """Pop the next card from the pending queue, crop its art, and return it.

        Returns:
            tuple[int, str, str] or tuple[None, None, None]:
                (card_number, crop_path, flat_path) or (None, None, None) if queue empty.
        """
        # Guard against infinite loop (safety bailout)
        max_skips = len(self.pending_queue) + 10
        skips = 0

        while self.pending_queue and skips < max_skips:
            card_number = self.pending_queue.pop(0)
            flat_path = self.flat_mapping.get(card_number)
            if not flat_path:
                # Skip cards without flat art (shouldn't happen, but be safe)
                skips += 1
                continue

            # Clean up previous temp crop before creating a new one
            self._cleanup_current_crop()

            crop_path, _ = crop_flat_art(flat_path)
            # If crop failed (PIL not installed or image error), use the full flat art
            if crop_path is None:
                crop_path = flat_path
                self._crop_is_temp = False  # Flat art is a permanent asset
            else:
                # Was a real crop saved to temp — check if it's actually a temp path
                self._crop_is_temp = _is_temp_file(crop_path)

            self.current_card = card_number
            self.current_crop = crop_path
            self.current_flat_path = flat_path

            return card_number, crop_path, flat_path

        # Queue exhausted or all cards skipped
        self.current_card = None
        self.current_crop = None
        self.current_flat_path = None
        return None, None, None

    # ------------------------------------------------------------------
    # Guessing
    # ------------------------------------------------------------------

    def submit_guess(self, guess_text, card_number=None):
        """Check a player's guess against the current (or specified) card.

        Case-insensitive exact match.

        Parameters:
            guess_text (str): The player's typed guess.
            card_number (int): Override for which card to check. Uses current card if None.

        Returns:
            tuple[bool, str]:
                (True, match_message)  — correct guess
                (False, match_message) — wrong guess
        """
        cn = card_number if card_number is not None else self.current_card
        if cn is None:
            return False, "No active card."

        # Guard: already-completed card (stale event)
        if cn in self.completed_cards:
            card_info = self.card_data.get(cn, {})
            return True, f"Already guessed: {card_info.get('name', '')}"

        card_info = self.card_data.get(cn, {})
        correct_name = card_info.get("name", "")
        if not correct_name:
            return False, "Card not found in database."

        guess_clean = guess_text.strip().lower()
        name_clean = correct_name.strip().lower()

        is_correct = guess_clean == name_clean

        # Record the guess
        if cn not in self.guess_history:
            self.guess_history[cn] = []
        self.guess_history[cn].append((guess_text.strip(), is_correct))

        if is_correct:
            self.completed_cards.add(cn)
            self.round_complete = len(self.completed_cards) >= len(self.round_cards)
            return True, f"Correct! ({correct_name})"

        # Wrong guess — reshuffle to back of queue
        self.pending_queue.append(cn)
        return False, f"× Wrong. Card shuffled back."

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    def advance_to_next(self):
        """Load the next card in the queue.

        Call after a wrong guess or when the UI needs the next card.

        Returns:
            tuple[int, str, str] or tuple[None, None, None]:
                (card_number, crop_path, flat_path) or (None, None, None).
        """
        if self.round_complete:
            return None, None, None

        return self._load_next_card()

    def next_card(self):
        """Advance to next card (e.g., after a correct guess).

        Same as advance_to_next() — kept for API compatibility.
        """
        return self.advance_to_next()

    # ------------------------------------------------------------------
    # Current state accessors
    # ------------------------------------------------------------------

    def get_current_crop(self):
        """Return the current cropped image path, or None."""
        return self.current_crop

    def get_current_card_type(self):
        """Return the card type (e.g., 'HEROINE') of the current card, or ''."""
        if self.current_card is None:
            return ""
        return self.card_data.get(self.current_card, {}).get("card_type", "")

    def get_current_card_name(self):
        """Return the card name of the current card, or ''."""
        if self.current_card is None:
            return ""
        return self.card_data.get(self.current_card, {}).get("name", "")

    def _cleanup_current_crop(self):
        """Delete the previous temp crop file if it exists.

        Only deletes temporary files (in the OS temp directory) — never
        deletes original flat art assets.
        """
        if self.current_crop and self._crop_is_temp and os.path.exists(self.current_crop):
            try:
                os.remove(self.current_crop)
            except OSError:
                pass
        self._crop_is_temp = False

    def get_guessed_count(self):
        """Return number of cards correctly guessed so far."""
        return len(self.completed_cards)

    def get_total_count(self):
        """Return total cards in the round."""
        return len(self.round_cards)

    def is_round_complete(self):
        """Return True if all cards have been guessed correctly."""
        return self.round_complete

    # ------------------------------------------------------------------
    # Results
    # ------------------------------------------------------------------

    def get_results(self, remaining_seconds=0):
        """Generate a results dictionary for the round.

        Parameters:
            remaining_seconds (float): Time left on the timer at round end.

        Returns:
            dict with keys:
                "cards": list of per-card result dicts
                "total_correct": int
                "total_guesses": int
                "accuracy": float (0.0–1.0)
                "base_reward": int
                "time_bonus": int
                "total_reward": int
                "remaining_seconds": float
        """
        card_results = []
        total_correct = 0
        total_guesses = 0

        for cn in self.round_cards:
            history = self.guess_history.get(cn, [])
            card_info = self.card_data.get(cn, {"name": "Unknown", "card_type": ""})
            was_correct = any(was for _, was in history)
            if was_correct:
                total_correct += 1

            attempts = len(history)
            total_guesses += attempts

            card_results.append({
                "card_number": cn,
                "name": card_info.get("name", "Unknown"),
                "card_type": card_info.get("card_type", ""),
                "correct": was_correct,
                "attempts": attempts,
                "guesses": [(text, ok) for text, ok in history],
            })

        base_reward, time_bonus_val, total_reward = calculate_total_reward(remaining_seconds)

        accuracy = (total_correct / len(card_results)) if card_results else 0.0

        return {
            "cards": card_results,
            "total_correct": total_correct,
            "total_count": len(card_results),
            "total_guesses": total_guesses,
            "accuracy": accuracy,
            "base_reward": base_reward,
            "time_bonus": time_bonus_val,
            "total_reward": total_reward,
            "remaining_seconds": remaining_seconds,
        }
