"""Infrastructure read routes (lac/web/infra_api.py): registration, ?only=, remote targets."""
import getpass
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lac.core.executor import LocalExecutor
from lac.core.models import ActionResult, ExecResult
from lac.core.runner import Runner

from test_remote import sshd  # noqa: F401 — fixture: a throwaway non-root sshd on 127.0.0.1

ROUTES = ["/api/infra", "/api/infra/ssh", "/api/infra/ssh/sessions", "/api/infra/nfs", "/api/infra/relations", "/api/infra/samba", "/api/infra/samba/access", "/api/infra/samba/probe", "/api/infra/dns", "/api/infra/dns/query",
          "/api/infra/dns/compare", "/api/infra/time", "/api/infra/dhcp", "/api/infra/dhcp/events", "/api/infra/nginx", "/api/infra/apache", "/api/infra/mariadb",
          "/api/infra/tomcat", "/api/infra/http"]


@pytest.fixture
def client(tmp_data):
    from lac.config import load_settings
    from lac.web.app import create_app
    s = load_settings()
    s.helper_path = "/nonexistent/lac-helper"
    c = TestClient(create_app(s), base_url="http://127.0.0.1:8000")
    r = c.post("/api/setup", json={"username": "admin", "password": "Test-Password-1"})
    c.headers["X-CSRF-Token"] = r.json()["csrf"]
    return c


def test_infra_routes_live_in_their_own_module(client):
    mods = {r.path: r.endpoint.__module__ for r in client.app.routes if r.path.startswith("/api/infra")}
    assert sorted(mods) == sorted(ROUTES)
    assert set(mods.values()) == {"lac.web.infra_api"}


def test_infra_routes_need_a_session(client):
    anon = TestClient(client.app, base_url="http://127.0.0.1:8000")
    assert [anon.get(u).status_code for u in ("/api/infra", "/api/infra/ssh", "/api/infra/dhcp")] == [401, 401, 401]


def test_infra_only_filters_one_service(client):
    d = client.get("/api/infra", params={"only": "ssh"}).json()
    assert [s["id"] for s in d["services"]] == ["ssh"] and d["_source"]
    assert len(client.get("/api/infra").json()["services"]) == 10
    assert client.get("/api/infra", params={"only": "nope"}).status_code == 404


def test_infra_reads_the_selected_remote_server(client, sshd):  # noqa: F811
    c = client
    sid = c.post("/api/servers", json={"name": "lac-test-infra", "host": "127.0.0.1", "port": sshd["port"],
                                       "user": getpass.getuser()}).json()["id"]
    sshd["authorized_keys"].write_text(c.post("/api/servers/key").json()["public_key"] + "\n")
    keys = c.post(f"/api/servers/{sid}/hostkey/scan").json()["keys"]
    c.post(f"/api/servers/{sid}/hostkey/trust", json={"fingerprints": [k["fingerprint"] for k in keys]})
    d = c.get("/api/infra", params={"only": "ssh"}, headers={"X-LAC-Target": str(sid)}).json()
    assert [s["id"] for s in d["services"]] == ["ssh"]
    assert d["_source"] and all(x.startswith(("ssh ", "[")) or "sudo -n" in x for x in d["_source"]), d["_source"]
    assert c.get("/api/infra", headers={"X-LAC-Target": "999"}).status_code == 404


# ------------------------------------------------------------------ root reads added for the consoles (D0)
FX = Path(__file__).parent / "fixtures" / "services"


def _fx(name):
    return "".join((FX / name).read_text().splitlines(True)[1:])


def _installed(monkeypatch):
    """Pretend the server has Samba, MariaDB and Tomcat, so the routes reach their privileged read."""
    real_which, real_exists = LocalExecutor.which, LocalExecutor.exists
    monkeypatch.setattr(LocalExecutor, "which", lambda self, n: f"/usr/bin/{n}" if n in ("testparm", "mariadb") else real_which(self, n))
    monkeypatch.setattr(LocalExecutor, "exists", lambda self, p: True if p == "/var/lib/tomcat9" else real_exists(self, p))


def _read_answers(monkeypatch, outputs):
    """outputs: action id -> [(returncode, stdout), …] as the privileged read returned them (fixture data)."""
    def read(self, action_id, raw=None, lang="en"):
        steps = [ExecResult(kind="helper", display=action_id, returncode=rc, stdout=out) for rc, out in outputs[action_id]]
        return ActionResult(action=action_id, title=action_id, status="success", steps=steps)
    monkeypatch.setattr(Runner, "read", read)


@pytest.mark.parametrize("url,absent", [("/api/infra/samba", ("sessions", "locks")),
                                        ("/api/infra/mariadb", ("processlist", "databases")),
                                        ("/api/infra/tomcat", ("connectors",))])
def test_permission_required_is_not_empty(client, monkeypatch, url, absent):
    _installed(monkeypatch)                                  # the helper path does not exist: a real permission_required
    d = client.get(url).json()
    assert d["error"]["status"] == "permission_required" and d["error"]["message"]
    assert all(d.get(k) is None for k in absent), {k: d.get(k) for k in absent}


def test_samba_route_sessions_and_failed_read(client, monkeypatch):
    _installed(monkeypatch)
    _read_answers(monkeypatch, {"samba.read": [(0, "alice:1001:Alice\n"), (0, ""), (0, _fx("smbstatus-b.txt")), (1, "")]})
    d = client.get("/api/infra/samba").json()
    assert d["users"] == ["alice"] and d["sessions"][0]["user"] == "alice"
    assert d["locks"] is None                               # smbstatus -L failed: unknown, not "no open files"


def test_mariadb_route_connections_and_replica(client, monkeypatch):
    from lac.core.actions import web as WB
    _installed(monkeypatch)
    base = [(0, "10.6.22\n")] + [(0, "")] * (len(WB.MARIADB_SQL) - 2) + [(0, "5\troot\tlocalhost\tNULL\tQuery\t0\tinit\n")]
    _read_answers(monkeypatch, {"db.mariadb_read": base + [(0, _fx("replica-status.txt"))]})
    d = client.get("/api/infra/mariadb").json()
    assert d["processlist"] == [{"id": "5", "user": "root", "host": "localhost", "db": None, "command": "Query", "time": "0", "state": "init"}]
    assert d["replica"]["io_running"] == "Connecting" and d["replica_error"] is None
    _read_answers(monkeypatch, {"db.mariadb_read": base + [(1, "")]})
    d = client.get("/api/infra/mariadb").json()
    assert d["replica"] is None and d["replica_error"]        # the statement failed: not the same as "not a replica"
    _read_answers(monkeypatch, {"db.mariadb_read": base + [(0, "")]})
    d = client.get("/api/infra/mariadb").json()
    assert d["replica"] is None and d["replica_error"] is None


def test_tomcat_route_connectors(client, monkeypatch):
    _installed(monkeypatch)
    conn = [{"port": "8080", "protocol": "HTTP/1.1", "address": None, "redirect_port": "8443", "tls": False}]
    _read_answers(monkeypatch, {"tomcat.read": [(0, json.dumps({"connectors": conn}))]})
    d = client.get("/api/infra/tomcat").json()
    assert d["connectors"] == conn and d.get("error") is None
    _read_answers(monkeypatch, {"tomcat.read": [(0, json.dumps({"error": "server.xml: mismatched tag: line 1"}))]})
    d = client.get("/api/infra/tomcat").json()
    assert d["connectors"] is None and "server.xml" in d["error"]["message"]


