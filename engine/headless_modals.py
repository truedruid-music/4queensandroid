"""Headless replacement for the desktop modal helper.

The rules call ``GameContext.modals`` for every prompt: "choose a mana colour",
"pick two cards", "show this message". On the desktop that is a Kivy popup. On a
phone it is a sheet. In a test it must be nothing at all.

This module gives the rules an object with the same method names, and a policy
for each one:

- Messages and popups: dropped, but kept in ``log`` so a test can read them.
- Choices: the first option is taken unless ``auto`` says otherwise, and the
  callback fires at once.
- Card picks: the first N cards are taken.

``install()`` must run BEFORE any rule module is imported. It puts this module in
``sys.modules["modal_example"]``, so ``from modal_example import Modal_Helper``
finds it, and it stubs the other widget-heavy imports (``kivy.core.window``,
``click_effect_burst``, ``sfx``). No Kivy window is ever created.

Nothing here changes the rules. The engine files stay identical to the desktop
repo, which is what keeps ``tools/sync_engine.py`` useful.
"""

from __future__ import annotations

import re
import sys
import threading
import types
from typing import Any, Callable, Iterable


# The card or deck power whose effect is running right now. Every prompt sent
# to the app carries its source, so the sheet can say which card asked.
_SOURCE_STATE = threading.local()


def _source_stack() -> list:
    stack = getattr(_SOURCE_STATE, "stack", None)
    if stack is None:
        stack = []
        _SOURCE_STATE.stack = stack
    return stack


def current_source() -> dict[str, Any] | None:
    stack = getattr(_SOURCE_STATE, "stack", None)
    return dict(stack[-1]) if stack else None


def _owner_name(card) -> str:
    owner = getattr(card, "owner", None)
    if owner is None and isinstance(card, dict):
        owner = card.get("owner")
    if isinstance(owner, str):
        return owner
    return str(getattr(owner, "name", "") or "")


def _card_source(card=None, *_args, **_kwargs) -> dict[str, Any] | None:
    if card is None:
        return None
    kind = getattr(getattr(card, "card_type", None), "name", "")
    if isinstance(card, dict):
        kind = kind or str(card.get("type") or "")
    return {
        "name": str(getattr(card, "name", "") or (card.get("name", "") if isinstance(card, dict) else "") or "Card"),
        "number": int(getattr(card, "card_number", 0) or 0),
        "type": str(kind or ""),
        "owner": _owner_name(card),
    }


def _deck_power_source(ctx=None, player=None, opponent=None, effect=None, *_args, **_kwargs) -> dict[str, Any] | None:
    effect = effect or {}
    kind = str(effect.get("kind") or "deck_power")
    name = (effect.get("name") or effect.get("display_name")
            or effect.get("title") or getattr(player, "deck_power", "") or kind)
    return {
        "name": str(name).replace("_", " ").title(),
        "number": 0,
        "type": "DECK POWER",
        "owner": str(getattr(player, "name", "") or ""),
    }


def _wrap_source(module, attr: str, source_fn) -> None:
    fn = getattr(module, attr, None)
    if fn is None or getattr(fn, "_fq_source_tracked", False):
        return

    def tracked(*args, **kwargs):
        source = source_fn(*args, **kwargs)
        stack = _source_stack()
        pushed = source is not None
        if pushed:
            stack.append(source)
        try:
            return fn(*args, **kwargs)
        finally:
            if pushed:
                if stack and stack[-1] is source:
                    stack.pop()
                elif source in stack:
                    stack.remove(source)

    tracked._fq_source_tracked = True
    tracked.__name__ = getattr(fn, "__name__", attr)
    setattr(module, attr, tracked)


def install_source_tracking() -> None:
    """Wrap the rule entry points so each prompt knows its card.

    The rule files stay untouched; the wrappers live here and only add a
    stack frame around the existing functions.
    """
    import game.effects.dispatcher as dispatcher
    import ai_dispatcher
    from game.effects import deck_power_effects

    _wrap_source(dispatcher, "process_card_logic", _card_source)
    _wrap_source(dispatcher, "process_activation_logic", _card_source)
    _wrap_source(ai_dispatcher, "run_ai_card_logic", _card_source)
    _wrap_source(deck_power_effects, "resolve_deck_power", _deck_power_source)


