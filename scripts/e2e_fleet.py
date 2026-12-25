#!/usr/bin/env python3
"""Fleet Overview browser check against a throwaway LAC instance (never the real data dir).

usage: .venv/bin/python scripts/e2e_fleet.py OUTDIR

Real part: the manager itself plus servers registered to a temporary non-root sshd on 127.0.0.1 (real SSH, but the SAME
machine — not a real remote node) and to a closed port. Fixture part (files named fixture-*): /api/fleet responses are
replaced in the browser to show warning / critical / stale rows. Changes nothing on the system.
"""
from __future__ import annotations

import getpass
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

from first_setup import first_admin

ROOT = Path(__file__).resolve().parent.parent
PORT = 8012
URL = f"http://127.0.0.1:{PORT}"
PASS = "Lac-Ui-Fleet-1"
VIEWS = [("1366-ko-light", 1366, 768, "ko", "light"), ("1440-en-dark", 1440, 900, "en", "dark"), ("1920-ko-dark", 1920, 1080, "ko", "dark"),
         ("1024-en-light", 1024, 768, "en", "light"), ("390-ko-light", 390, 844, "ko", "light"), ("390-en-dark", 390, 844, "en", "dark")]
OVERFLOW = """() => { const m = document.querySelector('.main');
  const over = [...m.querySelectorAll('*')].filter(e => { const r = e.getBoundingClientRect(); return r.width && r.right > m.getBoundingClientRect().right + 2; })
    .slice(0, 8).map(e => e.tagName + '.' + e.className);
  const small = [...m.querySelectorAll('*')].filter(e => e.offsetWidth && !e.classList.contains('arrow') && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())
    && parseFloat(getComputedStyle(e).fontSize) < 11).map(e => e.tagName + '.' + e.className + ' ' + getComputedStyle(e).fontSize).slice(0, 8);
  const t = m.querySelector('.table-wrap');
  return { doc: document.documentElement.scrollWidth - innerWidth, main: m.scrollWidth - m.clientWidth, table: t ? t.scrollWidth - t.clientWidth : 0, over, small }; }"""

results: list[tuple[str, bool, str]] = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), str(detail)[:300]))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {str(detail)[:300]}"))


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_sshd(d: Path):
    d.mkdir()
    port = free_port()
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(d / "hostkey")], check=True)
    (d / "authorized_keys").touch(mode=0o600)
    (d / "config").write_text(f"Port {port}\nListenAddress 127.0.0.1\nHostKey {d / 'hostkey'}\nPidFile {d / 'pid'}\n"
                              f"AuthorizedKeysFile {d / 'authorized_keys'}\nUsePAM no\nPasswordAuthentication no\n"
                              "KbdInteractiveAuthentication no\nStrictModes no\n")
    subprocess.run(["/usr/sbin/sshd", "-f", str(d / "config"), "-E", str(d / "log")], check=True)
    # sshd creates the pid file before writing the number: wait for the content, not only the file
    for _ in range(100):
        pid = (d / "pid").read_text().strip() if (d / "pid").exists() else ""
        if pid.isdigit():
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
                return port, int(pid)
            except OSError:
                pass
        time.sleep(0.1)
    raise RuntimeError(f"temporary sshd did not start: {(d / 'log').read_text()[-300:] if (d / 'log').exists() else 'no log'}")


