"""Phase 4 remote management against a REAL OpenSSH server.

The target is a non-root sshd started on 127.0.0.1:<free port> for this test only (its own host key and
authorized_keys under tmp_path). It is the same machine, so this proves the SSH/Ansible/verification path,
not multi-machine behaviour. System SSH configuration and ~/.ssh are not touched.
"""
import getpass
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lac.core import inventory as I
from lac.core import validators as V
from scripts.first_setup import first_admin

ROOT = Path(__file__).resolve().parent.parent
ANSIBLE = ROOT / ".venv-ansible/bin/ansible"
USER = getpass.getuser()


def test_validate_server_rejects_injection_and_reserved():
    ok = I.validate_server({"name": "web-01", "host": "10.0.0.5", "user": "lac", "role": "web"})
    assert ok["port"] == 22 and ok["role"] == "WEB"
    for bad in ({"name": "local", "host": "h", "user": "u"}, {"name": "a", "host": "-oProxyCommand=x", "user": "u"},
                {"name": "a", "host": "h", "user": "-l"}, {"name": "a b", "host": "h", "user": "u"},
                {"name": "a", "host": "h", "user": "u", "port": 70000}):
        with pytest.raises(V.ValidationError):
            I.validate_server(bad)


def test_ansible_outcome_command_form():
    from lac.core.remote import ansible_outcome
    assert ansible_outcome("db | CHANGED | rc=0 >>\n")["state"] == "changed"
    o = ansible_outcome("db | FAILED | rc=1 >>\ngpasswd: permission denied\nnon-zero return code")
    assert o["state"] == "failed" and not o["changed"] and "permission denied" in o["msg"]
    assert ansible_outcome('db | SUCCESS => {"changed": false}')["changed"] is False
    o = ansible_outcome('db | FAILED! => {"changed": false, "module_stdout": "", "module_stderr": "sudo: a password is required\\n", '
                        '"msg": "MODULE FAILURE\\nSee stdout/stderr for the exact error", "rc": 1}')
    assert o["state"] == "failed" and "a password is required" in o["msg"]
    assert ansible_outcome('db | CHANGED => {\n    "changed": true\n}')["changed"] is True


def test_fingerprint_matches_ssh_keygen(tmp_path):
    k = tmp_path / "k"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(k)], check=True)
    line = k.with_suffix(".pub").read_text()
    want = subprocess.run(["ssh-keygen", "-lf", str(k.with_suffix(".pub"))], capture_output=True, text=True).stdout.split()[1]
    assert I.parse_keyscan("host " + line)[0]["fingerprint"] == want


@pytest.fixture
def sshd(tmp_path):
    if not os.path.exists("/usr/sbin/sshd"):
        pytest.skip("openssh-server not installed")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    d = tmp_path / "sshd"
    d.mkdir()
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(d / "hostkey")], check=True)
    ak = d / "authorized_keys"
    ak.touch(mode=0o600)
    (d / "config").write_text(f"Port {port}\nListenAddress 127.0.0.1\nHostKey {d / 'hostkey'}\nPidFile {d / 'pid'}\n"
                              f"AuthorizedKeysFile {ak}\nUsePAM no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n"
                              "StrictModes no\n")
    subprocess.run(["/usr/sbin/sshd", "-f", str(d / "config"), "-E", str(d / "log")], check=True)
    # ready = the pid file has the number AND the port accepts a connection (the file alone can come first: a test
    # that connects before sshd listens fails at random — one cause of the intermittent remote failures, O-4)
    for _ in range(100):
        if (d / "pid").exists() and (d / "pid").read_text().strip().isdigit():
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
                break
            except OSError:
                pass
        time.sleep(0.1)
    else:
        pytest.fail(f"temporary sshd did not start: {(d / 'log').read_text()[-300:] if (d / 'log').exists() else 'no log'}")
    yield {"port": port, "authorized_keys": ak}
    os.kill(int((d / "pid").read_text()), 15)


@pytest.fixture
def client(tmp_data):
    from lac.config import load_settings
    from lac.web.app import create_app
    s = load_settings()
    s.helper_path = "/nonexistent/lac-helper"
    s.ansible_bin = str(ANSIBLE)
    c = TestClient(create_app(s), base_url=f"http://127.0.0.1:{s.port}")
    assert first_admin(c, "Test-Password-1").status_code == 200
    return c


