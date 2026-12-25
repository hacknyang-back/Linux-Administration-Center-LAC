"""Samba file shares (smb.conf(5), testparm(1), smbpasswd(8), pdbedit(8), smbstatus(1)).

Shares added by LAC are managed blocks in /etc/samba/smb.conf (`# BEGIN LAC samba <name>` … `# END …`), validated with
`testparm -s <candidate>` before the file is replaced, then `smbcontrol smbd reload-config`. `testparm -s` (the effective
configuration, defaults merged) is what is shown and verified. Samba users have their own password database (tdbsam):
`smbpasswd -a -s` reads the password twice from stdin — local only, because remote changes go through Ansible arguments,
which would put the password on the manager's command line.
"""
from __future__ import annotations

import re

from .. import managed
from .. import validators as V
from ..models import MASK
from ..queries import accounts as Q
from ..registry import Action, Check, Guard, Param, Step, T, register
from ..remote import command_step, same_argv, secret_file
from .common import config_path
from .nfs import SYSTEM

CONF = "/etc/samba/smb.conf"
RESERVED = {"global", "homes", "printers", "print$", "ipc$"}
SHARE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
VALIDATE = ["testparm", "-s", "--suppress-prompt", "%s"]


def parse_testparm(text: str) -> dict[str, dict[str, str]]:
    out, cur = {}, None
    for ln in text.splitlines():
        s = ln.strip()
        if not s or s.startswith(("#", ";")):
            continue
        m = re.fullmatch(r"\[(.+)\]", s)
        if m:
            cur = out.setdefault(m.group(1), {})
        elif cur is not None and "=" in s:
            k, v = s.split("=", 1)
            cur[k.strip().lower()] = v.strip()
    return out


def parse_pdbedit(text: str) -> list[str]:
    return [ln.split(":")[0] for ln in text.splitlines() if ln.count(":") >= 2]


def parse_smbstatus_shares(text: str) -> list[dict]:
    """smbstatus -S: 'Service  pid  Machine  Connected at …' then a dashed line, then rows."""
    rows, started = [], False
    for ln in text.splitlines():
        if ln.startswith("---"):
            started = True
            continue
        if started and ln.strip():
            p = ln.split()
            if len(p) >= 3:
                rows.append({"share": p[0], "pid": p[1], "machine": p[2]})
    return rows


_SESSION = re.compile(r"^(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(?:\((\S+)\)\s+)?(\S+)\s+(\S+)\s+(\S+)\s*$")
# status.c prints "… SharePath   Name   Time" three spaces apart, so a path or name may contain single spaces
_LOCK = re.compile(r"^(\d+)\s+(\S+)\s+(DENY_\w+)\s+(0x[0-9a-fA-F]+)\s+(\S+)\s+(\S+)\s+(.+?)\s{3}(.+?)\s{3}"
                   r"(\w{3} \w{3}\s+\d+ \d\d:\d\d:\d\d \d{4})\s*$")


def _table_rows(text: str) -> list[str]:
    """Rows of the FIRST table: from its dashed line to the next blank line (smbstatus -L prints 'Byte range locks'
    as a second table after a blank line; those are not more open files)."""
    lines = text.splitlines()
    dash = next((n for n, ln in enumerate(lines) if ln.startswith("---")), None)
    if dash is None:
        return []
    out = []
    for ln in lines[dash + 1:]:
        if not ln.strip():
            if out:
                break
            continue
        out.append(ln)
    return out


def parse_smbstatus_sessions(text: str) -> list[dict]:
    """smbstatus -b. A row in another shape is kept as {"raw": line}: shown as it is, never dropped."""
    out = []
    for ln in _table_rows(text):
        m = _SESSION.match(ln)
        out.append(dict(zip(("pid", "user", "group", "machine", "protocol", "encryption", "signing"),
                            (m.group(1), m.group(2), m.group(3), m.group(4), m.group(6), m.group(7), m.group(8))))
                   if m else {"raw": ln.rstrip()})
    return out


def parse_smbstatus_locks(text: str) -> list[dict]:
    """smbstatus -L (open files); unknown rows as {"raw": line}."""
    out = []
    for ln in _table_rows(text):
        m = _LOCK.match(ln)
        out.append(dict(zip(("pid", "uid", "deny", "access", "rw", "oplock", "path", "name", "time"), m.groups()))
                   if m else {"raw": ln.rstrip()})
    return out


