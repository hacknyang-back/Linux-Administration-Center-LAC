"""Read models for network, firewall, processes, ports, services, logs, packages, cron, storage."""
from __future__ import annotations

import json
import re

from .. import cronexpr
from ..actions import network as NET
from ..actions import scheduler as CRON
from ..actions import storage as STO
from ..executor import listing, small
from ..models import TooMuch, plain_json


def _json(ex, argv, default):
    return plain_json(ex.run(argv, **small(ex)).stdout, default)


# ------------------------------------------------------------------ network
def network(ex) -> dict:
    addrs = _json(ex, ["ip", "-j", "addr", "show"], [])
    routes4 = _json(ex, ["ip", "-j", "route", "show"], [])
    routes6 = _json(ex, ["ip", "-j", "-6", "route", "show"], [])
    r = ex.run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device", "status"])
    devs = {}
    for line in r.stdout.splitlines():
        p = NET._split_t(line)
        if len(p) >= 4:
            devs[p[0]] = {"type": p[1], "state": p[2], "connection": p[3]}
    ifaces = []
    for a in addrs:
        name = a.get("ifname")
        ifaces.append({
            "name": name, "mac": a.get("address"), "mtu": a.get("mtu"), "state": a.get("operstate"),
            "flags": a.get("flags", []), "link_type": a.get("link_type"),
            "ipv4": [f"{x['local']}/{x['prefixlen']}" for x in a.get("addr_info", []) if x.get("family") == "inet"],
            "ipv6": [f"{x['local']}/{x['prefixlen']}" for x in a.get("addr_info", []) if x.get("family") == "inet6"],
            "dynamic": any(x.get("dynamic") for x in a.get("addr_info", []) if x.get("family") == "inet"),
            "nm": devs.get(name),
        })
    r = ex.run(["resolvectl", "dns"])
    dns = []
    for line in r.stdout.splitlines():
        m = re.match(r"^(Global|Link \d+ \(([^)]+)\)):\s*(.*)$", line)
        if m:
            dns.append({"scope": m.group(2) or "global", "servers": m.group(3).split()})
    try:
        resolv = ex.read_text("/etc/resolv.conf")
    except OSError:
        resolv = ""
    r = ex.run(["ls", "-l", "/etc/netplan"])
    return {"interfaces": ifaces, "routes4": routes4, "routes6": routes6, "connections": NET.connections(ex),
            "default_devices": sorted(NET.default_route_devices(ex)), "dns": dns,
            "resolv_conf": "\n".join(l for l in resolv.splitlines() if l and not l.startswith("#")),
            "netplan_files": r.stdout, "manager": "NetworkManager" if devs else "unknown",
            "nm_running": ex.run(["systemctl", "is-active", "NetworkManager"]).stdout.strip() == "active",
            "hostname": ex.run(["hostname"]).stdout.strip(), "hosts": NET.hosts_entries(ex)}


CONN_PROPS = ["connection.id", "connection.uuid", "connection.type", "connection.interface-name", "connection.autoconnect",
              "ipv4.method", "ipv4.addresses", "ipv4.gateway", "ipv4.dns", "ipv4.ignore-auto-dns",
              "ipv6.method", "GENERAL.STATE", "IP4.ADDRESS", "IP4.GATEWAY", "IP4.DNS"]


def connection(ex, uuid: str) -> dict:
    r = ex.run(["nmcli", "-t", "connection", "show", uuid])          # default fields: settings + GENERAL + IP4 (runtime); -f all omits IP4
    props = {}
    for line in r.stdout.splitlines():
        k, _, v = line.partition(":")
        props.setdefault(k, v)
        if k.startswith("IP4.ADDRESS") or k.startswith("IP4.DNS"):
            props.setdefault(k.split("[")[0] + "_all", []).append(v)
    ctype = props.get("connection.type", "")
    mtu_prop = NET.MTU_PROP.get(ctype)
    return {"uuid": uuid, "id": props.get("connection.id"), "type": ctype,
            "interface": props.get("connection.interface-name"), "autoconnect": props.get("connection.autoconnect") == "yes",
            "method": props.get("ipv4.method"), "addresses": [x for x in props.get("ipv4.addresses", "").split(",") if x.strip()],
            "gateway": props.get("ipv4.gateway", "").replace("--", ""), "dns": [x for x in props.get("ipv4.dns", "").split(",") if x.strip()],
            "mtu": props.get(mtu_prop, "") if mtu_prop else None, "mtu_supported": bool(mtu_prop),
            "state": props.get("GENERAL.STATE", ""), "runtime_addresses": props.get("IP4.ADDRESS_all", []),
            "runtime_gateway": props.get("IP4.GATEWAY", ""), "runtime_dns": props.get("IP4.DNS_all", []),
            "routes": NET.split_routes(props.get("ipv4.routes", "")), "ipv6_method": props.get("ipv6.method")}


