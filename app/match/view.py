"""The match view: text rows, a live rule feed, one clear next step.

No card art here. A card is a text row with its name and cost. Tap a row to
pull the card up: the sheet shows the full text and the Play or Activate
button. The timeline in the middle is the heart of the screen: it says what
the rules just did, newest at the bottom.
"""

from __future__ import annotations

import os
import re
import threading
import time
import traceback

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle, Triangle
from kivy.metrics import dp
from kivy.properties import NumericProperty
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from app import cup, data, haptics, theme
from app.fx import BurstOverlay, mana_palette, pulse, slide_in
from app.kit import Chip, Label, MeterBar, Panel, PrimaryButton, Tappable, Title

ART_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "assets", "cards",
)
# Every phone card face is 360 x 640: the same 9:16 shape as the desktop art.
CARD_RATIO = 360 / 640
MANA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "assets", "mana",
)
CARDBACK_PATH = os.path.join(os.path.dirname(ART_DIR), "cardback.jpg")
DREAM_ICON_PATH = os.path.join(os.path.dirname(ART_DIR), "overlays", "DreamCopy.png")


def _mana_icon(name) -> str:
    """The mana symbol, if the asset build wrote one for this colour."""
    path = os.path.join(MANA_DIR, f"{str(name).title()}.png")
    return path if os.path.exists(path) else ""


def _art_path(number) -> str:
    """The card face, if the asset build wrote one for this card."""
    try:
        path = os.path.join(ART_DIR, f"{int(number)}.jpg")
    except (TypeError, ValueError):
        return ""
    return path if os.path.exists(path) else ""


# Mana colours, rarity and type by card name, loaded once from the pool.
_CARD_FX: dict[str, dict] = {}
_CARD_FX_READY = False


def _load_card_fx_map() -> None:
    """Fill the card FX cache once, before the first card play needs it."""
    global _CARD_FX_READY
    if _CARD_FX_READY:
        return
    _CARD_FX_READY = True
    try:
        for card in data.cards(owned_only=False):
            title = str(card.get("name") or "")
            if not title:
                continue
            costs = card.get("costs") or {}
            _CARD_FX[title] = {
                "mana": [colour for colour in theme.MANA_ORDER
                         if int(costs.get(colour) or 0) > 0],
                "rarity": str(card.get("rarity") or "").upper(),
                "kind": str(card.get("type") or "").upper(),
            }
    except Exception as exc:
        print(f"[match] card fx map failed: {exc}")


MANA_ORDER = ("WHITE", "BLACK", "BLUE", "GREEN", "PINK", "YELLOW", "VIOLET")

TYPE_COLOUR = {
    "HEROINE": theme.GOLD,
    "ACTION": theme.BLUE,
    "EVENT": theme.GREEN,
    "ITEM": theme.MUTED,
    "CHARM": theme.MANA["VIOLET"],
}

class TypePunch(Widget):
    """A small punch shape that says a row's card type without a letter.

    Action is a play triangle, Event a spark diamond, Heroine a circle, Item a
    square and Charm a ring. The shape reads on its own; the type colour is a
    quiet second cue.
    """

    SIDE = 9

    def __init__(self, kind, **kwargs):
        kwargs.setdefault("size_hint", (None, 1))
        kwargs.setdefault("width", dp(14))
        super().__init__(**kwargs)
        self.kind = str(kind or "").upper()
        with self.canvas:
            self._ink = Color(*TYPE_COLOUR.get(self.kind, theme.MUTED))
            if self.kind == "EVENT":
                self._parts = [
                    Triangle(points=[0, 0, 0, 0, 0, 0]),
                    Triangle(points=[0, 0, 0, 0, 0, 0]),
                ]
            elif self.kind == "ACTION":
                self._parts = [Triangle(points=[0, 0, 0, 0, 0, 0])]
            elif self.kind == "ITEM":
                self._parts = [Rectangle(pos=(0, 0), size=(0, 0))]
            elif self.kind == "CHARM":
                self._parts = [Line(width=dp(2), circle=(0, 0, 1))]
            else:
                self._parts = [Ellipse(pos=(0, 0), size=(0, 0))]
        self.bind(pos=self._sync, size=self._sync)
        self._sync()

    def _sync(self, *_):
        side = dp(self.SIDE)
        cx = self.x + self.width / 2
        cy = self.y + self.height / 2
        half = side / 2
        if self.kind == "ACTION":
            self._parts[0].points = [
                cx - half * 0.65, cy - half,
                cx - half * 0.65, cy + half,
                cx + half, cy,
            ]
            return
        if self.kind == "EVENT":
            self._parts[0].points = [
                cx, cy + half, cx - half, cy, cx + half, cy,
            ]
            self._parts[1].points = [
                cx, cy - half, cx - half, cy, cx + half, cy,
            ]
            return
        if self.kind == "CHARM":
            self._parts[0].circle = (cx, cy, max(half - dp(1), dp(1)))
            return
        part = self._parts[0]
        part.pos = (cx - half, cy - half)
        part.size = (side, side)


def _type_punch(kind):
    """A punch shape for a known card type, or None when the type is unknown."""
    kind_name = str(kind or "").upper()
    if kind_name not in TYPE_COLOUR:
        return None
    return TypePunch(kind_name)

# The rival's turn is paced: a wait before the next step, and a shorter one
# between phase changes so the turn does not drag.
AI_PLAY_PAUSE = 1.5
AI_STEP_PAUSE = 0.4
AI_PLAY_KINDS = ("play_card", "activate_charm", "use_deck_power")
# When the coin flip gives the rival the first turn, the board is still blank.
# Hold the rival back so the hand is on screen first.
AI_FIRST_TURN_QUIET = 5.0

# A play takes the board for a moment, then gives it back.
PLAY_FLASH_SECONDS = 2.4
# A turn change or counter window sits over the timeline feed for a moment.
TURN_BANNER_SECONDS = 1.5
TURN_BANNER_FONT = 34
# A rule question nobody answers must not hold the rules (or the next match)
# forever. Ten minutes is longer than any read of a card.
ASK_TIMEOUT = 600
# New cards slip into the hand one after another, not all at once.
SLIDE_STAGGER = 0.07
SLIDE_SECONDS = 0.26
# The play line, up to the card name. A log line often adds a sentence after
# it ("... played Ripple in Time. Spent 1 BLUE."), and that tail is not a name.
PLAY_LINE = re.compile(r"^(USER|OP) played (.+?)(?: in response to [^.]+)?\.(?:\s|$)")
ACTIVATED_LINE = re.compile(r"^Activated (.+?)\.(?:\s|$)")

# The rule words a question can use, said in plain English under the question.
MECHANIC = {
    "MULLIGAN": "Yes keeps this hand. No draws a fresh one.",
    "TUCK": "Tuck: put the card on the bottom of your deck.",
    "FLIP": "Flip: put the card on the top of your deck.",
    "PEAK": "Peak: look at the top card of a deck.",
    "DREAM": "Dream: look at the top cards and take one.",
    "RECALL": "Recall: play a card again from your used pile.",
    "SILENCE": "Silence: the card's text stops working.",
    "GATHER": "Gather: add mana for this turn.",
    "WEAVE": "Weave: put a card on the field for free.",
    "PLUCK": "Pluck: take a card from a deck into your hand.",
    "DISCARD": "Discard: put the card in your used pile.",
    "SPARK": "Spark: how many cards you played this turn.",
    "SURGE": "Surge: a count of cards in play.",
}


def _explain(text: str) -> str:
    """One plain line for the rule word the question uses, if it uses one."""
    upper = str(text).upper()
    for word, line in MECHANIC.items():
        if word in upper:
            return line
    return ""

PHASE_LABEL = {
    "PRE_GAME": "Dealing",
    "TURN_START": "Turn start",
    "DRAW": "Draw",
    "MAIN_ONE": "Main",
    "COUNTER_OP": "Counter",
    "MAIN_TWO": "Main two",
    "TURN_END": "Turn end",
}

# The order of a turn, one row each in the phase sheet.
TURN_PHASES = (
    ("TURN_START", "Turn start", "Start-of-turn effects."),
    ("DRAW", "Draw", "Draw a card for the turn."),
    ("MAIN_ONE", "Main one", "Play cards and activate charms."),
    ("COUNTER_OP", "Counter Op", "The other seat may respond."),
    ("MAIN_TWO", "Main two", "A second main step after a counter play."),
    ("TURN_END", "Turn end", "End-of-turn effects, then the turn passes."),
)


def _hex(colour) -> str:
    """A theme tuple as the #rrggbb string Kivy markup wants."""
    return "#{:02x}{:02x}{:02x}".format(
        int(colour[0] * 255), int(colour[1] * 255), int(colour[2] * 255)
    )


def _safe(text: str) -> str:
    """Escape the few characters Kivy markup reads."""
    return str(text).replace("&", "&amp;").replace("[", "&#91;").replace("]", "&#93;")


def _owner_name(card) -> str:
    """The seat that owns a card: ``USER`` or ``OP``. Empty when unknown."""
    owner = getattr(card, "owner", None)
    if owner is None and isinstance(card, dict):
        owner = card.get("owner")
    if isinstance(owner, str):
        return owner
    return str(getattr(owner, "name", "") or "")


def _card_dict(card) -> dict:
    """A rule card object as the row widgets read it. The object rides along."""
    owner = _owner_name(card)
    if isinstance(card, dict):
        # A card that is already plain data only needs a ref to answer with.
        data = dict(card)
        data.setdefault("id", data.get("number", ""))
        data.setdefault("ref", card)
        data.setdefault("owner", owner)
        data.setdefault("dreamed", bool(card.get("is_dream_created",
                                                  card.get("is_dreamed", False))))
        return data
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
        "dreamed": bool(getattr(card, "is_dream_created", False)),
        "playable": False,
        "activatable": False,
        "owner": owner,
        "ref": card,
    }


class ManaDot(Widget):
    """A plain dot in a mana colour: the stand-in when no picture ships."""

    def __init__(self, colour, **kwargs):
        super().__init__(size_hint=(None, None), size=(dp(16), dp(16)), **kwargs)
        with self.canvas:
            self._tint = Color(*colour)
            self._dot = Ellipse()
        self.bind(pos=self._sync, size=self._sync)
        self._sync()

    def _sync(self, *_):
        radius = dp(4)
        self._dot.pos = (self.center_x - radius, self.center_y - radius)
        self._dot.size = (radius * 2, radius * 2)


class ManaSymbol(AnchorLayout):
    """A mana picture. A dark colour sits on a pale disc, or it would vanish.

    Black's own symbol is black: on the dark plates it read as nothing at all.
    """

    def __init__(self, name, size, **kwargs):
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("size", (size, size))
        kwargs.setdefault("pos_hint", {"center_y": 0.5})
        super().__init__(**kwargs)
        colour = theme.mana_colour(name)
        if 0.299 * colour[0] + 0.587 * colour[1] + 0.114 * colour[2] < 0.35:
            with self.canvas.before:
                Color(*theme.LINE[:3], 0.9)
                self._disc = Ellipse()
            self.bind(pos=self._sync_disc, size=self._sync_disc)
            self._sync_disc()
        path = _mana_icon(name)
        if path:
            self.add_widget(Image(source=path, fit_mode="contain"))
        else:
            self.add_widget(ManaDot(colour))

    def _sync_disc(self, *_):
        self._disc.pos = self.pos
        self._disc.size = self.size


class Pip(BoxLayout):
    """One mana colour: its symbol, then how much is left of its capacity.

    The count reads "left/capacity", for example "1/3". The symbol is the
    game's own mana picture. A missing picture falls back to a plain dot in the
    right colour.
    """

    SYMBOL = dp(14)
    DIGIT = dp(6)

    def __init__(self, name, count, capacity=None, **kwargs):
        text = str(count) if capacity is None else f"{count}/{capacity}"
        kwargs.setdefault("orientation", "horizontal")
        # A fixed size: a laid-out child must never keep the default 100 px.
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("size", (self.SYMBOL + dp(4) + self.DIGIT * len(text), dp(18)))
        kwargs.setdefault("spacing", dp(1))
        super().__init__(**kwargs)
        self.add_widget(ManaSymbol(name, self.SYMBOL))
        # A label left to its own size never wraps: the count stays on one line.
        self.add_widget(Label(text=text, size=theme.FONT_MICRO,
                              colour=theme.TEXT if count else theme.DIM,
                              halign="left", size_hint=(None, None),
                              text_size=(None, None), height=dp(16),
                              width=self.DIGIT * len(text),
                              pos_hint={"center_y": 0.5}))


