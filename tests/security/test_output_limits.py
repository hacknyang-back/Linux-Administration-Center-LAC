"""What a program or a managed server prints is kept in LAC's memory. The amount is LAC's decision, not the other side's, and an
answer that was cut is never taken for a complete one. A command that changes something is not stopped for what it prints."""
import asyncio
import json
import os
import resource
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from lac.core import registry as R
from lac.core import remote as RM
from lac.core import runner as RUN
from lac.core.audit import AuditLog
from lac.core.actions import storage as STO
from lac.core.executor import LocalExecutor
from lac.core.inventory import Inventory
from lac.core.models import ExecResult
from lac.core.registry import Check, Step, T
from lac.web import fleet as F
from lac.web import terminal
from test_fleet import Fake, monitor, rows, srv
from test_remote import client  # noqa: F401 (fixture)

FLOOD = ["sh", "-c", "cat /dev/zero"]


@pytest.fixture(autouse=True)
def memory():
    """Without a limit in LAC these tests would fill the memory of the machine: let them fail at 3 GiB instead."""
    old = resource.getrlimit(resource.RLIMIT_DATA)
    resource.setrlimit(resource.RLIMIT_DATA, (3 << 30, old[1]))
    yield
    resource.setrlimit(resource.RLIMIT_DATA, old)


@pytest.fixture
def ex():
    return LocalExecutor("/nonexistent")


# ------------------------------------------------------------------ the executor
def test_default_limit_holds_without_asking_for_it():
    """In a process of its own with 1 GiB of data memory: a program that never stops printing must not use it up."""
    code = ("import resource,sys; sys.path.insert(0, sys.argv[1]); from lac.core.executor import LocalExecutor as L\n"
            "resource.setrlimit(resource.RLIMIT_DATA, (1<<30, 1<<30))\n"
            "r = L('/nonexistent').run(['cat', '/dev/zero'], timeout=30); print(r.returncode, r.truncated)")
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    p = subprocess.run([sys.executable, "-c", code, root], capture_output=True, text=True, timeout=60)
    assert p.stdout.split() == ["125", "True"], p.stderr[-300:]


def test_read_is_stopped_and_fails(ex, tmp_path):
    pid = tmp_path / "pid"
    t = time.monotonic()
    r = ex.run(["sh", "-c", f"cat /dev/zero & echo $! > {pid}; wait"], timeout=30, max_output=1 << 20)
    assert time.monotonic() - t < 10 and r.returncode == 125 and r.truncated and len(r.stdout) == 1 << 20
    assert "1 MiB" in r.stderr and "not used" in r.stderr
    time.sleep(0.2)          # what the program started is gone too
    child = pid.read_text().strip()
    assert not os.path.exists(f"/proc/{child}") or open(f"/proc/{child}/stat").read().split()[2] == "Z"


def test_stderr_counts_too(ex):
    r = ex.run(["sh", "-c", "cat /dev/zero >&2"], timeout=30, max_output=1 << 20)
    assert r.returncode == 125 and len(r.stderr) < 10_000


def test_exactly_the_limit_is_complete(ex):
    r = ex.run(["head", "-c", "1000", "/dev/zero"], max_output=1000)
    assert r.returncode == 0 and len(r.stdout) == 1000 and not r.truncated
    r = ex.run(["head", "-c", "1001", "/dev/zero"], max_output=1000)
    assert r.returncode == 125 and r.truncated


def test_change_runs_to_its_end(ex, tmp_path):
    """dpkg or mkfs must not be killed half way because it prints a lot."""
    done = tmp_path / "done"
    r = ex.run(["sh", "-c", f"head -c 5000000 /dev/zero; touch {done}; exit 3"], max_output=1000, keep_running=True)
    assert r.returncode == 3 and done.exists() and r.truncated and len(r.stdout) == 1000 and "not shown" in r.stderr


def test_timeout_and_stdin_work_as_before(ex):
    r = ex.run(["sh", "-c", "echo first; sleep 30"], timeout=0.5)
    assert r.returncode == 124 and r.stdout == "first\n" and "timeout after 0.5s" in r.stderr
    data = os.urandom(3_000_000).hex()
    assert ex.run(["cat"], stdin=data).stdout == data                  # both directions at once, larger than any pipe
    assert ex.run(["true"], stdin=data).returncode == 0                # a program that does not read its input
    assert ex.run(["cat"], stdin="").stdout == "" and ex.run(["cat"]).stdout == ""
    assert ex.run(["/nonexistent/x"]).returncode == 127


