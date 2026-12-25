"""The way in: first set-up, login, session token, password change, limits for somebody who is not logged in."""
import asyncio
import os
import re
import shutil
import socket
import sqlite3
import stat
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts.first_setup import first_admin, setup_code, sign_in

STATIC = Path(__file__).resolve().parents[2] / "lac/static"

PW = "Test-Password-1"


@pytest.fixture
def app(tmp_data):
    from lac.config import load_settings
    from lac.web.app import create_app
    s = load_settings()
    s.helper_path = "/nonexistent/lac-helper"
    return create_app(s)


def client(app, **kw):
    return TestClient(app, base_url=f"http://127.0.0.1:{app.state.lac.settings.port}", **kw)


# ------------------------------------------------------------------ first set-up
def test_the_first_visitor_does_not_become_administrator_without_the_code(app):
    c = client(app)
    for code in ({}, {"code": ""}, {"code": "AAAA-AAAA-AAAA"}, {"code": None}, {"code": "ㄱ"}):
        r = c.post("/api/setup", json={"username": "evil", "password": PW, **code})
        assert (r.status_code, r.json()["detail"]) == (403, "setup_code"), code
    assert app.state.lac.auth.setup_required()
    assert c.get("/api/session").json() == {"authenticated": False, "setup_required": True, "user": None}
    assert first_admin(c, PW).status_code == 200                       # wrong tries used nothing up


def test_the_code_is_a_private_file_and_gone_after_the_set_up(app):
    data = app.state.lac.settings.data_dir
    f = data / "setup-code"
    st = os.lstat(f)
    assert stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode) == 0o600 and stat.S_IMODE(os.stat(data).st_mode) == 0o700
    code = setup_code(data)
    assert len(code.replace("-", "")) == 12 and app.state.lac.auth.setup_code() == code      # the same until it is used
    assert client(app).post("/api/setup", json={"username": "admin", "password": "short", "code": code}).status_code == 400
    r = client(app).post("/api/setup", json={"username": "admin", "password": PW, "code": code.lower().replace("-", " ")})
    assert r.status_code == 200 and not f.exists() and app.state.lac.auth.setup_code() is None and not f.exists()


def test_set_admin_ends_the_open_set_up(app):
    code = setup_code(app.state.lac.settings.data_dir)
    app.state.lac.auth.reset_admin("admin", PW)
    assert not (app.state.lac.settings.data_dir / "setup-code").exists()
    assert client(app).post("/api/setup", json={"username": "evil", "password": PW, "code": code}).status_code == 409


@pytest.mark.parametrize("plant", ["link", "open", "fifo", "empty"])
def test_a_code_file_that_is_not_lacs_own_is_never_used(app, tmp_path, plant):
    f = app.state.lac.settings.data_dir / "setup-code"
    f.unlink()
    other = tmp_path / "known"
    other.write_text("KNOW-NCOD-EXXX\n")
    other.chmod(0o600)
    if plant == "link":
        f.symlink_to(other)
    elif plant == "open":
        f.write_text("KNOW-NCOD-EXXX\n")
        f.chmod(0o644)
    elif plant == "fifo":
        os.mkfifo(f, 0o600)
    else:
        f.touch(mode=0o600)
    code = app.state.lac.auth.setup_code()
    assert code and code != "KNOW-NCOD-EXXX" and not f.is_symlink() and other.read_text() == "KNOW-NCOD-EXXX\n"


def test_the_code_is_shown_on_a_terminal_only(tmp_data, monkeypatch, capsys):
    """Under systemd the output goes to the journal, which other accounts may read (groups adm and systemd-journal)."""
    import uvicorn
    import lac.config
    from lac.__main__ import main
    monkeypatch.setattr(lac.config, "_settings", None)
    monkeypatch.setattr(uvicorn.Server, "run", lambda self, sockets=None: setattr(self, "started", True))
    monkeypatch.setattr(sys, "argv", ["lac", "serve"])
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    monkeypatch.setenv("LAC_PORT", str(port))
    main()
    out = capsys.readouterr().out
    assert "setup-code" in out and setup_code() not in out
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
    main()
    assert setup_code() in capsys.readouterr().out


