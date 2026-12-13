#ingame_effects.py
from modal_example import Modal_Helper
from card import Card
from card import CardType
from card import CurrentState

class CardEffect:
    """ Class to represent an in-game effect tied to a card.
    Properties include:
    - trigger_time: When the effect should trigger (e.g., start of turn, end of turn)
    - name: Name of the effect
    - card: The card object that the effect is associated with
    - player: The player who controls the effect
    - card_id: Unique identifier for the card in-game
    """
    def __init__(self, trigger_time, name, card=None, player=None):

        self.trigger_time = trigger_time
        self.card = card
        self.player = player

        self.card_id = card.card_ingame_identifier
        self.name = name

class InGameEffects:
    """ Really a barren class to hold a reference to the Modal_Helper, and Game Context singleton classes.
    This is so that the various game effect handlers can access the modal helper to show modals"""
    def __init__(self, game_context):
        """
        Initialize the InGameEffects class with access to the game context.
        """
        self.game_context = game_context
        self.modals = Modal_Helper