def test_remote_flow_over_real_ssh(client, sshd, tmp_path):
    c = client
    srv = c.post("/api/servers", json={"name": "lac-test-loop", "host": "127.0.0.1", "port": sshd["port"], "user": USER,
                                       "role": "dev"}).json()
    sid = srv["id"]
    assert srv["status"] == "new"                                   # registered != connected
    key = c.post("/api/servers/key").json()
    assert key["status"] == "success" and key["public_key"].startswith("ssh-ed25519 ")
    sshd["authorized_keys"].write_text(key["public_key"] + "\n")

    r = c.post(f"/api/servers/{sid}/test").json()                   # host key not trusted yet -> refused
    assert r["status"] == "failed" and r["data"]["status"] == "host_key_unknown"

    scan = c.post(f"/api/servers/{sid}/hostkey/scan").json()
    fps = [k["fingerprint"] for k in scan["keys"]]
    assert fps and not any(k["trusted"] for k in scan["keys"])
    assert c.post(f"/api/servers/{sid}/hostkey/trust", json={"fingerprints": ["SHA256:wrong"]}).status_code == 409
    assert c.post(f"/api/servers/{sid}/hostkey/trust", json={"fingerprints": fps}).json()["ok"]

    r = c.post(f"/api/servers/{sid}/test").json()
    assert r["data"]["status"] == "ok", r
    assert r["data"]["facts"]["info"]["hostname"] == socket.gethostname()
    assert r["data"]["become"] in ("yes", "no")
    if ANSIBLE.exists():
        assert r["data"]["ansible"] == "ok" and r["status"] == "success"
    row = c.get("/api/servers").json()["items"][0]
    assert row["status"] == "ok" and row["last_ok_at"] and row["facts"]

    h = {"X-LAC-Target": str(sid)}
    lesson = c.post("/api/academy/observe", headers=h, json={"lesson": 5, "interface": "lo"}).json()
    assert lesson["target"] == str(sid) and lesson["node"] == socket.gethostname()
    assert "127.0.0.1" in lesson["rows"]["inet · inet6"]["value"]
    assert c.get("/api/lac-test-local-only", headers=h).status_code == 409   # outside REMOTE_OK: never answered for a remote target
    assert c.get("/api/luks/dump", params={"device": "/dev/loop0"}, headers=h).json()["status"] in ("invalid", "permission_required")  # read on the target
    assert c.get("/api/servers", headers=h).status_code == 200
    assert c.get("/api/services", headers={"X-LAC-Target": "999"}).status_code == 404
    d = c.get("/api/dashboard", headers=h).json()
    assert d["latest"] is not None and any(x.startswith("ssh -p") for x in d["_source"])
    sv = c.get("/api/services", headers=h).json()
    assert sv["items"] and all(x.startswith("ssh ") for x in sv["_source"])

    # users / groups / files / processes / ports read on the target over SSH
    u = c.get("/api/users", headers=h).json()
    assert any(x["name"] == USER for x in u["users"]) and all(x.startswith("ssh ") for x in u["_source"])
    g = c.get("/api/groups", headers=h).json()
    assert g["groups"] and all(x.startswith("ssh ") for x in g["_source"])
    (tmp_path / "lac-test-f").write_text("x")
    f = c.get("/api/files", params={"path": str(tmp_path)}, headers=h).json()
    assert any(e["name"] == "lac-test-f" for e in f["entries"]) and all(x.startswith("ssh ") for x in f["_source"])
    fd = c.get("/api/files/detail", params={"path": str(tmp_path / "lac-test-f")}, headers=h).json()
    assert fd["_source"] and all(x.startswith("ssh ") for x in fd["_source"])
    procs = c.get("/api/processes", headers=h).json()
    assert any(p["comm"] == "sshd" for p in procs["items"]) and procs["_source"][0].startswith("ssh ")
    ports = c.get("/api/ports", headers=h).json()
    assert any(x["port"] == str(sshd["port"]) for x in ports["listening"])
    pv = c.post("/api/actions/storage.read_ports/preview", json={"args": {}}, headers=h).json()
    assert pv["ok"] and pv["privileged"] and "sudo -n -- ss" in pv["planned"][0]["display"]   # root read = sudo -n over SSH

    if not ANSIBLE.exists():
        return
    # group / owner previews: Ansible modules with --become, CLI equivalent from the local plan
    p = c.post("/api/actions/group.create/preview", json={"args": {"group": "lac-test-rg"}}, headers=h).json()
    assert p["ok"] and "ansible.builtin.group" in p["planned"][0]["display"] and "--become" in p["planned"][0]["display"]
    assert p["cli_equivalent"] == ["sudo groupadd -- lac-test-rg"]
    p = c.post("/api/actions/group.remove_member/preview", json={"args": {"group": "adm", "username": USER}}, headers=h).json()
    assert not p["ok"] or "ansible.builtin.command" in p["planned"][0]["display"]
    # chgrp to a group the SSH account belongs to: no sudo needed -> real success path
    mine = [x for x in subprocess.run(["id", "-nG"], capture_output=True, text=True).stdout.split() if x != USER]
    if mine:
        r = c.post("/api/actions/file.chgrp/run", json={"args": {"path": str(tmp_path / "lac-test-f"), "group": mine[0]}},
                   headers=h).json()
        assert r["status"] == "success" and r["verified"] and "--become" not in r["steps"][0]["display"], (r["message"], r["steps"][0]["stdout"][-600:], r["steps"][0]["display"])
    # kill a process the SSH account owns: ansible.builtin.command argv (no shell), verified via /proc on the target
    pid = int(subprocess.run(["sh", "-c", "sleep 300 >/dev/null 2>&1 & echo $!"], capture_output=True, text=True).stdout)
    try:      # orphaned (re-parented), so it is reaped and really leaves /proc
        body = {"args": {"pid": pid, "signal": "TERM"}}
        shown = c.post("/api/actions/process.kill/preview", json=body, headers=h).json()["guards"]
        r = c.post("/api/actions/process.kill/run", json={**body, "confirm": True, "seen": [g["id"] for g in shown]}, headers=h).json()
        assert r["status"] == "success" and r["verified"] and "ansible.builtin.command" in r["steps"][0]["display"], r
        assert not os.path.exists(f"/proc/{pid}")
    finally:
        subprocess.run(["kill", "-9", str(pid)], capture_output=True)
    path = str(tmp_path / "lac-test-remote-dir")
    p = c.post("/api/actions/file.mkdir/preview", json={"args": {"path": path}}, headers=h).json()
    assert p["ok"] and p["target"] == "lac-test-loop" and "ansible.builtin.file" in p["planned"][0]["display"]
    assert p["cli_equivalent"] == [f"mkdir -- {path}"]
    r = c.post("/api/actions/file.mkdir/run", json={"args": {"path": path}}, headers=h).json()
    assert r["status"] == "success" and r["verified"] and r["target"] == "lac-test-loop", r
    assert r["checks"][0]["display"].startswith("stat ") and os.path.isdir(path)
    r = c.post("/api/actions/file.chmod/run", json={"args": {"path": path, "mode": "0750"}}, headers=h).json()
    assert r["status"] == "success" and r["verified"] and oct(os.stat(path).st_mode & 0o777) == "0o750"
    r = c.post("/api/actions/file.chmod/run", json={"args": {"path": path, "mode": "u+x"}}, headers=h).json()
    assert r["status"] == "no_change" and r["verified"], r       # idempotent: Ansible reports changed=false
    audit = c.get("/api/audit", params={"limit": 5}).json()["items"]
    assert audit[0]["target"] == "lac-test-loop" and audit[0]["action"] == "file.chmod"
    r = c.post("/api/actions/user.password/preview", json={"args": {"username": USER, "password": "x-Secret-1"}}, headers=h).json()
    assert r["ok"] and "x-Secret-1" not in str(r)                   # remote plan: password only via a 0600 file, never shown
    r = c.post("/api/actions/user.create/preview", json={"args": {"username": "lac-test-x", "password": "x-Secret-1"}}, headers=h).json()
    assert r["ok"] and "x-Secret-1" not in str(r) and any("ansible.builtin.copy" in p["display"] for p in r["planned"])
    r = c.post("/api/actions/user.create/preview", json={"args": {"username": "lac-test-x"}}, headers=h).json()
    assert r["ok"] and "ansible.builtin.user" in r["planned"][0]["display"] and "x-Secret" not in str(r)

    if subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode != 0:
        body = {"args": {"unit": "cron.service"}}
        shown = c.post("/api/actions/service.restart/preview", json=body, headers=h).json()["guards"]
        r = c.post("/api/actions/service.restart/run", json={**body, "confirm": True, "confirm_text": "cron.service", "seen": [g["id"] for g in shown]}, headers=h).json()
        assert r["status"] == "permission_required" and "--become" in r["steps"][0]["display"], r
    shutil.rmtree(path, ignore_errors=True)


