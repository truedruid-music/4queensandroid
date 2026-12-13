from enum import Enum

class InGameState(Enum):
    PRE_GAME = 0
    TURN_START = 1
    DRAW = 2
    MAIN_ONE = 3
    COUNTER_OP = 4
    MAIN_TWO = 5
    TURN_END = 6