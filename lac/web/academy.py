"""Bounded, unprivileged observations. No helper, action, command input or persisted answers."""
from __future__ import annotations

import ipaddress
import os
import re
import time

from pydantic import BaseModel, ConfigDict, Field

from ..core import validators as V
from ..core.models import join_argv
from ..core.queries.ops import parse_ss


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    lesson: int = Field(ge=1, le=9)
    unit: str = Field(default="nginx.service", max_length=208)
    user_unit: bool = False
    port: int = Field(default=80, ge=1, le=65535)
    probe: bool = False
    route: str = Field(default="/", max_length=160, pattern=r"^/[a-zA-Z0-9_./-]*$")
    path: str = Field(default="/etc/nginx/nginx.conf", max_length=512)
    interface: str = Field(default="lo", max_length=15)
    destination: str = Field(default="127.0.0.1", max_length=45)
    name: str = Field(default="localhost", max_length=253, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9.-]*$")
    since: int | None = Field(default=None, ge=1, le=9999999999)

    def validate_scope(self):
        self.unit = V.unit(self.unit)
        if not self.unit.endswith(".service") or ".." in self.route or "//" in self.route:
            raise ValueError
        self.path = V.abs_path(self.path)
        if "%" in self.destination or not V.IFACE_RE.fullmatch(self.interface):
            raise ValueError
        self.destination = str(ipaddress.ip_address(self.destination))
        self.interface = V.iface(self.interface)


PROPS = ("Id", "LoadState", "ActiveState", "SubState", "UnitFileState", "MainPID",
         "ExecMainStartTimestamp", "ExecMainStartTimestampMonotonic", "InvocationID", "Result", "ReloadResult")


def _tree(text, pid):
    if not pid or pid == "0":
        return None
    rows = [line.split(None, 3) for line in text.splitlines()]
    children, main = {}, None
    for parts in rows:
        if len(parts) == 4:
            children.setdefault(parts[1], []).append(parts)
            if parts[0] == pid:
                main = parts
    if main is None:
        return None
    found, pending, seen = [], [(main, 0)], set()
    while pending and len(found) < 100:
        row, depth = pending.pop()
        if row[0] in seen:
            continue
        seen.add(row[0])
        found.append("  " * min(depth, 8) + " ".join(row))
        pending.extend((child, depth + 1) for child in reversed(children.get(row[0], [])))
    return "\n".join(found + (["…"] if pending else []))