# ------------------------------------------------------------------ firewall
def firewall(ex, read_result=None) -> dict:
    """read_result: ActionResult of firewall.read (privileged) or None if unavailable."""
    ver = ex.run(["iptables", "--version"]).stdout.strip()
    alt = ex.run(["update-alternatives", "--query", "iptables"]).stdout
    link = re.search(r"^Value:\s*(\S+)", alt, re.M)
    try:
        ufw_conf = ex.read_text("/etc/ufw/ufw.conf")
        ufw_boot = re.search(r"^ENABLED=(\w+)", ufw_conf, re.M)
    except OSError:
        ufw_boot = None
    info = {"iptables_version": ver, "iptables_backend": "nf_tables" if "nf_tables" in ver else ("legacy" if "legacy" in ver else "?"),
            "iptables_link": link.group(1) if link else "",
            "ufw_installed": ex.which("ufw") is not None, "nft_installed": ex.which("nft") is not None,
            "ufw_enabled_at_boot": (ufw_boot.group(1) == "yes") if ufw_boot else None,
            "nftables_service": ex.run(["systemctl", "is-active", "nftables"]).stdout.strip(),
            "ufw_service": ex.run(["systemctl", "is-active", "ufw"]).stdout.strip(), "privileged": False}
    if not read_result or read_result.status == "permission_required" or not read_result.steps:
        return info
    # By position, in firewall.read's plan order: the display text depends on the transport (`ssh … 'sudo -n -- ufw status'`).
    # A command that failed sets nothing: a value that was not read is absent, never "inactive" or an empty list.
    out = [s.stdout if s.returncode == 0 else None for s in read_result.steps] + [None] * 6
    verbose, numbered, nft, ipt, ip6t, legacy = out[:6]
    info["privileged"] = any(x is not None for x in out)
    if verbose is not None:
        info["ufw_active"] = "Status: active" in verbose
        m = re.search(r"Default: (.*)", verbose)
        info["ufw_defaults"] = m.group(1) if m else ""
        m = re.search(r"Logging: (.*)", verbose)
        info["ufw_logging"] = m.group(1) if m else ""
    if numbered is not None:
        rules = []
        for line in numbered.splitlines():
            m = re.match(r"^\[\s*(\d+)\]\s+(.*)$", line)
            if m:
                text = re.sub(r"\s+", " ", m.group(2)).strip()
                parts = re.split(r"\s{2,}", m.group(2).strip())
                rules.append({"number": int(m.group(1)), "text": text, "to": parts[0] if parts else "",
                              "action": parts[1] if len(parts) > 1 else "", "from": parts[2] if len(parts) > 2 else "",
                              "v6": "(v6)" in text})
        info["ufw_rules"] = rules
    if nft is not None:
        tables = _nft_tables(nft)
        info["nft_tables"] = [{"family": f, "name": n, "ufw_chains": len(re.findall(r"chain ufw6?-", text))} for (f, n), text in tables.items()]
        info["nft_ruleset"] = nft
        info["nft_lac_table"] = tables.get(("inet", "lac_filter"), "")
        info["nft_ufw_chain_count"] = len(re.findall(r"chain ufw6?-", nft))
    if ipt is not None:
        info["iptables_rules"] = ipt
        info["iptables_ufw_chains"] = sorted(set(re.findall(r"^-N (ufw-\S+)", ipt, re.M)))
    if ip6t is not None:
        info["ip6tables_rules"] = ip6t
    if legacy is not None:
        info["iptables_legacy_rules"] = legacy.strip()
    return info


def _nft_tables(nft: str) -> dict[tuple[str, str], str]:
    """{(family, name): "table … { … }"}: a table ends at the first '}' at the beginning of a line."""
    out, head, start = {}, None, 0
    for m in re.finditer(r"^(?:table (\w+) (\S+) \{|\})", nft, re.M):
        if m[1]:
            head, start = (m[1], m[2]), m.start()
            out.setdefault(head, "")
        elif head:
            out[head] = out[head] or nft[start:m.end()]
            head = None
    return out


