"""v1.1 configuration / text editor: real files, real permissions, the new attack surface.

Everything runs as the test account on files under tmp_path (and the system's own /etc files read-only). The root helper
is NOT installed for these tests (helper_path=/nonexistent): privileged saves must stop at permission_required; the helper's
own policy is exercised in test mode (LAC_HELPER_DEV_LIB, non-root) like tests/test_helper.py does.
"""
import getpass
import json
import os
import re
import sqlite3
import stat
import subprocess
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lac.core import textfile as TF
from scripts.first_setup import first_admin

ROOT = Path(__file__).resolve().parent.parent
USER = getpass.getuser()


@pytest.fixture
def client(tmp_data):
    from lac.config import load_settings
    from lac.web.app import create_app
    s = load_settings()
    s.helper_path = "/nonexistent/lac-helper"
    c = TestClient(create_app(s), base_url=f"http://127.0.0.1:{s.port}")
    assert first_admin(c, "Test-Password-1").status_code == 200
    c.lac_data = s.data_dir
    return c


def op(c, path, h=None):
    r = c.get("/api/editor/open", params={"path": str(path)}, headers=h or {})
    assert r.status_code == 200, r.text
    return r.json()


def save(c, d, content, h=None, **kw):
    body = {"args": {"path": d["path"], "content": content, "expect": d["version"], "host": d["node"]}, **kw}
    return c.post("/api/actions/file.save_text/run", json=body, headers=h or {}).json()


# ------------------------------------------------------------------ read
def test_open_vimrc_like_file_shows_real_content_and_metadata(client, tmp_path):
    f = tmp_path / ".vimrc"
    f.write_text('set number\nsyntax on\n" comment\n')
    d = op(client, f)
    assert d["error"] is None and d["content"] == f.read_text()
    assert d["stat"]["owner"] == USER and d["stat"]["mode_octal"] == format(stat.S_IMODE(f.stat().st_mode), "04o")
    assert d["access"]["mode"] == "direct" and d["mode"] == "vim" and d["eol"] == "lf" and d["encoding"] == "UTF-8"
    assert d["target"] == "local" and d["node"] == os.uname().nodename and d["remote"] is False
    assert d["version"].startswith(TF.sha256(f.read_bytes()))
    assert any("O_NOFOLLOW" in x for x in d["_source"])


def test_cli_change_is_seen_on_reopen(client, tmp_path):
    f = tmp_path / "app.yaml"
    f.write_text("a: 1\n")
    v1 = op(client, f)["version"]
    subprocess.run(["sed", "-i", "s/1/2/", str(f)], check=True)          # the student edits with the CLI
    d = op(client, f)
    assert d["content"] == "a: 2\n" and d["version"] != v1


@pytest.mark.parametrize("name,data,err", [
    ("bin.conf", b"abc\x00def", "binary"),
    ("latin1.conf", "caf\xe9\n".encode("latin-1"), "encoding"),
    ("leak.pem", b"-----BEGIN OPENSSH PRIVATE KEY-----\nAAAA\n-----END OPENSSH PRIVATE KEY-----\n", "private_key"),
])
def test_non_text_and_secret_content_is_not_returned(client, tmp_path, name, data, err):
    (tmp_path / name).write_bytes(data)
    d = op(client, tmp_path / name)
    assert d["error"] == err and "content" not in d and d["access"]["mode"] == "none"


def test_large_file_refused_without_reading(client, tmp_path):
    f = tmp_path / "big.txt"
    with open(f, "wb") as fh:
        fh.truncate(TF.MAX_BYTES + 1)
    d = op(client, f)
    assert d["error"] == "too_large" and "content" not in d


@pytest.mark.parametrize("path,reason", [("/etc/shadow", "protected"), ("/proc/self/environ", "protected"),
                                         ("/dev/zero", "protected"), ("/etc/sudoers", "protected")])
def test_protected_paths_are_never_read(client, path, reason):
    d = op(client, path)
    assert d["error"] == "protected" and d["stat"] is None and "content" not in d