def observe(ex, target, o: Observation, audit):
    o.validate_scope()
    rows = {}
    started = time.time()

    def read(argv, *, codes=(0,), env=None, limit=128 * 1024):
        r = ex.run(argv, timeout=4, max_output=limit, env=env)
        return (r.stdout.rstrip() if r.returncode in codes and not r.truncated else None,
                dict(command=join_argv(argv), exit=r.returncode, at=time.time(), warning=bool(r.stderr.strip())))

    def add(key, group, argv, **kw):
        value, source = read(argv, **kw)
        rows[key] = dict(value=value, group=group, **source)
        return value

    def identity():
        return add("boot", "runtime", ["cat", "/proc/sys/kernel/random/boot_id"])

    boot = identity()
    host = add("node", "runtime", ["uname", "-n"])
    stamp = add("clock", "runtime", ["date", "+%s.%6N %z"])
    epoch = int(stamp.split(".")[0]) if stamp and re.fullmatch(r"\d+\.\d{6} [+-]\d{4}", stamp) else None
    lesson = o.lesson
    scope = ["--user"] if o.user_unit else []
    env = None
    if scope and lesson in (1, 4, 8, 9):
        uid = add("UID", "runtime", ["id", "-u"])
        if not uid or not uid.isdecimal():
            raise ValueError
        env = {"XDG_RUNTIME_DIR": f"/run/user/{int(uid)}"}

    def service():
        text, source = read(["systemctl", *scope, "show", "--no-pager", "-p", ",".join(PROPS), o.unit], env=env)
        props = dict(line.split("=", 1) for line in (text or "").splitlines() if "=" in line)
        for key in PROPS:
            value = props.get(key) or None
            if key in ("MainPID", "ExecMainStartTimestampMonotonic") and value and not value.isdecimal():
                value = None
            if key == "InvocationID" and (not re.fullmatch("[a-f0-9]{32}", value or "") or value == "0" * 32):
                value = None
            rows[key] = dict(value=value, group="loaded" if key == "UnitFileState" else "runtime", **source)
        return tuple(rows[k]["value"] for k in ("Id", "MainPID", "ExecMainStartTimestampMonotonic", "InvocationID"))

    if lesson in (1, 4, 9):
        anchor = service()
        add("is-active", "runtime", ["systemctl", *scope, "is-active", o.unit], codes=(0, 3, 4), env=env)
        add("is-enabled", "config", ["systemctl", *scope, "is-enabled", o.unit], codes=(0, 1), env=env)
        for key in ("is-active", "is-enabled"):
            if not rows[key]["value"]:
                rows[key]["value"] = None
        add("inode · size · mtime", "config", ["stat", "-c", "%i %s %y", "--", o.path])
        tree = add("PID PPID STAT COMM", "runtime", ["ps", "-eo", "pid=,ppid=,stat=,comm="], limit=2**20)
        rows["PID PPID STAT COMM"]["value"] = _tree(tree or "", anchor[1])
        sockets = add("TCP LISTEN", "runtime", ["ss", "-H", "-tulpn", "sport", "=", f":{o.port}"])
        if sockets is not None:
            lines = [x for x in sockets.splitlines() if x.strip()]
            if any(len(x.split()) < 6 for x in lines):
                rows["TCP LISTEN"]["value"] = None
            else:
                rows["TCP LISTEN"]["value"] = "\n".join(
                    s["local"] + " · PID " + (", ".join(str(p["pid"]) for p in s["processes"]) or "?")
                    for s in parse_ss(sockets) if s["proto"].startswith("tcp") and s["state"] == "LISTEN")
        if o.probe:
            for path in dict.fromkeys(["/", o.route]):
                key = "GET " + path
                code = add(key, "probe", ["curl", "-q", "--noproxy", "*", "--max-time", "2", "--max-filesize",
                                         "1048576", "-sS", "-o", "/dev/null", "-w", "%{http_code}",
                                         f"http://127.0.0.1:{o.port}{path}"])
                if not re.fullmatch("[1-5][0-9]{2}", code or ""):
                    rows[key]["value"] = None
        if service() != anchor:
            return {"target": target, "unstable": True}
    elif lesson == 2:
        add("NAME MAJ:MIN TYPE SIZE FSTYPE MOUNTPOINTS", "runtime",
            ["lsblk", "-o", "NAME,MAJ:MIN,TYPE,SIZE,FSTYPE,MOUNTPOINTS"])
        add("SOURCE MAJ:MIN TARGET FSTYPE", "runtime", ["findmnt", "-T", o.path, "-o", "SOURCE,MAJ:MIN,TARGET,FSTYPE"])
        add("df", "runtime", ["df", "-hT", "--", o.path])
        add("du", "runtime", ["du", "-shx", "--", o.path])
        add("fstab", "config", ["findmnt", "--fstab", "-o", "SOURCE,TARGET,FSTYPE"])
        add("swap", "runtime", ["swapon", "--show=NAME,TYPE,SIZE,USED"])
    elif lesson == 3:
        parent = os.path.dirname(o.path)
        add("UID GID groups", "runtime", ["id"])
        add("namei", "runtime", ["namei", "-l", "--", o.path])
        add("mode UID GID inode", "runtime", ["stat", "-c", "%A %a %u %g %i %n", "--", parent, o.path])
        add("ACL · mask", "runtime", ["getfacl", "-p", "--", parent, o.path])
    elif lesson == 5:
        add("UP · LOWER_UP · state", "runtime", ["ip", "link", "show", "dev", o.interface])
        add("inet · inet6", "runtime", ["ip", "addr", "show", "dev", o.interface])
    elif lesson == 6:
        ip = ["ip", "-6" if ":" in o.destination else "-4", "route"]
        add("dev · via · src", "runtime", [*ip, "get", o.destination])
        add("prefix · metric", "runtime", [*ip, "show"])
    elif lesson == 7:
        add("NSS", "config", ["grep", "^hosts:", "/etc/nsswitch.conf"])
        add("IPv4 · NSS", "runtime", ["getent", "ahostsv4", o.name])
        add("A · DNS", "probe", ["dig", "-r", "+time=2", "+tries=1", "+noall", "+comments", "+answer",
                               "+stats", o.name, "A"])
    if lesson in (1, 4, 8, 9):
        if lesson == 8:
            add("boots", "history", ["journalctl", *scope, "--list-boots", "--no-pager", "--utc"], env=env)
            events = audit.query(limit=12, target=ex.target)
            rows["LAC"] = dict(value="\n".join(f'{r["ts"]} {r["action"]} {r["status"]}' for r in reversed(events)),
                               group="history", command="LAC audit DB · target · 12", at=time.time(), exit=None)
        since = f"@{o.since}" if o.since else "-10min"
        entries = add("journal UTC", "history", ["journalctl", *scope, "--no-pager", "--utc", "-b", "-u", o.unit,
                                      "--since", since, "-n", "24", "-o", "short-iso-precise"], env=env)
        if entries == "-- No entries --":
            rows["journal UTC"]["value"] = ""
        if rows["journal UTC"]["warning"] and not rows["journal UTC"]["value"]:
            rows["journal UTC"]["value"] = None
    if identity() != boot:
        return {"target": target, "unstable": True}
    return dict(target=target, node=host, boot=boot, epoch=epoch, started=started, ended=time.time(), rows=rows)
