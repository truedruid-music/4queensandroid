"""Multiplayer lobby: pick a deck, queue for ranked, or challenge a Player ID.

Matchmaking runs on the engine's HTTP RelayClient (already present for the
desktop game).  Once a match is found the client is handed to MatchScreen,
which opens the WebSocket game channel.
"""

from __future__ import annotations

try:
    from debug_log import tprint
except ImportError:
    from engine.debug_log import tprint

import configparser
import io
import threading
import time
import traceback
import uuid

from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from app import data, haptics, storage, theme
from app.kit import Chip, Label, ListRow, Panel, PrimaryButton, Title
from app.screens.base import BaseScreen


def _game_version() -> str:
    """Return the shared GAME_VERSION so the phone matches desktop queues."""
    try:
        from engine.version import GAME_VERSION
    except Exception:
        try:
            from version import GAME_VERSION
        except Exception:
            GAME_VERSION = "0.0.0"
    return GAME_VERSION


def _bg(fn) -> None:
    """Run a blocking network call away from the UI thread."""
    def run():
        try:
            fn()
        except Exception:
            traceback.print_exc()

    threading.Thread(target=run, daemon=True).start()


class _Overlay(Widget):
    """Full-screen scrim with a bottom panel; swallows touches below it."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.82)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)
        self._panel = Panel(padding=[dp(16), dp(14)], spacing=dp(8))
        self.add_widget(self._panel)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        self._place_panel()

    def _place_panel(self):
        pass

    def on_touch_down(self, touch):
        super().on_touch_down(touch)
        return True


class MatchOfferSheet(_Overlay):
    """The server's accept/decline offer with a countdown."""

    def __init__(self, *, title: str, message: str, countdown: int,
                 on_accept, on_decline, on_eject=None, **kwargs):
        super().__init__(**kwargs)
        self._on_accept = on_accept
        self._on_decline = on_decline
        self._on_eject = on_eject
        self._locked = False
        self._closed = False
        self._countdown = max(0, int(countdown))
        self._timer = None
        self._panel.add_widget(Label(text="MATCH OFFER", size=theme.FONT_MICRO,
                                     colour=theme.GOLD, size_hint_y=None, height=dp(18)))
        self._panel.add_widget(Title(text=title, size=theme.FONT_HEADING,
                                     size_hint_y=None, height=dp(28), shorten=True))
        self._message = Label(text=message, size=theme.FONT_BODY, colour=theme.MUTED,
                              wrap=True, halign="center", size_hint_y=None, height=dp(54))
        self._panel.add_widget(self._message)
        self._count = Title(text=str(self._countdown), size=theme.FONT_TITLE,
                            size_hint_y=None, height=dp(34), halign="center")
        self._panel.add_widget(self._count)
        row = BoxLayout(orientation="horizontal", size_hint_y=None,
                        height=dp(theme.TAP_PREFERRED + 8), spacing=dp(8))
        self._accept_btn = PrimaryButton(text="ACCEPT", on_tap=lambda _b: self._accept())
        self._decline_btn = PrimaryButton(text="DECLINE", accent=False,
                                          on_tap=lambda _b: self._decline())
        row.add_widget(self._accept_btn)
        row.add_widget(self._decline_btn)
        self._panel.add_widget(row)
        self._timer = Clock.schedule_interval(self._tick, 1.0)

    def _place_panel(self):
        height = min(self.height * 0.46, dp(300))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def _tick(self, _dt):
        if self._closed or self._locked:
            return
        self._countdown -= 1
        if self._countdown <= 0:
            self._finish()
            self._on_decline()
            return
        self._count.text = str(self._countdown)

    def set_waiting(self, text: str = "Waiting for opponent…") -> None:
        self._locked = True
        self._accept_btn.set_text("ACCEPTED")
        # While waiting the player can still leave the offer without closing
        # the app. Use the second button as an eject button.
        self._decline_btn.set_text("EJECT MATCH")
        self._decline_btn.set_accent(True)
        self._count.text = ""
        self._message.text = text

    def _accept(self):
        if self._locked or self._closed:
            return
        self._on_accept()

    def _decline(self):
        if self._closed:
            return
        self._finish()
        if self._locked:
            if self._on_eject is not None:
                self._on_eject()
            return
        self._on_decline()

    def _finish(self):
        self._closed = True
        if self._timer is not None:
            try:
                self._timer.cancel()
            except Exception:
                pass
            self._timer = None

    def dismiss(self):
        self._finish()