def _share(v, ctx):
    if not SHARE_RE.fullmatch(v or "") or v.lower() in RESERVED:
        raise V.ValidationError("name", "1-32 letters, digits, _ or - (not global/homes/printers)")
    return v


def _dir(v, ctx):
    v = config_path(v, "path").rstrip("/") or "/"
    try:
        ok = ctx.executor.stat(v)["type"] == "dir"
    except OSError:
        ok = False
    if not ok:
        raise V.ValidationError("path", f"{v} is not an existing directory")
    return v


def _principals(v, ctx):
    items = v if isinstance(v, list) else str(v or "").replace(",", " ").split()
    for p in items:
        name = p[1:] if p.startswith("@") else p
        V.name(name, "valid_users")
        if not (Q.group(ctx.executor, name) if p.startswith("@") else Q.user(ctx.executor, name)):
            raise V.ValidationError("valid_users", f"{'group' if p.startswith('@') else 'user'} '{name}' does not exist")
    return items


def block(a) -> str:
    lines = [f"[{a['name']}]", f"   path = {a['path']}", f"   read only = {'no' if a['writable'] else 'yes'}",
             f"   browseable = {'yes' if a['browseable'] else 'no'}", f"   guest ok = {'yes' if a['guest'] else 'no'}"]
    if a["valid_users"]:
        lines.append(f"   valid users = {' '.join(a['valid_users'])}")
    if a["comment"]:
        lines.append(f"   comment = {a['comment']}")
    return "\n".join(lines)


def _mid(a):
    return f"samba {a['name']}"


RELOAD = Step(["smbcontrol", "smbd", "reload-config"], ok_codes=(0, 1))   # 1 = smbd not running: config still written


def _tp_check(a, present):
    def ok(r):
        sh = parse_testparm(r.stdout).get(a["name"])
        return (sh is not None and sh.get("path") == a["path"]) if present else sh is None
    return Check(T(f"testparm -s {'shows' if present else 'no longer shows'} [{a['name']}]",
                   f"testparm -s 에 [{a['name']}] {'표시' if present else '없음'}"), ["testparm", "-s", "--suppress-prompt"], ok)


def _needs_samba(v, ctx):
    if not ctx.executor.which("testparm"):
        raise V.ValidationError("name", "Samba is not installed (testparm missing)")
    return _share(v, ctx)


register(Action(
    id="samba.share_add", area="services", title=T("Add / change Samba share", "Samba 공유 추가·변경"), risk="medium",
    privileged=True, helper=True, commands=["testparm", "smbcontrol"],
    summary=T("Writes a [share] section into /etc/samba/smb.conf (checked with testparm first) and reloads smbd.",
              "/etc/samba/smb.conf 에 [공유] 섹션을 쓰고(먼저 testparm 으로 검사) smbd 설정을 다시 읽게 합니다."),
    params=[Param("name", required=True, validate=_needs_samba), Param("path", kind="path", required=True, validate=_dir),
            Param("writable", kind="bool", default=False), Param("browseable", kind="bool", default=True),
            Param("guest", kind="bool", default=False), Param("valid_users", kind="list", default=[], validate=_principals),
            Param("comment", default="", validate=lambda v, c: V.gecos(v))],
    guards=lambda a, ctx: ([Guard("deny", T(f"{a['path']} is a system directory.", f"{a['path']} 는 시스템 디렉터리입니다."))] if a["path"] in SYSTEM else []) +
                          ([Guard("confirm", T("Guest access: anyone on the network can open this share without a password.",
                                               "게스트 허용: 네트워크의 누구나 비밀번호 없이 이 공유를 열 수 있습니다."))] if a["guest"] else []),
    plan=lambda a, ctx: [managed.step(ctx, CONF, _mid(a), block(a), VALIDATE), RELOAD],
    remote=lambda a, ctx: [managed.remote_step(ctx, CONF, _mid(a), block(a), VALIDATE)] + same_argv(lambda a, c: [RELOAD])(a, ctx),
    cli=lambda a: [f"sudoedit {CONF}   # add:\n" + "\n".join("#   " + ln for ln in block(a).splitlines()), "testparm -s", "sudo smbcontrol smbd reload-config"],
    verify=lambda a, ctx: [_tp_check(a, True)],
))