# ------------------------------------------------------------------ DNS console (D1)
ZONES = '''options {
\tdirectory "/var/cache/bind";
};
zone "lab.test" {
\ttype master;
\tfile "db.lab.test";
};
'''
DUMP = ("lab.test.\t3600\tIN SOA\tns.lab.test. admin.lab.test. 7 3600 900 604800 300\n"
        "www.lab.test.\t3600\tIN A\t192.0.2.10\n"
        "lab.test.\t3600\tIN MX\t10 Mail.LAB.test.\n")


def _named(monkeypatch, answers=None, checkzone_rc=0, conf=None, checkzone_out=""):
    """A server with BIND: named-checkconf, named-checkzone and dig answer from here (fixture data). Returns the argv log."""
    seen = []
    real_which, real_run = LocalExecutor.which, LocalExecutor.run

    def run(self, argv, **kw):
        out = {"named-checkconf": (0, conf or ZONES), "named-checkzone": (checkzone_rc, DUMP if not checkzone_rc else checkzone_out)}.get(argv[0])
        if argv[0] == "dig":
            name, type_ = argv[2], argv[3]
            vals = (answers or {}).get((name, type_), [])
            out = (0, f";; ->>HEADER<<- opcode: QUERY, status: {'NOERROR' if vals else 'NXDOMAIN'}, id: 1\n"
                      + "".join(f"{name}\t3600\tIN\t{type_}\t{v}\n" for v in vals))
        if out is None:
            return real_run(self, argv, **kw)
        seen.append(argv)
        return ExecResult(kind="exec", display=" ".join(argv), argv=argv, returncode=out[0], stdout=out[1], stderr="")

    monkeypatch.setattr(LocalExecutor, "run", run)
    monkeypatch.setattr(LocalExecutor, "which", lambda self, n: f"/usr/sbin/{n}" if n in ("named", "named-checkconf") else real_which(self, n))
    return seen


def test_dns_route_soa_kind_and_relative_zone_file(client, monkeypatch):
    seen = _named(monkeypatch)
    z = client.get("/api/infra/dns").json()["zones"][0]
    assert z["kind"] == "forward" and z["view"] is None and z["soa"]["serial"] == 7
    assert z["system"] is False and len(z["records"]) == 3
    check = next(a for a in seen if a[0] == "named-checkzone")
    assert check[:3] == ["named-checkzone", "-w", "/var/cache/bind"]        # relative file names are BIND's directory


def test_dns_route_unreadable_zone_is_not_an_empty_zone(client, monkeypatch):
    _named(monkeypatch, checkzone_rc=1)
    z = client.get("/api/infra/dns").json()["zones"][0]
    assert z["check"]["ok"] is False and z["records"] is None and z["soa"] is None


def test_dns_compare_same_and_differs(client, monkeypatch):
    _named(monkeypatch, answers={("www.lab.test.", "A"): ["192.0.2.10"], ("lab.test.", "MX"): ["10 mail.lab.test."]})
    q = lambda name, type_: client.get("/api/infra/dns/compare", params={"zone": "lab.test", "name": name, "type": type_}).json()
    d = q("www.lab.test.", "A")
    assert d["match"] == "same" and d["file"] == ["192.0.2.10"] and d["answer"]["server"] == "127.0.0.1"
    assert q("lab.test.", "MX")["match"] == "same"                        # names compare without case
    assert q("ns.lab.test.", "A")["match"] == "not_in_file"
    _named(monkeypatch, answers={("www.lab.test.", "A"): ["192.0.2.99"]})
    assert q("www.lab.test.", "A")["match"] == "differs"
    _named(monkeypatch, answers={})
    d = q("www.lab.test.", "A")
    assert d["match"] == "no_answer" and d["answer"]["status"] == "NXDOMAIN"


@pytest.mark.parametrize("params,status", [
    ({"zone": "other.test", "name": "www.other.test.", "type": "A"}, 404),
    ({"zone": "lab.test", "name": "-f/etc/shadow", "type": "A"}, 400),
    ({"zone": "lab.test", "name": "+short.", "type": "A"}, 400),
    ({"zone": "lab.test", "name": "www.lab.test.", "type": "AXFR"}, 400),
    ({"zone": "lab.test", "name": "www.lab.test.", "type": "A", "server": "-x"}, 400),
    ({"zone": "lab.test", "name": "www.lab.test.", "type": "A", "server": "@evil"}, 400)])
def test_dns_compare_rejects_bad_input(client, monkeypatch, params, status):
    seen = _named(monkeypatch)
    assert client.get("/api/infra/dns/compare", params=params).status_code == status
    assert not [a for a in seen if a[0] == "dig"]


# ------------------------------------------------------------------ DHCP console (D2)
NOW = 1800003000          # 2027-01-15 08:50 UTC: between the start and the end of the fixture leases
SUBNET = ("subnet 192.0.2.0 netmask 255.255.255.0 {\n  range 192.0.2.100 192.0.2.109;\n}\n"
          "host a { hardware ethernet 02:00:00:00:00:01; fixed-address 192.0.2.105; }\n"
          "host outside { hardware ethernet 02:00:00:00:00:02; fixed-address 192.0.2.5; }\n")
JOURNAL = [{"__REALTIME_TIMESTAMP": "1800000000000000", "MESSAGE": m} for m in (
    "DHCPDISCOVER from 02:aa:00:00:00:01 (lab-pc) via lac0", "DHCPACK on 192.0.2.101 to 02:aa:00:00:00:01 via lac0",
    "DHCPRELEASE of 192.0.2.101 from 02:aa:00:00:00:01 via lac0 (found)", "DHCPINFORM from 192.0.2.7 via lac0", "Server starting service.")]


def _dhcpd(monkeypatch, conf=SUBNET, leases=None, journal=None, journal_err=""):
    """A server with isc-dhcp-server (fixture data). leases=None → the fixture file; an exception → reading it fails."""
    files = {"/etc/dhcp/dhcpd.conf": conf, "/etc/default/isc-dhcp-server": 'INTERFACESv4="lac0"\n',
             "/var/lib/dhcp/dhcpd.leases": _fx("dhcpd.leases") if leases is None else leases}
    real_which, real_run, real_read = LocalExecutor.which, LocalExecutor.run, LocalExecutor.read_text

    def read_text(self, path, max_bytes=2_000_000):
        if path not in files:
            return real_read(self, path, max_bytes)
        if isinstance(files[path], Exception):
            raise files[path]
        return files[path][:max_bytes]                    # like both executors: cut without saying so

    def run(self, argv, **kw):
        out = {"date": (0, f"{NOW}\n", ""), "dhcpd": (0, "", ""), "systemctl": (0, "active\n", ""),
               "journalctl": (0, "".join(json.dumps(e) + "\n" for e in (journal or [])), journal_err)}.get(argv[0])
        if out is None:
            return real_run(self, argv, **kw)
        return ExecResult(kind="exec", display=" ".join(argv), argv=argv, returncode=out[0], stdout=out[1], stderr=out[2])

    monkeypatch.setattr(LocalExecutor, "read_text", read_text)
    monkeypatch.setattr(LocalExecutor, "run", run)
    monkeypatch.setattr(LocalExecutor, "which", lambda self, n: "/usr/sbin/dhcpd" if n == "dhcpd" else real_which(self, n))


