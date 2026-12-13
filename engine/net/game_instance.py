"""Lightweight relay connection for client-authoritative multiplayer.

Replaces the old authoritative ``GameInstance`` (which ran a full ``GameContext``
engine on the server).  In the relay model the server holds only the WebSocket
pair + routing metadata — all game logic runs on the clients.
"""

from __future__ import annotations

# Re-export the RelayConnection dataclass from protocol so existing
# ``from net.game_instance import GameInstance`` imports don't break
# during the transition.  New code should use ``RelayConnection`` directly.
from net.protocol import RelayConnection, HeartbeatTracker  # noqa: F401

# Compatibility alias — remove once all callers have been updated.
GameInstance = RelayConnection
