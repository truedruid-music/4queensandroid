"""Trivia rules for the phone app. No widgets.

The desktop trivia games live in ``engine/game/trivia``. This module wraps them
for the Android fork: the hub list, game start, timers, rewards, completion
progress and the phone Art Quiz session (whose crops come from the phone's own
``assets/flats`` art instead of the desktop ``card_art`` tree).
"""

from __future__ import annotations

import os
import random

from app import data

FLATS_DIR = os.path.join(data.APP_DIR, "assets", "flats")

RECALL_CATEGORIES = (
    ("HEROINE", "Heroine", "recall_heroines"),
    ("ITEM", "Item", "recall_items"),
    ("EVENT", "Event", "recall_events"),
    ("ACTION", "Action", "recall_actions"),
    ("CHARM", "Charm", "recall_charms"),
)
CATEGORY_TO_PROGRESS = {cid: pid for cid, _label, pid in RECALL_CATEGORIES}
CATEGORY_LABELS = {cid: label for cid, label, _pid in RECALL_CATEGORIES}

# Mirrors GAME_DEFS in the desktop Trivia Hub screen.
GAMES = [
    {
        "id": 1,
        "name": "Recall Card Names",
        "desc": "Type every card name from a chosen category",
        "reward": "300 gold",
        "repeatable": False,
        "categories": True,
    },
    {
        "id": 2,
        "name": "Flavor Text Quiz (MC)",
        "desc": "Pick the card from 5 choices based on its flavor text",
        "reward": "10 per card",
        "repeatable": True,
        "difficulties": [("Easy", 10), ("Medium", 20), ("Hard", 30)],
    },
    {
        "id": 3,
        "name": "Flavor Text Quiz (Type)",
        "desc": "Type the card name from its flavor text",
        "reward": "15 per card",
        "repeatable": True,
        "difficulties": [("Easy", 10), ("Medium", 20), ("Hard", 30)],
    },
    {
        "id": 4,
        "name": "Chain Game",
        "desc": "Name cards where each starts with the last letter of the previous",
        "reward": "200 gold",
        "repeatable": True,
    },
    {
        "id": 5,
        "name": "Card Text Quiz",
        "desc": "Identify cards from their rules / effect text",
        "reward": "15 per card",
        "repeatable": True,
        "difficulties": [("Easy", 10), ("Medium", 20), ("Hard", 30)],
    },
    {
        "id": 6,
        "name": "Hangman",
        "desc": "Classic hangman — guess card names letter by letter",
        "reward": "25 per card",
        "repeatable": True,
    },
    {
        "id": 7,
        "name": "Card Art Quiz",
        "desc": "Identify cards from a tiny crop of their art",
        "reward": "75-125 gold",
        "repeatable": True,
    },
    {
        "id": 8,
        "name": "Mana Cost Trivia",
        "desc": "Build the mana cost from card info",
        "reward": "50-150 gold",
        "repeatable": True,
        "difficulties": [("Easy", 10), ("Medium", 10), ("Hard", 10)],
    },
]

GAMES_BY_ID = {game["id"]: game for game in GAMES}


def _economy():
    import card_economy

    return card_economy


def games() -> list[dict]:
    """The 8 quiz games with live progress for the hub cards."""
    econ = _economy()
    try:
        progress = econ.get_trivia_progress()
    except Exception as exc:
        print(f"[trivia] progress read failed: {exc}")
        progress = {}
    rows = []
    for base in GAMES:
        game = dict(base)
        if game.get("categories"):
            game["categories"] = [
                {"id": cid, "label": label, "done": bool(progress.get(pid))}
                for cid, label, pid in RECALL_CATEGORIES
            ]
            game["completed"] = all(progress.get(pid) for _c, _l, pid in RECALL_CATEGORIES)
        rows.append(game)
    return rows


def game_title(game_type: int, category: str = "", difficulty: str = "") -> str:
    """Short screen title for one game."""
    gid = int(game_type or 0)
    if gid == 1:
        label = CATEGORY_LABELS.get(str(category).upper(), "Recall")
        return f"Recall - {label}"
    if gid == 2:
        return "Flavor Quiz - MC"
    if gid == 3:
        return "Flavor Quiz - Type"
    if gid == 4:
        return "Chain Game"
    if gid == 5:
        return "Card Text Quiz"
    if gid == 6:
        return "Hangman"
    if gid == 7:
        return "Card Art Quiz"
    if gid == 8:
        return f"Mana Cost - {str(difficulty or 'easy').title()}"
    return "Trivia"


