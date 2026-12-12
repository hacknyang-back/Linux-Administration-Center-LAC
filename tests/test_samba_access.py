"""Samba share vs filesystem: what smb.conf allows and what the directory's mode/ACL allow, per principal (§9)."""
from lac.core.actions import samba as SB

DIR = {"uid": 1001, "gid": 2001, "owner": "alice", "group": "lab", "mode_octal": "2770"}
ACL = [{"scope": "access", "tag": "user", "name": "", "perms": "rwx", "effective": "rwx"},
       {"scope": "access", "tag": "user", "name": "bob", "perms": "rwx", "effective": "r-x"},      # masked to r-x
       {"scope": "access", "tag": "group", "name": "", "perms": "rwx", "effective": "rwx"},
       {"scope": "access", "tag": "mask", "name": "", "perms": "r-x", "effective": "r-x"},
       {"scope": "access", "tag": "other", "name": "", "perms": "---", "effective": "---"}]


def test_owner_named_user_group_other_in_posix_order():
    assert SB.fs_access(DIR, None, "alice", 1001, {"alice"}) == {"read": True, "write": True, "via": "owner"}
    assert SB.fs_access(DIR, None, "carol", 1003, {"lab"}) == {"read": True, "write": True, "via": "group lab"}
    assert SB.fs_access(DIR, None, "dave", 1004, {"dave"}) == {"read": False, "write": False, "via": "other"}
    assert SB.fs_access(DIR, ACL, "bob", 1002, {"bob"}) == {"read": True, "write": False, "via": "acl user bob"}   # the mask wins
    assert SB.fs_access(DIR, None, "root", 0, {"root"})["via"] == "root"


def test_directory_needs_x_to_enter():
    d = {**DIR, "mode_octal": "0764"}               # others r-- : can list names, cannot enter or create
    assert SB.fs_access(d, None, "dave", 1004, set()) == {"read": False, "write": False, "via": "other"}


def test_verdicts():
    assert SB.verdict(True, {"read": True, "write": False}) == "fs_denies_write"
    assert SB.verdict(False, {"read": True, "write": True}) == "smb_read_only"
    assert SB.verdict(True, {"read": True, "write": True}) == "write"
    assert SB.verdict(True, {"read": False, "write": False}) == "fs_denies"
    assert SB.verdict(True, None) == "unknown"


def test_share_write_follows_read_only_and_lists():
    sh = {"path": "/srv/x", "read only": "No", "read list": "bob, @guests", "write list": ""}
    assert SB.smb_write(sh, "alice", {"alice"}) is True and SB.smb_write(sh, "bob", set()) is False
    assert SB.smb_write(sh, "eve", {"guests"}) is False
    assert SB.smb_write({"path": "/srv/x"}, "alice", set()) is False                       # default: read only = yes
    assert SB.smb_write({"path": "/srv/x", "write list": "alice"}, "alice", set()) is True


def test_the_owner_entry_is_never_taken_as_a_named_user_for_a_group():
    """user::rwx has an empty name: a group or 'other' principal (no user name) must not match it as a named user."""
    minimal = [{"scope": "access", "tag": "user", "name": "", "perms": "rwx", "effective": "rwx"},
               {"scope": "access", "tag": "group", "name": "", "perms": "r-x", "effective": "r-x"},
               {"scope": "access", "tag": "other", "name": "", "perms": "---", "effective": "---"}]
    d = {**DIR, "mode_octal": "0750"}
    assert SB.fs_access(d, minimal, "", -1, {"lab"}) == {"read": True, "write": False, "via": "group lab"}
    assert SB.fs_access(d, minimal, "", -1, set()) == {"read": False, "write": False, "via": "other"}


def test_matching_groups_combine_bit_by_bit_like_the_kernel():
    """Each permission check is granted if ANY matching group entry has that bit (reviewer: r-x + -wx = read and write)."""
    acl = [{"scope": "access", "tag": "user", "name": "", "perms": "rwx", "effective": "rwx"},
           {"scope": "access", "tag": "group", "name": "", "perms": "r-x", "effective": "r-x"},
           {"scope": "access", "tag": "group", "name": "dev", "perms": "-wx", "effective": "-wx"},
           {"scope": "access", "tag": "mask", "name": "", "perms": "rwx", "effective": "rwx"},
           {"scope": "access", "tag": "other", "name": "", "perms": "---", "effective": "---"}]
    r = SB.fs_access({**DIR, "mode_octal": "0770"}, acl, "carol", 1003, {"lab", "dev"})
    assert r["read"] is True and r["write"] is True


def test_write_list_wins_over_read_list():
    """smb.conf(5): a user in both lists gets write access."""
    assert SB.smb_write({"read only": "yes", "read list": "bob", "write list": "bob"}, "bob", set()) is True
    assert SB.smb_write({"read only": "no", "read list": "@lab"}, "eve", {"lab"}) is False
