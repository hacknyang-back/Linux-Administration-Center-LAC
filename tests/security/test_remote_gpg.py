"""GPG on a managed server works in folders that others may be able to change. It must not reach further than the account LAC logs in
with: no step as root, no writing through a link, nothing unfinished where others can swap or read it."""
import getpass
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from lac.core import policy
from lac.core import registry as R
from lac.core import remote as RM
from lac.core.executor import LocalExecutor
from lac.core.runner import Runner
from test_remote import ANSIBLE, _connected, client, sshd  # noqa: F401 (fixtures)

PW = "abc 'x\" 12345"
USER = getpass.getuser()
pytestmark = pytest.mark.skipif(not shutil.which("gpg"), reason="gpg not installed")
needs_acl = pytest.mark.skipif(not shutil.which("setfacl"), reason="setfacl not installed (package acl)")
real_ssh = pytest.mark.skipif(not ANSIBLE.exists(), reason="ansible not installed (./install.sh --with-ansible)")


@pytest.fixture(autouse=True)
def umask():
    old = os.umask(0o022)
    yield
    os.umask(old)


class Recorder(LocalExecutor):
    """The manager: runs the steps and keeps the command lines; `before` is called with each of them."""
    def __init__(self):
        super().__init__("/nonexistent")
        self.lines, self.before = [], lambda line: None

    def run(self, argv, **k):
        if argv[0] == str(ANSIBLE):
            line = json.dumps(argv)
            self.lines.append(line)
            self.before(line)
        return super().run(argv, **k)


@pytest.fixture
def remote(client, sshd, tmp_path):  # noqa: F811
    """Runner for a server reached over real SSH and Ansible (a throwaway sshd of this account, which has no sudo)."""
    st = client.app.state.lac
    sid = _connected(client, sshd)
    manager = Recorder()
    ex = RM.SSHExecutor(st.inventory.get(sid), st.inventory, st.executor)
    src, dest = tmp_path / "src", tmp_path / "dest"
    (src / "folder" / "deep").mkdir(parents=True)
    (src / "a.txt").write_text("TOP-SECRET a")
    (src / "folder" / "deep" / "x").write_text("TOP-SECRET x")
    dest.mkdir()
    return Runner(ex, None, USER, str(tmp_path / "lac-data" / "state"), None, manager), manager, src, dest


BEFORE = set(os.listdir("/var/tmp"))


def leftovers(tmp_path):
    found = [os.path.join(d, n) for d, dirs, files in os.walk(tmp_path) for n in dirs + files if n.startswith((".lac-tmp-", "lac-secret-"))]
    return found + [n for n in set(os.listdir("/var/tmp")) - BEFORE if n.startswith(".lac-tmp-") and os.lstat(f"/var/tmp/{n}").st_uid == os.getuid()]


# ------------------------------------------------------------------ over real SSH and Ansible
@real_ssh
def test_round_trip_without_root(remote, tmp_path):
    run, manager, src, dest = remote
    r = run.run("gpg.encrypt", {"sources": [str(src / "a.txt"), str(src / "folder")], "dest_dir": str(dest), "passphrase": PW})
    assert r.status == "success", (r.message, [s.stdout + s.stderr for s in r.steps])
    assert not r.privileged and not any("--become" in x or "chown" in x or "/root" in x for x in manager.lines)
    assert sorted(p.name for p in dest.iterdir()) == ["a.txt.gpg", "folder.tar.gpg"] and leftovers(tmp_path) == []
    out = tmp_path / "out"
    out.mkdir()
    for name in ("a.txt.gpg", "folder.tar.gpg"):
        r = run.run("gpg.decrypt", {"source": str(dest / name), "dest_dir": str(out), "passphrase": PW}, confirm=True)
        assert r.status == "success", (r.message, [s.stdout + s.stderr for s in r.steps])
    assert (out / "a.txt").read_text() == "TOP-SECRET a" and (out / "folder" / "deep" / "x").read_text() == "TOP-SECRET x"
    assert sorted(p.name for p in out.iterdir()) == ["a.txt", "folder"] and leftovers(tmp_path) == []
    assert not any("12345" in x for x in manager.lines)


