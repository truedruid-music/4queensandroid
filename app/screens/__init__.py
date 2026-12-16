"""Menu screens."""

from app.screens.base import BaseScreen
from app.screens.cards import CardsScreen
from app.screens.cup import CupScreen
from app.screens.deck_builder import DeckBuilderScreen
from app.screens.decks import DecksScreen
from app.screens.heroines import HeroinesScreen
from app.screens.home import HomeScreen
from app.screens.play import PlayScreen
from app.screens.play_modes import PlayModesScreen
from app.screens.quests import QuestsScreen
from app.screens.settings import SettingsScreen
from app.screens.store import StoreScreen
from app.screens.tutorial import TutorialScreen

__all__ = ["BaseScreen", "CardsScreen", "CupScreen", "DeckBuilderScreen",
           "DecksScreen", "HeroinesScreen", "HomeScreen", "PlayModesScreen",
           "PlayScreen", "QuestsScreen", "SettingsScreen", "StoreScreen",
           "TutorialScreen"]
