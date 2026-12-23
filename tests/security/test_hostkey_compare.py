"""The administrator compares ONE fingerprint. Only that key may be trusted: a man in the middle can pass on the server's real
ed25519 key and add an RSA key of their own."""
import base64

import pytest
from fastapi.testclient import TestClient

from lac.core.models import ExecResult


def line(kind, seed):
    return f"10.0.0.9 {kind} " + base64.b64encode(seed * 32).decode()


REAL, EVIL = line("ssh-ed25519", b"r"), line("ssh-rsa", b"e")


@pytest.fixture
def web(tmp_data, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_data))
    from lac.config import load_settings
    from lac.web.app import create_app
    s = load_settings()
    s.helper_path = "/nonexistent/lac-helper"
    app = create_app(s)
    st = app.state.lac
    scan = {"out": ""}
    real_run = st.executor.run
    monkeypatch.setattr(st.executor, "run", lambda argv, **k: ExecResult("exec", " ".join(argv), argv, 0, scan["out"])
                        if argv[0] == "ssh-keyscan" else real_run(argv, **k))
    c = TestClient(app, base_url=f"http://127.0.0.1:{s.port}")
    c.headers["X-CSRF-Token"] = c.post("/api/setup", json={"username": "admin", "password": "Test-Password-1"}).json()["csrf"]
    sid = c.post("/api/servers", json={"name": "n1", "host": "10.0.0.9", "user": "lac"}).json()["id"]
    return c, st, sid, scan


def test_only_the_compared_key_is_offered_and_trusted(web):
    c, st, sid, scan = web
    scan["out"] = f"{EVIL}\n{REAL}\n"
    keys = c.post(f"/api/servers/{sid}/hostkey/scan").json()["keys"]
    assert [k["type"] for k in keys] == ["ssh-ed25519"] and "ssh_host_ed25519_key.pub" in keys[0]["compare"]
    from lac.core.inventory import parse_keyscan
    every = [k["fingerprint"] for k in parse_keyscan(scan["out"])]
    assert c.post(f"/api/servers/{sid}/hostkey/trust", json={"fingerprints": every}).json()["trusted"] == 1
    assert "ssh-rsa" not in st.inventory.known_hosts.read_text() and "ssh-ed25519" in st.inventory.known_hosts.read_text()


def test_a_server_with_only_rsa_shows_the_rsa_command(web):
    c, _, sid, scan = web
    scan["out"] = EVIL + "\n"
    k = c.post(f"/api/servers/{sid}/hostkey/scan").json()["keys"]
    assert len(k) == 1 and "ssh_host_rsa_key.pub" in k[0]["compare"]
    assert c.post(f"/api/servers/{sid}/hostkey/trust", json={"fingerprints": [k[0]["fingerprint"]]}).json()["ok"]
