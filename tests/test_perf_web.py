"""Performance work of the web layer (docs/PERFORMANCE.md): the meta payload, the remembered helper ping, the unit-file cache,
visibility-aware timers. Each test checks the thing that makes the shortcut *safe*: when the remembered answer must be dropped."""
import dataclasses
import os
import shutil
import time
import types
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lac.core.executor import LocalExecutor, _record, trace
from lac.core.models import ExecResult
from lac.web import helperstate as HS
from lac.web import unitcache as UC

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "lac" / "static" / "js"


# ------------------------------------------------------------------ /api/meta
@pytest.fixture
def client(tmp_data):
    from lac.config import load_settings
    from lac.web.app import create_app
    s = load_settings()
    s.helper_path = "/nonexistent/lac-helper"
    c = TestClient(create_app(s), base_url=f"http://127.0.0.1:{s.port}")
    assert c.post("/api/setup", json={"username": "admin", "password": "Test-Password-1"}).status_code == 200
    return c


def test_meta_is_small_by_default_and_complete_on_request(client):
    m = client.get("/api/meta").json()
    assert "actions" not in m and {"host", "os", "app_user", "helper", "rollback_seconds", "core_version"} <= set(m)
    assert len(client.get("/api/meta").content) < 4096
    full = client.get("/api/meta", params={"actions": 1}).json()
    assert len(full["actions"]) > 100 and "title" in next(iter(full["actions"].values()))
    assert client.get("/api/meta", params={"fresh": 1}).status_code == 200


def test_web_ui_does_not_read_meta_actions():
    """The default payload dropped `actions`: nothing in the UI may depend on it."""
    for f in JS.rglob("*.js"):
        text = f.read_text()
        assert "meta.actions" not in text and "meta?.actions" not in text, f


# ------------------------------------------------------------------ remembered helper ping
class FakeHelperEx(LocalExecutor):
    """A helper that answers `ping` and `run`; counts the processes it would have started."""

    def __init__(self, version="v1", ok=True):
        super().__init__("/fake/lac-helper")
        self.version, self.ok, self.pings, self.runs = version, ok, 0, 0

    def helper_available(self):
        return True

    def helper(self, payload, timeout=900):
        if payload["op"] == "ping":
            self.pings += 1
            return {"ok": True, "version": self.version, "uid": 0, "actions": []} if self.ok else {"ok": False, "error": "helper_unavailable", "detail": "sudo: a password is required"}
        self.runs += 1
        return {"ok": True, "steps": [{"kind": "helper", "display": "fake", "argv": ["fake"], "returncode": 0, "stdout": "", "stderr": ""}], "checks": [], "steps_ok": True}


def test_probe_remembers_one_identity_and_drops_it_when_it_changes():
    ex, ident = FakeHelperEx(), ["A"]
    p = HS.HelperProbe(ex, ident=lambda: ident[0])
    for _ in range(3):
        assert p.ping(cached=True)["version"] == "v1"
    assert ex.pings == 1
    ident[0] = "B"                                       # the installed files were replaced (setup-privileged.sh)
    ex.version = "v2"
    assert p.ping(cached=True)["version"] == "v2" and ex.pings == 2


def test_probe_never_serves_when_not_asked_or_unknown_or_old_or_failed():
    ex = FakeHelperEx()
    p = HS.HelperProbe(ex, ident=lambda: "A")
    p.ping(cached=True)
    p.ping(cached=False)                                 # a changing action, or `fresh=1`: always a real ping
    assert ex.pings == 2
    unknown = HS.HelperProbe(ex, ident=lambda: None)     # identity unknown (other layout): never cached
    unknown.ping(cached=True); unknown.ping(cached=True)
    assert ex.pings == 4
    old = HS.HelperProbe(ex, ident=lambda: "A", ttl=0)
    old.ping(cached=True); old.ping(cached=True)
    assert ex.pings == 6
    bad = FakeHelperEx(ok=False)
    q = HS.HelperProbe(bad, ident=lambda: "A")
    assert not q.ping(cached=True)["ok"] and not q.ping(cached=True)["ok"]
    assert bad.pings == 2                                # a failure is asked again: the fixed sudo rule is seen at once
    bad.ok = True
    assert q.ping(cached=True)["ok"]


