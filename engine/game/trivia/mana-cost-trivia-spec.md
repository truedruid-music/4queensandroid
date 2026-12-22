# Mana Cost Trivia — Game 8 Spec

## Overview

A new trivia game type where the player is shown card information and must assemble the correct mana cost using a clickable color palette. Wrong guesses reshuffle the card to the back of the queue for retry. The game is replayable with difficulty tiers that control what hint information is shown and the base reward.

---

## Game Identity

| Field | Value |
|---|---|
| **Game ID** | `8` |
| **Internal class name** | `ManaCostTriviaGame` |
| **Hub display name** | "Mana Cost Trivia" |
| **Hub description** | "Build the mana cost from card info" |
| **Replayable** | Yes — per-session, no one-time completion |
| **Difficulty tiers** | Easy / Medium / Hard (each = 10 cards per round) |

---

## Card Pool

- **Source**: `card_db.xml` — parsed via `load_all_cards()` from `game/trivia/game_data.py`
- **Eligibility**: Cards with **total mana cost > 0** (sum of white + black + pink + green + blue + girl costs)
- **Excluded**: Cards with total mana cost = 0 (30 cards excluded, ~105 eligible)
- **Sampling**: Random subset of 10 per round (shuffled at round start)

### Mana Cost Data Access

The existing `load_all_cards()` in `game_data.py` does **not** include mana cost fields. The game needs custom card data loading that includes the per-color costs.

**XML fields per card:**
```xml
<white_cost>2</white_cost>
<black_cost>0</black_cost>
<pink_cost>3</pink_cost>
<green_cost>0</green_cost>
<blue_cost>1</blue_cost>
<girl_cost>0</girl_cost>
```

**Target card dict format (extended):**
```python
{
    "card_number": 1,
    "name": "Serena, Guiding Star",
    "card_type": "HEROINE",
    "text": "...",
    "flavor_text": "...",
    "rarity": "C",
    "mana_cost": {        # NEW
        "WHITE": 2,
        "BLACK": 0,
        "PINK": 3,
        "GREEN": 0,
        "BLUE": 1,
        "GIRL": 0,
    },
    "total_cost": 6,      # NEW — sum of all 6 (0 if all 0)
}
```

**Recommendation**: Create `load_cards_with_mana_costs()` in `game_data.py`. Do not modify `load_all_cards()` — it would break existing callers with extra keys they don't expect.

---

## Difficulty Tiers

All tiers use **10 cards per round**. What changes is the clue information displayed:

| Tier | Label | Pool size | Hint shown to player | Base reward |
|---|---|---|---|---|
| **Easy** | Easy | 10 | Card **name** + full **rules text** | 50 |
| **Medium** | Medium | 10 | Card **type** (e.g. "HEROINE") + **flavor text** | 75 |
| **Hard** | Hard | 10 | Card **name only** (no additional text hint) | 100 |

### Critical: Difficulty Plumbing (Hub → Screen)

The hub-to-screen pipeline does NOT currently support passing a difficulty string. Changes required:

1. **Add `difficulty` property to `TriviaPuzzleScreen`:**
   ```python
   difficulty = StringProperty("easy")    # "easy", "medium", "hard"
   ```

2. **Update `_make_start_game` in hub to accept and pass difficulty:**
   ```python
   def _make_start_game(self, game_id, category=None, pool_size=0, difficulty=""):
       def start(instance):
           puzzle = self.manager.get_screen("trivia_puzzle")
           puzzle.game_type_id = game_id
           puzzle.category = category or ""
           puzzle.pool_size = pool_size
           puzzle.difficulty = difficulty or "easy"
           self.manager.current = "trivia_puzzle"
       return start
   ```

3. **Update the difficulty button binding in the hub loop** to pass `diff_label`:
   ```python
   for diff_label, diff_size in gdef["difficulties"]:
       diff_btn = Button(text=diff_label, ...)
       diff_btn.bind(on_release=self._make_start_game(
           gid, pool_size=diff_size, difficulty=diff_label.lower()
       ))
       diff_row.add_widget(diff_btn)
   ```

### Hub Entry

Add to `GAME_DEFS` in `trivia_hub_screen.py`:
```python
{
    "id": 8,
    "name": "Mana Cost Trivia",
    "desc": "Build the mana cost from card info",
    "reward": "50–150 per round",
    "repeatable": True,
    "difficulties": [("Easy", 10), ("Medium", 10), ("Hard", 10)],
}
```

Note: All three tiers use `10` as the pool size parameter. The difficulty distinction is purely about what hint text is shown and the base reward — this differs from games 2/3/5 where pool size itself varies.

---

## UI Layout

### Screen: TriviaPuzzleScreen (extended for Game 8)

The answer area gets a custom `_build_mana_palette()` method instead of the generic text input or MC buttons.

#### Answer Area Override