def test_dhcp_route_validity_and_stats(client, monkeypatch):
    _dhcpd(monkeypatch)
    d = client.get("/api/infra/dhcp").json()
    assert d["now"] == NOW and d["time_basis"] == "UTC" and d["unparsed"] == [] and d["conf_error"] is None
    v = {x["ip"]: x["validity"] for x in d["leases"]}
    assert v == {"192.0.2.101": "valid", "192.0.2.102": "expired", "192.0.2.103": "valid"}
    # 10 addresses, one reserved inside the range (the other reservation is outside), leases .101 and .103 valid
    assert d["subnets"][0]["stats"] == {"size": 10, "reserved_in_range": 1, "valid_leases": 2, "abandoned": 0, "free": 7}
    assert d["subnets"][0]["stats_reason"] is None


@pytest.mark.parametrize("conf,leases,reason", [
    (SUBNET + 'include "/etc/dhcp/more.conf";\n', None, "unparsed"),
    ("subnet 192.0.2.0 netmask 255.255.255.0 { }\n", None, "no_range"),
    (SUBNET, PermissionError("Permission denied"), "leases")])
def test_dhcp_stats_only_when_fully_parsed(client, monkeypatch, conf, leases, reason):
    _dhcpd(monkeypatch, conf=conf, leases=leases)
    d = client.get("/api/infra/dhcp").json()
    assert d["subnets"][0]["stats"] is None and d["subnets"][0]["stats_reason"] == reason


def test_dhcp_unreadable_files_are_not_empty_lists(client, monkeypatch):
    _dhcpd(monkeypatch, leases=PermissionError("Permission denied"))
    d = client.get("/api/infra/dhcp").json()
    assert d["leases"] is None and "Permission denied" in d["leases_error"]
    _dhcpd(monkeypatch, leases=FileNotFoundError("no such file"))
    d = client.get("/api/infra/dhcp").json()
    assert d["leases"] == [] and d["leases_error"] is None and d["leases_missing"] is True
    _dhcpd(monkeypatch, conf=PermissionError("Permission denied"))
    d = client.get("/api/infra/dhcp").json()
    assert "Permission denied" in d["conf_error"]


def test_dhcp_5000_leases_page(client, monkeypatch):
    many = "".join(f"lease 10.0.{i // 250}.{i % 250 + 1} {{\n  ends never;\n  binding state active;\n}}\n" for i in range(5000))
    _dhcpd(monkeypatch, leases=many)
    d = client.get("/api/infra/dhcp").json()
    assert len(d["leases"]) == 5000 and {x["validity"] for x in d["leases"]} == {"valid"}


def test_dhcp_events_parse(client, monkeypatch):
    _dhcpd(monkeypatch, journal=JOURNAL)
    d = client.get("/api/infra/dhcp/events").json()
    assert d["error"] is None and d["_source"] == []          # the fake run() records no command trace
    assert [(e["type"], e["ip"], e["mac"]) for e in d["items"]] == [                        # newest first
        ("DHCPINFORM", "192.0.2.7", None), ("DHCPRELEASE", "192.0.2.101", "02:aa:00:00:00:01"),
        ("DHCPACK", "192.0.2.101", "02:aa:00:00:00:01"), ("DHCPDISCOVER", None, "02:aa:00:00:00:01")]
    assert client.get("/api/infra/dhcp/events", params={"since": "; rm -rf /"}).status_code == 400


def test_dhcp_events_permission_required_is_not_empty(client, monkeypatch):
    _dhcpd(monkeypatch, journal=[], journal_err="Hint: You are currently not seeing messages from other users and the system.")
    d = client.get("/api/infra/dhcp/events").json()
    assert d["items"] == [] and d["error"]["status"] == "permission_required"


def test_dhcp_large_lease_file_keeps_the_newest_state(client, monkeypatch):
    """dhcpd.leases is append-only between rewrites: the current state of an address is at the END of a large file."""
    held = "lease 192.0.2.101 {\n  ends never;\n  binding state active;\n}\n"
    released = "lease 192.0.2.101 {\n  ends never;\n  binding state free;\n}\n"
    _dhcpd(monkeypatch, leases=held + "#" * 2_500_000 + "\n" + released)
    d = client.get("/api/infra/dhcp").json()
    assert [x["state"] for x in d["leases"]] == ["free"] and d["leases_error"] is None


def test_dhcp_lease_file_over_the_read_limit_is_not_shown_as_current(client, monkeypatch):
    from lac.web import infra_api
    monkeypatch.setattr(infra_api, "READ_MAX", 100)
    _dhcpd(monkeypatch)
    d = client.get("/api/infra/dhcp").json()
    assert d["leases"] is None and "larger than" in d["leases_error"] and "larger than" in d["conf_error"]
    assert not d["leases_missing"] and all(sn["stats"] is None for sn in d["subnets"])


@pytest.mark.parametrize("lines,truncated", [(999, False), (1000, True)])
def test_dhcp_events_say_when_the_period_is_cut(client, monkeypatch, lines, truncated):
    _dhcpd(monkeypatch, journal=[JOURNAL[1]] * lines)
    d = client.get("/api/infra/dhcp/events", params={"since": "-7d"}).json()
    assert d["truncated"] is truncated and len(d["items"]) == lines


def test_dns_dynamic_zone_is_read_with_its_journal_and_marked(client, monkeypatch):
    seen = _named(monkeypatch, answers={("www.lab.test.", "A"): ["192.0.2.99"]},
                  conf=ZONES.replace("type master;", "type master; update-policy local;", 1))
    d = client.get("/api/infra/dns").json()
    z = d["zones"][0]
    assert z["dynamic"] is True and z["signed"] is False and d["views"] == []
    assert "-j" in next(a for a in seen if a[0] == "named-checkzone")          # the journal holds the dynamic updates
    c = client.get("/api/infra/dns/compare", params={"zone": "lab.test", "name": "www.lab.test.", "type": "A"}).json()
    assert c["dynamic"] is True and c["signed"] is False and c["match"] == "differs"


def test_dns_and_dhcp_routes_over_real_ssh(client, sshd):  # noqa: F811
    """The same routes through SSHExecutor (this machine via a throwaway sshd; BIND and dhcpd are not installed here)."""
    c = client
    sid = c.post("/api/servers", json={"name": "lac-test-infra2", "host": "127.0.0.1", "port": sshd["port"],
                                       "user": getpass.getuser()}).json()["id"]
    sshd["authorized_keys"].write_text(c.post("/api/servers/key").json()["public_key"] + "\n")
    keys = c.post(f"/api/servers/{sid}/hostkey/scan").json()["keys"]
    c.post(f"/api/servers/{sid}/hostkey/trust", json={"fingerprints": [k["fingerprint"] for k in keys]})
    h = {"X-LAC-Target": str(sid)}
    dhcp = c.get("/api/infra/dhcp", headers=h).json()
    assert dhcp["installed"] is False and dhcp["conf_error"] is None and dhcp["leases"] == [] and dhcp["leases_missing"]
    assert isinstance(dhcp["now"], int) and any("dhcpd.leases" in x for x in dhcp["_source"])
    dns = c.get("/api/infra/dns", headers=h).json()
    assert dns["installed"] is False and dns["zones"] == [] and dns["error"] is None
    ev = c.get("/api/infra/dhcp/events", headers=h).json()
    assert ev["items"] == [] and any("journalctl" in x and "isc-dhcp-server.service" in x for x in ev["_source"])


