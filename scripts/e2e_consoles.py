#!/usr/bin/env python3
"""Service console browser check against a throwaway LAC instance (never the real data dir, changes nothing on the system).

usage: .venv/bin/python scripts/e2e_consoles.py OUTDIR

Real part: routing, this machine's actual service summaries, the target pinned to a temporary sshd on 127.0.0.1 (same machine,
not a real remote node). Fixture part (screenshots named fixture-*): console API responses are replaced in the browser to show
states this machine does not have (DNS / DHCP are not installed here). Fixtures test the screen, not a server.
"""
from __future__ import annotations

import getpass
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import e2e_fleet as F  # noqa: E402 — shared helpers: temp sshd, overflow measure, result list
import svc_fixtures as X  # noqa: E402
from first_setup import first_admin  # noqa: E402

ROOT = F.ROOT
PORT = 8013
URL = f"http://127.0.0.1:{PORT}"
PASS = "Lac-Ui-Consoles-1"
VIEWS = [("1366-ko-light", 1366, 768, "ko", "light"), ("1440-en-dark", 1440, 900, "en", "dark"), ("1920-ko-dark", 1920, 1080, "ko", "dark"),
         ("1242-en-light", 1242, 698, "en", "light"), ("390-ko-light", 390, 844, "ko", "light"), ("390-en-dark", 390, 844, "en", "dark")]
check = F.check


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="lac-e2e-consoles-"))
    env = {**os.environ, "LAC_DATA_DIR": str(tmp / "data"), "LAC_CONFIG": str(tmp / "c.json"), "LAC_PORT": str(PORT)}
    proc = sshd_pid = None
    try:
        sshd_port, sshd_pid = F.start_sshd(tmp / "sshd")
        proc = subprocess.Popen([str(ROOT / "run.sh")], cwd=ROOT, env=env, stdout=open(tmp / "server.log", "w"),
                                stderr=subprocess.STDOUT, start_new_session=True)
        for _ in range(60):
            try:
                httpx.get(URL + "/", timeout=1)
                break
            except httpx.HTTPError:
                time.sleep(0.5)
        run(out, tmp, sshd_port)
    finally:
        if proc:
            proc.terminate()
            proc.wait(10)
        if sshd_pid:
            os.kill(sshd_pid, 15)
    bad = [r for r in F.results if not r[1]]
    (out / "result.json").write_text(json.dumps(F.results, indent=1, ensure_ascii=False))
    print(f"\n{len(F.results) - len(bad)}/{len(F.results)} passed")
    sys.exit(1 if bad else 0)