class ManaCost(BoxLayout):
    """A card's cost as symbols and counts: the White face, then the number.

    A heroine cost wears the game's own Heroine symbol, so "this card wants a
    girl" reads as a picture, not as the word "girl".
    """

    GIRL = "HEROINE"

    def __init__(self, costs=None, girl=0, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("height", dp(18))
        kwargs.setdefault("spacing", dp(4))
        kwargs.setdefault("pos_hint", {"center_y": 0.5})
        super().__init__(**kwargs)
        self.bind(minimum_width=self.setter("width"))
        self.set_costs(costs, girl)

    def set_costs(self, costs, girl=0) -> None:
        """Draw one pip per colour the card costs, then its girl cost."""
        self.clear_widgets()
        costs = costs or {}
        for name in MANA_ORDER:
            amount = int(costs.get(name, 0) or 0)
            if amount:
                self.add_widget(Pip(name, amount))
        girl = int(girl or 0)
        if girl:
            self.add_widget(Pip(self.GIRL, girl))


class ManaRow(BoxLayout):
    """The mana, colour by colour: how much is left, then the capacity.

    A colour shows while it has any capacity, so a spent colour stays in sight.
    A colour with no capacity and no mana is dropped.
    """

    def __init__(self, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("height", dp(18))
        kwargs.setdefault("spacing", dp(5))
        super().__init__(**kwargs)
        self.bind(minimum_width=self.setter("width"))
        self._last = None
        # The pip of each colour, so a change can float up from the right one.
        self._slots = {}

    def slot(self, name):
        """The pip of one colour, or None when that colour is not shown."""
        return self._slots.get(str(name).upper())

    def set_mana(self, pool, capacity=None) -> None:
        pool = {k: int(v or 0) for k, v in (pool or {}).items()}
        capacity = {k: int(v or 0) for k, v in (capacity or {}).items()}
        key = (tuple(sorted(pool.items())), tuple(sorted(capacity.items())))
        if key == self._last:
            return
        self._last = key
        self.clear_widgets()
        self._slots = {}
        for name in MANA_ORDER:
            amount = pool.get(name, 0)
            total = max(capacity.get(name, 0), amount)
            if total or amount:
                pip = Pip(name, amount, total or None)
                self._slots[name] = pip
                self.add_widget(pip)
        if not self.children:
            self.add_widget(Label(text="no mana", size=theme.FONT_MICRO, colour=theme.DIM,
                                  size_hint=(None, None), width=dp(52), height=dp(18)))


class PlayFlash(Widget):
    """A played card takes the board over: the face, big, on a dimmed screen.

    It covers the rival's panel and the timeline, so the face reads at a glance.
    No text goes above it: the face already says which card it is.
    """

    FACE = 360 / 640
    pop = NumericProperty(1.0)

    def __init__(self, **kwargs):
        # A plain size: the screen would stretch a hinted child to fill it.
        kwargs.setdefault("size_hint", (None, None))
        super().__init__(**kwargs)
        with self.canvas.before:
            self._dim = Color(*theme.BG[:3], 0.94)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
            self._tint_colour = Color(1, 1, 1, 0.0)
            self._tint_rect = Rectangle(pos=self.pos, size=self.size)
            self._glow_colour = Color(1, 1, 1, 0.0)
            self._glow = RoundedRectangle(pos=self.pos, size=self.size,
                                          radius=[dp(14)])
        self.bind(pos=self._sync, size=self._sync, pop=self._sync)
        self._art = Image(fit_mode="contain")
        self.add_widget(self._art)
        self._dream = Image(source="", fit_mode="contain", opacity=0)
        self.add_widget(self._dream)
        # A card the asset build wrote no face for still gets its name, big.
        self._word = Label(text="", size=theme.FONT_TITLE, colour=theme.GOLD,
                           wrap=True, halign="center", valign="middle")
        self.add_widget(self._word)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        self._tint_rect.pos = self.pos
        self._tint_rect.size = self.size
        margin = dp(14)
        room_w = max(self.width - margin * 2, 1)
        room_h = max(self.height - margin * 2, 1)
        face_h = room_h
        face_w = face_h * self.FACE
        if face_w > room_w:
            face_w = room_w
            face_h = face_w / self.FACE
        scale = max(0.55, min(1.05, float(self.pop)))
        face_w *= scale
        face_h *= scale
        left = self.x + (self.width - face_w) / 2
        foot = self.y + (self.height - face_h) / 2
        self._art.size = (face_w, face_h)
        self._art.pos = (left, foot)
        if self._dream.opacity > 0:
            dream_size = face_w * 0.28
            dream_margin = face_w * 0.05
            self._dream.size = (dream_size, dream_size)
            self._dream.pos = (left + face_w - dream_size - dream_margin,
                               foot + face_h - dream_size - dream_margin)
        self._glow.pos = (left - dp(8), foot - dp(8))
        self._glow.size = (face_w + dp(16), face_h + dp(16))
        self._word.pos = (self.x + margin, self.y + margin)
        self._word.size = (room_w, room_h)
        self._word.text_size = (room_w, None)

    def show(self, art: str, text: str, colour, colours=None,
             rarity: str = "", dreamed: bool = False) -> "PlayFlash":
        """Show the face with a colour tint, rim glow and a quick pop."""
        if art:
            self._art.source = art
        if dreamed and os.path.exists(DREAM_ICON_PATH):
            if self._dream.source != DREAM_ICON_PATH:
                self._dream.source = DREAM_ICON_PATH
            self._dream.opacity = 1
        else:
            self._dream.opacity = 0
        self._word.text = "" if art else text
        self._word.color = colour
        palette = [tuple(tint[:3]) for tint in (colours or []) if tint]
        if not palette:
            palette = [tuple(colour[:3])]
        primary = palette[0]
        mix = tuple(sum(tint[i] for tint in palette) / len(palette)
                    for i in range(3))
        self._tint_colour.rgba = (mix[0], mix[1], mix[2], 0.22)
        self._glow_colour.rgba = (primary[0], primary[1], primary[2], 0.55)
        target = self._art if art else self._word
        other = self._word if art else self._art
        Animation.cancel_all(self, "pop")
        Animation.cancel_all(target, "opacity")
        Animation.cancel_all(other, "opacity")
        other.opacity = 0
        self.pop = 0.86
        target.opacity = 0.25
        Animation(pop=1.0, d=0.16, t="out_back").start(self)
        Animation(opacity=1.0, d=0.12, t="out_quad").start(target)
        self._sync()
        return self


class ManaProduce(BoxLayout):
    """Mana symbols for one kind of gain, with a slash between colours.

    A Capacity preview wears the Capacity mark before its colours, so a player
    sees at once that the Item raises Mana Capacity instead of giving mana to
    spend now.
    """

    SYMBOL = dp(14)
    SLASH = dp(7)
    CAPACITY = "CAPACITY"

    def __init__(self, colours, capacity=False, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint", (None, 1))
        kwargs.setdefault("spacing", dp(1))
        super().__init__(**kwargs)
        self.bind(minimum_width=self.setter("width"))
        if capacity:
            self.add_widget(ManaSymbol(self.CAPACITY, self.SYMBOL))
        for index, name in enumerate(colours or []):
            if index:
                self.add_widget(self._slash())
            self.add_widget(ManaSymbol(name, self.SYMBOL))

    def _slash(self):
        return Label(text="/", size=theme.FONT_MICRO, colour=theme.MUTED,
                     size_hint=(None, None), width=self.SLASH, height=dp(16),
                     halign="center", pos_hint={"center_y": 0.5})


class ManaPreview(BoxLayout):
    """What an Item can give, as symbols right after its name in the hand.

    Pool mana comes first, then Mana Capacity when the Item raises it.
    """

    def __init__(self, mana=(), capacity=(), **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint", (None, 1))
        kwargs.setdefault("spacing", dp(4))
        super().__init__(**kwargs)
        self.bind(minimum_width=self.setter("width"))
        if mana:
            self.add_widget(ManaProduce(mana))
        if capacity:
            self.add_widget(ManaProduce(capacity, capacity=True))


class CardNameLine(BoxLayout):
    """A card name, then the symbols of the mana it can make.

    The name hugs its own text so the symbols sit next to it, and it shortens
    only when name and symbols will not fit on the line.
    """

    def __init__(self, name, colour, size, preview=None, height=None, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("spacing", dp(6))
        if height is not None:
            kwargs.setdefault("size_hint_y", None)
            kwargs.setdefault("height", height)
        super().__init__(**kwargs)
        self._preview = preview
        self.label = Label(text=name, size=size, colour=colour, shorten=True,
                           shorten_from="right", size_hint_x=None)
        self.add_widget(self.label)
        if preview is not None:
            self.add_widget(preview)
        natural = self._text_width(name)
        self._natural = natural + dp(2) if natural > 1 else 0.0
        self.bind(width=self._fit)
        if preview is not None:
            preview.bind(width=self._fit)
        self._fit()

    def _text_width(self, text) -> float:
        """The natural width of the name, in pixels."""
        try:
            return float(self.label._label.get_extents(text)[0])
        except Exception:
            return 0.0

    def _fit(self, *_):
        room = self.width
        if self._preview is not None:
            room -= self._preview.width + self.spacing
        room = max(room, dp(10))
        self.label.width = min(self._natural, room) if self._natural else room


class CardRow(Tappable):
    """One card as a text row. Gold edge when it can be used now.

    Two shapes: the roomy row (name, then type and cost) and the compact row
    (one line, cost on the right). A big hand uses the compact row so every
    card stays on the screen without a scroll.
    """

    def __init__(self, card, action_word="", on_tap=None, compact=False,
                 height=None, mana_preview=False, show_type=False,
                 on_long_press=None, **kwargs):
        self.card = card
        self.on_tap = on_tap
        self.on_long_press = on_long_press
        self._action_word = action_word
        self._compact = bool(compact)
        self._show_type = bool(show_type)
        # A hand Item previews the colours it can add, as symbols by its name.
        self._mana_gives = []
        self._capacity_gives = []
        if mana_preview and str(card.get("type", "")).upper() == "ITEM":
            text = card.get("text")
            self._mana_gives = data.item_generated_mana_colours(text)
            self._capacity_gives = data.item_capacity_colours(text)
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", height or (dp(32) if compact else dp(50)))
        kwargs.setdefault("padding", [dp(10), dp(2)] if compact else [dp(10), dp(4)])
        kwargs.setdefault("spacing", dp(0))
        self._usable = bool(card.get("playable") or card.get("activatable"))
        kwargs.setdefault("colour", theme.PANEL_2 if self._usable else theme.BG_SOFT)
        kwargs.setdefault("border", theme.GOLD_DIM if self._usable else theme.LINE)
        # A hand card wears the same colours as its row on the collection screen.
        kwargs.setdefault("tint", theme.card_colours(card.get("cost"), card.get("type"),
                                                   card.get("text")))
        super().__init__(**kwargs)
        if compact:
            self._add_compact()
        else:
            self._add_roomy()

    def _name_label(self, size, height=None):
        """The card name, with the mana an Item can give right beside it."""
        name = self.card.get("name", "Card")
        colour = theme.TEXT if self._usable else theme.MUTED
        if self._mana_gives or self._capacity_gives:
            preview = ManaPreview(self._mana_gives, self._capacity_gives)
            line = CardNameLine(name, colour, size, preview=preview,
                                height=height)
            self._name = line.label
            return line
        kwargs = {"size_hint_y": None, "height": height} if height else {}
        self._name = Label(text=name, size=size, colour=colour,
                           shorten=True, **kwargs)
        return self._name

    def _dream_badge(self, size):
        """The Dream copy mark, or None when this card is not a Dream copy."""
        if not self.card.get("dreamed") or not os.path.exists(DREAM_ICON_PATH):
            return None
        return Image(source=DREAM_ICON_PATH, fit_mode="contain",
                     size_hint=(None, None), size=(size, size),
                     pos_hint={"center_y": 0.5})

    def _add_roomy(self) -> None:
        self._name = self._name_label(theme.FONT_BODY, dp(22))
        self.add_widget(self._name)
        meta = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(18),
                         spacing=dp(6))
        badge = self._dream_badge(dp(16))
        if badge is not None:
            meta.add_widget(badge)
        meta.add_widget(Label(text=self._meta_text(), size=theme.FONT_MICRO, markup=True,
                              colour=theme.DIM, shorten=True))
        # The cost wears the game's own mana symbols, not letters.
        if self._has_cost():
            meta.add_widget(ManaCost(self.card.get("cost"),
                                     girl=self.card.get("girl_cost")))
        if self._action_word:
            meta.add_widget(Label(text=self._action_word, size=theme.FONT_MICRO,
                                  colour=theme.GOLD, size_hint_x=None, width=dp(58),
                                  halign="right"))
        self.add_widget(meta)

    def _add_compact(self) -> None:
        """One line: the name, then what it costs or the word that says it is ready."""
        line = BoxLayout(orientation="horizontal", spacing=dp(6))
        if self._show_type:
            punch = _type_punch(self.card.get("type"))
            if punch is not None:
                line.add_widget(punch)
        self._name = self._name_label(theme.FONT_SMALL)
        line.add_widget(self._name)
        right = BoxLayout(orientation="horizontal", size_hint_x=None, spacing=dp(4),
                          pos_hint={"center_y": 0.5})
        right.bind(minimum_width=right.setter("width"))
        badge = self._dream_badge(dp(16))
        if badge is not None:
            right.add_widget(badge)
        # The cost always shows, even when the card can be played now: the gold
        # edge already says it is ready. A card with no cost says what it is.
        if self._has_cost():
            right.add_widget(ManaCost(self.card.get("cost"),
                                      girl=self.card.get("girl_cost")))
        elif self._action_word:
            right.add_widget(Label(text=self._action_word, size=theme.FONT_MICRO,
                                   colour=theme.GOLD, size_hint_x=None, width=dp(56),
                                   halign="right", shorten=True))
        else:
            right.add_widget(Label(text=self._free_word(), size=theme.FONT_MICRO,
                                   colour=theme.GOLD if self._usable else theme.DIM,
                                   size_hint_x=None, width=dp(56), halign="right",
                                   shorten=True))
        line.add_widget(right)
        self.add_widget(line)

    def _has_cost(self) -> bool:
        """True when the card asks for mana or for a girl, so it shows a symbol."""
        return bool(self.card.get("cost")) or bool(self.card.get("girl_cost"))

    def _free_word(self) -> str:
        """A card with no cost says what it is instead: free, or its type."""
        kind_name = str(self.card.get("type", ""))
        return "free" if kind_name == "ITEM" else kind_name.title()

    def _meta_text(self) -> str:
        card = self.card
        kind_name = str(card.get("type", ""))
        tint = _hex(TYPE_COLOUR.get(kind_name, theme.MUTED))
        bits = [f"[color={tint}]{kind_name.title()}[/color]"]
        costs = card.get("cost") or {}
        if card.get("frozen"):
            bits.append("frozen")
        if card.get("silenced"):
            bits.append("silenced")
        if not costs and kind_name == "ITEM":
            bits.append("free")
        if card.get("show_owner"):
            owner = str(card.get("owner") or "").upper()
            if owner in ("USER", "OP"):
                tag = "YOURS" if owner == "USER" else "RIVAL'S"
                colour = _hex(theme.GOLD if owner == "USER" else theme.BLUE)
                bits.append(f"[color={colour}]{tag}[/color]")
        return "  ·  ".join(bits)

    def set_order(self, number) -> None:
        """Say which place this card takes, or none at all.

        An ordering question needs the number on the row: a gold edge alone
        does not tell the player which card is first.
        """
        if getattr(self, "_name", None) is None:
            return
        name = self.card.get("name", "Card")
        if number:
            self._name.text = f"{number}. {name}"
            self._name.color = theme.GOLD
        else:
            self._name.text = name
            self._name.color = theme.TEXT if self._usable else theme.MUTED

    def press_look(self):
        self.set_colour(theme.PANEL_3)

    def tap_action(self):
        if self.on_tap:
            self.on_tap(self.card)

    def long_press_action(self):
        if self.on_long_press:
            self.on_long_press(self.card)


class BlindRow(Tappable):
    """A face-down card: its colours, and nothing else.

    Pluck asks the player to choose without knowing what the card is, so this
    row hides the name and the cost. Only the colour stripe speaks.
    """

    def __init__(self, card, on_tap=None, height=None, **kwargs):
        self.card = card
        self.on_tap = on_tap
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", height or dp(44))
        kwargs.setdefault("padding", [dp(10), dp(6)])
        kwargs.setdefault("colour", theme.PANEL_2)
        kwargs.setdefault("border", theme.LINE)
        colours = theme.card_colours(card.get("cost"), card.get("type"),
                                     card.get("text"))
        super().__init__(tint=colours, **kwargs)
        # Stronger than a normal row: here the colours are the whole message.
        self.set_tint(colours, 0.8)

    def press_look(self):
        self.set_colour(theme.PANEL_3)

    def tap_action(self):
        if self.on_tap:
            self.on_tap(self.card)


class CardSheet(Widget):
    """The pulled-up card: the face fills the top of the screen.

    The face is a picture of the card, rule text included, so it gets four
    fifths of the screen. The strip under it repeats the text in screen type and
    holds the one action.
    """

    FACE_SHARE = 0.8
    # Two buttons need room under the face, so the face gives some up.
    FACE_SHARE_ACTION = 0.58
    # The read-only collection sheet with the holo switch also needs room for
    # its rule text, so the face gives up more than usual.
    FACE_SHARE_HOLO = 0.66

    def __init__(self, on_close, on_action, on_toggle_holo=None, **kwargs):
        super().__init__(**kwargs)
        self._on_close = on_close
        self._on_action = on_action
        self._on_toggle_holo = on_toggle_holo
        self._card = None
        self._has_art = False
        self._holo = None
        self._holo_on = False
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.9)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        # The face: a plain field; the image keeps its own ratio inside it.
        self._face = Widget()
        self._art = Image(fit_mode="contain")
        self._face.add_widget(self._art)
        self._dream = Image(source="", fit_mode="contain", opacity=0)
        self._face.add_widget(self._dream)
        self._face.bind(pos=self._sync_face, size=self._sync_face)
        self.add_widget(self._face)

        self._panel = Panel(padding=[dp(14), dp(10)], spacing=dp(6))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        self._kind = Chip(text="CARD", colour=theme.GOLD)
        head.add_widget(self._kind)
        self._name = Title(text="", size=theme.FONT_HEADING, shorten=True)
        head.add_widget(self._name)
        # A full finger target: the small pill itself was easy to miss.
        close = Chip(text="Close", colour=theme.MUTED,
                     min_width=dp(76), min_height=dp(44))
        close.bind(on_touch_down=self._tap_close)
        head.add_widget(close)
        self._panel.add_widget(head)

        # The cost reads as symbols; the line keeps room for the girl count and
        # the card number.
        cost_line = BoxLayout(orientation="horizontal", size_hint_y=None,
                              height=dp(18), spacing=dp(8))
        self._cost_mana = ManaCost()
        cost_line.add_widget(self._cost_mana)
        self._cost = Label(text="", size=theme.FONT_MICRO, colour=theme.MUTED,
                           shorten=True)
        cost_line.add_widget(self._cost)
        self._panel.add_widget(cost_line)

        # The free holo on/off switch, shown only in the collection's card sheet
        # and only when the card has a holo style saved.
        self._holo_row = BoxLayout(orientation="horizontal", size_hint_y=None,
                                   height=0, spacing=dp(8))
        self._holo_chip = Chip(text="HOLO", colour=theme.GOLD)
        self._holo_row.add_widget(self._holo_chip)
        self._holo_button = PrimaryButton(text="TURN HOLO ON", height=dp(44),
                                          on_tap=lambda _b: self._toggle_holo())
        self._holo_row.add_widget(self._holo_button)
        self._holo_row.opacity = 0
        self._holo_row.disabled = True
        self._panel.add_widget(self._holo_row)

        body = ScrollView(do_scroll_x=False, bar_width=dp(2),
                          bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._text = Label(text="", size=theme.FONT_SMALL, wrap=True, halign="left",
                           colour=theme.TEXT, size_hint_y=None, valign="top")
        self._text.bind(texture_size=self._text.setter("size"))
        body.add_widget(self._text)
        self._panel.add_widget(body)

        self._hint = Label(text="", size=theme.FONT_MICRO, colour=theme.DIM,
                           size_hint_y=None, height=dp(16))
        self._panel.add_widget(self._hint)

        self._action = PrimaryButton(text="PLAY", on_tap=lambda _b: self._act())
        self._panel.add_widget(self._action)
        # Two ways out of a pulled-up hand card: use it, or leave it.
        self._put_back = PrimaryButton(text="PUT BACK", accent=False,
                                       on_tap=lambda _b: self._on_close())
        self._panel.add_widget(self._put_back)
        self._show_action = True

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        holo_row = getattr(self, "_holo_row", None)
        if self._show_action:
            share = self.FACE_SHARE_ACTION
        elif holo_row is not None and holo_row.height > 0:
            share = self.FACE_SHARE_HOLO
        else:
            share = self.FACE_SHARE
        face_height = self.height * share if self._has_art else 0
        self._face.pos = (self.x, self.y + self.height - face_height)
        self._face.size = (self.width, face_height)
        self._face.opacity = 1 if self._has_art else 0
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, self.height - face_height)
        self._place_holo()

    def _sync_face(self, *_):
        self._art.pos = self._face.pos
        self._art.size = self._face.size
        self._place_dream()

    def _place_dream(self) -> None:
        """Put the Dream copy mark over the top-right corner of the face."""
        x, y, w, h = self._art_rect()
        if w <= 0 or h <= 0:
            return
        size = w * 0.28
        margin = w * 0.05
        self._dream.size = (size, size)
        self._dream.pos = (x + w - size - margin, y + h - size - margin)

    # ── holo overlay ───────────────────────────────────────────────────────
    def cleanup_holo(self) -> None:
        """Stop the overlay clock and remove the holo widget, if any."""
        holo = getattr(self, "_holo", None)
        if holo is not None:
            try:
                holo.cleanup()
            except Exception:
                pass
            if holo.parent is not None:
                holo.parent.remove_widget(holo)
        self._holo = None

    def _art_rect(self):
        """Where the card picture is drawn inside the face (fit_mode contain)."""
        if not self._has_art:
            return (0, 0, 0, 0)
        width, height = self._face.width, self._face.height
        if width <= 1 or height <= 1:
            return (0, 0, 0, 0)
        if width / height > CARD_RATIO:
            draw_h = height
            draw_w = draw_h * CARD_RATIO
        else:
            draw_w = width
            draw_h = draw_w / CARD_RATIO
        x = self._face.x + (width - draw_w) / 2
        y = self._face.y + (height - draw_h) / 2
        return (x, y, draw_w, draw_h)

    def _place_holo(self) -> None:
        holo = getattr(self, "_holo", None)
        if holo is None:
            return
        x, y, w, h = self._art_rect()
        if w <= 0 or h <= 0:
            return
        holo.pos = (x, y)
        holo.size = (w, h)
        holo._card_size = (w, h)

    def _start_holo(self, number) -> None:
        """Put the saved holo overlay on the face when this card has one."""
        self.cleanup_holo()
        if not number:
            return
        try:
            cfg = data.holo_config(number)
        except Exception as exc:
            print(f"[card] holo config failed: {exc}")
            return
        if not cfg or not cfg.get("enabled", False):
            return
        asset = data.holo_asset_path(cfg.get("pattern", "1"))
        if not asset:
            return
        x, y, w, h = self._art_rect()
        if w <= 0 or h <= 0:
            return
        try:
            from HoloCardWidget import HoloCardWidget

            holo = HoloCardWidget(card_number=int(number), card_size=(w, h),
                                  overlay_source=asset)
        except Exception as exc:
            print(f"[card] holo overlay skipped: {exc}")
            return
        holo.pos = (x, y)
        holo.size = (w, h)
        self._face.add_widget(holo)
        try:
            holo.load_and_start(start_clock=True)
        except Exception as exc:
            print(f"[card] holo start failed: {exc}")
            self.cleanup_holo()
            return
        self._holo = holo

    def _refresh_holo_toggle(self, number) -> None:
        """Show the holo switch when this sheet may toggle this card."""
        row = getattr(self, "_holo_row", None)
        if row is None:
            return
        cfg = None
        if number and self._on_toggle_holo is not None:
            try:
                cfg = data.holo_config(number)
            except Exception as exc:
                print(f"[card] holo toggle read failed: {exc}")
                cfg = None
        if not cfg:
            self._holo_on = False
            row.height = 0
            row.opacity = 0
            row.disabled = True
            return
        enabled = bool(cfg.get("enabled"))
        self._holo_on = enabled
        self._holo_chip.text = f"HOLO {cfg.get('pattern', '1')}"
        self._holo_button.set_text("TURN HOLO OFF" if enabled else "TURN HOLO ON")
        self._holo_button.set_accent(enabled)
        row.height = dp(44)
        row.opacity = 1
        row.disabled = False

    def _toggle_holo(self) -> None:
        """Flip the holo on or off for this card (free, no ticket)."""
        if self._card is None or self._on_toggle_holo is None:
            return
        number = self._card.get("number") or 0
        if not number:
            return
        result = self._on_toggle_holo(int(number)) or {}
        if result.get("error"):
            self._hint.text = str(result["error"])
            return
        self._start_holo(number)
        self._refresh_holo_toggle(number)

    def open_card(self, card: dict, can_play: bool, can_activate: bool,
                  show_action: bool = True) -> "CardSheet":
        # A read-only sheet (the Cards screen) hides the action button and the
        # hint that belongs to it, and gives the room to the text.
        self.cleanup_holo()
        self._show_action = bool(show_action)
        for button in (self._action, self._put_back):
            button.opacity = 1 if show_action else 0
            button.disabled = not show_action
            button.height = dp(theme.TAP_PREFERRED + 8) if show_action else 0
        self._hint.opacity = 1 if show_action else 0
        self._hint.height = dp(16) if show_action else 0
        self._card = card
        self._kind.text = str(card.get("type", "CARD")).upper()
        self._name.text = card.get("name", "Card")
        costs = card.get("cost") or {}
        # The girl cost is a symbol too, so the line under it stays short.
        self._cost_mana.set_costs(costs, card.get("girl_cost"))
        bits = []
        number = card.get("number") or 0
        if number:
            bits.append(f"Card {number}")
        note = str(card.get("note") or "").strip()
        if note:
            bits.append(note)
        self._cost.text = ("  ·  ".join(bits) if bits else "No cost")
        text = card.get("text") or "No text on this card."
        self._text.halign = "left"
        # Card text comes from XML with line breaks and indents; one line reads
        # better in a narrow sheet.
        self._text.text = " ".join(text.split())
        self._text.text_size = (max(self.width - dp(40), 1), None)
        art = _art_path(number)
        self._art.source = art
        self._has_art = bool(art)
        if card.get("dreamed") and os.path.exists(DREAM_ICON_PATH):
            if self._dream.source != DREAM_ICON_PATH:
                self._dream.source = DREAM_ICON_PATH
            self._dream.opacity = 1
        else:
            self._dream.opacity = 0
        self._refresh_holo_toggle(number)
        self._sync()
        self._place_dream()
        self._start_holo(number)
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
            haptics.tap()
            self._on_close()
        return True

    def on_touch_down(self, touch):
        # Swallow the touch so the board below cannot take it.
        super().on_touch_down(touch)
        return True


class ResultSheet(Widget):
    """Match over: who won, and the ways on."""

    def __init__(self, on_home, on_rematch, on_deck=None, on_summary=None, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.8)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)
        panel = Panel(padding=[dp(20), dp(20)], spacing=dp(8))
        self._panel = panel
        panel.add_widget(Label(text="MATCH OVER", size=theme.FONT_MICRO,
                               colour=theme.GOLD, size_hint_y=None, height=dp(18)))
        self._title = Title(text="", size=theme.FONT_TITLE, size_hint_y=None,
                            height=dp(32))
        panel.add_widget(self._title)
        self._line = Label(text="", size=theme.FONT_SMALL, colour=theme.MUTED,
                           size_hint_y=None, height=dp(20))
        panel.add_widget(self._line)
        self._reward = Label(text="", size=theme.FONT_SMALL, colour=theme.GOLD,
                             size_hint_y=None, height=dp(20), shorten=True)
        panel.add_widget(self._reward)
        panel.add_widget(Label(text="", size=theme.FONT_MICRO, size_hint_y=None,
                               height=dp(6)))
        self._rematch = PrimaryButton(text="REMATCH", height=dp(48),
                                      on_tap=lambda _b: on_rematch())
        panel.add_widget(self._rematch)
        panel.add_widget(PrimaryButton(text="CHECK OUT DECK", accent=False,
                                       height=dp(48),
                                       on_tap=lambda _b: on_deck and on_deck()))
        panel.add_widget(PrimaryButton(text="MATCH SUMMARY", accent=False,
                                       height=dp(48),
                                       on_tap=lambda _b: on_summary and on_summary()))
        panel.add_widget(PrimaryButton(text="HOME", accent=False, height=dp(48),
                                       on_tap=lambda _b: on_home()))
        self.add_widget(panel)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        height = min(self.height * 0.62, dp(400))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def set_first_button(self, text: str) -> None:
        """Relabel the loud button: a Cup match goes back to the bracket."""
        self._rematch.children[0].text = text

    def show(self, winner: str, turns: int, reward: dict | None = None) -> None:
        won = winner == "USER"
        self._title.text = "You win." if won else ("You lose." if winner != "DRAW" else "A draw.")
        self._line.text = f"The match ended on turn {turns}."
        reward = reward or {}
        note = reward.get("note") or ""
        if note:
            self._reward.text = note
            self.opacity = 1
            self.disabled = False
            return
        bits = []
        gold = int(reward.get("gold") or 0)
        if gold:
            bits.append(f"+{gold} gold")
        item = reward.get("item") or {}
        if item:
            name = item.get("item_name") or item.get("item_id") or "a prize"
            bits.append(f"{name} to your inventory")
        golden_key = int(reward.get("golden_key") or 0)
        if golden_key:
            many = "s" if golden_key != 1 else ""
            bits.append(f"Golden Key{many} to your inventory")
        materials = reward.get("materials") or {}
        if isinstance(materials, dict) and materials.get("text"):
            bits.append(materials["text"])
        self._reward.text = "  \u00b7  ".join(bits) or "No reward this time."
        self.opacity = 1
        self.disabled = False


class CardFace(Tappable):
    """One card face in a strip: a picture, and a tap to read the card.

    When the rules name a card in a question, the face says which card it is
    faster than a line of text does.
    """

    RATIO = 360 / 640

    def __init__(self, card, on_tap=None, on_long_press=None, width=None, **kwargs):
        self.card = card
        self.on_tap = on_tap
        self.on_long_press = on_long_press
        width = width or dp(96)
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("size", (width, width / self.RATIO))
        kwargs.setdefault("padding", [dp(2), dp(2)])
        kwargs.setdefault("colour", theme.PANEL_2)
        kwargs.setdefault("border", theme.GOLD_DIM)
        super().__init__(**kwargs)
        face = FloatLayout(size_hint=(1, 1))
        # A FloatLayout leaves a child without pos_hint at (0, 0), so the
        # picture must ask for the layout's own corner to stay in the frame.
        fill = {"x": 0, "y": 0}
        art = _art_path(card.get("number"))
        if art:
            face.add_widget(Image(source=art, fit_mode="contain", pos_hint=fill))
        else:
            # No face ships for this card: its name is all there is.
            face.add_widget(Label(text=card.get("name", "Card"),
                                  size=theme.FONT_MICRO, colour=theme.TEXT,
                                  wrap=True, halign="center", valign="middle",
                                  pos_hint=fill))
        if card.get("dreamed") and os.path.exists(DREAM_ICON_PATH):
            face.add_widget(Image(source=DREAM_ICON_PATH, fit_mode="contain",
                                  size_hint=(0.28, 0.28),
                                  pos_hint={"right": 0.95, "top": 0.95}))
        self.add_widget(face)

    def press_look(self):
        self.set_colour(theme.PANEL_3)

    def tap_action(self):
        if self.on_tap:
            self.on_tap(self.card)

    def long_press_action(self):
        if self.on_long_press:
            self.on_long_press(self.card)


class PromptSheet(Widget):
    """A rule question the player must answer: a colour, some cards, an order.

    The rules stop at the question, so the answer goes straight back to them.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._on_answer = None
        self._picked: list = []
        self._want = 0
        self._optional = False
        self._kind = ""
        self._rows: dict = {}
        self._options: list = []
        self._need = dp(200)
        # A folded sheet leaves the hand open under it. The rules still wait.
        self._minimised = False
        self._restore = None
        # Set by the match screen: tap a card to read it while the rules wait.
        self.on_inspect = None
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.78)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(14), dp(12)], spacing=dp(8))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(24), spacing=dp(8))
        head.add_widget(Chip(text="THE RULES ASK", colour=theme.GOLD))
        head.add_widget(Label(text="", size=theme.FONT_MICRO))
        # Fold the question away and look at the hand under it.
        self._hide_chip = Chip(text="HIDE", colour=theme.MUTED, min_height=dp(18))
        self._hide_chip.bind(on_touch_down=self._tap_minimise)
        head.add_widget(self._hide_chip)
        self._panel.add_widget(head)

        # Which card or deck power raised this question. In a chain of effects
        # this line says where the current question came from.
        self._source = Label(text="", size=theme.FONT_MICRO, colour=theme.GOLD_DIM,
                             markup=True, shorten=True, size_hint_y=None,
                             height=0, opacity=0)
        self._panel.add_widget(self._source)

        self._title = Title(text="", size=theme.FONT_HEADING, halign="left",
                            size_hint_y=None, height=dp(48), valign="top")
        self._panel.add_widget(self._title)

        # One plain line under the question: what the rule word means.
        self._explain = Label(text="", size=theme.FONT_SMALL, colour=theme.GOLD_DIM,
                              wrap=True, halign="left", valign="middle",
                              size_hint_y=None, height=0, opacity=0)
        self._panel.add_widget(self._explain)

        # The cards a question names, as faces. The strip swipes sideways, so
        # ten cards still show at the same height.
        self._faces = BoxLayout(orientation="horizontal", size_hint=(None, 1),
                                spacing=dp(6))
        self._faces.bind(minimum_width=self._faces.setter("width"))
        self._face_scroll = ScrollView(do_scroll_x=True, do_scroll_y=False,
                                       size_hint_y=None, height=0, opacity=0,
                                       bar_width=dp(2),
                                       bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._face_scroll.add_widget(self._faces)
        self._face_scroll.bind(width=self._centre_faces)
        self._panel.add_widget(self._face_scroll)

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

        # While the sheet is folded, this chip is the way back to it. It names
        # the state of the match, not the sheet: a decision is still waiting.
        self._restore = Chip(text="PENDING DECISION", colour=theme.GOLD, filled=True)
        self._restore.bind(on_touch_down=self._tap_restore)
        self._restore.opacity = 0
        self.add_widget(self._restore)
        self.bind(pos=self._sync_restore, size=self._sync_restore)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        # As tall as the question needs, never more than most of the screen.
        height = 0 if self._minimised else min(self.height * 0.8, max(dp(200), self._need))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)
        # A question built before the screen had its size gets a squeezed list
        # that stays at the left edge. The list follows its window every time.
        room = self._scroll.width
        if room > 1 and abs(self._list.width - room) > 0.5:
            self._list.width = room
        self._sync_restore()

    def _to_top(self, *_):
        """A new question always reads from its first row."""
        if not self._scroll.height or not self._list.height:
            return
        self._scroll.scroll_x = 0
        self._scroll.scroll_y = 1
        self._scroll.update_from_scroll()

    def _sync_restore(self, *_):
        if self._restore is None:
            return
        # Under the top bar, not over it, so Back stays where the eye knows it.
        self._restore.pos = (self.right - self._restore.width - dp(14),
                             self.top - self._restore.height - dp(54))

    # ── folded away ────────────────────────────────────────────────────────
    def set_minimised(self, value: bool) -> None:
        """Fold the question down so the hand below can be seen and used."""
        self._minimised = bool(value)
        self._panel.opacity = 0 if self._minimised else 1
        self._dim.a = 0.16 if self._minimised else 0.78
        self._restore.opacity = 1 if self._minimised else 0
        self._hide_chip.text = "SHOW" if self._minimised else "HIDE"
        self._sync()

    def _tap_minimise(self, chip, touch):
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        haptics.tap()
        self.set_minimised(True)
        return True

    def _tap_restore(self, chip, touch):
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        haptics.tap()
        self.set_minimised(False)
        return True

    def _fill_faces(self, cards) -> None:
        """Show the cards a question names as faces, or clear the strip."""
        self._faces.clear_widgets()
        for card in cards or []:
            self._faces.add_widget(CardFace(card, on_tap=self._inspect,
                                            on_long_press=self._inspect))
        height = dp(176) if cards else 0
        self._face_scroll.height = height
        self._face_scroll.opacity = 1 if cards else 0
        self._centre_faces()

    def _centre_faces(self, *_):
        """One or two cards sit centred; a long strip starts at the edge."""
        if not self._faces.children:
            return
        # The space comes from the cards alone: the strip's own padding is part
        # of its minimum width, so reading that width back pushed the faces to
        # the right of the window.
        kids = self._faces.children
        cards = sum(child.width for child in kids)
        gaps = self._faces.spacing * max(0, len(kids) - 1)
        spare = (self._face_scroll.width - dp(24)) - (cards + gaps)
        side = max(spare / 2, 0)
        self._faces.padding = [side, 0, side, 0]

    def show_question(self, kind: str, payload: dict, on_answer) -> "PromptSheet":
        self._kind = kind
        self._on_answer = on_answer
        self._picked = []
        self._optional = False
        self._rows = {}
        self._options = []
        self._list.clear_widgets()
        self._fill_faces([])
        cards = list(payload.get("cards") or [])
        options = list(payload.get("options") or [])
        self._options = options
        message = str(payload.get("message") or "").strip()
        explain = _explain(message)
        self._explain.text = explain
        self._explain.height = dp(34) if explain else 0
        self._explain.opacity = 1 if explain else 0
        source = payload.get("source") or {}
        source_name = str(source.get("name") or "").strip() if isinstance(source, dict) else ""
        if source_name:
            bits = [f"[color={_hex(theme.DIM)}]FROM[/color]"]
            bits.append(f"[color={_hex(theme.GOLD)}]{_safe(source_name)}[/color]")
            kind_name = str(source.get("type") or "").strip().title()
            if kind_name:
                bits.append(f"[color={_hex(theme.DIM)}]{_safe(kind_name)}[/color]")
            owner = str(source.get("owner") or "").upper()
            if owner == "USER":
                bits.append(f"[color={_hex(theme.GOLD_DIM)}]YOUR CARD[/color]")
            elif owner == "OP":
                bits.append(f"[color={_hex(theme.BLUE)}]RIVAL'S CARD[/color]")
            self._source.text = "  ·  ".join(bits)
            self._source.height = dp(18)
            self._source.opacity = 1
        else:
            self._source.text = ""
            self._source.height = 0
            self._source.opacity = 0
        extra = (dp(34) if explain else 0) + (dp(20) if source_name else 0)

        if options:
            self._want = 0
            self._title.text = message or "Choose one."
            self._hint.text = ("Tap a card to read it, then answer." if cards
                               else "Tap an answer.")
            self._confirm.opacity = 0
            self._confirm.disabled = True
            # The answers come first, so they never sit below the cards.
            for option in options:
                label = str(option).replace("_", " ").title()
                # A colour answer wears its colour, so the four or six choices
                # read at a glance instead of as a list of words.
                tint = theme.MANA.get(str(option).upper())
                self._list.add_widget(PrimaryButton(
                    text=label, accent=False, tint=tint,
                    on_tap=lambda _b, value=option: self._answer(value)))
            # Then the cards themselves, as their own faces. The rules name a
            # card; the face is what the player reads. A tap opens it fully.
            faces = []
            if cards:
                faces = [_card_dict(card) for card in cards]
                self._fill_faces(faces)
            strip = dp(182) if faces else 0
            self._need = (dp(246 + len(options) * 56 + max(0, len(options) - 1) * 6)
                          + strip + extra)
            self._sync()
            self._settle()
            return self

        self._want = int(payload.get("num_cards") or len(cards))
        self._optional = bool(payload.get("optional"))
        self._title.text = message or f"Choose {self._want} card(s)."
        # Pluck is a blind pick: the row shows the card's colours only, never
        # its name or its cost. Reading it would defeat the rule.
        blind = "PLUCK" in message.upper()
        if kind != "pick_cards":
            self._hint.text = "Tap in order. Hold a card to read it."
        elif blind:
            if self._optional:
                self._hint.text = f"Choose up to {self._want} blind. You may skip."
            else:
                self._hint.text = f"Choose {self._want} blind. Only the colours show."
        elif self._optional:
            self._hint.text = f"Choose up to {self._want}. Tap SKIP for none. Hold to read."
        else:
            self._hint.text = f"Tap to choose. {self._want} needed. Hold to read."

        # Target picks can mix both seats' cards. Group them under clear
        # ownership headers and mark every row with who owns it.
        rows = [(card, _card_dict(card)) for card in cards]
        owners = {str(data.get("owner") or "").upper() for _card, data in rows}
        show_owner = bool(owners & {"USER", "OP"})
        header_count = 0
        if show_owner:
            groups = []
            for owner, label, colour in (
                ("USER", "YOUR CARDS", theme.GOLD),
                ("OP", "RIVAL'S CARDS", theme.BLUE),
            ):
                group = [(c, d) for c, d in rows
                         if str(d.get("owner") or "").upper() == owner]
                if group:
                    groups.append((label, colour, group))
            rest = [(c, d) for c, d in rows
                    if str(d.get("owner") or "").upper() not in ("USER", "OP")]
            if rest:
                groups.append(("OTHER CARDS", theme.MUTED, rest))
        else:
            groups = [(None, theme.GOLD, rows)] if rows else []
        for label, colour, group in groups:
            if label:
                header_count += 1
                self._list.add_widget(Label(
                    text=label, size=theme.FONT_MICRO, colour=colour,
                    size_hint_y=None, height=dp(20)))
            for _card, data in group:
                if show_owner and str(data.get("owner") or "").upper() in ("USER", "OP"):
                    data["show_owner"] = True
                row = (BlindRow(data, on_tap=self._toggle) if blind
                       else CardRow(data, on_tap=self._toggle,
                                    on_long_press=self._inspect))
                self._rows[data["id"]] = row
                self._list.add_widget(row)
        self._confirm.opacity = 1
        self._confirm.disabled = False
        if kind == "pick_cards":
            self._confirm.children[0].text = (
                ("SKIP" if not self._picked else f"TAKE {len(self._picked)}")
                if self._optional else f"TAKE {self._want}")
        else:
            self._confirm.children[0].text = "KEEP THIS ORDER"
        lines = len(cards) + header_count
        self._need = (dp(246) + dp(50) * len(cards) + dp(20) * header_count
                      + dp(6) * max(0, lines - 1) + extra)
        self._sync()
        self._settle()
        self._update_hint()
        return self

    def _settle(self) -> None:
        """Lay the list out now, and again on the next frames.

        A sheet is built before it is on screen, so its scroll window still has
        its old, small width while the rows are added. Kivy lays a box out on
        the next frame, so the rows were drawn squeezed to the left. One pass
        here, and one on each of the next frames, puts them square.
        """
        self._lay_out()
        Clock.schedule_once(self._lay_out, 0)
        Clock.schedule_once(self._lay_out, 0.08)

    def _lay_out(self, *_):
        self._panel.do_layout()
        room = self._scroll.width
        if room > 1 and abs(self._list.width - room) > 0.5:
            self._list.width = room
        self._list.do_layout()
        self._to_top()

    def hide(self) -> None:
        self._on_answer = None
        self._picked = []
        self._optional = False
        self._rows = {}
        self._list.clear_widgets()
        self._fill_faces([])
        self.set_minimised(False)

    # ── answers ────────────────────────────────────────────────────────────
    def _answer(self, value) -> None:
        callback, self._on_answer = self._on_answer, None
        if callback:
            callback(value)

    def _inspect(self, data: dict) -> None:
        """Read one card while the question waits: opens the card, answers nothing."""
        if self.on_inspect:
            self.on_inspect(data)

    def _toggle(self, data: dict) -> None:
        ref = data.get("ref")
        if ref is None:
            return
        if ref in self._picked:
            self._picked.remove(ref)
        elif self._kind == "order_cards":
            # An order question numbers the cards as they are tapped.
            self._picked.append(ref)
        elif len(self._picked) < self._want:
            self._picked.append(ref)
        self._paint_rows()
        self._update_hint()

    def _place(self, ref) -> int:
        """The place this card takes in the order, or 0 when it has none.

        Cards are compared, not hashed: a rule card object is the answer
        itself, and it need not be hashable.
        """
        for index, picked in enumerate(self._picked):
            if picked is ref or picked == ref:
                return index + 1
        return 0

    def _paint_rows(self) -> None:
        """Mark the picks: a gold edge, and in an order question a number."""
        ordering = self._kind == "order_cards"
        for row in self._rows.values():
            ref = row.card.get("ref")
            place = self._place(ref)
            row.set_border(theme.GOLD if place else theme.LINE)
            if ordering:
                row.set_order(place)

    def answer_first(self) -> bool:
        """Take the first answer on offer. The screenshot runner uses this."""
        if self._options:
            self._answer(self._options[0])
            return True
        return False

    def _update_hint(self) -> None:
        if self._kind == "pick_cards":
            picked = len(self._picked)
            if self._optional:
                self._hint.text = (f"{picked} of up to {self._want} chosen. Tap TAKE, or SKIP for none."
                                   if picked else
                                   f"Choose up to {self._want}. Tap SKIP to choose none.")
                if self._confirm.children:
                    self._confirm.children[0].text = f"TAKE {picked}" if picked else "SKIP"
            else:
                self._hint.text = f"{picked} of {self._want} chosen."
        elif self._kind == "order_cards":
            placed = len(self._picked)
            if not placed:
                self._hint.text = "Tap the card that goes first."
            elif placed >= self._want:
                self._hint.text = "Every place is set. Tap KEEP THIS ORDER."
            else:
                self._hint.text = f"Place {placed} is set. Tap the next card."

    def _submit(self) -> None:
        if self._kind == "pick_cards":
            if self._optional:
                if len(self._picked) > self._want:
                    return
                self._answer(list(self._picked))
                return
            if len(self._picked) < self._want:
                return
            self._answer(list(self._picked))
            return
        if self._kind == "order_cards":
            # The tapped cards first, in their numbered order. A card left
            # untapped keeps the place it already has on the list.
            order = [ref for ref in self._picked if ref is not None]
            for row in self._rows.values():
                ref = row.card.get("ref")
                if ref is not None and not any(ref == c for c in order):
                    order.append(ref)
            self._answer(order)

    def on_touch_down(self, touch):
        if self._minimised:
            # The question is folded away: the board under it takes the touch.
            return self._tap_restore(self._restore, touch)
        # Swallow the touch so the board below cannot take it.
        super().on_touch_down(touch)
        return True


class _RewardRow(Tappable):
    """One Journey prize: its text, one tap to take it."""

    def __init__(self, text, on_tap, **kwargs):
        self.on_tap = on_tap
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(64))
        kwargs.setdefault("padding", [dp(12), dp(8)])
        kwargs.setdefault("colour", theme.PANEL_2)
        kwargs.setdefault("border", theme.GOLD_DIM)
        super().__init__(**kwargs)
        self.add_widget(Label(text=text, size=theme.FONT_SMALL, colour=theme.TEXT,
                              wrap=True, halign="left", valign="middle",
                              size_hint_y=None, height=dp(46)))

    def press_look(self):
        self.set_colour(theme.PANEL_3)

    def tap_action(self):
        if self.on_tap:
            self.on_tap()


class RewardSheet(Widget):
    """A claimed Journey's prize menu. One tap takes one prize."""

    def __init__(self, on_pick, **kwargs):
        super().__init__(**kwargs)
        self._on_pick = on_pick
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.88)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(14), dp(12)], spacing=dp(8))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(8))
        head.add_widget(Chip(text="JOURNEY CLAIMED", colour=theme.GOLD, filled=True))
        self._panel.add_widget(head)
        self._title = Title(text="Choose your prize.", size=theme.FONT_HEADING,
                            size_hint_y=None, height=dp(28), shorten=True)
        self._panel.add_widget(self._title)
        self._hint = Label(text="Tap one. The rules resolve it at once.",
                           size=theme.FONT_MICRO, colour=theme.MUTED,
                           size_hint_y=None, height=dp(16))
        self._panel.add_widget(self._hint)

        self._list = BoxLayout(orientation="vertical", size_hint_y=None,
                               spacing=dp(6))
        self._list.bind(minimum_height=self._list.setter("height"))
        self._panel.add_widget(self._list)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        height = min(self.height * 0.5, dp(420))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def show(self, options) -> "RewardSheet":
        self._list.clear_widgets()
        for option in options or []:
            self._list.add_widget(_RewardRow(
                text=str(option),
                on_tap=lambda value=option: self._on_pick(value),
            ))
        self._panel.height = min(self.height * 0.5, dp(420))
        return self

    def on_touch_down(self, touch):
        # No way past this one: the rules are waiting for the pick.
        super().on_touch_down(touch)
        return True