def test_program_that_closes_its_output_is_still_waited_for(ex):
    r = ex.run(["sh", "-c", "exec >&- 2>&-; sleep 0.5; exit 7"])
    assert r.returncode == 7 and r.duration_ms >= 400


# ------------------------------------------------------------------ actions
def test_steps_say_whether_they_change_something(ex, tmp_path):
    done = tmp_path / "done"
    flood = Step(["sh", "-c", f"head -c 5000000 /dev/zero; touch {done}"], limits={"max_output": 1000})
    results, ok = RUN.execute_steps([flood], ex)
    assert ok and done.exists() and results[0].truncated
    done.unlink()
    results, ok = RUN.execute_steps([flood], ex, readonly=True)
    assert not ok and results[0].returncode == 125 and not done.exists()


def test_check_never_passes_on_half_an_output(ex, monkeypatch):
    real = LocalExecutor.run
    monkeypatch.setattr(LocalExecutor, "run", lambda self, argv, **k: real(self, argv, **{**k, "max_output": 1000}))
    absent = Check(T("x", "x"), ["sh", "-c", "head -c 5000 /dev/zero; echo THERE"], lambda r: "THERE" not in r.stdout)
    assert [c.passed for c in RUN.run_checks([absent], ex, "en")] == [False]
    small = Check(T("x", "x"), ["echo", "ok"], lambda r: "THERE" not in r.stdout)
    assert [c.passed for c in RUN.run_checks([small], ex, "en")] == [True]


# ------------------------------------------------------------------ managed servers
class FloodingServer(RM.SSHExecutor):
    """ssh replaced by a program that sends `reply` (sh) whatever is asked; everything else is the real class."""
    reply = "cat /dev/zero"

    def __init__(self, tmp_path):
        super().__init__(srv(1), Inventory(tmp_path / "data"), LocalExecutor("/nonexistent"))

    def ssh_argv(self, *a, **k):
        return ["sh", "-c", self.reply, "--"]


def test_server_cannot_answer_without_limit(tmp_path):
    ex = FloodingServer(tmp_path)
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    for ask in (lambda: ex.run(["id", "-un"]), lambda: ex.read_text("/etc/hostname"), lambda: ex.stat("/etc"), lambda: ex.list_dir("/etc"),
                lambda: ex.exists("/etc")):
        with pytest.raises(RM.RemoteError) as e:
            ask()
        assert e.value.kind == "too_much_output"
    assert resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before < 300_000      # KiB
    assert RM.STATUS_TEXT["too_much_output"]["ko"] != RM.STATUS_TEXT["too_much_output"]["en"]


def test_a_file_never_has_more_than_was_asked_for(tmp_path):
    ex = FloodingServer(tmp_path)
    ex.reply = "head -c 200000 /dev/zero"
    with pytest.raises(RM.RemoteError):
        ex.read_text("/etc/hostname", 1000)
    assert len(ex.read_text("/etc/hostname", 200_000)) == 200_000


def test_ansible_runs_have_a_memory_and_an_output_limit(ex):
    """Ansible keeps the answer of a server in the memory of its own worker, which outlives a timeout of LAC."""
    ctx = SimpleNamespace(executor=SimpleNamespace(target="s1", address="lac@10.0.0.1", inv=SimpleNamespace(
        ansible_bin="ansible", inventory_file="/i", ansible_cfg="/c")))
    st = RM.ansible_step(ctx, "ansible.builtin.ping", {})
    assert 0 < st.limits["max_output"] <= 64 << 20 and 0 < st.limits["max_memory"] <= 2 << 30
    st.argv = [sys.executable, "-c", "import resource,time; time.sleep(0.3); print(*resource.getrlimit(resource.RLIMIT_DATA))"]
    results, ok = RUN.execute_steps([st], ex)
    assert ok and results[0].stdout.split() == [str(st.limits["max_memory"])] * 2


