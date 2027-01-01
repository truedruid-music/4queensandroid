"""Card economy and progression helpers used by menu/store/quest flows."""
from debug_log import debug
import copy
import json
import os
import random
import xml.etree.ElementTree as ET
from datetime import date
from typing import Optional

from quest_definitions import (
    BASE_QUESTS, DAILY_QUESTS, get_today_daily_quests,
    REPEATABLE_QUEST_POOL, _get_template_by_id, generate_repeatable_quest,
)

import game_assets

# ============================================================================
# ECONOMY CONFIGURATION
# ============================================================================

ECONOMY_CONFIG = {
    "pack": {
        "cost": 250,
            "card_count": 7,
        "guaranteed_rarity": ["S+", "S", "A"],
        "guaranteed_weights": {"S+": 0.0001, "S": 0.05, "A": 0.9499},
    },
    "draft": {
        "cost": 1500,
        "card_count": 15,
        "guaranteed_heroine": True,
        "choices_per_round": 3,
    },
    "match_rewards": {
        "win_base": 200,
        "loss_base": 25,
        "forfeit_base": 0,
        "heroine_bonus": 25,
    },
    "starting_currency": 250,
}

# Refund rates for excess Mixer Bundle cards (per-card refund by rarity)
RARITY_REFUND_RATES = {
    "S+": 250,
    "S":  50,
    "A":  30,
    "B":  20,
    "C":  10,
}

# Rarity weights for first 4 cards in pack (Heroines minimal)
PACK_RARITY_WEIGHTS = {
    "S+": 0.0001,
    "S": 0.02,
    "A": 0.15,
    "B": 0.35,
    "C": 0.4999,
    "HEROINE": 0.0001,
}

# ============================================================================
# CARD PULL / PACK / DRAFT CORE
# ============================================================================

_MIXER_PENDING_FILE = os.path.join(os.path.dirname(__file__), "pending_mixer_rewards.xml")


def _safe_int(value, default=0):
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


class WeightedCardPuller:
    """Draw cards from card_db with rarity weights and collection limits."""

    def __init__(self, card_db_path: Optional[str] = None, collection_path: Optional[str] = None):
        self.card_db_path = card_db_path
        self.collection_path = collection_path
        self.cards = self._load_cards()

    def _load_cards(self) -> list:
        cards = []
        try:
            if self.card_db_path is not None:
                roots = [ET.parse(self.card_db_path).getroot()]
            else:
                # Load every *enabled* set (LEGAL_SETS) so packs, drafts and
                # mixer bundles can award cards from each shipped set. A set
                # that is gated off is skipped entirely — its cards never
                # enter the pull pool, so none can be awarded.
                roots = []
                from net.card_db_loader import SET_DB_FILES, is_set_enabled
                for _set_id, _file_name in SET_DB_FILES:
                    if not is_set_enabled(_set_id):
                        continue
                    try:
                        roots.append(ET.fromstring(game_assets.card_db_bytes(_file_name)))
                    except Exception as _exc:
                        print(f"[card_economy] Failed to parse {_file_name}: {_exc}")
            for root in roots:
                self._append_cards_from_root(root, cards)
        except Exception as e:
            print(f"[card_economy] Failed to load card DB: {e}")
        return cards

    def _append_cards_from_root(self, root, cards: list) -> None:
        """Append every <card> from a parsed set root to the cards list."""
        for card in root.findall("card"):
                card_type = (card.findtext("card_type", "") or "").upper()
                picture_name = card.findtext("picture", "") or ""
                if picture_name and not os.path.isabs(picture_name):
                    if self.card_db_path is not None:
                        picture_path = os.path.join(os.path.dirname(__file__), "card_art", picture_name)
                    else:
                        picture_path = game_assets.card_art_path(picture_name)
                else:
                    picture_path = picture_name

                mana_cost = {
                    "WHITE": _safe_int(card.findtext("white_cost", "0")),
                    "BLACK": _safe_int(card.findtext("black_cost", "0")),
                    "PINK": _safe_int(card.findtext("pink_cost", "0")),
                    "GREEN": _safe_int(card.findtext("green_cost", "0")),
                    "BLUE": _safe_int(card.findtext("blue_cost", "0")),
                    "YELLOW": _safe_int(card.findtext("yellow_cost", "0")),
                    "GIRL": _safe_int(card.findtext("girl_cost", "0")),
                }
                cards.append(
                    {
                        "card_number": _safe_int(card.findtext("card_number", "0")),
                        "set_identifier": (card.findtext("set_identifier", "") or "SET1").upper(),
                        "name": card.findtext("name", "Unknown"),
                        "rarity": (card.findtext("rarity", "C") or "C").upper(),
                        "card_type": card_type,
                        "text": (card.findtext("text", "") or "").strip(),
                        "picture": picture_path,
                        "mana_cost": mana_cost,
                    }
                )

    def _load_collection_counts(self) -> dict:
        """Return collection counts keyed by ``(set_identifier, card_number)``."""
        counts = {}
        try:
            if self.collection_path is not None:
                if not os.path.exists(self.collection_path):
                    return counts
                root = ET.parse(self.collection_path).getroot()
            else:
                data = game_assets.read_collection_xml()
                root = ET.fromstring(data)
            for card_node in root.findall("card"):
                card_number = _safe_int(card_node.get("card_number"), 0)
                quantity = _safe_int(card_node.get("quantity"), 0)
                set_id = (card_node.get("set_identifier") or "SET1").upper()
                counts[(set_id, card_number)] = quantity
        except Exception as e:
            print(f"[card_economy] Failed to load collection: {e}")
        return counts

    @staticmethod
    def _max_copies_for_card(card_type: str) -> int:
        # User decision: heroines max 1; all others max 4.
        return 1 if card_type.upper() == "HEROINE" else 4

    def _is_max_owned(self, card: dict, collection_counts: dict) -> bool:
        set_id = (card.get("set_identifier") or "SET1").upper()
        owned = collection_counts.get((set_id, card["card_number"]), 0)
        return owned >= self._max_copies_for_card(card.get("card_type", ""))

    def get_eligible_cards(
        self,
        rarity: Optional[str] = None,
        include_heroine: bool = True,
        enforce_owned_limits: bool = True,
    ) -> list:
        eligible = self.cards
        if rarity:
            rarity = rarity.upper()
            if rarity == "HEROINE":
                eligible = [c for c in eligible if c.get("card_type") == "HEROINE"]
            else:
                eligible = [c for c in eligible if c.get("rarity") == rarity]
        elif not include_heroine:
            eligible = [c for c in eligible if c.get("card_type") != "HEROINE"]

        if enforce_owned_limits:
            counts = self._load_collection_counts()
            eligible = [c for c in eligible if not self._is_max_owned(c, counts)]

        return eligible

    def pull_card(
        self,
        rarity: Optional[str] = None,
        include_heroine: bool = True,
        enforce_owned_limits: bool = True,
    ) -> dict | None:
        pool = self.get_eligible_cards(
            rarity=rarity,
            include_heroine=include_heroine,
            enforce_owned_limits=enforce_owned_limits,
        )
        if not pool and enforce_owned_limits:
            # Legacy/full collections can cap every card; allow a fallback pull.
            pool = self.get_eligible_cards(
                rarity=rarity,
                include_heroine=include_heroine,
                enforce_owned_limits=False,
            )
        if not pool:
            return None
        return copy.deepcopy(random.choice(pool))

    def pull_card_by_weights(
        self,
        weights: dict,
        include_heroine: bool = True,
        enforce_owned_limits: bool = True,
    ) -> dict | None:
        chosen_rarity = select_random_rarity(weights)
        card = self.pull_card(
            rarity=chosen_rarity,
            include_heroine=include_heroine,
            enforce_owned_limits=enforce_owned_limits,
        )
        if card:
            return card
        # Graceful fallback if a bucket is empty (e.g., all copies maxed).
        fallback = self.pull_card(
            rarity=None,
            include_heroine=include_heroine,
            enforce_owned_limits=enforce_owned_limits,
        )
        if fallback:
            return fallback
        if enforce_owned_limits:
            return self.pull_card(
                rarity=None,
                include_heroine=include_heroine,
                enforce_owned_limits=False,
            )
        return None


class PackOpener:
    """Open 5-card packs with guaranteed final rarity bucket."""

    def __init__(self, puller: Optional[WeightedCardPuller] = None):
        self.puller = puller or WeightedCardPuller()

    def open_pack(self, enforce_owned_limits: bool = True) -> list:
        pack_cards = []
        first_four_count = max(ECONOMY_CONFIG["pack"]["card_count"] - 1, 0)

        for _ in range(first_four_count):
            card = self.puller.pull_card_by_weights(
                PACK_RARITY_WEIGHTS,
                include_heroine=True,
                enforce_owned_limits=enforce_owned_limits,
            )
            if card:
                pack_cards.append(card)

        # Final card is guaranteed to be S+/S/A by weighted split.
        final_card = self.puller.pull_card_by_weights(
            ECONOMY_CONFIG["pack"]["guaranteed_weights"],
            include_heroine=True,
            enforce_owned_limits=enforce_owned_limits,
        )
        if final_card:
            final_card["guaranteed_slot"] = True
            pack_cards.append(final_card)

        return pack_cards


class DraftState:
    """Track a 15-pick draft flow with one guaranteed heroine round."""

    def __init__(
        self,
        puller: Optional[WeightedCardPuller] = None,
        total_picks: int = 15,
        choices_per_round: int = 3,
        guaranteed_heroine: bool = True,
    ):
        self.puller = puller or WeightedCardPuller()
        self.total_picks = total_picks
        self.choices_per_round = choices_per_round
        self.guaranteed_heroine = guaranteed_heroine
        self.heroine_round_index = (
            random.randint(0, total_picks - 1) if guaranteed_heroine else None
        )
        self.picks = []

    def is_complete(self) -> bool:
        return len(self.picks) >= self.total_picks

    def get_current_pick_number(self) -> int:
        return len(self.picks) + 1

    def _sample_unique_choices(self, pool: list) -> list:
        if not pool:
            return []
        if len(pool) <= self.choices_per_round:
            return [copy.deepcopy(card) for card in pool]
        return [copy.deepcopy(card) for card in random.sample(pool, self.choices_per_round)]

    def _get_mixer_base_rarity(self) -> str:
        """Choose the shared rarity bucket for a normal Mixer Bundle round."""
        rarity_weights = {
            k: v
            for k, v in PACK_RARITY_WEIGHTS.items()
            if k not in {"HEROINE", "S+"}
        }
        return select_random_rarity(rarity_weights)

    def _roll_s_plus_upgrade(self) -> bool:
        """Allow any normal slot to spike into S+ independently."""
        return random.random() < PACK_RARITY_WEIGHTS.get("S+", 0.0)

    def _build_mixer_round_choices(self, base_rarity: str) -> list:
        """Build one Mixer Bundle round where all normal slots share a base rarity."""
        choices = []
        used_ids = set()

        def _card_identity(card_dict):
            return (
                (card_dict.get("set_identifier") or "SET1").upper(),
                card_dict.get("card_number"),
            )

        for _ in range(self.choices_per_round):
            desired_rarity = "S+" if self._roll_s_plus_upgrade() else base_rarity
            pool = self.puller.get_eligible_cards(
                rarity=desired_rarity,
                include_heroine=False,
                enforce_owned_limits=False,
            )
            pool = [c for c in pool if _card_identity(c) not in used_ids]

            if not pool and desired_rarity != base_rarity:
                pool = self.puller.get_eligible_cards(
                    rarity=base_rarity,
                    include_heroine=False,
                    enforce_owned_limits=False,
                )
                pool = [c for c in pool if _card_identity(c) not in used_ids]

            if not pool:
                pool = self.puller.get_eligible_cards(
                    rarity=None,
                    include_heroine=False,
                    enforce_owned_limits=False,
                )
                pool = [c for c in pool if _card_identity(c) not in used_ids]

            if not pool:
                break

            chosen = copy.deepcopy(random.choice(pool))
            choices.append(chosen)
            used_ids.add(_card_identity(chosen))

        return choices

    def get_choices(self) -> list:
        if self.is_complete():
            return []

        current_index = len(self.picks)

        # Guaranteed heroine round can include already-owned heroines.
        if self.guaranteed_heroine and current_index == self.heroine_round_index:
            heroine_pool = self.puller.get_eligible_cards(
                rarity="HEROINE",
                include_heroine=True,
                enforce_owned_limits=False,
            )
            return self._sample_unique_choices(heroine_pool)

        return self._build_mixer_round_choices(self._get_mixer_base_rarity())

    def pick_choice(self, card_number: int, offered_choices: list, set_identifier: Optional[str] = None) -> dict | None:
        """Select a pick by card_number (and set when provided).

        With multiple sets loaded, the same number can exist in more than one
        set — callers that deal in (set, number) pairs should pass
        ``set_identifier`` for an unambiguous pick.
        """
        if self.is_complete():
            return None

        def _matches(c):
            if c.get("card_number") != card_number:
                return False
            if set_identifier is not None:
                return (c.get("set_identifier") or "SET1").upper() == set_identifier.upper()
            return True

        selected = next((c for c in offered_choices if _matches(c)), None)
        if not selected:
            return None
        self.picks.append(copy.deepcopy(selected))
        return selected


# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def calculate_match_reward(match_result: str, heroines_played: int) -> int:
    """
    Calculate currency from a match.
    
    Args:
        match_result: "win", "loss", or "forfeit"
        heroines_played: Number of heroines played
    
    Returns:
        Total currency earned
    """
    config = ECONOMY_CONFIG["match_rewards"]
    
    if match_result == "win":
        base = config["win_base"]
    elif match_result == "loss":
        base = config["loss_base"]
    elif match_result == "forfeit":
        base = config["forfeit_base"]
    else:
        base = 0
    
    heroine_bonus = heroines_played * config["heroine_bonus"]
    return base + heroine_bonus

def select_random_rarity(weights_dict: dict) -> str:
    """Select a rarity from weighted distribution."""
    rarities = list(weights_dict.keys())
    weights = list(weights_dict.values())
    return random.choices(rarities, weights=weights, k=1)[0]


# ============================================================================
# PLAYER PROGRESS PERSISTENCE
# ============================================================================

_AI_OPPONENTS_FILE = os.path.join(os.path.dirname(__file__), "ai_opponents.json")


def load_player_progress(filepath: Optional[str] = None) -> dict:
    """
    Load player currency, completed quests, and quest progress from XML.

    Returns a dict with keys:
        currency (int), completed_quests (set of str ids),
        quest_progress (dict id->int), quest_refresh_date (str YYYY-MM-DD),
        defeated_opponents (dict id->int), opponent_defeat_count (int)
    """
    if filepath is not None:
        path = filepath
    else:
        path = None
    default = {
        "currency": ECONOMY_CONFIG["starting_currency"],
        "completed_quests": set(),
        "quest_progress": {},
        "quest_refresh_date": str(date.today()),
        "tutorials": {},
        "tutorials_completed": False,
        "unlocked_items": set(),  # cosmetic item IDs (logos, icons, cardbacks, emojis)
        "defeated_opponents": {},  # opponent_id -> times_defeated
        "opponent_defeat_count": 0,  # total opponent defeats
        "current_icon": "",  # equipped player icon ID
        "current_cardback": "cb_default",  # equipped cardback ID, default always owned
        "current_click_effect": "",  # equipped click effect ID (empty = none, must purchase)
        "holo_tickets": 0,  # holo customization tickets (IAP placeholder)
        "repeatable_quests": {
            0: {"quest_id": "rep_win_1", "progress": 0},
            1: {"quest_id": "rep_play_1", "progress": 0},
            2: {"quest_id": "rep_mana_white", "progress": 0},
        },
        "inventory": {"silver_key": 1},  # item_id -> quantity  (e.g. "pack_standard": 5, "gift_redrose_b": 2)
        "active_tournament": None,  # None or dict with tournament state
        "heroine_affection": {},  # card_number -> {"progress": int, "rewards_claimed": set of int}
        "gift_bonanza_stats": {  # Gift Bonanza mini-game stats
            "games_played": 0,
            "games_paid": 0,
            "high_score": 0,
            "total_gifts_won": 0,
            "total_gifts_clicked": 0,
            "perfect_games": 0,
        },
        "secrets_unlocked": False,  # True after first secret completion
        "secrets": {},  # secret_id -> {"completed_times": int, "current_streak": int}
    }
    if path is not None and not os.path.exists(path):
        return default
    try:
        if path is not None:
            tree = ET.parse(path)
            root = tree.getroot()
        else:
            data = game_assets.read_progress_xml()
            if data is None:
                return default
            root = ET.fromstring(data)
            tree = ET.ElementTree(root)
        currency = int(root.findtext("currency", str(default["currency"])))
        refresh = root.findtext("quest_refresh_date", str(date.today()))

        completed = set()
        cq_node = root.find("completed_quests")
        if cq_node is not None:
            for q in cq_node.findall("quest"):
                completed.add(q.get("id", ""))

        progress = {}
        qp_node = root.find("quest_progress")
        if qp_node is not None:
            for q in qp_node.findall("quest"):
                qid = q.get("id", "")
                try:
                    progress[qid] = int(q.get("value", "0"))
                except ValueError:
                    progress[qid] = 0

        tutorials = {}
        tutorials_node = root.find("tutorials")
        if tutorials_node is not None:
            for t in tutorials_node.findall("tutorial"):
                tid = t.get("id", "")
                if not tid:
                    continue
                tutorial_completed = str(t.get("completed", "false")).lower() == "true"
                tutorials[tid] = {
                    "completed": tutorial_completed,
                    "completed_on": t.get("completed_on", ""),
                }

        tutorials_completed_text = root.findtext("tutorials_completed", "false")
        tutorials_completed = str(tutorials_completed_text).lower() == "true"

        # Load defeated opponents
        defeated_opponents = {}
        def_node = root.find("defeated_opponents")
        if def_node is not None:
            for opp in def_node.findall("opponent"):
                opp_id = opp.get("id", "")
                try:
                    defeated_opponents[opp_id] = int(opp.get("count", "1"))
                except ValueError:
                    defeated_opponents[opp_id] = 1

        opponent_defeat_count = int(root.findtext("opponent_defeat_count", "0"))

        # Load unlocked cosmetic items
        unlocked_items = set()
        ui_node = root.find("unlocked_items")
        if ui_node is not None:
            for item_el in ui_node.findall("item"):
                item_id = item_el.get("id", "")
                if item_id:
                    unlocked_items.add(item_id)

        # Load equipped icon
        current_icon = root.findtext("current_icon", "") or ""

        # Load equipped cardback
        current_cardback = root.findtext("current_cardback", "cb_default") or "cb_default"

        # Load equipped click effect
        current_click_effect = root.findtext("current_click_effect", "") or ""

        # Load trivia progress
        trivia_completed = []
        trivia_node = root.find("trivia_progress")
        if trivia_node is not None:
            for game_el in trivia_node.findall("game"):
                gid = game_el.get("id", "")
                is_game_completed = str(game_el.get("completed", "false")).lower() == "true"
                if gid and is_game_completed:
                    trivia_completed.append(gid)

        # Load repeatable quests
        repeatable_quests = load_default_repeatable_quests()
        rq_node = root.find("repeatable_quests")
        if rq_node is not None:
            for slot_el in rq_node.findall("slot"):
                try:
                    slot_idx = int(slot_el.get("id", "0"))
                    qid = slot_el.get("quest_id", "rep_win_1")
                    prog = int(slot_el.get("progress", "0"))
                    if slot_idx in (0, 1, 2):
                        repeatable_quests[slot_idx] = {"quest_id": qid, "progress": prog}
                except (ValueError, TypeError):
                    pass

        # Load holo tickets
        holo_tickets = int(root.findtext("holo_tickets", "0"))

        # Load inventory
        inventory = {}
        inv_node = root.find("inventory")
        if inv_node is not None:
            for item_el in inv_node.findall("item"):
                item_id = item_el.get("id", "")
                try:
                    qty = int(item_el.get("quantity", "0"))
                    if item_id and qty > 0:
                        inventory[item_id] = qty
                except (ValueError, TypeError):
                    pass

        # Load active tournament
        active_tournament = None
        tourney_node = root.find("active_tournament")
        if tourney_node is not None:
            try:
                active_tournament = json.loads(
                    tourney_node.findtext("data", "{}")
                )
            except Exception:
                active_tournament = None

        # Load heroine affection
        heroine_affection = {}
        aff_node = root.find("heroine_affection")
        if aff_node is not None:
            for h_el in aff_node.findall("heroine"):
                try:
                    card_num = int(h_el.get("card_number", "0"))
                    progress_pct = int(h_el.get("progress", "0"))
                    claimed_raw = h_el.get("rewards_claimed", "")
                    claimed_set = set()
                    if claimed_raw:
                        for token in claimed_raw.split(","):
                            token = token.strip()
                            if token:
                                try:
                                    claimed_set.add(int(token))
                                except ValueError:
                                    pass
                    if card_num > 0:
                        heroine_affection[card_num] = {
                            "progress": progress_pct,
                            "rewards_claimed": claimed_set,
                        }
                except (ValueError, TypeError):
                    pass


        # ── Migration: legacy default click effects (previously unlock_type='default')
        # Existing players who had ce_spark or ce_heart_rise already equipped should
        # keep them, even though they are now store-purchasable items.
        _LEGACY_DEFAULTS = {"ce_spark", "ce_heart_rise"}
        for _lid in _LEGACY_DEFAULTS:
            if _lid not in unlocked_items:
                unlocked_items.add(_lid)

        return {
            "currency": currency,
            "completed_quests": completed,
            "quest_progress": progress,
            "quest_refresh_date": refresh,
            "tutorials": tutorials,
            "tutorials_completed": tutorials_completed,
            "defeated_opponents": defeated_opponents,
            "opponent_defeat_count": opponent_defeat_count,
            "unlocked_items": unlocked_items,
            "trivia_completed": trivia_completed,
            "current_icon": current_icon,
            "current_cardback": current_cardback,
            "current_click_effect": current_click_effect,
            "holo_tickets": holo_tickets,
            "repeatable_quests": repeatable_quests,
            "inventory": inventory,
            "active_tournament": active_tournament,
            "heroine_affection": heroine_affection,
            "gift_bonanza_stats": _load_gift_bonanza_stats_from_xml(root),
            "secrets_unlocked": str(root.findtext("secrets_unlocked", "false")).lower() == "true",
            "secrets": _load_secrets_from_xml(root),
        }
    except Exception as e:
        print(f"[card_economy] Failed to load PlayerProgress: {e}")
        return default


def save_player_progress(progress: dict, filepath: Optional[str] = None) -> None:
    """
    Save player progress dict back to PlayerProgress.xml.

    Expects the same dict shape returned by load_player_progress().
    """
    if filepath is not None:
        save_path = filepath
    else:
        save_path = None
    try:
        root = ET.Element("player_progress")
        ET.SubElement(root, "currency").text = str(progress.get("currency", 0))
        ET.SubElement(root, "quest_refresh_date").text = str(
            progress.get("quest_refresh_date", date.today())
        )

        cq_node = ET.SubElement(root, "completed_quests")
        for qid in sorted(progress.get("completed_quests", [])):
            ET.SubElement(cq_node, "quest").set("id", qid)

        qp_node = ET.SubElement(root, "quest_progress")
        for qid, value in sorted(progress.get("quest_progress", {}).items()):
            el = ET.SubElement(qp_node, "quest")
            el.set("id", qid)
            el.set("value", str(value))

        tutorials_node = ET.SubElement(root, "tutorials")
        for tid, info in sorted(progress.get("tutorials", {}).items()):
            el = ET.SubElement(tutorials_node, "tutorial")
            el.set("id", str(tid))
            el.set("completed", "true" if bool(info.get("completed", False)) else "false")
            completed_on = info.get("completed_on", "")
            if completed_on:
                el.set("completed_on", str(completed_on))

        ET.SubElement(root, "tutorials_completed").text = (
            "true" if bool(progress.get("tutorials_completed", False)) else "false"
        )

        # Save defeated opponents
        def_node = ET.SubElement(root, "defeated_opponents")
        defeated_opps = progress.get("defeated_opponents", {})
        for opp_id, count in sorted(defeated_opps.items()):
            el = ET.SubElement(def_node, "opponent")
            el.set("id", str(opp_id))
            el.set("count", str(count))

        # Save equipped icon
        ET.SubElement(root, "current_icon").text = str(progress.get("current_icon", ""))

        # Save equipped cardback
        ET.SubElement(root, "current_cardback").text = str(progress.get("current_cardback", "cb_default"))

        # Save equipped click effect
        ET.SubElement(root, "current_click_effect").text = str(progress.get("current_click_effect", ""))

        # Save holo tickets
        ET.SubElement(root, "holo_tickets").text = str(progress.get("holo_tickets", 0))

        # Save unlocked cosmetic items
        ui_node = ET.SubElement(root, "unlocked_items")
        for item_id in sorted(progress.get("unlocked_items", set())):
            ET.SubElement(ui_node, "item").set("id", item_id)

        # Save repeatable quests
        rq_node = ET.SubElement(root, "repeatable_quests")
        rq_data = progress.get("repeatable_quests", load_default_repeatable_quests())
        for slot_idx in sorted(rq_data.keys()):
            slot_data = rq_data[slot_idx]
            el = ET.SubElement(rq_node, "slot")
            el.set("id", str(slot_idx))
            el.set("quest_id", str(slot_data.get("quest_id", "rep_win_1")))
            el.set("progress", str(slot_data.get("progress", 0)))

        # Save trivia progress
        trivia_node = ET.SubElement(root, "trivia_progress")
        trivia_completed = set(progress.get("trivia_completed", []))
        for gid in sorted(_TRIVIA_GAME_IDS):
            el = ET.SubElement(trivia_node, "game")
            el.set("id", gid)
            el.set("completed", "true" if gid in trivia_completed else "false")

        # Compute total defeat count from defeated_opponents sum
        total_defeats = sum(defeated_opps.values())
        ET.SubElement(root, "opponent_defeat_count").text = str(total_defeats)

        # Save inventory
        inv_node = ET.SubElement(root, "inventory")
        inventory = progress.get("inventory", {})
        for item_id, qty in sorted(inventory.items()):
            if qty > 0:
                el = ET.SubElement(inv_node, "item")
                el.set("id", str(item_id))
                el.set("quantity", str(qty))

        # Save active tournament
        tourney = progress.get("active_tournament")
        if tourney is not None:
            tourney_node = ET.SubElement(root, "active_tournament")
            ET.SubElement(tourney_node, "data").text = json.dumps(tourney)

        # Save heroine affection
        aff_data = progress.get("heroine_affection", {})
        if aff_data:
            aff_node = ET.SubElement(root, "heroine_affection")
            for card_num in sorted(aff_data.keys()):
                info = aff_data[card_num]
                el = ET.SubElement(aff_node, "heroine")
                el.set("card_number", str(card_num))
                el.set("progress", str(info.get("progress", 0)))
                claimed = info.get("rewards_claimed", set())
                if claimed:
                    el.set("rewards_claimed", ",".join(str(c) for c in sorted(claimed)))

        # Save Gift Bonanza stats
        gb_stats = progress.get("gift_bonanza_stats", {})
        if gb_stats:
            gb_node = ET.SubElement(root, "gift_bonanza_stats")
            ET.SubElement(gb_node, "games_played").text = str(gb_stats.get("games_played", 0))
            ET.SubElement(gb_node, "games_paid").text = str(gb_stats.get("games_paid", 0))
            ET.SubElement(gb_node, "high_score").text = str(gb_stats.get("high_score", 0))
            ET.SubElement(gb_node, "total_gifts_won").text = str(gb_stats.get("total_gifts_won", 0))
            ET.SubElement(gb_node, "total_gifts_clicked").text = str(gb_stats.get("total_gifts_clicked", 0))
            ET.SubElement(gb_node, "perfect_games").text = str(gb_stats.get("perfect_games", 0))

        # Save secrets progress
        ET.SubElement(root, "secrets_unlocked").text = (
            "true" if bool(progress.get("secrets_unlocked", False)) else "false"
        )
        secrets_node = ET.SubElement(root, "secrets")
        for secret_id, data in sorted(progress.get("secrets", {}).items()):
            el = ET.SubElement(secrets_node, "secret")
            el.set("id", secret_id)
            el.set("completed_times", str(data.get("completed_times", 0)))
            el.set("current_streak", str(data.get("current_streak", 0)))

        tree = ET.ElementTree(root)
        ET.indent(tree, space="    ")
        if save_path is not None:
            tree.write(save_path, encoding="utf-8", xml_declaration=True)
        else:
            import io
            buf = io.BytesIO()
            tree.write(buf, encoding="utf-8", xml_declaration=True)
            game_assets.write_progress_xml(buf.getvalue())
    except Exception as e:
        print(f"[card_economy] Failed to save PlayerProgress: {e}")


