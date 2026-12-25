#!/usr/bin/env python3
"""Make the Prompt pictures of LAC from docs/brand/prompt-face.png (placed on a tile and scaled down, nothing redrawn).

usage: python3 scripts/brand_crop.py        needs Pillow (system python3-pil is enough; not a runtime dependency of LAC)
  lac/static/img/prompt-{64,96,176}.png   the face on a mint tile, for the menu, the sign-in page and the dashboard
  lac/static/img/prompt-32.png, prompt-tab-64.png   the face alone (transparent), for the browser tab
  docs/brand/prompt.png                   the round picture of the README
Where the face comes from: docs/brand/PROVENANCE.md.
"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
MINT = "#a8e8bf"
BIG = 1408          # work size: every picture below is a downscale of it


def on_canvas(face, width, bottom, back=(0, 0, 0, 0)):
    """The face, `width` of the canvas wide, centred; the chin reaches the lower edge unless there is a `bottom` gap."""
    w = round(BIG * width)
    im = face.resize((w, round(face.height * w / face.width)), Image.LANCZOS)
    c = Image.new("RGBA", (BIG, BIG), back)
    c.alpha_composite(im, ((BIG - w) // 2, BIG - im.height - bottom))
    return c


def main() -> None:
    face = Image.open(ROOT / "docs/brand/prompt-face.png").convert("RGBA")
    tile = on_canvas(face, .9, 0, MINT)                         # .9: the ears stay inside when a design cuts the tile round
    alone = on_canvas(face, 1, (BIG - round(BIG * face.height / face.width)) // 2)
    ring = Image.new("L", (BIG, BIG), 0)
    ImageDraw.Draw(ring).ellipse((2, 2, BIG - 3, BIG - 3), fill=255)
    round_tile = tile.copy()
    round_tile.putalpha(ring)
    img = ROOT / "lac/static/img"
    for im, size, path in ((tile.convert("RGB"), 176, img / "prompt-176.png"), (tile.convert("RGB"), 96, img / "prompt-96.png"),
                           (tile.convert("RGB"), 64, img / "prompt-64.png"), (alone, 64, img / "prompt-tab-64.png"),
                           (alone, 32, img / "prompt-32.png"), (round_tile, 352, ROOT / "docs/brand/prompt.png")):
        im.resize((size, size), Image.LANCZOS).save(path, optimize=True)
        print(path.relative_to(ROOT), size)


if __name__ == "__main__":
    main()