def _optional_pick(kwargs: dict[str, Any], message: Any) -> bool:
    if kwargs.get("mayDecision") or kwargs.get("may_choice") or kwargs.get("mayChoice"):
        return True
    return bool(re.search(r"\bup\s+to\b", str(message or ""), re.IGNORECASE))


class HeadlessModals:
    """Same method names as ``Modal_Helper``, no widgets."""

    # The real helper is a single shared object; the rules read this flag.
    IsModalOpen = False

    # The rules create their own ``Modal_Helper()`` in a few places (player.py
    # cost prompts, for example). One shared instance makes those prompts reach
    # the same answer hook the match uses.
    _shared: "HeadlessModals | None" = None

    def __new__(cls):
        if cls._shared is None:
            cls._shared = super().__new__(cls)
        return cls._shared

    def __init__(self) -> None:
        if getattr(self, "_ready", False):
            return
        self._ready = True
        self.log: list[str] = []
        self.prompts: list[dict[str, Any]] = []
        # Set to True when a prompt arrives that the policy cannot answer. The
        # facade checks this so a stuck match fails loudly instead of hanging.
        self.unanswered = 0
        self.choice_policy: Callable[[str, list[Any]], Any] | None = None
        # Set by the app when a real sheet answers the question. It may block:
        # the phone shows the sheet on another thread and returns the answer
        # from here. The desktop and the tests leave it as None.
        self.answer_hook: Callable[[str, dict[str, Any]], Any] | None = None

    def reset(self) -> None:
        """Start a new match with clean prompt state."""
        self.log = []
        self.prompts = []
        self.unanswered = 0
        self.choice_policy = None
        self.answer_hook = None

    # ── helpers ────────────────────────────────────────────────────────────
    def _note(self, kind: str, text: Any, options: Iterable[Any] | None = None) -> None:
        entry = {"kind": kind, "text": str(text), "options": list(options or [])}
        self.prompts.append(entry)
        self.log.append(f"[{kind}] {entry['text']}")

    def _ask(self, kind: str, payload: dict[str, Any]) -> Any:
        """Ask the app. A failure here must never stop the rules."""
        payload = dict(payload)
        source = current_source()
        if source:
            payload["source"] = source
        try:
            return self.answer_hook(kind, payload)
        except Exception as exc:
            print(f"[headless_modals] the answer hook failed: {exc}")
            return None

    def _choose(self, message: Any, options: list[Any], kind: str = "choice",
                cards: list[Any] | None = None) -> Any:
        if not options:
            self.unanswered += 1
            return None
        if self.choice_policy is not None:
            picked = self.choice_policy(str(message), list(options))
            if picked in options:
                return picked
        if self.answer_hook is not None:
            payload: dict[str, Any] = {"message": str(message), "options": list(options)}
            # The card rides along: the sheet shows its face, not just its name.
            if cards:
                payload["cards"] = list(cards)
            picked = self._ask(kind, payload)
            if picked in options:
                return picked
        return options[0]

    @staticmethod
    def _call(callback: Callable | None, *candidates) -> None:
        """Call the callback with as many arguments as it asks for.

        The rules use several shapes: ``callback()``, ``callback(choice)``,
        ``callback(cards)``. Passing the right number keeps both happy.
        """
        if not callable(callback):
            return
        import inspect

        try:
            sig = inspect.signature(callback)
        except (TypeError, ValueError):
            callback(*candidates)
            return
        needed = [
            p for p in sig.parameters.values()
            if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
            and p.default is p.empty
        ]
        count = len(needed)
        if count == 0:
            callback()
        elif count <= len(candidates):
            callback(*candidates[:count])
        else:
            callback(*candidates, *([None] * (count - len(candidates))))

    # ── messages ───────────────────────────────────────────────────────────
    def show_text_popup_no_border(self, what_text=None, **kwargs):
        # The desktop helper takes what_text= as a keyword; other callers pass it
        # positionally. Both land here.
        self._note("text", what_text)

    def show_card_details_popup(self, card=None, **kwargs):
        self._note("card", getattr(card, "name", card))

    def notify(self, message=None, **kwargs):  # used by a few handlers
        self._note("notify", message)

    # ── choices ────────────────────────────────────────────────────────────
    def prompt_modal_choice(self, message=None, options=None, callback=None,
                            dismissal_callback=None, may_Choice=False, **kwargs):
        options = list(options or [])
        # A Journey prize is a reward menu, not a rules question: the app shows
        # it with its own sheet. The rules word this prompt themselves.
        kind = "journey_reward" if "Journey" in str(message or "") else "choice"
        picked = self._choose(message, options, kind=kind)
        self._note("choice", message, options)
        if picked is None:
            self._call(dismissal_callback)
            return
        self._call(callback, picked)

    def prompt_modal_choice_with_card(self, message=None, options=None, card=None, callback=None,
                                      dismissal_callback=None, **kwargs):
        options = list(options or [])
        picked = self._choose(message, options, cards=[card] if card is not None else None)
        self._note("choice_with_card", message, options)
        if picked is None:
            self._call(dismissal_callback)
            return
        self._call(callback, picked)

    # ── card lists ─────────────────────────────────────────────────────────
    def show_card_list_modal(self, card_list=None, callback=None, on_dismiss=None, **kwargs):
        cards = list(card_list or [])
        self._note("card_list", f"{len(cards)} cards")
        self._call(callback)
        self._call(on_dismiss)

    def show_card_list_with_question(self, card_list=None, question=None, options=None,
                                     callback=None, message=None, **kwargs):
        cards = list(card_list or [])
        text = question if question is not None else message
        options_list = list(options or [])
        if self.answer_hook is not None and options_list:
            picked = self._ask("card_list_question", {
                "message": str(text),
                "options": options_list,
                "cards": cards,
            })
            if picked in options_list:
                self._note("card_list_question", text, options_list)
                self._call(callback, picked)
                return
        picked = self._choose(text, options_list)
        self._note("card_list_question", text, options)
        self._call(callback, picked)

    def pick_x_cards_from_card_list_modal(self, num_cards=0, card_list=None, callback=None, **kwargs):
        # The real helper takes (num_cards, card_list). Getting this order wrong
        # made every card-pick effect crash with "'int' object is not iterable".
        cards = list(card_list or [])
        want = max(0, int(num_cards or 0))
        message = str(kwargs.get("title") or kwargs.get("message")
                      or f"Choose {want} card(s).")
        optional = _optional_pick(kwargs, message)
        picked = cards[:want]
        if self.answer_hook is not None:
            answer = self._ask("pick_cards", {
                # The rules word the question in ``title=``; the app shows it.
                "message": message,
                "num_cards": want,
                "cards": cards,
                "optional": optional,
            })
            if isinstance(answer, (list, tuple)):
                chosen = [c for c in answer if c in cards]
                if (optional and len(chosen) <= want) or (not optional and len(chosen) >= want):
                    picked = chosen[:want]
                    self._note("pick_cards", f"picked {len(picked)} of {len(cards)}")
                    self._call(callback, picked)
                    return
        self._note("pick_cards", f"picked {len(picked)} of {len(cards)}")
        if len(picked) < want and not optional:
            picked = cards
        self._call(callback, picked)

    def pick_mana_allocation_modal(self, needed=0, available=None, callback=None,
                                   dismissal_callback=None, **kwargs):
        """Split an "any mana" cost. The phone has no split sheet yet, so take
        the largest colours first, the same split the AI and sims use."""
        need = max(0, int(needed or 0))
        caps = {}
        for color, amount in (available or {}).items():
            try:
                amount = int(amount or 0)
            except (TypeError, ValueError):
                amount = 0
            if amount > 0:
                caps[str(color)] = amount
        allocation = {}
        left = need
        for color, cap in sorted(caps.items(), key=lambda pair: (-pair[1], pair[0])):
            if left <= 0:
                break
            take = min(cap, left)
            allocation[color] = take
            left -= take
        if left > 0:
            self._note("mana_allocation", f"cannot pay {need} of any Mana")
            self._call(dismissal_callback)
            return
        self._note("mana_allocation", allocation)
        self._call(callback, allocation)

    def show_order_cards_modal(self, card_list=None, callback=None, **kwargs):
        cards = list(card_list or [])
        if self.answer_hook is not None and cards:
            answer = self._ask("order_cards", {
                "message": str(kwargs.get("title") or kwargs.get("message")
                               or "Put these cards in order."),
                "num_cards": len(cards),
                "cards": cards,
            })
            if isinstance(answer, (list, tuple)):
                order = [c for c in answer if c in cards]
                if len(order) == len(cards):
                    self._note("order_cards", f"{len(cards)} cards")
                    self._call(callback, order)
                    return
        self._note("order_cards", f"{len(cards)} cards")
        self._call(callback, cards)

    # Anything the desktop helper grows later: accept it and do nothing, so a
    # new rule cannot crash the headless path with a missing method.
    def __getattr__(self, name: str):
        if name.startswith("__"):
            raise AttributeError(name)

        def _noop(*args, **kwargs):
            self._note(name, args[0] if args else "")

        return _noop


