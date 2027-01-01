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

- ``assets/holofx/Holo1.jpg`` .. ``Holo36.jpg``: the 36 holographic card
  overlays, downscaled to the same 360 px card-face width the phone already
  loads, so the whole set fits in a few MB instead of 51 MB.

The Holo Maker and the pulled-up card read the patterns from ``holofx/``.
Run ``python tools/build_assets.py holo`` to rebuild only the holo overlays.
"""

from __future__ import annotations

import os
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
OUT_CARDBACKS = ROOT / "assets" / "cardbacks"
CARDBACK_QUALITY = 85
OUT_FLATS = ROOT / "assets" / "flats"
FLAT_WIDTH = 640
FLAT_QUALITY = 88
OUT_POWERS = ROOT / "assets" / "powers"
POWER_ICON_SIZE = 128
OUT_MATERIALS = ROOT / "assets" / "materials"
MATERIAL_ICON_SIZE = 128
OUT_SPLASH = ROOT / "assets" / "presplash.jpg"
OUT_TITLE_LOGO = ROOT / "assets" / "title_logo.png"
OUT_ICON = ROOT / "assets" / "icon.png"
OUT_HOLO = ROOT / "assets" / "holofx"
OUT_OVERLAYS = ROOT / "assets" / "overlays"
OUT_MANA = ROOT / "assets" / "mana"
MANA_SYMBOL_SIZE = 60
CAPACITY_COLOUR = (0xD9, 0xB4, 0x5B, 255)

WIDTH = 360
QUALITY = 82
CARDBACK_WIDTH = 180
SPLASH_WIDTH = 720
TITLE_LOGO_WIDTH = 720
# The same colour as android.presplash_color in buildozer.spec.
SPLASH_BG = (18, 16, 15)
ICON_SIZE = 512
HOLO_COUNT = 36
HOLO_QUALITY = 85
OVERLAY_ICON_SIZE = 256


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


def build_cardbacks() -> tuple[int, int]:
    """Every cardback the rules list, at card-back size, named by item ID.

    The desktop art lives in ``../card_art/cardbacks/`` (plus the default
    ``card_art/cardback.png``).  The phone app looks up
    ``assets/cardbacks/<id>.jpg`` from ``unlockables_data.CARDBACKS``.  An item
    with no source art (cb_ug8 upstream) is skipped and the app hides it.
    """
    engine_dir = str(ROOT / "engine")
    if engine_dir not in sys.path:
        sys.path.insert(0, engine_dir)
    import unlockables_data

    OUT_CARDBACKS.mkdir(parents=True, exist_ok=True)
    made = 0
    missing = 0
    for item in unlockables_data.CARDBACKS:
        item_id = str(item.get("id") or "")
        raw = str(item.get("path") or "").replace("\\", "/")
        marker = "/card_art/"
        index = raw.find(marker)
        rel = raw[index + len(marker):] if index >= 0 else os.path.basename(raw)
        source = SOURCE_ART / rel
        if not item_id or not source.exists():
            missing += 1
            continue
        target = OUT_CARDBACKS / f"{item_id}.jpg"
        with Image.open(source) as image:
            if image.mode in ("RGBA", "LA"):
                plate = Image.new("RGB", image.size, SPLASH_BG)
                plate.paste(image, mask=image.getchannel("A"))
                image = plate
            else:
                image = image.convert("RGB")
            if image.width > CARDBACK_WIDTH:
                height = round(image.height * CARDBACK_WIDTH / image.width)
                image = image.resize((CARDBACK_WIDTH, height), Image.LANCZOS)
            image.save(target, "JPEG", quality=CARDBACK_QUALITY,
                       optimize=True, progressive=True)
        made += 1
    return made, missing


def _flat_source(number: int) -> Path | None:
    """The desktop flat art file for one card number, or None."""
    for ext in (".png", ".jpg", ".jpeg"):
        source = SOURCE_ART / "flats" / f"Card{number}{ext}"
        if source.exists():
            return source
    return None


def build_flats() -> tuple[int, int]:
    """Phone flat art for the Card Art Quiz: assets/flats/<number>.jpg.

    The desktop quiz crops a small random region of the flat art.  The phone
    needs the same art without the card frame, so this copies every flat that
    exists for the base set and downscales it to a square JPEG.
    """
    root = ET.fromstring(CARD_XML.read_bytes())
    OUT_FLATS.mkdir(parents=True, exist_ok=True)
    made = 0
    missing = 0
    for node in root.iter("card"):
        try:
            number = int(_text(node, "card_number"))
        except ValueError:
            continue
        source = _flat_source(number)
        if source is None:
            missing += 1
            continue
        target = OUT_FLATS / f"{number}.jpg"
        with Image.open(source) as image:
            image = image.convert("RGB")
            if image.width > FLAT_WIDTH:
                height = round(image.height * FLAT_WIDTH / image.width)
                image = image.resize((FLAT_WIDTH, height), Image.LANCZOS)
            image.save(target, "JPEG", quality=FLAT_QUALITY,
                       optimize=True, progressive=True)
        made += 1
    return made, missing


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


def build_holo() -> tuple[int, int]:
    """The holo overlays at card-face size: 360 px wide JPEGs.

    The desktop PNGs are 1080 x 1920 RGB and 51 MB in total. The phone shows
    them on a 360 px card face, so the same width keeps the look and drops the
    folder to a few MB.
    """
    source_dir = SOURCE_ART / "holofx"
    if not source_dir.exists():
        return 0, HOLO_COUNT
    OUT_HOLO.mkdir(parents=True, exist_ok=True)
    made = 0
    missing = 0
    for number in range(1, HOLO_COUNT + 1):
        source = source_dir / f"Holo{number}.png"
        if not source.exists():
            missing += 1
            continue
        with Image.open(source) as image:
            image = image.convert("RGB")
            if image.width > WIDTH:
                height = round(image.height * WIDTH / image.width)
                image = image.resize((WIDTH, height), Image.LANCZOS)
            image.save(OUT_HOLO / f"Holo{number}.jpg", "JPEG",
                       quality=HOLO_QUALITY, optimize=True, progressive=True)
        made += 1
    return made, missing


def build_power_icons() -> int:
    """Deck Power symbols from card_art/flats/pngs/*_FX.png."""
    OUT_POWERS.mkdir(parents=True, exist_ok=True)
    made = 0
    for source in sorted((SOURCE_ART / "flats" / "pngs").glob("*_FX.png")):
        with Image.open(source) as image:
            image = image.convert("RGBA")
            if max(image.size) > POWER_ICON_SIZE:
                scale = POWER_ICON_SIZE / max(image.size)
                image = image.resize(
                    (max(1, round(image.width * scale)),
                     max(1, round(image.height * scale))), Image.LANCZOS)
            image.save(OUT_POWERS / source.name, "PNG", optimize=True)
        made += 1
    return made


def build_material_icons() -> int:
    """Crafting material icons from card_art/flats/pngs/mat_*.png."""
    OUT_MATERIALS.mkdir(parents=True, exist_ok=True)
    made = 0
    for source in sorted((SOURCE_ART / "flats" / "pngs").glob("mat_*.png")):
        with Image.open(source) as image:
            image = image.convert("RGBA")
            if max(image.size) > MATERIAL_ICON_SIZE:
                scale = MATERIAL_ICON_SIZE / max(image.size)
                image = image.resize(
                    (max(1, round(image.width * scale)),
                     max(1, round(image.height * scale))), Image.LANCZOS)
            image.save(OUT_MATERIALS / source.name, "PNG", optimize=True)
        made += 1
    return made


def build_capacity_symbol() -> bool:
    """The Mana Capacity mark: a gold up arrow over a bar, 60 x 60.

    The hand previews it before the colours of an Item that raises Mana
    Capacity, so capacity and spendable mana are never mixed up.
    """
    from PIL import ImageDraw

    OUT_MANA.mkdir(parents=True, exist_ok=True)
    scale = 4
    size = MANA_SYMBOL_SIZE * scale
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    def point(x, y):
        return (round(x * scale), round(y * scale))

    draw.polygon(
        [point(30, 6), point(11, 27), point(23, 27), point(23, 45),
         point(37, 45), point(37, 27), point(49, 27)],
        fill=CAPACITY_COLOUR,
    )
    draw.rounded_rectangle(
        [point(9, 48), point(51, 57)], radius=4 * scale,
        fill=CAPACITY_COLOUR,
    )
    image = image.resize((MANA_SYMBOL_SIZE, MANA_SYMBOL_SIZE), Image.LANCZOS)
    image.save(OUT_MANA / "Capacity.png", "PNG", optimize=True)
    return True


def build_overlay_icons() -> int:
    """Card state overlays (the Dream copy mark) from desktop flats."""
    OUT_OVERLAYS.mkdir(parents=True, exist_ok=True)
    source = SOURCE_ART / "flats" / "pngs" / "DreamCopy.png"
    if not source.exists():
        return 0
    with Image.open(source) as image:
        image = image.convert("RGBA")
        if max(image.size) > OVERLAY_ICON_SIZE:
            scale = OVERLAY_ICON_SIZE / max(image.size)
            image = image.resize(
                (max(1, round(image.width * scale)),
                 max(1, round(image.height * scale))), Image.LANCZOS)
        image.save(OUT_OVERLAYS / "DreamCopy.png", "PNG", optimize=True)
    return 1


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
    if len(sys.argv) > 1 and sys.argv[1] == "holo":
        holo, holo_missing = build_holo()
        size = sum(f.stat().st_size for f in OUT_HOLO.glob("*.jpg")) / (1024 * 1024)
        print(f"holo: {holo} written, {holo_missing} missing, {size:.1f} MB")
        return
    if len(sys.argv) > 1 and sys.argv[1] == "cardbacks":
        back_count, back_missing = build_cardbacks()
        size = sum(f.stat().st_size for f in OUT_CARDBACKS.glob("*.jpg")) / (1024 * 1024)
        print(f"cardbacks: {back_count} written, {back_missing} without art, {size:.1f} MB")
        return
    if len(sys.argv) > 1 and sys.argv[1] == "flats":
        flat_count, flat_missing = build_flats()
        size = sum(f.stat().st_size for f in OUT_FLATS.glob("*.jpg")) / (1024 * 1024)
        print(f"flats: {flat_count} written, {flat_missing} without art, {size:.1f} MB")
        return
    if len(sys.argv) > 1 and sys.argv[1] == "powers":
        powers = build_power_icons()
        size = sum(f.stat().st_size for f in OUT_POWERS.glob("*.png")) / 1024
        print(f"powers: {powers} written, {size:.0f} KB")
        return
    if len(sys.argv) > 1 and sys.argv[1] == "materials":
        materials = build_material_icons()
        size = sum(f.stat().st_size for f in OUT_MATERIALS.glob("*.png")) / 1024
        print(f"materials: {materials} written, {size:.0f} KB")
        return
    if len(sys.argv) > 1 and sys.argv[1] == "overlays":
        overlays = build_overlay_icons()
        print(f"overlays: {overlays} written")
        return
    if len(sys.argv) > 1 and sys.argv[1] == "mana":
        made = build_capacity_symbol()
        print(f"mana: {'Capacity.png written' if made else 'failed'}")
        return
    made, missing = build_cards()
    fonts = build_fonts()
    cardback = build_cardback()
    back_count, back_missing = build_cardbacks()
    flat_count, flat_missing = build_flats()
    powers = build_power_icons()
    materials = build_material_icons()
    overlays = build_overlay_icons()
    capacity_symbol = build_capacity_symbol()
    splash = build_splash()
    title_logo = build_title_logo()
    icon = build_icon()
    holo, holo_missing = build_holo()
    size = sum(f.stat().st_size for f in OUT_CARDS.glob("*.jpg")) / (1024 * 1024)
    print(f"cards: {made} written, {missing} without art, {size:.1f} MB")
    print(f"fonts: {fonts} copied")
    print(f"cardback: {'written' if cardback else 'no art found'}")
    back_size = sum(f.stat().st_size for f in OUT_CARDBACKS.glob("*.jpg")) / (1024 * 1024)
    print(f"cardbacks: {back_count} written, {back_missing} without art, {back_size:.1f} MB")
    flat_size = sum(f.stat().st_size for f in OUT_FLATS.glob("*.jpg")) / (1024 * 1024)
    print(f"flats: {flat_count} written, {flat_missing} without art, {flat_size:.1f} MB")
    power_size = sum(f.stat().st_size for f in OUT_POWERS.glob("*.png")) / 1024
    print(f"powers: {powers} written, {power_size:.0f} KB")
    material_size = sum(f.stat().st_size for f in OUT_MATERIALS.glob("*.png")) / 1024
    print(f"materials: {materials} written, {material_size:.0f} KB")
    print(f"overlays: {overlays} written")
    print(f"capacity symbol: {'written' if capacity_symbol else 'failed'}")
    print(f"presplash: {'written' if splash else 'no art found'}")
    print(f"title logo: {'written' if title_logo else 'no art found'}")
    print(f"icon: {'written' if icon else 'no art found'}")
    holo_size = sum(f.stat().st_size for f in OUT_HOLO.glob("*.jpg")) / (1024 * 1024)
    print(f"holo: {holo} written, {holo_missing} missing, {holo_size:.1f} MB")
    if missing:
        print("cards with no art will show a text-only sheet")


if __name__ == "__main__":
    sys.exit(main())
