"""Client-authoritative relay server -- pure forwarder, no game engine.

Per-match footprint: ~25 KB (WebSocket pair + metadata + heartbeat tracker).
100 concurrent matches ~= 2.5 MB total.
"""

from __future__ import annotations

try:
    from debug_log import tprint
except ImportError:
    from engine.debug_log import tprint

import asyncio
import os
import sys
import time
import uuid
from typing import Any, Dict, List, Optional

# Ensure project root is on sys.path so net.* imports resolve.
_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from net.card_db_loader import compute_sets_bundle_hash
from net.protocol import (
    Envelope,
    HeartbeatTracker,
    ProtocolError,
    RelayConnection,
    decode_message,
    encode_message,
    make_error_payload,
    validate_enqueue,
    validate_hello,
    validate_state_push,
    validate_heartbeat,
    validate_match_end,
)

try:
    import websockets
except ImportError as exc:
    websockets = None
    _IMPORT_ERROR = exc
else:
    _IMPORT_ERROR = None

from player_manager import PlayerManager


class MatchmakingServer:
    """Client-authoritative relay server.

    Responsibilities (the ONLY game logic on the server):
      1. Card DB hash check at hello time.
      2. Matchmaking queue -> match_found with rng_seed.
      3. Forward state_push envelopes between clients + ack sender.
      4. Compare heartbeat fingerprints for state corruption.
      5. Enforce turn timeout via per-match asyncio.Task.
      6. Compute ELO at match_end.

    The server does NOT run a game engine, validate actions, open modals,
    or track priority.  All of that lives on the clients.
    """

    TURN_TIMEOUT_SECONDS = 90
    GRACE_PERIOD_SECONDS = 30
    DISCONNECT_GRACE_SECONDS = 45
    MAX_TIMEOUTS_BEFORE_FORFEIT = 3

    def __init__(self):
        self.queue: List[Dict] = []
        self.matches: Dict[str, RelayConnection] = {}
        self.player_to_match: Dict[str, str] = {}
        self._card_db_hash = compute_sets_bundle_hash()
        tprint(f"[SERVER] Card DB bundle hash: {self._card_db_hash[:20]}...")

        _data_dir = os.environ.get("DATA_DIR", ".")
        self.player_manager = PlayerManager(base_path=_data_dir)
        self._ws_map: dict[int, str] = {}

        # Heartbeat warning threshold (seconds).  If a client sends no
        # heartbeat for this long the server logs a warning but does NOT
        # drop the match.  Missing heartbeats are not corruption.
        self.HEARTBEAT_LOST_WARN_SECONDS = 60.0

        # Per-match heartbeat timer tasks so we can cancel them on match end.
        self._heartbeat_timers: Dict[str, asyncio.Task] = {}

    # ── helpers ──────────────────────────────────────────────────────
    async def _send(self, ws, envelope: Envelope):
        if ws is not None:
            await ws.send(encode_message(envelope))

    async def _send_error(self, ws, code: str, message: str, *, recoverable: bool = True):
        await self._send(
            ws,
            Envelope(
                message_type="error",
                payload=make_error_payload(code, message, recoverable=recoverable),
            ),
        )

    def _create_match(self, player_a: Dict, player_b: Dict) -> tuple[str, RelayConnection]:
        """Create a match and return (match_id, relay).

        Sorts player dicts by player_id so ws_a always belongs to
        player_a_id and ws_b always belongs to player_b_id.  Without
        this sort the queue-pop order could cross the alphabetical
        order, causing get_opponent_ws() to return the sender's own
        WebSocket (snapshots echoed back to the sender).
        """
        match_id = uuid.uuid4().hex

        # Sort so the alphabetically-first player is always entry 0.
        # This keeps ws_a/b, deck_id_a/b, and player_a/b_id aligned.
        sorted_players = sorted(
            [player_a, player_b], key=lambda p: p["player_id"]
        )
        p_a = sorted_players[0]
        p_b = sorted_players[1]
        a_id = p_a["player_id"]
        b_id = p_b["player_id"]

        rng_seed = int(time.time() * 1000) % 1000000

        relay = RelayConnection(
            match_id=match_id,
            player_a_id=a_id,
            player_b_id=b_id,
            ws_a=p_a["websocket"],
            ws_b=p_b["websocket"],
            rng_seed=rng_seed,
            deck_id_a=str(p_a.get("deck_id", "001")),
            deck_id_b=str(p_b.get("deck_id", "001")),
            deck_cards_a=p_a.get("deck_cards", []),
            deck_cards_b=p_b.get("deck_cards", []),
            current_icon_a=str(p_a.get("current_icon", "") or ""),
            current_icon_b=str(p_b.get("current_icon", "") or ""),
            started_at=time.time(),
            turn_started_at=time.time(),
            priority_player_id=a_id,
            expected_card_db_hash=self._card_db_hash,
            heartbeat_interval_seconds=30.0,
        )

        self.matches[match_id] = relay
        self.player_to_match[a_id] = match_id
        self.player_to_match[b_id] = match_id
        return match_id, relay

    async def _notify_match_found(self, relay: RelayConnection):
        """Send match_found to both players with seat and rng_seed."""
        ids_sorted = sorted([relay.player_a_id, relay.player_b_id])

        # Map opponent data from the relay connection (avoids reading stale queue entries).
        opp_cards_map = {
            relay.player_a_id: relay.deck_cards_b,
            relay.player_b_id: relay.deck_cards_a,
        }
        opp_icon_map = {
            relay.player_a_id: relay.current_icon_b,
            relay.player_b_id: relay.current_icon_a,
        }
        player_entries = [
            {"pid": relay.player_a_id, "ws": relay.ws_a, "opp_pid": relay.player_b_id, "opp_deck": relay.deck_id_b, "opp_icon": opp_icon_map.get(relay.player_a_id, "")},
            {"pid": relay.player_b_id, "ws": relay.ws_b, "opp_pid": relay.player_a_id, "opp_deck": relay.deck_id_a, "opp_icon": opp_icon_map.get(relay.player_b_id, "")},
        ]

        for seat, player_entry in enumerate(player_entries, start=1):
            ws = player_entry["ws"]
            if ws is None:
                continue
            opp_id = player_entry["opp_pid"]
            await self._send(
                ws,
                Envelope(
                    message_type="match_found",
                    match_id=relay.match_id,
                    payload={
                        "match_id": relay.match_id,
                        "seat": seat,
                        "rng_seed": relay.rng_seed,
                        "player_id": player_entry["pid"],
                        "opponent_player_id": player_entry["opp_pid"],
                        "opponent_deck_id": player_entry["opp_deck"],
                        "opponent_deck_cards": opp_cards_map.get(player_entry["pid"], []),
                        "opponent_icon_id": player_entry["opp_icon"],
                        "heartbeat_interval_seconds": relay.heartbeat_interval_seconds,
                        "player_ids_sorted": ids_sorted,
                    },
                ),
            )
        # Clean up queue entries that are now in a match
        self.queue = [e for e in self.queue if e.get("player_id") not in (relay.player_a_id, relay.player_b_id)]

    # ── turn timer (server-side asyncio task per match) ──────────────
    async def _turn_timer_task(self, match_id: str):
        """Per-match asyncio task: fires auto-end-phase on timeout."""
        while True:
            await asyncio.sleep(1)
            relay = self.matches.get(match_id)
            if relay is None or relay.match_over:
                return

            elapsed = time.time() - relay.turn_started_at
            remaining = relay.TURN_TIMEOUT_SECONDS - elapsed

            if remaining <= 0:
                # Auto end-phase on behalf of the priority holder
                tprint(f"[SERVER] Turn timer expired for {match_id} "
                      f"(priority={relay.priority_player_id}). Auto-advancing.")
                # Bump state version and switch priority
                relay.turn_started_at = time.time()
                relay.timeout_counts[relay.priority_player_id] = (
                    relay.timeout_counts.get(relay.priority_player_id, 0) + 1
                )

                if relay.timeout_counts[relay.priority_player_id] >= relay.MAX_TIMEOUTS_BEFORE_FORFEIT:
                    await self._forfeit_match(
                        match_id, relay.priority_player_id, "timeout_limit_exceeded"
                    )
                    return

                # Swap priority to the other player
                relay.priority_player_id = relay.get_opponent_id(relay.priority_player_id)
                return  # Timer resets on next state_push from the new priority holder

    def _start_turn_timer(self, match_id: str):
        relay = self.matches.get(match_id)
        if relay is None or relay.match_over:
            return
        # Cancel existing timer if any
        if relay.turn_timeout_task is not None:
            relay.turn_timeout_task.cancel()
        relay.turn_timeout_task = asyncio.create_task(self._turn_timer_task(match_id))

    def _cancel_turn_timer(self, match_id: str):
        relay = self.matches.get(match_id)
        if relay and relay.turn_timeout_task:
            relay.turn_timeout_task.cancel()
            relay.turn_timeout_task = None

    # ── heartbeat monitoring ─────────────────────────────────────────
    def _check_heartbeat_corruption(self, relay: RelayConnection):
        """Compare both clients' heartbeats tagged with same msg_id."""
        ht = relay.heartbeat_tracker
        if ht.last_heartbeat_a is None or ht.last_heartbeat_b is None:
            return

        msg_a, fp_a = ht.last_heartbeat_a
        msg_b, fp_b = ht.last_heartbeat_b

        if msg_a == msg_b and fp_a != fp_b:
            # CORRUPTION DETECTED -- both clients claim same causality horizon
            # but different fingerprints
            if ht.corruption_detected_at is None:
                ht.corruption_detected_at = time.time()
                asyncio.create_task(self._handle_state_corruption(relay))

    async def _handle_state_corruption(self, relay: RelayConnection):
        """Notify both clients and drop the match."""
        tprint(f"[SERVER] STATE_CORRUPTION detected for match {relay.match_id}")
        error_payload = make_error_payload(
            "state_corruption",
            "Match ended unexpectedly due to a state desync.",
            recoverable=False,
        )
        # Fire-and-forget to both
        for ws in (relay.ws_a, relay.ws_b):
            if ws is not None:
                try:
                    await ws.send(encode_message(Envelope(
                        message_type="error",
                        match_id=relay.match_id,
                        payload=error_payload,
                    )))
                except Exception:
                    pass

        await asyncio.sleep(0.5)
        relay.match_over = True
        self._cancel_turn_timer(relay.match_id)
        self._cleanup_match(relay.match_id)



    # ── match lifecycle ──────────────────────────────────────────────
    def _cleanup_match(self, match_id: str):
        relay = self.matches.pop(match_id, None)
        if relay is None:
            return
        self.player_to_match.pop(relay.player_a_id, None)
        self.player_to_match.pop(relay.player_b_id, None)
        self._cancel_turn_timer(match_id)
        # Cancel heartbeat timer if any
        hb_task = self._heartbeat_timers.pop(match_id, None)
        if hb_task:
            hb_task.cancel()

    async def _forfeit_match(self, match_id: str, loser_id: str, reason: str):
        relay = self.matches.get(match_id)
        if relay is None or relay.match_over:
            return
        relay.match_over = True
        winner_id = relay.get_opponent_id(loser_id)
        await self._handle_match_end(relay, winner_id, loser_id, reason)

    async def _handle_match_end(
        self, relay: RelayConnection, winner_id: str, loser_id: str, reason: str
    ):
        """Compute ELO and broadcast match_result to both players."""
        elo_result = self.player_manager.record_ranked_match(winner_id, loser_id)
        self.player_manager.touch_activity(winner_id)
        self.player_manager.touch_activity(loser_id)

        for pid, ws in [(relay.player_a_id, relay.ws_a), (relay.player_b_id, relay.ws_b)]:
            if ws is None:
                continue
            is_winner = pid == winner_id
            profile = self.player_manager.get_player(pid)
            rank_info = None
            if profile:
                rank_info = {
                    "elo": profile["ranked"]["elo_rating"],
                    "wins": profile["ranked"]["games_won"],
                    "losses": profile["ranked"]["games_lost"],
                }
            await self._send(
                ws,
                Envelope(
                    message_type="match_result",
                    match_id=relay.match_id,
                    payload={
                        "winner_player_id": winner_id,
                        "you_win": is_winner,
                        "elo_delta": elo_result.winner_delta if is_winner else elo_result.loser_delta,
                        "elo_changes": {
                            "winner_delta": elo_result.winner_delta,
                            "loser_delta": elo_result.loser_delta,
                        },
                        "rank_info": rank_info,
                        "reason": reason,
                    },
                ),
            )

        self._cleanup_match(relay.match_id)

    # ── message handlers ─────────────────────────────────────────────


    async def _handle_chat_emoji(self, ws, payload: Dict, match_id: str):
        """Forward a chat emoji to the opponent."""
        relay = self.matches.get(match_id)
        if relay is None or relay.match_over:
            return

        emoji_id = payload.get("emoji_id", "")
        player_id = self._ws_map.get(id(ws), "")
        if not emoji_id:
            return

        opponent_ws = relay.get_opponent_ws(player_id)
        if opponent_ws is not None:
            try:
                await self._send(
                    opponent_ws,
                    Envelope(
                        message_type="chat_emoji",
                        match_id=match_id,
                        payload={
                            "emoji_id": emoji_id,
                            "player_id": player_id,
                        },
                    ),
                )
            except Exception as e:
                tprint(f"[SERVER] Failed to forward chat_emoji: {e}")

    async def _handle_enqueue(self, ws, payload: Dict):
        """Add player to matchmaking queue."""
        validate_enqueue(payload)
        player_id = payload["player_id"]
        token = payload.get("token", "")
        deck_id = str(payload.get("deck_id", "001"))
        display_name = payload.get("display_name", "")
        current_icon = payload.get("current_icon", "") or ""

        self.player_manager.get_or_create_player(player_id, display_name=display_name)
        self.player_manager.touch_activity(player_id)
        self._ws_map[id(ws)] = player_id

        deck_cards = payload.get("deck_cards", [])
        self.queue.append({
            "player_id": player_id,
            "token": token,
            "deck_id": deck_id,
            "websocket": ws,
            "current_icon": current_icon,
            "deck_cards": deck_cards,
        })
        await self._send(
            ws,
            Envelope(message_type="queue_ack", payload={"queued": True, "queue_size": len(self.queue)}),
        )

        # Try to create a match
        if len(self.queue) >= 2:
            player_a = self.queue.pop(0)
            player_b = self.queue.pop(0)
            match_id, relay = self._create_match(player_a, player_b)
            await self._notify_match_found(relay)
            self._start_turn_timer(match_id)

    async def _handle_state_push(self, ws, payload: Dict, match_id: str):
        """Forward a state_push from active client to opponent + ack sender."""
        relay = self.matches.get(match_id)
        if relay is None or relay.match_over:
            await self._send_error(ws, "match_not_found", "No active match.")
            return

        validate_state_push(payload)
        msg_id = int(payload["msg_id"])
        snapshot = payload.get("snapshot", {})
        opponent_action = payload.get("opponent_action")
        turn_started_at = payload.get("turn_started_at")
        fingerprint = payload.get("fingerprint", "")
        last_applied_msg_id = payload.get("last_applied_msg_id")
        player_id = self._ws_map.get(id(ws), "")

        # Update heartbeat tracker with latest fingerprint
        if fingerprint:
            if player_id == relay.player_a_id:
                relay.heartbeat_tracker.last_heartbeat_a = (last_applied_msg_id, fingerprint)
            else:
                relay.heartbeat_tracker.last_heartbeat_b = (last_applied_msg_id, fingerprint)
            self._check_heartbeat_corruption(relay)

        # Forward to opponent
        opponent_ws = relay.get_opponent_ws(player_id)
        forward_payload = {
            "snapshot": snapshot,
            "msg_id": msg_id,
        }
        if opponent_action is not None:
            forward_payload["opponent_action"] = opponent_action
        if turn_started_at is not None:
            forward_payload["turn_started_at"] = turn_started_at
            relay.turn_started_at = float(turn_started_at)

        if opponent_ws is not None:
            try:
                await self._send(
                    opponent_ws,
                    Envelope(
                        message_type="snapshot",
                        match_id=match_id,
                        payload=forward_payload,
                    ),
                )
                ack_status = "delivered"
            except Exception as e:
                tprint(f"[SERVER] Failed to forward state_push to opponent: {e}")
                ack_status = "failed"
        else:
            ack_status = "failed"

        # Ack back to sender
        await self._send(
            ws,
            Envelope(
                message_type="ack",
                match_id=match_id,
                payload={
                    "msg_id": msg_id,
                    "status": ack_status,
                    "server_last_msg_id": msg_id,
                },
            ),
        )

        # Update priority tracker: after a state_push, priority passes to opponent
        relay.priority_player_id = relay.get_opponent_id(player_id)
        self._start_turn_timer(match_id)

    async def _handle_heartbeat(self, ws, payload: Dict, match_id: str):
        """Record heartbeat fingerprint and check for corruption."""
        relay = self.matches.get(match_id)
        if relay is None or relay.match_over:
            return

        validate_heartbeat(payload)
        last_applied_msg_id = int(payload["last_applied_msg_id"])
        fingerprint = payload["fingerprint"]
        player_id = self._ws_map.get(id(ws), "")

        if player_id == relay.player_a_id:
            relay.heartbeat_tracker.last_heartbeat_a = (last_applied_msg_id, fingerprint)
        elif player_id == relay.player_b_id:
            relay.heartbeat_tracker.last_heartbeat_b = (last_applied_msg_id, fingerprint)

        self._check_heartbeat_corruption(relay)

    async def _handle_match_end_msg(self, ws, payload: Dict, match_id: str):
        """Client reports victory.  Server validates ELO and computes delta."""
        relay = self.matches.get(match_id)
        if relay is None or relay.match_over:
            await self._send_error(ws, "match_not_found", "No active match.")
            return

        validate_match_end(payload)
        winner_id = payload["winner_player_id"]
        loser_id = payload["loser_player_id"]
        reason = payload.get("reason", "standard_victory")

        # Anti-cheat: validate claimed ELO against server state
        # (client could lie about their ELO to manipulate deltas)
        winner_profile = self.player_manager.get_player(winner_id)
        loser_profile = self.player_manager.get_player(loser_id)
        server_winner_elo = winner_profile["ranked"]["elo_rating"] if winner_profile else 1200
        server_loser_elo = loser_profile["ranked"]["elo_rating"] if loser_profile else 1200

        claimed_winner_elo = payload.get("winner_elo", server_winner_elo)
        claimed_loser_elo = payload.get("loser_elo", server_loser_elo)

        # Log mismatch but still use server values (anti-cheat)
        if abs(claimed_winner_elo - server_winner_elo) > 5:
            tprint(f"[SERVER] ELO mismatch: client claimed winner_elo={claimed_winner_elo}, "
                  f"server has {server_winner_elo}")

        relay.match_over = True
        await self._handle_match_end(relay, winner_id, loser_id, reason)

    async def _handle_mulligan_response(self, ws, payload: Dict, match_id: str):
        """Track mulligan counts for RNG alignment, forward to opponent."""
        relay = self.matches.get(match_id)
        if relay is None or relay.match_over:
            return

        player_id = self._ws_map.get(id(ws), "")
        keep_hand = bool(payload.get("keep_hand", True))

        if not keep_hand:
            if player_id == relay.player_a_id:
                relay.mulligan_count_a += 1
            else:
                relay.mulligan_count_b += 1
        else:
            # Player resolved mulligan (kept hand or forced)
            if player_id == relay.player_a_id:
                relay.mulligan_resolved_a = True
            else:
                relay.mulligan_resolved_b = True

        # Broadcast updated mulligan counts so clients stay RNG-aligned
        sync_payload = {
            "mulligan_count_a": relay.mulligan_count_a,
            "mulligan_count_b": relay.mulligan_count_b,
            "player_id": player_id,
            "keep_hand": keep_hand,
        }
        for pid_entry, ws_entry in [
            (relay.player_a_id, relay.ws_a),
            (relay.player_b_id, relay.ws_b),
        ]:
            if ws_entry is not None:
                await self._send(
                    ws_entry,
                    Envelope(
                        message_type="mulligan_sync",
                        match_id=match_id,
                        payload=sync_payload,
                    ),
                )

        # If both players have resolved mulligans, tell both to start the game
        if relay.mulligan_resolved_a and relay.mulligan_resolved_b:
            for ws_entry in (relay.ws_a, relay.ws_b):
                if ws_entry is not None:
                    await self._send(
                        ws_entry,
                        Envelope(
                            message_type="mulligan_complete",
                            match_id=match_id,
                            payload={"ready": True},
                        ),
                    )

    # ── existing handlers (kept from v1) ─────────────────────────────
    async def _handle_get_active_players(self, ws, payload):
        count = self.player_manager.count_active_players(window_seconds=900)
        await self._send(
            ws,
            Envelope(
                message_type="active_players",
                payload={"count": count, "window_seconds": 900},
            ),
        )

    async def _handle_ladder_request(self, ws, payload):
        top_n = int(payload.get("top_n", 20))
        ladder = self.player_manager.get_ladder(top_n=top_n)
        await self._send(
            ws,
            Envelope(message_type="ladder_data", payload={"ladder": ladder, "top_n": top_n}),
        )

    async def _handle_set_display_name(self, ws, payload):
        player_id = payload.get("player_id")
        display_name = payload.get("display_name", "")
        if not player_id or not display_name:
            await self._send_error(ws, "missing_field", "player_id and display_name required.")
            return
        profile = self.player_manager.get_or_create_player(player_id)
        profile["display_name"] = display_name
        self.player_manager.save_player(player_id, profile)
        await self._send(
            ws,
            Envelope(message_type="display_name_ack", payload={"display_name": display_name}),
        )

    async def _handle_get_profile(self, ws, payload):
        player_id = payload.get("player_id")
        if not player_id:
            await self._send_error(ws, "missing_player_id", "player_id required.")
            return
        profile = self.player_manager.get_player(player_id)
        if profile is None:
            await self._send_error(ws, "player_not_found", "No profile found.")
            return
        await self._send(
            ws,
            Envelope(
                message_type="player_profile",
                payload={
                    "player_id": player_id,
                    "display_name": profile.get("display_name", ""),
                    "elo": profile["ranked"]["elo_rating"],
                    "wins": profile["ranked"]["games_won"],
                    "losses": profile["ranked"]["games_lost"],
                    "games_played": profile["ranked"]["games_played"],
                    "streak": profile["ranked"]["current_streak"],
                },
            ),
        )

    async def _handle_decline_match(self, ws, payload):
        player_id = payload.get("player_id")
        match_id = payload.get("match_id")
        if not match_id or match_id not in self.matches:
            await self._send_error(ws, "match_not_found", "No active match to decline.")
            return

        relay = self.matches.pop(match_id)
        other_ws = relay.get_opponent_ws(player_id)
        other_id = relay.get_opponent_id(player_id)

        self.player_to_match.pop(relay.player_a_id, None)
        self.player_to_match.pop(relay.player_b_id, None)

        self.queue = [e for e in self.queue if e.get("player_id") != player_id]

        if other_ws is not None:
            await self._send(
                other_ws,
                Envelope(
                    message_type="match_cancelled",
                    payload={"match_id": match_id, "reason": "opponent_declined"},
                ),
            )
        await self._send(
            ws,
            Envelope(message_type="decline_ack", payload={"declined": True, "match_id": match_id}),
        )

    async def _handle_dequeue(self, ws, payload):
        player_id = payload.get("player_id")
        removed = False
        for i, entry in enumerate(self.queue):
            if entry.get("websocket") is ws:
                self.queue.pop(i)
                removed = True
                break
        await self._send(
            ws,
            Envelope(message_type="dequeue_ack", payload={"removed": removed, "player_id": player_id}),
        )

    # ── cleanup ──────────────────────────────────────────────────────
    async def _connection_cleanup(self, ws):
        player_id = self._ws_map.pop(id(ws), None)
        if player_id:
            match_id = self.player_to_match.get(player_id)
            if match_id and match_id in self.matches:
                await self._forfeit_match(match_id, player_id, "disconnect_timeout")
        self.queue = [entry for entry in self.queue if entry.get("websocket") is not ws]

    # ── main WebSocket handler ───────────────────────────────────────
    async def handle_ws(self, ws):
        """Process all incoming WebSocket messages."""
        # ── Hash verification ──
        await self._send(
            ws,
            Envelope(
                message_type="card_db_hash",
                payload={"hash": self._card_db_hash},
            ),
        )
        hash_verified = False

        try:
            async for raw_message in ws:
                try:
                    msg = decode_message(raw_message)
                except ProtocolError as exc:
                    await self._send_error(ws, "bad_message", str(exc))
                    continue

                msg_type = msg["type"]
                payload = msg.get("payload", {})
                match_id = msg.get("match_id")

                # hash check must come first
                if msg_type == "card_db_hash_ack":
                    if hash_verified:
                        continue
                    if payload.get("match") and payload.get("client_hash") == self._card_db_hash:
                        hash_verified = True
                    else:
                        await self._send_error(
                            ws, "card_db_mismatch",
                            "Your card database version doesn't match the server. "
                            "Please update your game to play online.",
                            recoverable=False,
                        )
                        return
                    continue

                if not hash_verified:
                    await self._send_error(
                        ws, "hash_not_verified",
                        "Card DB hash must be verified first.",
                        recoverable=False,
                    )
                    return

                try:
                    if msg_type == "enqueue":
                        await self._handle_enqueue(ws, payload)
                    elif msg_type == "state_push":
                        await self._handle_state_push(ws, payload, match_id=match_id)
                    elif msg_type == "heartbeat":
                        await self._handle_heartbeat(ws, payload, match_id=match_id)
                    elif msg_type == "match_end":
                        await self._handle_match_end_msg(ws, payload, match_id=match_id)
                    elif msg_type == "mulligan_response":
                        await self._handle_mulligan_response(ws, payload, match_id=match_id)
                    elif msg_type == "dequeue":
                        await self._handle_dequeue(ws, payload)
                    elif msg_type == "decline_match":
                        await self._handle_decline_match(ws, payload)
                    elif msg_type == "get_active_players":
                        await self._handle_get_active_players(ws, payload)
                    elif msg_type == "ladder_request":
                        await self._handle_ladder_request(ws, payload)
                    elif msg_type == "set_display_name":
                        await self._handle_set_display_name(ws, payload)
                    elif msg_type == "get_profile":
                        await self._handle_get_profile(ws, payload)
                    elif msg_type == "chat_emoji":
                        await self._handle_chat_emoji(ws, payload, match_id=match_id)
                    elif msg_type == "ping":
                        await self._send(ws, Envelope(message_type="pong", payload={}))
                    else:
                        await self._send_error(ws, "unsupported_type", f"Unsupported type {msg_type}")
                except ProtocolError as exc:
                    await self._send_error(ws, "schema_error", str(exc))
        finally:
            await self._connection_cleanup(ws)

    # ── run ──────────────────────────────────────────────────────────
    async def run(self, host="127.0.0.1", port=8765):
        if websockets is None:
            raise RuntimeError("Install websockets package first.") from _IMPORT_ERROR
        async with websockets.serve(self.handle_ws, host, port):
            tprint(f"[SERVER] Listening on ws://{host}:{port} - waiting for players...")
            await asyncio.Future()  # run forever


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Client-authoritative relay multiplayer server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address")
    parser.add_argument("--port", type=int, default=8765, help="Bind port")
    args = parser.parse_args()

    server = MatchmakingServer()
    asyncio.run(server.run(host=args.host, port=args.port))


if __name__ == "__main__":
    main()
