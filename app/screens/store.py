"""Store: gold buys card packs and Silver Keys, and opens the Card Backs shop.

A tap arms an offer and a second tap buys, so a slow scroll never costs gold
by accident. A Silver Key runs the Silver Spin for packs or gifts. Your
unopened packs sit below: a tap opens one and the cards are revealed one at a
time, face first. S and S+ cards throw a burst of sparks. After the last card
(or SKIP) they are listed with their name, type and rarity. Tap a card to see
its face.
"""

from __future__ import annotations

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget

from app import data, theme
from app.fx import BurstOverlay
from app.kit import (Chip, Label, ListRow, Panel, PrimaryButton, Section, Tappable,
                     Title)
from app.screens.base import BaseScreen

# The revealed card face keeps its own 360 x 640 ratio.
REVEAL_CARD_WIDTH = 216

# The most copies of one offer a player can pick per purchase.
QTY_MAX = 10


class _StepButton(Tappable):
    """A small square minus or plus button on the quantity bar."""

    def __init__(self, glyph="+", on_tap=None, enabled=True, **kwargs):
        self.on_tap = on_tap
        self._enabled = bool(enabled)
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("size", (dp(40), dp(40)))
        kwargs.setdefault("padding", [0, 0])
        kwargs.setdefault("colour", theme.PANEL_2)
        kwargs.setdefault("border", theme.GOLD_DIM if enabled else theme.LINE)
        super().__init__(**kwargs)
        self.add_widget(Label(text=glyph, size=theme.FONT_HEADING,
                              colour=theme.GOLD if enabled else theme.DIM,
                              halign="center", valign="middle"))

    def press_look(self):
        if self._enabled:
            super().press_look()

    def rest_look(self):
        self.reset()

    def tap_action(self):
        if self._enabled and self.on_tap:
            self.on_tap(self)

# One label and colour for each Silver Spin reel symbol.
SPIN_SYMBOLS = {
    "P": ("PACK", theme.BLUE),
    "G": ("GIFT", theme.MANA["PINK"]),
    "K": ("KEY", theme.SILVER),
    "M": ("MIXER", theme.MANA["VIOLET"]),
    "H": ("HERO", theme.GOLD),
    "C": ("FX", theme.MUTED),
}


