"""Play: SP campaign or Local Skirmish.

Step 1 picks your deck, step 2 picks a rival, then the match starts. The choice
and the button sit in a footer that does not scroll, so the next step is always
on screen and the pick is always visible.

SP Play uses SP decks and the zone rivals. Local Skirmish uses any deck for
your seat and lets you pick any deck as the rival deck.
"""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout

from app import data, theme
from app.kit import Label, ListRow, Panel, PrimaryButton
from app.screens.base import BaseScreen


def _mode_name(mode: str | None) -> str:
    text = str(mode or "").lower()
    if text in ("skirmish", "local", "mp", "multiplayer"):
        return "skirmish"
    return "sp"


class PlayScreen(BaseScreen):
    heading = "Play"
    back_target = "play_modes"

    def build(self) -> None:
        self._mode = "sp"
        self._deck: dict | None = None
        self._opponent: dict | None = None
        self._step = "deck"
        self._rows: list[tuple[ListRow, dict]] = []

        # 112 = summary line, the button row and the panel padding.
        self._footer_panel = Panel(size_hint_y=None, height=dp(112),
                                   padding=[dp(10), dp(8)], spacing=dp(6))
        self._summary = Label(text="", size=theme.FONT_SMALL, colour=theme.MUTED,
                              size_hint_y=None, height=dp(20), shorten=True)
        self._footer_panel.add_widget(self._summary)
        line = BoxLayout(spacing=dp(8))
        self._button = PrimaryButton(text="NEXT", on_tap=lambda _b: self._next())
        line.add_widget(self._button)
        self._change = PrimaryButton(text="CHANGE", accent=False,
                                     on_tap=lambda _b: self._show("deck"))
        self._change.size_hint_x = None
        self._change.width = dp(96)
        line.add_widget(self._change)
        self._footer_panel.add_widget(line)
        self.footer.add_widget(self._footer_panel)
        self.footer.height = dp(112)

        self._set_mode("sp")
        self._show("deck")

    def _set_mode(self, mode: str) -> None:
        self._mode = _mode_name(mode)
        self._title.text = "Local Skirmish" if self._mode == "skirmish" else "SP Play"

    def _decks(self) -> list[dict]:
        if self._mode == "skirmish":
            return data.decks(include_ai=True)
        return data.decks(mode="sp")

    # ── steps ──────────────────────────────────────────────────────────────
    def _show(self, step: str) -> None:
        """Fill the body for one step and point the footer at the next one."""
        self._step = step
        self.body.clear_widgets()
        self._rows = []

        if step == "deck":
            decks = self._decks()
            title = ("STEP 1 OF 2  ·  YOUR DECK"
                     if self._mode == "skirmish"
                     else f"STEP 1 OF 2  ·  YOUR DECK  ·  {len(decks)} SAVED")
            self.section(title)
            if not decks:
                self.body.add_widget(self._empty("No decks found."))
            if self._deck is not None and not any(self._same_deck(d) for d in decks):
                self._deck = None
            if self._deck is None and decks:
                self._deck = decks[0]
            self._add_deck_rows(decks, for_opponent=False)
        elif self._mode == "skirmish":
            decks = self._decks()
            self.section(f"STEP 2 OF 2  ·  RIVAL DECK  ·  {len(decks)} DECKS")
            if not decks:
                self.body.add_widget(self._empty("No decks found."))
            self._add_deck_rows(decks, for_opponent=True)
            current = None
            if self._opponent is not None:
                wanted = str(self._opponent.get("id", ""))
                current = next((o for _row, o in self._rows
                                if str(o.get("id", "")) == wanted), None)
            self._opponent = current
            for row, other in self._rows:
                row.set_selected(self._same_opponent(other))
        else:
            zones = data.zones()
            self.section(f"STEP 2 OF 2  ·  YOUR RIVAL  ·  {len(zones)} ZONES")
            if not zones:
                self.body.add_widget(self._empty("No rivals found."))
            unlocked: list[dict] = []
            for zone in zones:
                if zone["unlocked"]:
                    status = ("COMPLETE" if zone["complete"]
                              else f"{zone['defeated']}/{zone['total']} BEATEN")
                else:
                    status = "LOCKED"
                name = str(zone["name"]).upper()
                if name.startswith("THE "):
                    name = name[4:]
                self.section(f"ZONE {zone['order']} OF {len(zones)}  ·  {name}  ·  {status}")
                if not zone["unlocked"]:
                    self.body.add_widget(self._locked(zone))
                    continue
                for opponent in zone["enemies"]:
                    unlocked.append(opponent)
                    chips = [opponent["difficulty"]] if opponent["difficulty"] else []
                    if opponent.get("boss"):
                        chips.append("Boss")
                    if opponent["defeated"]:
                        chips.append("Beaten")
                    row = ListRow(
                        title=opponent["name"],
                        subtitle=f"Deck {opponent['deck']}" if opponent.get("deck") else "Rival",
                        chips=chips,
                        on_tap=lambda _row, opponent=opponent: self._pick_opponent(opponent),
                    )
                    self._rows.append((row, opponent))
                    self.body.add_widget(row)

            # Keep a still-open pick. A first visit stays unselected until the
            # player taps a rival.
            current = None
            if self._opponent is not None:
                wanted = str(self._opponent.get("id", ""))
                current = next((o for o in unlocked if str(o["id"]) == wanted), None)
            self._opponent = current
            for row, other in self._rows:
                row.set_selected(self._same_opponent(other))

        self._refresh()

    def _add_deck_rows(self, decks: list[dict], for_opponent: bool) -> None:
        groups: list[tuple[str, list[dict]]]
        if self._mode == "skirmish":
            mine = [deck for deck in decks if not deck["readonly"]]
            built = [deck for deck in decks if deck["readonly"]]
            groups = [("YOUR DECKS", mine), ("BUILT-IN DECKS", built)]
        else:
            groups = [("", decks)]
        for label, group in groups:
            if not group:
                continue
            if label:
                self.section(f"{label}  ·  {len(group)}")
            for deck in group:
                self._add_deck_row(deck, for_opponent)

    def _add_deck_row(self, deck: dict, for_opponent: bool) -> None:
        origin = "Built-in" if deck["readonly"] else "Your deck"
        power = str(deck.get("power") or "").replace("_", " ").title()
        subtitle = f"{origin}  ·  {power}" if power else origin
        chips = [f"{deck['cards']} cards"]
        if self._mode == "skirmish":
            chips.append("MP" if deck.get("multiplayer") else "SP")
        if for_opponent:
            opponent = {
                "id": f"deck:{deck['id']}",
                "name": deck["name"],
                "deck": deck["id"],
                "difficulty": "local",
                "unlocked": True,
            }
            row = ListRow(
                title=deck["name"],
                subtitle=subtitle,
                chips=chips,
                on_tap=lambda _row, opponent=opponent: self._pick_opponent(opponent),
            )
            row.set_selected(self._same_opponent(opponent))
            self._rows.append((row, opponent))
        else:
            row = ListRow(
                title=deck["name"],
                subtitle=subtitle,
                chips=chips,
                on_tap=lambda _row, deck=deck: self._pick_deck(deck),
            )
            row.set_selected(self._same_deck(deck))
            self._rows.append((row, deck))
        self.body.add_widget(row)

    def on_enter(self, *args) -> None:
        # A win can open the next zone, so rebuild the rival list on entry.
        super().on_enter(*args)
        self._show(self._step)

    def on_back_pressed(self) -> bool:
        # Step 2 goes back to the deck pick; step 1 goes back to Single Player.
        if self._step == "opponent":
            self._show("deck")
            return True
        return super().on_back_pressed()

    def _locked(self, zone: dict) -> Panel:
        panel = Panel(size_hint_y=None, height=dp(48))
        requires = zone.get("requires") or "the previous zone"
        panel.add_widget(Label(
            text=f"Locked. Beat every rival in {requires} to open this zone.",
            size=theme.FONT_SMALL, colour=theme.MUTED, wrap=True, shorten=True,
        ))
        return panel

    def _empty(self, text: str) -> Panel:
        panel = Panel(size_hint_y=None, height=dp(56))
        panel.add_widget(Label(text=text, size=theme.FONT_SMALL, colour=theme.MUTED))
        return panel

    def _same_deck(self, deck: dict) -> bool:
        return bool(self._deck) and str(deck["id"]) == str(self._deck["id"])

    def _same_opponent(self, opponent: dict) -> bool:
        return bool(self._opponent) and str(opponent["id"]) == str(self._opponent["id"])

    # ── picks ──────────────────────────────────────────────────────────────
    def prepare(self, deck: dict | None = None, mode: str | None = None) -> None:
        """Open Play in one mode, optionally with a deck already chosen."""
        if mode is not None:
            new_mode = _mode_name(mode)
        elif deck is not None:
            new_mode = "skirmish" if deck.get("multiplayer") else "sp"
        else:
            new_mode = self._mode

        if new_mode != self._mode:
            self._deck = None
            self._opponent = None
        self._set_mode(new_mode)

        if deck:
            self._deck = deck
            self._opponent = None
            self._show("opponent")
            return
        if mode is not None:
            # A fresh choice from the Play mode picker starts at step 1.
            self._deck = None
            self._opponent = None
        self._show("deck")

    def _pick_deck(self, deck: dict) -> None:
        if not self._same_deck(deck):
            self._opponent = None  # a new deck starts the rival pick fresh
        self._deck = deck
        for row, other in self._rows:
            row.set_selected(self._same_deck(other))
        self._refresh()

    def _pick_opponent(self, opponent: dict) -> None:
        if not opponent.get("unlocked", True):
            self._summary.text = "Beat every rival in the zone before this one."
            return
        self._opponent = opponent
        for row, other in self._rows:
            row.set_selected(self._same_opponent(other))
        self._refresh()

    def _refresh(self) -> None:
        deck = self._deck["name"] if self._deck else "No deck yet"
        rival = self._opponent["name"] if self._opponent else "no rival yet"
        if self._step == "deck":
            self._summary.text = f"Your deck: {deck}"
            self._button.children[0].text = "CHOOSE A RIVAL"
        else:
            self._summary.text = f"{deck}  vs  {rival}"
            self._button.children[0].text = (
                "START SKIRMISH" if self._mode == "skirmish" else "START MATCH"
            )
        self._change.opacity = 0 if self._step == "deck" else 1
        self._change.disabled = self._step == "deck"

    # ── the one button ─────────────────────────────────────────────────────
    def _next(self) -> None:
        if self._step == "deck":
            if not self._deck:
                self._summary.text = "Pick a deck first."
                return
            self._show("opponent")
            return
        if not self._both_picked():
            return
        self.nav("match", deck_id=self._deck["id"], opponent=self._opponent,
                 skirmish=(self._mode == "skirmish"))

    def _both_picked(self) -> bool:
        if not self._opponent:
            self._summary.text = "Pick a rival first."
            return False
        if not self._opponent.get("unlocked", True):
            self._summary.text = "Pick an unlocked rival first."
            self._show("opponent")
            return False
        if not self._deck:
            self._summary.text = "Pick a deck first."
            self._show("deck")
            return False
        return True
