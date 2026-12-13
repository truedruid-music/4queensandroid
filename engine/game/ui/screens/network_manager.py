"""NetworkManager \u2014 multiplayer-only orchestration logic.

Extracted from card_game.py so single-player (SP) remains untouched and any MP
bug has an isolated blast radius. Composition pattern: `CardGame(self)` calls
`self.mp = NetworkManager(self)` once in __init__, then delegates every MP-only
operation through that field.

Owns:
- HTTP relay client (`net_client`) \u2014 now a RelayClient (HTTP polling)
- Server URL, player_id/auth_token, match_id, seat
- Expected state version, turn timer, status text
- Snapshot apply (with seat-aware perspective swap)
- Modal / prompt / mulligan plumbing (delegates to `screen.modals`)
- push_state() wrapping the HTTP relay push

The poll loop is driven by `CardGame.refresh_ui`'s 30fps timer calling
`self.mp.poll_messages()` \u2014 no Clock.schedule_interval is used, so there is
no separate timer to clean up.
"""

from typing import Any, Callable, Dict, List, Optional
import os
import time

import game_assets

from net.ws_relay_client import WsRelayClient
from sfx import SfxManager


# ---------------------------------------------------------------------------
# Card builders (server hands us minimal card_data; we rehydrate to Card objs)
# ---------------------------------------------------------------------------

def _build_cards_from_card_data(screen, card_data_list, my_player_id):
    """Convert a server-side card_data list into Card instances owned by the
    correct player on the receiving client.

    Each card_data entry carries:
      ``card_number`` \u2014 lookup into ``screen.card_db_dictionary``
      ``card_ingame_identifier`` \u2014 stable per-instance server id
      ``owner_id`` \u2014 absolute player_id (used when present)
      ``owner`` \u2014 legacy ``"USER"`` / ``"OP"`` (fallback)

    Returns ``[Card, ...]`` in the same order as ``card_data_list``. Entries
    with an unknown ``card_number`` are silently dropped (a diagnostic print is
    emitted) so the server can ship partial data without breaking the modal.
    """
    cards = []
    card_db = getattr(screen, "card_db_dictionary", None) or {}
    game_ctx = getattr(screen, "game_context", None)
    current_player = getattr(game_ctx, "current_player", None) if game_ctx else None
    opposing_player = getattr(game_ctx, "opposing_player", None) if game_ctx else None
    set_index = getattr(game_ctx, "card_db_by_set", None) if game_ctx else None

    for cd in card_data_list or []:
        card_number = cd.get("card_number", 0)
        set_id = cd.get("set_identifier", "") or "SET1"
        template = None
        if set_index is not None:
            template = set_index.get((set_id, card_number))
        if template is None:
            template = card_db.get(card_number)
        if not template:
            print(f"[Multiplayer] Cannot build card from {set_id}:{card_number} \u2014 card_db missing")
            continue
        card = template.clone(quantity=1)
        card.set_identifier = set_id
        card.card_ingame_identifier = cd.get("card_ingame_identifier", "")
        owner_id = cd.get("owner_id") or cd.get("owner", "USER")
        if owner_id and owner_id == my_player_id and current_player is not None:
            card.owner = current_player
        elif opposing_player is not None:
            # server-side id mismatch or pre-owner fields \u2014 treat as opponent
            card.owner = opposing_player
        cards.append(card)
    return cards


