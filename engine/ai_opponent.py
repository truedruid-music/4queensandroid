"""
AI Opponent Module for Kivy Card Game

Cleaned version:
- All AI logic implemented as methods on AIOpponent.
- Removed duplicate module-level fallback functions.
- Clearer structure and defensive parsing of card_db.xml.
- Deterministic behavior support via optional random seed.
"""

from debug_log import debug
import xml.etree.ElementTree as ET
from typing import List, Dict, Tuple, Optional, Set
from dataclasses import dataclass
import random


# ----------------------------------------------------------------------
# Charm Effects Knowledge Base
# ----------------------------------------------------------------------
# Maps card_number to charm effect information for AI decision making.
#
# Format:
#   Mana-producing charms: {"mana": [list of colors], "amount": int}
#   Non-mana charms: {"effect": effect_type_string}
#
CHARM_EFFECTS: Dict[int, Dict] = {
    # Mana-producing charms (6 of 15)
    121: {"mana": ["ANY"], "amount": 1},           # Gilded Thyme Leaf - ANY color
    122: {"mana": ["ANY"], "amount": 1},           # Sproutstone Bud - ANY color
    127: {"mana": ["PINK", "GREEN", "WHITE"], "amount": 1},  # Brilliant Moonpetal Bud
    128: {"mana": ["WHITE"], "amount": 1},         # Heartstring Keepsake
    130: {"mana": ["WHITE", "PINK", "BLUE"], "amount": 1},   # Ribbon of Echoes
    132: {"mana": ["BLUE", "BLACK", "WHITE"], "amount": 1},  # Crystal Dew Bunch
    
    # Non-mana charms (9 of 15)
    123: {"effect": "return_used_item"},     # Verdant Knot Relic
    124: {"effect": "dream"},                # Mosswhisper Token
    125: {"effect": "peak"},                 # Rootbound Sprig
    126: {"effect": "tuck_opponent_top"},    # Glowing Cloverbud Branch
    129: {"effect": "tuck_used_event"},      # Roselight Trinket
    131: {"effect": "illuminate"},           # Blushpetal Relic
    133: {"effect": "draw"},                 # Sack of Tideglass
    134: {"effect": "pay_blue_weave"},       # Frostwhorl Shard
    135: {"effect": "shuffle"},              # Echoquartz Bloom
}

# All mana-producing charm IDs
MANA_CHARM_IDS: Set[int] = {121, 122, 127, 128, 130, 132}

# Non-mana charm effect types that provide card advantage
CARD_ADVANTAGE_EFFECTS = {"dream", "peak", "illuminate", "draw"}


@dataclass
class CardMetrics:
    """Card value metrics extracted from logic field."""
    card_id: int
    name: str
    production: int  # p value
    disruption: int  # d value
    card_type: str
    total_value: int = 0  # p + d combined score

    def __post_init__(self):
        self.total_value = self.production + self.disruption


class CardEvaluator:
    """Evaluates cards based on production/disruption values from card_db.xml."""

    def __init__(self, card_db_path: str):
        self.card_db_path = card_db_path
        self.card_metrics: Dict[int, CardMetrics] = {}
        self._load_card_metrics()

    def _load_card_metrics(self) -> None:
        """Load p/d values from card_db.xml logic fields."""
        import game_assets
        try:
            # Try archive bytes first (packaged mode), then filesystem path (dev mode)
            try:
                data = game_assets.card_db_bytes()
                root = ET.fromstring(data)
            except (FileNotFoundError, IOError, Exception):
                tree = ET.parse(self.card_db_path)
                root = tree.getroot()

            for card in root.findall('card'):
                card_id_elem = card.find('card_number')
                name_elem = card.find('name')
                logic_elem = card.find('logic')
                card_type_elem = card.find('card_type')

                if card_id_elem is None or logic_elem is None:
                    continue

                try:
                    card_id = int(card_id_elem.text)
                    name = name_elem.text if name_elem is not None else f"Card {card_id}"
                    card_type = card_type_elem.text if card_type_elem is not None else "UNKNOWN"

                    logic_text = logic_elem.text or ""
                    p_val, d_val = self._parse_logic_values(logic_text)

                    self.card_metrics[card_id] = CardMetrics(
                        card_id=card_id,
                        name=name,
                        production=p_val,
                        disruption=d_val,
                        card_type=card_type
                    )

                except (ValueError, AttributeError) as e:
                    debug(f"[DEBUG] Error parsing card entry: {e}")
                    continue

            debug(f"[AI] Loaded metrics for {len(self.card_metrics)} cards")

        except Exception as e:
            print(f"[ERROR] Failed to load card metrics: {e}")

    @staticmethod
    def _parse_logic_values(logic_text: str) -> Tuple[int, int]:
        """Extract p and d values from logic field."""
        p_val = 0
        d_val = 0

        parts = logic_text.split(';')
        for part in parts:
            part = part.strip()
            if part.startswith('p='):
                try:
                    p_val = int(part[2:])
                except ValueError:
                    pass
            elif part.startswith('d='):
                try:
                    d_val = int(part[2:])
                except ValueError:
                    pass

        return p_val, d_val

    def get_card_value(self, card_id: int) -> int:
        return self.card_metrics.get(card_id, CardMetrics(card_id, "", 0, 0, "")).total_value

    def get_production_value(self, card_id: int) -> int:
        return self.card_metrics.get(card_id, CardMetrics(card_id, "", 0, 0, "")).production

    def get_disruption_value(self, card_id: int) -> int:
        return self.card_metrics.get(card_id, CardMetrics(card_id, "", 0, 0, "")).disruption

    def rank_cards_by_value(self, card_ids: List[int]) -> List[Tuple[int, int]]:
        ranked = [
            (card_id, self.get_card_value(card_id))
            for card_id in card_ids
            if card_id in self.card_metrics
        ]
        return sorted(ranked, key=lambda x: x[1], reverse=True)