# ------------------------------------------------------------------ consoles D3+
def _server(monkeypatch, files=None, cmds=None, which=()):
    """A server faked at the executor: files {path: text | exception}, cmds {argv[0]: (rc, stdout)} or a callable."""
    files, cmds = files or {}, cmds or {}
    real_which, real_run, real_read = LocalExecutor.which, LocalExecutor.run, LocalExecutor.read_text

    def read_text(self, path, max_bytes=2_000_000):
        if path not in files:
            return real_read(self, path, max_bytes)
        if isinstance(files[path], Exception):
            raise files[path]
        return files[path][:max_bytes]

    def run(self, argv, **kw):
        out = cmds.get(argv[0])
        if callable(out):
            out = out(argv)
        if out is None:
            return real_run(self, argv, **kw)
        return ExecResult(kind="exec", display=" ".join(argv), argv=argv, returncode=out[0], stdout=out[1], stderr=out[2] if len(out) > 2 else "")

    monkeypatch.setattr(LocalExecutor, "read_text", read_text)
    monkeypatch.setattr(LocalExecutor, "run", run)
    monkeypatch.setattr(LocalExecutor, "which", lambda self, n: f"/usr/sbin/{n}" if n in which else real_which(self, n))


EXPORTS = ("/srv/both 192.0.2.0/24(rw,sync) 198.51.100.7\n/srv/only \\\n  192.0.2.9(ro)\n/srv/changed *(ro)\n")
EXPORTFS = ("/srv/both \t192.0.2.0/24(sync,wdelay,rw,root_squash)\n/srv/both \t198.51.100.7(sync,wdelay,ro,root_squash)\n"
            "/srv/changed \t<world>(sync,wdelay,rw,no_root_squash)\n/srv/runtime \t192.0.2.5(sync,ro,root_squash)\n")


def test_nfs_compare_states(client, monkeypatch):
    _server(monkeypatch, files={"/etc/exports": EXPORTS}, which=("exportfs",))
    _read_answers(monkeypatch, {"nfs.read": [(0, EXPORTFS)]})
    d = client.get("/api/infra/nfs").json()
    got = {(c["path"], c["client"]): (c["state"], c["differs"]) for c in d["compare"]}
    assert got == {("/srv/both", "192.0.2.0/24"): ("both", False), ("/srv/both", "198.51.100.7"): ("both", False),
                   ("/srv/only", "192.0.2.9"): ("config_only", False), ("/srv/changed", "*"): ("both", True),
                   ("/srv/runtime", "192.0.2.5"): ("active_only", False)}
    both = next(c for c in d["compare"] if c["client"] == "192.0.2.0/24")
    assert both["config"] == {"access": "rw", "squash": "root_squash", "sync": True} == both["active"]
    assert d["unparsed"] == [] and d["conf_error"] is None


@pytest.mark.parametrize("extra,rc", [("", 1), ("/srv/d -rw,sync 192.0.2.1\n", 0)])
def test_nfs_compare_is_unknown_when_a_side_is_not_understood(client, monkeypatch, extra, rc):
    _server(monkeypatch, files={"/etc/exports": EXPORTS + extra}, which=("exportfs",))
    _read_answers(monkeypatch, {"nfs.read": [(rc, EXPORTFS if not rc else "")]})
    d = client.get("/api/infra/nfs").json()
    states = {(c["path"], c["state"]) for c in d["compare"]}
    assert ("/srv/runtime", "active_only") not in states
    if rc:                                                  # exportfs failed: nothing may be called "not exported"
        assert {s for _, s in states} == {"unknown"} and d["active_known"] is False
    else:
        assert d["unparsed"] == ["/srv/d -rw,sync 192.0.2.1"] and ("/srv/d", "unknown") in states


def test_nfs_unreadable_exports_is_said(client, monkeypatch):
    _server(monkeypatch, files={"/etc/exports": PermissionError("Permission denied")}, which=("exportfs",))
    _read_answers(monkeypatch, {"nfs.read": [(0, EXPORTFS)]})
    d = client.get("/api/infra/nfs").json()
    assert "Permission denied" in d["conf_error"] and {c["state"] for c in d["compare"]} == {"unknown"}


TESTPARM = "[global]\n\tworkgroup = LAB\n[lac-test]\n\tpath = /srv/lac-test\n\tread only = No\n\tvalid users = alice\n"
LOCKS = ("Locked files:\nPid          User(ID)   DenyMode   Access      R/W        Oplock           SharePath   Name   Time\n"
         "--------------------------------------------------\n"
         "4242         1000       DENY_NONE  0x120089    RDONLY     NONE             /srv/lac-test   a.txt   Fri Dec 12 10:00:00 2026\n\n"
         "Byte range locks:\nPid        dev:inode       R/W  start     size      SharePath   Name\n"
         "-------------------------------------------------------\n4242  fd00:1  W  0  10  /srv/lac-test  a.txt\n")


def test_samba_open_files_exclude_byte_range_rows(client, monkeypatch):
    _server(monkeypatch, cmds={"testparm": (0, TESTPARM)}, which=("testparm",))
    _read_answers(monkeypatch, {"samba.read": [(0, "alice:1000:\n"), (0, ""), (0, ""), (0, LOCKS)]})
    d = client.get("/api/infra/samba").json()
    assert [x["name"] for x in d["locks"]] == ["a.txt"] and d["users"] == ["alice"] and d["conf_error"] is None


def test_samba_failed_reads_are_unknown_not_empty(client, monkeypatch):
    _server(monkeypatch, cmds={"testparm": (1, "")}, which=("testparm",))
    _read_answers(monkeypatch, {"samba.read": [(1, ""), (1, ""), (1, ""), (1, "")]})
    d = client.get("/api/infra/samba").json()
    assert d["shares"] is None and d["conf_error"]
    assert (d["users"], d["connections"], d["sessions"], d["locks"]) == (None, None, None, None)


def test_samba_permission_required_hides_every_runtime_list(client, monkeypatch):
    _installed(monkeypatch)
    d = client.get("/api/infra/samba").json()
    assert d["error"]["status"] == "permission_required"
    assert (d["users"], d["connections"], d["sessions"], d["locks"]) == (None, None, None, None)


OPENSSL = "notAfter=Jan 25 08:00:00 2027 GMT\nsubject=CN = lab.test\n"
NGINX_T = ("# configuration file /etc/nginx/nginx.conf:\nhttp {\n  include /etc/nginx/sites-enabled/*;\n}\n"
           "# configuration file /etc/nginx/sites-enabled/lab:\nserver {\n  listen 443 ssl;\n  server_name lab.test;\n"
           "  ssl_certificate /etc/ssl/lab.crt;\n  access_log /var/log/nginx/lab.access.log;\n  location / { proxy_pass http://127.0.0.1:8080; }\n}\n"
           "server {\n  listen 80;\n  include snippets/more.conf;\n}\n")


def test_nginx_sites_tls_logs_and_partial_blocks(client, monkeypatch):
    now = 1800000000                                        # 2027-01-15 08:00 UTC
    _server(monkeypatch, cmds={"openssl": (0, OPENSSL), "date": (0, f"{now}\n")}, which=("nginx",))
    _read_answers(monkeypatch, {"web.nginx_dump": [(0, NGINX_T)]})
    a, b = client.get("/api/infra/nginx").json()["servers"]
    assert a["tls"] == {"cert": "/etc/ssl/lab.crt", "not_after": "Jan 25 08:00:00 2027 GMT", "days_left": 10, "subject": "CN = lab.test"}
    assert a["logs"] == {"access": "/var/log/nginx/lab.access.log", "error": "/var/log/nginx/error.log", "default": ["error"]}
    assert a["includes"] == [] and a["proxy_pass"] == ["http://127.0.0.1:8080"]
    assert b["tls"] is None and b["includes"] == ["snippets/more.conf"]          # part of this block is in another file


