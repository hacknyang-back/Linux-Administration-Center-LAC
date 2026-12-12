#!/usr/bin/env python3
"""Reproduce the Prompt brand assets from the official reference card (crop + downscale only, nothing redrawn).

usage: python3 scripts/brand_crop.py /path/to/LAC_Prompt_Official_Reference.png
needs Pillow (system python3-pil is enough; not a runtime dependency of LAC).
Expected input: 740x472 RGB, sha256 e995f2c1a1d5f3ee0a0632c7157a70e78384cb94495bda6c26a3894d7f07834b.
"""
import hashlib
import sys
from collections import Counter
from pathlib import Path

from PIL import Image

REF_SHA = "e995f2c1a1d5f3ee0a0632c7157a70e78384cb94495bda6c26a3894d7f07834b"
ROOT = Path(__file__).resolve().parent.parent
MASCOT_BOX = (40, 36, 216, 178)     # cat head + terminal badge on the dark header (176 x 142 px of real pixels)
HEADER_BOX = (19, 30, 711, 180)     # dark header: mascot, "HackNyang LAC", "Prompt (프롬프트)", "리눅스·운영", subtitle


def main(src: str) -> None:
    raw = Path(src).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != REF_SHA:
        sys.exit(f"unexpected reference image (sha256 {digest}); refusing to produce brand assets from another picture")
    im = Image.open(src).convert("RGB")
    assert im.size == (740, 472), im.size
    bg = Counter(im.getpixel((x, y)) for x in range(25, 45) for y in range(150, 175)).most_common(1)[0][0]
    tile = Image.new("RGB", (176, 176), bg)              # square tile: the crop centred on the header's own colour
    tile.paste(im.crop(MASCOT_BOX), (0, 17))
    out = ROOT / "lac/static/img"
    out.mkdir(parents=True, exist_ok=True)
    tile.save(out / "prompt-176.png", optimize=True)
    for n in (32, 64, 96):                               # downscale only (LANCZOS); never enlarged
        tile.resize((n, n), Image.LANCZOS).save(out / f"prompt-{n}.png", optimize=True)
    docs = ROOT / "docs/brand"
    docs.mkdir(parents=True, exist_ok=True)
    im.crop(HEADER_BOX).save(docs / "prompt-header.png", optimize=True)
    tile.save(docs / "prompt.png", optimize=True)
    print("background", bg, "→", out, docs)


if __name__ == "__main__":
    main(sys.argv[1])
