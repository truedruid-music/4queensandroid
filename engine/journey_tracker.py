"""Journey tracker — the per-match Journey + reward state machine.

Engine-only (no Kivy imports) so the headless AI sim and the tests can run it.

A *Journey* is one shared objective set both players race. It is visible from
match start as a countdown, unlocks on a seeded turn in 5-9, and the first
player to satisfy every objective claims it. The prize is chosen at the start of
the claimer's **next** turn (see ``ingame_context.goto_next_game_phase``), which
is also what guarantees the claimer is the active player when the reward
resolves -- every reward helper acts on ``ctx.get_active_player()``.

Timings are Python constants; content lives in ``journeys.json`` via
``journey_loader``.

Determinism: the tracker owns a private ``random.Random`` seeded as
``seed ^ RNG_SALT`` so Journey rolls cannot disturb the deck-shuffle stream. The
bot's reward pick deliberately does **not** use that RNG -- it is derived from
(journey id, completion turn, offer count) so it is identical on both clients
without relying on RNG call ordering.
"""

import random

from card import CardType, CurrentState

import journey_loader

# --- Tunable timings -------------------------------------------------------
UNLOCK_TURN_MIN = 5
UNLOCK_TURN_MAX = 9
REPEAT_GAP_TURNS = 3
REWARD_OPTIONS = 3

# Keeps Journey rolls off the global / shuffle RNG stream.
RNG_SALT = 0x4A4F5552

# Safety net: if a Journey never completes it would be re-armed forever, so cap
# how long one may stay up. 0 disables the cap.
MAX_JOURNEY_TURNS = 0

USER_KEY = "USER"
OP_KEY = "OP"


def player_key(player):
    """Stable per-seat key for a Player object.

    The engine is seat-absolute, so ``Player.name`` is "USER" or "OP" on both
    clients. Falling back to the seat identity keeps the tracker usable in tests
    that pass stub players.
    """
    name = getattr(player, "name", None)
    if isinstance(name, str) and name.strip():
        return name
    return USER_KEY


