"""HTTP relay server for local testing — pure Python, no external dependencies.

Provides the same API as relay-server/relay.ts but runs on standard Python
with a JSON file for persistence. Use this for local testing; deploy the
Deno version (relay-server/relay.ts) to Deno Deploy for production.

Usage:
    python net/http_relay.py

Listens on http://localhost:8080
"""
from __future__ import annotations

try:
    from debug_log import tprint
except ImportError:
    from engine.debug_log import tprint

import json
import os
import hashlib
import time
import uuid
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from typing import Any


# ── Configuration ─────────────────────────────────────────────────────

HOST = "0.0.0.0"
PORT = 8080
DATA_FILE = "relay_data.json"
CARD_DB_HASH = ""  # Set if card_db.xml is available

# Game version (single source of truth — keep in sync with version.py)
LATEST_VERSION = "0.0.85"
# EXE hash — computed from the built 4Queens.exe by package_builder.py.
# When non-empty, the relay rejects enqueue attempts whose client-reported
# hash doesn't match, preventing tampered clients from playing online.
EXE_HASH = "sha256:cd9ee1e336e425067e61bb07fe5b75d3c4fce90e3b32c8db4a3713bebb1800c7"
UPDATE_URL = "https://itch.io/4queens"

# ── In-memory storage ────────────────────────────────────────────────

# We use a single dict and save to JSON periodically.
# Keys:
#   queue: list of player_ids
#   enqueue_data[player_id]: EnqueuePayload
#   queued_player[player_id]: True
#   match[match_id]: MatchInfo
#   player_match[player_id]: match_id
#   state[match_id][msg_id]: StateMessage
#   mulligan[match_id][player_id]: mulligan decision
#   mulligan_complete[match_id]: True
#   player[player_id]: PlayerProfile
#   active[player_id]: timestamp
#   result[player_id]: match result
#   cancellation[player_id]: cancellation info
#   last_msg[match_id]: last msg_id

store: dict = {}
_last_save = time.time()
SAVE_INTERVAL = 10  # save every 10 seconds if dirty

def _save_store():
    global _last_save
    try:
        with open(DATA_FILE, "w") as f:
            json.dump(store, f, indent=1)
        _last_save = time.time()
    except Exception:
        pass

def _load_store():
    global store
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE) as f:
                store = json.load(f)
        except Exception:
            store = {}
    else:
        store = {}

_ensure = lambda d, k: d.setdefault(k, [] if k == "queue" else {})

# ── ELO (lightweight) ────────────────────────────────────────────────

DEFAULT_ELO = 1500
K_NEWBIE = 60
K_ESTABLISHED = 32
ESTABLISHED = 20

def _calc_elo(winner_rating, loser_rating, winner_games, loser_games):
    kw = K_NEWBIE if winner_games < ESTABLISHED else K_ESTABLISHED
    kl = K_NEWBIE if loser_games < ESTABLISHED else K_ESTABLISHED
    ew = 1 / (1 + 10 ** ((loser_rating - winner_rating) / 400))
    el = 1 / (1 + 10 ** ((winner_rating - loser_rating) / 400))
    return round(kw * (1 - ew)), round(kl * (0 - el))

# ── Default profile ──────────────────────────────────────────────────

def _default_profile(display_name=""):
    return {
        "display_name": display_name or "",
        "created_at": time.time(),
        "last_activity": time.time(),
        "ranked": {
            "elo_rating": DEFAULT_ELO, "games_played": 0,
            "games_won": 0, "games_lost": 0, "current_streak": "",
            "longest_streak": 0, "highest_elo": DEFAULT_ELO,
            "lowest_elo": DEFAULT_ELO, "elo_history": [],
        },
        "unranked": {"games_played": 0, "games_won": 0, "games_lost": 0},
    }

def _get_or_create_player(player_id, display_name=""):
    players = _ensure(store, "players")
    if player_id not in players:
        players[player_id] = _default_profile(display_name or f"Player_{player_id[:6]}")
    return players[player_id]

def _update_streak(profile, result):
    cur = profile["ranked"]["current_streak"]
    if cur.startswith(result):
        count = int(cur[1:]) + 1
    else:
        count = 1
    profile["ranked"]["current_streak"] = f"{result}{count}"
    c = int(profile["ranked"]["current_streak"][1:])
    profile["ranked"]["longest_streak"] = max(profile["ranked"]["longest_streak"], c)

