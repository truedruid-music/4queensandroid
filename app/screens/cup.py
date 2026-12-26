"""Court Cup: an eight-slot bracket. You play one match; the AI plays the rest.

Three faces: the entry (pick a deck, pay the fee), the run (the bracket, your
next match), and the result (the prize, then a new Cup). The matches you are not
in are played when this screen opens, so the wait lands here, not mid-match.
"""

from __future__ import annotations

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout

from app import cup, data, theme
from app.kit import Label, ListRow, Panel, PrimaryButton
from app.screens.base import BaseScreen


def _title(match: dict) -> str:
    """Two short names on one line: "You vs Dawn", "Kael vs Theora"."""
    return f"{cup.short_name(match['a'])} vs {cup.short_name(match['b'])}"


class CupScreen(BaseScreen):
    heading = cup.CUP_NAME
    back_target = "play_modes"

    def build(self) -> None:
        self._deck = None
        self._state = None
        self._rows = []
        self._resolving = False
        self._resolve_job = None

        footer = Panel(size_hint_y=None, height=dp(112), padding=[dp(10), dp(8)],
                       spacing=dp(6))
        self._note = Label(text="", size=theme.FONT_SMALL, colour=theme.MUTED,
                           size_hint_y=None, height=dp(20), shorten=True)
        footer.add_widget(self._note)
        line = BoxLayout(spacing=dp(8))
        self._button = PrimaryButton(text="ENTER THE CUP",
                                     on_tap=lambda _b: self._act())
        line.add_widget(self._button)
        self._leave = PrimaryButton(text="LEAVE", accent=False,
                                    on_tap=lambda _b: self._leave_run())
        self._leave.size_hint_x = None
        self._leave.width = dp(96)
        line.add_widget(self._leave)
        footer.add_widget(line)
        self.footer.add_widget(footer)
        self.footer.height = dp(112)

        self.refresh()

    def on_enter(self, *args):
        # A match just played may have moved the run on.
        super().on_enter(*args)
        self.refresh()
        self._resolve_soon()

    def on_leave(self, *args):
        if self._resolve_job is not None:
            Clock.unschedule(self._resolve_job)
            self._resolve_job = None
        super().on_leave(*args)

    # ── the three faces ────────────────────────────────────────────────────
    def refresh(self) -> None:
        self._state = cup.load()
        self._rows = []
        self.body.clear_widgets()
        state = self._state or {}
        if state.get("finished"):
            self._show_result(state)
        elif state.get("active"):
            self._show_run(state)
        else:
            self._show_entry()

    def _show_entry(self) -> None:
        self.section(f"ENTRY  {cup.ENTRY_FEE} GOLD")
        brief = Panel(size_hint_y=None, height=dp(96))
        brief.add_widget(Label(text="Eight rivals, three rounds, one Cup.",
                               size=theme.FONT_BODY, size_hint_y=None,
                               height=dp(22)))
        brief.add_widget(Label(text=cup.entry_prize(None),
                               size=theme.FONT_SMALL, colour=theme.GOLD,
                               size_hint_y=None, height=dp(18)))
        brief.add_widget(Label(text="The other matches are played by the AI.",
                               size=theme.FONT_SMALL, colour=theme.MUTED,
                               size_hint_y=None, height=dp(18)))
        self.body.add_widget(brief)

        self.section("YOUR DECK")
        decks = [deck for deck in data.decks() if not deck["multiplayer"]]
        if self._deck is None and decks:
            self._deck = decks[0]
        for deck in decks:
            row = ListRow(
                title=deck["name"],
                subtitle=str(deck.get("power") or "").replace("_", " ").title()
                or "No deck power",
                chips=[f"{deck['cards']} cards"],
                on_tap=lambda _row, deck=deck: self._pick_deck(deck),
            )
            row.set_selected(bool(self._deck) and deck["id"] == self._deck["id"])
            self._rows.append((row, deck))
            self.body.add_widget(row)

        gold = data.currency()
        self._note.text = f"Entry {cup.ENTRY_FEE} gold  ·  you have {gold}"
        self._button.children[0].text = "ENTER THE CUP"
        self._button.set_accent(gold >= cup.ENTRY_FEE)
        self._leave.opacity = 0
        self._leave.disabled = True

    def _show_run(self, state: dict) -> None:
        live = cup.pending(state)
        round_no = int(state.get("round", 1))
        title = cup.ROUND_NAMES[min(round_no, len(cup.ROUND_NAMES)) - 1]
        self.section(f"{title.upper()}  ·  ROUND {round_no} OF {len(cup.ROUND_NAMES)}")

        rival = cup.current_rival(state) or {}
        panel = Panel(size_hint_y=None, height=dp(96))
        panel.add_widget(Label(text=(f"You face {rival.get('name', 'a rival')}"
                                     if rival else "The bracket is resolving."),
                               size=theme.FONT_HEADING, size_hint_y=None,
                               height=dp(24), shorten=True))
        panel.add_widget(Label(text=(f"Deck {rival.get('deck', '?')}"
                                     f"  ·  {str(rival.get('difficulty') or 'AI').title()}"
                                     if rival else "Give it a moment."),
                               size=theme.FONT_SMALL, colour=theme.MUTED,
                               size_hint_y=None, height=dp(18)))
        panel.add_widget(Label(text=("Win to stay in the Cup." if rival
                                     else f"{live} matches left to play out."),
                               size=theme.FONT_MICRO, colour=theme.GOLD,
                               size_hint_y=None, height=dp(16)))
        self.body.add_widget(panel)

        for round_row in cup.bracket(state):
            self.section(round_row["name"].upper())
            for match in round_row["matches"]:
                if match["winner"]:
                    state_text = f"{cup.short_name(match['winner'])} won"
                elif match["live"]:
                    state_text = "Next"
                else:
                    state_text = "To play"
                row = ListRow(
                    title=_title(match),
                    subtitle="Your match" if match["mine"] else "AI match",
                    chips=[state_text],
                    colour=theme.PANEL_2 if match["live"] else theme.BG_SOFT,
                    border=theme.GOLD_DIM if match["live"] else theme.LINE,
                )
                self.body.add_widget(row)

        self._note.text = (f"Resolving {live} matches…" if live
                           else f"Round {round_no}  ·  {rival.get('name', 'a rival')}")
        self._button.children[0].text = ("RESOLVING…" if live else "PLAY THIS ROUND")
        self._button.set_accent(not live)
        self._leave.opacity = 1
        self._leave.disabled = False

    def _show_result(self, state: dict) -> None:
        won = bool(state.get("won"))
        self.section("RESULT")
        panel = Panel(size_hint_y=None, height=dp(104))
        panel.add_widget(Label(text="The Cup is yours." if won else "The run ends here.",
                               size=theme.FONT_HEADING, colour=theme.GOLD,
                               size_hint_y=None, height=dp(26)))
        prize_line = f"Prize: {state.get('prize', 0)} gold"
        prize_line += ", a pack and a Golden Key." if won else "."
        panel.add_widget(Label(text=prize_line,
                               size=theme.FONT_SMALL,
                               size_hint_y=None, height=dp(18)))
        played = len(state.get("results") or [])
        panel.add_widget(Label(text=f"You played {played} of {len(cup.ROUND_NAMES)} rounds"
                                    + (" and won them all." if won else "."),
                               size=theme.FONT_MICRO, colour=theme.MUTED,
                               size_hint_y=None, height=dp(16)))
        self.body.add_widget(panel)

        for round_row in cup.bracket(state):
            self.section(round_row["name"].upper())
            for match in round_row["matches"]:
                self.body.add_widget(ListRow(
                    title=_title(match),
                    subtitle="Your match" if match["mine"] else "AI match",
                    chips=([f"{cup.short_name(match['winner'])} won"]
                           if match["winner"] else ["No result"]),
                ))

        self._note.text = "A new Cup is a new entry fee."
        self._button.children[0].text = "NEW CUP"
        self._button.set_accent(True)
        self._leave.opacity = 0
        self._leave.disabled = True

    # ── the AI matches ─────────────────────────────────────────────────────
    def _resolve_soon(self) -> None:
        state = self._state or {}
        if not state.get("active") or not cup.pending(state):
            return
        if self._resolve_job is not None:
            return
        # Let the screen paint the "resolving" line before the wait starts.
        self._resolve_job = Clock.schedule_once(self._resolve, 0.2)

    def _resolve(self, _dt=None):
        self._resolve_job = None
        self._resolving = True
        result = cup.resolve_round(self._state)
        if result.get("resolved"):
            print(f"[cup] played out {result['resolved']} matches in "
                  f"{result['seconds']} s")
        self._resolving = False
        self.refresh()
        return False

    # ── the one button ─────────────────────────────────────────────────────
    def _pick_deck(self, deck: dict) -> None:
        self._deck = deck
        for row, other in self._rows:
            row.set_selected(deck["id"] == other["id"])
        self._note.text = f"Your deck: {deck['name']}"

    def _act(self) -> None:
        state = self._state or {}
        if self._resolving:
            return
        if state.get("finished"):
            cup.clear()
            self._state = None
            self.refresh()
            return
        if state.get("active"):
            if cup.pending(state):
                self._resolve_soon()
                return
            rival = cup.current_rival(state)
            if not rival:
                self.refresh()
                return
            self.nav("match", deck_id=state.get("deck_id", ""),
                     opponent={"id": rival.get("deck", ""), "name": rival.get("name", ""),
                               "deck": rival.get("deck", ""),
                               "difficulty": rival.get("difficulty", "")},
                     cup=True)
            return
        if not self._deck:
            self._note.text = "Pick a deck first."
            return
        result = cup.enter(self._deck["id"])
        if result.get("error"):
            self._note.text = str(result["error"])
            return
        self.refresh()
        self._resolve_soon()

    def _leave_run(self) -> None:
        cup.leave()
        self.refresh()
