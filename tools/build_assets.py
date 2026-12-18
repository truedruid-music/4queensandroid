"""Build the phone art from the desktop art. Run once, commit the output.

    python tools/build_assets.py

What it makes, and why:

- ``assets/cards/<number>.jpg``: every base-set card face, 360 px wide. The
  match view shows art only when a card is pulled up, so one small file per
  card is enough. 360 px is sharp on a 412 dp screen without loading a 1.8 GB
  folder into memory.
- ``assets/fonts/Neuton-*.ttf``: the serif titles, copied from ``fonts/``.
- ``assets/cardback.jpg``: the default card back, 180 px wide. The deck button
  on the board shows it, so the player sees a pile, not a symbol.
- ``assets/presplash.jpg``: the launch loading screen, with the Classical Sages
  logo on the app's dark background (#12100f). Buildozer wears it as the
  presplash image.
- ``assets/title_logo.png``: the 4Queens title logo, trimmed and sized for the
  in-app title screen shown after the presplash.
- ``assets/icon.png``: the 4Q mark at 512 x 512, the launcher icon.

Holo patterns are not copied (plan D10).
"""

from __future__ import annotations

import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ART = ROOT.parent / "card_art"
SOURCE_FONTS = ROOT.parent / "fonts"
CARD_XML = ROOT / "engine" / "card_db.xml"
OUT_CARDS = ROOT / "assets" / "cards"
OUT_FONTS = ROOT / "assets" / "fonts"
OUT_CARDBACK = ROOT / "assets" / "cardback.jpg"
OUT_SPLASH = ROOT / "assets" / "presplash.jpg"
OUT_TITLE_LOGO = ROOT / "assets" / "title_logo.png"
OUT_ICON = ROOT / "assets" / "icon.png"

WIDTH = 360
QUALITY = 82
CARDBACK_WIDTH = 180
SPLASH_WIDTH = 720
TITLE_LOGO_WIDTH = 720
# The same colour as android.presplash_color in buildozer.spec.
SPLASH_BG = (18, 16, 15)
ICON_SIZE = 512


def _text(node, tag: str) -> str:
    child = node.find(tag)
    return (child.text or "").strip() if child is not None and child.text else ""


def build_cards() -> tuple[int, int]:
    OUT_CARDS.mkdir(parents=True, exist_ok=True)
    root = ET.fromstring(CARD_XML.read_bytes())
    made = 0
    missing = 0
    for node in root.iter("card"):
        try:
            number = int(_text(node, "card_number"))
        except ValueError:
            continue
        picture = _text(node, "picture")
        source = SOURCE_ART / picture if picture else None
        if source is None or not source.exists():
            source = SOURCE_ART / f"card_{number:03d}.png"
        if not source.exists():
            missing += 1
            continue
        target = OUT_CARDS / f"{number}.jpg"
        with Image.open(source) as image:
            image = image.convert("RGB")
            if image.width > WIDTH:
                height = round(image.height * WIDTH / image.width)
                image = image.resize((WIDTH, height), Image.LANCZOS)
            image.save(target, "JPEG", quality=QUALITY, optimize=True, progressive=True)
        made += 1
    return made, missing


def build_cardback() -> bool:
    """The default card back, small: the deck button draws it at 30 dp."""
    source = SOURCE_ART / "cardback.png"
    if not source.exists():
        return False
    with Image.open(source) as image:
        image = image.convert("RGB")
        if image.width > CARDBACK_WIDTH:
            height = round(image.height * CARDBACK_WIDTH / image.width)
            image = image.resize((CARDBACK_WIDTH, height), Image.LANCZOS)
        image.save(OUT_CARDBACK, "JPEG", quality=85, optimize=True)
    return True


def build_splash() -> bool:
    """The startup loading screen: the Sages logo centred on the app's dark
    colour. The image keeps the logo's 2:3 shape; Android fits it to the screen
    and fills the rest with the same dark colour."""
    source = SOURCE_ART / "flats" / "pngs" / "SagesLogo.png"
    if not source.exists():
        return False
    with Image.open(source) as image:
        image = image.convert("RGBA")
        height = round(image.height * SPLASH_WIDTH / image.width)
        image = image.resize((SPLASH_WIDTH, height), Image.LANCZOS)
        canvas = Image.new("RGBA", image.size, (*SPLASH_BG, 255))
        canvas.alpha_composite(image)
        canvas.convert("RGB").save(OUT_SPLASH, "JPEG", quality=88,
                                  optimize=True, progressive=True)
    return True


def build_title_logo() -> bool:
    """The in-app title logo: trim the transparent margins and size for phones."""
    source = SOURCE_ART / "banners" / "Logo1.png"
    if not source.exists():
        return False
    with Image.open(source) as image:
        image = image.convert("RGBA")
        alpha = image.getchannel("A").point(lambda value: 255 if value > 24 else 0)
        box = alpha.getbbox()
        if box:
            image = image.crop(box)
        if image.width > TITLE_LOGO_WIDTH:
            height = round(image.height * TITLE_LOGO_WIDTH / image.width)
            image = image.resize((TITLE_LOGO_WIDTH, height), Image.LANCZOS)
        image.save(OUT_TITLE_LOGO, "PNG", optimize=True)
    return True


def build_icon() -> bool:
    """The 4Q launcher icon at the 512 px square buildozer asks for."""
    source = SOURCE_ART / "flats" / "pngs" / "4Q_Icon.png"
    if not source.exists():
        return False
    with Image.open(source) as image:
        image = image.convert("RGBA").resize((ICON_SIZE, ICON_SIZE), Image.LANCZOS)
        image.save(OUT_ICON, "PNG", optimize=True)
    return True


def build_fonts() -> int:
    OUT_FONTS.mkdir(parents=True, exist_ok=True)
    copied = 0
    for name in ("Neuton-Regular.ttf", "Neuton-Bold.ttf", "Neuton-Italic.ttf"):
        source = SOURCE_FONTS / name
        if source.exists():
            shutil.copyfile(source, OUT_FONTS / name)
            copied += 1
    return copied


def main() -> None:
    if not CARD_XML.exists():
        raise SystemExit(f"missing {CARD_XML}")
    if not SOURCE_ART.exists():
        raise SystemExit(f"missing {SOURCE_ART}")
    made, missing = build_cards()
    fonts = build_fonts()
    cardback = build_cardback()
    splash = build_splash()
    title_logo = build_title_logo()
    icon = build_icon()
    size = sum(f.stat().st_size for f in OUT_CARDS.glob("*.jpg")) / (1024 * 1024)
    print(f"cards: {made} written, {missing} without art, {size:.1f} MB")
    print(f"fonts: {fonts} copied")
    print(f"cardback: {'written' if cardback else 'no art found'}")
    print(f"presplash: {'written' if splash else 'no art found'}")
    print(f"title logo: {'written' if title_logo else 'no art found'}")
    print(f"icon: {'written' if icon else 'no art found'}")
    if missing:
        print("cards with no art will show a text-only sheet")


if __name__ == "__main__":
    sys.exit(main())
