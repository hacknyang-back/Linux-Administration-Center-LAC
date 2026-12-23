"""Users & groups read model, built from getent through the executor.

Key pitfall handled here: a user's *primary* group membership is NOT listed in
/etc/group (4th field). It only appears as the GID field in /etc/passwd. So group
membership = explicit members (getent group) + users whose passwd GID equals the GID.
"""
from __future__ import annotations

from ..models import TooMuch


def _getent(ex, db: str, key: str | None = None) -> list[list[str]]:
    argv = ["getent", db] + ([key] if key else [])
    r = ex.run(argv)
    if r.returncode != 0:
        return []
    return [line.split(":") for line in r.stdout.splitlines() if line.strip()]


def login_defs(ex) -> dict:
    vals = {"UID_MIN": 1000, "UID_MAX": 60000, "GID_MIN": 1000, "GID_MAX": 60000}
    try:
        text = ex.read_text("/etc/login.defs")
    except OSError:
        return vals
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] in vals:
            try:
                vals[parts[0]] = int(parts[1])
            except ValueError:
                pass
    return vals


def shells(ex) -> list[str]:
    out = {}          # in the order of the file, each once
    try:
        for line in ex.read_text("/etc/shells").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                out[line] = None
    except OSError:
        out = {"/bin/bash": None, "/bin/sh": None}
    return list(out | {"/usr/sbin/nologin": None, "/bin/false": None})


def passwd_entries(ex, name: str | None = None) -> list[dict]:
    res = []
    for f in _getent(ex, "passwd", name):
        if len(f) < 7:
            continue
        res.append({"name": f[0], "uid": int(f[2]), "gid": int(f[3]), "comment": f[4],
                    "home": f[5], "shell": f[6]})
    return res


def group_entries(ex, name: str | None = None) -> list[dict]:
    res = []
    for f in _getent(ex, "group", name):
        if len(f) < 4:
            continue
        res.append({"name": f[0], "gid": int(f[2]),
                    "members": [m for m in f[3].split(",") if m]})
    return res


def user(ex, name: str) -> dict | None:
    e = passwd_entries(ex, name)
    return e[0] if e else None


def group(ex, name: str) -> dict | None:
    e = group_entries(ex, name)
    return e[0] if e else None


def _memberships(n: int):
    """Thousands of accounts and groups with the same number or name: every one of them would list all the others."""
    if n > 1_000_000:
        raise TooMuch(f"{n:,} group memberships")


def list_users(ex, lock_status: dict | None = None) -> dict:
    defs = login_defs(ex)
    users = passwd_entries(ex)
    groups = group_entries(ex)
    gid_name = {g["gid"]: g["name"] for g in groups}
    supp: dict[str, list[str]] = {}
    for g in groups:
        for m in g["members"]:
            supp.setdefault(m, []).append(g["name"])
    _memberships(sum(len(supp.get(u["name"], ())) for u in users))
    for u in users:
        u["primary_group"] = gid_name.get(u["gid"], str(u["gid"]))
        u["groups"] = sorted(set(supp.get(u["name"], [])) - {u["primary_group"]})
        u["system"] = not (defs["UID_MIN"] <= u["uid"] <= defs["UID_MAX"]) or u["uid"] == 0
        u["login"] = not u["shell"].endswith(("nologin", "false"))
        if lock_status is not None:
            u["status"] = lock_status.get(u["name"])
    return {"users": users, "login_defs": defs}


def list_groups(ex) -> dict:
    defs = login_defs(ex)
    users = passwd_entries(ex)
    groups = group_entries(ex)
    by_gid: dict[int, list[str]] = {}
    for u in users:
        by_gid.setdefault(u["gid"], []).append(u["name"])
    _memberships(sum(len(by_gid.get(g["gid"], ())) for g in groups))
    for g in groups:
        primary = list(by_gid.get(g["gid"], ()))
        g["primary_members"] = primary                    # from /etc/passwd GID
        g["all_members"] = sorted(set(primary) | set(g["members"]))
        g["system"] = not (defs["GID_MIN"] <= g["gid"] <= defs["GID_MAX"]) or g["gid"] == 0
    return {"groups": groups, "login_defs": defs}


def parse_passwd_status(text: str) -> dict:
    """`passwd -S -a` lines: name STATUS date min max warn inactive."""
    res = {}
    for line in text.splitlines():
        p = line.split()
        if len(p) >= 2:
            res[p[0]] = {"P": "active", "L": "locked", "NP": "no_password"}.get(p[1], p[1])
    return res