@pytest.mark.parametrize("name", ["id_ed25519", ".netrc", ".git-credentials", ".env", "server.key", ".bash_history", "lac.db"])
def test_credential_like_names_are_denied(client, tmp_path, name):
    (tmp_path / name).write_text("secret=1\n")
    d = op(client, tmp_path / name)
    assert d["error"] == "protected" and "content" not in d and d["policy"]["reason"] == "credentials"


def test_lac_own_data_dir_is_denied(client):
    d = op(client, Path(client.lac_data) / "lac.db")
    assert d["error"] == "protected" and d["stat"] is None


def test_fifo_device_and_directory_are_not_opened(client, tmp_path):
    fifo = tmp_path / "pipe"
    os.mkfifo(fifo)
    done = []
    t = threading.Thread(target=lambda: done.append(op(client, fifo)))
    t.start()
    t.join(10)
    assert done and done[0]["error"] == "not_regular"          # never blocks on open()
    assert op(client, tmp_path)["error"] == "not_regular"


def test_relative_and_malformed_paths_rejected(client):
    for bad in ("etc/passwd", "../../etc/passwd", "/tmp/a\nb", ""):
        assert client.get("/api/editor/open", params={"path": bad}).status_code in (400, 422)


def test_dotdot_is_normalised_before_the_policy(client, tmp_path):
    d = op(client, f"{tmp_path}" + "/.." * 12 + "/etc/shadow")
    assert d["path"] == "/etc/shadow" and d["error"] == "protected"


def test_symlink_final_component_is_reported_not_followed(client, tmp_path):
    real = tmp_path / "real.conf"
    real.write_text("x=1\n")
    (tmp_path / "link.conf").symlink_to(real)
    d = op(client, tmp_path / "link.conf")
    assert d["error"] == "symlink" and "content" not in d and d["link"]["real"] == str(real)
    (tmp_path / "evil").symlink_to("/etc/shadow")
    d = op(client, tmp_path / "evil")
    assert d["error"] == "symlink" and "content" not in d


def test_symlink_in_parent_component_is_not_followed(client, tmp_path):
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "f.conf").write_text("a\n")
    (tmp_path / "alias").symlink_to(tmp_path / "d")
    d = op(client, tmp_path / "alias" / "f.conf")
    assert d["error"] == "symlink" and d["link"]["at"] == str(tmp_path / "alias")


def test_system_files_are_read_only_or_allow_listed(client):
    d = op(client, "/etc/hostname")
    assert d["access"]["mode"] == "read_only" and d["access"]["reason"] == "system_not_allowed" and d["content"]
    d = op(client, "/etc/fstab")
    assert d["access"]["mode"] == "read_only" and d["access"]["reason"] == "boot_risk"
    if os.path.exists("/etc/ssh/sshd_config"):
        d = op(client, "/etc/ssh/sshd_config")
        assert d["policy"]["level"] == "system_edit" and d["service"]["id"] == "ssh"
        assert d["access"]["mode"] in ("helper", "none")       # helper only; never a direct write


def test_content_is_json_not_html(client, tmp_path):
    f = tmp_path / "x.html"
    f.write_text("<script>alert(1)</script>\n")
    r = client.get("/api/editor/open", params={"path": str(f)})
    assert r.headers["content-type"].startswith("application/json") and r.headers["cache-control"] == "no-store"
    assert r.json()["content"] == "<script>alert(1)</script>\n"


