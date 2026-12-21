"""HTTP polling client for the Deno Deploy relay server.

Replaces MultiplayerNetClient (WebSocket) with a simple HTTP polling client.
Runs on any platform — no `websockets` dependency needed.

Architecture:
  - Background thread polls the relay server for messages
  - push_state() POSTs snapshots to the relay
  - pop_messages() drains the inbound message queue (same interface as before)
  - No persistent connections, no heartbeats needed
"""
from __future__ import annotations

try:
    from debug_log import tprint
except ImportError:
    from engine.debug_log import tprint

import queue
import threading
import time
from typing import Any, Dict, List, Optional

import requests


class RelayClient:
    """HTTP polling client for the Deno Deploy relay server.

    Usage:
        client = RelayClient("https://your-relay.deno.dev")
        client.start(player_id="abc", token="...", deck_id="003")

        # While queuing:
        for msg in client.pop_messages():
            if msg["type"] == "match_found":
                ...

        # After match starts:
        client.push_state(match_id, msg_id, snapshot)
        for msg in client.poll_messages():
            ...
    """

    def __init__(self, server_url: str = ""):
        self.server_url: str = server_url.rstrip("/") if server_url else ""

        # Identity
        self.player_id: str = ""
        self.token: str = ""
        self.deck_id: str = ""
        self.current_icon: str = ""
        self.deck_cards: List[Dict[str, Any]] = []

        # Match state
        self.match_id: str = ""
        # A pending proposal is not an active game match yet. Keep polling
        # while the player decides; only match_id stops queue polling.
        self.pending_match_id: str = ""
        self._pending_offer_notified: bool = False
        self._last_msg_id: int = 0
        self._next_msg_id: int = 0
        self._outstanding_msg_id: Optional[int] = None

        # Background polling
        self._inbound: "queue.Queue[Dict[str, Any]]" = queue.Queue()
        self._running: bool = False
        self._thread: Optional[threading.Thread] = None

        # Display name for profile
        self.display_name: str = ""

        # Mulligan tracking — prevent repeated _finalize_game_start() calls
        self._mulligan_resolved: bool = False

        # Poll cadence while searching (seconds). Idle lobby presence uses
        # the lobby WebSocket instead of polling.
        self.poll_interval: float = 5.0
        self._poll_gen: int = 0

    # ── Lifecycle ─────────────────────────────────────────────────────

    def start(
        self,
        server_url: str,
        player_id: str,
        token: str,
        deck_id: str,
        current_icon: str = "",
        deck_cards: Optional[List[Dict[str, Any]]] = None,
        display_name: str = "",
        version: str = "",
    ) -> None:
        """Start the background polling thread and send enqueue.

        This replaces the old MultiplayerNetClient.start() + ClientConfig
        pattern. Connects to the relay server, enqueues the player, and
        begins polling for match_found / state messages.
        """
        self.server_url = server_url.rstrip("/")
        self.player_id = player_id
        self.token = token
        self.deck_id = deck_id
        self.current_icon = current_icon
        self.deck_cards = deck_cards or []
        self.display_name = display_name
        self.version = version
        self.match_id = ""
        self.pending_match_id = ""
        self._pending_offer_notified = False
        self._last_msg_id = 0
        self._next_msg_id = 0
        self._outstanding_msg_id = None
        self._queued_notified = False
        self._mulligan_resolved = False
        self._enqueue_done = False  # guards against duplicate match_found from poll thread

        # Send enqueue FIRST, then start poll thread to avoid race.
        # If enqueue returns an immediate match, we set match_id before
        # the poll thread ever runs, so it won't re-enter _poll_queue_status
        # and emit a duplicate match_found.
        self.poll_interval = 5.0
        self._send_enqueue()
        self._enqueue_done = True

        # Start polling thread after enqueue completes
        self._running = True
        self._poll_gen += 1
        gen = self._poll_gen
        self._thread = threading.Thread(target=self._poll_loop, args=(gen,), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the polling thread."""
        self._running = False
        # Drain any remaining messages to unblock the thread if it's in a request
        self._inbound.put({"type": "_shutdown", "payload": {}})
        if self._thread:
            self._thread.join(timeout=2)
            self._thread = None

    def start_idle(
        self,
        server_url: str,
        player_id: str,
        token: str,
        display_name: str = "",
    ) -> None:
        """Set the client identity for the multiplayer screen. NO polling.

        Idle lobby presence and direct challenges use the lobby WebSocket
        (app/lobby_ws.py on Android, /ws/lobby/{player_id} on the relay).
        The HTTP queue poll starts only while searching, via start_polling().
        """
        self.server_url = server_url.rstrip("/")
        self.player_id = player_id
        self.token = token
        self.deck_id = ""
        self.current_icon = ""
        self.deck_cards = []
        self.display_name = display_name
        self.version = ""
        self.match_id = ""
        self.pending_match_id = ""
        self._pending_offer_notified = False
        self._last_msg_id = 0
        self._next_msg_id = 0
        self._outstanding_msg_id = None
        self._queued_notified = False
        self._mulligan_resolved = False
        self._enqueue_done = False
        self._running = False
        self._thread = None
        self.poll_interval = 5.0

    def start_polling(self, interval: float = 5.0) -> None:
        """Start the HTTP queue poll thread.

        Call only while searching for a match (or while a match offer is
        open). One /poll_queue call per interval; /poll_cancellation is
        called only while an offer is pending. No HTTP traffic in a match.
        """
        self.poll_interval = float(interval)
        if self._running and self._thread is not None and self._thread.is_alive():
            return
        self._enqueue_done = True
        self._running = True
        self._poll_gen += 1
        gen = self._poll_gen
        self._thread = threading.Thread(target=self._poll_loop, args=(gen,), daemon=True)
        self._thread.start()

    def stop_polling(self) -> None:
        """Stop the queue poll thread without blocking the UI.

        A new start_polling() gets a fresh generation, so an old thread still
        finishing one HTTP call exits on its next check instead of polling again.
        """
        self._poll_gen += 1
        self._running = False
        self._enqueue_done = False
        thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=0.35)

    # ── Message polling ───────────────────────────────────────────────

    def pop_messages(self) -> List[Dict[str, Any]]:
        """Drain all available messages from the inbound queue."""
        drained: List[Dict[str, Any]] = []
        while True:
            try:
                msg = self._inbound.get_nowait()
                if msg.get("type") == "_shutdown":
                    continue
                drained.append(msg)
            except queue.Empty:
                break
        return drained

    # ── Background polling loop ──────────────────────────────────────

    def _poll_loop(self, gen: int = 0) -> None:
        """Background thread: polls the relay only while searching for a match.

        Runs only after start_polling(). One /poll_queue call per interval,
        plus /poll_cancellation only when an offer is open. In an active
        match (match_id set) it sends nothing; game traffic is WebSocket-only.
        """
        def alive() -> bool:
            return self._running and self._poll_gen == gen

        while alive():
            try:
                if self.match_id:
                    # Active match: all traffic is on WebSocket.
                    pass
                elif self._enqueue_done:
                    self._poll_queue_status()
                    if self.pending_match_id:
                        self._check_cancellation()
            except requests.RequestException:
                # Transient network error — just retry next cycle
                pass
            except Exception as exc:
                tprint(f"[RelayClient] Poll error: {exc}")
            # Sleep in short slices so stop_polling() takes effect quickly.
            slept = 0.0
            step = 0.25
            while alive() and slept < self.poll_interval:
                time.sleep(step)
                slept += step

    def _poll_all(self) -> None:
        """Single combined poll: match messages + mulligan + result + cancellation.

        Replaces 4 separate HTTP calls (/poll, /poll_mulligan, /poll_result,
        /poll_cancellation) with 1 call to /poll_all.  Huge savings on both
        HTTP requests (4→1) and KV reads (~12→~4 per cycle).
        """
        try:
            resp = requests.get(
                f"{self.server_url}/poll_all/{self.match_id}/{self.player_id}",
                params={"since": self._last_msg_id},
                timeout=5,
            )
            if not resp.ok:
                return

            data = resp.json()

            # 1. State messages
            for msg in data.get("messages", []):
                msg_id = msg.get("msg_id", 0)
                if msg_id > self._last_msg_id:
                    self._last_msg_id = msg_id

                # Skip our own pushed messages.
                if msg.get("player_id") == self.player_id:
                    continue

                snapshot = msg.get("snapshot", {})
                opponent_action = msg.get("opponent_action")
                turn_started_at = msg.get("turn_started_at")

                payload: Dict[str, Any] = {"snapshot": snapshot, "msg_id": msg_id}
                if opponent_action is not None:
                    payload["opponent_action"] = opponent_action
                if turn_started_at is not None:
                    payload["turn_started_at"] = turn_started_at

                self._inbound.put({
                    "type": "snapshot",
                    "match_id": self.match_id,
                    "payload": payload,
                })

            # 2. Mulligan status
            mulligan = data.get("mulligan")
            if mulligan and mulligan.get("complete") and not self._mulligan_resolved:
                self._mulligan_resolved = True
                self._inbound.put({
                    "type": "mulligan_complete",
                    "payload": {
                        "ready": True,
                        "keep_hand": mulligan.get("keep_hand", True),
                    },
                })

            # 3. Match result
            result = data.get("result")
            if result and result.get("winner_player_id"):
                self._inbound.put({
                    "type": "match_result",
                    "payload": result,
                })
                self.match_id = ""  # stop polling after match ends

            # 4. Cancellation
            cancellation = data.get("cancellation")
            if cancellation and cancellation.get("cancelled"):
                self._inbound.put({
                    "type": "match_cancelled",
                    "payload": cancellation,
                })
        except requests.RequestException:
            pass

    def _poll_queue_status(self) -> None:
        """Poll the queue to see if a match has been found."""
        resp = requests.get(
            f"{self.server_url}/poll_queue/{self.player_id}",
            params={"token": self.token},
            timeout=5,
        )
        if not resp.ok:
            return

        data = resp.json()

        if data.get("status") == "pending_acceptance":
            self.pending_match_id = data.get("match_id", "")
            if not self._pending_offer_notified:
                self._pending_offer_notified = True
                self._inbound.put({"type": "match_offer", "payload": data})
        elif data.get("matched") or data.get("status") == "matched":
            self.pending_match_id = ""
            self._pending_offer_notified = False
            self.match_id = data["match_id"]
            self._inbound.put({"type": "match_found", "payload": data})
        elif data.get("queued"):
            # The proposal ended and the server put this player back in the
            # queue. The cancellation endpoint supplies the single user-facing
            # reason, so do not synthesize a second cancellation event here.
            self.pending_match_id = ""
            self._pending_offer_notified = False
            # Still in queue — only emit queue_ack once
            if not self._queued_notified:
                self._queued_notified = True
                self._inbound.put({
                    "type": "queue_ack",
                    "payload": {"queued": True, "queue_size": data.get("queue_size", 0)},
                })
        else:
            # Not queued — reset flags so next enqueue starts clean
            self.pending_match_id = ""
            self._pending_offer_notified = False
            self._queued_notified = False

    def _check_cancellation(self) -> None:
        """Check if the opponent declined the match."""
        try:
            resp = requests.get(
                f"{self.server_url}/poll_cancellation/{self.player_id}",
                params={"token": self.token},
                timeout=3,
            )
            if resp.ok:
                data = resp.json()
                if data.get("cancelled"):
                    self.pending_match_id = ""
                    self._pending_offer_notified = False
                    self._inbound.put({
                        "type": "match_cancelled",
                        "payload": data,
                    })
        except requests.RequestException:
            pass

    def _send_enqueue(self) -> None:
        """Internal: send enqueue to relay (called by start())."""
        try:
            from version import get_runtime_exe_hash
            exe_hash = get_runtime_exe_hash()
        except Exception:
            exe_hash = ""

        payload = {
            "player_id": self.player_id,
            "token": self.token,
            "deck_id": self.deck_id,
            "version": getattr(self, "version", "0.0.0"),
            "exe_hash": exe_hash,
            "current_icon": self.current_icon,
            "deck_cards": self.deck_cards,
            "display_name": self.display_name,
        }

        try:
            resp = requests.post(
                f"{self.server_url}/enqueue",
                json=payload,
                timeout=10,
            )
            if resp.ok:
                data = resp.json()
                if data.get("status") == "pending_acceptance":
                    self.pending_match_id = data.get("match_id", "")
                    self._pending_offer_notified = True
                    self._inbound.put({"type": "match_offer", "payload": data})
                elif data.get("matched") or data.get("status") == "matched":
                    self.pending_match_id = ""
                    self._pending_offer_notified = False
                    self.match_id = data["match_id"]
                    self._inbound.put({"type": "match_found", "payload": data})
                else:
                    self._queued_notified = True
                    self._inbound.put({
                        "type": "queue_ack",
                        "payload": {"queued": True, "queue_size": data.get("queue_size", 0)},
                    })
            else:
                try:
                    error_data = resp.json()
                    self._inbound.put({
                        "type": "error",
                        "payload": {
                            "code": "enqueue_failed",
                            "message": error_data.get("error", "Enqueue failed"),
                            "recoverable": True,
                        },
                    })
                except Exception:
                    self._inbound.put({
                        "type": "error",
                        "payload": {
                            "code": "enqueue_failed",
                            "message": f"Enqueue failed (HTTP {resp.status_code})",
                            "recoverable": True,
                        },
                    })
        except requests.Timeout:
            self._inbound.put({
                "type": "error",
                "payload": {
                    "code": "connection_failure",
                    "message": "The server did not respond. Please try again.",
                    "recoverable": True,
                },
            })
        except requests.RequestException as exc:
            self._inbound.put({
                "type": "error",
                "payload": {
                    "code": "connection_failure",
                    "message": str(exc),
                    "recoverable": True,
                },
            })

    # ── Actions (called from UI thread, fire-and-forget) ─────────────

    def send_state_push(
        self,
        match_id: str,
        msg_id: int,
        snapshot: Dict[str, Any],
        opponent_action: Optional[Dict[str, Any]] = None,
        turn_started_at: Optional[float] = None,
        fingerprint: str = "",
        last_applied_msg_id: int = 0,
    ) -> None:
        """Alias for push_state — maintains backward compatibility with network_manager."""
        self.push_state(
            match_id, msg_id, snapshot,
            opponent_action=opponent_action,
            turn_started_at=turn_started_at,
            fingerprint=fingerprint,
            last_applied_msg_id=last_applied_msg_id,
        )

    def push_state(
        self,
        match_id: str,
        msg_id: int,
        snapshot: Dict[str, Any],
        opponent_action: Optional[Dict[str, Any]] = None,
        turn_started_at: Optional[float] = None,
        fingerprint: str = "",
        last_applied_msg_id: int = 0,
    ) -> None:
        """Push a state snapshot to the relay server."""
        payload: Dict[str, Any] = {
            "msg_id": msg_id,
            "snapshot": snapshot,
            "player_id": self.player_id,
        }
        if opponent_action is not None:
            payload["opponent_action"] = opponent_action
        if turn_started_at is not None:
            payload["turn_started_at"] = turn_started_at
        if fingerprint:
            payload["fingerprint"] = fingerprint
            payload["last_applied_msg_id"] = last_applied_msg_id

        try:
            requests.post(
                f"{self.server_url}/push/{match_id}",
                json=payload,
                timeout=5,
            )
        except requests.RequestException as exc:
            tprint(f"[RelayClient] push_state failed: {exc}")

    # ── Match lifecycle actions ──────────────────────────────────────

    def enqueue(
        self,
        player_id: str,
        token: str,
        deck_id: str,
        current_icon: str = "",
        deck_cards: Optional[List[Dict[str, Any]]] = None,
        display_name: str = "",
        version: str = "",
    ) -> None:
        """Send enqueue request to the relay server."""
        self.player_id = player_id
        self.token = token
        self.deck_id = deck_id
        self.current_icon = current_icon
        self.deck_cards = deck_cards or []
        self.display_name = display_name
        self.version = version
        self._queued_notified = False
        self.poll_interval = 5.0

        try:
            from version import get_runtime_exe_hash
            exe_hash = get_runtime_exe_hash()
        except Exception:
            exe_hash = ""

        payload = {
            "player_id": player_id,
            "token": token,
            "deck_id": deck_id,
            "version": version or "0.0.0",
            "exe_hash": exe_hash,
            "current_icon": current_icon,
            "deck_cards": deck_cards or [],
            "display_name": display_name,
        }

        try:
            resp = requests.post(
                f"{self.server_url}/enqueue",
                json=payload,
                timeout=10,
            )
            if resp.ok:
                data = resp.json()
                if data.get("status") == "pending_acceptance":
                    self.pending_match_id = data.get("match_id", "")
                    self._pending_offer_notified = True
                    self._inbound.put({"type": "match_offer", "payload": data})
                elif data.get("matched") or data.get("status") == "matched":
                    self.pending_match_id = ""
                    self._pending_offer_notified = False
                    self.match_id = data["match_id"]
                    # Mulligan is handled by the game UI. Do not auto-resolve.
                    self._inbound.put({
                        "type": "match_found",
                        "payload": data,
                    })
                else:
                    # Queued — background polling will pick up match_found
                    self._queued_notified = True
                    self._inbound.put({
                        "type": "queue_ack",
                        "payload": {"queued": True, "queue_size": data.get("queue_size", 0)},
                    })
            else:
                try:
                    error_data = resp.json()
                    message = error_data.get("error", "Enqueue failed")
                except Exception:
                    message = f"Enqueue failed (HTTP {resp.status_code})"
                self._inbound.put({
                    "type": "error",
                    "payload": {
                        "code": "enqueue_failed",
                        "message": message,
                        "recoverable": True,
                    },
                })
        except requests.Timeout:
            self._inbound.put({
                "type": "error",
                "payload": {
                    "code": "connection_failure",
                    "message": "The server did not respond. Please try again.",
                    "recoverable": True,
                },
            })
        except requests.RequestException as exc:
            self._inbound.put({
                "type": "error",
                "payload": {
                    "code": "connection_failure",
                    "message": str(exc),
                    "recoverable": True,
                },
            })

    def send_dequeue(self) -> None:
        """Leave the queue or abandon a pending match offer."""
        try:
            resp = requests.post(
                f"{self.server_url}/dequeue",
                json={"player_id": self.player_id, "token": self.token},
                timeout=5,
            )
            if resp.ok:
                self.pending_match_id = ""
                self._pending_offer_notified = False
                self._inbound.put({
                    "type": "dequeue_ack",
                    "payload": {"removed": True, "player_id": self.player_id},
                })
            else:
                self._inbound.put({
                    "type": "error",
                    "payload": {
                        "code": "dequeue_failed",
                        "message": "The matchmaking state changed; please wait for the current offer to resolve.",
                        "recoverable": True,
                    },
                })
        except requests.RequestException:
            pass

    def send_accept_match(
        self,
        match_id: str,
        deck_id: str = "",
        deck_cards: Optional[List[Dict[str, Any]]] = None,
        current_icon: str = "",
    ) -> None:
        """Accept a pending match proposal; the server confirms when both accept.

        For DIRECT matches the challenged player must also supply their deck
        info so the server can build their seat for the game.
        """
        payload: Dict[str, Any] = {
            "player_id": self.player_id,
            "token": self.token,
            "match_id": match_id,
        }
        if deck_id or deck_cards:
            payload["deck_id"] = deck_id
            payload["deck_cards"] = deck_cards or []
            payload["current_icon"] = current_icon or ""
            payload["display_name"] = self.display_name
        try:
            resp = requests.post(
                f"{self.server_url}/accept_match",
                json=payload,
                timeout=5,
            )
            if resp.ok:
                data: Dict[str, Any] = {}
                try:
                    data = resp.json()
                except Exception:
                    pass
                if data.get("matched") or data.get("status") == "matched":
                    # Both players accepted; the response already has the match.
                    self.pending_match_id = ""
                    self._pending_offer_notified = False
                    self.match_id = data.get("match_id", match_id)
                    self._inbound.put({"type": "match_found", "payload": data})
                else:
                    if data.get("status") == "pending_acceptance":
                        self.pending_match_id = data.get("match_id", match_id)
                    self._inbound.put({
                        "type": "accept_ack",
                        "payload": {"accepted": True, "match_id": match_id},
                    })
            else:
                self._inbound.put({
                    "type": "error",
                    "payload": {
                        "code": "accept_failed",
                        "message": "The match offer is no longer available.",
                        "recoverable": True,
                    },
                })
        except requests.RequestException:
            self._inbound.put({
                "type": "error",
                "payload": {
                    "code": "accept_failed",
                    "message": "Could not send match acceptance.",
                    "recoverable": True,
                },
            })

    def send_challenge(
        self,
        opponent_id: str,
        deck_id: str,
        deck_cards: Optional[List[Dict[str, Any]]] = None,
        current_icon: str = "",
        version: str = "",
        display_name: str = "",
    ) -> None:
        """Send a DIRECT MATCH challenge to a specific opponent by player ID.

        The server checks the opponent is connected and not busy, creates a
        pending match offer (no ELO), and both players must accept.
        """
        try:
            from version import get_runtime_exe_hash
            exe_hash = get_runtime_exe_hash()
        except Exception:
            exe_hash = ""

        payload = {
            "player_id": self.player_id,
            "token": self.token,
            "opponent_id": opponent_id,
            "deck_id": deck_id,
            "version": version or getattr(self, "version", "0.0.0"),
            "exe_hash": exe_hash,
            "current_icon": current_icon,
            "deck_cards": deck_cards or [],
            "display_name": display_name,
        }

        try:
            resp = requests.post(
                f"{self.server_url}/challenge",
                json=payload,
                timeout=10,
            )
            if resp.ok:
                data = resp.json()
                if data.get("status") == "pending_acceptance":
                    self.pending_match_id = data.get("match_id", "")
                    self._pending_offer_notified = True
                    self._inbound.put({"type": "match_offer", "payload": data})
                elif data.get("matched") or data.get("status") == "matched":
                    self.pending_match_id = ""
                    self._pending_offer_notified = False
                    self.match_id = data["match_id"]
                    self._inbound.put({"type": "match_found", "payload": data})
                else:
                    self._inbound.put({
                        "type": "error",
                        "payload": {
                            "code": "challenge_failed",
                            "message": "Challenge failed.",
                            "recoverable": True,
                        },
                    })
            else:
                try:
                    error_data = resp.json()
                    self._inbound.put({
                        "type": "error",
                        "payload": {
                            "code": "challenge_failed",
                            "message": error_data.get("error", "Challenge failed"),
                            "recoverable": True,
                        },
                    })
                except Exception:
                    self._inbound.put({
                        "type": "error",
                        "payload": {
                            "code": "challenge_failed",
                            "message": f"Challenge failed (HTTP {resp.status_code})",
                            "recoverable": True,
                        },
                    })
        except requests.RequestException as exc:
            self._inbound.put({
                "type": "error",
                "payload": {
                    "code": "connection_failure",
                    "message": str(exc),
                    "recoverable": True,
                },
            })

    def send_decline_match(self, match_id: str) -> None:
        """Decline a pending match proposal."""
        try:
            resp = requests.post(
                f"{self.server_url}/decline_match",
                json={"player_id": self.player_id, "token": self.token, "match_id": match_id},
                timeout=5,
            )
            if resp.ok:
                self._inbound.put({
                    "type": "decline_ack",
                    "payload": {"declined": True, "match_id": match_id},
                })
        except requests.RequestException:
            pass

    def send_match_end(
        self,
        match_id: str,
        winner_id: str,
        loser_id: str,
        winner_elo: int = 1500,
        loser_elo: int = 1500,
        reason: str = "standard_victory",
    ) -> None:
        """Report match end to relay server for ELO calculation."""
        try:
            requests.post(
                f"{self.server_url}/match_end",
                json={
                    "match_id": match_id,
                    "winner_player_id": winner_id,
                    "loser_player_id": loser_id,
                    "winner_elo": winner_elo,
                    "loser_elo": loser_elo,
                    "reason": reason,
                },
                timeout=5,
            )
        except requests.RequestException as exc:
            tprint(f"[RelayClient] send_match_end failed: {exc}")

    def poll_mulligan_complete(self, match_id: str) -> bool:
        """Ask the relay if both players kept their hand (HTTP fallback)."""
        try:
            resp = requests.get(
                f"{self.server_url}/poll_mulligan/{match_id}",
                timeout=3,
            )
            if resp.ok:
                return bool(resp.json().get("complete"))
        except (requests.RequestException, ValueError):
            pass
        return False

    def send_mulligan_response(self, match_id: str, keep_hand: bool) -> None:
        """Send mulligan decision to the relay."""
        try:
            requests.post(
                f"{self.server_url}/mulligan_response",
                json={
                    "player_id": self.player_id,
                    "match_id": match_id,
                    "keep_hand": keep_hand,
                },
                timeout=5,
            )
        except requests.RequestException:
            pass

    def send_prompt_response(
        self,
        match_id: str,
        *,
        choice: Optional[str] = None,
        chosen_cards: Optional[List[str]] = None,
        state_version: int = 0,
    ) -> None:
        """Send a prompt response. Handled locally in HTTP model."""
        # In HTTP relay model, prompts are handled on the client side
        # via local engine. This is a no-op for now.
        pass

    def send_chat_emoji(self, emoji_id: str) -> None:
        """Send a chat emoji via HTTP push (fallback when WS unavailable)."""
        if not self.match_id:
            return
        try:
            requests.post(
                f"{self.server_url}/push/{self.match_id}",
                json={
                    "type": "chat_emoji",
                    "emoji_id": emoji_id,
                    "player_id": self.player_id,
                },
                timeout=5,
            )
        except requests.RequestException:
            pass

    # ── Ladder / profile actions ─────────────────────────────────────

    def request_active_players(self) -> None:
        """Request active players count."""
        try:
            resp = requests.get(
                f"{self.server_url}/active_players",
                timeout=5,
            )
            if resp.ok:
                data = resp.json()
                self._inbound.put({
                    "type": "active_players",
                    "payload": data,
                })
        except requests.RequestException:
            pass

    def request_ladder(self, top_n: int = 20) -> None:
        """Request ladder data from the relay."""
        try:
            resp = requests.get(
                f"{self.server_url}/ladder",
                params={"top_n": top_n},
                timeout=5,
            )
            if resp.ok:
                data = resp.json()
                self._inbound.put({
                    "type": "ladder_data",
                    "payload": data,
                })
        except requests.RequestException:
            pass

    def request_profile(self) -> None:
        """Request own profile from the relay."""
        try:
            resp = requests.get(
                f"{self.server_url}/profile/{self.player_id}",
                timeout=5,
            )
            if resp.ok:
                data = resp.json()
                self._inbound.put({
                    "type": "player_profile",
                    "payload": data,
                })
        except requests.RequestException:
            pass

    def send_set_display_name(self, display_name: str) -> None:
        """Update display name on the relay."""
        try:
            resp = requests.post(
                f"{self.server_url}/set_display_name",
                json={"player_id": self.player_id, "display_name": display_name},
                timeout=5,
            )
            if resp.ok:
                self._inbound.put({
                    "type": "display_name_ack",
                    "payload": {"display_name": display_name},
                })
            else:
                try:
                    err_data = resp.json()
                    error_msg = err_data.get("error", "") or ""
                    if error_msg == "name_taken":
                        self._inbound.put({
                            "type": "display_name_error",
                            "payload": {"error": "name_taken", "message": "That name is already taken. Please choose another."},
                        })
                    else:
                        self._inbound.put({
                            "type": "display_name_error",
                            "payload": {"error": "unknown", "message": error_msg or "Failed to update display name."},
                        })
                except Exception:
                    self._inbound.put({
                        "type": "display_name_error",
                        "payload": {"error": "unknown", "message": f"Server error (HTTP {resp.status_code})."},
                    })
        except requests.RequestException:
            pass

    def send_heartbeat(
        self, match_id: str, last_applied_msg_id: int,
        fingerprint: str, fingerprint_engine_pov: Optional[Dict] = None,
        client_version: str = "",
    ) -> None:
        """Heartbeat is optional in HTTP relay model — send as fire-and-forget."""
        # Heartbeat is no longer needed for HTTP polling
        pass

    # ── Properties ──────────────────────────────────────────────────

    def set_match_id(self, match_id: str) -> None:
        """Set the active match ID (called when both players accepted)."""
        self.pending_match_id = ""
        self._pending_offer_notified = False
        self.match_id = match_id
        self._last_msg_id = 0
        self._next_msg_id = 0
        self._outstanding_msg_id = None
        self._mulligan_resolved = False

    def clear_match(self) -> None:
        """Clear match state."""
        self.match_id = ""
        self.pending_match_id = ""
        self._pending_offer_notified = False
        self._last_msg_id = 0
        self._next_msg_id = 0
        self._outstanding_msg_id = None
        self._mulligan_resolved = False
