#!/usr/bin/env python3
"""Check the colours of the five designs by calculation and print the tables behind docs/DESIGNS.md.

  python3 scripts/check_designs.py        exit 1 on any failure (also run by tests/test_designs.py)

The tokens are put together the way a browser does it: shared foundation (static/hsf) -> LAC's brand file -> layout -> look or Orbit, in light and
dark. For each of the ten: neither LAC nor a look redefines a state colour; text, secondary text, brand text and the state text colours reach 4.5:1
(WCAG AA) on every ground a page uses; chart lines, capacity bars and the brand mark reach 3:1 on a card; the surfaces with colours of their own
(rail, dark frame, dark card, coloured shell, folder card, verdict card) carry readable text. Values a browser may lack (oklch) are checked in both
forms. What a colour check cannot say (overlap, cut-off words, looks) needs an eye: docs/DESIGNS.md. Stdlib only."""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "lac/static"
LAYOUT = {"ember": "ember", "classic": "classic", "arena": "ember", "dense": "classic", "orbit": "orbit"}      # look -> <html data-design>
SKINS = ("arena", "dense")                                                                                    # look -> <html data-skin>
NAMES = [(d, t) for d in LAYOUT for t in ("light", "dark")]
GROUNDS = ["page", "panel", "head", "surface", "hover", "muted", "active", "select"]
TEXT = ["text", "text-2", "text-3", "brand-text", "ok", "warn", "err", "info", "perm"]
CARDS = ["panel", "head", "surface"]      # state words are written on cards, never on a pressed or hovered control
STATE_TOKENS = re.compile(r"--hn-(ok|warn|err|info|perm)(-dot|-soft|-ring)?")