# ------------------------------------------------------------------ save
def test_save_edit_cli_verifies_backup_and_metadata(client, tmp_path):
    f = tmp_path / "site.conf"
    f.write_text("server {\n  listen 80;\n}\n")
    os.chmod(f, 0o640)
    ino = f.stat().st_ino
    d = op(client, f)
    r = save(client, d, "server {\n  listen 8080;\n}\n")
    assert r["status"] == "success", r
    assert subprocess.run(["cat", str(f)], capture_output=True, text=True).stdout == "server {\n  listen 8080;\n}\n"
    assert stat.S_IMODE(f.stat().st_mode) == 0o640 and f.stat().st_ino != ino       # replaced by rename, mode kept
    assert all(c["passed"] for c in r["checks"]) and any(c["display"].startswith("sha256sum") for c in r["checks"])
    bdir = Path(client.lac_data) / "state" / "editor-backups"
    baks = list(bdir.iterdir())
    assert len(baks) == 1 and baks[0].read_text() == "server {\n  listen 80;\n}\n"
    assert stat.S_IMODE(baks[0].stat().st_mode) == 0o600 and stat.S_IMODE(bdir.stat().st_mode) == 0o700
    assert "content not recorded" in r["args"]["content"] and "8080" not in json.dumps(r)
    assert not any(p.name.startswith(".site.conf.lac-edit") for p in tmp_path.iterdir())   # no temp file left


def test_audit_never_contains_the_content(client, tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("old\n")
    marker = "lac-test-MARKER-4b1d"
    assert save(client, op(client, f), f"new {marker}\n")["status"] == "success"
    db = Path(client.lac_data) / "lac.db"
    dump = "\n".join(str(row) for row in sqlite3.connect(db).execute("SELECT * FROM audit"))
    assert "file.save_text" in dump and marker not in dump and "new " not in dump


def test_conflict_when_file_changed_after_open(client, tmp_path):
    f = tmp_path / "c.conf"
    f.write_text("v=1\n")
    d = op(client, f)
    f.write_text("v=2  # changed by the CLI\n")
    r = save(client, d, "v=3\n")
    assert r["status"] == "conflict" and f.read_text() == "v=2  # changed by the CLI\n"
    p = client.post("/api/actions/file.save_text/preview", json={"args": {"path": d["path"], "content": "v=3\n", "expect": d["version"], "host": d["node"]}}).json()
    assert p["ok"] and "content not recorded" in p["args"]["content"]


def test_preview_names_the_backup_directory_the_save_will_really_use(client, tmp_path, monkeypatch):
    """The preview runs in the app process; a save routed through the root helper backs up to the root-only directory —
    the preview must say so (seen on the VM: it showed the LAC data directory for /etc/ssh/sshd_config)."""
    import json as J
    from lac.core.actions import editor as ED
    f = tmp_path / "b.conf"
    f.write_text("a=1\n")
    d = op(client, f)
    args = {"args": {"path": d["path"], "content": "a=2\n", "expect": d["version"], "host": d["node"]}}
    own = J.dumps(client.post("/api/actions/file.save_text/preview", json=args).json())
    assert "editor-backups" in own and TF.ROOT_BACKUP_DIR not in own
    monkeypatch.setattr(ED, "_needs_root", lambda a, ctx: True)
    root = J.dumps(client.post("/api/actions/file.save_text/preview", json=args).json())
    assert TF.ROOT_BACKUP_DIR in root and "editor-backups" not in root


def test_safe_replace_detects_change_between_check_and_rename(tmp_path, monkeypatch):
    f = tmp_path / "race.conf"
    f.write_text("a\n")
    r = TF.read_local(str(f))
    ver = TF.version(r["stat"], TF.sha256(f.read_bytes()))
    real = TF._write_tmp

    def racing(*a, **kw):                          # another writer changes the file while LAC writes its temp file
        out = real(*a, **kw)
        f.write_text("other\n")
        return out
    monkeypatch.setattr(TF, "_write_tmp", racing)
    with pytest.raises(TF.EditConflict):
        TF.safe_replace(str(f), b"mine\n", ver, str(tmp_path / "bk"), root_parent=False)
    assert f.read_text() == "other\n" and not [p for p in tmp_path.iterdir() if ".lac-edit-" in p.name]


def test_crlf_bom_and_missing_final_newline_are_kept(client, tmp_path):
    f = tmp_path / "win.ini"
    f.write_bytes(b"\xef\xbb\xbf[a]\r\nx=1\r\ny=2")
    d = op(client, f)
    assert d["eol"] == "crlf" and d["bom"] and d["content"] == "[a]\nx=1\ny=2" and not d["final_newline"]
    assert save(client, d, "[a]\nx=1\ny=3")["status"] == "success"
    assert f.read_bytes() == b"\xef\xbb\xbf[a]\r\nx=1\r\ny=3"


def test_mixed_line_endings_are_read_only(client, tmp_path):
    f = tmp_path / "mixed.txt"
    f.write_bytes(b"a\r\nb\nc\n")
    d = op(client, f)
    assert d["eol"] == "mixed" and d["access"]["mode"] == "read_only"
    assert save(client, d, "a\nb\nc\nd\n")["status"] == "failed" and f.read_bytes() == b"a\r\nb\nc\n"


def test_acl_and_xattr_are_preserved(client, tmp_path):
    if not subprocess.run(["which", "setfacl"], capture_output=True).stdout:
        pytest.skip("acl tools missing")
    f = tmp_path / "acl.conf"
    f.write_text("x\n")
    if subprocess.run(["setfacl", "-m", f"u:{USER}:r", str(f)]).returncode:
        pytest.skip("file system without ACL support")
    try:
        os.setxattr(f, "user.lac-test", b"kept")
    except OSError:
        pass
    before = subprocess.run(["getfacl", "-cp", str(f)], capture_output=True, text=True).stdout
    r = save(client, op(client, f), "y\n")
    assert r["status"] == "success" and any("ACL" in c["description"] and c["passed"] for c in r["checks"])
    assert subprocess.run(["getfacl", "-cp", str(f)], capture_output=True, text=True).stdout == before
    if "user.lac-test" in os.listxattr(f):
        assert os.getxattr(f, "user.lac-test") == b"kept"


def test_hardlinked_file_is_refused(client, tmp_path):
    f = tmp_path / "h1"
    f.write_text("x\n")
    os.link(f, tmp_path / "h2")
    d = op(client, f)
    assert d["access"]["mode"] == "read_only" and d["access"]["reason"] == "hardlinks"
    assert save(client, d, "y\n")["status"] == "failed" and (tmp_path / "h2").read_text() == "x\n"


def test_symlink_swapped_in_after_open_is_refused(client, tmp_path):
    f = tmp_path / "s.conf"
    f.write_text("a\n")
    d = op(client, f)
    f.unlink()
    f.symlink_to(tmp_path / "target")
    (tmp_path / "target").write_text("victim\n")
    r = save(client, d, "pwned\n")
    assert r["status"] == "failed" and (tmp_path / "target").read_text() == "victim\n" and f.is_symlink()


def test_parent_directory_swapped_for_symlink_is_refused(tmp_path):
    d = tmp_path / "conf"
    d.mkdir()
    (d / "f").write_text("a\n")
    ver = TF.version(TF.read_local(str(d / "f"))["stat"], TF.sha256(b"a\n"))
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "f").write_text("a\n")
    d.rename(tmp_path / "conf.old")
    d.symlink_to(tmp_path / "elsewhere")
    with pytest.raises(TF.EditRefused):
        TF.safe_replace(str(d / "f"), b"b\n", ver, str(tmp_path / "bk"), root_parent=False)
    assert (tmp_path / "elsewhere" / "f").read_text() == "a\n"