class StoreScreen(BaseScreen):
    heading = "Store"

    def __init__(self, nav=None, **kwargs):
        # build() runs inside BaseScreen.__init__, so set the state first.
        self._armed = ""
        self._status = ""
        self._qty = {"pack": 1, "key": 1}
        self._pack = None
        self._spin = None
        self._reveal_index = 0
        self._reveal_face = None
        self._shield = None
        self._sheet = None
        self._fx = None
        super().__init__(nav=nav, **kwargs)

        # The footer holds one action under an opened pack. In the list it is
        # folded away, so the rows use the whole screen.
        footer = Panel(size_hint_y=None, height=0, padding=[dp(10), dp(8)],
                       spacing=dp(6))
        self._note = Label(text="", size=theme.FONT_SMALL, colour=theme.MUTED,
                           size_hint_y=None, height=dp(20), shorten=True)
        footer.add_widget(self._note)
        line = BoxLayout(spacing=dp(8))
        self._main = PrimaryButton(text="REVEAL NEXT",
                                   on_tap=lambda _b: self._tap_main())
        line.add_widget(self._main)
        self._store_button = PrimaryButton(text="SKIP", accent=False,
                                           on_tap=lambda _b: self._tap_second())
        self._store_button.size_hint_x = None
        self._store_button.width = dp(96)
        line.add_widget(self._store_button)
        footer.add_widget(line)
        self._footer_panel = footer
        self.footer.add_widget(footer)
        self._paint_footer()

    def on_enter(self, *args):
        super().on_enter(*args)
        # A match or a gift can change the gold and the packs.
        self._refresh()

    # ── what is on screen ───────────────────────────────────────────────────
    def build(self) -> None:
        if self._spin is not None:
            self._build_spin()
        elif self._pack is None:
            self._build_store()
        elif self._reveal_index < len(self._cards()):
            self._build_reveal()
        else:
            self._build_result()

    def _cards(self) -> list:
        return list((self._pack or {}).get("cards") or [])

    def _build_store(self) -> None:
        offer = data.pack_offer()
        key_offer = data.silver_key_offer()
        held = data.pack_count()
        keys = data.silver_key_count()
        self._store_slots = {}
        self._store_status_widget = None

        self.section("PACKS FOR SALE")
        row = self._pack_row(offer)
        self._store_slots["pack"] = row
        self.body.add_widget(row)

        mixer = data.mixer_offer()
        self.section("MIXER BUNDLE")
        self.body.add_widget(ListRow(
            title=mixer["name"],
            subtitle=(f"{mixer['count']} picks  \u00b7  {mixer['choices']} choices a round"
                      f"  \u00b7  1 guaranteed Heroine"),
            chips=[str(mixer["price"])],
            tint=[theme.MANA["VIOLET"]],
            colour=theme.PANEL_2,
            border=theme.MANA["VIOLET"],
            on_tap=lambda _row: self.nav("mixer"),
        ))

        self._key_section = Section(text=f"SILVER KEYS  \u00b7  {keys} HELD")
        self.body.add_widget(self._key_section)
        row = self._key_row(key_offer)
        self._store_slots["key"] = row
        self.body.add_widget(row)
        spin = self._spin_slot(keys)
        self._store_slots["spin"] = spin
        self.body.add_widget(spin)

        golden = data.golden_key_count()
        self._golden_section = Section(text=f"GOLDEN KEYS  \u00b7  {golden} HELD")
        self.body.add_widget(self._golden_section)
        gold_spin = self._golden_spin_slot(golden)
        self._store_slots["gold_spin"] = gold_spin
        self.body.add_widget(gold_spin)

        if self._status:
            panel = self._status_panel(self._status)
            self._store_status_widget = panel
            self.body.add_widget(panel)

        self._packs_section = Section(text=f"YOUR PACKS  {held}")
        self.body.add_widget(self._packs_section)
        opening = self._open_slot(held)
        self._store_slots["open"] = opening
        self.body.add_widget(opening)

        self.section("CARD BACKS")
        equipped_name = data.equipped_cardback_name()
        self.body.add_widget(ListRow(
            title="Card Backs",
            subtitle=f"{equipped_name} equipped  \u00b7  change it for gold",
            chips=["OPEN"],
            colour=theme.PANEL_2,
            border=theme.GOLD_DIM,
            on_tap=lambda _row: self.nav("cardbacks"),
        ))

        note = Panel(size_hint_y=None, height=dp(114),
                     padding=[dp(12), dp(8)], spacing=dp(4),
                     colour=theme.BG_SOFT, border=theme.LINE)
        note.add_widget(Label(
            text=f"A pack holds {offer['count']} cards. The last one is A or better.",
            size=theme.FONT_SMALL, colour=theme.MUTED,
            size_hint_y=None, height=dp(20), shorten=True))
        note.add_widget(Label(
            text="A card stops at 4 copies; a heroine stops at 1.",
            size=theme.FONT_SMALL, colour=theme.MUTED,
            size_hint_y=None, height=dp(20), shorten=True))
        note.add_widget(Label(
            text="A Silver Spin wins packs or gifts for your heroines.",
            size=theme.FONT_SMALL, colour=theme.SILVER,
            size_hint_y=None, height=dp(20), shorten=True))
        note.add_widget(Label(
            text="A Gold Key Spin always wins a rare prize like packs or a Heroine.",
            size=theme.FONT_SMALL, colour=theme.GOLD,
            size_hint_y=None, height=dp(20), shorten=True))
        self.body.add_widget(note)

    def _spin_slot(self, keys: int):
        """The Silver Spin row, or a note when no keys are held."""
        if keys:
            return ListRow(
                title="Silver Spin",
                subtitle="Use 1 key for a chance at packs and gifts",
                chips=["SPIN"],
                tint=[theme.SILVER],
                colour=theme.PANEL_2,
                border=theme.SILVER,
                on_tap=lambda _row: self._do_spin(),
            )
        return Label(
            text="No Silver Keys. Buy one above.",
            size=theme.FONT_SMALL, colour=theme.DIM,
            size_hint_y=None, height=dp(24),
        )

    def _golden_spin_slot(self, keys: int):
        """The Gold Key Spin row, or a note when no keys are held."""
        if keys:
            return ListRow(
                title="Gold Key Spin",
                subtitle="Use 1 Golden Key for a guaranteed prize",
                chips=["SPIN"],
                tint=[theme.GOLD],
                colour=theme.PANEL_2,
                border=theme.GOLD,
                on_tap=lambda _row: self._do_gold_spin(),
            )
        return Label(
            text="No Golden Keys. Win AI matches or the Court Cup to earn one.",
            size=theme.FONT_SMALL, colour=theme.DIM,
            size_hint_y=None, height=dp(24), shorten=True,
        )

    def _open_slot(self, held: int):
        """The open-a-pack row, or a note when no packs are held."""
        if held:
            return ListRow(
                title="Open a Card Pack",
                subtitle="Tap to open one and see its cards",
                chips=["OPEN"],
                colour=theme.PANEL_2,
                border=theme.GOLD,
                on_tap=lambda _row: self._open_pack(),
            )
        return Label(
            text="No unopened packs. Buy one above.",
            size=theme.FONT_SMALL, colour=theme.DIM,
            size_hint_y=None, height=dp(24),
        )

    def _swap_slot(self, key: str, widget) -> None:
        """Swap one store widget for a new one, in the same place."""
        old = self._store_slots.get(key)
        self._store_slots[key] = widget
        if old is not None and old.parent is self.body:
            index = self.body.children.index(old)
            self.body.remove_widget(old)
            self.body.add_widget(widget, index=index)
        else:
            self.body.add_widget(widget)

    def _store_refresh(self) -> None:
        """Update the store view in place after a tap arms or buys an offer."""
        if self._spin is not None or self._pack is not None:
            # A spin or pack view is a different screen: let it rebuild.
            self._refresh()
            return
        # The gold count-up and its spark start before the screen changes.
        self.set_currency(data.currency())
        offer = data.pack_offer()
        key_offer = data.silver_key_offer()
        held = data.pack_count()
        keys = data.silver_key_count()
        golden = data.golden_key_count()
        self._swap_slot("pack", self._pack_row(offer))
        self._swap_slot("key", self._key_row(key_offer))
        self._key_section.set_text(f"SILVER KEYS  \u00b7  {keys} HELD")
        self._golden_section.set_text(f"GOLDEN KEYS  \u00b7  {golden} HELD")
        self._packs_section.set_text(f"YOUR PACKS  {held}")
        self._swap_slot("spin", self._spin_slot(keys))
        self._swap_slot("gold_spin", self._golden_spin_slot(golden))
        self._swap_slot("open", self._open_slot(held))
        if self._store_status_widget is not None:
            old = self._store_status_widget
            self._store_status_widget = None
            if old.parent is self.body:
                self.body.remove_widget(old)
        if self._status:
            panel = self._status_panel(self._status)
            self._store_status_widget = panel
            section = getattr(self, "_packs_section", None)
            if section is not None and section.parent is self.body:
                # Right above YOUR PACKS, as in the first build.
                index = self.body.children.index(section) + 1
                self.body.add_widget(panel, index=index)
            else:
                self.body.add_widget(panel)

    def _build_reveal(self) -> None:
        from app.match.view import CardFace

        cards = self._cards()
        index = min(self._reveal_index, len(cards) - 1)
        card = cards[index]
        rarity = str(card.get("rarity") or "").upper()
        self.section(f"PACK OPENING  \u00b7  CARD {index + 1} OF {len(cards)}")

        face = CardFace(card, on_tap=self._show_face, width=dp(REVEAL_CARD_WIDTH))
        self._reveal_face = face
        # The spark overlay sits in the same wrapper as the face, so it shares
        # the face's rectangle even inside the scrolling body.
        wrap = AnchorLayout(anchor_x="center", anchor_y="center",
                            size_hint=(1, None), height=face.height)
        wrap.add_widget(face)
        fx = BurstOverlay()
        fx.size = face.size
        self._fx = fx
        wrap.add_widget(fx)
        self.body.add_widget(wrap)

        name = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(26))
        name.add_widget(Title(text=card.get("name") or "Card",
                              size=theme.FONT_HEADING, shorten=True))
        self.body.add_widget(name)

        chips = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(24),
                          spacing=dp(6))
        chips.add_widget(Chip(text=str(card.get("type") or "CARD").title()))
        if rarity:
            chips.add_widget(Chip(text=rarity, colour=theme.GOLD))
        chips.add_widget(Chip(text="NEW" if card.get("new") else "DUPLICATE",
                              colour=theme.GOLD if card.get("new") else theme.MUTED))
        chips.add_widget(Widget())
        self.body.add_widget(chips)

        self.body.add_widget(Label(text="Tap the card to read it.",
                                   size=theme.FONT_SMALL, colour=theme.MUTED,
                                   size_hint_y=None, height=dp(22)))

        face.opacity = 0
        Animation(opacity=1, duration=0.22, t="out_quad").start(face)

    def _build_result(self) -> None:
        pack = self._pack or {}
        cards = pack.get("cards") or []
        fresh = sum(1 for card in cards if card.get("new"))
        dups = len(cards) - fresh
        many = "s" if dups != 1 else ""
        self.section(f"PACK OPENED  \u00b7  {fresh} NEW  \u00b7  {dups} DUPLICATE{many}")

        if not cards:
            self.body.add_widget(Label(text="This pack had no cards.",
                                       size=theme.FONT_SMALL, colour=theme.DIM,
                                       size_hint_y=None, height=dp(24)))
            return

        for card in cards:
            kind = card["type"].title()
            parts = [kind]
            if card.get("rarity"):
                parts.append(card["rarity"])
            self.body.add_widget(ListRow(
                title=card["name"],
                subtitle="  \u00b7  ".join(parts),
                chips=["NEW"] if card.get("new") else ["DUPLICATE"],
                colour=theme.PANEL_2 if card.get("new") else theme.BG_SOFT,
                border=theme.GOLD if card.get("new") else theme.LINE,
                tint=theme.card_colours(card.get("costs"), card.get("type"),
                                        card.get("text")),
                on_tap=lambda _row, card=card: self._show_face(card),
            ))
        self.body.add_widget(Label(text="Tap a card to see its face.",
                                   size=theme.FONT_SMALL, colour=theme.MUTED,
                                   size_hint_y=None, height=dp(24)))

    def _pack_row(self, offer: dict):
        """The Card Pack offer: the buy row and its quantity bar."""
        balance = data.currency()
        count = self._clamp_qty("pack", offer)
        total = offer["price"] * count
        short = total - balance
        if self._armed == "pack":
            chips, colour, border = [f"Buy {total}"], theme.PANEL_2, theme.GOLD
            subtitle = "Tap again to buy"
        elif short > 0:
            chips, colour, border = [str(total)], theme.BG_SOFT, theme.LINE
            subtitle = f"{offer['count']} cards  \u00b7  need {short} more gold"
        elif count > 1:
            chips, colour, border = [str(total)], theme.BG_SOFT, theme.LINE
            subtitle = (f"{offer['count']} cards each  \u00b7  {count} packs")
        else:
            chips, colour, border = [str(total)], theme.BG_SOFT, theme.LINE
            subtitle = f"{offer['count']} cards  \u00b7  the last one A or better"
        row = ListRow(
            title=offer["name"],
            subtitle=subtitle,
            chips=chips,
            colour=colour,
            border=border,
            on_tap=lambda _row, offer=offer: self._tap_pack(offer),
        )
        return self._offer_slot(row, self._qty_bar("pack", offer))

    def _key_row(self, offer: dict):
        """The Silver Key offer: the buy row and its quantity bar."""
        balance = data.currency()
        count = self._clamp_qty("key", offer)
        total = offer["price"] * count
        short = total - balance
        if self._armed == "key":
            chips, colour, border = [f"Buy {total}"], theme.PANEL_2, theme.GOLD
            subtitle = "Tap again to buy"
        elif short > 0:
            chips, colour, border = [str(total)], theme.BG_SOFT, theme.LINE
            subtitle = f"1 Silver Spin  \u00b7  need {short} more gold"
        elif count > 1:
            chips, colour, border = [str(total)], theme.BG_SOFT, theme.LINE
            subtitle = f"{count} Silver Spins  \u00b7  win packs and gifts"
        else:
            chips, colour, border = [str(total)], theme.BG_SOFT, theme.LINE
            subtitle = "1 Silver Spin  \u00b7  win packs and gifts"
        row = ListRow(
            title=offer["name"],
            subtitle=subtitle,
            chips=chips,
            tint=[theme.SILVER],
            colour=colour,
            border=border,
            on_tap=lambda _row, offer=offer: self._tap_key(offer),
        )
        return self._offer_slot(row, self._qty_bar("key", offer))

    def _offer_slot(self, row: ListRow, bar: Panel) -> BoxLayout:
        """Pack or key offer row with the quantity bar right below it."""
        wrap = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        wrap.add_widget(row)
        wrap.add_widget(bar)
        wrap.height = row.height + dp(4) + bar.height
        return wrap

    def _qty_max(self, offer: dict) -> int:
        """The largest quantity the player can pay for right now (at least 1)."""
        price = max(1, int(offer.get("price") or 1))
        affordable = data.currency() // price
        if affordable < 1:
            return 1
        return min(QTY_MAX, affordable)

    def _clamp_qty(self, kind: str, offer: dict) -> int:
        value = max(1, min(self._qty.get(kind, 1), self._qty_max(offer)))
        self._qty[kind] = value
        return value

    def _qty_bar(self, kind: str, offer: dict) -> Panel:
        """Minus, count, plus: pick how many copies of one offer to buy."""
        count = self._qty.get(kind, 1)
        top = self._qty_max(offer)
        bar = Panel(size_hint_y=None, height=dp(48), padding=[dp(12), dp(4)],
                    spacing=dp(8), colour=theme.BG_SOFT, border=theme.LINE)
        line = BoxLayout(orientation="horizontal", spacing=dp(8))
        line.add_widget(Label(text="QUANTITY", size=theme.FONT_SMALL,
                              colour=theme.MUTED, halign="left",
                              size_hint_x=None, width=dp(84)))
        line.add_widget(Widget())
        line.add_widget(_StepButton(
            glyph="\u2212", enabled=count > 1,
            on_tap=lambda _b, kind=kind, offer=offer: self._step_qty(kind, offer, -1),
        ))
        number = Label(text=str(count), size=theme.FONT_BODY,
                       colour=theme.TEXT, halign="center",
                       size_hint_x=None, width=dp(28))
        line.add_widget(number)
        line.add_widget(_StepButton(
            glyph="+", enabled=count < top,
            on_tap=lambda _b, kind=kind, offer=offer: self._step_qty(kind, offer, 1),
        ))
        bar.add_widget(line)
        return bar

    def _step_qty(self, kind: str, offer: dict, delta: int) -> None:
        """Change one offer's quantity. Changing it disarms a pending buy."""
        value = max(1, min(self._qty.get(kind, 1) + delta, self._qty_max(offer)))
        if value == self._qty.get(kind, 1):
            return
        self._qty[kind] = value
        self._armed = ""
        self._status = ""
        self._store_refresh()

    def _status_panel(self, text: str) -> Panel:
        note = Panel(size_hint_y=None, height=dp(44),
                     colour=theme.PANEL_2, border=theme.GOLD)
        note.add_widget(Label(text=text, size=theme.FONT_SMALL,
                              colour=theme.GOLD, size_hint_y=None, height=dp(20),
                              shorten=True))
        return note

    # ── buying ──────────────────────────────────────────────────────────────
    def _tap_pack(self, offer: dict) -> None:
        """First tap arms the row. The second tap buys the packs."""
        if self._armed != "pack":
            self._armed = "pack"
            self._status = ""
            self._store_refresh()
            return
        self._armed = ""
        count = self._qty.get("pack", 1)
        answer = data.buy_pack(count)
        if answer.get("error"):
            self._status = answer["error"]
        else:
            bought = answer.get("count", count)
            many = "s" if bought != 1 else ""
            self._status = (f"Bought {bought} {answer['name']}{many} "
                            f"for {answer['price']} gold. {answer['balance']} gold left.")
            self._qty["pack"] = 1
        self._store_refresh()

    def _tap_key(self, offer: dict) -> None:
        """First tap arms the row. The second tap buys the Silver Keys."""
        if self._armed != "key":
            self._armed = "key"
            self._status = ""
            self._store_refresh()
            return
        self._armed = ""
        count = self._qty.get("key", 1)
        answer = data.buy_silver_key(count)
        if answer.get("error"):
            self._status = answer["error"]
        else:
            bought = answer.get("count", count)
            many = "s" if bought != 1 else ""
            self._status = (f"Bought {bought} {answer['name']}{many} "
                            f"for {answer['price']} gold. {answer['balance']} gold left. "
                            f"You hold {answer['held']}.")
            self._qty["key"] = 1
        self._store_refresh()

    # ── the silver and gold spins ──────────────────────────────────────────
    def _run_spin(self, golden: bool = False) -> None:
        answer = data.golden_key_spin() if golden else data.silver_spin()
        if answer.get("error"):
            self._status = str(answer["error"])
            self._spin = None
            self._refresh()
            return
        self._pack = None
        self._reveal_index = 0
        self._reveal_face = None
        self._spin = answer
        self._status = ""
        self._refresh()

    def _do_spin(self) -> None:
        self._run_spin(False)

    def _do_gold_spin(self) -> None:
        self._run_spin(True)

    def _build_spin(self) -> None:
        spin = self._spin or {}
        golden = str(spin.get("key_type") or "silver") == "golden"
        self.section("GOLD KEY SPIN RESULT" if golden else "SILVER SPIN RESULT")
        reels = [str(s) for s in (spin.get("reels") or [])]
        if reels:
            row = BoxLayout(orientation="horizontal", size_hint_y=None,
                            height=dp(64), spacing=dp(8))
            for symbol in reels[:3]:
                row.add_widget(self._reel_box(symbol))
            self.body.add_widget(row)

        won = bool(spin.get("is_win"))
        name = str(spin.get("item_name") or "Nothing")
        accent = theme.GOLD if golden else theme.SILVER
        self.body.add_widget(Title(
            text=name if won else "No Match",
            size=theme.FONT_TITLE,
            colour=accent if won else theme.MUTED,
            size_hint_y=None, height=dp(34), shorten=True,
        ))
        lines = self._spin_lines(spin)
        if lines:
            panel = Panel(size_hint_y=None, height=dp(20 + 24 * len(lines)),
                          padding=[dp(12), dp(8)], spacing=dp(4),
                          colour=theme.BG_SOFT, border=theme.LINE)
            for line in lines:
                panel.add_widget(Label(text=line, size=theme.FONT_SMALL,
                                       colour=theme.MUTED, size_hint_y=None,
                                       height=dp(20), shorten=True))
            self.body.add_widget(panel)
        if golden:
            left_line = (f"Golden Keys: {spin.get('golden_keys_left', 0)}   \u00b7   "
                         f"Packs: {spin.get('packs_left', 0)}")
        else:
            left_line = (f"Silver Keys: {spin.get('keys_left', 0)}   \u00b7   "
                         f"Packs: {spin.get('packs_left', 0)}")
        self.body.add_widget(Label(
            text=left_line,
            size=theme.FONT_SMALL, colour=accent,
            size_hint_y=None, height=dp(24),
        ))

    def _reel_box(self, symbol: str) -> Panel:
        label, colour = SPIN_SYMBOLS.get(symbol, ("?", theme.MUTED))
        box = Panel(size_hint=(1, 1), colour=theme.PANEL_2, border=colour,
                    padding=[dp(4), dp(6)])
        box.add_widget(Label(text=label, size=theme.FONT_SMALL, colour=colour,
                             halign="center"))
        return box

    def _spin_lines(self, spin: dict) -> list[str]:
        item_id = str(spin.get("item_id") or "")
        if not spin.get("is_win"):
            return ["The reels did not match. Try another key."]
        if item_id == data.PACK_ITEM:
            quantity = int(spin.get("quantity") or 1)
            if quantity > 1:
                return [f"{quantity} packs are under YOUR PACKS, ready to open."]
            return ["The pack is under YOUR PACKS, ready to open."]
        if item_id.startswith("gift_"):
            gift = spin.get("gift") or {}
            bits = []
            if gift.get("tier"):
                bits.append(f"Tier {gift['tier']}")
            if gift.get("vibe"):
                bits.append(f"{gift['vibe']} gift")
            if gift.get("affection"):
                bits.append(f"+{gift['affection']}% affection")
            lines = ["  \u00b7  ".join(bits)] if bits else []
            lines.append("Give it to a heroine from the Heroines screen.")
            return lines
        if spin.get("heroine"):
            hero = spin["heroine"]
            lines = []
            if hero.get("added"):
                lines.append(f"{hero['name']} joined your collection.")
            lines.append(f"{hero['name']} gained {data.SPIN_HEROINE_AFFECTION}% affection.")
            return lines
        if item_id == data.SILVER_KEY_ITEM:
            return ["Your key came back. Spin again."]
        if item_id == "golden_key":
            return ["A Golden Key is now in your inventory."]
        if item_id == "mixer_bundle_ticket":
            return ["A Mixer Bundle Ticket is now in your inventory."]
        if item_id == "material_roll":
            return ["Crafting materials are in your inventory. Open Crafting to spend them."]
        if item_id in ("inv_clickfxtix", "clickfx_ticket"):
            return ["A Click-FX Ticket is now in your inventory."]
        return ["Added to your inventory."]

    # ── opening ─────────────────────────────────────────────────────────────
    def _open_pack(self) -> None:
        answer = data.open_pack()
        if answer.get("error"):
            self._status = answer["error"]
            self._refresh()
            return
        self._spin = None
        self._pack = answer
        self._reveal_index = 0
        self._status = ""
        self._refresh()
        self._maybe_celebrate()

    def _next_card(self) -> None:
        cards = self._cards()
        if not cards:
            self._back_to_store()
            return
        if self._reveal_index < len(cards):
            self._reveal_index += 1
        self._refresh()
        if self._reveal_index < len(cards):
            self._maybe_celebrate()

    def _skip_reveal(self) -> None:
        self._reveal_index = len(self._cards())
        self._refresh()

    def _tap_main(self) -> None:
        if self._spin is not None:
            golden = str(self._spin.get("key_type") or "silver") == "golden"
            left = data.golden_key_count() if golden else data.silver_key_count()
            if left > 0:
                self._run_spin(golden)
            else:
                self._back_to_store()
            return
        if self._pack is None:
            self._back_to_store()
            return
        cards = self._cards()
        if cards and self._reveal_index < len(cards):
            self._next_card()
        elif data.pack_count() > 0:
            self._open_pack()
        else:
            self._back_to_store()

    def _tap_second(self) -> None:
        if self._spin is not None:
            self._back_to_store()
            return
        cards = self._cards()
        if self._pack is not None and self._reveal_index < len(cards):
            self._skip_reveal()
        else:
            self._back_to_store()

    def _back_to_store(self) -> None:
        self._pack = None
        self._spin = None
        self._armed = ""
        self._reveal_index = 0
        self._reveal_face = None
        self._status = ""
        self._refresh()

    # ── the spark burst on S and S+ ─────────────────────────────────────────
    def _maybe_celebrate(self) -> None:
        cards = self._cards()
        if not cards or self._reveal_index >= len(cards):
            return
        rarity = str(cards[self._reveal_index].get("rarity") or "").upper()
        if rarity not in ("S", "S+"):
            return
        # The face is laid out after this call, so wait one short step.
        Clock.schedule_once(lambda _dt, rarity=rarity: self._celebrate(rarity), 0.16)

    def _celebrate(self, rarity: str) -> None:
        fx = self._fx
        if fx is None or fx.parent is None:
            return
        fx.burst(fx.center, rarity)

    # ── the footer ──────────────────────────────────────────────────────────
    def _paint_footer(self) -> None:
        if self._spin is not None:
            golden = str(self._spin.get("key_type") or "silver") == "golden"
            left = data.golden_key_count() if golden else data.silver_key_count()
            key_name = "golden key" if golden else "silver key"
            self._note.text = (f"{left} {key_name}{'s' if left != 1 else ''} left."
                               if left else f"No {'Golden' if golden else 'Silver'} Keys left.")
            self._main.set_text("SPIN AGAIN" if left else "BACK TO STORE")
            if left:
                self._store_button.set_text("STORE")
                self._store_button.width = dp(96)
                self._store_button.opacity = 1
            else:
                self._store_button.width = 0
                self._store_button.opacity = 0
            self._footer_panel.opacity = 1
            self._footer_panel.height = dp(112)
            self.footer.height = dp(112)
            return
        if self._pack is None:
            # A zero-height panel still draws its children, so hide the panel.
            self._footer_panel.height = 0
            self._footer_panel.opacity = 0
            self.footer.height = 0
            return
        cards = self._cards()
        if cards and self._reveal_index < len(cards):
            self._note.text = f"Card {self._reveal_index + 1} of {len(cards)}."
            self._main.set_text("REVEAL NEXT")
            self._store_button.set_text("SKIP")
            self._store_button.width = dp(96)
            self._store_button.opacity = 1
        else:
            left = data.pack_count()
            if left:
                self._note.text = f"{left} unopened pack{'s' if left != 1 else ''} left."
                self._main.set_text("OPEN ANOTHER PACK")
                self._store_button.set_text("STORE")
                self._store_button.width = dp(96)
                self._store_button.opacity = 1
            else:
                self._note.text = "That was your last pack."
                self._main.set_text("BACK TO STORE")
                self._store_button.width = 0
                self._store_button.opacity = 0
        self._footer_panel.opacity = 1
        self._footer_panel.height = dp(112)
        self.footer.height = dp(112)

    # ── the card face ───────────────────────────────────────────────────────
    def _show_face(self, card: dict) -> None:
        from app.match.view import CardSheet

        if self._sheet is None:
            self._sheet = CardSheet(on_close=self._close_face,
                                    on_action=lambda _file: self._close_face())
        self._sheet.open_card({
            "name": card["name"],
            "type": card["type"],
            "text": card["text"],
            "cost": card["costs"],
            "girl_cost": card.get("girl_cost", 0),
            "number": card["number"],
        }, can_play=False, can_activate=False, show_action=False)
        self.show_sheet(self._sheet)

    def _close_face(self) -> None:
        self.hide_sheet(self._sheet)

    # ── helpers ─────────────────────────────────────────────────────────────
    def _refresh(self) -> None:
        # The gold count-up and its spark start before the view changes.
        self.set_currency(data.currency())
        if self._fx is not None:
            self._fx.stop()
            self._fx = None
        self._reveal_face = None
        self.body.clear_widgets()
        self.build()
        self._paint_footer()

    def demo_open(self) -> None:
        """Open one pack for the screenshot runner; buy one if none is held."""
        if data.pack_count() <= 0:
            data.buy_pack()
        self._open_pack()

    def demo_spin(self) -> None:
        """Run one Silver Spin for the screenshot runner."""
        if data.silver_key_count() <= 0:
            data.buy_silver_key()
        self._do_spin()

    def demo_gold_spin(self) -> None:
        """Run one Gold Key Spin for the screenshot runner."""
        if data.golden_key_count() <= 0:
            data.add_item(data.GOLDEN_KEY_ITEM, 1)
        self._do_gold_spin()
