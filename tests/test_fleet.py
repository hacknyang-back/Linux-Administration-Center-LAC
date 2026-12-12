"""Fleet overview: state rules, bounded collection, caching and target separation (fake executors = fixtures, not real servers)."""
import re
import threading
import time
from pathlib import Path

import pytest

from lac.core.models import ExecResult
from lac.core.remote import RemoteError
from lac.web import fleet as F
from test_remote import sshd  # noqa: F401 — fixture: a throwaway non-root sshd on 127.0.0.1

ROOT = Path(__file__).resolve().parent.parent
GB = 1024 ** 3


def res(stdout="", rc=0, stderr=""):
    return ExecResult(kind="exec", display="x", argv=["x"], returncode=rc, stdout=stdout, stderr=stderr, duration_ms=1)


class Fake:
    """Executor stand-in: canned /proc, df and systemctl output."""

    def __init__(self, mem=40, disk=50, failed=(), busy=10, df_ok=True, systemctl_ok=True, error=None, gate=None):
        self.mem, self.disk, self.failed, self.busy, self.df_ok, self.systemctl_ok = mem, disk, failed, busy, df_ok, systemctl_ok
        self.error, self.gate, self.calls, self.ticks = error, gate, 0, 0

    def read_text(self, path, max_bytes=0):
        self.calls += 1
        if self.gate:
            self.gate.wait(10)
        if self.error:
            raise RemoteError(self.error, res(rc=255, stderr="ssh: " + self.error))
        if path == "/proc/stat":
            self.ticks += 1000
            b = self.ticks * self.busy // 100
            return f"cpu  {b} 0 0 {self.ticks - b} 0 0 0 0\n"
        if path == "/proc/meminfo":
            total = 1000000
            return f"MemTotal: {total} kB\nMemAvailable: {total * (100 - self.mem) // 100} kB\n"
        if path == "/proc/uptime":
            return "3600.0 100.0\n"
        if path == "/etc/os-release":
            return 'PRETTY_NAME="Ubuntu 22.04 LTS"\n'
        raise FileNotFoundError(path)

    def run(self, argv, **kw):
        self.calls += 1
        if argv[0] == "df":
            if not self.df_ok:
                return res("", 1, "df: boom")
            head = "Filesystem Type 1B-blocks Used Avail Use% Mounted on\n"
            return res(head + f"/dev/sda2 ext4 {100 * GB} {self.disk * GB} {(100 - self.disk) * GB} {self.disk}% /\n"
                       f"/dev/sr0 iso9660 {GB} {GB} 0 100% /media/cd\n")
        if argv[0] == "systemctl":
            if not self.systemctl_ok:
                return res("", 1, "Failed to connect to bus")
            return res("".join(f"{u} loaded failed failed x\n" for u in self.failed))
        raise AssertionError(argv)


class Inv:
    def __init__(self, servers, key=True):
        self.servers, self.key = servers, key

    def list(self):
        return list(self.servers)

    def public_key(self):
        return "ssh-ed25519 AAAA" if self.key else None


def srv(i, **kw):
    return {"id": i, "name": f"s{i}", "host": f"10.0.0.{i}", "port": 22, "user": "lac", "role": "WEB", "host_keys": "k", "facts": None, **kw}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def monitor(tmp_path, servers, fakes, clock=None, local=None, **kw):
    inv = Inv(servers, kw.pop("key", True))
    m = F.FleetMonitor(inv, local or Fake(), None, tmp_path / "lac.db", executor_factory=lambda s, deadline: fakes[s["id"]],
                       clock=clock or Clock(), cpu_gap=0, **kw)
    return m


def rows(snap):
    return {r["id"]: r for r in snap["items"]}


# ------------------------------------------------------------------ rules
@pytest.mark.parametrize("v,level", [(0, None), (74.9, None), (75, "warn"), (89.9, "warn"), (90, "crit"), (100, "crit")])
def test_usage_level_boundaries(v, level):
    assert F.level(v) == level


