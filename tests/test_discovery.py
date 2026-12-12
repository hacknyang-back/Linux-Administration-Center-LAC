"""Live topology discovery (v1.1): states come from the server's own package/unit/socket tables, never guessed."""
import types

import pytest

from lac.core.queries import discovery as QD


class FakeEx:
    """Answers the exact read-only commands discovery runs, from a scenario."""

    def __init__(self, pkgs=None, units=None, socks=None, files=(), cgroups=None, fail=(), est=""):
        self.est = est                    # `ss -tnH state established` text; None = that read fails
        self.fail = set(fail)             # commands that fail as a whole (no systemd, dpkg lock, ss missing)
        self.pkgs = pkgs or {}            # name -> (abbrev, version)
        self.units = units or {}          # unit -> (ActiveState, SubState, MainPID)
        self.socks = socks or []          # (proto, addr, port, [(proc, pid)])
        self.files = set(files)
        self.cgroups = cgroups or {}      # unit -> [pids]
        self.calls = []

    def _r(self, argv, out="", rc=0):
        return types.SimpleNamespace(stdout=out, stderr="", returncode=rc, display=" ".join(argv))

    def run(self, argv, **kw):
        self.calls.append(argv)
        if argv[0] in self.fail:
            return types.SimpleNamespace(stdout="", stderr=f"{argv[0]}: cannot run here", returncode=1, display=" ".join(argv))
        if argv[0] == "dpkg-query":
            fmt, names = argv[3], argv[4:]
            lines = []
            for n in names:
                if n in self.pkgs:
                    ab, ver = self.pkgs[n]
                    lines.append(f"{n}\t{ab} \t{ver}" if "Version" in fmt else f"{n}\t{ab} ")
            return self._r(argv, "\n".join(lines) + "\n")
        if argv[0] == "systemctl":
            blocks = []
            for a in argv:
                if a.endswith(".service"):
                    u = a[:-8]
                    if u in self.units:
                        act, sub, pid = self.units[u]
                        blocks.append(f"Id={a}\nLoadState=loaded\nActiveState={act}\nSubState={sub}\nUnitFileState=enabled\nMainPID={pid}\n"
                                      f"ControlGroup=/system.slice/{a}")
                    else:
                        blocks.append(f"Id={a}\nLoadState=not-found\nActiveState=inactive\nSubState=dead\nMainPID=0\nControlGroup=")
            return self._r(argv, "\n\n".join(blocks) + "\n")
        if argv[0] == "ss" and "established" in argv:
            return self._r(argv, "", 1) if self.est is None else self._r(argv, self.est)
        if argv[0] == "ss":
            with_p = "p" in argv[1]
            return self._r(argv, self.ss_text(with_p))
        if argv[0] == "stat":
            return self._r(argv, "".join(p + "\n" for p in argv[4:] if p in self.files), 0 if all(p in self.files for p in argv[4:]) else 1)
        raise AssertionError(f"unexpected command {argv}")

    def ss_text(self, with_p=True, own_uid_only=False):
        out = []
        for proto, addr, port, procs in self.socks:
            a = f"[{addr}]" if ":" in addr else addr
            users = ""
            if with_p and procs:
                users = " users:(" + ",".join(f'("{n}",pid={p},fd=3)' for n, p in procs) + ")"
            out.append(f"{proto} {'LISTEN' if proto == 'tcp' else 'UNCONN'} 0 128 {a}:{port} 0.0.0.0:*{users}")
        return "\n".join(out) + "\n"

    def read_text(self, path):
        for u, pids in self.cgroups.items():
            if path == f"/sys/fs/cgroup/system.slice/{u}.service/cgroup.procs":
                return "\n".join(map(str, pids)) + "\n"
        raise OSError(path)


def by_id(d):
    return {s["id"]: s for s in d["services"]}


APACHE_RUNNING = dict(pkgs={"apache2": ("ii", "2.4.52")}, units={"apache2": ("active", "running", 100)}, cgroups={"apache2": [100, 101]},
                      socks=[("tcp", "0.0.0.0", 80, [("apache2", 100), ("apache2", 101)]), ("tcp", "::", 80, [("apache2", 100)])],
                      files={"/etc/apache2/apache2.conf"})