The palette is more compact than the art quiz image. Override answer area:
```python
# In _setup_game, gid == 8 branch:
aa = TRIVIA_PUZZLE_LAYOUT["mana_palette"]["answer_area"]
self._answer_area.size_hint = aa["size_hint"]     # (0.9, 0.40)
self._answer_area.pos_hint = aa["pos_hint"]        # {'center_x': 0.5, 'top': 0.65}
```

#### Mana Palette Layout

2 rows of 3 mana color slots, arranged as:

```
 ┌─────────────────────────────────────────────────────────────┐
 │  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐ │
 │  │  [W]     │  │  [B]     │  │  [P]     │  │  [G]     │  │  [U]     │  │  [H]     │ │
 │  │  Count:2 │  │  Count:0 │  │  Count:3 │  │  Count:0 │  │  Count:1 │  │  Count:0 │ │
 │  │ [-] [+] │  │ [-] [+] │  │ [-] [+] │  │ [-] [+] │  │ [-] [+] │  │ [-] [+] │ │
 │  └──────────┘  └──────────┘  └──────────┘  └──────────┘  └──────────┘  └──────────┘ │
 │                                   [TOTAL: 6]                                        │
 │                                   [  OK  ]                                          │
 └─────────────────────────────────────────────────────────────┘
```

Each mana color slot is a vertical `BoxLayout` containing:
- **Icon Image**: 60×60 PNG from `card_art/flats/pngs/` (all confirmed 60×60)
- **Counter label**: `f"Count: {n}"` — font_size 18sp
- **[-] / [+] buttons**: Two small buttons side by side, each ~40×30px

| Position | Color | Icon File |
|---|---|---|
| 1 | White | `WhiteMana.png` |
| 2 | Black | `BlackMana.png` |
| 3 | Pink | `PinkMana.png` |
| 4 | Green | `GreenMana.png` |
| 5 | Blue | `BlueMana.png` |
| 6 | Girl | `HeroineMana.png` |

**Total display** — Label above the OK button showing `f"Total: {sum}"`
**OK button** — Submits the current counter values to `check_guess()`

The palette replaces the answer area for game 8. No text input is needed (unlike games 1/3/4/5).

#### Layout Config (trivia_puzzle_screen_layout.py)

Add a `mana_palette` section:

```python
'mana_palette': {
    'answer_area': {
        'pos_hint': {'center_x': 0.5, 'top': 0.65},
        'size_hint': (0.9, 0.40),
    },
    'slot': {
        'icon_size': (60, 60),
        'counter_font_name': 'fonts/Neuton-Bold.ttf',
        'counter_font_size': '18sp',
        'counter_color': (0.95, 0.90, 0.65, 1.0),
        'btn_size': (40, 30),
        'minus_bg': (0.6, 0.2, 0.2, 0.85),
        'plus_bg': (0.2, 0.6, 0.2, 0.85),
        'btn_color': (1, 1, 1, 1),
    },
    'total_display': {
        'font_name': 'fonts/Neuton-Bold.ttf',
        'font_size': '28sp',
        'color': (0.95, 0.90, 0.55, 1.0),
        'size_hint': (0.5, 0.10),
        'pos_hint': {'center_x': 0.5, 'center_y': 0.25},
    },
    'ok_button': {
        'font_name': 'fonts/Neuton-Bold.ttf',
        'font_size': '26sp',
        'bg_color': (0.25, 0.55, 0.30, 1.0),
        'text_color': (1, 1, 1, 1),
        'size_hint': (0.3, 0.12),
        'pos_hint': {'center_x': 0.5, 'center_y': 0.08},
    },
    'timer': {
        'font_name': 'fonts/Neuton-Bold.ttf',
        'font_size': '36sp',
        'color': (0.25, 0.18, 0.35, 0.80),
        'size_hint': (0.4, 0.06),
        'pos_hint': {'center_x': 0.5, 'top': 0.78},
    },
}
```

#### Question & Hint Areas

- **Question label** (top): Shows `"Mana Cost Trivia — Easy (3/10)"` with progress counter
- **Hint label** (middle-left): Shows the card information per difficulty tier:
  - Easy: `"Serena, Guiding Star — When this card is played..."`
  - Medium: `"HEROINE — A guiding light in the darkness..." (type + flavor text)`
  - Hard: `""` (no hint — card name only, which is already visible in the question label progress)
- When the timer is in the **last 5 seconds**, the hint label switches to showing the card type as a last-resort hint (e.g., `"HINT — Card Type: HEROINE"`), matching the art quiz behavior.

#### Checklist Area

Not used for Game 8. Set size_hint to (0, 0) or clear widgets.

#### Timer