def test_thresholds_match_the_gauge():
    js = (ROOT / "lac/static/hn/hn-gauge.js").read_text()
    m = re.search(r"THRESHOLDS = \{ warn: (\d+), crit: (\d+) \}", js)
    assert (F.WARN, F.CRIT) == (int(m.group(1)), int(m.group(2)))


def data(**kw):
    base = {"cpu": {"pct": 10, "window_s": 30, "judged": True}, "mem": {"pct": 40}, "disks": [{"mount": "/", "pct": 50}], "failed": []}
    return {**base, **kw}


def test_evaluate_worst_wins_and_missing_is_never_ok():
    assert F.evaluate(data())[0] == "ok"
    assert F.evaluate(data(mem={"pct": 80}))[0] == "warn"
    st, why = F.evaluate(data(disks=[{"mount": "/", "pct": 20}, {"mount": "/var", "pct": 93}], mem={"pct": 80}))
    assert st == "crit" and {"k": "disk", "level": "crit", "v": "/var 93%"} in why     # per filesystem, not an average
    for missing in ("mem", "disks", "failed"):
        assert F.evaluate(data(**{missing: None}))[0] == "unknown", missing
    assert F.evaluate(data(mem=None, disks=[{"mount": "/", "pct": 95}]))[0] == "crit"   # a known problem still shows


def test_momentary_cpu_is_not_judged():
    assert F.evaluate(data(cpu={"pct": 99, "window_s": 1, "judged": False}))[0] == "ok"
    assert F.evaluate(data(cpu={"pct": 99, "window_s": 30, "judged": True}))[0] == "crit"


def test_failed_important_service_is_critical_other_is_warning():
    assert F.evaluate(data(failed=["ssh.service"]))[0] == "crit"
    assert F.evaluate(data(failed=["mariadb.service"]))[0] == "crit"
    assert F.evaluate(data(failed=["lac-test-x.service"]))[0] == "warn"


# ------------------------------------------------------------------ collection
def test_local_only(tmp_path):
    m = monitor(tmp_path, [], {})
    snap = m.snapshot(wait=5)
    assert [r["id"] for r in snap["items"]] == ["local"] and snap["summary"]["total"] == 1
    r = snap["items"][0]
    assert r["local"] and r["state"] == "ok" and r["current"]["mem"]["pct"] == 40 and r["current"]["disk"]["mount"] == "/"
    assert r["current"]["cpu"]["judged"] is False        # first reading is momentary


def test_mixed_fleet_states_and_summary(tmp_path):
    fakes = {1: Fake(), 2: Fake(error="unreachable"), 3: Fake(mem=95), 4: Fake(df_ok=False), 5: Fake()}
    m = monitor(tmp_path, [srv(1), srv(2), srv(3), srv(4), srv(5, host_keys="")], fakes)
    snap = m.snapshot(wait=5)
    r = rows(snap)
    assert r[1]["state"] == "ok" and r[1]["connection"] == "ok" and r[1]["collection"] == "ok"
    assert r[2]["state"] == "unreachable" and r[2]["connection"] == "unreachable" and r[2]["current"] is None
    assert r[3]["state"] == "crit"
    assert r[4]["state"] == "unknown" and r[4]["collection"] == "partial" and r[4]["current"]["disk"] is None
    assert r[5]["state"] == "unknown" and r[5]["connection"] == "untrusted" and fakes[5].calls == 0   # never contacted
    assert snap["summary"] == {"total": 6, "ok": 2, "warn": 0, "crit": 1, "unreachable": 1, "unknown": 2}


def test_failed_systemctl_is_not_zero_failures(tmp_path):
    m = monitor(tmp_path, [srv(1)], {1: Fake(systemctl_ok=False)})
    r = rows(m.snapshot(wait=5))[1]
    assert r["current"]["failed"] is None and r["state"] == "unknown"


def test_no_ssh_key_means_no_attempt(tmp_path):
    fakes = {1: Fake()}
    r = rows(monitor(tmp_path, [srv(1)], fakes, key=False).snapshot(wait=5))[1]
    assert r["connection"] == "nokey" and r["state"] == "unknown" and fakes[1].calls == 0


