"""Run against an isolated loopback LAC. Optional --nginx points at an unpacked Ubuntu nginx executable."""
import argparse
import contextlib
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time

import httpx
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def cli(*args):
    return subprocess.check_output(args, text=True, timeout=12, env={**os.environ, "LC_ALL": "C.UTF-8"}).strip()


@contextlib.contextmanager
def instance(root=ROOT):
    with tempfile.TemporaryDirectory(prefix="lac-test-academy-") as name:
        d = Path(name)
        p = port()
        env = dict(os.environ, LAC_DATA_DIR=str(d / "data"), LAC_PORT=str(p), LAC_CONFIG=str(d / "config"),
                   LAC_HOST="127.0.0.1", LAC_HELPER=str(d / "absent"))
        env.pop("PYTHONPATH", None)
        url = f"http://127.0.0.1:{p}"
        proc = subprocess.Popen([sys.executable, "-m", "lac", "serve"], cwd=root, env=env, stdout=subprocess.DEVNULL)
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    raise RuntimeError("LAC stopped")
                try:
                    if httpx.get(url + "/api/session", trust_env=False).is_success:
                        break
                except httpx.HTTPError:
                    time.sleep(.1)
            else:
                raise TimeoutError()
            pw = secrets.token_urlsafe(24)
            httpx.post(url + "/api/setup", json=dict(username="lac-test-admin", password=pw,
                        code=(d / "data/setup-code").read_text().strip()), trust_env=False).raise_for_status()
            yield url, pw, proc, d
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(20)


def login(browser, url, pw, route="academy/1", lang="ko"):
    ctx = browser.new_context(viewport={"width": 1366, "height": 768}, locale="ko-KR")
    token = ctx.request.post(url + "/api/login", data=dict(username="lac-test-admin", password=pw))
    assert token.ok, token.status
    page = ctx.new_page()
    page.set_default_timeout(10000)
    page.goto(url + "/ui/img/prompt-96.png")
    page.evaluate("""([token,lang])=>{
      localStorage.setItem('lac.csrf', token); localStorage.setItem('lac.lang', lang);
      localStorage.setItem('lac.design','ember'); localStorage.setItem('lac.theme','light');
    }""", [token.json()["csrf"], lang])
    return page


def go(page, url, route):
    page.goto(url + "/#/" + route, wait_until="domcontentloaded")


@contextlib.contextmanager
def nginx_lab(binary):
    with tempfile.TemporaryDirectory(prefix="lac-test-http-") as name:
        d = Path(name)
        p = port()
        unit = "lac-test-academy-" + secrets.token_hex(5) + ".service"
        config = d / "nginx.conf"
        def change(code=404):
            config.write_text(f"""daemon off;
pid {d}/pid;
error_log stderr;
events {{}}
http {{
 access_log off;
 client_body_temp_path {d}/body;
 proxy_temp_path {d}/proxy;
 fastcgi_temp_path {d}/fastcgi;
 uwsgi_temp_path {d}/uwsgi;
 scgi_temp_path {d}/scgi;
 server {{
  listen 127.0.0.1:{p};
  location = / {{ return 200 "ok"; }}
  location = /docs {{ return {code}; }}
 }}
}}
""")
        change()
        cli("systemd-run", "--user", "--collect", "--unit=" + unit, "--property=RuntimeMaxSec=5400",
            "--property=Restart=no", "--property=ExecReload=/bin/kill -HUP $MAINPID",
            str(binary.resolve()), "-p", name, "-c", str(config))
        try:
            yield unit, p, config, change
        finally:
            subprocess.run(["systemctl", "--user", "stop", unit], check=False, timeout=10)


def start(page):
    page.locator(".ac-intro button.primary").click()
    page.locator(".ac-head").wait_for()


def row(page, field, after=True):
    return page.locator(f'[data-field="{field}"] pre').nth(int(after))


def wait_read(page):
    stamp = page.locator(".ac-head small").last
    last = stamp.text_content()
    page.locator(".ac-intro button.primary").click()
    expect(stamp).not_to_have_text(last, timeout=8500)


def setup_service(page, lab):
    unit, p, config, _ = lab
    for k, v in dict(unit=unit, port=str(p), path=str(config)).items():
        page.locator(f'input[name={k}]').fill(v)
    for key in ("user_unit", "probe"):
        page.locator(f'input[name={key}]').check()
    start(page)