@real_ssh
def test_link_that_appears_during_the_run_is_replaced_not_followed(remote, tmp_path):
    run, manager, src, dest = remote
    other = tmp_path / "other"
    other.write_text("must stay")
    for action, args, out in (("gpg.encrypt", {"sources": [str(src / "a.txt")]}, dest / "a.txt.gpg"),
                              ("gpg.decrypt", {"source": str(tmp_path / "in" / "b.txt.gpg")}, dest / "b.txt")):
        def plant(line, out=out):
            if "symmetric" in line or '"-d"' in line.replace("\\", "") and not out.is_symlink():
                out.symlink_to(other)
        if action == "gpg.decrypt":
            (tmp_path / "in").mkdir()
            shutil.move(dest / "a.txt.gpg", tmp_path / "in" / "b.txt.gpg")
        manager.before = plant
        r = run.run(action, {**args, "dest_dir": str(dest), "passphrase": PW})
        assert r.status == "success", (r.message, [s.stdout + s.stderr for s in r.steps])
        assert other.read_text() == "must stay" and stat.S_ISREG(os.lstat(out).st_mode)
    assert (dest / "b.txt").read_text() == "TOP-SECRET a"


@real_ssh
def test_failed_run_leaves_nothing_behind(remote, tmp_path):
    run, manager, src, dest = remote
    r = run.run("gpg.encrypt", {"sources": [str(src / "folder")], "dest_dir": str(dest), "passphrase": PW})
    assert r.status == "success"
    out = tmp_path / "out"
    out.mkdir()
    r = run.run("gpg.decrypt", {"source": str(dest / "folder.tar.gpg"), "dest_dir": str(out), "passphrase": PW + "x"}, confirm=True)
    assert r.status == "failed" and list(out.iterdir()) == [] and leftovers(tmp_path) == []
    (dest / "a.txt.gpg" / "x").mkdir(parents=True)          # the finished file cannot be put in place
    r = run.run("gpg.encrypt", {"sources": [str(src / "a.txt")], "dest_dir": str(dest), "passphrase": PW}, confirm=True)
    assert r.status == "failed" and leftovers(tmp_path) == [] and os.listdir(dest / "a.txt.gpg") == ["x"]


class PlanOnly(LocalExecutor):
    """This machine, presented as a managed server: enough to build a remote plan without SSH or Ansible."""
    remote, target, address, user = True, "s1", "amy@10.0.0.1", USER
    inv = type("Inv", (), {"ansible_bin": "ansible", "inventory_file": "/i", "ansible_cfg": "/c"})


@pytest.mark.parametrize("mode", [0o755, 0o777])
def test_no_step_of_a_remote_plan_uses_root(tmp_path, mode):
    R.load_all()
    d, dest = tmp_path / "d", tmp_path / "dest"
    d.mkdir()
    dest.mkdir()
    dest.chmod(mode)
    ctx = R.Context(executor=PlanOnly("/nonexistent"), app_user=USER, state_dir=str(tmp_path / "lac-data" / "state"))
    common = {"dest_dir": str(dest), "passphrase": PW}
    for action, args in (("gpg.encrypt", {"sources": [str(d)], "cipher": "AES256", "armor": False}),
                         ("gpg.decrypt", {"source": str(tmp_path / "x.gpg"), "extract_tar": True}),
                         ("gpg.decrypt", {"source": str(tmp_path / "x.tar.gpg"), "extract_tar": True})):
        act, a = R.get(action), {**common, **args}
        lines = [" ".join(s.argv or [s.api_label]) for s in act.remote(a, ctx) + act.undo(a, ctx)]
        assert lines and not [x for x in lines if "--become" in x or "/root" in x or "chown" in x]


# ------------------------------------------------------------------ local, same rules
@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    ex = Recorder()
    src, dest = tmp_path / "a.txt", tmp_path / "dest"
    src.write_text("TOP-SECRET a")
    dest.mkdir()
    return Runner(ex, None, USER, str(tmp_path / "lac-data" / "state")), ex, src, dest