def test_failed_write_keeps_original(client, tmp_path, monkeypatch):
    f = tmp_path / "keep.conf"
    f.write_text("original\n")
    ver = TF.version(TF.read_local(str(f))["stat"], TF.sha256(f.read_bytes()))

    def boom(*a, **kw):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(TF.os, "fsync", boom)
    with pytest.raises(OSError):
        TF.safe_replace(str(f), b"new\n", ver, str(tmp_path / "bk"), root_parent=False)
    assert f.read_text() == "original\n" and not [p for p in tmp_path.iterdir() if ".lac-edit-" in p.name]


def test_other_accounts_and_system_files_are_not_written(client, tmp_path):
    d = op(client, "/etc/hostname")
    r = save(client, d, d["content"] + "# x\n")
    assert r["status"] == "failed" and "read-only" in r["message"]
    if os.path.exists("/etc/ssh/sshd_config") and op(client, "/etc/ssh/sshd_config").get("content") is not None:
        d = op(client, "/etc/ssh/sshd_config")
        new = d["content"] + "# x\n"
        shown = client.post("/api/actions/file.save_text/preview", json={"args": {"path": d["path"], "content": new, "expect": d["version"], "host": d["node"]}}).json()
        r = save(client, d, new, confirm=True, confirm_text="sshd_config", seen=[g["id"] for g in shown["guards"]])
        assert r["status"] == "permission_required"          # needs the root helper; never written as the LAC account


