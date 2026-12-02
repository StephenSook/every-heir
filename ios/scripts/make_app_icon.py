"""Draw the app icon: the Every Heir mark, the court family's land drawn as a plat.

    uv run --with pillow python ios/scripts/make_app_icon.py

The mark is the web page's web/public/brand/mark.svg at twice its size: a land bar on the dark
panel, split the way the bundled court family's land split. Half went one way (the lime block),
the other half went in eighths, and one eighth went in fortieths. The strokes are placed from
those fractions, not by hand. Colors are the 8.2 tokens: panel #1b2625, paper #f4f3eb,
lime #68f12b.

Writes ios/EveryHeir/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png: 1024 x 1024, RGB,
no alpha (App Store Connect rejects an icon with an alpha channel). Drawn at four times the
size and scaled down, so the edges are smooth.
"""

import pathlib
from fractions import Fraction

from PIL import Image, ImageDraw

SIZE = 1024
SCALE = 4
PANEL = (0x1B, 0x26, 0x25)
PAPER = (0xF4, 0xF3, 0xEB)
LIME = (0x68, 0xF1, 0x2B)
# The bar in mark.svg's 512 viewBox: x 96 to 416, y 194 to 318; the stroke is 3.5 wide.
VIEW = 512
BAR = (96, 194, 416, 318)
STROKE = 3.5
OUT = (
    pathlib.Path(__file__).resolve().parent.parent
    / "EveryHeir/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png"
)


def splits() -> list[Fraction]:
    """Where the strokes fall along the bar: the half, the eighths of the other half, and the
    fortieths of the last eighth."""
    half = Fraction(1, 2)
    eighths = [half + Fraction(k, 8) for k in range(1, 4)]
    fortieths = [Fraction(7, 8) + Fraction(j, 40) for j in range(1, 5)]
    return [half, *eighths, *fortieths]


def main() -> None:
    k = SIZE * SCALE / VIEW
    img = Image.new("RGB", (SIZE * SCALE, SIZE * SCALE), PANEL)
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = (v * k for v in BAR)
    width = x1 - x0
    d.rectangle((x0, y0, x1, y1), fill=PAPER)
    d.rectangle((x0, y0, x0 + width / 2, y1), fill=LIME)
    stroke = STROKE * k
    for f in splits():
        x = x0 + width * float(f)
        d.rectangle((x - stroke / 2, y0, x + stroke / 2, y1), fill=PANEL)

    out = img.resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.save(OUT, "PNG")
    print(f"wrote {OUT} {out.size} {out.mode}")


if __name__ == "__main__":
    main()
