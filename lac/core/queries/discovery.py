"""Live service discovery for the topology page (v1.1): what really runs on ONE server, read from that server.

Chain per service (reusing the Infrastructure catalog): package (dpkg-query) → systemd unit (systemctl show) →
processes (cgroup.procs + MainPID) → listening sockets (ss, owner by PID only when ss ran as root) → configuration
file (stat) → actions (detail page, editor, logs). No port scanner: only the server's own socket table is read.

States are kept apart on purpose — a LISTEN socket is not "reachable from outside":
  running        unit active and every catalog port of it is owned by one of its processes
  running_noport unit active, but none of its ports is listening (or listening only on a port we do not know)
  running_client unit active and it is a client by design (systemd-timesyncd syncs time but serves nobody: no port)
  port_conflict  unit wanted (active or failed) and a catalog port is held by ANOTHER program
  owner_unknown  unit active, port in use, but the socket owner is unknown (ss without root)
  failed         unit failed
  stopped        package installed, unit inactive
  config_only    package removed but not purged (dpkg "rc") or the main config file exists without the package
  not_installed  package not installed, no config file
  not_checked    the query itself could not run (target unreachable, command missing)
"""
from __future__ import annotations

import os
import time
from pathlib import Path

from ..actions import infra as IN

# names a process or unit may carry for the same service (deduplicated into one node)
ALIASES = {"ssh": ["ssh", "sshd"], "mariadb": ["mariadb", "mariadbd", "mysql", "mysqld"], "apache": ["apache2", "httpd"],
           "nginx": ["nginx"], "samba": ["smbd", "nmbd", "samba"], "dns": ["named", "bind9"], "dhcp": ["dhcpd", "isc-dhcp-server"],
           "nfs": ["nfsd", "nfs-server", "rpc.mountd"], "tomcat": ["tomcat9", "java"], "time": ["systemd-timesyncd", "chronyd", "chrony"]}
CLIENT_UNITS = {"systemd-timesyncd"}   # active but never listening, by design
CACHE_TTL = 20.0
_cache: dict = {}


def _dpkg_states(ex, pkgs: list[str]) -> dict:
    """{pkg: 'ii' | 'rc' | 'un' …} straight from dpkg (parse_dpkg keeps only installed ones)."""
    r = ex.run(["dpkg-query", "-W", "-f", "${Package}\t${db:Status-Abbrev}\n", *pkgs])
    out = {}
    for ln in r.stdout.splitlines():
        p = ln.split("\t")
        if len(p) >= 2:
            out[p[0]] = p[1].strip()
    return out


def _existing(ex, paths: list[str]) -> set[str]:
    """Which of these files exist (one stat call; missing ones are simply not printed)."""
    if not paths:
        return set()
    r = ex.run(["stat", "-c", "%n", "--", *paths])
    return {ln.strip() for ln in r.stdout.splitlines() if ln.strip()}


def _alias_of(proc: str) -> str | None:
    for sid, names in ALIASES.items():
        if proc in names:
            return sid
    return None


def classify(svc: dict, dpkg: dict, have: set[str], owners_known: bool) -> dict:
    installed = any(svc["packages"].values())
    units = [u for u in svc["units"] if u["LoadState"] == "loaded"]
    active = [u for u in units if u["ActiveState"] == "active"]
    failed = [u for u in units if u["ActiveState"] == "failed"]
    ports = svc["ports"]
    conf_present = [c for c in svc["configs"] if c in have]
    removed = [p for p, s in dpkg.items() if p in svc["packages"] and s.startswith("rc")]
    held = [p for p in ports if p["state"] == "other"]
    mine = [p for p in ports if p["state"] == "listening"]
    unknown = [p for p in ports if p["state"] == "unknown"]
    tables = " ".join(svc.get("unread") or [])
    if "dpkg-query" in tables or "systemctl" in tables:
        state = "not_checked"            # package or unit table unread: neither "not installed" nor "stopped" is known
    elif not installed:
        state = "config_only" if (removed or conf_present) else "not_installed"
    elif held and (active or failed):
        state = "port_conflict"
    elif failed and not active:
        state = "failed"
    elif not active:
        state = "stopped"
    elif any(p["state"] == "unread" for p in ports):
        state = "not_checked"            # running, but the socket table could not be read
    elif mine:
        state = "running"
    elif unknown:
        state = "owner_unknown"
    elif all(u["unit"] in CLIENT_UNITS for u in active):
        state = "running_client"
    else:
        state = "running_noport"
    return {"state": state, "installed": installed, "active_units": [u["unit"] for u in active], "failed_units": [u["unit"] for u in failed],
            "removed_packages": removed, "configs_present": conf_present,
            "pids": sorted({int(u["MainPID"]) for u in active if str(u.get("MainPID", "")).isdigit() and u["MainPID"] != "0"}),
            # None when an owner is unknown and nothing is known to be held: "no conflict" was not observed
            "conflicts": None if unknown and not held else [{"port": p["port"], "held_by": p["others"]} for p in held]}


