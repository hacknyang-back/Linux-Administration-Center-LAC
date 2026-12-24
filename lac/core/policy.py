"""High-impact policy: which targets are 'big impact' and need extra protection.

Normal work (regular users, groups, files, services) needs only a simple confirm in the UI.
Only the items below get warnings / explicit confirmation / name re-typing.
HARD_DENY items are refused even with confirmation (also enforced inside the helper).
"""
from __future__ import annotations

import os
import re
from types import SimpleNamespace

from .registry import Guard, T

# Groups that give more than ordinary rights. /etc/sudoers itself is readable by root only, so this is a list and not a question to
# the server: `admin` has the rule `%admin ALL=(ALL) ALL` in Ubuntu's own sudoers file although the group does not exist at first
# (whoever creates it creates administrators); `google-sudoers` is the same on Google Cloud images; the members of `incus-admin` and
# `microk8s` can start a container with the host's / in it, like those of `lxd` and `docker`.
PRIVILEGED_GROUPS = {"root", "sudo", "admin", "adm", "wheel", "shadow", "disk", "lxd", "docker", "incus-admin", "microk8s", "google-sudoers",
                     "libvirt", "kvm", "systemd-journal", "netdev", "staff"}

# Password hashes: the files, the copies that the passwd tools keep beside them (NAME-) and in /var/backups, and pam's history.
PASSWORD_FILES = ["/etc/shadow", "/etc/shadow-", "/etc/gshadow", "/etc/gshadow-", "/etc/security/opasswd",
                  "/var/backups/shadow.bak", "/var/backups/gshadow.bak"]

# Never touched through LAC (protects the helper itself and the auth database of the system). The editor denies these and more
# (textfile.DENY_PREFIXES starts from this list).
HARD_DENY_PATHS = ["/usr/local/libexec/lac", "/usr/local/lib/lac", "/etc/sudoers",
                   "/etc/lac", "/etc/sudoers.d", *PASSWORD_FILES, "/proc", "/sys"]

# Changing these needs an explicit re-typed confirmation.
CRITICAL_PATHS = ["/", "/etc", "/boot", "/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64",
                  "/var", "/root", "/dev", "/run", "/snap", "/home", "/opt", "/srv",
                  "/etc/passwd", "/etc/group", "/etc/fstab", "/etc/hosts", "/etc/ssh",
                  "/etc/systemd", "/etc/netplan", "/etc/NetworkManager", "/etc/pam.d",
                  "/etc/security", "/etc/ufw"]
SYSTEM_TREES = ["/etc", "/boot", "/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/var/lib", "/root", "/snap"]

CRITICAL_SERVICES = {"ssh.service", "sshd.service", "NetworkManager.service", "dbus.service",
                     "systemd-journald.service", "systemd-logind.service", "systemd-resolved.service",
                     "systemd-udevd.service", "gdm.service", "gdm3.service", "polkit.service",
                     "accounts-daemon.service", "cron.service", "rsyslog.service",
                     "systemd-networkd.service", "lac.service", "ssh.socket", "dbus.socket", "systemd-journald.socket",
                     # nearly every service requires these: stopping one of them stops the system's services with it
                     "sysinit.target", "basic.target", "local-fs.target", "sockets.target",
                     "multi-user.target", "graphical.target"}
USER_MANAGER = re.compile(r"user(-runtime-dir)?@\d+\.service")          # everything of a logged-in account, LAC's own user unit included
# Starting one of these switches the machine off, restarts it, puts it to sleep, or ends every service and login but one console.
_POWER = ("poweroff", "reboot", "halt", "kexec", "soft-reboot", "suspend", "hibernate", "hybrid-sleep", "suspend-then-hibernate")
POWER_UNITS = {*(f"{u}.target" for u in _POWER), *(f"systemd-{u}.service" for u in _POWER), "sleep.target", "shutdown.target", "umount.target",
               "final.target", "exit.target", "ctrl-alt-del.target", "rescue.target", "rescue.service", "emergency.target", "emergency.service",
               "runlevel0.target", "runlevel1.target", "runlevel6.target"}

ESSENTIAL_PACKAGES = {"sudo", "systemd", "openssh-server", "network-manager", "netplan.io",
                      "python3", "python3-minimal", "bash", "coreutils", "dpkg", "apt", "login",
                      "passwd", "ubuntu-desktop", "gnome-shell", "gdm3", "linux-generic", "grub-pc",
                      "grub-efi-amd64", "libc6", "util-linux", "ufw", "iptables", "nftables",
                      "cryptsetup", "gpg", "tar", "gzip"}