class AIOpponent:
    """
    AI opponent player that makes decisions using card metrics.
    Methods are designed to be stateless with respect to the engine (state passed in).
    """

    def __init__(self, card_db_path: str, difficulty: str = "intermediate"):
        self.difficulty = difficulty
        self.evaluator = CardEvaluator(card_db_path)
        self.random_seed: Optional[int] = None

    def set_random_seed(self, seed: int) -> None:
        self.random_seed = seed
        random.seed(seed)

    # -----------------------------
    # High-level decision entry
    # -----------------------------
    def choose_action(self, game_state, player_id: int) -> Optional[Dict]:
        from ingame_state import InGameState

        # Interrupt window uses a dedicated path because AI is the inactive player.
        if game_state.CurrentGameState == InGameState.COUNTER_OP:
            return self.choose_action_interrupt(game_state, player_id)

        if self.difficulty == "easy":
            return self._choose_action_random(game_state, player_id)
        elif self.difficulty == "hard":
            return self._choose_action_advanced(game_state, player_id)
        else:
            return self._choose_action_heuristic(game_state, player_id)

    def choose_action_interrupt(self, game_state, player_id: int) -> Optional[Dict]:
        """
        Evaluate responses during COUNTER_OP (AI responding as the inactive player).
        
        AI can:
        - Activate charms (to enable better action plays)
        - Play Actions (highest disruption value only — Events/Charms are illegal in COUNTER_OP)
        
        The AI responds as the inactive player:
        - player_id==1 (USER/current_player): responds during OP_TURN (USER is inactive)
        - player_id==2 (OP/opposing_player): responds during PLAYER_TURN (OP is inactive)
        
        Loop structure:
        1. Check: Can a charm activation enable a better action?
        2. Play best action from hand.
        3. Activate non-mana charms for utility.
        4. Pass.
        """
        from card import CurrentState, CardType
        from ingame_state import InGameState
        from WhosTurn import WhosTurn

        if game_state.CurrentGameState != InGameState.COUNTER_OP:
            return None

        # Determine which player the AI controls, matching _choose_action_heuristic convention:
        # player_id==1 -> current_player (USER), player_id==2 -> opposing_player (OP).
        if player_id == 1:
            ai_player = game_state.current_player
            # AI as USER is the inactive player during OP_TURN
            if game_state.WhosTurnIsIt != WhosTurn.OP_TURN:
                return None
        else:
            ai_player = game_state.opposing_player
            # AI as OP is the inactive player during PLAYER_TURN
            if game_state.WhosTurnIsIt != WhosTurn.PLAYER_TURN:
                return None

        hand_cards = ai_player.deck.get_cards_in_state(CurrentState.HAND)

        # Step 0: a boss spends its power in the response window too - it has
        # nothing better to hold mana for once the opponent is acting.
        action = self.state_use_deck_power(game_state, ai_player, eager=True)
        if action:
            return action

        # Step 1: Check if a mana charm can enable a better action
        action = self._find_mana_charm_to_enable_action(ai_player, hand_cards)
        if action:
            return action
        
        # Step 2: Play best action from hand
        action = self._find_best_playable_action(ai_player, hand_cards)
        if action:
            return action
        
        # Step 3: Activate non-mana charms for utility
        action = self._find_useful_non_mana_charm(ai_player, hand_cards)
        if action:
            return action
        
        # Step 4: Activate a mana charm proactively to build mana pool
        action = self._find_proactive_mana_charm(ai_player)
        if action:
            return action

        # Step 5: Nothing else to do in the response window -- the Deck Power is
        # legal during the opponent's COUNTER_OP, so spend it rather than idling.
        action = self.state_use_deck_power(game_state, ai_player)
        if action:
            return action

        # No more beneficial actions
        return None
    
    def _find_mana_charm_to_enable_action(self, ai_player, hand_cards):
        """Find a mana charm that enables playing a better action."""
        from card import CurrentState, CardType
        
        # Get field charms that produce mana
        field_charms = [
            c for c in ai_player.deck.get_cards_in_state(CurrentState.FIELD)
            if c.card_type == CardType.CHARM and c.card_number in MANA_CHARM_IDS
        ]
        
        if not field_charms:
            return None
        
        # During COUNTER_OP, only ACTION cards are playable; ignore Events/Charms.
        unaffordable_cards = [
            c for c in hand_cards
            if c.card_type == CardType.ACTION
            and not getattr(c, "is_frozen", False)
            and not self._can_afford_card(ai_player, c)
        ]
        
        if not unaffordable_cards:
            return None
        
        # Sort by disruption value (highest first)
        unaffordable_cards.sort(key=lambda c: self.evaluator.get_disruption_value(c.card_number), reverse=True)
        
        # For each card, check if any charm can enable it
        for card in unaffordable_cards:
            result = self._find_charm_to_enable_card(ai_player, card, field_charms)
            if result:
                return result
        
        return None
    
    def _find_best_playable_action(self, ai_player, hand_cards):
        """Find the highest disruption action that can be played now."""
        from card import CardType
        
        playable_actions = [
            c for c in hand_cards
            if (c.card_type == CardType.ACTION
                and not getattr(c, "is_frozen", False)
                and self._can_afford_card(ai_player, c))
        ]
        
        if not playable_actions:
            return None
        
        # Prefer highest disruption response during interrupt windows
        best = max(playable_actions, key=lambda c: self.evaluator.get_disruption_value(c.card_number))
        debug(f"[AI] COUNTER_OP: Playing action: {best.name} (d={self.evaluator.get_disruption_value(best.card_number)})")
        return {"type": "play_card", "card": best}
    
    # -----------------------------
    # Core heuristics - Loop-based decision making
    # -----------------------------
    def _choose_action_heuristic(self, game_state, player_id):
        """
        Main decision method for AI's turn.
        
        Evaluates actions in priority order, returning exactly one action per call:
        1. Play a free item from hand (items cost no mana).
        2. Play a heroine if affordable.
        3. Activate a mana charm to enable a heroine.
        4. Play the best non-heroine card.
        5. Activate a charm to enable a non-heroine play.
        6. Activate a useful non-mana charm.
        7. Activate a mana charm proactively to build mana pool.
        8. Pass (return None).
        
        The game engine calls this method repeatedly (once per action),
        so the AI naturally re-evaluates after each action is processed.
        """
        from card import CurrentState, CardType
        from ingame_state import InGameState
        from WhosTurn import WhosTurn

        # Determine which player is the AI
        if player_id == 1:
            expected_turn = WhosTurn.PLAYER_TURN
            ai_player = game_state.current_player
        else:
            expected_turn = WhosTurn.OP_TURN
            ai_player = game_state.opposing_player

        # Verify it's AI's turn and in a play phase
        if game_state.WhosTurnIsIt != expected_turn:
            return None
        if game_state.CurrentGameState not in (InGameState.MAIN_ONE, InGameState.MAIN_TWO):
            return None

        # Get current hand state
        hand_cards = ai_player.deck.get_cards_in_state(CurrentState.HAND)

        # Step 0: a boss activates its Deck Power at the FIRST legal moment
        # (boss-deck-powers-spec.md §7) - before items, heroines and charms.
        # Non-boss opponents keep the last-resort policy at Step 8.
        action = self.state_use_deck_power(game_state, ai_player, eager=True)
        if action:
            return action

        # Step 1: Play a free item (items cost no mana - always best to play first)
        action = self.state_item_play(game_state, ai_player, hand_cards)
        if action:
            return action
        
        # Step 2: Check if we can play a heroine
        action = self._find_best_playable_heroine(ai_player, hand_cards)
        if action:
            return action
        
        # Step 3: Check if a mana charm can enable a heroine
        action = self._find_mana_charm_to_enable_heroine(ai_player, hand_cards)
        if action:
            return action
        
        # Step 4: Play non-heroine cards from hand (highest p+d value)
        action = self._find_best_playable_non_heroine(ai_player, hand_cards, game_state)
        if action:
            return action
        
        # Step 5: Check if a charm can enable another non-heroine play
        action = self._find_non_mana_charm_to_enable_play(ai_player, hand_cards)
        if action:
            return action
        
        # Step 6: Activate useful non-mana charms
        action = self._find_useful_non_mana_charm(ai_player, hand_cards)
        if action:
            return action
        
        # Step 7: Activate a mana charm proactively to build mana pool
        # (prevents stalling when charms are on field but no single
        #  activation makes a hand card immediately affordable)
        action = self._find_proactive_mana_charm(ai_player)
        if action:
            return action

        # Step 8: Nothing else playable -- spend the Deck Power instead of idling.
        # This is the "empty-handed" case from the TODO.
        action = self.state_use_deck_power(game_state, ai_player)
        if action:
            return action

        # Step 9: No more beneficial actions - pass
        return None

    def _choose_action_random(self, game_state, player_id: int) -> Optional[Dict]:
        from card import CurrentState, CardType
        from ingame_state import InGameState
        from WhosTurn import WhosTurn

        if player_id == 1:
            expected_turn = WhosTurn.PLAYER_TURN
            ai_player = game_state.current_player
        else:
            expected_turn = WhosTurn.OP_TURN
            ai_player = game_state.opposing_player

        if game_state.WhosTurnIsIt != expected_turn:
            return None
        if game_state.CurrentGameState not in (InGameState.MAIN_ONE, InGameState.MAIN_TWO):
            return None
        hand_cards = ai_player.deck.get_cards_in_state(CurrentState.HAND)

        allow_items = not getattr(ai_player, "played_item_this_turn", False)

        affordable_cards = [
            card for card in hand_cards
            if (allow_items or card.card_type != CardType.ITEM)
            and self._can_afford_card(ai_player, card)
        ]

        heroine_cards = [c for c in affordable_cards if c.card_type == CardType.HEROINE]
        if heroine_cards:
            chosen_card = max(heroine_cards, key=lambda c: self.evaluator.get_card_value(c.card_number))
            debug(f"[AI] Random mode prioritized HEROINE: {chosen_card.name}")
            return {"type": "play_card", "card": chosen_card}

        if affordable_cards:
            chosen_card = random.choice(affordable_cards)
            debug(f"[AI] Random choice: {chosen_card.name}")
            return {"type": "play_card", "card": chosen_card}

        return None

    def _choose_action_advanced(self, game_state, player_id: int) -> Optional[Dict]:
        # For now, fallback to heuristic with occasional reconsideration
        result = self._choose_action_heuristic(game_state, player_id)
        if result and random.random() < 0.3:
            debug("[AI] Advanced mode: reconsidering choice...")
        return result

    # -----------------------------
    # State helper methods (class)
    # -----------------------------
    def state_item_play(self, game_state, ai_player, hand_cards):
        from card import CardType

        items = [c for c in hand_cards
                 if c.card_type == CardType.ITEM
                 and not getattr(ai_player, "played_item_this_turn", False)]

        if not items:
            return None

        if len(items) == 1:
            return {"type": "play_card", "card": items[0]}

        chosen = max(items, key=lambda c: self._calculate_card_priority(c, game_state))
        return {"type": "play_card", "card": chosen}

    def state_mana_eval(self, game_state, ai_player, hand_cards):
        from card import CardType

        playable = [
            c for c in hand_cards
            if (c.card_type != CardType.ITEM or not getattr(ai_player, "played_item_this_turn", False))
            and not getattr(c, "is_frozen", False)
            and self._can_afford_card(ai_player, c)
        ]

        if not playable:
            return None

        return playable

    def state_play_heroine(self, playable):
        from card import CardType

        heroines = [c for c in playable if c.card_type == CardType.HEROINE]
        if not heroines:
            return None

        best = min(heroines, key=lambda c: sum(c.mana_cost.values()))
        return {"type": "play_card", "card": best}

    def state_play_non_heroine(self, playable, game_state):
        from card import CardType

        non_heroines = [c for c in playable if c.card_type != CardType.HEROINE]
        if not non_heroines:
            return None

        best = max(non_heroines, key=lambda c: self._calculate_card_priority(c, game_state))
        return {"type": "play_card", "card": best}

    def state_activate_charm(self, game_state, ai_player):
        from card import CurrentState, CardType

        # Silenced charms can't be activated (the authoritative guard lives in
        # ingame_context.activate_card) -- don't offer them to the AI, otherwise
        # it would burn its activation attempt on a charm that always fails.
        charms = [
            c for c in ai_player.deck.get_cards_in_state(CurrentState.FIELD)
            if c.card_type == CardType.CHARM and not getattr(c, "is_silenced", False)
        ]

        if not charms:
            return None

        for charm in charms:
            if self._charm_enables_play(charm, game_state):
                return {"type": "activate_charm", "card": charm}

        return None

    def _charm_enables_play(self, charm, game_state):
        ai_player = game_state.opposing_player
        from card import CurrentState

        hand_cards = ai_player.deck.get_cards_in_state(CurrentState.HAND)

        for card in hand_cards:
            if not self._can_afford_card(ai_player, card):
                for color in card.mana_cost.keys():
                    if ai_player.mana_pool.get(color, 0) + 1 >= card.mana_cost[color]:
                        return True

        return False

    def state_use_deck_power(self, game_state, ai_player, eager=False):
        """Fire the Deck Power, subject to policy.

        Two policies:
          * last resort (default) - the historical behaviour: fire only when the
            AI has mana and nothing else playable, so ordinary opponents never
            spend their power while they still have cards to play.
          * eager=True - boss powers only (boss-deck-powers-spec.md §7): fire at
            the first legal moment, so a boss that can afford its power uses it
            immediately instead of waiting for an empty hand.

        The engine owns the full legality gate (Action window, once per round,
        affordability, Charm requirement), so this only asks "is it legal now?".
        Auto powers (Undertow) are never activated by hand - the engine fires
        them at their owner's start of turn.
        """
        power = getattr(ai_player, "deck_power", None)
        try:
            import deck_power_loader
            if deck_power_loader.is_auto(power):
                return None
            is_boss_power = deck_power_loader.is_ai_only(power)
        except Exception:
            is_boss_power = False

        if eager and not is_boss_power:
            return None
        status = getattr(game_state, "deck_power_status", None)
        if not callable(status):
            return None
        try:
            available, _reason = status(ai_player)
        except Exception:
            return None
        if not available:
            return None
        return {"type": "use_deck_power"}

    def state_pass(self):
        return None

    # Card IDs whose effects target BOTH players with DESTROY/SHUFFLE/FLIP.
    # Playing these when the opponent has no valid targets wastes the card.
    ADVERSE_BOTH_CARD_IDS: Set[int] = {91, 92, 95}  # ruin_the_moment, forest_escapade, graceful_interruption

    def _opponent_has_valid_target_for(self, card, game_state) -> bool:
        """
        Check whether the opponent has valid field targets for an adverse
        'both-player' effect before the AI commits to playing the card.
        """
        if card.card_number not in self.ADVERSE_BOTH_CARD_IDS:
            return True  # Not restricted — always considered valid

        from card import CurrentState, CardType

        # All three cards target EVENTS on FIELD — check opponent's field
        opponent = game_state.get_inactive_player()
        opponent_events = [
            c for c in opponent.deck.get_cards_in_state(CurrentState.FIELD)
            if c.card_type == CardType.EVENT
        ]
        return len(opponent_events) > 0

    # -----------------------------
    # Utility heuristics
    # -----------------------------
    def _get_priority_weights(self, game_state):
        from card import CurrentState, CardType

        ai_player = game_state.opposing_player
        human_player = game_state.current_player

        heroineCountSelf = len([c for c in ai_player.deck.get_cards_in_state(CurrentState.FIELD) if c.card_type == CardType.HEROINE])
        heroineCountOpp = len([c for c in human_player.deck.get_cards_in_state(CurrentState.FIELD) if c.card_type == CardType.HEROINE])

        if heroineCountSelf < 4:
            return {"weightP": 1.0, "weightD": 0.6}
        if heroineCountOpp == 4:
            return {"weightP": 0.7, "weightD": 1.2}
        return {"weightP": 1.0, "weightD": 1.0}

    # -----------------------------
    # New Loop-Based Decision Methods
    # -----------------------------
    
    def _find_proactive_mana_charm(self, ai_player):
        """
        Activate a mana charm proactively to build the mana pool when no other
        play is possible. This prevents the AI from stalling when it has mana
        charms on the field but can't afford any card with a single activation.
        
        Picks a mana charm whose color matches at least one card in hand,
        or any mana charm if no specific color is needed.
        """
        from card import CurrentState, CardType
        
        field_charms = [
            c for c in ai_player.deck.get_cards_in_state(CurrentState.FIELD)
            if c.card_type == CardType.CHARM and c.card_number in MANA_CHARM_IDS
        ]
        
        if not field_charms:
            return None
        
        hand_cards = ai_player.deck.get_cards_in_state(CurrentState.HAND)
        
        # Nothing to work toward if hand is empty
        if not hand_cards:
            return None
        
        # Gather all mana colors needed by cards in hand
        needed_colors: Set[str] = set()
        for card in hand_cards:
            if card.card_type == CardType.ITEM:
                continue  # Items don't cost mana
            for color in card.mana_cost:
                needed_colors.add(color)

        # A boss also needs the colours of its equipped Deck Power: Sable Bloom
        # costs 3 Black, so ramping toward it is a real colour need even when
        # the hand happens to be green/pink.
        try:
            import deck_power_loader
            power = getattr(ai_player, "deck_power", None)
            if deck_power_loader.is_ai_only(power):
                needed_colors.update(deck_power_loader.required_colors(
                    deck_power_loader.cost_of(power)
                ))
        except Exception:
            pass
        
        # Prefer a charm that produces a color we need
        for charm in field_charms:
            charm_info = CHARM_EFFECTS.get(charm.card_number, {})
            mana_colors = charm_info.get("mana", [])
            if "ANY" in mana_colors or any(c in needed_colors for c in mana_colors):
                debug(f"[AI] Proactively activating mana charm: {charm.name}")
                return {"type": "activate_charm", "card": charm}
        
        # Fallback: activate any mana charm to build pool
        debug(f"[AI] Proactively activating mana charm: {field_charms[0].name}")
        return {"type": "activate_charm", "card": field_charms[0]}
    
    def _find_best_playable_heroine(self, ai_player, hand_cards):
        """Find the highest value heroine that can be played now."""
        from card import CardType
        
        playable_heroines = [
            c for c in hand_cards
            if (c.card_type == CardType.HEROINE
                and not getattr(c, "is_frozen", False)
                and self._can_afford_card(ai_player, c))
        ]
        
        if not playable_heroines:
            return None
        
        # Pick highest p+d value heroine
        best = max(playable_heroines, key=lambda c: self.evaluator.get_card_value(c.card_number))
        debug(f"[AI] Playing heroine: {best.name} (value={self.evaluator.get_card_value(best.card_number)})")
        return {"type": "play_card", "card": best}
    
    def _find_mana_charm_to_enable_heroine(self, ai_player, hand_cards):
        """Find a mana charm that, when activated, enables playing a heroine."""
        from card import CurrentState, CardType
        
        # Get field charms that produce mana
        field_charms = [
            c for c in ai_player.deck.get_cards_in_state(CurrentState.FIELD)
            if c.card_type == CardType.CHARM and c.card_number in MANA_CHARM_IDS
        ]
        
        if not field_charms:
            return None
        
        # Find unaffordable heroines, sorted by value (highest first)
        unaffordable_heroines = [
            c for c in hand_cards
            if c.card_type == CardType.HEROINE and not self._can_afford_card(ai_player, c)
        ]
        
        if not unaffordable_heroines:
            return None
        
        # Sort by value, highest first
        unaffordable_heroines.sort(key=lambda c: self.evaluator.get_card_value(c.card_number), reverse=True)
        
        # For each heroine (in value order), check if any charm can enable it
        for heroine in unaffordable_heroines:
            result = self._find_charm_to_enable_card(ai_player, heroine, field_charms)
            if result:
                return result
        
        return None
    
    def _find_best_playable_non_heroine(self, ai_player, hand_cards, game_state):
        """Find the highest value non-heroine card that can be played now."""
        from card import CardType
        
        # Filter for playable non-heroines (Actions, Events, Charms, Items)
        playable_non_heroines = [
            c for c in hand_cards
            if (c.card_type != CardType.HEROINE
                and not getattr(c, "is_frozen", False)
                and self._can_afford_card(ai_player, c))
        ]
        
        if not playable_non_heroines:
            return None
        
        # Special handling for items - only one per turn
        if not getattr(ai_player, "played_item_this_turn", False):
            # Can play items
            pass
        else:
            # Filter out items if already played one this turn
            playable_non_heroines = [c for c in playable_non_heroines if c.card_type != CardType.ITEM]
        
        if not playable_non_heroines:
            return None
        
        # Sort by priority descending, then pick the first card with valid opponent targets
        sorted_cards = sorted(playable_non_heroines, key=lambda c: self._calculate_card_priority(c, game_state), reverse=True)
        for best in sorted_cards:
            if self._opponent_has_valid_target_for(best, game_state):
                debug(f"[AI] Playing non-heroine: {best.name} (value={self._calculate_card_priority(best, game_state):.1f})")
                return {"type": "play_card", "card": best}
        # All playable cards are adverse but have no opponent targets — skip
        return None
    
    def _find_non_mana_charm_to_enable_play(self, ai_player, hand_cards):
        """Find if any charm activation could enable a currently unplayable card."""
        from card import CurrentState, CardType
        
        # Get all field charms
        field_charms = [
            c for c in ai_player.deck.get_cards_in_state(CurrentState.FIELD)
            if c.card_type == CardType.CHARM
        ]
        
        if not field_charms:
            return None
        
        # Find unaffordable non-heroine cards
        unaffordable_cards = [
            c for c in hand_cards
            if c.card_type != CardType.HEROINE and not self._can_afford_card(ai_player, c)
        ]
        
        if not unaffordable_cards:
            return None
        
        # Sort by value, highest first
        unaffordable_cards.sort(key=lambda c: self.evaluator.get_card_value(c.card_number), reverse=True)
        
        # For each card, check if any charm can enable it
        for card in unaffordable_cards:
            result = self._find_charm_to_enable_card(ai_player, card, field_charms)
            if result:
                return result
        
        return None
    
    def _find_charm_to_enable_card(self, ai_player, target_card, field_charms):
        """
        Check if any field charm can enable playing the target card.
        Returns the charm action dict if found, None otherwise.
        """
        from card import CurrentState
        
        for charm in field_charms:
            charm_info = CHARM_EFFECTS.get(charm.card_number, {})
            
            # Check if this is a mana-producing charm
            if "mana" not in charm_info:
                continue
            
            mana_colors = charm_info["mana"]
            mana_amount = charm_info.get("amount", 1)
            
            # Calculate what the mana pool would look like after activation
            current_mana = dict(ai_player.mana_pool)
            
            # Simulate adding mana from charm (try each color option)
            for color_option in self._get_color_options(mana_colors, target_card):
                test_mana = dict(current_mana)
                test_mana[color_option] = test_mana.get(color_option, 0) + mana_amount
                
                # Check if target card would be affordable with this mana
                if self._can_afford_with_mana(ai_player, target_card, test_mana):
                    debug(f"[AI] Will activate {charm.name} to produce {color_option} mana (enables {target_card.name})")
                    return {
                        "type": "activate_charm",
                        "card": charm,  # The charm to activate (game code expects 'card')
                    }
        
        return None
    
    def _get_color_options(self, mana_colors, target_card):
        """Get the best color options to produce based on what the card needs."""
        if "ANY" in mana_colors:
            # For ANY color, return the colors the card actually needs
            needed_colors = list(target_card.mana_cost.keys())
            if needed_colors:
                return needed_colors
            return mana_colors  # Safer fallback: return available colors from the charm
        return mana_colors
    
    def _can_afford_with_mana(self, player, card, mana_pool):
        """Check if a card can be afforded with a specific mana pool."""
        from card import CardType
        
        if card.card_type == CardType.ITEM:
            return True
        
        # Check girl_cost (heroines on field + temporary girl credit)
        if getattr(card, "girl_cost", 0) > 0:
            try:
                credit = int(getattr(player, "temporary_girl_credit", 0))
                if (player.get_heroines_on_field() + credit) < int(card.girl_cost):
                    return False
            except Exception:
                return False
        
        return all(
            mana_pool.get(color, 0) >= cost
            for color, cost in card.mana_cost.items()
        )
    
    def _find_useful_non_mana_charm(self, ai_player, hand_cards):
        """Find a non-mana charm that's worth activating."""
        from card import CurrentState, CardType
        
        # Get field charms that are non-mana
        field_charms = [
            c for c in ai_player.deck.get_cards_in_state(CurrentState.FIELD)
            if c.card_type == CardType.CHARM and c.card_number not in MANA_CHARM_IDS
        ]
        
        if not field_charms:
            return None
        
        # Evaluate game state for decision making
        game_state_str = self._assess_game_state_for_charm(ai_player)
        
        for charm in field_charms:
            effect_type = CHARM_EFFECTS.get(charm.card_number, {}).get("effect", "")
            
            # Card advantage effects - use proactively if hand is weak
            if effect_type in CARD_ADVANTAGE_EFFECTS:
                if len(hand_cards) < 4 or game_state_str == "behind":
                    debug(f"[AI] Activating {charm.name} for card advantage ({effect_type})")
                    return {"type": "activate_charm", "card": charm}
            
            # Tuck effects - use for disruption
            elif effect_type == "tuck_opponent_top":
                # Good to use anytime - disrupts opponent's next draw
                debug(f"[AI] Activating {charm.name} to tuck opponent's top card")
                return {"type": "activate_charm", "card": charm}
            
            elif effect_type == "tuck_used_event":
                # Check if there are events/charms in used pile worth tucking
                used_cards = ai_player.deck.get_cards_in_state(CurrentState.USED)
                event_or_charm_count = sum(1 for c in used_cards if c.card_type in [CardType.EVENT, CardType.CHARM])
                if event_or_charm_count > 0:
                    debug(f"[AI] Activating {charm.name} to tuck from used pile")
                    return {"type": "activate_charm", "card": charm}
            
            elif effect_type == "return_used_item":
                # Check if there are items in used pile
                used_cards = ai_player.deck.get_cards_in_state(CurrentState.USED)
                item_count = sum(1 for c in used_cards if c.card_type == CardType.ITEM)
                if item_count > 0:
                    debug(f"[AI] Activating {charm.name} to return item from used pile")
                    return {"type": "activate_charm", "card": charm}
            
            elif effect_type == "pay_blue_weave":
                # Only activate if we have 2 blue mana and no better plays
                if ai_player.mana_pool.get("BLUE", 0) >= 2:
                    debug(f"[AI] Activating {charm.name} to weave an action")
                    return {"type": "activate_charm", "card": charm}
            
            elif effect_type == "shuffle":
                # Only shuffle if we have no plays and hand is weak
                if len(hand_cards) < 3:
                    debug(f"[AI] Activating {charm.name} to shuffle (low on options)")
                    return {"type": "activate_charm", "card": charm}
        
        return None
    
    def _assess_game_state_for_charm(self, ai_player):
        """Assess game state for charm activation decisions."""
        from card import CurrentState, CardType
        
        # Simple assessment based on hand size and field presence
        hand_size = len(ai_player.deck.get_cards_in_state(CurrentState.HAND))
        field_heroines = len([
            c for c in ai_player.deck.get_cards_in_state(CurrentState.FIELD)
            if c.card_type == CardType.HEROINE
        ])
        
        if hand_size < 3 and field_heroines < 2:
            return "behind"
        elif hand_size > 5 and field_heroines >= 3:
            return "ahead"
        else:
            return "even"

    def _calculate_card_priority(self, card, game_state):
        weights = self._get_priority_weights(game_state)
        p = self.evaluator.get_production_value(card.card_number)
        d = self.evaluator.get_disruption_value(card.card_number)
        return p * weights["weightP"] + d * weights["weightD"]

    def _assess_game_state(self, game_state) -> str:
        from card import CurrentState, CardType

        ai_player = game_state.opposing_player
        human_player = game_state.current_player

        ai_field_count = len(ai_player.deck.get_cards_in_state(CurrentState.FIELD))
        human_field_count = len(human_player.deck.get_cards_in_state(CurrentState.FIELD))

        ai_heroines = len([c for c in ai_player.deck.get_cards_in_state(CurrentState.FIELD)
                          if c.card_type == CardType.HEROINE])
        human_heroines = len([c for c in human_player.deck.get_cards_in_state(CurrentState.FIELD)
                             if c.card_type == CardType.HEROINE])

        ai_score = ai_field_count + (ai_heroines * 2)
        human_score = human_field_count + (human_heroines * 2)

        if ai_score > human_score + 1:
            return "ahead"
        elif ai_score < human_score - 1:
            return "behind"
        else:
            return "even"

    def _can_afford_card(self, player, card) -> bool:
        from card import CardType

        if card.card_type == CardType.ITEM:
            return True

        # Heroines may require existing heroines on field (girl_cost gate).
        if getattr(card, "girl_cost", 0) > 0:
            try:
                if player.get_heroines_on_field() < int(card.girl_cost):
                    return False
            except Exception:
                return False

        return all(
            player.mana_pool.get(color, 0) >= cost
            for color, cost in card.mana_cost.items()
        )

    def _apply_heuristic_weight(self, card_id: int, base_value: int, game_assessment: str) -> float:
        production = self.evaluator.get_production_value(card_id)
        disruption = self.evaluator.get_disruption_value(card_id)

        if game_assessment == "ahead":
            weight = 1.0 + (disruption * 0.1)
        elif game_assessment == "behind":
            weight = 1.0 + (production * 0.1)
        else:
            balance_factor = min(production, disruption) * 0.05
            weight = 1.0 + balance_factor

        return base_value * weight

    def evaluate_hand(self, card_ids: List[int]) -> List[Tuple[int, int]]:
        return self.evaluator.rank_cards_by_value(card_ids)

    def rank_cards_for_illuminate(self, cards: List, game_state, player=None) -> List:
        """
        Rank revealed top-deck cards for ILLUMINATE ordering (best draw first).

        Heuristics:
        - Base p+d value.
        - Bonus for card types currently missing in hand (e.g., no ITEM in hand).
        - Bonus for cards immediately affordable this turn.
        - Small bonus for near-affordable cards.
        - Extra urgency for a 4th HEROINE when close to win.
        """
        if not cards:
            return []

        from card import CurrentState, CardType

        try:
            ai_player = player or game_state.get_active_player()
            hand_cards = ai_player.deck.get_cards_in_state(CurrentState.HAND)
        except Exception:
            # Safe fallback: value-only sort.
            return sorted(cards, key=lambda c: self.evaluator.get_card_value(c.card_number), reverse=True)

        hand_type_counts = {
            CardType.HEROINE: 0,
            CardType.ACTION: 0,
            CardType.ITEM: 0,
            CardType.EVENT: 0,
            CardType.CHARM: 0,
        }
        for c in hand_cards:
            if c.card_type in hand_type_counts:
                hand_type_counts[c.card_type] += 1

        desired_counts = {
            CardType.HEROINE: 1,
            CardType.ACTION: 1,
            CardType.ITEM: 0 if getattr(ai_player, "played_item_this_turn", False) else 1,
            CardType.EVENT: 1,
            CardType.CHARM: 1,
        }

        try:
            if ai_player.get_heroines_on_field() >= 4:
                desired_counts[CardType.HEROINE] = 0
        except Exception:
            pass

        def _missing_mana_total(card_obj) -> int:
            missing = 0
            for color, cost in card_obj.mana_cost.items():
                have = ai_player.mana_pool.get(color, 0)
                if have < cost:
                    missing += (cost - have)
            return missing

        def _score(card_obj) -> float:
            score = float(self.evaluator.get_card_value(card_obj.card_number))

            # Reward filling hand composition gaps.
            desired = desired_counts.get(card_obj.card_type, 0)
            current = hand_type_counts.get(card_obj.card_type, 0)
            shortage = max(0, desired - current)
            score += shortage * 2.5

            # Reward cards we can cast now/soon.
            if self._can_afford_card(ai_player, card_obj):
                score += 2.0
            else:
                missing = _missing_mana_total(card_obj)
                if missing == 1:
                    score += 1.0

            # Heroines are the #1 choice for topping when we need them
            if card_obj.card_type == CardType.HEROINE:
                try:
                    heroines_on_field = ai_player.get_heroines_on_field()
                    if heroines_on_field <= 3:
                        score += 10.0  # Top priority: always need more
                        if heroines_on_field == 3 and self._can_afford_card(ai_player, card_obj):
                            score += 4.0  # Extra urgency: the winning heroine
                except Exception:
                    pass

            return score

        return sorted(cards, key=_score, reverse=True)


# -----------------------------
# Convenience factory functions
# -----------------------------
def create_ai_opponent(card_db_path: str, difficulty: str = "intermediate") -> AIOpponent:
    return AIOpponent(card_db_path, difficulty)


def evaluate_card_metrics(card_db_path: str) -> Dict[int, CardMetrics]:
    evaluator = CardEvaluator(card_db_path)
    return evaluator.card_metrics


# -----------------------------
# Quick test harness
# -----------------------------
import game_assets

if __name__ == "__main__":
    card_db = game_assets.card_art_path("../card_db.xml") or game_assets.card_db_path()

    try:
        metrics = evaluate_card_metrics(card_db)
        print(f"\nLoaded {len(metrics)} cards")
        print("\nTop 10 cards by value (p + d):")
        print("-" * 60)

        sorted_cards = sorted(
            metrics.values(),
            key=lambda x: x.total_value,
            reverse=True
        )[:10]

        for card in sorted_cards:
            print(f"  {card.name:40} | p={card.production:2d} d={card.disruption:2d} | Value: {card.total_value:2d}")

    except Exception as e:
        print(f"Error: {e}")