register(Action(
    id="samba.share_remove", area="services", title=T("Remove Samba share", "Samba 공유 삭제"), risk="medium", privileged=True,
    helper=True, commands=["testparm", "smbcontrol"],
    summary=T("Removes the LAC [share] section from smb.conf and reloads smbd (the directory and its files stay).",
              "smb.conf 에서 LAC 가 만든 [공유] 섹션을 지우고 smbd 를 다시 읽게 합니다 (디렉터리와 파일은 그대로)."),
    params=[Param("name", required=True, validate=_share)],
    guards=lambda a, ctx: [Guard("confirm", T("Connected clients lose this share.", "연결된 클라이언트가 이 공유를 잃습니다."))],
    plan=lambda a, ctx: [managed.step(ctx, CONF, _mid(a), None, VALIDATE), RELOAD],
    remote=lambda a, ctx: [managed.remote_step(ctx, CONF, _mid(a), None, VALIDATE)] + same_argv(lambda a, c: [RELOAD])(a, ctx),
    cli=lambda a: [f"sudoedit {CONF}   # delete [{a['name']}]", "sudo smbcontrol smbd reload-config"],
    verify=lambda a, ctx: [_tp_check({**a, "path": None}, False)],
))


def _sys_user(v, ctx):
    v = V.name(v, "username")
    if not Q.user(ctx.executor, v):
        raise V.ValidationError("username", f"Linux user '{v}' does not exist (a Samba user must be a Linux account)")
    return v


def _pdb_check(a, present):
    return Check(T(f"pdbedit -L {'lists' if present else 'no longer lists'} {a['username']}",
                   f"pdbedit -L 에 {a['username']} {'표시' if present else '없음'}"), ["pdbedit", "-L"],
                 lambda r: (a["username"] in parse_pdbedit(r.stdout)) == present, privileged=True)


def _smbpasswd_remote(a, ctx):
    send, cleanup, path = secret_file(ctx, a, f"{a['password']}\n{a['password']}\n", "smbpasswd")   # -s: new + retype on stdin
    return send + [command_step(ctx, ["sh", "-c", 'smbpasswd -a -s "$1" < "$0"', path, a["username"]], become=True)] + cleanup


register(Action(
    id="samba.user_add", area="services", title=T("Samba password for a user", "사용자 Samba 비밀번호 설정"), risk="medium",
    privileged=True, helper=True, commands=["smbpasswd", "pdbedit"],
    summary=T("smbpasswd -a -s adds the Linux user to Samba's own password database (or changes the Samba password); "
              "the password goes through stdin (remote server: from a 0600 file that is deleted right after).",
              "smbpasswd -a -s 로 Linux 사용자를 Samba 비밀번호 DB 에 추가(또는 변경)합니다. 비밀번호는 stdin 으로 전달합니다 "
              "(원격 서버: 사용 직후 삭제되는 0600 파일에서 읽음)."),
    params=[Param("username", required=True, validate=_sys_user), Param("password", kind="secret", required=True)],
    plan=lambda a, ctx: [Step(["smbpasswd", "-a", "-s", a["username"]], stdin=f"{a['password']}\n{a['password']}\n",
                              stdin_display=f"{MASK}\\n{MASK}\\n")],
    remote=lambda a, ctx: _smbpasswd_remote(a, ctx), undo=lambda a, ctx: secret_file(ctx, a, "", "smbpasswd")[1] if getattr(ctx.executor, "remote", False) else [],
    cli=lambda a: [f"sudo smbpasswd -a {a['username']}", "sudo pdbedit -L"],
    verify=lambda a, ctx: [_pdb_check(a, True)],
))

register(Action(
    id="samba.user_remove", area="services", title=T("Remove Samba user", "Samba 사용자 삭제"), risk="medium", privileged=True,
    helper=True, commands=["smbpasswd", "pdbedit"],
    summary=T("smbpasswd -x removes the user from Samba's password database (the Linux account stays).",
              "smbpasswd -x 로 Samba 비밀번호 DB 에서 사용자를 지웁니다 (Linux 계정은 그대로)."),
    params=[Param("username", required=True, validate=lambda v, c: V.name(v, "username"))],
    guards=lambda a, ctx: [Guard("confirm", T("The user can no longer log in to SMB shares.", "이 사용자는 SMB 공유에 더 이상 로그인할 수 없습니다."))],
    plan=lambda a, ctx: [Step(["smbpasswd", "-x", a["username"]])], remote=same_argv(lambda a, ctx: [Step(["smbpasswd", "-x", a["username"]])]),
    verify=lambda a, ctx: [_pdb_check(a, False)],
))

