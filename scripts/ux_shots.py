#!/usr/bin/env python3
"""Before/after UX screenshots at classroom viewports and browser zoom (v1.1 workspace review).

usage: LAC_URL=http://127.0.0.1:8041 LAC_PASS=... .venv/bin/python scripts/ux_shots.py OUTDIR [page[?query] ...]
Viewports: 1366x768, 1440x900, 1920x1080, 390x844; zoom 100 % and 110 % (110 % = CSS viewport / 1.1 at DPR 1.1,
which is what Chromium's page zoom does). Each shot also records page-level horizontal overflow and JS errors —
those numbers are a smoke test only; the screenshots are what gets reviewed.
Environment: VIEWPORTS=1366x768@100,1366x768@110 THEME=light|dark LANG_=ko|en SETUP=1 (fill the first-run form).
"""
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from first_setup import setup_code

URL = os.environ.get("LAC_URL", "http://127.0.0.1:8041")
USER = os.environ.get("LAC_USER", "admin")
PASS = os.environ["LAC_PASS"]
DEFAULT = "1366x768@100,1366x768@110,1440x900@100,1440x900@110,1920x1080@100,390x844@100"


def parse(spec):
    for item in spec.split(","):
        size, _, zoom = item.partition("@")
        w, hh = (int(x) for x in size.split("x"))
        yield w, hh, int(zoom or 100)


def login(page, lang, theme):
    page.goto(URL + "/")
    page.evaluate(f"localStorage.setItem('lac.lang','{lang}'); localStorage.setItem('lac.theme','{theme}'); sessionStorage.removeItem('lac.target'); localStorage.setItem('lac.target','local')")
    page.goto(URL + "/")
    page.wait_for_selector("form, .main", timeout=15000)
    if page.query_selector("form"):
        inputs = page.query_selector_all("form input")
        inputs[0].fill(USER)
        inputs[1].fill(PASS)
        if len(inputs) > 2:
            inputs[2].fill(PASS)
            inputs[3].fill(setup_code())        # needs the LAC_DATA_DIR of the LAC at LAC_URL
        page.click("form button[type=submit]")
        page.wait_for_selector(".main", timeout=15000)


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    pages = sys.argv[2:] or ["dashboard", "permissions", "compression", "topology", "infra"]
    theme, lang = os.environ.get("THEME", "light"), os.environ.get("LANG_", "ko")
    report = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        for w, hh, zoom in parse(os.environ.get("VIEWPORTS", DEFAULT)):
            z = zoom / 100
            ctx = b.new_context(viewport={"width": round(w / z), "height": round(hh / z)}, device_scale_factor=z)
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            login(page, lang, theme)
            for pg in pages:
                errors.clear()
                name, _, query = pg.partition("?")
                page.goto(f"{URL}/#/{name}" + (f"?{query}" if query else ""))
                page.wait_for_timeout(2500)
                over = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                f = out / f"{name}{'-' + query.replace('=', '_').replace('&', '_').replace('/', '_') if query else ''}-{w}x{hh}@{zoom}-{lang}-{theme}.png"
                page.screenshot(path=str(f))
                report.append({"page": pg, "viewport": f"{w}x{hh}@{zoom}", "page_h_overflow_px": over, "errors": list(errors), "file": f.name})
            ctx.close()
        b.close()
    (out / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    bad = [r for r in report if r["errors"] or r["page_h_overflow_px"] > 0]
    print(f"{len(report)} shots, {len(bad)} with JS errors or page-level horizontal overflow")
    for r in bad:
        print(" ", r["page"], r["viewport"], r["page_h_overflow_px"], r["errors"][:2])


if __name__ == "__main__":
    main()