def test_facts_of_a_server_are_not_stored_whatever_their_size(tmp_path):
    inv = Inventory(tmp_path / "data")
    sid = inv.add({"name": "s1", "host": "10.0.0.1", "user": "lac"})["id"]
    inv.record_check(sid, "ok", "", "yes", "ok", {"info": {"os": "Ubuntu"}})
    inv.record_check(sid, "ok", "", "yes", "ok", {"info": {"os": "x" * 5_000_000}})
    s = inv.get(sid)
    assert s["facts"] == {"info": {"os": "Ubuntu"}} and s["status"] == "ok"


def test_fleet_summary_of_a_server_is_not_stored_whatever_its_size(tmp_path):
    m = monitor(tmp_path, [srv(1)], {1: Fake(failed=[f"unit-{i}.service" for i in range(100_000)])})
    r = rows(m.snapshot(wait=30))[1]
    assert r["state"] != "ok" and "too large" in r["error"]
    assert len(json.dumps(m.snapshot())) < 10_000 and 1 not in m.stored_ids()


def test_fleet_shows_a_flooding_server_as_a_failed_connection(tmp_path):
    m = monitor(tmp_path, [srv(1)], {1: Fake(error="too_much_output")})
    r = rows(m.snapshot(wait=5))[1]
    assert r["connection"] == "too_much_output" and r["state"] == "unreachable"
    assert F.BoundedSSH.max_output <= RM.SSHExecutor.max_output
    static = os.path.join(os.path.dirname(F.__file__), "..", "static", "js")
    assert "fl.c.too_much_output" in open(f"{static}/pages/fleet.js").read() and "srv.st.too_much_output" in open(f"{static}/app.js").read()


def test_folder_with_very_many_entries(tmp_path, monkeypatch):
    """A big real folder is listed; a server that never stops inventing names is not."""
    ex = FloodingServer(tmp_path)
    ex.reply = r"yes 'rw|1|1700000000.0|0|0|root|root|644|-rw-r--r--|1|1|f|f|/srv/file-with-a-name-like-in-a-real-data-folder|' | head -n 150000 | tr '\n' '\0'"
    assert len(ex.list_dir("/srv")) == 150_000
    monkeypatch.setattr(RM, "MAX_ENTRIES", 1000)
    with pytest.raises(RM.RemoteError, match="1,000") as e:
        ex.list_dir("/srv")
    assert e.value.kind == "too_much_output"


def test_state_that_is_read_as_json_is_short(tmp_path):
    """JSON needs many times the memory of its text."""
    ex = FloodingServer(tmp_path)
    ex.reply = """printf '{"blockdevices": []'; head -c 3000000 /dev/zero | tr '\\0' ' '; echo '}'"""
    with pytest.raises(RM.RemoteError):
        STO.lsblk(ex)
    assert len(ex.run(["cat", "/x"]).stdout) > 3_000_000


# ------------------------------------------------------------------ one page: all answers together
@pytest.mark.parametrize("budget, reply, answers", [
    ({"size": 5_000_000}, "head -c 1000000 /dev/zero", 5), ({"lines": 2500}, "yes | head -n 1000", 2), ({"commands": 7}, "echo a", 7),
    ({"seconds": 0.5}, "sleep 0.2", 3)])
def test_page_does_not_ask_without_end(tmp_path, budget, reply, answers):
    ex = FloodingServer(tmp_path)
    ex.reply, ex.budget = reply, RM.Budget(**budget)
    n = 0
    with pytest.raises(RM.RemoteError) as e:
        for n in range(50):
            ex.run(["cat", f"/etc/{n}"])
    assert e.value.kind == "too_much_output" and (n == answers or "seconds" in budget and n <= answers)


SERVER = """case "$1" in *"find -H"*) for i in $(seq 3000); do for e in conf exports lac.json; do
  printf 'r-|1|1700000000.0|0|0|root|root|644|-rw-r--r--|1|1|f|f|/etc/x.d/%s.%s|\\0' $i $e; done; done;;
*"command -v"*) echo /usr/bin/x;; *) cat {file};; esac"""