# ------------------------------------------------------------------ processes & ports
def processes(ex) -> list[dict]:
    r = ex.run(["ps", "-eo", "pid,ppid,user:32,pcpu,pmem,rss,stat,ni,etimes,comm,args", "--no-headers", "--sort=-pcpu"])
    out = []
    for line in r.stdout.splitlines():
        p = line.split(None, 10)
        if len(p) < 10:
            continue
        out.append({"pid": int(p[0]), "ppid": int(p[1]), "user": p[2], "cpu": float(p[3]), "mem": float(p[4]),
                    "rss": int(p[5]) * 1024, "stat": p[6], "ni": p[7], "elapsed": int(p[8]), "comm": p[9],
                    "args": p[10] if len(p) > 10 else p[9],
                    # by parent, not by the "[name]" look: any program can give itself such a name and would be hidden from the list
                    "kernel": int(p[0]) == 2 or int(p[1]) == 2})
    return out


def unit_of_cgroup(text: str) -> str | None:
    """/proc/PID/cgroup (v2: '0::/system.slice/ssh.service') → the innermost .service/.scope unit."""
    path = next((ln.split("::", 1)[1] for ln in text.splitlines() if ln.startswith("0::")), "")
    return next((p for p in reversed(path.split("/")) if p.endswith((".service", ".scope"))), None)


def process_detail(ex, pid: int) -> dict:
    """/proc/PID/{status,cmdline,cgroup,limits} + parent chain and children from one ps listing (like pstree -s / --ppid)."""
    def rd(name):
        try:
            return ex.read_text(f"/proc/{pid}/{name}")
        except OSError:
            return ""
    status = dict((k.strip(), v.strip()) for k, _, v in (ln.partition(":") for ln in rd("status").splitlines()) if k)
    if not status:
        return {"pid": pid, "exists": False}
    rows = {}
    for ln in ex.run(["ps", "-eo", "pid=,ppid=,user=,comm="]).stdout.splitlines():
        f = ln.split(None, 3)
        if len(f) == 4:
            rows[int(f[0])] = {"pid": int(f[0]), "ppid": int(f[1]), "user": f[2], "comm": f[3]}
    chain, cur = [], rows.get(pid, {}).get("ppid")
    while cur and cur in rows and len(chain) < 30:
        chain.append(rows[cur])
        cur = rows[cur]["ppid"]
    keep = ("Name", "State", "PPid", "Uid", "Gid", "Threads", "VmRSS", "VmSize", "voluntary_ctxt_switches", "nonvoluntary_ctxt_switches")
    limits = [ln for ln in rd("limits").splitlines() if ln.startswith(("Max open files", "Max processes", "Max core file size", "Max cpu time"))]
    cg = rd("cgroup")
    return {"pid": pid, "exists": True, "status": {k: status.get(k, "") for k in keep},
            "cmdline": rd("cmdline").replace("\0", " ").strip(), "unit": unit_of_cgroup(cg),
            "cgroup": next((ln.split("::", 1)[1] for ln in cg.splitlines() if ln.startswith("0::")), ""),
            "ancestors": list(reversed(chain)), "children": [r for r in rows.values() if r["ppid"] == pid][:100], "limits": limits}


_SS_OWNERS = re.compile(r'users:\((\("[^"]*",pid=\d+,fd=\d+\)(?:,\("[^"]*",pid=\d+,fd=\d+\))*)\)\s*')


def ss_owners(text: str) -> list[dict] | None:
    """The processes in one line of `ss -p` (or the part from "users:" on): [{"name", "pid"}], [] when ss names none.
    None = the owner is not known. ss prints a program's name as it is, and a program can call itself `x",pid=1,fd=3)`: so the whole
    text must have the form that ss writes, otherwise none of it is believed."""
    _, sep, rest = text.partition("users:(")
    if not sep:
        return []
    m = _SS_OWNERS.fullmatch(sep + rest)
    return [{"name": n, "pid": int(p)} for n, p in re.findall(r'\("([^"]*)",pid=(\d+),fd=\d+\)', m[1])] if m else None


def parse_ss(text: str, with_state: bool = True) -> list[dict]:
    out = []
    for line in text.splitlines():
        p = line.split()
        if len(p) < 5:
            continue
        if with_state:
            netid, state, rq, sq, local, peer = p[:6]
            rest = " ".join(p[6:])
        else:
            netid, rq, sq, local, peer = p[:5]
            state, rest = "ESTAB", " ".join(p[5:])
        host, _, port = local.rpartition(":")
        procs = ss_owners(rest)
        out.append({"proto": netid, "state": state, "local": local, "address": host.strip("[]"), "port": port,
                    "peer": peer, "processes": procs or [], **({"owner_unknown": rest} if procs is None else {})})
    return out