def test_apache_running_owns_port_80():
    ex = FakeEx(**APACHE_RUNNING)
    d = QD.discover(ex, ex.ss_text())
    a = by_id(d)["apache"]
    assert a["state"] == "running" and a["pids"] == [100]
    p80 = next(p for p in a["ports"] if p["port"] == "80/tcp")
    assert p80["state"] == "listening" and set(p80["addrs"]) == {"0.0.0.0", "::"}
    assert next(p for p in a["ports"] if p["port"] == "443/tcp")["state"] == "closed"
    assert a["configs_present"] == ["/etc/apache2/apache2.conf"]
    assert by_id(d)["nginx"]["state"] == "not_installed"
    assert not [o for o in d["other_listeners"] if o["port"] == "80/tcp"]   # the port is the service's, not "other"


def test_apache_stopped_is_reflected():
    ex = FakeEx(pkgs={"apache2": ("ii", "2.4.52")}, units={"apache2": ("inactive", "dead", 0)}, files={"/etc/apache2/apache2.conf"})
    a = by_id(QD.discover(ex, ex.ss_text()))["apache"]
    assert a["state"] == "stopped" and a["pids"] == [] and all(p["state"] == "closed" for p in a["ports"])


def test_nginx_holds_80_apache_failed_is_a_port_conflict():
    ex = FakeEx(pkgs={"apache2": ("ii", "2.4"), "nginx": ("ii", "1.18")},
                units={"apache2": ("failed", "failed", 0), "nginx": ("active", "running", 200)}, cgroups={"nginx": [200, 201]},
                socks=[("tcp", "0.0.0.0", 80, [("nginx", 200)])])
    d = QD.discover(ex, ex.ss_text())
    a, n = by_id(d)["apache"], by_id(d)["nginx"]
    assert n["state"] == "running"
    assert a["state"] == "port_conflict" and a["conflicts"] == [{"port": "80/tcp", "held_by": ["nginx"]}]
    assert a["shares_port_with"]["80/tcp"] == ["nginx"] and n["shares_port_with"]["80/tcp"] == ["apache"]
    # 443: both want it but nobody listens on it — not worth a warning (seen on a real VM: noise on both cards)
    assert "443/tcp" not in a["shares_port_with"] and "443/tcp" not in n["shares_port_with"]


def test_removed_package_with_config_is_config_only():
    ex = FakeEx(pkgs={"apache2": ("rc", "")}, files={"/etc/apache2/apache2.conf"})
    a = by_id(QD.discover(ex, ex.ss_text()))["apache"]
    assert a["state"] == "config_only" and a["removed_packages"] == ["apache2"] and not a["installed"]
    ex2 = FakeEx(files={"/etc/nginx/nginx.conf"})            # config without any package record
    assert by_id(QD.discover(ex2, ex2.ss_text()))["nginx"]["state"] == "config_only"


def test_mariadb_alias_and_foreign_mysqld():
    ex = FakeEx(pkgs={"mariadb-server": ("ii", "10.6")}, units={"mariadb": ("active", "running", 300)}, cgroups={"mariadb": [300]},
                socks=[("tcp", "127.0.0.1", 3306, [("mariadbd", 300)])])
    m = by_id(QD.discover(ex, ex.ss_text()))["mariadb"]
    assert m["state"] == "running" and "mysql" in m["aliases"] and "mariadbd" in m["aliases"]
    # a mysqld nobody installed through the package (container, tarball): not claimed by the service, shown as other, flagged
    ex2 = FakeEx(socks=[("tcp", "0.0.0.0", 3306, [("mysqld", 900)])])
    d = QD.discover(ex2, ex2.ss_text())
    assert by_id(d)["mariadb"]["state"] == "not_installed"
    o = next(o for o in d["other_listeners"] if o["port"] == "3306/tcp")
    assert o["procs"] == ["mysqld"] and o["looks_like"] == ["mariadb"] and o["loopback"] is False


def test_non_default_port_of_the_units_own_process_belongs_to_the_service():
    """port = 3307 in 50-server.cnf (seen on a real VM): the socket of the unit's own process is the service's, marked extra."""
    ex = FakeEx(pkgs={"mariadb-server": ("ii", "10.6")}, units={"mariadb": ("active", "running", 300)}, cgroups={"mariadb": [300]},
                socks=[("tcp", "127.0.0.1", 3307, [("mariadbd", 300)]), ("udp", "0.0.0.0", 55000, [("mariadbd", 300)])])
    d = QD.discover(ex, ex.ss_text())
    m = by_id(d)["mariadb"]
    assert m["state"] == "running"
    assert [(p["port"], p["state"], p.get("extra")) for p in m["ports"]] == [("3306/tcp", "closed", None), ("3307/tcp", "listening", True)]
    assert not [o for o in d["other_listeners"] if o["port"] == "3307/tcp"]
    # without root the owner is unknown: never guess that a port is the service's
    ex2 = FakeEx(pkgs={"mariadb-server": ("ii", "10.6")}, units={"mariadb": ("active", "running", 300)}, cgroups={"mariadb": [300]},
                 socks=[("tcp", "127.0.0.1", 3307, [])])
    d2 = QD.discover(ex2, None)
    assert all(not p.get("extra") for p in by_id(d2)["mariadb"]["ports"])
    assert [o["port"] for o in d2["other_listeners"]] == ["3307/tcp"]