def test_unreadable_certificate_is_an_error_not_no_tls(client, monkeypatch):
    _server(monkeypatch, cmds={"openssl": (1, ""), "date": (0, "1800000000\n")}, which=("nginx",))
    _read_answers(monkeypatch, {"web.nginx_dump": [(0, NGINX_T)]})
    tls = client.get("/api/infra/nginx").json()["servers"][0]["tls"]
    assert tls["cert"] == "/etc/ssl/lab.crt" and tls["error"] and "days_left" not in tls


@pytest.mark.parametrize("name,which,action", [("nginx", "nginx", "web.nginx_dump"), ("apache", "apache2ctl", "apache.vhosts")])
def test_web_sites_unknown_when_the_dump_fails(client, monkeypatch, name, which, action):
    _server(monkeypatch, which=(which,))
    _read_answers(monkeypatch, {action: [(1, "")]})
    d = client.get(f"/api/infra/{name}").json()
    assert d["servers" if name == "nginx" else "vhosts"] is None and d["check"]["ok"] is False


def test_apache_vhost_reads_its_own_block(client, monkeypatch):
    conf = ("<VirtualHost *:80>\n  ServerName a.test\n  DocumentRoot /srv/a\n  CustomLog ${APACHE_LOG_DIR}/a.log combined\n</VirtualHost>\n"
            "<VirtualHost *:443>\n  ServerName b.test\n  SSLEngine on\n  SSLCertificateFile /etc/ssl/b.crt\n  ProxyPass / http://127.0.0.1:9000/\n</VirtualHost>\n")
    dump = ("*:80                   a.test (/etc/apache2/sites-enabled/two.conf:1)\n"
            "*:443                  b.test (/etc/apache2/sites-enabled/two.conf:6)\n")
    _server(monkeypatch, files={"/etc/apache2/sites-enabled/two.conf": conf}, cmds={"openssl": (0, OPENSSL), "date": (0, "1800000000\n")}, which=("apache2ctl",))
    _read_answers(monkeypatch, {"apache.vhosts": [(0, dump)]})
    a, b = client.get("/api/infra/apache").json()["vhosts"]
    assert a["root"] == "/srv/a" and a["proxy"] == [] and a["tls"] is None and a["logs"]["access"] == "/var/log/apache2/a.log"
    assert b["root"] is None and b["proxy"] == ["http://127.0.0.1:9000/"] and b["tls"]["days_left"] == 10


def _mariadb_rows(rc=0, replica=""):
    rows = ["10.6.18-MariaDB\n", "mysql\nlab\n", "app\tlocalhost\tnone\n", "port\t3306\n", "Uptime\t5\n", "app\tlocalhost\tlab\treadwrite\n",
            "mysql\t2539520\n", "7\tapp\tlocalhost\tlab\tQuery\t1\tNULL\n"]
    return [(rc, r if not rc else "") for r in rows] + [(rc, replica)]


def test_mariadb_replica_not_configured_is_none(client, monkeypatch):
    _installed(monkeypatch)
    _read_answers(monkeypatch, {"db.mariadb_read": _mariadb_rows()})
    d = client.get("/api/infra/mariadb").json()
    assert d["replica"] is None and d["replica_error"] is None and d["processlist"][0]["command"] == "Query"
    assert "info" not in d["processlist"][0] and d["databases"] == ["mysql", "lab"]


def test_mariadb_failed_statements_are_unknown_not_empty(client, monkeypatch):
    _installed(monkeypatch)
    _read_answers(monkeypatch, {"db.mariadb_read": _mariadb_rows(rc=1)})          # mariadb exits 1: nothing was read
    d = client.get("/api/infra/mariadb").json()
    assert [d.get(k) for k in ("databases", "users", "grants", "processlist", "version")] == [None] * 5
    assert d["error"]["status"] == "failed"


def test_tomcat_unreadable_webapps_is_unknown(client, monkeypatch):
    _installed(monkeypatch)
    real = LocalExecutor.list_dir

    def list_dir(self, path):
        if path == "/var/lib/tomcat9/webapps":
            raise PermissionError(path)
        return real(self, path)
    monkeypatch.setattr(LocalExecutor, "list_dir", list_dir)
    assert client.get("/api/infra/tomcat").json()["webapps"] is None


SSHD_MAIN = ("Include /etc/ssh/sshd_config.d/*.conf\n#Port 22\nPort 22\nPasswordAuthentication yes\nX11Forwarding yes\n"
             "Match Group sftp\n    X11Forwarding no\n    PermitTTY no\n")


def test_sshd_file_values_follow_sshd_order():
    """sshd takes the first value it reads; an Include counts where it stands; Match blocks are not global."""
    from lac.web.infra_api import sshd_file_values
    got = sshd_file_values(SSHD_MAIN, {"/etc/ssh/sshd_config.d/10-a.conf": "passwordauthentication no\nMatch User x\n  Banner /x\n"})
    assert got["passwordauthentication"] == "no" and got["x11forwarding"] == "yes" and got["port"] == "22"
    assert "permittty" not in got and "banner" not in got


def test_ssh_sessions_parse(client, monkeypatch):
    who = "guru     pts/0        2026-12-12 10:00 (192.0.2.5)\nlac      tty7         2026-12-12 09:00\n"
    ss = "0      0         192.0.2.1:22      192.0.2.5:51000\n"
    seen = []

    def on_ss(argv):
        seen.append(argv)
        return 0, ss
    _server(monkeypatch, cmds={"who": (0, who), "ss": on_ss})
    _read_answers(monkeypatch, {"ssh.effective": [(0, "port 22\nport 2222\n")]})
    d = client.get("/api/infra/ssh/sessions").json()
    assert d["logins"] == [{"user": "guru", "tty": "pts/0", "since": "2026-12-12 10:00", "from": "192.0.2.5"},
                           {"user": "lac", "tty": "tty7", "since": "2026-12-12 09:00", "from": None}]
    assert d["tcp"] == [{"local": "192.0.2.1:22", "peer": "192.0.2.5:51000", "auth": None}] and d["ports"] == ["22", "2222"]
    assert seen[0][-1] == "( sport = :22 or sport = :2222 )"


def test_ssh_log_hidden_from_the_account_is_unread_not_no_login(client, monkeypatch):
    hint = "Hint: You are currently not seeing messages from other users and the system."
    _server(monkeypatch, cmds={"who": (0, ""), "ss": (0, "0 0 192.0.2.1:22 192.0.2.5:51000\n"), "journalctl": (0, "", hint)})
    _read_answers(monkeypatch, {"ssh.effective": [(0, "port 22\n")]})
    d = client.get("/api/infra/ssh/sessions").json()
    assert d["records_read"] is False and d["tcp"][0]["auth"] is None


def test_ssh_sessions_unknown_port_is_not_no_session(client, monkeypatch):
    _server(monkeypatch, cmds={"who": (1, "")})
    d = client.get("/api/infra/ssh/sessions").json()               # the helper is missing: sshd -T cannot be read
    assert d["tcp"] is None and d["logins"] is None and d["ports"] is None


def test_time_failed_chronyc_is_unknown(client, monkeypatch):
    _server(monkeypatch, cmds={"timedatectl": (0, "NTPSynchronized=no\n"), "chronyc": (1, ""),
                               "systemctl": (0, "active\n")}, which=("chronyc",))
    d = client.get("/api/infra/time").json()
    assert d["daemon"] == "chrony" and d["sources"] is None and d["tracking"] is None


