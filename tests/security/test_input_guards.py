"""Security Assurance areas 09/10: regression tests for the findings fixed on 2026-12-11 (see docs/SECURITY_ASSURANCE_REPORT.md).

All checks are previews (validate → guards → plan); nothing is executed.
"""
import getpass
import os

import pytest

from lac.core import registry as R
from lac.core.executor import LocalExecutor
from lac.core.runner import Runner

R.load_all()
ME = getpass.getuser()


@pytest.fixture
def run():
    return Runner(LocalExecutor())


def levels(p):
    return [g["level"] for g in p.get("guards", [])]


@pytest.mark.parametrize("target", ["/etc/shadow", "/usr/local/libexec/lac/lac-helper", "/etc/passwd"])
@pytest.mark.parametrize("aid,args", [
    ("file.chmod", {"mode": "0644"}),
    ("file.chown", {"owner": ME}),
    ("file.chgrp", {"group": ME}),
    ("acl.set", {"tag": "user", "name": ME, "perms": "rw"}),
])
def test_symlink_into_protected_path_is_denied(run, tmp_path, aid, args, target):
    """SEC-01: a link in a writable folder must not hide a protected target from the guards (the root helper follows it)."""
    link = tmp_path / "innocent"
    link.symlink_to(target)
    p = run.preview(aid, {"path": str(link), **args})
    assert p["ok"] and "deny" in levels(p), (aid, target, p)


def test_symlinked_parent_dir_is_resolved_for_delete_and_rename(run, tmp_path):
    (tmp_path / "etc").symlink_to("/etc")
    for aid, args in [("file.delete", {}), ("file.rename", {"target": str(tmp_path / "x")})]:
        p = run.preview(aid, {"path": str(tmp_path / "etc" / "passwd"), **args})
        assert not p["ok"] or "deny" in levels(p) or "retype" in levels(p), (aid, p)


def test_harmless_links_still_work(run, tmp_path):
    real = tmp_path / "real.txt"
    real.write_text("x")
    (tmp_path / "ln").symlink_to(real)
    p = run.preview("file.chmod", {"path": str(tmp_path / "ln"), "mode": "0640"})
    assert p["ok"] and "deny" not in levels(p), p
    # deleting a link that POINTS at a protected file removes only the link: allowed (with the usual confirm)
    (tmp_path / "toshadow").symlink_to("/etc/shadow")
    p = run.preview("file.delete", {"path": str(tmp_path / "toshadow")})
    assert p["ok"] and "deny" not in levels(p), p


@pytest.mark.parametrize("aid,args,field", [
    ("nfs.mount", {"server": "-oexec", "export": "/srv", "mountpoint": "/mnt/lac-test"}, "server"),     # SEC-02 mount option injection
    ("nfs.mount", {"server": "--help", "export": "/srv", "mountpoint": "/mnt/lac-test"}, "server"),
    ("firewall.rule_add", {"rule": "allow", "port": "9999", "proto": "tcp", "comment": "--datadir=/tmp/x"}, "comment"),   # SEC-03 ufw scans every argv
    ("firewall.rule_add", {"rule": "allow", "port": "9999", "proto": "tcp", "comment": " -x"}, "comment"),
    ("user.create", {"username": "lac-test-zz", "comment": "a\rb"}, "comment"),         # SEC-04 control characters
    ("user.create", {"username": "lac-test-zz", "comment": "a\x1b[31mb"}, "comment"),
])
def test_argument_injection_is_refused(run, aid, args, field):
    p = run.preview(aid, args)
    assert not p["ok"] and p["field"] == field, p


def test_nfs_export_client_cannot_start_with_dash():
    from lac.core.actions import nfs
    from lac.core import validators as V
    with pytest.raises(V.ValidationError):
        nfs._clients(["-rf"], None)
    assert nfs._clients(["192.168.111.0/24", "*.lab", "*"], None) == ["192.168.111.0/24", "*.lab", "*"]


def test_valid_values_still_accepted(run):
    p = run.preview("firewall.rule_add", {"rule": "allow", "port": "9999", "proto": "tcp", "comment": "lac-test web"})
    assert p["ok"], p
    p = run.preview("nfs.mount", {"server": "192.168.111.20", "export": "/srv", "mountpoint": "/mnt/lac-test"})
    assert p["ok"] or p["field"] != "server", p