def test_wrong_host_is_refused(client, tmp_path):
    f = tmp_path / "h.conf"
    f.write_text("a\n")
    d = dict(op(client, f), node="some-other-host")
    r = save(client, d, "b\n")
    assert r["status"] == "failed" and f.read_text() == "a\n"


def test_save_needs_csrf(client, tmp_path):
    f = tmp_path / "x.conf"
    f.write_text("a\n")
    d = op(client, f)
    r = client.post("/api/actions/file.save_text/run", headers={"X-CSRF-Token": "bad"},
                    json={"args": {"path": d["path"], "content": "b\n", "expect": d["version"], "host": d["node"]}})
    assert r.status_code == 403 and f.read_text() == "a\n"


def test_editor_needs_login(tmp_data):
    from lac.config import load_settings
    from lac.web.app import create_app
    s = load_settings()
    c = TestClient(create_app(s), base_url=f"http://127.0.0.1:{s.port}")
    assert c.get("/api/editor/open", params={"path": "/etc/hostname"}).status_code == 401
    assert c.post("/api/editor/check", json={"path": "/tmp/a.json", "content": "{}"}).status_code == 401


def test_save_does_not_touch_services(client, tmp_path):
    f = tmp_path / "nginx.conf"
    f.write_text("events {}\n")
    r = save(client, op(client, f), "events {}\nhttp {}\n")
    assert r["status"] == "success" and not any("systemctl" in s["display"] for s in r["steps"])


# ------------------------------------------------------------------ pre-save checks
def test_candidate_checks_json_yaml(client):
    ok = client.post("/api/editor/check", json={"path": "/tmp/a.json", "content": '{"a": 1}'}).json()
    bad = client.post("/api/editor/check", json={"path": "/tmp/a.json", "content": '{"a": 1,}'}).json()
    assert ok["ok"] and bad["ok"] is False and ok["scope"] == "candidate"
    y = client.post("/api/editor/check", json={"path": "/tmp/a.yaml", "content": "a: [1, 2\n"}).json()
    assert y["ok"] is False and "line" in y["output"]
    assert client.post("/api/editor/check", json={"path": "/tmp/a.yaml", "content": "a: 1\n"}).json()["ok"]
    assert client.post("/api/editor/check", json={"path": "/tmp/a.conf", "content": "x"}).json()["kind"] is None


def test_candidate_check_systemd_unit(client):
    r = client.post("/api/editor/check", json={"path": "/etc/systemd/system/lac-test.service",
                                                "content": "[Service]\nExecStart=/bin/true\nBogusKey=1\n"}).json()
    assert r["kind"] == "systemd" and r["command"].startswith("systemd-analyze verify") and "BogusKey" in r["output"]


# ------------------------------------------------------------------ root helper policy (test mode, non-root)
def _helper(payload):
    env = dict(os.environ, LAC_HELPER_DEV_LIB=str(ROOT))
    r = subprocess.run(["/usr/bin/python3", "-I", str(ROOT / "lac/helper/lac_helper.py")], input=json.dumps(payload),
                       capture_output=True, text=True, env=env, timeout=60)
    return json.loads(r.stdout)