- **Type**: Global round timer (same pattern as Art Quiz, Game 7)
- **Duration**: `TIMER_SECONDS = 300` (5 minutes) — import from `art_quiz.py`
- **Label**: A separate `_mana_timer_label` positioned above the palette (see layout config above)
- **Ticks**: 1-second interval via `Clock.schedule_interval(self._mana_timer_tick, 1.0)`
- **On expiry**: Call `_mana_timer_expire()` which:
  1. Stops the timer
  2. Calculates reward (only correctly guessed cards, no time bonus since remaining=0)
  3. Shows popup with partial results
  4. Returns to hub on dismiss
- **Last 5 seconds**: Show card type hint in hint label (like art quiz)

#### Wrong Answer Behavior

When the player submits a wrong cost via the OK button:
1. The wrong card is **appended to the back** of the pending queue (shuffle-back)
2. The palette counters reset to all 0
3. The timer continues running
4. The next card in the queue is shown (`advance_to_next()`)

This means the round can theoretically continue indefinitely until either:
- All cards are correctly guessed, OR
- The 5-minute timer expires

---

## Game Logic: `ManaCostTriviaGame` class

### New file: `game/trivia/mana_cost_trivia.py`

Separate file is cleaner — the logic is more complex than the simple game types in `game_types.py`.

### Class Design

```python
class ManaCostTriviaGame:
    """Mana Cost Trivia — 10 cards, reassemble mana cost from palette.

    Replayable, per-session. Difficulty controls hint content.
    Wrong guesses shuffle card to back (like art quiz).
    """

    MANA_COLORS = ["WHITE", "BLACK", "PINK", "GREEN", "BLUE", "GIRL"]
    BASE_REWARDS = {"easy": 50, "medium": 75, "hard": 100}
    MAX_TIME_BONUS = 50

    def __init__(self, cards=None, pool_size=10, difficulty="easy"):
        # Load cards with mana costs via load_cards_with_mana_costs()
        # Filter to cards with total_cost > 0
        # Randomly sample pool_size cards
        # Set up pending_queue = list of card dicts
        # completed_cards = [] (cards correctly guessed)
        # current_card = None (initially)
        # Store self.difficulty for hint logic

    def start_round(self):
        # Pick 10 random eligible cards
        # Shuffle pending_queue
        # Pop first card -> self.current_card
        # Return current_card info dict

    def check_guess(self, submitted_costs):
        """Compare submitted_costs dict to current card's actual costs.
        submitted_costs: {"WHITE": 2, "BLACK": 0, ...}

        Returns: (is_correct, message)
        """
        # If submitted_costs matches self.current_card["mana_cost"] exactly:
        #   Remove current_card from pending_queue
        #   Append to completed_cards
        #   Pop next card from pending_queue -> self.current_card
        #   Return (True, "Correct!")
        # If wrong:
        #   Append current_card to BACK of pending_queue (shuffle-back)
        #   Pop next card from pending_queue -> self.current_card
        #   Reset palette counters (screen handles this via return signal)
        #   Return (False, "Wrong mana cost. Try another card.")

    def get_question_text(self):
        # Returns f"Mana Cost Trivia — {self.difficulty.title()} ({len(self.completed_cards)}/{self.total_count})"

    def get_hint_text(self):
        # Returns card info based on difficulty:
        #   "easy":   f"{card['name']}: {card['text']}"
        #   "medium": f"{card['card_type']}: {card['flavor_text']}"
        #   "hard":   ""  (no hint; name is deducible from question label)

    def get_current_card_name(self):
        # The card name for display

    def get_current_card_type(self):
        # The card type for display (used in last-5-seconds hint)

    def get_guessed_count(self):
        return len(self.completed_cards)

    def get_total_count(self):
        return self.total_count   # Always 10

    def is_round_complete(self):
        return len(self.completed_cards) >= self.total_count

    def get_results(self, remaining_seconds):
        # Returns dict: {
        #     "total_correct": len(self.completed_cards),
        #     "total_count": self.total_count,
        #     "accuracy": len(self.completed_cards) / self.total_count,
        #     "base_reward": self.BASE_REWARDS[self.difficulty],
        #     "time_bonus": int((remaining_seconds / 300) * 50), capped at 50,
        #     "total_reward": base_reward + time_bonus,
        # }

    def advance_to_next(self):
        # Pop from pending_queue, set as self.current_card
        # Returns (card_info_dict) or None if queue empty
```

### Palette Input Structure

The screen's `_on_mana_cost_submit()` handler collects the current counter values into a dict:

```python
{
    "WHITE": 0,
    "BLACK": 1,
    "PINK": 3,
    "GREEN": 0,
    "BLUE": 0,
    "GIRL": 0
}
```

And passes it to `check_guess()`.

---

## Reward Structure (scaled by difficulty)

| Tier | Base Reward | Max Time Bonus | Max Total |
|---|---|---|---|
| **Easy** | 50 | 50 | 100 |
| **Medium** | 75 | 50 | 125 |
| **Hard** | 100 | 50 | 150 |

