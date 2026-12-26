"""Mixer Bundle: pay once, pick one of three cards for 15 rounds.

One round is a guaranteed Heroine pick. Cards go to the collection when the
draft ends. Maxed picks refund gold. Leaving mid-draft fills the rest at
random and saves them, so a paid bundle is never lost.
"""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.boxlayout import BoxLayout

from app import data, haptics, theme
from app.kit import (Chip, Label, ListRow, MeterBar, Panel, PrimaryButton,
                     Tappable)
from app.screens.base import BaseScreen

TYPE_ORDER = ("HEROINE", "ACTION", "ITEM", "EVENT", "CHARM")
RARITY_ORDER = ("S+", "S", "A", "B", "C")


class _ChoicePanel(Panel):
    """One of three offered cards: face, name, copy state and a CHOOSE button."""

    def __init__(self, card: dict, heroine_round: bool, on_pick, on_face, **kwargs):
        kwargs.setdefault("size_hint", (1, 1))
        kwargs.setdefault("padding", [dp(5), dp(6)])
        kwargs.setdefault("spacing", dp(4))
        kwargs.setdefault("colour", theme.PANEL_2)
        kwargs.setdefault("border", theme.GOLD if heroine_round else theme.LINE)
        super().__init__(**kwargs)

        from app.match.view import CardFace

        face = CardFace(card, on_tap=on_face, width=dp(92))
        wrap = AnchorLayout(anchor_x="center", anchor_y="center",
                            size_hint=(1, None), height=face.height)
        wrap.add_widget(face)
        self.add_widget(wrap)

        self.add_widget(Label(text=card["name"], size=theme.FONT_SMALL,
                              colour=theme.TEXT, halign="center", wrap=True,
                              size_hint_y=None, height=dp(32), valign="middle"))

        rarity = card.get("rarity") or ""
        meta = f"{card['type'].title()}  ·  {rarity}" if rarity else card["type"].title()
        self.add_widget(Label(text=meta, size=theme.FONT_MICRO,
                              colour=theme.MUTED, halign="center",
                              size_hint_y=None, height=dp(16), shorten=True))

        owned = int(card.get("owned") or 0)
        owned_text = f"OWNED x{owned}" if owned else "NEW"
        self.add_widget(Label(text=owned_text, size=theme.FONT_MICRO,
                              colour=theme.MUTED if owned else theme.GOLD,
                              halign="center", size_hint_y=None, height=dp(16)))

        button = PrimaryButton(text="CHOOSE", tint=theme.GOLD,
                               on_tap=lambda _b: on_pick())
        button.height = dp(42)
        self.add_widget(button)