def add_currency(amount: int, filepath: Optional[str] = None) -> int:
    """Add (or subtract) currency. Returns new balance."""
    progress = load_player_progress(filepath)
    progress["currency"] = max(0, progress["currency"] + amount)
    save_player_progress(progress, filepath)
    # Track cumulative currency earned for the currency_earned quest category
    if amount > 0:
        try:
            increment_quest_progress("currency_earned", amount)
        except Exception:
            pass  # safe to ignore during early init
    return progress["currency"]


def get_currency(filepath: Optional[str] = None) -> int:
    """Return current currency balance."""
    return load_player_progress(filepath)["currency"]


def mark_opponent_defeated(opponent_id: int, filepath: Optional[str] = None) -> dict:
    """
    Record that player defeated an opponent. Updates defeat count, quest progress,
    and returns the updated defeated_opponents dict.
    """
    progress = load_player_progress(filepath)
    opp_id_str = str(opponent_id)
    defeated = progress.get("defeated_opponents", {})
    defeated[opp_id_str] = defeated.get(opp_id_str, 0) + 1
    progress["defeated_opponents"] = defeated
    save_player_progress(progress, filepath)
    
    # Also increment the defeat_opponents quest progress for new quests
    try:
        increment_quest_progress("defeat_opponents", 1)
    except ImportError:
        pass  # increment_quest_progress may not be available during early initialization
    
    return defeated


# ============================================================================
# OPPONENT BATCH PROGRESSION HELPERS
# ============================================================================


def _load_batch_mapping() -> dict[int, int]:
    """Return dict mapping opponent_id -> batch number from ai_opponents.json."""
    try:
        raw = game_assets.ai_opponents_bytes()
        data = json.loads(raw)
        return {o["id"]: o.get("batch", 1) for o in data.get("opponents", [])}
    except Exception as e:
        print(f"[card_economy] Failed to load batch mapping: {e}")
        return {}


def get_batch_for_opponent(opponent_id: int) -> int:
    """Return the batch number (1-indexed) for a given opponent ID.
    Defaults to 1 if the opponent is not found in the batch mapping."""
    mapping = _load_batch_mapping()
    return mapping.get(opponent_id, 1)


def get_opponents_in_batch(batch: int) -> list[int]:
    """Return a list of opponent IDs belonging to the specified batch number."""
    mapping = _load_batch_mapping()
    return sorted([oid for oid, b in mapping.items() if b == batch])


def _get_total_batches() -> int:
    """Return the total number of batches in the opponents file."""
    mapping = _load_batch_mapping()
    if not mapping:
        return 1
    return max(mapping.values())


def is_batch_complete(batch: int, filepath: Optional[str] = None) -> bool:
    """Return True if every opponent in the given batch has been defeated at least once."""
    progress = load_player_progress(filepath)
    defeated = progress.get("defeated_opponents", {})
    opps = get_opponents_in_batch(batch)
    if not opps:
        return False
    return all(defeated.get(str(oid), 0) >= 1 for oid in opps)


def is_batch_unlocked(batch: int, filepath: Optional[str] = None) -> bool:
    """Return True if the batch is unlocked.
    Batch 1 is always unlocked; batch N is unlocked when all opponents
    in batch N-1 have been defeated at least once."""
    if batch <= 1:
        return True
    return is_batch_complete(batch - 1, filepath)


def get_current_batch(filepath: Optional[str] = None) -> int:
    """Return the highest batch number that is fully unlocked.
    Batches beyond this are locked (batch 1 is always available).
    Returns 1 if only the first batch is unlocked."""
    batch = 1
    max_batch = _get_total_batches()
    while batch <= max_batch and is_batch_unlocked(batch, filepath):
        batch += 1
    return batch - 1


def is_opponent_unlocked(opponent_id: int, filepath: Optional[str] = None) -> bool:
    """
    Check if an opponent is unlocked based on batch progression.
    Opponent is unlocked if all opponents in the PREVIOUS batch have been
    defeated at least once.  Batch 1 is always unlocked.
    """
    batch = get_batch_for_opponent(opponent_id)
    if batch <= 1:
        return True
    return is_batch_complete(batch - 1, filepath)


# First-defeat bonus by difficulty tier.
FIRST_DEFEAT_BONUSES = {
    "easy": 100,
    "intermediate": 250,
    "hard": 500,
}


def get_first_defeat_bonus(difficulty: str) -> int:
    """Return the one-time bonus currency for first-time defeat at this difficulty.
    Falls back to 100 for unknown difficulties."""
    return FIRST_DEFEAT_BONUSES.get(difficulty, 100)


# ============================================================================
# MATCH ITEM ROLL — Random gift/pack drop after AI match wins
# ============================================================================

MATCH_ITEM_RATES = {
    "pack_standard": 0.15,
    "gift_tier_1": 0.07,
    "gift_tier_2": 0.03,
    "gift_tier_3_hard": 0.02,  # additional for hard opponents
}


def _get_deck_heroine_vibes(deck: dict) -> set:
    """Extract the set of primary mana colour vibes from heroines in the deck.

    Args:
        deck: A deck dict with a ``cards`` list (from load_player_decks).

    Returns:
        Set of vibe strings e.g. ``{"pink", "black", "white"}``.
        Returns an empty set if the deck has no heroines or no cards.
    """
    from gifts_data import HEROINE_VIBES
    cards = deck.get("cards", [])
    if not cards:
        return set()
    vibes: set = set()
    for entry in cards:
        try:
            card_num = int(entry.get("card_number", 0))
        except (ValueError, TypeError):
            continue
        if card_num <= 0:
            continue
        vibe = HEROINE_VIBES.get(card_num)
        if vibe:
            vibes.add(vibe)
    return vibes


def _pick_vibe_matched_gift(pool: list, deck: dict) -> Optional[dict]:
    """Pick a gift vibe-matched to the deck's heroines, or random fallback.

    1. Collect heroine vibes from the deck.
    2. Filter the pool to gifts whose ``vibe`` matches any heroine vibe.
    3. If matches exist → pick randomly from filtered pool.
    4. If no match → pick randomly from the full pool (fallback).

    Returns ``None`` only when the pool is empty.
    """
    if not pool:
        return None
    vibes = _get_deck_heroine_vibes(deck)
    if vibes:
        matching = [g for g in pool if g.get("vibe") in vibes]
        if matching:
            return random.choice(matching)
    return random.choice(pool)


def roll_match_item(deck: dict, opponent: dict) -> Optional[dict]:
    """Roll for a random item reward after winning an AI match.

    Drop rates (from ``MATCH_ITEM_RATES``):
      - Pack: 15%
      - T1 gift: 7%
      - T2 gift: 3%
      - T3 gift: +2% (hard difficulty only)
      - Nothing: 73-75%

    Gifts are vibe-matched to the heroines in the player's deck.

    Args:
        deck: Player's deck dict (must have a ``cards`` list).
        opponent: Opponent dict from ``ai_opponents.json``.

    Returns:
        ``None`` if no item is awarded, or a dict:
        ``{"item_id": str, "quantity": 1, "item_name": str, "tier": int}``
    """
    from gifts_data import GIFTS_BY_TIER

    difficulty = opponent.get("difficulty", "easy")
    roll = random.random()
    cum = 0.0

    # --- Pack (15%) ---
    cum += MATCH_ITEM_RATES["pack_standard"]
    if roll < cum:
        return {
            "item_id": "pack_standard",
            "quantity": 1,
            "item_name": "Card Pack",
            "tier": 0,
        }

    # --- Tier 1 gift (7%) ---
    cum += MATCH_ITEM_RATES["gift_tier_1"]
    if roll < cum:
        pool = GIFTS_BY_TIER.get(1, [])
        gift = _pick_vibe_matched_gift(pool, deck)
        if gift:
            return {
                "item_id": gift["id"],
                "quantity": 1,
                "item_name": gift["name"],
                "tier": 1,
            }
        return None

    # --- Tier 2 gift (3%) ---
    cum += MATCH_ITEM_RATES["gift_tier_2"]
    if roll < cum:
        pool = GIFTS_BY_TIER.get(2, [])
        gift = _pick_vibe_matched_gift(pool, deck)
        if gift:
            return {
                "item_id": gift["id"],
                "quantity": 1,
                "item_name": gift["name"],
                "tier": 2,
            }
        return None

    # --- Tier 3 gift — hard only (+2%) ---
    if difficulty == "hard":
        cum += MATCH_ITEM_RATES["gift_tier_3_hard"]
        if roll < cum:
            pool = GIFTS_BY_TIER.get(3, [])
            gift = _pick_vibe_matched_gift(pool, deck)
            if gift:
                return {
                    "item_id": gift["id"],
                    "quantity": 1,
                    "item_name": gift["name"],
                    "tier": 3,
                }
            return None

    # --- Nothing ---
    return None


# ============================================================================
# GOLDEN KEY / SLOT MACHINE — Spin wheel & key drop
# ============================================================================

KEY_DROP_RATE = 0.05  # 5% chance per single-player win

# Legacy SPIN_ITEM_RATES kept for backward compatibility (spin_the_wheel fallback)
SPIN_ITEM_RATES = {
    "gift_tier_1": 0.40,    # 40% — T1 Lucky Gift
    "pack_standard": 0.30,  # 30% — standard 7-card pack
    "gift_tier_2": 0.15,    # 15% — T2 Lucky Gift
    "gift_tier_3": 0.10,    # 10% — T3 Lucky Gift
    "heroine": 0.05,        # 5%  — random heroine card + 10 affection
}