# ── HTTP Handler ─────────────────────────────────────────────────────

class RelayHandler(BaseHTTPRequestHandler):
    """Single-class HTTP handler for the relay API."""

    def log_message(self, format, *args):
        # Suppress default logging (too noisy)
        pass

    def _send_json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_error(self, message, status=400):
        self._send_json({"error": message}, status)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    # ── Routing ────────────────────────────────────────────────────

    def do_OPTIONS(self):
        self._send_json({}, 204)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)

        if path == "/hash":
            return self._send_json({"hash": CARD_DB_HASH})

        if path.startswith("/poll_queue/"):
            return self._handle_poll_queue(
                path.split("/poll_queue/")[1],
                params.get("token", [""])[0],
            )

        if path.startswith("/poll_cancellation/"):
            return self._handle_poll_cancellation(
                path.split("/poll_cancellation/")[1],
                params.get("token", [""])[0],
            )

        if path.startswith("/poll/"):
            match_id = path.split("/poll/")[1]
            since = int(params.get("since", [0])[0])
            return self._handle_poll_match(match_id, since)

        if path.startswith("/poll_result/"):
            return self._handle_poll_result(path.split("/poll_result/")[1])

        if path.startswith("/poll_mulligan/"):
            return self._handle_poll_mulligan(path.split("/poll_mulligan/")[1])

        if path == "/active_players":
            return self._handle_active_players()

        if path == "/ladder":
            top_n = int(params.get("top_n", [20])[0])
            return self._handle_ladder(top_n)

        if path.startswith("/profile/"):
            return self._handle_profile(path.split("/profile/")[1])

        if path == "/latest_version":
            return self._handle_latest_version(params)

        self._send_error("Not found", 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        body = self._read_body()

        if path == "/enqueue":
            return self._handle_enqueue(body)

        if path == "/dequeue":
            return self._handle_dequeue(body)

        if path == "/accept_match":
            return self._handle_accept_match(body)

        if path == "/decline_match":
            return self._handle_decline_match(body)

        if path.startswith("/push/"):
            return self._handle_push_state(path.split("/push/")[1], body)

        if path == "/mulligan_response":
            return self._handle_mulligan_response(body)

        if path == "/match_end":
            return self._handle_match_end(body)

        if path == "/set_display_name":
            return self._handle_set_display_name(body)

        if path == "/heartbeat":
            return self._send_json({"ok": True})

        self._send_error("Not found", 404)

    # ── Enqueue / Queue ────────────────────────────────────────────

    def _handle_enqueue(self, body):
        player_id = body.get("player_id", "")
        token = body.get("token", "")
        if not player_id or not token:
            return self._send_error("Missing player_id or token")

        # ── EXE hash check (anti-tamper) ──
        if EXE_HASH and body.get("exe_hash") and body["exe_hash"] != EXE_HASH:
            return self._send_error("invalid_client", 403)

        _get_or_create_player(player_id, body.get("display_name", ""))

        # Check if already in a match
        p_match = _ensure(store, "player_match")
        if player_id in p_match:
            return self._send_error("Already in a match", 409)

        # Check if already queued
        queued = _ensure(store, "queued_player")
        if player_id in queued:
            return self._send_json({"queued": True, "queue_size": len(_ensure(store, "queue"))})

        queue = _ensure(store, "queue")
        enq_data = _ensure(store, "enqueue_data")

        if queue:
            # Match with first in queue
            opponent_id = queue.pop(0)
            opp_data = enq_data.pop(opponent_id, {})
            queued.pop(opponent_id, None)

            # Version check: only match players on the same version
            client_version = body.get("version", "")
            opp_version = opp_data.get("version", "")
            if client_version and opp_version and client_version != opp_version:
                # Version mismatch — put opponent back in queue, keep looking
                queue.insert(0, opponent_id)
                queued[opponent_id] = True
                enq_data[opponent_id] = opp_data
                # Fall through to queuing this player as well
                queue.append(player_id)
                queued[player_id] = True
                enq_data[player_id] = body
                _ensure(store, "active")[player_id] = time.time()
                _save_store()
                return self._send_json({"queued": True, "queue_size": len(queue)})

            match_id = uuid.uuid4().hex
            rng_seed = int(time.time() * 1000) % 1000000
            sorted_ids = sorted([player_id, opponent_id])
            is_a = sorted_ids[0] == player_id
            pA = body if is_a else opp_data
            pB = opp_data if is_a else body

            match_info = {
                "match_id": match_id,
                "player_a_id": sorted_ids[0],
                "player_b_id": sorted_ids[1],
                "deck_id_a": pA.get("deck_id", "001"),
                "deck_id_b": pB.get("deck_id", "001"),
                "deck_cards_a": pA.get("deck_cards", []),
                "deck_cards_b": pB.get("deck_cards", []),
                "current_icon_a": pA.get("current_icon", ""),
                "current_icon_b": pB.get("current_icon", ""),
                "rng_seed": rng_seed,
                "created_at": time.time(),
                "acceptance_state": "pending",
                "accepted_player_ids": [],
                "expires_at": time.time() + 15,
                "enqueue_data_a": dict(pA),
                "enqueue_data_b": dict(pB),
            }
            _ensure(store, "matches")[match_id] = match_info
            p_match[sorted_ids[0]] = match_id
            p_match[sorted_ids[1]] = match_id
            _ensure(store, "active")[sorted_ids[0]] = time.time()
            _ensure(store, "active")[sorted_ids[1]] = time.time()
            _save_store()

            return self._send_json(self._match_payload(match_info, player_id))

        # Queue
        queue.append(player_id)
        queued[player_id] = True
        enq_data[player_id] = body
        _ensure(store, "active")[player_id] = time.time()
        _save_store()
        return self._send_json({"queued": True, "queue_size": len(queue)})

    def _match_payload(self, match, player_id):
        """Build the same proposal/match payload as the Deno relay."""
        is_a = match["player_a_id"] == player_id
        opponent = match["enqueue_data_b"] if is_a else match["enqueue_data_a"]
        return {
            "status": "pending_acceptance" if match.get("acceptance_state") == "pending" else "matched",
            "matched": match.get("acceptance_state") == "matched",
            "match_id": match["match_id"],
            "expires_at": match.get("expires_at", time.time() + 15),
            "accepted": player_id in match.get("accepted_player_ids", []),
            "seat": 1 if is_a else 2,
            "rng_seed": match["rng_seed"],
            "player_id": player_id,
            "opponent_player_id": match["player_b_id"] if is_a else match["player_a_id"],
            "opponent_deck_id": opponent.get("deck_id", "001"),
            "opponent_deck_cards": opponent.get("deck_cards", []),
            "opponent_icon_id": opponent.get("current_icon", ""),
            "player_ids_sorted": [match["player_a_id"], match["player_b_id"]],
        }

    def _requeue_player(self, player_id, enqueue_data):
        queue = _ensure(store, "queue")
        if player_id not in queue:
            queue.insert(0, player_id)
        _ensure(store, "queued_player")[player_id] = True
        _ensure(store, "enqueue_data")[player_id] = dict(enqueue_data)
        _ensure(store, "active")[player_id] = time.time()

    def _clear_pending_match(self, match_id, match):
        _ensure(store, "matches").pop(match_id, None)
        _ensure(store, "player_match").pop(match["player_a_id"], None)
        _ensure(store, "player_match").pop(match["player_b_id"], None)

    def _expire_pending_match(self, match_id, match):
        accepted = match.get("accepted_player_ids", [])
        self._clear_pending_match(match_id, match)
        if len(accepted) == 1:
            accepted_id = accepted[0]
            data = match["enqueue_data_a"] if accepted_id == match["player_a_id"] else match["enqueue_data_b"]
            self._requeue_player(accepted_id, data)
        for player_id in (match["player_a_id"], match["player_b_id"]):
            if player_id not in accepted:
                data = match["enqueue_data_a"] if player_id == match["player_a_id"] else match["enqueue_data_b"]
                _ensure(store, "cancellation")[player_id] = {
                    "match_id": match_id, "reason": "match_offer_expired",
                    "token": data.get("token", ""),
                }
        _save_store()

    def _handle_poll_queue(self, player_id, token=""):
        if not token:
            return self._send_error("Missing token", 401)
        queued_data = _ensure(store, "enqueue_data").get(player_id)
        if queued_data and queued_data.get("token") != token:
            return self._send_error("Unauthorized queue status", 403)
        p_match = _ensure(store, "player_match")
        if player_id in p_match:
            match_id = p_match[player_id]
            match = _ensure(store, "matches").get(match_id)
            if match:
                participant_data = match["enqueue_data_a"] if match["player_a_id"] == player_id else match["enqueue_data_b"]
                if player_id not in (match["player_a_id"], match["player_b_id"]) or participant_data.get("token") != token:
                    return self._send_error("Unauthorized queue status", 403)
                if match.get("acceptance_state") == "pending" and time.time() >= match.get("expires_at", 0):
                    self._expire_pending_match(match_id, match)
                    return self._send_json({"queued": False, "matched": False})
                return self._send_json(self._match_payload(match, player_id))

        queued = _ensure(store, "queued_player")
        return self._send_json({"queued": player_id in queued, "matched": False})

    def _handle_dequeue(self, body):
        player_id = body.get("player_id", "")
        if not player_id:
            return self._send_error("Missing player_id")
        p_match = _ensure(store, "player_match")
        pending_id = p_match.get(player_id)
        pending = _ensure(store, "matches").get(pending_id) if pending_id else None
        if pending and pending.get("acceptance_state") == "pending":
            player_data = pending["enqueue_data_a"] if pending["player_a_id"] == player_id else pending["enqueue_data_b"]
            if player_data.get("token") != body.get("token"):
                return self._send_error("Unauthorized queue action", 403)
            # Leaving the multiplayer screen is treated as abandoning the
            # pending offer. There is no in-modal cancel after acceptance,
            # but this prevents a stale player_match from trapping the user.
            other_id = pending["player_b_id"] if pending["player_a_id"] == player_id else pending["player_a_id"]
            other_data = pending["enqueue_data_a"] if other_id == pending["player_a_id"] else pending["enqueue_data_b"]
            self._clear_pending_match(pending_id, pending)
            self._requeue_player(other_id, other_data)
            _ensure(store, "cancellation")[other_id] = {
                "match_id": pending_id, "reason": "opponent_left",
                "token": other_data.get("token", ""),
            }
            _save_store()
            return self._send_json({"removed": True})
        if pending and pending.get("acceptance_state") == "matched":
            player_data = pending["enqueue_data_a"] if pending["player_a_id"] == player_id else pending["enqueue_data_b"]
            if player_data.get("token") != body.get("token"):
                return self._send_error("Unauthorized queue action", 403)
            other_id = pending["player_b_id"] if pending["player_a_id"] == player_id else pending["player_a_id"]
            other_data = pending["enqueue_data_a"] if other_id == pending["player_a_id"] else pending["enqueue_data_b"]
            self._clear_pending_match(pending_id, pending)
            self._requeue_player(other_id, other_data)
            _ensure(store, "cancellation")[other_id] = {
                "match_id": pending_id, "reason": "opponent_left",
                "token": other_data.get("token", ""),
            }
            _save_store()
            return self._send_json({"removed": True})

        queued_data = _ensure(store, "enqueue_data").get(player_id)
        if queued_data and queued_data.get("token") != body.get("token"):
            return self._send_error("Unauthorized queue action", 403)
        queue = _ensure(store, "queue")
        if player_id in queue:
            queue.remove(player_id)
        _ensure(store, "queued_player").pop(player_id, None)
        _ensure(store, "enqueue_data").pop(player_id, None)
        _save_store()
        return self._send_json({"removed": True})

    def _handle_accept_match(self, body):
        player_id = body.get("player_id", "")
        match_id = body.get("match_id", "")
        if not player_id or not match_id:
            return self._send_error("Missing player_id or match_id")
        match = _ensure(store, "matches").get(match_id)
        if not match:
            return self._send_error("Match offer not found", 404)
        player_data = match["enqueue_data_a"] if match["player_a_id"] == player_id else match["enqueue_data_b"]
        if player_data.get("token") != body.get("token"):
            return self._send_error("Unauthorized match action", 403)
        if player_id not in (match["player_a_id"], match["player_b_id"]):
            return self._send_error("Not a match participant", 403)
        if time.time() >= match.get("expires_at", 0):
            self._expire_pending_match(match_id, match)
            return self._send_error("Match offer expired", 409)
        accepted = match.setdefault("accepted_player_ids", [])
        if player_id not in accepted:
            accepted.append(player_id)
        if len(accepted) == 2:
            match["acceptance_state"] = "matched"
        _save_store()
        return self._send_json(self._match_payload(match, player_id))

    def _handle_decline_match(self, body):
        player_id = body.get("player_id", "")
        match_id = body.get("match_id", "")
        if not player_id or not match_id:
            return self._send_error("Missing player_id or match_id")
        match = _ensure(store, "matches").get(match_id)
        if not match:
            return self._send_error("Match not found", 404)
        player_data = match["enqueue_data_a"] if match["player_a_id"] == player_id else match["enqueue_data_b"]
        if player_data.get("token") != body.get("token"):
            return self._send_error("Unauthorized match action", 403)
        if player_id not in (match["player_a_id"], match["player_b_id"]):
            return self._send_error("Not a match participant", 403)
        if match.get("acceptance_state") == "matched":
            return self._send_error("Match already accepted", 409)

        other_id = match["player_b_id"] if match["player_a_id"] == player_id else match["player_a_id"]
        other_data = match["enqueue_data_a"] if other_id == match["player_a_id"] else match["enqueue_data_b"]
        self._clear_pending_match(match_id, match)
        self._requeue_player(other_id, other_data)
        _ensure(store, "cancellation")[other_id] = {
            "match_id": match_id, "reason": "opponent_declined",
            "token": other_data.get("token", ""),
        }
        _save_store()
        return self._send_json({"declined": True, "match_id": match_id})

    # ── State relay ────────────────────────────────────────────────

    def _handle_push_state(self, match_id, body):
        # Handle chat_emoji messages separately from state pushes
        if body.get("type") == "chat_emoji":
            return self._handle_chat_emoji(match_id, body)

        msg_id = body.get("msg_id")
        if msg_id is None or not body.get("snapshot"):
            return self._send_error("Missing msg_id or snapshot")
        if match_id not in _ensure(store, "matches"):
            return self._send_error("Match not found", 404)

        states = _ensure(_ensure(store, "state"), match_id)
        states[str(msg_id)] = {
            "msg_id": msg_id,
            "snapshot": body["snapshot"],
            "opponent_action": body.get("opponent_action"),
            "turn_started_at": body.get("turn_started_at"),
            "player_id": body.get("player_id", ""),
        }
        if body.get("player_id"):
            _ensure(store, "active")[body["player_id"]] = time.time()
        _ensure(store, "last_msg")[match_id] = msg_id
        return self._send_json({"ok": True, "msg_id": msg_id})

    def _handle_poll_match(self, match_id, since):
        states = _ensure(store, "state").get(match_id, {})
        messages = []
        for key in sorted(states.keys(), key=lambda k: int(k)):
            msg = states[key]
            if msg["msg_id"] > since:
                messages.append(msg)
        return self._send_json({"messages": messages})

    # ── Mulligan ───────────────────────────────────────────────────

    def _handle_mulligan_response(self, body):
        player_id = body.get("player_id", "")
        match_id = body.get("match_id", "")
        keep_hand = body.get("keep_hand", True)
        if not player_id or not match_id:
            return self._send_error("Missing player_id or match_id")

        mulligans = _ensure(_ensure(store, "mulligan"), match_id)
        keep = bool(keep_hand)
        mulligans[player_id] = {"player_id": player_id, "keep_hand": keep}

        match = _ensure(store, "matches").get(match_id)
        if match:
            a_id = match["player_a_id"]
            b_id = match["player_b_id"]
            # Only signal mulligan_complete when BOTH players have keep_hand=True.
            # A mulligan decision (keep_hand=False) does NOT count as resolved.
            if a_id in mulligans and b_id in mulligans:
                a_dec = mulligans.get(a_id, {})
                b_dec = mulligans.get(b_id, {})
                if a_dec.get("keep_hand") and b_dec.get("keep_hand"):
                    _ensure(store, "mulligan_complete")[match_id] = True
        _save_store()
        return self._send_json({"ok": True})

    def _handle_poll_mulligan(self, match_id):
        complete = match_id in _ensure(store, "mulligan_complete")
        mulligans = _ensure(store, "mulligan").get(match_id, {})
        match = _ensure(store, "matches").get(match_id, {})
        a_id = match.get("player_a_id", "")
        b_id = match.get("player_b_id", "")
        return self._send_json({
            "complete": complete,
            "player_a_resolved": a_id in mulligans,
            "player_b_resolved": b_id in mulligans,
        })

    # ── Match end / ELO ────────────────────────────────────────────

    def _handle_chat_emoji(self, match_id, body):
        """Handle a chat emoji message relay.

        Stores the emoji as a special state message so the opponent
        can poll and display it via the standard /poll/ endpoint.
        """
        if match_id not in _ensure(store, "matches"):
            return self._send_error("Match not found", 404)

        emoji_id = body.get("emoji_id", "")
        player_id = body.get("player_id", "")
        if not emoji_id:
            return self._send_error("Missing emoji_id")

        msg_id = int(time.time() * 1000)
        states = _ensure(_ensure(store, "state"), match_id)
        states[str(msg_id)] = {
            "msg_id": msg_id,
            "snapshot": {"_pending_chat_emoji": emoji_id},
            "player_id": player_id,
        }
        if player_id:
            _ensure(store, "active")[player_id] = time.time()
        _ensure(store, "last_msg")[match_id] = msg_id

        return self._send_json({"ok": True})

    def _handle_match_end(self, body):
        winner_id = body.get("winner_player_id", "")
        loser_id = body.get("loser_player_id", "")
        if not winner_id or not loser_id:
            return self._send_error("Missing winner_player_id or loser_player_id")

        winner = _get_or_create_player(winner_id)
        loser = _get_or_create_player(loser_id)

        w_r = winner["ranked"]["elo_rating"]
        l_r = loser["ranked"]["elo_rating"]
        w_g = winner["ranked"]["games_played"]
        l_g = loser["ranked"]["games_played"]

        wd, ld = _calc_elo(w_r, l_r, w_g, l_g)

        winner["ranked"]["elo_rating"] = w_r + wd
        winner["ranked"]["games_played"] += 1
        winner["ranked"]["games_won"] += 1
        winner["ranked"]["highest_elo"] = max(winner["ranked"]["highest_elo"], winner["ranked"]["elo_rating"])
        _update_streak(winner, "W")
        winner["ranked"]["elo_history"].append({"delta": wd, "opponent_id": loser_id, "timestamp": time.time(), "result": "win"})
        if len(winner["ranked"]["elo_history"]) > 10:
            winner["ranked"]["elo_history"] = winner["ranked"]["elo_history"][-10:]

        loser["ranked"]["elo_rating"] = l_r + ld
        loser["ranked"]["games_played"] += 1
        loser["ranked"]["games_lost"] += 1
        loser["ranked"]["lowest_elo"] = min(loser["ranked"]["lowest_elo"], loser["ranked"]["elo_rating"])
        _update_streak(loser, "L")
        loser["ranked"]["elo_history"].append({"delta": ld, "opponent_id": winner_id, "timestamp": time.time(), "result": "loss"})
        if len(loser["ranked"]["elo_history"]) > 10:
            loser["ranked"]["elo_history"] = loser["ranked"]["elo_history"][-10:]

        _save_store()

        results = _ensure(store, "results")
        results[winner_id] = {
            "winner_player_id": winner_id, "loser_player_id": loser_id,
            "winner_delta": wd, "loser_delta": ld,
            "you_win": True, "elo_delta": wd,
            "winner_elo": winner["ranked"]["elo_rating"],
            "loser_elo": loser["ranked"]["elo_rating"],
            "rank_info": {"elo": winner["ranked"]["elo_rating"], "wins": winner["ranked"]["games_won"], "losses": winner["ranked"]["games_lost"]},
        }
        results[loser_id] = {
            "winner_player_id": winner_id, "loser_player_id": loser_id,
            "winner_delta": wd, "loser_delta": ld,
            "you_win": False, "elo_delta": ld,
            "winner_elo": winner["ranked"]["elo_rating"],
            "loser_elo": loser["ranked"]["elo_rating"],
            "rank_info": {"elo": loser["ranked"]["elo_rating"], "wins": loser["ranked"]["games_won"], "losses": loser["ranked"]["games_lost"]},
        }

        # Cleanup match
        _ensure(store, "matches").pop(body.get("match_id", ""), None)
        _ensure(store, "player_match").pop(winner_id, None)
        _ensure(store, "player_match").pop(loser_id, None)
        _save_store()

        return self._send_json({"ok": True, "winner_delta": wd, "loser_delta": ld})

    def _handle_poll_result(self, player_id):
        result = _ensure(store, "results").get(player_id, {})
        return self._send_json(result)

    # ── Profile / Ladder / Active ──────────────────────────────────

    def _handle_set_display_name(self, body):
        player_id = body.get("player_id", "")
        name = body.get("display_name", "")
        if not player_id or not name:
            return self._send_error("Missing player_id or display_name")
        profile = _get_or_create_player(player_id)
        profile["display_name"] = name
        _save_store()
        return self._send_json({"display_name": name})

    def _handle_profile(self, player_id):
        profile = _get_or_create_player(player_id)
        return self._send_json({
            "player_id": player_id,
            "display_name": profile["display_name"],
            "elo": profile["ranked"]["elo_rating"],
            "wins": profile["ranked"]["games_won"],
            "losses": profile["ranked"]["games_lost"],
            "games_played": profile["ranked"]["games_played"],
            "streak": profile["ranked"]["current_streak"],
        })

    def _handle_active_players(self):
        now = time.time()
        active = _ensure(store, "active")
        count = sum(1 for t in active.values() if now - t <= 900)
        return self._send_json({"count": count, "window_seconds": 900})

    def _handle_ladder(self, top_n):
        players = _ensure(store, "players")
        entries = []
        for pid, p in players.items():
            if p["ranked"]["games_played"] > 0:
                entries.append({
                    "player_id": pid,
                    "display_name": p["display_name"],
                    "elo": p["ranked"]["elo_rating"],
                    "wins": p["ranked"]["games_won"],
                    "losses": p["ranked"]["games_lost"],
                    "games_played": p["ranked"]["games_played"],
                    "streak": p["ranked"]["current_streak"],
                })
        entries.sort(key=lambda e: e["elo"], reverse=True)
        return self._send_json({"ladder": entries[:top_n], "top_n": top_n})

    def _handle_poll_cancellation(self, player_id, token=""):
        if not token:
            return self._send_error("Missing token", 401)
        cancellation = _ensure(store, "cancellation").get(player_id)
        if cancellation and cancellation.get("token") != token:
            return self._send_error("Unauthorized cancellation status", 403)
        cancellation = _ensure(store, "cancellation").pop(player_id, None)
        if cancellation:
            public_cancellation = {
                key: value for key, value in cancellation.items() if key != "token"
            }
            return self._send_json({"cancelled": True, **public_cancellation})
        return self._send_json({"cancelled": False})

    # ── Version handlers ─────────────────────────────────

    def _handle_latest_version(self, params):
        client_version = params.get("v", ["0.0.0"])[0]
        outdated = client_version != LATEST_VERSION
        try:
            cmajor, cminor = [int(x) for x in client_version.split(".")[:2]]
            smajor, sminor = [int(x) for x in LATEST_VERSION.split(".")[:2]]
            critical = smajor > cmajor or (smajor == cmajor and (sminor or 0) > (cminor or 0) + 1)
        except (ValueError, IndexError):
            critical = False
        return self._send_json({
            "latest_version": LATEST_VERSION,
            "current_version": client_version,
            "outdated": outdated,
            "critical": critical,
            "update_url": UPDATE_URL,
        })


# ── Main ───────────────────────────────────────────────────────────────

def main():
    _load_store()
    global CARD_DB_HASH
    if not CARD_DB_HASH:
        try:
            from net.card_db_loader import compute_sets_bundle_hash
            CARD_DB_HASH = compute_sets_bundle_hash()
        except Exception as exc:
            tprint(f"[Relay] Could not compute card DB bundle hash: {exc}")
    server = HTTPServer((HOST, PORT), RelayHandler)
    tprint(f"[Relay] Python HTTP relay listening on http://{HOST}:{PORT}")
    tprint(f"[Relay] Data file: {DATA_FILE}")
    tprint(f"[Relay] Card DB bundle hash: {CARD_DB_HASH[:24]}...")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        tprint("\n[Relay] Shutting down...")
        _save_store()
        server.server_close()


if __name__ == "__main__":
    main()