def test_output_that_is_a_link_is_refused(local, tmp_path):
    run, ex, src, dest = local
    other = tmp_path / "other"
    other.write_text("must stay")
    (dest / "a.txt.gpg").symlink_to(other)
    r = run.run("gpg.encrypt", {"sources": [str(src)], "dest_dir": str(dest), "passphrase": PW}, confirm=True)
    assert r.status == "failed" and str(other) in r.message and other.read_text() == "must stay" and not r.steps
    (dest / "a.txt.gpg").unlink()
    assert run.run("gpg.encrypt", {"sources": [str(src)], "dest_dir": str(dest), "passphrase": PW}).status == "success"
    out = tmp_path / "out"
    out.mkdir()
    (out / "a.txt").symlink_to(tmp_path / "missing")
    r = run.run("gpg.decrypt", {"source": str(dest / "a.txt.gpg"), "dest_dir": str(out), "passphrase": PW}, confirm=True)
    assert r.status == "failed" and not (tmp_path / "missing").exists() and not r.steps


def test_folder_that_others_can_change(local, tmp_path):
    """Nothing unfinished in it, the finished file replaces what is there, and it gets the group of the folder."""
    run, ex, src, dest = local
    folder = tmp_path / "folder"
    folder.mkdir()
    (folder / "x").write_text("TOP-SECRET x")
    dest.chmod(0o777)
    seen = []
    real = LocalExecutor.run
    ex.run = lambda argv, **k: (seen.append(argv), real(ex, argv, **k), seen.append(os.listdir(dest)))[1]
    for source, name in ((src, "a.txt"), (folder, "folder.tar")):
        r = run.run("gpg.encrypt", {"sources": [str(source)], "dest_dir": str(dest), "passphrase": PW})
        assert r.status == "success", (r.message, [s.stderr for s in r.steps], [c.output for c in r.checks])
    assert not any(n.startswith(".lac") for x in seen for n in x if not n.startswith("/"))
    assert [a for a in seen if a[:1] == ["cp"] and "--remove-destination" in a and "-T" in a]
    dest2 = tmp_path / "dest2"
    dest2.mkdir()
    dest2.chmod(0o777)
    r = run.run("gpg.decrypt", {"source": str(dest / "a.txt.gpg"), "dest_dir": str(dest2), "passphrase": PW})
    assert r.status == "success" and (dest2 / "a.txt").read_text() == "TOP-SECRET a"
    assert os.listdir(dest2) == ["a.txt"] and leftovers(tmp_path) == []


def test_unshared_folder_keeps_the_simple_command(local):
    """What the screen teaches stays one gpg command where nobody else can interfere."""
    run, ex, src, dest = local
    p = run.preview("gpg.encrypt", {"sources": [str(src)], "dest_dir": str(dest), "passphrase": PW})
    assert p["ok"] and [s["display"].split()[0] for s in p["planned"]] == ["gpg"] and f"-o {dest}/a.txt.gpg" in p["planned"][0]["display"]


def argvs(preview):
    return [s["display"] for s in preview["planned"]]


@pytest.mark.parametrize("mode", [0o777, 0o1777])
def test_gpg_never_opens_its_output_where_others_can_create_names(local, mode):
    """Sticky too: they cannot replace the file there, but they can put a link in its place before it exists."""
    run, ex, src, dest = local
    dest.chmod(mode)
    lines = argvs(run.preview("gpg.encrypt", {"sources": [str(src)], "dest_dir": str(dest), "passphrase": PW}))
    gpg = next(x for x in lines if x.startswith("gpg"))
    assert "/.lac-tmp-" in gpg.split(" -o ")[1].split()[0], lines


def test_commands_use_the_folder_behind_the_link(local, tmp_path):
    """The folder that was checked is the one that is used, wherever a link on the way points a moment later."""
    run, ex, src, dest = local
    link = tmp_path / "link"
    link.symlink_to(dest)
    for action, args in (("gpg.encrypt", {"sources": [str(src)]}), ("gpg.decrypt", {"source": str(tmp_path / "x.gpg")})):
        (tmp_path / "x.gpg").write_text("x")
        p = run.preview(action, {**args, "dest_dir": str(link), "passphrase": PW})
        assert p["ok"] and any(str(dest) in x for x in argvs(p)) and not any(str(link) in x for x in argvs(p))


@pytest.mark.parametrize("mode", [0o755, 0o777, 0o1777])
def test_replaced_file_keeps_its_mode(local, mode):
    run, ex, src, dest = local
    dest.chmod(mode)
    args = {"sources": [str(src)], "dest_dir": str(dest), "passphrase": PW}
    out = dest / "a.txt.gpg"
    assert run.run("gpg.encrypt", args).status == "success" and stat.S_IMODE(out.stat().st_mode) == 0o644
    out.chmod(0o600)
    r = run.run("gpg.encrypt", args, confirm=True)
    assert r.status == "success" and stat.S_IMODE(out.stat().st_mode) == 0o600, [s.display for s in r.steps]


