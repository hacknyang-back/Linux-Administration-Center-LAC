"""systemd units by all their names, swap files and mounts. Found and reproduced on 2026-12-25."""
import pytest
from fake_system import Box, ask, ctx, levels

from lac.core import managed
from lac.core import registry as R
from lac.core.actions import storage as ST
from lac.core.validators import ValidationError


def unit(aid, name, names, where="", remote=False):
    show = f"Id={names.split()[0]}\nNames={names}\n" + (f"Where={where}\n" if where else "")
    return ask(aid, {"unit": name}, Box(answers={"systemctl show -p LoadState": "loaded\n", "systemctl show -p Id": show}, remote=remote))[0]


@pytest.mark.parametrize("alias,names", [("display-manager.service", "gdm3.service display-manager.service gdm.service"),
                                         ("syslog.service", "rsyslog.service syslog.service"), ("dbus-org.freedesktop.login1.service",
                                          "systemd-logind.service dbus-org.freedesktop.login1.service"), ("user@1005.service", "user@1005.service"),
                                         ("ssh.socket", "ssh.socket")])
def test_another_name_of_a_critical_service(alias, names):
    for aid in ("service.stop", "service.restart", "service.disable"):
        g = unit(aid, alias, names)
        assert [x.retype for x in g] == [alias], aid
    assert unit("service.start", alias, names) == []


@pytest.mark.parametrize("remote", [False, True])
@pytest.mark.parametrize("name,names", [("poweroff.target", "poweroff.target runlevel0.target"), ("reboot.target", "reboot.target"),
                                        ("emergency.target", "emergency.target"), ("rescue.target", "rescue.target runlevel1.target"),
                                        ("runlevel6.target", "reboot.target runlevel6.target"), ("systemd-poweroff.service", "systemd-poweroff.service"),
                                        ("suspend.target", "suspend.target")])
def test_starting_a_unit_that_switches_the_machine_off(name, names, remote):
    for aid in ("service.start", "service.restart", "service.enable"):
        assert [x.retype for x in unit(aid, name, names, remote=remote)] == [name]


def test_a_mount_unit_of_the_system_and_ordinary_units():
    assert levels(unit("service.stop", "home.mount", "home.mount", "/home")) == ["retype"]
    assert unit("service.stop", "mnt-x.mount", "mnt-x.mount", "/mnt/x") == []
    assert unit("service.stop", "nginx.service", "nginx.service") == [] == unit("service.start", "nginx.service", "nginx.service")


# ---- swap
@pytest.mark.parametrize("path", ["/etc/cron.d/lac-swap", "/usr/local/libexec/lac/lac-x", "/srv/conf/lac-swap"])
def test_swap_files_stay_out_of_system_folders(path):
    files = {"/etc/cron.d": "dir", "/srv/conf": "link /etc/cron.d"}
    with pytest.raises(ValidationError):
        ask("swap.file_create", {"path": path}, Box(files))
    with pytest.raises(ValidationError):
        ask("swap.file_remove", {"path": path}, Box({**files, "/etc/cron.d/lac-swap": "file", "/usr/local/libexec/lac/lac-x": "file"}))


def test_lac_can_still_remove_what_its_fstab_line_names():
    text = "# BEGIN LAC swap-var-lib-lac-swap\n/var/lib/lac-swap  none  swap  sw  0  0\n# END LAC swap-var-lib-lac-swap\n"
    box = Box({"/var/lib/lac-swap": "file root 0600", "/lac-swap": "file root 0600"}, {"/etc/fstab": text})
    assert levels(ask("swap.file_remove", {"path": "/var/lib/lac-swap"}, box)[0]) == ["confirm"]
    assert levels(ask("swap.file_remove", {"path": "/lac-swap"}, box)[0]) == ["confirm"]


@pytest.mark.parametrize("path,entry", [("/srv/class/swap", "file alice 0600"), ("/swapfile", "file root 0644"), ("/srv/class/swap", "file root 0600"),
                                        ("/tmp/swap", "file root 0600")])
def test_swap_that_others_can_read_or_replace_is_not_turned_on(path, entry):
    assert levels(ask("swap.on", {"path": path}, Box({path: entry}))[0]) == ["deny"]


def test_private_swap_and_swap_disks_are_turned_on():
    assert ask("swap.on", {"path": "/swapfile"}, Box({"/swapfile": "file root 0600"}))[0] == []
    assert ask("swap.on", {"path": "/dev/sdb2"}, Box({"/dev": "dir", "/dev/sdb2": "special root 0660"}))[0] == []


# ---- mounts
ARGS = {"device": "/dev/sdb1", "mountpoint": "/mnt/x", "fstype": "ext4", "readonly": False, "trusted": False}


def test_mounts_do_not_honour_setuid_programs_or_device_files():
    argv = [s.argv for s in ST._mount_plan(ARGS, ctx(Box()))][-1]
    assert argv[argv.index("-o") + 1] == "nosuid,nodev"
    argv = [s.argv for s in ST._mount_plan({**ARGS, "readonly": True}, ctx(Box()))][-1]
    assert argv[argv.index("-o") + 1] == "ro,nosuid,nodev"
    assert "-o" not in [s.argv for s in ST._mount_plan({**ARGS, "trusted": True}, ctx(Box()))][-1]
    assert ST.fstab_line(ARGS, "bb", "ext4") == "UUID=bb  /mnt/x  ext4  defaults,nosuid,nodev,nofail  0  2"
    assert ST.fstab_line({**ARGS, "trusted": True, "readonly": True}, "bb", "ext4") == "UUID=bb  /mnt/x  ext4  ro,defaults,nofail  0  2"
    for aid in ("storage.mount", "storage.fstab_add"):
        assert next(p for p in R.get(aid).params if p.name == "trusted").default is False


def _fstab_with(paths):
    """The file after adding each mount point in turn, the way the plan names the blocks."""
    text = ""
    for p in paths:
        c = ctx(Box(answers={"/etc/fstab": text}))
        mid = ST.fstab_mid(c, "mount", p, lambda f, p=p: f[1] == p)
        text = managed.replace_block(text, mid, ST.fstab_line({**ARGS, "mountpoint": p}, "u-" + p[-1], "ext4"))
    return text


def test_mount_points_that_differ_only_in_slash_and_dash():
    text = _fstab_with(["/mnt/a/b", "/mnt/a-b"])
    assert "  /mnt/a/b  " in text and "  /mnt/a-b  " in text and len(managed.blocks(text)) == 2


def test_blocks_written_by_earlier_versions_are_found_again():
    old = "# BEGIN LAC mount-mnt-a-b\nUUID=1  /mnt/a/b  ext4  defaults,nofail  0  2\n# END LAC mount-mnt-a-b\n"
    c = ctx(Box(answers={"/etc/fstab": old}))
    assert ST.fstab_mid(c, "mount", "/mnt/a/b", lambda f: f[1] == "/mnt/a/b") == "mount-mnt-a-b"
    assert ST.fstab_mid(c, "mount", "/mnt/a-b", lambda f: f[1] == "/mnt/a-b") == "mount /mnt/a-b"