def test_identity_follows_the_files(tmp_path, monkeypatch):
    helper, lib = tmp_path / "lac-helper", tmp_path / "lib"
    helper.write_text("a"); lib.mkdir()
    monkeypatch.setattr(HS, "DEFAULT_HELPER", str(helper)); monkeypatch.setattr(HS, "HELPER_LIB", str(lib))
    first = HS.identity(str(helper))
    assert first is not None and HS.identity(str(helper)) == first
    helper.write_text("bb")                              # the entry point replaced
    second = HS.identity(str(helper))
    assert second != first
    os.rename(lib, tmp_path / "old"); lib.mkdir()        # the core copy replaced as a whole (rm -rf + mv)
    assert HS.identity(str(helper)) != second
    assert HS.identity("/somewhere/else") is None


def _web_runner(tmp_path, ex):
    from lac.core.audit import AuditLog
    return HS.WebRunner(ex, AuditLog(tmp_path / "audit.db"), "tester", str(tmp_path / "state"), None)


def _via_helper(r, readonly):
    """What Runner.run does for a privileged action, without any real action behind it (no system is touched)."""
    res = types.SimpleNamespace(status="", message="", steps=[], checks=[])
    action = types.SimpleNamespace(id="x.fake", readonly=readonly)
    out = r._run_via_helper(res, action, {}, "en", False, None)
    return res, out


def test_reads_reuse_the_ping_and_changes_always_ask_again(tmp_path):
    from lac.core import runner as RN
    ex = FakeHelperEx(version=RN.core_version())
    r = _web_runner(tmp_path, ex)
    r.probe = HS.HelperProbe(ex, ident=lambda: "A")
    for _ in range(3):
        assert _via_helper(r, readonly=True)[1] is True                  # privileged read-only action
    assert ex.runs == 3 and ex.pings == 1
    for _ in range(2):
        assert _via_helper(r, readonly=False)[1] is True                 # a change: a fresh ping in front of it, every time
    assert ex.runs == 5 and ex.pings == 3
    assert r.helper_status(cached=True)["current"] is True


def test_an_outdated_helper_is_still_refused_from_the_remembered_answer(tmp_path):
    ex = FakeHelperEx(version="not-this-version")
    r = _web_runner(tmp_path, ex)
    r.probe = HS.HelperProbe(ex, ident=lambda: "A")
    for _ in range(2):
        res, out = _via_helper(r, readonly=True)
        assert out is None and res.status == "permission_required" and ex.runs == 0     # never run as root, remembered or not
    assert ex.pings == 1


def test_meta_helper_badge_recheck_bypasses_the_memory(tmp_path):
    ex = FakeHelperEx()
    r = _web_runner(tmp_path, ex)
    r.probe = HS.HelperProbe(ex, ident=lambda: "A")
    r.helper_status(cached=True); r.helper_status(cached=True)
    assert ex.pings == 1
    r.helper_status(cached=False)
    assert ex.pings == 2


# ------------------------------------------------------------------ unit-file cache
class CountingEx:
    target = "local"

    def __init__(self, out="a.service enabled enabled\nb.service disabled enabled\n", rc=0):
        self.out, self.rc, self.calls = out, rc, []

    def run(self, argv, **kw):
        self.calls.append(list(argv))
        _record(" ".join(argv))                     # like the real executor: the command is shown as a data source
        return ExecResult(kind="exec", display=" ".join(argv), argv=list(argv), returncode=self.rc, stdout=self.out)

    def other(self):
        return "attribute passes through"


@pytest.fixture
def units(tmp_path):
    d = tmp_path / "system"; d.mkdir()
    (d / "a.service").write_text("[Service]\nExecStart=/bin/true\n[Install]\nWantedBy=multi-user.target\n")
    (d / "multi-user.target.wants").mkdir()
    return d


