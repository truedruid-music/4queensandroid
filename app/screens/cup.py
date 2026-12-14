"""Court Cup: pay the fee, then beat four rivals in a row.

One screen with three faces: the entry (pick a deck, pay), the run (this round's
rival and the four rivals so far), and the result (the prize, then a new Cup).
"""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout

from app import cup, data, theme
from app.kit import Label, ListRow, Panel, PrimaryButton
from app.screens.base import BaseScreen


class CupScreen(BaseScreen):
    heading = cup.CUP_NAME

    def build(self) -> None:
        self._deck = None
        self._state = None
        self._rows = []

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

    # ── the three faces ────────────────────────────────────────────────────
    def refresh(self) -> None:
        self._state = cup.load()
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
        brief.add_widget(Label(text=f"Beat {cup.ROUNDS} rivals in a row.",
                               size=theme.FONT_BODY, size_hint_y=None,
                               height=dp(22)))
        brief.add_widget(Label(text=f"Win it all for {cup.WIN_PRIZE} gold and a card pack.",
                               size=theme.FONT_SMALL, colour=theme.GOLD,
                               size_hint_y=None, height=dp(18)))
        brief.add_widget(Label(text="Lose one match and the run ends with a smaller prize.",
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
        round_no = int(state.get("round", 1))
        self.section(f"ROUND {round_no} OF {cup.ROUNDS}")
        rival = cup.current_rival(state) or {}
        panel = Panel(size_hint_y=None, height=dp(96))
        panel.add_widget(Label(text=rival.get("name", "A rival"),
                               size=theme.FONT_HEADING, size_hint_y=None,
                               height=dp(24)))
        panel.add_widget(Label(text=f"Deck {rival.get('deck', '?')}"
                                    f"  ·  {str(rival.get('difficulty') or 'AI').title()}",
                               size=theme.FONT_SMALL, colour=theme.MUTED,
                               size_hint_y=None, height=dp(18)))
        panel.add_widget(Label(text="Win to stay in the Cup.",
                               size=theme.FONT_MICRO, colour=theme.GOLD,
                               size_hint_y=None, height=dp(16)))
        self.body.add_widget(panel)

        self.section("THE RUN")
        for index, entry in enumerate(state.get("rivals") or []):
            result = (state.get("results") or [])
            done = index < len(result)
            chips = []
            if done:
                chips.append("Won" if result[index] == "win" else "Lost")
            elif index == round_no - 1:
                chips.append("You face")
            row = ListRow(
                title=entry.get("name", "Rival"),
                subtitle=f"Round {index + 1}  ·  Deck {entry.get('deck', '?')}",
                chips=chips,
                colour=theme.PANEL_2 if index == round_no - 1 else theme.BG_SOFT,
                border=theme.GOLD_DIM if index == round_no - 1 else theme.LINE,
            )
            self.body.add_widget(row)

        self._note.text = f"Round {round_no}  ·  {rival.get('name', 'a rival')}"
        self._button.children[0].text = "PLAY THIS ROUND"
        self._button.set_accent(True)
        self._leave.opacity = 1
        self._leave.disabled = False

    def _show_result(self, state: dict) -> None:
        won = bool(state.get("won"))
        self.section("RESULT")
        panel = Panel(size_hint_y=None, height=dp(104))
        panel.add_widget(Label(text="The Cup is yours." if won else "The run ends here.",
                               size=theme.FONT_HEADING, colour=theme.GOLD,
                               size_hint_y=None, height=dp(26)))
        panel.add_widget(Label(text=f"Prize: {state.get('prize', 0)} gold"
                                    + (" and a card pack." if won else "."),
                               size=theme.FONT_SMALL,
                               size_hint_y=None, height=dp(18)))
        played = len(state.get("results") or [])
        panel.add_widget(Label(text=f"You played {played} of {cup.ROUNDS} rounds.",
                               size=theme.FONT_MICRO, colour=theme.MUTED,
                               size_hint_y=None, height=dp(16)))
        self.body.add_widget(panel)

        self.section("THAT RUN")
        for index, entry in enumerate(state.get("rivals") or []):
            result = (state.get("results") or [])
            chips = []
            if index < len(result):
                chips.append("Won" if result[index] == "win" else "Lost")
            self.body.add_widget(ListRow(
                title=entry.get("name", "Rival"),
                subtitle=f"Round {index + 1}",
                chips=chips,
            ))

        self._note.text = "A new Cup is a new entry fee."
        self._button.children[0].text = "NEW CUP"
        self._button.set_accent(True)
        self._leave.opacity = 0
        self._leave.disabled = True

    # ── the one button ─────────────────────────────────────────────────────
    def _pick_deck(self, deck: dict) -> None:
        self._deck = deck
        for row, other in self._rows:
            row.set_selected(deck["id"] == other["id"])
        self._note.text = f"Your deck: {deck['name']}"

    def _act(self) -> None:
        state = self._state or {}
        if state.get("finished"):
            cup.clear()
            self._state = None
            self.refresh()
            return
        if state.get("active"):
            rival = cup.current_rival(state)
            if not rival:
                self.refresh()
                return
            self.nav("match", deck_id=state.get("deck_id", ""),
                     opponent=rival, cup=True)
            return
        if not self._deck:
            self._note.text = "Pick a deck first."
            return
        result = cup.enter(self._deck["id"])
        if result.get("error"):
            self._note.text = str(result["error"])
            return
        self.refresh()

    def _leave_run(self) -> None:
        cup.leave()
        self.refresh()
