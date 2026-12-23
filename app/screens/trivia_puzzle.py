"""Trivia Puzzle: one phone screen for the desktop's 8 quiz games.

Games 1-6 and 8 use the desktop game classes from ``engine/game/trivia``; the
Card Art Quiz uses ``trivia_data.ArtQuizSession`` with a random texture crop
of the phone flat art. Rewards, timers and the two cosmetic unlocks match the
desktop rules.
"""

from __future__ import annotations

import os
import random

from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from app import data, haptics, theme, trivia_data
from app.kit import Chip, Label, Panel, PrimaryButton, Section, Tappable, Title
from app.screens.base import BaseScreen

MANA_ORDER = ("WHITE", "BLACK", "PINK", "GREEN", "BLUE", "YELLOW", "GIRL")
MANA_ICON_FILES = {
    "WHITE": "White.png",
    "BLACK": "Black.png",
    "PINK": "Pink.png",
    "GREEN": "Green.png",
    "BLUE": "Blue.png",
    "YELLOW": "Yellow.png",
    "GIRL": "Heroine.png",
}
MANA_DIR = os.path.join(data.APP_DIR, "assets", "mana")

LETTER_ROWS = (
    ("QWERTYUIOP", 0.0),
    ("ASDFGHJKL", 0.5),
    ("ZXCVBNM", 1.5),
)

SUBMIT_GAMES = (1, 3, 4, 5, 7, 8)


def _mana_icon(colour: str) -> str:
    name = MANA_ICON_FILES.get(str(colour).upper(), "")
    path = os.path.join(MANA_DIR, name) if name else ""
    return path if path and os.path.exists(path) else ""


def _wrap_label(text: str = "", colour=None, size=None, font_name=None) -> Label:
    """A left-aligned wrapped line that grows to fit its text."""
    kwargs = dict(
        text=text,
        size=size or theme.FONT_BODY,
        colour=colour or theme.TEXT,
        wrap=True,
        halign="left",
        valign="top",
        size_hint_y=None,
        height=dp(24),
    )
    if font_name:
        kwargs["font_name"] = font_name
    label = Label(**kwargs)
    label.bind(width=lambda inst, w: setattr(inst, "text_size", (max(w, 1), None)))
    label.bind(texture_size=lambda inst, ts:
               setattr(inst, "height", max(dp(20), ts[1] + dp(4))))
    return label


class TapButton(Tappable):
    """A small tappable plate with one centered label."""

    def __init__(self, text: str = "", on_tap=None, width=None, height=None,
                 font_size=None, colour=None, border=None, **kwargs):
        self.on_tap = on_tap
        if width is None:
            kwargs.setdefault("size_hint", (1, None))
        else:
            kwargs.setdefault("size_hint", (None, None))
            kwargs.setdefault("width", dp(width))
        kwargs.setdefault("height", dp(height or 44))
        kwargs.setdefault("padding", [dp(2), dp(2)])
        kwargs.setdefault("spacing", 0)
        self._rest_colour = colour or theme.BG_SOFT
        self._rest_border = border or theme.LINE
        kwargs.setdefault("colour", self._rest_colour)
        kwargs.setdefault("border", self._rest_border)
        super().__init__(**kwargs)
        self._label = Label(text=str(text), size=font_size or theme.FONT_BODY,
                            colour=theme.TEXT, halign="center", shorten=True)
        self.add_widget(self._label)

    def set_text(self, text: str) -> None:
        self._label.text = str(text)

    def set_state(self, colour=None, border=None, text_colour=None,
                  opacity=None) -> None:
        if colour is not None:
            self._rest_colour = colour
        if border is not None:
            self._rest_border = border
        if text_colour is not None:
            self._label.color = text_colour
        if opacity is not None:
            self.opacity = opacity
        self.rest_look()

    def press_look(self):
        self.set_colour(theme.PANEL_3)

    def rest_look(self):
        self.set_colour(self._rest_colour)
        self.set_border(self._rest_border)

    def tap_action(self):
        if self.on_tap:
            self.on_tap(self)


