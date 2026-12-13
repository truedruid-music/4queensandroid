# game/ui/layouts/__init__.py
# Re-exports all screen layout constants for easy importing.
# Usage:
#   from game.ui.layouts import STORE_SCREEN_LAYOUT
#   from game.ui.layouts.store_screen_layout import STORE_SCREEN_LAYOUT
#
# Built up incrementally as each screen layout is migrated from layout_config.py.

from .shared_layouts import COSMETIC_SUBSCREEN_LAYOUT, MENU_LAYOUT
from .loading_screen_layout import LOADING_SCREEN_LAYOUT
from .main_menu_layout import MAIN_MENU_LAYOUT
from .multiplayer_menu_layout import MULTIPLAYER_MENU_LAYOUT
from .game_menu_layout import GAME_MENU_LAYOUT
from .single_player_menu_layout import SINGLE_PLAYER_MENU_LAYOUT
from .progress_unlockables_layout import PROGRESS_UNLOCKABLES_LAYOUT
from .tutorial_gate_layout import TUTORIAL_GATE_LAYOUT
from .match_result_screen_layout import MATCH_RESULT_SCREEN_LAYOUT
from .quests_screen_layout import QUESTS_SCREEN_LAYOUT
from .cardbacks_screen_layout import CARDBACKS_SCREEN_LAYOUT
from .card_collection_layout import CARD_COLLECTION_LAYOUT
from .icons_screen_layout import ICONS_SCREEN_LAYOUT
from .logos_screen_layout import LOGOS_SCREEN_LAYOUT
from .messages_screen_layout import MESSAGES_SCREEN_LAYOUT
from .draft_screen_layout import DRAFT_SCREEN_LAYOUT, MIXER_PICK_LAYOUT
from .draft_result_screen_layout import MIXER_RESULT_LAYOUT
from .find_opponent_screen_layout import FIND_OPPONENT_SCREEN_LAYOUT
from .world_preview_layout import WORLD_PREVIEW_LAYOUT
from .store_screen_layout import STORE_SCREEN_LAYOUT
from .local_skirmish_setup_layout import LOCAL_SKIRMISH_SETUP_LAYOUT
from .deck_builder_layout import DECK_BUILDER_LAYOUT
from .state_indicator_layout import (
    SI_MODAL,
    SI_HAND_CARD,
    SI_FIELD_CARD,
    SI_SELECTED_CARD,
    STATE_INDICATOR_LAYOUT,
)
from .trivia_hub_screen_layout import TRIVIA_HUB_LAYOUT
from .trivia_puzzle_screen_layout import TRIVIA_PUZZLE_LAYOUT
from .ai_sim_screen_layout import AI_SIM_SCREEN_LAYOUT
from .holo_maker_layout import HOLO_MAKER_LAYOUT

__all__ = [
    "COSMETIC_SUBSCREEN_LAYOUT",
    "MENU_LAYOUT",
    "LOADING_SCREEN_LAYOUT",
    "MAIN_MENU_LAYOUT",
    "MULTIPLAYER_MENU_LAYOUT",
    "GAME_MENU_LAYOUT",
    "SINGLE_PLAYER_MENU_LAYOUT",
    "PROGRESS_UNLOCKABLES_LAYOUT",
    "TUTORIAL_GATE_LAYOUT",
    "MATCH_RESULT_SCREEN_LAYOUT",
    "QUESTS_SCREEN_LAYOUT",
    "CARDBACKS_SCREEN_LAYOUT",
    "CARD_COLLECTION_LAYOUT",
    "ICONS_SCREEN_LAYOUT",
    "LOGOS_SCREEN_LAYOUT",
    "MESSAGES_SCREEN_LAYOUT",
    "DRAFT_SCREEN_LAYOUT",
    "MIXER_PICK_LAYOUT",
    "MIXER_RESULT_LAYOUT",
    "FIND_OPPONENT_SCREEN_LAYOUT",
    "WORLD_PREVIEW_LAYOUT",
    "STORE_SCREEN_LAYOUT",
    "LOCAL_SKIRMISH_SETUP_LAYOUT",
    "DECK_BUILDER_LAYOUT",
    "SI_MODAL",
    "SI_HAND_CARD",
    "SI_FIELD_CARD",
    "SI_SELECTED_CARD",
    "STATE_INDICATOR_LAYOUT",
    "TRIVIA_HUB_LAYOUT",
    "TRIVIA_PUZZLE_LAYOUT",
    "AI_SIM_SCREEN_LAYOUT",
    "HOLO_MAKER_LAYOUT",
]
