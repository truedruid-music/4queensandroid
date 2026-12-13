"""Shared multiplayer protocol schemas and helpers.

Client-authoritative relay model (v2):
- Server is a pure forwarder; clients run the engine locally.
- Ping/ack serializes actions (one message at a time).
- Heartbeat fingerprints detect state corruption.
- Turn timer enforced server-side via asyncio task.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import json
import time


PROTOCOL_VERSION = 2


# ── Legacy v1 action types (kept for reference during migration) ──
# "play_card", "activate_card", "end_phase", "concede"
# These are no longer validated by the server; the client applies them
# locally and sends the resulting state_push snapshot.


class ProtocolError(ValueError):
    """Raised when payloads do not satisfy protocol schema."""


def utc_ms() -> int:
    return int(time.time() * 1000)


@dataclass
class Envelope:
    message_type: str
    payload: Dict[str, Any]
    match_id: Optional[str] = None
    state_version: Optional[int] = None
    sender: Optional[str] = None
    protocol_version: int = PROTOCOL_VERSION
    sent_at_ms: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "protocol_version": int(self.protocol_version),
            "type": self.message_type,
            "match_id": self.match_id,
            "state_version": self.state_version,
            "sender": self.sender,
            "sent_at_ms": int(self.sent_at_ms or utc_ms()),
            "payload": self.payload or {},
        }


def encode_message(envelope: Envelope) -> str:
    return json.dumps(envelope.to_dict(), separators=(",", ":"))


def decode_message(raw_text: str) -> Dict[str, Any]:
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ProtocolError(f"invalid_json: {exc}") from exc

    if not isinstance(data, dict):
        raise ProtocolError("root_message_must_be_object")

    _validate_envelope(data)
    return data


def _validate_envelope(data: Dict[str, Any]) -> None:
    if "type" not in data or not isinstance(data["type"], str):
        raise ProtocolError("missing_or_invalid_type")
    if "payload" not in data or not isinstance(data["payload"], dict):
        raise ProtocolError("missing_or_invalid_payload")
    version = data.get("protocol_version", PROTOCOL_VERSION)
    if not isinstance(version, int):
        raise ProtocolError("invalid_protocol_version")


# ── Legacy validators (no longer used by relay server; kept for reference) ──

def validate_client_action(payload: Dict[str, Any]) -> None:
    """DEPRECATED in relay model. Clients validate their own actions."""
    action_type = payload.get("type")
    if action_type not in {"play_card", "activate_card", "end_phase", "concede"}:
        raise ProtocolError("unsupported_action_type")

    if action_type in {"play_card", "activate_card"}:
        card_id = payload.get("card_id")
        if not isinstance(card_id, str) or not card_id.strip():
            raise ProtocolError("missing_card_id")


def validate_join_payload(payload: Dict[str, Any]) -> None:
    """DEPRECATED in relay model. Joining is implicit via match_found + state_push."""
    token = payload.get("token")
    match_id = payload.get("match_id")
    if not isinstance(token, str) or not token.strip():
        raise ProtocolError("missing_token")
    if not isinstance(match_id, str) or not match_id.strip():
        raise ProtocolError("missing_match_id")


def make_error_payload(code: str, message: str, *, recoverable: bool = True) -> Dict[str, Any]:
    return {
        "code": code,
        "message": message,
        "recoverable": bool(recoverable),
    }


# ── Relay model message validators ──

def validate_hello(payload: Dict[str, Any]) -> None:
    if not isinstance(payload.get("player_id"), str) or not payload["player_id"].strip():
        raise ProtocolError("hello: missing player_id")
    if not isinstance(payload.get("auth_token"), str):
        raise ProtocolError("hello: missing auth_token")
    if not isinstance(payload.get("card_db_hash"), str) or not payload["card_db_hash"].strip():
        raise ProtocolError("hello: missing card_db_hash")


def validate_enqueue(payload: Dict[str, Any]) -> None:
    if not isinstance(payload.get("player_id"), str) or not payload["player_id"].strip():
        raise ProtocolError("enqueue: missing player_id")
    if not isinstance(payload.get("token"), str):
        raise ProtocolError("enqueue: missing token")


def validate_state_push(payload: Dict[str, Any]) -> None:
    if not isinstance(payload.get("msg_id"), (int, float)):
        raise ProtocolError("state_push: missing or invalid msg_id")
    if not isinstance(payload.get("snapshot"), dict):
        raise ProtocolError("state_push: missing or invalid snapshot")


def validate_heartbeat(payload: Dict[str, Any]) -> None:
    if not isinstance(payload.get("last_applied_msg_id"), (int, float)):
        raise ProtocolError("heartbeat: missing last_applied_msg_id")
    if not isinstance(payload.get("fingerprint"), str):
        raise ProtocolError("heartbeat: missing fingerprint")


def validate_match_end(payload: Dict[str, Any]) -> None:
    if not isinstance(payload.get("winner_player_id"), str):
        raise ProtocolError("match_end: missing winner_player_id")
    if not isinstance(payload.get("loser_player_id"), str):
        raise ProtocolError("match_end: missing loser_player_id")


# ── Relay connection data structures ──

@dataclass
class HeartbeatTracker:
    """Per-match heartbeat state for corruption detection."""
    last_heartbeat_a: Optional[tuple] = None  # (msg_id, fingerprint)
    last_heartbeat_b: Optional[tuple] = None
    corruption_detected_at: Optional[float] = None


@dataclass
class RelayConnection:
    """Lightweight per-match state (~25 KB). No game engine."""
    match_id: str
    player_a_id: str
    player_b_id: str
    ws_a: Any = None
    ws_b: Any = None
    rng_seed: int = 0
    deck_id_a: str = ""
    deck_id_b: str = ""
    deck_cards_a: list = field(default_factory=list)
    deck_cards_b: list = field(default_factory=list)
    current_icon_a: str = ""
    current_icon_b: str = ""
    started_at: float = 0.0
    turn_started_at: float = 0.0
    priority_player_id: str = ""  # who can act right now
    mulligan_count_a: int = 0
    mulligan_count_b: int = 0
    mulligan_resolved_a: bool = False
    mulligan_resolved_b: bool = False
    turn_timeout_task: Any = None
    heartbeat_tracker: HeartbeatTracker = field(default_factory=HeartbeatTracker)
    state_push_ring_buffer: Any = field(default_factory=lambda: __import__("collections").deque(maxlen=10))
    heartbeat_interval_seconds: float = 30.0
    expected_card_db_hash: str = ""
    match_over: bool = False
    timeout_counts: Dict[str, int] = field(default_factory=dict)
    TURN_TIMEOUT_SECONDS: int = 90
    MAX_TIMEOUTS_BEFORE_FORFEIT: int = 3
    DISCONNECT_GRACE_SECONDS: int = 45

    def get_opponent_ws(self, player_id: str) -> Any:
        if player_id == self.player_a_id:
            return self.ws_b
        return self.ws_a

    def get_opponent_id(self, player_id: str) -> str:
        if player_id == self.player_a_id:
            return self.player_b_id
        return self.player_a_id

    def both_connected(self) -> bool:
        return (self.ws_a is not None and self.ws_b is not None)