class DirectMatchSheet(_Overlay):
    """Enter a friend's Player ID and send a direct challenge."""

    def __init__(self, *, player_id: str, on_challenge, on_cancel, **kwargs):
        super().__init__(**kwargs)
        self._on_challenge = on_challenge
        self._on_cancel = on_cancel
        self._closed = False
        self._panel.add_widget(Label(text="DIRECT MATCH", size=theme.FONT_MICRO,
                                     colour=theme.GOLD, size_hint_y=None, height=dp(18)))
        self._panel.add_widget(Title(text="Challenge a friend", size=theme.FONT_HEADING,
                                     size_hint_y=None, height=dp(28), shorten=True))
        self._panel.add_widget(Label(
            text=f"Your Player ID: {player_id}",
            size=theme.FONT_SMALL, colour=theme.TEXT, size_hint_y=None, height=dp(20)))
        self._panel.add_widget(Label(
            text="Direct matches do not change your ELO.",
            size=theme.FONT_SMALL, colour=theme.MUTED, size_hint_y=None, height=dp(18)))
        self._input = TextInput(
            text="", hint_text="Opponent Player ID", multiline=False, write_tab=False,
            background_normal="", background_active="", background_color=theme.PANEL_2,
            foreground_color=theme.TEXT, cursor_color=theme.GOLD,
            hint_text_color=theme.MUTED, font_size=dp(theme.FONT_BODY),
            padding=[dp(10), dp(10)], size_hint_y=None, height=dp(46),
            # On Android a tap can send a second touch after the keyboard
            # resizes the window; do not let it drop focus and close the IME.
            unfocus_on_touch=False,
        )
        self._panel.add_widget(self._input)
        self._error = Label(text="", size=theme.FONT_SMALL, colour=theme.DANGER,
                            size_hint_y=None, height=dp(18))
        self._panel.add_widget(self._error)
        row = BoxLayout(orientation="horizontal", size_hint_y=None,
                        height=dp(theme.TAP_PREFERRED + 8), spacing=dp(8))
        row.add_widget(PrimaryButton(text="CHALLENGE", on_tap=lambda _b: self._challenge()))
        row.add_widget(PrimaryButton(text="CANCEL", accent=False,
                                     on_tap=lambda _b: self._cancel()))
        self._panel.add_widget(row)

    def _place_panel(self):
        height = min(self.height * 0.5, dp(330))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def _challenge(self):
        value = (self._input.text or "").strip()
        if not value:
            self._error.text = "Enter an opponent's Player ID."
            return
        self._finish()
        self._on_challenge(value)

    def _cancel(self):
        self._finish()
        self._on_cancel()

    def _finish(self):
        self._closed = True