register(Action(
    id="samba.read", area="services", title=T("Read Samba users and connections", "Samba 사용자·연결 조회"), risk="read",
    privileged=True, readonly=True, commands=["pdbedit", "smbstatus"],
    summary=T("pdbedit -L lists Samba users; smbstatus shows connected shares (-S), sessions (-b) and open files (-L) right now.",
              "pdbedit -L 은 Samba 사용자, smbstatus 는 지금 연결된 공유(-S), 세션(-b), 열린 파일(-L)을 보여줍니다."),
    params=[], plan=lambda a, ctx: [Step(["pdbedit", "-L"])] + [Step(["smbstatus", f], ok_codes=(0, 1)) for f in ("-S", "-b", "-L")],
))


# ------------------------------------------------------------------ share ↔ filesystem (spec §9: show the relation)
def _bits(mode_octal: str, who: int) -> str:
    """who 0 = owner, 1 = group, 2 = other → 'rwx' with '-' (from the last three octal digits)."""
    d = int(mode_octal[-3:][who])
    return "".join(c if d & b else "-" for c, b in (("r", 4), ("w", 2), ("x", 1)))


def fs_access(st: dict, acl: list | None, user: str, uid: int, groups: set[str]) -> dict:
    """What a user may do in a shared DIRECTORY by mode + POSIX ACL, in the kernel's order: owner, named user (ACL, after the
    mask), the groups (owning group and named groups; any match decides, the mask applies), others. A directory needs x to
    be entered: read = r+x (list and open), write = w+x (create, rename, delete). Parent directories are not evaluated."""
    def res(p: str, via: str) -> dict:
        return {"read": "r" in p and "x" in p, "write": "w" in p and "x" in p, "via": via}
    if uid == 0:
        return {"read": True, "write": True, "via": "root"}
    if uid == st["uid"]:
        return res(_bits(st["mode_octal"], 0), "owner")
    entries = [e for e in (acl or []) if e["scope"] == "access"]
    named = next((e for e in entries if e["tag"] == "user" and e["name"] and e["name"] == user), None)
    if named:
        return res(named["effective"], f"acl user {user}")
    matched = []
    if st["group"] in groups:
        own = next((e for e in entries if e["tag"] == "group" and not e["name"]), None)
        matched.append((own["effective"] if own else _bits(st["mode_octal"], 1), f"group {st['group']}"))
    matched += [(e["effective"], f"acl group {e['name']}") for e in entries if e["tag"] == "group" and e["name"] and e["name"] in groups]
    if matched:
        # the kernel checks each permission on its own (open = r, lookup = x, create = w): granted if ANY matching group entry has it
        bits = "".join(c if any(c in m[0] for m in matched) else "-" for c in "rwx")
        return res(bits, ", ".join(m[1] for m in matched))
    return res(_bits(st["mode_octal"], 2), "other")


def _names(v: str | None) -> list[str]:
    return [x for x in re.split(r"[\s,]+", v or "") if x]


def smb_write(share: dict, user: str, groups: set[str]) -> bool:
    """Write access by smb.conf alone: 'read only' (default yes) / writable, then 'read list' and 'write list' (smb.conf(5))."""
    member = lambda lst: any(n == user or (n.startswith(("@", "+")) and n.lstrip("@+&") in groups) for n in _names(lst))
    if member(share.get("write list")):          # checked after read list by Samba and wins over it
        return True
    if member(share.get("read list")):
        return False
    ro = share.get("read only", share.get("readonly"))
    w = share.get("writable", share.get("writeable", share.get("write ok")))
    if ro is not None:
        return ro.strip().lower() in ("no", "false", "0")
    return (w or "").strip().lower() in ("yes", "true", "1")


def verdict(smb_w: bool, fs: dict | None) -> str:
    if fs is None:
        return "unknown"
    if not fs["read"]:
        return "fs_denies"
    if smb_w and not fs["write"]:
        return "fs_denies_write"            # smb.conf allows it, the directory does not: writes fail with access denied
    if not smb_w and fs["write"]:
        return "smb_read_only"              # the directory would allow it, smb.conf does not
    return "write" if smb_w else "read"