LUF = ["systemctl", "list-unit-files", "--type=service", "--no-legend", "--no-pager"]


def test_unit_cache_serves_the_second_call_and_says_so(units):
    ex, c = CountingEx(), UC.UnitFileCache(paths=[str(units)])
    w = c.wrap(ex)
    with trace() as calls:
        r1, r2 = w.run(LUF), w.run(LUF)
    assert r1.stdout == r2.stdout and len(ex.calls) == 1 and c.hits == 1
    assert any("cached: unit files unchanged since" in x for x in calls) and any(x == " ".join(LUF) for x in calls)
    assert w.other() == "attribute passes through"
    w.run(["systemctl", "get-default"]); w.run(["systemctl", "list-unit-files", "--type=timer"])
    assert len(ex.calls) == 3                            # other commands and other types are never served from it


@pytest.mark.parametrize("change", ["add", "remove", "rewrite", "enable", "mask", "dropin", "disable"])
def test_unit_cache_is_dropped_by_every_kind_of_change(units, change):
    ex, c = CountingEx(), UC.UnitFileCache(paths=[str(units)])
    w = c.wrap(ex)
    w.run(LUF)
    time.sleep(0.01)
    wants = units / "multi-user.target.wants"
    if change == "add":
        (units / "c.service").write_text("x")
    elif change == "remove":
        (units / "a.service").unlink()
    elif change == "rewrite":
        (units / "a.service").write_text("[Service]\nExecStart=/bin/false\n")        # in place, other content
    elif change == "enable":
        os.symlink(units / "a.service", wants / "a.service")                          # systemctl enable: a link in *.wants
    elif change == "mask":
        os.symlink("/dev/null", units / "a.service.mask")
    elif change == "dropin":
        (units / "a.service.d").mkdir(); (units / "a.service.d" / "o.conf").write_text("[Service]\n")
    elif change == "disable":
        os.symlink(units / "a.service", wants / "a.service"); w.run(LUF); os.unlink(wants / "a.service")
    before = len(ex.calls)
    w.run(LUF)
    assert len(ex.calls) == before + 1, change


def test_unit_cache_limits(units):
    ex = CountingEx(rc=1)
    c = UC.UnitFileCache(paths=[str(units)])
    w = c.wrap(ex); w.run(LUF); w.run(LUF)
    assert len(ex.calls) == 2                            # a failed read is never kept
    ex2 = CountingEx()
    c2 = UC.UnitFileCache(paths=[str(units)], max_age=0)
    w2 = c2.wrap(ex2); w2.run(LUF); w2.run(LUF)
    assert len(ex2.calls) == 2                           # MAX_AGE
    remote = types.SimpleNamespace(target="3", run=lambda *a, **k: None)
    assert c.wrap(remote) is remote                      # a remote server is always read live
    r = dataclasses.replace(c2.wrap(CountingEx()).run(LUF))
    r.stdout = "changed by a caller"                     # a caller cannot damage what is remembered
    c3 = UC.UnitFileCache(paths=[str(units)]); w3 = c3.wrap(CountingEx()); w3.run(LUF).stdout = "changed"
    assert w3.run(LUF).stdout.startswith("a.service")


@pytest.mark.skipif(shutil.which("systemctl") is None or shutil.which("systemd-analyze") is None, reason="systemd tools needed")
@pytest.mark.parametrize("kind", ["service", "timer"])
def test_unit_cache_equals_systemd_on_this_machine(kind):
    """The remembered answer is the live answer: same units, same states, and it is really used the second time."""
    ex = LocalExecutor("/nonexistent/lac-helper")
    c = UC.UnitFileCache()
    w = c.wrap(ex)
    argv = ["systemctl", "list-unit-files", f"--type={kind}", "--no-legend", "--no-pager"]
    live = ex.run(argv)
    if live.returncode != 0:
        pytest.skip("systemd not reachable")
    first, second = w.run(argv), w.run(argv)
    state = lambda r: sorted(tuple(ln.split()[:2]) for ln in r.stdout.splitlines() if ln.strip())
    assert state(first) == state(live) == state(second)
    assert c.hits == 1 and len(c.paths_for(ex)) >= 3


