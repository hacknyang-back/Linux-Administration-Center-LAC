"""Performance work of the web layer (docs/PERFORMANCE.md): the meta payload, the remembered helper ping, the unit-file cache,
visibility-aware timers. Each test checks the thing that makes the shortcut *safe*: when the remembered answer must be dropped."""
import fnmatch
import os
import shutil
import string
import threading
import time
import types
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lac.core.executor import LocalExecutor, _record, trace
from lac.core.models import ExecResult
from lac.web import helperstate as HS
from lac.web import unitcache as UC
from lac.web import aptcache as AC
from scripts.first_setup import first_admin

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
    assert first_admin(c, "Test-Password-1").status_code == 200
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


# ------------------------------------------------------------------ boot settings of the units (lac/web/unitcache.py)
class CountingEx:
    """Answers like systemctl / apt; for list-unit-files only the rows the name patterns ask for."""
    target = "local"
    OUT = ("a.service enabled enabled\nb.service disabled enabled\nc@.service static -\n"
           "t.timer enabled enabled\nu@.timer static -\nx.mount generated -\n")

    def __init__(self, out=OUT, rc=0, delay=0.0, own=None, own_rc=0):
        self.out, self.rc, self.delay, self.calls = out, rc, delay, []
        self.own, self.own_rc = own, own_rc                     # what the unprivileged `systemctl --root=/` sees, when that differs

    def run(self, argv, **kw):
        self.calls.append(list(argv))
        if kw.get("record", True):
            _record(" ".join(argv))
        out, rc = (self.own or self.out, self.own_rc) if "--root=/" in argv else (self.out, self.rc)
        names = [a for a in argv[2:] if not a.startswith("-") and a != "list-unit-files"]
        if "list-unit-files" in argv and names:
            out = "".join(ln + "\n" for ln in out.splitlines() if any(fnmatch.fnmatchcase(ln.split()[0], n) for n in names))
        if self.delay:
            time.sleep(self.delay)
        return ExecResult(kind="exec", display=" ".join(argv), argv=list(argv), returncode=rc, stdout="" if rc else out, stderr="boom" if rc else "")

    def other(self):
        return "attribute passes through"

    @property
    def reads(self):                                             # one read = its parts by name
        return sum(1 for c in self.calls if "--root=/" in c and "[a-f]*.service" in c)

    @property
    def asked_pid1(self):
        return [c for c in self.calls if "list-unit-files" in c and "--root=/" not in c]


@pytest.fixture
def units(tmp_path):
    d = tmp_path / "system"; d.mkdir()
    (d / "a.service").write_text("[Service]\nExecStart=/bin/true\n[Install]\nWantedBy=multi-user.target\n")
    (d / "b.service").write_text("[Service]\nExecStart=/bin/true\n")
    (d / "multi-user.target.wants").mkdir()
    return d


LUF = ["systemctl", "list-unit-files", "--type=service", "--no-legend", "--no-pager"]
LUF_TIMER = ["systemctl", "list-unit-files", "--type=timer", "--no-legend", "--no-pager"]
pairs = lambda r: [tuple(ln.split()[:2]) for ln in r.stdout.splitlines()]


def test_the_name_patterns_cover_every_unit_exactly_once():
    first = string.ascii_letters + string.digits + ":-_.\\"
    for kind, pats in UC.PATTERNS.items():
        for a in first:
            for b in [""] + list(first):
                name = f"{a}{b}x.{kind}" if b else f"{a}.{kind}"
                assert sum(fnmatch.fnmatchcase(name, p) for part in pats for p in part) == 1, name