def test_slow_server_does_not_block_the_others(tmp_path):
    gate = threading.Event()
    m = monitor(tmp_path, [srv(1), srv(2)], {1: Fake(gate=gate), 2: Fake()})
    t0 = time.monotonic()
    m.snapshot()
    time.sleep(0.3)
    snap = m.snapshot()
    assert time.monotonic() - t0 < 2
    r = rows(snap)
    assert r[1]["collecting"] and r[1]["state"] == "unknown" and r[1]["current"] is None
    assert r[2]["state"] == "ok" and snap["collecting"] >= 1
    gate.set()
    assert rows(m.snapshot(wait=5))[1]["state"] == "ok"


def test_failure_keeps_last_good_value_separate(tmp_path):
    clock, fakes = Clock(), {1: Fake(mem=42)}
    m = monitor(tmp_path, [srv(1)], fakes, clock)
    good = rows(m.snapshot(wait=5))[1]
    fakes[1].error = "unreachable"
    clock.t += 30
    r = rows(m.snapshot(wait=5))[1]
    assert r["state"] == "unreachable" and r["current"] is None
    assert r["last_ok"]["data"]["mem"]["pct"] == 42 and r["last_ok"]["at"] == good["collected_at"]
    again = rows(monitor(tmp_path, [srv(1)], fakes, clock).snapshot(wait=5))[1]     # persisted across a restart
    assert again["current"] is None and again["last_ok"]["data"]["mem"]["pct"] == 42


def test_old_data_is_not_shown_as_current(tmp_path):
    clock, gate, fake = Clock(), threading.Event(), Fake()
    m = monitor(tmp_path, [srv(1)], {1: fake}, clock)
    m.snapshot(wait=5)
    fake.gate = gate                    # the next collection hangs
    clock.t += 600
    r = rows(m.snapshot())[1]
    assert r["current"] is None and r["state"] == "unknown" and r["last_ok"] and r["collecting"]
    gate.set()


def test_cache_is_dropped_when_the_address_changes_or_the_server_is_removed(tmp_path):
    servers, fakes, clock = [srv(1)], {1: Fake(mem=42)}, Clock()
    m = monitor(tmp_path, servers, fakes, clock)
    m.inventory.servers = servers
    m.snapshot(wait=5)
    servers[0] = srv(1, host="10.9.9.9")
    fakes[1] = Fake(error="unreachable")
    r = rows(m.snapshot(wait=5))[1]
    assert r["last_ok"] is None and r["current"] is None      # nothing from the old machine
    servers.clear()
    assert [x["id"] for x in m.snapshot(wait=5)["items"]] == ["local"]
    assert m.stored_ids() <= {0}


def test_reconnect_is_throttled(tmp_path):
    clock, fakes = Clock(), {1: Fake(error="unreachable")}
    m = monitor(tmp_path, [srv(1)], fakes, clock)
    m.snapshot(wait=5)
    n = fakes[1].calls
    clock.t += 30
    m.snapshot(wait=5)
    assert fakes[1].calls == n                      # unreachable: automatic retry only after 60 s
    m.snapshot(force=True, wait=5)
    assert fakes[1].calls > n                       # explicit refresh does retry ...
    n = fakes[1].calls
    clock.t += 1
    m.snapshot(force=True, wait=5)
    assert fakes[1].calls == n                      # ... but not more than once per 5 s


def test_cpu_is_the_average_since_the_previous_collection(tmp_path):
    clock, fake = Clock(), Fake(busy=50)
    m = monitor(tmp_path, [srv(1)], {1: fake}, clock)
    m.snapshot(wait=5)
    clock.t += 30
    cpu = rows(m.snapshot(wait=5))[1]["current"]["cpu"]
    assert cpu["judged"] and cpu["window_s"] == 30 and cpu["pct"] == 50.0