@real_ssh
def test_replaced_file_keeps_its_mode_on_a_server(remote):
    run, manager, src, dest = remote
    for mode in (0o755, 0o777):
        dest.chmod(mode)
        (dest / "a.txt.gpg").write_text("old")
        (dest / "a.txt.gpg").chmod(0o600)
        r = run.run("gpg.encrypt", {"sources": [str(src / "a.txt")], "dest_dir": str(dest), "passphrase": PW}, confirm=True)
        assert r.status == "success" and stat.S_IMODE((dest / "a.txt.gpg").stat().st_mode) == 0o600, [s.display for s in r.steps]


@needs_acl
@pytest.mark.parametrize("right", ["r--", "rw-"])
@pytest.mark.parametrize("mode", [0o755, 0o777])
def test_new_file_gets_the_default_acl_of_the_folder(local, mode, right):
    run, ex, src, dest = local
    dest.chmod(mode)
    subprocess.run(["setfacl", "-d", "-m", f"u:nobody:{right}", dest], check=True)
    args = {"sources": [str(src)], "dest_dir": str(dest), "passphrase": PW}
    for again in (False, True):
        r = run.run("gpg.encrypt", args, confirm=again)
        assert r.status == "success", (r.message, [s.stderr for s in r.steps])
        acl = subprocess.run(["getfacl", "-cp", dest / "a.txt.gpg"], capture_output=True, text=True).stdout
        assert f"user:nobody:{right}\n" in acl, acl          # with nothing behind it: the mask leaves it as it is


def test_result_folder_inside_the_source_is_refused(local, tmp_path):
    """The archive would contain the private folder of the run, on a server with the passphrase file in it."""
    run, ex, src, dest = local
    folder = tmp_path / "folder"
    (folder / "sub").mkdir(parents=True)
    link = tmp_path / "link"
    link.symlink_to(folder / "sub")
    for inside in (folder, folder / "sub", link):
        r = run.run("gpg.encrypt", {"sources": [str(folder)], "dest_dir": str(inside), "passphrase": PW}, confirm=True)
        assert r.status == "failed" and str(folder) in r.message and not r.steps
    assert run.run("gpg.encrypt", {"sources": [str(folder)], "dest_dir": str(tmp_path), "passphrase": PW}).status == "success"


def test_unreadable_encrypted_file_is_named_before_anything_runs(local, tmp_path):
    if os.getuid() == 0:
        pytest.skip("root reads everything")
    run, ex, src, dest = local
    f = tmp_path / "x.gpg"
    f.write_text("x")
    f.chmod(0)
    r = run.run("gpg.decrypt", {"source": str(f), "dest_dir": str(dest), "passphrase": PW})
    assert r.status == "invalid" and "not readable" in r.message


# ------------------------------------------------------------------ who can change a folder
class Tree:
    """path -> (owner, group, mode)"""
    gids = {"root": 0, "amy": 1000, "bob": 1001, "class": 2000}

    def __init__(self, tree, members="", passwd="amy:x:1000:1000::/home/amy:/bin/bash\nbob:x:1001:1001::/home/bob:/bin/bash\n", acl=""):
        self.tree, self.members, self.passwd, self.acl = tree, members, passwd, acl

    def realpath(self, p):
        return p

    def stat(self, p, follow=False):
        o, g, m = self.tree[p]
        return {"owner": o, "group": g, "mode_octal": m, "gid": self.gids[g]}

    def run(self, argv, **k):
        out = {"getent group": f"{argv[-1]}:x:1000:{self.members}\n", "getent passwd": self.passwd,
               "getfacl": f"user::rwx\ngroup::rwx\n{self.acl}mask::rwx\nother::r-x\n"}
        text = next(v for k, v in out.items() if " ".join(argv).startswith(k))
        return type("Ran", (), {"stdout": text or "", "returncode": 0 if text is not None and self.acl is not None else 1})


BASE = {"/": ("root", "root", "0755"), "/home": ("root", "root", "0755"), "/tmp": ("root", "root", "1777"), "/home/amy": ("amy", "amy", "0750")}


