"""The match view: text rows, a live rule feed, one clear next step.

No card art here. A card is a text row with its name and cost. Tap a row to
pull the card up: the sheet shows the full text and the Play or Activate
button. The timeline in the middle is the heart of the screen: it says what
the rules just did, newest at the bottom.
"""

from __future__ import annotations

import os
import threading
import traceback

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Rectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from app import theme
from app.kit import Chip, Label, Panel, PrimaryButton, Tappable, Title

ART_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "assets", "cards",
)


def _art_path(number) -> str:
    """The card face, if the asset build wrote one for this card."""
    try:
        path = os.path.join(ART_DIR, f"{int(number)}.jpg")
    except (TypeError, ValueError):
        return ""
    return path if os.path.exists(path) else ""

MANA_ORDER = ("WHITE", "BLACK", "BLUE", "GREEN", "PINK", "YELLOW")
MANA_LETTER = {
    "WHITE": "W", "BLACK": "B", "BLUE": "U",
    "GREEN": "G", "PINK": "P", "YELLOW": "Y",
}

TYPE_COLOUR = {
    "HEROINE": theme.GOLD,
    "ACTION": theme.BLUE,
    "EVENT": theme.GREEN,
    "ITEM": theme.MUTED,
    "CHARM": theme.MANA["VIOLET"],
}

PHASE_LABEL = {
    "PRE_GAME": "Dealing",
    "TURN_START": "Turn start",
    "DRAW": "Draw",
    "MAIN_ONE": "Main",
    "COUNTER_OP": "Counter",
    "MAIN_TWO": "Main two",
    "TURN_END": "Turn end",
}


def _hex(colour) -> str:
    """A theme tuple as the #rrggbb string Kivy markup wants."""
    return "#{:02x}{:02x}{:02x}".format(
        int(colour[0] * 255), int(colour[1] * 255), int(colour[2] * 255)
    )


def _safe(text: str) -> str:
    """Escape the few characters Kivy markup reads."""
    return str(text).replace("&", "&amp;").replace("[", "&#91;").replace("]", "&#93;")


def _card_dict(card) -> dict:
    """A rule card object as the row widgets read it. The object rides along."""
    costs = {key: value for key, value in (getattr(card, "mana_cost", {}) or {}).items()
             if value}
    return {
        "id": getattr(card, "card_ingame_identifier", ""),
        "number": int(getattr(card, "card_number", 0) or 0),
        "name": getattr(card, "name", "Card"),
        "type": getattr(getattr(card, "card_type", None), "name", ""),
        "text": getattr(card, "text", "") or "",
        "cost": costs,
        "girl_cost": int(getattr(card, "girl_cost", 0) or 0),
        "frozen": bool(getattr(card, "is_frozen", False)),
        "silenced": bool(getattr(card, "is_silenced", False)),
        "playable": False,
        "activatable": False,
        "ref": card,
    }


class Pip(Widget):
    """One mana colour: a small dot and its count."""

    def __init__(self, colour, count, **kwargs):
        super().__init__(size_hint=(None, None), size=(dp(28), dp(18)), **kwargs)
        with self.canvas:
            self._tint = Color(*colour)
            self._dot = Ellipse()
        self._count = Label(text=str(count), size=theme.FONT_MICRO, colour=theme.MUTED,
                            halign="left")
        self.add_widget(self._count)
        self.bind(pos=self._sync, size=self._sync)
        self._sync()

    def _sync(self, *_):
        radius = dp(4)
        self._dot.pos = (self.x, self.center_y - radius)
        self._dot.size = (radius * 2, radius * 2)
        self._count.text_size = (dp(18), None)
        self._count.pos = (self.x + dp(11), self.y)
        self._count.size = (dp(18), self.height)


