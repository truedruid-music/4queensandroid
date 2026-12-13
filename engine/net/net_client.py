"""Async websocket client adapter for multiplayer mode."""
from __future__ import annotations

import asyncio
import queue
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional

from net.protocol import Envelope, decode_message, encode_message

try:
    import websockets
except ImportError as exc:
    websockets = None
    _IMPORT_ERROR = exc
else:
    _IMPORT_ERROR = None


@dataclass
class ClientConfig:
    ws_url: str
    player_id: str
    token: str
    deck_id: str


class MultiplayerNetClient:
    def __init__(self):
        self.config: Optional[ClientConfig] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._ws = None
        self._inbound: "queue.Queue[Dict[str, Any]]" = queue.Queue()
        self._running = False

    def start(self, config: ClientConfig) -> None:
        if websockets is None:
            raise RuntimeError("Install websockets package first.") from _IMPORT_ERROR
        self.config = config
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._loop is not None:
            self._loop.call_soon_threadsafe(lambda: None)

    def _run_loop(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._main())

    async def _main(self) -> None:
        assert self.config is not None
        try:
            async with websockets.connect(self.config.ws_url) as ws:
                self._ws = ws

                # ── Card DB hash handshake ──
                # Wait for server to send card_db_hash, then verify and respond.
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=10.0)
                except asyncio.TimeoutError:
                    self._inbound.put({
                        "type": "error",
                        "payload": {
                            "code": "hash_timeout",
                            "message": "Server did not send card database hash within 10s.",
                            "recoverable": True,
                        },
                    })
                    return

                msg = decode_message(raw)
                if msg.get("type") == "card_db_hash":
                    # Multi-set bundle hash: covers every loaded set file.
                    from net.card_db_loader import compute_sets_bundle_hash
                    client_hash = compute_sets_bundle_hash()
                    server_hash = msg["payload"].get("hash", "")
                    match = (client_hash == server_hash)
                    await self._send("card_db_hash_ack", {
                        "match": match,
                        "client_hash": client_hash,
                    })
                    if not match:
                        self._inbound.put({
                            "type": "error",
                            "payload": {
                                "code": "card_db_mismatch",
                                "message": "Your card database version doesn't match the server. Please update your game to play online.",
                                "recoverable": False,
                            },
                        })
                        return
                else:
                    # Server didn't send hash first — unexpected
                    self._inbound.put(msg)

                await self._send_enqueue()
                while self._running:
                    raw = await ws.recv()
                    msg = decode_message(raw)
                    self._inbound.put(msg)
        except Exception as exc:
            self._inbound.put(
                {
                    "type": "error",
                    "payload": {"code": "connection_failure", "message": str(exc), "recoverable": True},
                }
            )
        finally:
            self._ws = None

    async def _send(self, msg_type: str, payload: Dict[str, Any], *, match_id: Optional[str] = None, state_version: Optional[int] = None):
        if self._ws is None:
            return
        envelope = Envelope(
            message_type=msg_type,
            payload=payload,
            match_id=match_id,
            state_version=state_version,
            sender=self.config.player_id if self.config else None,
        )
        await self._ws.send(encode_message(envelope))

    def _extract_deck_cards(self, deck_id: str) -> list:
        """Extract card numbers+quantities from local player_decks.xml.

        Returns a list of {"card_number": int, "quantity": int} dicts.
        """
        try:
            from lxml import etree
            import game_assets
            for decks_data in [game_assets.read_player_decks_xml(), game_assets.default_decks_bytes()]:
                parsed = etree.fromstring(decks_data)
                deck_nodes = parsed.xpath(f"//deck[@player_id='1' and @deck_id='{deck_id}']")
                if deck_nodes:
                    cards = []
                    for iCard in deck_nodes[0].xpath('card'):
                        card_number = int(iCard.get('card_number', 0))
                        quantity = int(iCard.get('quantity', 1))
                        if card_number > 0:
                            cards.append({"card_number": card_number, "quantity": quantity})
                    return cards
        except Exception as e:
            print(f"[NetClient] Failed to extract deck cards: {e}")
        return []

    async def _send_enqueue(self):
        assert self.config is not None
        # Read the player's equipped icon to share with the opponent.
        current_icon = ""
        try:
            from card_economy import load_player_progress
            progress = load_player_progress()
            current_icon = progress.get("current_icon", "") or ""
            print(f"[EnqueueDiag] current_icon={current_icon!r}, progress_keys={list(progress.keys())}")
            print(f"[EnqueueDiag] deck_id={self.config.deck_id}, player_id={self.config.player_id}")
        except Exception as e:
            print(f"[EnqueueDiag] EXCEPTION reading icon: {e}")
            import traceback
            traceback.print_exc()
        # Extract the deck's card composition so the opponent can build it
        # without reading our local player_decks.xml.
        deck_cards = self._extract_deck_cards(self.config.deck_id)
        await self._send(
            "enqueue",
            {
                "player_id": self.config.player_id,
                "token": self.config.token,
                "deck_id": self.config.deck_id,
                "current_icon": current_icon,
                "deck_cards": deck_cards,
            },
        )

    # ── Relay-model sends ────────────────────────────────────────────

    def send_state_push(
        self, match_id: str, msg_id: int, snapshot: Dict,
        opponent_action: Optional[Dict] = None,
        turn_started_at: Optional[float] = None,
        fingerprint: str = "",
        last_applied_msg_id: int = 0,
    ):
        """Push authoritative snapshot to server for relay to opponent."""
        if self._loop is None or self.config is None:
            return
        payload: Dict[str, Any] = {
            "msg_id": msg_id,
            "snapshot": snapshot,
        }
        if opponent_action is not None:
            payload["opponent_action"] = opponent_action
        if turn_started_at is not None:
            payload["turn_started_at"] = turn_started_at
        if fingerprint:
            payload["fingerprint"] = fingerprint
            payload["last_applied_msg_id"] = last_applied_msg_id
        asyncio.run_coroutine_threadsafe(
            self._send("state_push", payload, match_id=match_id),
            self._loop,
        )

    def send_heartbeat(
        self, match_id: str, last_applied_msg_id: int,
        fingerprint: str, fingerprint_engine_pov: Optional[Dict] = None,
        client_version: str = "",
    ):
        """Send periodic heartbeat for state corruption detection."""
        if self._loop is None or self.config is None:
            return
        payload: Dict[str, Any] = {
            "last_applied_msg_id": last_applied_msg_id,
            "fingerprint": fingerprint,
            "wall_clock": time.time(),
        }
        if fingerprint_engine_pov is not None:
            payload["fingerprint_engine_pov"] = fingerprint_engine_pov
        if client_version:
            payload["client_version"] = client_version
        asyncio.run_coroutine_threadsafe(
            self._send("heartbeat", payload, match_id=match_id),
            self._loop,
        )

    def send_match_end(
        self, match_id: str, winner_id: str, loser_id: str,
        winner_elo: int, loser_elo: int, reason: str = "standard_victory",
    ):
        """Report match end to server for ELO calculation."""
        if self._loop is None or self.config is None:
            return
        asyncio.run_coroutine_threadsafe(
            self._send("match_end", {
                "winner_player_id": winner_id,
                "loser_player_id": loser_id,
                "winner_elo": winner_elo,
                "loser_elo": loser_elo,
                "reason": reason,
            }, match_id=match_id),
            self._loop,
        )

    # ── Legacy sends (kept for transition compatibility) ────────────

    def send_join(self, match_id: str):
        """DEPRECATED in relay model.  Joining is implicit via enqueue+match_found."""
        pass

    def send_action(self, match_id: str, action: Dict[str, Any], expected_state_version: int):
        """DEPRECATED in relay model.  Use send_state_push instead."""
        pass

    def request_snapshot(self, match_id: str):
        """DEPRECATED in relay model.  Snapshots arrive via server-forwarded state_pushes."""
        pass

    def send_dequeue(self):
        """Request removal from the matchmaking queue."""
        if self._loop is None or self.config is None:
            return
        asyncio.run_coroutine_threadsafe(
            self._send(
                "dequeue",
                {
                    "player_id": self.config.player_id,
                    "token": self.config.token,
                },
            ),
            self._loop,
        )

    def send_decline_match(self, match_id: str):
        """Decline a found match; the other player will be re-queued."""
        if self._loop is None or self.config is None:
            return
        asyncio.run_coroutine_threadsafe(
            self._send(
                "decline_match",
                {
                    "player_id": self.config.player_id,
                    "token": self.config.token,
                    "match_id": match_id,
                },
            ),
            self._loop,
        )

    def send_mulligan_response(self, match_id: str, keep_hand: bool):
        """Send mulligan decision (keep or mulligan) to the server."""
        if self._loop is None or self.config is None:
            return
        asyncio.run_coroutine_threadsafe(
            self._send("mulligan_response", {
                "player_id": self.config.player_id,
                "match_id": match_id,
                "keep_hand": keep_hand,
            }, match_id=match_id),
            self._loop,
        )

    def send_prompt_response(self, match_id: str, *, choice: Optional[str] = None, chosen_cards: Optional[list] = None, state_version: int = 0):
        """Send a modal prompt response back to the server.

        Args:
            match_id: The active match ID.
            choice: Selected option string (for modal_choice, view_cards_with_question).
            chosen_cards: List of card_ingame_identifiers (for pick_x_cards, order_cards).
            state_version: The state_version from the prompt message (for version validation).
        """
        if self._loop is None or self.config is None:
            return
        payload = {
            "player_id": self.config.player_id,
            "match_id": match_id,
        }
        if choice is not None:
            payload["choice"] = choice
        if chosen_cards is not None:
            payload["chosen_cards"] = chosen_cards
        asyncio.run_coroutine_threadsafe(
            self._send("prompt_response", payload, match_id=match_id, state_version=state_version),
            self._loop,
        )

    def request_active_players(self):
        """Request the active player count from the server."""
        if self._loop is None or self.config is None:
            return
        asyncio.run_coroutine_threadsafe(
            self._send("get_active_players", {}),
            self._loop,
        )

    def request_ladder(self, top_n: int = 20):
        """Request the top-N ladder from the server."""
        if self._loop is None or self.config is None:
            return
        asyncio.run_coroutine_threadsafe(
            self._send("ladder_request", {"top_n": top_n}),
            self._loop,
        )

    def send_set_display_name(self, display_name: str):
        """Update the player's display name on the server."""
        if self._loop is None or self.config is None:
            return
        asyncio.run_coroutine_threadsafe(
            self._send("set_display_name", {
                "player_id": self.config.player_id,
                "display_name": display_name,
            }),
            self._loop,
        )

    def request_profile(self):
        """Request the player's own profile (ELO, stats, display name)."""
        if self._loop is None or self.config is None:
            return
        asyncio.run_coroutine_threadsafe(
            self._send("get_profile", {"player_id": self.config.player_id}),
            self._loop,
        )

    def pop_messages(self):
        drained = []
        while True:
            try:
                drained.append(self._inbound.get_nowait())
            except queue.Empty:
                break
        return drained