def local_links(ss_text: str, serving: dict[str, str]) -> list[dict]:
    """Established TCP connections with BOTH ends on this server, grouped by the catalog service that listens on the server
    end. `ss -tnH state established` lists such a connection twice (once from each end), so a line whose mirror is also
    there is local; one from another machine has no mirror. Columns: Recv-Q Send-Q Local:Port Peer:Port."""
    def norm(a: str) -> str:        # a dual-stack socket shows an IPv4 peer as [::ffff:a.b.c.d]:port; the other end as a.b.c.d:port
        return a[8:].replace("]:", ":", 1) if a.startswith("[::ffff:") and "." in a else a
    pairs = [(norm(p[2]), norm(p[3])) for p in (ln.split() for ln in ss_text.splitlines()) if len(p) >= 4]
    seen, out = set(pairs), {}
    for loc, peer in pairs:
        port = loc.rsplit(":", 1)[-1]
        if (peer, loc) not in seen or port not in serving:
            continue
        g = out.setdefault(port, {"to": serving[port], "port": f"{port}/tcp", "count": 0, "clients": set()})
        g["count"] += 1
        g["clients"].add(peer.rsplit(":", 1)[0].strip("[]"))
    return [{**g, "clients": sorted(g["clients"])} for _, g in sorted(out.items(), key=lambda kv: int(kv[0]))]


def discover(ex, ss_root: str | None, *, manager: dict | None = None, remote: bool = False) -> dict:
    """ss_root: `ss -ltnupH` run as root on the target (socket owners), or None when that was refused."""
    t0 = time.time()
    st = IN.status(ex, ss_root)
    owners_known = ss_root is not None
    pkgs = sorted({p for s in st["services"] for p in s["packages"]})
    dpkg = _dpkg_states(ex, pkgs)
    have = _existing(ex, sorted({c for s in st["services"] for c in s["configs"]}))
    # the socket table as this account sees it: owners of its own processes are visible without root (the LAC manager)
    socks = [] if st.get("sockets_unread") else IN.parse_ss(ss_root if owners_known else ex.run(["ss", "-ltnupH"]).stdout)
    services, claimed = [], set()
    for s in st["services"]:
        c = classify(s, dpkg, have, owners_known)
        for p in s["ports"]:
            if p["state"] in ("listening", "unknown") and c["state"] not in ("not_installed", "config_only", "stopped"):
                claimed.add(p["port"])
        services.append({**s, **c, "aliases": ALIASES.get(s["id"], [])})
    # a port two installed services both want (nginx and apache on 80) AND something listens on: flag it on both even if
    # only one runs. A port nobody listens on (443 without TLS sites) is not worth a warning.
    wanted: dict[str, list[str]] = {}
    in_use: set[str] = set()
    for s in services:
        if s["installed"]:
            for p in s["ports"]:
                wanted.setdefault(p["port"], []).append(s["id"])
                if p["state"] != "closed":
                    in_use.add(p["port"])
    shared = {p: ids for p, ids in wanted.items() if len(ids) > 1 and p in in_use}
    for s in services:
        s["shares_port_with"] = {p: [i for i in ids if i != s["id"]] for p, ids in shared.items() if s["id"] in ids}
    mgr_port = None
    if manager:
        mgr_port = manager.get("port")
    others = []
    for x in socks:
        key = f"{x['port']}/{'tcp' if x['proto'] == 'tcp' else 'udp'}"
        if key in claimed or (x["proto"] == "udp" and x["port"] > 49151):
            continue
        procs = sorted({p["name"] for p in x["procs"]})
        if manager and x["port"] == mgr_port and any(p["pid"] == manager.get("pid") for p in x["procs"]):
            continue
        others.append({"port": key, "addr": x["addr"], "procs": procs, "looks_like": sorted({a for a in map(_alias_of, procs) if a}),
                       "loopback": x["addr"].startswith(("127.", "::1")) or "%lo" in x["addr"]})
    # one row per port/proto (IPv4 + IPv6 sockets of the same program collapse)
    merged: dict = {}
    for o in others:
        m = merged.setdefault(o["port"], {**o, "addrs": []})
        m["addrs"].append(o["addr"])
        m["procs"] = sorted(set(m["procs"]) | set(o["procs"]))
        m["loopback"] = m["loopback"] and o["loopback"]
    # observed connections between services inside this server (no root: addresses only, the client process stays unknown)
    serving = {p["port"].split("/")[0]: s["id"] for s in services if s["state"] in ("running", "owner_unknown", "port_conflict")
               for p in s["ports"] if p["port"].endswith("/tcp") and p["state"] in ("listening", "unknown")}
    re_ = ex.run(["ss", "-tnH", "state", "established"])
    links = None if re_.returncode else local_links(re_.stdout, serving)
    return {"services": services, "local_links": links, "other_listeners": sorted(merged.values(), key=lambda o: (int(o["port"].split("/")[0]), o["port"])),
            "owners_known": owners_known, "manager": manager, "remote": remote, "unread": st.get("unread", []),
            "sockets_unread": bool(st.get("sockets_unread")), "checked_at": time.time(), "ms": int((time.time() - t0) * 1000),
            "_source": st.get("_source", [])}


def manager_info(settings) -> dict:
    """The LAC manager itself (this process): always part of the local picture."""
    return {"pid": os.getpid(), "port": settings.port, "bind": settings.host, "user": settings.app_user, "version": _version()}


def _version() -> str:
    try:
        return (Path(__file__).resolve().parents[3] / "VERSION").read_text().strip()
    except OSError:   # pragma: no cover
        return "?"


def cached(key: str, fn, refresh: bool = False) -> dict:
    now = time.time()
    hit = _cache.get(key)
    if hit and not refresh and now - hit[0] < CACHE_TTL:
        return {**hit[1], "cached": True, "age": round(now - hit[0], 1)}
    data = fn()
    _cache[key] = (now, data)
    return {**data, "cached": False, "age": 0}