def lifecycle(page, lab, repeats):
    unit, p, config, change = lab
    def prop(key):
        return cli("systemctl", "--user", "show", unit, "-p", key, "--value")
    def status():
        return cli("curl", "-q", "--noproxy", "*", "-s", "-o", "/dev/null", "-w", "%{http_code}",
                   f"http://127.0.0.1:{p}/docs")
    setup_service(page, lab)
    for field in ["ActiveState", "SubState", "MainPID", "InvocationID", "ExecMainStartTimestampMonotonic"]:
        assert prop(field) == row(page, field, False).text_content(), field
    for key, value in [("TCP LISTEN", f"127.0.0.1:{p}"), ("GET /", "200"), ("GET /docs", "404"),
                       ("PID PPID STAT COMM", prop("MainPID"))]:
        assert value in row(page, key, False).text_content(), key
    assert status() == "404"
    first = prop("InvocationID")
    change(200)
    wait_read(page)
    assert row(page, "GET /docs").text_content() == status() == "404"
    cli("systemctl", "--user", "reload", unit)
    time.sleep(.4)
    wait_read(page)
    assert row(page, "GET /docs").text_content() == status() == "200"
    assert row(page, "InvocationID").text_content() == prop("InvocationID") == first
    config.write_text("invalid_directive;\n")
    cli("systemctl", "--user", "reload", unit)
    time.sleep(.4)
    wait_read(page)
    assert prop("InvocationID") == first and row(page, "GET /docs").text_content() == status() == "200"
    assert "invalid_directive" in cli("journalctl", "--user", "-u", unit, "-n", "24", "--no-pager")
    assert "invalid_directive" in row(page, "journal UTC").text_content()
    change()
    delays = []
    for _ in range(repeats):
        t0 = time.monotonic()
        cli("systemctl", "--user", "restart", unit)
        new = prop("InvocationID")
        assert new != first
        expect(row(page, "InvocationID")).to_have_text(new, timeout=8500)
        delays.append(round((time.monotonic() - t0) * 1000))
        assert row(page, "ActiveState").text_content() == prop("ActiveState") == "active"
        assert row(page, "MainPID").text_content() == prop("MainPID")
        assert row(page, "GET /docs").text_content() == status() == "404"
        first = new
    print("nginx restart ms", delays, flush=True)


def editor(page, url, d, repeats):
    f = d / "lac-test-edit.txt"
    f.write_text("first\n")
    go(page, url, "permissions?open=1&file=" + str(f))
    text = page.locator(".ed .cm-content").first
    expect(text).to_contain_text("first")
    delays = []
    for i in range(repeats):
        v = "change-" + str(i)
        t0 = time.monotonic()
        if i % 3 == 0:
            cli("vi", "-Nu", "NONE", "-i", "NONE", "-n", "-es", "-c", f"1s/.*/{v}/", "-c", "wq", str(f))
        elif i % 3 == 1:
            other = d / "lac-test-replacement"
            other.write_text(v)
            other.replace(f)
        else:
            for j in range(5):
                f.write_text(f"{j}-{v}")
        expect(text).to_contain_text(v, timeout=8500)
        delays.append(round((time.monotonic() - t0) * 1000))
    f.unlink()
    expect(page.locator(".ed-notes")).to_contain_text("미확인", timeout=7000)
    f.write_text("rebuilt")
    expect(text).to_contain_text("rebuilt", timeout=7000)
    page.get_by_test_id("ed-toggle").click()
    page.keyboard.type("draft")
    f.write_text("external")
    page.get_by_text("디스크 ↔ 내 편집 비교").click()
    expect(page.locator(".ed-diffhost")).to_contain_text("external")
    expect(page.locator(".ed-diffhost")).to_contain_text("draft")
    assert f.read_text() == "external"
    page.route("**/api/editor/open?*", lambda r: r.abort(), times=1)
    page.get_by_text("디스크 버전 불러오기", exact=False).click()
    expect(page.locator(".ed-notes")).to_contain_text("미확인")
    expect(page.get_by_test_id("ed-save")).to_be_enabled()
    expect(page.locator(".ed-diffhost")).to_contain_text("draft")
    expect(page.locator(".ed-notes")).to_contain_text("디스크 ↔ 내 편집 비교", timeout=7000)
    print("editor ms", delays, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--nginx", type=Path)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--repeats", type=int, default=3)
    opts = parser.parse_args()
    with instance(opts.root) as (url, pw, _, d), sync_playwright() as w:
        browser = w.chromium.launch()
        page = login(browser, url, pw)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        go(page, url, "academy/1")
        if opts.nginx:
            with nginx_lab(opts.nginx) as lab:
                lifecycle(page, lab, opts.repeats)
        editor(page, url, d, opts.repeats)
        browser.close()
        assert not errors, errors
        print("PASS")


if __name__ == "__main__":
    main()
