"""Card Backs: buy card-back skins with gold and equip one for matches.

Every card back from the desktop game is here for 1000 gold each. The default
back is always owned. The Trivia Scholar back is a quiz reward and stays
locked. A tap on an owned back equips it. A locked one needs two taps: the
first arms it, the second buys it and equips it. The chosen back shows on the
deck pile in a match.
"""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image

from app import data, theme
from app.kit import Label, Tappable
from app.screens.base import BaseScreen

CELL_HEIGHT = 220
PREVIEW_HEIGHT = 132


class CardbackCell(Tappable):
    """One card back in the grid: preview, name, and its price or state."""

    def __init__(self, item: dict, on_tap, **kwargs):
        self.item = dict(item)
        self.on_tap = on_tap
        self._armed = False
        self._balance = 0
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(CELL_HEIGHT))
        kwargs.setdefault("padding", [dp(6), dp(6)])
        kwargs.setdefault("spacing", dp(4))
        kwargs.setdefault("colour", theme.BG_SOFT)
        kwargs.setdefault("border", theme.LINE)
        super().__init__(**kwargs)

        self._image = Image(source=str(item.get("asset") or ""), fit_mode="contain",
                            size_hint_y=None, height=dp(PREVIEW_HEIGHT))
        self.add_widget(self._image)

        self._name = Label(text=str(item.get("name") or "Card Back"),
                           size=theme.FONT_SMALL, colour=theme.TEXT,
                           halign="center", shorten=True,
                           size_hint_y=None, height=dp(18))
        self.add_widget(self._name)

        self._status = Label(text="", size=theme.FONT_MICRO,
                             colour=theme.GOLD, halign="center", shorten=True,
                             size_hint_y=None, height=dp(18))
        self.add_widget(self._status)
        self.update(item, False, data.currency())

    def update(self, item: dict, armed: bool, balance: int) -> None:
        self.item = dict(item)
        self._armed = bool(armed)
        self._balance = int(balance or 0)
        owned = bool(item.get("owned"))
        equipped = bool(item.get("equipped"))
        price = int(item.get("price") or 1000)
        self._image.color = ((1, 1, 1, 1) if owned or self._armed
                             else (0.5, 0.5, 0.5, 0.75))
        if equipped:
            self._status.text = "EQUIPPED"
            self._status.color = theme.GOLD
            self.set_border(theme.GOLD)
            self.set_colour(theme.PANEL_2)
        elif owned:
            self._status.text = "TAP TO EQUIP"
            self._status.color = theme.MUTED
            self.set_border(theme.GOLD_DIM)
            self.set_colour(theme.BG_SOFT)
        elif item.get("unlock_type") == "quest":
            self._status.text = "QUEST REWARD"
            self._status.color = theme.MUTED
            self.set_border(theme.LINE)
            self.set_colour(theme.BG_SOFT)
        elif self._armed:
            self._status.text = f"TAP AGAIN: {price} GOLD"
            self._status.color = theme.GOLD
            self.set_border(theme.GOLD)
            self.set_colour(theme.PANEL_2)
        elif self._balance < price:
            self._status.text = f"{price} GOLD  \u00b7  NEED {price - self._balance}"
            self._status.color = theme.DIM
            self.set_border(theme.LINE)
            self.set_colour(theme.BG_SOFT)
        else:
            self._status.text = f"{price} GOLD"
            self._status.color = theme.GOLD
            self.set_border(theme.LINE)
            self.set_colour(theme.BG_SOFT)

    def press_look(self):
        self.set_colour(theme.PANEL_3)

    def rest_look(self):
        self.update(self.item, self._armed, self._balance)

    def tap_action(self):
        if self.on_tap:
            self.on_tap(self.item)