def test_helper_refuses_files_outside_the_system_allow_list(tmp_path):
    f = tmp_path / "user.conf"
    f.write_text("a\n")
    d = TF.read_local(str(f))
    ver = TF.version(d["stat"], TF.sha256(b"a\n"))
    r = _helper({"op": "run", "action": "file.save_text", "confirm": True,
                 "args": {"path": str(f), "content": "b\n", "expect": ver, "host": os.uname().nodename}})
    assert not r["ok"] and r["status"] == "failed" and "allow-list" in r["error"] and f.read_text() == "a\n"
    r = _helper({"op": "run", "action": "file.save_text", "confirm": True,
                 "args": {"path": "/etc/shadow", "content": "x\n", "expect": "0" * 64 + ":1:1:1:1", "host": os.uname().nodename}})
    assert not r["ok"] and "protected" in r["error"]


def test_helper_requires_root_owned_parent_for_root_writes(tmp_path):
    f = tmp_path / "x"
    f.write_text("a\n")
    ver = TF.version(TF.read_local(str(f))["stat"], TF.sha256(b"a\n"))
    with pytest.raises(TF.EditRefused):
        TF.safe_replace(str(f), b"b\n", ver, str(tmp_path / "bk"), root_parent=True)
    assert f.read_text() == "a\n"


def test_policy_allow_list_is_exact():
    assert TF.classify("/etc/nginx/sites-available/default")["level"] == "system_edit"
    assert TF.classify("/etc/nginx/sites-available/default~")["level"] == "system_ro"        # editor backups are not targets
    assert TF.classify("/etc/nginx/sites-available/sub/x")["level"] == "system_ro"           # no recursion
    assert TF.classify("/etc/nginx/sites-enabled/default")["level"] == "system_ro"           # symlinks: edit the real file
    assert TF.classify("/etc/ssh/ssh_host_ed25519_key")["level"] == "deny"
    assert TF.classify("/etc/netplan/01.yaml")["reason"] == "network_rollback"
    assert TF.classify("/var/www/html/index.html")["level"] == "system_edit"
    assert TF.classify("/home/alice/.vimrc")["level"] == "normal"


# ------------------------------------------------------------------ remote target (throwaway non-root sshd on 127.0.0.1 — same machine)
from test_remote import ANSIBLE, sshd  # noqa: E402,F401  (fixture)


def _remote_server(client, sshd):
    c = client
    sid = c.post("/api/servers", json={"name": "lac-test-edit", "host": "127.0.0.1", "port": sshd["port"], "user": USER}).json()["id"]
    sshd["authorized_keys"].write_text(c.post("/api/servers/key").json()["public_key"] + "\n")
    fps = [k["fingerprint"] for k in c.post(f"/api/servers/{sid}/hostkey/scan").json()["keys"]]
    assert c.post(f"/api/servers/{sid}/hostkey/trust", json={"fingerprints": fps}).json()["ok"]
    assert c.post(f"/api/servers/{sid}/test").json()["data"]["status"] == "ok"
    return {"X-LAC-Target": str(sid)}