def test_owner_unknown_without_root_is_never_reported_as_owned():
    ex = FakeEx(pkgs={"openssh-server": ("ii", "8.9")}, units={"ssh": ("active", "running", 10)}, cgroups={"ssh": [10]},
                socks=[("tcp", "0.0.0.0", 22, [])])
    d = QD.discover(ex, None)
    s = by_id(d)["ssh"]
    assert d["owners_known"] is False
    assert s["state"] == "owner_unknown" and s["ports"][0]["state"] == "unknown"
    assert s["conflicts"] is None           # a port whose owner is unknown may be held by another program: not "no conflict"


def test_running_but_not_listening_and_timesyncd_client():
    ex = FakeEx(pkgs={"nginx": ("ii", "1.18"), "systemd-timesyncd": ("ii", "249")},
                units={"nginx": ("active", "running", 200), "systemd-timesyncd": ("active", "running", 607)}, cgroups={"nginx": [200]})
    d = QD.discover(ex, ex.ss_text())
    assert by_id(d)["nginx"]["state"] == "running_noport"
    assert by_id(d)["time"]["state"] == "running_client"


def test_manager_is_listed_once_and_loopback_marked():
    ex = FakeEx(socks=[("tcp", "127.0.0.1", 8041, [("python", 4242)]), ("tcp", "127.0.0.1", 631, [("cupsd", 50)]),
                       ("udp", "0.0.0.0", 51000, [("x", 1)])])
    d = QD.discover(ex, ex.ss_text(), manager={"pid": 4242, "port": 8041, "bind": "127.0.0.1", "user": "lac", "version": "t"})
    ports = [o["port"] for o in d["other_listeners"]]
    assert "8041/tcp" not in ports and "631/tcp" in ports and "51000/udp" not in ports   # ephemeral udp is noise
    assert next(o for o in d["other_listeners"] if o["port"] == "631/tcp")["loopback"] is True
    assert d["manager"]["port"] == 8041


def test_only_read_only_commands_run():
    ex = FakeEx(**APACHE_RUNNING)
    QD.discover(ex, ex.ss_text())
    assert {c[0] for c in ex.calls} <= {"dpkg-query", "systemctl", "ss", "stat"}
    assert all(c[1] == "show" for c in ex.calls if c[0] == "systemctl")


def test_cache_and_refresh(monkeypatch):
    QD._cache.clear()
    n = {"calls": 0}

    def fn():
        n["calls"] += 1
        return {"x": n["calls"]}
    a = QD.cached("k", fn)
    b = QD.cached("k", fn)
    assert a["cached"] is False and b["cached"] is True and b["x"] == 1
    c = QD.cached("k", fn, refresh=True)
    assert c["cached"] is False and c["x"] == 2
    monkeypatch.setattr(QD, "CACHE_TTL", 0)
    assert QD.cached("k", fn)["x"] == 3


# ---------------------------------------------------------------- API
from test_editor import _remote_server, client  # noqa: E402,F401  (fixtures/helpers)
from test_remote import sshd  # noqa: E402,F401


def test_api_local_has_manager_and_node(client):
    QD._cache.clear()
    r = client.get("/api/discovery")
    assert r.status_code == 200
    d = r.json()
    assert d["node"]["remote"] is False and d["manager"]["pid"] > 0 and d["remote"] is False
    assert {s["id"] for s in d["services"]} >= {"ssh", "apache", "nginx", "mariadb"}
    assert all(s["state"] in ("running", "running_noport", "running_client", "port_conflict", "owner_unknown", "failed", "stopped",
                              "config_only", "not_installed") for s in d["services"])
    assert client.get("/api/discovery").json()["cached"] is True
    assert client.get("/api/discovery?refresh=1").json()["cached"] is False


def test_api_remote_shows_only_the_remote_server(client, sshd):
    """Over the throwaway sshd: the node is the remote one, every command ran over ssh, and the LAC manager process is
    NOT placed on it (it runs on the manager, reached over the SSH management link)."""
    QD._cache.clear()
    h = _remote_server(client, sshd)
    d = client.get("/api/discovery", headers=h).json()
    assert d["node"]["remote"] is True and d["node"]["name"] == "lac-test-edit" and d["remote"] is True
    assert d["manager"] is None and "error" not in d
    assert d["_source"] and all(x.startswith(("ssh ", "sudo ")) or "ssh" in x for x in d["_source"])
    local = client.get("/api/discovery").json()     # separate cache entry per target
    assert local["node"]["remote"] is False and local["manager"]