class TriviaResultSheet(Widget):
    """The result card: what was paid and the way back into a quiz."""

    def __init__(self, on_again, on_menu, **kwargs):
        super().__init__(**kwargs)
        self._on_again = on_again
        self._on_menu = on_menu
        with self.canvas.before:
            self._dim = Color(0, 0, 0, 0.88)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

        self._panel = Panel(padding=[dp(16), dp(14)], spacing=dp(8))
        self.add_widget(self._panel)

        head = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(8))
        head.add_widget(Chip(text="RESULT", colour=theme.GOLD))
        head.add_widget(Label(text="", size=theme.FONT_MICRO))
        self._panel.add_widget(head)

        self._title = Title(text="", size=theme.FONT_TITLE,
                            size_hint_y=None, height=dp(34), shorten=True)
        self._panel.add_widget(self._title)

        self._lines_box = BoxLayout(orientation="vertical", size_hint_y=None,
                                    spacing=dp(4))
        self._lines_box.bind(minimum_height=self._lines_box.setter("height"))
        self._panel.add_widget(self._lines_box)

        self._panel.add_widget(PrimaryButton(
            text="PLAY AGAIN", on_tap=lambda _b: self._on_again()))
        self._panel.add_widget(PrimaryButton(
            text="TRIVIA MENU", accent=False,
            on_tap=lambda _b: self._on_menu()))

    def _sync(self, *_):
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        lines = getattr(self, "_line_count", 2)
        height = min(self.height * 0.70, dp(220 + 24 * lines))
        self._panel.pos = (self.x, self.y)
        self._panel.size = (self.width, height)

    def show(self, title: str, lines) -> "TriviaResultSheet":
        self._title.text = str(title or "Result")
        self._lines_box.clear_widgets()
        lines = list(lines or [])
        self._line_count = len(lines)
        for line in lines:
            low = str(line).lower()
            colour = (theme.GOLD
                      if ("reward" in low or "earned" in low or "unlocked" in low)
                      else theme.TEXT)
            self._lines_box.add_widget(Label(
                text=str(line), size=theme.FONT_SMALL, colour=colour,
                size_hint_y=None, height=dp(20), shorten=True))
        self._sync()
        return self

    def on_touch_down(self, touch):
        super().on_touch_down(touch)
        return True