class CardbacksScreen(BaseScreen):
    heading = "Card Backs"
    back_target = "store"

    def __init__(self, nav=None, **kwargs):
        self._armed = ""
        self._status = ""
        self._cells: dict[str, CardbackCell] = {}
        self._equipped_line = None
        self._status_label = None
        super().__init__(nav=nav, **kwargs)

    def build(self) -> None:
        self._cells = {}
        rows = data.cardbacks()
        self.section("CARD BACKS")
        self._equipped_line = Label(text="", size=theme.FONT_SMALL,
                                    colour=theme.MUTED, size_hint_y=None,
                                    height=dp(20), shorten=True)
        self.body.add_widget(self._equipped_line)
        self._status_label = Label(text="", size=theme.FONT_MICRO,
                                   colour=theme.MUTED, size_hint_y=None,
                                   height=dp(18), shorten=True)
        self.body.add_widget(self._status_label)

        grid = GridLayout(cols=2, spacing=dp(8), size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))
        balance = data.currency()
        for item in rows:
            cell = CardbackCell(item, on_tap=self._tap_cardback)
            cell.update(item, item["id"] == self._armed, balance)
            self._cells[item["id"]] = cell
            grid.add_widget(cell)
        self.body.add_widget(grid)
        self._paint_header(rows)

    def on_enter(self, *args):
        super().on_enter(*args)
        self._armed = ""
        self._status = ""
        self._refresh_cells(animate_currency=False)

    # ── state ───────────────────────────────────────────────────────────────
    def _refresh_cells(self, animate_currency: bool = True) -> None:
        if animate_currency:
            # Start the gold count-up and its spark before the cells change.
            self.set_currency(data.currency())
        rows = data.cardbacks()
        balance = data.currency()
        for item in rows:
            cell = self._cells.get(item["id"])
            if cell is not None:
                cell.update(item, item["id"] == self._armed, balance)
        self._paint_header(rows)

    def _paint_header(self, rows) -> None:
        rows = list(rows)
        owned = sum(1 for row in rows if row.get("owned"))
        equipped = next((row for row in rows if row.get("equipped")), None)
        name = (equipped or {}).get("name") or "Default Cardback"
        if self._equipped_line is not None:
            self._equipped_line.text = (f"{owned} of {len(rows)} owned"
                                        f"  \u00b7  Equipped: {name}")
        if self._status_label is not None:
            self._status_label.text = self._status or (
                "Tap an owned card back to equip it. "
                "Tap a locked one twice to buy it.")
            self._status_label.color = theme.GOLD if self._status else theme.MUTED

    def _tap_cardback(self, item: dict) -> None:
        cardback_id = str(item.get("id") or "")
        if not cardback_id:
            return
        fresh = next((row for row in data.cardbacks()
                      if row["id"] == cardback_id), None)
        if fresh is None:
            return
        if fresh.get("equipped"):
            self._armed = ""
            self._status = f"{fresh['name']} is already equipped."
            self._refresh_cells(animate_currency=False)
            return
        if fresh.get("owned"):
            self._armed = ""
            result = data.equip_cardback(cardback_id)
            if result.get("error"):
                self._status = str(result["error"])
            else:
                self._status = f"{fresh['name']} equipped."
            self._refresh_cells(animate_currency=False)
            return
        if fresh.get("unlock_type") != "store":
            self._armed = ""
            desc = fresh.get("description") or "Complete a quest to unlock it."
            self._status = f"{fresh['name']}: {desc}"
            self._refresh_cells(animate_currency=False)
            return
        if self._armed != cardback_id:
            self._armed = cardback_id
            self._status = (f"Tap {fresh['name']} again to buy it for "
                            f"{fresh['price']} gold.")
            self._refresh_cells(animate_currency=False)
            return
        self._armed = ""
        result = data.buy_cardback(cardback_id)
        if result.get("error"):
            self._status = str(result["error"])
            self._refresh_cells(animate_currency=False)
        else:
            self._status = (f"Bought {fresh['name']} for {fresh['price']} gold "
                            f"and equipped it. {result['balance']} gold left.")
            self._refresh_cells(animate_currency=True)