def is_under(path: str, root: str) -> bool:
    path = os.path.normpath(path)
    root = os.path.normpath(root)
    return path == root or path.startswith(root.rstrip("/") + "/")


def resolved(path: str, ex=None, follow: bool = True) -> list[str]:
    """The path the command really touches, resolved on the target machine (as root inside the helper).
    follow=True: chmod/chown/setfacl/creating files follow a symlink; follow=False: rm/mv act on the link itself,
    so only the parent directories are resolved. Returns [] when it equals the given path or cannot be resolved."""
    if ex is None or not hasattr(ex, "realpath"):
        return []
    norm = os.path.normpath(path)
    try:
        if follow:
            r = ex.realpath(norm)
        else:
            parent, name = os.path.split(norm)
            r = os.path.join(ex.realpath(parent), name) if name else ex.realpath(norm)
    except Exception:  # noqa: BLE001 — unresolvable: the literal path is still checked
        return []
    return [r] if r and os.path.normpath(r) != norm else []


def hard_denied(path: str, ex=None, follow: bool = True, ctx=None) -> bool:
    return any(is_under(p, d) for p in [path, *resolved(path, ex, follow)] for d in (*HARD_DENY_PATHS, *lac_own_paths(ctx)))


def protected_below(path: str, ctx, follow: bool = True) -> str | None:
    """The first path that LAC protects INSIDE `path`: a recursive change, a deletion or a move of `path` reaches it too, although
    nobody typed its name. Only what exists counts: a managed server has no LAC helper that could be damaged."""
    ex = ctx.executor
    tops = [os.path.normpath(p) for p in [path, *resolved(path, ex, follow)]]
    for d in (*HARD_DENY_PATHS, *lac_own_paths(ctx)):
        for p in {d, *(resolved(d, ex) if not getattr(ex, "remote", False) else [])}:        # /usr/local can be a link to another disk
            if any(is_under(p, t) and os.path.normpath(p) != t for t in tops) and ex.exists(d):
                return d
    return None


def below_guard(path: str, ctx, follow: bool = True) -> list[Guard]:
    d = protected_below(path, ctx, follow)
    return [Guard("deny", T(f"{path} contains {d}, which LAC protects, and this would reach it too. Do it for the single folders "
                            "inside that need it.",
                            f"{path} 안에는 LAC 가 보호하는 {d} 가 있어서, 이 작업이 그곳까지 바꾸게 됩니다. 안에 있는 폴더 중 필요한 것만 "
                            "골라서 하세요."))] if d else []


def acl_entries(ex, path: str) -> list[list[str]] | None:
    """[tag, name, perms] of every ACL line of `path` (default entries: ["default", tag, name, perms]). None: getfacl could not tell."""
    r = ex.run(["getfacl", "-cpE", "--", path])
    return None if r.returncode else [ln.split(":") for ln in r.stdout.split() if ":" in ln]


def _others_write(ex, path: str, st: dict, trusted: set) -> bool:
    """Can somebody who is not in `trusted` create names in this folder?"""
    mode = int(st["mode_octal"], 8)
    if st["owner"] not in trusted or mode & 0o002:
        return True
    if not mode & 0o020:
        return False          # with an ACL these bits are its mask: no named entry can write either
    if st["group"] not in trusted:
        return True
    # The group of an account of its own (umask 002) is private while nobody else is in it, as a member or by the primary group.
    members = ex.run(["getent", "group", st["group"]]).stdout.strip().rsplit(":", 1)[-1].split(",")
    members += [f[0] for ln in ex.run(["getent", "passwd"]).stdout.splitlines() if len(f := ln.split(":")) > 3 and f[3] == str(st["gid"])]
    if set(filter(None, members)) - trusted:
        return True
    acl = acl_entries(ex, path)
    return acl is None or any(len(e) == 3 and e[1] and e[1] not in trusted and "w" in e[2] for e in acl)