class JourneySheet(Widget):
    """The shared Journey: what it asks, both seats' progress, and the prize."""

    def __init__(self, on_close, **kwargs):
        super().__init__(**kwargs)
        self._on_close = on_close
        # A sealed Journey is two lines long; it does not need a tall sheet.
        self._compact = False
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.95)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(14), dp(12)], spacing=dp(6))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(8))
        head.add_widget(Chip(text="JOURNEY", colour=theme.GOLD))
        head.add_widget(Label(text="", size=theme.FONT_MICRO))
        close = Chip(text="Close", colour=theme.MUTED)
        close.bind(on_touch_down=self._tap_close)
        head.add_widget(close)
        self._panel.add_widget(head)

        self._name = Title(text="", size=theme.FONT_HEADING, size_hint_y=None,
                           height=dp(28), shorten=True)
        self._panel.add_widget(self._name)
        self._text = Label(text="", size=theme.FONT_SMALL, colour=theme.MUTED,
                           wrap=True, halign="left", size_hint_y=None,
                           height=dp(36), valign="top")
        self._panel.add_widget(self._text)
        self._status = Label(text="", size=theme.FONT_MICRO, colour=theme.GOLD,
                             size_hint_y=None, height=dp(18), shorten=True)
        self._panel.add_widget(self._status)

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                            bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._list = BoxLayout(orientation="vertical", size_hint_y=None,
                               spacing=dp(4))
        self._list.bind(minimum_height=self._list.setter("height"))
        scroll.add_widget(self._list)
        self._panel.add_widget(scroll)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        height = min(self.height * 0.72, dp(230) if self._compact else dp(600))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def show(self, journey: dict) -> "JourneySheet":
        self._list.clear_widgets()
        locked = not journey.get("active") and not (journey.get("completed_by") or "")
        self._compact = locked
        if locked:
            # A Journey keeps its secret until it opens: no goals, no prize.
            self._name.text = "A sealed Journey"
            self._text.text = "Its goals and its prize stay hidden until it opens."
            unlock = int(journey.get("unlock_turn") or 0)
            till = journey.get("turns_until")
            if till == 0:
                self._status.text = "It opens now. Answer your turn to see it."
            elif till == 1:
                self._status.text = "It opens next turn."
            elif unlock:
                self._status.text = f"It opens on turn {unlock}."
            else:
                self._status.text = "It is not open yet."
            self._sync()
            return self
        self._name.text = journey.get("name") or "The Journey"
        self._text.text = journey.get("text") or ""
        done_by = journey.get("completed_by") or ""
        if done_by == "USER":
            status = "Yours. The prize arrives at the start of your next turn."
        elif done_by:
            status = "The rival claimed this one."
        elif journey.get("active"):
            status = "Live now. Finish it before your rival does."
        else:
            status = (f"Not live yet. It opens on turn {journey.get('unlock_turn')}.")
        self._status.text = status

        objectives = journey.get("objectives") or []
        progress = journey.get("progress") or {}
        for title, key in (("YOU", "USER"), ("RIVAL", "OP")):
            self._list.add_widget(Label(text=title, size=theme.FONT_MICRO,
                                        colour=theme.GOLD, size_hint_y=None,
                                        height=dp(18)))
            counts = progress.get(key) or []
            for index, objective in enumerate(objectives):
                current = counts[index] if index < len(counts) else 0
                target = max(1, int(objective.get("count") or 1))
                self._list.add_widget(self._objective(objective["text"],
                                                      int(current), target))

        rewards = journey.get("rewards") or []
        self._list.add_widget(Label(text="THE PRIZE", size=theme.FONT_MICRO,
                                    colour=theme.GOLD, size_hint_y=None,
                                    height=dp(18)))
        for reward in rewards:
            self._list.add_widget(Label(text=f"\u2022 {reward['text']}",
                                        size=theme.FONT_SMALL, colour=theme.TEXT,
                                        wrap=True, halign="left", size_hint_y=None,
                                        height=dp(34), valign="middle"))
        if not rewards:
            self._list.add_widget(Label(text="The menu arrives when the Journey is claimed.",
                                        size=theme.FONT_SMALL, colour=theme.DIM,
                                        size_hint_y=None, height=dp(20)))
        return self

    def _objective(self, text: str, current: int, target: int):
        """One objective: the line, the count, and a thin bar for the progress."""
        box = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(30),
                        spacing=dp(3))
        line = BoxLayout(size_hint_y=None, height=dp(18), spacing=dp(6))
        # No shorten here: Kivy centres shortened text, and this line reads left.
        line.add_widget(Label(text=text, size=theme.FONT_SMALL, colour=theme.TEXT,
                              halign="left"))
        done = current >= target
        line.add_widget(Label(text=f"{min(current, target)}/{target}",
                              size=theme.FONT_MICRO,
                              colour=theme.GOLD if done else theme.MUTED,
                              size_hint_x=None, width=dp(38), halign="right"))
        box.add_widget(line)
        box.add_widget(MeterBar(value=current / target,
                                colour=theme.GOLD if done else theme.GOLD_DIM))
        return box

    def _tap_close(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            self._on_close()
        return True

    def on_touch_down(self, touch):
        # Swallow the touch so the board below cannot take it.
        super().on_touch_down(touch)
        return True


class UsedSheet(Widget):
    """The used pile, card by card. One tap opens the full card."""

    def __init__(self, on_close, on_pick, **kwargs):
        super().__init__(**kwargs)
        self._on_close = on_close
        self._on_pick = on_pick
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.86)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(14), dp(12)], spacing=dp(6))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(8))
        head.add_widget(Chip(text="USED PILE", colour=theme.GOLD))
        head.add_widget(Label(text="", size=theme.FONT_MICRO))
        close = Chip(text="Close", colour=theme.MUTED)
        close.bind(on_touch_down=self._tap_close)
        head.add_widget(close)
        self._panel.add_widget(head)

        self._title = Title(text="", size=theme.FONT_HEADING, size_hint_y=None,
                            height=dp(24), shorten=True)
        self._panel.add_widget(self._title)
        self._status = Label(text="", size=theme.FONT_MICRO, colour=theme.MUTED,
                             size_hint_y=None, height=dp(16))
        self._panel.add_widget(self._status)

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                            bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._list = BoxLayout(orientation="vertical", size_hint_y=None,
                               spacing=dp(4))
        self._list.bind(minimum_height=self._list.setter("height"))
        scroll.add_widget(self._list)
        self._panel.add_widget(scroll)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        # Tall enough for several rows, never more than most of the screen.
        height = min(self.height * 0.62, dp(520))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def show(self, cards, mine: bool = True) -> "UsedSheet":
        cards = list(cards or [])
        self._list.clear_widgets()
        self._title.text = "Your used pile" if mine else "The rival's used pile"
        plural = "" if len(cards) == 1 else "s"
        self._status.text = (f"{len(cards)} card{plural}. Tap one to read it."
                             if cards else "This pile is empty.")
        if not cards:
            self._list.add_widget(Label(text="Nothing has gone to this pile yet.",
                                        size=theme.FONT_SMALL, colour=theme.DIM,
                                        size_hint_y=None, height=dp(28)))
        for card in cards:
            self._list.add_widget(CardRow(card, compact=True, height=dp(34),
                                          show_type=True, on_tap=self._on_pick))
        self._sync()
        return self

    def _tap_close(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            self._on_close()
        return True

    def on_touch_down(self, touch):
        # Swallow the touch so the board below cannot take it.
        super().on_touch_down(touch)
        return True


class CardbackButton(Tappable):
    """The deck's back, in the foot of the board: one tap lists the deck.

    The deck is never in order, so the button is a small cardback plate, not a
    text chip: it reads as the pile it opens.
    """

    def __init__(self, on_tap=None, **kwargs):
        self.on_tap = on_tap
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("size", (dp(30), dp(42)))
        kwargs.setdefault("padding", [dp(2), dp(2)])
        kwargs.setdefault("colour", theme.PANEL_2)
        kwargs.setdefault("border", theme.GOLD_DIM)
        super().__init__(**kwargs)
        # The pile wears the card back the player equipped in the Card Backs
        # shop, falling back to the default back when none is chosen.
        # The pile's own back fills the plate; a card back is a pattern, so a
        # clipped edge costs nothing. The plain mark stays ready when no art
        # is shipped.
        # A stack fills the plate: the hidden DECK mark must not take half
        # the button and push the card back up out of the centre.
        stack = FloatLayout(size_hint=(1, 1))
        fill = {"x": 0, "y": 0}
        self._art = Image(source="", fit_mode="contain", opacity=0,
                          size_hint=(1, 1), pos_hint=fill)
        stack.add_widget(self._art)
        self._fallback = Label(text="DECK", size=theme.FONT_MICRO,
                               colour=theme.GOLD, halign="center",
                               valign="middle", size_hint=(1, 1),
                               pos_hint=fill)
        stack.add_widget(self._fallback)
        self.add_widget(stack)
        self.set_source(data.equipped_cardback_path() or CARDBACK_PATH)

    def set_source(self, source: str) -> None:
        """Show the current equipped card back, or the plain DECK mark."""
        path = str(source or "")
        show = bool(path and os.path.exists(path))
        if show:
            if self._art.source != path:
                self._art.source = path
                self._art.reload()
            self._art.opacity = 1
            self._fallback.opacity = 0
        else:
            self._art.opacity = 0
            self._fallback.opacity = 1

    def press_look(self):
        self.set_colour(theme.PANEL_3)
        self.set_border(theme.GOLD)

    def tap_action(self):
        if self.on_tap:
            self.on_tap(self)


class DeckRow(Panel):
    """One card of the deck: its colours, its name, and how many are left."""

    def __init__(self, name, count, colours=None, kind="", **kwargs):
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(30))
        kwargs.setdefault("padding", [dp(8), dp(2)])
        kwargs.setdefault("spacing", dp(2))
        kwargs.setdefault("colour", theme.BG_SOFT)
        kwargs.setdefault("border", theme.LINE)
        kwargs.setdefault("tint", colours)
        super().__init__(**kwargs)
        line = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(24),
                         spacing=dp(6))
        punch = _type_punch(kind)
        if punch is not None:
            line.add_widget(punch)
        line.add_widget(Label(text=name, size=theme.FONT_SMALL, colour=theme.TEXT,
                              shorten=True))
        line.add_widget(Label(text=f"\u00d7{count}", size=theme.FONT_MICRO,
                              colour=theme.GOLD, size_hint_x=None, width=dp(28),
                              halign="right"))
        self.add_widget(line)


