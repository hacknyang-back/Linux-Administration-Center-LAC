"""LAC reads what a managed server answers with patterns and parsers. Their time and memory must follow the size of the answer: one that
needs its square stops the whole program (and every other user) for minutes on an answer of a few hundred kilobytes. Every text
here is far below the size limit of an answer (test_output_limits.py)."""
import datetime as dt
import json
import re
import signal
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from lac.core import confblocks as CB
from lac.core import cronexpr, managed, models
from lac.core.actions import apache as AP
from lac.core.actions import archive as AR
from lac.core.actions import dhcp as DH
from lac.core.actions import dns as DN
from lac.core.actions import logins as LI
from lac.core.actions import logs as LG
from lac.core.actions import nfs as NF
from lac.core.actions import scheduler as SC
from lac.core.actions import sysconf as SY
from lac.core.actions import timers as TM
from lac.core.actions import timesync as TS
from lac.core.actions import web as WB
from lac.core.executor import LocalExecutor
from lac.core.models import ExecResult
from lac.core.queries import accounts as QA
from lac.core.queries import ops as QO
from lac.core.queries import system as QS
from lac.core.queries import topology as QT
from lac.core.remote import RemoteError, SSHExecutor
from lac.web import infra_api as IA
from lac.web import relations as RL

def slowness() -> float:
    """How many times slower this processor is than the one the limit below was chosen on. An emulated one is 10 to 20 times."""
    t = time.process_time()
    for _ in range(3):
        sum(len(re.split(r"\s+", "a b c")) for _ in range(20_000))
    return min(30.0, max(1.0, (time.process_time() - t) / 0.03))


SECONDS = 10 * slowness()          # of processor time; everything here takes about one or less


@pytest.fixture(autouse=True)
def processor_time():
    def stop(*_):
        raise TimeoutError(f"more than {SECONDS:.0f} s of processor time")
    old = signal.signal(signal.SIGPROF, stop)
    signal.setitimer(signal.ITIMER_PROF, SECONDS)
    yield
    signal.setitimer(signal.ITIMER_PROF, 0)
    signal.signal(signal.SIGPROF, old)


class Remote:
    """A managed server that gives the same answer to every question."""
    remote, target = True, "server 1"

    def __init__(self, stdout="", files=None):
        self.stdout, self.files, self.calls = stdout, files or {}, []

    def run(self, argv, **k):
        self.calls.append(argv)
        return ExecResult(kind="exec", display="", argv=argv, stdout=self.stdout)

    def read_text(self, path, *a):
        return self.files.get(path, self.stdout)

    def which(self, name):
        return f"/usr/bin/{name}"

    def exists(self, path):
        return True