# Expanded Golden Key prize table (10 tiers, ascending rarity, sum=100%)
GOLDEN_KEY_PRIZE_RATES = [
    # (item_id, quantity, item_name, rate, icon_path_override)
    ("pack_standard",        1,  "1 Pack",              0.19, game_assets.resolve_media_path(game_assets.resolve_media_path("card_art/emojis/inv_pack.png"))),
    ("silver_key",           1,  "Silver Key",          0.17, game_assets.resolve_media_path(game_assets.resolve_media_path("card_art/emojis/inv_silverkey.png"))),
    ("pack_2",               2,  "2 Packs",             0.13, "card_art/emojis/inv_pack.png"),
    ("gift_tier_1",          1,  "T1 Lucky Gift",       0.12, None),  # icon resolved dynamically
    ("gift_tier_2",          1,  "T2 Lucky Gift",       0.09, None),
    ("pack_5",               5,  "5 Packs",             0.07, "card_art/emojis/inv_pack.png"),
    ("clickfx_ticket",       1,  "Click-FX Ticket",     0.05, game_assets.resolve_media_path(game_assets.resolve_media_path("card_art/emojis/inv_clickfxtix.png"))),
    ("pack_10",             10,  "10 Packs",            0.04, "card_art/emojis/inv_pack.png"),
    ("mixer_bundle_ticket",  1,  "Mixer Bundle Ticket", 0.05, game_assets.resolve_media_path(game_assets.resolve_media_path("card_art/emojis/inv_mixerticket.png"))),
    ("gift_tier_3",          1,  "T3 Lucky Gift",       0.04, None),
    ("heroine",              1,  "Heroine +10 Aff",     0.03, game_assets.resolve_media_path(game_assets.resolve_media_path("card_art/icons/Serena_Icon.png"))),
    ("material_roll",        1,  "Crafting Materials",  0.02, None),
]

# Silver Key reel strips — 3 reels × 20 positions each
# Symbol codes: P=PACK, G=GIFT, K=KEY, M=MIXER, H=HERO
SILVER_KEY_REEL_STRIPS = [
    # Reel 0 (Left) — PACK-heavy: 11P, 4G, 2K, 1M, 1H, 1C
    ["P"]*11 + ["G"]*4 + ["K"]*2 + ["M"] + ["H"] + ["C"],
    # Reel 1 (Middle) — balanced: 9P, 4G, 3K, 2M, 1H, 1C
    ["P"]*9 + ["G"]*4 + ["K"]*3 + ["M"]*2 + ["H"] + ["C"],
    # Reel 2 (Right) — GIFT/PACK balanced: 9P, 5G, 2K, 2M, 1H, 1C
    ["P"]*9 + ["G"]*5 + ["K"]*2 + ["M"]*2 + ["H"] + ["C"],
]

# Silver Key symbol → icon mapping
SILVER_KEY_SYMBOL_ICONS = {
    "P": "card_art/emojis/inv_pack.png",
    "G": game_assets.resolve_media_path("card_art/emojis/inv_gift (32).png"),  # placeholder, replaced on reveal
    "K": "card_art/emojis/inv_silverkey.png",
    "M": "card_art/emojis/inv_mixerticket.png",
    "H": "card_art/icons/Serena_Icon.png",
    "C": "card_art/emojis/inv_clickfxtix.png",
}

# Silver Key payline table — checked in priority order: 3-of-a-kind → 2-of-a-kind
# Each entry: (symbol, count_needed, prize dict)
_SILVER_KEY_PAYLINE = [
    # 3-of-a-kind (highest priority)
    ("P", 3, {"item_id": "pack_standard", "quantity": 2, "item_name": "2 Card Packs", "tier": 0,
              "icon_path": "card_art/emojis/inv_pack.png"}),
    ("G", 3, {"item_id": "gift_tier_3", "quantity": 1, "item_name": "T3 Lucky Gift", "tier": 3, "icon_path": None}),
    ("K", 3, {"item_id": "golden_key", "quantity": 1, "item_name": "Golden Key", "tier": 0,
              "icon_path": game_assets.resolve_media_path(game_assets.resolve_media_path("card_art/emojis/inv_goldenkey.png"))}),
    ("M", 3, {"item_id": "mixer_bundle_ticket", "quantity": 1, "item_name": "Mixer Bundle Ticket", "tier": 0,
              "icon_path": "card_art/emojis/inv_mixerticket.png"}),
    ("C", 3, {"item_id": "inv_clickfxtix", "quantity": 1, "item_name": "Click-FX Ticket", "tier": 0,
              "icon_path": "card_art/emojis/inv_clickfxtix.png"}),
    ("H", 3, {"item_id": "heroine", "quantity": 1, "item_name": "Random Heroine +10 Affection", "tier": 4,
              "icon_path": "card_art/icons/Serena_Icon.png"}),
    # 2-of-a-kind
    ("P", 2, {"item_id": "pack_standard", "quantity": 1, "item_name": "1 Card Pack", "tier": 0,
              "icon_path": "card_art/emojis/inv_pack.png"}),
    ("G", 2, {"item_id": "gift_tier_1or2", "quantity": 1, "item_name": "Lucky Gift", "tier": 0, "icon_path": None}),
    ("K", 2, {"item_id": "silver_key", "quantity": 1, "item_name": "Silver Key", "tier": 0,
              "icon_path": "card_art/emojis/inv_silverkey.png"}),
    ("M", 2, {"item_id": "pack_standard", "quantity": 2, "item_name": "2 Card Packs", "tier": 0,
              "icon_path": "card_art/emojis/inv_pack.png"}),
    ("H", 2, {"item_id": "pack_standard", "quantity": 5, "item_name": "5 Card Packs", "tier": 0,
              "icon_path": "card_art/emojis/inv_pack.png"}),
    ("C", 2, {"item_id": "material_roll", "quantity": 1, "item_name": "Crafting Materials", "tier": 0,
              "icon_path": None}),
]


def _pick_random_heroine_for_spin() -> Optional[dict]:
    """Pick a random heroine card from card_db.xml for the spin wheel.

    Returns:
        ``{"card_number": int, "name": str}`` or ``None`` if no heroines found.
    """
    try:
        root = ET.fromstring(game_assets.card_db_bytes())
        heroines = []
        for card in root.findall("card"):
            if card.findtext("card_type", "").upper() == "HEROINE":
                try:
                    cn = int(card.findtext("card_number", "0"))
                    name = card.findtext("name", f"Card {cn:03d}")
                    heroines.append({"card_number": cn, "name": name})
                except (ValueError, TypeError):
                    pass
        if not heroines:
            return None
        return random.choice(heroines)
    except Exception as e:
        print(f"[card_economy] Failed to pick random heroine: {e}")
        return None


def spin_golden_key() -> dict:
    """Roll the Golden Key slot machine and return the prize.

    Expanded 10-tier prize table (ascending rarity):
      - 1 Pack: 22%
      - Silver Key: 18%
      - 2 Packs: 13%
      - T1 Lucky Gift: 13%
      - T2 Lucky Gift: 9%
      - 5 Packs: 7%
      - 10 Packs: 5%
      - Mixer Bundle Ticket: 5%
      - T3 Lucky Gift: 5%
      - Random Heroine +10 Affection: 3%

    Returns a dict:
        ``{"item_id": str, "quantity": int, "item_name": str,
          "tier": int, "icon_path": str}``
    """
    roll = random.random()
    cum = 0.0

    for item_id, quantity, item_name, rate, icon_override in GOLDEN_KEY_PRIZE_RATES:
        cum += rate
        if roll >= cum:
            continue

        # Determine icon path
        icon_path = icon_override

        if item_id.startswith("gift_tier"):
            try:
                tier_num = int(item_id.split("_")[-1])
            except (ValueError, IndexError):
                tier_num = 1
            if tier_num == 1:
                idx = random.randint(1, 31)
                item_id = f"gift_tier1_{idx}"
            elif tier_num == 2:
                idx = random.randint(32, 61)
                item_id = f"gift_tier2_{idx}"
            else:
                idx = random.randint(62, 91)
                item_id = f"gift_tier3_{idx}"
            icon_path = game_assets.resolve_media_path(f"card_art/emojis/inv_gift ({idx}).png")
            tier = tier_num
        elif item_id == "heroine":
            heroine = _pick_random_heroine_for_spin()
            if heroine:
                item_id = f"heroine_{heroine['card_number']}"
                item_name = heroine["name"]
                tier = 4
            else:
                # Fallback: pack if no heroines available
                item_id = "pack_standard"
                quantity = 1
                item_name = "Card Pack"
                tier = 0
                icon_path = "card_art/emojis/inv_pack.png"
            if not icon_path:
                icon_path = "card_art/icons/Serena_Icon.png"
        elif item_id == "clickfx_ticket":
            return {
                "item_id": "inv_clickfxtix",
                "quantity": 1,
                "item_name": "Click-FX Ticket",
                "tier": 0,
                "icon_path": "card_art/emojis/inv_clickfxtix.png",
            }
        elif item_id == "material_roll":
            import crafting
            import crafting_loader
            rolled = crafting.roll_materials()
            ordered = crafting.sort_materials(rolled)
            first_id = next(iter(ordered), "")
            return {
                "item_id": "material_roll",
                "quantity": sum(ordered.values()),
                "item_name": crafting.format_roll(rolled).replace("Materials: ", ""),
                "tier": 0,
                "icon_path": crafting_loader.icon_path(first_id),
                "materials": ordered,
            }
        elif item_id == "pack_2":
            item_id = "pack_standard"
            tier = 0
        elif item_id == "pack_5":
            item_id = "pack_standard"
            tier = 0
        elif item_id == "pack_10":
            item_id = "pack_standard"
            tier = 0
        else:
            tier = 0
            if not icon_path:
                icon_path = "card_art/emojis/inv_pack.png"

        return {
            "item_id": item_id,
            "quantity": quantity,
            "item_name": item_name,
            "tier": tier,
            "icon_path": icon_path,
        }

    # Should never reach here, but fallback to pack
    return {
        "item_id": "pack_standard",
        "quantity": 1,
        "item_name": "Card Pack",
        "tier": 0,
        "icon_path": "card_art/emojis/inv_pack.png",
    }


def spin_silver_key() -> dict:
    """Roll the Silver Key slot machine using weighted reel-strip math.

    Each of 3 reels independently picks a random stop position (0–19).
    The 3-symbol combination is looked up against the payline table.

    Returns a dict:
        ``{"item_id": str, "quantity": int, "item_name": str,
          "tier": int, "icon_path": str, "is_win": bool,
          "reel_stops": [int, int, int], "reel_symbols": [str, str, str]}``
    """
    # Pick random stop positions
    reel_stops = [random.randrange(20) for _ in range(3)]

    # Look up symbols
    symbols = [
        SILVER_KEY_REEL_STRIPS[r][reel_stops[r]]
        for r in range(3)
    ]

    # Check payline: 3-of-a-kind first, then 2-of-a-kind, by priority order
    # Count occurrences of each symbol
    counts = {"P": 0, "G": 0, "K": 0, "M": 0, "H": 0, "C": 0}
    for s in symbols:
        if s in counts:
            counts[s] += 1

    # Find the best match by priority
    for sym, needed, prize in _SILVER_KEY_PAYLINE:
        if counts.get(sym, 0) >= needed:
            result = dict(prize)  # copy
            result["is_win"] = True
            result["reel_stops"] = reel_stops
            result["reel_symbols"] = symbols

            # Handle gift_tier_1or2 sub-roll (2× GIFT): 7% T1, 4% T2
            if result["item_id"] == "gift_tier_1or2":
                sub_roll = random.random()
                if sub_roll < 7.0 / 11.0:
                    idx = random.randint(1, 31)
                    result["item_id"] = f"gift_tier1_{idx}"
                    result["item_name"] = "T1 Lucky Gift"
                    result["tier"] = 1
                    result["icon_path"] = f"card_art/emojis/inv_gift ({idx}).png"
                else:
                    idx = random.randint(32, 61)
                    result["item_id"] = f"gift_tier2_{idx}"
                    result["item_name"] = "T2 Lucky Gift"
                    result["tier"] = 2
                    result["icon_path"] = f"card_art/emojis/inv_gift ({idx}).png"

            # Handle gift_tier_3 icon
            if result["item_id"] == "gift_tier_3":
                idx = random.randint(62, 91)
                result["item_id"] = f"gift_tier3_{idx}"
                result["icon_path"] = f"card_art/emojis/inv_gift ({idx}).png"

            # Handle heroine
            if result["item_id"] == "heroine":
                heroine = _pick_random_heroine_for_spin()
                if heroine:
                    result["item_id"] = f"heroine_{heroine['card_number']}"
                    result["item_name"] = heroine["name"]
                if not result.get("icon_path"):
                    result["icon_path"] = "card_art/icons/Serena_Icon.png"

            # Handle material roll
            if result["item_id"] == "material_roll":
                import crafting
                import crafting_loader
                rolled = crafting.roll_materials()
                ordered = crafting.sort_materials(rolled)
                first_id = next(iter(ordered), "")
                result["materials"] = ordered
                result["quantity"] = sum(ordered.values())
                result["item_name"] = crafting.format_roll(rolled).replace("Materials: ", "")
                result["icon_path"] = crafting_loader.icon_path(first_id)

            return result

    # No match
    return {
        "item_id": "nothing",
        "quantity": 0,
        "item_name": "Nothing",
        "tier": 0,
        "icon_path": "",
        "is_win": False,
        "reel_stops": reel_stops,
        "reel_symbols": symbols,
    }


# Legacy wrapper for backward compatibility
def spin_the_wheel() -> dict:
    """Legacy wrapper — delegates to spin_golden_key().

    Kept for backward compatibility with any code that still calls
    spin_the_wheel() directly (though the new code should use spin_golden_key()).
    """
    return spin_golden_key()