def ports(ex, priv_result=None) -> dict:
    if priv_result and priv_result.status == "success" and len(priv_result.steps) >= 2:
        listen, estab, priv = priv_result.steps[0].stdout, priv_result.steps[1].stdout, True
    else:
        listen = ex.run(["ss", "-H", "-tulpn"]).stdout
        estab = ex.run(["ss", "-H", "-tunp", "state", "established"]).stdout
        priv = False
    return {"listening": parse_ss(listen), "established": parse_ss(estab, with_state=False), "privileged": priv}


# ------------------------------------------------------------------ services
def default_target(ex) -> str:
    return ex.run(["systemctl", "get-default"]).stdout.strip()


def services(ex) -> list[dict]:
    r = ex.run(["systemctl", "list-units", "--type=service", "--all", "--no-legend", "--plain", "--no-pager"])
    units = {}
    for line in r.stdout.splitlines():
        p = line.split(None, 4)
        if len(p) >= 4:
            units[p[0]] = {"unit": p[0], "load": p[1], "active": p[2], "sub": p[3], "description": p[4] if len(p) > 4 else "",
                           "enabled": ""}
    r = ex.run(["systemctl", "list-unit-files", "--type=service", "--no-legend", "--no-pager"])
    for line in r.stdout.splitlines():
        p = line.split()
        if len(p) >= 2:
            u = units.setdefault(p[0], {"unit": p[0], "load": "", "active": "inactive", "sub": "dead", "description": ""})
            u["enabled"] = p[1]
    return sorted(units.values(), key=lambda u: u["unit"])


SHOW_PROPS = ["Id", "Description", "LoadState", "ActiveState", "SubState", "UnitFileState", "UnitFilePreset", "FragmentPath",
              "MainPID", "ExecMainStartTimestamp", "MemoryCurrent", "CPUUsageNSec", "TasksCurrent", "User", "Restart", "Type",
              "Wants", "After", "WantedBy", "Documentation", "ActiveEnterTimestamp"]


def service_detail(ex, unit: str) -> dict:
    r = ex.run(["systemctl", "show", unit, "-p", ",".join(SHOW_PROPS), "--no-pager"])
    props = dict(line.split("=", 1) for line in r.stdout.splitlines() if "=" in line)
    status = ex.run(["systemctl", "status", unit, "--no-pager", "-n", "0"]).stdout
    cat = ex.run(["systemctl", "cat", unit, "--no-pager"])
    return {"unit": unit, "props": props, "status": status, "unit_file": cat.stdout if cat.returncode == 0 else ""}


# ------------------------------------------------------------------ logs
PRIORITIES = ["emerg", "alert", "crit", "err", "warning", "notice", "info", "debug"]
SINCE_RE = re.compile(r"^(today|yesterday|now|-\d+(s|min|m|h|d|w)|\d{4}-\d{2}-\d{2}( \d{2}:\d{2}(:\d{2})?)?)$")


MAX_ENTRY = 1 << 20          # one journal entry as JSON


def _field(j: dict, key: str, default=""):
    """One journal field as text. Any local account can log through /run/systemd/journal/socket with fields of its own choice:
    a field sent twice arrives as a list, and binary data as a list of byte values."""
    v = j.get(key, default)
    if isinstance(v, list):
        if v and all(isinstance(x, int) and 0 <= x < 256 for x in v):
            return bytes(v).decode(errors="replace")
        return "\n".join(bytes(x).decode(errors="replace") if isinstance(x, list) and all(isinstance(b, int) and 0 <= b < 256 for b in x)
                         else str(x) for x in v)
    return default if v is None else v if isinstance(v, (str, int)) else str(v)


def _int_field(j: dict, key: str, default: int) -> int:
    try:
        return int(_field(j, key, default))
    except (TypeError, ValueError):
        return default