class ManaRow(BoxLayout):
    """The available mana, colour by colour. Empty colours are dropped."""

    def __init__(self, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("height", dp(18))
        kwargs.setdefault("spacing", dp(6))
        super().__init__(**kwargs)
        self.bind(minimum_width=self.setter("width"))
        self._last = None

    def set_mana(self, pool) -> None:
        pool = {k: int(v or 0) for k, v in (pool or {}).items()}
        if pool == self._last:
            return
        self._last = pool
        self.clear_widgets()
        for name in MANA_ORDER:
            amount = pool.get(name, 0)
            if amount:
                self.add_widget(Pip(theme.mana_colour(name), amount))
        if not self.children:
            self.add_widget(Label(text="no mana", size=theme.FONT_MICRO, colour=theme.DIM,
                                  size_hint=(None, None), width=dp(52), height=dp(18)))


class CardRow(Tappable):
    """One card as a text row. Gold edge when it can be used now."""

    def __init__(self, card, action_word="", on_tap=None, **kwargs):
        self.card = card
        self.on_tap = on_tap
        self._action_word = action_word
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(50))
        kwargs.setdefault("padding", [dp(10), dp(4)])
        kwargs.setdefault("spacing", dp(0))
        usable = bool(card.get("playable") or card.get("activatable"))
        kwargs.setdefault("colour", theme.PANEL_2 if usable else theme.BG_SOFT)
        kwargs.setdefault("border", theme.GOLD_DIM if usable else theme.LINE)
        super().__init__(**kwargs)

        title = Label(text=card.get("name", "Card"), size=theme.FONT_BODY,
                      colour=theme.TEXT if usable else theme.MUTED,
                      shorten=True, size_hint_y=None, height=dp(22))
        self.add_widget(title)

        meta = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(18),
                         spacing=dp(6))
        meta.add_widget(Label(text=self._meta_text(), size=theme.FONT_MICRO, markup=True,
                              colour=theme.DIM, shorten=True))
        if action_word:
            meta.add_widget(Label(text=action_word, size=theme.FONT_MICRO,
                                  colour=theme.GOLD, size_hint_x=None, width=dp(58),
                                  halign="right"))
        self.add_widget(meta)

    def _meta_text(self) -> str:
        card = self.card
        kind_name = str(card.get("type", ""))
        tint = _hex(TYPE_COLOUR.get(kind_name, theme.MUTED))
        bits = [f"[color={tint}]{kind_name.title()}[/color]"]
        costs = card.get("cost") or {}
        if costs:
            bits.append(" ".join(f"{n} {MANA_LETTER.get(k, k)}" for k, n in costs.items()))
        if card.get("girl_cost"):
            bits.append(f"{card['girl_cost']} girl")
        if card.get("frozen"):
            bits.append("frozen")
        if card.get("silenced"):
            bits.append("silenced")
        if not costs and kind_name == "ITEM":
            bits.append("free")
        return "  ·  ".join(bits)

    def press_look(self):
        self.set_colour(theme.PANEL_3)

    def tap_action(self):
        if self.on_tap:
            self.on_tap(self.card)