N = 400_000
F = "# configuration file /etc/nginx/nginx.conf:\n"
VHOST = "<VirtualHost *:80>\n"
LOGIN = "ann pts/0 10.0.0.5 2026-12-23T08:00:00+09:00 "
FLOODS = {
    "logins: a line that nearly ends": (LI.parse, LOGIN + "- " + "a (" * 20_000 + "\n"),
    "logins: spaces": (LI.parse, LOGIN + "- a" + " " * 60_000 + "b\n" + LOGIN + "-" + " " * 60_000 + "(b\n"),
    "database: a greeting of digits": (lambda text: QT.app_probe(Remote(text), "DB", "10.0.0.1", 3306), "1" * N),
    "nginx: blocks that do not end": (WB.parse_servers, F + "server {\n" * (N // 9)),
    "nginx: blocks in blocks": (WB.parse_servers, F + "server {\n" * 40_000 + "}\n" * 40_000),
    "nginx: one long line": (WB.parse_servers, F + "server {" + " listen a " * (N // 10)),
    "nginx: many files": (WB.split_files, "# configuration file /a:\n" * (N // 25)),
    "nginx proxies: blocks that do not end": (RL.nginx_proxies, F + "server {\n" * (N // 9)),
    "nginx proxies: locations in locations": (RL.nginx_proxies, F + "server { listen 80;" + "location / {\n" * 30_000 + "}\n" * 30_000 + "}"),
    "nginx proxies: groups that do not end": (RL.nginx_proxies, F + "upstream a { " * (N // 13)),
    "nginx proxies: quotes": (RL.nginx_proxies, F + "server { listen 80; a " + '\\"' * (N // 2)),
    "nginx proxies: empty lines": (RL.nginx_proxies, F + "server { proxy_pass" + "\n" * N + "}"),
    "apache proxies: sections that do not end": (lambda t: RL.apache_proxies(t, t), "<Location /a>\n" * (N // 14)),
    "apache proxies: groups that do not end": (lambda t: RL.apache_proxies(t, t), "<Proxy balancer://a>\n" * (N // 21)),
    "apache proxies: empty lines": (lambda t: RL.apache_proxies(t, t), "\n" * N),
    "apache site: empty lines": (AP.site_info, "\n" * N),
    "dhcp leases: leases that do not end": (DH.parse_leases, "lease 1 {" * (N // 9)),
    "dhcp leases: one long lease": (DH.parse_leases, "lease 1 {" + " starts" * (N // 7) + "}"),
    "dhcp interfaces: empty lines": (DH.parse_interfaces, "\n" * N),
    "blocks: a string that does not end": (CB.parse, '\\"' * (N // 2)),
    "blocks: quotes": (CB.parse, 'a "' + '\\"' * (N // 2)),
    "LAC blocks that do not end": (managed.blocks, "# BEGIN LAC a\n" * (N // 14)),
    "LAC blocks with other names": (managed.blocks, "".join(f"# BEGIN LAC {i}\n" for i in range(N // 18))),
    "exports: brackets that do not close": (NF.parse_exportfs, "/a a(" + "b(" * (N // 2)),
    "exports: one long word": (NF.parse_exportfs, "a" * N),
    "time: one long word": (TS.parse_kv, "a " * (N // 2)),
    "timers: one long value": (lambda t: TM.timers(Remote(t)), "Id=a.timer\nTimersCalendar=" + "OnCalendar=" * (N // 11)),
    "firewall: tables that do not end": (lambda t: QO.firewall(Remote(), SimpleNamespace(status="success", steps=[
        ExecResult("exec", ""), ExecResult("exec", ""), ExecResult("exec", "", stdout=t)])), "".join(f"table ip a{i} {{\n" for i in range(N // 18))),
}


@pytest.mark.parametrize("name", FLOODS)
def test_time_follows_the_size(name):
    parse, text = FLOODS[name]
    try:
        parse(text)
    except (ValueError, RemoteError):          # refused is an answer too
        pass


def accounts(n, gid):
    return Remote("".join(f"a{i}:x:{i}:{gid(i)}:c:/h:/bin/sh{i}\n" for i in range(n)))


@pytest.mark.parametrize("gid", [lambda i: i, lambda i: 5])
def test_many_accounts_and_groups(gid):
    """The same answer is read as accounts and as groups; in the second case every group has every account."""
    for ask in (QA.list_groups, QA.list_users, QA.shells):
        try:
            out = ask(accounts(60_000, gid))
        except ValueError:
            continue
        assert len(json.dumps(out)) < 60_000 * 1000


def test_memberships_that_no_machine_has(monkeypatch):
    """2,000 accounts of the same name in 2,000 groups are 4 million entries, from an answer of 100 KB."""
    text = {"passwd": "\n".join(f"u:x:{i}:5::/home/u:/bin/sh" for i in range(2000)), "group": "\n".join(f"g{i}:x:5:u" for i in range(2000))}
    ex = Remote()
    ex.run = lambda argv, **k: ExecResult(kind="exec", display="", argv=argv, stdout=text.get(argv[1] if len(argv) > 1 else "", ""))
    ex.read_text = lambda p, *a: ""
    for ask in (QA.list_users, QA.list_groups):
        with pytest.raises(models.TooMuch):
            ask(ex)


def test_groups_and_shells_are_found_as_before():
    ex = Remote(files={"/etc/shells": "# shells\n/bin/sh\n/bin/bash\n/bin/sh\n"})
    ex.run = lambda argv, **k: ExecResult("exec", "", argv=argv, stdout={
        "passwd": "root:x:0:0:root:/root:/bin/bash\nann:x:1000:1000:Ann:/home/ann:/bin/bash\nbob:x:1001:1000::/home/bob:/bin/sh\n",
        "group": "root:x:0:\nann:x:1000:\nteam:x:1002:bob,ann\n"}[argv[1]])
    g = {x["name"]: (x["primary_members"], x["all_members"], x["system"]) for x in QA.list_groups(ex)["groups"]}
    assert g == {"root": (["root"], ["root"], True), "ann": (["ann", "bob"], ["ann", "bob"], False), "team": ([], ["ann", "bob"], False)}
    assert QA.shells(ex) == ["/bin/sh", "/bin/bash", "/usr/sbin/nologin", "/bin/false"]


def test_many_subnets_hosts_and_leases():
    leases = [{"ip": f"10.{i >> 16}.{i >> 8 & 255}.{i & 255}", "status": "valid"} for i in range(60_000)]
    addresses = IA._pool_addresses(leases, leases)
    for i in range(20_000):
        stats, why = IA._pool_stats({"ranges": [("10.0.0.0", "10.0.0.9"), ("10.0.0.5", "10.0.0.19")]}, addresses, [])
    assert why is None and stats == {"size": 25, "reserved_in_range": 20, "valid_leases": 20, "abandoned": 0, "free": 5}


def test_pool_statistics():
    hosts = [{"ip": "10.0.0.10"}, {"ip": "10.0.0.200"}, {"ip": "name.example"}]
    leases = [{"ip": "10.0.0.10", "status": "valid"}, {"ip": "10.0.0.11", "status": "valid"}, {"ip": "10.0.0.11", "status": "valid"},
              {"ip": "10.0.0.12", "status": "abandoned"}, {"ip": "10.0.0.13", "status": "expired"}, {"ip": "10.0.0.50", "status": "valid"}]
    known, sn = IA._pool_addresses(hosts, leases), {"ranges": [("10.0.0.40", "10.0.0.49"), ("10.0.0.10", "10.0.0.19")]}
    assert IA._pool_stats(sn, known, []) == ({"size": 20, "reserved_in_range": 1, "valid_leases": 2, "abandoned": 1, "free": 17}, None)
    assert IA._pool_stats(sn, known, ["x"]) == (None, "unparsed") and IA._pool_stats(sn, None, []) == (None, "leases")
    assert IA._pool_stats({"ranges": []}, known, []) == (None, "no_range")
    assert IA._pool_stats({"ranges": [("10.0.0.1", "x")]}, known, []) == (None, "unparsed")


def test_history_of_a_server_with_very_many_processors():
    """150 points are kept, each with one number per processor."""
    cpu = "".join(f"cpu{i} 1 2 3 4 5 6 7 8 9 10\n" for i in range(60_000))
    s = QS.Sampler(Remote(files={"/proc/stat": "cpu  1 2 3 4 5 6 7 8 9 10\n" + cpu, "/proc/net/dev": "a\nb\n",
                                 "/proc/meminfo": "".join(f"{k}: 9 kB\n" for k in ("MemTotal", "MemFree", "MemAvailable", "Buffers", "Cached",
                                                                                   "SwapTotal", "SwapFree", "SReclaimable", "Shmem"))}))
    s.sample()
    assert 64 <= len(s.sample()["cores"]) <= 8192


def test_kernel_parameters_of_very_many_lines():
    ex = Remote(files={"/etc/sysctl.conf": "".join(f"a.b{i} = 1\n" for i in range(60_000))})
    ex.list_dir = lambda path: []
    with pytest.raises(RemoteError):
        SY.state(ex)
    assert len(ex.calls) < 5


def test_login_records():
    text = ("ann      pts/0        10.0.0.5         2026-12-23T08:00:00+09:00 - 2026-12-23T09:30:00+09:00  (01:30)\n"
            "ann      pts/1        10.0.0.5         2026-12-23T08:00:00+09:00   still logged in\n"
            "bob      tty1         0.0.0.0          2026-12-22T08:00:00+09:00 - crash                     (1+00:10)\n"
            "bob      tty1         0.0.0.0          2026-12-22T08:00:00+09:00   gone - no logout\n"
            "reboot   system boot  0.0.0.0          2026-12-22T07:59:00+09:00 - 2026-12-23T09:30:00+09:00 (1+01:31)\n"
            "eve      ssh:notty    10.0.0.9         2026-12-22T07:00:00+09:00 - 2026-12-22T07:00:00+09:00  (00:00)\n"
            "\nwtmp begins 2026-12-01T00:00:00+09:00\n")
    got = [(r["user"], r["end"], r["duration"], r["state"]) for r in LI.parse(text)["rows"]]
    assert got == [("ann", "2026-12-23T09:30:00+09:00", "01:30", ""), ("ann", None, None, "active"), ("bob", None, "1+00:10", "crash"),
                   ("bob", None, None, "gone - no logout"), ("reboot", "2026-12-23T09:30:00+09:00", "1+01:31", ""),
                   ("eve", "2026-12-22T07:00:00+09:00", "00:00", "")]


def test_more_targets_than_anybody_wrote():
    """Every proxy carries the addresses and names of its server: a million pairs from a file of a few kilobytes."""
    listen, places = "".join(f"listen {i};" for i in range(1, 1500)), "".join(f"location /{i} {{ proxy_pass http://a; }}\n" for i in range(1500))
    with pytest.raises(ValueError):
        RL.nginx_proxies(f"{F}server {{ {listen}\n{places}}}\n")


def test_zones_of_many_views():
    """Every zone inherits the settings of its view: found once, not once per zone."""
    zones = "".join(f'zone "z{i}" {{ type primary; file "/a"; }};\n' for i in range(6000))
    conf = 'options { directory "/v"; };\nview "v" {\n allow-update { key k; };\n' + zones + "};\n"
    out = DN.parse_zones(conf)
    assert len(out) == 6000 and out[0] == {**out[5999], "zone": "z0"}


def test_schedule_that_never_comes():
    """30 February: `crontab` accepts it. A crontab may hold thousands of them."""
    assert QO.parse_crontab("0 0 30 2 * /bin/true\n" * 1000, "en")[999]["next"] == []


@pytest.mark.parametrize("expr, start, want", [
    ("30 6 * * 1", "2026-12-23 08:00", ["2026-12-28 06:30 (Mon)", "2027-01-04 06:30 (Mon)"]),
    ("*/20 8 23 12 *", "2026-12-23 08:20", ["2026-12-23 08:40 (Wed)", "2027-12-23 08:00 (Thu)"]),          # strictly later
    ("0 0 13 * 5", "2026-12-23 08:00", ["2026-12-25 00:00 (Fri)", "2027-01-01 00:00 (Fri)"]),          # day of month OR day of week
    ("0 0 31 * *", "2026-12-23 08:00", ["2026-12-31 00:00 (Thu)", "2027-01-31 00:00 (Sun)"]),
    ("0 0 29 2 *", "2026-12-23 08:00", []),          # not within a year
    ("59 23 31 12 0,7", "2026-12-27 23:59", ["2026-12-31 23:59 (Thu)", "2027-12-05 23:59 (Sun)"]),
])
def test_next_runs_are_the_same_as_before(expr, start, want):
    assert cronexpr.next_runs(expr, 2, dt.datetime.fromisoformat(start)) == want


# ------------------------------------------------------------------ what is found stays right
def test_leases_as_dhcpd_writes_them():
    text = """# The format of this file is documented in the dhcpd.leases(5) manual page.
authoring-byte-order little-endian;

lease 10.0.0.7 {
  starts 4 2026/12/23 08:00:00;
  ends 4 2026/12/23 20:00:00;
  cltt 4 2026/12/23 08:00:00;
  binding state active;
  next binding state free;
  rewind binding state free;
  hardware ethernet 00:0C:29:aa:bb:cc;
  uid "\\001\\000}\\";;)";
  set vendor-class-identifier = "MSFT; 5.0 {";
  client-hostname "pc-1";
}
server-duid "\\000\\001";

lease 10.0.0.8 {
  starts epoch 1800000000; # Fri Jan 15 08:00:00 2027
  ends never;
  binding state free;
}
lease 10.0.0.7 {
  starts 4 2026/12/23 09:00:00;
  binding state act"""
    a, b = DH.parse_leases(text)
    assert (a["ip"], a["state"], a["mac"], a["hostname"], a["ends"]) == ("10.0.0.7", "active", "00:0c:29:aa:bb:cc", "pc-1", "2026/12/23 20:00:00")
    assert a["starts"] == "2026/12/23 08:00:00"          # the last entry is not complete: the file was cut, or is being written
    assert (b["ip"], b["state"], b["starts_ts"], b["ends"], b["mac"], b["hostname"]) == ("10.0.0.8", "free", 1800000000, "never", "", None)


def test_blocks_with_quotes_comments_and_neighbours():
    dump = F + """events { }
http {
  log_format main '$x "$y" {;';      # not a block { server {
  upstream pool { least_conn; server 10.0.0.1:80 weight=2; server app2; }
  server {
    listen 80; server_name a.example "b.example";
    location ~ "^/u/[0-9]{3}" { proxy_pass http://pool/x; }
    location /out { return 301 'x}y'; location /out/in { proxy_pass http://10.0.0.9:8080; } }
    # proxy_pass http://no;
  }
  server { listen 81; proxy_pass_header X; }
}
"""
    got = [(p["listen"], p["names"], p["location"], p["url"], p["upstream"], p["targets"]) for p in RL.nginx_proxies(dump)]
    names = got[0][1]
    assert [n.strip('"') for n in names] == ["a.example", "b.example"]
    assert got == [(["80"], names, '~ "^/u/[0-9]{3}"', "http://pool/x", "pool", [{"host": "10.0.0.1", "port": 80}, {"host": "app2", "port": 80}]),
                   (["80"], names, "/out/in", "http://10.0.0.9:8080", None, [{"host": "10.0.0.9", "port": 8080}])]
    assert not RL.nginx_missed(dump) and len(WB.parse_servers(dump)) == 2


def test_lac_blocks_with_empty_lines():
    text = "a\n# BEGIN LAC x y\n\nk = 1\n\n# END LAC x y\n\n# BEGIN LAC z\n# END LAC other\nv\n# END LAC z\nb\n# BEGIN LAC open\n"
    assert managed.blocks(text) == {"x y": "\nk = 1\n\n", "z": "# END LAC other\nv\n"}


# ------------------------------------------------------------------ one question per entry
@pytest.mark.parametrize("ask", [LG.logrotate_configs, SC.at_jobs])
def test_a_list_does_not_start_a_command_per_entry_without_end(ask):
    ex = Remote("1\tMon Jan  1 00:00:00 2027 a root\n" * 50_000)
    with pytest.raises(RemoteError) as e:
        ask(ex)
    assert e.value.kind == "too_much_output" and len(ex.calls) < 5


def test_very_many_lines_are_too_much(tmp_path, monkeypatch):
    """A line becomes an object of a few hundred bytes: eight million of them do not fit where their eight megabytes do."""
    monkeypatch.setattr(LocalExecutor, "run", lambda self, argv, **k: ExecResult("exec", "", argv=argv, stdout="\n" * 4_000_000))
    ex = SSHExecutor({"id": 1, "name": "a", "host": "127.0.0.1", "port": 22, "user": "a"}, SimpleNamespace(ssh_options=lambda: []), LocalExecutor("/nonexistent"))
    with pytest.raises(RemoteError) as e:
        ex.run(["cat", "/etc/hosts"])
    assert e.value.kind == "too_much_output"


def test_journal_gives_what_was_asked_for():
    line = json.dumps({"MESSAGE": "a", "__REALTIME_TIMESTAMP": "1800000000000000", "_PID": ["1", "2"]}) + "\n"
    assert len(QO.journal(Remote(line * 5000), lines=10)["entries"]) == 10
    big = QO.journal(Remote('{"MESSAGE": [' + "0," * 2_000_000 + "0]}\n" + line), lines=10)["entries"]
    assert big[-1]["message"] == "a" and len(json.dumps(big)) < 10_000


def test_crontab_no_cron_would_take():
    with pytest.raises(ValueError):
        QO.parse_crontab("* * * * * a\n" * 20_001, "en")


def test_listing_of_an_archive(tmp_path):
    """One line per member. What another server sends in its place is refused, not collected."""
    (tmp_path / "a b\n.txt").write_text("x")
    subprocess.run(["tar", "-cf", "x.tar", "a b\n.txt"], cwd=tmp_path, check=True)
    p = subprocess.run([sys.executable, "-I", "-c", AR.LIST_PY, str(tmp_path / "x.tar")], capture_output=True, text=True)
    assert [m["name"] for m in AR.members(Remote(p.stdout), "/x.tar")] == ["a b\n.txt"]
    with pytest.raises((ValueError, OSError, RemoteError)):
        AR.members(Remote('{"name": "' + "a" * 200_000 + '"}\n'), "/x.tar")
