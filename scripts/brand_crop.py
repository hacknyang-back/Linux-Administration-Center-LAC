#!/usr/bin/env python3
"""Make the Prompt pictures of LAC from docs/brand/prompt-card.webp, the picture in Prompt's card on the HackNyang home page.

usage: python3 scripts/brand_crop.py        needs Pillow (system python3-pil is enough; not a runtime dependency of LAC)
  lac/static/img/prompt-{64,96,176}.png   the card: Prompt at the desk in a green ring, for the menu, the sign-in page and the dashboard
  lac/static/img/prompt-32.png, prompt-tab-64.png   the same picture, closer to the face, for the browser tab
  lac/static/img/prompt-touch.png         the picture without the ring, for the home screen of a phone (it rounds the corners itself)
  docs/brand/prompt.png                   the card of the README
The ring has the measures of the home page (css/site.css, .ring). Where the picture comes from: docs/brand/PROVENANCE.md.
"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
RING, INK = "#2ee65c", "#3b2519"        # --c of .c-prompt and --ink of the home page
FACE = (37, 4, 253, 220)                # the whole head with both ears, centred, inside a circle
BIG = 1408                              # work size: every picture below is a downscale of it


def disc(margin):
    m = Image.new("L", (BIG, BIG), 0)
    ImageDraw.Draw(m).ellipse((margin, margin, BIG - 1 - margin, BIG - 1 - margin), fill=255)
    return m


def card(picture, ink=2.5 / 124, ring=.045):
    """The picture in a ring; ink and ring are widths as a share of the whole."""
    ink, edge = BIG * ink, BIG * (ink + ring)
    side = round(BIG - 2 * edge)
    c = Image.new("RGBA", (BIG, BIG), RING)
    c.paste(picture.resize((side, side), Image.LANCZOS), (round(edge), round(edge)), disc(edge).crop((round(edge), round(edge), round(edge) + side, round(edge) + side)))
    out = Image.new("RGBA", (BIG, BIG), INK)
    out.paste(c, (0, 0), disc(ink))
    out.putalpha(disc(0))
    return out


def main() -> None:
    picture = Image.open(ROOT / "docs/brand/prompt-card.webp").convert("RGB")
    whole, tab = card(picture), card(picture.crop(FACE), ink=0, ring=.06)
    img = ROOT / "lac/static/img"
    for im, size, path in ((whole, 176, img / "prompt-176.png"), (whole, 96, img / "prompt-96.png"), (whole, 64, img / "prompt-64.png"),
                           (tab, 64, img / "prompt-tab-64.png"), (tab, 32, img / "prompt-32.png"), (picture, 180, img / "prompt-touch.png"),
                           (whole, 352, ROOT / "docs/brand/prompt.png")):
        im.resize((size, size), Image.LANCZOS).save(path, optimize=True)
        print(path.relative_to(ROOT), size)


if __name__ == "__main__":
    main()
