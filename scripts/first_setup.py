"""The first set-up and the login, for the tests and for the scripts that drive a throwaway LAC of their own. Like a real owner, they read
the one-time code from LAC's data directory; and like LAC's page, the client then sends the session's token with every request."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def setup_code(data_dir=None) -> str:
    if data_dir is None:
        from lac.config import load_settings
        data_dir = load_settings().data_dir
    return Path(data_dir, "setup-code").read_text().strip()


def _token(client, r):
    if r.status_code == 200:
        client.headers["X-CSRF-Token"] = r.json()["csrf"]
    return r


def first_admin(client, password: str, data_dir=None, username: str = "admin", **kw):
    """data_dir: where the server that `client` talks to keeps its data (default: this process's own settings)."""
    return _token(client, client.post("/api/setup", json={"username": username, "password": password, "code": setup_code(data_dir)}, **kw))


def sign_in(client, password: str, username: str = "admin", **kw):
    return _token(client, client.post("/api/login", json={"username": username, "password": password}, **kw))