class MixerScreen(BaseScreen):
    heading = "Mixer Bundle"
    back_target = "store"

    def __init__(self, nav=None, **kwargs):
        self._draft = None
        self._raw_choices: list[dict] = []
        self._picks: list[dict] = []
        self._finished = False
        self._result: dict = {}
        self._status = ""
        self._sheet = None
        super().__init__(nav=nav, **kwargs)

    # ── views ───────────────────────────────────────────────────────────────
    def build(self) -> None:
        self.footer.clear_widgets()
        self.footer.height = 0
        if self._finished:
            self._build_summary()
        elif self._draft is not None:
            self._build_pick()
        else:
            self._build_intro()

    def _set_footer(self, note: str, button_text: str, on_tap,
                    accent: bool = True, height: float = dp(108)) -> None:
        self.footer.clear_widgets()
        panel = Panel(size_hint_y=None, height=height,
                      padding=[dp(10), dp(8)], spacing=dp(6))
        panel.add_widget(Label(text=note, size=theme.FONT_SMALL,
                               colour=theme.MUTED, size_hint_y=None,
                               height=dp(20), shorten=True))
        panel.add_widget(PrimaryButton(text=button_text, accent=accent,
                                       on_tap=on_tap))
        self.footer.add_widget(panel)
        self.footer.height = height

    def _build_intro(self) -> None:
        offer = data.mixer_offer()
        balance = data.currency()
        short = max(0, offer["price"] - balance)
        self.section("MIXER BUNDLE")

        card = Panel(size_hint_y=None, height=dp(206),
                     padding=[dp(14), dp(12)], spacing=dp(8))
        card.add_widget(Label(
            text=f"{offer['count']} picks  ·  {offer['choices']} choices a round",
            size=theme.FONT_BODY, colour=theme.TEXT,
            size_hint_y=None, height=dp(24), shorten=True))
        card.add_widget(Label(
            text="One round is a guaranteed Heroine pick.",
            size=theme.FONT_SMALL, colour=theme.GOLD,
            size_hint_y=None, height=dp(20), shorten=True))
        card.add_widget(Label(
            text="Every card is added to your collection when you finish.",
            size=theme.FONT_SMALL, colour=theme.MUTED, wrap=True,
            size_hint_y=None, height=dp(32), valign="top"))
        card.add_widget(Label(
            text="A card stops at 4 copies; a Heroine stops at 1. Maxed picks refund gold.",
            size=theme.FONT_SMALL, colour=theme.MUTED, wrap=True,
            size_hint_y=None, height=dp(46), valign="top"))
        self.body.add_widget(card)

        if self._status:
            panel = Panel(size_hint_y=None, height=dp(44),
                          colour=theme.PANEL_2, border=theme.GOLD)
            panel.add_widget(Label(text=self._status, size=theme.FONT_SMALL,
                                   colour=theme.GOLD, size_hint_y=None,
                                   height=dp(20), shorten=True))
            self.body.add_widget(panel)

        note = (f"Need {short} more gold." if short
                else f"Cost {offer['price']} gold  ·  You have {balance}.")
        self._set_footer(note, f"START  ·  {offer['price']} GOLD",
                         lambda _b: self._tap_start(), accent=short == 0)

    def _build_pick(self) -> None:
        state = self._draft
        current = len(state.picks) + 1
        total = state.total_picks
        self._raw_choices = list(state.get_choices() or [])
        choices = data.mixer_choice_rows(self._raw_choices)

        heroine_round = (choices and choices[0]["type"] == "HEROINE")
        self.section(f"MIXER BUNDLE  ·  PICK {current} OF {total}")

        progress = Panel(size_hint_y=None, height=dp(56),
                         padding=[dp(12), dp(8)], spacing=dp(6))
        top = BoxLayout(size_hint_y=None, height=dp(20), spacing=dp(6))
        top.add_widget(Label(text=f"ROUND {current} / {total}",
                             size=theme.FONT_MICRO, colour=theme.GOLD,
                             halign="left"))
        if heroine_round:
            top.add_widget(Chip(text="HEROINE ROUND", colour=theme.GOLD))
        elif choices:
            top.add_widget(Chip(text=f"RARITY {choices[0]['rarity'] or '?'}",
                                colour=theme.MUTED))
        top.add_widget(Label(text="", size=theme.FONT_MICRO))
        progress.add_widget(top)
        progress.add_widget(MeterBar(value=len(state.picks) / max(1, total),
                                     colour=theme.GOLD))
        self.body.add_widget(progress)

        if choices:
            hint = ("Heroine round: choose one Heroine."
                    if heroine_round
                    else "Tap a face to read it. Tap CHOOSE to pick.")
            self.body.add_widget(Label(text=hint, size=theme.FONT_SMALL,
                                       colour=theme.GOLD if heroine_round else theme.MUTED,
                                       size_hint_y=None, height=dp(20), shorten=True))
            row = BoxLayout(orientation="horizontal", spacing=dp(6),
                            size_hint_y=None, height=dp(310))
            for index, card in enumerate(choices):
                row.add_widget(_ChoicePanel(
                    card, bool(heroine_round),
                    on_pick=lambda i=index: self._choose(i),
                    on_face=lambda _c, card=card: self._show_face(card),
                ))
            self.body.add_widget(row)
        else:
            self.body.add_widget(Label(text="No cards are left to draft.",
                                       size=theme.FONT_SMALL, colour=theme.DIM,
                                       size_hint_y=None, height=dp(24)))

        left = total - len(state.picks)
        self._set_footer(
            f"{left} pick{'s' if left != 1 else ''} left. Leaving fills the rest at random.",
            "RANDOM FILL  ·  FINISH",
            lambda _b: self._random_fill(), accent=False)

    def _build_summary(self) -> None:
        result = self._result or {}
        picks = data.mixer_choice_rows(self._picks)
        self.section(f"MIXER COMPLETE  ·  {len(picks)} CARDS")

        summary = Panel(size_hint_y=None, height=dp(92),
                        padding=[dp(12), dp(10)], spacing=dp(4),
                        colour=theme.PANEL_2, border=theme.GOLD)
        summary.add_widget(Label(
            text=f"{result.get('added', 0)} cards added to your collection.",
            size=theme.FONT_BODY, colour=theme.TEXT,
            size_hint_y=None, height=dp(22), shorten=True))
        skipped = int(result.get("skipped") or 0)
        refund = int(result.get("refund") or 0)
        if result.get("error"):
            line = f"Could not save the picks: {result['error']}"
        elif skipped:
            line = f"{skipped} maxed pick{'s' if skipped != 1 else ''} refunded {refund} gold."
        else:
            line = "All picks were new copies for your collection."
        summary.add_widget(Label(
            text=line, size=theme.FONT_SMALL,
            colour=theme.GOLD if (refund or result.get("error")) else theme.MUTED,
            size_hint_y=None, height=dp(20), shorten=True))
        self.body.add_widget(summary)

        grouped: dict[str, list[dict]] = {}
        for card in picks:
            grouped.setdefault(card["type"], []).append(card)
        for kind in TYPE_ORDER:
            cards = grouped.get(kind, [])
            if not cards:
                continue
            cards.sort(key=lambda c: (RARITY_ORDER.index(c["rarity"])
                                      if c["rarity"] in RARITY_ORDER
                                      else len(RARITY_ORDER)))
            if kind != TYPE_ORDER[0] or len(grouped) > 1 or kind != "HEROINE":
                self.section(f"{kind.title()}  ·  {len(cards)}")
            for card in cards:
                rarity = card.get("rarity") or ""
                subtitle = f"{kind.title()}  ·  {rarity}" if rarity else kind.title()
                self.body.add_widget(ListRow(
                    title=card["name"],
                    subtitle=subtitle,
                    chips=[rarity] if rarity else [],
                    tint=theme.card_colours(card.get("costs"), kind, card.get("text")),
                    colour=theme.PANEL_2,
                    border=theme.GOLD_DIM,
                    on_tap=lambda _row, card=card: self._show_face(card),
                ))
        self.body.add_widget(Label(text="Tap a card to see its face.",
                                   size=theme.FONT_SMALL, colour=theme.MUTED,
                                   size_hint_y=None, height=dp(22)))
        self._set_footer("Cards are saved to your collection.", "DONE",
                         lambda _b: self._done())

    # ── flow ────────────────────────────────────────────────────────────────
    def _tap_start(self) -> None:
        if self._draft is not None:
            return
        answer = data.start_mixer()
        if answer.get("error"):
            self._status = str(answer["error"])
            self._refresh()
            return
        self.set_currency(int(answer.get("balance", data.currency())))
        self._draft = data.new_mixer_draft()
        self._picks = []
        self._finished = False
        self._result = {}
        self._status = ""
        self._refresh()

    def _choose(self, index: int) -> None:
        if self._draft is None or self._finished:
            return
        if index < 0 or index >= len(self._raw_choices):
            return
        card = self._raw_choices[index]
        selected = data.mixer_pick(
            self._draft, card.get("card_number"),
            card.get("set_identifier") or "SET1", self._raw_choices)
        if selected is None:
            return
        if self._draft.is_complete():
            self._finish()
        self._refresh()

    def _auto_pick_remaining(self) -> None:
        state = self._draft
        if state is None:
            return
        while not state.is_complete():
            choices = state.get_choices() or []
            if not choices:
                break
            first = choices[0]
            picked = state.pick_choice(
                first.get("card_number"), choices,
                set_identifier=first.get("set_identifier") or "SET1")
            if picked is None:
                break

    def _finish(self) -> None:
        if self._finished or self._draft is None:
            return
        self._auto_pick_remaining()
        self._picks = list(self._draft.picks)
        self._draft = None
        self._result = data.mixer_finish(self._picks) or {}
        self._finished = True
        if self._result.get("balance") is not None:
            self.set_currency(int(self._result["balance"]))
        else:
            self.set_currency(data.currency())

    def _random_fill(self) -> None:
        if self._draft is None or self._finished:
            return
        haptics.tap()
        self._finish()
        self._refresh()

    def _done(self) -> None:
        self._reset()
        if self.nav:
            self.nav("store")

    def _reset(self) -> None:
        self._draft = None
        self._raw_choices = []
        self._picks = []
        self._finished = False
        self._result = {}
        self._status = ""

    def on_back_pressed(self) -> bool:
        sheet = self._shown_sheet
        if sheet is not None and sheet.parent is self:
            self.hide_sheet(sheet)
            return True
        if self._draft is not None and not self._finished:
            # Fill the rest and show the summary, so paid picks are kept.
            self._finish()
            self._refresh()
            return True
        self._reset()
        if self.nav:
            self.nav("store")
        return True

    def on_leave(self, *args):
        # Safety net: a paid draft always saves its cards.
        if self._draft is not None and not self._finished:
            self._finish()

    def _refresh(self) -> None:
        self.set_currency(data.currency())
        self.body.clear_widgets()
        self.build()

    # ── helpers ─────────────────────────────────────────────────────────────
    def _show_face(self, card: dict) -> None:
        from app.match.view import CardSheet

        haptics.tap()
        if self._sheet is None:
            self._sheet = CardSheet(on_close=self._close_face,
                                    on_action=lambda _c: self._close_face(),
                                    on_toggle_holo=data.toggle_holo_enabled)
        self._sheet.open_card({
            "name": card["name"],
            "type": card["type"],
            "text": card["text"],
            "cost": card.get("costs") or {},
            "girl_cost": card.get("girl_cost", 0),
            "number": card["number"],
        }, can_play=False, can_activate=False, show_action=False)
        self.show_sheet(self._sheet)

    def _close_face(self) -> None:
        self.hide_sheet(self._sheet)

    def demo_draft(self) -> None:
        """Start a draft without paying. The screenshot runner uses this."""
        self._reset()
        self._draft = data.new_mixer_draft()
        self._refresh()