def test_sysctl_exact_keys(client, monkeypatch):
    """Task D10: a related screen reads exactly the keys it shows, at most 20, never an arbitrary path."""
    files = {"/proc/sys/net/ipv4/ip_forward": "1\n", "/proc/sys/net/ipv4/tcp_syncookies": "1\n"}
    _server(monkeypatch, files=files)
    d = client.get("/api/sysconf/sysctl", params={"keys": "net.ipv4.ip_forward,net.ipv4.tcp_syncookies,net.ipv4.nope"}).json()
    assert [(r["key"], r["value"]) for r in d["rows"]] == [("net.ipv4.ip_forward", "1"), ("net.ipv4.tcp_syncookies", "1"), ("net.ipv4.nope", None)]
    assert client.get("/api/sysconf/sysctl", params={"keys": "../../etc/shadow"}).status_code == 400
    assert client.get("/api/sysconf/sysctl", params={"keys": ",".join(["vm.swappiness"] * 21)}).status_code == 400


# ------------------------------------------------------------- final review findings (0229e3f..cd37fca)

def test_sshd_file_and_effective_are_compared_as_sshd_reads_them():
    """sshd -T normalises what was written (whitespace, the old name of a value, time units): that is not a difference."""
    from lac.web.infra_api import sshd_differs
    written = {"subsystem": "sftp\t/usr/lib/openssh/sftp-server", "permitrootlogin": "prohibit-password", "logingracetime": "2m",
               "clientaliveinterval": "1h30m", "x11forwarding": "Yes", "forcecommand": '"internal-sftp"', "maxauthtries": "3",
               "passwordauthentication": "yes", "allowusers": "a"}
    effective = {"subsystem": "sftp /usr/lib/openssh/sftp-server", "permitrootlogin": "without-password", "logingracetime": "120",
                 "clientaliveinterval": "5400", "x11forwarding": "yes", "forcecommand": "internal-sftp", "maxauthtries": "3",
                 "passwordauthentication": "no", "allowusers": "a b", "port": ["22"]}
    assert sshd_differs(written, effective) == ["passwordauthentication"]


def test_sshd_file_values_equals_sign_and_old_keyword():
    from lac.web.infra_api import sshd_file_values
    got = sshd_file_values("PasswordAuthentication=no\nX11Forwarding = yes\nChallengeResponseAuthentication no\n", {})
    assert got == {"passwordauthentication": "no", "x11forwarding": "yes", "kbdinteractiveauthentication": "no"}


@pytest.mark.parametrize("how", ["file", "directory"])
def test_ssh_unreadable_dropin_makes_match_incomplete(client, monkeypatch, how):
    from lac.core.executor import LocalExecutor
    real = LocalExecutor.list_dir

    def list_dir(self, path):
        if path != "/etc/ssh/sshd_config.d":
            return real(self, path)
        if how == "directory":
            raise PermissionError("Permission denied")
        return [{"name": "x.conf"}]
    monkeypatch.setattr(LocalExecutor, "list_dir", list_dir)
    _server(monkeypatch, files={"/etc/ssh/sshd_config": "Port 22\n", "/etc/ssh/sshd_config.d/x.conf": PermissionError("Permission denied")})
    d = client.get("/api/infra/ssh").json()
    assert "Permission denied" in d["file_error"] and d["file_values"] is None and d["differs"] == []


def test_apache_unreadable_vhost_file_is_not_an_empty_site(client, monkeypatch):
    f = "/etc/apache2/sites-enabled/lac-x.conf"
    _server(monkeypatch, files={f: PermissionError("Permission denied")}, cmds={"date": (0, "1800000000\n")}, which=("apache2ctl",))
    _read_answers(monkeypatch, {"apache.vhosts": [(0, f"*:80                   a.test ({f}:1)\n")]})
    v = client.get("/api/infra/apache").json()["vhosts"][0]
    assert "Permission denied" in v["unread"] and v["tls"] is None and v["logs"]["access"] is None


def test_nfs_failed_ss_and_findmnt_are_unknown(client, monkeypatch):
    _server(monkeypatch, files={"/etc/exports": ""}, cmds={"ss": (1, ""), "findmnt": (2, "")}, which=("exportfs",))
    _read_answers(monkeypatch, {"nfs.read": [(0, "")]})
    d = client.get("/api/infra/nfs").json()
    assert d["peers"] is None and d["mounts"] is None


def test_nfs_findmnt_without_nfs_mounts_is_none_mounted(client, monkeypatch):
    _server(monkeypatch, files={"/etc/exports": ""}, cmds={"ss": (0, ""), "findmnt": (1, "")}, which=("exportfs",))
    _read_answers(monkeypatch, {"nfs.read": [(0, "")]})
    d = client.get("/api/infra/nfs").json()
    assert d["peers"] == [] and d["mounts"] == []


def test_time_failed_reads_are_unknown(client, monkeypatch):
    _server(monkeypatch, cmds={"timedatectl": lambda argv: (1, "") if "timesync-status" in argv else (0, "NTPSynchronized=yes\n"),
                               "systemctl": lambda argv: (0, "active\n") if argv[-1] == "systemd-timesyncd" else (3, "inactive\n"),
                               "ss": (1, "")})
    d = client.get("/api/infra/time").json()
    assert d["daemon"] == "systemd-timesyncd" and d["timesync"] is None and d["port123"] is None and d["daemon_unknown"] is False


def test_time_no_answer_from_systemctl_is_not_no_daemon(client, monkeypatch):
    _server(monkeypatch, cmds={"systemctl": (1, ""), "timedatectl": (0, ""), "ss": (0, "")})
    d = client.get("/api/infra/time").json()
    assert d["daemon"] is None and d["daemon_unknown"] is True


def test_time_unreadable_chrony_conf_and_odd_tracking_are_unknown(client, monkeypatch):
    _server(monkeypatch, files={"/etc/chrony/chrony.conf": PermissionError("Permission denied")},
            cmds={"systemctl": (0, "active\n"), "timedatectl": (0, ""), "ss": (0, ""), "chronyc": (0, "odd\n")}, which=("chronyc",))
    d = client.get("/api/infra/time").json()
    assert d["allow"] is None and d["tracking"] is None


def test_logins_says_when_last_failed(client, monkeypatch):
    _server(monkeypatch, cmds={"last": (1, "")})
    d = client.get("/api/logs/logins").json()
    assert d["last_status"]["status"] == "failed" and d["last"]["rows"] == []


# ------------------------------------------------------------------ full product audit (after 5023ca9)
def test_dns_zone_file_lac_cannot_read_is_unread_not_a_failed_check(client, monkeypatch):
    """named-checkzone runs as the LAC account: 'permission denied' says nothing about the zone itself."""
    _named(monkeypatch, checkzone_rc=1, checkzone_out="zone lab.test/IN: loading from master file db.lab failed: permission denied\nzone lab.test/IN: not loaded due to errors.")
    z = client.get("/api/infra/dns").json()["zones"][0]
    assert z["check"] is None and "permission denied" in z["unread"] and z["records"] is None


def test_dns_in_view_zone_names_the_view_it_uses(client, monkeypatch):
    conf = ('options { directory "/var/cache/bind"; };\n'
            'view "internal" { zone "lab.test" { type primary; file "db.lab"; }; };\n'
            'view "external" { zone "lab.test" { in-view "internal"; }; };\n')
    _named(monkeypatch, conf=conf)
    zones = client.get("/api/infra/dns").json()["zones"]
    ref = next(z for z in zones if z["view"] == "external")
    assert ref["in_view"] == "internal" and ref["records"] is None and "check" not in ref
    assert next(z for z in zones if z["view"] == "internal")["in_view"] is None


