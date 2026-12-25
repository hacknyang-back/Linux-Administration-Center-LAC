#!/usr/bin/env python3
"""Take screenshots of LAC pages with Playwright (design modes, ko/en, widths) and report JS errors.

usage: LAC_URL=http://127.0.0.1:18710 LAC_USER=admin LAC_PASS=... .venv/bin/python scripts/screenshots.py OUTDIR [page ...]
Default variants: ko-light-1440, en-dark-1440 (NARROW=1 adds ko-light-390). Full matrix (light/dark = classic design):
  MODES=light,dark,ember,ember-dark,arena,arena-dark,dense,dense-dark,orbit,orbit-dark LANGS=ko,en WIDTHS=1440,820,390   (any of the three; missing ones default to light / ko / 1440)
The page name `login` is the signed-out screen. FULL=1 = whole page, WAIT=ms per page.
"""
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from first_setup import setup_code

URL = os.environ.get("LAC_URL", "http://127.0.0.1:18710")
USER = os.environ.get("LAC_USER", "admin")
PASS = os.environ["LAC_PASS"]
PAGES = ["dashboard", "servers", "users", "groups", "permissions", "network", "firewall", "processes", "services", "logs", "packages",
         "scheduler", "storage", "encryption", "compression", "backup", "integrity", "guide", "audit", "terminal", "settings"]


HEIGHTS = {1440: 900, 820: 1180, 390: 844}


def split_mode(mode):
    """light | dark = the classic design; ember, arena, dense, orbit, each also with -dark -> (design, brightness)"""
    name, _, dark = mode.partition("-")
    return (name, "dark" if dark else "light") if name in ("ember", "classic", "arena", "dense", "orbit") else ("classic", mode)


def set_mode(page, lang, mode):
    """Stored the way lac/static/js/theme.js reads it."""
    design, theme = split_mode(mode)
    page.evaluate(f"localStorage.setItem('lac.lang','{lang}'); localStorage.setItem('lac.theme','{theme}'); localStorage.setItem('lac.design','{design}')")


def login(page, lang, theme):
    page.goto(URL + "/")
    set_mode(page, lang, theme)
    page.goto(URL + "/")
    page.wait_for_selector("form, .main", timeout=10000)
    if page.query_selector("form"):
        inputs = page.query_selector_all("form input")
        inputs[0].fill(USER)
        inputs[1].fill(PASS)
        if len(inputs) > 2:
            inputs[2].fill(PASS)
            inputs[3].fill(setup_code())        # needs the LAC_DATA_DIR of the LAC at LAC_URL
        page.click("form button[type=submit]")
        page.wait_for_selector(".main", timeout=10000)


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    pages = sys.argv[2:] or PAGES
    variants = [("ko", "light", 1440, 900), ("en", "dark", 1440, 900)]
    if os.environ.get("NARROW"):
        variants.append(("ko", "light", 390, 844))
    if any(k in os.environ for k in ("MODES", "LANGS", "WIDTHS")):
        get = lambda k, d: os.environ.get(k, d).split(",")
        variants = [(lang, mode, int(w), HEIGHTS.get(int(w), 900)) for mode in get("MODES", "light") for lang in get("LANGS", "ko") for w in get("WIDTHS", "1440")]
    errors = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        for lang, theme, w, hgt in variants:
            ctx = b.new_context(viewport={"width": w, "height": hgt}, locale="ko-KR" if lang == "ko" else "en-US")
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(f"{lang}/{theme}: {e}"))
            page.on("console", lambda m: m.type == "error" and errors.append(f"console {m.text}"))
            if "login" in pages:
                page.goto(URL + "/")
                set_mode(page, lang, theme)
                page.reload()
                page.wait_for_selector("form")
                page.wait_for_timeout(400)
                page.screenshot(path=str(out / f"login-{lang}-{theme}-{w}.png"))
            login(page, lang, theme)
            for name in [n for n in pages if n != "login"]:
                page.goto(f"{URL}/#/{name}")
                page.wait_for_timeout(int(os.environ.get("WAIT", "1800")))
                page.screenshot(path=str(out / f"{name}-{lang}-{theme}-{w}.png"), full_page=bool(os.environ.get("FULL")))
            ctx.close()
        b.close()
    for e in errors:
        print("ERROR", e)
    print(f"{len(errors)} errors; screenshots in {out}")
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