def timer_spec(game_type: int, category: str = "", pool_size: int = 0):
    """Return (mode, seconds). Mode is 'global', 'per_card' or 'none'."""
    gid = int(game_type or 0)
    if gid == 1:
        seconds = 450 if str(category).upper() == "CHARM" else 900
        return "global", seconds
    if gid == 2:
        return "per_card", {10: 12, 20: 10, 30: 8}.get(int(pool_size or 20), 10)
    if gid == 3:
        return "per_card", {10: 60, 20: 50, 30: 40}.get(int(pool_size or 20), 50)
    if gid == 4:
        return "global", 180
    if gid == 5:
        return "per_card", {10: 30, 20: 25, 30: 20}.get(int(pool_size or 20), 25)
    if gid == 7 or gid == 8:
        return "global", 300
    return "none", 0


class ArtQuizSession:
    """Phone Card Art Quiz: 4 cards, shuffle-back on a wrong guess.

    Uses the same card data and reward formula as the desktop ``ArtQuizRound``
    but keeps the crop texturing in the UI, so no Pillow or temp files are
    needed on the phone.
    """

    def __init__(self):
        from game.trivia import art_quiz

        self._art = art_quiz
        self.card_data = art_quiz.load_card_data()
        self.flat_mapping = {}
        for number in self.card_data:
            try:
                path = os.path.join(FLATS_DIR, f"{int(number)}.jpg")
            except (TypeError, ValueError):
                continue
            if os.path.exists(path):
                self.flat_mapping[int(number)] = path
        available = art_quiz.get_available_card_numbers(
            self.flat_mapping, card_data=self.card_data)
        self.available = list(available)
        if not self.available:
            raise ValueError("No card art available for the art quiz.")
        self.target_count = min(art_quiz.ROUND_SIZE, len(self.available))
        self.round_cards = random.sample(self.available, self.target_count)
        random.shuffle(self.round_cards)
        self.pending_queue = list(self.round_cards)
        self.completed_cards = set()
        self.current_card = None
        self.current_flat_path = None
        self.guess_history = {}
        self.round_complete = False
        self._load_next_card()

    def _load_next_card(self):
        while self.pending_queue:
            number = self.pending_queue.pop(0)
            path = self.flat_mapping.get(number)
            if not path:
                continue
            self.current_card = int(number)
            self.current_flat_path = path
            return self.current_card, path
        self.current_card = None
        self.current_flat_path = None
        return None, None

    def submit_guess(self, guess_text: str):
        number = self.current_card
        if number is None:
            return False, "No active card."
        info = self.card_data.get(number, {})
        name = str(info.get("name") or "")
        if not name:
            return False, "Card not found in database."
        if number in self.completed_cards:
            return True, f"Already guessed: {name}"
        guess = str(guess_text or "").strip().lower()
        correct = guess == name.strip().lower()
        self.guess_history.setdefault(number, []).append(
            (str(guess_text or "").strip(), correct))
        if correct:
            self.completed_cards.add(number)
            self.round_complete = len(self.completed_cards) >= len(self.round_cards)
            return True, f"Correct! ({name})"
        self.pending_queue.append(number)
        return False, "Wrong. The card will come back around."

    def advance_to_next(self):
        if self.round_complete:
            return None, None
        return self._load_next_card()

    def get_current_name(self) -> str:
        return str(self.card_data.get(self.current_card, {}).get("name") or "")

    def get_current_type(self) -> str:
        return str(self.card_data.get(self.current_card, {}).get("card_type") or "")

    def get_progress(self):
        return len(self.completed_cards), len(self.round_cards)

    def get_guessed_count(self) -> int:
        return len(self.completed_cards)

    def get_total_count(self) -> int:
        return len(self.round_cards)

    def is_complete(self) -> bool:
        return self.round_complete


def start_game(game_type: int, category: str = "", pool_size: int = 0,
               difficulty: str = "easy"):
    """Create one game object for the given hub selection."""
    from game.trivia.game_types import (
        CardTextGame, ChainGame, FlavorMCGame, FlavorTypeGame, HangmanGame,
        RecallCardNamesGame,
    )
    from game.trivia.mana_cost_trivia import (
        ManaCostTriviaGame, load_cards_with_mana_costs,
    )
    from game.trivia.game_data import load_all_cards

    gid = int(game_type or 0)
    cat = str(category or "").strip().upper()
    pool = int(pool_size) if int(pool_size or 0) > 0 else None
    diff = str(difficulty or "easy").lower()

    if gid == 7:
        return ArtQuizSession()
    if gid == 8:
        game = ManaCostTriviaGame(cards=load_cards_with_mana_costs(),
                                  pool_size=int(pool_size or 10),
                                  difficulty=diff)
        if game.pool_size == 0:
            raise ValueError("No cards with mana cost data available.")
        game.start_round()
        return game

    cards = load_all_cards()
    if gid == 1:
        game = RecallCardNamesGame(cat or "HEROINE", cards=cards)
        return game
    if gid == 2:
        game = FlavorMCGame(cards=cards, pool_size=pool)
        game.start()
        return game
    if gid == 3:
        game = FlavorTypeGame(cards=cards, pool_size=pool)
        game.start()
        return game
    if gid == 4:
        game = ChainGame(cards=cards)
        if not game.start():
            raise ValueError("Could not build a chain of at least 4 cards.")
        return game
    if gid == 5:
        game = CardTextGame(cards=cards, pool_size=pool)
        game.start()
        return game
    if gid == 6:
        game = HangmanGame(cards=cards)
        game.start()
        return game
    raise ValueError("Unknown trivia game.")