# ------------------------------------------------------------------ the browser side
def test_live_pages_poll_only_while_visible():
    for page in ("dashboard", "processes", "logs"):
        src = (JS / "pages" / f"{page}.js").read_text()
        assert "setInterval" not in src and "from '../visible.js'" in src, page
    v = (JS / "visible.js").read_text()
    assert "visibilitychange" in v and "document.hidden" in v and "clearInterval" in v


def test_topology_asks_for_the_relations_at_the_same_time_as_discovery():
    src = (JS / "pages" / "topology.js").read_text()
    assert src.index("const rel = relations();") < src.index("await api.get('/api/discovery'")


# ------------------------------------------------------------------ gzip
def test_large_answers_are_compressed_and_identical(client):
    raw = client.get("/api/guide", headers={"Accept-Encoding": "identity"})
    zipped = client.get("/api/guide", headers={"Accept-Encoding": "gzip"})
    assert raw.status_code == zipped.status_code == 200
    assert "content-encoding" not in raw.headers and zipped.headers["content-encoding"] == "gzip"
    assert zipped.num_bytes_downloaded < len(raw.content) / 3                     # bytes on the wire
    assert zipped.json() == raw.json() and "accept-encoding" in zipped.headers["vary"].lower()   # the client decoded it, the data is the same


def test_static_files_are_compressed_but_fonts_and_images_are_not(client):
    css = client.get("/static/css/app.css", headers={"Accept-Encoding": "gzip"})
    assert css.headers.get("content-encoding") == "gzip" and css.text == (ROOT / "lac/static/css/app.css").read_text()
    for path in ("/static/vendor/fonts/JetBrainsMono-Regular.woff2", "/static/img/prompt-176.png"):
        r = client.get(path, headers={"Accept-Encoding": "gzip"})
        assert r.status_code == 200 and "content-encoding" not in r.headers, path


def test_small_answers_and_the_csrf_carriers_are_never_compressed(client, monkeypatch):
    h = {"Accept-Encoding": "gzip"}
    assert "content-encoding" not in client.get("/api/rollbacks", headers=h).headers         # below 1 KB
    assert "content-encoding" not in client.get("/api/session", headers=h).headers
    from lac.web import compress as CP
    assert {"/api/session", "/api/login", "/api/setup", "/api/password"} <= CP.SECRET_PATHS
    big = client.post("/api/login", json={"username": "admin", "password": "Test-Password-1"}, headers=h)
    assert big.status_code == 200 and "content-encoding" not in big.headers


def test_the_secret_paths_stay_plain_even_when_large():
    """A later change that makes the session answer bigger must not make it compressible (BREACH)."""
    import asyncio
    from lac.web.compress import SafeGZip

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": b'{"csrf":"%s"}' % (b"x" * 5000)})

    async def call(path):
        seen = {}

        async def send(m):
            if m["type"] == "http.response.start":
                seen["h"] = dict(m["headers"])

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}
        await SafeGZip(app)({"type": "http", "path": path, "method": "GET", "headers": [(b"accept-encoding", b"gzip")], "query_string": b""}, receive, send)
        return seen["h"]

    assert b"content-encoding" not in asyncio.run(call("/api/session"))
    assert asyncio.run(call("/api/other"))[b"content-encoding"] == b"gzip"


def test_settings_page_lets_go_of_its_window_listener():
    """Found by the leak check (docs/PERFORMANCE.md): the page kept `window` pointing at itself until the next theme change."""
    src = (JS / "pages" / "settings.js").read_text()
    assert "destroy: () => window.removeEventListener('lac:theme', follow)" in src


def test_an_address_change_before_the_frame_exists_is_ignored():
    """Found while taking the v1.2.0 screenshots: a hashchange during boot threw in paintHeader()."""
    assert "window.addEventListener('hashchange', () => { if (navEl) route(); });" in (JS / "app.js").read_text()