class _FakeInv:
    ansible_bin = "/usr/bin/ansible"
    inventory_file = "/x/inventory.ini"
    ansible_cfg = "/x/ansible.cfg"


class _FakeEx:
    remote = True
    target = "node1"
    address = "u@h:22"
    user = "u"
    server = {"id": 1, "name": "node1", "port": 22}
    inv = _FakeInv()


def test_remote_crontab_empty_content_removes_instead_of_hanging():
    from types import SimpleNamespace
    from lac.core.actions.scheduler import _remote_write
    ctx = SimpleNamespace(executor=_FakeEx(), app_user="u", state_dir="/x/state")
    steps = _remote_write({"user": "u"}, ctx, "")           # Ansible sends no stdin for "" -> `crontab -` would wait forever
    assert '"-r"' in steps[0].display and "stdin" not in steps[0].display
    steps = _remote_write({"user": "other"}, ctx, "* * * * * /bin/true\n")         # its lines may hold a password: sent as a 0600 file
    assert not any("/bin/true" in s.display for s in steps) and "--become" in steps[2].argv
    assert '{"__ansible_unsafe": "crontab"}, {"__ansible_unsafe": "-u"}, {"__ansible_unsafe": "other"}, {"__ansible_unsafe": "/root/lac-secret-crontab-' in steps[2].display


