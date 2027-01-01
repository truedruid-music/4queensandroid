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

# ── Journeys ─────────────────────────────────────────────────────────────
JOURNEY_STEPS = (
    ("Sealed", "Every match opens with a Journey in play. Its goals and "
               "its prize stay hidden. Tap the JOURNEY chip in the top bar "
               "to see how soon it opens."),
    ("Opens", "A Journey opens on a random turn from turn 5 to turn 9. "
              "The chip turns gold, and the sheet shows the goals, your "
              "progress and your rival's progress."),
    ("Race", "Both players work on the same goals. Only moves made while "
             "the Journey is live count."),
    ("Claim", "The first player to finish every goal claims the Journey. "
              "If your rival claims it, you get no prize."),
    ("Prize", "At the start of your next turn, three prizes are offered. "
              "Tap one, and its effect resolves at once."),
    ("Next", "A new Journey appears 3 turns after a claim. It opens at "
             "the start of the following turn."),
)

JOURNEY_GOALS = (
    "Play a number of cards of one type: Actions, Charms, Events or Items.",
    "Play a total number of cards.",
    "Play a number of cards in a single turn. This stays done once you "
    "reach it.",
    "Send cards to your Used Pile. This counts cards you play, discard "
    "or sacrifice, and the goal can name one card type.",
    "Draw cards. Only real draws count, such as the turn draw or a Draw "
    "effect. Cards added to your hand by Weave, Pluck or Gather do not "
    "count.",
)

JOURNEY_LIST = (
    ("The Herald's Round", "Play 2 Actions, 3 Charms, and 4 Events."),
    ("The Pyre Tithe", "Send 2 Events to any Used Pile."),
    ("Chorus of Charms", "Play 3 Charms."),
    ("The Chronicle", "Play 3 Events."),
    ("Storming Off", "Play 5 Actions."),
    ("Attrition", "Send 7 cards to the Used Pile."),
    ("A Sudden Flurry", "Play 4 cards in a single turn."),
    ("The Long Procession", "Play 11 cards."),
    ("Ramping", "Play 3 Items and 3 Charms."),
    ("Tempo Play", "Play 2 Actions and send 1 Event to a Used Pile."),
    ("The Wellspring", "Draw 10 cards."),
)

JOURNEY_REWARD_NOTE = (
    "Each Journey rolls three prizes for you when it is set up, and a "
    "menu shows three rewards of different kinds. A reward is left out "
    "when it can do nothing for you, such as Weave an Item with no Item "
    "left in your deck, or a Used Pile reward with an empty Used Pile."
)

JOURNEY_REWARD_GROUPS = (
    ("Draw", (
        "Draw a card.",
        "Draw 2 cards.",
        "Draw 2, then discard 1.",
        "Draw 2 from the bottom of your deck.",
        "Discard 2, then draw 3.",
        "Shuffle your hand into your deck, then draw that many +1.",
    )),
    ("Look at your deck", (
        "Peak 3: look at the top 3 cards and put any on the bottom.",
        "Illuminate 4: look at the top 4 cards and put them back in any "
        "order.",
        "Pluck 1 of 4: pick 1 card at random from 4 cards of your deck "
        "and put it in your hand.",
        "Pluck 2 of 5: pick 2 cards at random from 5 cards of your deck "
        "and put them in your hand.",
        "Gather 4: look at the top 4 and take an Item.",
    )),
    ("Add to your hand", (
        "Weave an Item.",
        "Weave an Action.",
        "Weave an Event.",
        "Weave a Charm.",
    )),
    ("Use your Used Pile", (
        "Return a random card from your Used pile to your hand.",
        "Shuffle your entire Used pile into your deck.",
        "Flip 1 from your Used pile onto your deck.",
        "Shuffle a card from your Used pile into your deck.",
    )),
)

# ── Deck Powers ─────────────────────────────────────────────────────────
DECK_POWER_POINTS = (
    "Each deck has one Deck Power. Pick it in the Deck Builder. A deck "
    "with no pick uses Scrounger.",
    "A Deck Power is not a card. It never goes to a pile or your hand, "
    "and you can use it with an empty hand.",
    "Use it on your own turn for its full mana cost. Tap DECK POWER in a "
    "match, or open your deck sheet from the cardback, tap the power, "
    "then tap ACTIVATE.",
    "You can use it once per turn. It needs your main phase or the "
    "counter window. It cannot be used while another effect is waiting "
    "for an answer.",
    "It is not a card play. It does not raise your Spark and does not "
    "trigger on-play effects. Your rival cannot answer it with an Action.",
    "If a power asks for it, you must have that card in play. Scrapper "
    "needs a Charm on your field.",
    "The game also has boss powers, such as Undertow. Those belong to AI "
    "rivals only and are never on the picker.",
)