class CardSheet(Widget):
    """The pulled-up card: full text, one action, one way out."""

    def __init__(self, on_close, on_action, **kwargs):
        super().__init__(**kwargs)
        self._on_close = on_close
        self._on_action = on_action
        self._card = None
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.74)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(14), dp(12)], spacing=dp(8))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(8))
        self._kind = Chip(text="CARD", colour=theme.GOLD)
        head.add_widget(self._kind)
        head.add_widget(Label(text="", size=theme.FONT_MICRO))  # spacer
        close = Chip(text="Close", colour=theme.MUTED)
        close.bind(on_touch_down=self._tap_close)
        head.add_widget(close)
        self._panel.add_widget(head)

        # Art sits at the top left, only when a card is pulled up (plan D6).
        top = BoxLayout(size_hint_y=None, height=dp(274), spacing=dp(12))
        self._top = top
        self._art = Image(size_hint=(None, None), size=(dp(190), dp(266)),
                          allow_stretch=True, keep_ratio=True)
        self._art_frame = Panel(size_hint=(None, None), size=(dp(194), dp(270)),
                                padding=[dp(2), dp(2)], colour=theme.BG_SOFT,
                                border=theme.LINE)
        self._art_frame.add_widget(self._art)
        top.add_widget(self._art_frame)
        names = BoxLayout(orientation="vertical", spacing=dp(4))
        self._name = Title(text="", size=theme.FONT_TITLE, halign="left",
                           size_hint_y=None, height=dp(96), valign="top")
        names.add_widget(self._name)
        self._cost = Label(text="", size=theme.FONT_SMALL, colour=theme.MUTED,
                           size_hint_y=None, height=dp(18))
        names.add_widget(self._cost)
        self._set_line = Label(text="", size=theme.FONT_MICRO, colour=theme.DIM,
                               size_hint_y=None, height=dp(16), shorten=True)
        names.add_widget(self._set_line)
        top.add_widget(names)
        self._panel.add_widget(top)

        # The rule text takes whatever room the taller sheet leaves, on its own
        # plate: a short text then reads as a panel, not as empty space.
        text_plate = Panel(size_hint_y=1, padding=[dp(10), dp(8)], spacing=0,
                           colour=theme.BG_SOFT, border=theme.LINE)
        body = ScrollView(do_scroll_x=False, bar_width=dp(2),
                          bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._text = Label(text="", size=theme.FONT_BODY, wrap=True, halign="left",
                           colour=theme.TEXT, size_hint_y=None, valign="top")
        self._text.bind(texture_size=self._text.setter("size"))
        body.add_widget(self._text)
        text_plate.add_widget(body)
        self._panel.add_widget(text_plate)

        self._hint = Label(text="", size=theme.FONT_MICRO, colour=theme.DIM,
                           size_hint_y=None, height=dp(18))
        self._panel.add_widget(self._hint)

        self._action = PrimaryButton(text="PLAY", on_tap=lambda _b: self._act())
        self._panel.add_widget(self._action)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        # Four fifths of the screen: the card is the whole of the view.
        height = min(self.height * 0.8, dp(620))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def open_card(self, card: dict, can_play: bool, can_activate: bool,
                  show_action: bool = True) -> "CardSheet":
        # A read-only sheet (the Cards screen) hides the action button and the
        # hint that belongs to it.
        self._action.opacity = 1 if show_action else 0
        self._action.disabled = not show_action
        self._hint.opacity = 1 if show_action else 0
        self._card = card
        self._kind.text = str(card.get("type", "CARD")).upper()
        self._name.text = card.get("name", "Card")
        costs = card.get("cost") or {}
        bits = [f"{n} {k.title()}" for k, n in costs.items()]
        if card.get("girl_cost"):
            bits.append(f"{card['girl_cost']} girl")
        self._cost.text = "  ·  ".join(bits) if bits else "No cost"
        number = card.get("number") or 0
        self._set_line.text = f"Card {number}" if number else ""
        text = card.get("text") or "No text on this card."
        self._text.halign = "left"
        # Card text comes from XML with line breaks and indents; one line reads
        # better in a narrow sheet.
        self._text.text = " ".join(text.split())
        self._text.text_size = (max(self.width - dp(40), 1), None)
        art = _art_path(number)
        self._art.source = art
        self._art.opacity = 1 if art else 0
        self._art_frame.opacity = 1 if art else 0
        # No art: the header does not keep a hole where the face would be.
        self._top.height = dp(274) if art else dp(96)
        usable = can_play or can_activate
        self._action.set_accent(usable)
        if can_play:
            self._action.children[0].text = "PLAY"
            self._hint.text = "This card can be played now."
        elif can_activate:
            self._action.children[0].text = "ACTIVATE"
            self._hint.text = "Tap to use this charm."
        else:
            self._action.children[0].text = "NOT NOW"
            self._hint.text = "This card waits for its moment."
        return self

    def _act(self):
        if self._card:
            self._on_action(self._card)

    def _tap_close(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            self._on_close()
        return True

    def on_touch_down(self, touch):
        # Swallow the touch so the board below cannot take it.
        super().on_touch_down(touch)
        return True


class ResultSheet(Widget):
    """Match over: who won, and the two ways on."""

    def __init__(self, on_home, on_rematch, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.8)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)
        panel = Panel(padding=[dp(20), dp(20)], spacing=dp(10))
        self._panel = panel
        panel.add_widget(Label(text="MATCH OVER", size=theme.FONT_MICRO,
                               colour=theme.GOLD, size_hint_y=None, height=dp(18)))
        self._title = Title(text="", size=theme.FONT_TITLE, size_hint_y=None,
                            height=dp(32))
        panel.add_widget(self._title)
        self._line = Label(text="", size=theme.FONT_SMALL, colour=theme.MUTED,
                           size_hint_y=None, height=dp(20))
        panel.add_widget(self._line)
        panel.add_widget(Label(text="", size=theme.FONT_MICRO, size_hint_y=None,
                               height=dp(6)))
        panel.add_widget(PrimaryButton(text="REMATCH", on_tap=lambda _b: on_rematch()))
        panel.add_widget(PrimaryButton(text="HOME", accent=False,
                                       on_tap=lambda _b: on_home()))
        self.add_widget(panel)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        height = min(self.height * 0.42, dp(270))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def show(self, winner: str, turns: int) -> None:
        won = winner == "USER"
        self._title.text = "You win." if won else ("You lose." if winner != "DRAW" else "A draw.")
        self._line.text = f"The match ended on turn {turns}."
        self.opacity = 1
        self.disabled = False


class PromptSheet(Widget):
    """A rule question the player must answer: a colour, some cards, an order.

    The rules stop at the question, so the answer goes straight back to them.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._on_answer = None
        self._picked: list = []
        self._want = 0
        self._kind = ""
        self._rows: dict = {}
        self._options: list = []
        self._need = dp(200)
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.78)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(14), dp(12)], spacing=dp(8))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(24), spacing=dp(8))
        head.add_widget(Chip(text="THE RULES ASK", colour=theme.GOLD))
        head.add_widget(Label(text="", size=theme.FONT_MICRO))
        self._panel.add_widget(head)

        self._title = Title(text="", size=theme.FONT_HEADING, halign="left",
                            size_hint_y=None, height=dp(48), valign="top")
        self._panel.add_widget(self._title)

        self._hint = Label(text="", size=theme.FONT_SMALL, colour=theme.MUTED,
                           size_hint_y=None, height=dp(20))
        self._panel.add_widget(self._hint)

        self._scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                                  bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._list = BoxLayout(orientation="vertical", size_hint_y=None,
                               spacing=dp(6))
        self._list.bind(minimum_height=self._list.setter("height"))
        self._scroll.add_widget(self._list)
        self._panel.add_widget(self._scroll)

        self._confirm = PrimaryButton(text="CONFIRM", on_tap=lambda _b: self._submit())
        self._panel.add_widget(self._confirm)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        # As tall as the question needs, never more than most of the screen.
        height = min(self.height * 0.8, max(dp(200), self._need))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def show_question(self, kind: str, payload: dict, on_answer) -> "PromptSheet":
        self._kind = kind
        self._on_answer = on_answer
        self._picked = []
        self._rows = {}
        self._options = []
        self._list.clear_widgets()
        cards = list(payload.get("cards") or [])
        options = list(payload.get("options") or [])
        self._options = options
        message = str(payload.get("message") or "").strip()

        if options:
            self._want = 0
            self._title.text = message or "Choose one."
            self._hint.text = "Tap an answer."
            self._confirm.opacity = 0
            self._confirm.disabled = True
            # A card-list question shows the cards, then the answers.
            for card in cards[:6]:
                name = str(getattr(card, "name", card))
                self._list.add_widget(Label(text=f"\u2022 {name}", size=theme.FONT_SMALL,
                                            colour=theme.MUTED, shorten=True,
                                            size_hint_y=None, height=dp(20)))
            for option in options:
                label = str(option).replace("_", " ").title()
                self._list.add_widget(PrimaryButton(
                    text=label, accent=False,
                    on_tap=lambda _b, value=option: self._answer(value)))
            listed = min(len(cards), 6)
            self._need = dp(246 + len(options) * 56 + max(0, len(options) - 1) * 6
                            + listed * 20)
            self._sync()
            return self

        self._want = int(payload.get("num_cards") or len(cards))
        self._title.text = message or f"Choose {self._want} card(s)."
        self._hint.text = (f"Tap to choose. {self._want} needed."
                           if kind == "pick_cards" else "Keep this order, or tap two cards to swap.")
        for card in cards:
            data = _card_dict(card)
            row = CardRow(data, on_tap=self._toggle)
            self._rows[data["id"]] = row
            self._list.add_widget(row)
        self._confirm.opacity = 1
        self._confirm.disabled = False
        self._confirm.children[0].text = (f"TAKE {self._want}" if kind == "pick_cards"
                                         else "KEEP THIS ORDER")
        self._need = dp(246 + len(cards) * 50 + max(0, len(cards) - 1) * 6)
        self._sync()
        self._update_hint()
        return self

    def hide(self) -> None:
        self._on_answer = None
        self._picked = []
        self._rows = {}
        self._list.clear_widgets()

    # ── answers ────────────────────────────────────────────────────────────
    def _answer(self, value) -> None:
        callback, self._on_answer = self._on_answer, None
        if callback:
            callback(value)

    def _toggle(self, data: dict) -> None:
        ref = data.get("ref")
        if ref is None:
            return
        if ref in self._picked:
            self._picked.remove(ref)
        elif self._kind == "order_cards" and self._picked:
            # Second tap on a card in an order question swaps the two.
            index = self._picked.index(self._picked[-1])
            self._picked.insert(index, ref)
        elif len(self._picked) < self._want:
            self._picked.append(ref)
        for key, row in self._rows.items():
            chosen = any(getattr(c, "card_ingame_identifier", None) == key
                         for c in self._picked)
            row.set_border(theme.GOLD if chosen else theme.LINE)
        self._update_hint()

    def answer_first(self) -> bool:
        """Take the first answer on offer. The screenshot runner uses this."""
        if self._kind == "choice" and self._options:
            self._answer(self._options[0])
            return True
        return False

    def _update_hint(self) -> None:
        if self._kind == "pick_cards":
            self._hint.text = f"{len(self._picked)} of {self._want} chosen." 

    def _submit(self) -> None:
        if self._kind == "pick_cards":
            if len(self._picked) < self._want:
                return
            self._answer(list(self._picked))
            return
        if self._kind == "order_cards":
            order = list(self._picked) or [row.card.get("ref") for row in self._rows.values()]
            order = [c for c in order if c is not None]
            self._answer(order)

    def on_touch_down(self, touch):
        # Swallow the touch so the board below cannot take it.
        super().on_touch_down(touch)
        return True


class MatchScreen(Screen):
    """A live match. One board, one feed, one hand."""

    def __init__(self, nav=None, **kwargs):
        super().__init__(**kwargs)
        self.nav = nav
        self.match = None
        self.deck_id = ""
        self.opponent = {}
        self._busy = False

        with self.canvas.before:
            self._bg = Color(*theme.BG)
            self._bg_rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync_bg, size=self._sync_bg)

        root = BoxLayout(orientation="vertical", padding=[dp(14), dp(10)],
                         spacing=dp(8))
        self.add_widget(root)
        self._root = root

        # Top bar
        bar = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(8))
        back = Chip(text="Back", colour=theme.GOLD)
        back.bind(on_touch_down=self._go_home)
        bar.add_widget(back)
        bar.add_widget(Label(text="MATCH", size=theme.FONT_LABEL, colour=theme.MUTED))
        self._turn_chip = Chip(text="T1", colour=theme.GOLD, filled=True)
        bar.add_widget(self._turn_chip)
        root.add_widget(bar)

        # Opponent
        self._opponent_panel = Panel(size_hint_y=None, height=dp(84),
                                     padding=[dp(12), dp(8)], spacing=dp(3))
        top = BoxLayout(size_hint_y=None, height=dp(24), spacing=dp(8))
        self._opp_name = Title(text="Opponent", size=theme.FONT_HEADING, shorten=True)
        top.add_widget(self._opp_name)
        self._opp_diff = Chip(text="", colour=theme.BLUE)
        top.add_widget(self._opp_diff)
        self._opponent_panel.add_widget(top)
        self._opp_counts = Label(text="", size=theme.FONT_MICRO, colour=theme.MUTED,
                                 size_hint_y=None, height=dp(16))
        self._opponent_panel.add_widget(self._opp_counts)
        self._opp_field = Label(text="", size=theme.FONT_MICRO, colour=theme.DIM,
                                shorten=True, size_hint_y=None, height=dp(16))
        self._opponent_panel.add_widget(self._opp_field)
        root.add_widget(self._opponent_panel)

        # Timeline
        self._timeline_panel = Panel(padding=[dp(12), dp(8)], spacing=dp(4))
        self._timeline_panel.add_widget(Label(text="TIMELINE", size=theme.FONT_MICRO,
                                              colour=theme.GOLD, size_hint_y=None,
                                              height=dp(16)))
        self._feed_scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                                       bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._feed = Label(text="", size=theme.FONT_SMALL, wrap=True, markup=True,
                           halign="left", colour=theme.TEXT, size_hint_y=None,
                           valign="top")
        self._feed.bind(texture_size=self._feed.setter("size"))
        self._feed.bind(width=self._sync_feed_width)
        self._feed_scroll.add_widget(self._feed)
        self._timeline_panel.add_widget(self._feed_scroll)
        root.add_widget(self._timeline_panel)

        # Hand and field
        hand_panel = Panel(size_hint_y=None, height=dp(300),
                           padding=[dp(10), dp(8)], spacing=dp(4))
        head = BoxLayout(size_hint_y=None, height=dp(22), spacing=dp(8))
        head.add_widget(Label(text="YOUR HAND", size=theme.FONT_MICRO,
                              colour=theme.GOLD))
        self._mana = ManaRow()
        head.add_widget(self._mana)
        self._power_chip = Chip(text="POWER", colour=theme.GOLD)
        self._power_chip.bind(on_touch_down=self._use_power)
        head.add_widget(self._power_chip)
        hand_panel.add_widget(head)
        self._hand_scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                                       bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._hand_box = BoxLayout(orientation="vertical", size_hint_y=None,
                                   spacing=dp(6))
        self._hand_box.bind(minimum_height=self._hand_box.setter("height"))
        self._hand_scroll.add_widget(self._hand_box)
        hand_panel.add_widget(self._hand_scroll)
        root.add_widget(hand_panel)

        # Footer
        footer = Panel(size_hint_y=None, height=dp(72), padding=[dp(12), dp(8)],
                       spacing=dp(6))
        line = BoxLayout(spacing=dp(8))
        left = BoxLayout(orientation="vertical", spacing=dp(2))
        self._hint = Label(text="", size=theme.FONT_MICRO, colour=theme.MUTED,
                           size_hint_y=None, height=dp(16))
        left.add_widget(self._hint)
        self._power = Label(text="", size=theme.FONT_MICRO, colour=theme.GOLD,
                            size_hint_y=None, height=dp(16))
        left.add_widget(self._power)
        line.add_widget(left)
        self._end_button = PrimaryButton(text="END PHASE", on_tap=lambda _b: self._end())
        self._end_button.size_hint_x = None
        self._end_button.width = dp(140)
        line.add_widget(self._end_button)
        footer.add_widget(line)
        root.add_widget(footer)

        self._sheet = CardSheet(on_close=self._close_sheet, on_action=self._use_card)
        self._result = ResultSheet(on_home=lambda: self.nav("home"),
                                   on_rematch=self._rematch)
        self._prompt = PromptSheet()

    # ── lifecycle ──────────────────────────────────────────────────────────
    def _sync_bg(self, *_):
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size

    def prepare(self, deck_id: str, opponent: dict) -> None:
        """Set the two seats going, then paint them."""
        self.deck_id = deck_id
        self.opponent = opponent or {}
        for child in (self._sheet, self._result, self._prompt):
            if child.parent is self:
                self.remove_widget(child)
        self._prompt.hide()
        self._feed.text = "Dealing the decks…"
        self._hand_box.clear_widgets()
        Clock.schedule_once(lambda *_: self._deal(), 0.05)

    def _deal(self) -> None:
        from engine import facade

        try:
            match = facade.start_match(self.deck_id, self.opponent.get("deck", ""))
            match.answer_with(self._ask)
        except Exception as exc:
            traceback.print_exc()
            self._feed.text = f"[color={_hex(theme.DANGER)}]The match could not start: {exc}[/color]"
            self.match = None
            return
        self.match = match
        # The deal can raise a rule question too, so it runs off the UI thread.
        self._run(match.begin)

    # ── the job thread ─────────────────────────────────────────────────────
    def _run(self, work) -> None:
        """Run one engine action on a worker thread.

        The rules are plain, blocking Python. A rule question has to stop them
        until the player taps, so the action runs off the UI thread and the
        sheet is shown from there with ``Clock.schedule_once``.
        """
        if self._busy or self.match is None:
            return
        self._busy = True
        self._hint.text = "Working…"

        def runner():
            try:
                work()
            except Exception:
                traceback.print_exc()
            finally:
                Clock.schedule_once(lambda *_: self._job_done(), 0)

        threading.Thread(target=runner, daemon=True).start()

    def _job_done(self) -> None:
        self._busy = False
        self._hide_prompt()
        self.refresh()

    def _ask(self, kind: str, payload: dict):
        """Answer a rule question. Called on the job thread; blocks until a tap."""
        if kind not in ("choice", "pick_cards", "order_cards", "card_list_question"):
            return None
        print(f"[match] the rules ask: {kind}")
        done = threading.Event()
        answer: dict = {"value": None}

        def deliver(value) -> None:
            answer["value"] = value
            done.set()

        Clock.schedule_once(lambda *_: self._show_prompt(kind, payload, deliver), 0)
        done.wait()
        print(f"[match] answered: {kind}")
        Clock.schedule_once(lambda *_: self._hide_prompt(), 0)
        return answer["value"]

    def _show_prompt(self, kind: str, payload: dict, deliver) -> None:
        self._prompt.pos = self.pos
        self._prompt.size = self.size
        self._prompt.show_question(kind, payload, deliver)
        if self._prompt.parent is not self:
            self.add_widget(self._prompt)

    def _hide_prompt(self) -> None:
        if self._prompt.parent is self:
            self.remove_widget(self._prompt)
        self._prompt.hide()

    def _rematch(self) -> None:
        self.prepare(self.deck_id, self.opponent)

    # ── painting ───────────────────────────────────────────────────────────
    def refresh(self) -> None:
        match = self.match
        if match is None:
            return
        state = match.state()
        actions = match.actions()
        me = state.get("me", {})
        op = state.get("opponent", {})

        self._turn_chip.text = f"T{state.get('turn', 0)} {PHASE_LABEL.get(actions['phase'], actions['phase'])}"
        self._opp_name.text = self.opponent.get("name", "Opponent")
        difficulty = self.opponent.get("difficulty", "")
        self._opp_diff.text = difficulty.title() if difficulty else "AI"
        self._opp_counts.text = (
            f"HAND {op.get('hand_count', 0)}   ·   FIELD {op.get('field_count', 0)}"
            f"   ·   GIRLS {op.get('heroines', 0)}"
        )
        field_names = [c.get("name", "") for c in actions.get("opponent_field", [])]
        self._opp_field.text = "  ·  ".join(field_names) if field_names else "No cards on the field."

        self._mana.set_mana(me.get("pool", {}))
        self._hint.text = self._hint_text(actions)
        power = me.get("power") or "No power"
        self._power.text = str(power).replace("_", " ").title()
        ready = bool(actions.get("can_power"))
        self._power_chip._bg_colour.rgba = theme.GOLD_DIM if ready else theme.PANEL_3
        self._power_chip.color = theme.BG if ready else theme.MUTED
        self._end_button.children[0].colour = (theme.TEXT if actions["can_end"] else theme.DIM)

        self._fill_feed()
        self._fill_hand(actions)

        if match.finished:
            self._show_result()

    def _hint_text(self, actions) -> str:
        if actions["finished"]:
            return "The match is over."
        if not actions["my_turn"]:
            return "The opponent is thinking…"
        if actions["phase"] == "COUNTER_OP":
            return "Counter window. Play an action, or end the phase."
        playable = sum(1 for c in actions["hand"] if c["playable"])
        if playable:
            return f"{playable} card{'s' if playable != 1 else ''} ready. Tap one, or end the phase."
        return "No playable cards. End the phase."

    def _fill_feed(self) -> None:
        events = self.match.events[-70:] if self.match else []
        gold, muted, blue = _hex(theme.GOLD_DIM), _hex(theme.MUTED), _hex(theme.BLUE)
        lines = []
        for event in events:
            tag = "SETUP" if not event["turn"] else f"T{event['turn']}"
            actor = event.get("actor")
            name = ""
            if actor:
                colour = gold if actor == "USER" else blue
                name = f"[color={colour}]{_safe(actor)}[/color]  "
            lines.append(
                f"[color={muted}]{tag:>4}[/color]   {name}{_safe(event['message'])}"
            )
        self._feed.text = "\n".join(lines) or "The feed is empty."
        self._feed.text_size = (max(self._feed_scroll.width - dp(26), 1), None)
        Clock.schedule_once(self._scroll_feed, 0.02)

    def _sync_feed_width(self, *_):
        self._feed.text_size = (max(self._feed.width, 1), None)

    def _scroll_feed(self, *_):
        self._feed_scroll.scroll_y = 0

    def _fill_hand(self, actions) -> None:
        self._hand_box.clear_widgets()
        field = actions.get("field", [])
        if field:
            self._hand_box.add_widget(Label(text="ON YOUR FIELD", size=theme.FONT_MICRO,
                                            colour=theme.GOLD, size_hint_y=None,
                                            height=dp(16)))
            for card in field:
                word = "ACTIVATE" if card.get("activatable") else ""
                self._hand_box.add_widget(CardRow(card, action_word=word,
                                                  on_tap=self._open_card))
        hand = actions.get("hand", [])
        self._hand_box.add_widget(Label(text="IN YOUR HAND", size=theme.FONT_MICRO,
                                        colour=theme.GOLD, size_hint_y=None,
                                        height=dp(16)))
        if not hand:
            self._hand_box.add_widget(Label(text="Empty hand.", size=theme.FONT_SMALL,
                                            colour=theme.DIM, size_hint_y=None,
                                            height=dp(24)))
        for card in hand:
            word = "PLAY" if card.get("playable") else ""
            self._hand_box.add_widget(CardRow(card, action_word=word,
                                              on_tap=self._open_card))
        Clock.schedule_once(lambda *_: setattr(self._hand_scroll, "scroll_y", 1), 0.02)

    # ── actions ────────────────────────────────────────────────────────────
    def _open_card(self, card: dict) -> None:
        if self.match is None or self.match.finished:
            return
        self._sheet.open_card(card, card.get("playable", False),
                              card.get("activatable", False))
        self._sheet.pos = self.pos
        self._sheet.size = self.size
        self.add_widget(self._sheet)

    def _close_sheet(self) -> None:
        if self._sheet.parent is self:
            self.remove_widget(self._sheet)

    def _use_card(self, card: dict) -> None:
        if self._busy or self.match is None:
            return
        self._close_sheet()
        if card.get("activatable") and not card.get("playable"):
            self._run(lambda: self.match.activate(card["id"]))
        else:
            self._run(lambda: self.match.play(card["id"]))

    def _use_power(self, chip, touch):
        """Tap the power chip to spend the deck power for this turn."""
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        if self.match is None or self._busy:
            return True
        if not self.match.actions().get("can_power"):
            return True
        self._run(self.match.use_power)
        return True

    def _end(self) -> None:
        if self._busy or self.match is None:
            return
        self._run(self.match.end_phase)

    def _show_result(self) -> None:
        if self.match is None or not self.match.finished:
            return
        if self._result.parent is self:
            return
        self._result.show(self.match.winner or "DRAW", self.match.state()["turn"])
        self._result.pos = self.pos
        self._result.size = self.size
        self.add_widget(self._result)

    def _go_home(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            self.nav("home")
        return True