# ------------------------------------------------------------------ the session's token
def test_the_cookie_alone_reads_nothing(app):
    """The browser also sends LAC's cookie to other programs on 127.0.0.1 (cookies do not know ports)."""
    c = client(app)
    csrf = first_admin(c, PW).json()["csrf"]
    thief = client(app)
    thief.cookies.update(c.cookies)
    assert csrf not in thief.get("/api/session").text and thief.get("/api/session").json()["authenticated"] is False
    for path in ("/api/users", "/api/audit", "/api/meta", "/api/files?path=/etc"):
        r = thief.get(path)
        assert (r.status_code, r.json()["detail"]) == (403, "csrf"), path
        assert thief.get(path, headers={"X-CSRF-Token": "é".encode("latin-1")}).status_code == 403
    assert c.get("/api/users").status_code == 200 and c.get("/api/session").json()["user"] == "admin"


def test_every_reading_route_needs_the_token(app):
    from test_web_access import PUBLIC, api_routes
    c = client(app)
    first_admin(c, PW)
    del c.headers["X-CSRF-Token"]
    open_ = [p for m, p, url in api_routes(app) if (m, p) not in PUBLIC and c.request(m, url).status_code != 403]
    assert not open_, open_


def test_localhost_leads_to_the_one_address(app):
    """LAC has one address, 127.0.0.1: its page never stays at another name."""
    port = app.state.lac.settings.port
    c = client(app, follow_redirects=False)
    r = c.get("/", headers={"Host": f"localhost:{port}"})               # a page that only takes the look along
    assert r.status_code == 200 and "moved.js" in r.text and "app.js" not in r.text and "set-cookie" not in r.headers
    assert c.get("/ui/js/moved.js", headers={"Host": f"localhost:{port}"}).status_code == 200
    assert c.get("/ui/js/app.js", headers={"Host": f"localhost:{port}"}).headers["location"] == f"http://127.0.0.1:{port}/"
    assert c.post("/api/login", json={}, headers={"Host": f"localhost:{port}"}).status_code == 421
    assert c.get("/", headers={"Host": "localhost:1"}).status_code == 421


# ------------------------------------------------------------------ guessing and flooding
def test_guesses_sent_together_are_counted_before_they_are_checked(app, monkeypatch):
    from lac.web import auth as A
    first_admin(client(app), PW)
    checked = []
    real = A.verify_password
    monkeypatch.setattr(A, "verify_password", lambda pw, h: (checked.append(pw), time.sleep(0.05), real(pw, h))[2])
    with ThreadPoolExecutor(30) as pool:
        codes = list(pool.map(lambda i: client(app).post("/api/login", json={"username": "admin", "password": f"guess-{i}"}).status_code, range(30)))
    assert len(checked) <= A.MAX_FAILS and codes.count(401) < A.MAX_FAILS and set(codes) <= {401, 429}


def test_an_unknown_name_costs_the_same_as_a_known_one(app, monkeypatch):
    from lac.web import auth as A
    first_admin(client(app), PW)
    runs = []
    real = A.hashlib.scrypt
    monkeypatch.setattr(A.hashlib, "scrypt", lambda *a, **k: (runs.append(k.get("n")), real(*a, **k))[1])
    counts = []
    for name in ("admin", "nobody"):
        runs.clear()
        assert client(app).post("/api/login", json={"username": name, "password": "x"}).status_code == 401
        counts.append(list(runs))
    assert counts[0] == counts[1] and len(counts[0]) == 1


def test_only_two_password_checks_run_at_once_and_the_rest_is_turned_away(app, monkeypatch):
    from lac.web import auth as A
    first_admin(client(app), PW)
    now, peak, lock, go = [0], [0], threading.Lock(), threading.Event()

    def slow(pw, h):
        with lock:
            now[0] += 1
            peak[0] = max(peak[0], now[0])
        go.wait(5)
        with lock:
            now[0] -= 1
        return False
    monkeypatch.setattr(A, "verify_password", slow)

    async def flood():
        import httpx
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=f"http://127.0.0.1:{app.state.lac.settings.port}") as c:
            tasks = [asyncio.create_task(c.post("/api/login", json={"username": f"n{i}", "password": "x"})) for i in range(40)]
            await asyncio.sleep(0.5)
            t0 = time.monotonic()
            assert (await c.get("/")).status_code == 200                  # everybody else is still served
            waited = time.monotonic() - t0
            go.set()
            return [r.status_code for r in await asyncio.gather(*tasks)], waited
    codes, waited = asyncio.run(flood())
    assert peak[0] == 2 and codes.count(401) == 10 and codes.count(429) == 30 and waited < 1