@pytest.mark.parametrize("page", ["/api/sysconf/sysctl", "/api/infra/ssh", "/api/infra/nfs", "/api/logs/files", "/api/backups"])
def test_every_page_has_a_budget(client, tmp_path, monkeypatch, page):  # noqa: F811
    """3,000 files with 1.9 MB each: far below the limit of one answer, 6 GB in all. The memory limit of these tests is 3 GiB."""
    big = tmp_path / "big"
    big.write_text("# a line of a configuration file\nkey = value\n" * 42_000)
    sid = client.app.state.lac.inventory.add({"name": "s1", "host": "10.0.0.1", "user": "lac"})["id"]
    asked = []

    def ssh_argv(self, tty=False):
        asked.append(self)
        assert len(asked) < 45, "LAC goes on asking"
        return ["sh", "-c", SERVER.replace("{file}", str(big)), "--"]
    monkeypatch.setattr(RM.SSHExecutor, "ssh_argv", ssh_argv)
    r = client.get(page, headers={"X-LAC-Target": str(sid)})
    assert r.status_code == 200 or r.json()["detail"] == "remote:too_much_output", r.text[:300]


def data_memory():
    return next(int(ln.split()[1]) << 10 for ln in open("/proc/self/status") if ln.startswith("VmData"))


@pytest.fixture
def server(client, monkeypatch):  # noqa: F811
    """A managed server that answers with what `reply(command line)` returns: get(page) -> (response, the commands LAC sent)."""
    sid = client.app.state.lac.inventory.add({"name": "s1", "host": "10.0.0.1", "user": "lac"})["id"]
    asked, real = [], LocalExecutor.run

    def run(self, argv, **k):
        if argv[0] != "ssh":
            return real(self, argv, **k)
        asked.append(argv[-1])
        out = s.reply(argv[-1])
        cut = len(out) > k["max_output"]
        return ExecResult("exec", "", argv=argv, stdout=out[:k["max_output"]], truncated=cut, returncode=125 if cut else 0)
    monkeypatch.setattr(LocalExecutor, "run", run)

    def get(page):
        asked.clear()
        return client.get(page, headers={"X-LAC-Target": str(sid)}), asked
    s = SimpleNamespace(get=get, reply=lambda line: "")
    return s


def listing_of(folder, names, access="r-"):
    return "".join(f"{access}|1|{1700000000 + i}.0|0|0|root|root|644|-rw-r--r--|1|1|f|f|{folder}/{n}|\0" for i, n in enumerate(names))


@pytest.mark.parametrize("zones, records", [(8, 40_000), (1000, 310), (1500, 100)])
def test_a_large_dns_server_is_shown(server, zones, records):
    """The limits are above what a real server has. Every zone is read twice: as BIND loads it and as the file is written."""
    zone = "".join(f"host{i}.z.lab. 3600 IN A 10.1.{i >> 8 & 255}.{i & 255}\n" for i in range(records))
    conf = 'options { directory "/v"; };\n' + "".join(f'zone "z{i}.lab" {{ type primary; file "/etc/bind/z{i}"; }};\n' for i in range(zones))
    server.reply = lambda line: "/usr/bin/x" if "command -v" in line else conf if "named-checkconf" in line else zone if "/etc/bind/z" in line else ""
    r, asked = server.get("/api/infra/dns")
    assert r.status_code == 200, r.text[:300]
    assert [len(z["records"]) for z in r.json()["zones"]] == [records] * zones


def test_more_records_than_a_page_can_show(server, monkeypatch):
    test_a_large_dns_server_is_shown(server, 3, 100)
    monkeypatch.setattr("lac.web.infra_api.MAX_RECORDS", 299)
    r, _ = server.get("/api/infra/dns")
    assert r.status_code == 502 and r.json() == {"detail": "remote:too_much_output", "message": "more than 299 DNS records"}


