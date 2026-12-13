# game/effects/handlers/__init__.py
from .heroine_effects import *
from .action_effects import *
from .event_effects import *
from .item_effects import *
from .charm_effects import *
from .charm_activations import *

# Set-scoped handler files for loaded sets beyond SET1 (spec §4.6).
# SET2 cards are registered with stub handlers until the SET2 mechanics
# spec lands; these imports make the registrations take effect.
from .set2_heroine_effects import *
from .set2_action_effects import *
from .set2_trio_actions import *
from .set2_event_effects import *
from .set2_item_effects import *
from .set2_charm_effects import *