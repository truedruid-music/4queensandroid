"""
WebSocket game traffic client for the Deno Deploy relay.

Replaces HTTP polling (/push + /poll_all) with a persistent WebSocket
connection.  Matchmaking (enqueue, poll_queue, mulligan, match_end) stays
on HTTP via the existing RelayClient.

Modeled after MultiplayerNetClient's threading + asyncio bridge pattern
from the original WebSocket server (net/net_client.py).  The Deno relay
server just forwards raw JSON between paired clients — no Envelope protocol.

 Architecture:
   Client ──WebSocket──→ Deno Deploy ──WebSocket──→ Opponent
          /ws/:matchId/:playerId      (forward JSON)
"""

from __future__ import annotations

try:
    from debug_log import tprint
except ImportError:
    from engine.debug_log import tprint

import asyncio
import json
import queue
import ssl
import threading
from typing import Any, Dict, List, Optional

try:
    import websockets
except ImportError as exc:
    websockets = None
    _IMPORT_ERROR = exc
else:
    _IMPORT_ERROR = None


class WsRelayClient:
    """Persistent WebSocket connection for game traffic.

    Replaces the HTTP polling loop with a push-based WebSocket receive
    loop.  Uses the same ``pop_messages()`` / ``send_state_push()`` API
    surface as RelayClient so NetworkManager needs minimal changes.

    Usage::

        ws = WsRelayClient()
        ws.connect(server_url, match_id, player_id)
        # ... game loop ...
        ws.push_state(match_id, "", snapshot)
        for msg in ws.pop_messages():
            handle(msg)
        ws.stop()
    """

    def __init__(self):
        self.server_url: str = ""
        self.player_id: str = ""
        self.match_id: str = ""

        self._ws: Any = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._inbound: "queue.Queue[Dict[str, Any]]" = queue.Queue()
        self._running: bool = False
        self._connected: bool = False

        # Send queue: messages queued before WS handshake completes
        self._send_queue: List[Dict[str, Any]] = []

    # ── Lifecycle ────────────────────────────────────────────────────

    def connect(self, server_url: str, match_id: str, player_id: str) -> None:
        """Open the WebSocket and start the background receive loop.

        Non-blocking — the WS handshake happens in the background thread.
        Call ``stop()`` to tear down.
        """
        if websockets is None:
            raise RuntimeError(
                "Install websockets package first."
            ) from _IMPORT_ERROR

        self.server_url = server_url.rstrip("/")
        self.match_id = match_id
        self.player_id = player_id
        self._running = True
        self._connected = False

        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Close the WebSocket and stop the background thread."""
        self._running = False
        # Poke the event loop so it wakes up and exits
        if self._loop is not None:
            try:
                self._loop.call_soon_threadsafe(lambda: None)
            except Exception:
                pass
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected

    # ── Background asyncio loop (runs in daemon thread) ──────────────

    def _run_loop(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._main())
        except Exception:
            pass

    async def _main(self) -> None:
        """Connect to the Deno relay and run the receive loop."""
        # Build WS URL: https://server → wss://server/ws/matchId/playerId
        ws_base = self.server_url
        ws_base = ws_base.replace("https://", "wss://").replace("http://", "ws://")
        ws_url = f"{ws_base}/ws/{self.match_id}/{self.player_id}"

        # SSL: allow self-signed / expired certs (Deno Deploy dev domains)
        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE

        try:
            async with websockets.connect(ws_url, ssl=ssl_ctx) as ws:
                self._ws = ws
                self._connected = True
                tprint(f"[WsRelay] Connected to {ws_url}")

                # Flush any messages queued before the handshake completed
                self.flush_send_queue()

                # Receive loop: forward every message to the inbound queue
                async for raw in ws:
                    if not self._running:
                        break
                    try:
                        msg = json.loads(raw)
                    except json.JSONDecodeError:
                        tprint(f"[WsRelay] Ignoring malformed JSON: {raw[:100]}")
                        continue
                    # Server-sent lifecycle messages (mulligan_complete, match_result,
                    # etc.) already have a "type" field.  Client-to-client state pushes
                    # are raw snapshots — wrap them so _handle_message can dispatch.
                    if "type" not in msg:
                        msg = {"type": "snapshot", "payload": msg}
                    self._inbound.put(msg)

        except websockets.exceptions.ConnectionClosed as exc:
            tprint(f"[WsRelay] Connection closed: {exc.code} {exc.reason}")
        except OSError as exc:
            tprint(f"[WsRelay] Network error: {exc}")
        except Exception as exc:
            tprint(f"[WsRelay] Unexpected error: {exc}")
        finally:
            self._ws = None
            self._connected = False

            # Notify the UI thread that the connection dropped
            self._inbound.put({
                "type": "ws_disconnected",
                "payload": {},
            })

    # ── Send (called from UI thread, routed through asyncio) ─────────

    def flush_send_queue(self) -> None:
        """Flush any queued messages now that the WS is connected."""
        if not self._loop or not self._send_queue:
            return
        queued = list(self._send_queue)
        self._send_queue.clear()
        for data in queued:
            asyncio.run_coroutine_threadsafe(
                self._send_json(data),
                self._loop,
            )

    def push_state(
        self,
        match_id: str,
        msg_id: int | str,
        snapshot: Dict[str, Any],
        opponent_action: Optional[Dict[str, Any]] = None,
        turn_started_at: Optional[float] = None,
        fingerprint: str = "",
        last_applied_msg_id: int = 0,
    ) -> None:
        """Send a state snapshot over WebSocket."""
        self.send_state_push(
            match_id, msg_id, snapshot,
            opponent_action=opponent_action,
            turn_started_at=turn_started_at,
            fingerprint=fingerprint,
            last_applied_msg_id=last_applied_msg_id,
        )

    def send_state_push(
        self,
        match_id: str,
        msg_id: int | str,
        snapshot: Dict[str, Any],
        opponent_action: Optional[Dict[str, Any]] = None,
        turn_started_at: Optional[float] = None,
        fingerprint: str = "",
        last_applied_msg_id: int = 0,
    ) -> None:
        """Push authoritative snapshot to relay for forwarding to opponent."""
        if self._loop is None:
            return

        payload: Dict[str, Any] = {
            "snapshot": snapshot,
            "msg_id": int(msg_id) if msg_id else 0,
            "player_id": self.player_id,
        }
        if opponent_action is not None:
            payload["opponent_action"] = opponent_action
        if turn_started_at is not None:
            payload["turn_started_at"] = turn_started_at
        if fingerprint:
            payload["fingerprint"] = fingerprint
            payload["last_applied_msg_id"] = last_applied_msg_id

        asyncio.run_coroutine_threadsafe(
            self._send_json(payload),
            self._loop,
        )

    def send_action_event(self, action_event: Dict[str, Any]) -> None:
        """Send a lightweight gameplay notification without a state snapshot."""
        payload = {
            "type": "action_event",
            "action_event": action_event,
            "player_id": self.player_id,
        }
        if self._loop is not None and self._connected:
            asyncio.run_coroutine_threadsafe(
                self._send_json(payload),
                self._loop,
            )

    def send_decision_request(self, request: Dict[str, Any]) -> None:
        """Send a remote effect-decision request to the opponent."""
        payload = dict(request or {})
        payload["type"] = "decision_request"
        payload.setdefault("player_id", self.player_id)
        if self._loop is not None and self._connected:
            asyncio.run_coroutine_threadsafe(
                self._send_json(payload),
                self._loop,
            )
        else:
            self._send_queue.append(payload)

    def send_decision_response(self, response: Dict[str, Any]) -> None:
        """Send a response to a previously received remote decision."""
        payload = dict(response or {})
        payload["type"] = "decision_response"
        payload.setdefault("player_id", self.player_id)
        if self._loop is not None and self._connected:
            asyncio.run_coroutine_threadsafe(
                self._send_json(payload),
                self._loop,
            )
        else:
            self._send_queue.append(payload)

    def send_decision_resolution(self, resolution: Dict[str, Any]) -> None:
        """Send the authoritative post-resolution zone state to the chooser."""
        payload = dict(resolution or {})
        payload["type"] = "decision_resolution"
        payload.setdefault("player_id", self.player_id)
        if self._loop is not None and self._connected:
            asyncio.run_coroutine_threadsafe(
                self._send_json(payload),
                self._loop,
            )
        else:
            self._send_queue.append(payload)

    def send_chat_emoji(self, emoji_id: str) -> None:
        """Send a chat emoji over the WebSocket relay.

        If the WS is not yet connected, queue the message for delivery
        once the handshake completes.
        """
        payload = {
            "type": "chat_emoji",
            "emoji_id": emoji_id,
            "player_id": self.player_id,
        }
        if self._loop is not None and self._connected:
            asyncio.run_coroutine_threadsafe(
                self._send_json(payload),
                self._loop,
            )
        else:
            # Queue for delivery once WS connects
            self._send_queue.append(payload)

    async def _send_json(self, data: Dict[str, Any]) -> None:
        """Internal: send a JSON dict over the WebSocket."""
        if self._ws is None:
            return
        try:
            await self._ws.send(json.dumps(data))
        except websockets.exceptions.ConnectionClosed:
            self._connected = False
        except Exception as exc:
            tprint(f"[WsRelay] send failed: {exc}")
            self._connected = False

    # ── Receive (called from UI thread, drains inbound queue) ────────

    def pop_messages(self) -> List[Dict[str, Any]]:
        """Drain all available messages from the inbound queue."""
        drained: List[Dict[str, Any]] = []
        while True:
            try:
                drained.append(self._inbound.get_nowait())
            except queue.Empty:
                break
        return drained
