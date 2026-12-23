"""Sessions and the password change. While LAC is stopped another local account can listen on its port and collect the cookie an
open browser tab sends; a session must not outlive the process that issued it."""
import pytest
from fastapi.testclient import TestClient

PW = "Test-Password-1"


@pytest.fixture
def start(tmp_data, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_data))
    from lac.config import load_settings
    from lac.web.app import create_app

    def go():
        s = load_settings()
        s.helper_path = "/nonexistent/lac-helper"
        return TestClient(create_app(s), base_url=f"http://127.0.0.1:{s.port}")
    return go


def test_a_cookie_from_before_a_restart_is_refused(start):
    a = start()
    assert a.post("/api/setup", json={"username": "admin", "password": PW}).status_code == 200
    assert a.get("/api/users").status_code == 200
    b = start()
    b.cookies.update(a.cookies)
    assert b.get("/api/users").status_code == 401
    assert b.post("/api/login", json={"username": "admin", "password": PW}).status_code == 200


def test_current_password_cannot_be_guessed_without_limit(start):
    c = start()
    h = {"X-CSRF-Token": c.post("/api/setup", json={"username": "admin", "password": PW}).json()["csrf"]}
    codes = [c.post("/api/password", json={"current": f"wrong-{i}", "new": "Another-Pass-2"}, headers=h).status_code for i in range(6)]
    assert codes[:4] == [403] * 4 and codes[4:] == [429, 429]
    assert c.post("/api/password", json={"current": PW, "new": "Another-Pass-2"}, headers=h).status_code == 429