# ------------------------------------------------------------------ HTTP API
@pytest.fixture
def client(tmp_data):
    from fastapi.testclient import TestClient

    from lac.config import load_settings
    from lac.web.app import create_app
    s = load_settings()
    s.helper_path = "/nonexistent/lac-helper"
    c = TestClient(create_app(s), base_url="http://127.0.0.1:8000")
    r = c.post("/api/setup", json={"username": "admin", "password": "Test-Password-1"})
    c.headers["X-CSRF-Token"] = r.json()["csrf"]
    return c


def test_fleet_api_needs_login_and_csrf(client):
    from fastapi.testclient import TestClient
    anon = TestClient(client.app, base_url="http://127.0.0.1:8000")
    assert anon.get("/api/fleet").status_code == 401
    assert client.post("/api/fleet/refresh", headers={"X-CSRF-Token": "wrong"}).status_code == 403
    d = client.post("/api/fleet/refresh").json()
    assert d["items"][0]["id"] == "local" and d["summary"]["total"] == 1 and d["thresholds"]["crit"] == 90


def test_fleet_is_independent_of_the_selected_target(client):
    assert client.get("/api/fleet", headers={"X-LAC-Target": "999"}).status_code == 200


def test_actions_stay_on_the_requested_server_and_never_fall_back(client):
    a = client.post("/api/servers", json={"name": "lac-test-a", "host": "192.0.2.11", "user": "lac"}).json()
    b = client.post("/api/servers", json={"name": "lac-test-b", "host": "192.0.2.12", "user": "lac"}).json()
    client.post("/api/servers/key")
    body = {"args": {"unit": "cron.service"}}
    for s, other in ((a, b), (b, a)):
        d = client.post("/api/actions/service.restart/preview", json=body, headers={"X-LAC-Target": str(s["id"])}).json()
        text = str(d)
        assert other["host"] not in text and (d.get("target") == s["name"] or s["name"] in d.get("error", ""))
    client.post(f"/api/servers/{a['id']}/delete")
    r = client.post("/api/actions/service.restart/run", json={**body, "confirm": True}, headers={"X-LAC-Target": str(a["id"])})
    assert r.status_code == 404                      # deleted target: refused, not run on this machine


# ------------------------------------------------------------------ real SSH (throwaway sshd on 127.0.0.1: same machine, real path)
def test_fleet_over_real_ssh(client, sshd):
    import getpass
    import socket

    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        closed = sk.getsockname()[1]
    c = client
    up = c.post("/api/servers", json={"name": "lac-test-up", "host": "127.0.0.1", "port": sshd["port"], "user": getpass.getuser()}).json()
    down = c.post("/api/servers", json={"name": "lac-test-down", "host": "127.0.0.1", "port": closed, "user": getpass.getuser()}).json()
    key = c.post("/api/servers/key").json()["public_key"]
    sshd["authorized_keys"].write_text(key + "\n")
    keys = c.post(f"/api/servers/{up['id']}/hostkey/scan").json()["keys"]
    c.post(f"/api/servers/{up['id']}/hostkey/trust", json={"fingerprints": [k["fingerprint"] for k in keys]})
    c.app.state.lac.inventory.set_host_keys(down["id"], [f"[127.0.0.1]:{closed} " + " ".join(keys[0]["line"].split()[1:])])

    deadline = time.monotonic() + 30
    while True:
        r = {x["name"]: x for x in c.get("/api/fleet").json()["items"] if not x["local"]}
        if all(not x["collecting"] for x in r.values()) or time.monotonic() > deadline:
            break
        time.sleep(0.5)
    ok, bad = r["lac-test-up"], r["lac-test-down"]
    assert ok["connection"] == "ok" and ok["collection"] == "ok", ok
    total = int(re.search(r"MemTotal:\s+(\d+)", Path("/proc/meminfo").read_text()).group(1)) * 1024
    assert ok["current"]["mem"]["total"] == total and ok["current"]["os"]
    assert bad["state"] == "unreachable" and bad["connection"] == "unreachable" and bad["current"] is None, bad