class DecklistSheet(Widget):
    """What is left in your deck, card by card, never in order.

    The pile is the one part of the match the board cannot show, so it gets its
    own sheet, with the deck's power one tap below it.
    """

    def __init__(self, on_close, on_power, **kwargs):
        super().__init__(**kwargs)
        self._on_close = on_close
        self._on_power = on_power
        self._power = {}
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.86)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(14), dp(12)], spacing=dp(6))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(8))
        head.add_widget(Chip(text="DECK", colour=theme.GOLD))
        head.add_widget(Label(text="", size=theme.FONT_MICRO))
        close = Chip(text="Close", colour=theme.MUTED)
        close.bind(on_touch_down=self._tap_close)
        head.add_widget(close)
        self._panel.add_widget(head)

        self._title = Title(text="Your deck", size=theme.FONT_HEADING, size_hint_y=None,
                            height=dp(24), shorten=True)
        self._panel.add_widget(self._title)
        self._status = Label(text="", size=theme.FONT_MICRO, colour=theme.MUTED,
                             size_hint_y=None, height=dp(16))
        self._panel.add_widget(self._status)
        power_row = BoxLayout(orientation="horizontal", size_hint_y=None,
                              height=dp(18), spacing=dp(4))
        self._power_icon = Image(source="", size_hint=(None, 1), width=dp(18),
                                 allow_stretch=True, keep_ratio=True, opacity=0)
        power_row.add_widget(self._power_icon)
        self._power_line = Label(text="", size=theme.FONT_MICRO, colour=theme.GOLD,
                                 size_hint_y=None, height=dp(16), shorten=True)
        power_row.add_widget(self._power_line)
        self._panel.add_widget(power_row)

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                            bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._list = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        self._list.bind(minimum_height=self._list.setter("height"))
        scroll.add_widget(self._list)
        self._panel.add_widget(scroll)

        self._power_button = PrimaryButton(text="DECK POWER", height=dp(44),
                                           on_tap=lambda _b: self._on_power(self._power))
        self._panel.add_widget(self._power_button)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        # Tall enough for a long list, never more than most of the screen.
        height = min(self.height * 0.74, dp(560))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def show(self, cards, power=None) -> "DecklistSheet":
        """Group the pile by name: the order is not shown, the count is."""
        cards = list(cards or [])
        self._power = dict(power or {})
        groups = {}
        for card in cards:
            name = str(card.get("name") or "Card")
            group = groups.setdefault(name, {"count": 0, "card": card})
            group["count"] += 1

        self._list.clear_widgets()
        if cards:
            self._status.text = (f"{len(cards)} cards left, {len(groups)} different. "
                                 "The order stays hidden.")
        else:
            self._status.text = "No cards are left in the deck."
            self._list.add_widget(Label(text="Every card has been drawn.",
                                        size=theme.FONT_SMALL, colour=theme.DIM,
                                        size_hint_y=None, height=dp(28)))
        for name in sorted(groups, key=str.lower):
            group = groups[name]
            card = group["card"]
            colours = theme.card_colours(card.get("cost"), card.get("type"),
                                         card.get("text"))
            self._list.add_widget(DeckRow(name, group["count"], colours,
                                          kind=card.get("type")))

        power_name = self._power.get("name") or "None"
        self._power_line.text = f"Deck Power  \u00b7  {power_name}"
        icon = (self._power.get("icon")
                or data.power_icon(self._power.get("id")
                                   or self._power.get("name") or ""))
        if icon and os.path.exists(str(icon)):
            self._power_icon.source = str(icon)
            self._power_icon.reload()
            self._power_icon.opacity = 1
        else:
            self._power_icon.opacity = 0
        self._sync()
        return self

    def _tap_close(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            self._on_close()
        return True

    def on_touch_down(self, touch):
        # Swallow the touch so the board below cannot take it.
        super().on_touch_down(touch)
        return True


class PowerCostRow(Panel):
    """One colour of a deck power's cost, drawn in that colour."""

    def __init__(self, name, amount, **kwargs):
        colour = theme.GOLD if name == "ANY" else theme.mana_colour(name)
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(34))
        kwargs.setdefault("padding", [dp(8), dp(2)])
        kwargs.setdefault("spacing", dp(2))
        kwargs.setdefault("colour", theme.BG_SOFT)
        kwargs.setdefault("border", theme.LINE)
        super().__init__(tint=[colour], **kwargs)
        # Stronger than a card row: here the colour is the whole message.
        self.set_tint([colour], 0.6)
        line = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(24),
                         spacing=dp(8))
        line.add_widget(Pip(name, amount))
        if name == "ANY":
            words = "Any Mana"
        elif name == "GIRL":
            words = "Girl"
        else:
            words = f"{str(name).title()} Mana"
        line.add_widget(Label(text=words, size=theme.FONT_SMALL, colour=theme.TEXT,
                              shorten=True))
        self.add_widget(line)


class DeckPowerSheet(Widget):
    """The deck's power: its cost in colour-coded rows, its rule text, and a
    button to use it when the rules allow."""

    def __init__(self, on_close, on_activate=None, **kwargs):
        super().__init__(**kwargs)
        self._on_close = on_close
        self._on_activate = on_activate
        self._power = {}
        self._can_use = False
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.9)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(14), dp(12)], spacing=dp(6))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(8))
        head.add_widget(Chip(text="DECK POWER", colour=theme.GOLD))
        head.add_widget(Label(text="", size=theme.FONT_MICRO))
        close = Chip(text="CLOSE", colour=theme.GOLD, filled=True)
        close.bind(on_touch_down=self._tap_close)
        head.add_widget(close)
        self._panel.add_widget(head)

        title_row = BoxLayout(orientation="horizontal", size_hint_y=None,
                              height=dp(28), spacing=dp(6))
        self._power_icon = Image(source="", size_hint=(None, 1), width=dp(26),
                                 allow_stretch=True, keep_ratio=True, opacity=0)
        title_row.add_widget(self._power_icon)
        self._title = Title(text="", size=theme.FONT_HEADING, size_hint_y=None,
                            height=dp(28), shorten=True)
        title_row.add_widget(self._title)
        self._panel.add_widget(title_row)
        self._status = Label(text="Used once a turn, for its mana cost.",
                             size=theme.FONT_MICRO, colour=theme.MUTED,
                             size_hint_y=None, height=dp(16), shorten=True)
        self._panel.add_widget(self._status)

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                            bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._list = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        self._list.bind(minimum_height=self._list.setter("height"))
        scroll.add_widget(self._list)
        self._panel.add_widget(scroll)

        self._activate_button = PrimaryButton(text="ACTIVATE",
                                              on_tap=lambda _b: self._activate())
        self._panel.add_widget(self._activate_button)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        height = min(self.height * 0.6, dp(480))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def show(self, power, can_use=False, reason="") -> "DeckPowerSheet":
        """One row per colour the power costs, then the rule it plays."""
        power = dict(power or {})
        self._power = power
        self._can_use = bool(can_use)
        if self._can_use:
            self._status.text = "Ready. Tap ACTIVATE to use it this turn."
            self._status.color = theme.GOLD
        else:
            self._status.text = reason or "Not ready to use right now."
            self._status.color = theme.MUTED
        self._activate_button.set_accent(self._can_use)
        self._activate_button.opacity = 1 if self._can_use else 0.5
        self._title.text = power.get("name") or "No deck power"
        icon = (power.get("icon")
                or data.power_icon(power.get("id") or power.get("name") or ""))
        if icon and os.path.exists(str(icon)):
            self._power_icon.source = str(icon)
            self._power_icon.reload()
            self._power_icon.opacity = 1
        else:
            self._power_icon.opacity = 0
        cost = {str(key).upper(): int(value or 0)
                for key, value in (power.get("cost") or {}).items()}
        self._list.clear_widgets()
        rows = 0
        for name in tuple(MANA_ORDER) + ("GIRL", "ANY"):
            amount = cost.get(name, 0)
            if amount:
                self._list.add_widget(PowerCostRow(name, amount))
                rows += 1
        if not rows:
            self._list.add_widget(Label(text="Free: it costs no mana.",
                                        size=theme.FONT_SMALL, colour=theme.GOLD,
                                        size_hint_y=None, height=dp(30)))
        text = Label(text=power.get("text") or "No rule text.", size=theme.FONT_SMALL,
                     colour=theme.TEXT, wrap=True, halign="left", size_hint_y=None,
                     height=dp(60), valign="top")
        text.bind(width=lambda label, width: setattr(label, "text_size",
                                                     (max(width, 1), None)))
        text.bind(texture_size=lambda label, size: setattr(label, "height", size[1]))
        self._list.add_widget(text)
        self._sync()
        return self

    def _tap_close(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            self._on_close()
        return True

    def _activate(self) -> None:
        if not self._can_use or not self._on_activate:
            return
        self._on_activate(self._power)

    def on_touch_down(self, touch):
        # Swallow the touch so the decklist below cannot take it.
        super().on_touch_down(touch)
        return True


class ConfirmSheet(Widget):
    """One last question before the match is given up.

    Back in a live match would throw the game away on one slip of the thumb, so
    it asks first. Stay is the loud way out; leaving is the quiet one.
    """

    def __init__(self, on_stay, on_leave, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.88)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(16), dp(14)], spacing=dp(8))
        self.add_widget(self._panel)
        self._panel.add_widget(Label(text="SURRENDER", size=theme.FONT_MICRO,
                                     colour=theme.GOLD, size_hint_y=None,
                                     height=dp(18)))
        self._panel.add_widget(Title(text="Leave the match?", size=theme.FONT_HEADING,
                                     size_hint_y=None, height=dp(28), shorten=True))
        self._panel.add_widget(Label(text="The match is lost. You get no reward.",
                                     size=theme.FONT_SMALL, colour=theme.MUTED,
                                     wrap=True, halign="left", size_hint_y=None,
                                     height=dp(34), valign="top"))
        self._panel.add_widget(PrimaryButton(text="STAY", on_tap=lambda _b: on_stay()))
        self._panel.add_widget(PrimaryButton(text="LEAVE MATCH", accent=False,
                                             on_tap=lambda _b: on_leave()))

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        height = min(self.height * 0.34, dp(250))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def on_touch_down(self, touch):
        # Swallow the touch so the board below cannot take it.
        super().on_touch_down(touch)
        return True