DECK_POWER_LIST = (
    ("Scrounger", "4 of any Mana: Each player draws 1 and discards 1."),
    ("Builder", "4 of any Mana: Surge 1."),
    ("Dreamer", "2 Black Mana: Dream 1."),
    ("Planner", "2 White Mana: Peak 1."),
    ("Gatherer", "3 Green Mana: Gather 2."),
    ("Cleaner", "4 Blue Mana: Shuffle in a card from a Used pile into its "
                "owner's deck."),
    ("Scrapper", "5 of any Mana: Sacrifice a Charm, then draw a card. Needs "
                 "a Charm on your field."),
    ("Sprinter", "2 Yellow Mana: Increase your Spark Counter by 1 this "
                 "turn."),
    ("Chanter", "3 Pink Mana: Silence a Charm until your next turn."),
)

WORDS = (
    ("Deck", "Your draw pile. You draw from the top."),
    ("Deck Power", "A once-a-turn ability that belongs to your deck, not "
                   "to a card."),
    ("Journey", "A shared goal that both players race to finish for a "
                "prize."),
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

        self.section("JOURNEYS")
        self.body.add_widget(self._journeys())

        self.section("DECK POWERS")
        self.body.add_widget(self._deck_powers())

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

    def _journeys(self) -> Panel:
        """How a Journey runs, what it can ask, the list, and the prizes."""
        panel = self._panel()
        note = Label(text="A Journey is a shared goal. Both players race to "
                          "finish the same goals, and the first to finish "
                          "claims it.",
                     size=theme.FONT_SMALL, colour=theme.MUTED, wrap=True,
                     halign="left", valign="top", size_hint_y=None,
                     height=dp(18))
        self._wrap(note)
        panel.add_widget(note)
        for index, (name, text) in enumerate(JOURNEY_STEPS, start=1):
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
        panel.add_widget(Label(text="WHAT A JOURNEY CAN ASK",
                               size=theme.FONT_MICRO, colour=theme.GOLD,
                               size_hint_y=None, height=dp(20), halign="left"))
        for line in JOURNEY_GOALS:
            label = Label(text=f"\u00b7  {line}", size=theme.FONT_SMALL,
                          colour=theme.TEXT, wrap=True, halign="left",
                          valign="top", size_hint_y=None, height=dp(18))
            self._wrap(label)
            panel.add_widget(label)
        panel.add_widget(Label(text="ALL JOURNEYS IN THE GAME",
                               size=theme.FONT_MICRO, colour=theme.GOLD,
                               size_hint_y=None, height=dp(20), halign="left"))
        for name, text in JOURNEY_LIST:
            row = self._entry(name, text)
            panel.add_widget(row)
        panel.add_widget(Label(text="THE PRIZES", size=theme.FONT_MICRO,
                               colour=theme.GOLD, size_hint_y=None,
                               height=dp(20), halign="left"))
        note = Label(text=JOURNEY_REWARD_NOTE, size=theme.FONT_SMALL,
                     colour=theme.MUTED, wrap=True, halign="left",
                     valign="top", size_hint_y=None, height=dp(18))
        self._wrap(note)
        panel.add_widget(note)
        for title, lines in JOURNEY_REWARD_GROUPS:
            panel.add_widget(Label(text=title, size=theme.FONT_LABEL,
                                   colour=theme.TEXT, size_hint_y=None,
                                   height=dp(20), halign="left"))
            for line in lines:
                label = Label(text=f"\u00b7  {line}", size=theme.FONT_SMALL,
                              colour=theme.TEXT, wrap=True, halign="left",
                              valign="top", size_hint_y=None, height=dp(18))
                self._wrap(label)
                panel.add_widget(label)
        return panel

    def _deck_powers(self) -> Panel:
        """What a Deck Power is, how to use it, and the nine player powers."""
        panel = self._panel()
        for line in DECK_POWER_POINTS:
            label = Label(text=f"\u00b7  {line}", size=theme.FONT_SMALL,
                          colour=theme.TEXT, wrap=True, halign="left",
                          valign="top", size_hint_y=None, height=dp(18))
            self._wrap(label)
            panel.add_widget(label)
        panel.add_widget(Label(text="THE PLAYER POWERS",
                               size=theme.FONT_MICRO, colour=theme.GOLD,
                               size_hint_y=None, height=dp(20), halign="left"))
        for name, text in DECK_POWER_LIST:
            row = self._entry(name, text)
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