**Time bonus formula:** `int((remaining_seconds / 300) * 50)`, capped at 50

Reward is delivered once at round end (completion or timer expiry).

On **completion**, popup shows:
```
You identified X / 10 cards
Accuracy: N%
Base reward: 75        (varies by difficulty)
Time bonus: 45
Total earned: 120 coins
```

On **timer expiry**, popup shows partial results (time_bonus = 0):
```
Time's up!
You identified X / 10 cards
Base reward: 75
Time bonus: 0
Total earned: 75 coins
```

---

## Timer Implementation

- **Duration**: 300 seconds (5 minutes) — reuse `TIMER_SECONDS` from `art_quiz.py`
- **Display**: Separate `_mana_timer_label` in the answer area (above the palette)
- **State**: `_mana_timer_remaining` (int), `_mana_timer_event` (Clock event)
- **Ticks**: 1-second interval via `Clock.schedule_interval(self._mana_timer_tick, 1.0)`
- **Tick handler**:
  - Decrement `_mana_timer_remaining`
  - Update timer label (`m:ss` format)
  - Color changes: normal → warning (≤30s) → critical (≤10s)
  - Last 5 seconds: show card type hint in hint label
  - On 0: stop timer, call round-end handler
- **On expiry**: Calculate reward with `remaining=0`, show popup via `_show_popup()`
- **On leave cleanup**: Stop `_mana_timer_event`, clear palette widgets

---

## Files to Create

1. **`game/trivia/mana_cost_trivia.py`** — New game class `ManaCostTriviaGame` + `load_cards_with_mana_costs()` helper
2. **Card data helper** — Either in `game/trivia/game_data.py` or in the new mana_cost_trivia.py file

## Files to Modify

1. **`game/ui/screens/trivia_puzzle_screen.py`**
   - Add `difficulty = StringProperty("easy")` to `TriviaPuzzleScreen`
   - Import `ManaCostTriviaGame`, `TIMER_SECONDS`
   - Add `gid == 8` branch in `_setup_game()`
   - Add `_build_mana_palette()` method (2 rows of 3 color slots, total display, OK button)
   - Add `_on_mana_cost_submit()` handler
   - Add `gid == 8` handling in `_build_answer_ui()` (new branch)
   - Add `gid == 8` handling in `_refresh_ui()` (update card info, timer, total display)
   - Add timer management: `_mana_timer_tick()`, `_mana_timer_expire()`, `_stop_mana_timer()`
   - Add `_mana_round_end()` handler with reward calculation
   - Add `gid == 8` in `on_leave()` cleanup (stop mana timer, clear palette widgets)

2. **`game/ui/screens/trivia_hub_screen.py`**
   - Add Game 8 entry to `GAME_DEFS` with difficulty tiers
   - Update `_make_start_game` to accept and pass `difficulty` parameter
   - Update difficulty button loop to pass `difficulty=diff_label.lower()` for game 8

3. **`game/ui/layouts/trivia_puzzle_screen_layout.py`**
   - Add `mana_palette` section with:
     - `answer_area`: size_hint (0.9, 0.40), pos_hint {center_x: 0.5, top: 0.65}
     - `slot`: icon_size, counter font/style, +/- button sizes and colors
     - `total_display`: font, size, position
     - `ok_button`: font, bg_color, size, position
     - `timer`: font, size, position (above palette)

---

## Edge Cases & Considerations

1. **No eligible cards**: If fewer than 10 cards have non-zero cost (~105 eligible, so very unlikely), show error popup and return to hub
2. **All cards guessed before timer expiry**: Instant win — stop timer, show popup with full reward
3. **Timer expires mid-guess**: Round ends immediately — reward for correctly guessed cards only, no time bonus
4. **Counter maximum**: Cap each color counter at 10 (max observed total cost is 9, so 10 per color is safe)
5. **Girl cost** is a separate colored counter — legit cost component, included as the 6th color
6. **Zero-cost cards are excluded** — the round-start validator filters these out via `total_cost > 0`
7. **`on_leave` cleanup**: Must stop `_mana_timer_event`, reset `_mana_timer_remaining`, clear palette widget references
8. **All-zeros submission**: A submission of all zero counters is a valid wrong guess — the card's cost is non-zero (by eligibility), so all-zeros is always incorrect. Triggers shuffle-back as normal.
9. **Empty palette on load**: All six color counters start at 0 when a new card is shown (including the first card)
10. **Last 5 seconds hint**: When `_mana_timer_remaining <= 5`, switch hint label to show `"HINT — Card Type: {type}"` for a last-resort clue (matches art quiz behavior)
11. **Difficulty persistence**: The `difficulty` property resets each time the screen enters (`on_pre_enter` calls `_setup_game`). The hub always sets it via `puzzle.difficulty` before switching screens.
