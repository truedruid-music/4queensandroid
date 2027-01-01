"""Learn to Play: the goal, a turn, deck rules and a keyword glossary.

A static page for new players. The wording follows the rules the app and the
engine enforce, so a new deck and a first match match what is written here.
"""

from __future__ import annotations

from kivy.graphics import Color, Line
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget

from app import theme
from app.kit import Label, Panel, Title
from app.match.view import TypePunch
from app.screens.base import BaseScreen

TURN_STEPS = (
    "Draw 1 card at the start of your turn.",
    "Mana refills each turn. Items and Charms give you mana of their colours.",
    "Play cards from your Hand, then tap END PHASE. The rival takes a turn.",
    "Your Hand holds 7 cards. Discard down to 7 at the end of your turn.",
    "A girl cost needs that many Heroines on your field to pay it.",
)

# The six states of one turn, in the order the engine runs them.
TURN_STATES = (
    ("Turn start", "Mana refills. Start-of-turn effects run."),
    ("Draw", "Draw 1 card. There is no draw on turn 1."),
    ("Main one", "Play cards and activate charms."),
    ("Counter Op", "The other player may answer with an Action. "
                   "Only Action cards can be played in this window."),
    ("Main two", "Only after a counter Action. The turn owner plays "
                 "again."),
    ("Turn end", "End-of-turn effects run. Discard down to 7. "
                 "The turn passes to the other player."),
)

TURN_FLOW_NOTE = (
    "Each turn runs through these states in order. Tap the turn chip in a "
    "match to see this list with the current state lit in gold. If the "
    "other player plays no Action in Counter Op, Main two is skipped."
)

CARD_TYPES = (
    ("Heroine", "Stays on the field. Control 4 at the end of your turn to win."),
    ("Item", "Makes mana. Goes to the Used Pile after it plays."),
    ("Action", "A one-time effect. Goes to the Used Pile after it plays."),
    ("Event", "Stays on the field. Triggers at the start or end of a turn."),
    ("Charm", "Stays on the field. Triggers when it enters and at the end of your turn."),
)

DECK_RULES = (
    "A deck is exactly 40 cards.",
    "Exactly 4 Heroines. No Heroine can appear twice.",
    "Your 4 Heroines must add up to 13 or more printed mana cost. "
    "Girl cost does not count.",
    "At most 4 copies of any other card.",
    "SP decks can only use cards you own. MP decks can use every enabled card.",
)

WORDS = (
    ("Deck", "Your draw pile. You draw from the top."),
    ("Hand", "Cards you hold and can play. The limit is 7."),
    ("Field", "Cards in play: Heroines, Events and Charms."),
    ("Used Pile", "Cards after they play, and cards you Discard."),
    ("Mana", "The colours you pay to play a card. It refills each turn."),
    ("Capacity", "The most mana of one colour you can hold. Items can raise it."),
)

# Alphabetical, so a keyword on a card is easy to find.
KEYWORDS = (
    ("Discard", "Put cards from your Hand into the Used Pile."),
    ("Dream", "Create a copy of a card. The card text says where the copy "
              "goes: usually your Used Pile, sometimes your Hand."),
    ("Flip", "Put a card on top of its owner's Deck."),
    ("Gather", "Look at the top X cards of your Deck. You may add an Item "
               "from them to your Hand. Put the rest on the bottom of your "
               "Deck in any order."),
    ("Illuminate", "Look at the top X cards of your Deck. You may put them "
                   "back in any order."),
    ("Peak", "Look at the top X cards of your Deck. You may put them on the "
             "bottom of your Deck."),
    ("Pluck", "Pick X cards at random from Y cards of your Deck and put "
              "them in your Hand."),
    ("Recall", "Return an Event with cost X or less from your Used Pile to "
               "the Field."),
    ("Shuffle", "Mix your Deck into a random order."),
    ("Silence", "Stop a card's effects for a time."),
    ("Tuck", "Put a card on the bottom of your Deck."),
    ("Twirl", "Look at the bottom X cards of your Deck. You may put them "
              "back in any order."),
    ("Weave", "Add a random card of the named type from your Deck to your "
              "Hand."),
)


class _FlowArrow(Widget):
    """A short gold down arrow between two turn states."""

    def __init__(self, **kwargs):
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(18))
        super().__init__(**kwargs)
        with self.canvas:
            self._colour = Color(*theme.GOLD_DIM)
            self._stem = Line(width=dp(2))
            self._head = Line(width=dp(2))
        self.bind(pos=self._sync, size=self._sync)
        self._sync()

    def _sync(self, *_):
        cx = self.center_x
        top = self.top
        tip = self.y + dp(2)
        self._stem.points = [cx, top, cx, tip + dp(7)]
        self._head.points = [cx - dp(5), tip + dp(8),
                             cx, tip,
                             cx + dp(5), tip + dp(8)]


