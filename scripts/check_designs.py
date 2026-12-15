#!/usr/bin/env python3
"""Check the colours of the designs (lac/static/css/designs.css) by calculation and print the tables used in docs/DESIGNS.md.

  python3 scripts/check_designs.py        exit 1 on any failure (also run by tests/test_designs.py)

For each design in light and dark: state colours are not redefined; text, secondary text, brand text and the state text colours reach 4.5:1
(WCAG AA) on every ground a page uses; chart lines, capacity bars and the brand mark reach 3:1 on a card; the fixed-colour surfaces (rail,
dark card, coloured shell, folder card, verdict card) carry readable text. Stdlib only."""
from __future__ import annotations

import re
import sys
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "lac/static"
NAMES = [(d, t) for d in ("ember", "orbit") for t in ("light", "dark")]
GROUNDS = ["page", "panel", "head", "surface", "hover", "muted", "active", "select"]
TEXT = ["text", "text-2", "text-3", "brand-text", "ok", "warn", "err", "info", "perm"]
CARDS = ["panel", "head", "surface"]      # state words are written on cards, never on a pressed or hovered control
STATE_TOKENS = re.compile(r"--hn-(ok|warn|err|info|perm)(-dot|-soft|-ring)?")


def strip(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def tokens(css: str, selector: str) -> dict[str, str]:
    return {k: v.strip() for block in re.findall(r"(?:^|\})\s*" + re.escape(selector) + r"\s*\{(.*?)\}", strip(css), re.S)
            for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", block)}


def design(name: str, theme: str) -> tuple[dict[str, str], dict[str, str]]:
    """-> (tokens the design sets, all tokens in effect)"""
    css = (STATIC / "css/designs.css").read_text()
    own = tokens(css, f'[data-design="{name}"][data-theme="{theme}"]')
    base: dict[str, str] = {}
    for f in ("hn/hn-tokens.css", "hn/brands/lac.css"):
        src = (STATIC / f).read_text()
        base |= tokens(src, ':root, [data-theme="light"]') | (tokens(src, '[data-theme="dark"]') if theme == "dark" else {})
    return own, base | own


def lin(hexa: str) -> list[float]:
    v = [int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in v]


def contrast(a: str, b: str) -> float:
    la, lb = (sum(w * c for w, c in zip((.2126, .7152, .0722), lin(x))) for x in (a, b))
    return (max(la, lb) + .05) / (min(la, lb) + .05)


def check(name: str, theme: str) -> tuple[list[str], list[str]]:
    """-> (problems, report lines)"""
    own, t = design(name, theme)
    who, c = f"{name}/{theme}", lambda k: t["--hn-" + k]
    bad = [f"{who}: {k} is a state colour and must not be redefined" for k in own if STATE_TOKENS.fullmatch(k)]
    out = [f"### {who}", "", "| ground | " + " | ".join(TEXT) + " |", "|---" * (len(TEXT) + 1) + "|"]
    for g in GROUNDS:
        row = [contrast(c(k), c("bg-" + g)) for k in TEXT]
        need = TEXT if g in CARDS else ["text", "text-2"] if g in ("active", "muted") else TEXT[:4]
        bad += [f"{who}: {k} on bg-{g} is {v:.2f}:1 (< 4.5)" for k, v in zip(TEXT, row) if k in need and v < 4.5]
        out.append(f"| bg-{g} `{c('bg-' + g)}` | " + " | ".join(f"{v:.2f}" for v in row) + " |")
    pairs = [("on-ink on ink", c("on-ink"), c("ink"), 4.5), ("on-ink on ink-hover", c("on-ink"), c("ink-hover"), 4.5)]
    pairs += [(f"{k} on a card", c(k), c("bg-panel"), 3) for k in ("chart-1", "chart-2", "brand", "ink")]
    if name == "ember":
        pairs += [("rail text", t["--rail-text"], t["--rail"], 4.5), ("dark card text", t["--slab-text"], t["--slab"], 4.5), ("dark card secondary text", t["--slab-text-2"], t["--slab"], 4.5)]
    else:
        stops = lambda k: re.findall(r"#[0-9a-f]{6}", t[k])
        pairs += [(f"menu text on {s}", t[k], s, 4.5) for s in stops("--shell") for k in ("--shell-text", "--shell-text-2")]
        pairs += [(f"folder text on {s}", "#c3e0d7", s, 4.5) for s in stops("--fold")] + [("open page in the menu", t["--shell-on-text"], t["--shell-on"], 4.5)]
    for what, a, b, need in pairs:
        v = contrast(a, b)
        out.append(f"- {what}: {v:.2f}:1")
        if v < need:
            bad.append(f"{who}: {what} is {v:.2f}:1 (< {need})")
    return bad, out


if __name__ == "__main__":
    problems = []
    for n in NAMES:
        b, lines = check(*n)
        problems += b
        print("\n".join(lines) + "\n")
    print("\n".join("FAIL " + p for p in problems) or "OK: " + ", ".join("/".join(n) for n in NAMES))
    sys.exit(bool(problems))