class MultiplayerScreen(BaseScreen):
    heading = "Multiplayer"

    def build(self) -> None:
        self.server_url = ""
        self.player_id = ""
        self.auth_token = ""
        self.display_name = ""
        self.net_client = None
        self._queue_poll_ev = None
        self._transitioning_to_game = False
        self._searching = False
        self._in_queue = False
        self._offer_sheet = None
        self._offer_id = ""
        self._offer_is_direct = False
        self._direct_sheet = None
        self._deck_rows: list[tuple[ListRow, dict]] = []
        self._selected_deck: dict | None = None
        self._overlays: list[Widget] = []
        self._lobby_ws = None

        try:
            import game_assets
            self.server_url = game_assets.get_server_url()
        except Exception as exc:
            tprint(f"[multiplayer] server url unavailable: {exc}")
        self._ensure_player_id()

        # ── status panel ───────────────────────────────────────────────────
        self.section("MATCHMAKING")
        status_panel = Panel(size_hint_y=None, height=dp(156),
                             padding=[dp(12), dp(10)], spacing=dp(4))
        self._status_label = Label(text="Pick a deck, then find a match.",
                                   size=theme.FONT_BODY, colour=theme.TEXT,
                                   wrap=True, halign="left", size_hint_y=None,
                                   height=dp(40))
        status_panel.add_widget(self._status_label)
        self._profile_label = Label(text="Ranked ELO loading…",
                                    size=theme.FONT_SMALL, colour=theme.GOLD,
                                    size_hint_y=None, height=dp(18))
        status_panel.add_widget(self._profile_label)
        self._online_label = Label(text="Online now: —",
                                   size=theme.FONT_SMALL, colour=theme.MUTED,
                                   size_hint_y=None, height=dp(18))
        status_panel.add_widget(self._online_label)
        id_row = BoxLayout(orientation="horizontal", size_hint_y=None,
                           height=dp(24), spacing=dp(8))
        id_row.add_widget(Label(text="PLAYER ID", size=theme.FONT_MICRO,
                                colour=theme.GOLD, size_hint_x=None, width=dp(76)))
        id_row.add_widget(Label(text=self.player_id, size=theme.FONT_SMALL,
                                colour=theme.TEXT, shorten=True))
        copy_chip = Chip(text="COPY", colour=theme.GOLD, min_height=dp(18))
        copy_chip.bind(on_touch_down=self._copy_id)
        id_row.add_widget(copy_chip)
        status_panel.add_widget(id_row)
        self.body.add_widget(status_panel)

        # ── deck picker ────────────────────────────────────────────────────
        rows = data.decks()
        mp_rows = [d for d in rows if d.get("multiplayer")]
        other_rows = [d for d in rows if not d.get("multiplayer")]
        ordered = mp_rows + other_rows
        self.section(f"YOUR DECK  ·  {len(mp_rows)} MULTIPLAYER READY")
        self._deck_rows = []
        if not ordered:
            empty = Panel(size_hint_y=None, height=dp(56))
            empty.add_widget(Label(text="No decks found. Build one in Decks.",
                                   size=theme.FONT_SMALL, colour=theme.MUTED))
            self.body.add_widget(empty)
        for deck in ordered:
            chips = ["MP"] if deck.get("multiplayer") else ["Single player"]
            subtitle = f"{deck.get('cards', 0)} cards"
            if deck.get("power"):
                subtitle += f"  ·  {str(deck['power']).replace('_', ' ').title()}"
            row = ListRow(
                title=deck.get("name") or f"Deck {deck.get('id', '?')}",
                subtitle=subtitle,
                chips=chips,
                on_tap=lambda _row, d=deck: self._select_deck(d),
            )
            self._deck_rows.append((row, deck))
            self.body.add_widget(row)
        if ordered:
            preferred = mp_rows[0] if mp_rows else ordered[0]
            self._select_deck(preferred)

        # ── ladder ─────────────────────────────────────────────────────────
        self.section("RANKED LADDER")
        self._ladder_panel = Panel(size_hint_y=None, height=dp(60),
                                   padding=[dp(12), dp(8)], spacing=dp(2))
        self._ladder_panel.add_widget(Label(
            text="No ranked players yet.", size=theme.FONT_SMALL,
            colour=theme.MUTED, size_hint_y=None, height=dp(18)))
        self.body.add_widget(self._ladder_panel)

        # ── pinned buttons ─────────────────────────────────────────────────
        self.footer.height = dp(68)
        footer_panel = Panel(size_hint_y=None, height=dp(68),
                             padding=[dp(10), dp(8)], spacing=dp(6))
        line = BoxLayout(orientation="horizontal", spacing=dp(8))
        self._find_button = PrimaryButton(text="FIND MATCH",
                                          on_tap=lambda _b: self._on_find_tap())
        self._direct_button = PrimaryButton(text="DIRECT MATCH", accent=False,
                                            on_tap=lambda _b: self._open_direct())
        line.add_widget(self._find_button)
        line.add_widget(self._direct_button)
        footer_panel.add_widget(line)
        self.footer.add_widget(footer_panel)

        self.bind(pos=self._place_overlays, size=self._place_overlays)

    # ── player identity ────────────────────────────────────────────────────
    def _ensure_player_id(self) -> None:
        if self.player_id:
            return
        import os

        data._engine()
        import game_assets

        on_phone = bool(os.environ.get("ANDROID_PRIVATE") or os.environ.get("ANDROID_APP_PATH"))
        pid = ""
        saved = storage.read_json("multiplayer.json") if on_phone else None
        if isinstance(saved, dict) and saved.get("player_id"):
            pid = str(saved.get("player_id") or "").strip()
        ini = ""
        try:
            ini = game_assets.read_settings_ini()
            cfg = configparser.ConfigParser()
            cfg.read_string(ini)
            if not pid and not on_phone:
                # Desktop/dev keeps its existing settings.ini identity. On a
                # fresh phone the shipped settings.ini may carry a desktop id,
                # so every install gets its own id instead.
                pid = cfg.get("Multiplayer", "player_id", fallback="").strip()
        except Exception:
            pass
        if len(pid) < 4:
            pid = uuid.uuid4().hex[:12]
        if on_phone:
            try:
                storage.write_json("multiplayer.json", {"player_id": pid})
            except Exception as exc:
                tprint(f"[multiplayer] could not save player id file: {exc}")
        try:
            cfg = configparser.ConfigParser()
            cfg.read_string(ini)
            if cfg.get("Multiplayer", "player_id", fallback="").strip() != pid:
                if not cfg.has_section("Multiplayer"):
                    cfg.add_section("Multiplayer")
                cfg.set("Multiplayer", "player_id", pid)
                buf = io.StringIO()
                cfg.write(buf)
                game_assets.write_settings_ini(buf.getvalue())
        except Exception as exc:
            tprint(f"[multiplayer] could not save player id: {exc}")
        self.player_id = pid
        self.auth_token = f"local-{pid}"
        try:
            name = str(storage.read_settings().get("username") or "").strip()
        except Exception:
            name = ""
        if not name or name.lower() == "player1":
            name = f"Player_{pid[:4]}"
        self.display_name = name

    # ── overlays ───────────────────────────────────────────────────────────
    def _show_overlay(self, widget: Widget) -> None:
        widget.pos = self.pos
        widget.size = self.size
        if widget not in self._overlays:
            self._overlays.append(widget)
        if widget.parent is not self:
            self.add_widget(widget)

    def _remove_overlay(self, widget: Widget | None) -> None:
        if widget is None:
            return
        if widget in self._overlays:
            self._overlays.remove(widget)
        if widget.parent is self:
            self.remove_widget(widget)

    def _place_overlays(self, *_):
        for widget in list(self._overlays):
            if widget.parent is self:
                widget.pos = self.pos
                widget.size = self.size

    def _copy_id(self, chip, touch):
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        haptics.tap()
        try:
            from kivy.core.clipboard import Clipboard

            Clipboard.copy(self.player_id)
            self._set_status("Player ID copied.")
        except Exception:
            pass
        return True

    # ── lifecycle ──────────────────────────────────────────────────────────
    def on_enter(self, *args):
        super().on_enter(*args)
        self._transitioning_to_game = False
        self._searching = False
        self._in_queue = False
        self._refresh_search_button()
        self._set_status("Pick a deck, then find a ranked match.")
        self._ensure_idle_client()
        self._open_lobby_ws()
        if self._queue_poll_ev is None:
            # Local UI pump only: drains in-memory queues, makes no HTTP calls.
            self._queue_poll_ev = Clock.schedule_interval(self._poll_queue, 1 / 4)
        self._refresh_server_info()

    def on_leave(self, *args):
        super().on_leave(*args)
        if not self._transitioning_to_game:
            self._leave_queue()

    def on_back_pressed(self) -> bool:
        if self._direct_sheet is not None:
            self._close_direct_sheet()
            return True
        if self._offer_sheet is not None:
            # A match offer needs an answer: STAY or DECLINE.
            return True
        return super().on_back_pressed()

    def _ensure_idle_client(self) -> None:
        if self.net_client is not None:
            return
        try:
            from engine.net.relay_client import RelayClient
        except Exception:
            try:
                from net.relay_client import RelayClient
            except Exception as exc:
                tprint(f"[multiplayer] relay client unavailable: {exc}")
                return
        self._ensure_player_id()
        client = RelayClient()
        self.net_client = client
        client.start_idle(
            server_url=self.server_url,
            player_id=self.player_id,
            token=self.auth_token,
            display_name=self.display_name,
        )

    def _open_lobby_ws(self) -> None:
        """Open the lobby WebSocket (direct challenges and match pushes)."""
        if self._lobby_ws is not None or not self.server_url or not self.player_id:
            return
        try:
            from app.lobby_ws import LobbyWsClient
        except Exception as exc:
            tprint(f"[multiplayer] lobby socket unavailable: {exc}")
            return
        sock = LobbyWsClient()
        self._lobby_ws = sock
        try:
            sock.connect(self.server_url, self.player_id)
        except Exception as exc:
            tprint(f"[multiplayer] lobby socket connect failed: {exc}")
            self._lobby_ws = None

    def _close_lobby_ws(self) -> None:
        sock, self._lobby_ws = self._lobby_ws, None
        if sock is not None:
            _bg(sock.stop)

    def _stop_polling(self) -> None:
        """Stop the HTTP queue poll thread (it runs only while searching)."""
        client = self.net_client
        if client is None:
            return
        try:
            client.stop_polling()
        except Exception:
            pass

    def _refresh_server_info(self) -> None:
        client = self.net_client
        if client is None:
            return
        _bg(client.request_active_players)
        _bg(client.request_profile)
        _bg(lambda: client.request_ladder(8))

    def _leave_queue(self) -> None:
        client, self.net_client = self.net_client, None
        self._close_lobby_ws()
        self._stop_queue_poll()
        self._dismiss_offer()
        if self._direct_sheet is not None:
            self._remove_overlay(self._direct_sheet)
            self._direct_sheet = None
        self._searching = False
        self._in_queue = False
        self._transitioning_to_game = False
        if client is not None:
            def teardown():
                try:
                    client.send_dequeue()
                except Exception:
                    pass
                try:
                    client.stop()
                except Exception:
                    pass

            _bg(teardown)

    def _stop_queue_poll(self) -> None:
        if self._queue_poll_ev is not None:
            try:
                self._queue_poll_ev.cancel()
            except Exception:
                pass
            self._queue_poll_ev = None

    # ── status helpers ─────────────────────────────────────────────────────
    def _set_status(self, text: str) -> None:
        def apply():
            self._status_label.text = str(text)

        try:
            Clock.schedule_once(lambda _dt: apply(), 0)
        except Exception:
            pass

    def _refresh_search_button(self) -> None:
        button = getattr(self, "_find_button", None)
        if button is None:
            return
        button.set_text("CANCEL SEARCH" if self._searching else "FIND MATCH")
        button.set_accent(not self._searching)

    # ── deck choice ────────────────────────────────────────────────────────
    def _select_deck(self, deck: dict) -> None:
        if self._searching:
            self._set_status("Cancel the current search to change decks.")
            return
        self._selected_deck = deck
        for row, other in self._deck_rows:
            row.set_selected(str(other.get("id")) == str(deck.get("id")))
        self._set_status(f"Selected: {deck.get('name', 'Deck')}")

    def _selected_deck_cards(self) -> tuple[list | None, str]:
        deck = self._selected_deck
        if deck is None:
            return None, "Please select a deck first."
        cards = data.deck_cards_for_network(str(deck.get("id", "")))
        if not cards:
            return None, "That deck has no cards to send."
        try:
            from net.card_db_loader import LEGAL_SETS
        except Exception:
            LEGAL_SETS = ["SET1"]
        illegal = sorted({
            c.get("set_identifier", "SET1")
            for c in cards
            if c.get("set_identifier", "SET1") not in LEGAL_SETS
        })
        if illegal:
            return None, ("This deck contains cards from a set that isn't legal "
                          f"in the current format ({', '.join(illegal)}).")
        return cards, ""

    # ── buttons ────────────────────────────────────────────────────────────
    def _on_find_tap(self) -> None:
        if self._searching:
            self._cancel_search()
        else:
            self.start_matchmaking()

    def start_matchmaking(self) -> None:
        if self._offer_sheet is not None:
            self._set_status("Resolve the current match offer first.")
            return
        if self._searching:
            return
        cards, message = self._selected_deck_cards()
        if cards is None:
            self._set_status(message)
            return
        self._ensure_idle_client()
        client = self.net_client
        if client is None:
            self._set_status("Multiplayer is unavailable on this build.")
            return
        deck = self._selected_deck or {}
        self._searching = True
        self._refresh_search_button()
        self._set_status("Searching for an opponent…")

        def run_enqueue():
            client.enqueue(
                self.player_id, self.auth_token, str(deck.get("id", "")),
                current_icon=data.current_icon(), deck_cards=cards,
                display_name=self.display_name, version=_game_version(),
            )
            # Poll only while searching: 1 request per 5 s.
            client.start_polling(5.0)

        _bg(run_enqueue)

    def _cancel_search(self) -> None:
        self._searching = False
        self._in_queue = False
        self._refresh_search_button()
        self._stop_polling()
        client = self.net_client
        if client is None:
            return
        self._set_status("Cancelling search…")
        _bg(client.send_dequeue)

    def _open_direct(self) -> None:
        if self._offer_sheet is not None:
            self._set_status("Resolve the current match offer first.")
            return
        if self._searching:
            self._set_status("Cancel the current search before a direct challenge.")
            return
        cards, message = self._selected_deck_cards()
        if cards is None:
            self._set_status(message)
            return
        self._ensure_idle_client()
        if self.net_client is None:
            self._set_status("Multiplayer is unavailable on this build.")
            return
        if self._direct_sheet is not None:
            return
        self._direct_sheet = DirectMatchSheet(
            player_id=self.player_id,
            on_challenge=self._send_challenge,
            on_cancel=self._close_direct_sheet,
        )
        self._show_overlay(self._direct_sheet)

    def _close_direct_sheet(self) -> None:
        sheet, self._direct_sheet = self._direct_sheet, None
        self._remove_overlay(sheet)

    def _send_challenge(self, opponent_id: str) -> None:
        self._close_direct_sheet()
        if opponent_id == self.player_id:
            self._set_status("That is your own Player ID.")
            return
        cards, message = self._selected_deck_cards()
        if cards is None:
            self._set_status(message)
            return
        client = self.net_client
        if client is None:
            self._set_status("Multiplayer is unavailable on this build.")
            return
        deck = self._selected_deck or {}
        self._searching = True
        self._refresh_search_button()
        self._set_status(f"Challenging {opponent_id}…")

        def run_challenge():
            client.send_challenge(
                opponent_id, str(deck.get("id", "")), deck_cards=cards,
                current_icon=data.current_icon(), version=_game_version(),
                display_name=self.display_name,
            )
            client.start_polling(5.0)

        _bg(run_challenge)

    # ── message pump ───────────────────────────────────────────────────────
    def _poll_queue(self, _dt=None) -> None:
        client = self.net_client
        messages = []
        if client is not None:
            try:
                messages.extend(client.pop_messages())
            except Exception:
                pass
        lobby = self._lobby_ws
        if lobby is not None:
            try:
                messages.extend(lobby.pop_messages())
            except Exception:
                pass
        if not messages:
            return
        for msg in messages:
            if not isinstance(msg, dict):
                continue
            kind = msg.get("type")
            payload = msg.get("payload", {}) or {}
            if not isinstance(payload, dict):
                payload = {}
            if kind == "queue_ack":
                self._searching = True
                self._in_queue = True
                self._refresh_search_button()
                self._set_status("Queued. Searching for an opponent…")
            elif kind == "match_offer":
                self._on_match_offer(payload)
            elif kind == "match_found":
                # A ranked pairing starts as a pending offer; both players
                # must accept before the game screen opens. Only jump in when
                # the payload is the confirmed match.
                if (payload.get("status") == "pending_acceptance"
                        and not payload.get("matched")):
                    self._on_match_offer(payload)
                else:
                    self._transition_to_match(payload)
                    return
            elif kind == "match_cancelled":
                self._on_match_cancelled(payload)
            elif kind == "accept_ack":
                self._set_status("Accepted. Waiting for the opponent…")
            elif kind == "decline_ack":
                self._searching = False
                self._in_queue = False
                self._refresh_search_button()
                self._stop_polling()
                self._set_status("Match declined.")
            elif kind == "dequeue_ack":
                self._searching = False
                self._in_queue = False
                self._refresh_search_button()
                self._stop_polling()
                self._set_status("Search cancelled.")
            elif kind == "error":
                self._searching = False
                self._in_queue = False
                self._refresh_search_button()
                self._stop_polling()
                if self._offer_sheet is not None and payload.get("code") == "accept_failed":
                    self._dismiss_offer()
                self._set_status(str(payload.get("message") or "Network error."))
            elif kind == "active_players":
                self._online_label.text = f"Online now: {int(payload.get('count', 0) or 0)}"
            elif kind == "player_profile":
                self._update_profile(payload)
            elif kind == "ladder_data":
                self._update_ladder(payload)
            elif kind == "display_name_ack":
                self.display_name = str(payload.get("display_name") or self.display_name)

    # ── match offers ───────────────────────────────────────────────────────
    def _on_match_offer(self, payload: dict) -> None:
        match_id = str(payload.get("match_id") or "")
        if not match_id or self._offer_sheet is not None:
            return
        self._offer_id = match_id
        self._offer_is_direct = payload.get("match_type") == "direct"
        self._searching = False
        self._in_queue = False
        self._refresh_search_button()
        try:
            remaining = int(float(payload.get("expires_at", 0)) - time.time())
        except (TypeError, ValueError):
            remaining = 0
        if remaining <= 0:
            remaining = 30
        if self._offer_is_direct:
            opp_name = (payload.get("opponent_display_name")
                        or f"Player {str(payload.get('opponent_player_id', ''))[:6]}")
            if payload.get("direct_challenger_id") == self.player_id:
                title = "DIRECT MATCH SENT"
                message = f"You challenged {opp_name}. Accept to start the game."
            else:
                title = "DIRECT MATCH"
                message = f"{opp_name} challenged you. Accept to start the game."
        else:
            title = "RANKED MATCH"
            message = "An opponent is ready. Accept to start the game."
        self._offer_sheet = MatchOfferSheet(
            title=title, message=message, countdown=remaining,
            on_accept=self._accept_offer,
            on_decline=self._decline_offer,
            on_eject=self._eject_offer,
        )
        self._show_overlay(self._offer_sheet)
        self._set_status("Match offer waiting for your answer.")

    def _dismiss_offer(self) -> None:
        sheet, self._offer_sheet = self._offer_sheet, None
        if sheet is not None:
            sheet.dismiss()
            self._remove_overlay(sheet)
        self._offer_id = ""
        self._offer_is_direct = False

    def _accept_offer(self) -> None:
        sheet = self._offer_sheet
        offer_id = self._offer_id
        is_direct = self._offer_is_direct
        if sheet is None or not offer_id:
            return
        if is_direct and self._selected_deck is None:
            self._decline_offer("Select a deck before accepting a direct match.")
            return
        sheet.set_waiting("Waiting for the opponent…")
        client = self.net_client
        if client is None:
            self._dismiss_offer()
            self._set_status("The connection closed.")
            return
        if is_direct:
            deck = self._selected_deck or {}
            cards, message = self._selected_deck_cards()
            if cards is None:
                self._decline_offer(message)
                return
            icon = data.current_icon()
            deck_id = str(deck.get("id", ""))
            _bg(lambda: client.send_accept_match(
                offer_id, deck_id=deck_id, deck_cards=cards, current_icon=icon))
        else:
            _bg(lambda: client.send_accept_match(offer_id))
        self._set_status("Accepted. Waiting for the opponent…")

    def _decline_offer(self, message: str = "") -> None:
        offer_id = self._offer_id
        self._dismiss_offer()
        self._searching = False
        self._in_queue = False
        self._refresh_search_button()
        client = self.net_client
        if client is not None and offer_id:
            _bg(lambda: client.send_decline_match(offer_id))
        self._stop_polling()
        self._set_status(message or "Match declined.")

    def _eject_offer(self) -> None:
        """Leave an accepted match offer while waiting for the opponent."""
        self._dismiss_offer()
        self._searching = False
        self._in_queue = False
        self._refresh_search_button()
        self._stop_polling()
        client = self.net_client
        if client is not None:
            _bg(client.send_dequeue)
        self._set_status("Left the match. You can search again.")

    def _on_match_cancelled(self, payload: dict) -> None:
        reason = str(payload.get("reason") or "")
        was_direct = self._offer_is_direct
        self._dismiss_offer()
        if was_direct:
            self._searching = False
            self._in_queue = False
        else:
            # Ranked players are put back in the queue by the relay.
            self._searching = True
            self._in_queue = True
        self._refresh_search_button()
        texts = {
            "opponent_declined": "Your opponent declined the match.",
            "match_offer_expired": "The match offer expired.",
            "opponent_left": "Your opponent left.",
        }
        text = texts.get(reason, "Match cancelled.")
        if self._searching:
            text += " Back in the queue…"
        else:
            self._stop_polling()
        self._set_status(text)

    # ── handoff to the match screen ────────────────────────────────────────
    def _transition_to_match(self, payload: dict) -> None:
        if self._transitioning_to_game:
            return
        sheet, self._offer_sheet = self._offer_sheet, None
        if sheet is not None:
            sheet.dismiss()
            self._remove_overlay(sheet)
        self._transitioning_to_game = True
        self._stop_queue_poll()
        self._close_lobby_ws()
        self._stop_polling()
        client, self.net_client = self.net_client, None
        self._searching = False
        self._in_queue = False
        self._refresh_search_button()
        deck = self._selected_deck
        if client is None or deck is None:
            self._transitioning_to_game = False
            if client is not None:
                _bg(client.stop)
            self._set_status("The match could not be joined. Pick a deck and retry.")
            return
        opponent_deck_id = str(payload.get("opponent_deck_id") or "001")
        opponent_name = (payload.get("opponent_display_name")
                         or f"Player {str(payload.get('opponent_player_id', ''))[:6]}")
        network = {
            "server_url": self.server_url,
            "net_client": client,
            "player_id": self.player_id,
            "auth_token": self.auth_token,
            "match_id": str(payload.get("match_id") or ""),
            "seat": int(payload.get("seat") or 1),
            "rng_seed": int(payload.get("rng_seed") or 0),
            "opponent_deck_id": opponent_deck_id,
            "opponent_deck_cards": payload.get("opponent_deck_cards") or [],
            "opponent_player_id": str(payload.get("opponent_player_id") or ""),
            "opponent_icon_id": str(payload.get("opponent_icon_id") or ""),
            "player_ids_sorted": payload.get("player_ids_sorted"),
            "match_type": str(payload.get("match_type") or "ranked"),
            "opponent_display_name": opponent_name,
        }
        opponent = {
            "name": opponent_name,
            "difficulty": "online",
            "deck": opponent_deck_id,
            "online": True,
        }
        self._set_status("Match found. Joining…")
        self.nav("match", deck_id=str(deck.get("id", "")), opponent=opponent,
                 network=network)

    # ── server info ────────────────────────────────────────────────────────
    def _update_profile(self, payload: dict) -> None:
        elo = int(payload.get("elo", 1500) or 1500)
        wins = int(payload.get("wins", 0) or 0)
        losses = int(payload.get("losses", 0) or 0)
        games = int(payload.get("games_played", 0) or 0)
        self._profile_label.text = f"ELO {elo}  ·  {wins}W {losses}L  ·  {games} games"

    def _update_ladder(self, payload: dict) -> None:
        rows = payload.get("ladder") or []
        panel = self._ladder_panel
        panel.clear_widgets()
        if not rows:
            panel.add_widget(Label(text="No ranked players yet. Be the first.",
                                   size=theme.FONT_SMALL, colour=theme.MUTED,
                                   size_hint_y=None, height=dp(18)))
            panel.height = dp(52)
            return
        for index, entry in enumerate(rows[:8], start=1):
            name = str(entry.get("display_name") or f"Player {index}")
            elo = int(entry.get("elo", 0) or 0)
            wins = int(entry.get("wins", 0) or 0)
            losses = int(entry.get("losses", 0) or 0)
            panel.add_widget(Label(
                text=f"{index}.  {name}  ·  {elo} ELO  ·  {wins}W {losses}L",
                size=theme.FONT_SMALL, colour=theme.TEXT,
                size_hint_y=None, height=dp(20), shorten=True))
        panel.height = dp(26 + 20 * len(rows[:8]))