def test_boot_settings_are_read_outside_pid1_and_kept_while_the_files_are_unchanged(units):
    ex, c = CountingEx(), UC.UnitFileCache(paths=[str(units)])
    with trace() as calls:
        r1, r2 = c.wrap(ex).run(LUF), c.wrap(ex).run(LUF)
    assert pairs(r1) == pairs(r2) == [("a.service", "enabled"), ("b.service", "disabled"), ("c@.service", "static")]
    assert ex.reads == 1 and c.hits == 1 and not ex.asked_pid1
    assert "--root=/" in calls[0] and any("unit files unchanged since" in x for x in calls[1:])      # a hit is shown as a hit
    assert pairs(c.wrap(ex).run(LUF_TIMER)) == [("t.timer", "enabled"), ("u@.timer", "static")] and not ex.asked_pid1
    w, n = c.wrap(ex), len(ex.calls)
    assert w.other() == "attribute passes through"
    w.run(["systemctl", "get-default"]); w.run(["systemctl", "list-unit-files", "--type=mount", "--no-legend", "--no-pager"])
    assert len(ex.calls) == n + 2                        # every other command runs as it is


@pytest.mark.parametrize("change", ["add", "remove", "rewrite", "same_size_and_mtime", "link_target", "enable", "mask", "dropin", "dropin_edit", "disable", "new_dir"])
def test_every_kind_of_change_is_read_again(units, tmp_path, change):
    later, real = tmp_path / "later", tmp_path / "elsewhere.service"
    real.write_text("[Service]\n"); os.symlink(real, units / "linked.service")
    d = units / "b.service.d"; d.mkdir(); (d / "o.conf").write_text("[Service]\n")
    ex, c = CountingEx(), UC.UnitFileCache(paths=[str(units), str(later)])
    f, wants = units / "a.service", units / "multi-user.target.wants"
    if change == "disable":
        os.symlink(f, wants / "a.service")
    c.wrap(ex).run(LUF)
    time.sleep(0.02)
    if change == "add":
        (units / "c.service").write_text("x")
    elif change == "remove":
        f.unlink()
    elif change == "rewrite":
        f.write_text("[Service]\nExecStart=/bin/false\n")
    elif change == "same_size_and_mtime":                # cp -p / touch -d: only the ctime tells
        st, text = f.stat(), f.read_text()
        f.write_text(text.replace("multi-user", "multi-usex")); os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
        assert f.stat().st_mtime_ns == st.st_mtime_ns and f.stat().st_size == st.st_size
    elif change == "link_target":                        # systemctl link: the file lives outside the unit directories
        real.write_text("[Install]\nWantedBy=x.target\n")
    elif change == "enable":
        os.symlink(f, wants / "a.service")
    elif change == "mask":
        f.unlink(); os.symlink("/dev/null", f)
    elif change == "dropin":
        (units / "a.service.d").mkdir(); (units / "a.service.d" / "o.conf").write_text("[Service]\n")
    elif change == "dropin_edit":
        (d / "o.conf").write_text("[Install]\nAlias=z.service\n")
    elif change == "disable":
        os.unlink(wants / "a.service")
    elif change == "new_dir":                            # /run/systemd/transient and the like appear later
        later.mkdir(); (later / "n.service").write_text("x")
    w = c.wrap(ex, defer=True); w.run(LUF)
    assert w.boot["state"] == "pending", change          # never the old answer in the meantime
    c.wrap(ex).run(LUF)
    assert ex.reads == 2, change


def test_what_this_account_cannot_read_is_asked_from_pid1_and_never_guessed(units):
    os.chmod(units / "b.service", 0)                     # like the 0640 units of netplan
    ex = CountingEx(own=CountingEx.OUT.replace("a.service enabled", "a.service bad").replace("b.service disabled", "b.service static"))
    r = UC.UnitFileCache(paths=[str(units)]).wrap(ex).run(LUF)
    assert ("a.service", "enabled") in pairs(r) and ("b.service", "disabled") in pairs(r)
    assert [c[-2:] for c in ex.asked_pid1] == [["a.service", "b.service"]]      # these two only
    assert "-- a.service b.service" in r.display
    os.chmod(units / "b.service", 0o644)


