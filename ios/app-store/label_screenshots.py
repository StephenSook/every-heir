"""Put one label on each raw App Store screen, at the 6.9-inch size Apple takes.

    uv run --with pillow python ios/app-store/label_screenshots.py <raw> ios/app-store/screenshots

The raw folder holds the four screens StoreScreenshotsUITests saved (1-land.png and so on). The
label for each comes from listing.json. Each output is 1320 x 2868, 8-bit RGB with no alpha: the
label in Phudu at the top on the app's paper colour, and the real screen, scaled down whole, with
the iPhone's rounded corners and a thin ink line. Nothing on the screen itself is drawn over.
"""

from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONT = HERE.parent / "EveryHeir" / "Fonts" / "Phudu-Variable.ttf"
SIZE = (1320, 2868)
PAPER = (0xF4, 0xF3, 0xEB)
INK = (0x0F, 0x15, 0x13)
MARGIN = 96
LABEL_TOP = 170
LABEL_SIZE = 104
GAP = 90
BOTTOM = 120
CORNER = 64
LINE = 4


def label_font() -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONT), LABEL_SIZE)
    font.set_variation_by_axes([700])
    return font


def compose(raw: Path, label: str, font: ImageFont.FreeTypeFont) -> Image.Image:
    canvas = Image.new("RGB", SIZE, PAPER)
    draw = ImageDraw.Draw(canvas)
    width = SIZE[0] - 2 * MARGIN
    chars = max(8, int(width / (LABEL_SIZE * 0.5)))
    lines = textwrap.wrap(label, chars)
    while any(draw.textlength(line, font=font) > width for line in lines) and chars > 8:
        chars -= 1
        lines = textwrap.wrap(label, chars)
    y = LABEL_TOP
    for line in lines:
        draw.text((MARGIN, y), line, font=font, fill=INK)
        y += int(LABEL_SIZE * 1.12)

    screen = Image.open(raw).convert("RGB")
    top = y + GAP - int(LABEL_SIZE * 0.12)
    height = SIZE[1] - top - BOTTOM
    scale = height / screen.height
    shown = screen.resize((round(screen.width * scale), height), Image.Resampling.LANCZOS)
    left = (SIZE[0] - shown.width) // 2
    mask = Image.new("L", shown.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, *shown.size], radius=CORNER, fill=255)
    canvas.paste(shown, (left, top), mask)
    draw.rounded_rectangle(
        [
            left - LINE // 2,
            top - LINE // 2,
            left + shown.width + LINE // 2,
            top + height + LINE // 2,
        ],
        radius=CORNER,
        outline=INK,
        width=LINE,
    )
    return canvas


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    raw_dir, out_dir = Path(argv[1]), Path(argv[2])
    listing = json.loads((HERE / "listing.json").read_text(encoding="utf-8"))
    font = label_font()
    out_dir.mkdir(parents=True, exist_ok=True)
    for shot in listing["screenshots"]:
        name = Path(shot["file"]).name
        raw = raw_dir / name
        with Image.open(raw) as probe:
            if probe.size != SIZE:
                print(f"{raw} is {probe.size[0]}x{probe.size[1]}, not an iPhone 17 Pro Max screen")
                return 1
        image = compose(raw, shot["label"], font)
        image.save(out_dir / name, format="PNG", optimize=True)
        print(f"wrote {out_dir / name}: {shot['label']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