def test_remote_rollback_items_are_not_timed_locally(tmp_path):
    from lac.core.rollback import RollbackManager
    rb = RollbackManager(tmp_path)
    info = rb.arm_remote("abc123abc123", {"id": 7, "name": "node1"}, "lac-rollback-abc123abc123", 30, "Add UFW rule", "admin",
                         "firewall.rule_delete_spec")
    assert info["remote"] == "node1" and not rb.timers                # the target's systemd timer does the restore
    rb2 = RollbackManager(tmp_path)
    rb2.attach(runner=None)                                           # restart: remote items are not rescheduled here
    assert not rb2.timers and rb2.pending()[0]["remote"] == "node1"
    rb2.forget("abc123abc123", "kept")
    assert rb2.pending() == [] and rb2.history[-1]["status"] == "kept"


def test_rollback_routes_answer_for_unknown_id(client):
    for op in ("confirm", "revert"):
        r = client.post(f"/api/rollbacks/nope/{op}")
        assert r.status_code == 200 and r.json()["ok"] is False


def test_topology_configured_vs_tested():
    from lac.core.queries import topology as QT
    from lac.core.models import ExecResult
    srv = [{"id": 1, "name": "w1", "host": "10.0.0.1", "role": "WEB", "status": "ok"},
           {"id": 2, "name": "d1", "host": "10.0.0.3", "role": "DB", "status": "ok"},
           {"id": 3, "name": "g1", "host": "10.0.0.9", "role": "GENERAL", "status": "ok"}]
    topo = QT.configured(srv)
    assert topo["tiers"] == ["WEB", "DB"] and [(e["from"], e["to"]) for e in topo["edges"]] == [("client", 1), (1, 2)]
    assert all("state" not in e for e in topo["edges"])                  # configured only: never "ok" without a test

    class Ex:
        def which(self, name):
            return None                                   # no curl: the HTTP application check is skipped, TCP result stands

        def run(self, argv, timeout=60):
            assert argv[:4] == ["timeout", "5", "bash", "-c"] and argv[4] == QT.TCP_PROBE   # host/port only as $0/$1
            return ExecResult("exec", " ".join(argv), argv, 0 if argv[-1] == "80" else 1, "", "Connection refused")

    def ex_for(src):
        if src != "client":
            raise RuntimeError("unreachable")
        return Ex()
    out = QT.check(srv, {"DB": 3306}, ex_for)
    st = {(e["from"], e["to"]): e["state"] for e in out["edges"]}
    assert st == {("client", 1): "ok", (1, 2): "untested"}
    assert out["edges"][0]["app"]["state"] == "skip"
    out = QT.check(srv, {"WEB": 81}, lambda src: Ex())
    assert {e["state"] for e in out["edges"]} == {"fail"} and out["edges"][0]["detail"] == "Connection refused"


