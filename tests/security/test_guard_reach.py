"""What an action REACHES decides, not the name that was typed: a recursive change, a deletion or a move also hits what lies inside
the folder, and a path can lead somewhere else through a link in its folders. Found and reproduced on 2026-12-25."""
import os
import subprocess

import pytest
from fake_system import Box, ask, levels, text

from lac.core import policy


# ---- a recursive change reaches everything below
@pytest.mark.parametrize("aid,args", [("file.chmod", {"mode": "0777"}), ("file.chown", {"owner": "alice"}), ("file.chgrp", {"group": "class"})])
@pytest.mark.parametrize("path,inside", [("/usr/local", "/usr/local/libexec/lac"), ("/etc", "/etc/sudoers"), ("/", None)])
def test_recursive_change_above_a_protected_path_is_refused(aid, args, path, inside):
    g, _ = ask(aid, {"path": path, "recursive": True, **args}, Box())
    assert "deny" in levels(g), g
    if inside:
        assert "protects" in text(g) and path in text(g)


@pytest.mark.parametrize("remote", [False, True])
def test_the_same_through_a_link_and_on_a_server(remote):
    g, _ = ask("file.chown", {"path": "/srv/shortcut", "recursive": True, "owner": "alice"}, Box({"/srv/shortcut": "link /etc"}, remote=remote))
    assert "deny" in levels(g)


def test_recursive_change_of_lac_s_own_home_names_the_place():
    box = Box({"/home/teacher/.local/share/lac": "dir teacher"})
    g, _ = ask("file.chmod", {"path": "/home/teacher", "recursive": True, "mode": "0755"}, box)
    assert "deny" in levels(g) and "/home/teacher/.local/share/lac" in text(g)
    assert "deny" not in levels(ask("file.chmod", {"path": "/home/teacher/notes", "recursive": True, "mode": "0755"}, box)[0])
    assert "deny" not in levels(ask("file.chmod", {"path": "/home/teacher", "mode": "0755"}, box)[0])          # not recursive: only the folder


def test_a_server_without_lac_may_change_usr_local():
    box = Box(remote=True)
    for p in ("/usr/local/lib/lac", "/usr/local/libexec/lac"):
        del box.files[p]
    assert "deny" not in levels(ask("file.chgrp", {"path": "/usr/local", "recursive": True, "group": "class"}, box)[0])


# ---- SetUID with -R
@pytest.mark.parametrize("mode", ["4755", "2775", "u+s", "ug+s", "g=rxs"])
def test_setid_bit_on_a_tree_with_root_files_is_refused(mode):
    box = Box({"/srv/class/bash": "file root 0755"})
    g, _ = ask("file.chmod", {"path": "/srv/class", "recursive": True, "mode": mode}, box)
    assert "deny" in levels(g) and "/srv/class/bash" in text(g)


@pytest.mark.parametrize("mode", ["2775", "g+s"])
def test_shared_group_folder_still_works(mode):
    g, plan = ask("file.chmod", {"path": "/srv/class", "recursive": True, "mode": mode}, Box())
    assert set(levels(g)) == {"confirm"} and plan


def test_ordinary_recursive_mode_does_not_search_the_tree():
    box = Box({"/srv/class/bash": "file root 0755"})
    assert "deny" not in levels(ask("file.chmod", {"path": "/srv/class", "recursive": True, "mode": "0755"}, box)[0])
    assert not [c for c in box.calls if "-user" in c]


# ---- delete and rename
@pytest.mark.parametrize("path", ["/usr/local", "/srv/way/local", "/home/teacher/.local"])
def test_a_folder_that_holds_protected_places_is_neither_deleted_nor_moved(path):
    box = Box({"/srv/way": "link /usr", "/home/teacher/.local": "dir teacher", "/home/teacher/.local/share": "dir teacher",
               "/home/teacher/.local/share/lac": "dir teacher"})
    assert "deny" in levels(ask("file.delete", {"path": path}, box)[0])
    assert "deny" in levels(ask("file.rename", {"path": path, "target": "/srv/other"}, box)[0])


def test_delete_looks_at_the_real_place():
    box = Box({"/srv/root": "link /", "/srv/homes": "link /home"})
    assert "deny" in levels(ask("file.delete", {"path": "/srv/root/opt"}, Box({"/srv/root": "link /", "/opt": "dir"}))[0])     # a top-level folder
    assert "deny" in levels(ask("file.delete", {"path": "/srv/homes/teacher"}, box)[0])                                        # LAC's home


def test_a_link_warning_does_not_replace_retyping_the_name():
    g, _ = ask("file.delete", {"path": "/srv/homes/alice"}, Box({"/srv/homes": "link /home"}))
    assert [x.retype for x in g if x.level == "retype"] == ["alice"]


def test_ordinary_deletes_are_as_before():
    box = Box({"/srv/class/sub": "dir alice", "/srv/toshadow": "link /etc/shadow", "/srv/toetc": "link /etc"})
    assert levels(ask("file.delete", {"path": "/srv/class/a.txt"}, box)[0]) == ["confirm"]
    assert levels(ask("file.delete", {"path": "/srv/class/sub"}, box)[0]) == ["retype"]
    for link in ("/srv/toshadow", "/srv/toetc"):          # only the link goes
        assert "deny" not in levels(ask("file.delete", {"path": link}, box)[0])


