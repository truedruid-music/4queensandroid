"""Lobby WebSocket client for the Multiplayer screen.

One socket per player while the Multiplayer screen is open. The relay pushes
match offers (direct challenges), match_found and match_cancelled over it, so
the lobby needs no polling. The socket sends a small ping every 25 s to keep
the connection alive through mobile NAT.

Messages arrive in the same {"type", "payload"} shape as RelayClient's queue,
so the screen drains both queues with one handler.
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
from urllib.parse import quote

try:
    import websockets
except ImportError:  # pragma: no cover - websockets is in the APK build
    websockets = None

_PING_INTERVAL = 25.0
_RECONNECT_DELAY = 3.0


class LobbyWsClient:
    """Background lobby socket with reconnect and a pop_messages() queue."""

    def __init__(self) -> None:
        self.server_url = ""
        self.player_id = ""
        self._inbound: "queue.Queue[Dict[str, Any]]" = queue.Queue()
        self._running = False
        self._connected = False
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._ws: Any = None

    # ── lifecycle ──────────────────────────────────────────────────────────
    def connect(self, server_url: str, player_id: str) -> None:
        if websockets is None:
            raise RuntimeError("websockets package is not installed")
        self.stop()
        self.server_url = (server_url or "").rstrip("/")
        self.player_id = player_id or ""
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        ws, self._ws = self._ws, None
        loop = self._loop
        if ws is not None and loop is not None:
            try:
                asyncio.run_coroutine_threadsafe(ws.close(), loop)
            except Exception:
                pass
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)
        self._thread = None
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected

    def pop_messages(self) -> List[Dict[str, Any]]:
        drained: List[Dict[str, Any]] = []
        while True:
            try:
                drained.append(self._inbound.get_nowait())
            except queue.Empty:
                break
        return drained

    # ── background loop ────────────────────────────────────────────────────
    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._main())
        except Exception as exc:
            tprint(f"[lobby_ws] loop ended: {exc}")
        finally:
            self._loop = None
            try:
                loop.close()
            except Exception:
                pass

    def _ws_url(self) -> str:
        base = self.server_url
        base = base.replace("https://", "wss://").replace("http://", "ws://")
        return f"{base}/ws/lobby/{quote(self.player_id, safe='')}"

    async def _main(self) -> None:
        url = self._ws_url()
        connect_kwargs: Dict[str, Any] = {"ping_interval": 20, "ping_timeout": 20}
        if url.startswith("wss://"):
            ssl_ctx = ssl.create_default_context()
            ssl_ctx.check_hostname = False
            ssl_ctx.verify_mode = ssl.CERT_NONE
            connect_kwargs["ssl"] = ssl_ctx

        while self._running:
            ping_task = None
            try:
                async with websockets.connect(url, **connect_kwargs) as ws:
                    self._ws = ws
                    self._connected = True
                    ping_task = asyncio.create_task(self._ping_loop(ws))
                    async for raw in ws:
                        if not self._running:
                            break
                        try:
                            msg = json.loads(raw)
                        except (TypeError, ValueError):
                            continue
                        if isinstance(msg, dict):
                            self._inbound.put(msg)
            except Exception as exc:
                if self._running:
                    tprint(f"[lobby_ws] connection lost: {exc}")
            finally:
                self._connected = False
                self._ws = None
                if ping_task is not None:
                    ping_task.cancel()
            if self._running:
                await asyncio.sleep(_RECONNECT_DELAY)

    async def _ping_loop(self, ws) -> None:
        try:
            while self._running:
                await asyncio.sleep(_PING_INTERVAL)
                await ws.send(json.dumps({"type": "ping"}))
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