def test_rollback_ids_from_url_are_not_paths(tmp_path):
    from lac.core.rollback import RollbackManager
    (tmp_path / "secret.json").write_text('{"remote": {"id": 1}}')
    rb = RollbackManager(tmp_path / "rollbacks")
    assert rb.get("../secret") is None and rb.get("..") is None
    rb.forget("../secret", "kept")
    assert (tmp_path / "secret.json").exists()


def test_changed_host_key_blocks_the_connection(client, sshd, tmp_path):
    """Security Assurance area 10: a server whose host key changes after it was trusted (MITM / reinstall) is refused
    by SSH and by every remote read — no silent re-trust, no data from the impostor."""
    c = client
    sid = c.post("/api/servers", json={"name": "lac-test-mitm", "host": "127.0.0.1", "port": sshd["port"], "user": USER,
                                       "role": "dev"}).json()["id"]
    sshd["authorized_keys"].write_text(c.post("/api/servers/key").json()["public_key"] + "\n")
    fps = [k["fingerprint"] for k in c.post(f"/api/servers/{sid}/hostkey/scan").json()["keys"]]
    assert c.post(f"/api/servers/{sid}/hostkey/trust", json={"fingerprints": fps}).json()["ok"]
    assert c.post(f"/api/servers/{sid}/test").json()["data"]["status"] == "ok"

    d = sshd["authorized_keys"].parent                       # the impostor: same address/port, new host key
    pid = int((d / "pid").read_text())
    (d / "hostkey").unlink()
    (d / "hostkey.pub").unlink()
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(d / "hostkey")], check=True)
    os.kill(pid, 1)                                          # SIGHUP: sshd re-execs and loads the new key
    time.sleep(1.5)
    subprocess.run(["ssh", "-O", "exit", "-o", f"ControlPath={I.runtime_dir()}/%C", "-p", str(sshd["port"]), f"{USER}@127.0.0.1"],
                   capture_output=True)                     # drop a cached master connection so the next login is new

    r = c.post(f"/api/servers/{sid}/test").json()
    assert r["status"] == "failed" and r["data"]["status"] in ("host_key_changed", "host_key_unknown"), r
    h = {"X-LAC-Target": str(sid)}
    resp = c.get("/api/users", headers=h)
    assert resp.status_code == 502 and "users" not in resp.json(), resp.text[:200]
    scan = c.post(f"/api/servers/{sid}/hostkey/scan").json()
    assert not any(k["trusted"] for k in scan["keys"])     # the new key is not silently trusted


# ------------------------------------------------------------------ full product audit (after 5023ca9)
def _connected(c, sshd, name="lac-test-tmpl"):
    """Register the loop sshd, install the LAC key and trust its host key; returns the server id."""
    sid = c.post("/api/servers", json={"name": name, "host": "127.0.0.1", "port": sshd["port"], "user": USER, "role": "dev"}).json()["id"]
    sshd["authorized_keys"].write_text(c.post("/api/servers/key").json()["public_key"] + "\n")
    fps = [k["fingerprint"] for k in c.post(f"/api/servers/{sid}/hostkey/scan").json()["keys"]]
    assert c.post(f"/api/servers/{sid}/hostkey/trust", json={"fingerprints": fps}).json()["ok"]
    return sid