def journal(ex, unit=None, priority=None, since=None, until=None, grep=None, lines=200, kernel=False, boot=False,
            identifier=None) -> dict:
    lines = max(1, min(int(lines), 5000))
    argv = ["journalctl", "--no-pager", "-o", "json", "-n", str(lines)]
    if unit:
        argv += ["-u", unit]
    if identifier:
        argv += ["-t", identifier]
    if priority:
        argv += ["-p", priority]
    if since:
        argv += ["--since", since]
    if until:
        argv += ["--until", until]
    if grep:
        argv += ["-g", grep, "--case-sensitive=false"]
    if kernel:
        argv += ["-k"]
    if boot:
        argv += ["-b"]
    r = ex.run(argv, timeout=60, **listing(ex))
    entries = []
    for line in r.stdout.split("\n", lines)[:lines]:          # not more than was asked for, whatever came
        try:
            j = json.loads(line) if len(line) <= MAX_ENTRY else None       # journalctl leaves out any longer field itself (null)
        except ValueError:
            continue
        if not isinstance(j, dict):
            continue
        # one entry that cannot be read must not hide all the others
        pri = _int_field(j, "PRIORITY", 6)
        entries.append({"ts": _int_field(j, "__REALTIME_TIMESTAMP", 0) / 1e6, "priority": pri if 0 <= pri <= 7 else 6,
                        "ident": _field(j, "SYSLOG_IDENTIFIER") or _field(j, "_COMM"), "unit": _field(j, "_SYSTEMD_UNIT"),
                        "pid": _field(j, "_PID"), "message": _field(j, "MESSAGE"), "host": _field(j, "_HOSTNAME")})
    entries.reverse()
    return {"entries": entries, "command": argv, "returncode": r.returncode, "stderr": r.stderr.strip()[:500]}


def log_files(ex) -> list[dict]:
    out = []
    for e in ex.list_dir("/var/log"):
        if e["type"] == "file" and not re.search(r"\.(gz|\d+)$", e["name"]):
            out.append({"path": e["path"], "name": e["name"], "size": e["size"], "mtime": e["mtime"],
                        "readable": e["access"]["r"] if "access" in e else ex.access(e["path"], "r"), "owner": e["owner"], "group": e["group"]})
    return sorted(out, key=lambda x: x["name"])


# ------------------------------------------------------------------ packages
def installed_packages(ex) -> list[dict]:
    r = ex.run(["dpkg-query", "-W", "-f=${Package}\t${Version}\t${Installed-Size}\t${db:Status-Abbrev}\t${Architecture}\t${Priority}\t${Section}\t${binary:Summary}\n"])
    out = []
    for line in r.stdout.splitlines():
        p = line.split("\t")
        if len(p) >= 8 and p[3][1:2] == "i":          # ii installed, hi installed + held (apt-mark hold)
            out.append({"name": p[0], "version": p[1], "size_kb": int(p[2] or 0), "arch": p[4], "priority": p[5],
                        "section": p[6], "summary": p[7], "held": p[3][:1] == "h"})
    return out


def search_packages(ex, term: str) -> list[dict]:
    r = ex.run(["apt-cache", "search", "--names-only", "--", term])
    out = []
    for line in r.stdout.splitlines()[:300]:
        name, _, summary = line.partition(" - ")
        out.append({"name": name.strip(), "summary": summary.strip()})
    return out


def upgradable(ex) -> list[dict]:
    r = ex.run(["apt", "list", "--upgradable"])
    out = []
    for line in r.stdout.splitlines():
        m = re.match(r"^([^/]+)/(\S+)\s+(\S+)\s+(\S+)\s+\[upgradable from: ([^\]]+)\]", line)
        if m:
            out.append({"name": m.group(1), "suite": m.group(2), "new": m.group(3), "arch": m.group(4), "old": m.group(5)})
    return out


def package_detail(ex, name: str) -> dict:
    pol = ex.run(["apt-cache", "policy", "--", name]).stdout
    show = ex.run(["apt-cache", "show", "--no-all-versions", "--", name]).stdout
    files = ex.run(["dpkg", "-L", "--", name])
    inst = files.returncode == 0
    # dpkg --verify: one line per file whose content/metadata differs from the package (e.g. '??5??????  c /etc/x'; c = conffile)
    ver = ex.run(["dpkg", "--verify", "--", name]) if inst else None
    return {"name": name, "policy": pol, "show": show, "files": files.stdout.splitlines()[:400] if inst else [],
            "held": name in ex.run(["apt-mark", "showhold"]).stdout.split(),
            "depends": ex.run(["apt-cache", "depends", "--no-recommends", "--no-suggests", "--", name]).stdout,
            "rdepends": ex.run(["apt-cache", "rdepends", "--installed", "--", name]).stdout if inst else "",
            "verify": None if ver is None else {"rc": ver.returncode, "lines": [x for x in ver.stdout.splitlines() if x.strip()][:200]}}