def get_match_rewards_summary(opponent: dict) -> dict:
    """Return a dict with reward breakdown for displaying in the detail popup.

    Returns:
        {
            "win_base": int,
            "heroine_bonus_per": int,
            "heroine_count": int,
            "max_win_total": int,
            "loss_total": int,
            "first_defeat_bonus": int,  # only if not yet defeated
            "already_defeated": bool,
        }
    """
    config = ECONOMY_CONFIG["match_rewards"]
    deck_id = opponent.get("deck_id", "")
    heroines = get_deck_heroines(deck_id)
    heroine_count = len(heroines)
    return {
        "win_base": config["win_base"],
        "heroine_bonus_per": config["heroine_bonus"],
        "heroine_count": heroine_count,
        "max_win_total": config["win_base"] + heroine_count * config["heroine_bonus"],
        "loss_total": config["loss_base"],
        "first_defeat_bonus": get_first_defeat_bonus(opponent.get("difficulty", "easy")),
        "already_defeated": get_defeated_count(opponent.get("id", 0)) > 0,
    }


def get_deck_heroines(deck_id: str) -> list[int]:
    """Return heroine card numbers from a deck in default_decks.xml.

    Derives the heroine list from the deck XML (checking each card's type in
    the merged multi-set DB) rather than hardcoding a SET1 number range,
    keeping a single source of truth for deck contents. Returns bare card
    numbers for backward compatibility with reward/affection callers.
    """
    if not deck_id:
        return []
    try:
        type_lookup = _load_card_type_lookup()
        root = ET.fromstring(game_assets.default_decks_bytes())
        for deck in root.findall("deck"):
            if deck.get("deck_id") == deck_id:
                heroines = []
                for card_el in deck.findall("card"):
                    try:
                        cn = int(card_el.get("card_number", "0"))
                        ctype = type_lookup.get(cn, "")
                        if ctype == "HEROINE":
                            heroines.append(cn)
                    except (ValueError, TypeError):
                        pass
                return heroines
    except Exception as e:
        print(f"[card_economy] Failed to load heroines for deck {deck_id}: {e}")
    return []


def get_defeated_count(opponent_id: int, filepath: Optional[str] = None) -> int:
    """Return how many times a specific opponent has been defeated."""
    progress = load_player_progress(filepath)
    opp_id_str = str(opponent_id)
    return progress.get("defeated_opponents", {}).get(opp_id_str, 0)


# ============================================================================
# REGION PROGRESSION HELPERS — World map find-opponent
# ============================================================================

# Canonical unlock order for the 7 regions of the Opal Continent.
# Region 1 (whisperwood) is always unlocked.
REGION_ORDER = [
    "whisperwood",
    "moonlit_archives",
    "radiant_courts",
    "shadowbound_sanctum",
    "sapphire_coast",
    "verdant_choir",
    "ember_markets",
]

# Display names shown on the World Preview and Region Map screens.
REGION_DISPLAY_NAMES = {
    "whisperwood": "The Whisperwood",
    "moonlit_archives": "The Moonlit Archives",
    "radiant_courts": "The Radiant Courts",
    "shadowbound_sanctum": "The Shadowbound Sanctum",
    "sapphire_coast": "The Sapphire Coast",
    "verdant_choir": "The Verdant Choir",
    "ember_markets": "The Ember Markets",
}


def _load_region_mapping() -> dict[str, str]:
    """Return dict mapping opponent_id (str) -> region_id from ai_opponents.json.

    Falls back to 'whisperwood' for any opponent missing a region field.
    """
    try:
        raw = game_assets.ai_opponents_bytes()
        data = json.loads(raw)
        return {str(o["id"]): (o.get("region") or "whisperwood") for o in data.get("opponents", [])}
    except Exception as e:
        print(f"[card_economy] Failed to load region mapping: {e}")
        return {}


def _load_boss_powers() -> dict[str, str]:
    """Return dict mapping opponent_id (str) -> boss power name.

    Only opponents flagged ``is_boss`` with a non-empty ``boss_power``
    appear, so ordinary opponents never shadow the player's own power.
    """
    try:
        raw = game_assets.ai_opponents_bytes()
        data = json.loads(raw)
        return {
            str(o["id"]): o["boss_power"]
            for o in data.get("opponents", [])
            if o.get("is_boss") and o.get("boss_power")
        }
    except Exception as e:
        print(f"[card_economy] Failed to load boss powers: {e}")
        return {}


def boss_power_for_opponent(opponent_id: int) -> str | None:
    """Deck Power key for a boss opponent, or None for a normal opponent."""
    if opponent_id is None:
        return None
    return _load_boss_powers().get(str(opponent_id))


def is_boss_opponent(opponent_id: int) -> bool:
    """Whether this opponent is a regional boss (it carries a boss power)."""
    return boss_power_for_opponent(opponent_id) is not None

def get_region_for_opponent(opponent_id: int) -> str:
    """Return the region_id for a given opponent ID.

    Defaults to 'whisperwood' (the first region) if the opponent is not found
    or has no region field. Logs a warning for missing opponents.
    """
    mapping = _load_region_mapping()
    opp_id_str = str(opponent_id)
    if opp_id_str not in mapping:
        print(f"[card_economy] Opponent {opponent_id} not found in ai_opponents.json; defaulting to whisperwood")
        return "whisperwood"
    return mapping[opp_id_str]


def get_opponents_in_region(region_id: str) -> list[int]:
    """Return a sorted list of opponent IDs belonging to the specified region.

    Returns an empty list for unknown region IDs.
    """
    if region_id not in REGION_ORDER:
        return []
    mapping = _load_region_mapping()
    return sorted(int(oid) for oid, rid in mapping.items() if rid == region_id)


def is_region_complete(region_id: str, filepath: Optional[str] = None) -> bool:
    """Return True if every opponent in the given region has been defeated at least once.

    Unknown region IDs return False.
    """
    if region_id not in REGION_ORDER:
        return False
    progress = load_player_progress(filepath)
    defeated = progress.get("defeated_opponents", {})
    opps = get_opponents_in_region(region_id)
    if not opps:
        return False
    return all(defeated.get(str(oid), 0) >= 1 for oid in opps)


def is_region_unlocked(region_id: str, filepath: Optional[str] = None) -> bool:
    """Return True if the region is unlocked.

    Region 1 (whisperwood) is always unlocked. Region N is unlocked when every
    opponent in region N-1 has been defeated at least once.

    Unknown region IDs return False.
    """
    if region_id not in REGION_ORDER:
        return False
    if region_id == REGION_ORDER[0]:
        return True
    idx = REGION_ORDER.index(region_id)
    previous_region = REGION_ORDER[idx - 1]
    return is_region_complete(previous_region, filepath)


def get_region_progress(region_id: str, filepath: Optional[str] = None) -> tuple[int, int]:
    """Return (defeated_count, total_count) for the given region.

    Useful for rendering "X/Y defeated" labels.
    """
    if region_id not in REGION_ORDER:
        return (0, 0)
    progress = load_player_progress(filepath)
    defeated = progress.get("defeated_opponents", {})
    opps = get_opponents_in_region(region_id)
    total = len(opps)
    defeated_count = sum(1 for oid in opps if defeated.get(str(oid), 0) >= 1)
    return (defeated_count, total)


def is_all_tutorials_complete(required_ids: list[str], filepath: Optional[str] = None) -> bool:
    """Return True when every tutorial id in required_ids is marked completed."""
    if not required_ids:
        return True
    progress = load_player_progress(filepath)
    tutorials = progress.get("tutorials", {})
    for tutorial_id in required_ids:
        info = tutorials.get(tutorial_id, {})
        if not bool(info.get("completed", False)):
            return False
    return True


def mark_tutorial_complete(tutorial_id: str, filepath: Optional[str] = None) -> None:
    """Mark a tutorial section as completed and persist the update."""
    if not tutorial_id:
        return
    progress = load_player_progress(filepath)
    tutorials = progress.get("tutorials", {})
    tutorials[tutorial_id] = {
        "completed": True,
        "completed_on": str(date.today()),
    }
    progress["tutorials"] = tutorials
    progress["tutorials_completed"] = bool(progress.get("tutorials_completed", False))
    save_player_progress(progress, filepath)


def reset_tutorial_progress(filepath: Optional[str] = None) -> None:
    """Reset tutorial completion state (useful for QA/testing)."""
    progress = load_player_progress(filepath)
    progress["tutorials"] = {}
    progress["tutorials_completed"] = False
    save_player_progress(progress, filepath)


# ============================================================================
# COLLECTION / QUEST PROGRESS HELPERS
# ============================================================================


def _load_card_type_lookup(card_db_path: Optional[str] = None) -> dict:
    """Return card_number -> card_type lookup (SET1-first) from all sets.

    Legacy flat keying is preserved for backward compatibility: when the same
    number exists in multiple sets, the FIRST set (SET1) wins — matching the
    ``by_number`` semantics of the multi-set loader.
    """
    lookup = {}
    try:
        if card_db_path is not None:
            roots = [ET.parse(card_db_path).getroot()]
        else:
            roots = []
            from net.card_db_loader import SET_DB_FILES
            for _set_id, _file_name in SET_DB_FILES:
                try:
                    roots.append(ET.fromstring(game_assets.card_db_bytes(_file_name)))
                except Exception:
                    pass
        for root in roots:
            for card in root.findall("card"):
                number = _safe_int(card.findtext("card_number", "0"), 0)
                ctype = (card.findtext("card_type", "") or "").upper()
                if number > 0 and number not in lookup:
                    lookup[number] = ctype
    except Exception as e:
        print(f"[card_economy] Failed to load card types: {e}")
    return lookup


def _load_card_type_lookup_by_set(card_db_path: Optional[str] = None) -> dict:
    """Return ``(set_id, card_number) -> card_type`` lookup from all sets.

    Set-aware variant used wherever ownership/copy rules must distinguish
    cards that share a number across sets (e.g. heroine uniqueness).
    """
    lookup = {}
    try:
        if card_db_path is not None:
            roots = [ET.parse(card_db_path).getroot()]
        else:
            roots = []
            from net.card_db_loader import SET_DB_FILES
            for _set_id, _file_name in SET_DB_FILES:
                try:
                    roots.append(ET.fromstring(game_assets.card_db_bytes(_file_name)))
                except Exception:
                    pass
        for root in roots:
            for card in root.findall("card"):
                number = _safe_int(card.findtext("card_number", "0"), 0)
                if number <= 0:
                    continue
                set_id = (card.findtext("set_identifier", "") or "SET1").upper()
                ctype = (card.findtext("card_type", "") or "").upper()
                lookup[(set_id, number)] = ctype
    except Exception as e:
        print(f"[card_economy] Failed to load card types by set: {e}")
    return lookup


def add_cards_to_collection(cards: list, collection_path: Optional[str] = None) -> dict:
    """
    Add cards to collection.xml respecting max-copy rules.

    Supports card entries as dicts with card_number key or raw int card numbers.
    Returns summary: {"attempted": int, "added": int, "skipped": int, "skipped_cards": [{"card_number": int, "rarity": str}, ...]}
    """
    attempted = 0
    added = 0
    skipped = 0
    skipped_cards = []  # list of {"card_number": int, "rarity": str}

    try:
        if collection_path is not None:
            if os.path.exists(collection_path):
                tree = ET.parse(collection_path)
                root = tree.getroot()
            else:
                root = ET.Element(
                    "collection",
                    {
                        "{http://www.w3.org/2001/XMLSchema-instance}noNamespaceSchemaLocation": "collection.xsd",
                        "player_id": "1",
                    },
                )
                tree = ET.ElementTree(root)
        else:
            data = game_assets.read_collection_xml()
            root = ET.fromstring(data)
            tree = ET.ElementTree(root)

        card_type_lookup = _load_card_type_lookup_by_set()
        legacy_type_lookup = _load_card_type_lookup()
        existing_nodes = {}
        for node in root.findall("card"):
            set_id = (node.get("set_identifier") or "SET1").upper()
            existing_nodes[(set_id, _safe_int(node.get("card_number"), 0))] = node

        for entry in cards:
            number = None
            set_id = "SET1"
            if isinstance(entry, dict):
                number = _safe_int(entry.get("card_number"), 0)
                set_id = (entry.get("set_identifier") or "SET1").upper()
            elif isinstance(entry, int):
                number = entry

            if not number:
                continue

            attempted += 1
            identity = (set_id, number)
            ctype = card_type_lookup.get(identity) or legacy_type_lookup.get(number, "")
            max_copies = 1 if ctype == "HEROINE" else 4

            if identity not in existing_nodes:
                node_attrs = {"card_number": str(number), "quantity": "0"}
                if set_id != "SET1":
                    node_attrs["set_identifier"] = set_id
                node = ET.SubElement(root, "card", node_attrs)
                existing_nodes[identity] = node

            node = existing_nodes[identity]
            current_qty = _safe_int(node.get("quantity"), 0)
            if current_qty >= max_copies:
                skipped += 1
                # Capture rarity from dict entries for refund tracking
                card_rarity = entry.get("rarity", "C") if isinstance(entry, dict) else "C"
                skipped_cards.append({"card_number": number, "set_identifier": set_id, "rarity": card_rarity.upper() if card_rarity else "C"})
                continue

            node.set("quantity", str(current_qty + 1))
            added += 1

        ET.indent(tree, space="    ")
        if collection_path is not None:
            tree.write(collection_path, encoding="utf-8", xml_declaration=True)
        else:
            import io
            buf = io.BytesIO()
            tree.write(buf, encoding="utf-8", xml_declaration=True)
            game_assets.write_collection_xml(buf.getvalue())

    except Exception as e:
        print(f"[card_economy] Failed to update collection: {e}")

    return {"attempted": attempted, "added": added, "skipped": skipped, "skipped_cards": skipped_cards}