@pytest.mark.skipif(not ANSIBLE.exists(), reason="ansible not installed (./install.sh --with-ansible)")
def test_text_from_the_server_is_never_a_template_on_the_manager(client, sshd, tmp_path):
    """Ansible templates module arguments on the manager. A file name or a crontab line of a managed server must reach
    the module as the characters they are: '{{ … }}' in them is data (a lookup there would run a command on the manager)."""
    from lac.core import remote as RM
    from lac.core.runner import Runner
    c, st = client, client.app.state.lac
    sid = _connected(c, sshd)
    h = {"X-LAC-Target": str(sid)}
    odd = tmp_path / "lac-test-{{ 7*7 }}-{# x #}.txt"
    r = c.post("/api/actions/file.touch/run", json={"args": {"path": str(odd)}}, headers=h).json()
    assert r["status"] == "success", r
    assert odd.exists() and not (tmp_path / "lac-test-49-.txt").exists()

    ex = RM.SSHExecutor(st.inventory.get(sid), st.inventory, st.executor)
    ctx = Runner(ex, None, USER, str(tmp_path / "state"), None, manager=st.executor).ctx("en")
    marker = tmp_path / "lac-test-ran"
    text = "# {{ lookup('ansible.builtin.pipe', 'touch " + str(marker) + "') }}\n*/5 * * * * true {# kept #}\n"
    step = RM.command_step(ctx, ["tee", str(tmp_path / "lac-test-stdin")], stdin=text)
    done = st.executor.run(step.argv, env=step.env, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr
    assert (tmp_path / "lac-test-stdin").read_text() == text and not marker.exists()


def test_ansible_arguments_mark_every_string_as_data():
    from types import SimpleNamespace
    import json as _json
    from lac.core import remote as RM
    ctx = SimpleNamespace(executor=_FakeEx(), app_user="u")
    step = RM.ansible_step(ctx, "ansible.builtin.copy", {"dest": "/x/{{ a }}", "content": "{{ b }}", "backup": True, "mode": "0644",
                                                         "list": ["{{ c }}", 1], "nested": {"k": "{{ d }}"}})
    sent = _json.loads(step.argv[step.argv.index("-a") + 1])
    U = lambda s: {"__ansible_unsafe": s}
    assert sent == {"dest": U("/x/{{ a }}"), "content": U("{{ b }}"), "backup": True, "mode": U("0644"), "list": [U("{{ c }}"), 1], "nested": {"k": U("{{ d }}")}}


def test_remote_listing_follows_a_linked_folder_and_reads_access_in_one_call(client, sshd, tmp_path):
    """/bin, /lib … are links on Ubuntu: the remote explorer must list them, and a folder of N files must not cost 3N SSH calls."""
    from lac.core import remote as RM
    from lac.core.queries import files as QF
    st = client.app.state.lac
    sid = _connected(client, sshd, "lac-test-ls")
    d = tmp_path / "lac-test-dir"
    d.mkdir()
    for i in range(12):
        (d / f"f{i}").write_text("x")
    (d / "f0").chmod(0o000)
    (tmp_path / "lac-test-link").symlink_to(d)
    ex = RM.SSHExecutor(st.inventory.get(sid), st.inventory, st.executor)
    assert len(ex.list_dir(str(tmp_path / "lac-test-link"))) == 12
    calls = []
    real = RM.SSHExecutor.run
    RM.SSHExecutor.run = lambda self, argv, **kw: calls.append(argv) or real(self, argv, **kw)
    try:
        out = QF.listing(ex, str(d), USER, set())
    finally:
        RM.SSHExecutor.run = real
    assert len(out["entries"]) == 12 and len(calls) <= 10, len(calls)          # a few per folder, none per entry (was 3 per entry)
    e = {x["name"]: x for x in out["entries"]}
    assert e["f0"]["readable"] is False and e["f1"]["readable"] is True and e["f1"]["writable"] is True and e["f1"]["delete_direct"] is True


@pytest.mark.parametrize("rc,err", [
    (255, "Timeout, server 10.0.0.5 not responding.\r\n"), (255, "Connection to 10.0.0.5 closed by remote host.\r\n"),
    (255, "Shared connection to 10.0.0.5 closed.\r\n"), (255, "client_loop: send disconnect: Broken pipe\r\n"),
    (124, "\ntimeout after 60s")])
def test_a_broken_ssh_connection_is_not_an_empty_command_result(rc, err):
    from lac.core import remote as RM
    from lac.core.models import ExecResult
    assert RM.classify_ssh(ExecResult(kind="exec", display="x", returncode=rc, stdout="", stderr=err)) == ("timeout" if rc == 124 else "unreachable")
    assert RM.classify_ssh(ExecResult(kind="exec", display="x", returncode=124, stdout="", stderr="")) is None   # the command's own 124


def test_a_moved_server_forgets_the_old_machine(tmp_path):
    from lac.core.inventory import Inventory
    inv = Inventory(tmp_path)
    s = inv.add({"name": "lac-test-mv", "host": "192.0.2.10", "port": 22, "user": "u", "role": "dev"})
    inv.record_check(s["id"], "ok", "", "yes", "ok", {"hostname": "old-machine"})
    assert inv.get(s["id"])["facts"] and inv.get(s["id"])["last_ok_at"]
    inv.update(s["id"], {"name": "lac-test-mv", "host": "192.0.2.11", "port": 22, "user": "u", "role": "dev"})
    m = inv.get(s["id"])
    assert not m["facts"] and not m["last_ok_at"] and not m["checked_at"] and m["status"] == "new"


def test_a_refused_remote_sudo_is_never_read_as_a_result(client, sshd, tmp_path):
    """Found by comparing every console locally and over SSH (2026-12-13): on a server without passwordless sudo,
    `sudo -n nginx -T` exits 1 like a broken configuration — the check showed 'configuration error', SFTP 'off',
    the SSH ports 'none' and MariaDB 'failed'. A refused sudo is 'permission required' and the values are unknown."""
    import shutil
    if subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode == 0:
        pytest.skip("this account has passwordless sudo: no refusal to observe")
    c = client
    h = {"X-LAC-Target": str(_connected(c, sshd, "lac-test-nosudo"))}
    for path, key in (("/api/infra/nginx", "servers"), ("/api/infra/apache", "vhosts")):
        d = c.get(path, headers=h).json()
        if d["installed"]:
            assert d["check"] is None and d[key] is None and d["error"]["status"] == "permission_required", (path, d)
    s = c.get("/api/infra/ssh", headers=h).json()
    assert s["error"]["status"] == "permission_required" and s["sftp"] is None
    assert c.get("/api/infra/ssh/sessions", headers=h).json()["ports"] is None
    if shutil.which("mariadb"):
        m = c.get("/api/infra/mariadb", headers=h).json()
        assert m["error"]["status"] == "permission_required" and m["databases"] is None


@pytest.mark.parametrize("stderr,refused", [
    ("sudo: a password is required", True),
    ("sudo: a terminal is required to read the password; either use the -S option to read from standard input", True),
    ("Sorry, user guru is not allowed to execute '/usr/sbin/nginx -T' as root on fac.", True),
    ("guru is not in the sudoers file.  This incident will be reported.", True),
    ("sudo: mariadb-admin: command not found", False),                     # seen on the real node: sudo ran, the tool is missing
    ("nginx: [emerg] unknown directive \"x\" in /etc/nginx/nginx.conf:1", False),
    ("sudo: unable to resolve host web-01: Name or service not known\nnginx: [emerg] bad", False),
])
def test_only_sudos_own_refusal_counts_as_missing_permission(stderr, refused):
    from lac.core.runner import sudo_refused
    assert sudo_refused(stderr) is refused


def _ssh_with(tmp_path, answers):
    """An SSHExecutor whose local ssh process answers from a list; records every argv."""
    from lac.core.inventory import Inventory
    from lac.core.models import ExecResult
    from lac.core.remote import SSHExecutor
    inv = Inventory(tmp_path)
    srv = inv.add({"name": "lac-test-x", "host": "127.0.0.1", "port": 22, "user": "nobody", "role": "test"})
    calls = []

    class Local:
        def run(self, argv, **kw):
            calls.append(list(argv))
            rc, out = answers[min(len(calls), len(answers)) - 1]
            return ExecResult(kind="exec", display="ssh", returncode=rc, stdout=out, stderr="")
    return SSHExecutor(srv, inv, Local()), calls


def test_an_ssh_client_killed_by_sigpipe_is_retried_on_a_fresh_connection(tmp_path):
    """Seen on the real node: after a long apt run the shared connection expired just as the check attached to it; ssh died
    of SIGPIPE (-13, no output) and the installed package was reported as not installed."""
    ex, calls = _ssh_with(tmp_path, [(-13, ""), (0, "install ok installed")])
    assert ex.run(["dpkg-query", "-W", "x"]).stdout == "install ok installed"
    assert len(calls) == 2 and "ControlPath=none" in calls[1] and calls[1].index("ControlPath=none") < calls[1].index("--")
    assert "ControlPath=none" not in calls[0]


@pytest.mark.parametrize("answers", [[(-13, ""), (-13, "")], [(-9, "")], [(-13, "partial")]])
def test_a_killed_ssh_client_is_never_a_result(tmp_path, answers):
    from lac.core.remote import RemoteError
    ex, calls = _ssh_with(tmp_path, answers)
    with pytest.raises(RemoteError) as e:
        ex.run(["id"])
    assert e.value.kind == "ssh_error"
