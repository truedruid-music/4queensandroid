"""Trivia Hub: the 8 quiz games from the desktop, as phone cards.

Each card names the game, what it asks and its reward. Games that need a
category or a difficulty show their options as tappable chips; the other cards
start on a tap. One-time recall progress and the two cosmetic rewards tie in
with the Card Backs shop and the Trivia Master icon.
"""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget

from app import haptics, theme, trivia_data
from app.kit import Chip, Label, Panel, Tappable, Title
from app.screens.base import BaseScreen

GAME_COLOURS = {
    1: theme.GOLD,
    2: theme.BLUE,
    3: theme.GREEN,
    4: theme.MANA["VIOLET"],
    5: theme.MANA["PINK"],
    6: theme.SILVER,
    7: theme.GOLD,
    8: theme.MANA["BLUE"],
}


class TriviaCard(Tappable):
    """One quiz game in the hub."""

    def __init__(self, game: dict, on_start, **kwargs):
        self.game = dict(game)
        self.on_start = on_start
        gid = int(game.get("id") or 0)
        colour = GAME_COLOURS.get(gid, theme.GOLD)
        self._colour = colour
        options = game.get("categories") or game.get("difficulties") or []
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(176 if options else 128))
        kwargs.setdefault("padding", [dp(12), dp(10)])
        kwargs.setdefault("spacing", dp(6))
        kwargs.setdefault("colour", theme.BG_SOFT)
        kwargs.setdefault("border", theme.rgba(colour, 0.4))
        kwargs.setdefault("tint", [colour])
        super().__init__(**kwargs)

        head = BoxLayout(orientation="horizontal", size_hint_y=None,
                         height=dp(26), spacing=dp(8))
        head.add_widget(Chip(text=f"{gid:02d}", colour=colour, filled=True,
                             min_height=dp(22)))
        head.add_widget(Title(text=game.get("name", "Trivia"),
                              size=theme.FONT_HEADING, shorten=True))
        head.add_widget(Label(text=game.get("reward", ""),
                              size=theme.FONT_MICRO, colour=theme.GOLD,
                              halign="right", shorten=True,
                              size_hint_x=None, width=dp(88)))
        self.add_widget(head)

        self.add_widget(Label(text=game.get("desc", ""),
                              size=theme.FONT_SMALL, colour=theme.MUTED,
                              wrap=True, halign="left", valign="middle",
                              size_hint_y=None, height=dp(32)))

        foot = BoxLayout(orientation="horizontal", size_hint_y=None,
                         height=dp(22), spacing=dp(6))
        if game.get("repeatable"):
            status, status_colour = "REPEATABLE", theme.GREEN
        elif game.get("completed"):
            status, status_colour = "COMPLETED", theme.GREEN
        else:
            status, status_colour = "ONE-TIME", theme.MUTED
        chip = Chip(text=status, colour=status_colour, min_height=dp(22))
        chip.color = status_colour
        foot.add_widget(chip)
        note = ""
        if gid == 1:
            note = "All 5 categories: Trivia Master icon"
        elif gid == 5:
            note = "First win: Trivia Scholar card back"
        if note:
            foot.add_widget(Label(text=note, size=theme.FONT_MICRO,
                                  colour=theme.MUTED, halign="right",
                                  shorten=True))
        self.add_widget(foot)

        self._option_box = None
        if options:
            self._option_box = BoxLayout(orientation="horizontal",
                                         size_hint_y=None, height=dp(34),
                                         spacing=dp(5))
            if game.get("categories"):
                for entry in options:
                    cid = str(entry.get("id") or "")
                    label = str(entry.get("label") or cid.title())
                    done = bool(entry.get("done"))
                    text = f"{label} \u2713" if done else label
                    chip = Chip(text=text,
                                colour=theme.GREEN if done else colour,
                                min_height=dp(34))
                    chip.color = theme.GREEN if done else theme.TEXT
                    chip.bind(on_touch_down=lambda c, t, cid=cid:
                              self._tap_option(c, t, category=cid))
                    self._option_box.add_widget(chip)
            else:
                for label, size in options:
                    chip = Chip(text=str(label), colour=colour,
                                min_height=dp(34))
                    chip.color = theme.TEXT
                    chip.bind(on_touch_down=lambda c, t, label=str(label), size=int(size):
                              self._tap_option(c, t, pool_size=size,
                                               difficulty=label.lower()))
                    self._option_box.add_widget(chip)
            self._option_box.add_widget(Widget())
            self.add_widget(self._option_box)

    def _tap_option(self, chip, touch, **params):
        if chip.collide_point(*touch.pos) and touch.button == "left":
            haptics.tap()
            self.on_start(int(self.game["id"]), **params)
            return True
        return False

    def tap_action(self):
        if self._option_box is None:
            self.on_start(int(self.game["id"]))


class TriviaHubScreen(BaseScreen):
    heading = "Trivia"
    back_target = "play_modes"

    def build(self) -> None:
        self.body.spacing = dp(8)
        self.section("TRIVIA")
        games = trivia_data.games()

        intro = Panel(size_hint_y=None, height=dp(84),
                      padding=[dp(12), dp(10)], spacing=dp(2),
                      colour=theme.BG_SOFT, border=theme.rgba(theme.GOLD_DIM, 0.45))
        intro.add_widget(Label(
            text="8 quiz games. Every correct answer pays gold.",
            size=theme.FONT_SMALL, colour=theme.TEXT,
            size_hint_y=None, height=dp(20), shorten=True))
        intro.add_widget(Label(
            text="Name the cards, not the rules you remember.",
            size=theme.FONT_MICRO, colour=theme.MUTED,
            size_hint_y=None, height=dp(18), shorten=True))
        intro.add_widget(Label(
            text="Card Text Quiz win unlocks the Trivia Scholar card back.",
            size=theme.FONT_MICRO, colour=theme.GOLD,
            size_hint_y=None, height=dp(18), shorten=True))
        self.body.add_widget(intro)

        for game in games:
            self.body.add_widget(TriviaCard(game, on_start=self._start))

        self.body.add_widget(Widget(size_hint_y=None, height=dp(8)))

    def on_enter(self, *args):
        super().on_enter(*args)
        # Progress can change after a quiz, so rebuild the cards.
        self.reload()

    def _start(self, game_type: int, category: str = "", pool_size: int = 0,
               difficulty: str = "easy") -> None:
        self.nav("trivia_puzzle", game_type=game_type, category=category,
                 pool_size=pool_size, difficulty=difficulty or "easy")
