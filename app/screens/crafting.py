"""Crafting: spend materials on gifts for the Heroines.

Shows the material counts, the 15 recipes grouped by tier, a colour swap and
the gifts held for dismantling. All rules come from the shared engine module
through ``app.data``; nothing is decided in this screen.
"""

from __future__ import annotations

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.spinner import Spinner

from app import data, haptics, theme
from app.kit import Chip, Label, ListRow, PrimaryButton, Section
from app.screens.base import BaseScreen

COLOURS = ("white", "black", "pink", "green", "blue")
COLOUR_NAMES = {
    "white": "White",
    "black": "Black",
    "pink": "Pink",
    "green": "Green",
    "blue": "Blue",
}


class CraftingScreen(BaseScreen):
    heading = "Crafting"

    def __init__(self, nav=None, **kwargs):
        self._notice = ""
        self._swap_source = 0
        self._swap_target = 1
        super().__init__(nav=nav, **kwargs)

    def on_enter(self, *args):
        super().on_enter(*args)
        self._refresh(keep_scroll=False)

    def _refresh(self, keep_scroll: bool = True) -> None:
        scroll = self.body.parent
        keep = None
        if keep_scroll and scroll is not None and hasattr(scroll, "scroll_y"):
            keep = scroll.scroll_y
        self.body.clear_widgets()
        self.build()
        if keep is not None:
            scroll.scroll_y = keep
            from kivy.clock import Clock
            Clock.schedule_once(lambda *_: setattr(scroll, "scroll_y", keep), 0)

    # ── build ───────────────────────────────────────────────────────────────

    def build(self) -> None:
        state = data.crafting_state()
        self._build_materials(state)
        if self._notice:
            self.body.add_widget(Label(
                text=self._notice, size=theme.FONT_SMALL, colour=theme.GOLD,
                size_hint_y=None, height=dp(22), shorten=True))
            self._notice = ""
        self.body.add_widget(Label(
            text="Spend materials on gifts. Higher tiers need more materials.",
            size=theme.FONT_SMALL, colour=theme.MUTED,
            size_hint_y=None, height=dp(22), shorten=True))

        tiers = {t["tier"]: t for t in state.get("tiers") or []}
        recipes = state.get("recipes") or []
        for tier in (1, 2, 3):
            rows = [r for r in recipes if r["tier"] == tier]
            if not rows:
                continue
            info = tiers.get(tier) or {}
            if info.get("unlocked"):
                self.body.add_widget(Section(text=f"TIER {tier}"))
            else:
                lock = info.get("lock_text") or f"Tier {tier} locked"
                self.body.add_widget(Section(text=f"TIER {tier}  \u00b7  {lock}"))
            for recipe in rows:
                self.body.add_widget(self._recipe_row(recipe))

        self._build_swap(state)
        self._build_held_gifts(state)

    def _build_materials(self, state: dict) -> None:
        self.body.add_widget(Section(text="MATERIALS"))
        row = BoxLayout(orientation="horizontal", size_hint_y=None,
                        height=dp(78), spacing=dp(4))
        for material in state.get("materials") or []:
            cell = BoxLayout(orientation="vertical", spacing=dp(2))
            icon = material.get("icon") or ""
            if icon:
                cell.add_widget(Image(source=icon, allow_stretch=True,
                                      keep_ratio=True, size_hint_y=0.66))
            cell.add_widget(Label(
                text=f"{material.get('short') or material.get('name')}\n{material.get('count', 0)}",
                size=theme.FONT_MICRO,
                colour=theme.TEXT if material.get("count") else theme.MUTED,
                halign="center", valign="middle",
                size_hint_y=0.34 if icon else 1.0))
            row.add_widget(cell)
        self.body.add_widget(row)

    def _recipe_row(self, recipe: dict) -> ListRow:
        ok = bool(recipe.get("ok"))
        unlocked = bool(recipe.get("unlocked"))
        colour = COLOUR_NAMES.get(recipe.get("colour"), str(recipe.get("colour", "")).title())
        cost = f"{recipe.get('base_cost', 0)} Base + {recipe.get('colour_cost', 0)} {colour}"
        if not unlocked and recipe.get("lock_text"):
            subtitle = recipe["lock_text"]
        elif not ok and recipe.get("reason"):
            subtitle = f"{cost}  \u00b7  {recipe['reason']}"
        else:
            subtitle = cost
        chips = []
        if recipe.get("held"):
            chips.append(f"Held {recipe['held']}")
        chips.append("CRAFT" if ok else ("Locked" if not unlocked else "Need more"))
        row = ListRow(
            title=recipe["name"],
            subtitle=subtitle,
            chips=chips,
            colour=theme.PANEL_2 if ok else theme.BG_SOFT,
            border=theme.GOLD_DIM if ok else theme.LINE,
            on_tap=(lambda _row, gift_id=recipe["id"]: self._do_craft(gift_id, 1)) if ok else None,
        )
        if ok:
            row.set_icon(recipe.get("icon") or "", size=22)
            # Hold the row to craft the most you can afford.
            row.long_press_action = lambda gift_id=recipe["id"]: self._craft_max(gift_id)
        return row

    def _build_swap(self, state: dict) -> None:
        src = COLOURS[self._swap_source % len(COLOURS)]
        tgt = COLOURS[self._swap_target % len(COLOURS)]
        self.body.add_widget(Section(text="COLOUR SWAP  \u00b7  2 FOR 1"))
        row = BoxLayout(orientation="horizontal", size_hint_y=None,
                        height=dp(46), spacing=dp(6))
        row.add_widget(self._swap_spinner("FROM", "source", src, tgt))
        row.add_widget(self._swap_spinner("TO", "target", tgt, src))
        self.body.add_widget(row)
        self.body.add_widget(PrimaryButton(
            text=f"SWAP 2 {COLOUR_NAMES[src].upper()} FOR 1 {COLOUR_NAMES[tgt].upper()}",
            height=dp(46),
            on_tap=lambda _b: self._do_swap()))

    def _build_held_gifts(self, state: dict) -> None:
        self.body.add_widget(Section(text="GIFTS HELD  \u00b7  TAP TO DISMANTLE"))
        gifts = state.get("gifts") or []
        if not gifts:
            self.body.add_widget(Label(
                text="No gifts to dismantle. Crafted and won gifts appear here.",
                size=theme.FONT_SMALL, colour=theme.DIM,
                size_hint_y=None, height=dp(28)))
            return
        for gift in gifts:
            colour = COLOUR_NAMES.get(gift.get("colour"), str(gift.get("colour", "")).title())
            subtitle = (f"x{gift.get('quantity', 0)}  \u00b7  Tier {gift.get('tier')}: "
                        f"returns {gift.get('base_return', 0)} Base + "
                        f"{gift.get('colour_return', 0)} {colour}")
            row = ListRow(
                title=gift["name"],
                subtitle=subtitle,
                chips=["DISMANTLE"],
                on_tap=lambda _row, gift_id=gift["id"]: self._do_dismantle(gift_id, 1),
            )
            row.long_press_action = lambda gift_id=gift["id"]: self._do_dismantle(
                gift_id, self._gift_owned(gift_id))
            self.body.add_widget(row)

    def _gift_owned(self, gift_id: str) -> int:
        state = data.crafting_state()
        for gift in state.get("gifts") or []:
            if gift["id"] == gift_id:
                return max(1, int(gift.get("quantity") or 1))
        return 1

    # ── actions ─────────────────────────────────────────────────────────────

    def _do_craft(self, gift_id: str, quantity: int) -> None:
        haptics.tap()
        result = data.craft_gift(gift_id, quantity) or {}
        if result.get("ok"):
            self._notice = f"Crafted {quantity} x {self._recipe_name(gift_id)}."
        else:
            self._notice = str(result.get("reason") or "Cannot craft.")
        self._refresh()

    def _craft_max(self, gift_id: str) -> None:
        state = data.crafting_state()
        recipe = next((r for r in state.get("recipes") or [] if r["id"] == gift_id), None)
        quantity = max(1, int((recipe or {}).get("max") or 1))
        self._do_craft(gift_id, quantity)

    def _recipe_name(self, gift_id: str) -> str:
        state = data.crafting_state()
        recipe = next((r for r in state.get("recipes") or [] if r["id"] == gift_id), None)
        return recipe["name"] if recipe else gift_id

    def _swap_spinner(self, prefix: str, which: str, current: str, other: str):
        values = [COLOUR_NAMES[c] for c in COLOURS if c != other]
        spinner = Spinner(
            text=f"{prefix}: {COLOUR_NAMES[current]}",
            values=values,
            size_hint=(1, None),
            height=dp(44),
            font_size=dp(theme.FONT_BODY),
            background_normal="",
            background_color=theme.PANEL_2,
            color=theme.TEXT,
        )

        def _picked(_spinner, text):
            for colour in COLOURS:
                if COLOUR_NAMES[colour] == text:
                    self._set_swap(which, colour)
                    return

        spinner.bind(text=_picked)
        return spinner

    def _set_swap(self, which: str, colour: str) -> None:
        if colour == getattr(self, f"_swap_{which}"):
            return
        haptics.tap()
        setattr(self, f"_swap_{which}", colour)
        Clock.schedule_once(lambda *_: self._refresh(), 0)

    def _do_swap(self) -> None:
        haptics.tap()
        src = COLOURS[self._swap_source % len(COLOURS)]
        tgt = COLOURS[self._swap_target % len(COLOURS)]
        result = data.swap_materials(src, tgt, 1) or {}
        if result.get("ok"):
            self._notice = (f"Swapped 2 {COLOUR_NAMES[src]} for 1 {COLOUR_NAMES[tgt]}.")
        else:
            self._notice = str(result.get("reason") or "Cannot swap.")
        self._refresh()

    def _do_dismantle(self, gift_id: str, quantity: int) -> None:
        haptics.tap()
        result = data.dismantle_gift(gift_id, max(1, int(quantity))) or {}
        if result.get("ok"):
            text = ""
            try:
                import crafting
                text = crafting.format_roll(result.get("gained") or {})
            except Exception:
                text = ""
            self._notice = f"Dismantled {quantity}. {text}".strip()
        else:
            self._notice = str(result.get("reason") or "Cannot dismantle.")
        self._refresh()
