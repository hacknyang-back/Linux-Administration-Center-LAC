"""Read-only routes of the infrastructure services and their consoles (/api/infra*). Moved out of app.py unchanged.

Changes never happen here: they are registry actions (/api/actions/...). Every read goes through ex_for()/runner_for(), so a
remote target is read on that server."""
from __future__ import annotations

import bisect
import concurrent.futures
import contextvars
import ipaddress
import json
import re
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request

from ..core import confblocks
from ..core.executor import few, small, trace
from ..core.models import TooMuch
from ..core.queries import accounts as QA
from ..core.queries import ops as QO
from . import relations as RL


def _side_by_side(ex, *fns):
    """Results of independent reads, in the order given. On this machine they run in threads (each with its own copy of the trace
    context); a remote server is read one after the other over its single SSH connection, as before. The first failure is raised."""
    if getattr(ex, "target", "local") != "local":
        return [f() for f in fns]
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(fns), thread_name_prefix="lac-read") as pool:
        futures = [pool.submit(contextvars.copy_context().run, f) for f in fns]
        return [f.result() for f in futures]


def _listdir(ex, path):
    try:
        return [e["name"] for e in ex.list_dir(path)]
    except OSError:
        return []

def _read(ex, path):
    try:
        return ex.read_text(path)
    except OSError:
        return ""


READ_MAX = 32_000_000     # one configuration or lease file, read whole or not at all
MAX_RECORDS = 500_000     # DNS records of all zones of a managed server on one page


EVENT_LINES = 1000        # journal lines read for the DHCP message list


def _ip_number(ip):
    try:
        return int(ipaddress.IPv4Address(ip))
    except ValueError:
        return None


def _pool_addresses(hosts, leases) -> dict:
    """The addresses that are reserved, leased and abandoned (not handed out either), and all of them: each once, sorted."""
    nums = lambda items: {n for x in items if (n := _ip_number(x["ip"])) is not None}
    sets = {"reserved_in_range": nums(hosts), "valid_leases": nums(x for x in leases if x["status"] == "valid"),
            "abandoned": nums(x for x in leases if x["status"] == "abandoned")}
    return {k: sorted(v) for k, v in (sets | {"taken": set().union(*sets.values())}).items()}


def _pool_stats(sn, addresses, unparsed):
    """Addresses of one subnet's ranges, only when the whole picture is known. (stats, None) | (None, why not)."""
    if unparsed:
        return None, "unparsed"
    if addresses is None:
        return None, "leases"
    if not sn["ranges"]:
        return None, "no_range"
    ranges = [(_ip_number(a), _ip_number(b)) for a, b in sn["ranges"]]
    if any(a is None or b is None for a, b in ranges):
        return None, "unparsed"
    apart, end = [], -1          # without what a range has in common with the ones before it: an address counts once
    for a, b in sorted(ranges):
        if b > end and b >= a:
            apart.append((max(a, end + 1), b))
            end = b
    n = {k: sum(bisect.bisect_right(v, b) - bisect.bisect_left(v, a) for a, b in apart) for k, v in addresses.items()}
    size = sum(b - a + 1 for a, b in ranges)
    return {"size": size, "free": size - n.pop("taken"), **n}, None


_SSHD_OLD_NAMES = {"challengeresponseauthentication": "kbdinteractiveauthentication"}
_SSHD_LISTS = ("port", "listenaddress", "allowusers", "allowgroups", "denyusers", "denygroups")      # several lines add up
_SSHD_TIMES = ("logingracetime", "clientaliveinterval")                                              # sshd -T prints seconds


def sshd_file_values(main: str, dropins: dict[str, str]) -> dict[str, str]:
    """Global settings as written in the files, in the order sshd reads them: the first value wins, an Include of
    sshd_config.d counts where it stands, and everything from a Match line to the end of its file is not global."""
    out: dict[str, str] = {}

    def take(text: str) -> None:
        for ln in text.splitlines():
            m = re.match(r"\s*([A-Za-z0-9]+)(?:\s*=\s*|\s+|$)(.*)$", ln.split("#")[0].rstrip())      # "Key value" or "Key=value"
            if not m:
                continue
            key, value = _SSHD_OLD_NAMES.get(m.group(1).lower(), m.group(1).lower()), m.group(2).strip()
            if key == "match":
                return
            if key == "include":
                if "sshd_config.d" in value:
                    for name in sorted(dropins):
                        take(dropins[name])
            elif value:
                out.setdefault(key, value)

    take(main)
    return out