@pytest.mark.parametrize("what", ["closed_dir", "shared_dropin"])
def test_a_closed_directory_means_pid1_answers_everything(units, what):
    d = units / ("multi-user.target.wants" if what == "closed_dir" else "service.d"); d.mkdir(exist_ok=True)
    if what == "shared_dropin":
        (d / "x.conf").write_text("x"); os.chmod(d / "x.conf", 0)
    else:
        os.chmod(d, 0)
    ex = CountingEx(own="a.service disabled enabled\n")  # a link it could not see: "disabled" would be wrong
    r = UC.UnitFileCache(paths=[str(units)]).wrap(ex).run(LUF)
    os.chmod(d, 0o755)
    assert ("a.service", "enabled") in pairs(r) and not any("--root=/" in c for c in ex.calls)


def test_failures_are_reported_not_remembered_and_not_shown_as_a_state(units):
    ex = CountingEx(own_rc=1)
    w = UC.UnitFileCache(paths=[str(units)]).wrap(ex)
    assert ("a.service", "enabled") in pairs(w.run(LUF)) and w.boot["state"] == "current"      # the own process failed: PID 1 answers
    ex, c = CountingEx(rc=1, own_rc=1), UC.UnitFileCache(paths=[str(units)])
    for _ in range(2):
        w = c.wrap(ex); r = w.run(LUF)
        assert r.returncode and not r.stdout and w.boot["state"] == "unread" and "boom" in w.boot["error"]
    assert ex.reads == 2
    old = UC.UnitFileCache(paths=[str(units)], max_age=0); ex = CountingEx()
    old.wrap(ex).run(LUF); old.wrap(ex).run(LUF)
    assert ex.reads == 2                                 # MAX_AGE
    c = UC.UnitFileCache(paths=[str(units)]); c.wrap(CountingEx()).run(LUF).stdout = "changed"
    assert c.wrap(CountingEx()).run(LUF).stdout.startswith("a.service")          # a caller cannot damage what is remembered