def save_pending_mixer_rewards(cards: list, filepath: Optional[str] = None) -> None:
    """
    Persist a fallback reward bundle so paid Mixer Bundle cards can be recovered after a crash.
    """
    path = filepath or _MIXER_PENDING_FILE
    try:
        root = ET.Element("pending_mixer_rewards")
        for entry in cards or []:
            number = None
            if isinstance(entry, dict):
                number = _safe_int(entry.get("card_number"), 0)
            elif isinstance(entry, int):
                number = _safe_int(entry, 0)
            if not number:
                continue
            ET.SubElement(root, "card", {"card_number": str(number)})

        tree = ET.ElementTree(root)
        ET.indent(tree, space="    ")
        tree.write(path, encoding="utf-8", xml_declaration=True)
    except Exception as e:
        print(f"[card_economy] Failed to save pending mixer rewards: {e}")


def clear_pending_mixer_rewards(filepath: Optional[str] = None) -> None:
    path = filepath or _MIXER_PENDING_FILE
    try:
        if os.path.exists(path):
            os.remove(path)
    except Exception as e:
        print(f"[card_economy] Failed to clear pending mixer rewards: {e}")


def claim_pending_mixer_rewards(filepath: Optional[str] = None) -> dict:
    """
    Claim any persisted pending Mixer Bundle rewards and clear the entitlement file.

    Returns:
        {
            "had_pending": bool,
            "attempted": int,
            "added": int,
            "skipped": int,
        }
    """
    path = filepath or _MIXER_PENDING_FILE
    if not os.path.exists(path):
        return {"had_pending": False, "attempted": 0, "added": 0, "skipped": 0}

    card_numbers = []
    try:
        root = ET.parse(path).getroot()
        for node in root.findall("card"):
            number = _safe_int(node.get("card_number"), 0)
            if number:
                card_numbers.append(number)
    except Exception as e:
        print(f"[card_economy] Failed to load pending mixer rewards: {e}")

    summary = add_cards_to_collection(card_numbers)
    clear_pending_mixer_rewards(path)
    summary["had_pending"] = True
    return summary


# ============================================================================
# TRIVIA PROGRESS HELPERS
# ============================================================================

_TRIVIA_GAME_IDS = [
    "recall_heroines",
    "recall_items",
    "recall_events",
    "recall_charms",
    "recall_actions",
    "flavor_mc",
    "flavor_type",
    "card_text_quiz",
]


def is_trivia_completed(game_id: str, filepath: Optional[str] = None) -> bool:
    """Return True if a one-time trivia game has been completed."""
    progress = load_player_progress(filepath)
    trivia_prog = progress.get("trivia_completed", [])
    return game_id in trivia_prog


def mark_trivia_completed(game_id: str, filepath: Optional[str] = None) -> bool:
    """Mark a one-time trivia game as completed. Returns True if newly completed."""
    progress = load_player_progress(filepath)
    if "trivia_completed" not in progress:
        progress["trivia_completed"] = []
    if game_id in progress["trivia_completed"]:
        return False
    progress["trivia_completed"].append(game_id)
    save_player_progress(progress, filepath)

    # Unlock Trivia Scholar cardback on Card Text Quiz completion
    if game_id == "card_text_quiz":
        unlock_item("cb_trivia_scholar", filepath)

    # Unlock Trivia Master icon on Recall Heroines completion
    if game_id == "recall_heroines":
        unlock_item("icon_trivia_master", filepath)

    return True


def get_trivia_progress(filepath: Optional[str] = None) -> dict:
    """Return dict of game_id -> completed (bool) for all trivia games."""
    progress = load_player_progress(filepath)
    completed = set(progress.get("trivia_completed", []))
    return {gid: (gid in completed) for gid in _TRIVIA_GAME_IDS}


def increment_quest_progress(category: str, amount: int = 1, filepath: Optional[str] = None) -> None:
    """
    Increment all matching quest progress counters for a category.
    Also updates active repeatable quest slots whose category matches.
    """
    progress = load_player_progress(filepath)
    all_quests = []
    all_quests.extend(BASE_QUESTS)
    for daily in DAILY_QUESTS.values():
        all_quests.extend(daily)

    for quest in all_quests:
        if quest.get("category") != category:
            continue
        qid = quest.get("id")
        if qid in progress["completed_quests"]:
            continue
        current = progress["quest_progress"].get(qid, 0)
        progress["quest_progress"][qid] = max(0, current + amount)

    # Also update repeatable quest slots that match the category
    rq = progress.get("repeatable_quests", {})
    for slot_idx, slot_data in rq.items():
        qid = slot_data.get("quest_id", "")
        template = _get_template_by_id(qid)
        if template is None:
            continue
        if template.get("category") != category:
            continue
        slot_data["progress"] = max(0, slot_data.get("progress", 0) + amount)
    progress["repeatable_quests"] = rq

    save_player_progress(progress, filepath)


# ============================================================================
# REPEATABLE QUEST HELPERS
# ============================================================================


def load_default_repeatable_quests() -> dict:
    """Return the default 3-slot repeatable quest configuration."""
    return {
        0: {"quest_id": "rep_win_1", "progress": 0},
        1: {"quest_id": "rep_play_1", "progress": 0},
        2: {"quest_id": "rep_mana_white", "progress": 0},
    }


def get_active_repeatable_quests(progress: dict) -> list:
    """
    Return a list of 3 quest dicts (merged with current progress)
    for the active repeatable quest slots.
    """
    rq = progress.get("repeatable_quests", load_default_repeatable_quests())
    result = []
    for slot_idx in range(3):
        slot_data = rq.get(slot_idx, {"quest_id": "rep_win_1", "progress": 0})
        qid = slot_data["quest_id"]
        template = _get_template_by_id(qid)
        if template is None:
            template = REPEATABLE_QUEST_POOL[0]
        merged = dict(template)
        merged["progress"] = slot_data["progress"]
        merged["slot_index"] = slot_idx
        result.append(merged)
    return result


def claim_repeatable_quest(slot_index: int, filepath: Optional[str] = None) -> dict:
    """
    Claim the reward for a repeatable quest slot.

    Awards 50 currency, then re-randomizes the quest and resets progress to 0.

    Returns:
        {"reward_type": "currency", "reward_value": 50,
         "slot_index": int, "new_quest": dict, "already_claimed": bool}
    """
    progress = load_player_progress(filepath)
    rq = progress.get("repeatable_quests", load_default_repeatable_quests())
    slot_data = rq.get(slot_index, {"quest_id": "rep_win_1", "progress": 0})

    # Look up the template for this slot
    template = _get_template_by_id(slot_data["quest_id"])
    if template is None:
        template = REPEATABLE_QUEST_POOL[0]

    target = template.get("target", 1)
    current_progress = slot_data.get("progress", 0)

    # If not completable, return early
    if current_progress < target:
        return {
            "reward_type": "currency", "reward_value": 0,
            "slot_index": slot_index, "new_quest": template,
            "already_claimed": True,
        }

    # Award 50 currency
    progress["currency"] = max(0, progress["currency"] + 50)

    # Material rolls (optional template field), added in the same progress save
    material_items = []
    material_text = ""
    material_rolls = int(template.get("material_rolls", 0) or 0)
    if material_rolls > 0:
        import crafting
        rolled = crafting.roll_many(material_rolls)
        if rolled:
            inventory = progress.get("inventory", {})
            for item_id, qty in crafting.sort_materials(rolled).items():
                inventory[item_id] = inventory.get(item_id, 0) + qty
                material_items.append({"item_id": item_id, "quantity": qty})
            progress["inventory"] = inventory
            material_text = crafting.format_roll(rolled)

    # Determine excluded color so slots 1 and 2 don't pick the same mana color
    excluded_color = None
    other_slot_idx = 2 if slot_index == 1 else 1
    other_slot_data = rq.get(other_slot_idx, {})
    other_qid = other_slot_data.get("quest_id", "")
    for color in ["white", "black", "pink", "blue", "green", "yellow", "girl"]:
        if other_qid.endswith(color):
            excluded_color = color
            break

    # Generate a new quest for this slot
    new_quest = generate_repeatable_quest(slot_index, excluded_color=excluded_color)
    new_qid = new_quest["id"]

    # Update the slot
    rq[slot_index] = {"quest_id": new_qid, "progress": 0}
    progress["repeatable_quests"] = rq
    save_player_progress(progress, filepath)

    new_quest["progress"] = 0
    new_quest["slot_index"] = slot_index

    print(f"[card_economy] Claimed repeatable quest slot {slot_index}, new quest: {new_qid}")
    return {
        "reward_type": "currency", "reward_value": 50,
        "slot_index": slot_index, "new_quest": new_quest,
        "already_claimed": False,
        "materials": material_items,
        "material_text": material_text,
    }


def refresh_daily_quests_if_needed(filepath: Optional[str] = None) -> bool:
    """
    Reset daily quest progress if the stored refresh date is before today.

    Clears progress counts AND claimed status only for daily quest IDs (all
    7 weekday slots).  Base / milestone quest progress is untouched.

    Returns True if a refresh was performed.
    """
    progress = load_player_progress(filepath)
    today_str = str(date.today())

    if progress.get("quest_refresh_date") == today_str:
        return False

    # Collect every daily quest ID across all weekdays.
    daily_ids: set = set()
    for day_quests in DAILY_QUESTS.values():
        for q in day_quests:
            daily_ids.add(q["id"])

    # Wipe progress + claimed state for daily quests only.
    for qid in daily_ids:
        progress["quest_progress"].pop(qid, None)
        progress["completed_quests"].discard(qid)

    progress["quest_refresh_date"] = today_str
    save_player_progress(progress, filepath)
    print(f"[card_economy] Daily quests refreshed for {today_str}.")
    return True


# ============================================================================
# UNLOCKED ITEMS & NON-CURRENCY QUEST REWARDS
# ============================================================================


def increment_specific_heroine_progress(card_number: int, amount: int = 1,
                                         filepath: Optional[str] = None) -> None:
    """
    Increment progress for the quest matching a specific heroine card_number.

    Searches for quests with category="play_specific_heroine" and matching
    ``heroine_card_number`` field, then increments their progress.
    """
    progress = load_player_progress(filepath)

    for quest in BASE_QUESTS:
        if quest.get("category") != "play_specific_heroine":
            continue
        if quest.get("heroine_card_number") != card_number:
            continue
        qid = quest.get("id")
        if not qid or qid in progress["completed_quests"]:
            continue
        current = progress["quest_progress"].get(qid, 0)
        progress["quest_progress"][qid] = max(0, current + amount)

    save_player_progress(progress, filepath)


def unlock_item(item_id: str, filepath: Optional[str] = None) -> bool:
    """
    Add a cosmetic item ID to the player's unlocked_items set.

    Returns True if the item was newly unlocked, False if already owned.
    """
    if not item_id:
        return False
    progress = load_player_progress(filepath)
    unlocked = progress.get("unlocked_items", set())
    if item_id in unlocked:
        return False
    unlocked.add(item_id)
    progress["unlocked_items"] = unlocked
    save_player_progress(progress, filepath)
    return True


def get_unlocked_items(filepath: Optional[str] = None) -> set:
    """Return the set of all unlocked cosmetic item IDs."""
    progress = load_player_progress(filepath)
    unlocked = progress.get("unlocked_items", set())
    _ensure_initial_holo_patterns(unlocked, progress, filepath)
    return unlocked


def _ensure_initial_holo_patterns(
    unlocked: set,
    progress: dict,
    filepath: Optional[str] = None,
) -> None:
    """Ensure holo patterns 1-6 are in unlocked_items (idempotent).

    Called on every load so that existing players automatically get
    the first 6 patterns without a separate migration step.
    """
    added = False
    for i in range(1, 7):
        key = f"holo_pattern_{i}"
        if key not in unlocked:
            unlocked.add(key)
            added = True
    if added:
        progress["unlocked_items"] = unlocked
        save_player_progress(progress, filepath)


def save_equipped_icon(icon_id: str, filepath: Optional[str] = None) -> None:
    """
    Save the currently equipped player icon ID to PlayerProgress.xml.

    Passing an empty string means no icon is equipped.
    """
    progress = load_player_progress(filepath)
    progress["current_icon"] = icon_id or ""
    save_player_progress(progress, filepath)


def load_equipped_icon(filepath: Optional[str] = None) -> str:
    """Return the currently equipped player icon ID, or empty string."""
    return load_player_progress(filepath).get("current_icon", "")


def save_equipped_cardback(cardback_id: str, filepath: Optional[str] = None) -> None:
    """
    Save the currently equipped cardback ID to PlayerProgress.xml.

    Passing an empty string resets to the default cardback.
    """
    progress = load_player_progress(filepath)
    progress["current_cardback"] = cardback_id or "cb_default"
    save_player_progress(progress, filepath)