def test_remote_read_and_ansible_save_over_real_ssh(client, sshd, tmp_path):
    if not ANSIBLE.exists():
        pytest.skip("ansible-core not installed (.venv-ansible)")
    from lac.config import load_settings
    client.app.state.lac.inventory.ansible_bin = str(ANSIBLE)
    h = _remote_server(client, sshd)
    f = tmp_path / "remote.conf"
    f.write_text("listen 80\n")
    os.chmod(f, 0o640)
    d = op(client, f, h)
    def watch():
        result = client.post("/api/editor/watch", headers=h, json={"path": str(f)})
        assert result.status_code == 200 and "content" not in result.json()
        return result.json()["version"]
    assert watch() == d["version"]
    # End only this fixture's SSH master. The next read must reconnect with the same pinned key.
    inv = client.app.state.lac.inventory
    subprocess.run(["ssh", *inv.ssh_options(), "-O", "exit", "-p", str(sshd["port"]), "-l", USER,
                    "--", "127.0.0.1"], check=True, timeout=10)
    assert watch() == d["version"]
    assert d["remote"] and d["content"] == "listen 80\n" and d["access"]["mode"] == "remote" and d["address"].endswith(str(sshd["port"]))
    assert d["_source"] and all(x.startswith("ssh ") for x in d["_source"])
    # the real home: every run on this machine shares this folder, so look only at the backup this run's steps name (O-4)
    bdir, made = Path.home() / ".cache/lac-editor-backups", set()
    try:
        r = save(client, d, "listen 8080\n", h)
        made = {bdir / n for st in r["steps"] for n in re.findall(r"lac-editor-backups/([0-9a-f]{10}-remote\.conf-[0-9-]+-[0-9a-f]+\.bak)", st["display"])}
        assert r["status"] == "success", r
        assert f.read_text() == "listen 8080\n" and stat.S_IMODE(f.stat().st_mode) == 0o640
        assert any("ansible.builtin.copy" in s["display"] for s in r["steps"]) and all(c["passed"] for c in r["checks"]), r["checks"]
        assert r["data"]["remote"]["via"] == "ansible+ssh" and "8080" not in json.dumps(r["args"])
        assert len(made) == 1 and next(iter(made)).read_text() == "listen 80\n", [st["display"] for st in r["steps"]]
        # conflict: changed on the server after opening
        d2 = op(client, f, h)
        f.write_text("listen 81\n")
        assert save(client, d2, "listen 82\n", h)["status"] == "conflict" and f.read_text() == "listen 81\n"
        assert not list(Path(load_settings().state_dir).glob("lac-edit-*"))      # manager-side temp file removed
    finally:
        for p in made:
            p.unlink(missing_ok=True)
    # system file: read on the target, never written without its sudo
    d = op(client, "/etc/hostname", h)
    assert d["content"] and d["access"]["mode"] == "read_only"
    assert op(client, "/etc/shadow", h)["error"] == "protected"


def test_remote_save_rechecks_the_file_right_before_replacing_it(client, sshd, tmp_path, monkeypatch):
    """The version is compared when the run starts; a change on the server while the backup is made must still stop the copy."""
    if not ANSIBLE.exists():
        pytest.skip("ansible-core not installed (.venv-ansible)")
    from lac.core.actions import editor as E
    client.app.state.lac.inventory.ansible_bin = str(ANSIBLE)
    h = _remote_server(client, sshd)
    f = tmp_path / "late.conf"
    f.write_text("a = 1\n")
    d = op(client, f, h)
    real, made = E._new_bytes, []

    def racing(a, ctx):                         # runs inside the first step, after the version check
        if not made:
            made.append(1)
            f.write_text("a = 2  # changed by someone else\n")
        return real(a, ctx)
    monkeypatch.setattr(E, "_new_bytes", racing)
    r = save(client, d, "a = 3\n", h)
    assert r["status"] != "success" and f.read_text() == "a = 2  # changed by someone else\n", r
    assert "CONFLICT" in (r["message"] or ""), r["message"]          # editor.js opens the compare view on /CONFLICT/ in the message
    for b in (Path.home() / ".cache/lac-editor-backups").glob("*-late.conf-*.bak"):
        b.unlink()


# ------------------------------------------------------------------ attack surface (v1.1 security review)
def test_content_with_nul_or_oversized_is_invalid_and_file_untouched(client, tmp_path):
    f = tmp_path / "a.conf"
    f.write_text("x = 1\n")
    d = op(client, f)
    assert save(client, d, "x = 2\x00\n")["status"] == "invalid"
    assert save(client, d, "y" * (4 * 1024 * 1024 + 1))["status"] == "invalid"
    assert f.read_text() == "x = 1\n"


@pytest.mark.parametrize("path", ["relative/x", "/tmp/a\nb", "/tmp/%2e%2e/etc/shadow", "", "/" + "a" * 5000])
def test_malformed_paths_never_reach_the_filesystem(client, path):
    r = client.get("/api/editor/open", params={"path": path})
    assert r.status_code in (400, 200)
    if r.status_code == 200:
        assert r.json().get("content") is None


