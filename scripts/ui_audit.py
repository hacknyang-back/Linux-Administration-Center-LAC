#!/usr/bin/env python3
"""Whole-UI browser audit (Playwright) against a throwaway LAC instance — never the real data dir.

usage: .venv/bin/python scripts/ui_audit.py OUTDIR [--pages=a,b] [--variants=local-1366,db-390,...] [--interact] [--server=NAME]

Starts LAC on 127.0.0.1:8011 with a temporary LAC_DATA_DIR (the LAC SSH key is symlinked in), creates an admin, registers
the remote server of the db-* variants (--server, default DB-01) from the real inventory with its already-trusted host keys, then for every page and every tab (.tabs buttons) in each
variant records: JS errors, failed /api calls (status >= 400 except expected 409), horizontal page overflow, elements that run
past their card / panel / clipping container, text smaller than 12px, and a screenshot. Writes OUTDIR/report.json and prints a
summary. mode-<light|dark|ember|arena|dense|orbit>-<1440|820|390> compare the design modes on local pages and need no server; they run only
when named. Read-only: it only opens pages and tabs, it does not submit forms.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lac.config import settings  # noqa: E402
from lac.core.inventory import Inventory, parse_keyscan  # noqa: E402
from scripts.first_setup import first_admin  # noqa: E402


def split_mode(mode):
    """light | dark = the classic design; ember, arena, dense, orbit, each also with -dark -> (design, brightness)"""
    name, _, dark = mode.partition("-")
    return (name, "dark" if dark else "light") if name in ("ember", "classic", "arena", "dense", "orbit") else ("classic", mode)


def set_mode(pg, lang, mode):     # as lac/static/js/theme.js stores it
    design, theme = split_mode(mode)
    pg.evaluate(f"localStorage.setItem('lac.lang','{lang}'); localStorage.setItem('lac.theme','{theme}'); localStorage.setItem('lac.design','{design}')")


PORT = 8011
URL = f"http://127.0.0.1:{PORT}"
PASS = "Lac-Ui-Audit-1"
SERVER = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--server=")), "DB-01")
PAGES = ["fleet", "dashboard", "servers", "topology", "users", "groups", "permissions", "network", "firewall", "processes", "services", "infra",
         "logs", "packages", "scheduler", "sysconf", "storage", "encryption", "compression", "backup", "integrity", "guide", "audit",
         "terminal", "settings", "svc", "svc/dns", "svc/dhcp", "svc/nfs", "svc/samba", "svc/nginx", "svc/apache",
         "svc/tomcat", "svc/mariadb", "svc/ssh", "svc/time"]
VARIANTS = {   # name: (target, lang, design mode, width, height, visit tabs); modes: see split_mode
    "local-1366": ("local", "ko", "light", 1366, 768, True),
    "db-1366": ("DB-01", "ko", "light", 1366, 768, True),
    "db-1920": ("DB-01", "ko", "light", 1920, 1080, False),
    "db-1440-dark": ("DB-01", "en", "dark", 1440, 900, False),
    "db-390": ("DB-01", "en", "light", 390, 844, True),
}
for _m in ("light", "dark", *(f"{d}{b}" for d in ("ember", "arena", "dense", "orbit") for b in ("", "-dark"))):      # the same local pages in every design mode (no remote server needed)
    VARIANTS |= {f"mode-{_m}-1440": ("local", "ko", _m, 1440, 900, True), f"mode-{_m}-820": ("local", "ko", _m, 820, 1180, False),
                 f"mode-{_m}-390": ("local", "en", _m, 390, 844, False)}
DEFAULT = [v for v in VARIANTS if not v.startswith("mode-")]

# drawers and action forms (opened, measured, closed with Escape — never submitted)
INTERACT = [("security", ".main table.t tbody tr >> nth=0", "drawer"), ("users", ".main table.t tbody tr >> nth=0", "drawer"), ("users", ".main button.btn.primary >> nth=0", "form"),
            ("groups", ".main table.t tbody tr >> nth=0", "drawer"), ("services", ".main table.t tbody tr >> nth=0", "drawer"),
            ("processes", ".main table.t tbody tr >> nth=0", "drawer"), ("storage", ".main button.btn.primary >> nth=0", "form"),
            ("network", ".main button.btn.primary >> nth=0", "form"), ("scheduler", ".main button.btn.primary >> nth=0", "form"),
            ("firewall", ".main button.btn.primary >> nth=0", "form")]

MEASURE = """() => {
  const vw = innerWidth, out = { doc: document.documentElement.scrollWidth - vw, over: [], scroll: [], small: {} };
  const clipOf = el => { for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
      const s = getComputedStyle(p); if (/(auto|scroll|hidden|clip)/.test(s.overflowX)) return p; } return null; };
  const boxOf = el => el.parentElement && el.parentElement.closest('.card, .drawer, .modal, .sheet, .tree-row, td, th');
  const name = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + [...el.classList].slice(0, 3).map(c => '.' + c).join('');
  const seen = new Set();
  for (const el of document.querySelectorAll('.main *, .drawer *, .modal *')) {
    const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
    const st = getComputedStyle(el); if (st.visibility === 'hidden' || st.position === 'fixed') continue;
    const clip = clipOf(el), box = boxOf(el);
    let bound = vw; if (clip) bound = Math.min(bound, clip.getBoundingClientRect().right);
    if (box && !(clip && box.contains(clip) === false && clip.contains(box) === false)) {
      const br = box.getBoundingClientRect(); if (!clip || clip.contains(box)) bound = Math.min(bound, br.right);
    }
    if (r.right > bound + 2 && !(el.parentElement && seen.has(el.parentElement))) {
      seen.add(el);
      const scrolls = clip && /(auto|scroll)/.test(getComputedStyle(clip).overflowX) && (!box || clip.contains(box) || box.contains(clip));
      const list = scrolls ? out.scroll : out.over;   // scroll = reachable by scrolling that container sideways; over = cut off or spilling
      if (list.length < 12) list.push({ el: name(el), text: (el.innerText || '').trim().slice(0, 60), by: Math.round(r.right - bound) });
    } else if (el.parentElement && seen.has(el.parentElement)) seen.add(el);
    if (el.childNodes.length && [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) {
      const fs = parseFloat(st.fontSize); if (fs < 12) { const k = name(el) + ' ' + fs + 'px'; out.small[k] = (out.small[k] || 0) + 1; }
    }
  }
  return out;
}"""


def start_instance(remote=True):
    real = settings()
    srv = None
    if remote:
        srv = next((x for x in Inventory(real.data_dir, real.ansible_bin).list() if x["name"] == SERVER), None) or sys.exit(f"{SERVER} is not registered")
    d = Path(tempfile.mkdtemp(prefix="lac-ui-audit-"))
    (d / "ssh").mkdir(mode=0o700)
    for f in ("id_ed25519", "id_ed25519.pub") if remote else ():
        os.symlink(Path(real.data_dir) / "ssh" / f, d / "ssh" / f)
    env = {**os.environ, "LAC_DATA_DIR": str(d), "LAC_CONFIG": str(d / "c.json"), "LAC_PORT": str(PORT)}
    proc = subprocess.Popen([str(ROOT / "run.sh")], cwd=ROOT, env=env, stdout=open(d / "server.log", "w"), stderr=subprocess.STDOUT,
                            start_new_session=True)
    for _ in range(60):
        try:
            httpx.get(URL + "/", timeout=1)
            break
        except httpx.HTTPError:
            time.sleep(0.5)
    c = httpx.Client(base_url=URL, timeout=120)
    first_admin(c, PASS, d).raise_for_status()
    if not remote:
        return proc, d, None
    s = c.post("/api/servers", json={"name": SERVER, "host": srv["host"], "port": srv["port"], "user": srv["user"], "role": "DB"}).json()
    trusted = {k["fingerprint"] for k in parse_keyscan(srv["host_keys"])}
    fps = [k["fingerprint"] for k in c.post(f"/api/servers/{s['id']}/hostkey/scan").json()["keys"] if k["fingerprint"] in trusted]
    c.post(f"/api/servers/{s['id']}/hostkey/trust", json={"fingerprints": fps})
    c.post(f"/api/servers/{s['id']}/test")
    return proc, d, s["id"]


def settle(pg, ms=900):
    pg.wait_for_timeout(ms)
    for _ in range(50):     # not wait_for_function: a string expression is eval'd in the page and the app's CSP blocks it
        if pg.evaluate("() => !document.querySelector('.main .loading')"):
            break
        pg.wait_for_timeout(300)
    pg.wait_for_timeout(300)


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    args = sys.argv[2:]
    pages = next((a.split("=", 1)[1].split(",") for a in args if a.startswith("--pages=")), PAGES)
    names = next((a.split("=", 1)[1].split(",") for a in args if a.startswith("--variants=")), DEFAULT)
    proc, data, sid = start_instance(remote=any(VARIANTS[n][0] != "local" for n in names))
    report = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for vname in names:
                target, lang, theme, w, hgt, do_tabs = VARIANTS[vname]
                ctx = b.new_context(viewport={"width": w, "height": hgt})
                pg = ctx.new_page()
                errs, bad = [], []
                pg.on("pageerror", lambda e, errs=errs: errs.append(str(e)[:200]))
                pg.on("console", lambda m, errs=errs: m.type == "error" and "Failed to load resource" not in m.text and errs.append(m.text[:200]))
                pg.on("response", lambda r, bad=bad: "/api/" in r.url and r.status >= 400 and bad.append(f"{r.status} {r.url.split(URL)[-1][:90]}"))
                pg.goto(URL + "/")
                set_mode(pg, lang, theme)
                pg.evaluate(f"sessionStorage.removeItem('lac.target'); localStorage.setItem('lac.target','{'local' if target == 'local' else sid}')")
                pg.goto(URL + "/")
                pg.wait_for_selector("form")
                ins = pg.query_selector_all("form input")
                ins[0].fill("admin")
                ins[1].fill(PASS)
                pg.click("form button[type=submit]")
                pg.wait_for_selector(".main")
                for page in pages:
                    pg.goto(f"{URL}/#/{page}")
                    settle(pg, 1500)
                    n_tabs = len(pg.query_selector_all(".main .tabs button")) if do_tabs else 0
                    for ti in range(max(1, n_tabs)):
                        if n_tabs:
                            pg.click(f".main .tabs button >> nth={ti}")
                            settle(pg)
                        e0, b0 = len(errs), len(bad)
                        m = pg.evaluate(MEASURE)
                        tag = f"{page}{'-t' + str(ti) if n_tabs else ''}"
                        pg.screenshot(path=str(out / f"{vname}-{tag}.png"))
                        report.append({"variant": vname, "page": tag, "doc_overflow": m["doc"], "over": m["over"], "scroll": m["scroll"], "small": m["small"],
                                       "errors": errs[:], "api": bad[:]})
                        errs.clear()
                        bad.clear()
                        del e0, b0
                for page, sel, kind in (INTERACT if "--interact" in args else []):
                    pg.goto(f"{URL}/#/{page}")
                    settle(pg, 1500)
                    try:
                        pg.click(sel, timeout=8000)
                    except Exception as e:  # noqa: BLE001 — a missing control is itself a finding
                        report.append({"variant": vname, "page": f"{page}:{kind}", "doc_overflow": 0, "over": [], "scroll": [], "small": {},
                                       "errors": [f"could not open: {str(e)[:120]}"], "api": []})
                        continue
                    settle(pg, 1200)
                    m = pg.evaluate(MEASURE)
                    pg.screenshot(path=str(out / f"{vname}-{page}-{kind}.png"))
                    report.append({"variant": vname, "page": f"{page}:{kind}", "doc_overflow": m["doc"], "over": m["over"], "scroll": m["scroll"],
                                   "small": m["small"], "errors": errs[:], "api": bad[:]})
                    errs.clear()
                    bad.clear()
                    pg.keyboard.press("Escape")
                    pg.wait_for_timeout(300)
                ctx.close()
            b.close()
    finally:
        os.killpg(proc.pid, 2)
        proc.wait(timeout=20)
        shutil.rmtree(data, ignore_errors=True)
    (out / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    wide = lambda r: not r["variant"].endswith("390")
    issues = [r for r in report if r["doc_overflow"] > 2 or r["over"] or r["errors"] or [a for a in r["api"] if not a.startswith("409")]
              or (wide(r) and any(o["by"] > 40 for o in r["scroll"]))]
    for r in issues:
        print(f"{r['variant']:13} {r['page']:16} doc+{r['doc_overflow']:<4} over={len(r['over'])} err={len(r['errors'])} api={r['api'][:2]}")
        for o in r["over"][:3]:
            print(f"{'':32}  CUT {o['el'][:50]} +{o['by']}px '{' '.join(o['text'].split())[:40]}'")
        for o in (r["scroll"][:2] if wide(r) else []):
            print(f"{'':32}  SCROLL {o['el'][:50]} +{o['by']}px '{' '.join(o['text'].split())[:40]}'")
        for e in r["errors"][:2]:
            print(f"{'':32}  JS {e[:150]}")
    small = {}
    for r in report:
        for k, v in r["small"].items():
            small[k] = small.get(k, 0) + v
    print("\nsmallest text (<12px), most frequent:", sorted(small.items(), key=lambda x: -x[1])[:12])
    print(f"\n{len(report)} views, {len(issues)} with issues; screenshots + report.json in {out}")


if __name__ == "__main__":
    main()