class HeadlessNotices:
    """Stand-in for the desktop toast manager (``ctx.notification_manager``).

    The rules use it to flash small messages during an effect. A phone UI does
    not need them: the rule log already says what happened. Keep the calls so
    a rule never crashes on ``None.show``.
    """

    def __init__(self) -> None:
        self.log: list[Any] = []

    def show(self, *args, **kwargs) -> None:
        self.log.append((args, kwargs))

    def hide(self, *args, **kwargs) -> None:
        return None

    def __getattr__(self, name: str):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None


class _FakeWindow:
    """Stand-in for ``kivy.core.window.Window``. No GL, no window."""

    size = (1280, 720)
    width = 1280
    height = 720
    rotation = 0

    def bind(self, *args, **kwargs):
        return None

    def unbind(self, *args, **kwargs):
        return None

    def add_widget(self, *args, **kwargs):
        return None

    def remove_widget(self, *args, **kwargs):
        return None


class _NoOpMeta(type):
    """Swallow any class-level call, e.g. ``SfxManager.play('shuffle')``."""

    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None


class _NoOpSfx(metaclass=_NoOpMeta):
    """Stand-in for ``SfxManager``. Silent."""

    @classmethod
    def initialize(cls, *args, **kwargs):
        return cls()

    @classmethod
    def get_instance(cls, *args, **kwargs):
        return cls()

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None


