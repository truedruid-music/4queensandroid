from enum import Enum
import os
import uuid
import game_assets

def generate_id():
    # Strong, practically collision-free id per call
    return uuid.uuid4().hex.upper()

class CardType(Enum):
    HEROINE = "HEROINE"
    ACTION = "ACTION"
    EVENT = "EVENT"
    ITEM = "ITEM"
    CHARM = "CHARM"

class Rarity(Enum):
    S_PLUS = "S+"
    S = "S"
    A = "A"
    B = "B"
    C = "C"

class CurrentState(Enum):
    DECK = "DECK"
    HAND = "HAND"
    FIELD = "FIELD"
    USED = "USED"
    EXILE = "EXILE" #removed from the game.

# FREEZE (SET 3): at most this many cards in a single hand may be Frozen.
# A hand already at the cap can still be targeted - the pick is limited to the
# already-Frozen cards, which raises their value instead of locking a fourth.
MAX_FROZEN_CARDS_PER_HAND = 3

class Card:
    def __init__( #constructor params
        self,
        name="",
        white_cost=0,
        black_cost=0,
        pink_cost=0,
        green_cost=0,
        blue_cost=0,
        yellow_cost=0,
        girl_cost=0,
        text="",
        flavor_text="",
        picture=None,
        logic=None,
        card_type="ACTION",
        rarity="C",
        card_number=0,
        set_identifier="",
        sub_type="",
        is_revealed=False,
        current_state="DECK",
        pquantity=1,
        card_ingame_identifier=None,  # default None so we can generate per-instance
        tags=None,                    # frozenset/iterable of deckbuilding tag strings
    ):
        self.name = name
        self.white_cost = int(white_cost)
        self.black_cost = int(black_cost)
        self.pink_cost = int(pink_cost)
        self.green_cost = int(green_cost)
        self.blue_cost = int(blue_cost)
        self.yellow_cost = int(yellow_cost)
        self.girl_cost = int(girl_cost)
        self.text = text
        self.flavor_text = flavor_text
        self.picture = picture
        #check if picture already has "card_art" in path, if not, add it.
        if self.picture is not None and "card_art" not in str(picture):
            self.picture = game_assets.card_art_path(str(picture))
        self.logic = logic
        self.card_type = CardType(card_type.upper())
        self.rarity = Rarity(rarity)
        self.card_number = card_number
        self.set_identifier = set_identifier
        # Subtype is normalized to an uppercase alphanumeric slug so tribal
        # checks are case/separator agnostic ("Bunnygirl" -> "BUNNYGIRL",
        # "HiredHand" -> "HIREDHAND").
        self.sub_type = "".join(ch for ch in str(sub_type or "").upper() if ch.isalnum())
        self.is_revealed = is_revealed
        self.current_state = CurrentState(current_state.upper())
        self.quantity = int(pquantity)
        self.printed_cost = self.white_cost + self.black_cost + self.pink_cost + self.green_cost + self.blue_cost + self.yellow_cost

        # Deckbuilding tags (playstyle/role/synergy/curve). Populated at DB
        # load time from card_tags.xml + derived curve/tribe tags (see
        # card_tags.py). Never used for legality — deck validation ignores it.
        self.tags = frozenset(tags) if tags else frozenset()

        # Generate a new id for each instance unless one is explicitly provided
        if card_ingame_identifier is None:
            self.card_ingame_identifier = generate_id()
        else:
            self.card_ingame_identifier = str(card_ingame_identifier)

        self.owner = None #owner needs to be set during deck creation, not card creation.

        #Special Effect Variables
        self.is_silenced = False #cards start out NOT silenced.
        self.silence_timer = 0   #if silenced, how many turns left? This should get checked in the players SOT effects
        self.silence_originator = None #sometimes a card is tied to another card and only becomes unsilenced when the originator is no longer on the field.
        self.is_dream_created = False #normal cards are NOT created by a DREAM effect.

        #FREEZE (SET 3): hand denial. A Frozen card cannot be played. A Frozen
        #non-Item loses 1 Freeze value whenever its owner plays a non-Item card;
        #a Frozen Item loses 1 at the start of its owner's turn. At 0 it thaws,
        #and it thaws the moment it leaves its owner's HAND (see current_state).
        self.is_frozen = False
        self.freeze_value = 0
        self.freeze_originator = None

        #MANA
        self.mana_cost = {
            "WHITE": self.white_cost,
            "BLACK": self.black_cost,
            "PINK": self.pink_cost,
            "GREEN": self.green_cost,
            "BLUE": self.blue_cost,
            "YELLOW": self.yellow_cost,
        }

    def decrement_silence_timer(self):
        """Decrement the silence timer by 1. 
        If it reaches 0, unsilence the card.
        ALSO CHECK THE STATE AND MAKE SURE THAT IF ITS NOT ON THE FIELD, 
        ITS NOT SILENCED."""
        if self.is_silenced:
            self.silence_timer = self.silence_timer - 1

            if self.silence_timer <= 0:

                if (self.silence_originator is None): #only if there is no originator

                    self.is_silenced = False

                elif (self.silence_originator.current_state != CurrentState.FIELD):

                    self.is_silenced = False
                    self.silence_originator = None #reset the originator if its no longer on the field

                self.silence_timer = 0

            if not self.current_state == CurrentState.FIELD:
                self.is_silenced = False
                self.silence_timer = 0
                self.silence_originator = None

    # ── FREEZE (SET 3) ──────────────────────────────────────────────────
    @property
    def current_state(self):
        return self._current_state

    @current_state.setter
    def current_state(self, value):
        if isinstance(value, str) and value in CurrentState.__members__:
            value = CurrentState[value]
        previous = getattr(self, "_current_state", None)
        self._current_state = value
        # "A Frozen card that leaves its owner's Hand thaws immediately."
        # Every zone change in the engine writes current_state, so routing the
        # rule through this setter keeps it airtight: play, discard, tuck/flip,
        # Corrupt and any future zone move thaw here, with no per-site hooks to
        # forget (the silent-bug shape the Silence/discard specs warn about).
        if (previous is not None
                and previous != value
                and previous == CurrentState.HAND
                and getattr(self, "is_frozen", False)):
            self.thaw_freeze()

    def freeze(self, value, originator=None):
        """Apply Freeze ``value``, or add it to an existing Freeze value.

        Re-freezing a Frozen card does not stack a second lock; it raises the
        existing value by ``value``. Returns the new Freeze value.
        """
        amount = int(value or 0)
        if amount <= 0:
            return int(self.freeze_value or 0)
        self.is_frozen = True
        self.freeze_value = int(self.freeze_value or 0) + amount
        if originator is not None:
            self.freeze_originator = originator
        return self.freeze_value

    def thaw_freeze(self):
        """Clear the Freeze completely (flag, value and originator)."""
        self.is_frozen = False
        self.freeze_value = 0
        self.freeze_originator = None

    def decrement_freeze_value(self, amount=1):
        """Lower the Freeze value and thaw at 0. No-op on an unfrozen card."""
        if not getattr(self, "is_frozen", False):
            return 0
        self.freeze_value = int(self.freeze_value or 0) - int(amount)
        if self.freeze_value <= 0:
            self.thaw_freeze()
        return self.freeze_value

    def identity(self):
        """Canonical set-aware identity tuple ``(set_id, card_number)``.

        Cards without an explicit set_identifier are treated as SET1.
        """
        return (self.set_identifier or "SET1", int(self.card_number))

    def set_card_id(self):
        """Stable string identity ``"SET2:1"`` for wire/log/debug use."""
        return f"{self.set_identifier or 'SET1'}:{int(self.card_number)}"

    def regenerate_id(self):
        """Force a new unique id for this instance (useful after copying, since card_db stores templates, and new cards are just copies of the template, we need to re-run this.)."""
        self.card_ingame_identifier = generate_id()

    def clone(self, *, quantity=1):
        """Return a new Card instance copied from this one with a fresh id.
        quantity is optional and defaults to 1 for the cloned instance.
        """
        self.regenerate_id() #regen the ID first
        return Card(
            name=self.name,
            white_cost=self.white_cost,
            black_cost=self.black_cost,
            pink_cost=self.pink_cost,
            green_cost=self.green_cost,
            blue_cost=self.blue_cost,
            yellow_cost=self.yellow_cost,
            girl_cost=self.girl_cost,
            text=self.text,
            flavor_text=self.flavor_text,
            picture=self.picture,          # picture is a path string in your class
            logic=self.logic,
            card_type=self.card_type.value if isinstance(self.card_type, Enum) else self.card_type,
            rarity=self.rarity.value if isinstance(self.rarity, Enum) else self.rarity,
            card_number=self.card_number,
            set_identifier=self.set_identifier,
            sub_type=self.sub_type,
            is_revealed=self.is_revealed,
            current_state=self.current_state.value if isinstance(self.current_state, Enum) else self.current_state,
            pquantity=quantity,
            tags=self.tags
        )
    
        #check if picture has multiple \\card_art\\card_art_XXX.png paths, if so, only keep the last one.
        if self.picture is not None and '\\card_art\\' in self.picture:
            parts = self.picture.split('card_art\\')
            self.picture = game_assets.card_art_path(parts[-1])
    #end clone() function

    def __str__(self):
        return f"{self.name} (Type: {self.card_type.name}, Rarity: {self.rarity.name}) - {self.text}"