def package_owner(ex, path: str) -> dict:
    r = ex.run(["dpkg", "-S", "--", path])
    owners = [o.strip() for ln in r.stdout.splitlines() if ":" in ln and not ln.startswith("diversion by")
              for o in ln.split(": ", 1)[0].split(",")]           # 'a, b: /path' when several packages share a directory
    return {"path": path, "owners": owners, "output": (r.stdout or r.stderr).strip()}


# ------------------------------------------------------------------ cron
MAX_CRON_LINES = 20_000          # cron itself refuses a user's crontab with more than 10,000


def parse_crontab(text: str, lang: str) -> list[dict]:
    out, all_lines = [], text.splitlines()
    if len(all_lines) > MAX_CRON_LINES:
        raise TooMuch(f"a crontab with {len(all_lines):,} lines")
    for i, line in enumerate(all_lines, 1):
        raw = line
        s = line.strip()
        entry = {"line": i, "raw": raw, "hash": CRON.line_hash(raw), "kind": "other"}
        if not s:
            entry["kind"] = "blank"
        elif re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*=", s):
            entry["kind"] = "env"
        else:
            disabled = s.startswith("#")
            body = s.lstrip("#").strip() if disabled else s
            sched, cmd = _split_sched(body)
            if sched:
                entry.update(kind="job", enabled=not disabled, schedule=sched, command=cmd,
                             description=cronexpr.describe(sched, lang))
                try:
                    entry["next"] = cronexpr.next_runs(sched, 3)
                except cronexpr.CronError:
                    entry["next"] = []
            elif s.startswith("#"):
                entry["kind"] = "comment"
        out.append(entry)
    return out


def _split_sched(body: str):
    if body.startswith("@"):
        p = body.split(None, 1)
        if p[0] in cronexpr.MACROS or p[0] == "@reboot":
            return p[0], p[1] if len(p) > 1 else ""
        return None, None
    p = body.split(None, 5)
    if len(p) == 6:
        try:
            cronexpr.validate(" ".join(p[:5]))
            return " ".join(p[:5]), p[5]
        except cronexpr.CronError:
            return None, None
    return None, None


def system_cron(ex, lang: str) -> dict:
    files = []
    for path in ["/etc/crontab"] + [e["path"] for e in (ex.list_dir("/etc/cron.d") if ex.exists("/etc/cron.d") else [])]:
        try:
            text = ex.read_text(path)
        except OSError:
            continue
        jobs = []
        for e in parse_crontab(text, lang):
            if e["kind"] == "other":
                p = e["raw"].split(None, 6)
                if len(p) == 7:
                    try:
                        cronexpr.validate(" ".join(p[:5]))
                        jobs.append({"line": e["line"], "schedule": " ".join(p[:5]), "user": p[5], "command": p[6],
                                     "description": cronexpr.describe(" ".join(p[:5]), lang)})
                    except cronexpr.CronError:
                        pass
        files.append({"path": path, "jobs": jobs})
    periodic = {}
    for d in ("hourly", "daily", "weekly", "monthly"):
        path = f"/etc/cron.{d}"
        periodic[d] = sorted(e["name"] for e in ex.list_dir(path) if not e["name"].startswith(".")) if ex.exists(path) else []
    timers = ex.run(["systemctl", "list-timers", "--all", "--no-pager"]).stdout
    return {"files": files, "periodic": periodic, "timers": timers}


# ------------------------------------------------------------------ storage
def storage(ex) -> dict:
    from ..actions.partition import part_info
    devs = STO.lsblk(ex)

    def add_parts(nodes):          # in place: number and start (bytes) of every partition, for the next-free default
        for n in nodes:
            if n.get("type") == "part":
                n.update(part_info(ex, n.get("name", "")))
            add_parts(n.get("children") or [])
    add_parts(devs)
    mounts = _json(ex, ["findmnt", "-J", "-o", "TARGET,SOURCE,FSTYPE,OPTIONS,SIZE,USED,AVAIL,USE%"], {}).get("filesystems", [])
    loops = _json(ex, ["losetup", "-J", "-l"], {}).get("loopdevices", [])
    luks = [d for d in STO._flatten(devs) if d.get("fstype") == "crypto_LUKS"]
    for l in luks:
        l["opened_as"] = [c.get("path") for c in (l.get("children") or [])]
    mappers = []
    if ex.exists("/dev/mapper"):
        mappers = [e["name"] for e in ex.list_dir("/dev/mapper") if e["name"] != "control"]
    return {"devices": devs, "mounts": mounts, "loops": loops, "luks": luks, "mappers": mappers, "fstab": STO.fstab_entries(ex)}
