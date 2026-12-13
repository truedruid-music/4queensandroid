"""Register the two serif faces once, before any widget asks for them.

Kivy can take a file path as ``font_name``, but then every label would carry a
path and every miss would print a warning. Register the names instead.
"""

from __future__ import annotations

import os

from kivy.core.text import LabelBase

from app import theme

ASSET_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "fonts")
_done = False


def register() -> bool:
    """Register Neuton. Returns False when the files are missing."""
    global _done
    if _done:
        return True
    regular = os.path.join(ASSET_DIR, "Neuton-Regular.ttf")
    bold = os.path.join(ASSET_DIR, "Neuton-Bold.ttf")
    italic = os.path.join(ASSET_DIR, "Neuton-Italic.ttf")
    if not os.path.exists(regular):
        print(f"[fonts] {regular} is missing; titles use the system face")
        return False
    if bold or italic:
        LabelBase.register(
            name=theme.FONT_SERIF,
            fn_regular=regular,
            fn_bold=bold if os.path.exists(bold) else regular,
            fn_italic=italic if os.path.exists(italic) else regular,
        )
    else:
        LabelBase.register(name=theme.FONT_SERIF, fn_regular=regular)
    LabelBase.register(name=theme.FONT_SERIF_BOLD, fn_regular=bold if os.path.exists(bold) else regular)
    _done = True
    return True
