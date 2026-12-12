#!/usr/bin/env python3
"""README screenshots with publishable display data (v1.1).

The screens are real LAC pages of a separate dev instance, but before each capture the visible host name, account name,
home path and LAN address are replaced in the page text with synthetic ones (SUBST), and the "helper outdated" banner of
the dev VM is hidden. Files shown are synthetic demo files under /tmp/lac-demo. Nothing is sent anywhere.

usage: LAC_PASS=... LAC_URL=http://127.0.0.1:8041 python scripts/readme_shots.py OUTDIR shot [shot ...]
shots: editor save topology dashboard explorer-after explorer-before (explorer-before expects LAC_URL of a v1.0.1 instance)
env SUBST="real=fake,real2=fake2" (required: what to replace — kept out of the repository on purpose)
"""
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = os.environ.get("LAC_URL", "http://127.0.0.1:8041")
PASS = os.environ["LAC_PASS"]
SUBST = [tuple(x.split("=", 1)) for x in os.environ["SUBST"].split(",") if "=" in x]
DEMO = "/tmp/lac-demo/site"

SANITIZE = """(pairs) => {
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const fix = s => pairs.reduce((a, [k, v]) => a.split(k).join(v), s);
  for (let n = w.nextNode(); n; n = w.nextNode()) { const v = fix(n.nodeValue); if (v !== n.nodeValue) n.nodeValue = v; }
  document.querySelectorAll('[title]').forEach(e => e.title = fix(e.title));
  document.querySelectorAll('.helper-warning').forEach(e => { e.style.display = 'none'; });
  document.querySelectorAll('.topbar .badge.warn, .topbar .badge.perm-req').forEach(e => { e.style.visibility = 'hidden'; });
  document.querySelectorAll('.host-card .dot').forEach(e => { e.style.visibility = 'hidden'; });
}"""


def login(page, theme="light", lang="ko"):
    page.goto(URL + "/")
    page.evaluate(f"localStorage.setItem('lac.lang','{lang}'); localStorage.setItem('lac.theme','{theme}'); sessionStorage.removeItem('lac.target'); localStorage.setItem('lac.target','local')")
    page.goto(URL + "/")
    page.wait_for_selector("form, .app", timeout=15000)
    if page.query_selector("form"):
        i = page.query_selector_all("form input")
        i[0].fill("admin"); i[1].fill(PASS)
        page.click("form button[type=submit]")
        page.wait_for_selector(".app", timeout=15000)


def snap(page, out, name):
    page.evaluate(SANITIZE, SUBST)
    time.sleep(0.2)
    page.screenshot(path=str(out / f"{name}.png"))
    print("saved", name)


def main():
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        for shot in sys.argv[2:]:
            vp = {"width": 1366, "height": 768} if shot.startswith("explorer") else {"width": 1440, "height": 900}
            z = 1.1 if shot.startswith("explorer") else 1
            ctx = b.new_context(viewport={"width": round(vp["width"] / z), "height": round(vp["height"] / z)}, device_scale_factor=z)
            page = ctx.new_page()
            login(page)
            if shot in ("editor", "save"):
                page.goto(URL + f"/#/permissions?path={DEMO}&file={DEMO}/nginx-site.conf&open=1")
                page.wait_for_selector(".cm-editor", timeout=15000)
                page.click("[data-testid=ed-toggle]"); page.click(".cm-content")
                # inside server { }: end of the /api/ location block (2 lines above the file end), auto-indent does the spaces
                page.keyboard.press("Control+End"); page.keyboard.press("ArrowUp"); page.keyboard.press("ArrowUp"); page.keyboard.press("End")
                page.keyboard.press("Enter"); page.keyboard.press("Enter"); page.keyboard.type("location /health { return 200 'ok'; }")
                time.sleep(0.4)
                if shot == "editor":
                    snap(page, out, "v1.1-editor")
                else:
                    page.click("[data-testid=ed-save]"); page.wait_for_selector(".modal.sheet"); time.sleep(1.2)
                    snap(page, out, "v1.1-save")
            elif shot == "dashboard":
                page.goto(URL + "/#/dashboard"); page.wait_for_selector(".gauge-tile", timeout=15000); time.sleep(2.5)
                snap(page, out, "v1.1-dashboard")
            elif shot == "topology":
                page.goto(URL + "/#/topology?view=live"); page.wait_for_selector("[data-testid=lv-node]", timeout=20000); time.sleep(0.5)
                snap(page, out, "v1.1-topology")
            elif shot in ("explorer-after", "explorer-before"):
                page.goto(URL + f"/#/compression?path={DEMO}"); page.wait_for_selector("tr.clickable", timeout=15000); time.sleep(0.6)
                snap(page, out, f"v1.1-{shot}")
            ctx.close()
        b.close()


if __name__ == "__main__":
    main()