@pytest.mark.parametrize("line, status", [("# a comment that is as long as a line of a configuration usually is\n", 200), ("#\n", 502)])
def test_apache_hosts_with_a_file_each_do_not_fill_the_memory(server, line, status):
    """Every file is far below its own limit of 32 MB, all together are below the limit of the page."""
    text = "<VirtualHost *:80>\nProxyPass /p http://10.0.0.1/\n" + line * (3_000_000 // len(line)) + "</VirtualHost>\n"
    hosts = "".join(f"*:80                   n{i} (/etc/apache2/sites-enabled/f{i}.conf:1)\n" for i in range(18))
    server.reply = lambda s: "/usr/bin/x" if "command -v" in s else hosts if "apache2ctl -S" in s else text if "/sites-enabled/f" in s else \
        "1800000000" if "date" in s else ""
    old = resource.getrlimit(resource.RLIMIT_DATA)
    resource.setrlimit(resource.RLIMIT_DATA, (data_memory() + (300 << 20), old[1]))
    try:
        r, _ = server.get("/api/infra/apache")
    finally:
        resource.setrlimit(resource.RLIMIT_DATA, old)
    assert r.status_code == status, r.text[:300]
    if status == 200:
        assert [v["name"] for v in r.json()["vhosts"]] == [f"n{i}" for i in range(18)] and len(r.json()["proxies"]) == 18
    else:
        assert "too many lines" in r.json()["message"]          # the page can say why


def test_apache_hosts_keep_their_order(server):
    """apache2ctl -S lists by address, so the hosts of one file are not next to each other. Every file is read once."""
    block = lambda port, n: f"<VirtualHost *:{port}>\n  ServerName {n}\n  DocumentRoot /srv/{n}/{port}\n  ProxyPass /{port} http://10.0.0.1/{n}\n</VirtualHost>\n"
    hosts = "".join(f"*:{port}                   {n} (/etc/apache2/sites-enabled/{n}.conf:{at})\n" for port, at in ((80, 1), (443, 6)) for n in "cab")
    server.reply = lambda s: "/usr/bin/x" if "command -v" in s else hosts if "apache2ctl -S" in s else \
        next((block(80, n) + block(443, n) for n in "abc" if f"/sites-enabled/{n}.conf" in s), "")
    r, asked = server.get("/api/infra/apache")
    want = [(n, f"/srv/{n}/{port}") for port in (80, 443) for n in "cab"]
    assert [(v["name"], v["root"]) for v in r.json()["vhosts"]] == want
    assert [(p["names"][0], p["location"]) for p in r.json()["proxies"]] == [(n, f"/{port}") for port in (80, 443) for n in "cab"]
    assert sum(".conf" in x for x in asked) == 3


def test_folder_with_very_many_backups(server, monkeypatch):
    """The newest are read, the page says how many more there are, and nothing is asked twice."""
    names = [n for i in range(30) for n in (f"x-{i:02}.tar.gz", f"x-{i:02}.tar.gz.lac.json")][1:]        # the archive of the oldest is gone
    server.reply = lambda s: listing_of("/srv", names) if "find -H" in s else json.dumps({"created": s[s.index("x-"):][:4], "label": "x"}) if "head -c" in s else ""
    r, asked = server.get("/api/backups?dir=/srv")
    got = r.json()
    assert got["not_read"] == 0 and [b["archive_exists"] for b in got["backups"]] == [True] * 29 + [False] and len(asked) < 35
    monkeypatch.setattr("lac.web.app.MAX_ITEMS", 20)
    r, asked = server.get("/api/backups?dir=/srv")
    got = r.json()
    assert got["not_read"] == 10 and [b["created"] for b in got["backups"]] == [f"x-{i:02}" for i in range(29, 9, -1)]


def test_lists_that_are_looked_at_one_by_one(server):
    server.reply = lambda s: listing_of("/etc/exports.d", [f"{i}.exports" for i in range(2500)]) if "find -H" in s else "/srv *(ro)\n"
    r, asked = server.get("/api/infra/nfs")
    assert r.status_code == 502 and "2,501" in r.json()["message"] and len(asked) < 10


def test_access_to_the_log_files_comes_with_the_list(server):
    server.reply = lambda s: listing_of("/var/log", ["a", "b"]) + listing_of("/var/log", ["c"], "--") if "find -H" in s else ""
    r, asked = server.get("/api/logs/files")
    assert [f["readable"] for f in r.json()["items"]] == [True, True, False]
    assert len(asked) == 1


def test_action_is_not_stopped_by_the_budget_of_a_page(client, monkeypatch):  # noqa: F811
    """What an action began on a server is finished and checked, however much was read before."""
    sid = client.app.state.lac.inventory.add({"name": "s1", "host": "10.0.0.1", "user": "lac"})["id"]
    budgets = []
    line = "4096|1700000000|0|0|root|root|755|drwxr-xr-x|2|3|directory|/srv\n"
    monkeypatch.setattr(RM.SSHExecutor, "run", lambda self, argv, **k: budgets.append(self.budget) or ExecResult(
        "exec", "", argv=argv, stdout=line if argv[0] == "stat" else ""))
    client.get("/api/logs/files", headers={"X-LAC-Target": str(sid)})
    assert budgets and all(budgets) and len(set(map(id, budgets))) == 1
    budgets.clear()
    body = {"args": {"sources": ["/etc"], "dest_dir": "/srv", "label": "x"}}
    client.post("/api/actions/backup.create/preview", json=body, headers={"X-LAC-Target": str(sid)})
    assert budgets and all(budgets) and len(set(map(id, budgets))) == 1          # a preview only reads: it has a limit of its own
    budgets.clear()
    client.post("/api/actions/backup.create/run", json=body, headers={"X-LAC-Target": str(sid)})
    assert budgets and not any(budgets)


def test_measurements_go_on_after_a_page_has_ended(client, monkeypatch):  # noqa: F811
    """The sampler of a server lives longer than the page that started it."""
    sid = client.app.state.lac.inventory.add({"name": "s1", "host": "10.0.0.1", "user": "lac"})["id"]
    seen = []
    from lac.core.queries import system as QS
    monkeypatch.setattr(QS.Sampler, "__init__", lambda self, ex, *a, **k: seen.append(ex) or (_ for _ in ()).throw(RM.too_much("stop here")))
    assert client.get("/api/metrics", headers={"X-LAC-Target": str(sid)}).status_code == 502
    assert len(seen) == 1 and seen[0].remote and seen[0].budget is None


def test_path_of_a_server_is_a_path(tmp_path):
    ex = FloodingServer(tmp_path)
    for reply, answer in (("echo /srv/data", "/srv/data"), ("echo '/srv/data '", "/srv/data "), ("head -c 100000 /dev/zero | tr '\\0' /", "/asked"),
                          ("echo not-a-path", "/asked"), ("exit 1", "/asked")):
        ex.reply = reply
        assert ex.realpath("/asked") == answer


# ------------------------------------------------------------------ results
def run_one(tmp_path, **action):
    """One registered action through the runner; returns its result and what the audit log keeps of it."""
    R.load_all()
    a = R.Action(id="test.limits", area="services", title=T("x", "x"), params=[], **{"plan": lambda a, c: [Step(["true"])], **action})
    monkey = {**R.REGISTRY, a.id: a}
    audit = AuditLog(tmp_path / "audit.db")
    r = RUN.Runner(LocalExecutor("/nonexistent"), audit, "u", str(tmp_path))
    with pytest.MonkeyPatch.context() as m:
        m.setattr(R, "REGISTRY", monkey)
        res = r.run(a.id, {}, confirm=True)
    return res, audit.get(res.audit_id)


def test_messages_have_a_limit(tmp_path):
    """Names that a server invents are part of warnings and refusals, and those are stored in the audit log."""
    long = "x" * 3_000_000
    for extra in ({"guards": lambda a, c: [R.Guard("deny", T(long, long)) for _ in range(5)]}, {"precheck": lambda a, c: T(long, long)}):
        res, row = run_one(tmp_path, **extra)
        assert res.message.startswith("xxx") and len(res.message) < 5000 and len(json.dumps(row)) < 20_000
        assert len(json.dumps(res.to_dict())) < 50_000


def test_check_does_not_pass_because_lac_stopped_waiting(ex, monkeypatch):
    real = LocalExecutor.run
    monkeypatch.setattr(LocalExecutor, "run", lambda self, argv, **k: real(self, argv, **{**k, "timeout": 0.3}))
    absent = Check(T("x", "x"), ["sh", "-c", "sleep 1; echo THERE"], lambda r: "THERE" not in r.stdout)
    assert [c.passed for c in RUN.run_checks([absent], ex, "en")] == [False]


@pytest.mark.parametrize("reply", ["sleep 5", "head -c 3000000 /dev/zero"])
def test_helper_that_did_not_report_may_still_be_running(ex, monkeypatch, reply):
    """It runs as root and cannot be stopped from here: 'not installed' or 'failed' would invite a second run on top of it."""
    real = LocalExecutor.run
    monkeypatch.setattr(LocalExecutor, "run", lambda self, argv, **k: real(self, ["sh", "-c", reply], **{**k, "timeout": 0.5, "max_output": 1 << 20}))
    answer = ex.helper({"op": "run"})
    assert answer["error"] == "helper_no_report"
    monkeypatch.setattr(RUN.Runner, "helper_status", lambda self: {"usable": True, "current": True})
    monkeypatch.setattr(LocalExecutor, "helper_available", lambda self: True)
    monkeypatch.setattr(LocalExecutor, "helper", lambda self, *a, **k: answer)
    r = RUN.Runner(ex)
    res = RUN.ActionResult(action="x", status="failed")
    assert r._run_via_helper(res, SimpleNamespace(id="x"), {}, "en", True, None) is None
    assert res.status == "failed" and "still be running" in res.message


def test_ansible_that_did_not_report_may_have_changed_the_server():
    r = RUN.Runner(SimpleNamespace(remote=True, target="s1", user="lac", inv=SimpleNamespace(ansible_bin="ansible")), manager=LocalExecutor("/nonexistent"))
    def message(rc, stdout="", stderr=""):
        done = RUN.ExecResult(kind="exec", display="ansible", argv=["ansible"], returncode=rc, stdout=stdout, stderr=stderr)
        with pytest.MonkeyPatch.context() as m:
            m.setattr(RUN, "execute_steps", lambda *a, **k: ([done], False))
            res = RUN.ActionResult(action="x", status="failed")
            assert r._run_remote(res, [], "en")[0] is False
        return res.message
    for case in ((124, "", "timeout after 120s"), (-9,), (250, "", "ERROR! Unexpected Exception, this is probably a bug: MemoryError"),
                 (2, "An exception occurred during task execution. The error was: MemoryError\ns1 | FAILED | rc=-1 >>\nUnexpected failure during module execution:"),
                 (1, "", "[ERROR]: A worker was found in a dead state")):
        assert "still be running" in message(*case), case
    assert "still be running" not in message(2, 's1 | FAILED! => {"changed": false, "msg": "no such file"}')
    assert "still be running" not in message(1, "", "ERROR! the inventory is broken")


def test_memory_limit_below_a_lower_limit_of_the_system():
    """ulimit -d, or a limit of the service, that is lower than the one LAC sets: setting it must not fail."""
    code = ("import resource,sys; sys.path.insert(0, sys.argv[1]); from lac.core.executor import LocalExecutor as L\n"
            "resource.setrlimit(resource.RLIMIT_DATA, (400<<20, 500<<20))\n"
            "r = L('/nonexistent').run(['sh', '-c', 'sleep 0.3; ulimit -Sd; ulimit -Hd'], max_memory=1<<30); print(r.returncode, r.stdout, r.stderr)")
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    p = subprocess.run([sys.executable, "-c", code, root], capture_output=True, text=True, timeout=60)
    assert p.stdout.split() == ["0", str(400 << 10), str(500 << 10)], p.stderr[-300:]


# ------------------------------------------------------------------ web terminal
class SlowBrowser:
    """A WebSocket whose other end takes nothing until `go` is set."""
    cookies: dict = {}

    def __init__(self):
        self.go, self.got, self.closed = asyncio.Event(), 0, None

    async def send_text(self, s):
        pass

    async def send_bytes(self, b):
        await self.go.wait()
        self.got += len(b)

    async def receive_text(self):
        await asyncio.Event().wait()

    async def close(self, code=1000, reason=""):
        self.closed = reason


def test_terminal_does_not_store_what_the_browser_does_not_take(tmp_path):
    done, shell, began = tmp_path / "done", tmp_path / "shell", tmp_path / "began"
    size = 20_000_000
    shell.write_text(f"#!/bin/sh\nstty raw\ntouch {began}\nhead -c {size} /dev/zero\ntouch {done}\n")
    shell.chmod(0o755)
    state = SimpleNamespace(executor=LocalExecutor("/nonexistent"), audit=SimpleNamespace(record=lambda *a: None),
                            settings=SimpleNamespace(app_user="u", terminal_idle_minutes=5), auth=SimpleNamespace(get_session=lambda c, idle=0: True))

    async def go():
        ws = SlowBrowser()
        task = asyncio.create_task(terminal.terminal_session(ws, state, {"home": str(tmp_path), "shell": str(shell)}, "admin"))
        while not began.exists():
            await asyncio.sleep(0.05)
        await asyncio.sleep(2)
        early = done.exists()
        ws.go.set()
        await asyncio.wait_for(task, 30)
        return early, ws

    early, ws = asyncio.run(go())
    assert not early, "the whole output was taken from the shell although the browser took nothing"
    assert done.exists() and ws.got == size and ws.closed == "shell exited"      # and nothing is lost
