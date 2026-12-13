"""Journey HUD button.

The Journey is announced on a circular button that is the same medallion the
Deck Power system already uses (``DeckPowerEmblem``): ring disc, inset backdrop,
symbol art. It sits directly above the Deck Power button in the bottom-left
corner -- right of the deck pile -- by reading that button's live rect, so it
rides along when the pile is redrawn.

The ring carries the state: red while locked, green once the race is live, amber
once claimed. A short pill under the medallion carries the countdown/progress.
Clicking it opens the full Journey text and both players' progress in the shared
information-table modal, because small white text over the board art was hard to
read.

Deliberately self-contained: nothing here needs a hook in ``card_game.py`` beyond
``JourneyChip.attach(screen)``, because it reads the live ``GameContext`` on a
light poll instead of subscribing to engine events.
"""

import os
import textwrap

import game_assets
import journey_loader
import journey_tracker

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, RoundedRectangle
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.label import Label

from game.ui.deck_power_icon import DeckPowerEmblem
from game.ui.layout_config import JOURNEY_CHIP_LAYOUT

_LABEL_FONT = "Neuton-Regular.ttf"
_BOLD_FONT = "Neuton-Bold.ttf"


def _font(name):
    try:
        return game_assets.font_path(name)
    except Exception:
        return name


def _art(rel_name):
    """Absolute path for a card art file, or None when it is not installed."""
    if not rel_name:
        return None
    try:
        path = game_assets.card_art_path(rel_name)
    except Exception:
        return None
    return path if os.path.exists(path) else None


def _discard(parent, widget):
    try:
        if widget in parent.children:
            parent.remove_widget(widget)
    except Exception:
        pass


class JourneyEmblem(DeckPowerEmblem):
    """The Deck Power medallion, driven by Journey state instead of readiness.

    Reusing ``DeckPowerEmblem`` keeps one implementation of the circular button
    (ring disc, inset backdrop, symbol art, hit area). Only the colour story
    differs, and the base class already leaves its colours in plain ``Color``
    instructions, so the state is a three-way recolour.
    """

    STATES = {
        "locked": {
            "ring": (0.85, 0.22, 0.28, 0.95),
            "backdrop": (0.22, 0.08, 0.12, 0.94),
            "symbol": 0.85,
        },
        "live": {
            "ring": (0.35, 0.85, 0.45, 0.95),
            "backdrop": (0.08, 0.18, 0.11, 0.94),
            "symbol": 1.0,
        },
        "claimed": {
            "ring": (0.95, 0.76, 0.28, 0.95),
            "backdrop": (0.22, 0.16, 0.05, 0.94),
            "symbol": 0.8,
        },
    }

    def __init__(self, symbol_path=None, **kwargs):
        super().__init__(**kwargs)
        self._state = None
        self._symbol_path = symbol_path or ""
        self.symbol.source = self._symbol_path
        if self._symbol_path:
            self.symbol.reload()
        # `_ready` was latched by the base constructor; the medallion is now
        # state-driven, so never let the base's ready/spent pair recolour it.
        self._ready = None
        self.set_state("locked")

    def set_state(self, state):
        state = state if state in self.STATES else "locked"
        if state == self._state:
            return
        self._state = state
        entry = self.STATES[state]
        self._ring_color.rgba = entry["ring"]
        self._backdrop_color.rgba = entry["backdrop"]
        self.symbol.opacity = entry["symbol"]

    def set_ready(self, ready):
        """Inert: Journey styling is state-based, not ready/spent."""
        return None