class JourneyTracker:
    """Per-match Journey state. One instance per ``GameContext``."""

    def __init__(self, seed=None):
        self.enabled = bool(journey_loader.journeys())
        self._rng = random.Random((int(seed) ^ RNG_SALT) if isinstance(seed, int) else None)
        self._seeded = isinstance(seed, int)
        self._started = False

        self.journey_id = None
        self.journey = None
        self.unlock_turn = None
        self.active = False
        self.completed_by = None
        self.completed_at_turn = None
        self.next_unlock_turn = None

        # {player_key: [count per objective]}
        self.progress = {}
        # {player_key: plays this turn} (drives TURN_PLAYS)
        self.turn_plays = {}
        # {player_key: set of card ids seen in the Used pile last sync}
        self._used_seen = {}
        # {player_key: [reward ids waiting to be offered]}
        self.pending = {}
        # {player_key: [reward ids this seat would be offered if it claimed]}
        # Rolled when the Journey is armed so the HUD can show the actual menu.
        self.preview = {}
        # reward ids already offered somewhere this match
        self._offered_this_match = set()
        self.history = []

    # ------------------------------------------------------------------
    #  Lifecycle
    # ------------------------------------------------------------------

    def reseed(self, seed):
        """Recreate the RNG from a match seed (call before the first roll)."""
        if self._started:
            return
        self._rng = random.Random((int(seed) ^ RNG_SALT) if isinstance(seed, int) else None)
        self._seeded = isinstance(seed, int)

    def reset(self, seed=None):
        """Start a fresh match (used by the sim and by tests)."""
        self.__init__(seed)

    def begin(self, ctx):
        """Draw the opening Journey and its unlock turn. Idempotent."""
        if self._started or not self.enabled:
            return
        self._started = True
        if not self._seeded:
            seed = getattr(ctx, "rng_seed", None)
            if isinstance(seed, int):
                self.reseed(seed)
        self._arm(ctx, announce=False)

    def _arm(self, ctx, announce=True):
        """Pick a Journey + unlock turn and reset all progress."""
        journeys = journey_loader.journeys()
        if not journeys:
            self.enabled = False
            return

        journey = journeys[self._rng.randrange(len(journeys))]
        unlock = self._rng.randint(UNLOCK_TURN_MIN, UNLOCK_TURN_MAX)

        self.journey = journey
        self.journey_id = journey["id"]
        self.unlock_turn = unlock
        self.active = False
        self.completed_by = None
        self.completed_at_turn = None
        self.next_unlock_turn = None
        self.progress = {USER_KEY: [0] * len(journey["objectives"]),
                         OP_KEY: [0] * len(journey["objectives"])}
        self.turn_plays = {USER_KEY: 0, OP_KEY: 0}
        self._used_seen = {}

        # Baseline the Used piles: cards already sitting there were not *sent*
        # while this Journey was live, so they must not count when it unlocks.
        self.sync_used_piles(ctx)

        # Roll each seat's prize menu now, so both players can see what a claim is
        # worth before the race is settled. draw_offers() re-checks eligibility
        # when a claim actually lands, in case the board changed in between.
        self.preview = {}
        reserved = set()
        for seat in (USER_KEY, OP_KEY):
            offers = self._roll_offers(self._player_for(ctx, seat), exclude=reserved)
            self.preview[seat] = offers
            reserved.update(offers)

        if announce:
            self._log(ctx, f"A new Journey appears: {journey['name']} — {journey['text']}")

    # ------------------------------------------------------------------
    #  Turn hook
    # ------------------------------------------------------------------

    def on_turn_start(self, ctx, turn):
        """Called once per turn flip, from ``GameContext.next_turn``."""
        if not self.enabled:
            return
        self.begin(ctx)
        if not self.enabled:
            return

        self.turn_plays = {USER_KEY: 0, OP_KEY: 0}
        self.sync_used_piles(ctx)

        if (
            self.completed_by is not None
            and self.next_unlock_turn is not None
            and turn >= self.next_unlock_turn
        ):
            self._arm(ctx, announce=True)
            return

        if not self.active and turn >= (self.unlock_turn or 0):
            self.active = True
            self._log(ctx, f"The Journey is live: {self.journey['text']}")

        if MAX_JOURNEY_TURNS and self.active and self.completed_by is None:
            if turn - (self.unlock_turn or 0) >= MAX_JOURNEY_TURNS:
                self._log(ctx, f"Nobody claimed {self.journey['name']}. The Journey passes.")
                self.completed_at_turn = turn
                self.next_unlock_turn = turn + REPEAT_GAP_TURNS
                self.active = False
                self.completed_by = ""

    # ------------------------------------------------------------------
    #  Progress hooks
    # ------------------------------------------------------------------

    def on_card_played(self, ctx, card, player):
        """Called after a successful play, for either seat."""
        if not self.enabled:
            return
        self.begin(ctx)
        key = player_key(player)
        if not self._tracks(key):
            return

        self.sync_used_piles(ctx)

        card_type = getattr(card, "card_type", None)
        type_name = getattr(card_type, "name", str(card_type))

        self.turn_plays[key] = self.turn_plays.get(key, 0) + 1

        for index, objective in enumerate(self.journey["objectives"]):
            kind = objective["kind"]
            if kind == "PLAY_TOTAL":
                self._bump(key, index, 1)
            elif kind == "PLAY_TYPE" and objective["card_type"] == type_name:
                self._bump(key, index, 1)
            elif kind == "TURN_PLAYS":
                # Monotonic: "5 cards in a single turn" stays achieved.
                target = min(self.turn_plays[key], objective["count"])
                if target > self.progress[key][index]:
                    self.progress[key][index] = target

        self._check_completion(ctx, key)

    def on_cards_drawn(self, ctx, player, count=1):
        """Called after ``count`` cards were drawn from a deck into a hand.

        A *draw* is the real thing -- a Draw effect, the turn draw, a bottom-deck
        draw -- not every card that reaches hand: Weave/Pluck/Gather/Illuminate
        put cards in hand without drawing, and must not feed ``DRAW_TOTAL``.

        Hooked at ``ingame_context.draw_card_for_player`` and at the raw
        ``deck.draw_x_cards`` sites in ``helpers`` / ``ai_effects_helpers``, so
        both seats and both control paths (human and bot) are covered.

        Deliberately does **not** call ``begin()``: initial hands and mulligans
        are drawn before the opening Journey is armed, and counting them (or
        arming early) would be wrong. ``_tracks`` already gates on unlock.
        """
        if not self.enabled or not self.journey:
            return
        count = int(count or 0)
        if count <= 0:
            return
        key = player_key(player)
        if not self._tracks(key):
            return

        for index, objective in enumerate(self.journey["objectives"]):
            if objective["kind"] == "DRAW_TOTAL":
                self._bump(key, index, count)

        self._check_completion(ctx, key)

    def sync_used_piles(self, ctx):
        """Count cards that have *entered* a Used pile since the last sync.

        Diffing the pile instead of hooking every ``current_state =
        CurrentState.USED`` write means no write site can be missed (there are
        writers in ``ingame_deck``, ``helpers``, the effect handlers and
        ``deck_power_effects``). A card that is recovered and later sent to Used
        again is counted again, which matches "any transition, any source".

        The baseline is refreshed even while a seat is not tracked, so only
        cards *sent* during a live Journey count: the pile at unlock (however
        full it already is) never shows up as progress. Call sites that move
        cards to Used themselves sync straight after the move so the tally
        moves on the same play; ``helpers.shuffle_in_used_pile`` syncs first so
        a card recycled in the same breath is still counted.
        """
        if not self.enabled:
            return
        for player in (getattr(ctx, "current_player", None), getattr(ctx, "opposing_player", None)):
            if player is None:
                continue
            key = player_key(player)

            try:
                used = player.deck.get_cards_in_state(CurrentState.USED)
            except Exception:
                continue

            current = {
                getattr(card, "card_ingame_identifier", id(card)) for card in used
            }
            seen = self._used_seen.get(key, set())
            fresh = current - seen
            self._used_seen[key] = current
            if not fresh or not self._tracks(key):
                continue

            # Only cards still in the pile are counted; map ids back to types.
            by_id = {getattr(c, "card_ingame_identifier", id(c)): c for c in used}
            for card_id in fresh:
                card = by_id.get(card_id)
                if card is None:
                    continue
                type_name = getattr(getattr(card, "card_type", None), "name",
                                    str(getattr(card, "card_type", "")))
                for index, objective in enumerate(self.journey["objectives"]):
                    kind = objective["kind"]
                    if kind == "USED_TOTAL":
                        self._bump(key, index, 1)
                    elif kind == "USED_TYPE" and objective["card_type"] == type_name:
                        self._bump(key, index, 1)

            self._check_completion(ctx, key)

    # ------------------------------------------------------------------
    #  Completion + rewards
    # ------------------------------------------------------------------

    def _tracks(self, key):
        """Whether progress should still accrue for `key`."""
        if not self.active:
            return False
        if self.completed_by is not None:
            return False
        return key in self.progress

    def _bump(self, key, index, amount):
        counts = self.progress[key]
        counts[index] = min(counts[index] + amount, self.journey["objectives"][index]["count"])

    def is_complete(self, key):
        if not self.journey or key not in self.progress:
            return False
        for index, objective in enumerate(self.journey["objectives"]):
            if self.progress[key][index] < objective["count"]:
                return False
        return True

    def _check_completion(self, ctx, key):
        if self.completed_by is not None or not self.active:
            return
        if not self.is_complete(key):
            return

        self.completed_by = key
        self.completed_at_turn = getattr(ctx, "CurrentTurn", 0)
        self.next_unlock_turn = self.completed_at_turn + REPEAT_GAP_TURNS
        self.active = False
        self.pending[key] = self.draw_offers(ctx, key)
        self.history.append({
            "journey_id": self.journey_id,
            "winner": key,
            "turn": self.completed_at_turn,
            "reward_id": None,
        })
        self._log(ctx, f"{key} claimed {self.journey['name']}!")

    def draw_offers(self, ctx, key):
        """The prize menu for `key`: the preview rolled at arm time, refreshed.

        Weighted, kind-distinct, eligibility-filtered, and preferring rewards not
        already offered to anyone this match. Falls back progressively so the
        menu is always the requested size whenever the pool allows it.

        The menu was already rolled by ``_arm`` (that is what ``preview_offers``
        shows on the HUD); only entries that stopped being useful -- a weave for
        a type no longer in the deck, a Used-pile reward with an empty pile --
        are replaced here.
        """
        player = self._player_for(ctx, key)
        offers = []
        for reward_id in self.preview.pop(key, None) or []:
            reward = journey_loader.reward_by_id(reward_id)
            if reward is not None and self._is_eligible(player, reward):
                offers.append(reward_id)

        if len(offers) < REWARD_OPTIONS:
            offers.extend(self._roll_offers(
                player,
                count=REWARD_OPTIONS - len(offers),
                exclude=set(offers),
            ))

        self._offered_this_match.update(offers)
        return offers

    def preview_offers(self, key):
        """Reward ids `key` would be offered if they claimed the Journey now.

        Empty once the Journey is claimed (the menu moved to ``pending``).
        """
        return list(self.preview.get(key) or [])

    def _roll_offers(self, player, count=None, exclude=()):
        """Roll up to `count` reward ids for `player`, without marking them used.

        ``exclude`` holds ids that must not appear at all (a menu already shown,
        or the other seat's preview); the match-wide "already offered" rule is
        the softer, progressively relaxed one.
        """
        count = REWARD_OPTIONS if count is None else max(0, int(count))
        exclude = set(exclude or ())
        pool = journey_loader.rewards()
        if not pool or not count:
            return []

        def pick(relax_offer_history, relax_kinds):
            chosen = []
            kinds = set()
            candidates = [r for r in pool if self._is_eligible(player, r)]
            while len(chosen) < count and candidates:
                usable = []
                for reward in candidates:
                    if reward["id"] in chosen or reward["id"] in exclude:
                        continue
                    if not relax_offer_history and reward["id"] in self._offered_this_match:
                        continue
                    kind = reward["effect"]["kind"]
                    if not relax_kinds and kind in kinds:
                        continue
                    usable.append(reward)
                if not usable:
                    break
                weights = [journey_loader.weight_of(r) for r in usable]
                reward = self._rng.choices(usable, weights=weights, k=1)[0]
                chosen.append(reward["id"])
                kinds.add(reward["effect"]["kind"])
            return chosen

        offers = pick(relax_offer_history=False, relax_kinds=False)
        if len(offers) < count:
            offers = pick(relax_offer_history=True, relax_kinds=False)
        if len(offers) < count:
            offers = pick(relax_offer_history=True, relax_kinds=True)
        return offers

    def _is_eligible(self, player, reward):
        """A reward that could do nothing for `player` is never offered."""
        requirement = journey_loader.requirement_of(reward)
        if not requirement:
            return True
        if player is None:
            return True

        deck = getattr(player, "deck", None)
        if deck is None:
            return True

        card_type_name = requirement.get("card_type")
        if card_type_name:
            card_type = getattr(CardType, card_type_name, None)
            if card_type is None:
                return True
            try:
                return bool(deck.get_all_card_type_from_state(card_type, card_state=CurrentState.DECK))
            except Exception:
                return True

        if requirement.get("needs_used"):
            try:
                return bool(deck.get_cards_in_state(CurrentState.USED))
            except Exception:
                return True

        min_deck = requirement.get("min_deck")
        if min_deck:
            try:
                return len(deck.get_cards_in_state(CurrentState.DECK)) >= int(min_deck)
            except Exception:
                return True

        return True

    def _player_for(self, ctx, key):
        current = getattr(ctx, "current_player", None)
        opposing = getattr(ctx, "opposing_player", None)
        if current is not None and player_key(current) == key:
            return current
        if opposing is not None and player_key(opposing) == key:
            return opposing
        return current

    def has_pending_reward(self, key):
        return bool(self.pending.get(key))

    def take_pending_reward(self, ctx, key):
        """Return and clear the queued offers for `key`."""
        offers = self.pending.pop(key, [])
        if not offers:
            return []
        return list(offers)

    def bot_reward_choice(self, key, offers):
        """Deterministic bot pick — no RNG, so both clients agree."""
        if not offers:
            return None
        seed = 0
        for char in str(self.journey_id):
            seed += ord(char)
        seed += int(self.completed_at_turn or 0)
        seed += len(offers)
        return offers[seed % len(offers)]

    def record_reward(self, ctx, key, reward_id):
        """Log the taken reward into history."""
        if self.history and self.history[-1].get("winner") == key:
            self.history[-1]["reward_id"] = reward_id
        else:
            self.history.append({
                "journey_id": self.journey_id,
                "winner": key,
                "turn": self.completed_at_turn,
                "reward_id": reward_id,
            })
        label = journey_loader.text_of_reward(reward_id) or reward_id
        self._log(ctx, f"{key} took the Journey reward: {label}")

    # ------------------------------------------------------------------
    #  Read-side helpers (UI + sim)
    # ------------------------------------------------------------------

    def objective_status(self, key):
        """[(objective dict, current, needed)] for `key`."""
        if not self.journey:
            return []
        counts = self.progress.get(key, [])
        rows = []
        for index, objective in enumerate(self.journey["objectives"]):
            current = counts[index] if index < len(counts) else 0
            rows.append((objective, current, objective["count"]))
        return rows

    def lead(self):
        """Key of the player furthest through the Journey, or None on a tie."""
        if not self.journey:
            return None
        scores = {
            key: sum(self.progress.get(key, []))
            for key in (USER_KEY, OP_KEY)
        }
        best = max(scores.values()) if scores else 0
        if best <= 0:
            return None
        leaders = [key for key, score in scores.items() if score == best]
        return leaders[0] if len(leaders) == 1 else None

    def turns_until_unlock(self, turn):
        if self.unlock_turn is None:
            return None
        return max(0, self.unlock_turn - int(turn or 0))

    def turns_until_next(self, turn):
        if self.next_unlock_turn is None:
            return None
        return max(0, self.next_unlock_turn - int(turn or 0))

    def summary(self):
        return {
            "journey_id": self.journey_id,
            "name": self.journey["name"] if self.journey else "",
            "active": self.active,
            "completed_by": self.completed_by,
            "history": list(self.history),
        }

    # ------------------------------------------------------------------
    #  Snapshot (multiplayer)
    # ------------------------------------------------------------------

    def to_state(self):
        return {
            "journey_id": self.journey_id,
            "unlock_turn": self.unlock_turn,
            "active": bool(self.active),
            "completed_by": self.completed_by,
            "completed_at_turn": self.completed_at_turn,
            "next_unlock_turn": self.next_unlock_turn,
            "progress": {key: list(counts) for key, counts in self.progress.items()},
            "turn_plays": dict(self.turn_plays),
            "pending": {key: list(offers) for key, offers in self.pending.items()},
            "preview": {key: list(offers) for key, offers in self.preview.items()},
            "offered": sorted(self._offered_this_match),
            "history": list(self.history),
        }

    def apply_state(self, state):
        """Adopt a peer's Journey state (both clients run the same engine)."""
        if not isinstance(state, dict):
            return
        self._started = True
        journey_id = state.get("journey_id")
        journey = journey_loader.journey_by_id(journey_id)
        if journey is None:
            return
        self.journey = journey
        self.journey_id = journey_id
        self.unlock_turn = state.get("unlock_turn")
        self.active = bool(state.get("active"))
        self.completed_by = state.get("completed_by")
        self.completed_at_turn = state.get("completed_at_turn")
        self.next_unlock_turn = state.get("next_unlock_turn")
        self.progress = {
            key: [int(v) for v in counts]
            for key, counts in (state.get("progress") or {}).items()
        }
        self.turn_plays = {
            key: int(v) for key, v in (state.get("turn_plays") or {}).items()
        }
        self.pending = {
            key: list(offers) for key, offers in (state.get("pending") or {}).items()
        }
        self.preview = {
            key: list(offers) for key, offers in (state.get("preview") or {}).items()
        }
        self._offered_this_match = set(state.get("offered") or [])
        self.history = list(state.get("history") or [])

    # ------------------------------------------------------------------
    #  Internals
    # ------------------------------------------------------------------

    def _log(self, ctx, message):
        logger = getattr(ctx, "log_game_event", None)
        if not callable(logger):
            return
        try:
            logger(message, phase="JOURNEY")
        except TypeError:
            logger(message)
        except Exception:
            pass