def load_equipped_cardback(filepath: Optional[str] = None) -> str:
    """Return the currently equipped cardback ID, or 'cb_default'."""
    return load_player_progress(filepath).get("current_cardback", "cb_default")


def save_equipped_click_effect(effect_id: str, filepath: Optional[str] = None) -> None:
    """
    Save the currently equipped click effect ID to PlayerProgress.xml.

    Passing an empty string resets to the default click effect.
    """
    progress = load_player_progress(filepath)
    progress["current_click_effect"] = effect_id or ""
    save_player_progress(progress, filepath)


def load_equipped_click_effect(filepath: Optional[str] = None) -> str:
    """Return the currently equipped click effect ID, or empty string (no effect)."""
    return load_player_progress(filepath).get("current_click_effect", "")


# ============================================================================
# BACKGROUND MUSIC PLAYLIST PERSISTENCE
# ============================================================================


def load_active_playlist() -> list[str]:
    """
    Read the comma-separated active playlist from settings.ini [customization] active_playlist.

    Returns a list of track IDs (e.g. ``["bgm_1", "bgm_2", "bgm_3"]``).

    Distinguishes three cases:
    - Key/section missing (brand-new player) → returns ``_DEFAULT_PLAYLIST``
    - Key exists and is empty (player toggled all tracks off) → returns ``[]``
    - Key exists with content → returns parsed list of track IDs
    """
    import configparser
    from unlockables_data import _DEFAULT_PLAYLIST

    config = configparser.ConfigParser()
    try:
        data = game_assets.read_settings_ini()
        config.read_string(data)
    except (FileNotFoundError, IOError):
        pass

    # Sentinel None distinguishes "missing" from "empty string"
    try:
        raw = config.get("customization", "active_playlist", fallback=None)
    except configparser.NoSectionError:
        raw = None

    # Brand-new player or section/key doesn't exist yet
    if raw is None:
        return list(_DEFAULT_PLAYLIST)

    raw = raw.strip()
    # Player explicitly toggled everything off — respect silence
    if raw == "":
        return []

    track_ids = [tid.strip() for tid in raw.split(",") if tid.strip()]
    if not track_ids:
        return list(_DEFAULT_PLAYLIST)
    return track_ids


def save_active_playlist(track_ids: list[str]) -> None:
    """
    Write the comma-separated active playlist to settings.ini [customization] active_playlist.
    """
    import configparser

    import io
    config = configparser.ConfigParser()
    try:
        data = game_assets.read_settings_ini()
        config.read_string(data)
    except (FileNotFoundError, IOError):
        pass
    if not config.has_section("customization"):
        config.add_section("customization")
    config.set("customization", "active_playlist", ",".join(track_ids))
    buf = io.StringIO()
    config.write(buf)
    game_assets.write_settings_ini(buf.getvalue())


# ============================================================================
# UNLOCKED ITEMS & NON-CURRENCY QUEST REWARDS
# ============================================================================


def retroactive_unlock_missing_items(filepath: Optional[str] = None) -> int:
    """
    Scan all completed quests and retroactively unlock any cosmetic items
    (icons, logos, cardbacks, emojis) that were missed due to the old
    claim pipeline only handling currency rewards.

    This is idempotent — calling it multiple times is safe.

    Returns the number of newly unlocked items.
    """
    progress = load_player_progress(filepath)
    completed = progress.get("completed_quests", set())
    unlocked = progress.get("unlocked_items", set())

    # Collect all quests from all sources
    all_quests = list(BASE_QUESTS)
    for daily_list in DAILY_QUESTS.values():
        all_quests.extend(daily_list)

    newly_unlocked = 0
    for quest in all_quests:
        qid = quest.get("id", "")
        if qid not in completed:
            continue
        reward_type = quest.get("reward_type", "currency")
        if reward_type in ("currency", "gift"):
            continue  # Currency already handled by old _claim(); gifts are consumable inventory items
        reward_id = quest.get("reward_id", "")
        if not reward_id:
            continue
        if reward_id in unlocked:
            continue  # Already owned
        unlocked.add(reward_id)
        newly_unlocked += 1
        print(f"[Retroactive] Unlocked {reward_type}: {reward_id} from quest {qid}")

    if newly_unlocked > 0:
        progress["unlocked_items"] = unlocked
        save_player_progress(progress, filepath)
        print(f"[Retroactive] Total newly unlocked items: {newly_unlocked}")

    return newly_unlocked


def claim_quest_reward(quest_id: str, filepath: Optional[str] = None) -> dict:
    """
    Claim the reward for a completed quest.

    If the quest has ``reward_type`` (e.g. "logo", "icon"), the reward is a
    cosmetic item and is unlocked via ``unlock_item()`` instead of currency.

    Returns a dict with:
        "reward_type": str ("currency", "logo", "icon", "cardback", "emoji")
        "reward_value": int (currency amount) or str (item_id)
        "already_claimed": bool
    """
    progress = load_player_progress(filepath)

    # Find the quest definition
    quest = None
    all_quests = []
    all_quests.extend(BASE_QUESTS)
    for daily in DAILY_QUESTS.values():
        all_quests.extend(daily)
    for q in all_quests:
        if q.get("id") == quest_id:
            quest = q
            break

    if quest is None:
        return {"reward_type": "unknown", "reward_value": 0, "already_claimed": True}

    # Check if already claimed
    if quest_id in progress["completed_quests"]:
        return {
            "reward_type": quest.get("reward_type", "currency"),
            "reward_value": quest.get("reward_id", quest.get("reward", 0)),
            "already_claimed": True,
            "materials": [],
            "material_text": "",
        }

    reward_type = quest.get("reward_type", "currency")

    # Material rolls (optional quest field), added in the same progress save
    material_items = []
    material_text = ""
    material_rolls = int(quest.get("material_rolls", 0) or 0)
    if material_rolls > 0:
        import crafting
        rolled = crafting.roll_many(material_rolls)
        if rolled:
            inventory = progress.get("inventory", {})
            for item_id, qty in crafting.sort_materials(rolled).items():
                inventory[item_id] = inventory.get(item_id, 0) + qty
                material_items.append({"item_id": item_id, "quantity": qty})
            progress["inventory"] = inventory
            material_text = crafting.format_roll(rolled)

    if reward_type == "currency":
        # Standard currency reward
        reward_amount = quest.get("reward", 0)
        progress["currency"] = max(0, progress["currency"] + reward_amount)
        progress["completed_quests"].add(quest_id)
        save_player_progress(progress, filepath)
        return {
            "reward_type": "currency",
            "reward_value": reward_amount,
            "already_claimed": False,
            "materials": material_items,
            "material_text": material_text,
        }
    elif reward_type == "gift":
        # Gift reward: add to inventory (directly on the loaded progress dict
        # to avoid stale-data overwrite from add_inventory_item's own load+save)
        gift_id = quest.get("reward_id", "")
        quantity = quest.get("quantity", 1)
        if gift_id:
            inventory = progress.get("inventory", {})
            inventory[gift_id] = inventory.get(gift_id, 0) + quantity
            progress["inventory"] = inventory
        progress["completed_quests"].add(quest_id)
        save_player_progress(progress, filepath)
        return {
            "reward_type": "gift",
            "reward_value": gift_id or "",
            "already_claimed": False,
            "materials": material_items,
            "material_text": material_text,
        }
    else:
        # Non-currency reward: logo, icon, cardback, emoji
        # (unlock directly on the loaded progress dict to avoid stale-data overwrite)
        reward_id = quest.get("reward_id")
        if reward_id:
            unlocked = progress.get("unlocked_items", set())
            unlocked.add(reward_id)
            progress["unlocked_items"] = unlocked
        progress["completed_quests"].add(quest_id)
        save_player_progress(progress, filepath)
        return {
            "reward_type": reward_type,
            "reward_value": reward_id or "",
            "already_claimed": False,
            "materials": material_items,
            "material_text": material_text,
        }


# ============================================================================
# HOLO TICKET HELPERS
# ============================================================================


def get_holo_tickets(filepath: Optional[str] = None) -> int:
    """Return the player's current holo ticket count."""
    return load_player_progress(filepath).get("holo_tickets", 0)


def add_holo_tickets(amount: int, filepath: Optional[str] = None) -> int:
    """Add (or subtract) holo tickets. Returns new balance."""
    progress = load_player_progress(filepath)
    progress["holo_tickets"] = max(0, progress.get("holo_tickets", 0) + amount)
    save_player_progress(progress, filepath)
    return progress["holo_tickets"]


def consume_holo_ticket(filepath: Optional[str] = None) -> bool:
    """Consume one holo ticket if available. Returns True if consumed."""
    tickets = get_holo_tickets(filepath)
    if tickets <= 0:
        return False
    add_holo_tickets(-1, filepath)
    return True


# ============================================================================
# INVENTORY HELPERS — packs, gifts, and other consumable items
# ============================================================================


def load_inventory(filepath: Optional[str] = None) -> dict[str, int]:
    """Return the player's inventory dict: item_id -> quantity."""
    return load_player_progress(filepath).get("inventory", {})


def save_inventory(inventory: dict[str, int], filepath: Optional[str] = None) -> None:
    """Replace the entire inventory and persist."""
    progress = load_player_progress(filepath)
    progress["inventory"] = inventory
    save_player_progress(progress, filepath)


def add_inventory_item(item_id: str, quantity: int = 1, filepath: Optional[str] = None) -> int:
    """
    Add an item to the player's inventory. Returns the new quantity.

    ``item_id`` examples: ``"pack_standard"``, ``"gift_redrose_b"``.
    """
    if quantity <= 0:
        return get_inventory_count(item_id, filepath)
    progress = load_player_progress(filepath)
    inventory = progress.get("inventory", {})
    inventory[item_id] = inventory.get(item_id, 0) + quantity
    progress["inventory"] = inventory
    save_player_progress(progress, filepath)
    return inventory[item_id]


def remove_inventory_item(item_id: str, quantity: int = 1, filepath: Optional[str] = None) -> tuple[int, bool]:
    """
    Remove an item from inventory. Returns (new_quantity, success).

    If the player doesn't have enough, returns the current quantity and ``False``.
    """
    progress = load_player_progress(filepath)
    inventory = progress.get("inventory", {})
    current = inventory.get(item_id, 0)
    if current < quantity:
        return current, False
    new_qty = current - quantity
    if new_qty <= 0:
        inventory.pop(item_id, None)
    else:
        inventory[item_id] = new_qty
    progress["inventory"] = inventory
    save_player_progress(progress, filepath)
    return max(new_qty, 0), True


def get_inventory_count(item_id: str, filepath: Optional[str] = None) -> int:
    """Return how many of a specific item the player owns."""
    return load_player_progress(filepath).get("inventory", {}).get(item_id, 0)


def get_all_inventory_items(filepath: Optional[str] = None) -> dict[str, int]:
    """Return a copy of the full inventory dict."""
    return dict(load_player_progress(filepath).get("inventory", {}))


# ============================================================================
# TOURNAMENT STATE HELPERS
# ============================================================================


def load_tournament_state(filepath: Optional[str] = None) -> Optional[dict]:
    """
    Return the current active tournament dict, or ``None`` if no tournament is active.

    Tournament dict fields (spec):
        entry_fee: int (1000)
        round: int (1, 2, or 3)
        bracket_positions: list of 8 slot dicts with {"slot": int, "player": str, "deck_id": int}
        match_results: list of completed match dicts
        player_alive: bool
        packs_earned: int
    """
    return load_player_progress(filepath).get("active_tournament")


def save_tournament_state(state: Optional[dict], filepath: Optional[str] = None) -> None:
    """Persist or clear the active tournament state."""
    progress = load_player_progress(filepath)
    progress["active_tournament"] = state
    save_player_progress(progress, filepath)


def clear_tournament_state(filepath: Optional[str] = None) -> None:
    """Remove any active tournament (e.g. after completion or forfeit)."""
    save_tournament_state(None, filepath)


def has_active_tournament(filepath: Optional[str] = None) -> bool:
    """Return True if the player has an in-progress tournament."""
    return load_player_progress(filepath).get("active_tournament") is not None


# ============================================================================
# HEROINE AFFECTION HELPERS — Tamagachi gifting progression
# ============================================================================


def load_heroine_affection(filepath: Optional[str] = None) -> dict[int, dict]:
    """
    Return the full heroine affection dict.

    Keys are card_numbers (int).  Values:
        {"progress": int (0–100), "rewards_claimed": set[int] (e.g. {33, 66})}
    """
    return load_player_progress(filepath).get("heroine_affection", {})


def get_heroine_affection(card_number: int, filepath: Optional[str] = None) -> dict:
    """
    Return affection info for a single heroine.

    Always returns a dict: {"progress": int, "rewards_claimed": set[int]}
    """
    all_aff = load_player_progress(filepath).get("heroine_affection", {})
    return all_aff.get(card_number, {"progress": 0, "rewards_claimed": set()})