@pytest.mark.parametrize("path,extra,account,answer", [
    ("/home/amy", {}, "amy", None),
    ("/home/amy", {}, "bob", "/home/amy"),                                                  # somebody else's folder
    ("/home/amy", {}, "root", "/home/amy"),
    ("/tmp", {}, "amy", None),                                                              # sticky
    ("/tmp/x", {"/tmp/x": ("amy", "amy", "0755")}, "amy", None),
    ("/tmp/x", {"/tmp/x": ("bob", "bob", "0777")}, "amy", "/tmp/x"),
    ("/home/amy/s", {"/home/amy/s": ("amy", "amy", "0777")}, "amy", "/home/amy/s"),
    ("/home/amy/s", {"/home/amy/s": ("amy", "amy", "0775")}, "amy", None),                  # umask 002: the account's own group
    ("/home/amy/s", {"/home/amy/s": ("amy", "class", "2775")}, "amy", "/home/amy/s"),
    ("/d/e", {"/d": ("bob", "bob", "0755"), "/d/e": ("amy", "amy", "0700")}, "amy", "/d"),    # a parent is enough
])
def test_changed_by_others(path, extra, account, answer):
    assert policy.changed_by_others(Tree({**BASE, **extra}), path, account) == answer


def test_own_group_with_other_members_is_shared():
    t = {**BASE, "/home/amy/s": ("amy", "amy", "0775")}
    assert policy.changed_by_others(Tree(t, "amy"), "/home/amy/s", "amy") is None
    assert policy.changed_by_others(Tree(t, "amy,bob"), "/home/amy/s", "amy") == "/home/amy/s"


def test_own_group_that_is_the_primary_group_of_others_is_shared():
    """`getent group` does not list them: only the passwd line has it."""
    t = {**BASE, "/home/amy/s": ("amy", "amy", "0775")}
    passwd = "amy:x:1000:1000::/home/amy:/bin/bash\nbob:x:1001:1000::/home/bob:/bin/bash\n"
    assert policy.changed_by_others(Tree(t, passwd=passwd), "/home/amy/s", "amy") == "/home/amy/s"
    assert policy.changed_by_others(Tree({**t, "/home/amy/s": ("amy", "amy", "0755")}, passwd=passwd), "/home/amy/s", "amy") is None


@pytest.mark.parametrize("acl,shared", [("user:bob:rwx\n", True), ("group:class:-wx\n", True), ("user:bob:r-x\n", False), ("user:amy:rwx\n", False),
                                        (None, True)])       # None: getfacl fails, so nothing is known
def test_named_acl_entries_count(acl, shared):
    t = {**BASE, "/home/amy/s": ("amy", "amy", "0775")}
    assert policy.changed_by_others(Tree(t, acl=acl), "/home/amy/s", "amy") == ("/home/amy/s" if shared else None)


def test_sticky_folder_is_open_but_not_changeable():
    ex = Tree(BASE)
    assert policy.changed_by_others(ex, "/tmp", "amy") is None and policy.open_to_others(ex, "/tmp", "amy")
    assert not policy.open_to_others(ex, "/home/amy", "amy")


@needs_acl
def test_acl_of_a_real_folder(tmp_path):
    ex, d = LocalExecutor("/nonexistent"), tmp_path / "d"
    d.mkdir()
    subprocess.run(["setfacl", "-m", "u:nobody:r-x", d], check=True)
    assert policy.changed_by_others(ex, str(d), USER) is None
    subprocess.run(["setfacl", "-m", "u:nobody:rwx", d], check=True)
    assert policy.changed_by_others(ex, str(d), USER) == str(d)
    subprocess.run(["setfacl", "-m", "m::r-x", d], check=True)          # the mask takes the write permission away
    assert policy.changed_by_others(ex, str(d), USER) is None


def test_changed_by_others_on_this_machine(tmp_path):
    ex, d = LocalExecutor("/nonexistent"), tmp_path / "d"
    d.mkdir()
    assert policy.changed_by_others(ex, str(d), USER) is None
    link = tmp_path / "link"
    link.symlink_to(d)
    d.chmod(0o777)
    assert policy.changed_by_others(ex, str(link), USER) == str(d)          # the folder behind the link counts