LEASES_STATES = """
lease 192.0.2.101 { starts 5 2027/01/15 07:00:00; ends 5 2027/01/15 09:00:00; binding state active; hardware ethernet 02:aa:00:00:00:01; }
lease 192.0.2.102 { starts 5 2027/01/15 07:00:00; ends 6 2027/01/16 07:00:00; binding state abandoned; }
lease 192.0.2.103 { starts 5 2027/01/15 01:00:00; ends 5 2027/01/15 02:00:00; binding state free; hardware ethernet 02:aa:00:00:00:03; }
lease 192.0.2.104 { starts 5 2027/01/15 07:00:00; ends 6 2027/01/16 07:00:00; binding state backup; }
"""


def test_dhcp_abandoned_and_free_leases_are_not_leases_in_use(client, monkeypatch):
    _dhcpd(monkeypatch, leases=LEASES_STATES)
    d = client.get("/api/infra/dhcp").json()
    assert {x["ip"]: x["status"] for x in d["leases"]} == {"192.0.2.101": "valid", "192.0.2.102": "abandoned", "192.0.2.103": "free", "192.0.2.104": "free"}
    # an abandoned address is not handed out: it is neither a lease in use nor free
    assert d["subnets"][0]["stats"] == {"size": 10, "reserved_in_range": 1, "valid_leases": 1, "abandoned": 1, "free": 7}


def test_audit_list_can_be_limited_to_one_target(client, tmp_path):
    assert client.post("/api/actions/file.mkdir/run", json={"args": {"path": str(tmp_path / "lac-test-audit")}}).json()["status"] == "success"
    rows = client.get("/api/audit").json()["items"]
    assert rows and {r["target"] for r in rows} == {"local"}
    assert client.get("/api/audit", params={"target": "local"}).json()["items"] == rows
    assert client.get("/api/audit", params={"target": "no-such-server"}).json()["items"] == []


def test_mariadb_global_privileges_resources_and_sizes(client, monkeypatch):
    """§12: an account with global ALL is not 'no grants'; resource counters and data size per database are read."""
    from lac.core.actions import web as WB
    _installed(monkeypatch)
    n = len(WB.MARIADB_SQL)
    ans = [(0, "")] * n
    ans[0] = (0, "10.6.22\n")
    ans[2] = (0, "root\tlocalhost\tall\nlac-test-ro\t%\tnone\n")
    ans[4] = (0, "Uptime\t100\nThreads_connected\t2\nMax_used_connections\t7\nSlow_queries\t1\nInnodb_buffer_pool_bytes_data\t8388608\n")
    ans[WB.MARIADB_SQL.index(WB.MARIADB_SIZES)] = (0, "mysql\t2539520\nlac_test\tNULL\n")
    _read_answers(monkeypatch, {"db.mariadb_read": ans + [(0, "")]})
    d = client.get("/api/infra/mariadb").json()
    assert d["users"] == [{"user": "root", "host": "localhost", "global": "all"}, {"user": "lac-test-ro", "host": "%", "global": "none"}]
    assert d["status"]["Max_used_connections"] == "7" and d["status"]["Innodb_buffer_pool_bytes_data"] == "8388608"
    assert d["sizes"] == {"mysql": 2539520, "lac_test": 0}
    assert all(k in WB.MARIADB_SQL[4] for k in ("Max_used_connections", "Slow_queries", "Innodb_buffer_pool_bytes_data"))


def test_tomcat_war_paths_and_log_files(client, monkeypatch):
    """§11: the .war path and time are shown; Tomcat's own log files (catalina, localhost) are listed, the newest of each kind."""
    _installed(monkeypatch)
    _read_answers(monkeypatch, {"tomcat.read": [(0, json.dumps({"connectors": []}))]})
    listing = {"/var/lib/tomcat9/webapps": [{"name": "ROOT", "mtime": 1}, {"name": "lac-test.war", "mtime": 1797000000}, {"name": "lac-test", "mtime": 2}],
               "/var/log/tomcat9": [{"name": n, "mtime": 0} for n in ("catalina.2026-12-11.log", "catalina.2026-12-12.log", "catalina.out",
                                                                       "localhost.2026-12-12.log", "localhost_access_log.2026-12-12.txt", "manager.2026-12-12.log")]}
    def list_dir(self, p):
        if p not in listing:
            raise PermissionError(p)
        return listing[p]
    monkeypatch.setattr(LocalExecutor, "list_dir", list_dir)
    d = client.get("/api/infra/tomcat").json()
    war = next(a for a in d["webapps"] if a["name"] == "lac-test")
    assert war["war_path"] == "/var/lib/tomcat9/webapps/lac-test.war" and war["war_mtime"] == 1797000000
    assert d["logs"] == ["/var/log/tomcat9/catalina.2026-12-12.log", "/var/log/tomcat9/catalina.out", "/var/log/tomcat9/localhost.2026-12-12.log",
                         "/var/log/tomcat9/localhost_access_log.2026-12-12.txt"]
    del listing["/var/log/tomcat9"]
    assert client.get("/api/infra/tomcat").json()["logs"] is None          # unreadable folder: unknown, not "no logs"


def test_samba_access_route_compares_smb_conf_with_the_directory(client, monkeypatch, tmp_path):
    """§9: per valid user/group, what smb.conf allows next to what the directory allows; unknown accounts are unknown."""
    d = tmp_path / "share"
    d.mkdir()
    d.chmod(0o750)
    me = __import__("pwd").getpwuid(__import__("os").getuid()).pw_name
    grp = __import__("grp").getgrgid(__import__("os").getgid()).gr_name
    tp = f"[global]\n\tworkgroup = LAB\n[lab]\n\tpath = {d}\n\tread only = No\n\tvalid users = {me} @{grp} lac-test-nobody\n"
    ids = {me: (0, f"{grp}\n"), "lac-test-nobody": (1, "")}
    acl = f"# file: {d}\n# owner: {me}\n# group: {grp}\nuser::rwx\ngroup::r-x\nother::---\n"      # minimal ACL = the mode bits
    _server(monkeypatch, cmds={"testparm": (0, tp), "getfacl": (0, acl),
                               "id": lambda argv: (0, f"{__import__('os').getuid()}\n") if argv[1] == "-u" and argv[-1] == me
                               else ids.get(argv[-1], (1, "")) if argv[1] == "-nG" else (1, "")}, which=("testparm",))
    r = client.get("/api/infra/samba/access", params={"share": "lab"}).json()
    rows = {x["principal"]: x for x in r["rows"]}
    assert r["path"] == str(d) and r["mode"].endswith("750")
    assert rows[me]["smb_write"] is True and rows[me]["fs"]["write"] is True and rows[me]["verdict"] == "write"
    assert rows[f"@{grp}"]["fs"] == {"read": True, "write": False, "via": f"group {grp}"} and rows[f"@{grp}"]["verdict"] == "fs_denies_write"
    assert rows["lac-test-nobody"]["fs"] is None and rows["lac-test-nobody"]["verdict"] == "unknown"
    assert client.get("/api/infra/samba/access", params={"share": "nope"}).status_code == 404


def test_samba_probe_lists_announced_shares_or_says_refused(client, monkeypatch):
    _server(monkeypatch, cmds={"smbclient": (0, "Disk|lab|LAC lab share\nIPC|IPC$|IPC Service (Samba 4.15)\n")}, which=("smbclient",))
    d = client.get("/api/infra/samba/probe").json()
    assert d["shares"][0] == {"type": "Disk", "name": "lab", "comment": "LAC lab share"} and d["error"] is None
    _server(monkeypatch, cmds={"smbclient": (1, "session setup failed: NT_STATUS_ACCESS_DENIED\n")}, which=("smbclient",))
    d = client.get("/api/infra/samba/probe").json()
    assert d["shares"] == [] and "NT_STATUS_ACCESS_DENIED" in d["error"]