def _seconds(value: str) -> str:
    """sshd TIME FORMATS (2m, 1h30m) as the number of seconds sshd -T prints; anything else unchanged."""
    parts = re.findall(r"(\d+)([smhdw]?)", value)
    if not parts or "".join(n + u for n, u in parts) != value:
        return value
    return str(sum(int(n) * {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[u] for n, u in parts))


def sshd_differs(written: dict | None, effective: dict) -> list[str]:
    """Keywords whose effective value (sshd -T) is not what the files say, after the rewriting sshd itself does."""
    from ..core.actions.sshd import ALIASES
    out = []
    for key, value in effective.items():
        if key not in (written or {}) or key in _SSHD_LISTS:
            continue
        w, e = (" ".join(str(x).replace('"', "").split()).lower() for x in (written[key], value))
        if key in _SSHD_TIMES:
            w, e = _seconds(w), _seconds(e)
        same = e == w or e.startswith(w + " ") if key == "subsystem" else e in ALIASES.get(w, {w})
        if not same:
            out.append(key)
    return sorted(out)


def register(app, *, require, ex_for, runner_for, lang_of, traced) -> None:
    @app.get("/api/infra")
    def infra_status(request: Request, sess=Depends(require), only: str = ""):
        """Infrastructure services: package (dpkg-query), unit (systemctl show), listening ports (ss) — on the target."""
        from ..core.actions import infra as IN
        ex, lang = ex_for(request), lang_of(request)
        r = runner_for(request).read("infra.sockets", {}, lang)     # root: socket owners (helper locally, sudo -n remotely)
        ss_text = r.steps[0].stdout if r.status == "success" and r.steps else None
        if only and only not in IN.CATALOG:
            raise HTTPException(404, "unknown service")
        out = traced(IN.status, ex, ss_text)
        if only:                                       # a console asks about one service: same reads, smaller answer
            out["services"] = [x for x in out["services"] if x["id"] == only]
        # the state the topology shows for the same service (same function, same reads): one vocabulary on both pages
        from ..core.queries import discovery as DS
        with trace() as calls:
            dpkg = DS._dpkg_states(ex, sorted({p for s in out["services"] for p in s["packages"]}))
            have = DS._existing(ex, sorted({c for s in out["services"] for c in s["configs"]}))
        for s in out["services"]:
            s["discovered"] = DS.classify(s, dpkg, have, ss_text is not None)["state"]
        out["_source"] = out.get("_source", []) + calls
        out["_source"] = [st_.display for st_ in r.steps] + out.get("_source", [])
        return out

    @app.get("/api/infra/ssh")
    def infra_ssh(request: Request, user: str = "", sess=Depends(require)):
        """SSH/SFTP: effective settings (sshd -T as root), Match blocks from sshd_config(.d), ChrootDirectory ownership check."""
        from ..core.actions import infra as IN
        ex, lang = ex_for(request), lang_of(request)
        with trace() as calls:
            names, unlisted = [], None
            try:
                names = [e["name"] for e in ex.list_dir("/etc/ssh/sshd_config.d")]
            except FileNotFoundError:
                pass
            except OSError as e:
                unlisted = f"/etc/ssh/sshd_config.d: {e}"
            files = ["/etc/ssh/sshd_config"] + sorted(f"/etc/ssh/sshd_config.d/{n}" for n in names if n.endswith(".conf"))
            texts = {f: _file(ex, f) for f in files}
            text = "\n".join(v[0] or "" for v in texts.values())
        from ..core import managed as MG
        unread = unlisted or next((why for _, why in texts.values() if why and why != "missing"), None)      # then match is incomplete too
        out = {"files": files, "match": IN.parse_match(text), "file_error": unread,
               "file_values": None if unread else sshd_file_values(texts[files[0]][0] or "", {f: texts[f][0] or "" for f in files[1:]}),
               "lac": {k[len("sftp-"):]: IN.parse_match(v)[0]["settings"] for k, v in MG.blocks(_read(ex, "/etc/ssh/sshd_config")).items()
                       if k.startswith("sftp-") and IN.parse_match(v)}}
        r = runner_for(request).read("ssh.effective", {"user": user}, lang)
        calls += [st_.display for st_ in r.steps]
        out["effective"] = IN.parse_sshd_T(r.steps[0].stdout) if r.status == "success" and r.steps else {}
        # methods the action's key list does not carry; "required" (authenticationmethods) changes what the list means
        out["auth_extra"] = dict(ln.split(" ", 1) for ln in (r.steps[0].stdout.splitlines() if r.status == "success" and r.steps else [])
                                 if ln.startswith(("gssapiauthentication ", "hostbasedauthentication ", "authenticationmethods ")))
        if r.status != "success":
            out["error"] = {"status": r.status, "message": r.message}
        out["differs"] = sshd_differs(out["file_values"], out["effective"])
        with trace() as more:
            chroots = {b["settings"].get("ChrootDirectory") for b in out["match"]} | {out["effective"].get("chrootdirectory")}
            u = QA.user(ex, user) if user else None      # sshd expands %u / %h per login; check that user's real path
            expand = lambda p: p.replace("%u", u["name"]).replace("%h", u["home"]).replace("%%", "%") if u else p
            out["chroot"] = {p: IN.chroot_problems(ex, expand(p)) for p in chroots if p and p != "none" and "%" not in expand(p)}
        out["sftp"] = bool(IN.SFTP_RE.search(out["effective"].get("subsystem", ""))) if r.status == "success" else None
        from ..core.actions import sshd as SD
        out["lac_settings"] = {k[len("set-"):]: v.split(None, 1)[1].strip() for k, v in MG.blocks(_read(ex, SD.DROPIN)).items()
                               if k.startswith("set-") and len(v.split(None, 1)) == 2}
        out["setting_choices"] = {k: (v if isinstance(v, list) else list(v)) for k, v in SD.SETTINGS.items()}
        out["_source"] = calls + more
        return out

    def _nfs_opts(options) -> dict:
        """The three choices with the exports(5) defaults filled in (ro, root_squash, sync)."""
        o = {x.strip() for x in options}
        return {"access": "rw" if "rw" in o else "ro", "sync": "async" not in o,
                "squash": next((s for s in ("all_squash", "no_root_squash") if s in o), "root_squash")}

    def _nfs_compare(configured, active, unparsed, conf_known):
        """Configured (file) next to exported (exportfs -v), per directory and client. 'unknown' whenever one side is not
        known well enough to call something missing. active is None when exportfs could not be read."""
        conf = {}
        for c in configured:
            for spec in c["clients"] or ["*"]:
                m = re.match(r"^([^(]*)(?:\((.*)\))?$", spec)
                client, opts = (m.group(1) or "*", (m.group(2) or "").split(",")) if m else (spec, [])
                conf[(c["path"], client)] = {"config": _nfs_opts(opts), "file": c["file"], "lac": c["lac"]}
        live = {(a["path"], "*" if a["client"] == "<world>" else a["client"]): _nfs_opts(a["options"]) for a in active or []}
        out = []
        for path, client in sorted(set(conf) | set(live)):
            c, a = conf.get((path, client)), live.get((path, client))
            unsure = (active is None or not conf_known or any(ln.split()[0] == path for ln in unparsed)
                      or (c is None and bool(unparsed)))
            state = "unknown" if unsure else "both" if c and a else "config_only" if c else "active_only"
            out.append({"path": path, "client": client, "state": state, "config": c["config"] if c else None, "active": a,
                        "differs": bool(c and a and c["config"] != a), "file": c["file"] if c else None, "lac": bool(c and c["lac"])})
        return out

    @app.get("/api/infra/ssh/sessions")
    def infra_ssh_sessions(request: Request, sess=Depends(require)):
        """Who is logged in (who) and the TCP connections to the ports sshd really uses (sshd -T, then ss)."""
        from ..core.actions import infra as IN
        ex, lang = ex_for(request), lang_of(request)
        with trace() as calls:
            w = ex.run(["who"])
        logins = None if w.returncode else [
            {"user": m.group(1), "tty": m.group(2), "since": m.group(3), "from": m.group(4)}
            for m in (re.match(r"^(\S+)\s+(\S+)\s+(\d{4}-\d\d-\d\d \d\d:\d\d)(?:\s+\((.*)\))?", ln) for ln in w.stdout.splitlines()) if m]
        r = runner_for(request).read("ssh.effective", {"user": ""}, lang)
        calls += [st_.display for st_ in r.steps]
        ports = IN.parse_sshd_T(r.steps[0].stdout).get("port", []) if r.status == "success" and r.steps else None
        ports = None if ports is None else [p for p in ports if p.isdigit()]       # None = sshd -T not read, never "no port"
        tcp = None
        if ports:                                   # without the port from sshd -T nothing is guessed
            expr = "( " + " or ".join(f"sport = :{p}" for p in ports) + " )"
            with trace() as more:
                c = ex.run(["ss", "-Htn", "state", "established", expr])
            calls += more
            if c.returncode == 0:
                tcp = [{"local": x[2], "peer": x[3]} for x in (ln.split() for ln in c.stdout.splitlines()) if len(x) >= 4]
        with trace() as more:
            ps = ex.run(["ps", "-eo", "pid=,args="])
            # without permission journalctl succeeds with nothing and a hint: that is "not read", never "no login"
            # this boot holds every running sshd; no -n: systemd 249 applies it before --grep
            j = ex.run(["journalctl", "-b", "_COMM=sshd", "--grep=^Accepted ", "-o", "short-iso", "--no-pager"])
        calls += more
        pids, sessions = RL.parse_sshd_ps(ps.stdout) if ps.returncode == 0 else (set(), None)
        blind = "not seeing messages" in j.stderr or (j.returncode != 0 and j.stderr.strip() != "")
        records = None if blind or j.returncode not in (0, 1) else RL.parse_accepted(j.stdout)
        return {"logins": logins, "tcp": None if tcp is None else RL.join_logins(tcp, records, pids), "ports": ports,
                "sessions": sessions, "records_read": records is not None, "_source": calls}

    @app.get("/api/infra/relations")
    def infra_relations(request: Request, sess=Depends(require)):
        """For the topology: reverse-proxy targets in the loaded web configurations, the time source and the SSH clients.
        `unread` names what could not be read — it is missing from the picture, not absent from the server."""
        ex, lang = ex_for(request), lang_of(request)
        unread, proxies, calls, partial = [], [], [], False

        def nginx_part():
            if not ex.which("nginx"):
                return None
            got, missed, _, more = _nginx_proxies(request, ex, lang)
            return got, missed, more, (_observe(ex, got) if got is not None else [])

        def apache_part():
            return infra_apache(request, sess) if ex.which("apache2ctl") else None

        # four independent reads (two of them start a root helper, ~0.3 s each): they run side by side and are put together in the
        # original order, so the answer and its "data source" list are the same as when they ran one after the other
        ng, ap, t_, s_ = _side_by_side(ex, nginx_part, apache_part, lambda: infra_time(request, sess), lambda: infra_ssh_sessions(request, sess))
        if ng:
            got, missed, more, observed = ng
            calls += more
            if got is None:
                unread.append("nginx -T")
            else:
                calls += observed
                proxies += got
                partial |= missed
        if ap:
            calls += ap["_source"]
            if ap["proxies"] is None:
                unread.append("apache2ctl -S")
            else:
                proxies += ap["proxies"]
                partial |= ap["proxies_partial"]
        proxy_unread = bool(unread)
        calls += t_["_source"] + s_["_source"]
        if s_["tcp"] is None:
            unread.append("ss (sshd)")
        daemon = t_["daemon"]
        time_unread = bool(t_["daemon_unknown"]) or (daemon == "chrony" and t_.get("sources") is None) or (
            daemon == "systemd-timesyncd" and not (t_.get("timesync") or {}).get("Server") and t_.get("configured_sources") is None)
        if time_unread:
            unread.append("chronyc" if daemon == "chrony" else "timedatectl")
        return {"proxies": proxies, "proxies_partial": partial,
                "time": {k: t_.get(k) for k in ("daemon", "daemon_unknown", "timesync", "sources", "show", "configured_sources")},
                "ssh": {k: s_.get(k) for k in ("tcp", "ports", "records_read")},
                "unknown": {"proxy": proxy_unread or partial, "time": time_unread, "ssh": s_["tcp"] is None},
                "unread": unread, "_source": calls}

    @app.get("/api/infra/nfs")
    def infra_nfs(request: Request, sess=Depends(require)):
        """NFS: exports in /etc/exports + /etc/exports.d (LAC blocks marked), what exportfs -v really exports (root),
        NFS client connections on 2049 (ss) and NFS mounts on this machine (findmnt)."""
        from ..core import managed as MG
        from ..core.actions import nfs as NF
        ex, lang = ex_for(request), lang_of(request)
        with trace() as calls:
            files = ["/etc/exports"] + sorted(f"/etc/exports.d/{n}" for n in _listdir(ex, "/etc/exports.d") if n.endswith(".exports"))
            configured, unparsed, conf_why = [], [], None
            for f in few(ex, files):
                text, why = _file(ex, f)
                if why and why != "missing":
                    conf_why = conf_why or why
                text = (text or "").replace("\\\n", " ")          # exports(5) continuation lines
                # "-rw,sync" default options and quoted paths are not understood: said, never compared as if they were
                unparsed += [ln.strip() for ln in text.splitlines() if ln.split("#")[0].strip()
                             and (ln.lstrip().startswith('"') or any(w.startswith("-") for w in ln.split("#")[0].split()[1:]))]
                lac = {b.split("\n")[0].split()[0] for b in MG.blocks(text).values() if b.strip()}
                configured += [{**e, "file": f, "lac": e["path"] in lac and f == NF.LAC_FILE} for e in NF.parse_exports_file(text)]
            s2049 = ex.run(["ss", "-Htn", "state", "established", "( sport = :2049 )"])
            peers = None if s2049.returncode else sorted({ln.split()[-1].rsplit(":", 1)[0].strip("[]") for ln in s2049.stdout.splitlines() if ln.strip()})
            fm = ex.run(["findmnt", "-J", "-t", "nfs,nfs4", "-o", "TARGET,SOURCE,FSTYPE,OPTIONS"], **small(ex))
            mounts_known = not fm.returncode or (fm.returncode == 1 and not fm.stderr.strip())
        out = {"installed": ex.which("exportfs") is not None, "configured": configured, "peers": peers,
               "mounts": (json.loads(fm.stdout).get("filesystems", []) if fm.stdout.strip() else []) if mounts_known else None, "active": [],
               "unparsed": unparsed, "conf_error": conf_why}
        known = False
        if out["installed"]:
            r = runner_for(request).read("nfs.read", {}, lang)
            calls += [st_.display for st_ in r.steps]
            known = r.status == "success" and bool(r.steps) and r.steps[0].returncode == 0
            out["active"] = NF.parse_exportfs(r.steps[0].stdout) if known else []
            if not known:
                out["error"] = {"status": r.status if r.status != "success" else "failed",
                                "message": r.message or next((s_.stderr for s_ in r.steps if s_.returncode), "")}
        out["active_known"] = known
        out["compare"] = _nfs_compare(configured, out["active"] if known else None, unparsed, conf_why is None)
        out["_source"] = calls
        return out

    @app.get("/api/infra/samba")
    def infra_samba(request: Request, sess=Depends(require)):
        """Samba: effective shares (testparm -s), which are LAC blocks in smb.conf, users (pdbedit -L) and open
        connections (smbstatus -S), both as root."""
        from ..core import managed as MG
        from ..core.actions import samba as SB
        ex, lang = ex_for(request), lang_of(request)
        with trace() as calls:
            installed = ex.which("testparm") is not None
            tp = ex.run(["testparm", "-s", "--suppress-prompt"]) if installed else None
            broken = tp is not None and tp.returncode != 0      # a broken smb.conf is not "no shares"
            shares = SB.parse_testparm(tp.stdout) if tp is not None and not broken else {}
            lac = {k.split(" ", 1)[1] for k in MG.blocks(_read(ex, SB.CONF)) if k.startswith("samba ")} if installed else set()
        glob = shares.pop("global", {})
        out = {"installed": installed, "global": glob, "lac": sorted(lac),
               "shares": None if broken else [{"name": k, **v} for k, v in shares.items()],
               "conf_error": (tp.stderr or tp.stdout or f"testparm: exit {tp.returncode}").strip()[-400:] if broken else None,
               "users": None, "connections": None, "sessions": None, "locks": None}        # None = not known
        if installed:
            r = runner_for(request).read("samba.read", {}, lang)
            calls += [st_.display for st_ in r.steps]
            text = [st_.stdout if st_.returncode == 0 else None for st_ in r.steps] + [None] * (4 - len(r.steps))
            out["users"] = None if text[0] is None else SB.parse_pdbedit(text[0])
            out["connections"] = None if text[1] is None else SB.parse_smbstatus_shares(text[1])
            out["sessions"] = None if text[2] is None else SB.parse_smbstatus_sessions(text[2])
            # smbstatus -L prints a second table (byte range locks) after the open files: not open files
            out["locks"] = None if text[3] is None else SB.parse_smbstatus_locks(text[3].split("Byte range locks:")[0])
            if r.status != "success":
                out["error"] = {"status": r.status, "message": r.message or next((st_.stderr for st_ in r.steps if st_.returncode), "")}
            elif any(t is None for t in text):
                out["error"] = {"status": "failed", "message": next((st_.stderr for st_ in r.steps if st_.returncode), "")}
        out["_source"] = calls
        return out

    def _zone_dump(ex, z, directory):
        """named-checkzone -D: the records as BIND loads them (-w: relative file and $INCLUDE names are in BIND's directory)."""
        journal = ["-j"] if z["dynamic"] else []       # dynamic updates are in the .jnl until BIND writes the file
        return ex.run(["named-checkzone", *journal, *(["-w", directory] if directory else []), "-D", "-o", "-", z["zone"], z["file"]])

    def _bind_conf(ex):
        """(result of named-checkconf -p, its zones, the options directory)."""
        from ..core.actions import dns as DN
        r = ex.run(["named-checkconf", "-p"])
        if r.returncode != 0:
            return r, [], None
        d = re.search(r'^[ \t]*directory\s+"([^"]+)";', r.stdout, re.M)
        return r, DN.parse_zones(r.stdout), d.group(1) if d else None

    def _dig(ex, name: str, type_: str, server: str):
        """dig @SERVER NAME TYPE on the selected server (argv only; name and server are checked by the callers)."""
        what = ["-x", name] if re.fullmatch(r"[0-9.:a-fA-F]+", name) and type_ == "PTR" else [name, type_]
        return ex.run(["dig", f"@{server}", *what, "+nocmd", "+noquestion", "+noadditional", "+time=2", "+tries=1"])

    def _dns_server(server: str) -> str:
        from ..core.actions import dns as DN
        try:
            ipaddress.ip_address(server)
        except ValueError:
            if not DN.HOST_RE.fullmatch(server):
                raise HTTPException(400, "invalid server")
        return server

    @app.get("/api/infra/dns")
    def infra_dns(request: Request, sess=Depends(require)):
        """BIND9: zones from named-checkconf -p, records of each primary zone from named-checkzone -D (as BIND loads
        them), LAC-added records = LAC blocks in the zone file. records is null when the zone could not be read."""
        from ..core import managed as MG
        from ..core.actions import dns as DN
        ex = ex_for(request)
        with trace() as calls:
            installed = ex.which("named") is not None or ex.which("named-checkconf") is not None
            r, zones, directory = _bind_conf(ex) if installed else (None, [], None)
            total = 0
            for z in few(ex, zones):
                z["system"] = z["type"] == "hint" or z["file"] in DN.BUILTIN
                z["builtin"] = z["file"] in DN.BUILTIN or not DN.primary(z["type"])
                z["lac"] = z["file"] == DN.zone_file(z["zone"])
                z["records"] = z["soa"] = None
                z["path"] = z["file"] if not z["file"] or z["file"].startswith("/") or not directory else f"{directory}/{z['file']}"
                if z["builtin"] or not z["file"]:
                    continue
                d = _zone_dump(ex, z, directory)
                said = (d.stderr or d.stdout or "").strip()[-400:]
                if d.returncode and "permission denied" in said.lower():      # LAC could not open the file: nothing is known about the zone
                    z["check"], z["unread"] = None, said
                    continue
                z["check"] = {"ok": d.returncode == 0, "output": said}
                if d.returncode == 0:
                    z["records"] = DN.parse_dump(d.stdout)
                    total += len(z["records"])
                    if total > MAX_RECORDS and getattr(ex, "remote", False):
                        raise TooMuch(f"more than {MAX_RECORDS:,} DNS records")
                    z["soa"] = next((DN.parse_soa(x["value"]) for x in z["records"] if x["type"] == "SOA"), None)
                try:
                    z["lac_records"] = [k[3:] for k in MG.blocks(ex.read_text(z["path"]), ";") if k.startswith("rr ")]
                except OSError:
                    z["lac_records"] = []
        views = DN.view_names(r.stdout) if r is not None and not r.returncode else []
        return {"installed": installed, "zones": zones, "views": views,
                "error": (r.stderr or r.stdout).strip()[-400:] if r is not None and r.returncode else None, "_source": calls}

    @app.get("/api/infra/dns/query")
    def infra_dns_query(request: Request, name: str, type: str = "A", server: str = "127.0.0.1", sess=Depends(require)):
        """Real DNS query from the selected server: dig @SERVER NAME TYPE (no recursion flag change)."""
        from ..core.actions import dns as DN
        if type not in DN.QUERY_TYPES + ["ANY"] or not DN.HOST_RE.fullmatch(name.strip(".") + ".") and not re.fullmatch(r"[0-9.:a-fA-F]+", name):
            raise HTTPException(400, "invalid name or type")
        _dns_server(server)
        with trace() as calls:
            r = _dig(ex_for(request), name, type, server)
        return {**DN.parse_dig(r.stdout), "raw": r.stdout[-3000:], "returncode": r.returncode, "_source": calls}

    @app.get("/api/infra/dns/compare")
    def infra_dns_compare(request: Request, zone: str, name: str, type: str = "A", server: str = "127.0.0.1", view: str = "",
                          sess=Depends(require)):
        """One record set of a primary zone as the zone file has it, next to what the server answers now."""
        from ..core.actions import dns as DN
        if type not in DN.QUERY_TYPES or not re.fullmatch(r"(?!-)(?:[A-Za-z0-9_*-]+\.)+", name):
            raise HTTPException(400, "invalid name or type")
        _dns_server(server)
        ex = ex_for(request)
        with trace() as calls:
            r, zones, directory = _bind_conf(ex)
            z = next((z for z in zones if z["zone"] == zone and (not view or z["view"] == view)), None)
            if z is None or not DN.primary(z["type"]) or not z["file"]:
                raise HTTPException(404, "no primary zone of that name")
            dump = _zone_dump(ex, z, directory)
            dig = _dig(ex, name, type, server)

        def norm(v: str) -> str:
            v = " ".join(v.split())
            return v if type in ("TXT", "A") else v.lower()
        in_file = [x["value"] for x in DN.parse_dump(dump.stdout) if x["name"].lower() == name.lower() and x["type"] == type]
        answer = DN.parse_dig(dig.stdout)
        values = [p[4] for p in (ln.split(None, 4) for ln in answer["answer"]) if len(p) == 5 and p[0].lower() == name.lower() and p[3] == type]
        match = ("unreadable" if dump.returncode != 0 else "not_in_file" if not in_file else
                 "no_answer" if answer["status"] != "NOERROR" or not values else
                 "same" if {norm(v) for v in in_file} == {norm(v) for v in values} else "differs")
        return {"zone": zone, "view": z["view"], "name": name, "type": type, "file": in_file, "match": match,
                "dynamic": z["dynamic"], "signed": z["signed"],
                "answer": {"status": answer["status"], "values": values, "server": server, "answered_by": answer["server"],
                           "flags": answer["flags"], "authoritative": answer["authoritative"]}, "_source": calls}

    @app.get("/api/infra/time")
    def infra_time(request: Request, sess=Depends(require)):
        """Time sync: timedatectl show, the active NTP daemon, timesyncd status or chrony sources/tracking (no root needed),
        configured allow lines and LAC blocks, and whether 123/udp is open."""
        from ..core import managed as MG
        from ..core.actions import timesync as TS
        ex = ex_for(request)
        with trace() as calls:
            show = TS.parse_kv(ex.run(["timedatectl", "show"]).stdout)
            act = {u: ex.run(["systemctl", "is-active", u]).stdout.strip() for u in ("chrony", "systemd-timesyncd")}
            daemon = next((u for u, s_ in act.items() if s_ == "active"), None)
            udp = ex.run(["ss", "-Hlun", "sport = :123"])
            out = {"show": show, "daemon": daemon, "units": act, "chrony_installed": ex.which("chronyc") is not None,
                   "daemon_unknown": daemon is None and not all(act.values()),          # no answer is not "inactive"
                   "port123": None if udp.returncode else bool(udp.stdout.strip())}
            if daemon == "systemd-timesyncd":
                ts = ex.run(["timedatectl", "timesync-status"])
                out["timesync"] = None if ts.returncode else TS.parse_kv(ts.stdout) or None
                cfg = ex.run(["timedatectl", "show-timesync", "--all"])
                kv = TS.parse_kv(cfg.stdout)
                out["configured_sources"] = None if cfg.returncode else [
                    {"name": n, "from": k} for k in ("LinkNTPServers", "SystemNTPServers", "FallbackNTPServers") for n in kv.get(k, "").split()]
            if daemon == "chrony":
                src, trk = ex.run(["chronyc", "-N", "-c", "sources"]), ex.run(["chronyc", "-c", "tracking"])
                out["sources"] = None if src.returncode else TS.parse_sources(src.stdout)       # None: chronyc did not answer
                out["tracking"] = None if trk.returncode else TS.parse_tracking(trk.stdout) or None
                files = ["/etc/chrony/chrony.conf"] + [f"/etc/chrony/conf.d/{n}" for n in sorted(_listdir(ex, "/etc/chrony/conf.d")) if n.endswith(".conf")]
                confs = [_file(ex, f) for f in files]
                out["allow"] = None if any(why and why != "missing" for _, why in confs) else [
                    ln.split(None, 1)[1].strip() if " " in ln.strip() else "all" for text, _ in confs for ln in (text or "").splitlines() if ln.strip().startswith("allow")]
                out["lac_sources"] = [k[4:] for k in MG.blocks(_read(ex, TS.SOURCES))]
                out["lac_allow"] = [k[10:] for k in MG.blocks(_read(ex, TS.CONFD))]
        out["_source"] = calls
        return out

    def _file(ex, path):
        """(text, None) | (None, "missing") | (None, why it could not be read) — unreadable must never look empty.
        A file over READ_MAX counts as unreadable: its end (the newest entries of a lease file) would be cut off."""
        try:
            text = ex.read_text(path, READ_MAX + 1)
            if len(text) > READ_MAX:
                return None, f"{path}: larger than {READ_MAX} bytes, not read"
            return text, None
        except FileNotFoundError:
            return None, "missing"
        except OSError as e:
            return None, str(e)[-300:] or type(e).__name__

    @app.get("/api/infra/dhcp")
    def infra_dhcp(request: Request, sess=Depends(require)):
        """ISC DHCP: dhcpd.conf (subnets, pools, reservations; LAC blocks marked; what is not understood is listed),
        INTERFACESv4, dhcpd -t, lease database with validity by the server's clock, IPv4 interfaces, default route."""
        from ..core import managed as MG
        from ..core.actions import dhcp as DH
        ex = ex_for(request)
        with trace() as calls:
            installed = ex.which("dhcpd") is not None
            conf, conf_why = _file(ex, DH.CONF)
            lease_text, lease_why = _file(ex, DH.LEASES)
            ifaces = []
            try:
                for i in json.loads(ex.run(["ip", "-j", "-4", "addr"], **small(ex)).stdout or "[]"):
                    for a_ in i.get("addr_info", []):
                        ifaces.append({"name": i["ifname"], "cidr": f"{a_['local']}/{a_['prefixlen']}"})
            except ValueError:
                pass
            now_s = ex.run(["date", "+%s"]).stdout.strip()
            now = int(now_s) if now_s.isdigit() else None
            leases = DH.parse_leases(lease_text) if lease_text is not None else [] if lease_why == "missing" else None
            out = {"installed": installed, **DH.parse_conf(conf or ""), "interfaces": DH.parse_interfaces(_read(ex, DH.DEFAULTS)),
                   "lac": [k for k in MG.blocks(conf or "")], "leases": leases, "ifaces": ifaces,
                   "conf_error": (conf_why or None) if installed else None,
                   "leases_error": None if leases is not None else lease_why, "leases_missing": lease_why == "missing",
                   "time_basis": DH.lease_time_basis(conf or ""), "now": now,
                   "default_ifaces": sorted(DH.default_ifaces(ex)),
                   "active": ex.run(["systemctl", "is-active", "isc-dhcp-server"]).stdout.strip()}
            q = ex.run(["dpkg-query", "-W", "-f", "${Package} ${db:Status-Abbrev}\\n", "kea-dhcp4-server", "dnsmasq"])
            out["others"] = [ln.split()[0] for ln in q.stdout.splitlines() if ln.split()[1:2] == ["ii"]]     # not read by this console
            if installed:
                t_ = ex.run(["dhcpd", "-t", "-4", "-cf", DH.CONF])
                out["check"] = {"ok": t_.returncode == 0, "output": (t_.stdout + t_.stderr).strip()[-600:]}
        for x in out["leases"] or []:
            x["validity"], x["status"] = DH.lease_validity(x, now), DH.lease_status(x, now)
        lac, on = set(out["lac"]), {}
        for i in ifaces if out["subnets"] else []:
            on.setdefault(ipaddress.IPv4Interface(i["cidr"]).network, i["name"])
        addresses = None if out["leases"] is None else _pool_addresses(out["hosts"], out["leases"])
        for sn in out["subnets"]:
            sn["iface"] = on.get(ipaddress.IPv4Network(sn["subnet"]))
            sn["lac"] = f"dhcp subnet {sn['iface']}" in lac
            sn["stats"], sn["stats_reason"] = _pool_stats(sn, addresses, out["unparsed"] or (["conf"] if out["conf_error"] else []))
        for hst in out["hosts"]:
            hst["lac"] = f"dhcp host {hst['name']}" in lac
        out["_source"] = calls
        return out

    @app.get("/api/infra/dhcp/events")
    def infra_dhcp_events(request: Request, since: str = "-1h", sess=Depends(require)):
        """DHCP messages dhcpd wrote to the journal: history, not the present state."""
        if not QO.SINCE_RE.match(since):
            raise HTTPException(400, "use today, yesterday, -1h, -30min, YYYY-MM-DD [HH:MM]")
        with trace() as calls:
            j = QO.journal(ex_for(request), "isc-dhcp-server.service", since=since, lines=EVENT_LINES)
        items = []
        for e in j["entries"]:
            m = re.match(r"(DHCP(?:DISCOVER|OFFER|REQUEST|ACK|NAK|RELEASE|DECLINE|INFORM))\b(.*)", e["message"])
            if not m:
                continue
            ip = re.search(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", m.group(2))
            mac = re.search(r"\b(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}\b", m.group(2))
            items.append({"ts": e["ts"], "type": m.group(1), "ip": ip.group(0) if ip else None,
                          "mac": mac.group(0).lower() if mac else None, "message": e["message"]})
        denied = bool(re.search(r"insufficient permissions|not seeing messages", j["stderr"], re.I))
        error = ({"status": "permission_required", "message": j["stderr"]} if denied and not items else
                 {"status": "failed", "message": j["stderr"]} if j["returncode"] and not items else None)
        return {"items": items, "partial": denied and bool(items), "error": error, "_source": calls,
                "lines": EVENT_LINES, "truncated": len(j["entries"]) >= EVENT_LINES,     # journalctl -n keeps the newest
                "oldest_ts": j["entries"][-1]["ts"] if j["entries"] else None}

    def _tls(ex, cert: str | None, base: str, now: int | None) -> dict | None:
        """The public certificate a site points to (openssl x509, no private key): end date and subject, or why not."""
        if not cert:
            return None
        cert = cert.strip().strip('"\'')
        if "$" in cert:
            return {"cert": cert, "error": "the path uses a variable"}
        if not cert.startswith("/"):
            cert = f"{base}/{cert}"
        r = ex.run(["openssl", "x509", "-noout", "-enddate", "-subject", "-in", cert])
        end = re.search(r"^notAfter=(.+)$", r.stdout, re.M)
        if r.returncode or not end:
            return {"cert": cert, "error": (r.stderr or f"openssl: exit {r.returncode}").strip()[-200:]}
        subject = re.search(r"^subject=(.*)$", r.stdout, re.M)
        try:
            t_ = datetime.strptime(end.group(1).strip(), "%b %d %H:%M:%S %Y GMT").replace(tzinfo=timezone.utc).timestamp()
        except ValueError:
            t_ = None
        return {"cert": cert, "not_after": end.group(1).strip(), "subject": subject.group(1).strip() if subject else None,
                "days_left": None if t_ is None or now is None else int((t_ - now) // 86400)}

    def _now(ex) -> int | None:
        out = ex.run(["date", "+%s"]).stdout.strip()
        return int(out) if out.isdigit() else None

    def _site_logs(access: str | None, error: str | None, base: str) -> dict:
        """Log files of one site as configured; the distribution default when the site does not say (marked so)."""
        fix = lambda v: v.strip().strip('"').replace("${APACHE_LOG_DIR}", base)
        return {"access": fix(access) if access else f"{base}/access.log", "error": fix(error) if error else f"{base}/error.log",
                "default": [k for k, v in (("access", access), ("error", error)) if not v]}

    def _observe(ex, proxies: list[dict]) -> list[str]:
        """Adds to every proxy target what the socket tables show about it now. Returns the commands used."""
        with trace() as calls:
            if any(p["targets"] for p in proxies):
                listen, est, addr = (ex.run(a) for a in (["ss", "-Htln"], ["ss", "-Htn", "state", "established"], ["ip", "-o", "addr", "show"]))
                own = RL.addresses(re.findall(r"\binet6? ([0-9a-fA-F.:]+)/", addr.stdout) if addr.returncode == 0 else [])
                waiting = RL.waiting(listen.stdout) if listen.returncode == 0 else None
                peers = RL.peers(est.stdout) if est.returncode == 0 else None
                for p in proxies:
                    p["targets"] = [{**tg, **RL.observe(tg, waiting, peers, own)} for tg in p["targets"]]
        return calls

    def _nginx_proxies(request, ex, lang):
        """(proxies of the loaded configuration or None when nginx -T was not read, True when some are not drawn,
        the read result, commands)."""
        from ..core.actions import web as WB
        r = runner_for(request).read("web.nginx_dump", {}, lang)
        calls = [st_.display for st_ in r.steps]
        ok = r.steps and r.status != "permission_required" and r.steps[0].returncode == 0
        return (RL.nginx_proxies(r.steps[0].stdout) if ok else None), bool(ok and RL.nginx_missed(r.steps[0].stdout)), r, calls

    @app.get("/api/infra/nginx")
    def infra_nginx(request: Request, sess=Depends(require)):
        """Nginx: server blocks from nginx -T (root; every loaded file), sites-available / sites-enabled, LAC sites,
        per block the certificate, the log files and the files it includes (their content is not in the block)."""
        from ..core.actions import web as WB
        ex, lang = ex_for(request), lang_of(request)
        with trace() as calls:
            avail = sorted(_listdir(ex, WB.AVAIL))
            enabled = sorted(_listdir(ex, WB.ENABLED))
        out = {"installed": ex.which("nginx") is not None, "available": avail, "enabled": enabled, "servers": None, "check": None,
               "proxies": None}
        if out["installed"]:
            out["proxies"], out["proxies_partial"], r, more_calls = _nginx_proxies(request, ex, lang)
            calls += more_calls
            calls += _observe(ex, out["proxies"] or [])
            if r.steps and r.status != "permission_required":     # a refused sudo is not a configuration error
                dump = r.steps[0]
                out["check"] = {"ok": dump.returncode == 0, "output": dump.stderr.strip()[-600:]}
                servers = WB.parse_servers(dump.stdout)
                if dump.returncode == 0 or servers:
                    bodies = [b_ for text in WB.split_files(dump.stdout).values() for b_ in WB._blocks(text, "server")]
                    with trace() as more:
                        now = _now(ex)
                        for sv, body in few(ex, list(zip(servers, bodies))):
                            find = lambda k: confblocks.values(body, k, ends=";{}")
                            sv["includes"] = find("include")
                            sv["tls"] = _tls(ex, (find("ssl_certificate") or [None])[0], "/etc/nginx", now)
                            sv["logs"] = _site_logs(*[(find(k) or [""])[0].split(" ")[0] or None for k in ("access_log", "error_log")], "/var/log/nginx")
                    calls += more
                    out["servers"] = servers
            elif r.status != "success":
                out["error"] = {"status": r.status, "message": r.message}
        out["_source"] = calls
        return out

    @app.get("/api/infra/apache")
    def infra_apache(request: Request, sess=Depends(require)):
        """Apache: virtual hosts Apache really loaded (apache2ctl -S, root); per <VirtualHost> block its DocumentRoot,
        ProxyPass, certificate and log files; LAC sites."""
        from ..core.actions import apache as AP
        ex, lang = ex_for(request), lang_of(request)
        with trace() as calls:
            avail = sorted(_listdir(ex, AP.AVAIL))
            enabled = sorted(_listdir(ex, AP.ENABLED))
        out = {"installed": ex.which("apache2ctl") is not None, "available": avail, "enabled": enabled, "vhosts": None, "check": None,
               "proxies": None}
        if out["installed"]:
            r = runner_for(request).read("apache.vhosts", {}, lang)
            calls += [st_.display for st_ in r.steps]
            if r.steps and r.status != "permission_required":     # a refused sudo is not a configuration error
                st_ = r.steps[0]
                out["check"] = {"ok": st_.returncode == 0, "output": st_.stderr.strip()[-600:]}
                vhosts = AP.parse_vhosts(st_.stdout)
                if st_.returncode == 0 or vhosts:
                    out["vhosts"], out["proxies"], out["proxies_partial"], size = [], [], False, 0
                    with trace() as more:
                        now, last, found = _now(ex), None, []
                        # file by file, so that the lines of one file at a time are kept; the page gets them in Apache's order
                        for n, v in sorted(enumerate(few(ex, vhosts)), key=lambda x: x[1]["file"]):
                            if v["file"] != last:
                                last = v["file"]
                                text, why = _file(ex, last)
                                lines, pools = (text or "").splitlines(), RL.balancers(text or "")
                                marks = [i for i, ln in enumerate(lines) if re.match(r"(?i)\s*</?VirtualHost\b", ln)]
                            if text is None:            # nothing about this host is known, which is not "no TLS, no proxy"
                                out["proxies_partial"] = True
                                found.append((n, {**v, "unread": why, "root": None, "proxy": [], "lac": False, "includes": [], "tls": None,
                                                  "logs": {"access": None, "error": None, "default": []}}, []))
                                continue
                            end = bisect.bisect(marks, v["line"] - 1)
                            block = "\n".join(lines[v["line"] - 1:marks[end] if end < len(marks) else None])     # this host only, not its neighbours
                            bare = RL.without_comments(block)
                            find = lambda k: (re.findall(rf"(?im)^[ \t]*{k}\s+(\S+)", bare) or [None])[0]
                            on = (find("SSLEngine") or "").lower() == "on"
                            hosted = RL.apache_proxies(block, pools)
                            out["proxies_partial"] |= RL.apache_missed(block, hosted)
                            proxies = [{**p, "server": "apache", "file": v["file"], "listen": [v["addr"]],
                                        "names": [v["name"], *v["aliases"]]} for p in hosted]
                            size = RL.grown(size, proxies)
                            found.append((n, {
                                **v, **AP.site_info(block), "lac": AP.is_lac(text), "proxy": [p["url"] for p in hosted],
                                "includes": re.findall(r"(?im)^[ \t]*Include(?:Optional)?\s+(\S+)", bare),
                                "tls": _tls(ex, find("SSLCertificateFile"), "/etc/apache2", now) if on else None,
                                "logs": _site_logs(find("CustomLog"), find("ErrorLog"), "/var/log/apache2")}, proxies))
                        for _, host, proxies in sorted(found, key=lambda x: x[0]):
                            out["vhosts"].append(host)
                            out["proxies"] += proxies
                    calls += more
                    calls += _observe(ex, out["proxies"])
            elif r.status != "success":
                out["error"] = {"status": r.status, "message": r.message}
        out["_source"] = calls
        return out

    @app.get("/api/infra/samba/access")
    def infra_samba_access(request: Request, share: str, sess=Depends(require)):
        """One share: what smb.conf allows each valid user/group (read only, read/write list) next to what the shared
        directory's mode and ACL allow them (stat, getfacl, id). Without 'valid users' the owner, owning group and
        others are shown. An account that does not exist here is unknown, never 'denied'."""
        from ..core.actions import acl as AC
        from ..core.actions import samba as SB
        ex = ex_for(request)
        empty = lambda why_: {"share": share, "path": None, "error": why_, "owner": None, "group": None, "mode": None, "acl": None,
                              "acl_unread": False, "force_user": None, "rows": [], "_source": calls}
        with trace() as calls:
            tp = ex.run(["testparm", "-s", "--suppress-prompt"]) if ex.which("testparm") else None
            if tp is None or tp.returncode:             # a configuration that could not be read is not "no such share"
                return empty("testparm is not installed" if tp is None else (tp.stderr or tp.stdout or f"testparm: exit {tp.returncode}").strip()[-300:])
            shares = SB.parse_testparm(tp.stdout)
            sh = shares.get(share)
            if not sh or share == "global":
                raise HTTPException(404, "no share of that name")
            path = sh.get("path")
            try:
                st_ = ex.stat(path, follow=True) if path else None      # smbd follows a symlinked share path: judge the folder
            except OSError as e:
                st_, why = None, str(e)
            else:
                why = None if path else "no path"
            if st_ and st_["type"] != "dir":
                st_, why = None, f"{path} is not a directory"
            fa = ex.run(["getfacl", "-p", "--", path]) if st_ else None
            acl = AC.parse(fa.stdout) if fa is not None and fa.returncode == 0 else None
            acl_unread = st_ is not None and acl is None     # then a named entry or a mask could change groups and others

            def account(name):
                u = ex.run(["id", "-u", "--", name])
                g = ex.run(["id", "-nG", "--", name])
                if u.returncode or g.returncode or not u.stdout.strip().isdigit():
                    return None
                return int(u.stdout.strip()), set(g.stdout.split())

            # force user / force group: smbd opens the files as that account for every client (smb.conf(5))
            forced_user, forced_group = sh.get("force user"), (sh.get("force group") or "").lstrip("+")
            forced = account(forced_user) if forced_user else None
            principals = SB._names(sh.get("valid users"))
            if not principals and st_:
                principals = [st_["owner"], f"@{st_['group']}", "*"]
            if (sh.get("guest ok", sh.get("public", "no")) or "").lower() in ("yes", "true", "1"):
                principals.append((shares.get("global", {}).get("guest account") or "nobody"))
            rows = []
            for p_ in dict.fromkeys(principals):
                if p_ == "*":                                  # any other account: the 'other' bits
                    uid, groups, user, kind = -1, set(), "", "other"
                elif p_.startswith(("@", "+", "&")):           # a member of that group who is not the owner
                    uid, groups, user, kind = -1, {p_.lstrip("@+&")}, "", "group"
                else:
                    acc = account(p_)
                    uid, groups, user, kind = (*acc, p_, "user") if acc else (None, set(), p_, "user")
                w = SB.smb_write(sh, user, groups)             # smb.conf lists are checked against the connecting account
                fs_uid, fs_user, fs_groups = uid, user, set(groups)
                if forced_user:
                    fs_uid, fs_groups, fs_user = (forced[0], set(forced[1]), forced_user) if forced else (None, set(), forced_user)
                if forced_group:
                    fs_groups.add(forced_group)
                fs = SB.fs_access(st_, acl, fs_user, fs_uid, fs_groups) if st_ and fs_uid is not None else None
                if acl_unread and fs and fs["via"] not in ("owner", "root"):
                    fs = None                                  # not computed from the mode bits alone
                if fs and (forced_user or forced_group):
                    fs = {**fs, "via": f"force user {forced_user} · {fs['via']}" if forced_user else f"force group {forced_group} · {fs['via']}"}
                why_row = (None if fs else "no_folder" if not st_ else "no_account" if fs_uid is None
                           else "acl_unread")
                rows.append({"principal": p_, "kind": kind, "smb_write": w, "fs": fs, "verdict": SB.verdict(w, fs), "why": why_row})
        return {"share": share, "path": path, "error": why, "owner": st_ and st_["owner"], "group": st_ and st_["group"],
                "mode": st_ and st_["mode_octal"], "acl": None if acl is None else [e for e in acl if e["scope"] == "access"], "acl_unread": acl_unread,
                "force_user": forced_user, "rows": rows, "_source": calls}

    @app.get("/api/infra/samba/probe")
    def infra_samba_probe(request: Request, sess=Depends(require)):
        """smbclient -N -L //127.0.0.1 -g on the selected server: the shares the running smbd really announces to an
        anonymous client. Refused listing is an answer too (map to guest = never / restrict anonymous)."""
        ex = ex_for(request)
        with trace() as calls:
            if not ex.which("smbclient"):
                return {"installed": False, "_source": calls}
            r = ex.run(["smbclient", "-N", "-L", "//127.0.0.1", "-g"], timeout=20)
        shares = [{"type": p[0], "name": p[1], "comment": p[2] if len(p) > 2 else ""} for p in (ln.split("|") for ln in r.stdout.splitlines())
                  if len(p) >= 2 and p[0] in ("Disk", "IPC", "Printer")]
        # an answer is an error only when smbclient failed: share comments and the SMB1 workgroup trailer may say "failed"
        err = None if r.returncode == 0 else next((ln.strip() for ln in (r.stderr + "\n" + r.stdout).splitlines() if "NT_STATUS" in ln), f"exit {r.returncode}")
        return {"installed": True, "returncode": r.returncode, "shares": shares, "error": err,
                "_source": calls}

    @app.get("/api/infra/mariadb")
    def infra_mariadb(request: Request, sess=Depends(require)):
        from ..core.actions import web as WB
        from ..core.actions.mariadb import listed_db
        ex, lang = ex_for(request), lang_of(request)
        out = {"installed": ex.which("mariadb") is not None}
        if out["installed"]:
            r = runner_for(request).read("db.mariadb_read", {}, lang)
            want = len(WB.MARIADB_SQL) + 1                          # the last step is the replica status
            complete = r.status in ("success", "failed") and len(r.steps) == want
            # per statement: None = that statement did not answer (mariadb exit 1), never an empty result
            rows = [None if st_.returncode else [ln.split("\t") for ln in st_.stdout.splitlines() if ln]
                    for st_ in r.steps[:-1]] if complete else [None] * (want - 1)
            table = lambda n, keys: None if rows[n] is None else [dict(zip(keys, x)) for x in rows[n] if len(x) >= len(keys)]
            pairs = lambda n: None if rows[n] is None else {x[0]: x[1] for x in rows[n] if len(x) > 1}
            out.update({"version": rows[0][0][0] if rows[0] else None,
                        "databases": None if rows[1] is None else [x[0] for x in rows[1]],
                        "users": table(2, ("user", "host", "global")), "variables": pairs(3), "status": pairs(4),
                        # bytes of data + indexes per database (information_schema; NULL = no tables yet)
                        "sizes": None if rows[6] is None else {x[0]: int(x[1]) if x[1].isdigit() else 0 for x in rows[6] if len(x) > 1},
                        "grants": None if rows[5] is None else [{**g, "db": listed_db(g["db"])} for g in table(5, ("user", "host", "db", "level"))],
                        "processlist": None if rows[7] is None else [
                            {k: None if v == "NULL" else v for k, v in zip(("id", "user", "host", "db", "command", "time", "state"), x)}
                            for x in rows[7] if len(x) == 7],
                        "replica": None, "replica_error": None})
            if complete:
                repl = r.steps[-1]
                out["replica"] = None if repl.returncode else WB.parse_replica(repl.stdout)
                out["replica_error"] = (repl.stderr.strip()[-300:] or f"SHOW REPLICA STATUS: exit {repl.returncode}") if repl.returncode else None
            else:
                out["replica_error"] = r.message or "not read"
            if not complete or r.status != "success" or any(x is None for x in rows):
                failed = next((st_.stderr for st_ in r.steps if st_.returncode), "")
                out["error"] = {"status": r.status if r.status != "success" else "failed", "message": r.message or failed}
            out["_source"] = [st_.display for st_ in r.steps]
        return out

    @app.get("/api/infra/tomcat")
    def infra_tomcat(request: Request, sess=Depends(require)):
        """Deployed web applications (directory listing) and the connectors of server.xml (tomcat.read, as root)."""
        from ..core.actions import tomcat as TC
        ex = ex_for(request)
        with trace() as calls:
            installed = ex.exists("/var/lib/tomcat9")
            try:
                entries = {e["name"]: e for e in ex.list_dir("/var/lib/tomcat9/webapps")} if installed else {}
                listed = True
            except OSError:
                entries, listed = {}, False
            # Tomcat's own logs (catalina = server, localhost = applications, access log); the newest file of each kind.
            # An unreadable folder (750 tomcat:adm) is unknown, not "no logs".
            try:
                logs = sorted(e["name"] for e in ex.list_dir("/var/log/tomcat9")) if installed else []
                kinds: dict = {}
                for n in logs:
                    m = re.fullmatch(r"(catalina|localhost|localhost_access_log)\.(\d{4}-\d\d-\d\d)\.(log|txt)|(catalina\.out)", n)
                    if m:
                        kinds[m.group(1) or m.group(4)] = n          # sorted by name = by date: the last one wins
                log_files = [f"/var/log/tomcat9/{kinds[k]}" for k in sorted(kinds)]
            except OSError:
                log_files = None
            active = ex.run(["systemctl", "is-active", "tomcat9"]).stdout.strip() if installed else None
        names = set(entries)
        apps = sorted({n[:-4] if n.endswith(".war") else n for n in names})
        war = lambda n: entries.get(f"{n}.war")
        out = {"installed": installed, "active": active, "connectors": None, "logs": log_files if installed else [],
               "webapps": [{"name": n, "war": war(n) is not None, "unpacked": n in names,
                            "war_path": f"/var/lib/tomcat9/webapps/{n}.war" if war(n) else None, "war_mtime": war(n)["mtime"] if war(n) else None}
                           for n in apps] if listed else None}
        if installed:
            r = runner_for(request).read("tomcat.read", {}, lang_of(request))
            calls += [st_.display for st_ in r.steps]
            if r.status == "success" and r.steps and r.steps[0].returncode == 0:
                try:
                    out["connectors"] = TC.connectors(r.steps[0].stdout)
                except ValueError as e:
                    out["error"] = {"status": "failed", "message": str(e)}
            else:
                out["error"] = {"status": r.status, "message": r.message or next((st_.stderr for st_ in r.steps if st_.returncode), "")}
        out["_source"] = calls
        return out

    @app.get("/api/infra/http")
    def infra_http(request: Request, url: str, host: str = "", sess=Depends(require)):
        """A real HTTP request made FROM the selected server (curl): status, time, server header, where it connected."""
        from ..core.actions import web as WB
        if not WB.URL_RE.fullmatch(url) or (host and not WB.SERVER_NAME_RE.fullmatch(host)):
            raise HTTPException(400, "invalid url or host")
        argv = ["curl", "-sS", "-o", "/dev/null", "-D", "-", "-m", "5", "-w", "\nLAC %{http_code} %{time_total} %{remote_ip}:%{remote_port}"]
        if host:
            argv += ["-H", f"Host: {host}"]
        with trace() as calls:
            r = ex_for(request).run(argv + [url])
        m = re.search(r"^LAC (\d{3}) ([\d.]+) (\S*)$", r.stdout, re.M)
        server = re.search(r"^Server: (.+?)\r?$", r.stdout, re.M | re.I)
        return {"ok": bool(m) and m.group(1) != "000", "code": int(m.group(1)) if m else 0, "seconds": float(m.group(2)) if m else None,
                "connected": m.group(3) if m else None, "server": server.group(1) if server else None,
                "error": r.stderr.strip()[-300:], "_source": calls}
