"""Quests: what to do next, how far along it is, and what it pays.

One row per quest: name, description, progress and reward. Finished quests are
marked. Nothing here claims a reward yet; the rules pay those out.
"""

from __future__ import annotations

from kivy.metrics import dp

from app import data, theme
from app.kit import Label, ListRow, Panel
from app.screens.base import BaseScreen


class QuestsScreen(BaseScreen):
    heading = "Quests"

    def build(self) -> None:
        quests = data.quests()
        daily = quests["daily"]
        repeatable = quests["repeatable"]
        milestones = quests["milestones"]

        self.section(f"TODAY  {sum(1 for q in daily if q['done'])} OF {len(daily)} DONE")

        for quest in daily:
            self.body.add_widget(self._row(quest))

        self.section("REPEATABLE SLOTS")
        for quest in repeatable:
            self.body.add_widget(self._row(quest))

        open_milestones = [quest for quest in milestones if not quest["done"]]
        self.section(f"MILESTONES  {len(milestones) - len(open_milestones)} OF {len(milestones)} DONE")
        if not open_milestones:
            panel = Panel(size_hint_y=None, height=dp(56))
            panel.add_widget(Label(text="Every milestone is done. Well played.",
                                   size=theme.FONT_SMALL, colour=theme.GOLD))
            self.body.add_widget(panel)
        for quest in open_milestones[:12]:
            self.body.add_widget(self._row(quest))
        if len(open_milestones) > 12:
            self.body.add_widget(Label(
                text=f"{len(open_milestones) - 12} more milestones to go.",
                size=theme.FONT_SMALL, colour=theme.DIM, size_hint_y=None,
                height=dp(24)))

    def _row(self, quest: dict) -> ListRow:
        claimed = bool(quest.get("claimed"))
        ready = bool(quest["done"]) and not claimed
        if claimed:
            state = "Claimed"
        elif quest["done"]:
            state = "Claim"
        else:
            state = f"{quest['current']}/{quest['target']}"
        chips = [state]
        if quest["reward"]:
            chips.append(f"+{quest['reward']}")
        elif quest.get("reward_type") == "gift":
            chips.append("Gift")
        return ListRow(
            title=quest["name"],
            subtitle=quest["description"],
            chips=chips,
            colour=theme.PANEL_2 if ready else theme.BG_SOFT,
            border=theme.GOLD_DIM if ready else theme.LINE,
            on_tap=(lambda _row, quest=quest: self._claim(quest)) if ready else None,
        )

    def _claim(self, quest: dict) -> None:
        """Take a finished quest's reward, then redraw the list."""
        if quest.get("claimed"):
            return
        result = data.claim(quest) or {}
        self.body.clear_widgets()
        self.build()
        self.set_currency(data.currency())
        if result.get("error"):
            self.section(str(result["error"]))
