#!/usr/bin/env python3
"""Check the design presets (lac/static/hn/presets/*.css) by calculation and print the tables used in docs/DESIGN_PRESETS.md.

  python3 scripts/check_presets.py        exit 1 on any failure (also run by tests/test_presets.py)

Rules: only allowed tokens are redefined, no !important; on EVERY ground of the preset text-2, text-3, nav, brand text and the state text
colours reach 4.5:1 (WCAG AA); brand marks and the focus colour reach 3:1; the brand colours stay at least as far from every state colour as
LAC's own emerald is from the OK green today (OKLab distance x100). Stdlib only."""
from __future__ import annotations

import re
import sys
from pathlib import Path

HN = Path(__file__).resolve().parent.parent / "lac/static/hn"
GROUNDS = ["page", "side", "bar", "panel", "head", "surface", "hover", "muted", "active", "select"]
TEXT = ["text", "text-2", "text-3", "text-nav", "brand-text", "brand-strong"]
STATES = ["ok", "warn", "err", "info", "perm"]
DOTS = ["ok-dot", "warn-dot", "err-dot"]
ALLOWED = re.compile(r"--hn-(bg-[a-z]+|line(-strong|-soft)?|text(-2|-3|-nav|-inv)?|ink(-hover)?|on-ink|brand(-strong|-soft|-text|-ring)?|shadow-[123]|r-[a-z]+|chart-grid)")


def strip(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def tokens(css: str, selector: str) -> dict[str, str]:
    block = re.search(re.escape(selector) + r"\s*\{(.*?)\}", strip(css), re.S).group(1)
    return {k: v.strip() for k, v in re.findall(r"(--hn-[\w-]+)\s*:\s*([^;]+);", block)}


def light() -> dict[str, str]:
    sel = ':root, [data-theme="light"]'
    return tokens((HN / "hn-tokens.css").read_text(), sel) | tokens((HN / "brands/lac.css").read_text(), sel)


def preset(name: str) -> dict[str, str]:
    return tokens((HN / f"presets/{name}.css").read_text(), f'html[data-preset="{name}"]')


def lin(hexa: str) -> list[float]:
    v = [int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in v]


def contrast(a: str, b: str) -> float:
    la, lb = (sum(w * c for w, c in zip((.2126, .7152, .0722), lin(x))) for x in (a, b))
    return (max(la, lb) + .05) / (min(la, lb) + .05)


def oklab(hexa: str) -> tuple[float, float, float]:
    r, g, b = lin(hexa)
    l, m, s = ((x * r + y * g + z * b) ** (1 / 3) for x, y, z in
               ((.4122214708, .5363325363, .0514459945), (.2119034982, .6806995451, .1073969566), (.0883024619, .2817188376, .6299787005)))
    return (.2104542553 * l + .793617785 * m - .0040720468 * s, 1.9779984951 * l - 2.428592205 * m + .4505937099 * s,
            .0259040371 * l + .7827717662 * m - .808675766 * s)


def distance(a: str, b: str) -> float:
    return 100 * sum((x - y) ** 2 for x, y in zip(oklab(a), oklab(b))) ** .5


def check(name: str) -> tuple[list[str], list[str]]:
    """-> (problems, report lines)"""
    css = strip((HN / f"presets/{name}.css").read_text())
    own, t = preset(name), light() | preset(name)
    bad = [f"{name}: {k} must not be redefined by a preset" for k in own if not ALLOWED.fullmatch(k)]
    if "!important" in css:
        bad.append(f"{name}: !important")
    if set(re.findall(r"--hn-[\w-]+(?=\s*:)", css)) != set(own):
        bad.append(f"{name}: a token is defined outside the main block")
    c = lambda k: t["--hn-" + k]
    out = [f"### {name}: contrast on each ground", "", "| ground | " + " | ".join(TEXT + STATES) + " | brand (mark) |", "|---" * (len(TEXT + STATES) + 2) + "|"]
    for g in GROUNDS:
        row = [contrast(c(k), c("bg-" + g)) for k in TEXT + STATES]
        bad += [f"{name}: {k} on bg-{g} is {v:.2f}:1 (< 4.5)" for k, v in zip(TEXT + STATES, row) if v < 4.5]
        mark = contrast(c("brand"), c("bg-" + g))
        if mark < 3:
            bad.append(f"{name}: brand mark on bg-{g} is {mark:.2f}:1 (< 3)")
        out.append(f"| bg-{g} `{c('bg-' + g)}` | " + " | ".join(f"{v:.2f}" for v in row) + f" | {mark:.2f} |")
    for a, b in (("brand-text", "brand-soft"), ("on-ink", "ink"), ("on-ink", "ink-hover")):
        v = contrast(c(a), c(b))
        out.append(f"\n{a} on {b}: {v:.2f}:1" if a == "brand-text" else f"{a} on {b}: {v:.2f}:1")
        if v < 4.5:
            bad.append(f"{name}: {a} on {b} is {v:.2f}:1")
    base = light()
    floor = distance(base["--hn-brand-strong"], base["--hn-ok"])
    out += ["", f"Brand vs state colours (OKLab distance x100; floor = LAC emerald vs OK green today, {floor:.1f})", "", "| | " + " | ".join(STATES + DOTS) + " |", "|---" * (len(STATES + DOTS) + 1) + "|"]
    for k in ("brand", "brand-text", "brand-strong"):
        row = [distance(c(k), c(s)) for s in STATES + DOTS]
        bad += [f"{name}: {k} is too close to {s} ({v:.1f} < {floor:.1f})" for s, v in zip(STATES + DOTS, row) if v < floor]
        out.append(f"| {k} `{c(k)}` | " + " | ".join(f"{v:.1f}" for v in row) + " |")
    return bad, out


def names() -> list[str]:
    return sorted(p.stem for p in (HN / "presets").glob("*.css"))


if __name__ == "__main__":
    problems = []
    for n in names():
        b, lines = check(n)
        problems += b
        print("\n".join(lines) + "\n")
    print("\n".join("FAIL " + p for p in problems) or f"OK: {', '.join(names())}")
    sys.exit(bool(problems))
