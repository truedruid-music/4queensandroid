"""Frameless menu button — large display-font text that *is* the button.

Used by all hub menu screens (main menu, single-player, multiplayer) to
present navigation options in the lower 60 % of the screen.

Visual behaviour:
  • No visible frame / background — the text itself is the interactive area.
  • On hover the text color shifts to a subtle tint.
  • On press the text dims slightly for tactile feedback.
"""

import game_assets
from kivy.uix.button import Button
from kivy.core.window import Window
from kivy.properties import ListProperty, StringProperty
from sfx import SfxManager


def _menu_cfg(key, sub_key=None, default=None):
    """Lazy-load a value from MENU_LAYOUT so we don't trigger import loops."""
    try:
        from game.ui.layouts.shared_layouts import MENU_LAYOUT
        obj = MENU_LAYOUT.get(key, {})
        if sub_key is not None:
            return obj.get(sub_key, default)
        return obj if obj else default
    except Exception:
        return default


# Read defaults once at module level (safe: layout_config has no imports
# back into this module).
_BTN = _menu_cfg("button", default={})
_BACK = _menu_cfg("back_button", default={})


class FramelessMenuButton(Button):
    """A button whose only visible element is large display-font text.

    Styling is driven by ``MENU_LAYOUT`` in ``layout_config.py``.

    NOTE: ``font_size`` is inherited as a NumericProperty from Label/Button.
    We must NOT re-declare it as a StringProperty — that would break
    Kivy's internal parsing.  Instead we set the desired value via
    kwargs in ``__init__``.
    """

    # ------------------------------------------------------------------ #
    # Public properties — override per-instance if needed
    # ------------------------------------------------------------------ #
    text_color = ListProperty(_BTN.get("text_color", [0.95, 0.92, 0.86, 1.0]))
    hover_color = ListProperty(_BTN.get("hover_color", [1.0, 0.87, 0.60, 1.0]))
    press_color = ListProperty(_BTN.get("press_color", [0.70, 0.68, 0.62, 0.85]))
    font_name = StringProperty(_BTN.get("font_name", game_assets.font_path("9thyssen.ttf")))
    # font_size is NOT re-declared — it stays a NumericProperty from Label.
    # The default value is set in __init__ via kwargs.

    # Internal state
    _hovered = False

    # Subclass-friendly defaults (used by __init__ if no kwarg given)
    _default_font_size = _BTN.get("font_size", "72sp")

    def __init__(self, **kwargs):
        # Force transparent backgrounds so no frame is ever drawn.
        kwargs.setdefault("background_normal", "")
        kwargs.setdefault("background_down", "")
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        kwargs.setdefault("halign", "center")
        kwargs.setdefault("valign", "middle")
        kwargs.setdefault("font_size", self._default_font_size)

        super().__init__(**kwargs)

        # Start with the default text color.
        self.color = list(self.text_color)

        # Bind hover tracking to the Window's mouse motion.
        self._hover_bind = Window.bind(on_motion=self._on_window_motion)
        self.bind(on_press=self._on_press, on_release=self._on_release)

    # ------------------------------------------------------------------ #
    # Hover detection
    # ------------------------------------------------------------------ #
    def _on_window_motion(self, _inst, motion_event, *_args):
        """Track whether the cursor is inside this button."""
        if not self.get_parent_window():
            return
        try:
            pos = motion_event.pos
        except Exception:
            return
        if self.collide_point(*pos):
            if not self._hovered:
                self._hovered = True
                self._apply_color()
        else:
            if self._hovered:
                self._hovered = False
                self._apply_color()

    # ------------------------------------------------------------------ #
    # Press / release
    # ------------------------------------------------------------------ #
    def _on_press(self, _inst):
        self._apply_color()

    def _on_release(self, _inst):
        SfxManager.play("click")
        self._apply_color()

    # ------------------------------------------------------------------ #
    # Color state machine
    # ------------------------------------------------------------------ #
    def _apply_color(self):
        if self.state == "down":
            self.color = list(self.press_color)
        elif self._hovered:
            self.color = list(self.hover_color)
        else:
            self.color = list(self.text_color)

    # ------------------------------------------------------------------ #
    # Cleanup
    # ------------------------------------------------------------------ #
    def on_parent(self, _inst, parent):
        """Unbind hover when removed from the tree to avoid leaks."""
        if parent is None:
            try:
                Window.unbind(on_motion=self._on_window_motion)
            except Exception:
                pass


class BackMenuButton(FramelessMenuButton):
    """A smaller, muted frameless button used for 'Back' navigation."""

    text_color = ListProperty(_BACK.get("text_color",
                                        [0.60, 0.58, 0.52, 0.80]))
    hover_color = ListProperty(_BACK.get("hover_color",
                                         [0.85, 0.80, 0.70, 1.0]))
    press_color = ListProperty(_BACK.get("press_color",
                                         [0.50, 0.48, 0.42, 0.70]))
    _default_font_size = _BACK.get("font_size", "44sp")


class SfxButton(Button):
    """A drop-in replacement for Kivy's Button that plays a click SFX on release.

    Use ``from game.ui.menu_button import SfxButton as Button`` in menu/navigation
    screens to automatically add click audio to every button without touching
    call sites.  Do NOT use in card_game.py where in-game buttons should stay silent.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(on_release=self._sfx_click)

    def _sfx_click(self, _inst):
        SfxManager.play("click")