def add_heroine_affection(
    card_number: int,
    pct: int,
    filepath: Optional[str] = None,
) -> int:
    """
    Add affection percentage points to a heroine.

    Clamped to 0–100.  Pass ``pct`` negative to subtract (debug).
    Returns the new progress value.
    """
    progress = load_player_progress(filepath)
    aff_data = progress.get("heroine_affection", {})
    if card_number not in aff_data:
        aff_data[card_number] = {"progress": 0, "rewards_claimed": set()}
    entry = aff_data[card_number]
    entry["progress"] = max(0, min(100, entry["progress"] + pct))
    progress["heroine_affection"] = aff_data
    save_player_progress(progress, filepath)
    return entry["progress"]


def claim_affection_reward(
    card_number: int,
    threshold_pct: int,
    filepath: Optional[str] = None,
) -> bool:
    """
    Mark an affection threshold reward as claimed.

    Returns ``True`` if newly claimed, ``False`` if already claimed
    or heroine doesn't have enough progress.
    """
    progress = load_player_progress(filepath)
    aff_data = progress.get("heroine_affection", {})
    entry = aff_data.get(card_number, {"progress": 0, "rewards_claimed": set()})

    if entry["progress"] < threshold_pct:
        return False
    if threshold_pct in entry.get("rewards_claimed", set()):
        return False

    if card_number not in aff_data:
        aff_data[card_number] = {"progress": 0, "rewards_claimed": set()}
    aff_data[card_number]["rewards_claimed"].add(threshold_pct)
    progress["heroine_affection"] = aff_data
    save_player_progress(progress, filepath)

    # Actually unlock the reward (unlock the item by ID)
    from gifts_data import AFFECTION_THRESHOLDS
    for threshold in AFFECTION_THRESHOLDS:
        if threshold["pct"] == threshold_pct:
            reward_type = threshold.get("reward_id", "")
            if reward_type == "full_art":
                pass  # Full art is handled by the card collection display — no item to unlock
            elif reward_type == "bg_track":
                # Award one of the 4 heroine-reward BG tracks (bgm_4 through bgm_7)
                # that the player doesn't already own, cycling in order.
                _BG_REWARD_TRACKS = ["bgm_4", "bgm_5", "bgm_6", "bgm_7"]
                for tid in _BG_REWARD_TRACKS:
                    if unlock_item(tid, filepath):
                        # Auto-add the newly unlocked track to the active playlist
                        playlist = load_active_playlist()
                        if tid not in playlist:
                            playlist.append(tid)
                            save_active_playlist(playlist)
                        break
            elif reward_type == "holo_style":
                # Grant a holo ticket as the holo style reward
                add_holo_tickets(1, filepath)
                # Unlock the corresponding holo pattern (heroine N → pattern N+6)
                # Patterns 1-6 are free; heroine gifting unlocks 7+.
                if 1 <= card_number <= 35:
                    holo_key = f"holo_pattern_{card_number + 6}"
                    try:
                        unlock_item(holo_key, filepath)
                    except Exception:
                        pass  # non-critical
            elif reward_type == "song_cosmetic":
                # Unlock a heroine-specific song and cosmetic
                unlock_item(f"bgm_heroine_{card_number}", filepath)
            break

    return True


def heroine_maxed(card_number: int, filepath: Optional[str] = None) -> bool:
    """Return True if the heroine's affection meter is at 100%."""
    info = get_heroine_affection(card_number, filepath)
    return info.get("progress", 0) >= 100
def _load_gift_bonanza_stats_from_xml(root) -> dict:
    """Load the <gift_bonanza_stats> section from a PlayerProgress XML root element."""
    defaults = {
        "games_played": 0,
        "games_paid": 0,
        "high_score": 0,
        "total_gifts_won": 0,
        "total_gifts_clicked": 0,
        "perfect_games": 0,
    }
    gb_node = root.find("gift_bonanza_stats")
    if gb_node is None:
        return defaults
    for key in defaults:
        try:
            defaults[key] = int(gb_node.findtext(key, "0"))
        except (ValueError, TypeError):
            pass
    return defaults


def get_gift_bonanza_stats(filepath=None):
    """Return Gift Bonanza mini-game stats."""
    return load_player_progress(filepath).get("gift_bonanza_stats", {})


def increment_gift_bonanza_stat(stat_name, amount=1, filepath=None):
    """Increment a Gift Bonanza stat counter and persist."""
    progress = load_player_progress(filepath)
    stats = progress.get("gift_bonanza_stats", {})
    stats[stat_name] = stats.get(stat_name, 0) + amount
    progress["gift_bonanza_stats"] = stats
    save_player_progress(progress, filepath)


def update_gift_bonanza_high_score(score, filepath=None):
    """Update the Gift Bonanza high score if score exceeds current. Returns True if new high."""
    progress = load_player_progress(filepath)
    stats = progress.get("gift_bonanza_stats", {})
    current_high = stats.get("high_score", 0)
    if score > current_high:
        stats["high_score"] = score
        progress["gift_bonanza_stats"] = stats
        save_player_progress(progress, filepath)
        return True
    return False


def _load_secrets_from_xml(root) -> dict:
    """Load the <secrets> section from a PlayerProgress XML root element."""
    secrets = {}
    secrets_node = root.find("secrets")
    if secrets_node is not None:
        for s_el in secrets_node.findall("secret"):
            sid = s_el.get("id", "")
            if not sid:
                continue
            try:
                secrets[sid] = {
                    "completed_times": int(s_el.get("completed_times", "0")),
                    "current_streak": int(s_el.get("current_streak", "0")),
                }
            except ValueError:
                secrets[sid] = {"completed_times": 0, "current_streak": 0}
    return secrets


# ============================================================================
# SECRETS SYSTEM — Hidden opponent-defeat challenges
# ============================================================================


def load_secrets_progress(filepath: Optional[str] = None) -> dict:
    """Return the secrets progress dict: secret_id -> {completed_times, current_streak}."""
    return load_player_progress(filepath).get("secrets", {})


def save_secrets_progress(secrets: dict, filepath: Optional[str] = None) -> None:
    """Persist secrets progress to PlayerProgress.xml."""
    progress = load_player_progress(filepath)
    progress["secrets"] = secrets
    save_player_progress(progress, filepath)


def is_secrets_unlocked(filepath: Optional[str] = None) -> bool:
    """Return True if the Secrets menu should be visible (at least one secret completed).

    If the secrets_unlocked flag is not set, this also retroactively scans the
    player's unlocked_items for any secret alt-art rewards that were already
    earned before the secrets system tracked them (e.g. from minigames like
    Heal the Heroines, or from before the system was added).
    """
    progress = load_player_progress(filepath)
    if progress.get("secrets_unlocked", False):
        return True

    # Retroactive scan: check if any secret reward is already in unlocked_items
    unlocked = progress.get("unlocked_items", set())
    if not unlocked:
        return False

    try:
        from secrets_data import SECRET_REGISTRY
        found_any = False
        for sdef in SECRET_REGISTRY:
            # Only cosmetic rewards (skip golden_key etc. that may appear in unlocked_items)
            if sdef.reward_type == "cosmetic" and sdef.reward_id in unlocked:
                mark_secret_completed(sdef.secret_id, filepath)
                found_any = True
        if found_any:
            return True
    except Exception as e:
        print(f"[card_economy] Retroactive secret scan failed: {e}")

    return False


def get_max_secret_streak(filepath: Optional[str] = None) -> int:
    """Return the highest current_streak across all secrets (for asterisk display)."""
    secrets = load_secrets_progress(filepath)
    if not secrets:
        return 0
    return max((s.get("current_streak", 0) for s in secrets.values()), default=0)


def mark_secret_completed(secret_id: str, filepath: Optional[str] = None) -> None:
    """Mark a non-opponent secret (series collection / minigame) as completed.

    Sets completed_times to 1 and enables the Secrets menu button if this is
    the first secret the player has completed.
    """
    progress = load_player_progress(filepath)
    secrets = progress.get("secrets", {})
    if secret_id not in secrets:
        secrets[secret_id] = {"completed_times": 0, "current_streak": 0}
    entry = secrets[secret_id]
    if entry.get("completed_times", 0) > 0:
        return  # Already completed
    entry["completed_times"] = 1
    entry["current_streak"] = 0
    progress["secrets"] = secrets
    if not progress.get("secrets_unlocked", False):
        progress["secrets_unlocked"] = True
    save_player_progress(progress, filepath)


def check_secret_progress(opponent_id: int, filepath: Optional[str] = None) -> list[str]:
    """Check secret progress after defeating an opponent in Find Opponent mode.

    Called after each AI match win (Find Opponent only).  Updates streaks and
    completes secrets when all opponents in the sequence are defeated.

    Returns a list of secret_id strings that were completed this call
    (may be empty).
    """
    from secrets_data import SECRET_REGISTRY

    progress = load_player_progress(filepath)
    secrets = progress.get("secrets", {})
    completed_this_call = []

    for secret in SECRET_REGISTRY:
        sid = secret.secret_id
        if sid not in secrets:
            secrets[sid] = {"completed_times": 0, "current_streak": 0}

        entry = secrets[sid]
        current_streak = entry.get("current_streak", 0)
        expected_opponent = secret.opponent_ids[current_streak] if current_streak < len(secret.opponent_ids) else None

        if opponent_id == expected_opponent:
            entry["current_streak"] = current_streak + 1

            if entry["current_streak"] >= len(secret.opponent_ids):
                # COMPLETE!
                grant_secret_reward(secret, filepath, progress=progress)
                entry["completed_times"] = entry.get("completed_times", 0) + 1

                if not secret.repeatable:
                    entry["current_streak"] = 0  # done, no more streaks
                else:
                    entry["current_streak"] = 0  # reset streak for repeatable

                completed_this_call.append(sid)
        else:
            # Streak broken — reset
            entry["current_streak"] = 0

    # Persist secrets progress
    progress["secrets"] = secrets

    # Unlock menu after first-ever secret completion
    if completed_this_call and not progress.get("secrets_unlocked", False):
        progress["secrets_unlocked"] = True

    save_player_progress(progress, filepath)
    return completed_this_call


def grant_secret_reward(secret, filepath: Optional[str] = None,
                         progress: Optional[dict] = None) -> None:
    """Grant the reward for completing a secret.

    Handles golden_key (inventory) and cosmetic (unlock_item) reward types.
    For cosmetic secret rewards, also auto-enables full_art_enabled and stores
    the variant art filename in collection.xml.

    If ``progress`` is provided (an already-loaded progress dict), inventory
    and unlocked_items are modified directly on that dict to avoid the
    stale-data overwrite that happens when add_inventory_item/unlock_item
    do their own load+save and a subsequent caller save overwrites them.
    """
    if secret.reward_type == "golden_key":
        qty = secret.reward_quantity
        if progress is not None:
            inventory = progress.get("inventory", {})
            inventory[secret.reward_id] = inventory.get(secret.reward_id, 0) + qty
            progress["inventory"] = inventory
            new_total = inventory[secret.reward_id]
        else:
            new_total = add_inventory_item(secret.reward_id, qty, filepath)
        print(f"[Secrets] Granted {qty} Golden Key(s) (now have {new_total}) for secret '{secret.secret_id}'")
    elif secret.reward_type == "cosmetic":
        if progress is not None:
            unlocked = progress.get("unlocked_items", set())
            newly_unlocked = secret.reward_id not in unlocked
            if newly_unlocked:
                unlocked.add(secret.reward_id)
                progress["unlocked_items"] = unlocked
        else:
            newly_unlocked = unlock_item(secret.reward_id, filepath)
        if newly_unlocked:
            print(f"[Secrets] Unlocked cosmetic '{secret.reward_id}' for secret '{secret.secret_id}'")
            # Auto-enable alternate art in collection.xml
            try:
                from game.ui.collection_helper import (
                    SECRET_REWARD_TO_CARD, set_alt_art_enabled, set_full_art_variant,
                )
                card_info = SECRET_REWARD_TO_CARD.get(secret.reward_id)
                if card_info:
                    card_number, variant_filename, _display_name = card_info
                    set_alt_art_enabled(card_number, True)
                    set_full_art_variant(card_number, variant_filename)
                    print(f"[Secrets] Auto-enabled alternate art for card #{card_number} ({variant_filename})")
            except Exception as e:
                print(f"[Secrets] Failed to auto-enable alternate art: {e}")
        else:
            print(f"[Secrets] Cosmetic '{secret.reward_id}' already unlocked (secret '{secret.secret_id}')")




def debug_set_heroine_full_affection(card_number: int, filepath: Optional[str] = None) -> None:
    """
    DEBUG: Set a heroine's affection to 100% and claim the full_art reward.

    Useful for testing the full art toggle and other 100% reward features
    without manually gifting items. Can be called from the Python console:

        from card_economy import debug_set_heroine_full_affection
        debug_set_heroine_full_affection(1)  # Card 1 = first heroine

    Args:
        card_number: The heroine's card number (1-35).
        filepath: Optional path to PlayerProgress.xml.
    """
    # Set affection to 100%
    current = get_heroine_affection(card_number, filepath).get("progress", 0)
    if current < 100:
        add_heroine_affection(card_number, 100 - current, filepath)

    # Claim the 100% reward (full_art unlock)
    claim_affection_reward(card_number, 100, filepath)

    debug(f"[DEBUG] Heroine {card_number} set to 100% affection with full_art reward claimed.")