def fixture(real: dict, lang: str) -> dict:
    """Warning / critical / stale rows built on the real payload shape — a picture of the rules, not a measurement."""
    base = json.loads(json.dumps(real))
    local = base["items"][0]
    gb = 1024 ** 3

    def row(i, name, state, cpu, mem, disk, failed, reasons, connection="ok", current=True, last=True):
        d = {"os": "Ubuntu 22.04.5 LTS", "uptime": 1000, "cpu": {"pct": cpu, "window_s": 30, "judged": True},
             "mem": {"pct": mem, "used": int(mem / 100 * 4 * gb), "total": 4 * gb}, "failed": failed,
             "disks": [], "disk": {"mount": "/var/lib/mysql-data", "pct": disk, "avail": 3 * gb, "size": 40 * gb}}
        now = base["now"]
        return {**local, "id": i, "local": False, "name": name, "role": "DB", "address": f"lac@192.0.2.{i}:22", "os": d["os"],
                "state": state, "reasons": reasons, "connection": connection, "collection": "ok" if current else "failed",
                "collecting": False, "current": d if current else None, "collected_at": now if current else None,
                "last_ok": None if current or not last else {"at": now - 7200, "data": d}}

    base["items"] += [
        row(11, "lac-test-crit", "crit", 97.2, 93.0, 95, ["mariadb.service", "lac-test-x.service"],
            [{"k": "cpu", "level": "crit", "v": "97%"}, {"k": "mem", "level": "crit", "v": "93%"}, {"k": "disk", "level": "crit", "v": "/var/lib/mysql-data 95%"},
             {"k": "svc", "level": "crit", "v": "mariadb.service"}]),
        row(12, "lac-test-warn", "warn", 41.0, 81.0, 76, [], [{"k": "mem", "level": "warn", "v": "81%"}, {"k": "disk", "level": "warn", "v": "/var/lib/mysql-data 76%"}]),
        row(13, "lac-test-gone", "unreachable", 12.0, 33.0, 40, [], [{"k": "conn", "v": "unreachable"}], "unreachable", current=False),
        row(14, "lac-test-changed-key", "unreachable", 12.0, 33.0, 40, [], [{"k": "conn", "v": "host_key_changed"}], "host_key_changed", current=False, last=False),
    ] + [row(20 + n, f"lac-test-node-{n:02d}", "ok", 5.0 + n, 30.0 + n, 40 + n, [], []) for n in range(1, 7)]
    base["summary"] = {"total": len(base["items"]), **{k: sum(r["state"] == k for r in base["items"]) for k in ("ok", "warn", "crit", "unreachable", "unknown")}}
    base["collecting"] = 0
    return base


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="lac-e2e-fleet-"))
    env = {**os.environ, "LAC_DATA_DIR": str(tmp / "data"), "LAC_CONFIG": str(tmp / "c.json"), "LAC_PORT": str(PORT)}
    proc = sshd_pid = None
    try:
        sshd_port, sshd_pid = start_sshd(tmp / "sshd")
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
    bad = [r for r in results if not r[1]]
    (out / "result.json").write_text(json.dumps(results, indent=1, ensure_ascii=False))
    print(f"\n{len(results) - len(bad)}/{len(results)} passed")
    sys.exit(1 if bad else 0)