def _module(name: str, **attrs) -> types.ModuleType:
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    return mod


def install() -> HeadlessModals:
    """Stub the widget modules and return the shared modal adapter.

    Call this before importing any rule module.
    """
    modals = HeadlessModals()
    modals.reset()

    # The rules do: from modal_example import Modal_Helper
    sys.modules["modal_example"] = _module("modal_example", Modal_Helper=HeadlessModals)

    # ingame_context does: from kivy.core.window import Window
    # Importing the real one opens a window and loads GL. Replace it first.
    window_mod = _module("kivy.core.window", Window=_FakeWindow())
    sys.modules["kivy.core.window"] = window_mod
    kivy_pkg = sys.modules.get("kivy")
    if kivy_pkg is not None:
        core = getattr(kivy_pkg, "core", None)
        if core is not None:
            core.window = window_mod

    # ingame_context does: from click_effect_burst import spawn_card_resolve_burst
    sys.modules["click_effect_burst"] = _module(
        "click_effect_burst",
        spawn_card_resolve_burst=lambda *a, **k: None,
        spawn_burst=lambda *a, **k: None,
        ClickEffectManager=_NoOpSfx,
    )

    # ingame_context does: from sfx import SfxManager
    sys.modules["sfx"] = _module("sfx", SfxManager=_NoOpSfx)

    return modals