def run(out: Path, tmp: Path, sshd_port: int):
    api = httpx.Client(base_url=URL, timeout=60)
    first_admin(api, PASS, tmp / "data").raise_for_status()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1366, "height": 768})
        errors: list[str] = []
        ctx.on("weberror", lambda e: errors.append(str(e.error)[:200]))

        def open_page(path, routes=(), lang="ko", theme="light", size=None, target="local"):
            pg = ctx.new_page()
            if size:
                pg.set_viewport_size({"width": size[0], "height": size[1]})
            pg.on("console", lambda m: m.type == "error" and "Failed to load resource" not in m.text and errors.append(m.text[:200]))
            pg.goto(URL + "/")
            if pg.wait_for_selector("form, .main").evaluate("e => e.tagName") == "FORM":
                inputs = pg.query_selector_all("form input")
                inputs[0].fill("admin")
                inputs[1].fill(PASS)
                pg.click("form button[type=submit]")
                pg.wait_for_selector(".main")
            pg.evaluate(f"localStorage.setItem('lac.lang','{lang}'); localStorage.setItem('lac.theme','{theme}'); sessionStorage.setItem('lac.target','{target}'); localStorage.setItem('lac.target','{target}')")
            for pattern, body in routes:
                X.route(pg, pattern, body)
            pg.goto(URL + "/" + path)
            pg.reload()
            settle(pg)
            return pg

        def settle(pg):
            pg.wait_for_timeout(300)
            for _ in range(50):
                if pg.evaluate("() => !document.querySelector('.main .loading')"):
                    break
                pg.wait_for_timeout(200)
            pg.wait_for_timeout(200)

        main_text = lambda pg: pg.inner_text(".main")
        only = os.environ.get("E2E_ONLY")      # debugging: run only these fixture check groups (comma-separated names)
        if only:
            for fn in X.CHECKS:
                if fn.__name__ in only.split(","):
                    fn(open_page, settle, check, out, main_text)
            return

        # ------------------------------------------------------------- C2: routing
        pg = open_page("#/svc/dns/records")
        check("console route: infra menu stays selected", pg.evaluate("() => document.querySelector('a.active[data-id]')?.dataset.id") == "infra")
        check("console route: crumb names the service", "DNS" in pg.inner_text(".crumb, .hn-crumb"), pg.inner_text(".crumb, .hn-crumb"))
        check("console route: title", pg.title().startswith("DNS"), pg.title())
        pg.close()
        pg = open_page("#/audit?q=dns.")
        check("audit ?q= fills the search", pg.input_value(".main input[type=search]") == "dns.")
        pg.close()

        # ------------------------------------------------------------- C3: common workspace (this machine, real)
        pg = open_page("#/svc/dns")
        check("real: DNS not installed is said, not shown empty", "설치되어 있지 않" in main_text(pg), main_text(pg)[:300])
        check("real: install button", pg.locator(".main button", has_text="설치").count() >= 1)
        pg.screenshot(path=out / "real-dns-not-installed.png", full_page=True)
        pg.close()
        pg = open_page("#/svc/nothing-here")
        check("unknown console: list of consoles instead of a blank page", "DNS" in main_text(pg) and "DHCP" in main_text(pg), main_text(pg)[:200])
        pg.close()
        pg = open_page("#/infra")
        check("overview keeps all ten service cards", pg.locator(".infra-grid > .card").count() == 10)
        pg.screenshot(path=out / "real-infra-overview.png", full_page=True)
        pg.close()

        # ------------------------------------------------------------- C3: states (fixtures)
        pg = open_page("#/svc/dns/zones", X.dns(state="stopped"))
        check("fixture stopped: configuration still shown", "lab.test" in main_text(pg), main_text(pg)[:300])
        check("fixture stopped: says it is not running", "실행 중이 아" in main_text(pg))
        pg.screenshot(path=out / "fixture-dns-stopped.png", full_page=True)
        pg.close()
        pg = open_page("#/svc/dhcp/leases", X.dhcp(state="running", events="permission"))
        pg.locator(".main .tabs button", has_text="로그").click()
        settle(pg)
        check("fixture permission: says permission is needed", "권한이 필요" in main_text(pg), main_text(pg)[:300])
        pg.screenshot(path=out / "fixture-dhcp-events-permission.png", full_page=True)
        pg.close()

        # ------------------------------------------------------------- F3: reload, detail panel, editor, unreachable server
        pg = open_page("#/svc/dns/records?zone=lab.test", X.dns())
        pg.reload()
        settle(pg)
        check("reload keeps the tab and the chosen zone", "#/svc/dns/records?zone=lab.test" in pg.url and "lab.test" in main_text(pg)
              and "records" in pg.url, pg.url)
        pg.close()
        pg = open_page("#/svc/samba/shares", X.samba())
        pg.locator(".main tbody tr").first.click()
        pg.wait_for_timeout(600)
        check("a share row opens its detail panel", pg.locator(".drawer").count() == 1 and "lac-test-share" in pg.inner_text(".drawer"))
        pg.screenshot(path=out / "fixture-samba-share-detail.png")
        pg.close()
        pg = open_page("#/svc/ssh")                  # this machine: reading sshd_config changes nothing
        pg.locator(".main .cfg-path", has_text="sshd_config").first.locator("button", has_text="열기").click()
        pg.wait_for_timeout(1500)
        check("real: the configuration opens in the shared editor", pg.locator(".modal, .editor-modal, dialog").count() >= 1
              and "sshd_config" in pg.inner_text("body"), pg.inner_text("body")[:200])
        pg.screenshot(path=out / "real-ssh-config-editor.png")
        pg.close()
        down = api.post("/api/servers", json={"name": "lac-test-down", "host": "127.0.0.1", "port": 1, "username": getpass.getuser(), "user": getpass.getuser()}).json()
        pg = open_page("#/svc/ssh", target=str(down["id"]))
        t_down = main_text(pg)
        check("unreachable server: said so, nothing from this machine and no 'not installed'",
              "설치되어 있지 않" not in t_down and "openssh-server" not in t_down and ("연결" in t_down or "읽지 못" in t_down), t_down[:400])
        pg.screenshot(path=out / "real-unreachable.png", full_page=True)
        pg.close()

        # ------------------------------------------------------------- target pinning with a console open
        user = getpass.getuser()
        up = api.post("/api/servers", json={"name": "lac-test-up", "host": "127.0.0.1", "port": sshd_port, "user": user}).json()
        (tmp / "sshd" / "authorized_keys").write_text(api.post("/api/servers/key").json()["public_key"] + "\n")
        keys = api.post(f"/api/servers/{up['id']}/hostkey/scan").json()["keys"]
        api.post(f"/api/servers/{up['id']}/hostkey/trust", json={"fingerprints": [k["fingerprint"] for k in keys]})
        pg = open_page("#/svc/dns", target=str(up["id"]))
        check("remote console: header names the server", "lac-test-up" in pg.inner_text(".tgt-chip, .hn-target"), pg.inner_text(".tgt-chip, .hn-target"))
        sent: list[str] = []
        pg.on("request", lambda q: "/api/infra" in q.url and sent.append(q.headers.get("x-lac-target", "")))
        pg.locator(".main .page-head button", has_text="새로고침").click()
        settle(pg)
        check("remote console: every read goes to that server", sent and set(sent) == {str(up["id"])}, sent)
        other = open_page("#/dashboard", target="local")       # another tab switches to the manager
        sent.clear()
        pg.locator(".main .page-head button", has_text="새로고침").click()
        settle(pg)
        check("remote console: another tab cannot move its reads", sent and set(sent) == {str(up["id"])}, sent)
        other.close()
        pg.locator(".host-card, .hn-server-card").click()
        sent.clear()
        pg.locator(".drawer .tgt-row, .drawer button", has_text=re.compile("로컬|local", re.I)).first.click()
        settle(pg)
        check("switching the server reloads the console for it", sent and set(sent) <= {"local"}, sent)
        check("switching the server drops the old server's screen", "lac-test-up" not in pg.inner_text(".tgt-chip, .hn-target"))
        pg.close()

        # ------------------------------------------------------------- full product audit: switching servers with things open
        pg = open_page("#/users", target="local")
        pg.locator(".main tbody tr").first.click()
        pg.wait_for_selector(".drawer")
        pg.locator(".host-card, .hn-server-card").click()
        pg.locator(".drawer button", has_text="lac-test-up").first.click()
        settle(pg)
        check("audit switch: a detail panel of the old server is closed by a server switch", pg.locator(".drawer").count() == 0 and "lac-test-up" in pg.inner_text(".tgt-chip, .hn-target"),
              pg.locator(".drawer").all_inner_texts()[:1])
        late = pg.evaluate("""async () => {
          const m = await import('/static/js/api.js'); const f = window.fetch, old = m.getTarget();
          window.fetch = (...a) => new Promise(r => setTimeout(() => r(f(...a)), 400));
          let got = 'dropped'; m.api.get('/api/meta').then(() => { got = 'painted'; });
          m.setTarget('local'); await new Promise(r => setTimeout(r, 1200)); m.setTarget(old); window.fetch = f; return got; }""")
        check("audit switch: an answer for the server that was selected before is dropped", late == "dropped", late)
        pg.close()
        pg = open_page("#/svc/ssh/overview", target="local")
        pg.locator(".main button", has_text="재시작").first.click()
        pg.wait_for_selector(".modal .cmd")
        check("audit switch: an action dialog names the server it will run on (the manager too)", os.uname().nodename in pg.inner_text(".modal"), pg.inner_text(".modal")[:300])
        pg.close()
        f = tmp / "lac-test-batch.sh"
        f.write_text("#!/bin/sh\n")
        f.chmod(0o755)
        pg = open_page("#/dashboard", target="local")
        pg.evaluate("""p => import('/static/js/actions.js').then(m => { m.runBatch('chmod 4755', [{ action: 'file.chmod', args: { path: p, mode: '4755' }, label: p }]); })""", str(f))
        pg.wait_for_selector(".modal .cmd")
        body, run_disabled = pg.inner_text(".modal"), pg.locator(".modal-foot .btn.primary").is_disabled()
        check("audit bulk: every item is previewed (command + guard) and confirm guards need the admin's tick",
              "chmod" in body and "SetUID" in body and run_disabled and pg.locator(".modal input[type=checkbox]").count() == 1, body[:300])
        pg.locator(".modal-foot .btn", has_text="취소").click()
        check("audit bulk: cancelling runs nothing", oct(f.stat().st_mode & 0o7777) == "0o755", oct(f.stat().st_mode))
        pg.close()

        keys = set()
        for f in (Path(__file__).resolve().parent.parent / "lac/static/js").rglob("*.js"):
            keys |= set(re.findall(r"'((?:inf|svc|prov|nav|sto|dns|dhcp|nfs|smb|web|tc|sshc|tm|db|sc|srv)\.[a-z0-9_.]+)':\s*\[", f.read_text()))
        # ------------------------------------------------------------- layouts, languages, themes (fixtures)
        pages = [("dns-zones", "#/svc/dns/zones", X.dns()), ("dns-records", "#/svc/dns/records?zone=lab.test", X.dns()),
                 ("dhcp-pools", "#/svc/dhcp/pools", X.dhcp()), ("dhcp-leases", "#/svc/dhcp/leases", X.dhcp())] + X.extra_pages()
        for name, w, h, lang, theme in VIEWS:
            for label, path, routes in pages:
                pg = open_page(path, routes, lang=lang, theme=theme, size=(w, h))
                m = pg.evaluate(F.OVERFLOW)
                raw = [k for k in keys if re.search(rf"(?<![\w.]){re.escape(k)}(?![\w.])", pg.inner_text(".main"))]
                check(f"fixture {label} {name}: no untranslated keys", not raw, raw[:5])
                dup = pg.evaluate("""() => [...document.querySelectorAll('.main .card-head')].map(h => [...h.querySelectorAll('.prov')].map(x => x.textContent))
                  .filter(a => new Set(a).size !== a.length)""")
                check(f"fixture {label} {name}: no card names the same source twice", not dup, dup[:3])
                check(f"fixture {label} {name}: no overflow, no tiny text",
                      m["doc"] <= 0 and m["main"] <= 0 and m["table"] <= 0 and not m["over"] and not m["small"], m)
                pg.screenshot(path=out / f"fixture-{label}-{name}.png", full_page=True)
                pg.close()
        X.console_checks(open_page, settle, check, out)
        check("no JavaScript errors", not errors, errors[:5])
        browser.close()


if __name__ == "__main__":
    main()