def changed_by_others(ex, folder: str, account: str = "root") -> str | None:
    """The first folder on the way to `folder` whose entries somebody other than root and `account` can rename or replace, or
    None. What is written below such a folder by its path can land elsewhere: the path may mean something else a moment later.
    A sticky folder (/tmp) is fine here: only the owner of an entry can replace it. But see open_to_others.
    The answer is about the real path: use ex.realpath(folder) in the commands too, a link on the way can be exchanged."""
    cur, trusted = "", {"root", account}
    for part in ["", *[p for p in ex.realpath(folder).split("/") if p]]:
        cur = f"{cur.rstrip('/')}/{part}"
        st = ex.stat(cur, follow=True)
        if st["owner"] not in trusted or (not int(st["mode_octal"], 8) & 0o1000 and _others_write(ex, cur, st, trusted)):
            return cur
    return None


def open_to_others(ex, folder: str, account: str = "root") -> bool:
    """Can somebody other than root and `account` create names in `folder` itself, sticky or not? A program that opens its output
    there by name may then open a link that they put there."""
    return _others_write(ex, folder, ex.stat(folder, follow=True), {"root", account})


def replaceable(ex, path: str) -> str | None:
    """Can somebody other than root decide what runs when root starts `path`? The first file or folder on the way to the program
    that they can change, or None. Every link on the way is followed, and the folder that holds the link counts too. A sticky folder
    also counts: only its owner can replace a file in /tmp, but once /tmp was emptied anybody can create it again.
    Raises OSError if a part of the way cannot be looked at."""
    if _others_write(ex, "/", ex.stat("/", follow=True), {"root"}):
        return "/"
    cur, todo, links = "/", path.split("/"), 0
    while todo:
        part = todo.pop(0)
        if part in ("", "."):
            continue
        if part == "..":
            cur = os.path.dirname(cur)
            continue
        step = os.path.join(cur, part)
        st = ex.stat(step)
        if st["type"] != "link":
            if _others_write(ex, step, st, {"root"}):
                return step
            cur = step
            continue
        links += 1
        if links > 40:
            raise OSError(f"{path}: too many links")
        target = ex.run(["readlink", "--", step]).stdout.removesuffix("\n")
        cur = "/" if target.startswith("/") else cur
        todo = target.split("/") + todo
    return None


def lac_own_paths(ctx) -> tuple:
    """LAC's own data (audit log, admin account, server inventory, SSH key), configuration and installation on the manager.
    Not a path on a remote target. The helper knows the app account, so it protects that account's default locations."""
    if ctx is None or getattr(ctx.executor, "remote", False):
        return ()
    homes = {os.path.expanduser("~")}
    try:
        import pwd
        if ctx.app_user:
            homes.add(pwd.getpwnam(ctx.app_user).pw_dir)
    except KeyError:
        pass
    out = {os.path.join(h, d) for h in homes for d in (".local/share/lac", ".config/lac")}
    if ctx.state_dir:
        out.add(os.path.dirname(os.path.normpath(ctx.state_dir)))
    if os.environ.get("LAC_CONFIG"):
        out.add(os.path.normpath(os.environ["LAC_CONFIG"]))
    if os.environ.get("LAC_DATA_DIR"):
        out.add(os.path.normpath(os.path.expanduser(os.environ["LAC_DATA_DIR"])))
    out.add(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))      # the project (lac/core/..)
    return tuple(sorted(out))


def touches_lac_data(path: str, ctx, contains: bool = False) -> bool:
    """path is in LAC's own data/config/installation — or, with contains=True, holds it (a mirror with --delete over a
    parent folder removes LAC's data too)."""
    n = os.path.normpath(path)
    own = lac_own_paths(ctx)
    return any(is_under(n, o) for o in own) or (contains and any(is_under(o, n) for o in own))


def _system(path: str) -> bool:
    n = os.path.normpath(path)
    return (hard_denied(n) or n in CRITICAL_PATHS or any(is_under(n, t) for t in SYSTEM_TREES)
            or any(is_under(n, c) for c in CRITICAL_PATHS if c not in ("/", "/home", "/var", "/opt", "/srv")))


# path-valued parameters that are not kind="path" (a value must still start with '/'); "export" is a path on the NFS server
PATH_PARAMS = {"mountpoint", "chroot", "home", "root", "war", "image", "target", "dest", "dest_dir", "save_to", "baseline", "source"}
NO_FOLLOW = {"file.delete", "file.rename"}      # rm / mv act on the link itself