def test_outdated_helper_is_refused_but_auto_rollback_still_reverts(tmp_path):
    """SEC-05: a helper whose core version differs from the app must not run old checks as root."""
    from lac.core.audit import AuditLog

    class Ex(LocalExecutor):
        sent = []
        def helper_available(self): return True
        def helper(self, req, timeout=0):
            if req.get("op") == "ping":
                return {"ok": True, "version": "old-version"}
            Ex.sent.append(req)
            return {"ok": True, "steps_ok": True, "steps": [], "checks": []}

    r = Runner(Ex(), AuditLog(tmp_path / "a.db"), ME, str(tmp_path / "s"), None)
    args = {"path": "/etc/hostname", "mode": "0600"}          # privileged (root-owned): needs the helper; never executed here
    res = r.run("file.chmod", args, confirm=True, confirm_text="hostname", actor="t", source="web").to_dict()
    assert res["status"] == "permission_required" and "does not match" in res["message"] and not Ex.sent, res
    r.run("file.chmod", args, confirm=True, confirm_text="hostname", actor="t", source="auto-rollback")
    assert Ex.sent, "an armed auto-rollback must still be able to revert"


# ------------------------------------------------------------------ full product audit (after 5023ca9)
def _key_ctx(remote=False, in_helper=False):
    from types import SimpleNamespace as N
    from lac.core.actions import sshkeys as K
    info = N(pw_dir="/home/lac-test-k", pw_uid=4242, pw_gid=4242)
    ex = N(remote=remote, target="node1", address="u@h:22", user="u", server={"id": 1, "name": "node1", "port": 22},
           inv=N(ansible_bin="/usr/bin/ansible", inventory_file="/x/inventory.ini", ansible_cfg="/x/ansible.cfg"))
    return K, info, N(executor=ex, app_user="lac", in_helper=in_helper)


