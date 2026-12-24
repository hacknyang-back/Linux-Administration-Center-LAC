"""./run.sh start, status and update believe an answer from LAC's port only when the listening socket is this account's own; a restored database brings
no logins back; the first set-up code is shown to the owner."""
import contextlib
import http.server
import importlib.util
import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("lacctl_for_ports", ROOT / "scripts/lacctl.py")
lacctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lacctl)


class Imposter(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"authenticated": False, "setup_required": False}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture
def imposter():
    srv = http.server.HTTPServer(("127.0.0.1", 0), Imposter)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_port
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def setup(tmp_data, monkeypatch):
    monkeypatch.setenv("LAC_PORT", "18999")
    monkeypatch.setattr(lacctl, "active", lambda: False)
    monkeypatch.setattr(lacctl, "unit_root", lambda: lacctl.ROOT)
    calls = []
    monkeypatch.setattr(lacctl, "systemctl", lambda *a, **k: calls.append(a[0]))
    return calls


def row(addr, port, uid, state="0A"):
    return f"   0: {addr}:{port:04X} 00000000:0000 {state} 00000000:00000000 00:00000000 00000000 {uid:5d}        0 1 1 0 100 0 0 10 0\n"


V4, ANY4, V6ANY, MAPPED = "0100007F", "00000000", "0" * 32, "0000000000000000FFFF00000100007F"


@pytest.mark.skipif(sys.byteorder != "little", reason="addresses written for a little-endian machine")
@pytest.mark.parametrize("tcp,tcp6,want", [
    ("", "", "none"), (row(V4, 18710, 4242), "", "foreign"), (row(ANY4, 18710, 4242), "", "foreign"),
    ("", row(V6ANY, 18710, 4242), "foreign"), ("", row(MAPPED, 18710, 4242), "foreign"),
    (row(V4, 18710, os.getuid()), "", "ours"), (row(V4, 18710, os.getuid()) + row(V4, 18710, 4242), "", "foreign"),
    (row(V4, 18711, 4242), "", "none"), (row(V4, 18710, 4242, "01"), "", "none"), (row("0200007F", 18710, 4242), "", "none"),
    ("", row("0" * 24 + "01000000", 18710, 4242), "none")])
def test_who_owns_the_port_is_read_from_the_kernels_list(tmp_path, tcp, tcp6, want):
    from lac import portcheck
    (tmp_path / "tcp").write_text("  sl  local_address ...\n" + tcp)
    (tmp_path / "tcp6").write_text("  sl  local_address ...\n" + tcp6)
    assert portcheck.owner(18710, str(tmp_path)) == want


def test_our_own_listener_is_recognised_in_the_real_list(imposter):
    from lac import portcheck
    assert portcheck.owner(imposter) == "ours"
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        assert portcheck.owner(s.getsockname()[1]) == "none"


def as_somebody_else(monkeypatch):
    """The listener is this test's own; the check is told that this account is another one."""
    real = os.getuid()
    monkeypatch.setattr(os, "getuid", lambda: real + 1)


def test_an_answer_from_another_accounts_program_is_not_lac(setup, imposter, monkeypatch, capsys):
    monkeypatch.setenv("LAC_PORT", str(imposter))
    assert lacctl.health(imposter) == {"authenticated": False, "setup_required": False}        # our own socket: LAC's answer
    as_somebody_else(monkeypatch)
    assert lacctl.health(imposter, wait=30) is None                                             # at once, not after 30 s
    assert lacctl.start() is False and "start" not in setup
    err = capsys.readouterr().err
    assert "로그인하지 마세요" in err and "LAC_PORT=" in err


def test_status_says_so_and_fails(setup, imposter, monkeypatch, capsys):
    monkeypatch.setenv("LAC_PORT", str(imposter))
    monkeypatch.setattr(lacctl, "run", lambda *a, **k: SimpleNamespace(returncode=1, stdout=""))
    monkeypatch.setattr(os, "execv", lambda *a: (_ for _ in ()).throw(AssertionError("status went on as if all were well")))
    as_somebody_else(monkeypatch)
    with pytest.raises(SystemExit) as e:
        lacctl.status()
    out = capsys.readouterr()
    assert e.value.code == 1 and "NOT LAC" in out.out and "answering (admin" not in out.out and "로그인하지 마세요" in out.err


def test_the_foreground_server_names_the_other_account(tmp_data, imposter, monkeypatch):
    import lac.config
    from lac.__main__ import main
    monkeypatch.setattr(lac.config, "_settings", None)
    monkeypatch.setenv("LAC_PORT", str(imposter))
    as_somebody_else(monkeypatch)
    with pytest.raises(SystemExit) as e:
        main(["serve"])
    assert "로그인하지 마세요" in str(e.value)


def test_setup_code_command(tmp_data):
    env = {**os.environ}
    cmd = [str(ROOT / "run.sh"), "setup-code"]
    out = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=30).stdout
    from scripts.first_setup import setup_code
    assert setup_code() in out
    from lac.config import load_settings
    from lac.web.auth import AuthStore
    AuthStore(load_settings().db_path).create_admin("admin", "Test-Password-1")
    out = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=30).stdout
    assert "set-admin" in out and not (load_settings().data_dir / "setup-code").exists()


def test_a_restored_database_brings_no_logins_back(setup, tmp_data):
    from lac.config import load_settings
    s = load_settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    src = tmp_data / "old"
    src.mkdir()
    with contextlib.closing(sqlite3.connect(src / "lac.db")) as c, c:
        c.execute("CREATE TABLE sessions (token_hash TEXT)")
        c.execute("CREATE TABLE admin (username TEXT)")
        c.execute("INSERT INTO sessions VALUES ('stolen')")
        c.execute("INSERT INTO admin VALUES ('admin')")
    lacctl.put_back(src / "lac.db", tmp_data / "other.db")            # what update and rollback --restore-db use
    lacctl.restore(src)
    count = lambda db, t: sqlite3.connect(db).execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    for db in (s.db_path, tmp_data / "other.db"):
        assert (count(db, "sessions"), count(db, "admin")) == (0, 1)
    assert count(src / "lac.db", "sessions") == 1                                                # the backup itself is left as it is