class NetworkManager:
    """All multiplayer (WebSocket) state and message handling for one match."""

    DEFAULT_SERVER_URL = "https://curious-hummingbird-1831.4queens.deno.net"

    # ── Client-side turn clock (strictly client-side; no server pings) ──
    # The active player gets TURN_WINDOW_SECONDS to run TURN_START → MAIN_ONE.
    # After they end MAIN_ONE, the inactive player gets COUNTER_WINDOW_SECONDS
    # in COUNTER_OP. If the opponent makes a counter play, the turn owner gets
    # MAIN_TWO_WINDOW_SECONDS in MAIN_TWO before auto-advance to TURN_END.
    # Expiry wraps the window up (auto end_phase / counter pass) and counts a
    # timeout; MAX_TIMEOUTS_BEFORE_FORFEIT timeouts is an auto-surrender.
    TURN_WINDOW_SECONDS = 60
    COUNTER_WINDOW_SECONDS = 30
    MAIN_TWO_WINDOW_SECONDS = 30
    MAX_TIMEOUTS_BEFORE_FORFEIT = 3

    # ---------------------------------------------------------------------
    # Construction / lifecycle
    # ---------------------------------------------------------------------
    def __init__(self, screen):
        # Reference back to Kivy screen for callback access.
        self.screen = screen

        # Network state \u2014 set via start_session() once the match is found.
        self.server_url: str = self.DEFAULT_SERVER_URL
        self.net_client = None
        self.player_id: Optional[str] = None
        self.auth_token: Optional[str] = None
        self.match_id: Optional[str] = None
        self.seat: Optional[int] = None  # 1 = player_a, 2 = player_b

        # Sync bookkeeping \u2014 mirrors old CardGame.multiplayer_* attrs.
        self.expected_state_version: int = 0
        self.turn_timer_remaining: int = 0
        self.timeout_counts: Dict[str, int] = {}
        self.status_text: str = "Initializing multiplayer..."

        # Client-side turn clock state (see TURN_WINDOW_SECONDS etc.).
        # ``_window_name`` is the currently armed action window ("TURN",
        # "COUNTER", "MAIN_TWO") and ``_window_deadline`` its wall-clock
        # expiry. ``_window_blocked_since`` tracks how long the clock has
        # been paused behind a modal/effect barrier.
        self._window_name: Optional[str] = None
        self._window_deadline: float = 0.0
        self._window_blocked_since: Optional[float] = None
        # Set once a match end has been reported/observed (disconnect win,
        # timeout surrender, victory) so the turn clock stops ticking while
        # we wait for match_result \u2014 prevents double timeouts / double
        # match_end. Cleared when a new session starts.
        self._result_pending = False

        # Ack gating for relay model (ping/ack serialization).
        self.outstanding_msg_id: Optional[int] = None
        # Completion snapshots keep the local barrier until their relay ACK.
        self._pending_effect_completion_msg_id: Optional[int] = None
        # Start at 1 so the relay's msg_id > since (default 0) filter
        # passes the first push.  msg_id=0 would be invisible.
        self._next_msg_id: int = 1
        self.last_applied_msg_id: int = 0
        self._heartbeat_event = None

        # Player IDs for canonical fingerprint computation (from match_found).
        self._match_player_ids_sorted = None

        # Relay-model match init params (from match_found).
        self.rng_seed: int = 0
        self.opponent_deck_id: str = "001"
        self.opponent_deck_cards: list = []
        self.opponent_player_id: str = ""
        self.opponent_icon_id: str = ""
        self.turn_started_at: float = 0.0

        # Pending state from server (carried over from the matchmaking screen).
        self.pending_snapshot = None
        self.pending_mulligan_hand = None
        self.pending_mulligan_count: int = 0
        # Tracks the player's most recent local mulligan decision so the
        # server-echo fallback never re-shows the modal after they kept.
        self._last_mulligan_decision = None
        self.pending_prompt_state_version: int = 0

        # Pending chat emoji to piggyback on the next state_push
        # (fallback when WS isn't available for instant delivery)
        self._pending_chat_emoji: Optional[str] = None

        # One remote effect decision may pause the local effect chain. The
        # authoritative caster stores the continuation; the opponent only
        # receives the card list and returns selected IDs.
        self._pending_decision: Optional[Dict[str, Any]] = None
        self._resolved_decision_ids = set()
        self._incoming_decision_ids = set()
        self._incoming_decisions: Dict[str, Dict[str, Any]] = {}
        self._incoming_decision_senders: Dict[str, str] = {}
        self._applied_decision_resolution_ids = set()

        # WebSocket game client (replaces HTTP polling for game traffic)
        self._ws_client: Optional[WsRelayClient] = None

    # ---------------------------------------------------------------------
    # Public surface
    # ---------------------------------------------------------------------
    @property
    def is_active(self) -> bool:
        """True iff a WebSocket session has been started for this match."""
        return self.net_client is not None and self.match_id is not None

    def start_session(
        self,
        *,
        server_url: str,
        net_client: Any,
        player_id: str,
        auth_token: str,
        match_id: str,
        seat: Optional[int],
        expected_state_version: int,
        pending_snapshot: Any = None,
        pending_mulligan_hand: Any = None,
        pending_mulligan_count: int = 0,
        rng_seed: int = 0,
        opponent_deck_id: str = "001",
        opponent_deck_cards: Optional[list] = None,
        opponent_player_id: str = "",
        opponent_icon_id: str = "",
        player_ids_sorted: Optional[List[str]] = None,
    ) -> None:
        """Bulk-handoff called by multiplayer_screen.py at cardgame entry."""
        self.server_url = server_url or self.DEFAULT_SERVER_URL
        self.net_client = net_client
        self.player_id = player_id
        self.auth_token = auth_token
        self.match_id = match_id
        self.seat = seat
        self.expected_state_version = expected_state_version
        self.pending_snapshot = pending_snapshot
        self.pending_mulligan_hand = pending_mulligan_hand
        self.pending_mulligan_count = pending_mulligan_count
        self.rng_seed = rng_seed
        self.opponent_deck_id = opponent_deck_id
        self.opponent_deck_cards = list(opponent_deck_cards) if opponent_deck_cards else []
        self.opponent_player_id = opponent_player_id
        self.opponent_icon_id = opponent_icon_id
        # Fresh match \u2014 allow the turn clock to run again.
        self._result_pending = False
        self.timeout_counts = {}
        self._window_name = None
        self._window_deadline = 0.0
        self._window_blocked_since = None
        if player_ids_sorted is not None:
            self._match_player_ids_sorted = list(player_ids_sorted)

        # ── Switch to WebSocket for game traffic ──
        # The HTTP RelayClient already handled enqueue + matchmaking.
        # Now we open a persistent WebSocket for state push/receive.
        if self.server_url and self.match_id and self.player_id:
            try:
                self._ws_client = WsRelayClient()
                self._ws_client.connect(
                    self.server_url, self.match_id, self.player_id
                )
                print(f"[NetworkManager] WebSocket relay opened for {self.player_id[:8]} on match {self.match_id[:8]}")
            except Exception as exc:
                print(f"[NetworkManager] WebSocket connect failed, falling back to HTTP: {exc}")
                self._ws_client = None

    def disconnect(self) -> None:
        """Tear down the WebSocket. Safe to call multiple times."""
        self._cancel_heartbeat()
        if self._ws_client is not None:
            try:
                self._ws_client.stop()
            except Exception:
                pass
            self._ws_client = None
        if self.net_client is not None:
            try:
                self.net_client.stop()
            except Exception:
                pass
            self.net_client = None
        self.match_id = None

    def send_action(self, action_payload: Dict[str, Any]) -> None:
        """DEPRECATED in relay model.  Use push_state instead.

        In the relay model the client runs the engine locally, then pushes
        the resulting snapshot via push_state().
        """
        pass

    def push_state(self, snapshot: Dict, opponent_action: Optional[Dict] = None) -> bool:
        """Push authoritative snapshot to server for relay to opponent.

        If a chat emoji was queued (WS was unavailable), it's embedded
        in the snapshot for piggyback delivery.

        Returns True if the push was queued, False if gated (prior ack pending).
        """
        if not self.is_active:
            return False

        # The live WebSocket relay is a dumb pipe: it forwards state pushes
        # directly and does not emit ACK messages. ACK gating is therefore
        # only valid for the HTTP polling fallback. The old unconditional
        # gate left the initial WS snapshot permanently outstanding, causing
        # every later MAIN_ONE -> COUNTER_OP handoff to be dropped.
        ws_connected = (
            self._ws_client is not None
            and self._ws_client.is_connected()
        )
        if not ws_connected and self.outstanding_msg_id is not None:
            # Prior HTTP message not yet acked — queue for later or drop.
            return False

        # Piggyback pending chat emoji on this state push
        if self._pending_chat_emoji is not None:
            snapshot["_pending_chat_emoji"] = self._pending_chat_emoji
            self._pending_chat_emoji = None

        # Inject player IDs so the receiving client can do the seat-aware
        # perspective swap (see _apply_snapshot_message).  Both clients
        # receive the same sorted list from match_found.
        player_ids = self._match_player_ids_sorted
        if player_ids and len(player_ids) == 2:
            snapshot["player_a_id"] = player_ids[0]
            snapshot["player_b_id"] = player_ids[1]
            # Map local-POV turn_owner to an absolute player_id.
            # After the WhosTurn inversion (seat 2, above), PLAYER_TURN
            # always means "my turn" and OP_TURN always means "opponent's
            # turn" on every client.  We map to the sender's own player_id
            # when it's their turn, or to the opponent's id otherwise.
            turn_owner = snapshot.get("turn_owner", "PLAYER_TURN")
            my_id = self.player_id
            if my_id and my_id in player_ids:
                opponent_id = player_ids[0] if my_id == player_ids[1] else player_ids[1]
                snapshot["turn_owner_id"] = (
                    my_id if turn_owner == "PLAYER_TURN" else opponent_id
                )
            else:
                # Fallback: engine-POV mapping (player_a = PLAYER_TURN).
                snapshot["turn_owner_id"] = (
                    player_ids[0] if turn_owner == "PLAYER_TURN" else player_ids[1]
                )

        # Piggyback the client-side turn clock state on every handoff snapshot
        # so both clients agree on timeout counts (enforcement is client-side;
        # the relay never sees these).
        snapshot["turn_timer"] = {
            "remaining_seconds": int(self.get_timer_remaining() or 0),
            "timeout_counts": dict(self.timeout_counts),
        }

        msg_id = self._next_msg_id
        self._next_msg_id += 1

        # Keep the local effect lock until the completion snapshot is ACKed.
        # The context is available through the CardGame screen; this does not
        # affect ordinary snapshots sent when no local resolution is pending.
        game_ctx = getattr(self.screen, "game_context", None)
        if (
            not ws_connected
            and game_ctx is not None
            and getattr(game_ctx, "effect_resolution_pending", False)
            and not bool(snapshot.get("effect_resolution_pending", False))
        ):
            # Only HTTP fallback has an ACK that can release this marker.
            self._pending_effect_completion_msg_id = msg_id

        # Prefer WebSocket; fall back to HTTP polling relay
        if self._ws_client is not None and self._ws_client.is_connected():
            self._ws_client.send_state_push(
                self.match_id, msg_id, snapshot,
                opponent_action=opponent_action,
                turn_started_at=time.time(),
            )
        else:
            self.net_client.send_state_push(
                self.match_id, msg_id, snapshot,
                opponent_action=opponent_action,
                turn_started_at=time.time(),
            )

        # HTTP pushes have an explicit ACK and remain serialized behind it.
        # WebSocket pushes have no ACK contract, so never leave the local
        # manager waiting for an ACK that cannot arrive.
        self.outstanding_msg_id = msg_id if not ws_connected else None
        return True

    def send_decision_request(self, request: Dict[str, Any]) -> bool:
        """Send or queue an opponent-choice request over WebSocket.

        The socket can still be completing its handshake when a card resolves.
        WsRelayClient owns the pre-connect queue, so do not turn that normal
        startup race into a skipped effect.
        """
        if not self.is_active or self._ws_client is None:
            return False
        self._ws_client.send_decision_request(request)
        return True

    def send_decision_response(self, response: Dict[str, Any]) -> bool:
        """Return or queue a response to a previously received decision."""
        if not self.is_active or self._ws_client is None:
            return False
        self._ws_client.send_decision_response(response)
        return True

    def send_decision_resolution(self, resolution: Dict[str, Any]) -> bool:
        """Send a targeted, authoritative post-decision zone reconciliation."""
        if not self.is_active or self._ws_client is None:
            return False
        self._ws_client.send_decision_resolution(resolution)
        return True

    def begin_remote_decision(self, request: Dict[str, Any], on_resolved: Callable[[Dict[str, Any]], None]) -> bool:
        """Register and send one remote decision request."""
        if self._pending_decision is not None:
            print("[NetworkManager] Remote decision already pending")
            return False
        decision_id = str(request.get("decision_id", ""))
        if not decision_id:
            return False
        request = dict(request)
        card_list = request.get("card_list", [])
        eligible_count = sum(
            1 for entry in card_list
            if isinstance(entry, dict) and entry.get("card_ingame_identifier")
        )
        request["selection_count"] = min(
            max(0, int(request.get("selection_count", 0) or 0)),
            eligible_count,
        )
        self._pending_decision = dict(request)
        self._pending_decision["on_resolved"] = on_resolved
        self._pending_decision["prior_effect_resolution_pending"] = bool(
            getattr(getattr(self.screen, "game_context", None), "effect_resolution_pending", False)
        )
        self._pending_decision["eligible_card_ids"] = [
            str(entry.get("card_ingame_identifier", ""))
            for entry in request.get("card_list", [])
            if isinstance(entry, dict) and entry.get("card_ingame_identifier")
        ]
        self._pending_decision["deadline"] = time.time() + float(request.get("timeout_seconds", 90))
        ctx = getattr(self.screen, "game_context", None)
        if ctx is not None:
            ctx.effect_resolution_pending = True

        # A live socket queues during its handshake. If the match has no live
        # transport at all, resolve through the configured random fallback
        # rather than leaving the effect chain suspended or letting the caster
        # choose the opponent's card locally.
        if not self.send_decision_request(request):
            self._fallback_remote_decision(reason="unavailable")
        return True

    def _resolve_remote_decision(self, response: Dict[str, Any]) -> None:
        """Validate and complete a decision owned by this client's effect chain."""
        decision_id = str(response.get("decision_id", ""))
        pending = self._pending_decision
        if not pending or decision_id != str(pending.get("decision_id", "")):
            return
        if decision_id in self._resolved_decision_ids:
            return
        expected_player = pending.get("decision_player_id")
        sender_id = response.get("player_id")
        if expected_player and sender_id != expected_player:
            return
        allowed = set(pending.get("eligible_card_ids", []))
        selection_count = int(pending.get("selection_count", 1) or 0)
        selected = response.get("selected_cards", [])
        if not isinstance(selected, list):
            return

        # A recipient may cancel/dismiss its modal. Treat that exactly like a
        # timeout: choose a valid eligible card on the authoritative client so
        # the effect chain cannot deadlock. Empty selections are only valid
        # when the request itself asked for zero cards.
        if response.get("cancelled"):
            if selection_count <= 0 or not allowed:
                # A malformed/empty eligible set is a completed no-op. The
                # continuation still runs so a chained effect cannot deadlock.
                selected = []
                selection_count = 0
            else:
                import random
                selected = random.sample(
                    tuple(allowed), min(selection_count, len(allowed))
                )
                response = dict(response)
                response["selected_cards"] = selected
                response["fallback_reason"] = response.get("fallback_reason", "cancelled")

        if len(selected) != selection_count:
            return
        if any(not isinstance(card_id, str) for card_id in selected):
            return
        if len(set(selected)) != len(selected) or not set(selected).issubset(allowed):
            return
        callback = pending.get("on_resolved")
        prior_barrier = bool(pending.get("prior_effect_resolution_pending", False))
        self._resolved_decision_ids.add(decision_id)
        self._pending_decision = None
        if callable(callback):
            callback(dict(response))
        # A normal card play did not have a phase barrier before the remote
        # choice; restore that state after the continuation. If the callback
        # opened a chained remote decision, leave the new decision in charge.
        if self._pending_decision is None and not prior_barrier:
            ctx = getattr(self.screen, "game_context", None)
            if ctx is not None:
                ctx.effect_resolution_pending = False

    def _handle_remote_decision_request(self, payload: Dict[str, Any]) -> None:
        """Show the opponent's own cards and return only selected IDs."""
        sender_id = payload.get("player_id") or payload.get("requesting_player_id")
        if self.opponent_player_id and sender_id != self.opponent_player_id:
            print("[NetworkManager] Ignoring remote decision from unknown player")
            return
        target_id = payload.get("decision_player_id")
        if target_id and target_id != self.player_id:
            return
        card_data = payload.get("card_list", [])
        cards = _build_cards_from_card_data(self.screen, card_data, self.player_id)
        decision_id = str(payload.get("decision_id", ""))
        if not decision_id or decision_id in self._incoming_decision_ids:
            return
        self._incoming_decision_ids.add(decision_id)
        self._incoming_decisions[decision_id] = {
            "requesting_player_id": sender_id,
        }
        if isinstance(sender_id, str) and sender_id:
            self._incoming_decision_senders[decision_id] = sender_id
        count = int(payload.get("selection_count", 1) or 0)
        count = min(max(0, count), len(cards))
        ctx = getattr(self.screen, "game_context", None)
        if ctx is not None:
            ctx.effect_resolution_pending = True

        if count <= 0 or not cards:
            self.send_decision_response({
                "decision_id": decision_id,
                "player_id": self.player_id,
                "selected_cards": [],
                "cancelled": True,
            })
            if ctx is not None:
                ctx.effect_resolution_pending = False
            return

        def _respond(selected_cards):
            selected_ids = [getattr(card, "card_ingame_identifier", "") for card in selected_cards or []]
            self.send_decision_response({
                "decision_id": decision_id,
                "player_id": self.player_id,
                "selected_cards": selected_ids,
            })
            self._incoming_decisions.pop(decision_id, None)
            if ctx is not None:
                ctx.effect_resolution_pending = False

        def _cancel():
            self.send_decision_response({
                "decision_id": decision_id,
                "player_id": self.player_id,
                "selected_cards": [],
                "cancelled": True,
            })
            self._incoming_decisions.pop(decision_id, None)
            if ctx is not None:
                ctx.effect_resolution_pending = False

        modals = getattr(self.screen, "modals", None)
        if modals is None:
            self.send_decision_response({
                "decision_id": decision_id,
                "player_id": self.player_id,
                "selected_cards": [],
                "cancelled": True,
            })
            self._incoming_decisions.pop(decision_id, None)
            if ctx is not None:
                ctx.effect_resolution_pending = False
            return
        # Modal_Helper accepts extra keyword arguments for future routing;
        # target_player is included deliberately so this remains compatible
        # with dispatcher-aware modal implementations while the current local
        # helper simply displays the recipient's own cards.
        try:
            modals.pick_x_cards_from_card_list_modal(
                card_list=cards,
                num_cards=count,
                title=payload.get("question", "Choose cards"),
                callback=_respond,
                dismissal_callback=_cancel,
                decision_id=decision_id,
                target_player=self.player_id,
            )
        except Exception as exc:
            print(f"[NetworkManager] Remote decision modal failed: {exc}")
            self.send_decision_response({
                "decision_id": decision_id,
                "player_id": self.player_id,
                "selected_cards": [],
                "cancelled": True,
            })
            if ctx is not None:
                ctx.effect_resolution_pending = False

    def _apply_decision_resolution(self, payload: Dict[str, Any]) -> None:
        """Apply a validated private zone reconciliation from the caster.

        The sender is authoritative for the effect, but only the target player
        receives this message.  We reconcile existing local card instances by
        stable in-game ID; no card definitions or opponent-private state are
        rebuilt from the wire.
        """
        decision_id = str(payload.get("decision_id", ""))
        if not decision_id or decision_id in self._applied_decision_resolution_ids:
            return
        if decision_id not in self._incoming_decision_ids:
            return

        sender_id = payload.get("player_id")
        expected_sender = self._incoming_decision_senders.get(decision_id)
        if not expected_sender or sender_id != expected_sender:
            print("[NetworkManager] Ignoring decision resolution from unknown player")
            return
        if self.opponent_player_id and sender_id != self.opponent_player_id:
            print("[NetworkManager] Ignoring decision resolution from unknown opponent")
            return
        if payload.get("target_player_id") != self.player_id:
            return

        operation = str(payload.get("operation", "")).upper()
        to_state = str(payload.get("to_state", "")).upper()
        valid_states = {"DECK", "HAND", "FIELD", "USED", "EXILE"}
        expected_states = {
            "DESTROY": {"USED", "EXILE"},
            "SHUFFLE": {"DECK"},
            "FLIP": {"DECK"},
            "TUCK": {"DECK"},
            "HAND": {"HAND"},
        }
        if operation not in expected_states or to_state not in valid_states:
            return
        if to_state not in expected_states[operation]:
            return
        affected_card_ids = payload.get("affected_card_ids")
        card_states = payload.get("card_states")
        deck_order = payload.get("deck_order")
        if (
            not isinstance(affected_card_ids, list)
            or not affected_card_ids
            or any(not isinstance(card_id, str) or not card_id for card_id in affected_card_ids)
            or len(set(affected_card_ids)) != len(affected_card_ids)
            or not isinstance(card_states, list)
            or not isinstance(deck_order, list)
            or any(not isinstance(card_id, str) or not card_id for card_id in deck_order)
            or len(set(deck_order)) != len(deck_order)
        ):
            return

        game_ctx = getattr(self.screen, "game_context", None)
        local_player = getattr(game_ctx, "current_player", None) if game_ctx is not None else None
        local_deck = getattr(local_player, "deck", None)
        local_cards = getattr(local_deck, "cards", None)
        if local_deck is None or not isinstance(local_cards, list):
            return

        local_by_id = {
            str(getattr(card, "card_ingame_identifier", "")): card
            for card in local_cards
            if getattr(card, "card_ingame_identifier", "")
        }
        if any(card_id not in local_by_id for card_id in affected_card_ids):
            print("[NetworkManager] Ignoring incomplete decision resolution; awaiting snapshot")
            return

        state_by_id = {}
        for entry in card_states:
            if not isinstance(entry, dict):
                return
            card_id = entry.get("card_ingame_identifier")
            state_name = str(entry.get("state", "")).upper()
            if (
                not isinstance(card_id, str)
                or not card_id
                or card_id in state_by_id
                or state_name not in valid_states
            ):
                return
            state_by_id[card_id] = state_name
        if set(state_by_id) != set(local_by_id):
            print("[NetworkManager] Ignoring incomplete decision resolution; awaiting full card state")
            return

        from card import CurrentState
        state_enum = {name: CurrentState[name] for name in ("DECK", "HAND", "FIELD", "USED", "EXILE")}
        affected_set = set(affected_card_ids)
        if any(card_id not in state_by_id for card_id in affected_set):
            return
        if any(state_by_id[card_id] != to_state for card_id in affected_set):
            return
        proposed_states = dict(state_by_id)
        if any(state_name not in valid_states for state_name in proposed_states.values()):
            return
        expected_deck_ids = {
            card_id for card_id, state_name in proposed_states.items()
            if state_name == "DECK"
        }
        if set(deck_order) != expected_deck_ids:
            print("[NetworkManager] Ignoring incomplete decision resolution; awaiting deck snapshot")
            return

        # Validate the complete proposed state before changing any local card.
        for card_id, state_name in proposed_states.items():
            local_by_id[card_id].current_state = state_enum[state_name]
            local_by_id[card_id].owner = local_player

        deck_cards = [local_by_id[card_id] for card_id in deck_order]
        non_deck_cards = [
            card for card in local_cards
            if str(getattr(card, "card_ingame_identifier", "")) not in set(deck_order)
        ]
        local_deck.cards = deck_cards + non_deck_cards
        self._applied_decision_resolution_ids.add(decision_id)

        refresh = getattr(self.screen, "refresh_screen_from_state", None)
        if callable(refresh):
            try:
                refresh()
            except Exception as exc:
                print(f"[NetworkManager] Decision-resolution refresh failed: {exc}")

    def _fallback_remote_decision(self, *, reason: str) -> None:
        pending = self._pending_decision
        if not pending:
            return
        # The authoritative client applies the same random fallback as the
        # rules-level timeout policy, then resumes its effect chain.
        eligible = list(pending.get("eligible_card_ids", []))
        selection_count = int(pending.get("selection_count", 1) or 0)
        if selection_count <= 0:
            selected_cards = []
        elif not eligible:
            # There is no valid card to choose. Leave the effect chain a
            # well-defined empty result rather than waiting forever.
            selected_cards = []
        else:
            import random
            selected_cards = random.sample(
                eligible, min(selection_count, len(eligible))
            )
        decision_id = pending.get("decision_id")
        # Tell the recipient to release its local decision barrier when the
        # authoritative side resolves by timeout/disconnect. The recipient's
        # late modal response is harmless and will be ignored by this client.
        self.send_decision_response({
            "decision_id": decision_id,
            "player_id": self.player_id,
            "selected_cards": [],
            "cancelled": True,
            "timed_out": True,
            "fallback_reason": reason,
        })
        self._resolve_remote_decision({
            "decision_id": decision_id,
            "player_id": pending.get("decision_player_id"),
            "selected_cards": selected_cards,
            "cancelled": not bool(selected_cards) and selection_count > 0,
            "timed_out": True,
            "fallback_reason": reason,
        })

    def _check_remote_decision_timeout(self) -> None:
        pending = self._pending_decision
        if not pending or time.time() < float(pending.get("deadline", 0)):
            return
        self._fallback_remote_decision(reason="timeout")

    def send_action_event(self, action_event: Dict[str, Any]) -> None:
        """Send a lightweight opponent-action notification over WebSocket."""
        if not self.is_active or not isinstance(action_event, dict):
            return
        if self._ws_client is not None and self._ws_client.is_connected():
            self._ws_client.send_action_event(action_event)

    def send_chat_emoji(self, emoji_id: str) -> None:
        """Send a chat emoji to the opponent via the relay.

        Tries instant delivery over WebSocket first. If the WS isn't
        connected, queues the emoji as a pending payload that will be
        piggybacked on the next state_push call. This ensures delivery
        even when the WS handshake hasn't completed yet.
        """
        if not self.is_active:
            return
        # Prefer WebSocket (game traffic) for instant delivery
        if self._ws_client is not None and self._ws_client.is_connected():
            self._ws_client.send_chat_emoji(emoji_id)
            # Clear any previously queued pending emoji — WS is now available
            self._pending_chat_emoji = None
            return
        # Fallback: queue for piggyback on next state_push
        self._pending_chat_emoji = emoji_id
        print(f"[NetworkManager] WS not available, queuing emoji {emoji_id} for next push")
        return

    # ---------------------------------------------------------------------
    # Message pump (called by CardGame.refresh_ui every frame)
    # ---------------------------------------------------------------------
    def poll_messages(self) -> None:
        if not self.is_active:
            return
        self._check_remote_decision_timeout()

        messages: List[Dict[str, Any]] = []

        # Drain WebSocket client first (game traffic), then HTTP (matchmaking)
        if self._ws_client is not None:
            try:
                messages.extend(self._ws_client.pop_messages())
            except Exception as exc:
                print(f"[NetworkManager] WS pop_messages failed: {exc}")
        if self.net_client is not None:
            try:
                messages.extend(self.net_client.pop_messages())
            except Exception as exc:
                print(f"[NetworkManager] HTTP pop_messages failed: {exc}")

        # Process mulligan_complete FIRST so the game is initialized
        # (deck setup, SOT effects, phase advance) before any state
        # snapshots arrive.  The background polling thread queues
        # mulligan_complete AFTER match messages in the same cycle,
        # which means a MAIN_ONE snapshot can be processed BEFORE
        # the engine is finalized, and then mulligan_complete resets
        # it back to TURN_START, leaving the client stuck.
        # See relay_client._poll_loop: _poll_match_messages runs
        # before _check_mulligan_status — same poll, wrong order.
        mulligan_msg = None
        other_msgs = []
        for msg in messages:
            if msg.get("type") == "mulligan_complete":
                mulligan_msg = msg
            else:
                other_msgs.append(msg)

        if mulligan_msg is not None:
            self._handle_message(mulligan_msg)
        for msg in other_msgs:
            self._handle_message(msg)

        # Tick the client-side turn clock AFTER message processing so a
        # just-applied snapshot (turn/phase handoff) arms the right window
        # before we check for expiry.
        self._update_turn_timer()

    # ---------------------------------------------------------------------
    # Turn clock (client-side enforcement)
    # ---------------------------------------------------------------------
    def _derive_timer_window(self, ctx):
        """Return (window_name, seconds) for the currently armed action
        window, or (None, 0) when the local player has no countdown.

        Mirrors the phase machine in ingame_context.goto_next_game_phase:
          - TURN:     my turn, TURN_START/DRAW/MAIN_ONE        (60s)
          - COUNTER:  not my turn, COUNTER_OP \u2014 I hold counter priority (30s)
          - MAIN_TWO: my turn, MAIN_TWO \u2014 only reachable when the
                      opponent made a counter play (main_2_check)   (30s)
        """
        phase_name = getattr(getattr(ctx, "CurrentGameState", None), "name", "") or ""
        turn_name = getattr(getattr(ctx, "WhosTurnIsIt", None), "name", "") or ""
        my_turn = turn_name == "PLAYER_TURN"
        if my_turn and phase_name in ("TURN_START", "DRAW", "MAIN_ONE"):
            return "TURN", self.TURN_WINDOW_SECONDS
        if not my_turn and phase_name == "COUNTER_OP":
            return "COUNTER", self.COUNTER_WINDOW_SECONDS
        if my_turn and phase_name == "MAIN_TWO":
            return "MAIN_TWO", self.MAIN_TWO_WINDOW_SECONDS
        return None, 0

    def _multiplayer_input_blocked(self):
        """True when the local player is locked behind a modal / timed-effect
        / resolution barrier. The clock pauses so a required choice or a
        pending opponent decision can't cause an unfair timeout."""
        screen = self.screen
        checker = getattr(screen, "_multiplayer_effects_pending", None)
        if callable(checker):
            try:
                return bool(checker())
            except Exception:
                pass
        ctx = getattr(screen, "game_context", None)
        if ctx is None:
            return False
        return bool(
            getattr(ctx, "effect_resolution_pending", False)
            or getattr(ctx, "_timed_effects_in_progress", False)
            or bool(getattr(getattr(ctx, "modals", None), "IsModalOpen", False))
        )

    def _update_turn_timer(self):
        """Tick the client-side turn clock (called every frame from
        poll_messages). Arms the correct window for the live engine state
        and fires a timeout when an armed window hits 0."""
        ctx = getattr(self.screen, "game_context", None)
        if ctx is None or not self.player_id or self._result_pending:
            return
        if (
            getattr(ctx, "victory_winner", None) is not None
            or getattr(ctx, "game_flow_stopped", False)
        ):
            self._window_name = None
            self._window_deadline = 0.0
            self._window_blocked_since = None
            return

        window, seconds = self._derive_timer_window(ctx)
        if window is None:
            self._window_name = None
            self._window_deadline = 0.0
            self._window_blocked_since = None
            return

        if window != self._window_name:
            # A new action window just opened \u2014 arm the countdown.
            self._window_name = window
            self._window_deadline = time.time() + seconds
            self._window_blocked_since = None
            return

        if self._multiplayer_input_blocked():
            # Paused behind a barrier \u2014 track how long so we can surface
            # it, but never fire a timeout while the player can't act.
            if self._window_blocked_since is None:
                self._window_blocked_since = time.time()
            return
        self._window_blocked_since = None

        if time.time() < self._window_deadline:
            return
        self._fire_window_timeout(window)

    def get_timer_remaining(self):
        """Seconds left in the active action window, or None when idle.

        Used by the phase indicator so the countdown renders during the
        player's counter window too (not just on their own turn).
        """
        if self._window_name is None or self._window_deadline <= 0:
            return None
        return max(0, self._window_deadline - time.time())

    def _fire_window_timeout(self, window):
        """An armed window hit 0: count a timeout, wrap the window up exactly
        as if the player had pressed End Phase, and on the 3rd timeout
        auto-surrender."""
        pid = self.player_id
        self.timeout_counts[pid] = self.timeout_counts.get(pid, 0) + 1
        count = self.timeout_counts[pid]

        # Clear the armed window so a single expiry can't double-fire.
        self._window_name = None
        self._window_deadline = 0.0
        self._window_blocked_since = None

        # Gong — this player's window ran out of time (turn end, counter
        # auto-pass, or the final timeout that auto-surrenders).
        SfxManager.play("turn_timeout")

        self._show_notification(
            f"Time's up! Timeout {count}/{self.MAX_TIMEOUTS_BEFORE_FORFEIT}. "
            f"Auto-surrender at {self.MAX_TIMEOUTS_BEFORE_FORFEIT} timeouts."
        )
        print(f"[NetworkManager] {window} window timed out "
              f"(timeout {count}/{self.MAX_TIMEOUTS_BEFORE_FORFEIT})")

        if count >= self.MAX_TIMEOUTS_BEFORE_FORFEIT:
            self._surrender_by_timeout()
            return

        screen = self.screen
        ctx = getattr(screen, "game_context", None)
        if ctx is None:
            return

        # TURN window expiry while SOT/auto-progress is still moving toward
        # MAIN_ONE: give the engine a short grace to land, then re-fire.
        phase_name = getattr(getattr(ctx, "CurrentGameState", None), "name", "") or ""
        if window == "TURN" and phase_name in ("TURN_START", "DRAW"):
            self._window_name = "TURN"
            self._window_deadline = time.time() + 5
            return

        send = getattr(screen, "_send_multiplayer_action", None)
        if not callable(send):
            return

        if window == "COUNTER":
            # I'm the inactive player with counter priority \u2014 auto-pass the
            # counter window exactly like pressing End Phase (counter_complete).
            setattr(screen, "_pending_counter_complete", True)
            send({"type": "end_phase"})
        else:
            # TURN (end MAIN_ONE \u2192 COUNTER_OP) or MAIN_TWO (\u2192 TURN_END + EOT).
            send({"type": "end_phase"})

    def _surrender_by_timeout(self):
        """3rd timeout: report the loss to the relay and show the loss screen."""
        print("[NetworkManager] Auto-surrender: timeout limit reached.")
        self._result_pending = True
        try:
            if self.net_client is not None and self.match_id:
                self.net_client.send_match_end(
                    match_id=self.match_id,
                    winner_id=self.opponent_player_id or "",
                    loser_id=self.player_id or "",
                    reason="timeout_limit_exceeded",
                )
        except Exception as exc:
            print(f"[NetworkManager] Timeout surrender match_end failed: {exc}")
        screen = self.screen
        begin = getattr(screen, "_begin_mp_result_wait", None)
        if callable(begin):
            begin(result_winner="OP")
        else:
            on_result = getattr(screen, "on_match_result", None)
            if callable(on_result):
                try:
                    on_result({
                        "you_win": False,
                        "elo_delta": 0,
                        "rank_info": None,
                        "reason": "timeout_limit_exceeded",
                    })
                except Exception as exc:
                    print(f"[NetworkManager] Timeout surrender screen failed: {exc}")

    # ---------------------------------------------------------------------
    # Internal: per-message dispatch
    # ---------------------------------------------------------------------
    def _handle_message(self, msg: Dict[str, Any]) -> None:
        msg_type = msg.get("type")
        payload = msg.get("payload", {}) or {}

        if msg_type == "queue_ack":
            self.status_text = "Searching for opponent..."
            return

        if msg_type == "ack":
            ack_msg_id = payload.get("msg_id")
            if ack_msg_id == self.outstanding_msg_id:
                self.outstanding_msg_id = None
            if ack_msg_id == self._pending_effect_completion_msg_id:
                game_ctx = getattr(self.screen, "game_context", None)
                if game_ctx is not None:
                    game_ctx.effect_resolution_pending = False
                self._pending_effect_completion_msg_id = None
            self.last_applied_msg_id = int(payload.get("server_last_msg_id", ack_msg_id or 0))
            return

        if msg_type == "error":
            code = payload.get("code", "")
            if code == "state_corruption":
                self._show_notification(
                    "Match ended: state desync. Returning to lobby."
                )
                return
            if code == "wrong_priority":
                return  # silently ignore; ack will arrive when it's our turn
            # For other errors, surface the message
            text = payload.get("message", "")
            if text:
                self._show_notification(text)
            return

        if msg_type == "match_found":
            self.match_id = payload.get("match_id") or self.match_id
            self.status_text = "Match found."
            # Stash for heartbeat fingerprint canonicalization
            ids = payload.get("player_ids_sorted")
            if isinstance(ids, list) and len(ids) == 2:
                self._match_player_ids_sorted = ids
            return

        if msg_type == "match_cancelled":
            self.status_text = "Match cancelled."
            reason = payload.get("reason", "unknown")
            print(f"[NetworkManager] Match cancelled: {reason}")
            # Notify screen to return to lobby
            screen = self.screen
            on_cancel = getattr(screen, "on_match_cancelled", None)
            if callable(on_cancel):
                try:
                    on_cancel(payload)
                except Exception as exc:
                    print(f"[NetworkManager] on_match_cancelled failed: {exc}")
            return

        if msg_type == "ws_peer_disconnected":
            # The opponent's WebSocket dropped. Per the MP rules that is an
            # auto-loss for them: report the win and wait for match_result.
            self.status_text = "Opponent disconnected."
            self._show_notification("Opponent disconnected — you win!")
            print("[NetworkManager] Opponent disconnected — awarding win.")
            self._result_pending = True
            try:
                if self.net_client is not None and self.match_id:
                    self.net_client.send_match_end(
                        match_id=self.match_id,
                        winner_id=self.player_id or "",
                        loser_id=self.opponent_player_id or "",
                        reason="opponent_disconnect",
                    )
            except Exception as exc:
                print(f"[NetworkManager] Opponent-disconnect match_end failed: {exc}")
            screen = self.screen
            begin = getattr(screen, "_begin_mp_result_wait", None)
            if callable(begin):
                begin(result_winner="USER")
            return

        if msg_type == "ws_disconnected":
            # A dropped connection mid-match is an auto-loss for the player
            # whose socket closed. The relay notifies the opponent, who
            # reports the match end; our socket is gone, so show the loss
            # locally instead of waiting for a match_result that cannot
            # arrive over the (now closed) WebSocket.
            self.status_text = "Connection lost."
            print("[NetworkManager] WebSocket disconnected — auto-loss")
            self._result_pending = True
            # A pending opponent decision cannot be delivered — resolve it
            # through the random fallback so nothing deadlocks.
            self._fallback_remote_decision(reason="disconnect")
            if self._ws_client is not None:
                try:
                    self._ws_client.stop()
                except Exception:
                    pass
                self._ws_client = None
            # Keep match_id set so _is_multiplayer_mode() stays true and the
            # result screen (not the SP menu-return path) is used.
            screen = self.screen
            on_result = getattr(screen, "on_match_result", None)
            if callable(on_result):
                try:
                    on_result({
                        "you_win": False,
                        "elo_delta": 0,
                        "rank_info": None,
                        "reason": "disconnect",
                    })
                except Exception as exc:
                    print(f"[NetworkManager] Disconnect loss screen failed: {exc}")
            return

        if msg_type == "decision_request":
            self._handle_remote_decision_request(payload or msg)
            return

        if msg_type == "decision_resolution":
            self._apply_decision_resolution(payload or msg)
            return

        if msg_type == "decision_response":
            decision_response = payload or msg
            decision_id = str(decision_response.get("decision_id", ""))
            incoming = self._incoming_decisions.get(decision_id)
            incoming_sender = decision_response.get("player_id")
            if (
                incoming is not None
                and incoming_sender == incoming.get("requesting_player_id")
            ):
                # The authoritative caster timed out/disconnected and is
                # releasing the recipient's modal barrier. Do not treat this
                # as a gameplay selection on the recipient.
                self._incoming_decisions.pop(decision_id, None)
                modals = getattr(self.screen, "modals", None)
                dismiss = getattr(modals, "dismiss_decision_modal", None)
                if callable(dismiss):
                    dismiss(decision_id)
                ctx = getattr(self.screen, "game_context", None)
                if ctx is not None:
                    ctx.effect_resolution_pending = False
                return
            self._resolve_remote_decision(decision_response)
            return

        if msg_type == "action_event":
            action_event = payload.get("action_event") or msg.get("action_event")
            if isinstance(action_event, dict):
                on_event = getattr(self.screen, "on_remote_action_event", None)
                if callable(on_event):
                    try:
                        on_event(action_event)
                    except Exception as exc:
                        print(f"[NetworkManager] on_remote_action_event failed: {exc}")
            return

        if msg_type == "chat_emoji":
            """Opponent sent a chat emoji — display floating bubble."""
            # WebSocket messages have emoji_id at top-level; HTTP via payload wrapper
            emoji_id = payload.get("emoji_id") or msg.get("emoji_id", "")
            if emoji_id:
                self._display_chat_emoji(emoji_id, is_opponent=True)
            return

        if msg_type == "snapshot":
            self.status_text = "Connected."
            self._apply_snapshot_message(payload)
            return

        if msg_type == "counter_complete":
            # COUNTER_OP resolution from the inactive player — advance locally
            # WITHOUT applying the snapshot's player data (which is from the
            # opponent's POV and would overwrite our engine with stale state).
            # No follow-up push — both engines sync through normal game-action
            # snapshots from the next player action.
            self.status_text = "Connected."
            screen = self.screen
            game_ctx = getattr(screen, "game_context", None)
            if game_ctx is not None and game_ctx.WhosTurnIsIt.name == "PLAYER_TURN":
                game_ctx.goto_next_game_phase(caller="network")
            return

        if msg_type == "match_result":
            self.status_text = "Match ended."
            self._result_pending = True
            # Forward to the cardgame screen
            screen = self.screen
            on_result = getattr(screen, "on_match_result", None)
            if callable(on_result):
                try:
                    on_result(payload)
                except Exception as exc:
                    print(f"[NetworkManager] on_match_result failed: {exc}")
            return

        if msg_type == "mulligan_sync":
            self._handle_mulligan_sync(payload)
            return

        if msg_type == "mulligan_complete":
            # Both players resolved mulligans — advance to TURN_START.
            self.status_text = "Connected."
            screen = self.screen
            game_ctx = getattr(screen, "game_context", None)
            if game_ctx is not None:
                # If the player chose "Mulligan" (keep_hand=False), re-draw
                # their hand BEFORE finalizing the game.  The hand data
                # currently held is the original 7-card hand, and the server
                # has confirmed the mulligan decision.
                keep_hand = payload.get("keep_hand", True)
                if not keep_hand:
                    from card import CurrentState
                    try:
                        player = game_ctx.current_player
                        hand = player.deck.get_cards_in_state(CurrentState.HAND)
                        for card in hand:
                            card.current_state = CurrentState.DECK
                        player.deck.shuffle()
                        # First mulligan: no penalty (hand_size stays at 7)
                        hand_size = min(7, len(player.deck.cards))
                        for _ in range(hand_size):
                            game_ctx.draw_card_for_player(player)
                        print(f"[NetworkManager] Mulligan: re-drew {hand_size} cards")
                    except Exception as exc:
                        print(f"[NetworkManager] Mulligan re-draw failed: {exc}")

                # ── Seat 2 WhosTurn inversion (local-POV correction) ──
                # Must run BEFORE _finalize_game_start() so the active-
                # player check inside it sees the corrected WhosTurn.
                if self.seat == 2:
                    from WhosTurn import WhosTurn
                    current = game_ctx.WhosTurnIsIt
                    game_ctx.WhosTurnIsIt = (
                        WhosTurn.OP_TURN if current == WhosTurn.PLAYER_TURN
                        else WhosTurn.PLAYER_TURN
                    )

                game_ctx._finalize_game_start()

                # Only the active player pushes the initial state.
                # IMPORTANT: push AFTER auto-progress completes, NOT immediately.
                # `_finalize_game_start()` schedules async SOT effects and a
                # 100ms Clock delay before auto-progress (TURN_START → MAIN_ONE).
                # If we push at TURN_START, the opponent applies it and stays
                # stuck at TURN_START forever because we never push MAIN_ONE.
                if game_ctx.WhosTurnIsIt.name == "PLAYER_TURN":
                    from kivy.clock import Clock
                    def _push_after_auto_progress():
                        if game_ctx._timed_effects_in_progress or game_ctx.modals.IsModalOpen:
                            Clock.schedule_once(lambda dt: _push_after_auto_progress(), 0.1)
                            return
                        if game_ctx.CurrentGameState.name == "TURN_START":
                            # Auto-progress hasn’t fired yet — wait more
                            Clock.schedule_once(lambda dt: _push_after_auto_progress(), 0.1)
                            return
                        snapshot = game_ctx.to_snapshot()
                        self.push_state(snapshot, opponent_action=None)
                    Clock.schedule_once(lambda dt: _push_after_auto_progress(), 0.1)

                # Refresh the UI for the new game state.
                refresh = getattr(screen, "refresh_screen_from_state", None)
                if callable(refresh):
                    try:
                        refresh()
                    except Exception:
                        pass
            return

        # Unknown message types are ignored intentionally.

    # ---------------------------------------------------------------------
    # Snapshot apply (was CardGame._apply_network_snapshot)
    # ---------------------------------------------------------------------
    def _apply_snapshot_message(self, payload: Dict[str, Any]) -> None:
        screen = self.screen
        game_ctx = getattr(screen, "game_context", None)
        if game_ctx is None:
            return

        self._ensure_card_db_injected()

        snapshot = payload.get("snapshot", {}) or {}

        # Defensive copy so we never mutate the inbound dict the WebSocket
        # client may still be holding.
        if isinstance(snapshot, dict):
            snapshot = dict(snapshot)
            players = snapshot.get("players", {})
            if isinstance(players, dict):
                snapshot["players"] = dict(players)
        else:
            snapshot = {}

        # Extract pending chat emoji from snapshot (piggyback delivery)
        chat_emoji = snapshot.pop("_pending_chat_emoji", None)
        if chat_emoji:
            self._display_chat_emoji(chat_emoji, is_opponent=True)

        # Every snapshot arrives in the sender's local POV (USER = sender,
        # OP = receiver).  Swap so USER = local player, OP = opponent.
        players = snapshot.get("players", {})
        if (
            isinstance(players, dict)
            and "USER" in players
            and "OP" in players
        ):
            players["USER"], players["OP"] = players["OP"], players["USER"]

        # Effect descriptions are sender-POV just like the player payload.
        # Swap only the display owner label; these records are never executed.
        effect_queue = snapshot.get("effect_queue")
        if isinstance(effect_queue, list):
            for effect in effect_queue:
                if not isinstance(effect, dict):
                    continue
                owner = effect.get("owner")
                if owner == "USER":
                    effect["owner"] = "OP"
                elif owner == "OP":
                    effect["owner"] = "USER"

        # Rewrite turn_owner so local WhosTurn is consistent with my POV.
        # turn_owner_id = sender's ID when it was their turn, opponent's ID otherwise.
        turn_owner_id = snapshot.get("turn_owner_id")
        my_id = self.player_id
        if turn_owner_id and my_id:
            snapshot["turn_owner"] = (
                "PLAYER_TURN" if turn_owner_id == my_id else "OP_TURN"
            )

        # Swap victory_winner too — the sender's engine names the winner
        # "USER" or "OP" relative to their POV, so we convert to ours.
        v_winner = snapshot.get("victory_winner")
        if v_winner == "USER":
            snapshot["victory_winner"] = "OP"
        elif v_winner == "OP":
            snapshot["victory_winner"] = "USER"

        # Don't apply snapshots before the game has started.
        # The mulligan_complete message must be processed first to
        # initialize the engine (see poll_messages ordering fix).
        if getattr(game_ctx.CurrentGameState, 'name', '') == 'PRE_GAME':
            print("[NetworkManager] Ignoring snapshot — game not yet started (PRE_GAME)")
            return

        try:
            state_version = int(
                payload.get("state_version", self.expected_state_version)
            )
            old_turn = game_ctx.CurrentTurn

            remote_effects_pending = bool(snapshot.get("effect_resolution_pending", False))

            # Check for counter_complete BEFORE applying the snapshot.
            # When the inactive player ends COUNTER_OP, they push a snapshot
            # from their POV.  If we apply it, the USER/OP perspective swap
            # overwrites our local engine (deck, hand, field) with the
            # opponent's stale view of our data.  The local engine already
            # has the correct state at COUNTER_OP — we just need the signal
            # to advance the phase on our own engine.
            counter_complete = snapshot.get("counter_complete", False)
            if counter_complete:
                # The sender is the counter-op player, so this snapshot is
                # authoritative for THEIR own zone data. Hydrate only the
                # sender's slot (the OP slot after the perspective swap) so
                # the active engine learns the counter-op play (card to the
                # used pile, draws, deck reorders, spent mana) before it
                # resolves TURN_END/EOT. apply_local=False skips the
                # receiver's own USER slot, preserving the original intent:
                # our deck is never overwritten by the sender's view of us.
                if game_ctx.WhosTurnIsIt.name == "PLAYER_TURN":
                    game_ctx.apply_snapshot(snapshot, apply_local=False)
                # A transitional counter snapshot is only a barrier notice.
                # Do not advance into TURN_END/EOT until the sender publishes
                # the completion snapshot with the flag cleared.
                if remote_effects_pending:
                    game_ctx.effect_resolution_pending = True
                    if "effect_queue" in snapshot:
                        game_ctx.apply_display_effect_snapshot(snapshot.get("effect_queue"))
                    # The inactive sender only announced COUNTER_OP end.
                    # The active receiver alone resolves TURN_END/EOT/TUCK.
                    if game_ctx.WhosTurnIsIt.name == "PLAYER_TURN":
                        game_ctx.goto_next_game_phase(caller="network")
                        # The marker is not the completion message. Once the
                        # active client finishes EOT and any resulting turn
                        # transition, publish one stable snapshot so the
                        # inactive client can proceed. _schedule_deferred_push
                        # waits for all modal/timed work before sending it.
                        deferred = getattr(
                            self.screen, "_schedule_deferred_push", None
                        )
                        if callable(deferred):
                            from kivy.clock import Clock
                            Clock.schedule_once(lambda dt: deferred(), 0.1)
                elif game_ctx.WhosTurnIsIt.name == "PLAYER_TURN":
                    # The counter-complete snapshot bypasses full state
                    # hydration to protect the local deck. Explicitly clear
                    # the receiver-side barrier on the sender's stable
                    # completion snapshot before advancing.
                    game_ctx.effect_resolution_pending = False
                    if "effect_queue" in snapshot:
                        game_ctx.apply_display_effect_snapshot(snapshot.get("effect_queue"))
                    game_ctx.goto_next_game_phase(caller="network")
                    # After EOT completes (which may include async modals),
                    # push the post-EOT state so the opponent can advance.
                    # Without this push the opponent never sees EOT results
                    # and their next play snapshot overwrites our state.
                    from kivy.clock import Clock
                    def _push_post_eot():
                        if (game_ctx.modals.IsModalOpen
                                or game_ctx._timed_effects_in_progress):
                            Clock.schedule_once(lambda dt: _push_post_eot(), 0.1)
                            return
                        deferred = getattr(
                            self.screen, "_schedule_deferred_push", None
                        )
                        if callable(deferred):
                            Clock.schedule_once(lambda dt: deferred(), 0.1)
                    Clock.schedule_once(lambda dt: _push_post_eot(), 0.1)
                else:
                    # Preserve the stable queue even though the player payload
                    # is intentionally not applied in this special branch.
                    game_ctx.effect_resolution_pending = False
                    if "effect_queue" in snapshot:
                        game_ctx.apply_display_effect_snapshot(snapshot.get("effect_queue"))

                # Don't apply the snapshot — the active player processes
                # TURN_END locally on their own engine.
            else:
                # Only apply USER data when it's the OPPONENT's turn.
                # When the opponent is the active player, their snapshot
                # is authoritative (e.g. Suppressed Insights modified our
                # deck).  When it's OUR turn, any incoming snapshot is stale
                # from the opponent's previous turn and would overwrite
                # freshly-refilled mana if we let it touch USER data.
                new_turn = int(snapshot.get("turn_number", 0))
                # The engine's WhosTurnIsIt is still the OLD turn here — the
                # snapshot's turn owner is only applied below. At turn
                # boundaries that made apply_local wrong: when the opponent
                # ends their turn and pushes the "your turn" snapshot, the
                # engine still said OP_TURN, so the full snapshot (including
                # the sender's stale view of OUR deck) was applied and
                # reverted our local counter-op plays (card back in hand,
                # draws/reorders undone). Judge by the snapshot's turn owner
                # instead — prefer the absolute turn_owner_id, and fall back
                # to the engine state when it's absent (mirrors the rewrite
                # above).
                turn_owner_id = snapshot.get("turn_owner_id")
                if turn_owner_id and my_id:
                    my_turn = turn_owner_id == my_id
                else:
                    my_turn = game_ctx.WhosTurnIsIt.name == "PLAYER_TURN"
                apply_local = not my_turn
                # On turn 1, the inactive player's hand was set up locally
                # (including mulligan decisions). The active player's engine
                # doesn't know if the opponent mulliganed — its snapshot has
                # the stale pre-mulligan hand. Don't overwrite with it.
                if new_turn == 1 and apply_local:
                    apply_local = False
                game_ctx.apply_snapshot(snapshot, apply_local=apply_local)
                # apply_snapshot() hydrates the display-only queue and barrier.
                # Never run or reconstruct the received effect objects locally.

                # When the turn number changes (counter_complete triggered a
                # turn transition on the active player), sync the local player's
                # mana capacity + pool from USER data.  apply_local=False skips
                # USER so the deck is never overwritten, but we must still learn
                # the refreshed mana that process_sot_effects produced on the
                # active player's engine.
                if new_turn != old_turn and new_turn > 0:
                    # Track turn_started_at ONLY on turn transitions
                    ts = payload.get("turn_started_at")
                    if ts is not None:
                        self.turn_started_at = float(ts)

                    players_for_sync = snapshot.get("players", {})
                    if "USER" in players_for_sync:
                        try:
                            user_data = players_for_sync["USER"]
                            lp = game_ctx.current_player
                            lp.mana = dict(user_data.get("mana") or lp.mana)
                            lp.mana_pool = dict(user_data.get("mana_pool") or lp.mana_pool)
                        except Exception as sync_exc:
                            print(f"[NetworkManager] Turn-transition mana sync failed: {sync_exc}")

                    # When the turn switches and it's now MY turn, run the
                    # full start-of-turn locally.  The sender's engine stops
                    # at TURN_START in multiplayer mode, so SOT effects
                    # (mana refill, played_item reset, illuminate draws, etc.)
                    # have NOT been processed yet.  We process them here on
                    # our own engine, then auto-advance to MAIN_ONE.
                    if game_ctx.WhosTurnIsIt.name == "PLAYER_TURN" and not remote_effects_pending:
                        game_ctx.process_sot_effects()

                        def _advance_after_sot():
                            from kivy.clock import Clock as _Clock
                            if (game_ctx.modals.IsModalOpen
                                    or game_ctx._timed_effects_in_progress):
                                _Clock.schedule_once(lambda dt: _advance_after_sot(), 0.1)
                                return
                            game_ctx.goto_next_game_phase(caller="network")
                            deferred = getattr(
                                self.screen, "_schedule_deferred_push", None
                            )
                            if callable(deferred):
                                _Clock.schedule_once(lambda dt: deferred(), 0.1)

                        _advance_after_sot()

                # Handle post-counter_complete EOT sync: when the opponent
                # pushes back after finishing EOT, both engines are at
                # TURN_START with the turn already incremented.  The
                # new_turn != old_turn path didn't fire (turn numbers
                # match), but we are the new active player and need SOT
                # + auto-advance to MAIN_ONE.
                if (game_ctx.CurrentGameState.name == "TURN_START"
                        and game_ctx.WhosTurnIsIt.name == "PLAYER_TURN"
                        and not remote_effects_pending
                        and not game_ctx._timed_effects_in_progress
                        and not game_ctx.modals.IsModalOpen
                        and new_turn == old_turn):
                    game_ctx.process_sot_effects()
                    def _mp_advance_after_sot():
                        from kivy.clock import Clock
                        if (game_ctx.modals.IsModalOpen
                                or game_ctx._timed_effects_in_progress):
                            Clock.schedule_once(lambda dt: _mp_advance_after_sot(), 0.1)
                            return
                        game_ctx.goto_next_game_phase(caller="network")
                        deferred = getattr(
                            self.screen, "_schedule_deferred_push", None
                        )
                        if callable(deferred):
                            Clock.schedule_once(lambda dt: deferred(), 0.1)
                    _mp_advance_after_sot()
        except Exception as exc:  # noqa: BLE001
            print(f"[NetworkManager] apply_snapshot failed: {exc}")
            return
        self.expected_state_version = state_version
        # A stable non-counter snapshot completes the inactive client's
        # counter handoff. Clear the sender-side marker so a later action does
        # not accidentally carry counter_complete again.
        if not counter_complete:
            setattr(self.screen, "_pending_counter_complete", False)

        # turn_timer rides inside the snapshot dict (the WS/HTTP envelope has
        # no dedicated field). Fall back to the envelope level for legacy
        # payloads. Timeout counts merge with max() so an out-of-order
        # snapshot can never roll a count backwards.
        timer = payload.get("turn_timer") or {}
        if not timer and isinstance(snapshot, dict):
            timer = snapshot.get("turn_timer") or {}
        if timer:
            self.turn_timer_remaining = int(
                timer.get("remaining_seconds", self.turn_timer_remaining)
            )
            for pid, count in (timer.get("timeout_counts") or {}).items():
                try:
                    self.timeout_counts[pid] = max(
                        self.timeout_counts.get(pid, 0), int(count)
                    )
                except (TypeError, ValueError):
                    continue

        # Best-effort repaint hook (some screens expose one; CardGame may not).
        refresh_fn = getattr(screen, "refresh_screen_from_state", None)
        if callable(refresh_fn):
            try:
                refresh_fn()
            except Exception:
                pass

        # Forward the opponent_action (if any) so the screen can show the
        # "Opponent Played/Activated X" overlay. Call this AFTER the
        # snapshot is applied so the card lookup by card_ingame_identifier
        # can find the card in the updated local state.
        # In relay model, the acting client embeds this in the state_push
        # envelope as "opponent_action" (not the old server-generated "action_event").
        opponent_action = payload.get("opponent_action") or payload.get("action_event")
        if opponent_action is not None:
            on_event = getattr(screen, "on_remote_action_event", None)
            if callable(on_event):
                try:
                    on_event(opponent_action)
                except Exception as exc:  # noqa: BLE001
                    print(f"[NetworkManager] on_remote_action_event failed: {exc}")

        # Record the msg_id from this snapshot for heartbeat tracking
        msg_id = payload.get("msg_id")
        if isinstance(msg_id, (int, float)):
            self.last_applied_msg_id = max(self.last_applied_msg_id, int(msg_id))

    def _dispatch_opponent_banner(self, text: str, *, source: str = "queued") -> None:
        """Show a text-only opponent-action banner on the screen.

        Used for server-queued banners (e.g. ``OP Weaves X``) and any other
        future text-only opponent announcements. Falls through silently if
        the screen lacks the overlay method.
        """
        if not text:
            return
        show = getattr(self.screen, "show_opponent_action_overlay", None)
        if callable(show):
            try:
                show(text)
            except Exception as exc:  # noqa: BLE001
                print(f"[NetworkManager] opponent banner ({source}) failed: {exc}")

    # ---------------------------------------------------------------------
    # Modal / prompt / mulligan plumbing
    # ---------------------------------------------------------------------

    def drain_pending(self) -> None:
        """Process handoff payloads carried in start_session() once the
        Kivy screen has finished its on_enter() lifecycle.

        multiplayer_screen.py populates pending_snapshot and
        pending_mulligan_hand BEFORE the ScreenManager transition to
        cardgame. Calling this from CardGame.on_enter() (rather than
        inside start_session) ensures the ModalView attaches to a fully
        laid-out cardgame screen instead of stacking over the matchmaking
        screen during transition.

        Each payload is cleared after consumption so a reconnect/replay
        cannot fire twice.
        """
        if not self.is_active:
            return

        if self.pending_snapshot is not None:
            self.status_text = "Connected."
            try:
                self._apply_snapshot_message(self.pending_snapshot)
            except Exception as exc:
                print(f"[NetworkManager] drain_pending snapshot failed: {exc}")
            finally:
                self.pending_snapshot = None

        if self.pending_mulligan_hand is not None:
            self._ensure_card_db_injected()
            try:
                self._show_mulligan_modal(
                    self.pending_mulligan_hand, self.pending_mulligan_count,
                )
            except Exception as exc:
                print(f"[NetworkManager] drain_pending mulligan failed: {exc}")
            finally:
                self.pending_mulligan_hand = None
                self.pending_mulligan_count = 0

    def _handle_mulligan_sync(self, payload: Dict[str, Any]) -> None:
        """Track opponent mulligan count for RNG alignment.

        When a local mulligan (keep_hand=False) is confirmed by the server,
        re-draw the hand locally and re-show the mulligan modal.
        """
        mulligan_count_a = int(payload.get("mulligan_count_a", 0))
        mulligan_count_b = int(payload.get("mulligan_count_b", 0))
        player_id = payload.get("player_id", "")
        keep_hand = bool(payload.get("keep_hand", True))

        # If this is a mulligan decision from the opponent, show a brief note
        if player_id and player_id != self.player_id:
            action = "kept their hand" if keep_hand else "mulliganed"
            print(f"[NetworkManager] Opponent {action} (mulligans: A={mulligan_count_a}, B={mulligan_count_b})")
            return

        # This is OUR mulligan response.
        if keep_hand:
            return

        # The optimistic path in _show_mulligan_modal already re-drew and
        # re-showed the modal the moment the player clicked Mulligan.  This
        # echo is only a fallback confirmation: re-show only if the player is
        # still in the mulligan flow locally (last decision was Mulligan) and
        # no mulligan modal is currently open (i.e. the optimistic re-show
        # failed or was never triggered).
        modals = getattr(self.screen, "modals", None)
        if getattr(modals, "IsModalOpen", False):
            return
        if getattr(self, "_last_mulligan_decision", None) != "mulligan":
            return

        # Determine the server-confirmed count to know whether we're
        # player_a or player_b (mirrors _resolve_user_mulligan logic).
        player_ids = getattr(self, '_match_player_ids_sorted', None)
        if player_ids and len(player_ids) == 2 and self.player_id == player_ids[1]:
            my_mulligan_count = mulligan_count_b
        else:
            my_mulligan_count = mulligan_count_a
        self._redraw_and_reshow_mulligan(my_mulligan_count)

    def _redraw_and_reshow_mulligan(self, my_mulligan_count: int) -> None:
        """Return the current hand, re-draw with the mulligan penalty, and
        re-show the mulligan modal.

        Shared by the optimistic local re-show (on Mulligan click) and the
        server-echo fallback in _handle_mulligan_sync.
        """
        screen = self.screen
        game_ctx = getattr(screen, "game_context", None)
        if game_ctx is None:
            return

        # Resolve the mulligan on the engine (return hand, shuffle, redraw).
        from card import CurrentState

        player = game_ctx.current_player
        hand = player.deck.get_cards_in_state(CurrentState.HAND)
        for card in hand:
            card.current_state = CurrentState.DECK
        player.deck.shuffle()

        # Determine new hand size with mulligan penalty
        # (mirrors _resolve_user_mulligan logic).
        initial_size = 7
        hand_size = max(0, initial_size - max(0, my_mulligan_count - 1))

        for _ in range(min(hand_size, len(player.deck.cards))):
            game_ctx.draw_card_for_player(player)

        # Show the mulligan modal again with the new hand.
        hand = player.deck.get_cards_in_state(CurrentState.HAND)
        hand_data = [game_ctx._serialize_card(c) for c in hand]
        self._show_mulligan_modal(hand_data, my_mulligan_count)

    def schedule_heartbeat(self, interval: float = 30.0) -> None:
        """Start periodic heartbeat for state corruption detection."""
        if not self.is_active:
            return
        from kivy.clock import Clock
        self._heartbeat_event = Clock.schedule_interval(
            self._send_heartbeat, interval
        )

    def _cancel_heartbeat(self) -> None:
        """Stop the heartbeat interval."""
        event = getattr(self, '_heartbeat_event', None)
        if event is not None:
            event.cancel()
            self._heartbeat_event = None

    def _send_heartbeat(self, dt) -> None:
        """Send a heartbeat fingerprint to the server."""
        if not self.is_active or self.net_client is None:
            return
        game_ctx = getattr(self.screen, 'game_context', None)
        if game_ctx is None:
            return
        # Use player IDs from match_found for canonical engine-POV fingerprint.
        # If we don't have them yet, fall back to empty (fingerprint-less heartbeat).
        player_ids = getattr(self, '_match_player_ids_sorted', None)
        if player_ids and len(player_ids) == 2:
            fingerprint = game_ctx.compute_fingerprint(
                player_a_id=player_ids[0], player_b_id=player_ids[1]
            )
        else:
            fingerprint = game_ctx.compute_fingerprint(
                player_a_id=self.player_id or '', player_b_id=''
            )
        self.net_client.send_heartbeat(
            self.match_id,
            last_applied_msg_id=self.last_applied_msg_id,
            fingerprint=fingerprint,
        )

    def _show_mulligan_modal(self, hand_data: List[Dict[str, Any]], mulligan_count: int) -> None:
        screen = self.screen
        modals = getattr(screen, "modals", None)
        if modals is None:
            print("[NetworkManager] No screen.modals \u2014 cannot show mulligan")
            return

        # Empty hand on the server means "hand-size 0, force keep". Acknowledge
        # immediately so the match can finalize.
        if not hand_data:
            if self.is_active:
                try:
                    self.net_client.send_mulligan_response(
                        self.match_id,
                        keep_hand=True,                    )
                except Exception as exc:  # noqa: BLE001
                    print(f"[NetworkManager] send_mulligan_response failed: {exc}")
            return

        cards = _build_cards_from_card_data(screen, hand_data, self.player_id)

        def _on_decision(choice):
            if not self.is_active:
                return
            keep_hand = (str(choice).strip().lower() in ("keep", "keep_hand", "yes", "true"))
            self._last_mulligan_decision = "keep" if keep_hand else "mulligan"
            try:
                self.net_client.send_mulligan_response(self.match_id, keep_hand=keep_hand)
            except Exception as exc:  # noqa: BLE001
                print(f"[NetworkManager] send_mulligan_response failed: {exc}")
            if not keep_hand:
                # The mulliganed player's next modal must NOT depend on the
                # server echo round-trip: a lost mulligan_sync echo left the
                # player stuck in PRE_GAME forever (mulligan_complete only
                # fires once BOTH players eventually keep). Re-draw locally
                # and re-show immediately with the locally-known count.
                self._redraw_and_reshow_mulligan(mulligan_count + 1)

        try:
            # Green = Keep, Red = Mulligan. option_colors is the hook
            # Modal_Helper.show_card_list_with_question already supports.
            green = (0.22, 0.62, 0.30, 1.0)
            red = (0.74, 0.20, 0.20, 1.0)
            modals.show_card_list_with_question(
                message=f"Starting Hand (redraws used: {mulligan_count})",
                card_list=cards,
                options=["Keep", "Mulligan"],
                option_colors={"Keep": green, "Mulligan": red},
                callback=_on_decision,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[NetworkManager] show_card_list_with_question failed: {exc}")

    def _display_chat_emoji(self, emoji_id: str, is_opponent: bool = True) -> None:
        """Display a received chat emoji bubble on the game screen.

        Shared by both WS instant delivery and state-push piggyback paths.
        """
        from unlockables_data import EMOJIS
        emoji_def = next((e for e in EMOJIS if e["id"] == emoji_id), None)
        emoji_name = emoji_def["name"] if emoji_def else emoji_id
        screen = self.screen
        show_bubble = getattr(screen, "_show_chat_bubble", None)
        if not callable(show_bubble):
            return
        try:
            _emoji_idx = next((idx for idx, e in enumerate(EMOJIS) if e['id'] == emoji_id), 0)
            _img_path = game_assets.card_art_path('emojis/emoji_{}.png'.format(_emoji_idx + 1))
            if not os.path.exists(_img_path):
                _img_path = game_assets.resolve_media_path(_img_path)
            if not os.path.exists(_img_path):
                _img_path = ""
            show_bubble(emoji_name, emoji_img=_img_path, is_opponent=is_opponent)
        except Exception as exc:
            print(f"[NetworkManager] chat_emoji display failed: {exc}")

    def _show_notification(self, text: str) -> None:
        modals = getattr(self.screen, "modals", None)
        if not text or modals is None:
            return
        show = getattr(modals, "show_text_popup_no_border", None)
        if callable(show):
            try:
                show(text)
            except Exception:
                pass

    # ---------------------------------------------------------------------
    # Internal: card DB plumbing
    # ---------------------------------------------------------------------
    def _ensure_card_db_injected(self) -> None:
        """Multiplayer clients never call setup_game_state() \u2014 they receive
        state via snapshots. We have to ensure ``screen.game_context`` has a
        pointer to the local card_db for picture/cost lookups during snapshot
        reconstruction.
        """
        screen = self.screen
        card_db = getattr(screen, "card_db_dictionary", None)
        game_ctx = getattr(screen, "game_context", None)
        if not card_db or game_ctx is None:
            return
        if not getattr(game_ctx, "card_db_dictionary", None):
            game_ctx.card_db_dictionary = card_db
        # Multi-set index for set-aware template resolution during snapshot
        # rebuild (so a SET2 card never inherits SET1 card data/effects).
        if not getattr(game_ctx, "card_db_by_set", None):
            try:
                from game.ui.asset_preloader import get_card_db_by_set
                game_ctx.card_db_by_set = get_card_db_by_set()
            except Exception:
                game_ctx.card_db_by_set = None