class TutorialScreen(BaseScreen):
    heading = "Learn to Play"

    def build(self) -> None:
        self.section("THE GOAL")
        self.body.add_widget(self._goal())

        self.section("A TURN")
        self.body.add_widget(self._bullets(TURN_STEPS))

        self.section("TURN STATES AND FLOW")
        self.body.add_widget(self._turn_flow())

        self.section("CARD TYPES")
        for name, text in CARD_TYPES:
            colour = theme.TYPE_COLOUR.get(name.upper(), theme.GOLD)
            self.body.add_widget(self._entry(name, text, colour=colour,
                                             kind=name.upper()))

        self.section("DECK BUILDING")
        self.body.add_widget(self._bullets(DECK_RULES))

        self.section("WORDS YOU WILL SEE")
        for name, text in WORDS:
            self.body.add_widget(self._entry(name, text))

        self.section("KEYWORDS")
        for name, text in KEYWORDS:
            self.body.add_widget(self._entry(name, text))

    # ── building blocks ─────────────────────────────────────────────────────
    @staticmethod
    def _wrap(label) -> None:
        """Let a wrapped label take the height its own text needs."""
        label.bind(width=lambda label, width: setattr(
            label, "text_size", (max(width, 1), None)))
        label.bind(texture_size=lambda label, size: setattr(
            label, "height", max(size[1], dp(18))))

    def _panel(self) -> Panel:
        panel = Panel(size_hint_y=None, colour=theme.BG_SOFT, border=theme.LINE,
                      padding=[dp(12), dp(10)], spacing=dp(6))
        panel.bind(minimum_height=panel.setter("height"))
        return panel

    def _goal(self) -> Panel:
        panel = Panel(size_hint_y=None, colour=theme.PANEL_2, border=theme.GOLD,
                      padding=[dp(12), dp(10)], spacing=dp(6))
        panel.bind(minimum_height=panel.setter("height"))
        line = Title(text="Control 4 Heroines at the end of your turn to win.",
                     size=theme.FONT_HEADING, colour=theme.GOLD, wrap=True,
                     halign="left", valign="top", size_hint_y=None,
                     height=dp(26))
        self._wrap(line)
        panel.add_widget(line)
        note = Label(text="There is no combat and no damage. Heroines stay on "
                          "the field until a card removes them.",
                     size=theme.FONT_SMALL, colour=theme.MUTED, wrap=True,
                     halign="left", valign="top", size_hint_y=None,
                     height=dp(18))
        self._wrap(note)
        panel.add_widget(note)
        return panel

    def _bullets(self, lines) -> Panel:
        panel = self._panel()
        for line in lines:
            label = Label(text=f"\u00b7  {line}", size=theme.FONT_SMALL,
                          colour=theme.TEXT, wrap=True, halign="left",
                          valign="top", size_hint_y=None, height=dp(18))
            self._wrap(label)
            panel.add_widget(label)
        return panel

    def _turn_flow(self) -> Panel:
        """The turn states in order, linked by down arrows."""
        panel = self._panel()
        note = Label(text=TURN_FLOW_NOTE, size=theme.FONT_SMALL,
                     colour=theme.MUTED, wrap=True, halign="left",
                     valign="top", size_hint_y=None, height=dp(18))
        self._wrap(note)
        panel.add_widget(note)
        for index, (name, text) in enumerate(TURN_STATES, start=1):
            if index > 1:
                panel.add_widget(_FlowArrow())
            row = Panel(size_hint_y=None, colour=theme.PANEL_2,
                        border=theme.GOLD_DIM,
                        padding=[dp(10), dp(8)], spacing=dp(2))
            row.bind(minimum_height=row.setter("height"))
            head = BoxLayout(size_hint_y=None, height=dp(22), spacing=dp(6))
            head.add_widget(Label(text=str(index), size=theme.FONT_LABEL,
                                  colour=theme.GOLD, size_hint_x=None,
                                  width=dp(18)))
            head.add_widget(Label(text=name, size=theme.FONT_LABEL,
                                  colour=theme.GOLD, shorten=True))
            row.add_widget(head)
            body = Label(text=text, size=theme.FONT_SMALL, colour=theme.TEXT,
                         wrap=True, halign="left", valign="top",
                         size_hint_y=None, height=dp(18))
            self._wrap(body)
            row.add_widget(body)
            panel.add_widget(row)
        return panel

    def _entry(self, name: str, text: str, colour=None, kind=None) -> Panel:
        panel = self._panel()
        panel.spacing = dp(4)
        if kind:
            # The same punch shape the card lists use, so a player can link
            # the word to the mark on a row.
            head = BoxLayout(orientation="horizontal", size_hint_y=None,
                             height=dp(20), spacing=dp(6))
            head.add_widget(TypePunch(kind))
            head.add_widget(Label(text=name, size=theme.FONT_LABEL,
                                  colour=colour or theme.GOLD, shorten=True))
            panel.add_widget(head)
        else:
            panel.add_widget(Label(text=name, size=theme.FONT_LABEL,
                                   colour=colour or theme.GOLD,
                                   size_hint_y=None, height=dp(20), shorten=True))
        body = Label(text=text, size=theme.FONT_SMALL, colour=theme.TEXT,
                     wrap=True, halign="left", valign="top",
                     size_hint_y=None, height=dp(18))
        self._wrap(body)
        panel.add_widget(body)
        return panel