# ---- copies of the password files
@pytest.mark.parametrize("path", ["/etc/shadow-", "/etc/gshadow-", "/etc/security/opasswd", "/var/backups/shadow.bak"])
def test_copies_of_the_password_file_are_protected_like_it(path):
    box = Box({path: "file root 0640", "/etc/security": "dir", "/var/backups": "dir"})
    for aid, args in (("file.chmod", {"mode": "0644"}), ("file.chown", {"owner": "alice"}), ("acl.set", {"tag": "user", "name": "alice", "perms": "r"})):
        assert "deny" in levels(ask(aid, {"path": path, **args}, box)[0]), aid


def test_the_editor_denies_everything_the_file_actions_deny():
    from lac.core import textfile
    assert set(policy.HARD_DENY_PATHS) <= set(textfile.DENY_PREFIXES)


@pytest.mark.parametrize("mode,sets", [("a-s,g+w", (False, False)), ("g-s,u+x", (False, False)), ("o+s", (False, False)), ("u+x,g-s", (False, False)), ("0755", (False, False)),
                                       ("1777", (False, False)), ("755", (False, False)), ("u+s", (True, False)), ("g=rxs", (False, True)), ("+s", (True, True)), ("a+xs", (True, True)),
                                       ("ug+s", (True, True)), ("o+x,u+s", (True, False)), ("4755", (True, False)), ("2775", (False, True)), ("6755", (True, True))])
def test_which_modes_set_the_special_bits(mode, sets):
    from lac.core.actions.files import _sets
    assert _sets(mode) == sets


@pytest.mark.skipif(os.geteuid() == 0, reason="as an ordinary user")
def test_setgid_below_asks_for_files_of_root_and_of_system_groups(tmp_path, monkeypatch):
    from types import SimpleNamespace as N
    from lac.core.actions import files as F
    monkeypatch.setattr(F, "_needs_priv_change", lambda a, c: False)
    asked = []
    ctx = N(executor=N(remote=False, run=lambda argv, **k: asked.append(argv) or N(stdout="", stderr="", returncode=0)), in_helper=True)
    for uid, gid in ((True, False), (False, True), (True, True)):
        F._root_file_below({"path": str(tmp_path), "mode": "x"}, ctx, uid, gid)
        r = subprocess.run(asked[-1], capture_output=True, text=True)
        assert r.returncode == 0 and not r.stderr, r.stderr                                             # find understands the question
    # root:shadow with SetGID gives the group shadow to everybody; root:class (a group of people) does not
    want = ["(", "-group", "root", "-o", "-user", "root", "-gid", "-1000", ")"]
    assert asked[0][4:8] == ["f", "-user", "root", "-print"] and asked[1][5:14] == want and asked[2][5:12] == [*want[:6], ")"]


# ---- a check that did not finish has not found that all is well
FAILED = [(1, "", "sudo: a password is required\n"), (1, "", "find: '/srv/class/x': Permission denied\n"), (124, "", "timeout after 300s"), (127, "", "find: command not found")]


@pytest.mark.parametrize("rc,out,err", FAILED)
@pytest.mark.parametrize("mode", ["4755", "2775", "u+s"])
def test_setid_with_r_is_refused_when_the_search_on_the_server_fails(monkeypatch, rc, out, err, mode):
    from types import SimpleNamespace as N
    box = Box(remote=True)
    real = box.run
    monkeypatch.setattr(box, "run", lambda argv, **k: N(stdout=out, stderr=err, returncode=rc, ok=False) if "find" in argv and "-user" in argv else real(argv, **k))
    g, plan = ask("file.chmod", {"path": "/srv/class", "recursive": True, "mode": mode}, box)
    assert levels(g)[-1] == "deny" and "could not" in text(g) and err.strip()[-20:] in text(g) and plan == []


def test_the_same_in_the_root_helper_and_a_preview_waits_for_it(monkeypatch):
    """LAC's own account cannot look into every folder. Its preview does not refuse for that: the helper asks again as root and decides."""
    from types import SimpleNamespace as N
    from lac.core import registry as R
    from lac.core.actions import files as F
    box = Box()
    real = box.run
    monkeypatch.setattr(box, "run", lambda argv, **k: N(stdout="", stderr="find: 'x': Permission denied", returncode=1, ok=False) if "find" in argv and "-user" in argv else real(argv, **k))
    a = {"path": "/srv/class", "recursive": True, "mode": "2775"}
    for in_helper, want in ((True, True), (False, False)):
        g = F._setid_guards(a, R.Context(executor=box, app_user="teacher", in_helper=in_helper))
        assert ("deny" in levels(g)) is want
    # a folder of LAC's own account is changed without the helper: nobody asks again
    g = F._setid_guards({**a, "path": "/home/teacher/notes"}, R.Context(executor=box, app_user="teacher"))
    assert "deny" in levels(g)
