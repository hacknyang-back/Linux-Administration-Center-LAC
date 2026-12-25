"""A sudo rule is a promise about a path and a name. LAC writes it only when nobody but root can change what the path means, and
takes it back with the account. A group that gives root is guarded whichever field names it. Found and reproduced on 2026-12-25."""
import pytest
from fake_system import Box, ask, levels, text

from lac.core.validators import ValidationError


def grant(cmd, files=None, remote=False):
    return ask("sudo.grant", {"user": "alice", "scope": "commands", "commands": cmd}, Box(files, remote=remote))[0]


@pytest.mark.parametrize("cmd", ["/usr/bin/", "/usr/bin", "/usr/local/sbin/"])
def test_a_folder_is_refused(cmd):
    with pytest.raises(ValidationError):
        grant(cmd)


@pytest.mark.parametrize("remote", [False, True])
@pytest.mark.parametrize("cmd,files,named", [
    ("/home/alice/bin/backup", {"/home/alice/bin/backup": "file root 0755"}, "/home/alice"),                       # the folder is alice's
    ("/usr/local/sbin/backup", {"/usr/local/sbin/backup": "file alice 0755"}, "/usr/local/sbin/backup"),           # the file is alice's
    ("/usr/local/sbin/backup", {"/usr/local/sbin/backup": "file root 0775 class"}, "/usr/local/sbin/backup"),      # a group may write
    ("/tmp/backup", {"/tmp/backup": "file root 0755"}, "/tmp"),                                                    # anyone may, after a reboot
    ("/usr/local/sbin/backup", {"/usr/local/sbin/backup": "link /home/alice/bin/backup", "/home/alice/bin/backup": "file root 0755"}, "/home/alice"),
    ("/home/alice/tools/systemctl", {"/home/alice/tools": "link /usr/bin"}, "/home/alice"),                        # the link itself is alice's
])
def test_a_program_that_others_can_change_is_refused(cmd, files, named, remote):
    g = grant(cmd, files, remote)
    assert "deny" in levels(g) and named in text(g), g


def test_ordinary_programs_still_work():
    lsblk = {"/usr/bin/lsblk": "file root 0755"}
    assert levels(grant("/usr/bin/lsblk", lsblk)) == ["confirm"]
    assert levels(grant("/bin/lsblk", lsblk)) == ["confirm"]                                  # /bin is a link in a folder of root's
    assert levels(grant("/usr/local/sbin/backup", {"/usr/local/sbin/backup": "file root 0755"})) == ["confirm"]


def test_not_a_program():
    assert "deny" in levels(grant("/etc/passwd"))


@pytest.mark.parametrize("cmd,files", [("/usr/bin/bash", {}), ("/usr/bin/systemctl", {}), ("/usr/bin/vim", {"/usr/bin/vim": "file root 0755"}),
                                       ("/usr/bin/editor", {"/usr/bin/editor": "link /usr/bin/vim.basic", "/usr/bin/vim.basic": "file root 0755"})])
def test_a_program_that_starts_others_gets_a_note(cmd, files):
    g = grant(cmd, files)
    assert "warn" in levels(g) and "every command" in text(g)


# ---- the rule goes with the account
@pytest.mark.parametrize("remote", [False, True])
def test_deleting_an_account_removes_its_rule(remote):
    _, plan = ask("user.delete", {"username": "alice"}, Box(sudoers=["alice"], remote=remote))
    joined = " && ".join(plan)
    assert "/etc/sudoers.d/lac-user-alice" in joined and "visudo" in joined and joined.index("rm") < joined.index("visudo")
    _, plan = ask("user.delete", {"username": "alice"}, Box(remote=remote))
    assert "sudoers" not in " ".join(plan)                                               # no rule: no extra step


@pytest.mark.parametrize("remote", [False, True])
def test_a_new_account_does_not_inherit_a_left_over_rule(remote):
    g, plan = ask("user.create", {"username": "bob", "password": "x" * 12}, Box(sudoers=["bob"], remote=remote))
    assert "warn" in levels(g) and "lac-user-bob" in text(g)
    rm = next(i for i, p in enumerate(plan) if "lac-user-bob" in p)
    add = next(i for i, p in enumerate(plan) if "useradd" in p or "builtin.user" in p)
    assert rm < add


def test_a_server_that_shows_the_folder_to_root_only():
    class Closed(Box):
        def list_dir(self, p):
            raise PermissionError(p)
    box = Closed(answers={"test -e /etc/sudoers.d/lac-user-alice": ""}, remote=True)
    assert "lac-user-alice" in " ".join(ask("user.delete", {"username": "alice"}, box)[1])
    assert ["sudo", "-n", "--", "test", "-e", "/etc/sudoers.d/lac-user-alice"] in box.calls


def test_a_rule_of_an_account_that_is_gone_can_be_taken_back():
    _, plan = ask("sudo.revoke", {"user": "bob"}, Box(sudoers=["bob"]))
    assert any("lac-user-bob" in p for p in plan)


# ---- groups that give root, whichever field names them
def test_primary_group_is_guarded_like_a_membership():
    box = Box()
    assert "confirm" in levels(ask("user.create", {"username": "bob", "primary_group": "docker", "password": "x" * 12}, box)[0])
    assert "confirm" in levels(ask("user.modify", {"username": "alice", "primary_group": "sudo"}, box)[0])
    assert levels(ask("user.create", {"username": "bob", "primary_group": "class", "password": "x" * 12}, box)[0]) == []
    assert levels(ask("user.modify", {"username": "alice", "primary_group": "alice"}, box)[0]) == []


def test_a_new_name_can_make_administrators():
    """Ubuntu's own sudoers file has `%admin ALL=(ALL) ALL`, and no group admin until somebody makes one."""
    box = Box()
    assert "confirm" in levels(ask("user.create", {"username": "admin", "password": "x" * 12}, box)[0])
    assert "confirm" in levels(ask("group.create", {"group": "admin"}, box)[0])
    assert "confirm" in levels(ask("group.modify", {"group": "class", "new_name": "admin"}, box)[0])
    assert levels(ask("group.create", {"group": "class2"}, box)[0]) == []


@pytest.mark.parametrize("aid", ["user.create", "user.modify", "group.create", "group.modify"])
def test_ids_are_never_shared(aid):
    """uid 0 for a second account needs `-o`; without it useradd, usermod, groupadd and groupmod refuse an id that is in use."""
    raw = {"user.create": {"username": "bob", "password": "x" * 12}, "user.modify": {"username": "alice"}, "group.create": {"group": "class2"},
           "group.modify": {"group": "class"}}[aid]
    try:
        _, plan = ask(aid, {**raw, "uid" if aid.startswith("user") else "gid": 0}, Box())
    except ValidationError:
        return
    assert not any(w in ("-o", "--non-unique") for p in plan for w in p.split())