def test_forged_version_or_path_change_is_refused(client, tmp_path):
    f, g = tmp_path / "a.conf", tmp_path / "b.conf"
    f.write_text("a\n"); g.write_text("b\n")
    d = op(client, f)
    forged = {**d, "path": str(g)}                     # version of a.conf used to overwrite b.conf
    r = save(client, forged, "pwned\n")
    assert r["status"] in ("conflict", "failed", "invalid") and g.read_text() == "b\n"
    r = save(client, {**d, "version": "0" * 64 + ":1:1:1:1"}, "pwned\n")
    assert r["status"] in ("conflict", "failed", "invalid") and f.read_text() == "a\n"


def test_candidate_check_needs_csrf_and_login(client, tmp_path):
    tok = client.headers.pop("X-CSRF-Token")
    try:
        assert client.post("/api/editor/check", json={"path": str(tmp_path / "x.json"), "content": "{}"}).status_code == 403
    finally:
        client.headers["X-CSRF-Token"] = tok
    r = client.post("/api/editor/check", json={"path": str(tmp_path / "x.json"), "content": "{"}).json()
    assert r["kind"] == "json" and r["ok"] is False


def test_audit_row_never_holds_content_or_diff(client, tmp_path):
    import sqlite3
    f = tmp_path / "s.conf"
    f.write_text("password = old-SECRET-1\n")
    d = op(client, f)
    assert save(client, d, "password = new-SECRET-2\n")["status"] == "success"
    db = Path(client.lac_data) / "lac.db"
    dump = "\n".join(str(r) for r in sqlite3.connect(db).execute("select * from audit"))
    assert "SECRET" not in dump and "content not recorded" in dump


def test_service_check_is_offered_only_where_it_parses_the_file(client):
    """exportfs -v, timedatectl show and mariadb-admin ping do not read the edited file: they are not a syntax check of it.
    A unit that cannot reload is not offered a reload."""
    t = client.get("/api/editor/open", params={"path": "/etc/systemd/timesyncd.conf"}).json()
    assert t["service"]["id"] == "time" and t["service"]["check_action"] is None
    assert t["service"]["can_reload"].get("systemd-timesyncd.service") is False      # systemctl show -p CanReload
    s = client.get("/api/editor/open", params={"path": "/etc/ssh/sshd_config"}).json()
    assert s["service"]["check_action"] == "ssh"


def test_remote_save_prunes_old_backups_of_that_file_only(client, sshd, tmp_path):
    """B15: remote backups are named like local ones (path key, time) and those of the same file older than
    REMOTE_BACKUP_DAYS are removed after a save; other files' backups and the fresh one stay."""
    if not ANSIBLE.exists():
        pytest.skip("ansible-core not installed (.venv-ansible)")
    import hashlib
    from lac.core import textfile as TF
    client.app.state.lac.inventory.ansible_bin = str(ANSIBLE)
    h = _remote_server(client, sshd)
    f = tmp_path / "prune.conf"
    f.write_text("x = 1\n")
    old_time = time.time() - 86400 * (TF.REMOTE_BACKUP_DAYS + 100)     # a config file nobody touched for months (the usual case):
    os.utime(f, (old_time, old_time))                                 # copy keeps that mtime on the backup it makes
    bdir = Path.home() / ".cache/lac-editor-backups"
    bdir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(str(f).encode()).hexdigest()[:10]
    old_mine, old_other = bdir / f"{key}-prune.conf-20200101-000000-aaaa.bak", bdir / "0000000000-other.conf-20200101-000000-bbbb.bak"
    for p in (old_mine, old_other):
        p.write_text("old\n")
        os.utime(p, (time.time() - 86400 * (TF.REMOTE_BACKUP_DAYS + 5),) * 2)
    made = set()
    try:
        r = save(client, op(client, f, h), "x = 2\n", h)
        made = {bdir / n for st in r["steps"] for n in re.findall(r"lac-editor-backups/(" + key + r"-prune\.conf-[0-9-]+-[0-9a-f]+\.bak)", st["display"])}
        assert r["status"] == "success", r
        assert len(made) == 1 and next(iter(made)).read_text() == "x = 1\n"
        assert not old_mine.exists() and old_other.exists()
        assert any("-mtime" in st["display"] for st in r["steps"])
    finally:
        for p in made | {old_mine, old_other}:
            p.unlink(missing_ok=True)