def test_api_unreachable_server_is_an_error_not_an_empty_success(client):
    QD._cache.clear()
    sid = client.post("/api/servers", json={"name": "gone", "host": "127.0.0.1", "port": 1, "user": "nobody"}).json()["id"]
    d = client.get("/api/discovery", headers={"X-LAC-Target": str(sid)}).json()
    assert d.get("error") and d["services"] == [] and d["node"]["remote"] is True


# ---------------------------------------------------------------- a read that failed is "not checked", never "absent"
@pytest.mark.parametrize("broken", ["systemctl", "dpkg-query"])
def test_failed_read_is_not_checked_not_stopped_or_absent(broken):
    d = QD.discover(FakeEx(**APACHE_RUNNING, fail={broken}), None)
    a = by_id(d)["apache"]
    assert a["state"] == "not_checked", a["state"]
    assert broken in " ".join(a["unread"])
    assert by_id(d)["nginx"]["state"] == "not_checked"     # nothing about nginx was read either


def test_failed_socket_read_keeps_unit_state_but_ports_are_unread():
    d = QD.discover(FakeEx(**APACHE_RUNNING, fail={"ss"}), None)
    a = by_id(d)["apache"]
    assert a["state"] == "not_checked" and all(p["state"] == "unread" for p in a["ports"])
    assert d["other_listeners"] == [] and d["sockets_unread"]


def test_dpkg_query_exit_1_for_absent_packages_is_a_normal_answer():
    """dpkg-query -W exits 1 when SOME names are unknown: that is an answer ('not installed'), not a failed read."""
    class Partial(FakeEx):
        def run(self, argv, **kw):
            r = super().run(argv, **kw)
            if argv[0] == "dpkg-query":
                r.returncode, r.stderr = 1, "dpkg-query: no packages found matching nginx\n"
            return r
    d = QD.discover(Partial(**APACHE_RUNNING), None)
    assert by_id(d)["nginx"]["state"] == "not_installed" and by_id(d)["apache"]["state"] != "not_checked"


EST = ("0 0 127.0.0.1:51000 127.0.0.1:3306\n0 0 127.0.0.1:3306 127.0.0.1:51000\n"
       "0 0 [::1]:8080 [::1]:40000\n0 0 [::1]:40000 [::1]:8080\n"
       "0 0 192.0.2.5:22 203.0.113.9:50000\n"                                   # from another machine: not inside this server
       "0 0 127.0.0.1:44000 127.0.0.1:9999\n0 0 127.0.0.1:9999 127.0.0.1:44000\n")   # no catalog service listens on 9999


def test_local_links_pair_both_ends_and_name_the_service_that_listens():
    links = QD.local_links(EST, {"3306": "mariadb", "8080": "tomcat"})
    assert links == [{"to": "mariadb", "port": "3306/tcp", "count": 1, "clients": ["127.0.0.1"]},
                     {"to": "tomcat", "port": "8080/tcp", "count": 1, "clients": ["::1"]}]


def test_discover_reports_local_links_and_unknown_when_ss_fails():
    sc = dict(pkgs={"mariadb-server": ("ii", "10.6")}, units={"mariadb": ("active", "running", 300)}, cgroups={"mariadb": [300]},
              socks=[("tcp", "127.0.0.1", 3306, [("mariadbd", 300)])])
    ex = FakeEx(**sc, est=EST)
    assert QD.discover(ex, ex.ss_text())["local_links"] == [{"to": "mariadb", "port": "3306/tcp", "count": 1, "clients": ["127.0.0.1"]}]
    ex = FakeEx(**sc, est=None)
    assert QD.discover(ex, ex.ss_text())["local_links"] is None          # not read: unknown, never "no connections"


def test_local_links_match_an_ipv4_client_of_a_dual_stack_listener():
    """Apache '*:80' / Java: the server end shows IPv4-mapped addresses, the client end plain IPv4 — still one local connection."""
    est = "0 0 [::ffff:127.0.0.1]:80 [::ffff:127.0.0.1]:51000\n0 0 127.0.0.1:51000 127.0.0.1:80\n"
    assert QD.local_links(est, {"80": "apache"}) == [{"to": "apache", "port": "80/tcp", "count": 1, "clients": ["127.0.0.1"]}]