def test_the_same_question_while_a_read_is_in_progress_joins_it(units):
    ex, c, out = CountingEx(delay=0.2), UC.UnitFileCache(paths=[str(units)]), []
    ts = [threading.Thread(target=lambda: out.append(pairs(c.wrap(ex).run(LUF)))) for _ in range(4)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert ex.reads == 1 and c.joins == 3 and len(out) == 4 and all(o == out[0] for o in out)


def test_files_that_change_during_a_read_are_read_again_before_anyone_gets_an_answer(units):
    ex, c, out = CountingEx(delay=0.15), UC.UnitFileCache(paths=[str(units)], workers=5), []
    t = threading.Thread(target=lambda: out.append(pairs(c.wrap(ex).run(LUF)))); t.start()
    time.sleep(0.05)
    (units / "new.service").write_text("x"); ex.out = ex.OUT + "new.service static -\n"
    t.join()
    assert ex.reads == 2 and ("new.service", "static") in out[0]


def test_deferred_names_every_unit_and_claims_no_boot_setting(units):
    ex, c = CountingEx(delay=0.2), UC.UnitFileCache(paths=[str(units)])
    w, t = c.wrap(ex, defer=True), time.perf_counter()
    r = w.run(LUF)
    assert time.perf_counter() - t < 0.15 and w.boot["state"] == "pending"
    assert pairs(r) == [("a.service", UC.PENDING), ("b.service", UC.PENDING)]
    full = c.wrap(ex); full.run(LUF)
    assert full.boot["state"] == "current" and ex.reads == 1                     # the waiting request joins the read `defer` started
    w = c.wrap(ex, defer=True); w.run(LUF)
    assert w.boot["state"] == "current"


def test_one_request_looks_at_the_files_once(units, monkeypatch):
    ex, c, scans = CountingEx(), UC.UnitFileCache(paths=[str(units)]), []
    real = UC.Scan
    monkeypatch.setattr(UC, "Scan", lambda paths: scans.append(1) or real(paths))
    def request():
        w = c.wrap(ex); w.prepare("service"); return w.run(LUF)
    request(); assert len(scans) == 2                    # before and after the read
    scans.clear(); r = request()
    assert len(scans) == 1 and "unit files unchanged since" in r.display and c.hits == 1
    scans.clear(); (units / "a.service").write_text("x"); request()
    assert len(scans) == 2 and ex.reads == 2             # an answer handed over once is not used for the next request


def test_remote_is_always_read_live_with_a_name_pattern(units):
    ex, c = CountingEx(), UC.UnitFileCache(paths=[str(units)])
    ex.target = "3"
    for _ in range(2):
        w = c.wrap(ex); w.prepare("service"); r = w.run(LUF)
        assert pairs(r)[0] == ("a.service", "enabled") and w.boot["state"] == "current"
    assert ex.calls == [LUF + ["*.service"]] * 2         # on that server, every time, once per request
    w = c.wrap(ex, defer=True); w.prepare("service"); w.run(LUF)
    assert w.boot["state"] == "pending" and len(ex.calls) == 2


def test_services_route_keeps_running_state_and_boot_setting_apart(client, monkeypatch, units):
    # Changes to unrelated real units can legitimately invalidate a cache between requests.
    # Keep the simulated unit files and systemctl answers in the same isolated scope.
    (units / "zz.service").write_text("[Service]\nExecStart=/bin/true\n")
    (units / "yy.service").write_text("[Service]\nExecStart=/bin/true\n")
    monkeypatch.setattr(UC, "unit_paths", lambda ex: (str(units),))
    real, broken, seen = LocalExecutor.run, set(), []

    def run(self, argv, **kw):
        seen.append(" ".join(argv))
        if "list-units" in argv:
            if "run" in broken:
                return ExecResult(kind="exec", display="x", returncode=1, stderr="Failed to connect to bus")
            return ExecResult(kind="exec", display="x", returncode=0, stdout=f"zz.service loaded {state[0]} dead Z z\n")
        if "list-unit-files" in argv:
            if "boot" in broken:
                return ExecResult(kind="exec", display="x", returncode=1, stderr="no unit files for you")
            time.sleep(0.1)
            return ExecResult(kind="exec", display="x", returncode=0, stdout="zz.service enabled enabled\nyy.service static -\n" if "[!a-s]*.service" in argv else "")
        return real(self, argv, **kw)
    state = ["active"]
    monkeypatch.setattr(LocalExecutor, "run", run)
    row = lambda d: next(u for u in d["items"] if u["unit"] == "zz.service")
    d = client.get("/api/services?defer=1").json()
    assert d["boot"]["state"] == "pending" and row(d)["enabled"] is None and row(d)["active"] == "active"
    state[0] = "failed"                                  # dies while the boot settings are read: the second answer says so
    d = client.get("/api/services").json()
    assert d["boot"]["state"] == "current" and (row(d)["enabled"], row(d)["active"]) == ("enabled", "failed")
    boot_only = next(u for u in d["items"] if u["unit"] == "yy.service")
    assert boot_only["enabled"] == "static" and boot_only["active"] is boot_only["sub"] is None
    state[0] = "inactive"                                # boot settings remembered, running state never
    d = client.get("/api/services?defer=1").json()
    assert d["boot"]["state"] == "current" and (row(d)["enabled"], row(d)["active"]) == ("enabled", "inactive")
    broken.add("run")
    d = client.get("/api/services").json()
    assert d["run"]["state"] == "unread" and "bus" in d["run"]["error"] and all(u["active"] is None for u in d["items"])


@pytest.mark.skipif(shutil.which("systemctl") is None or shutil.which("systemd-analyze") is None, reason="systemd tools needed")
@pytest.mark.parametrize("kind", ["service", "timer"])
def test_boot_settings_equal_systemd_on_this_machine(kind):
    ex = LocalExecutor("/nonexistent/lac-helper")
    argv = ["systemctl", "list-unit-files", f"--type={kind}", "--no-legend", "--no-pager"]
    # A transient unit may appear while we compare three separate reads. Require a
    # stable directory snapshot for the one-read assertion. Never retry a stable mismatch.
    for _ in range(3):
        c = UC.UnitFileCache()
        paths = c.paths_for(ex)
        before = UC.Scan(paths)
        live = ex.run(argv + [f"*.{kind}"])
        if live.returncode != 0:
            pytest.skip("systemd not reachable")
        first, second = c.wrap(ex).run(argv), c.wrap(ex).run(argv)
        after = UC.Scan(paths)
        if before.identity == after.identity:
            break
    else:
        pytest.fail("unit files changed during all three live comparison windows")
    assert sorted(pairs(first)) == sorted(pairs(live)) == sorted(pairs(second)) and c.hits == 1 and c.runs == 1
    names = {n for n in after.names if n.endswith("." + kind)}
    assert names == {u for u, _ in pairs(live)}          # what the page lists while the settings are being read


# ------------------------------------------------------------------ apt list --upgradable
APT = ["apt", "list", "--upgradable"]


@pytest.fixture
def aptdirs(tmp_path):
    (tmp_path / "lists").mkdir(); (tmp_path / "etc" / "sources.list.d").mkdir(parents=True)
    (tmp_path / "status").write_text("Package: a\n")
    (tmp_path / "lists" / "x_Packages").write_text("1")
    (tmp_path / "etc" / "sources.list").write_text("deb http://x y main\n")
    return [str(tmp_path / "status"), str(tmp_path / "lists"), str(tmp_path / "etc")], tmp_path


def test_apt_cache_serves_the_second_call_and_says_so(aptdirs):
    paths, _ = aptdirs
    ex, c = CountingEx(out="Listing...\n"), AC.AptCache(paths=paths)
    w = c.wrap(ex)
    with trace() as calls:
        r1, r2 = w.run(APT), w.run(APT)
    assert r1.stdout == r2.stdout and len(ex.calls) == 1 and c.hits == 1
    assert any("cached: dpkg status, apt lists and /etc/apt unchanged since" in x for x in calls)
    w.run(["apt", "list", "--installed"]); w.run(["apt-cache", "policy"])
    assert len(ex.calls) == 3                            # nothing else is served from it
    assert c.wrap(types.SimpleNamespace(target="2")).target == "2"


@pytest.mark.parametrize("change", ["install", "update", "source", "pin", "newsource"])
def test_apt_cache_is_dropped_by_everything_that_changes_the_answer(aptdirs, change):
    paths, d = aptdirs
    ex, c = CountingEx(out="Listing...\n"), AC.AptCache(paths=paths)
    w = c.wrap(ex); w.run(APT); time.sleep(0.01)
    if change == "install":                              # dpkg -i / apt install / remove / apt-mark hold all rewrite the status file
        (d / "status").write_text("Package: a\nPackage: b\n")
    elif change == "update":                             # apt update: lists change
        (d / "lists" / "y_Packages").write_text("2")
    elif change == "source":
        (d / "etc" / "sources.list").write_text("deb http://x z main\n")
    elif change == "pin":
        (d / "etc" / "preferences").write_text("Package: *\n")
    elif change == "newsource":
        (d / "etc" / "sources.list.d" / "n.list").write_text("deb http://n y main\n")
    w.run(APT)
    assert len(ex.calls) == 2, change


def test_apt_cache_limits(aptdirs):
    paths, _ = aptdirs
    ex = CountingEx(rc=100)
    c = AC.AptCache(paths=paths); w = c.wrap(ex); w.run(APT); w.run(APT)
    assert len(ex.calls) == 2                            # a failed read is never kept
    ex2 = CountingEx(out="Listing...\n")
    w2 = AC.AptCache(paths=paths, max_age=0).wrap(ex2); w2.run(APT); w2.run(APT)
    assert len(ex2.calls) == 2


@pytest.mark.skipif(shutil.which("apt") is None, reason="apt needed")
def test_apt_cache_equals_apt_on_this_machine():
    ex = LocalExecutor("/nonexistent/lac-helper")
    live = ex.run(APT)
    if live.returncode != 0:
        pytest.skip("apt not readable")
    c = AC.AptCache(); w = c.wrap(ex)
    first, second = w.run(APT), w.run(APT)
    norm = lambda r: sorted(ln for ln in r.stdout.splitlines() if "[upgradable" in ln)
    assert norm(first) == norm(live) == norm(second) and c.hits == 1


# ------------------------------------------------------------------ core_version (every /api/meta asked for it 2-3 times)
def test_core_version_is_remembered_and_follows_the_files(monkeypatch, tmp_path):
    from lac.core import runner as CR
    HS._cv[:] = [None, None]
    calls = []
    real = CR.core_version
    monkeypatch.setattr(HS._core_runner, "core_version", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    assert HS.core_version() == real() == HS.core_version() and len(calls) == 1
    # a file of lac/core or the helper changes -> the next call computes again (simulated by another signature)
    monkeypatch.setattr(HS, "_core_signature", lambda: (("x", 1, 2, 3),))
    HS.core_version(); HS.core_version()
    assert len(calls) == 2


def test_meta_names_the_same_host_and_os_as_before(client):
    m = client.get("/api/meta").json()
    assert m["host"] == os.uname().nodename and m["os"] == dict(
        ln.split("=", 1) for ln in Path("/etc/os-release").read_text().splitlines() if "=" in ln)["PRETTY_NAME"].strip('"')
    assert m["core_version"] == HS.core_version()


# ------------------------------------------------------------------ /api/infra/relations: independent reads side by side
def test_independent_reads_run_side_by_side_and_come_back_in_order():
    from lac.web import infra_api as IA
    local = types.SimpleNamespace(target="local")
    def slow(n):
        def f():
            time.sleep(0.2); return n
        return f
    t = time.perf_counter()
    assert IA._side_by_side(local, slow(1), slow(2), slow(3), slow(4)) == [1, 2, 3, 4]
    assert time.perf_counter() - t < 0.5                 # not 0.8 s
    seen = []
    remote = types.SimpleNamespace(target="3")
    assert IA._side_by_side(remote, lambda: seen.append("a") or 1, lambda: seen.append("b") or 2) == [1, 2] and seen == ["a", "b"]
    with pytest.raises(ZeroDivisionError):
        IA._side_by_side(local, lambda: 1, lambda: 1 / 0)


def test_trace_context_is_not_shared_between_side_by_side_reads():
    from lac.web import infra_api as IA
    def reader(tag):
        def f():
            with trace() as calls:
                _record(f"cmd {tag}"); time.sleep(0.05); _record(f"cmd {tag} again")
            return calls
        return f
    a, b = IA._side_by_side(types.SimpleNamespace(target="local"), reader("a"), reader("b"))
    assert a == ["cmd a", "cmd a again"] and b == ["cmd b", "cmd b again"]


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
    css = client.get("/ui/css/app.css", headers={"Accept-Encoding": "gzip"})
    assert css.headers.get("content-encoding") == "gzip" and css.text == (ROOT / "lac/static/css/app.css").read_text()
    for path in ("/ui/vendor/fonts/JetBrainsMono-Regular.woff2", "/ui/img/prompt-176.png"):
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
    assert "window.addEventListener('hashchange', () => { if (frame) route(); });" in (JS / "app.js").read_text()


def test_the_reason_why_the_helper_refuses_reaches_the_web(tmp_path):
    ex = types.SimpleNamespace(helper_available=lambda: True, remote=False, target="local",
                               helper=lambda p, timeout=0: {"ok": False, "error": "helper_unavailable", "detail": "sudo: a password is required"})
    res = _web_runner(tmp_path, ex).run("firewall.enable", {}, confirm=True, rollback_seconds=60)
    assert res.status == "permission_required" and "a password is required" in res.message
