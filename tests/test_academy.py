"""Academy regressions. A fake executor checks edge cases and a temporary file checks the real editor reader."""
import re
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from lac.config import load_settings
from lac.core.models import ExecResult
from lac.web.academy import Observation, observe
from lac.web.app import create_app
from scripts.first_setup import first_admin


class Replay:
    target = "DB-A"

    def __init__(self, unstable=False):
        self.calls = []
        self.unstable = unstable

    def run(self, args, **kw):
        self.calls.append(args)
        rc, out = 0, ""
        if args[0] == "cat":
            out = "boot"
        elif args[0] == "uname":
            out = self.target
        elif args[0] == "date":
            out = "1234567890.123456 +0900"
        elif args[0] == "systemctl":
            if "show" in args:
                pid = "55" if self.unstable and self.calls.count(args) == 2 else "41"
                out = "Id=nginx.service\nMainPID=" + pid + "\nActiveState=active\nInvocationID=" + "0" * 32
            else:
                rc, out = 1, "masked" if "is-enabled" in args else ""
        elif args[0] == "ps":
            out = "41 1 S nginx\n42 41 S worker\n43 1 R other"
        elif args[0] == "ss":
            out = "tcp LISTEN 0 5 127.0.0.1:80 0.0.0.0:*"
        elif args[0] == "curl":
            out = "404" if args[-1].endswith("/lesson") else "200"
        elif args[0] == "journalctl":
            rc = 1
        return ExecResult(kind="exec", display="", returncode=rc, stdout=out)


def test_service_scope_and_unknowns():
    ex = Replay()
    data = observe(ex, "8", Observation(lesson=1, probe=True, route="/lesson"), None)
    r = data["rows"]
    assert data["target"] == "8" and data["node"] == "DB-A" and data["epoch"] == 1234567890
    assert r["is-enabled"]["value"] == "masked" and r["is-enabled"]["exit"] == 1
    assert r["is-active"]["value"] is None and r["InvocationID"]["value"] is None
    assert r["journal UTC"]["value"] is None and r["journal UTC"]["exit"] == 1
    assert r["GET /lesson"]["value"] == "404" and r["GET /"]["value"] == "200"
    assert "42 41" in r["PID PPID STAT COMM"]["value"] and "other" not in r["PID PPID STAT COMM"]["value"]
    assert r["TCP LISTEN"]["value"] == "127.0.0.1:80 · PID ?"
    assert all(a[0] not in ("sudo", "sh") for a in ex.calls)
    for a in ex.calls:
        if a[0] == "curl":
            assert a[1] == "-q" and "-L" not in a and a[-1].startswith("http://127.0.0.1:80/")


def test_changed_during_collection_cannot_be_compared():
    assert observe(Replay(True), "1", Observation(lesson=4), None) == {"unstable": True, "target": "1"}


def test_explicit_probe_and_audit_scope():
    ex = Replay()
    observe(ex, "2", Observation(lesson=9), None)
    assert all(a[0] != "curl" for a in ex.calls)
    calls = []
    r = observe(ex, "2", Observation(lesson=8, since=123), SimpleNamespace(query=lambda **kw: calls.append(kw) or []))
    assert "@123" in r["rows"]["journal UTC"]["command"]
    assert calls == [{"target": "DB-A", "limit": 12}] and r["rows"]["LAC"]["value"] == ""


@pytest.fixture
def client(tmp_data):
    s = load_settings()
    s.helper_path = "/nonexistent/lac-helper"
    c = TestClient(create_app(s), base_url=f"http://127.0.0.1:{s.port}")
    assert first_admin(c, "Test-Password-1").status_code == 200
    return c


def test_probe_scope_and_paths(client):
    for bad in [{"port": 0}, {"route": "//external"}, {"route": "/../x"}, {"route": "/a?x"},
                {"destination": "host"}, {"unit": "-a"}, {"name": "@example.org"}, {"path": "relative"},
                {"interface": "-h"}, {"lesson": 10}, {"argv": ["id"]}]:
        assert client.post("/api/academy/observe", json={"lesson": 1, **bad}).status_code in (400, 422)
    assert client.post("/api/academy/observe", json={"lesson": 1}, headers={"X-LAC-Target": "9999"}).status_code == 404
    for doc in ("STATUS.md", "tests/browser.js", "not-present.js"):
        assert client.get("/academy/" + doc).status_code == 404
    for lesson in ("index", "storage", "permissions", "processes", "network", "routes", "names", "logs", "incident"):
        r = client.get("/academy/" + lesson + ".html")
        assert r.status_code == 200
        for asset in re.findall(r'(?:src|href)="([a-z.-]+\.(?:js|css|svg))"', r.text):
            assert client.get("/academy/" + asset).status_code == 200


def test_watch_replacement_delete_recreate_and_policy(client, tmp_path):
    f = tmp_path / "lac-test-note"
    def watch():
        result = client.post("/api/editor/watch", json={"path": str(f)}).json()
        assert "content" not in result
        return result.get("version")
    f.write_text("one")
    a = watch()
    other = tmp_path / "lac-test-temp"
    other.write_text("two")
    other.replace(f)
    b = watch()
    assert a and b and a != b
    f.unlink()
    assert watch() is None
    f.write_text("three")
    assert watch() not in (None, a, b)
    assert client.post("/api/editor/watch", json={"path": "/etc/shadow"}).status_code == 403
