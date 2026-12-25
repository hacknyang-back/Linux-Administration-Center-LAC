#!/usr/bin/env python3
"""README screenshots with publishable display data.

The screens are real LAC pages of a separate dev instance, but before each capture the visible host name, account name,
home path and LAN address are replaced in the page text with synthetic ones (SUBST), and the "helper outdated" banner of
a dev VM is hidden. Files shown are synthetic demo files under /tmp/lac-demo (created here). Nothing is sent anywhere.

usage: LAC_PASS=... LAC_URL=http://127.0.0.1:8012 SUBST="real=fake,…" python scripts/readme_shots.py OUTDIR shot [shot ...]
shots: dashboard dashboard-en ssh time topology proxy editor save files firewall services security
env SUBST (required: what to replace — kept out of the repository on purpose)
    TARGET=name   registered test node for 'proxy' and 'topology-proxy' (a site with proxy targets must be loaded there)
"""
import os
import shutil
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = os.environ.get("LAC_URL", "http://127.0.0.1:8012")
PASS = os.environ["LAC_PASS"]
SUBST = [tuple(x.split("=", 1)) for x in os.environ["SUBST"].split(",") if "=" in x]
DEMO = Path("/tmp/lac-demo/site")
FILES = {
    "nginx-site.conf": "# demo reverse proxy site\nupstream app {\n    server 127.0.0.1:8080;\n}\n\nserver {\n    listen 80;\n    server_name demo.example;\n"
                       "    access_log /var/log/nginx/demo.access.log;\n\n    location / {\n        proxy_pass http://app;\n        proxy_set_header Host $host;\n    }\n}\n",
    "demo.service": "[Unit]\nDescription=Demo worker\nAfter=network-online.target\n\n[Service]\nUser=www-data\nExecStart=/usr/local/bin/demo-worker --port 8080\n"
                    "Restart=on-failure\nRestartSec=5s\nPrivateTmp=true\n\n[Install]\nWantedBy=multi-user.target\n",
    "app.yaml": "server:\n  port: 8080\n  tls: false\nlogging:\n  level: info\n",
    "access-1.log": "GET / 200\n", "access-2.log": "GET /health 200\n",
}

SANITIZE = """(pairs) => {
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const fix = s => pairs.reduce((a, [k, v]) => a.split(k).join(v), s);
  for (let n = w.nextNode(); n; n = w.nextNode()) { const v = fix(n.nodeValue); if (v !== n.nodeValue) n.nodeValue = v; }
  document.querySelectorAll('[title]').forEach(e => e.title = fix(e.title));
  document.querySelectorAll('input').forEach(e => { e.value = fix(e.value); });
  document.querySelectorAll('.helper-warning').forEach(e => { e.style.display = 'none'; });
}"""


def demo_files():
    shutil.rmtree(DEMO.parent, ignore_errors=True)
    (DEMO / "html").mkdir(parents=True)
    for name, text in FILES.items():
        (DEMO / name).write_text(text)


def login(page, theme, lang):
    page.goto(URL + "/")
    page.evaluate(f"localStorage.setItem('lac.lang','{lang}'); localStorage.setItem('lac.theme','{theme}'); sessionStorage.removeItem('lac.target'); localStorage.setItem('lac.target','local')")
    page.goto(URL + "/")
    page.wait_for_selector("form, .main", timeout=15000)
    if page.query_selector("form"):
        i = page.query_selector_all("form input")
        i[0].fill("admin")
        i[1].fill(PASS)
        page.click("form button[type=submit]")
        page.wait_for_selector(".main", timeout=15000)


def select_target(page, name):
    tid = page.evaluate("async n => { const d = await (await fetch('/api/servers', { headers: { 'X-CSRF-Token': localStorage.getItem('lac.csrf') } })).json(); return (d.servers || d.items || d).find(s => s.name === n)?.id; }", name)
    assert tid, f"{name} is not registered"
    page.evaluate(f"sessionStorage.setItem('lac.target','{tid}'); localStorage.setItem('lac.target','{tid}')")
    page.reload()
    page.wait_for_selector(".main")


def go(page, route, wait=".main .card, .main .lv-wrap", settle=1.5):
    page.goto(f"{URL}/{route}")
    page.wait_for_selector(wait, timeout=30000)
    page.wait_for_load_state("networkidle", timeout=60000)
    time.sleep(settle)


def scroll_to(page, text):
    page.locator(".card-head, .lv-sec", has_text=text).first.evaluate("e => e.scrollIntoView({block: 'start'})")
    time.sleep(0.4)


def snap(page, out, name):
    page.evaluate(SANITIZE, SUBST)
    time.sleep(0.2)
    page.screenshot(path=str(out / f"{name}.png"))
    print("saved", name)


def shoot(page, out, shot):
    if shot in ("dashboard", "dashboard-en"):
        go(page, "#/dashboard", ".live-badge", 45 if os.environ.get("CHARTS") else 8)       # let the live charts fill
    elif shot == "ssh":
        go(page, "#/svc/ssh/overview", ".svc-flow")
        scroll_to(page, "로그인 구조")
    elif shot == "time":
        go(page, "#/svc/time/overview", ".svc-flow")
        scroll_to(page, "시간이 오는 곳")
    elif shot == "topology":
        go(page, "#/topology?view=live", "[data-testid=lv-node]")
    elif shot == "proxy":
        select_target(page, os.environ["TARGET"])
        go(page, "#/svc/nginx/overview", ".svc-flow")
        scroll_to(page, "리버스 프록시")
    elif shot == "editor":
        go(page, f"#/permissions?path={DEMO}&file={DEMO}/nginx-site.conf&open=1", ".cm-editor")
    elif shot == "save":                    # preview before a change: diff, the call that will run, how it is verified
        go(page, f"#/permissions?path={DEMO}&file={DEMO}/nginx-site.conf&open=1", ".cm-editor")
        page.click("[data-testid=ed-toggle]")
        page.click(".cm-content")
        page.keyboard.press("Control+End")
        page.keyboard.type("# health check\n")
        time.sleep(0.4)
        page.click("[data-testid=ed-save]")
        page.wait_for_selector(".modal.sheet")
        time.sleep(1.5)
    elif shot == "files":
        go(page, f"#/permissions?path={DEMO}", "tr.clickable")
    elif shot == "firewall":
        go(page, "#/firewall")
    elif shot == "services":
        go(page, "#/services", "table tbody tr")
    elif shot == "security":
        go(page, "#/security")
    else:
        sys.exit(f"unknown shot {shot}")
    snap(page, out, shot)


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    demo_files()
    errors = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        for shot in sys.argv[2:]:
            ctx = b.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            english = shot == "dashboard-en"
            login(page, "dark" if english else "light", "en" if english else "ko")
            shoot(page, out, shot)
            ctx.close()
        b.close()
    shutil.rmtree(DEMO.parent, ignore_errors=True)
    if errors:
        sys.exit(f"JavaScript errors: {errors[:5]}")


if __name__ == "__main__":
    main()
