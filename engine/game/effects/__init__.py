# game/effects/__init__.py
from .dispatcher import *
from .helpers import *
from .registry import *
from .handlers import *

# Deck Power resolvers (deck-powers-spec.md). Not card handlers, so they live
# beside the package rather than in handlers/. Imported last so the helpers they
# call are already loaded.
from .deck_power_effects import *