class FeedSheet(Widget):
    """The timeline over the whole screen: every rule line, easy to read.

    The small panel in the match shows a few lines. A long read needs the room,
    so this sheet takes the screen until CLOSE puts the board back.
    """

    def __init__(self, on_close, **kwargs):
        super().__init__(**kwargs)
        self._on_close = on_close
        with self.canvas.before:
            self._dim = Color(*theme.BG[:3], 0.985)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(14), dp(12)], spacing=dp(6))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(28), spacing=dp(8))
        self._chip = Chip(text="TIMELINE", colour=theme.GOLD)
        head.add_widget(self._chip)
        head.add_widget(Label(text="", size=theme.FONT_MICRO))
        close = Chip(text="CLOSE", colour=theme.GOLD, filled=True)
        close.bind(on_touch_down=self._tap_close)
        head.add_widget(close)
        self._panel.add_widget(head)

        self._scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                                  bar_color=(*theme.GOLD_DIM[:3], 0.5))
        # The body is at least as tall as the window, and the empty strip sits
        # under the lines: a short feed starts at the top, not at the bottom.
        self._body = BoxLayout(orientation="vertical", size_hint_y=None,
                               spacing=0)
        # One Label holds one texture, and a phone GPU caps texture height.
        # A whole match overflows that cap and draws blank, so the lines go into
        # small blocks; each block stays well under the cap.
        self._blocks = []
        self._space = Widget(size_hint_y=None, height=0)
        self._scroll.bind(height=self._fit_feed)
        self._body.add_widget(self._space)
        self._scroll.add_widget(self._body)
        self._panel.add_widget(self._scroll)

    BLOCK_LINES = 18

    def _set_text(self, text: str) -> None:
        self._body.clear_widgets()
        self._blocks = []
        lines = (text or "The feed is empty.").split("\n")
        for start in range(0, len(lines), self.BLOCK_LINES):
            block = Label(text="\n".join(lines[start:start + self.BLOCK_LINES]),
                          size=theme.FONT_SMALL, wrap=True, markup=True,
                          halign="left", colour=theme.TEXT, size_hint_y=None,
                          valign="top")
            block.bind(texture_size=self._fit_feed)
            self._blocks.append(block)
            self._body.add_widget(block)
        self._body.add_widget(self._space)
        self._fit_feed()

    def _fit_feed(self, *_):
        """Size the lines, then fill the window under them."""
        total = 0.0
        for block in self._blocks:
            tall = block.texture_size[1]
            if abs(block.height - tall) > 0.5:
                block.height = tall
            total += tall
        self._space.height = max(0, self._scroll.height - total)
        self._body.height = total + self._space.height

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        self._panel.pos = self.pos
        self._panel.size = self.size

    def show(self, text: str, title: str | None = None) -> "FeedSheet":
        """Fill the sheet, then start at the newest line at the bottom."""
        self._chip.text = title or "TIMELINE"
        self._set_text(text)
        Clock.schedule_once(self._scroll_bottom, 0.02)
        return self

    def _scroll_bottom(self, *_):
        self._scroll.scroll_y = 0

    def _tap_close(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            self._on_close()
        return True

    def on_touch_down(self, touch):
        # Swallow the touch so the board below cannot take it.
        super().on_touch_down(touch)
        return True


class PhaseSheet(Widget):
    """The phase order for one turn, with the current phase lit in gold."""

    def __init__(self, on_close, **kwargs):
        super().__init__(**kwargs)
        self._on_close = on_close
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.9)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(14), dp(12)], spacing=dp(6))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(8))
        head.add_widget(Chip(text="PHASE ORDER", colour=theme.GOLD))
        head.add_widget(Label(text="", size=theme.FONT_MICRO))
        close = Chip(text="Close", colour=theme.MUTED)
        close.bind(on_touch_down=self._tap_close)
        head.add_widget(close)
        self._panel.add_widget(head)

        self._title = Title(text="", size=theme.FONT_HEADING, size_hint_y=None,
                            height=dp(28), shorten=True)
        self._panel.add_widget(self._title)
        self._status = Label(text="", size=theme.FONT_MICRO, colour=theme.MUTED,
                             size_hint_y=None, height=dp(18), shorten=True)
        self._panel.add_widget(self._status)

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                            bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._list = BoxLayout(orientation="vertical", size_hint_y=None,
                               spacing=dp(4))
        self._list.bind(minimum_height=self._list.setter("height"))
        scroll.add_widget(self._list)
        self._panel.add_widget(scroll)

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        height = min(self.height * 0.72, dp(510))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def show(self, phase: str, turn: int = 0, my_turn: bool = True) -> "PhaseSheet":
        phase = str(phase or "").upper()
        self._list.clear_widgets()
        if phase == "PRE_GAME":
            self._title.text = "Dealing"
            self._status.text = "The match is not in a turn yet."
        else:
            self._title.text = f"Turn {int(turn or 0)}"
            seat = "Your turn" if my_turn else "Rival's turn"
            label = PHASE_LABEL.get(phase, phase.title())
            self._status.text = f"{seat}  ·  {label}"
        for index, (key, name, note) in enumerate(TURN_PHASES, start=1):
            current = key == phase
            row = Panel(size_hint_y=None, height=dp(46),
                        padding=[dp(10), dp(4)], spacing=dp(1),
                        colour=theme.PANEL_2 if current else theme.BG_SOFT,
                        border=theme.GOLD if current else theme.LINE)
            line = BoxLayout(size_hint_y=None, height=dp(20), spacing=dp(6))
            line.add_widget(Label(text=str(index), size=theme.FONT_MICRO,
                                  colour=theme.GOLD if current else theme.DIM,
                                  size_hint_x=None, width=dp(16)))
            line.add_widget(Label(text=name, size=theme.FONT_BODY,
                                  colour=theme.GOLD if current else theme.DIM,
                                  shorten=True))
            if current:
                line.add_widget(Chip(text="NOW", colour=theme.GOLD, filled=True,
                                     min_height=dp(16)))
            row.add_widget(line)
            row.add_widget(Label(text=note, size=theme.FONT_MICRO,
                                 colour=theme.TEXT if current else theme.DIM,
                                 shorten=True))
            self._list.add_widget(row)
        self._sync()
        return self

    def _tap_close(self, chip, touch):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            self._on_close()
        return True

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
        self._skirmish = False
        self._busy = False
        # One number per match. A finished worker thread carries the number it
        # started with, so it cannot hide or paint over the next match.
        self._job_id = 0
        # The answer that frees a rule question the player has walked away from.
        self._pending_answer = None
        # The screenshot runner turns the rival's pauses off.
        self.pace_ai = True
        # True until the deal job ends: the rival's opening turn waits for the
        # board, so the player does not meet a play with an empty hand.
        self._ai_start_hold = False

        with self.canvas.before:
            self._bg = Color(*theme.BG)
            self._bg_rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync_bg, size=self._sync_bg)
        # A sheet that is already open follows the screen when it is resized.
        self.bind(pos=self._sync_overlays, size=self._sync_overlays)

        root = BoxLayout(orientation="vertical", padding=[dp(14), dp(10)],
                         spacing=dp(8))
        self.add_widget(root)
        self._root = root

        # Top bar
        bar = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(8))
        back = Chip(text="Back", colour=theme.GOLD)
        back.bind(on_touch_down=self._go_home)
        bar.add_widget(back)
        # The Journey lives in the top bar: one chip, one tap, the full sheet.
        self._journey_chip = Chip(text="JOURNEY", colour=theme.GOLD)
        self._journey_chip.bind(on_touch_down=self._open_journey)
        self._journey_chip.opacity = 0
        bar.add_widget(self._journey_chip)
        bar.add_widget(Label(text="", size=theme.FONT_MICRO))
        self._opp_diff = Chip(text="AI", colour=theme.BLUE)
        bar.add_widget(self._opp_diff)
        self._turn_chip = Chip(text="T1", colour=theme.GOLD, filled=True)
        self._turn_chip.bind(on_touch_down=self._open_phases)
        bar.add_widget(self._turn_chip)
        root.add_widget(bar)

        # Opponent: the name stays off the board, so the timeline gets the room.
        self._opponent_panel = Panel(size_hint_y=None, height=dp(100),
                                     padding=[dp(12), dp(8)], spacing=dp(3))
        # The counts, then the rival's used pile as a pill that opens it.
        counts_line = BoxLayout(size_hint_y=None, height=dp(20), spacing=dp(8))
        self._opp_counts = Label(text="", size=theme.FONT_MICRO, colour=theme.MUTED,
                                 size_hint_y=None, height=dp(20))
        counts_line.add_widget(self._opp_counts)
        self._opp_used = Chip(text="USED 0", colour=theme.BLUE, min_height=dp(18))
        self._opp_used.color = theme.DIM
        self._opp_used.bind(
            on_touch_down=lambda chip, touch: self._open_used("opponent", chip, touch))
        counts_line.add_widget(self._opp_used)
        self._opponent_panel.add_widget(counts_line)
        # The rival's heroines: gold pills, one tap each to read the card. The
        # line swipes sideways so a wide field still fits.
        girls_line = BoxLayout(size_hint_y=None, height=dp(20))
        girls_scroll = ScrollView(do_scroll_x=True, do_scroll_y=False,
                                  bar_width=0, size_hint_y=None, height=dp(20))
        self._opp_girls = BoxLayout(orientation="horizontal", size_hint=(None, 1),
                                    spacing=dp(4))
        self._opp_girls.bind(minimum_width=self._opp_girls.setter("width"))
        girls_scroll.add_widget(self._opp_girls)
        girls_line.add_widget(girls_scroll)
        self._opponent_panel.add_widget(girls_line)
        # The rival's events and charms: blue pills, one tap each to read.
        field_line = BoxLayout(size_hint_y=None, height=dp(20))
        field_scroll = ScrollView(do_scroll_x=True, do_scroll_y=False,
                                  bar_width=0, size_hint_y=None, height=dp(20))
        self._opp_cards = BoxLayout(orientation="horizontal", size_hint=(None, 1),
                                    spacing=dp(4))
        self._opp_cards.bind(minimum_width=self._opp_cards.setter("width"))
        field_scroll.add_widget(self._opp_cards)
        field_line.add_widget(field_scroll)
        self._opponent_panel.add_widget(field_line)
        # The rival's mana, colour by colour, on the same lines as your own.
        opp_mana_line = BoxLayout(size_hint_y=None, height=dp(18))
        self._opp_mana = ManaRow()
        opp_mana_line.add_widget(self._opp_mana)
        self._opponent_panel.add_widget(opp_mana_line)
        root.add_widget(self._opponent_panel)

        # Timeline
        self._timeline_panel = Panel(padding=[dp(12), dp(8)], spacing=dp(4))
        timeline_head = BoxLayout(size_hint_y=None, height=dp(20), spacing=dp(8))
        timeline_head.add_widget(Label(text="TIMELINE", size=theme.FONT_MICRO,
                                       colour=theme.GOLD))
        # The feed is small here: one tap opens it full screen to read.
        self._expand_chip = Chip(text="EXPAND", colour=theme.GOLD, min_height=dp(18))
        self._expand_chip.bind(on_touch_down=self._open_feed)
        timeline_head.add_widget(self._expand_chip)
        self._timeline_panel.add_widget(timeline_head)
        # The feed and its turn banner share one holder, so the banner covers
        # only the Timeline Box and never the rest of the board.
        self._feed_holder = FloatLayout(size_hint_y=1)
        self._feed_scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                                       bar_color=(*theme.GOLD_DIM[:3], 0.5),
                                       size_hint=(1, 1),
                                       pos_hint={"x": 0, "y": 0})
        self._feed = Label(text="", size=theme.FONT_SMALL, wrap=True, markup=True,
                           halign="left", colour=theme.TEXT, size_hint_y=None,
                           valign="top")
        self._feed.bind(texture_size=self._feed.setter("size"))
        self._feed.bind(width=self._sync_feed_width)
        self._feed_scroll.add_widget(self._feed)
        self._feed_holder.add_widget(self._feed_scroll)
        self._turn_banner = Panel(padding=[dp(8), dp(4)], colour=theme.PANEL_2,
                                  border=theme.GOLD_DIM, size_hint=(1, 1),
                                  pos_hint={"x": 0, "y": 0})
        self._turn_label = Label(text="", size=TURN_BANNER_FONT,
                                 colour=theme.GOLD, halign="center",
                                 valign="middle", font_name=theme.FONT_SERIF_BOLD)
        self._turn_banner.add_widget(self._turn_label)
        self._turn_banner.opacity = 0
        self._feed_holder.add_widget(self._turn_banner)
        self._timeline_panel.add_widget(self._feed_holder)
        root.add_widget(self._timeline_panel)
        # A play throws the card face over the rival's panel and the timeline,
        # on a dimmed board. It joins the screen only while it shows.
        self._flash = PlayFlash()

        # Hand and field
        hand_panel = Panel(size_hint_y=None, height=dp(300),
                           padding=[dp(10), dp(8)], spacing=dp(4))
        # The mana row takes the line: the panel already says "IN YOUR HAND".
        head = BoxLayout(size_hint_y=None, height=dp(22), spacing=dp(8))
        self._mana = ManaRow()
        head.add_widget(self._mana)
        self._power_chip = Chip(text="POWER", colour=theme.GOLD)
        self._power_chip.bind(on_touch_down=self._use_power)
        head.add_widget(self._power_chip)
        hand_panel.add_widget(head)
        # The hand line carries the used pile pill: your spent cards are one tap
        # away, next to the cards you still hold.
        self._hand_head = BoxLayout(size_hint_y=None, height=dp(18), spacing=dp(6))
        # The count of the hand goes after the words, and is repainted with it.
        self._hand_title = Label(text="IN YOUR HAND 0", size=theme.FONT_MICRO,
                                 colour=theme.GOLD)
        self._hand_head.add_widget(self._hand_title)
        self._used_chip = Chip(text="USED 0", colour=theme.GOLD, min_height=dp(18))
        self._used_chip.color = theme.DIM
        self._used_chip.bind(
            on_touch_down=lambda chip, touch: self._open_used("me", chip, touch))
        self._hand_head.add_widget(self._used_chip)
        self._hand_scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                                       bar_color=(*theme.GOLD_DIM[:3], 0.5))
        self._hand_box = BoxLayout(orientation="vertical", size_hint_y=None,
                                   spacing=dp(6))
        self._hand_box.bind(minimum_height=self._hand_box.setter("height"))
        self._hand_scroll.add_widget(self._hand_box)
        hand_panel.add_widget(self._hand_scroll)
        root.add_widget(hand_panel)
        self._hand_panel = hand_panel

        # Footer
        footer = Panel(size_hint_y=None, height=dp(72), padding=[dp(12), dp(8)],
                       spacing=dp(6))
        line = BoxLayout(spacing=dp(8))
        # The cardback sits in the corner of the end phase row: one tap lists
        # what is still in the deck.
        self._deck_button = CardbackButton(on_tap=self._open_deck)
        line.add_widget(self._deck_button)
        left = BoxLayout(orientation="vertical", spacing=dp(2))
        self._hint = Label(text="", size=theme.FONT_MICRO, colour=theme.MUTED,
                           size_hint_y=None, height=dp(16))
        left.add_widget(self._hint)
        power_row = BoxLayout(orientation="horizontal", size_hint_y=None,
                              height=dp(18), spacing=dp(3))
        self._power_icon = Image(source="", size_hint=(None, 1), width=dp(16),
                                 allow_stretch=True, keep_ratio=True, opacity=0)
        power_row.add_widget(self._power_icon)
        self._power = Label(text="", size=theme.FONT_MICRO, colour=theme.GOLD,
                            size_hint_y=None, height=dp(16))
        power_row.add_widget(self._power)
        left.add_widget(power_row)
        line.add_widget(left)
        self._end_button = PrimaryButton(text="END PHASE", height=dp(48),
                                         on_tap=lambda _b: self._end())
        self._end_button.size_hint_x = None
        self._end_button.width = dp(140)
        line.add_widget(self._end_button)
        footer.add_widget(line)
        root.add_widget(footer)

        self._sheet = CardSheet(on_close=self._close_sheet, on_action=self._use_card)
        self._result = ResultSheet(on_home=lambda: self.nav("home"),
                                   on_rematch=self._rematch,
                                   on_deck=self._check_out_deck,
                                   on_summary=self._show_summary)
        self._prompt = PromptSheet()
        self._prompt.on_inspect = self._inspect
        self._flash_event = None
        # Overlays play one at a time: card plays and turn banners queue up.
        self._overlay_queue = []
        self._overlay_active = None
        self._overlay_retry = None
        self._turn_seen = None
        self._counter_seen = False
        self._turn_banner_event = None
        self._play_index = 0
        self._used_sheet = None
        self._timeline_sheet = None
        self._phase_sheet = None
        self._deck_sheet = None
        self._power_sheet = None
        self._confirm = None
        # The cards and the mana the screen showed last, so it can tell what
        # is new and give it a little motion.
        self._hand_seen = set()
        self._pool_seen = {}
        self._journey_sheet = None
        self._reward_sheet = None
        self._journey_data = {}
        self._journey_done = ""
        self._pending_reward = None
        self._paid = False
        self._cup = False
        self._pending_counter_complete = False
        self._network = None
        self._network_session = None
        self.mp = None
        self._network_queue = []
        self._network_tick_ev = None
        self._network_end_reported = False
        self._network_result_shown = False
        self._network_result_seen = None
        self._network_result_fallback = None
        self._network_fallback_win = False

        # Sparks for a completed Journey draw over the whole screen.
        self._fx = BurstOverlay()
        self._fx.pos = self.pos
        self._fx.size = self.size
        self.add_widget(self._fx)

    # ── lifecycle ──────────────────────────────────────────────────────────
    def _sync_bg(self, *_):
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size

    def _sync_overlays(self, *_):
        """Give every open sheet the size of the screen."""
        for child in list(self.children):
            if child is self._root or not isinstance(child, Widget):
                continue
            child.pos = self.pos
            child.size = self.size

    def prepare(self, deck_id: str, opponent: dict, cup: bool = False,
                network: dict | None = None, skirmish: bool = False) -> None:
        """Set the two seats going, then paint them."""
        self._cleanup_network()
        # Read the card pool while the match opens, so the first play has its
        # colour and rarity FX ready instead of hitching to load them.
        Clock.schedule_once(lambda *_: _load_card_fx_map(), 0)
        self.deck_id = deck_id
        self.opponent = opponent or {}
        self._cup = bool(cup)
        self._network = dict(network) if network else None
        self._network_end_reported = False
        self._network_result_shown = False
        self._network_result_seen = None
        self._network_result_fallback = None
        self._network_fallback_win = False
        self._pending_counter_complete = False
        self._skirmish = bool(skirmish)
        # This match is new. Any worker or rule question left from the last
        # one is stale: its callbacks see a different number and do nothing.
        self._job_id = getattr(self, "_job_id", 0) + 1
        # A rule question left over from the last match must not hold the new
        # one at "Dealing": release it, and let the next job run.
        self._release_prompt()
        deliver_reward, self._pending_reward = self._pending_reward, None
        if deliver_reward is not None:
            try:
                deliver_reward(None)
            except Exception as exc:
                print(f"[match] the abandoned prize failed: {exc}")
        self._busy = False
        if self._sheet is not None:
            self._sheet.cleanup_holo()
        for child in (self._sheet, self._result, self._prompt, self._used_sheet,
                      self._journey_sheet, self._reward_sheet, self._timeline_sheet,
                      self._deck_sheet, self._power_sheet, self._phase_sheet):
            if child is not None and child.parent is self:
                self.remove_widget(child)
        self._prompt.hide()
        self._reset_overlays()
        self._play_index = 0
        self._hand_seen = set()
        self._pool_seen = {}
        self._pending_reward = None
        self._paid = False
        self._journey_done = ""
        self._turn_seen = None
        self._counter_seen = False
        if self._fx is not None:
            self._fx.stop()
        self._ai_start_hold = True
        self._feed.text = ("Joining the online match…" if self._network is not None
                           else "Dealing the decks…")
        self._hand_box.clear_widgets()
        gen = self._job_id
        if self._network is not None:
            Clock.schedule_once(lambda *_: self._deal_network(gen), 0.05)
        else:
            Clock.schedule_once(lambda *_: self._deal(gen), 0.05)

    def set_currency(self, value: int) -> None:
        """MatchScreen has no currency chip; the menu re-reads gold on entry."""
        pass

    # ── online match ───────────────────────────────────────────────────────
    def _cleanup_network(self) -> None:
        """Stop the socket, the tick clock and any result timer for the old match."""
        session = getattr(self, "_network_session", None)
        self._network_session = None
        self.mp = None
        if session is not None:
            try:
                session.disconnect(stop_http=True)
            except Exception:
                pass
        ev = getattr(self, "_network_tick_ev", None)
        if ev is not None:
            try:
                ev.cancel()
            except Exception:
                pass
            self._network_tick_ev = None
        fallback = getattr(self, "_network_result_fallback", None)
        if fallback is not None:
            try:
                fallback.cancel()
            except Exception:
                pass
            self._network_result_fallback = None
        self._network_queue = []
        self._network = None
        self._pending_counter_complete = False

    def on_leave(self, *args):
        self._cleanup_network()

    def _deal_network(self, gen=None) -> None:
        from app.net_play import NetworkSession
        from engine import facade

        if gen is not None and gen != self._job_id:
            return
        if gen is None:
            gen = self._job_id
        params = dict(self._network or {})
        try:
            session = NetworkSession(screen=self, **params)
        except Exception as exc:
            traceback.print_exc()
            self._feed.text = (f"[color={_hex(theme.DANGER)}]The online match could not start: "
                               f"{exc}[/color]")
            self.match = None
            return
        self._network_session = session
        self.mp = session
        self._network_queue = []
        try:
            match = facade.start_match(
                self.deck_id, self.opponent.get("deck", ""), seed=session.rng_seed)
            match.answer_with(lambda kind, payload, g=gen: self._ask(kind, payload, g))
            match.network = session
            session.match = match
            self.match = match
            match.context.screen_ref = self
        except Exception as exc:
            traceback.print_exc()
            self._feed.text = (f"[color={_hex(theme.DANGER)}]The online match could not start: "
                               f"{exc}[/color]")
            self.match = None
            self._cleanup_network()
            return
        if self._network_tick_ev is None:
            self._network_tick_ev = Clock.schedule_interval(self._network_tick, 1 / 15)

        def work():
            try:
                match.begin_network(
                    self.deck_id, session.opponent_deck_id,
                    seed=session.rng_seed,
                    opponent_deck_cards=session.opponent_deck_cards,
                )
            except Exception as exc:
                traceback.print_exc()
                Clock.schedule_once(
                    lambda *_: setattr(
                        self._feed, "text",
                        f"[color={_hex(theme.DANGER)}]The online match could not start: "
                        f"{exc}[/color]"), 0)
                return None
            return self._network_mulligan_loop(session, gen)

        self._run(work, gen)

    def _network_mulligan_loop(self, session, gen):
        """Ask the player to keep or redraw the opening hand."""
        from card import CurrentState

        match = self.match
        if match is None:
            return None
        ctx = match.context
        while gen == self._job_id and self._network is not None and self.match is match:
            hand = list(ctx.current_player.deck.get_cards_in_state(CurrentState.HAND))
            count = int(getattr(ctx, "mulligan_count", 0) or 0)
            choice = self._ask("card_list_question", {
                "message": f"Starting Hand (redraws used: {count})",
                "options": ["Keep", "Mulligan"],
                "cards": hand,
            }, gen)
            if gen != self._job_id or self.match is not match:
                return None
            if not choice:
                keep = True
            else:
                keep = str(choice).strip().lower() in ("keep", "yes", "true", "1")
            session.send_mulligan(keep)
            if keep:
                break
            ctx.resolve_mulligan("USER", False)
        return None

    def _network_tick(self, _dt=None) -> None:
        session = self._network_session
        if session is None or self._network is None:
            return
        try:
            session.tick()
        except Exception:
            traceback.print_exc()
        try:
            messages = session.poll_messages()
        except Exception:
            traceback.print_exc()
            messages = []
        if messages:
            self._network_queue.extend(messages)
        self._pump_network()

    def _pump_network(self) -> None:
        if (self._network_session is None or self._busy or self.match is None
                or not self._network_queue):
            return
        session = self._network_session
        msg = self._network_queue.pop(0)
        self._run(lambda: session.handle_message(msg), self._job_id)

    def _network_do(self, kind: str, card: dict | None = None):
        """Run one online action on the job thread and tell the opponent about card plays."""
        session = self._network_session
        match = self.match
        if session is None or match is None:
            return {"ok": False, "message": "Not connected."}
        if kind == "play":
            result = match.play(str((card or {}).get("id") or ""))
        elif kind == "activate":
            result = match.activate(str((card or {}).get("id") or ""))
        elif kind == "power":
            result = match.use_power()
        elif kind == "end":
            result = match.end_phase()
        else:
            result = {"ok": False, "message": "Unknown action."}
        if result.get("ok") and kind in ("play", "activate", "power"):
            event = self._build_action_event(kind, card)
            if event:
                session.send_action_event(event)
        return result

    def _build_action_event(self, kind: str, card: dict | None) -> dict | None:
        session = self._network_session
        if session is None:
            return None
        actor = "USER" if session.seat == 1 else "OP"
        if kind == "play":
            return {
                "actor": actor, "action_type": "play_card",
                "card_id": str((card or {}).get("id") or ""),
                "card_number": int((card or {}).get("number") or 0),
                "card_name": str((card or {}).get("name") or ""),
            }
        if kind == "activate":
            return {
                "actor": actor, "action_type": "activate_card",
                "card_id": str((card or {}).get("id") or ""),
                "card_number": int((card or {}).get("number") or 0),
                "card_name": str((card or {}).get("name") or ""),
            }
        power = ""
        try:
            power = str((self.match.state().get("me") or {}).get("power") or "")
        except Exception:
            pass
        return {"actor": actor, "action_type": "use_deck_power", "deck_power": power}

    def _network_show_action_event(self, action_event: dict) -> None:
        session = self._network_session
        if session is None or not isinstance(action_event, dict):
            return
        actor = action_event.get("actor")
        seat = session.seat
        actor_is_opponent = ((seat == 1 and actor == "OP")
                             or (seat == 2 and actor == "USER"))
        if not actor_is_opponent:
            return
        if action_event.get("action_type") in ("play_card", "activate_card"):
            name = str(action_event.get("card_name") or "a card")
            self._flash_play("OP", name)

    def _network_show_hint(self, text: str) -> None:
        if text:
            self._hint.text = str(text)

    def _network_send_end(self, session, winner: str, loser: str, reason: str) -> None:
        def send():
            try:
                session.send_match_end(winner, loser, reason)
            except Exception:
                traceback.print_exc()

        threading.Thread(target=send, daemon=True).start()

    def _schedule_network_result_fallback(self, winner_hint: str) -> None:
        if self._network_result_shown or self._network_result_fallback is not None:
            return
        self._network_fallback_win = (winner_hint == "USER")
        self._network_result_fallback = Clock.schedule_once(
            self._network_result_timeout, 8.0)

    def _network_result_timeout(self, *_args) -> None:
        self._network_result_fallback = None
        if self._network_result_shown:
            return
        payload = self._network_result_seen or {
            "you_win": bool(self._network_fallback_win),
            "elo_delta": None,
            "reason": "",
        }
        self._show_network_result_sheet(payload)

    def _network_show_result(self) -> None:
        """Called from refresh when the local engine sees the match finish."""
        if self._network is None or self._network_result_shown:
            return
        session = self._network_session
        match = self.match
        if session is None or match is None:
            return
        if self._network_result_seen is not None:
            self._show_network_result_sheet(self._network_result_seen)
            return
        if not self._network_end_reported and match.winner == "USER":
            self._network_end_reported = True
            self._network_send_end(
                session, session.player_id, session.opponent_player_id or "",
                "standard_victory")
        self._schedule_network_result_fallback(match.winner or "OP")

    def _network_on_match_result(self, payload: dict) -> None:
        if payload:
            self._network_result_seen = dict(payload)
            you_win = bool(payload.get("you_win", False))
            if self.match is not None:
                try:
                    self.match.context.victory_winner = "USER" if you_win else "OP"
                    self.match.context.game_flow_stopped = True
                except Exception:
                    pass
        self._show_network_result_sheet(self._network_result_seen or {})

    def _network_on_peer_disconnected(self) -> None:
        session = self._network_session
        if session is None or self._network_result_shown:
            return
        if not self._network_end_reported:
            self._network_end_reported = True
            self._network_send_end(
                session, session.player_id, session.opponent_player_id or "",
                "opponent_disconnect")
        self._schedule_network_result_fallback("USER")

    def _network_on_disconnect_loss(self) -> None:
        if self._network_result_shown:
            return
        if self._network_result_fallback is not None:
            try:
                self._network_result_fallback.cancel()
            except Exception:
                pass
            self._network_result_fallback = None
        self._show_network_result_sheet({
            "you_win": False, "elo_delta": None, "reason": "disconnect",
        })

    def _show_network_result_sheet(self, payload: dict) -> None:
        if self._network_result_shown:
            return
        if self._result.parent is self:
            return
        self._network_result_shown = True
        fallback = self._network_result_fallback
        if fallback is not None:
            try:
                fallback.cancel()
            except Exception:
                pass
            self._network_result_fallback = None
        session = self._network_session
        payload = dict(payload or {})
        if "you_win" in payload:
            you_win = bool(payload.get("you_win"))
        else:
            you_win = bool(self.match is not None and self.match.winner == "USER")
        reason = str(payload.get("reason") or "")
        direct = bool(payload.get("direct_match")) or (
            session is not None and session.match_type == "direct")
        elo_delta = payload.get("elo_delta")
        gold = 0
        if not self._paid:
            self._paid = True
            try:
                reward = data.network_match_reward(
                    you_win,
                    getattr(self.match, "heroines_played", 0) if self.match else 0,
                    allow_materials=reason not in ("forfeit", "concede", "disconnect"),
                )
                gold = int(reward.get("gold") or 0)
                materials_text = ((reward.get("materials") or {}).get("text") or "")
                self.set_currency(reward.get("balance") or data.currency())
            except Exception as exc:
                print(f"[match] online reward failed: {exc}")
        bits = []
        if gold:
            bits.append(f"+{gold} gold")
        if materials_text:
            bits.append(materials_text)
        if direct:
            bits.append("Direct match  ·  no ELO")
        elif elo_delta is not None:
            try:
                delta = int(elo_delta)
                bits.append(f"ELO {delta:+d}")
            except (TypeError, ValueError):
                pass
        if reason == "opponent_disconnect":
            bits.append("Opponent disconnected")
        elif reason == "disconnect":
            bits.append("Connection lost")
        elif reason == "concede":
            bits.append("Conceded")
        note = "  ·  ".join(bits) or "No reward this time."
        turns = 0
        if self.match is not None:
            try:
                turns = int(self.match.state().get("turn") or 0)
            except Exception:
                pass
        self._result.show("USER" if you_win else "OP", turns, {"note": note, "gold": gold})
        self._result.set_first_button("MULTIPLAYER")
        self._result.pos = self.pos
        self._result.size = self.size
        self.add_widget(self._result)
        slide_in(self._result)
        self._celebrate_result("USER" if you_win else "OP")

    def _network_show_notice(self, text: str) -> None:
        Clock.schedule_once(lambda *_: self._network_show_hint(text), 0)


    def _deal(self, gen=None) -> None:
        from engine import facade

        if gen is not None and gen != self._job_id:
            return
        if gen is None:
            gen = self._job_id
        try:
            match = facade.start_match(self.deck_id, self.opponent.get("deck", ""))
            match.answer_with(lambda kind, payload, g=gen: self._ask(kind, payload, g))
        except Exception as exc:
            traceback.print_exc()
            self._feed.text = f"[color={_hex(theme.DANGER)}]The match could not start: {exc}[/color]"
            self.match = None
            return
        self.match = match
        # The rival's plays are paced, one at a time, on the timeline.
        match.ai_step_hook = lambda kind, g=gen: self._ai_pace(kind, g)
        # The deal can raise a rule question too, so it runs off the UI thread.
        self._run(match.begin, gen)

    def _ai_pace(self, kind: str, gen=None) -> None:
        """Hold the rival's next step back, and paint what just happened.

        Called on the job thread. The feed is repainted on the UI thread, then
        this thread waits, so the player sees one play at a time.
        """
        if gen is not None and gen != self._job_id:
            # The match this worker belongs to is gone: stop at once.
            return
        if self._ai_start_hold:
            # The rival won the flip, so this is its opening turn and the hand
            # was painted only after the whole deal job ended. Paint it now,
            # then give it the quiet time the player asked for.
            self._ai_start_hold = False
            Clock.schedule_once(lambda *_: self._paint_board_early(gen), 0)
            if self.pace_ai:
                time.sleep(AI_FIRST_TURN_QUIET)
            Clock.schedule_once(lambda *_: self._paint_rival_turn(gen), 0)
            return
        Clock.schedule_once(lambda *_: self._paint_rival_turn(gen), 0)
        if not self.pace_ai:
            return
        time.sleep(AI_PLAY_PAUSE if kind in AI_PLAY_KINDS else AI_STEP_PAUSE)

    def _paint_board_early(self, gen=None) -> None:
        """Put the dealt hand and the board on screen before the rival moves."""
        if gen is not None and gen != self._job_id:
            return
        if self.match is None or self._prompt.parent is self:
            # A rule question owns the screen; it must not be painted over.
            return
        self.refresh()

    def _paint_rival_turn(self, gen=None) -> None:
        """The rival is playing: show the newest rule lines and say so.

        Called often while the rival acts; refresh() also drives the turn
        banner, so a rival's turn announcement appears here.

        The whole board repaints here too. The rival's turn often follows
        your own cleanup discard, and repainting only the feed left the hand
        showing cards that were already thrown away. This runs while the
        job thread sleeps between plays.
        """
        if gen is not None and gen != self._job_id:
            return
        if self.match is None:
            return
        try:
            self.refresh()
        except Exception:
            traceback.print_exc()
        self._hint.text = "The opponent is playing\u2026"
        self._fill_feed()

    # ── the job thread ─────────────────────────────────────────────────────
    def _run(self, work, gen=None) -> None:
        """Run one engine action on a worker thread.

        The rules are plain, blocking Python. A rule question has to stop them
        until the player taps, so the action runs off the UI thread and the
        sheet is shown from there with ``Clock.schedule_once``.
        """
        if self._busy or self.match is None:
            return
        if gen is None:
            gen = self._job_id
        self._busy = True
        self._hint.text = "Working…"

        def runner():
            result = None
            try:
                result = work()
            except Exception:
                traceback.print_exc()
            finally:
                Clock.schedule_once(
                    lambda *_a, done=result, g=gen: self._job_done(done, g), 0)

        threading.Thread(target=runner, daemon=True).start()

    def _job_done(self, result=None, gen=None) -> None:
        if gen is not None and gen != self._job_id:
            # A job from the previous match: leave the new deal alone.
            return
        self._busy = False
        # Past the deal, the rival's turns answer the player and need no wait.
        self._ai_start_hold = False
        self._hide_prompt()
        self.refresh()
        # A refused action says why, instead of leaving the board silent.
        message = str((result or {}).get("message") or "") if isinstance(result, dict) else ""
        if message:
            self._hint.text = message

    def _ask(self, kind: str, payload: dict, gen=None):
        """Answer a rule question. Called on the job thread; blocks until a tap."""
        if kind not in ("choice", "pick_cards", "order_cards", "card_list_question",
                        "journey_reward"):
            return None
        if gen is None:
            gen = self._job_id
        if gen != self._job_id:
            # A question from the match we already left: answer nothing.
            return None
        print(f"[match] the rules ask: {kind}")
        done = threading.Event()
        answer: dict = {"value": None}

        def deliver(value) -> None:
            answer["value"] = value
            done.set()

        def when_current(fn, *args) -> None:
            """Put a UI step on the clock only while this match is current."""
            def run(*_a):
                if gen != self._job_id:
                    return
                try:
                    fn(*args)
                except Exception:
                    traceback.print_exc()
            Clock.schedule_once(run, 0)

        if kind == "journey_reward":
            when_current(self._show_reward, payload, deliver)
            done.wait(ASK_TIMEOUT)
            print("[match] took a journey prize")
            when_current(self._hide_reward)
            return answer["value"]

        when_current(self._show_prompt, kind, payload, deliver)
        if not done.wait(ASK_TIMEOUT):
            # A sheet nobody answered would hold the job, and the match, forever.
            print(f"[match] the question timed out: {kind}")
            when_current(self._hide_prompt)
        print(f"[match] answered: {kind}")
        when_current(self._hide_prompt)
        return answer["value"]

    def _show_prompt(self, kind: str, payload: dict, deliver) -> None:
        self._pending_answer = deliver
        # On screen first, at the right size: a sheet built at Kivy's default
        # 100 x 100 squeezes its rows into the corner and stays there.
        if self._prompt.parent is not self:
            self.add_widget(self._prompt)
        self._prompt.pos = self.pos
        self._prompt.size = self.size
        self._prompt.show_question(kind, payload, deliver)
        slide_in(self._prompt)

    def _hide_prompt(self) -> None:
        self._pending_answer = None
        if self._prompt.parent is self:
            self.remove_widget(self._prompt)
        # An inspected card above the prompt goes with it.
        self._close_sheet()
        self._prompt.hide()

    def _release_prompt(self) -> None:
        """Free a rule question nobody will answer, so the rules can finish."""
        deliver, self._pending_answer = self._pending_answer, None
        if deliver is not None:
            try:
                deliver(None)
            except Exception as exc:
                print(f"[match] the abandoned answer failed: {exc}")
        self._hide_prompt()

    def _rematch(self) -> None:
        if self._network is not None:
            self.nav("multiplayer")
            return
        if self._cup:
            # A Cup match has no rematch: the bracket is waiting.
            self._cup = False
            self.nav("cup")
            return
        self.prepare(self.deck_id, self.opponent, skirmish=self._skirmish)

    def _check_out_deck(self) -> None:
        """Open the deck from the result panel in the Deck Builder."""
        if self._network is not None:
            self._cleanup_network()
        deck = next((row for row in data.decks()
                     if row.get("id") == self.deck_id), None)
        if deck is None:
            deck = {"id": self.deck_id, "name": "Deck"}
        self.nav("deckbuilder", deck=deck)

    def _show_summary(self) -> None:
        """Open the full timeline of the match that just ended."""
        self._open_feed_sheet("MATCH SUMMARY")

    # ── painting ───────────────────────────────────────────────────────────
    def refresh(self) -> None:
        match = self.match
        if match is None:
            return
        state = match.state()
        actions = match.actions()
        me = state.get("me", {})
        op = state.get("opponent", {})
        self._journey_data = match.journey()
        self._paint_journey()
        self._paint_turn_banner(state, actions)

        self._turn_chip.text = f"T{state.get('turn', 0)} {PHASE_LABEL.get(actions['phase'], actions['phase'])}"
        if self._phase_sheet is not None and self._phase_sheet.parent is self:
            self._phase_sheet.show(state.get("phase", ""), state.get("turn", 0),
                                   state.get("active_seat") == "PLAYER_TURN")
        difficulty = self.opponent.get("difficulty", "")
        self._opp_diff.text = difficulty.title() if difficulty else "AI"
        self._opp_counts.text = (
            f"HAND {op.get('hand_count', 0)}   ·   FIELD {op.get('field_count', 0)}"
            f"   ·   GIRLS {op.get('heroines', 0)}"
        )
        self._paint_used(me, op)
        rival_field = actions.get("opponent_field", [])
        self._paint_opp_girls(rival_field)
        self._paint_opp_cards(rival_field)

        # A mana step gets a small signed number that floats down from the pip.
        mine_steps = self._pool_change("me", me.get("pool", {}))
        rival_steps = self._pool_change("opponent", op.get("pool", {}))
        self._mana.set_mana(me.get("pool", {}), me.get("mana", {}))
        self._opp_mana.set_mana(op.get("pool", {}), op.get("mana", {}))
        self._queue_floats(self._mana, mine_steps)
        self._queue_floats(self._opp_mana, rival_steps)
        self._hint.text = self._hint_text(actions)
        # A card back equipped since the last match must show on this pile.
        self._deck_button.set_source(data.equipped_cardback_path() or CARDBACK_PATH)
        power = me.get("power") or "No power"
        self._power.text = str(power).replace("_", " ").title()
        icon = data.power_icon(str(power))
        if icon and os.path.exists(icon):
            if self._power_icon.source != icon:
                self._power_icon.source = icon
                self._power_icon.reload()
            self._power_icon.opacity = 1
        else:
            self._power_icon.opacity = 0
        ready = bool(actions.get("can_power"))
        self._power_chip._bg_colour.rgba = theme.GOLD_DIM if ready else theme.PANEL_3
        self._power_chip.color = theme.BG if ready else theme.MUTED
        self._end_button.children[0].color = (theme.TEXT if actions["can_end"] else theme.DIM)

        self._fill_feed()
        self._fill_hand(actions)

        if match.finished:
            self._show_result()

    def _paint_turn_banner(self, state, actions) -> None:
        """Big bold turn words over the Timeline Box when the turn changes."""
        if self.match is None or actions.get("finished"):
            return
        phase = str(actions.get("phase") or "")
        if phase in ("", "PRE_GAME"):
            return
        if phase == "COUNTER_OP":
            if not self._counter_seen:
                self._counter_seen = True
                self._show_turn_banner("COUNTER OP", theme.DANGER)
            return
        self._counter_seen = False
        seat = str(state.get("active_seat") or "")
        key = (state.get("turn", 0), seat)
        if seat in ("PLAYER_TURN", "OP_TURN") and key != self._turn_seen:
            self._turn_seen = key
            if seat == "PLAYER_TURN":
                self._show_turn_banner("YOUR TURN", theme.GOLD)
            else:
                self._show_turn_banner("RIVAL'S TURN", theme.BLUE)

    def _queue_overlay(self, kind: str, payload) -> None:
        """Queue one overlay after any overlay already on screen."""
        self._overlay_queue.append((kind, payload))
        self._start_next_overlay()

    def _start_next_overlay(self) -> None:
        if self._overlay_active is not None or not self._overlay_queue:
            return
        if self._overlay_blocked_by_sheet():
            # Hold the queue until the player closes the sheet, so no play is
            # lost while a rule sheet or card sheet is open.
            if self._overlay_retry is None:
                self._overlay_retry = Clock.schedule_once(self._retry_overlay, 0.2)
            return
        kind, payload = self._overlay_queue.pop(0)
        self._overlay_active = kind
        if kind == "flash":
            self._present_flash(*payload)
        elif kind == "banner":
            self._present_banner(*payload)

    def _retry_overlay(self, _dt=None) -> None:
        self._overlay_retry = None
        if self._result is not None and self._result.parent is self:
            # The result sheet is the end of the match: drop what waited for it.
            self._overlay_queue = []
            return
        self._start_next_overlay()

    def _finish_overlay(self, kind: str) -> None:
        if self._overlay_active != kind:
            return
        self._overlay_active = None
        self._start_next_overlay()

    def _reset_overlays(self) -> None:
        """Drop pending overlays and hide both overlay widgets."""
        if self._overlay_retry is not None:
            self._overlay_retry.cancel()
            self._overlay_retry = None
        self._overlay_queue = []
        self._overlay_active = None
        self._hide_flash()
        self._hide_turn_banner()

    def _show_turn_banner(self, text: str, colour) -> None:
        if self._turn_banner is None:
            return
        self._queue_overlay("banner", (text, colour))

    def _present_banner(self, text: str, colour) -> None:
        banner = self._turn_banner
        if banner is None:
            self._finish_overlay("banner")
            return
        self._turn_label.text = text
        self._turn_label.color = colour
        banner.set_border(colour)
        Animation.cancel_all(banner)
        banner.opacity = 1
        if self._turn_banner_event is not None:
            self._turn_banner_event.cancel()
        self._turn_banner_event = Clock.schedule_once(
            self._fade_turn_banner, TURN_BANNER_SECONDS)

    def _fade_turn_banner(self, _dt=None) -> None:
        self._turn_banner_event = None
        banner = self._turn_banner
        if banner is None or banner.opacity <= 0:
            self._finish_overlay("banner")
            return
        anim = Animation(opacity=0, d=0.25)
        anim.bind(on_complete=lambda *_a: self._finish_overlay("banner"))
        anim.start(banner)

    def _hide_turn_banner(self) -> None:
        if self._turn_banner_event is not None:
            self._turn_banner_event.cancel()
            self._turn_banner_event = None
        banner = getattr(self, "_turn_banner", None)
        if banner is not None:
            Animation.cancel_all(banner)
            banner.opacity = 0

    def _hint_text(self, actions) -> str:
        if actions["finished"]:
            return "The match is over."
        if self._network is not None:
            if self.match is not None and getattr(
                    self.match.context, "effect_resolution_pending", False):
                return "Resolving the effect…"
            if actions["phase"] in ("", "PRE_GAME"):
                return "Waiting for the opponent to keep their hand…"
            if actions["phase"] == "COUNTER_OP":
                if actions["my_turn"]:
                    return "Counter window. Waiting for the opponent's response…"
                return "Counter window. Play an Action, or pass."
            if not actions["my_turn"]:
                return "The opponent is thinking…"
            playable = sum(1 for c in actions["hand"] if c["playable"])
            if playable:
                return f"{playable} card{'s' if playable != 1 else ''} ready. Tap one, or end the phase."
            return "No playable cards. End the phase."
        if actions.get("counter_window"):
            return "Counter window. Play actions or use power or charms, then end the phase."
        if not actions["my_turn"]:
            return "The opponent is thinking…"
        if actions["phase"] == "COUNTER_OP":
            return "Counter window. Play an action, or end the phase."
        playable = sum(1 for c in actions["hand"] if c["playable"])
        if playable:
            return f"{playable} card{'s' if playable != 1 else ''} ready. Tap one, or end the phase."
        return "No playable cards. End the phase."

    def _watch_plays(self) -> None:
        """Look for plays the feed has not announced yet, and queue each one."""
        match = self.match
        if match is None:
            return
        events = match.events
        index = self._play_index if 0 <= self._play_index <= len(events) else 0
        found = []
        for event in events[index:]:
            message = str(event.get("message") or "").strip()
            hit = PLAY_LINE.match(message)
            if hit:
                found.append((hit.group(1), hit.group(2).strip()))
                continue
            hit = ACTIVATED_LINE.match(message)
            if hit:
                actor = str(event.get("actor") or "").upper()
                if actor in ("USER", "OP"):
                    found.append((actor, hit.group(1).strip()))
        self._play_index = len(events)
        for actor, name in found:
            if name:
                self._flash_play(actor, name)

    def _card_for_name(self, name: str):
        """The card row on either seat with this name, if still on screen."""
        match = self.match
        if match is None:
            return None
        state = match.state()
        for seat in ("me", "opponent"):
            zones = state.get(seat) or {}
            for zone in ("field", "used", "hand"):
                for card in zones.get(zone) or []:
                    if card.get("name") == name:
                        return card
        return None

    def _number_for(self, name: str) -> int:
        """The card number behind a play, found on the seat that holds it now."""
        match = self.match
        if match is None:
            return 0
        state = match.state()
        for seat in ("me", "opponent"):
            zones = state.get(seat) or {}
            for zone in ("field", "used", "hand"):
                for card in zones.get(zone) or []:
                    if card.get("name") == name and card.get("number"):
                        try:
                            return int(card["number"])
                        except (TypeError, ValueError):
                            return 0
        # A play can leave every zone the board shows, for example when the
        # card tucks itself into a deck. The card pool still knows its number.
        try:
            from engine import facade

            return facade.number_for_name(name)
        except Exception:
            return 0

    def _overlay_blocked_by_sheet(self) -> bool:
        """A rule sheet is the player's to read: leave the board alone under it."""
        return any(child is not None and child.parent is self
                   for child in (self._sheet, self._prompt, self._result,
                                 self._used_sheet, self._journey_sheet,
                                 self._timeline_sheet, self._deck_sheet,
                                 self._power_sheet))

    def _front_fx(self):
        """The spark overlay, brought to the top of the board for one burst."""
        fx = self._fx
        if fx is None:
            return None
        if not (fx.parent is self and self.children and self.children[0] is fx):
            if fx.parent is self:
                self.remove_widget(fx)
            self.add_widget(fx)
        fx.pos = self.pos
        fx.size = self.size
        return fx

    def _card_fx_info(self, name: str) -> dict:
        """Mana colours, rarity and type of a card name, cached from the pool."""
        key = str(name or "")
        if not key:
            return {}
        _load_card_fx_map()
        info = _CARD_FX.get(key)
        if info:
            return info
        # A token or an unknown card may still be on the board with its cost.
        match = self.match
        if match is not None:
            state = match.state()
            for seat in ("me", "opponent"):
                zones = state.get(seat) or {}
                for zone in ("hand", "field", "used"):
                    for card in zones.get(zone) or []:
                        if card.get("name") != key:
                            continue
                        costs = card.get("cost") or {}
                        return {
                            "mana": [colour for colour in theme.MANA_ORDER
                                     if int(costs.get(colour) or 0) > 0],
                            "rarity": "",
                            "kind": str(card.get("type") or "").upper(),
                        }
        return {}

    def _flash_play(self, actor: str, name: str) -> None:
        """Queue the card just played over the rival's panel and timeline."""
        mine = actor == "USER"
        info = self._card_fx_info(name)
        shown = self._card_for_name(name)
        number = 0
        if shown is not None:
            try:
                number = int(shown.get("number") or 0)
            except (TypeError, ValueError):
                number = 0
        dreamed = bool(shown.get("dreamed")) if shown is not None else False
        art = _art_path(number or self._number_for(name))
        text = f"You played {name}." if mine else f"Opponent played {name}."
        colour = theme.GOLD if mine else theme.BLUE
        palette = mana_palette(info.get("mana") or [])
        if not palette:
            kind_colour = theme.TYPE_COLOUR.get(str(info.get("kind") or "").upper())
            if kind_colour:
                palette = [tuple(kind_colour[:3])]
        rarity = str(info.get("rarity") or "")
        self._queue_overlay("flash", (art, text, colour, palette, rarity, mine, dreamed))

    def _present_flash(self, art: str, text: str, colour, colours=None,
                       rarity: str = "", mine: bool = False,
                       dreamed: bool = False) -> None:
        self._flash.show(art, text, colour, colours, rarity, dreamed=dreamed)
        if mine:
            haptics.play(rarity)
        # From the bottom of the rival's panel down to the foot of the timeline.
        top = self._opponent_panel.top
        foot = self._timeline_panel.y
        self._flash.pos = (self.x, foot)
        self._flash.size = (self.width, max(top - foot, dp(120)))
        if self._flash.parent is not self:
            self.add_widget(self._flash)
        if self._flash_event is not None:
            self._flash_event.cancel()
        self._flash_event = Clock.schedule_once(
            lambda *_: self._finish_flash(), PLAY_FLASH_SECONDS)

    def _finish_flash(self, _dt=None) -> None:
        self._hide_flash()
        self._finish_overlay("flash")

    def _hide_flash(self) -> None:
        if self._flash_event is not None:
            self._flash_event.cancel()
            self._flash_event = None
        if self._flash is not None and self._flash.parent is self:
            self.remove_widget(self._flash)

    def _feed_text(self, whole: bool = False) -> str:
        """The rule lines, newest last. The full screen view shows them all."""
        events = []
        if self.match:
            events = self.match.events if whole else self.match.events[-70:]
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
        return "\n".join(lines) or "The feed is empty."

    def _fill_feed(self) -> None:
        self._watch_plays()
        self._feed.text = self._feed_text()
        self._feed.text_size = (max(self._feed_scroll.width - dp(26), 1), None)
        Clock.schedule_once(self._scroll_feed, 0.02)
        # The full screen view follows the feed while it is open.
        if self._timeline_sheet is not None and self._timeline_sheet.parent is self:
            self._timeline_sheet.show(self._feed_text(whole=True))

    def _sync_feed_width(self, *_):
        self._feed.text_size = (max(self._feed.width, 1), None)

    def _scroll_feed(self, *_):
        self._feed_scroll.scroll_y = 0

    def _hand_metrics(self, count: int):
        """The row, header and panel heights that fit the whole hand at once.

        A short hand keeps the roomy row. A long one shrinks the rows, then takes
        more of the screen, so nothing is left below the fold.
        """
        spacing = dp(4)
        chrome = dp(16) + dp(22)   # panel padding, then the mana head line
        # Before the first layout the screen has no height yet: take a phone.
        cap = self.height * 0.5 if self.height > 1 else dp(360)
        room = dp(300) - chrome - spacing * max(count - 1, 0)
        row_h = min(dp(50), room / max(count, 1))
        if row_h < dp(26):
            # Too many cards for a fixed panel: the hand takes more of the screen.
            room = cap - chrome - spacing * max(count - 1, 0)
            row_h = min(dp(50), max(dp(24), room / max(count, 1)))
        # A header holds the used pile pill, so it needs a pill's height.
        header_h = min(row_h, dp(18))
        panel_h = chrome + row_h * count + spacing * max(count - 1, 0)
        return row_h, header_h, min(panel_h, cap)

    def _fill_hand(self, actions) -> None:
        field = actions.get("field", [])
        hand = actions.get("hand", [])
        heroines = [c for c in field
                    if str(c.get("type", "")).upper() == "HEROINE"]
        others = [c for c in field
                  if str(c.get("type", "")).upper() != "HEROINE"]
        groups = []
        if heroines:
            groups.append(("YOUR HEROINES", theme.GOLD, heroines))
        if others:
            groups.append(("YOUR CHARMS & EVENTS", theme.MANA["VIOLET"], others))
        # Every line the panel must show, headers included.
        count = len(field) + len(hand) + len(groups) + (1 if hand else 0)
        if not hand:
            count += 1
        row_h, header_h, panel_h = self._hand_metrics(count)
        self._hand_panel.height = panel_h
        self._hand_box.spacing = dp(4)
        compact = row_h < dp(44)

        def header(text, colour=theme.GOLD):
            self._hand_box.add_widget(Label(text=text, size=theme.FONT_MICRO,
                                            colour=colour, size_hint_y=None,
                                            height=header_h))

        self._hand_box.clear_widgets()
        self._hand_title.text = f"IN YOUR HAND {len(hand)}"
        if field:
            for label, colour, cards in groups:
                header(f"{label}  {len(cards)}", colour)
                for card in cards:
                    word = "ACTIVATE" if card.get("activatable") else ""
                    is_heroine = str(card.get("type", "")).upper() == "HEROINE"
                    row_kwargs = {"border": theme.GOLD_DIM if is_heroine
                                  else (theme.GOLD if card.get("activatable")
                                        else theme.rgba(theme.MANA["VIOLET"], 0.55)),
                                  "tint": [theme.GOLD if is_heroine else theme.MANA["VIOLET"]]}
                    self._hand_box.add_widget(CardRow(
                        card, action_word=word, compact=compact, height=row_h,
                        on_tap=self._open_card, **row_kwargs))
        # The hand line is built once, so its used pile pill keeps its place.
        self._hand_head.height = header_h
        self._hand_box.add_widget(self._hand_head)
        if not hand:
            self._hand_box.add_widget(Label(text="Empty hand.", size=theme.FONT_SMALL,
                                            colour=theme.DIM, size_hint_y=None,
                                            height=row_h))
        arrivals = []
        for card in hand:
            word = "PLAY" if card.get("playable") else ""
            row = CardRow(card, action_word=word, compact=compact, height=row_h,
                          on_tap=self._open_card, mana_preview=True)
            self._hand_box.add_widget(row)
            if card.get("id") not in self._hand_seen:
                arrivals.append(row)
        self._hand_seen = {card.get("id") for card in hand}
        if arrivals:
            Clock.schedule_once(lambda *_: self._slide_in(arrivals), 0)
        Clock.schedule_once(lambda *_: setattr(self._hand_scroll, "scroll_y", 1), 0.02)

    # ── motion ─────────────────────────────────────────────────────────────
    def _slide_in(self, rows) -> None:
        """New cards slip into the hand from the right, one after another."""
        for index, row in enumerate(rows):
            if row.parent is None:
                continue
            end = row.x

            def start(_dt, widget=row, target=end):
                # The list may lay the row out again: restart the slip.
                widget.x = target + dp(72)
                widget.opacity = 0
                Animation(x=target, opacity=1, d=SLIDE_SECONDS,
                          t="out_quad").start(widget)

            Clock.schedule_once(start, SLIDE_STAGGER * index)

    def _pool_change(self, seat: str, pool: dict) -> dict:
        """The mana steps since the last paint: one signed number per colour."""
        after = {k: int(v or 0) for k, v in (pool or {}).items()}
        before = self._pool_seen.get(seat)
        self._pool_seen[seat] = after
        if before is None:
            return {}
        return {name: after.get(name, 0) - before.get(name, 0)
                for name in MANA_ORDER
                if after.get(name, 0) != before.get(name, 0)}

    def _queue_floats(self, row, steps: dict) -> None:
        """Hold the numbers one frame, so the pips are laid out to hang from."""
        for name, step in (steps or {}).items():
            Clock.schedule_once(
                lambda _dt, colour=name, amount=step: self._float_step(row, colour, amount),
                0)

    def _float_step(self, row, name: str, step: int) -> None:
        """A +1 or -1 drifts from the pip, with sparks in that colour."""
        pip = row.slot(name)
        if pip is None or not step:
            return
        x, y = self.to_widget(*pip.to_window(pip.center_x, pip.center_y))
        pulse(pip, duration=0.3 if step < 0 else 0.28,
              low=0.3 if step < 0 else 0.4)
        self._mana_fx(x, y, name, step, chime=row is self._mana)
        tag = Label(text=f"{step:+d}", size=theme.FONT_SMALL,
                    colour=theme.GOLD if step > 0 else theme.MUTED,
                    size_hint=(None, None), halign="center")
        tag.size = (dp(36), dp(18))
        tag.pos = (x - tag.width / 2, y - dp(4))
        self.add_widget(tag)
        drift = Animation(y=tag.y - dp(26), opacity=0, d=0.9, t="out_quad")
        drift.bind(on_complete=lambda *_: (self.remove_widget(tag)
                                           if tag.parent is self else None))
        drift.start(tag)

    def _mana_fx(self, x: float, y: float, name: str, step: int,
                 chime: bool = False) -> None:
        """Colour sparks at a mana pip: spend falls, gain rises."""
        overlay = self._front_fx()
        if overlay is None:
            return
        palette = mana_palette([name])
        if not palette:
            return
        amount = min(3, max(1, abs(int(step))))
        if step < 0:
            overlay.burst((x, y), colours=palette,
                          count=8 + 4 * (amount - 1), life=0.55,
                          gravity=-dp(260), upward=dp(50),
                          speed=(dp(50), dp(150)), clear=False)
            if chime:
                self._sound(f"mana_{str(name).lower()}")
        else:
            overlay.burst((x, y), colours=palette,
                          count=5 + 2 * (amount - 1), life=0.62,
                          gravity=dp(70), upward=dp(70),
                          speed=(dp(14), dp(52)), clear=False)

    # ── the rival's field ──────────────────────────────────────────────────
    def _paint_opp_girls(self, field) -> None:
        """Gold pills, one per heroine the rival controls. Each answers a tap."""
        girls = [c for c in (field or [])
                 if str(c.get("type", "")).upper() == "HEROINE"]
        self._opp_girls.clear_widgets()
        if not girls:
            self._opp_girls.add_widget(Label(text="No heroines on the field.",
                                             size=theme.FONT_MICRO, colour=theme.DIM,
                                             size_hint_x=None, width=dp(170)))
            return
        self._opp_girls.add_widget(Label(text="HEROINES", size=theme.FONT_MICRO,
                                         colour=theme.GOLD, size_hint_x=None,
                                         width=dp(70)))
        for card in girls:
            chip = Chip(text=card.get("name", "Heroine"), colour=theme.GOLD,
                        filled=True, min_height=dp(18))
            chip.bind(on_touch_down=lambda c, touch, data=card: self._tap_rival_card(data, c, touch))
            self._opp_girls.add_widget(chip)

    def _paint_opp_cards(self, field) -> None:
        """Blue pills, one per event or charm the rival controls. Each answers a tap."""
        cards = [c for c in (field or [])
                 if str(c.get("type", "")).upper() != "HEROINE"]
        self._opp_cards.clear_widgets()
        if not cards:
            self._opp_cards.add_widget(Label(text="No events or charms on the field.",
                                             size=theme.FONT_MICRO, colour=theme.DIM,
                                             size_hint_x=None, width=dp(230)))
            return
        self._opp_cards.add_widget(Label(text="EVENTS & CHARMS", size=theme.FONT_MICRO,
                                         colour=theme.BLUE, size_hint_x=None,
                                         width=dp(116)))
        for card in cards:
            chip = Chip(text=card.get("name", "Card"), colour=theme.BLUE,
                        filled=True, min_height=dp(18))
            chip.bind(on_touch_down=lambda c, touch, data=card: self._tap_rival_card(data, c, touch))
            self._opp_cards.add_widget(chip)

    def _tap_rival_card(self, card, chip, touch):
        """Read one of the rival's field cards. The card is read-only here."""
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        haptics.tap()
        self._inspect(card)
        return True

    # ── the used piles ─────────────────────────────────────────────────────
    def _paint_used(self, me: dict, op: dict) -> None:
        """The pills carry the count of each used pile."""
        mine = len(me.get("used") or [])
        rival = len(op.get("used") or [])
        self._used_chip.text = f"USED {mine}"
        self._opp_used.text = f"USED {rival}"
        self._used_chip.color = theme.GOLD if mine else theme.DIM
        self._opp_used.color = theme.BLUE if rival else theme.DIM

    def _open_used(self, seat: str, chip, touch):
        """Tap a used pile pill: list that pile."""
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        haptics.tap()
        self._show_used(seat)
        return True

    def _show_used(self, seat: str) -> None:
        if self.match is None:
            return
        state = self.match.state()
        side = (state.get("me") if seat == "me" else state.get("opponent")) or {}
        if self._used_sheet is None:
            self._used_sheet = UsedSheet(on_close=self._close_used, on_pick=self._inspect)
        self._used_sheet.show(side.get("used") or [], mine=seat == "me")
        self._used_sheet.pos = self.pos
        self._used_sheet.size = self.size
        if self._used_sheet.parent is not self:
            self.add_widget(self._used_sheet)
        slide_in(self._used_sheet)

    def _close_used(self) -> None:
        """Close the pile, and any card read from it."""
        self._close_sheet()
        sheet = self._used_sheet
        if sheet is not None and sheet.parent is self:
            self.remove_widget(sheet)

    # ── the deck, and its power ────────────────────────────────────────────
    def _open_deck(self, *_):
        """Tap the cardback: what is left in the deck, and its power."""
        if self.match is None:
            return
        me = self.match.state().get("me") or {}
        power_id = str(me.get("power") or "")
        power = next((row for row in data.deck_powers() if row["id"] == power_id), {})
        if self._deck_sheet is None:
            self._deck_sheet = DecklistSheet(on_close=self._close_deck,
                                             on_power=self._show_deck_power)
        self._deck_sheet.show(me.get("deck") or [], power)
        self._deck_sheet.pos = self.pos
        self._deck_sheet.size = self.size
        if self._deck_sheet.parent is not self:
            self.add_widget(self._deck_sheet)
        slide_in(self._deck_sheet)

    def _close_deck(self) -> None:
        """Close the decklist, and the power sheet opened from it."""
        self._close_deck_power()
        sheet = self._deck_sheet
        if sheet is not None and sheet.parent is self:
            self.remove_widget(sheet)

    def _show_deck_power(self, power: dict) -> None:
        """The deck's power, one colour-coded row per cost."""
        actions = self.match.actions() if self.match is not None else {}
        if self._power_sheet is None:
            self._power_sheet = DeckPowerSheet(on_close=self._close_deck_power,
                                               on_activate=self._activate_deck_power)
        self._power_sheet.show(power, can_use=bool(actions.get("can_power")),
                               reason=str(actions.get("power_reason") or ""))
        self._power_sheet.pos = self.pos
        self._power_sheet.size = self.size
        if self._power_sheet.parent is not self:
            self.add_widget(self._power_sheet)
        slide_in(self._power_sheet)

    def _activate_deck_power(self, power: dict) -> None:
        """Use the deck power from the open power sheet, closing it first."""
        if self.match is None or self._busy:
            return
        actions = self.match.actions()
        if not actions.get("can_power"):
            if self._power_sheet is not None:
                self._power_sheet.show(
                    power, can_use=False,
                    reason=str(actions.get("power_reason") or ""))
            return
        self._close_deck()
        self._sound("mana")
        self._run(self.match.use_power)

    def _close_deck_power(self) -> None:
        sheet = self._power_sheet
        if sheet is not None and sheet.parent is self:
            self.remove_widget(sheet)

    # ── the journey ────────────────────────────────────────────────────────
    def _paint_journey(self) -> None:
        """The chip says where the Journey stands: counting, live, or settled."""
        journey = self._journey_data or {}
        chip = self._journey_chip
        if not journey:
            chip.opacity = 0
            return
        chip.opacity = 1
        done_by = journey.get("completed_by") or ""
        if done_by == "USER":
            chip.text = "JOURNEY \u00b7 YOURS"
            live = True
        elif done_by:
            chip.text = "JOURNEY \u00b7 LOST"
            live = False
        elif journey.get("active"):
            chip.text = "JOURNEY"
            live = True
        else:
            till = journey.get("turns_until")
            chip.text = "JOURNEY IN 1" if till == 1 else f"JOURNEY IN {till or 0}"
            live = False
        chip._bg_colour.rgba = theme.GOLD if live else theme.PANEL_3
        chip.color = theme.BG if live else theme.MUTED
        # Sparks by the chip once for each completed Journey. Several Journeys
        # can finish in one match: the next arms with completed_by empty, and
        # that empty value re-arms the burst for the next completion.
        if not done_by:
            self._journey_done = ""
        elif done_by != self._journey_done:
            self._journey_done = done_by
            # Let the chip take its new text and the bar lay it out first.
            Clock.schedule_once(lambda _dt: self._celebrate_journey(), 0.16)

    def _celebrate_journey(self) -> None:
        """A gold burst around the Journey chip when a Journey is completed."""
        chip = self._journey_chip
        fx = self._fx
        if fx is None or chip.opacity <= 0:
            return
        # On top of any sheet already open, so the sparks are not hidden.
        if fx.parent is self:
            self.remove_widget(fx)
            self.add_widget(fx)
        fx.pos = self.pos
        fx.size = self.size
        # A chip's pos is already in window coordinates; the overlay's canvas
        # starts at the screen's own corner.
        cx = chip.x + chip.width / 2 - self.x
        cy = chip.y + chip.height / 2 - self.y
        fx.burst((cx, cy), "S+")

    def _open_journey(self, chip, touch):
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        haptics.tap()
        if not self._journey_data:
            return True
        if self._journey_sheet is None:
            self._journey_sheet = JourneySheet(on_close=self._close_journey)
        self._journey_sheet.show(self._journey_data)
        self._journey_sheet.pos = self.pos
        self._journey_sheet.size = self.size
        if self._journey_sheet.parent is not self:
            self.add_widget(self._journey_sheet)
        slide_in(self._journey_sheet)
        return True

    # ── the timeline, full screen ─────────────────────────────────────────
    def _open_phases(self, chip, touch):
        """The top-right turn chip opens the phase order for this turn."""
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        haptics.tap()
        if self.match is None:
            return True
        state = self.match.state()
        if self._phase_sheet is None:
            self._phase_sheet = PhaseSheet(on_close=self._close_phases)
        self._phase_sheet.show(state.get("phase", ""), state.get("turn", 0),
                                state.get("active_seat") == "PLAYER_TURN")
        self._phase_sheet.pos = self.pos
        self._phase_sheet.size = self.size
        if self._phase_sheet.parent is not self:
            self.add_widget(self._phase_sheet)
        slide_in(self._phase_sheet)
        return True

    def _close_phases(self) -> None:
        sheet = self._phase_sheet
        if sheet is not None and sheet.parent is self:
            self.remove_widget(sheet)

    def _open_feed(self, chip, touch):
        """Open the timeline over the whole screen, so the lines are easy to read."""
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        haptics.tap()
        if self.match is None:
            return True
        self._open_feed_sheet()
        return True

    def _open_feed_sheet(self, title: str | None = None) -> None:
        """Show every timeline line over the whole screen."""
        if self.match is None:
            return
        if self._timeline_sheet is None:
            self._timeline_sheet = FeedSheet(on_close=self._close_feed)
        self._timeline_sheet.pos = self.pos
        self._timeline_sheet.size = self.size
        self._timeline_sheet.show(self._feed_text(whole=True), title=title)
        if self._timeline_sheet.parent is not self:
            self.add_widget(self._timeline_sheet)
        slide_in(self._timeline_sheet)

    def _close_feed(self) -> None:
        sheet = self._timeline_sheet
        if sheet is not None and sheet.parent is self:
            self.remove_widget(sheet)

    def _close_journey(self) -> None:
        sheet = self._journey_sheet
        if sheet is not None and sheet.parent is self:
            self.remove_widget(sheet)

    def _show_reward(self, payload: dict, deliver) -> None:
        """The rules want a prize pick. Only the tiles can answer it."""
        self._pending_reward = deliver
        if self._reward_sheet is None:
            self._reward_sheet = RewardSheet(on_pick=self._take_reward)
        self._reward_sheet.pos = self.pos
        self._reward_sheet.size = self.size
        self._reward_sheet.show(payload.get("options") or [])
        if self._reward_sheet.parent is not self:
            self.add_widget(self._reward_sheet)
        slide_in(self._reward_sheet)

    def _take_reward(self, text) -> None:
        deliver, self._pending_reward = self._pending_reward, None
        if deliver:
            deliver(text)

    def _hide_reward(self) -> None:
        sheet = self._reward_sheet
        if sheet is not None and sheet.parent is self:
            self.remove_widget(sheet)
        self._pending_reward = None

    # ── actions ────────────────────────────────────────────────────────────
    def _inspect(self, card: dict) -> None:
        """Read a card without using it: the question sheet keeps its place."""
        self._sheet.open_card(card, False, False, show_action=False)
        self._sheet.pos = self.pos
        self._sheet.size = self.size
        if self._sheet.parent is not self:
            self.add_widget(self._sheet)
        slide_in(self._sheet)

    def _open_card(self, card: dict) -> None:
        if self.match is None or self.match.finished:
            return
        self._sheet.open_card(card, card.get("playable", False),
                              card.get("activatable", False))
        self._sheet.pos = self.pos
        self._sheet.size = self.size
        if self._sheet.parent is not self:
            self.add_widget(self._sheet)
        slide_in(self._sheet)

    def _close_sheet(self) -> None:
        self._sheet.cleanup_holo()
        if self._sheet.parent is self:
            self.remove_widget(self._sheet)

    def _sound(self, name: str) -> None:
        """One short effect for a board action. Sound never breaks the board."""
        try:
            from app import audio

            audio.audio.play(name)
        except Exception:
            pass

    def _use_card(self, card: dict) -> None:
        if self._busy or self.match is None:
            return
        self._close_sheet()
        if self._network is not None:
            if card.get("activatable") and not card.get("playable"):
                self._sound("charm")
                self._run(lambda: self._network_do("activate", card))
            else:
                kind = str(card.get("type") or "")
                self._sound({"HEROINE": "heroine", "CHARM": "charm",
                             "EVENT": "event"}.get(kind, "card"))
                self._run(lambda: self._network_do("play", card))
            return
        if card.get("activatable") and not card.get("playable"):
            self._sound("charm")
            self._run(lambda: self.match.activate(card["id"]))
        else:
            kind = str(card.get("type") or "")
            self._sound({"HEROINE": "heroine", "CHARM": "charm",
                         "EVENT": "event"}.get(kind, "card"))
            self._run(lambda: self.match.play(card["id"]))

    def _use_power(self, chip, touch):
        """Tap the power chip to spend the deck power for this turn."""
        if not chip.collide_point(*touch.pos) or touch.button != "left":
            return False
        haptics.tap()
        if self.match is None or self._busy:
            return True
        actions = self.match.actions()
        if not actions.get("can_power"):
            # Say why instead of leaving the tap silent.
            self._hint.text = (str(actions.get("power_reason") or "")
                               or "The deck power is not ready.")
            return True
        self._sound("mana")
        if self._network is not None:
            self._run(lambda: self._network_do("power", None))
        else:
            self._run(self.match.use_power)
        return True

    def _end(self) -> None:
        if self._busy or self.match is None:
            return
        self._sound("phase")
        if self._network is not None:
            self._run(lambda: self._network_do("end", None))
        else:
            self._run(self.match.end_phase)

    def _celebrate_result(self, winner: str) -> None:
        """A winner-colour burst above the result panel."""
        gen = self._job_id
        rank = str(winner or "").upper()
        if rank == "USER":
            palette = [theme.GOLD[:3], (1.0, 0.84, 0.36), (1.0, 0.97, 0.84)]
        elif rank == "OP":
            palette = [theme.BLUE[:3], (0.45, 0.78, 1.0), theme.SILVER[:3]]
        else:
            palette = [theme.SILVER[:3], theme.MUTED[:3], theme.GOLD[:3]]

        def go(*_args):
            if gen != self._job_id:
                return
            overlay = self._front_fx()
            if overlay is None:
                return
            overlay.burst((self.width / 2, self.height * 0.70),
                          colours=palette, count=54, life=1.3,
                          gravity=-dp(170), upward=dp(120),
                          speed=(dp(80), dp(300)))

        Clock.schedule_once(go, 0.18)

    def _show_result(self) -> None:
        if self.match is None or not self.match.finished:
            return
        if self._network is not None:
            self._network_show_result()
            return
        if self._result.parent is self:
            return
        # The rules pay once. A second visit to this sheet pays nothing.
        reward = {"gold": 0, "item": None}
        if not self._paid:
            self._paid = True
            try:
                reward = data.match_reward(self.deck_id, self.opponent,
                                           self.match.winner == "USER",
                                           getattr(self.match, "heroines_played", 0),
                                           sp_progress=not self._skirmish)
                self.set_currency(reward.get("balance") or data.currency())
            except Exception as exc:
                print(f"[match] reward failed: {exc}")
            if self._cup:
                try:
                    outcome = cup.record(self.match.winner == "USER")
                    if outcome.get("message"):
                        reward = dict(reward or {}, note=outcome["message"])
                        self.set_currency(data.currency())
                except Exception as exc:
                    print(f"[match] cup round failed: {exc}")
        self._result.show(self.match.winner or "DRAW", self.match.state()["turn"], reward)
        self._result.set_first_button("THE CUP" if self._cup else "REMATCH")
        self._result.pos = self.pos
        self._result.size = self.size
        self.add_widget(self._result)
        slide_in(self._result)
        self._celebrate_result(self.match.winner or "DRAW")

    def on_back_pressed(self) -> bool:
        """The phone's back key: close the top sheet, else ask to leave."""
        haptics.back()
        if self._confirm is not None and self._confirm.parent is self:
            self._close_confirm()
            return True
        if self._sheet is not None and self._sheet.parent is self:
            self._close_sheet()
            return True
        if self._used_sheet is not None and self._used_sheet.parent is self:
            self._close_used()
            return True
        if self._power_sheet is not None and self._power_sheet.parent is self:
            self._close_deck_power()
            return True
        if self._deck_sheet is not None and self._deck_sheet.parent is self:
            self._close_deck()
            return True
        if self._phase_sheet is not None and self._phase_sheet.parent is self:
            self._close_phases()
            return True
        if self._timeline_sheet is not None and self._timeline_sheet.parent is self:
            self._close_feed()
            return True
        if self._journey_sheet is not None and self._journey_sheet.parent is self:
            self._close_journey()
            return True
        if self._reward_sheet is not None and self._reward_sheet.parent is self:
            # A prize pick is required before the match moves on.
            return True
        if self._result.parent is self:
            self.nav("home")
            return True
        self._ask_leave()
        return True

    def _go_home(self, chip, touch):
        """Back asks first: a live match would be lost to one stray tap."""
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.back()
            self._ask_leave()
        return True

    def _ask_leave(self) -> None:
        """Ask before a live match is given up. A finished one just goes home."""
        if self.match is None or self.match.finished:
            self.nav("home")
            return
        if self._confirm is None:
            self._confirm = ConfirmSheet(on_stay=self._close_confirm,
                                         on_leave=self._leave_match)
        self._confirm.pos = self.pos
        self._confirm.size = self.size
        if self._confirm.parent is not self:
            self.add_widget(self._confirm)
        slide_in(self._confirm)

    def _close_confirm(self) -> None:
        if self._confirm is not None and self._confirm.parent is self:
            self.remove_widget(self._confirm)

    def _leave_match(self) -> None:
        """Give the match up and go back. No reward is paid for this."""
        self._close_confirm()
        self._close_used()
        self._close_phases()
        self._release_prompt()
        was_network = self._network is not None
        session = self._network_session
        if (was_network and session is not None and self.match is not None
                and not self.match.finished):
            self._network_send_end(
                session, session.opponent_player_id or "", session.player_id, "concede")
        self._cleanup_network()
        self.nav("multiplayer" if was_network else "home")