def run(out: Path, tmp: Path, sshd_port: int):
    api = httpx.Client(base_url=URL, timeout=60)
    first_admin(api, PASS, tmp / "data").raise_for_status()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1366, "height": 768})
        errors: list[str] = []
        ctx.on("weberror", lambda e: errors.append(str(e.error)[:200]))

        def open_page(path="#/fleet"):
            pg = ctx.new_page()
            pg.on("console", lambda m: m.type == "error" and "Failed to load resource" not in m.text and errors.append(m.text[:200]))
            pg.goto(URL + "/")
            if pg.wait_for_selector("form, .main").evaluate("e => e.tagName") == "FORM":
                inputs = pg.query_selector_all("form input")
                inputs[0].fill("admin")
                inputs[1].fill(PASS)
                pg.click("form button[type=submit]")
                pg.wait_for_selector(".main")
            pg.goto(URL + "/" + path)
            return pg

        def rows(pg):
            return {r.query_selector(".fleet-name b").inner_text().split("\n")[0].strip(): r for r in pg.query_selector_all("tr.fleet-row")}

        def settled(pg):
            for _ in range(60):
                pg.wait_for_timeout(500)
                if pg.query_selector("tr.fleet-row") and "수집 중" not in pg.inner_text(".main") and "Collecting" not in pg.inner_text(".main"):
                    return

        # ---- 1. only the manager is registered
        pg = open_page()
        pg.evaluate("localStorage.setItem('lac.lang','ko'); localStorage.setItem('lac.theme','light')")
        pg.reload()
        settled(pg)
        check("local only: one row", len(pg.query_selector_all("tr.fleet-row")) == 1)
        check("local only: add-server hint", "지금은 이 서버만" in pg.inner_text(".main"))
        check("header shows all-servers scope", "전체 서버" in pg.inner_text(".tgt-chip, .hn-target"))
        pg.screenshot(path=out / "real-local-only.png")
        pg.close()

        # ---- 2. real SSH (same machine) + closed port + untrusted host key
        user = getpass.getuser()
        add = lambda name, port: api.post("/api/servers", json={"name": name, "host": "127.0.0.1", "port": port, "user": user, "role": "dev"}).json()
        up, down, new = add("lac-test-up", sshd_port), add("lac-test-down", free_port()), add("lac-test-new", sshd_port)
        (tmp / "sshd" / "authorized_keys").write_text(api.post("/api/servers/key").json()["public_key"] + "\n")
        keys = api.post(f"/api/servers/{up['id']}/hostkey/scan").json()["keys"]
        fps = [k["fingerprint"] for k in keys]
        api.post(f"/api/servers/{up['id']}/hostkey/trust", json={"fingerprints": fps})
        import sqlite3                              # the closed port cannot be scanned: give it a key directly (temp DB)
        with sqlite3.connect(tmp / "data" / "lac.db") as db:
            db.execute("UPDATE servers SET host_keys = ? WHERE id = ?",
                       (f"[127.0.0.1]:{down['port']} " + " ".join(keys[0]["line"].split()[1:]), down["id"]))

        pg = open_page()
        settled(pg)
        r = rows(pg)
        text = {k: v.inner_text() for k, v in r.items()}
        check("four servers listed", len(r) == 4, list(r))
        check("reachable server: SSH connected with numbers", "SSH 연결됨" in text.get("lac-test-up", "") and "%" in text.get("lac-test-up", ""), text.get("lac-test-up"))
        check("closed port: unreachable, no current numbers", "연결 불가" in text.get("lac-test-down", "") and "%" not in text.get("lac-test-down", ""), text.get("lac-test-down"))
        check("untrusted: unknown, not contacted", "확인 불가" in text.get("lac-test-new", "") and "호스트 키 미신뢰" in text.get("lac-test-new", ""), text.get("lac-test-new"))
        total = pg.inner_text(".fleet-card.k-total b")
        check("summary total", total == "4", total)
        pg.screenshot(path=out / "real-mixed.png", full_page=True)

        pg.click(".fleet-card.k-unreachable")
        check("summary card filters", list(rows(pg)) == ["lac-test-down"], list(rows(pg)))
        pg.click(".fleet-card.k-unreachable")
        check("filter toggles off", len(rows(pg)) == 4)

        # ---- 3. open a server: same selection state as the header selector, kept across reload and back
        rows(pg)["lac-test-up"].query_selector(".fleet-actions .btn").click()
        pg.wait_for_selector(".live-badge")
        check("opens that server's dashboard", pg.url.endswith("#/dashboard") and "lac-test-up" in pg.inner_text(".tgt-chip, .hn-target"), pg.inner_text(".tgt-chip, .hn-target"))
        pg.reload()
        pg.wait_for_selector(".live-badge")
        check("reload keeps the target", "lac-test-up" in pg.inner_text(".tgt-chip, .hn-target"))
        pg.go_back()
        settled(pg)
        check("back returns to the overview", pg.url.endswith("#/fleet") and len(rows(pg)) == 4, pg.url)

        # ---- 4. two tabs: switching in one tab must not move the other tab's commands
        sent: list[str] = []
        pg.on("request", lambda q: "/api/" in q.url and "/api/fleet" not in q.url and sent.append(q.headers.get("x-lac-target", "")))
        rows(pg)["lac-test-up"].query_selector(".fleet-actions .btn").click()
        pg.wait_for_selector(".live-badge")
        other = open_page()
        settled(other)
        rows(other)[socket.gethostname()].query_selector(".fleet-actions .btn").click()
        other.wait_for_selector(".live-badge")
        sent.clear()
        pg.evaluate("location.hash = '#/services'")
        pg.wait_for_selector("tr.clickable")
        check("tab A still targets its server after tab B switched", sent and set(sent) <= {str(up["id"])} and "lac-test-up" in pg.inner_text(".tgt-chip, .hn-target"), sent)
        with pg.expect_request("**/api/actions/**") as q:
            pg.locator("tr.clickable .btn.icon").first.click()      # restart button -> preview only, nothing is confirmed
        check("tab A's action request carries its own server", q.value.headers.get("x-lac-target") == str(up["id"]), q.value.headers)
        pg.keyboard.press("Escape")
        pg.keyboard.press("Escape")
        other.close()

        # ---- 5. unreachable server selected: clear card instead of a stack trace
        pg.goto(URL + "/#/fleet")
        settled(pg)
        rows(pg)["lac-test-down"].query_selector(".fleet-actions .btn").click()
        pg.wait_for_selector(".empty h3", timeout=40000)
        check("unreachable dashboard explains itself", "lac-test-down" in pg.inner_text(".empty h3"), pg.inner_text(".main")[:200])
        pg.screenshot(path=out / "real-unreachable-dashboard.png")
        pg.locator(".empty button", has_text="로컬").click()
        pg.wait_for_selector(".live-badge")
        check("way back to local", "lac-test" not in pg.inner_text(".tgt-chip, .hn-target"))

        # ---- 6. manage shortcuts open the existing page on the chosen server
        pg.goto(URL + "/#/fleet")
        settled(pg)
        rows(pg)["lac-test-up"].query_selector(".fleet-actions .btn.ghost").click()
        pg.locator(".drawer .fleet-go button", has_text="사용자").first.click()
        pg.wait_for_selector(".fleet-sum", state="detached")
        pg.wait_for_selector("table.t tbody tr.clickable")
        check("shortcut: users page of the chosen server", pg.url.endswith("#/users") and "lac-test-up" in pg.inner_text(".tgt-chip, .hn-target"), pg.url)
        pg.goto(URL + "/#/fleet")
        settled(pg)
        polls: list[str] = []
        pg.on("request", lambda q: "/api/fleet" in q.url and polls.append(q.url))
        pg.evaluate("location.hash = '#/settings'")
        pg.wait_for_timeout(33000)
        check("leaving the overview stops its polling", not polls, polls)
        pg.close()

        # ---- 7. layouts, languages, themes (real data) and fixture states
        real = api.get("/api/fleet").json()
        for name, w, h, lang, theme in VIEWS:
            for kind in ("real", "fixture"):
                pg = open_page()
                pg.set_viewport_size({"width": w, "height": h})
                pg.evaluate(f"localStorage.setItem('lac.lang','{lang}'); localStorage.setItem('lac.theme','{theme}'); sessionStorage.setItem('lac.target','local')")
                if kind == "fixture":
                    body = json.dumps(fixture(real, lang))
                    pg.route("**/api/fleet", lambda route: route.fulfill(status=200, content_type="application/json", body=body))
                pg.reload()
                settled(pg)
                pg.wait_for_timeout(300)
                m = pg.evaluate(OVERFLOW)
                check(f"{kind} {name}: no overflow, no tiny text", m["doc"] <= 0 and m["main"] <= 0 and m["table"] <= 0 and not m["over"] and not m["small"], m)
                pg.screenshot(path=out / f"{kind}-{name}.png", full_page=True)
                if kind == "fixture" and name == "1366-ko-light":
                    order = [n for n in rows(pg)]
                    check("fixture: problems sorted first", order[:2] == ["lac-test-crit", "lac-test-gone"] or order[0] == "lac-test-crit", order[:4])
                    t = rows(pg)["lac-test-gone"].inner_text()
                    check("fixture: previous values are labelled, not current", "이전 값 33%" in t and "기준" in t, t)
                pg.close()
        check("no JavaScript errors", not errors, errors[:5])
        browser.close()


if __name__ == "__main__":
    main()