class JourneyChip(BoxLayout):
    """Journey button + countdown pill. Create with :meth:`attach`."""

    REFRESH_INTERVAL = 0.4

    def __init__(self, screen, **kwargs):
        super().__init__(orientation="vertical", spacing=2, size_hint=(None, None), **kwargs)
        self.screen = screen
        self._event = None
        self._last_hidden = None
        self._fx_seen = None
        self._fx_primed = False

        cfg = JOURNEY_CHIP_LAYOUT
        side = cfg.get("emblem_px", 55)
        # Same sizes as the button this one sits above (see OVERLAY_INDICATOR_CONFIG).
        self.emblem = JourneyEmblem(
            side=side,
            border=max(2, int(round(side * 0.055))),
            symbol_scale=cfg.get("symbol_scale", 0.74),
            symbol_path=_art(cfg.get("chip_icon", "flats/pngs/Journey_Chip.png")),
            size_hint=(None, None),
        )
        self.emblem.bind(on_release=self.open_info)
        self.add_widget(self.emblem)

        self.badge = Label(
            text="",
            size_hint=(1, None),
            height=cfg.get("badge_height_px", 16),
            font_name=_font(_BOLD_FONT),
            font_size=cfg.get("font_size_badge", "12sp"),
            color=(0.97, 0.95, 1, 1),
            halign="center",
            valign="middle",
        )
        self.badge.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        with self.badge.canvas.before:
            self._badge_fill = Color(0.06, 0.05, 0.09, 0.82)
            self._badge_rect = RoundedRectangle(
                radius=[5], pos=self.badge.pos, size=self.badge.size
            )
        self.badge.bind(pos=self._sync_badge, size=self._sync_badge)

        self.add_widget(self.badge)
        self._resize(side)
        self.pos_hint = dict(cfg.get("pos_hint", {"x": 0.02, "y": 0.30}))

        self._refresh()
        self._event = Clock.schedule_interval(
            lambda _dt: self._refresh(), self.REFRESH_INTERVAL
        )

    # ------------------------------------------------------------------
    #  Public API
    # ------------------------------------------------------------------

    @classmethod
    def attach(cls, screen, parent=None):
        """Mount (or remount) the button on ``screen``.

        Safe to call again after a match rebuild: any previous chip is detached
        first, so ``_rebuild_game_context()`` cannot stack duplicates.
        """
        parent = parent if parent is not None else getattr(screen, "layout", None)
        if parent is None:
            return None

        previous = getattr(screen, "_journey_chip", None)
        if previous is not None:
            try:
                previous.detach()
            except Exception:
                pass

        chip = cls(screen)
        screen._journey_chip = chip
        try:
            parent.add_widget(chip)
        except Exception:
            return None
        return chip

    def detach(self):
        """Stop polling and leave the widget tree."""
        if self._event is not None:
            try:
                self._event.cancel()
            except Exception:
                pass
            self._event = None
        parent = getattr(self, "parent", None)
        if parent is not None:
            try:
                parent.remove_widget(self)
            except Exception:
                pass

    def open_info(self, *_args):
        """Open the current Journey in the shared information-table modal."""
        tracker = self._tracker()
        if tracker is None:
            return
        modals = getattr(self.screen, "modals", None)
        opener = getattr(modals, "toggle_information_table_modal", None)
        if opener is None:
            return

        ctx = self._ctx()
        key, rival = self._keys(ctx)
        turn = getattr(ctx, "CurrentTurn", 0)
        title = self._journey_name(tracker) if self._revealed(tracker) else "Journey"
        opener(self._modal_lines(tracker, key, rival, turn), title)

    # ------------------------------------------------------------------
    #  Placement
    # ------------------------------------------------------------------

    def _resize(self, side):
        badge_h = JOURNEY_CHIP_LAYOUT.get("badge_height_px", 16)
        self.width = max(side, JOURNEY_CHIP_LAYOUT.get("min_width_px", 62))
        self.height = side + badge_h + self.spacing
        self.emblem.size = (side, side)

    def _anchor_rect(self):
        """The Deck Power button's rect, in this widget's parent coordinates."""
        parent = self.parent
        base = getattr(self.screen, "_deck_power_emblem", None)
        if parent is None or base is None or base.parent is None:
            return None
        try:
            window_x, window_y = base.to_window(base.x, base.y)
            x, y = parent.to_widget(window_x, window_y)
        except Exception:
            return None
        return x, y, base.width, base.height

    def _follow_deck_power(self):
        """Sit directly on top of the Deck Power button. True when pinned."""
        rect = self._anchor_rect()
        if rect is None:
            return False
        x, y, width, height = rect
        # Match the button above's on-screen size instead of the raw config
        # value, so both medallions stay identical at any window size.
        if width > 0 and abs(self.emblem.width - width) > 0.5:
            self._resize(width)
            self.emblem._border = max(2, width * 0.055)
            self.emblem._sync_shapes()
        # Drop the pos_hint fallback once a real anchor exists, otherwise the
        # parent's next do_layout would snap the chip back to the hint.
        if self.pos_hint:
            self.pos_hint = {}
        self.x = x + (width - self.width) / 2.0
        self.y = y + height + JOURNEY_CHIP_LAYOUT.get("anchor_gap_px", 8)
        return True

    def _sync_badge(self, *_args):
        self._badge_rect.pos = self.badge.pos
        self._badge_rect.size = self.badge.size

    # ------------------------------------------------------------------
    #  Refresh
    # ------------------------------------------------------------------

    def _ctx(self):
        return getattr(self.screen, "game_context", None)

    def _tracker(self):
        ctx = self._ctx()
        tracker = getattr(ctx, "journey", None) if ctx is not None else None
        if tracker is None or not getattr(tracker, "enabled", False) or not tracker.journey:
            return None
        return tracker

    def _keys(self, ctx):
        local = getattr(ctx, "current_player", None) if ctx is not None else None
        key = journey_tracker.player_key(local) if local is not None else "USER"
        return key, ("OP" if key == "USER" else "USER")

    def _journey_name(self, tracker):
        return tracker.journey.get("name", "Journey")

    def _revealed(self, tracker):
        """Whether the Journey's contents may be shown yet.

        Nothing but the countdown is public until the race goes live: the
        objectives and the prize menu are the point of the reveal.
        """
        return bool(tracker.active or tracker.completed_by)

    def _refresh(self):
        tracker = self._tracker()
        if tracker is None:
            self._hide()
            return

        self._show()
        self._follow_deck_power()
        self._watch_claim(tracker)

        ctx = self._ctx()
        turn = getattr(ctx, "CurrentTurn", 0)
        key, _rival = self._keys(ctx)

        if tracker.completed_by:
            self.emblem.set_state("claimed")
            self.badge.text = "claimed"
        elif not tracker.active:
            remaining = tracker.turns_until_unlock(turn)
            self.emblem.set_state("locked")
            self.badge.text = "locking" if not remaining else f"in {remaining}"
        else:
            self.emblem.set_state("live")
            self.badge.text = self._compact_progress(tracker, key)

    def _compact_progress(self, tracker, key):
        counts = tracker.progress.get(key) or []
        objectives = tracker.journey.get("objectives", [])
        done = sum(
            1
            for current, objective in zip(counts, objectives)
            if current >= objective["count"]
        )
        return f"{done}/{len(objectives)}"

    # ------------------------------------------------------------------
    #  Claim burst
    # ------------------------------------------------------------------

    def _watch_claim(self, tracker):
        """Burst Journey_Claim.png over the button once, when a claim lands."""
        claimed = tracker.completed_by
        if not self._fx_primed:
            # First look at this tracker: adopt its state, so remounting onto a
            # Journey that is already claimed does not replay the burst.
            self._fx_primed = True
            self._fx_seen = claimed or None
            return
        if not claimed:
            self._fx_seen = None
            return
        if claimed != self._fx_seen:
            self._fx_seen = claimed
            self._play_claim_fx()

    def _play_claim_fx(self):
        parent = self.parent
        cfg = JOURNEY_CHIP_LAYOUT.get("claim_fx") or {}
        path = _art(cfg.get("source", "flats/pngs/Journey_Claim.png"))
        if parent is None or not path:
            return

        side = cfg.get("size_px", 190)
        centre_x = self.center_x
        centre_y = self.y + self.height / 2.0
        try:
            fx = Image(
                source=path,
                size_hint=(None, None),
                size=(side, side),
                pos=(centre_x - side / 2.0, centre_y - side / 2.0),
                opacity=0,
            )
            parent.add_widget(fx)
        except Exception:
            return

        duration = cfg.get("duration_seconds", 0.9)
        grown = side * 1.15
        burst = side * 1.5
        anim = (
            Animation(
                opacity=0.95,
                size=(grown, grown),
                pos=(centre_x - grown / 2.0, centre_y - grown / 2.0),
                duration=duration * 0.35,
                t="out_quad",
            )
            + Animation(
                opacity=0,
                size=(burst, burst),
                pos=(centre_x - burst / 2.0, centre_y - burst / 2.0),
                duration=duration * 0.65,
                t="in_quad",
            )
        )
        anim.bind(on_complete=lambda *_: _discard(parent, fx))
        anim.start(fx)

    # ------------------------------------------------------------------
    #  Modal content
    # ------------------------------------------------------------------

    def _progress_summary(self, tracker, key):
        counts = tracker.progress.get(key) or []
        rows = []
        for index, objective in enumerate(tracker.journey.get("objectives", [])):
            current = counts[index] if index < len(counts) else 0
            needed = objective["count"]
            kind = objective["kind"]
            if kind in ("PLAY_TYPE", "USED_TYPE"):
                verb = "play" if kind == "PLAY_TYPE" else "use"
                noun = str(objective.get("card_type", "")).title()
                rows.append(f"{verb} {current}/{needed} {noun}")
            elif kind == "TURN_PLAYS":
                rows.append(f"{current}/{needed} in one turn")
            elif kind == "PLAY_TOTAL":
                rows.append(f"{current}/{needed} cards")
            elif kind == "USED_TOTAL":
                rows.append(f"{current}/{needed} to Used")
            elif kind == "DRAW_TOTAL":
                rows.append(f"{current}/{needed} drawn")
            else:
                rows.append(f"{current}/{needed}")
        return ", ".join(rows) if rows else "no objectives"

    def _prize_lines(self, tracker, key):
        """The prize menu this seat would be offered on a claim, as modal lines."""
        offers = tracker.preview_offers(key)
        if not offers:
            return []
        lines = ["----PRIZE----"]
        for index, reward_id in enumerate(offers, 1):
            text = journey_loader.text_of_reward(reward_id) or reward_id
            wrapped = textwrap.wrap(text, 42) or [""]
            prefix = f"{index}. "
            lines.append(prefix + wrapped[0])
            lines.extend(" " * len(prefix) + part for part in wrapped[1:])
        if len(offers) > 1:
            lines.append("Pick one when you claim it.")
        return lines

    def _locked_lines(self, tracker, turn):
        """What a locked Journey shows: the countdown, and nothing else."""
        remaining = tracker.turns_until_unlock(turn)
        when = f"Unlocks in {remaining} turn(s)." if remaining else "Unlocks next turn."
        lines = list(textwrap.wrap(
            "Objectives, prizes and progress are hidden until it unlocks.", 46,
        ))
        lines.append(when)
        return lines

    def _modal_lines(self, tracker, key, rival, turn):
        """Body lines for toggle_information_table_modal (plain text only)."""
        if not self._revealed(tracker):
            return self._locked_lines(tracker, turn)

        journey = tracker.journey
        lines = list(
            textwrap.wrap(" ".join(str(journey.get("text", "")).split()), 46) or [""]
        )

        # What the claim is worth: the same menu the reward modal will offer.
        if not tracker.completed_by:
            lines.extend(self._prize_lines(tracker, key))

        lines.append("----PROGRESS----")
        lines.append(f"You: {self._progress_summary(tracker, key)}")
        lines.append(f"Rival: {self._progress_summary(tracker, rival)}")

        lines.append("----TIMING----")
        if tracker.completed_by:
            who = "you" if tracker.completed_by == key else "your rival"
            lines.append(f"Claimed by {who}.")
            wait = tracker.turns_until_next(turn)
            if wait is None:
                lines.append("The next Journey is being drawn.")
            else:
                lines.append(f"Next Journey in {wait} turn(s).")
        elif not tracker.active:
            remaining = tracker.turns_until_unlock(turn)
            lines.append(f"Unlocks in {remaining} turn(s); progress counts from then.")
        else:
            lines.append("First to finish claims it.")
            lines.append("Prize lands at the start of the claimer's next turn.")
        return lines

    # ------------------------------------------------------------------
    #  Visibility
    # ------------------------------------------------------------------

    def _hide(self):
        if self._last_hidden is True:
            return
        self._last_hidden = True
        self.opacity = 0
        self.disabled = True
        # Opacity does not remove the hit area, so the button is disabled too.
        self.emblem.disabled = True

    def _show(self):
        if self._last_hidden is False:
            return
        self._last_hidden = False
        self.opacity = 1
        self.disabled = False
        self.emblem.disabled = False