def test_infra_status_carries_the_topology_state(client):
    """B13: the console and the topology call a service by the same state (discovery.classify), not two vocabularies."""
    inf = {s["id"]: s for s in client.get("/api/infra").json()["services"]}
    topo = {s["id"]: s["state"] for s in client.get("/api/discovery").json()["services"]}
    assert inf and all("discovered" in s for s in inf.values())
    assert {k: inf[k]["discovered"] for k in topo if k in inf} == {k: v for k, v in topo.items() if k in inf}
    one = client.get("/api/infra", params={"only": "ssh"}).json()["services"]
    assert len(one) == 1 and one[0]["discovered"] == topo["ssh"]


def test_samba_access_without_a_readable_acl_is_unknown_except_for_the_owner(client, monkeypatch, tmp_path):
    """getfacl failed (no acl package, refused): a named-user entry or a mask could change what groups and others get,
    so only the owner (whose bits no ACL changes) is judged; the rest is unknown, not computed from the mode alone."""
    d = tmp_path / "share"
    d.mkdir()
    d.chmod(0o775)
    me = __import__("pwd").getpwuid(__import__("os").getuid()).pw_name
    grp = __import__("grp").getgrgid(__import__("os").getgid()).gr_name
    tp = f"[lab]\n\tpath = {d}\n\tread only = No\n\tvalid users = {me} @{grp}\n"
    _server(monkeypatch, cmds={"testparm": (0, tp), "getfacl": (127, ""),
                               "id": lambda argv: (0, f"{__import__('os').getuid()}\n") if argv[1] == "-u" else (0, f"{grp}\n")}, which=("testparm",))
    r = client.get("/api/infra/samba/access", params={"share": "lab"}).json()
    rows = {x["principal"]: x for x in r["rows"]}
    assert r["acl"] is None and r["acl_unread"] is True
    assert rows[me]["fs"]["via"] == "owner" and rows[me]["verdict"] == "write"
    assert rows[f"@{grp}"]["fs"] is None and rows[f"@{grp}"]["verdict"] == "unknown"


def _samba_env(monkeypatch, tp, getfacl=(1, ""), tp_rc=0, ids=None):
    os_, pwd_, grp_ = __import__("os"), __import__("pwd"), __import__("grp")
    me, grp = pwd_.getpwuid(os_.getuid()).pw_name, grp_.getgrgid(os_.getgid()).gr_name
    ids = ids or {me: (str(os_.getuid()), grp)}

    def id_(argv):
        name = argv[-1]
        if name not in ids:
            return (1, "")
        return (0, ids[name][0] + "\n") if argv[1] == "-u" else (0, ids[name][1] + "\n")
    _server(monkeypatch, cmds={"testparm": (tp_rc, tp), "getfacl": getfacl, "id": id_}, which=("testparm",))
    return me, grp


def test_samba_access_follows_a_symlinked_share_path(client, monkeypatch, tmp_path):
    """path = a symlink to the folder: judge the folder (stat follows like smbd), never the link's own 0777."""
    real = tmp_path / "real"
    real.mkdir()
    real.chmod(0o700)
    link = tmp_path / "share"
    link.symlink_to(real)
    me, grp = _samba_env(monkeypatch, f"[lab]\n\tpath = {link}\n\tread only = No\n")
    r = client.get("/api/infra/samba/access", params={"share": "lab"}).json()
    rows = {x["principal"]: x for x in r["rows"]}
    assert r["mode"].endswith("700")
    assert rows["*"]["fs"] is None or rows["*"]["fs"]["read"] is False


def test_samba_access_force_user_and_unread_reasons(client, monkeypatch, tmp_path):
    """force user: the folder is accessed as that account for everyone; an unread ACL row says why, not 'no account'."""
    d = tmp_path / "share"
    d.mkdir()
    d.chmod(0o700)
    me = __import__("pwd").getpwuid(__import__("os").getuid()).pw_name
    grp = __import__("grp").getgrgid(__import__("os").getgid()).gr_name
    _samba_env(monkeypatch, f"[lab]\n\tpath = {d}\n\tread only = No\n\tvalid users = lac-test-other\n\tforce user = {me}\n",
                         getfacl=(0, "user::rwx\ngroup::---\nother::---\n"),
                         ids={me: (str(__import__("os").getuid()), grp), "lac-test-other": ("4242", "lac-test-other")})
    r = client.get("/api/infra/samba/access", params={"share": "lab"}).json()
    row = r["rows"][0]
    assert r["force_user"] == me and row["fs"]["via"].startswith("force user") and row["verdict"] == "write"
    me, grp = _samba_env(monkeypatch, f"[lab]\n\tpath = {d}\n\tvalid users = @{grp} lac-test-nobody\n")
    rows = {x["principal"]: x for x in client.get("/api/infra/samba/access", params={"share": "lab"}).json()["rows"]}
    assert rows[f"@{grp}"]["why"] == "acl_unread" and rows["lac-test-nobody"]["why"] == "no_account"


def test_samba_access_unreadable_config_is_not_404(client, monkeypatch, tmp_path):
    _samba_env(monkeypatch, "Load smb config files from /etc/samba/smb.conf\nError loading services.\n", tp_rc=1)
    r = client.get("/api/infra/samba/access", params={"share": "lab"})
    assert r.status_code == 200 and r.json()["error"] and r.json()["rows"] == []


def test_samba_probe_word_failed_in_a_comment_is_not_an_error(client, monkeypatch):
    _server(monkeypatch, cmds={"smbclient": (0, "Disk|lab|backups that failed last week\nIPC|IPC$|IPC Service\n"
                                               "SMB1 disabled -- no workgroup available\n")}, which=("smbclient",))
    assert client.get("/api/infra/samba/probe").json()["error"] is None


def test_ssh_authentication_requirements_reach_the_page(client, monkeypatch):
    _read_answers(monkeypatch, {"ssh.effective": [(0, "port 22\ngssapiauthentication yes\nhostbasedauthentication no\n"
                                                      "authenticationmethods publickey,password\n")]})
    d = client.get("/api/infra/ssh").json()
    assert d["auth_extra"] == {"gssapiauthentication": "yes", "hostbasedauthentication": "no", "authenticationmethods": "publickey,password"}


def test_ssh_login_records_are_searched_in_the_whole_boot(client, monkeypatch):
    seen = []
    _server(monkeypatch, cmds={"who": (0, ""), "journalctl": lambda argv: seen.append(argv) or (0, "")})
    _read_answers(monkeypatch, {"ssh.effective": [(0, "port 22\n")]})
    client.get("/api/infra/ssh/sessions")
    # `-n` cuts before --grep filters on systemd 249, so an old login of a running session would be "no record"
    assert seen and "-b" in seen[0] and "-n" not in seen[0]


def test_relations_say_which_part_is_unknown_instead_of_none(client, monkeypatch):
    _server(monkeypatch, cmds={"timedatectl": (1, ""), "systemctl": (0, "active\n"), "chronyc": (1, ""), "who": (0, "")},
            which=("chronyc",))
    d = client.get("/api/infra/relations").json()                  # chrony does not answer; sshd -T cannot be read
    assert d["unknown"]["time"] is True and d["unknown"]["ssh"] is True