class TriviaPuzzleScreen(BaseScreen):
    heading = "Trivia"
    back_target = "trivia_hub"

    def __init__(self, nav=None, **kwargs):
        self._request = {}
        self._game = None
        self._gid = 0
        self._category = ""
        self._pool_size = 0
        self._difficulty = "easy"
        self._timer_event = None
        self._timer_mode = "none"
        self._timer_duration = 0
        self._timer_remaining = 0
        self._finished = False
        self._sheet = None
        self._ui = {}
        self._counts = {}
        self._earned = 0
        self._feedback_text = ""
        self._feedback_colour = theme.GREEN
        super().__init__(nav=nav, **kwargs)

        # The footer holds SUBMIT while a typing or mana quiz is open.
        footer = Panel(size_hint_y=None, height=0,
                       padding=[dp(10), dp(8)])
        self._submit_button = PrimaryButton(
            text="SUBMIT ANSWER", on_tap=lambda _b: self._submit())
        footer.add_widget(self._submit_button)
        self._footer_panel = footer
        self.footer.add_widget(footer)
        self._paint_footer(False)

    def build(self) -> None:
        # The body is built per game in _begin().
        pass

    # ── lifecycle ──────────────────────────────────────────────────────────
    def prepare(self, game_type=0, category="", pool_size=0,
                difficulty="easy", **_):
        self._request = {
            "game_type": int(game_type or 0),
            "category": str(category or ""),
            "pool_size": int(pool_size or 0),
            "difficulty": str(difficulty or "easy"),
        }

    def on_enter(self, *args):
        super().on_enter(*args)
        if self._request:
            self._begin(self._request)

    def on_leave(self, *args):
        self._stop_timer()
        self._unfocus_input()
        if self._sheet is not None and self._sheet.parent is self:
            self.hide_sheet(self._sheet)
        super().on_leave(*args)

    def _begin(self, request: dict) -> None:
        self._stop_timer()
        if self._sheet is not None and self._sheet.parent is self:
            self.hide_sheet(self._sheet)
        self._request = dict(request or {})
        self._gid = int(self._request.get("game_type") or 0)
        self._category = str(self._request.get("category") or "").upper()
        self._pool_size = int(self._request.get("pool_size") or 0)
        self._difficulty = str(self._request.get("difficulty") or "easy").lower()
        self._finished = False
        self._earned = 0
        self._feedback_text = ""
        self._feedback_colour = theme.GREEN
        self._ui = {}
        self._game = None
        self._counts = {}
        self._timer_mode = "none"
        self._timer_duration = 0
        self._timer_remaining = 0
        self._title.text = trivia_data.game_title(
            self._gid, self._category, self._difficulty)
        self.body.clear_widgets()
        try:
            self._game = trivia_data.start_game(
                self._gid, self._category, self._pool_size, self._difficulty)
        except Exception as exc:
            print(f"[trivia] could not start game {self._gid}: {exc}")
            self.section("TRIVIA")
            note = Panel(size_hint_y=None, height=dp(72),
                         padding=[dp(12), dp(10)], spacing=dp(2))
            note.add_widget(Label(text="This quiz is not available right now.",
                                  size=theme.FONT_BODY, colour=theme.TEXT,
                                  size_hint_y=None, height=dp(22), shorten=True))
            note.add_widget(Label(text=str(exc), size=theme.FONT_MICRO,
                                  colour=theme.MUTED, size_hint_y=None,
                                  height=dp(18), shorten=True))
            self.body.add_widget(note)
            self._paint_footer(False)
            return

        self._build_ui()
        self._paint_footer(self._gid in SUBMIT_GAMES,
                           "SUBMIT COST" if self._gid == 8 else "SUBMIT ANSWER")
        mode, seconds = trivia_data.timer_spec(
            self._gid, self._category, self._pool_size)
        self._timer_mode = mode
        if mode != "none":
            self._start_timer(seconds)
        if self._gid == 7:
            self._set_art_image(self._game.current_flat_path)
        self._refresh()

    # ── build ──────────────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        gid = self._gid
        self.section("QUIZ")

        head = Panel(size_hint_y=None, height=dp(64),
                     padding=[dp(12), dp(8)], spacing=dp(4),
                     colour=theme.PANEL_2, border=theme.LINE)
        row = BoxLayout(orientation="horizontal", size_hint_y=None,
                        height=dp(26), spacing=dp(8))
        self._prompt_title = Title(text="", size=theme.FONT_HEADING,
                                   shorten=True)
        row.add_widget(self._prompt_title)
        self._timer_label = Label(text="", size=theme.FONT_SMALL,
                                  colour=theme.GOLD, halign="right",
                                  size_hint_x=None, width=dp(58),
                                  shorten=True)
        row.add_widget(self._timer_label)
        head.add_widget(row)
        self._status_label = Label(text="", size=theme.FONT_SMALL,
                                   colour=theme.MUTED, size_hint_y=None,
                                   height=dp(18), shorten=True)
        head.add_widget(self._status_label)
        self.body.add_widget(head)

        self._feedback = Label(text="", size=theme.FONT_SMALL,
                               colour=theme.GREEN, size_hint_y=None,
                               height=dp(20), halign="center", shorten=True)
        self.body.add_widget(self._feedback)

        prompt = Panel(size_hint_y=None, padding=[dp(12), dp(10)],
                       spacing=dp(4), colour=theme.BG_SOFT,
                       border=theme.rgba(theme.GOLD_DIM, 0.4))
        prompt.bind(minimum_height=prompt.setter("height"))
        if gid == 4:
            self._chain_prev = Label(text="", size=theme.FONT_SMALL,
                                     colour=theme.MUTED, halign="center",
                                     size_hint_y=None, height=dp(20),
                                     shorten=True)
            prompt.add_widget(self._chain_prev)
            self._chain_letter = Title(text="", size=theme.FONT_TITLE + 12,
                                       colour=theme.GOLD, halign="center",
                                       size_hint_y=None, height=dp(46))
            prompt.add_widget(self._chain_letter)
            self._hint_label = Label(
                text="The next card starts with this letter",
                size=theme.FONT_MICRO, colour=theme.MUTED, halign="center",
                size_hint_y=None, height=dp(16), shorten=True)
            prompt.add_widget(self._hint_label)
        elif gid == 6:
            self._display_label = Label(
                text="", font_name=theme.FONT_SERIF_BOLD,
                size=theme.FONT_TITLE, colour=theme.GOLD, halign="center",
                valign="middle", wrap=True, size_hint_y=None, height=dp(58))
            prompt.add_widget(self._display_label)
            self._hint_label = Label(
                text="", size=theme.FONT_MICRO, colour=theme.MUTED,
                halign="center", size_hint_y=None, height=dp(16),
                shorten=True)
            prompt.add_widget(self._hint_label)
        elif gid == 7:
            self._art_image = Image(fit_mode="contain", size_hint_y=None,
                                    height=dp(236))
            prompt.add_widget(self._art_image)
            self._hint_label = Label(
                text="A crop of the card art. Name the card.",
                size=theme.FONT_MICRO, colour=theme.MUTED, halign="center",
                size_hint_y=None, height=dp(16), shorten=True)
            prompt.add_widget(self._hint_label)
        else:
            self._hint_label = _wrap_label(
                "", colour=theme.TEXT, size=theme.FONT_BODY,
                font_name=theme.FONT_SERIF)
            prompt.add_widget(self._hint_label)
        self.body.add_widget(prompt)

        if gid in (1, 3, 4, 5, 7):
            holder = Panel(size_hint_y=None, height=dp(50),
                           padding=[dp(10), dp(6)], colour=theme.BG_SOFT,
                           border=theme.LINE)
            hint = "Type the card name"
            if gid == 7:
                hint = "Name the card in the crop"
            inp = TextInput(
                text="", multiline=False, write_tab=False, hint_text=hint,
                background_normal="", background_active="",
                background_color=(0, 0, 0, 0), foreground_color=theme.TEXT,
                hint_text_color=theme.DIM, cursor_color=theme.GOLD,
                font_size=dp(theme.FONT_BODY), padding=[dp(6), dp(10)],
                unfocus_on_touch=False)
            inp.bind(on_text_validate=lambda _inst: self._submit())
            holder.add_widget(inp)
            self.body.add_widget(holder)
            self._ui["input"] = inp

        if gid == 1:
            total = int(getattr(self._game, "total", 0))
            self._check_section = Section(text=f"CARD LIST  \u00b7  0 / {total}")
            self.body.add_widget(self._check_section)
            panel = Panel(size_hint_y=None, padding=[dp(10), dp(8)],
                          colour=theme.BG_SOFT, border=theme.LINE)
            panel.bind(minimum_height=panel.setter("height"))
            grid = GridLayout(cols=2, spacing=dp(4), size_hint_y=None)
            grid.bind(minimum_height=grid.setter("height"))
            labels = []
            for _ in range(total):
                lbl = Label(text="\u2014", size=theme.FONT_SMALL,
                            colour=theme.DIM, size_hint_y=None, height=dp(22),
                            halign="left", shorten=True)
                grid.add_widget(lbl)
                labels.append(lbl)
            panel.add_widget(grid)
            self.body.add_widget(panel)
            self._ui["recall_labels"] = labels

        elif gid == 2:
            buttons = []
            for index in range(5):
                btn = TapButton(
                    text="", on_tap=lambda _b, i=index: self._pick_choice(i),
                    height=48, font_size=theme.FONT_BODY,
                    colour=theme.BG_SOFT, border=theme.LINE)
                self.body.add_widget(btn)
                buttons.append(btn)
            self._ui["choices"] = buttons

        elif gid == 4:
            chain = list(getattr(self._game, "chain", []) or [])
            self._check_section = Section(text=f"CHAIN  \u00b7  1 / {len(chain)}")
            self.body.add_widget(self._check_section)
            panel = Panel(size_hint_y=None, padding=[dp(10), dp(8)],
                          spacing=dp(2), colour=theme.BG_SOFT,
                          border=theme.LINE)
            panel.bind(minimum_height=panel.setter("height"))
            labels = []
            for _ in chain:
                lbl = Label(text="\u00b7  \u2014 \u2014 \u2014",
                            size=theme.FONT_SMALL, colour=theme.DIM,
                            size_hint_y=None, height=dp(22),
                            halign="left", shorten=True)
                panel.add_widget(lbl)
                labels.append(lbl)
            self.body.add_widget(panel)
            self._ui["chain_labels"] = labels

        elif gid == 6:
            letters = {}
            for row_letters, pad in LETTER_ROWS:
                row = BoxLayout(orientation="horizontal", size_hint_y=None,
                                height=dp(42), spacing=dp(4))
                if pad:
                    row.add_widget(Widget(size_hint_x=pad))
                for ch in row_letters:
                    btn = TapButton(
                        text=ch,
                        on_tap=lambda _b, ch=ch: self._guess_letter(ch),
                        height=42, font_size=theme.FONT_BODY,
                        colour=theme.PANEL_2, border=theme.LINE)
                    letters[ch] = btn
                    row.add_widget(btn)
                if pad:
                    row.add_widget(Widget(size_hint_x=pad))
                self.body.add_widget(row)
            self._ui["letters"] = letters

        elif gid == 8:
            self._counts = {name: 0 for name in MANA_ORDER}
            palette = Panel(size_hint_y=None, padding=[dp(10), dp(8)],
                            spacing=dp(4), colour=theme.BG_SOFT,
                            border=theme.LINE)
            palette.bind(minimum_height=palette.setter("height"))
            total_row = BoxLayout(orientation="horizontal", size_hint_y=None,
                                  height=dp(26), spacing=dp(8))
            total_row.add_widget(Label(text="TOTAL COST", size=theme.FONT_MICRO,
                                       colour=theme.GOLD, shorten=True))
            self._mana_total = Label(text="0", size=theme.FONT_HEADING,
                                     colour=theme.GOLD, halign="right",
                                     size_hint_x=None, width=dp(60))
            total_row.add_widget(self._mana_total)
            palette.add_widget(total_row)
            count_labels = {}
            for name in MANA_ORDER:
                row = BoxLayout(orientation="horizontal", size_hint_y=None,
                                height=dp(42), spacing=dp(6))
                icon_path = _mana_icon(name)
                if icon_path:
                    row.add_widget(Image(source=icon_path,
                                         size_hint=(None, None),
                                         size=(dp(24), dp(24))))
                row.add_widget(Label(text=name.title(), size=theme.FONT_SMALL,
                                     colour=theme.MUTED, size_hint_x=None,
                                     width=dp(74), shorten=True))
                row.add_widget(Widget())
                minus = TapButton(
                    text="\u2212",
                    on_tap=lambda _b, n=name: self._step_mana(n, -1),
                    width=34, height=34, font_size=theme.FONT_BODY,
                    colour=theme.PANEL_2, border=theme.LINE)
                row.add_widget(minus)
                cnt = Label(text="0", size=theme.FONT_BODY, colour=theme.TEXT,
                            halign="center", size_hint_x=None, width=dp(26))
                count_labels[name] = cnt
                row.add_widget(cnt)
                plus = TapButton(
                    text="+",
                    on_tap=lambda _b, n=name: self._step_mana(n, 1),
                    width=34, height=34, font_size=theme.FONT_BODY,
                    colour=theme.PANEL_2, border=theme.LINE)
                row.add_widget(plus)
                palette.add_widget(row)
            self.body.add_widget(palette)
            self._ui["mana_counts"] = count_labels
        self._paint_footer(self._gid in SUBMIT_GAMES,
                           "SUBMIT COST" if self._gid == 8 else "SUBMIT ANSWER")

    def _paint_footer(self, visible: bool, text: str = "SUBMIT ANSWER") -> None:
        panel = getattr(self, "_footer_panel", None)
        if panel is None:
            return
        if visible:
            self._submit_button.set_text(text)
            panel.height = dp(76)
            panel.opacity = 1
            self.footer.height = dp(76)
        else:
            panel.height = 0
            panel.opacity = 0
            self.footer.height = 0

    # ── refresh ────────────────────────────────────────────────────────────
    def _refresh(self) -> None:
        game = self._game
        if game is None:
            return
        gid = self._gid
        self._feedback.text = self._feedback_text
        self._feedback.color = self._feedback_colour

        if gid == 1:
            guessed, total = game.get_progress()
            label = trivia_data.CATEGORY_LABELS.get(self._category, "card")
            self._prompt_title.text = f"Name every {label} card"
            self._status_label.text = f"{guessed} of {total} guessed"
            self._hint_label.text = game.get_hint_text()
            names = game.get_guessed_names()
            for index, lbl in enumerate(self._ui.get("recall_labels", [])):
                if index < len(names):
                    lbl.text = f"\u00b7 {names[index]}"
                    lbl.color = theme.GREEN
                else:
                    lbl.text = "\u2014"
                    lbl.color = theme.DIM
            self._check_section.set_text(
                f"CARD LIST  \u00b7  {guessed} / {total}")
        elif gid == 2:
            done, total = game.get_progress()
            self._prompt_title.text = "Match the flavor text"
            self._status_label.text = f"{done} of {total} solved"
            self._hint_label.text = game.get_hint_text()
            choices = game.get_current_choices() or []
            for index, btn in enumerate(self._ui.get("choices", [])):
                if index < len(choices):
                    btn.set_text(str(choices[index].get("name") or "?"))
                    btn.set_state(opacity=1)
                else:
                    btn.set_text("\u2014")
                    btn.set_state(opacity=0.4)
        elif gid == 3:
            done, total = game.get_progress()
            self._prompt_title.text = "Name the card from its flavor"
            self._status_label.text = f"{done} of {total} solved"
            self._hint_label.text = game.get_hint_text()
        elif gid == 4:
            guessed, total = game.get_progress()
            self._prompt_title.text = "Continue the chain"
            self._status_label.text = f"{guessed} of {total} links"
            previous = getattr(game, "previous_card", None)
            self._chain_prev.text = (
                f"Previous card: {previous['name']}" if previous
                else "Start the chain")
            self._chain_letter.text = str(getattr(game, "last_letter", "") or "").upper()
            card = getattr(game, "current_card", None) or {}
            name = str(card.get("name") or "")
            if name:
                count = len(name)
                self._hint_label.text = (
                    "The next card starts with this letter"
                    f"  \u00b7  {count} character{'s' if count != 1 else ''}")
            else:
                self._hint_label.text = "The next card starts with this letter"
            status = (game.get_full_chain_status()
                      if hasattr(game, "get_full_chain_status") else [])
            for index, lbl in enumerate(self._ui.get("chain_labels", [])):
                if index < len(status):
                    card, done = status[index]
                    if done:
                        lbl.text = f"\u00b7 {card['name']}"
                        lbl.color = theme.GREEN
                    else:
                        lbl.text = "\u00b7  \u2014 \u2014 \u2014"
                        lbl.color = theme.DIM
            self._check_section.set_text(f"CHAIN  \u00b7  {guessed} / {total}")
        elif gid == 5:
            done, total = game.get_progress()
            self._prompt_title.text = "Name the card from its effect"
            self._status_label.text = f"{done} of {total} solved"
            self._hint_label.text = game.get_hint_text()
        elif gid == 6:
            remaining = game.MAX_WRONG - game.wrong_guesses
            self._prompt_title.text = "Guess the card name"
            self._status_label.text = (f"{remaining} guesses left  \u00b7  "
                                       f"{game.total_correct} solved")
            self._display_label.text = game.get_display_name()
            card = game.current_card or {}
            ctype = str(card.get("card_type") or "CARD").title()
            words = len(str(card.get("name") or "").split())
            self._hint_label.text = (
                f"{ctype}  \u00b7  {words} word{'s' if words != 1 else ''}"
                f"  \u00b7  vowels cost 2")
            guessed = game.guessed_letters
            for ch, btn in self._ui.get("letters", {}).items():
                low = ch.lower()
                if low in guessed:
                    btn.set_state(colour=theme.BG, border=theme.LINE,
                                  text_colour=theme.DIM, opacity=0.45)
                elif low in game.VOWELS and remaining < 2:
                    btn.set_state(colour=theme.BG, border=theme.LINE,
                                  text_colour=theme.DIM, opacity=0.35)
                else:
                    btn.set_state(colour=theme.PANEL_2, border=theme.LINE,
                                  text_colour=theme.TEXT, opacity=1)
        elif gid == 7:
            done, total = game.get_progress()
            self._prompt_title.text = "Name the cropped card"
            self._status_label.text = f"{done} of {total} cards"
        elif gid == 8:
            done, total = game.get_progress()
            self._prompt_title.text = "Build the mana cost"
            self._status_label.text = (
                f"{done} of {total} solved  \u00b7  {self._difficulty.title()}")
            self._hint_label.text = game.get_hint_text()
            self._paint_mana_counts()
        self._paint_timer()

    # ── timer ──────────────────────────────────────────────────────────────
    def _start_timer(self, seconds: int) -> None:
        self._stop_timer()
        self._timer_duration = max(1, int(seconds))
        self._timer_remaining = self._timer_duration
        self._paint_timer()
        self._timer_event = Clock.schedule_interval(self._tick_timer, 1.0)

    def _stop_timer(self) -> None:
        if self._timer_event is not None:
            self._timer_event.cancel()
            self._timer_event = None

    def _tick_timer(self, _dt):
        if self._finished or self._game is None:
            self._stop_timer()
            return False
        self._timer_remaining -= 1
        if self._timer_remaining <= 0:
            self._timer_remaining = 0
            self._paint_timer()
            self._stop_timer()
            self._on_timeout()
            return False
        self._paint_timer()
        return True

    def _paint_timer(self) -> None:
        label = getattr(self, "_timer_label", None)
        if label is None:
            return
        if self._timer_mode == "none" or self._finished:
            label.text = ""
            return
        seconds = max(0, int(self._timer_remaining))
        if self._timer_duration >= 60 and seconds >= 60:
            minutes, secs = divmod(seconds, 60)
            label.text = f"{minutes}:{secs:02d}"
        else:
            label.text = f"{seconds}s"
        label.color = theme.DANGER if seconds <= 10 else theme.GOLD

    def _on_timeout(self) -> None:
        gid = self._gid
        if gid in (1, 4):
            self._show_result(trivia_data.partial_time_up(gid, self._game))
        elif gid in (2, 3, 5):
            self._show_result(trivia_data.no_reward_time_up())
        elif gid in (7, 8):
            self._finish_round(remaining=0.0)

    # ── answers ────────────────────────────────────────────────────────────
    def _submit(self) -> None:
        if self._finished or self._game is None:
            return
        if self._gid == 8:
            self._submit_mana()
            return
        if self._gid not in (1, 3, 4, 5, 7):
            return
        widget = self._ui.get("input")
        if widget is None:
            return
        text = widget.text.strip()
        if not text:
            self._refocus_input()
            return
        self._clear_feedback()
        if self._gid == 7:
            self._submit_art(text)
            return
        game = self._game
        ok, msg = game.check_guess(text)
        gid = self._gid
        if gid == 1:
            widget.text = ""
            self._set_feedback(msg, ok)
            self._refresh()
            if game.is_complete():
                self._finish_round()
            else:
                self._refocus_input()
            return
        if gid in (3, 5):
            if ok:
                widget.text = ""
                game.advance()
                if game.is_complete():
                    self._finish_round()
                    return
                if self._timer_mode == "per_card":
                    self._start_timer(self._timer_duration)
            self._set_feedback(msg, ok)
        elif gid == 4:
            if ok:
                widget.text = ""
                advanced = game.advance()
                if game.is_complete():
                    self._finish_round()
                    return
                if advanced and self._timer_mode == "global":
                    self._start_timer(self._timer_duration)
            self._set_feedback(msg, ok)
        self._refresh()
        self._refocus_input()

    def _submit_art(self, text: str) -> None:
        game = self._game
        widget = self._ui.get("input")
        ok, msg = game.submit_guess(text)
        if widget is not None:
            widget.text = ""
        self._set_feedback(msg, ok)
        if ok and game.is_complete():
            self._finish_round()
            return
        self._load_art_card()
        self._refresh()
        self._refocus_input()

    def _pick_choice(self, index: int) -> None:
        game = self._game
        if self._finished or game is None or self._gid != 2:
            return
        choices = game.get_current_choices() or []
        if index < 0 or index >= len(choices):
            return
        self._clear_feedback()
        card_number = choices[index].get("card_number", 0)
        ok, msg = game.check_guess(str(card_number))
        if ok:
            self._set_feedback(msg, True)
            game.advance()
            if game.is_complete():
                self._finish_round()
                return
            if self._timer_mode == "per_card":
                self._start_timer(self._timer_duration)
        else:
            self._set_feedback(msg, False)
            if self._timer_mode == "per_card":
                self._timer_remaining = max(0, self._timer_remaining - 3)
                self._paint_timer()
                if self._timer_remaining <= 0:
                    game.advance()
                    self._on_timeout()
                    return
            game.advance()
        self._refresh()

    def _guess_letter(self, letter: str) -> None:
        game = self._game
        if self._finished or game is None or self._gid != 6:
            return
        self._clear_feedback()
        ok, msg, extra = game.check_guess(letter.lower())
        if extra.get("already_guessed") or extra.get("vowel_blocked"):
            self._set_feedback(msg, False)
            self._refresh()
            return
        if ok and extra.get("complete"):
            reward = int(game.get_reward())
            trivia_data.add_gold(reward)
            self._earned += reward
            self.set_currency(data.currency())
            self._set_feedback(f"{msg}  +{reward} gold", True)
            game.advance()
            self._refresh()
            return
        self._set_feedback(msg, bool(ok))
        if extra.get("game_over"):
            self._refresh()
            self._show_hangman_over()
            return
        self._refresh()

    def _step_mana(self, name: str, delta: int) -> None:
        if self._finished:
            return
        self._counts[name] = max(0, self._counts.get(name, 0) + int(delta))
        self._paint_mana_counts()

    def _paint_mana_counts(self) -> None:
        if not hasattr(self, "_mana_total"):
            return
        self._mana_total.text = str(sum(self._counts.values()))
        for name, lbl in self._ui.get("mana_counts", {}).items():
            lbl.text = str(self._counts.get(name, 0))

    def _submit_mana(self) -> None:
        game = self._game
        if self._finished or game is None or self._gid != 8:
            return
        self._clear_feedback()
        submitted = {name: int(self._counts.get(name, 0)) for name in MANA_ORDER}
        ok, msg = game.check_guess(submitted)
        self._set_feedback(msg, ok)
        for name in self._counts:
            self._counts[name] = 0
        game.advance()
        if game.is_complete():
            self._finish_round()
            return
        self._refresh()

    def _load_art_card(self) -> None:
        if self._game is None or self._gid != 7:
            return
        _number, path = self._game.advance_to_next()
        if path:
            self._set_art_image(path)

    def _set_art_image(self, path: str) -> None:
        if not path:
            return
        try:
            core = CoreImage(path, nocache=True)
            texture = core.texture
            width, height = texture.size
            if width >= 100 and height >= 100:
                # A third to half of the art: large enough to stay sharp at
                # phone size, but still only part of the picture to name.
                fraction = random.uniform(0.34, 0.50)
                crop_w = max(40, int(width * fraction))
                crop_h = max(40, int(height * fraction))
                x = random.randint(0, max(0, width - crop_w))
                y = random.randint(0, max(0, height - crop_h))
                crop = texture.get_region(x, y, crop_w, crop_h)
                # Smooth scaling so the crop does not look blocky when the
                # Image widget sizes it to the phone width.
                crop.mag_filter = "linear"
                crop.min_filter = "linear"
                self._ui["art_source_texture"] = texture
            else:
                crop = texture
            self._art_image.texture = crop
        except Exception as exc:
            print(f"[trivia] art crop failed: {exc}")

    # ── results ────────────────────────────────────────────────────────────
    def _finish_round(self, remaining=None) -> None:
        if remaining is None:
            remaining = float(self._timer_remaining)
        result = trivia_data.finish_game(
            self._gid, self._game, self._category, remaining)
        self._show_result(result)

    def _show_hangman_over(self) -> None:
        game = self._game
        card_name = game.current_card["name"] if game.current_card else ""
        lines = []
        if card_name:
            lines.append(f"The card was: {card_name}")
        lines.append(f"Cards solved: {game.total_correct}")
        lines.append(f"Earned: {self._earned} gold")
        self._show_result({"title": "Game Over", "lines": lines})

    def _show_result(self, result: dict) -> None:
        self._stop_timer()
        self._finished = True
        self._unfocus_input()
        # Start the gold count-up and its spark before the sheet goes up.
        self.set_currency(data.currency())
        if self._sheet is None:
            self._sheet = TriviaResultSheet(on_again=self._again,
                                            on_menu=self._back_to_hub)
        self._sheet.show(str(result.get("title") or "Result"),
                         result.get("lines") or [])
        self.show_sheet(self._sheet)

    def _again(self) -> None:
        if self._sheet is not None:
            self.hide_sheet(self._sheet)
        self._begin(self._request)

    def _back_to_hub(self) -> None:
        if self._sheet is not None:
            self.hide_sheet(self._sheet)
        self.nav("trivia_hub")

    # ── feedback and focus ────────────────────────────────────────────────
    def _set_feedback(self, text: str, ok: bool) -> None:
        self._feedback_text = str(text or "")
        if "already" in self._feedback_text.lower():
            self._feedback_colour = theme.GOLD
        else:
            self._feedback_colour = theme.GREEN if ok else theme.DANGER

    def _clear_feedback(self) -> None:
        self._feedback_text = ""
        self._feedback_colour = theme.GREEN

    def _unfocus_input(self) -> None:
        widget = self._ui.get("input")
        if widget is not None:
            try:
                widget.focus = False
            except Exception:
                pass

    def _refocus_input(self) -> None:
        widget = self._ui.get("input")
        if widget is None or self._finished:
            return
        Clock.schedule_once(lambda _dt: setattr(widget, "focus", True), 0.05)
