"""Draw the app icon: a plain family-tree mark, one parent above three children.

    uv run --with pillow python ios/scripts/make_app_icon.py

Writes ios/EveryHeir/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png: 1024 x 1024, RGB,
no alpha (App Store Connect rejects an icon with an alpha channel). Drawn at four times the
size and scaled down, so the edges are smooth.
"""

import pathlib

from PIL import Image, ImageDraw

SIZE = 1024
SCALE = 4
INK = (30, 43, 69)
PAPER = (242, 230, 204)
OUT = (
    pathlib.Path(__file__).resolve().parent.parent
    / "EveryHeir/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png"
)


def main() -> None:
    s = SCALE
    img = Image.new("RGB", (SIZE * s, SIZE * s), INK)
    d = ImageDraw.Draw(img)
    line = 28 * s

    def node(x: int, y: int, r: int) -> None:
        d.ellipse(((x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s), fill=PAPER)

    parent_y, bar_y, child_y = 300, 520, 712
    children = (262, 512, 762)
    d.line(((512 * s, parent_y * s), (512 * s, bar_y * s)), fill=PAPER, width=line)
    d.line(
        ((children[0] * s - line // 2, bar_y * s), (children[-1] * s + line // 2, bar_y * s)),
        fill=PAPER,
        width=line,
    )
    for x in children:
        d.line(((x * s, bar_y * s), (x * s, child_y * s)), fill=PAPER, width=line)
    node(512, parent_y, 82)
    for x in children:
        node(x, child_y, 66)

    out = img.resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.save(OUT, "PNG")
    print(f"wrote {OUT} {out.size} {out.mode}")


if __name__ == "__main__":
    main()