# ------------------------------------------------------------------ swap: root works by path, now and at every boot
@pytest.fixture
def outside_tmp():
    """A folder that is not below /tmp, where LAC never makes a swap file."""
    d = Path(tempfile.mkdtemp(prefix="lac-test-", dir="/var/tmp"))
    yield d
    shutil.rmtree(d)


def test_swap_file_only_where_nobody_can_replace_it(outside_tmp):
    R.load_all()
    tmp_path = outside_tmp
    ex, act = LocalExecutor("/nonexistent"), R.get("swap.file_create")
    d = tmp_path / "d"
    d.mkdir()
    args, ctx = {"path": str(d / "lac-swap"), "size_mb": 16, "persist": True}, R.Context(executor=ex, app_user=USER)
    assert [g.level for g in act.all_guards(args, ctx)] == ["confirm"]
    d.chmod(0o777)
    guards = act.all_guards(args, ctx)
    assert [g.level for g in guards] == ["deny"] and str(d) in guards[0].message["ko"] and str(d) in guards[0].message["en"]
    d.chmod(0o1777)                                                                  # like /var/tmp: root would open what others created there
    assert [g.level for g in act.all_guards(args, ctx)] == ["deny"]
    link = tmp_path / "link"
    link.symlink_to(d)
    assert act.validate({**args, "path": str(link / "lac-swap")}, ctx)["path"] == str(d / "lac-swap")
    assert "confirm" in [g.level for g in act.all_guards({**args, "path": "/lac-swapfile"}, ctx)]
    d.chmod(0o755)
    (d / "lac-swap").mkdir()                    # a folder with that name: the file must not be created inside it
    first = act.build_plan(args, ctx)[0].argv if hasattr(act, "build_plan") else act.plan(args, ctx)[0].argv
    assert subprocess.run(first, capture_output=True).returncode != 0 and not os.listdir(d / "lac-swap")
    assert re.search(r"/lac-swapfile", (open(os.path.join(os.path.dirname(R.__file__), "..", "static/js/pages/storage.js")).read()))


# ------------------------------------------------------------------ backup: what LAC writes next to the archive
def test_backup_does_not_write_through_links_that_appear(local, tmp_path):
    run, ex, src, dest = local
    other = tmp_path / "other"
    other.write_text("must stay")
    real = LocalExecutor.run

    def plant(argv, **k):
        r = real(ex, argv, **k)
        if argv[0] == "tar" and argv[1].startswith("-c"):
            for end in (".sha256", ".lac.json"):
                os.symlink(other, argv[2] + end)
        return r
    ex.run = plant
    r = run.run("backup.create", {"sources": [str(src)], "dest_dir": str(dest), "label": "x"})
    assert r.status == "success" and other.read_text() == "must stay", r.message
    assert all(p.is_file() and not p.is_symlink() for p in dest.iterdir()) and len(list(dest.iterdir())) == 3


def test_backup_on_a_server_does_not_write_through_links(tmp_path):
    from lac.core.actions import backup as BK
    other, arc = tmp_path / "other", tmp_path / "x.tar"
    other.write_text("must stay")
    subprocess.run(["tar", "-cf", arc, "-C", tmp_path, "other"], check=True)
    for end in (".sha256", ".lac.json"):
        os.symlink(other, f"{arc}{end}")
    r = subprocess.run(["python3", "-c", BK.META_PY, arc, "x", "[]", "{}"], capture_output=True, text=True)
    assert r.returncode == 0 and other.read_text() == "must stay", r.stderr
    assert json.load(open(f"{arc}.lac.json"))["entries"] == 1 and subprocess.run(["sha256sum", "-c", f"{arc}.sha256"], cwd=tmp_path).returncode == 0


def archive_in(argv):
    """The archive that this command line creates."""
    arc = next((x for x in argv if x.endswith(".tar.gz") and "/" in x), None)
    return arc if any(re.fullmatch(r"-c[zJ]?f", x) for x in argv) else None