def add_gold(amount: int) -> int:
    """Pay (or take) gold through the app's data layer."""
    return data.add_gold(int(amount))


def finish_game(game_type: int, game, category: str = "",
                remaining_seconds: float = 0.0) -> dict:
    """Pay a finished game and return the result sheet content."""
    econ = _economy()
    gid = int(game_type or 0)
    lines: list[str] = []
    reward = 0
    title = "Puzzle Complete!"

    if gid in (2, 3, 5):
        reward = int(game.get_reward())
        econ.add_currency(reward)
        title = "Session Complete!"
        lines.append(f"Reward: {reward} gold")
        if gid == 5:
            newly = econ.mark_trivia_completed("card_text_quiz")
            if newly:
                lines.append("Unlocked: Trivia Scholar card back!")
    elif gid == 1:
        reward = int(game.get_reward()) if hasattr(game, "get_reward") else 300
        progress_key = CATEGORY_TO_PROGRESS.get(str(category).upper())
        econ.add_currency(reward)
        lines.append(f"Category: {str(category).upper()}")
        lines.append(f"Reward: {reward} gold")
        if progress_key:
            econ.mark_trivia_completed(progress_key)
        progress = econ.get_trivia_progress()
        if all(progress.get(pid) for _cid, _label, pid in RECALL_CATEGORIES):
            unlocked = econ.get_unlocked_items()
            if "icon_trivia_master" not in unlocked:
                econ.unlock_item("icon_trivia_master")
                lines.append("Unlocked: Trivia Master icon!")
    elif gid == 4:
        reward = int(game.get_reward()) if hasattr(game, "get_reward") else 200
        econ.add_currency(reward)
        lines.append(f"Reward: {reward} gold")
    elif gid == 7:
        from game.trivia.art_quiz import calculate_total_reward

        base, bonus, total = calculate_total_reward(remaining_seconds)
        econ.add_currency(total)
        reward = int(total)
        correct = len(game.completed_cards)
        count = len(game.round_cards)
        accuracy = int(100 * correct / max(1, count))
        title = "Round Complete!" if game.is_complete() else "Time's Up!"
        lines += [
            f"You identified {correct} / {count} cards",
            f"Accuracy: {accuracy}%",
            f"Base reward: {base} gold",
            f"Time bonus: {bonus} gold",
            f"Total earned: {total} gold",
        ]
    elif gid == 8:
        results = game.get_results(remaining_seconds)
        total = int(results.get("total_reward") or 0)
        econ.add_currency(total)
        reward = total
        correct = int(results.get("total_correct") or 0)
        count = int(results.get("total_count") or 0)
        accuracy = int((results.get("accuracy") or 0) * 100)
        title = "Round Complete!" if game.is_complete() else "Time's Up!"
        lines += [
            f"You identified {correct} / {count} cards",
            f"Accuracy: {accuracy}%",
            f"Base reward: {results.get('base_reward', 0)} gold",
            f"Time bonus: {results.get('time_bonus', 0)} gold",
            f"Total earned: {total} gold",
        ]
    return {"title": title, "lines": lines, "gold": reward}


def partial_time_up(game_type: int, game) -> dict:
    """Partial reward for games 1 and 4 when the clock runs out."""
    gid = int(game_type or 0)
    reward = 0
    if gid == 1:
        total = getattr(game, "total", 1) or 1
        guessed = len(getattr(game, "guessed", ()) or ())
        full = game.get_reward() if hasattr(game, "get_reward") else 300
        reward = int(full * guessed / max(total, 1))
    elif gid == 4:
        links = len(getattr(game, "completed_links", ()) or ())
        total_links = len(getattr(game, "chain", ()) or ()) or 1
        full = game.get_reward() if hasattr(game, "get_reward") else 200
        reward = int(full * links / max(total_links, 1))
    if reward > 0:
        _economy().add_currency(reward)
    return {
        "title": "Time's Up!",
        "lines": ["Time ran out!", f"Partial reward: {reward} gold"],
        "gold": reward,
    }


def no_reward_time_up() -> dict:
    """Result for a per-card timer loss (games 2, 3, 5)."""
    return {
        "title": "Time's Up!",
        "lines": ["You ran out of time.", "No reward earned."],
        "gold": 0,
    }
