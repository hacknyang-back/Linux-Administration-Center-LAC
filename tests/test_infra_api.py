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

ROUTES = ["/api/infra", "/api/infra/ssh", "/api/infra/nfs", "/api/infra/samba", "/api/infra/dns", "/api/infra/dns/query",
          "/api/infra/dns/compare", "/api/infra/time", "/api/infra/dhcp", "/api/infra/nginx", "/api/infra/apache", "/api/infra/mariadb",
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
    _read_answers(monkeypatch, {"tomcat.read": [(0, _fx("server.xml"))]})
    d = client.get("/api/infra/tomcat").json()
    assert [c["port"] for c in d["connectors"]] == ["8080", "8443"] and d.get("error") is None
    assert "s3cret" not in json.dumps(d)                     # raw file text is never sent to the browser
    _read_answers(monkeypatch, {"tomcat.read": [(0, "<Server><broken></Server>")]})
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


def _named(monkeypatch, answers=None, checkzone_rc=0):
    """A server with BIND: named-checkconf, named-checkzone and dig answer from here (fixture data). Returns the argv log."""
    seen = []
    real_which, real_run = LocalExecutor.which, LocalExecutor.run

    def run(self, argv, **kw):
        out = {"named-checkconf": (0, ZONES), "named-checkzone": (checkzone_rc, DUMP if not checkzone_rc else "")}.get(argv[0])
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