@pytest.mark.parametrize("mode", [0o755, 0o777, 0o1777])
def test_backup_is_private_from_its_first_byte(local, mode):
    """Members of a shared folder can replace a file in it between two commands: the content must not land in theirs."""
    run, ex, src, dest = local
    dest.chmod(mode)
    real = LocalExecutor.run

    def swap(argv, **k):
        arc = archive_in(argv)
        if mode == 0o777 and arc and os.path.exists(arc):
            os.rename(arc, arc + ".was")
            open(arc, "w").close()
            os.chmod(arc, 0o666)
        return real(ex, argv, **k)
    ex.run = swap
    r = run.run("backup.create", {"sources": [str(src)], "dest_dir": str(dest), "label": "x"})
    assert r.status == "success", (r.message, [s.stderr for s in r.steps])
    files = [p for p in dest.iterdir() if p.name.endswith(".tar.gz") and p.stat().st_size]
    assert len(files) == 1 and stat.S_IMODE(files[0].stat().st_mode) == 0o600
    names = [s.argv[0] for s in r.steps if s.argv]
    assert names == (["install", "tar"] if mode == 0o755 else ["python3"])     # one plain tar where nobody else can interfere
    assert run.run("backup.verify", {"archive": str(files[0])}).status == "success"


@pytest.mark.parametrize("what", ["link", "file", "pipe", "link to a pipe"])
def test_backup_never_uses_a_name_that_somebody_took(local, tmp_path, what):
    """Whoever holds a pipe with the name of the archive would read the whole backup from its other end."""
    run, ex, src, dest = local
    dest.chmod(0o1777)
    other = tmp_path / "other"
    os.mkfifo(other) if "pipe" in what else other.write_text("must stay")
    reader = os.open(other, os.O_RDONLY | os.O_NONBLOCK)
    real = LocalExecutor.run

    def plant(argv, **k):
        if arc := archive_in(argv):
            os.symlink(other, arc) if "link" in what else os.link(other, arc)
        return real(ex, argv, **{**k, "timeout": 10})
    ex.run = plant
    r = run.run("backup.create", {"sources": [str(src)], "dest_dir": str(dest), "label": "x"})
    try:
        got = os.read(reader, 100)
    except BlockingIOError:
        got = b""
    os.close(reader)
    assert r.status == "failed" and got in (b"", b"must stay"), (r.message, got)
    assert len(r.steps) == 1 and r.steps[0].returncode == 2                    # not 1: that is "a file changed while it was read" for tar


def test_backup_below_a_folder_that_others_can_change(local, tmp_path):
    """The folder of the backup is private, the one above it is not: somebody can put another folder in its place."""
    run, ex, src, dest = local
    mine = dest / "mine"
    mine.mkdir()
    mine.chmod(0o755)
    dest.chmod(0o777)
    real, theirs = LocalExecutor.run, []

    def swap(argv, **k):
        r = real(ex, argv, **k)
        if argv[0] == "install":                 # the empty archive exists, tar opens it next: the folder gets another one with a file of theirs
            mine.rename(dest / "was")
            mine.mkdir()
            theirs.append(mine / os.path.basename(argv[-1]))
            theirs[0].write_text("")
            theirs[0].chmod(0o666)
        return r
    ex.run = swap
    r = run.run("backup.create", {"sources": [str(src)], "dest_dir": str(mine), "label": "x"})
    assert not any(p.stat().st_size for p in theirs), "the content is in a file of somebody else"
    assert r.status == "success" and [s.argv[0] for s in r.steps if s.argv] == ["python3"]


@pytest.mark.parametrize("where", ["here", "on a server"])
def test_pipe_in_place_of_the_archive_does_not_stop_lac(local, where):
    """Somebody replaces the finished archive by a pipe: reading it for the checksum would wait for ever."""
    from lac.core.actions import backup as BK
    run, ex, src, dest = local
    dest.chmod(0o777)
    if where == "on a server":
        os.mkfifo(dest / "x.tar")
        assert subprocess.run(["python3", "-c", BK.META_PY, dest / "x.tar", "x", "[]"], capture_output=True, timeout=10).returncode != 0
        return
    real = LocalExecutor.run

    def swap(argv, **k):
        r = real(ex, argv, **{**k, "timeout": 10})
        if arc := archive_in(argv):
            os.unlink(arc)
            os.mkfifo(arc)
        return r
    ex.run = swap
    done = threading.Thread(target=lambda: done.__dict__.update(r=run.run("backup.create", {"sources": [str(src)], "dest_dir": str(dest), "label": "x"})),
                            daemon=True)
    done.start()
    done.join(20)
    assert not done.is_alive(), "LAC waits for the other end of the pipe"
    assert done.r.status == "failed"