def strip(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def tokens(css: str, selector: str) -> dict[str, str]:
    """The custom properties of every rule with exactly this selector, at the top level of the file (not inside @supports or @media)."""
    return {k: v.strip() for block in re.findall(r"(?:^|\}|;)\s*" + re.escape(selector) + r"\s*\{([^{}]*)\}", re.sub(r"@(?:supports|media)[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", strip(css)), re.S)
            for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", block)}


def supported(css: str, selector: str) -> dict[str, str]:
    """The same inside @supports (color: oklch(…)): what a browser of today gets."""
    return {k: v for body in re.findall(r"@supports \(color: oklch[^{]*\{((?:[^{}]*\{[^{}]*\})*)\s*\}", strip(css)) for k, v in tokens(body, selector).items()}


def design(name: str, theme: str) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    """-> (tokens LAC or the look sets on top of the foundation, all tokens in effect, those of the frame)"""
    read = lambda f: (STATIC / f).read_text()
    lay, both = LAYOUT[name], lambda css, pre: tokens(css, pre) | tokens(css, f'{pre}[data-theme="{theme}"]')
    all_: dict[str, str] = {}
    base = read("hsf/dist/hn-foundation.css")
    for css in (base, read("hn/brands/lac.css")):
        all_ |= tokens(css, ":root") | tokens(css, ':root, [data-theme="light"]') | (tokens(css, '[data-theme="dark"]') if theme == "dark" else {})
    all_ |= both(base, f'[data-design="{lay}"]')
    own, frame = {}, {}
    if name in SKINS:
        for f in (f"hsf/dist/skins/{name}.css", f"css/skin-{name}.css"):
            own |= both(read(f), f':root[data-skin="{name}"]')
        root = f':root[data-skin="{name}"]'
        modern = supported(read(f"hsf/dist/skins/{name}.css"), root) | supported(read(f"hsf/dist/skins/{name}.css"), f'{root}[data-theme="{theme}"]')
        own |= {k + "|new": v for k, v in modern.items()}
        inner = re.search(r"\.hn-shell :is\(\.hn-side, \.hn-topbar, \.hn-statusbar\) \{([^{}]*)\}", strip(read(f"hsf/dist/skins/{name}.css")))
        frame = {k: v.strip() for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", inner[1])} if inner else {}
    if name == "orbit":
        own = both(read("css/orbit.css"), '[data-design="orbit"]')
    return own, all_ | own, all_ | own | frame


def lin(hexa: str) -> list[float]:
    v = [int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in v]


def with_lightness(hexa: str, light: float) -> str:
    """oklch(from <hexa> <light> c h), cut to sRGB"""
    r, g, b = lin(hexa)
    l_, m, s = (x ** (1 / 3) for x in (.4122214708 * r + .5363325363 * g + .0514459929 * b, .2119034982 * r + .6806995451 * g + .1073969566 * b, .0883024619 * r + .2817188376 * g + .6299787005 * b))
    a, bb = 1.9779984951 * l_ - 2.428592205 * m + .4505937099 * s, .0259040371 * l_ + .7827717662 * m - .808675766 * s
    c, h = math.hypot(a, bb), math.atan2(bb, a)
    a, bb = c * math.cos(h), c * math.sin(h)
    l_, m, s = ((light + x * a + y * bb) ** 3 for x, y in ((.3963377774, .2158037573), (-.1055613458, -.0638541728), (-.0894841775, -1.291485548)))
    rgb = (4.0767416621 * l_ - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l_ + 2.6097574011 * m - .3413193965 * s, -.0041960863 * l_ - .7034186147 * m + 1.707614701 * s)
    return "#" + "".join(f"{round(255 * (12.92 * x if x <= .0031308 else 1.055 * x ** (1 / 2.4) - .055)):02x}" for x in (min(1, max(0, x)) for x in rgb))


def value(t: dict[str, str], key: str) -> str:
    """The colour a token ends in: var() is followed, oklch(from …) is calculated."""
    v = t[key]
    for _ in range(9):
        if m := re.fullmatch(r"oklch\(from var\((--[\w-]+)\) ([\d.]+) c h\)", v):
            return with_lightness(value(t, m[1]), float(m[2]))
        if not (m := re.fullmatch(r"var\((--[\w-]+)\)", v)):
            break
        v = t[m[1]]
    if m := re.fullmatch(r"#([0-9a-f])([0-9a-f])([0-9a-f])", v):
        v = "#" + "".join(2 * x for x in m.groups())
    if not re.fullmatch(r"#[0-9a-f]{6}", v):
        raise ValueError(f"{key}: {v} is not a colour this check can read")
    return v


def contrast(a: str, b: str) -> float:
    la, lb = (sum(w * c for w, c in zip((.2126, .7152, .0722), lin(x))) for x in (a, b))
    return (max(la, lb) + .05) / (min(la, lb) + .05)


def surfaces(name: str, t: dict[str, str], f: dict[str, str]) -> list[tuple[str, str, str, float]]:
    """The pairs outside the ordinary page: (what, colour, ground, needed). Words 4.5, marks and icons 3."""
    c, fr = lambda k: value(t, "--hn-" + k), lambda k: value(f, "--hn-" + k)
    out = [("on-ink on ink", c("on-ink"), c("ink"), 4.5), ("on-ink on ink-hover", c("on-ink"), c("ink-hover"), 4.5), ("text on the remote target", c("text"), c("brand-soft"), 4.5), ("text of the remote icon", c("brand-text"), c("brand-soft"), 3)]
    out += [(f"{k} on a card", c(k), c("bg-panel"), 3) for k in ("chart-1", "chart-2", "brand", "ink")]
    out += [(f"{k} on its tint", c(k), c(k + "-soft"), 4.5) for k in ("ok", "warn", "err", "info", "perm")]
    art = c("rail") if LAYOUT[name] == "ember" else c("frame") if name == "dense" else c("code-bg")      # the sign-in panel; Orbit's is the shell below
    out += [("sign-in panel, small print", "#a1a1aa", art, 4.5)]
    if LAYOUT[name] == "ember":
        out += [("rail icon", c("rail-text"), c("rail"), 4.5), ("rail icon under the pointer", c("rail-strong"), c("rail-2"), 4.5), ("icon of the open section", c("rail-on-text"), c("rail-on"), 3)]
        if "--hn-rail-on|new" in t:
            out.append(("icon of the open section, oklch", value(t, "--hn-rail-on-text|new" if "--hn-rail-on-text|new" in t else "--hn-rail-on-text"), value(t, "--hn-rail-on|new"), 3))
        out += [("dark card text", c("slab-text"), c("slab"), 4.5), ("dark card secondary text", c("slab-text-2"), c("slab"), 4.5)] + [(f"dark card {k}", c(k), c("slab"), 3) for k in ("slab-chart-1", "slab-chart-2")]
        for v in ("ok", "warn", "crit"):      # the verdict card: its sentence, the rows on it, and the state colours written there
            out += [(f"text on verdict {v}", c("text"), c("verdict-" + v), 4.5), (f"text on a row of verdict {v}", c("text"), c("chip-" + v), 4.5), (f"ok mark on a row of verdict {v}", c("ok"), c("chip-" + v), 3)]
        out += [("warn word on a row", c("warn"), c("chip-warn"), 4.5), ("err word on a row", c("err"), c("chip-crit"), 4.5)]
    if name == "classic":
        out += [("menu text", c("text-nav"), c("bg-side"), 4.5), ("menu heading", c("text-3"), c("bg-side"), 4.5), ("open page in the menu", c("text"), c("bg-surface"), 4.5), ("its icon", c("brand"), c("bg-surface"), 3)]
    if name == "dense":
        out += [(f"frame {k}", fr(k), fr("frame"), 4.5) for k in ("text", "text-2", "text-nav", "brand")] + [("open page in the menu", fr("text"), fr("bg-active"), 4.5), ("target name", fr("on-ink"), fr("ink"), 4.5), ("badge text in the frame", fr("text"), fr("bg-surface"), 4.5)]
        out += [(f"{k} mark in the frame", fr(k), fr("bg-surface"), 3) for k in ("ok", "warn", "err", "perm")] + [("exit code", fr("ok"), fr("ok-soft"), 4.5), ("failed exit code", fr("err"), fr("err-soft"), 4.5)]
        out += [("frame brand, oklch", value(t, "--hn-frame-brand|new"), fr("frame"), 4.5)]
    if name == "orbit":
        stops = lambda k: re.findall(r"#[0-9a-f]{6}", t[k])
        out += [(f"menu text on {s}", value(t, k), s, 4.5) for s in stops("--shell") for k in ("--shell-text", "--shell-text-2")]
        out += [(f"folder text on {s}", "#c3e0d7", s, 4.5) for s in stops("--fold")] + [("open page in the menu", value(t, "--shell-on-text"), value(t, "--shell-on"), 4.5)]
    return out


def check(name: str, theme: str) -> tuple[list[str], list[str]]:
    """-> (problems, report lines)"""
    own, t, frame = design(name, theme)
    who, c = f"{name}/{theme}", lambda k: value(t, "--hn-" + k)
    bad = [f"{who}: {k} is a state colour and must not be redefined" for k in own if STATE_TOKENS.fullmatch(k)]
    out = [f"### {who}", "", "| ground | " + " | ".join(TEXT) + " |", "|---" * (len(TEXT) + 1) + "|"]
    for g in GROUNDS:
        row = [contrast(c(k), c("bg-" + g)) for k in TEXT]
        need = TEXT if g in CARDS else ["text", "text-2"] if g in ("active", "muted") else TEXT[:4]
        bad += [f"{who}: {k} on bg-{g} is {v:.2f}:1 (< 4.5)" for k, v in zip(TEXT, row) if k in need and v < 4.5]
        out.append(f"| bg-{g} `{c('bg-' + g)}` | " + " | ".join(f"{v:.2f}" for v in row) + " |")
    for what, a, b, need in surfaces(name, t, frame):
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