def test_the_list_of_failed_names_has_an_end(app):
    from lac.web import auth as A
    a = app.state.lac.auth
    for i in range(A.MAX_FAILS):
        assert a.attempt("admin|x") == 0
        a.failed("admin|x")
    for i in range(A.MAX_NAMES + 500):
        a.attempt(f"n{i}|x")
        a.failed(f"n{i}|x")
    assert len(a._fails) <= A.MAX_NAMES and a.attempt("admin|x") > 200        # a flood of names does not lift a lock


def test_big_bodies_are_refused_while_they_arrive(app):
    def body(total):
        yield b'{"username":"admin","password":"'
        for _ in range(total // 65536):
            yield b"x" * 65536
        yield b'"}'
    c = client(app)
    assert c.post("/api/login", content=body(4 << 20), headers={"Content-Type": "application/json"}).status_code == 413
    assert c.post("/api/setup", json={"username": "x" * 20000}).status_code == 413
    first_admin(c, PW)
    assert c.post("/api/actions/file.mkdir/preview", json={"args": {"path": "/tmp/" + "x" * (9 << 20)}}).status_code == 413
    # the editor's largest file, every character escaped, still gets in
    from lac.core import textfile as TF
    big = "\u0001" * TF.MAX_BYTES
    r = c.post("/api/actions/file.mkdir/preview", json={"args": {"path": big}})
    assert r.status_code == 200


# ------------------------------------------------------------------ password change
@pytest.mark.parametrize("change", ["set_password", "reset_admin"])
def test_a_login_on_its_way_does_not_survive_the_password_change(app, monkeypatch, change):
    """The old password is checked, then the administrator changes it (or runs set-admin), then the session is made."""
    from lac.web import auth as A
    first_admin(client(app), PW)
    store = app.state.lac.auth
    real = A.verify_password

    def check(pw, h):
        ok = real(pw, h)
        getattr(store, change)("admin", "Another-Pass-2")
        return ok
    monkeypatch.setattr(A, "verify_password", check)
    r = sign_in(client(app), PW)
    assert r.status_code == 401 and "set-cookie" not in r.headers
    with sqlite3.connect(store.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
    monkeypatch.setattr(A, "verify_password", real)
    assert sign_in(client(app), "Another-Pass-2").status_code == 200


# ------------------------------------------------------------------ connections
def test_a_silent_connection_is_closed_and_a_slow_page_is_not(app, monkeypatch):
    """Real sockets: 1,000 connections that say nothing used up every file the service may open."""
    import uvicorn
    from lac.web import conns
    monkeypatch.setattr(conns, "FIRST_REQUEST", 1)

    @app.get("/slow-for-test")
    async def slow():
        await asyncio.sleep(2)
        return {"ok": 1}
    app.router.routes.insert(0, app.router.routes.pop())
    sock = socket.create_server(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, http=conns.Protocol, log_level="error"))
    t = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    t.start()
    try:
        port = sock.getsockname()[1]
        silent, slow_ = socket.create_connection(("127.0.0.1", port)), socket.create_connection(("127.0.0.1", port))
        slow_.sendall(f"GET /slow-for-test HTTP/1.1\r\nHost: 127.0.0.1:{app.state.lac.settings.port}\r\n\r\n".encode())
        silent.settimeout(5)
        t0 = time.monotonic()
        assert silent.recv(10) == b"" and time.monotonic() - t0 < 4
        slow_.settimeout(5)
        assert slow_.recv(100).startswith(b"HTTP/1.1 200")
    finally:
        server.should_exit = True
        t.join(5)


def test_the_soft_file_limit_is_raised():
    import subprocess
    code = ("import resource as r; r.setrlimit(r.RLIMIT_NOFILE, (256, r.getrlimit(r.RLIMIT_NOFILE)[1]))\n"
            "from lac.web.conns import raise_file_limit, OPEN_FILES; raise_file_limit()\n"
            "s, h = r.getrlimit(r.RLIMIT_NOFILE); assert s == (OPEN_FILES if h == r.RLIM_INFINITY else min(h, OPEN_FILES)), (s, h)")
    subprocess.run([sys.executable, "-c", code], check=True, cwd=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


MOVED = """
const fs = require('fs'), vm = require('vm'), [,, file, url, kept] = process.argv, u = new URL(url), data = new Map(Object.entries(JSON.parse(kept)));
const localStorage = { get length() { return data.size; }, key: i => [...data.keys()][i], getItem: k => data.has(k) ? data.get(k) : null, setItem: (k, v) => data.set(k, v) };
let to = null; const location = { hostname: u.hostname, port: u.port, hash: u.hash, replace: x => { to = x; } };
vm.runInNewContext(fs.readFileSync(file, 'utf8'), { window: { localStorage }, location, JSON, String, encodeURIComponent, decodeURIComponent });
console.log(JSON.stringify({ to, kept: Object.fromEntries(data) }));
"""


def moved(url, kept, tmp_path):
    import json
    import subprocess
    from pathlib import Path
    (tmp_path / "moved-run.cjs").write_text(MOVED)
    js = Path(__file__).resolve().parents[2] / "lac/static/js/moved.js"
    r = subprocess.run(["node", tmp_path / "moved-run.cjs", js, url, json.dumps(kept)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_whoever_used_localhost_keeps_the_look(tmp_path):
    look = {"lac.design": "orbit", "lac.theme": "dark", "lac.lang": "en", "lac.nav": "rail", "lac.nav.folded": '["nav.s.data","nav.s.tools"]',
            "lac.hidden": "0", "lac.ws.perm": "512.5", "lac.ws.perm.mode": "split", "lac.ed.indent": "tab"}
    a = moved("http://localhost:18710/#/users?q=kim", {**look, "lac.csrf": "SECRET", "lac.target": "7", "other": "x"}, tmp_path)
    assert a["to"].startswith("http://127.0.0.1:18710/moved#") and "SECRET" not in a["to"] and "target" not in a["to"]
    b = moved(a["to"], {}, tmp_path)
    assert b == {"to": "/#/users?q=kim", "kept": look}
    assert moved(a["to"], {"lac.design": "ember"}, tmp_path)["kept"]["lac.design"] == "ember"            # what was chosen here stays


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_a_foreign_page_cannot_put_anything_else_there(tmp_path):
    import json
    from urllib.parse import quote
    evil = {"look": {"lac.nav.folded": "[broken", "lac.csrf": "x", "lac.target": "3", "lac.design": "<b>", "lac.theme": "blue", "lac.ws.perm": "1e99"},
            "page": "//evil.example/"}
    for frag in (quote(json.dumps(evil)), "%", "null", "", quote("[]"), quote('{"look": 5, "page": {}}')):
        assert moved("http://127.0.0.1:18710/moved#" + frag, {}, tmp_path) == {"to": "/", "kept": {}}, frag


# ------------------------------------------------------------------ the first visit after an update
def test_a_browser_takes_the_new_scripts_after_an_update(app):
    """1.2.4 served its scripts below /static/ and without Cache-Control. A tab that was open during the update went on taking app.js from its memory
    after a reload, next to the new api.js: it could never sign in again. (Clear-Site-Data does not empty that memory, and it empties the cache of
    every other program on 127.0.0.1.) So nothing of this version has an address of that one, and every script is asked for again each time."""
    c = client(app)
    page = c.get("/")
    assert "clear-site-data" not in page.headers and "set-cookie" not in page.headers
    ours = [f for f in STATIC.rglob("*") if f.suffix in (".html", ".js", ".css") and "vendor" not in f.parts]
    assert not [str(f) for f in ours if re.search(r"""["'(` ]/static/""", f.read_text())]
    assert c.get("/static/js/app.js").status_code == 404
    addresses = re.findall(r'(?:src|href)="(/[^"]+)"', page.text)
    assert len(addresses) > 12 and all(c.get(a).status_code == 200 for a in addresses)
    for path in [a for a in addresses if a.endswith((".js", ".css"))]:
        r = c.get(path)
        assert r.headers["cache-control"] == "no-cache", path
        assert c.get(path, headers={"If-None-Match": r.headers["etag"]}).status_code == 304


def test_a_tab_of_the_version_before_does_not_ask_for_the_password_for_ever(app):
    c, browser = client(app), {"Sec-Fetch-Mode": "cors"}
    first_admin(c, PW)
    del c.headers["X-CSRF-Token"]
    assert c.get("/api/session", headers=browser).status_code == 409                                     # its page: "server unreachable" -> loaded anew
    assert c.get("/api/session", headers={**browser, "X-LAC-Page": "2"}).json()["authenticated"] is False
    assert client(app).get("/api/session", headers=browser).status_code == 200                          # not logged in: the sign-in page is right