def symlink_guards(action, args: dict, ctx) -> list[Guard]:
    """Every action: a path argument that is a symlink into a protected system tree is refused (the guards of
    each action compare literal paths; this closes the 'link in /tmp → /etc/shadow' bypass for all of them)."""
    for p in action.params:
        if not (p.kind == "path" or p.name in PATH_PARAMS):
            continue
        v = args.get(p.name)
        for x in (v if isinstance(v, list) else [v]):
            if not isinstance(x, str) or not x.startswith("/"):
                continue
            real = resolved(x, getattr(ctx, "executor", None), action.id not in NO_FOLLOW)
            if real and _system(real[0]) and not _system(x):
                return [Guard("deny", T(f"{x} is a symbolic link to {real[0]}, a protected system path. Use the real path instead.",
                                        f"{x} 는 보호된 시스템 경로 {real[0]} 를 가리키는 심볼릭 링크입니다. 실제 경로를 사용하세요."))]
    return []


def path_guards(path: str, verb: dict, recursive: bool = False, ex=None, follow: bool = True, ctx=None) -> list[Guard]:
    g: list[Guard] = []
    real = resolved(path, ex, follow)
    shown = f"{path} (→ {real[0]})" if real else path
    if hard_denied(path, ex, follow, ctx):
        g.append(Guard("deny", T(f"{shown} is protected by LAC and cannot be changed here.",
                                 f"{shown} 는 LAC가 보호하는 경로라 변경할 수 없습니다.")))
        return g
    norm = next((os.path.normpath(p) for p in [*real, path]
                 if os.path.normpath(p) in CRITICAL_PATHS or any(is_under(os.path.normpath(p), c) for c in CRITICAL_PATHS if c not in ("/", "/home", "/var", "/opt", "/srv"))
                 or any(is_under(os.path.normpath(p), t) for t in SYSTEM_TREES)), None)
    if norm:
        g.append(Guard("retype", T(f"{shown} is an important system path. {verb['en']} it may break the system.",
                                   f"{shown} 는 중요한 시스템 경로입니다. {verb['ko']} 시스템이 손상될 수 있습니다."),
                       retype=os.path.basename(norm) or "/"))
    elif real:
        # not a system path, but not the path on screen either: a link in a shared folder can lead into another account's home
        g.append(Guard("confirm", T(f"{path} is or goes through a symbolic link: what changes is {real[0]}.",
                                    f"{path} 는 심볼릭 링크이거나 링크를 거칩니다. 실제로 바뀌는 것은 {real[0]} 입니다.")))
    elif recursive and os.path.normpath(path).count("/") <= 2:
        g.append(Guard("confirm", T(f"Recursive change on a top-level directory ({path}).",
                                    f"상위 디렉터리({path})에 재귀적으로 적용합니다.")))
    return g


def user_info(name: str, ctx) -> SimpleNamespace | None:
    """getent passwd NAME through the executor (works for any future target)."""
    r = ctx.executor.run(["getent", "passwd", name])
    if r.returncode != 0 or not r.stdout.strip():
        return None
    f = r.stdout.strip().split("\n")[0].split(":")
    return SimpleNamespace(pw_name=f[0], pw_uid=int(f[2]), pw_gid=int(f[3]), pw_gecos=f[4],
                           pw_dir=f[5], pw_shell=f[6])


def account_guards(username: str, ctx, what: dict) -> list[Guard]:
    g: list[Guard] = []
    info = user_info(username, ctx)
    if username == "root" or (info and info.pw_uid == 0):
        g.append(Guard("retype", T(f"'{username}' is the root account. {what['en']}",
                                   f"'{username}' 는 root 계정입니다. {what['ko']}"), retype=username))
    elif info and info.pw_uid < 1000:
        g.append(Guard("retype", T(f"'{username}' is a system account (UID {info.pw_uid} < 1000). {what['en']}",
                                   f"'{username}' 는 시스템 계정입니다 (UID {info.pw_uid} < 1000). {what['ko']}"),
                       retype=username))
    if username == ctx.app_user:
        g.append(Guard("retype", T(f"'{username}' runs LAC itself. A wrong change can lock you out.",
                                   f"'{username}' 는 LAC를 실행하는 계정입니다. 잘못 변경하면 접속이 끊길 수 있습니다."),
                       retype=username))
    return g


def group_guard(group: str | None, ctx, action: dict, user: str | None = None) -> list[Guard]:
    if group in PRIVILEGED_GROUPS:
        return [Guard("confirm", T(f"'{group}' is a privileged group. {action['en']}",
                                   f"'{group}' 는 특권 그룹입니다. {action['ko']}"))]
    return []