def test_warning_where_others_can_change_the_backups(local):
    run, ex, src, dest = local
    act, ctx = R.get("backup.create"), R.Context(executor=ex, app_user=USER)
    args = {"sources": [str(src)], "dest_dir": str(dest), "label": "x", "incremental": False}
    assert act.all_guards(args, ctx) == []
    dest.chmod(0o777)
    assert [(g.level, str(dest) in g.message["ko"], str(dest) in g.message["en"]) for g in act.all_guards(args, ctx)] == [("warn", True, True)]


def test_names_with_a_dollar_reach_the_server_as_they_are():
    """Ansible replaces $NAME in the arguments of a command by the value on the server: another file than the one that was chosen."""
    ctx = R.Context(executor=SimpleNamespace(target="s1", address="lac@10.0.0.1", inv=SimpleNamespace(
        ansible_bin="ansible", inventory_file="/i", ansible_cfg="/c")), app_user=USER)
    args = lambda *argv: json.loads(RM.command_step(ctx, list(argv)).argv[7])
    assert args("rm", "--", "/srv/$HOME")["expand_argument_vars"] is False and args("rm", "~root")["expand_argument_vars"] is False
    # Ansible before 2.16 does not know the option: it is not used where nothing would be replaced
    assert all("expand_argument_vars" not in args(*x) for x in (["sh", "-c", 'chpasswd < "$0"', "/x"], ["rm", "/srv/a$", "/srv/5$"]))


@real_ssh
def test_file_with_the_name_of_a_variable_on_a_server(remote, tmp_path):
    run, manager, src, dest = remote
    (src / "$HOME").write_text("the chosen file")
    r = run.run("backup.create", {"sources": [str(src / "$HOME")], "dest_dir": str(dest), "label": "x"})
    assert r.status == "success", (r.message, [s.stdout for s in r.steps])
    arc = next(p for p in dest.iterdir() if p.name.endswith(".tar.gz"))
    assert "src/$HOME" in subprocess.run(["tar", "-tzf", arc], capture_output=True, text=True).stdout


def test_incremental_backup_in_a_shared_folder(local, tmp_path):
    run, ex, src, dest = local
    dest.chmod(0o777)
    folder = tmp_path / "folder"
    folder.mkdir()
    (folder / "one").write_text("1")
    args = {"sources": [str(folder)], "dest_dir": str(dest), "label": "x", "incremental": True}
    first = run.run("backup.create", args)
    (folder / "two").write_text("2")
    time.sleep(1.1)          # the name of an archive has the second in it
    second = run.run("backup.create", args)
    assert first.status == second.status == "success", (first.message, second.message)
    arcs = sorted(p for p in dest.iterdir() if p.name.endswith(".tar.gz"))
    listed = [subprocess.run(["tar", "-tzf", p], capture_output=True, text=True).stdout for p in arcs]
    assert "folder/one" in listed[0] and "folder/two" in listed[1] and "folder/one" not in listed[1]
    assert stat.S_IMODE((dest / "x.snar").stat().st_mode) == 0o644          # as before: only the archive is private


@real_ssh
def test_backup_on_a_server_in_a_shared_folder(remote):
    run, manager, src, dest = remote
    dest.chmod(0o777)
    r = run.run("backup.create", {"sources": [str(src)], "dest_dir": str(dest), "label": "x"})
    assert r.status == "success", (r.message, [s.stdout for s in r.steps])
    arc = next(p for p in dest.iterdir() if p.name.endswith(".tar.gz"))
    assert stat.S_IMODE(arc.stat().st_mode) == 0o600
    assert "src/folder/deep/x" in subprocess.run(["tar", "-tzf", arc], capture_output=True, text=True).stdout


def test_backup_snapshot_link_of_somebody_else_is_refused(local, tmp_path):
    run, ex, src, dest = local
    snar = dest / "x.snar"
    snar.symlink_to(tmp_path / "other")
    args = {"sources": [str(src)], "dest_dir": str(dest), "label": "x", "incremental": True}
    real = LocalExecutor.stat
    ex.stat = lambda p, follow=False: {**real(ex, p, follow), **({"owner": "bob"} if p == str(snar) else {})}
    r = run.run("backup.create", args)
    assert r.status == "failed" and "bob" in r.message and not r.steps and not (tmp_path / "other").exists()
    del ex.stat                                                                      # the account's own link is its own decision
    assert run.run("backup.create", args).status == "success"
