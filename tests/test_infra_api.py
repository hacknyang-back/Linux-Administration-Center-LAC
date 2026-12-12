"""Infrastructure read routes (lac/web/infra_api.py): registration, ?only=, remote targets."""
import getpass

import pytest
from fastapi.testclient import TestClient

from test_remote import sshd  # noqa: F401 — fixture: a throwaway non-root sshd on 127.0.0.1

ROUTES = ["/api/infra", "/api/infra/ssh", "/api/infra/nfs", "/api/infra/samba", "/api/infra/dns", "/api/infra/dns/query",
          "/api/infra/time", "/api/infra/dhcp", "/api/infra/nginx", "/api/infra/apache", "/api/infra/mariadb",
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
