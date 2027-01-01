"""Design tokens for the Android UI.

Values copied from the Card Editor (`tools/card_editor/web/styles.css`) so the
phone app and the editor feel like the same product. Colours are RGBA tuples in
0..1, the form Kivy wants.

Rules that come from the plan:
- Body text 13 sp minimum, secondary 11 sp.
- Tap targets 44 dp minimum, 48 dp preferred.
- Portrait margins 16 dp, panel padding 12 dp, gap 8 dp.
- No background images, no drop shadows, one glow per screen at most.
"""

from __future__ import annotations

# ── surfaces ────────────────────────────────────────────────────────────────
BG = (0x12 / 255, 0x10 / 255, 0x0F / 255, 1)
BG_SOFT = (0x17 / 255, 0x14 / 255, 0x13 / 255, 1)
PANEL = (0x1C / 255, 0x19 / 255, 0x18 / 255, 1)
PANEL_2 = (0x23 / 255, 0x20 / 255, 0x20 / 255, 1)
PANEL_3 = (0x2B / 255, 0x27 / 255, 0x25 / 255, 1)
LINE = (0x38 / 255, 0x32 / 255, 0x30 / 255, 1)

# ── text ────────────────────────────────────────────────────────────────────
TEXT = (0xEC / 255, 0xE5 / 255, 0xD8 / 255, 1)
MUTED = (0x9B / 255, 0x90 / 255, 0x83 / 255, 1)
DIM = (0x6E / 255, 0x66 / 255, 0x5C / 255, 1)

# ── accents ─────────────────────────────────────────────────────────────────
GOLD = (0xD9 / 255, 0xB4 / 255, 0x5B / 255, 1)
GOLD_DIM = (0x8D / 255, 0x74 / 255, 0x39 / 255, 1)
SILVER = (0xC6 / 255, 0xCA / 255, 0xCF / 255, 1)
SILVER_DIM = (0x7A / 255, 0x80 / 255, 0x88 / 255, 1)
BLUE = (0x4F / 255, 0x7F / 255, 0xAE / 255, 1)
BLUE_SOFT = (0x2B / 255, 0x42 / 255, 0x57 / 255, 1)
GREEN = (0x5F / 255, 0xA8 / 255, 0x7E / 255, 1)
DANGER = (0xD7 / 255, 0x6B / 255, 0x6B / 255, 1)

# ── mana ────────────────────────────────────────────────────────────────────
MANA = {
    "WHITE": (1.0, 1.0, 1.0, 1),
    "BLACK": (0.0, 0.0, 0.0, 1),
    "BLUE": (0x4B / 255, 0x4C / 255, 0xFD / 255, 1),
    "GREEN": (0x1F / 255, 0x66 / 255, 0x3C / 255, 1),
    "PINK": (0xF7 / 255, 0x6B / 255, 0xFF / 255, 1),
    "YELLOW": (0xFF / 255, 0xCC / 255, 0x00 / 255, 1),
    "VIOLET": (0x8A / 255, 0x2B / 255, 0xE2 / 255, 1),
    "GIRL": (0xB9 / 255, 0xA5 / 255, 0x8A / 255, 1),
}

# A heroine cost is drawn with the game's own Heroine symbol, so it needs a
# colour too when that picture is missing.
MANA["HEROINE"] = MANA["GIRL"]
# The Capacity mark: an Item that raises Mana Capacity instead of giving mana.
MANA["CAPACITY"] = GOLD

# ── shape ───────────────────────────────────────────────────────────────────
RADIUS = 8
RADIUS_SMALL = 6

# ── spacing (dp) ────────────────────────────────────────────────────────────
MARGIN = 16
PAD = 12
GAP = 8
BAR_HEIGHT = 56
TAP_MIN = 44
TAP_PREFERRED = 48

# ── type scale (dp) ─────────────────────────────────────────────────────────
# dp, not sp: Kivy's sp() returns a negative value on this Windows box, so a
# sp-based font size draws nothing at all. The kit multiplies these by dp().
FONT_TITLE = 20
FONT_HEADING = 17
FONT_MENU = 26
FONT_LABEL = 13
FONT_BODY = 15
FONT_SMALL = 12
FONT_MICRO = 11
LETTER_SPACING_TITLE = 0.06
LETTER_SPACING_LABEL = 0.04

# One sans face for data, one serif for titles. Kivy ships Roboto for body text;
# Neuton ships in assets/fonts and is registered by app/fonts.py.
FONT_SANS = None
FONT_SERIF = "Neuton"
FONT_SERIF_BOLD = "NeutonBold"


MANA_ORDER = ("WHITE", "BLACK", "BLUE", "GREEN", "PINK", "YELLOW")

# A card with no mana cost is tinted by its type instead.
TYPE_COLOUR = {
    "HEROINE": GOLD,
    "ACTION": BLUE,
    "EVENT": GREEN,
    "ITEM": MUTED,
    "CHARM": MANA["VIOLET"],
}


def mana_colour(name: str):
    """Colour for a mana name, with a safe fallback."""
    return MANA.get(str(name).upper(), MUTED)


COLOUR_WORDS = ("WHITE", "BLACK", "BLUE", "GREEN", "PINK", "YELLOW", "VIOLET")


def colours_in_text(text) -> list:
    """The mana colours a card's text names, in a stable order.

    An Item card costs no mana, but its text says what it gives: "Add 1 White
    Mana". Those words are what colour its row.
    """
    upper = str(text or "").upper()
    return [MANA[name] for name in COLOUR_WORDS if name in upper]


def card_colours(costs, kind: str = "", text: str = "") -> list:
    """The stripe colours of a card row: its mana, or its type when it is free.

    Every card row in the app uses this, so a card wears the same colours on
    the Cards screen, in the deck builder and in a match. A free Item or Charm
    names its colours in its own text, so that text is read next.
    """
    costs = costs or {}
    colours = [mana_colour(name) for name in MANA_ORDER if name in costs]
    if colours:
        return colours
    if str(kind).upper() in ("ITEM", "CHARM"):
        colours = colours_in_text(text)
        if colours:
            return colours
    return [TYPE_COLOUR.get(str(kind).upper(), DIM)]



def rgba(colour, alpha: float):
    """Return a colour with a new alpha."""
    return (colour[0], colour[1], colour[2], alpha)
