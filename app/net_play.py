"""Online match session for the phone app.

One session owns the WebSocket game channel, sends state snapshots, and
applies the opponent's snapshots and effect decisions.  Menu matchmaking
still runs on the HTTP RelayClient; this module takes over once a match
starts.

The protocol matches the desktop relay client: both engines seed from the
server's rng_seed, the active table runs rules locally, and each client
pushes a snapshot when a phase or turn hands over.
"""

from __future__ import annotations

try:
    from debug_log import tprint
except ImportError:
    from engine.debug_log import tprint

import queue
import random
import time
import traceback
from typing import Any

def _ui_clock():
    """The app's real Kivy clock, never the engine's synchronous stand-in."""
    try:
        from app.match import view as match_view

        return match_view.Clock
    except Exception:
        from kivy.clock import Clock

        return Clock


class NetworkSession:
    """Live network state and protocol handling for one online match."""

    def __init__(
        self,
        *,
        screen,
        server_url: str,
        net_client,
        player_id: str,
        auth_token: str,
        match_id: str,
        seat: int,
        rng_seed: int = 0,
        opponent_deck_id: str = "001",
        opponent_deck_cards: list | None = None,
        opponent_player_id: str = "",
        opponent_icon_id: str = "",
        player_ids_sorted: list | None = None,
        match_type: str = "ranked",
        opponent_display_name: str = "",
    ) -> None:
        self.screen = screen
        self.server_url = (server_url or "").rstrip("/")
        self.net_client = net_client
        self.player_id = player_id
        self.auth_token = auth_token
        self.match_id = match_id
        self.seat = int(seat or 1)
        self.rng_seed = int(rng_seed or 0)
        self.opponent_deck_id = str(opponent_deck_id or "001")
        self.opponent_deck_cards = list(opponent_deck_cards or [])
        self.opponent_player_id = str(opponent_player_id or "")
        self.opponent_icon_id = str(opponent_icon_id or "")
        self.match_type = str(match_type or "ranked")
        self.opponent_display_name = str(opponent_display_name or "")
        if isinstance(player_ids_sorted, list) and len(player_ids_sorted) == 2:
            self._player_ids_sorted = [str(x) for x in player_ids_sorted]
        else:
            self._player_ids_sorted = sorted([self.player_id, self.opponent_player_id])

        self._match = None
        self._ws_client = None
        self._next_msg_id = 1
        self.expected_state_version = 0
        self.status_text = "Connecting…"
        self._pending_pushes: list[tuple[int, dict, dict | None]] = []
        self._result_pending = False
        self._pending_counter_complete = False

        # Mulligan HTTP fallback + held snapshots (see tick / poll_messages).
        self._mulligan_sent = False
        self._mulligan_poll_at = 0.0
        self._mulligan_poll_inflight = False
        self._extra: "queue.Queue[dict]" = queue.Queue()
        self._pending_snapshot = None
        self._pending_initial_push = False

        self._pending_decision: dict | None = None
        self._resolved_decision_ids: set[str] = set()
        self._incoming_decision_ids: set[str] = set()
        self._incoming_decision_senders: dict[str, str] = {}
        self._applied_decision_resolution_ids: set[str] = set()

        if self.server_url and self.match_id and self.player_id:
            try:
                try:
                    from engine.net.ws_relay_client import WsRelayClient
                except Exception:
                    from net.ws_relay_client import WsRelayClient

                self._ws_client = WsRelayClient()
                self._ws_client.connect(self.server_url, self.match_id, self.player_id)
            except Exception as exc:
                tprint(f"[net] WebSocket unavailable, falling back to HTTP: {exc}")
                self._ws_client = None

    # ── properties ─────────────────────────────────────────────────────────
    @property
    def is_active(self) -> bool:
        return self.net_client is not None and bool(self.match_id)

    @property
    def match(self):
        return self._match

    @match.setter
    def match(self, value) -> None:
        self._match = value

    @property
    def context(self):
        match = self._match
        return getattr(match, "context", None) if match is not None else None

    def _ui(self, fn, *args) -> None:
        """Run a screen callback on the Kivy UI clock."""
        def run(*_a):
            try:
                fn(*args)
            except Exception:
                traceback.print_exc()

        try:
            _ui_clock().schedule_once(run, 0)
        except Exception:
            pass

    # ── outbound ───────────────────────────────────────────────────────────
    def _make_snapshot_player_ids(self, snapshot: dict) -> None:
        ids = self._player_ids_sorted
        if not ids or len(ids) != 2:
            return
        snapshot["player_a_id"] = ids[0]
        snapshot["player_b_id"] = ids[1]
        turn_owner = snapshot.get("turn_owner", "PLAYER_TURN")
        my_id = self.player_id
        if my_id == ids[0]:
            opponent_id = ids[1]
        elif my_id == ids[1]:
            opponent_id = ids[0]
        else:
            opponent_id = self.opponent_player_id or (ids[1] if my_id == ids[0] else ids[0])
        snapshot["turn_owner_id"] = my_id if turn_owner == "PLAYER_TURN" else opponent_id

    def push_state(self, snapshot: dict, opponent_action: dict | None = None) -> bool:
        """Send one snapshot to the opponent. Returns True if queued or sent."""
        if not self.is_active:
            return False
        self._make_snapshot_player_ids(snapshot)
        msg_id = self._next_msg_id
        self._next_msg_id += 1
        ws = self._ws_client
        if ws is not None:
            if ws.is_connected():
                ws.send_state_push(
                    self.match_id, msg_id, snapshot,
                    opponent_action=opponent_action,
                    turn_started_at=time.time(),
                )
            else:
                # The socket is still handshaking; hold the snapshot and send
                # it as soon as the connection is live.
                self._pending_pushes.append((msg_id, snapshot, opponent_action))
            return True
        try:
            self.net_client.send_state_push(
                self.match_id, msg_id, snapshot,
                opponent_action=opponent_action,
                turn_started_at=time.time(),
            )
            return True
        except Exception as exc:
            tprint(f"[net] snapshot push failed: {exc}")
            return False

    def flush_pending(self) -> None:
        ws = self._ws_client
        if ws is None or not ws.is_connected() or not self._pending_pushes:
            return
        pending, self._pending_pushes = self._pending_pushes, []
        for msg_id, snapshot, opponent_action in pending:
            try:
                ws.send_state_push(
                    self.match_id, msg_id, snapshot,
                    opponent_action=opponent_action,
                    turn_started_at=time.time(),
                )
            except Exception as exc:
                tprint(f"[net] queued snapshot send failed: {exc}")

    def send_action_event(self, action_event: dict) -> bool:
        ws = self._ws_client
        if not self.is_active or ws is None or not ws.is_connected():
            return False
        try:
            ws.send_action_event(action_event)
            return True
        except Exception as exc:
            tprint(f"[net] action_event send failed: {exc}")
            return False

    def send_mulligan(self, keep_hand: bool) -> None:
        if self.net_client is None or not self.match_id:
            return
        self._mulligan_sent = True
        try:
            self.net_client.send_mulligan_response(self.match_id, bool(keep_hand))
        except Exception as exc:
            tprint(f"[net] mulligan response failed: {exc}")

    def send_match_end(self, winner_id: str, loser_id: str, reason: str = "standard_victory") -> None:
        if self.net_client is None or not self.match_id:
            return
        try:
            self.net_client.send_match_end(
                match_id=self.match_id,
                winner_id=winner_id,
                loser_id=loser_id,
                reason=reason,
            )
        except Exception as exc:
            tprint(f"[net] match_end failed: {exc}")

    # ── remote effect decisions ────────────────────────────────────────────
    def send_decision_request(self, request: dict) -> bool:
        ws = self._ws_client
        if not self.is_active or ws is None:
            return False
        ws.send_decision_request(request)
        return True

    def send_decision_response(self, response: dict) -> bool:
        ws = self._ws_client
        if not self.is_active or ws is None:
            return False
        ws.send_decision_response(response)
        return True

    def send_decision_resolution(self, resolution: dict) -> bool:
        ws = self._ws_client
        if not self.is_active or ws is None:
            return False
        ws.send_decision_resolution(resolution)
        return True

    def begin_remote_decision(self, request: dict, on_resolved) -> bool:
        if self._pending_decision is not None:
            tprint("[net] remote decision already pending")
            return False
        decision_id = str(request.get("decision_id", ""))
        if not decision_id:
            return False
        request = dict(request)
        decision_type = str(request.get("decision_type") or "select_cards").strip().lower()
        request["decision_type"] = decision_type
        if decision_type == "choice":
            options = request.get("options")
            if (
                not isinstance(options, list)
                or not options
                or any(not isinstance(opt, str) or not opt for opt in options)
            ):
                return False
            request["options"] = list(options)
            fallback = request.get("fallback_option")
            if fallback not in options:
                fallback = options[-1]
            request["fallback_option"] = fallback
            request["eligible_card_ids"] = []
        else:
            card_list = request.get("card_list", []) or []
            eligible = [
                str(entry.get("card_ingame_identifier", ""))
                for entry in card_list
                if isinstance(entry, dict) and entry.get("card_ingame_identifier")
            ]
            request["selection_count"] = min(
                max(0, int(request.get("selection_count", 0) or 0)), len(eligible)
            )
            request["eligible_card_ids"] = eligible
        request["on_resolved"] = on_resolved
        request["prior_effect_resolution_pending"] = bool(
            getattr(self.context, "effect_resolution_pending", False)
        )
        self._pending_decision = request
        ctx = self.context
        if ctx is not None:
            ctx.effect_resolution_pending = True
        if not self.send_decision_request(request):
            self._fallback_remote_decision(reason="unavailable")
        return True

    def _resolve_remote_decision(self, response: dict) -> None:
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
        decision_type = str(pending.get("decision_type") or "select_cards").strip().lower()
        if decision_type == "choice":
            options = list(pending.get("options", []) or [])
            choice = response.get("selected_option")
            if response.get("cancelled"):
                choice = pending.get("fallback_option")
                if choice not in options:
                    choice = options[-1] if options else None
            if choice not in options:
                return
            callback = pending.get("on_resolved")
            prior_barrier = bool(pending.get("prior_effect_resolution_pending", False))
            self._resolved_decision_ids.add(decision_id)
            self._pending_decision = None
            resolved = dict(response)
            resolved["selected_option"] = choice
            if callable(callback):
                callback(resolved)
            if self._pending_decision is None and not prior_barrier:
                ctx = self.context
                if ctx is not None:
                    ctx.effect_resolution_pending = False
            return
        allowed = set(pending.get("eligible_card_ids", []))
        selection_count = int(pending.get("selection_count", 1) or 0)
        selected = response.get("selected_cards", [])
        if not isinstance(selected, list):
            return
        if response.get("cancelled"):
            if selection_count <= 0 or not allowed:
                selected = []
                selection_count = 0
            else:
                selected = random.sample(tuple(allowed), min(selection_count, len(allowed)))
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
        if self._pending_decision is None and not prior_barrier:
            ctx = self.context
            if ctx is not None:
                ctx.effect_resolution_pending = False

    def _fallback_remote_decision(self, *, reason: str) -> None:
        pending = self._pending_decision
        if not pending:
            return
        decision_id = str(pending.get("decision_id", ""))
        callback = pending.get("on_resolved")
        prior_barrier = bool(pending.get("prior_effect_resolution_pending", False))
        decision_type = str(pending.get("decision_type") or "select_cards").strip().lower()
        choice = None
        if decision_type == "choice":
            options = list(pending.get("options", []) or [])
            choice = pending.get("fallback_option")
            if choice not in options:
                choice = options[-1] if options else None
            selected = []
        else:
            allowed = list(pending.get("eligible_card_ids", []) or [])
            selection_count = max(0, int(pending.get("selection_count", 0) or 0))
            if selection_count > 0 and allowed:
                selected = random.sample(allowed, min(selection_count, len(allowed)))
            else:
                selected = []
        # Release the recipient's barrier modal on timeout/unavailable/disconnect.
        self.send_decision_response({
            "decision_id": decision_id,
            "player_id": self.player_id,
            **({"selected_option": None} if decision_type == "choice" else {"selected_cards": []}),
            "cancelled": True,
            "timed_out": True,
            "fallback_reason": reason,
        })
        self._pending_decision = None
        self._resolved_decision_ids.add(decision_id)
        if callable(callback):
            try:
                payload = {
                    "decision_id": decision_id,
                    "player_id": pending.get("decision_player_id") or self.player_id,
                    "fallback_reason": reason,
                    "cancelled": decision_type == "choice",
                }
                if decision_type == "choice":
                    payload["selected_option"] = choice
                else:
                    payload["selected_cards"] = selected
                callback(payload)
            except Exception:
                traceback.print_exc()
        if self._pending_decision is None and not prior_barrier:
            ctx = self.context
            if ctx is not None:
                ctx.effect_resolution_pending = False

    def _build_cards_from_card_data(self, card_data_list: list) -> list:
        ctx = self.context
        card_db = getattr(ctx, "card_db_dictionary", None) or {}
        current_player = getattr(ctx, "current_player", None)
        opposing_player = getattr(ctx, "opposing_player", None)
        cards = []
        for cd in card_data_list or []:
            if not isinstance(cd, dict):
                continue
            try:
                number = int(cd.get("card_number", 0) or 0)
            except (TypeError, ValueError):
                number = 0
            template = card_db.get(number) if number else None
            if not template:
                tprint(f"[net] cannot build card from {cd.get('set_identifier', '')}:{number}")
                continue
            card = template.clone(quantity=1)
            card.set_identifier = cd.get("set_identifier", "") or "SET1"
            card.card_ingame_identifier = cd.get("card_ingame_identifier", "")
            owner = cd.get("owner_id") or cd.get("owner", "USER")
            if owner and owner == self.player_id and current_player is not None:
                card.owner = current_player
            elif opposing_player is not None:
                card.owner = opposing_player
            cards.append(card)
        return cards

    def _handle_remote_decision_request(self, payload: dict) -> None:
        sender_id = payload.get("player_id") or payload.get("requesting_player_id")
        if self.opponent_player_id and sender_id != self.opponent_player_id:
            tprint("[net] ignoring remote decision from an unknown player")
            return
        target_id = payload.get("decision_player_id")
        if target_id and target_id != self.player_id:
            return
        decision_type = str(payload.get("decision_type") or "select_cards").strip().lower()
        decision_id = str(payload.get("decision_id", ""))
        if not decision_id or decision_id in self._incoming_decision_ids:
            return
        self._incoming_decision_ids.add(decision_id)
        if isinstance(sender_id, str) and sender_id:
            self._incoming_decision_senders[decision_id] = sender_id
        ctx = self.context
        if ctx is not None:
            ctx.effect_resolution_pending = True
        if decision_type == "choice":
            raw_options = payload.get("options")
            options = (
                list(raw_options)
                if isinstance(raw_options, list)
                and raw_options
                and all(isinstance(opt, str) and opt for opt in raw_options)
                else []
            )
            answer = None
            if options:
                try:
                    answer = self.screen._ask("choice", {
                        "message": str(payload.get("question") or "Choose an option"),
                        "options": options,
                    })
                except Exception:
                    traceback.print_exc()
                    answer = None
            valid = answer in options
            self.send_decision_response({
                "decision_id": decision_id,
                "player_id": self.player_id,
                "selected_option": answer if valid else None,
                "cancelled": not valid,
            })
            if ctx is not None:
                ctx.effect_resolution_pending = False
            return
        cards = self._build_cards_from_card_data(payload.get("card_list", []) or [])
        count = int(payload.get("selection_count", 1) or 0)
        count = min(max(0, count), len(cards))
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
        answer = None
        try:
            answer = self.screen._ask("pick_cards", {
                "message": str(payload.get("question") or "Choose cards"),
                "num_cards": count,
                "cards": cards,
            })
        except Exception:
            traceback.print_exc()
            answer = None
        if answer is None:
            self.send_decision_response({
                "decision_id": decision_id,
                "player_id": self.player_id,
                "selected_cards": [],
                "cancelled": True,
            })
        else:
            selected_ids = [
                str(getattr(card, "card_ingame_identifier", "") or "")
                for card in (answer if isinstance(answer, (list, tuple)) else [answer])
            ]
            selected_ids = [cid for cid in selected_ids if cid]
            self.send_decision_response({
                "decision_id": decision_id,
                "player_id": self.player_id,
                "selected_cards": selected_ids,
            })
        if ctx is not None:
            ctx.effect_resolution_pending = False

    def _apply_decision_resolution(self, payload: dict) -> None:
        decision_id = str(payload.get("decision_id", ""))
        if not decision_id or decision_id in self._applied_decision_resolution_ids:
            return
        if decision_id not in self._incoming_decision_ids:
            return
        sender_id = payload.get("player_id")
        expected_sender = self._incoming_decision_senders.get(decision_id)
        if not expected_sender or sender_id != expected_sender:
            return
        if self.opponent_player_id and sender_id != self.opponent_player_id:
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
            or any(not isinstance(cid, str) or not cid for cid in affected_card_ids)
            or len(set(affected_card_ids)) != len(affected_card_ids)
            or not isinstance(card_states, list)
            or not isinstance(deck_order, list)
            or any(not isinstance(cid, str) or not cid for cid in deck_order)
            or len(set(deck_order)) != len(deck_order)
        ):
            return
        game_ctx = self.context
        local_player = getattr(game_ctx, "current_player", None)
        local_deck = getattr(local_player, "deck", None)
        local_cards = getattr(local_deck, "cards", None)
        if local_deck is None or not isinstance(local_cards, list):
            return
        local_by_id = {
            str(getattr(card, "card_ingame_identifier", "")): card
            for card in local_cards
            if getattr(card, "card_ingame_identifier", "")
        }
        if any(cid not in local_by_id for cid in affected_card_ids):
            tprint("[net] ignoring incomplete decision resolution; awaiting snapshot")
            return
        state_by_id = {}
        for entry in card_states:
            if not isinstance(entry, dict):
                return
            cid = entry.get("card_ingame_identifier")
            state_name = str(entry.get("state", "")).upper()
            if (
                not isinstance(cid, str) or not cid or cid in state_by_id
                or state_name not in valid_states
            ):
                return
            state_by_id[cid] = state_name
        if set(state_by_id) != set(local_by_id):
            tprint("[net] ignoring incomplete decision resolution; awaiting full card state")
            return
        from card import CurrentState

        state_enum = {name: CurrentState[name] for name in valid_states}
        affected_set = set(affected_card_ids)
        if any(cid not in state_by_id for cid in affected_set):
            return
        if any(state_by_id[cid] != to_state for cid in affected_set):
            return
        proposed_states = dict(state_by_id)
        expected_deck_ids = {
            cid for cid, state_name in proposed_states.items() if state_name == "DECK"
        }
        if set(deck_order) != expected_deck_ids:
            tprint("[net] ignoring incomplete decision resolution; awaiting deck snapshot")
            return
        for cid, state_name in proposed_states.items():
            local_by_id[cid].current_state = state_enum[state_name]
            local_by_id[cid].owner = local_player
        deck_cards = [local_by_id[cid] for cid in deck_order]
        deck_set = set(deck_order)
        non_deck_cards = [
            card for card in local_cards
            if str(getattr(card, "card_ingame_identifier", "")) not in deck_set
        ]
        local_deck.cards = deck_cards + non_deck_cards
        self._applied_decision_resolution_ids.add(decision_id)

    # ── inbound ────────────────────────────────────────────────────────────
    def poll_messages(self) -> list[dict]:
        """Drain WebSocket game traffic then HTTP messages, mulligan first."""
        messages: list[dict] = []
        if self._ws_client is not None:
            try:
                messages.extend(self._ws_client.pop_messages())
            except Exception as exc:
                tprint(f"[net] WS pop failed: {exc}")
        if self.net_client is not None:
            try:
                messages.extend(self.net_client.pop_messages())
            except Exception as exc:
                tprint(f"[net] HTTP pop failed: {exc}")
        while True:
            try:
                messages.append(self._extra.get_nowait())
            except queue.Empty:
                break
        mulligan = [m for m in messages if m.get("type") == "mulligan_complete"]
        rest = [m for m in messages if m.get("type") != "mulligan_complete"]
        return mulligan + rest

    def tick(self) -> None:
        self.flush_pending()
        ctx = self.context
        phase = getattr(getattr(ctx, "CurrentGameState", None), "name", "") if ctx else ""
        if phase == "PRE_GAME" and self.net_client is not None and self.match_id and self._mulligan_sent:
            # Fallback for a missed WebSocket mulligan_complete: ask the relay
            # over HTTP so a late socket cannot leave us in PRE_GAME forever.
            now = time.time()
            if not self._mulligan_poll_inflight and now - self._mulligan_poll_at >= 1.0:
                self._mulligan_poll_at = now
                self._mulligan_poll_inflight = True
                client, match_id = self.net_client, self.match_id

                def _poll():
                    try:
                        found = bool(client.poll_mulligan_complete(match_id))
                    except Exception:
                        found = False
                    if found:
                        self._extra.put({
                            "type": "mulligan_complete",
                            "payload": {"ready": True, "keep_hand": True},
                        })
                    self._mulligan_poll_inflight = False

                import threading
                threading.Thread(target=_poll, daemon=True).start()
        # A snapshot that arrived in PRE_GAME was held back; apply it now.
        if phase != "PRE_GAME" and ctx is not None and self._pending_snapshot is not None:
            payload, self._pending_snapshot = self._pending_snapshot, None
            self._extra.put({"type": "snapshot", "payload": payload})
        # Only the active player pushes the first state, after turn 1 has
        # auto-progressed past TURN_START (as the desktop client does).
        if (self._pending_initial_push and ctx is not None
                and phase not in ("", "PRE_GAME", "TURN_START")
                and not getattr(ctx, "_timed_effects_in_progress", False)
                and not getattr(getattr(ctx, "modals", None), "IsModalOpen", False)):
            self._pending_initial_push = False
            self._push_stable_snapshot()

    def _push_stable_snapshot(self) -> None:
        ctx = self.context
        if ctx is None:
            return
        snapshot = ctx.to_snapshot()
        snapshot["effect_resolution_pending"] = False
        marker = bool(
            self._pending_counter_complete
            or getattr(self.screen, "_pending_counter_complete", False)
        )
        if marker:
            snapshot["counter_complete"] = True
        if self.push_state(snapshot, opponent_action=None):
            ctx.effect_resolution_pending = False
            self._pending_counter_complete = False
            try:
                setattr(self.screen, "_pending_counter_complete", False)
            except Exception:
                pass
            if self._match is not None:
                try:
                    self._match._pending_counter_complete = False
                except Exception:
                    pass

    def _handle_mulligan_complete(self, payload: dict) -> None:
        ctx = self.context
        if ctx is None:
            return
        if getattr(getattr(ctx, "CurrentGameState", None), "name", "") != "PRE_GAME":
            return  # Already started (WS push and HTTP fallback can both fire).
        keep_hand = payload.get("keep_hand", True)
        if not keep_hand:
            # The server says this player chose to redraw and the local loop
            # did not already do it (legacy path).
            from card import CurrentState

            player = ctx.current_player
            hand = player.deck.get_cards_in_state(CurrentState.HAND)
            for card in hand:
                card.current_state = CurrentState.DECK
            player.deck.shuffle()
            hand_size = min(7, len(player.deck.cards))
            for _ in range(hand_size):
                ctx.draw_card_for_player(player)
        if self.seat == 2:
            from WhosTurn import WhosTurn

            current = ctx.WhosTurnIsIt
            ctx.WhosTurnIsIt = (
                WhosTurn.OP_TURN if current == WhosTurn.PLAYER_TURN else WhosTurn.PLAYER_TURN
            )
        ctx._finalize_game_start()
        if ctx.WhosTurnIsIt.name == "PLAYER_TURN":
            self._pending_initial_push = True

    def _handle_remote_decision_response(self, response: dict) -> None:
        decision_id = str(response.get("decision_id", ""))
        # A request sender cancelling releases any modal the recipient had open.
        if response.get("cancelled") and self._pending_decision is None:
            if decision_id in self._incoming_decision_ids:
                ctx = self.context
                if ctx is not None:
                    ctx.effect_resolution_pending = False
            return
        self._resolve_remote_decision(response)

    def handle_message(self, msg: dict) -> None:
        """Process one inbound message. Runs on the match job thread."""
        if not isinstance(msg, dict):
            return
        msg_type = msg.get("type")
        payload = msg.get("payload", {}) or {}
        if not isinstance(payload, dict):
            payload = {}

        if msg_type == "snapshot":
            self.status_text = "Connected."
            self.apply_snapshot_message(payload)
            return
        if msg_type == "mulligan_complete":
            self._handle_mulligan_complete(payload or msg)
            return
        if msg_type == "mulligan_sync":
            return
        if msg_type == "match_result":
            self._result_pending = True
            self._ui(self.screen._network_on_match_result, payload or msg)
            return
        if msg_type == "ws_peer_disconnected":
            self._result_pending = True
            self._ui(self.screen._network_on_peer_disconnected)
            return
        if msg_type == "ws_disconnected":
            if self._result_pending:
                return
            self._result_pending = True
            self._fallback_remote_decision(reason="disconnect")
            if self._ws_client is not None:
                try:
                    self._ws_client.stop()
                except Exception:
                    pass
                self._ws_client = None
            self._ui(self.screen._network_on_disconnect_loss)
            return
        if msg_type == "decision_request":
            self._handle_remote_decision_request(payload or msg)
            return
        if msg_type == "decision_response":
            self._handle_remote_decision_response(payload or msg)
            return
        if msg_type == "decision_resolution":
            self._apply_decision_resolution(payload or msg)
            return
        if msg_type == "action_event":
            sender = msg.get("player_id")
            if sender == self.player_id:
                return
            action_event = payload.get("action_event") or msg.get("action_event")
            if isinstance(action_event, dict):
                self._ui(self.screen._network_show_action_event, action_event)
            return
        if msg_type == "ws_ready":
            self.status_text = "Connected."
            return
        if msg_type == "error":
            text = payload.get("message", "")
            if text:
                self._ui(self.screen._network_show_hint, text)
            return
        # chat_emoji and unknown message types are ignored.

    def apply_snapshot_message(self, payload: dict) -> None:
        ctx = self.context
        if ctx is None:
            return
        snapshot = payload.get("snapshot", {}) or {}
        if not isinstance(snapshot, dict):
            snapshot = {}
        else:
            snapshot = dict(snapshot)
            players = snapshot.get("players", {})
            if isinstance(players, dict):
                snapshot["players"] = dict(players)
        snapshot.pop("_pending_chat_emoji", None)

        players = snapshot.get("players", {})
        if isinstance(players, dict) and "USER" in players and "OP" in players:
            players["USER"], players["OP"] = players["OP"], players["USER"]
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
        my_id = self.player_id
        turn_owner_id = snapshot.get("turn_owner_id")
        if turn_owner_id and my_id:
            snapshot["turn_owner"] = "PLAYER_TURN" if turn_owner_id == my_id else "OP_TURN"
        v_winner = snapshot.get("victory_winner")
        if v_winner == "USER":
            snapshot["victory_winner"] = "OP"
        elif v_winner == "OP":
            snapshot["victory_winner"] = "USER"

        # Journey state is sender-POV too: swap seat keys so the opponent's
        # claim stays theirs and the reward prompt only opens for the claimer.
        journey = snapshot.get("journey")
        if isinstance(journey, dict):
            journey = dict(journey)
            if journey.get("completed_by") == "USER":
                journey["completed_by"] = "OP"
            elif journey.get("completed_by") == "OP":
                journey["completed_by"] = "USER"
            for field_name in ("progress", "turn_plays", "pending", "preview"):
                data = journey.get(field_name)
                if isinstance(data, dict):
                    journey[field_name] = {
                        ("OP" if key == "USER" else "USER" if key == "OP" else key): value
                        for key, value in data.items()
                    }
            history = journey.get("history")
            if isinstance(history, list):
                swapped_history = []
                for entry in history:
                    if isinstance(entry, dict):
                        entry = dict(entry)
                        if entry.get("winner") == "USER":
                            entry["winner"] = "OP"
                        elif entry.get("winner") == "OP":
                            entry["winner"] = "USER"
                    swapped_history.append(entry)
                journey["history"] = swapped_history
            snapshot["journey"] = journey

        if getattr(ctx.CurrentGameState, "name", "") == "PRE_GAME":
            tprint("[net] holding snapshot until mulligan finishes")
            self._pending_snapshot = payload
            return

        try:
            old_turn = ctx.CurrentTurn
            remote_effects_pending = bool(snapshot.get("effect_resolution_pending", False))
            counter_complete = bool(snapshot.get("counter_complete", False))
            if counter_complete:
                if ctx.WhosTurnIsIt.name == "PLAYER_TURN":
                    ctx.apply_snapshot(snapshot, apply_local=False)
                if remote_effects_pending:
                    ctx.effect_resolution_pending = True
                    if "effect_queue" in snapshot:
                        ctx.apply_display_effect_snapshot(snapshot.get("effect_queue"))
                    if ctx.WhosTurnIsIt.name == "PLAYER_TURN":
                        ctx.goto_next_game_phase(caller="network")
                        self._push_stable_snapshot()
                elif ctx.WhosTurnIsIt.name == "PLAYER_TURN":
                    ctx.effect_resolution_pending = False
                    if "effect_queue" in snapshot:
                        ctx.apply_display_effect_snapshot(snapshot.get("effect_queue"))
                    ctx.goto_next_game_phase(caller="network")
                    self._push_stable_snapshot()
                else:
                    ctx.effect_resolution_pending = False
                    if "effect_queue" in snapshot:
                        ctx.apply_display_effect_snapshot(snapshot.get("effect_queue"))
            else:
                new_turn = int(snapshot.get("turn_number", 0) or 0)
                if turn_owner_id and my_id:
                    my_turn = turn_owner_id == my_id
                else:
                    my_turn = ctx.WhosTurnIsIt.name == "PLAYER_TURN"
                apply_local = not my_turn
                if new_turn == 1 and apply_local:
                    apply_local = False
                ctx.apply_snapshot(snapshot, apply_local=apply_local)
                if new_turn != old_turn and new_turn > 0:
                    if isinstance(players, dict) and "USER" in players:
                        try:
                            user_data = players["USER"] or {}
                            local_player = ctx.current_player
                            local_player.mana = dict(user_data.get("mana") or local_player.mana)
                            local_player.mana_pool = dict(
                                user_data.get("mana_pool") or local_player.mana_pool
                            )
                        except Exception as exc:
                            tprint(f"[net] turn mana sync failed: {exc}")
                    if ctx.WhosTurnIsIt.name == "PLAYER_TURN" and not remote_effects_pending:
                        ctx.process_sot_effects()
                        ctx.goto_next_game_phase(caller="network")
                        self._push_stable_snapshot()
                if (
                    ctx.CurrentGameState.name == "TURN_START"
                    and ctx.WhosTurnIsIt.name == "PLAYER_TURN"
                    and not remote_effects_pending
                    and not getattr(ctx, "_timed_effects_in_progress", False)
                    and not getattr(ctx.modals, "IsModalOpen", False)
                    and new_turn == old_turn
                ):
                    ctx.process_sot_effects()
                    ctx.goto_next_game_phase(caller="network")
                    self._push_stable_snapshot()
        except Exception:
            tprint("[net] apply_snapshot failed:")
            traceback.print_exc()
            return
        try:
            self.expected_state_version = int(
                payload.get("state_version", self.expected_state_version) or 0
            )
        except (TypeError, ValueError):
            pass
        if not counter_complete:
            self._pending_counter_complete = False
            try:
                setattr(self.screen, "_pending_counter_complete", False)
            except Exception:
                pass
            if self._match is not None:
                try:
                    self._match._pending_counter_complete = False
                except Exception:
                    pass
        opponent_action = payload.get("opponent_action") or payload.get("action_event")
        if isinstance(opponent_action, dict):
            self._ui(self.screen._network_show_action_event, opponent_action)

    # ── teardown ───────────────────────────────────────────────────────────
    def disconnect(self, stop_http: bool = True) -> None:
        ws, self._ws_client = self._ws_client, None
        if ws is not None:
            try:
                ws.stop()
            except Exception:
                pass
        if stop_http:
            client, self.net_client = self.net_client, None
            if client is not None:
                try:
                    client.stop()
                except Exception:
                    pass
        self.match_id = ""
        self._pending_pushes.clear()