@pytest.mark.parametrize("remote", [False, True])
def test_ssh_key_changes_never_touch_the_users_files_as_root(monkeypatch, remote):
    """~USER/.ssh belongs to USER: a symlink placed there (.lac-new, .lac-bak, authorized_keys, .ssh itself) must not make
    root write, chmod or chown another file. Every step under the home directory runs as USER (runuser -u USER)."""
    import base64
    K, info, ctx = _key_ctx(remote)
    monkeypatch.setattr(K.policy, "user_info", lambda u, c: info)
    blob = base64.b64encode(b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20" + b"k" * 32).decode()
    for block in (f"ssh-ed25519 {blob} x", None):
        a = {"user": "lac-test-k", "key": f"ssh-ed25519 {blob} x", "fingerprint": K.fingerprint(blob)}
        steps = K._plan(a, ctx, block)
        assert steps and all(s.api is None for s in steps)
        for s in steps:
            argv = s.argv
            if remote:
                import json
                argv = [x["__ansible_unsafe"] for x in json.loads(s.argv[s.argv.index("-a") + 1])["argv"]]
            assert argv[:4] == ["runuser", "-u", "lac-test-k", "--"], argv
    assert K._read_plan({"user": "lac-test-k"}, ctx)[0].argv[:4] == ["runuser", "-u", "lac-test-k", "--"]


def test_ssh_key_file_script_as_the_user(tmp_path):
    """The script the key steps run as USER: makes ~/.ssh 0700 and authorized_keys 0600, keeps hand-written lines, and
    never writes through a symlink someone left at authorized_keys.lac-new."""
    import os
    import stat
    import subprocess
    import sys
    from lac.core.actions import sshkeys as K
    d, f = tmp_path / ".ssh", tmp_path / ".ssh" / "authorized_keys"
    run = lambda block, mode: subprocess.run([sys.executable, "-I", "-c", K.AS_USER, str(d), str(f), "key-a", block, mode],
                                             capture_output=True, text=True, check=True)
    run("ssh-ed25519 AAAA one", "write")
    assert stat.S_IMODE(d.stat().st_mode) == 0o700 and stat.S_IMODE(f.stat().st_mode) == 0o600
    f.write_text("ssh-rsa BBBB hand\n" + f.read_text())
    victim = tmp_path / "victim"
    victim.write_text("keep\n")
    os.symlink(victim, str(f) + ".lac-new")
    run("ssh-ed25519 AAAA two", "write")
    assert victim.read_text() == "keep\n" and not os.path.islink(f)
    assert f.read_text() == "ssh-rsa BBBB hand\n# BEGIN LAC key-a\nssh-ed25519 AAAA two\n# END LAC key-a\n"
    run("", "remove")
    assert f.read_text() == "ssh-rsa BBBB hand\n"
    nohome = tmp_path / "missing-home" / ".ssh"          # an account without a home: one clear line, no traceback
    r = subprocess.run([sys.executable, "-I", "-c", K.AS_USER, str(nohome), str(nohome / "authorized_keys"), "key-a", "x", "write"],
                       capture_output=True, text=True)
    assert r.returncode == 1 and "Traceback" not in r.stderr and "the account must own its home" in r.stderr, r.stderr


def test_chmod_guards_and_checks_look_at_what_chmod_changes(run, tmp_path):
    """chmod/chown follow a symbolic link: the SetUID guard, 'already', privilege and the stat check must use the target."""
    real = tmp_path / "real.txt"
    real.write_text("x")
    real.chmod(0o600)
    (tmp_path / "ln").symlink_to(real)
    a = R.REGISTRY["file.chmod"]
    args = a.validate({"path": str(tmp_path / "ln"), "mode": "0777"}, run.ctx())
    assert a.precheck(args, run.ctx()) is None                      # the link is 0777, the file is 0600: not "already"
    assert a.verify(args, run.ctx())[0].argv[:2] == ["stat", "-L"]
    (tmp_path / "toroot").symlink_to("/etc/hostname")
    p = run.preview("file.chmod", {"path": str(tmp_path / "toroot"), "mode": "4755"})
    assert "deny" in levels(p), p


@pytest.mark.parametrize("mode", ["2755", "3755", "6755", "4755", "g+s"])
def test_setgid_numeric_modes_are_guarded(run, mode):
    p = run.preview("file.chmod", {"path": "/etc/hostname", "mode": mode})
    assert "deny" in levels(p), (mode, p)


def test_lac_own_data_is_protected_from_file_actions(tmp_path):
    data = tmp_path / "data"
    (data / "state").mkdir(parents=True)
    db = data / "lac.db"
    db.write_text("x")
    run = Runner(LocalExecutor(), None, ME, str(data / "state"))
    for aid, args in [("file.delete", {}), ("file.chmod", {"mode": "0666"}), ("file.rename", {"target": str(tmp_path / "x")}),
                      ("acl.set", {"tag": "user", "name": ME, "perms": "rw"})]:
        p = run.preview(aid, {"path": str(db), **args})
        assert "deny" in levels(p), (aid, p)
    p = run.preview("file.save_text", {"path": str(db), "content": "y", "expect": "x"})
    assert not p["ok"] or "deny" in levels(p), p


def test_rename_guards_the_destination(run, tmp_path):
    f = tmp_path / "job"
    f.write_text("* * * * * root true\n")
    p = run.preview("file.rename", {"path": str(f), "target": "/etc/cron.d/lac-test-job"})
    assert {"retype", "deny"} & set(levels(p)), p


@pytest.mark.parametrize("fn,ok", [("safe_text", "a b"), ("gecos", "A B"), ("conn_name", "lac-test")])
def test_single_line_validators_refuse_a_trailing_newline(fn, ok):
    from lac.core import validators as V
    f = getattr(V, fn)
    call = (lambda v: f(v, "x")) if fn == "safe_text" else f
    assert call(ok) == ok
    with pytest.raises(V.ValidationError):
        call(ok + "\n")


def test_mariadb_password_sql_does_not_depend_on_sql_mode():
    """With NO_BACKSLASH_ESCAPES a backslash does not escape: the quote must be doubled, and the mode set by the script."""
    from lac.core.actions import mariadb as M
    sql = M._user_sql({"user": "lac_test", "host": "localhost", "password": "x\\' ; DROP DATABASE mysql; -- "})
    assert sql.startswith("SET SESSION sql_mode = '';\n")
    body = sql.split("IDENTIFIED BY '", 1)[1].rsplit("';", 1)[0]
    assert "'" not in body.replace("''", "")             # every quote inside the literal is doubled


def test_a_numeric_mode_on_a_folder_is_exactly_that_mode(runner, tmp_path_factory):
    """GNU chmod keeps SetUID/SetGID on a directory for a 3-4 digit mode: 'chmod 0755' on a 2755 folder leaves 2755.
    LAC shows and verifies the mode as exact, so the folder must really end up 0755."""
    d = tmp_path_factory.mktemp("work") / "lac-test-sg"    # not in the runner's data folder (LAC protects its own data)
    d.mkdir()
    d.chmod(0o2755)
    run = runner
    r = run.run("file.chmod", {"path": str(d), "mode": "0755"}, confirm=True)
    assert r.status == "success", r.to_dict()
    assert oct(d.stat().st_mode & 0o7777) == "0o755"
    d.chmod(0o2755)
    assert run.run("file.chmod", {"path": str(d), "mode": "2775"}, confirm=True).status == "success"
    assert oct(d.stat().st_mode & 0o7777) == "0o2775"


def test_audit_scrubs_a_secret_that_json_escaped(tmp_path):
    """A secret with a quote or backslash is stored escaped in the JSON columns: the escaped form is scrubbed too."""
    from lac.core.audit import AuditLog
    from lac.core.models import ActionResult
    secret = 'pa"ss\\wo\trd'
    res = ActionResult(action="x.y", title="t", status="failed", message=f"boom {secret}", args={"note": secret},
                       steps=[], checks=[])
    log = AuditLog(tmp_path / "a.db")
    log.record(res, "x", "admin", "test", [secret])
    import sqlite3
    raw = " ".join(str(v) for row in sqlite3.connect(tmp_path / "a.db").execute("SELECT * FROM audit") for v in row)
    assert 'pa\\"ss' not in raw and secret not in raw, raw          # pa\"ss = the JSON-escaped secret


def test_lac_own_data_is_protected_from_every_destination(tmp_path):
    """Backups, archives, restores, mirrors and home folders must not write into (or mirror --delete over) LAC's own data."""
    from lac.core.queries import files as QF
    data = tmp_path / "data"
    (data / "state").mkdir(parents=True)
    (data / "lac.db").write_text("x")
    src = tmp_path / "src"
    src.mkdir()
    (src / "a").write_text("a")
    run = Runner(LocalExecutor(), None, ME, str(data / "state"))
    for aid, args in [("backup.sync", {"source": str(src), "dest": str(data)}), ("backup.sync", {"source": str(src), "dest": str(tmp_path)}),
                      ("archive.create", {"sources": [str(src / "a")], "dest_dir": str(data), "name": "x", "format": "tar.gz"}),
                      ("user.create", {"username": "lac-test-own", "home": str(data / "h")})]:
        p = run.preview(aid, args)
        assert not p["ok"] or "deny" in levels(p), (aid, args, p)
    ctx = run.ctx("en")
    assert QF._perm_info(LocalExecutor(), {"path": str(data / "lac.db"), "owner": ME, "group": ME}, ME, set(), ctx=ctx)["change_direct"] is False


def test_exact_numeric_mode_warns_before_clearing_setgid_folders(runner, tmp_path_factory):
    """Numeric modes are exact (5 digits): on a shared SetGID folder tree that clears the bit, so the preview says so."""
    top = tmp_path_factory.mktemp("work") / "lac-test-share"
    (top / "sub").mkdir(parents=True)
    (top / "sub").chmod(0o2775)
    p = runner.preview("file.chmod", {"path": str(top), "mode": "0775", "recursive": True})
    assert any(g["level"] in ("warn", "confirm") and "SetGID" in g["message"] for g in p["guards"]), p["guards"]
    p = runner.preview("file.chmod", {"path": str(top / "sub"), "mode": "2775"})
    assert not any("cleared" in g["message"] for g in p.get("guards", [])), p


def test_chmod_on_a_dangling_link_is_invalid_not_a_crash(runner, tmp_path_factory):
    d = tmp_path_factory.mktemp("work")
    (d / "dangling").symlink_to(d / "missing")
    for mode in ("0644", "4755"):
        p = runner.preview("file.chmod", {"path": str(d / "dangling"), "mode": mode})
        r = runner.run("file.chmod", {"path": str(d / "dangling"), "mode": mode}, confirm=True)
        assert (not p["ok"] or any(g["level"] == "deny" for g in p["guards"])) and r.status in ("invalid", "failed", "unsupported"), (p, r.to_dict())
