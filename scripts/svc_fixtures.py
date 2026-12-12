"""Browser fixtures for scripts/e2e_consoles.py: console API responses replaced in the page.

FIXTURE DATA, not a measurement: DNS and DHCP are not installed on the development machine. Addresses are documentation
ranges (192.0.2.0/24, 198.51.100.0/24). The shapes follow lac/web/infra_api.py; tests/test_infra_api.py checks the real ones.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

NOW = 1_800_000_000
SRC = ["[fixture] no command ran"]


def route(pg, pattern, body):
    status, body = body if isinstance(body, tuple) else (200, body)
    pg.route(pattern, lambda r: r.fulfill(status=status, json=body))


def _summary(sid, title, package, unit, port, config, check, state):
    missing = state == "not_installed"
    active = {"running": ("active", "running"), "stopped": ("inactive", "dead"), "failed": ("failed", "failed")}.get(state, ("inactive", "dead"))
    return (re.compile(rf"/api/infra\?only={sid}$"), {"owners_known": True, "_source": SRC, "services": [{
        "id": sid, "title": title, "packages": {package: None if missing else "1.0-fixture"}, "check": check, "configs": [config],
        "units": [{"unit": unit, "LoadState": "not-found" if missing else "loaded", "ActiveState": active[0], "SubState": active[1],
                   "UnitFileState": "" if missing else "enabled", "MainPID": "4242" if state == "running" else "0"}],
        "ports": [{"port": port, "state": "listening" if state == "running" else "closed", "addrs": [], "others": []}]}]})


def _rr(name, type_, value, ttl=3600):
    return {"name": name, "ttl": ttl, "type": type_, "value": value}


def _zone(name, **kw):
    z = {"zone": name, "type": "primary", "file": f"/etc/bind/db.lac.{name}", "view": None, "kind": "forward", "builtin": False,
         "lac": False, "lac_records": [], "soa": None, "dynamic": False, "signed": False, "records": [], "check": {"ok": True, "output": ""}}
    z.update(kw)
    return z


def dns(state="running", views=True):
    soa = {"mname": "ns.lab.test.", "rname": "admin.lab.test.", "serial": 2026121201, "refresh": 3600, "retry": 900,
           "expire": 604800, "minimum": 300}
    zones = [
        _zone("lab.test", lac=True, lac_records=["www A 192.0.2.10"], soa=soa,
              records=[_rr("lab.test.", "SOA", "ns.lab.test. admin.lab.test. 2026121201 3600 900 604800 300"),
                       _rr("lab.test.", "NS", "ns.lab.test."), _rr("ns.lab.test.", "A", "192.0.2.1"), _rr("www.lab.test.", "A", "192.0.2.10")]),
        _zone("2.0.192.in-addr.arpa", file="/etc/bind/db.manual-reverse", kind="reverse",
              records=[_rr("10.2.0.192.in-addr.arpa.", "PTR", "www.lab.test.")]),
        _zone("mirror.test", type="secondary", file="/var/cache/bind/db.mirror", builtin=True),
        _zone("split.test", view="internal", file="/etc/bind/db.split-in", records=[_rr("split.test.", "A", "192.0.2.20")]),
        _zone("split.test", view="external", file="/etc/bind/db.split-out", records=[_rr("split.test.", "A", "198.51.100.20")]),
        _zone(".", type="hint", file="/usr/share/dns/root.hints", builtin=True),
    ]
    if not views:          # a server without views, with a dynamic zone
        zones = [z for z in zones if not z["view"]] + [_zone("dyn.test", file="/var/lib/bind/db.dyn", dynamic=True,
                                                             lac_records=["a A 192.0.2.30"], records=[_rr("a.dyn.test.", "A", "192.0.2.30")])]
    stopped = state != "running"
    return [
        _summary("dns", "DNS server (BIND9)", "bind9", "named", "53/udp", "/etc/bind/named.conf", "named-checkconf -z", state),
        (re.compile(r"/api/infra/dns$"), {"installed": True, "zones": zones, "views": ["internal", "external"] if views else [], "error": None,
                                          "active": "inactive" if stopped else "active", "_source": SRC}),
        (re.compile(r"/api/infra/dns/compare"), {"zone": "lab.test", "name": "www.lab.test.", "type": "A", "file": ["192.0.2.10"],
                                                 "answer": {"status": "NOERROR", "values": ["192.0.2.10"], "server": "127.0.0.1"},
                                                 "match": "same", "_source": SRC}),
    ]


def leases(n):
    out = []
    for i in range(n):
        ip = f"10.{i // 62500}.{i // 250 % 250}.{i % 250 + 1}"
        out.append({"ip": ip, "starts": "2027/01/15 07:00:00", "ends": "2027/01/15 09:00:00", "starts_ts": NOW - 3600, "ends_ts": NOW + 3600,
                    "state": "active", "mac": f"02:00:00:{i >> 16 & 255:02x}:{i >> 8 & 255:02x}:{i & 255:02x}", "hostname": f"pc-{i}",
                    "validity": "valid"})
    return out


def dhcp(state="running", events="ok", many=0):
    """events: ok | permission | cut (only the newest lines of the period were read)."""
    subnets = [
        {"subnet": "192.0.2.0/24", "range": ["192.0.2.100", "192.0.2.200"], "ranges": [["192.0.2.100", "192.0.2.200"]], "pools": [],
         "routers": "192.0.2.1", "dns": "192.0.2.1", "lease_time": "600", "max_lease_time": "7200", "shared_network": None,
         "iface": "lac-test-veth0", "lac": True, "stats": {"size": 101, "reserved_in_range": 1, "valid_leases": 1, "free": 99},
         "stats_reason": None},
        {"subnet": "198.51.100.0/24", "range": ["198.51.100.10", "198.51.100.20"], "ranges": [["198.51.100.10", "198.51.100.20"]],
         "pools": [{"ranges": [["198.51.100.10", "198.51.100.20"]], "statements": ['allow members of "lab"']}], "routers": None,
         "dns": None, "lease_time": None, "max_lease_time": None, "shared_network": "campus", "iface": None, "lac": False,
         "stats": None, "stats_reason": "unparsed"},
    ]
    one = [{"ip": "192.0.2.101", "starts": "2027/01/15 07:00:00", "ends": "2027/01/15 09:00:00", "starts_ts": NOW - 3600,
            "ends_ts": NOW + 3600, "state": "active", "mac": "02:aa:00:00:00:01", "hostname": "lab-pc", "validity": "valid"},
           {"ip": "192.0.2.102", "starts": "2027/01/15 01:00:00", "ends": "2027/01/15 02:00:00", "starts_ts": NOW - 20000,
            "ends_ts": NOW - 17000, "state": "active", "mac": "02:aa:00:00:00:02", "hostname": None, "validity": "expired"}]
    body = {"installed": True, "active": "active" if state == "running" else "inactive",
            "globals": {"default-lease-time": "600", "max-lease-time": "7200", "authoritative": ""}, "subnets": subnets,
            "hosts": [{"name": "printer", "mac": "02:aa:00:00:00:09", "ip": "192.0.2.150", "lac": True}],
            "unparsed": ['failover peer "lab-failover"'], "interfaces": ["lac-test-veth0"], "lac": ["dhcp subnet lac-test-veth0"],
            "leases": leases(many) if many else one, "ifaces": [{"name": "lac-test-veth0", "cidr": "192.0.2.1/24"}],
            "default_ifaces": ["ens32"], "check": {"ok": True, "output": ""}, "time_basis": "UTC", "now": NOW, "others": [], "_source": SRC}
    ev = {"items": [{"ts": NOW - 60, "type": "DHCPACK", "ip": "192.0.2.101", "mac": "02:aa:00:00:00:01",
                     "message": "DHCPACK on 192.0.2.101 to 02:aa:00:00:00:01 (lab-pc) via lac-test-veth0"}], "_source": SRC}
    if events == "cut":
        ev.update(truncated=True, lines=1000, oldest_ts=NOW - 300)
    if events == "permission":
        ev = {"items": [], "error": {"status": "permission_required", "message": "journal of isc-dhcp-server is not readable"}, "_source": SRC}
    return [
        _summary("dhcp", "DHCP server (isc-dhcp-server)", "isc-dhcp-server", "isc-dhcp-server", "67/udp", "/etc/dhcp/dhcpd.conf",
                 "dhcpd -t -4 -cf /etc/dhcp/dhcpd.conf", state),
        (re.compile(r"/api/infra/dhcp$"), body),
        (re.compile(r"/api/infra/dhcp/events"), ev),
    ]


def console_checks(open_page, settle, check, out):
    """What each console must say (and must not claim)."""
    text = lambda pg: pg.inner_text(".main")
    # ------------------------------------------------------------- DNS
    pg = open_page("#/svc/dns/zones", dns())
    check("fixture dns: views are called read-only", "view" in text(pg) and "읽기만" in text(pg), text(pg)[:300])
    check("fixture dns: secondary zone listed, no records invented", "mirror.test" in text(pg) and "secondary" in text(pg))
    check("fixture dns: reverse zone marked", "역방향" in text(pg))
    pg.close()
    pg = open_page("#/svc/dns/records?zone=lab.test", dns())
    check("fixture dns: records of the chosen zone", "www" in text(pg) and "192.0.2.10" in text(pg), text(pg)[:300])
    pg.locator(".main tr", has_text="192.0.2.10").locator("button", has_text="비교").click()
    settle(pg)
    check("fixture dns: file and answer compared", "같음" in pg.inner_text("body"))
    pg.screenshot(path=out / "fixture-dns-compare.png", full_page=True)
    pg.close()
    pg = open_page("#/svc/dns/records?zone=split.test&view=external", dns())
    check("fixture dns: a view zone shows its own records", "198.51.100.20" in text(pg) and "192.0.2.20" not in text(pg), text(pg)[:400])
    check("fixture dns: no record editing inside a view", pg.locator(".main button", has_text="레코드 추가").count() == 0)
    pg.close()
    add = lambda pg: pg.locator(".main button", has_text="영역 추가").count()
    for tab in ("", "/zones"):
        pg = open_page("#/svc/dns" + tab, dns())
        check(f"fixture dns: no add-zone button with views {tab or '/overview'}", add(pg) == 0)
        pg.close()
        pg = open_page("#/svc/dns" + tab, dns(views=False))
        check(f"fixture dns: add-zone button without views {tab or '/overview'}", add(pg) == 1)
        pg.close()
    pg = open_page("#/svc/dns/records?zone=dyn.test", dns(views=False))
    check("fixture dns: dynamic zone is marked as a file view", "동적" in text(pg) and "저널" in text(pg), text(pg)[:400])
    check("fixture dns: no record editing in a dynamic zone", pg.locator(".main button", has_text="레코드 추가").count() == 0
          and pg.locator(".main tr button", has_text="삭제").count() == 0)
    pg.screenshot(path=out / "fixture-dns-dynamic.png", full_page=True)
    pg.close()
    pg = open_page("#/svc/dhcp/logs", dhcp(events="cut"))
    settle(pg)
    check("fixture dhcp: a cut period is announced", "최신 1000줄" in text(pg), text(pg)[:400])
    pg.close()
    # ------------------------------------------------------------- DHCP
    pg = open_page("#/svc/dhcp/pools", dhcp())
    check("fixture dhcp: partial configuration is announced", "해석하지 못한 구성" in text(pg) and "lab-failover" in text(pg), text(pg)[:300])
    check("fixture dhcp: no usage number for a partly read subnet", "사용률을 계산하지 않" in text(pg))
    pg.screenshot(path=out / "fixture-dhcp-pools.png", full_page=True)
    pg.close()
    pg = open_page("#/svc/dhcp/leases", dhcp())
    check("fixture dhcp: expired lease is said to be expired", "만료됨" in text(pg), text(pg)[:400])
    check("fixture dhcp: a lease never means the client is online", "접속 중" not in text(pg) and "online" not in text(pg).lower())
    check("fixture dhcp: time basis shown", "UTC" in text(pg))
    pg.close()
    pg = open_page("#/svc/dhcp/leases", dhcp(many=5000))
    n = pg.locator(".main table tbody tr").count()
    check("fixture dhcp: 5000 leases are paged", 0 < n <= 100 and "5000" in text(pg).replace(",", ""), n)
    pg.close()
    for more in CHECKS:
        more(open_page, settle, check, out, text)
    pg = open_page("#/svc/dhcp/leases", dhcp(state="stopped"))
    check("fixture dhcp stopped: leases shown as file contents, state said", "실행 중이 아" in text(pg) and "192.0.2.101" in text(pg))
    pg.close()


# ------------------------------------------------------------------ consoles D3+
def _svc(sid, state="running", package=None, unit=None, port="0/tcp"):
    return _summary(sid, f"{sid} (fixture)", package or sid, unit or sid, port, f"/etc/{sid}.conf", f"{sid} -t", state)


def nfs(state="running", known=True):
    o = lambda access, squash="root_squash": {"access": access, "sync": True, "squash": squash}
    cmp_ = lambda path, client, st, c, a, differs=False: {"path": path, "client": client, "state": st if known else "unknown", "config": c,
                                                          "active": a if known else None, "differs": differs and known, "file": "/etc/exports" if c else None, "lac": False}
    compare = [cmp_("/srv/lab/both", "192.0.2.0/24", "both", o("rw"), o("rw")), cmp_("/srv/lab/only", "192.0.2.9", "config_only", o("ro"), None),
               cmp_("/srv/lab/changed", "*", "both", o("ro"), o("rw", "no_root_squash"), True)]
    body = {"installed": True, "configured": [{"path": c["path"], "clients": [], "file": "/etc/exports", "lac": False} for c in compare],
            "active": [{"path": "/srv/lab/both", "client": "192.0.2.0/24", "options": ["rw"]}] if known else [], "active_known": known,
            "compare": compare, "unparsed": [], "conf_error": None, "peers": ["192.0.2.50"],
            "mounts": [{"target": "/mnt/lac-test-nfs", "source": "192.0.2.5:/srv/x", "fstype": "nfs4", "options": "rw"}], "_source": SRC}
    if not known:
        body["error"] = {"status": "permission_required", "message": "exportfs needs root"}
    return [_svc("nfs", state, "nfs-kernel-server", "nfs-server", "2049/tcp"), (re.compile(r"/api/infra/nfs$"), body)]


def samba(state="running", known=True):
    k = lambda v: v if known else None
    body = {"installed": True, "global": {"workgroup": "LAB", "server role": "standalone server"}, "lac": ["lac-test-share"], "conf_error": None,
            "shares": [{"name": "lac-test-share", "path": "/srv/lac-test-share", "read only": "No", "valid users": "alice"},
                       {"name": "public", "path": "/srv/public/a-long-directory-name-for-wrapping", "guest ok": "Yes"}],
            "users": k(["alice", "bob"]), "connections": k([{"share": "lac-test-share", "pid": "4242", "machine": "192.0.2.5"}]),
            "sessions": k([{"pid": "4242", "user": "alice", "group": "alice", "machine": "192.0.2.5 (ipv4:192.0.2.5:51000)", "protocol": "SMB3_11",
                            "encryption": "-", "signing": "partial(AES-128-CMAC)"}, {"raw": "odd line from another samba version"}]),
            "locks": k([{"pid": "4242", "user_id": "1000", "mode": "DENY_NONE", "rw": "RDONLY", "path": "/srv/lac-test-share", "name": "report.txt",
                         "time": "Fri Dec 12 10:00:00 2026"}]), "_source": SRC}
    if not known:
        body["error"] = {"status": "permission_required", "message": "smbstatus needs root"}
    return [_svc("samba", state, "samba", "smbd", "445/tcp"), (re.compile(r"/api/infra/samba$"), body),
            (re.compile(r"/api/files/detail"), {"ls_output": "drwxrws--- 2 root smbgroup 4096 Dec 12 /srv/lac-test-share", "acl": "user::rwx", "_source": SRC}),
            (re.compile(r"/api/infra/samba/access"), {"share": "lac-test-share", "path": "/srv/lac-test-share", "error": None, "owner": "root", "group": "smbgroup",
             "mode": "2770", "acl": [], "_source": SRC, "rows": [
                 {"principal": "alice", "kind": "user", "smb_write": True, "fs": {"read": True, "write": False, "via": "other"}, "verdict": "fs_denies_write"},
                 {"principal": "@smbgroup", "kind": "group", "smb_write": True, "fs": {"read": True, "write": True, "via": "group smbgroup"}, "verdict": "write"}]}),
            (re.compile(r"/api/infra/samba/probe"), {"installed": True, "returncode": 0, "error": None, "_source": SRC,
             "shares": [{"type": "Disk", "name": "lac-test-share", "comment": ""}, {"type": "IPC", "name": "IPC$", "comment": "IPC Service"}]})]


def samba_checks(open_page, settle, check, out, text):
    pg = open_page("#/svc/samba/sessions", samba())
    check("fixture samba: sessions, open files and unparsed rows are shown", "alice" in text(pg) and "report.txt" in text(pg) and "odd line from" in text(pg), text(pg)[:400])
    pg.screenshot(path=out / "fixture-samba-sessions.png", full_page=True)
    pg.close()
    pg = open_page("#/svc/samba/sessions", samba(known=False))
    check("fixture samba: unreadable sessions are unknown, not zero", "권한이 필요" in text(pg) and "알 수 없음" in text(pg) and "세션이 없습니다" not in text(pg), text(pg)[:400])
    pg.close()
    pg = open_page("#/svc/samba/shares", samba())
    pg.locator(".main tr", has_text="lac-test-share").first.click()
    settle(pg)
    check("fixture samba: share detail shows directory permissions", "smbgroup" in pg.inner_text("body"))
    pg.close()


def web(kind, state="running", ok=True):
    tls = {"cert": "/etc/ssl/certs/lab.crt", "not_after": "Jan 25 08:00:00 2027 GMT", "days_left": 10, "subject": "CN = lab.test"}
    logs = {"access": f"/var/log/{kind}/lab.access.log", "error": f"/var/log/{kind}/error.log", "default": ["error"]}
    key, name = ("servers", "lab") if kind == "nginx" else ("vhosts", "lab.conf")
    file = f"/etc/{kind}/sites-enabled/{name}"
    base = {"file": file, "tls": tls, "logs": logs, "includes": []}
    if kind == "nginx":
        sites = [{**base, "listen": ["443 ssl"], "server_name": ["lab.test"], "root": None, "proxy_pass": ["http://127.0.0.1:8080", "http://backend_pool"]},
                 {**base, "listen": ["80"], "server_name": ["plain.test"], "root": "/srv/www", "proxy_pass": [], "tls": None, "includes": ["snippets/more.conf"]}]
    else:
        sites = [{**base, "addr": "*:443", "name": "lab.test", "aliases": ["www.lab.test"], "line": 1, "root": None, "proxy": ["http://127.0.0.1:8080/"], "lac": False},
                 {**base, "addr": "*:80", "name": "plain.test", "aliases": [], "line": 9, "root": "/srv/www", "proxy": [], "lac": False, "tls": None, "includes": ["conf.d/x.conf"]}]
    tg = lambda port, state, host="127.0.0.1": {"host": host, "port": port, "state": state, "connections": 2 if state == "connected" else 0, "local": host == "127.0.0.1"}
    proxies = [{"server": kind, "file": file, "listen": ["443"], "names": ["lab.test"], "location": loc, "url": url, "upstream": up, "targets": tgs}
               for loc, url, up, tgs in (("/", "http://127.0.0.1:8080", None, [tg(8080, "connected")]), ("/two", "http://127.0.0.1:8081", None, [tg(8081, "listening")]),
                                         ("/gone", "http://127.0.0.1:9", None, [tg(9, "closed")]), ("/far", "http://backend_pool", "backend_pool", [tg(80, "unverified", "192.0.2.9")]))]
    body = {"installed": True, "available": [name], "enabled": [name], key: sites if ok else None, "proxies": proxies if ok else None,
            "check": {"ok": ok, "output": "" if ok else "nginx: [emerg] unexpected end of file"}, "_source": SRC}
    return [_svc(kind, state, "nginx" if kind == "nginx" else "apache2", "nginx" if kind == "nginx" else "apache2", "80/tcp"),
            (re.compile(rf"/api/infra/{kind}$"), body),
            (re.compile(r"/api/infra/http"), {"ok": True, "code": 502, "seconds": 0.01, "connected": "127.0.0.1:8080", "server": "lab", "error": "", "_source": SRC})]


def web_checks(open_page, settle, check, out, text):
    for kind in ("nginx", "apache"):
        pg = open_page(f"#/svc/{kind}/overview", web(kind))
        lines = pg.locator(".card", has_text="리버스 프록시 관계").locator(".flow-row").evaluate_all(
            "rows => rows.map(r => [...r.querySelectorAll('.flow-link')].pop().className.replace('flow-link ', ''))")
        check(f"fixture {kind}: connected / listening / nothing there / other machine are four different lines",
              lines == ["cfg", "cfg", "down", "unv"], lines)
        pg.locator(".card", has_text="리버스 프록시 관계").screenshot(path=out / f"fixture-{kind}-proxy.png")
        pg.close()
        pg = open_page(f"#/svc/{kind}/probe", web(kind))
        before = text(pg)
        check(f"fixture {kind}: a proxy target is not shown as working before a request", "확인 안 함" in before and "HTTP 502" not in before, before[:400])
        pg.locator(".main button", has_text="서버에서 요청").first.click()
        settle(pg)
        check(f"fixture {kind}: the request result is shown apart from the configuration", "HTTP 502" in text(pg) and "실제 요청" in text(pg), text(pg)[:400])
        pg.screenshot(path=out / f"fixture-{kind}-probe.png", full_page=True)
        pg.close()
        pg = open_page(f"#/svc/{kind}/sites", web(kind))
        check(f"fixture {kind}: certificate days and partial block are shown", "10일 남음" in text(pg) and "일부" in text(pg), text(pg)[:400])
        pg.close()
        pg = open_page(f"#/svc/{kind}/sites", web(kind, ok=False))
        check(f"fixture {kind}: a failed config test is not an empty site list", "알 수 없음" in text(pg) and "사이트가 없습니다" not in text(pg), text(pg)[:400])
        pg.close()


def tomcat(known=True):
    body = {"installed": True, "active": "active", "webapps": [{"name": "ROOT", "war": False, "unpacked": True}, {"name": "lac-test-app", "war": True, "unpacked": True,
                                                                                                         "war_path": "/var/lib/tomcat9/webapps/lac-test-app.war", "war_mtime": 1797000000}],
            "logs": ["/var/log/tomcat9/catalina.2026-12-12.log", "/var/log/tomcat9/localhost.2026-12-12.log"],
            "connectors": [{"port": "8080", "protocol": "HTTP/1.1", "address": None, "redirect_port": "8443", "tls": False}] if known else None, "_source": SRC}
    if not known:
        body["error"] = {"status": "permission_required", "message": "server.xml needs root"}
    return [_svc("tomcat", "running", "tomcat9", "tomcat9", "8080/tcp"), (re.compile(r"/api/infra/tomcat$"), body),
            (re.compile(r"/api/infra/http"), {"ok": True, "code": 200, "seconds": 0.02, "connected": "127.0.0.1:8080", "server": None, "error": "", "_source": SRC})]


def mariadb(known=True):
    k = lambda v: v if known else None
    body = {"installed": True, "version": k("10.6.18-MariaDB"), "databases": k(["mysql", "lac_test_app"]),
            "users": k([{"user": "root", "host": "localhost", "global": "all"}, {"user": "lac_test_app", "host": "192.0.2.%", "global": "none"},
                        {"user": "lac_test_admin", "host": "localhost", "global": "all"}]),
            "sizes": k({"mysql": 2539520, "lac_test_app": 49152}),
            "variables": k({"bind_address": "127.0.0.1", "port": "3306", "wsrep_on": "OFF"}), "status": k({"Uptime": "3600", "Threads_connected": "2", "Max_used_connections": "7", "Slow_queries": "1", "Questions": "420",
                                                                                                                 "Aborted_connects": "0", "Innodb_buffer_pool_bytes_data": "8388608"}),
            "grants": k([{"user": "lac_test_app", "host": "192.0.2.%", "db": "lac_test_app", "level": "readwrite"}]),
            "processlist": k([{"id": "7", "user": "lac_test_app", "host": "192.0.2.5:51000", "db": "lac_test_app", "command": "Sleep", "time": "12", "state": None}]),
            "replica": None, "replica_error": None if known else "mariadb exit 1", "_source": SRC}
    if not known:
        body["error"] = {"status": "permission_required", "message": "mariadb needs root"}
    return [_svc("mariadb", "running", "mariadb-server", "mariadb", "3306/tcp"), (re.compile(r"/api/infra/mariadb$"), body)]


def app_checks(open_page, settle, check, out, text):
    pg = open_page("#/svc/tomcat/apps", tomcat())
    check("fixture tomcat: an application is not said to answer before a request", "lac-test-app" in text(pg) and "HTTP 200" not in text(pg), text(pg)[:400])
    pg.locator(".main tr", has_text="lac-test-app").locator("button", has_text="HTTP 확인").click()
    settle(pg)
    check("fixture tomcat: request result", "HTTP 200" in text(pg), text(pg)[:400])
    pg.close()
    pg = open_page("#/svc/tomcat/connectors", tomcat(known=False))
    check("fixture tomcat: unreadable connectors are unknown", "알 수 없음" in text(pg) and "선언된 커넥터가 없습니다" not in text(pg), text(pg)[:400])
    pg.close()
    pg = open_page("#/svc/mariadb/replication", mariadb())
    check("fixture mariadb: no replica is 'not configured', not OK", "구성되어 있지 않" in text(pg), text(pg)[:400])
    pg.close()
    pg = open_page("#/svc/mariadb/connections", mariadb(known=False))
    check("fixture mariadb: unreadable connections are unknown, not none", "권한이 필요" in text(pg) and "표시할 연결이 없습니다" not in text(pg), text(pg)[:400])
    pg.close()


def ssh(known=True):
    body = {"files": ["/etc/ssh/sshd_config", "/etc/ssh/sshd_config.d/50-lab.conf"], "match": [{"criteria": "Group sftpusers", "settings": {"ChrootDirectory": "/srv/sftp/%u"}}],
            "lac": {}, "file_values": {"passwordauthentication": "yes", "port": "22"}, "file_error": None,
            "effective": {"port": ["22"], "listenaddress": ["0.0.0.0:22", "[::]:22"], "passwordauthentication": "no", "x11forwarding": "yes",
                          "subsystem": "sftp internal-sftp"} if known else {},
            "chroot": {}, "sftp": known, "lac_settings": {}, "differs": ["passwordauthentication"] if known else [], "setting_choices": {"PasswordAuthentication": ["yes", "no"]}, "_source": SRC}
    if not known:
        body["error"] = {"status": "permission_required", "message": "sshd -T needs root"}
    return [_svc("ssh", "running", "openssh-server", "ssh", "22/tcp"), (re.compile(r"/api/infra/ssh(\?.*)?$"), body),
            (re.compile(r"/api/infra/ssh/sessions"), {"logins": [{"user": "guru", "tty": "pts/0", "since": "2026-12-12 10:00", "from": "192.0.2.5"}],
                                                      "tcp": [{"local": "192.0.2.1:22", "peer": "192.0.2.5:51000"}] if known else None, "ports": ["22"], "_source": SRC}),
            (re.compile(r"/api/logs/logins"), {"last": {"rows": [], "since": None}, "failed": {"rows": [], "since": None},
                                               "failed_status": {"status": "permission_required", "message": "lastb needs root"}, "_source": SRC})]


def timesync(daemon="chrony", answers=True):
    body = {"show": {"NTPSynchronized": "yes", "NTP": "yes", "Timezone": "Asia/Seoul", "CanNTP": "yes"}, "daemon": daemon, "units": {}, "chrony_installed": daemon == "chrony",
            "port123": False, "_source": SRC}
    if daemon == "chrony":
        body.update(sources=[{"mode": "^", "state": "*", "state_text": "synced", "name": "ntp.lab.test", "stratum": 2, "poll": 6, "reach": 255, "last_rx": "10", "offset": 0.000123, "error": 0.001}] if answers else None,
                    tracking={"ref_name": "ntp.lab.test", "stratum": 3, "system_offset": 0.000045} if answers else None, allow=["192.0.2.0/24"], lac_sources=[], lac_allow=[])
    else:
        body["timesync"] = {"Server": "192.0.2.123 (ntp.lab.test)", "Offset": "+1.234ms", "Delay": "12.3ms", "Poll interval": "34min 8s", "Stratum": "2"}
    clock = {"timezone": "Asia/Seoul", "now": "Fri 2026-12-12 10:00:00 KST", "utc": "Fri 2026-12-12 01:00:00 UTC", "local_rtc": "no", "ntp": "yes", "synced": "yes",
             "zones": ["Asia/Seoul", "UTC"], "_source": SRC}
    return [_svc("time", "running", "chrony" if daemon == "chrony" else "systemd-timesyncd", daemon, "123/udp"),
            (re.compile(r"/api/infra/time$"), body), (re.compile(r"/api/sysconf/time$"), clock)]


def access_checks(open_page, settle, check, out, text):
    pg = open_page("#/svc/ssh/settings", ssh())
    check("fixture ssh: a value that differs from the file is marked", "다름" in text(pg) and "passwordauthentication" in text(pg), text(pg)[:400])
    pg.screenshot(path=out / "fixture-ssh-settings.png", full_page=True)
    pg.close()
    pg = open_page("#/svc/ssh/settings", ssh(known=False))
    check("fixture ssh: unreadable effective settings are unknown", "권한이 필요" in text(pg) and "알 수 없음" in text(pg), text(pg)[:400])
    pg.close()
    pg = open_page("#/svc/ssh/logins", ssh(known=False))
    check("fixture ssh: unknown connections are not 'none'", "연결이 없습니다" not in text(pg) and "알 수 없음" in text(pg) and "권한이 필요" in text(pg), text(pg)[:500])
    pg.close()
    pg = open_page("#/svc/ssh/logins", ssh())
    heads = pg.locator(".main table th").all_inner_texts()
    check("fixture ssh: the account column is named for the account", "계정" in heads and not any("sshd -T" in h for h in heads), heads)
    pg.close()
    pg = open_page("#/svc/time/sources", timesync("chrony"))
    check("fixture time: chrony offsets in seconds", "오프셋 (초)" in text(pg) and "0.000123" in text(pg), text(pg)[:400])
    pg.close()
    pg = open_page("#/svc/time/sources", timesync("systemd-timesyncd"))
    check("fixture time: timesyncd values kept with their units", "+1.234ms" in text(pg) and "34min 8s" in text(pg), text(pg)[:400])
    pg.close()
    pg = open_page("#/svc/time/sources", timesync("chrony", answers=False))
    check("fixture time: unanswered chronyc is not 'no source'", "알 수 없" in text(pg) and "소스가 없습니다" not in text(pg), text(pg)[:400])
    pg.close()
    pg = open_page("#/svc/time/clock", timesync())
    check("fixture time: time zone of the server is here", "Asia/Seoul" in text(pg) and pg.locator(".main button", has_text="시간대 변경").count() == 1)
    pg.close()


def sysctl():
    rows = [{"key": "net.ipv4.tcp_syncookies", "value": "1", "boot": [{"file": "/etc/sysctl.d/10-network-security.conf", "key": "net.ipv4.tcp_syncookies", "value": "1", "lac": False}]},
            {"key": "net.core.somaxconn", "value": None, "boot": []}]
    return [(re.compile(r"/api/sysconf/sysctl\?keys="), {"rows": rows, "lac_file": "/etc/sysctl.d/99-zz-lac.conf", "_source": SRC})]


def kernel_checks(open_page, settle, check, out, text):
    pg = open_page("#/network?tab=advanced", sysctl())
    check("kernel: TCP parameters sit on the network screen, unread ones are unknown", "net.ipv4.tcp_syncookies" in text(pg) and "알 수 없음" in text(pg), text(pg)[:400])
    pg.screenshot(path=out / "fixture-network-advanced.png", full_page=True)
    pg.close()
    pg = open_page("#/network?tab=routes", sysctl())
    check("kernel: forwarding sits under the routes", "패킷 전달" in text(pg), text(pg)[:400])
    pg.close()
    pg = open_page("#/storage?tab=swap", sysctl())
    check("kernel: swappiness sits on the swap tab", "메모리 파라미터" in text(pg), text(pg)[:400])
    pg.close()
    pg = open_page("#/sysconf?tab=time", [])
    pg.wait_for_url(re.compile(r"#/svc/time/clock"))
    settle(pg)
    check("kernel: the old time zone link leads to the time console", "#/svc/time/clock" in pg.url and "시간대" in text(pg), pg.url)
    pg.close()


def _patched(routes, endswith, change):
    """The same fixture with its console answer changed (the route whose pattern ends with `endswith`)."""
    for pattern, body in routes:
        if pattern.pattern.endswith(endswith):
            change(body)
    return routes


def review_checks(open_page, settle, check, out, text):
    ssh_part = lambda: _patched(ssh(), r"/api/infra/ssh(\?.*)?$", lambda b: b.update(match=[], file_values=None, differs=[], file_error="x.conf: Permission denied"))
    pg = open_page("#/svc/ssh/match", ssh_part())
    check("review ssh: an unreadable drop-in is not 'no Match blocks'", "Match 블록 없음" not in text(pg) and "알 수 없음" in text(pg), text(pg)[:400])
    pg.close()
    pg = open_page("#/svc/ssh/overview", ssh_part())
    row_ = pg.locator(".main .card", has_text="SFTP").last.inner_text()
    check("review ssh: the Match count is unknown, not 0", "알 수 없음" in row_, row_)
    pg.close()

    def unread(b):
        b["vhosts"] = [{"addr": "*:80", "name": "hidden.test", "aliases": [], "file": "/etc/apache2/sites-enabled/lac-x.conf", "line": 1, "unread": "Permission denied",
                        "root": None, "proxy": [], "includes": [], "lac": False, "tls": None, "logs": {"access": None, "error": None, "default": []}}]
    pg = open_page("#/svc/apache/sites", _patched(web("apache"), "/api/infra/apache$", unread))
    row_ = pg.locator(".main tbody tr").first.inner_text()
    check("review apache: an unread site file shows unknown", "알 수 없음" in row_, row_)
    pg.close()
    pg = open_page("#/svc/apache/probe", _patched(web("apache"), "/api/infra/apache$", unread))
    check("review apache: unread sites are not 'no proxy target'", "프록시 대상이 없습니다" not in text(pg), text(pg)[:400])
    pg.close()

    pg = open_page("#/svc/nfs/conns", _patched(nfs(), "/api/infra/nfs$", lambda b: b.update(peers=None, mounts=None)))
    check("review nfs: failed ss/findmnt are unknown", "TCP 연결이 없습니다" not in text(pg) and text(pg).count("알 수 없음") >= 2, text(pg)[:400])
    pg.close()

    def time_unknown(b):
        b.update(port123=None, allow=None, tracking=None)
    pg = open_page("#/svc/time/sources", _patched(timesync(), "/api/infra/time$", time_unknown))
    check("review time: unread port and allow lines are not 'closed' or empty", "closed" not in text(pg) and text(pg).count("알 수 없") >= 2, text(pg)[:600])
    pg.close()
    pg = open_page("#/svc/time/sources", _patched(timesync("systemd-timesyncd"), "/api/infra/time$", lambda b: b.update(timesync=None)))
    check("review time: unread timesyncd status is unknown", "알 수 없" in text(pg), text(pg)[:1200])
    pg.close()
    pg = open_page("#/svc/time/overview", _patched(timesync(), "/api/infra/time$", lambda b: b.update(daemon=None, daemon_unknown=True)))
    check("review time: no answer about the daemon is not 'no daemon'", "실행 중인 시간 데몬 없음" not in text(pg) and "알 수 없음" in text(pg), text(pg)[:1200])
    pg.close()

    pg = open_page("#/svc/ssh/logins", _patched(ssh(), "/api/logs/logins", lambda b: b.update(last_status={"status": "failed", "message": "last: cannot open wtmp"})))
    check("review ssh: a failed 'last' is not 'no record'", "cannot open wtmp" in text(pg), text(pg)[:600])
    pg.close()

    pg = open_page("#/svc/nginx/logs", web("nginx") + [(re.compile(r"/api/logs/file"), (403, {"detail": "not under /var/log"}))])
    pg.locator(".main button", has_text="lab.access.log").click()
    pg.wait_for_timeout(800)
    check("review web: a refused log file is said, not an endless spinner", pg.locator(".main .loading").count() == 0 and "not under /var/log" in text(pg), text(pg)[-300:])
    pg.close()


SMALL_TEXT = """() => { const out = {}; for (const el of document.querySelectorAll('.main *')) {
  if (![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
  const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
  const fs = parseFloat(getComputedStyle(el).fontSize); if (fs < 12) out[el.tagName.toLowerCase() + '.' + el.className + ' ' + fs] = 1; }
  return Object.keys(out); }"""


def audit_checks(open_page, settle, check, out, text):
    """Full product audit (after 5023ca9): layout on 1366x768, small text, sorting, and states that looked like another one."""
    pg = open_page("#/svc/ssh/settings", ssh())
    top = pg.locator(".main .svc-tabs").bounding_box()["y"]
    # the helper notice is a page-wide banner that only shows while the helper is missing or outdated; it is not the console
    banner = pg.evaluate("() => { const b = document.querySelector('.main .helper-warning'); return b ? b.getBoundingClientRect().height + parseFloat(getComputedStyle(b).marginBottom) : 0 }")
    check("audit layout: on 1366x768 the console tabs start in the upper half", top - banner <= 384, f"tabs at y={top} (helper banner {banner}px)")
    box = pg.locator(".main input.input").first.evaluate("e => [getComputedStyle(e).height, getComputedStyle(e).borderTopLeftRadius]")
    check("audit layout: a text field without a type attribute is styled like the others", box[0] == "34px" and box[1] != "0px", box)
    pg.screenshot(path=out / "audit-ssh-1366.png")
    pg.close()
    for path, routes in (("#/svc/dhcp/leases", dhcp()), ("#/svc/dns/zones", dns()), ("#/svc/ssh/settings", ssh())):
        pg = open_page(path, routes)
        small = pg.evaluate(SMALL_TEXT)
        check(f"audit text: nothing under 12px on {path}", not small, small[:6])
        pg.close()

    def with_abandoned(b):
        b["leases"] = b["leases"] + [
            {"ip": "192.0.2.103", "starts": "2027/01/15 07:00:00", "ends": "2027/01/16 07:00:00", "starts_ts": NOW - 3600, "ends_ts": NOW + 80000,
             "state": "abandoned", "mac": "", "hostname": None, "validity": "valid", "status": "abandoned"},
            {"ip": "192.0.2.104", "starts": "2027/01/15 07:00:00", "ends": "never", "starts_ts": NOW - 3600, "ends_ts": None,
             "state": "active", "mac": "02:aa:00:00:00:04", "hostname": "bootp", "validity": "valid", "status": "valid"}]
        for x in b["leases"][:2]:
            x["status"] = x["validity"]
    pg = open_page("#/svc/dhcp/overview", _patched(dhcp(), "/api/infra/dhcp$", with_abandoned))
    check("audit dhcp: an abandoned address is not counted as a lease in use", "만료 전 임대 2개" in text(pg) and "abandoned 1" in text(pg), text(pg)[200:700])
    pg.close()
    pg = open_page("#/svc/dhcp/leases", _patched(dhcp(), "/api/infra/dhcp$", with_abandoned))
    row_ = pg.locator(".main tbody tr", has_text="192.0.2.103").inner_text()
    check("audit dhcp: an abandoned lease is not badged 'not expired'", "만료 전" not in row_ and "abandoned" in row_, row_)
    pg.locator(".main th", has_text="끝").click()
    rows = pg.locator(".main tbody tr").all_inner_texts()
    check("audit dhcp: sorted by end, a lease that never ends comes last", "192.0.2.104" in rows[-1] and "192.0.2.102" in rows[0], [r[:14] for r in rows])
    pg.close()

    pg = open_page("#/svc/nginx/sites", web("nginx"))
    first = lambda: pg.locator(".main tbody tr").first.inner_text()
    pg.locator(".main th", has_text="server name").click()
    a = first()
    pg.locator(".main th", has_text="server name").click()
    check("audit web: the server name column really sorts", "lab.test" in a and "plain.test" in first(), [a[:20], first()[:20]])
    pg.close()

    def inherited(b):
        b["servers"][1].update(listen=["443 ssl"], tls=None)
    pg = open_page("#/svc/nginx/sites", _patched(web("nginx"), "/api/infra/nginx$", inherited))
    row_ = pg.locator(".main tbody tr", has_text="plain.test").inner_text()
    check("audit web: HTTPS with the certificate set outside the block is not shown as no TLS", "상위 블록" in row_, row_)
    pg.close()

    def with_boot(b):
        b["last"] = {"rows": [{"user": "reboot", "tty": "system boot", "host": "6.8.0-149-generic", "start": "2026-12-11T22:25:15+09:00", "end": None, "state": "still running", "kind": "boot"},
                              {"user": "guru", "tty": "tty2", "host": "0.0.0.0", "start": "2026-12-11T22:25:30+09:00", "end": None, "state": "still logged in", "kind": "login"}], "since": None}
        b["last_status"] = {"status": "success", "message": None}
    pg = open_page("#/svc/ssh/logins", _patched(ssh(), "/api/logs/logins", with_boot))
    check("audit ssh: boot records are not listed as logins, a console login has no network address", "system boot" not in text(pg) and "0.0.0.0" not in text(pg) and "tty2" in text(pg), text(pg)[-500:])
    pg.close()

    def odd_zones(b):
        b["zones"] = [_zone("ref.test", type="", file=None, records=None, check=None, builtin=True, in_view="internal", view="external"),
                      _zone("locked.test", records=None, check=None, unread="zone locked.test/IN: loading from master file /etc/bind/db.locked failed: permission denied")]
        b["views"] = []
    pg = open_page("#/svc/dns/zones", _patched(dns(), "/api/infra/dns$", odd_zones))
    row_ = pg.locator(".main tbody tr", has_text="ref.test").inner_text()
    check("audit dns: an in-view reference is not 'not the primary here'", "원본이 아님" not in row_ and "in-view" in row_, row_)
    row_ = pg.locator(".main tbody tr", has_text="locked.test").inner_text()
    check("audit dns: a zone file LAC cannot read is 'could not be read'", "읽지 못함" in row_, row_)
    pg.close()
    pg = open_page("#/svc/dns/check", _patched(dns(), "/api/infra/dns$", odd_zones))
    card_ = pg.locator(".main", has_text="locked.test").inner_text()
    check("audit dns: a zone file that cannot be read is 'not read', not a failed check", "읽지 못" in card_ and "permission denied" in card_, card_[-400:])
    pg.close()

    pg = open_page("#/logs", [(re.compile(r"/api/logs/logins"), {"last": {"rows": [], "since": None}, "last_status": {"status": "failed", "message": "last: cannot open /var/log/wtmp"},
                                                                          "failed": {"rows": [], "since": None}, "failed_status": {"status": "success", "message": ""},
                                                                          "by_host": [], "by_user": [], "_source": SRC})])
    pg.locator(".main .tabs button", has_text="로그인 기록").click()
    settle(pg)
    check("audit logs: a failed 'last' is said on the Logs page", "cannot open /var/log/wtmp" in text(pg), text(pg)[-400:])
    pg.close()

    pg = open_page("#/svc/ssh/overview", ssh())
    href = pg.locator(".main a", has_text="작업 기록").get_attribute("href")
    check("audit history: the console's history link names the server it shows", "target=local" in href, href)
    pg.close()


# (label, path, routes) of every console page the layout sweep visits
def extra_pages():
    return [("nfs-exports", "#/svc/nfs/exports", nfs()), ("nfs-conns", "#/svc/nfs/conns", nfs()),
            ("samba-shares", "#/svc/samba/shares", samba()), ("samba-sessions", "#/svc/samba/sessions", samba()),
            ("nginx-sites", "#/svc/nginx/sites", web("nginx")), ("apache-probe", "#/svc/apache/probe", web("apache")),
            ("tomcat-apps", "#/svc/tomcat/apps", tomcat()), ("mariadb-accounts", "#/svc/mariadb/accounts", mariadb()),
            ("mariadb-connections", "#/svc/mariadb/connections", mariadb()), ("ssh-settings", "#/svc/ssh/settings", ssh()),
            ("ssh-logins", "#/svc/ssh/logins", ssh()), ("network-advanced", "#/network?tab=advanced", sysctl()), ("time-sources", "#/svc/time/sources", timesync()), ("time-clock", "#/svc/time/clock", timesync())]


def nfs_checks(open_page, settle, check, out, text):
    pg = open_page("#/svc/nfs/exports", nfs())
    check("fixture nfs: config and exported are compared", "설정만 있음" in text(pg) and "옵션이 다름" in text(pg), text(pg)[:400])
    pg.screenshot(path=out / "fixture-nfs-exports.png", full_page=True)
    pg.close()
    pg = open_page("#/svc/nfs/exports", nfs(known=False))
    check("fixture nfs: without exportfs nothing is called not exported", "비교할 수 없음" in text(pg) and "설정만 있음" not in text(pg) and "권한이 필요" in text(pg), text(pg)[:400])
    pg.close()
    pg = open_page("#/svc/nfs/conns", nfs(state="not_installed"))
    check("fixture nfs: client mounts stay without a server", "/mnt/lac-test-nfs" in text(pg) and "클라이언트로서의 정보" in text(pg), text(pg)[:400])
    pg.close()


def review2_checks(open_page, settle, check, out, text):
    """Independent review after the audit fixes."""
    def unread_zone(b):
        b["zones"] = b["zones"] + [_zone("locked.test", records=None, check=None, unread="loading from master file /etc/bind/db.locked failed: permission denied")]
    pg = open_page("#/svc/dns/overview", _patched(dns(), "/api/infra/dns$", unread_zone))
    b = pg.locator(".main .badge").all_inner_texts()
    check("review2 dns: an unread zone file is not a green 'check OK' in the overview",
          "정상" not in [x.strip() for x in b] and any("읽지 못" in x for x in b), b)
    pg.close()


def explorer_checks(open_page, settle, check, out, text):
    """Ownership card: a file whose owner has no account (a bare UID) and an account list that could not be read."""
    me = {"path": "/srv/lac-test", "name": "lac-test", "type": "dir", "size": 4096, "mtime": 1797000000, "uid": 0, "gid": 0, "owner": "root",
          "group": "root", "mode_octal": "0755", "mode_symbolic": "drwxr-xr-x", "inode": 1, "nlink": 2, "readable": True, "writable": False,
          "owner_is_app": False, "change_direct": False, "change_via_helper": True, "delete_direct": False, "reasons": ["not_owner"], "in_group": False}
    f = {**me, "path": "/srv/lac-test/orphan.conf", "name": "orphan.conf", "type": "file", "size": 3, "uid": 1234, "gid": 1234, "owner": "1234",
         "group": "1234", "mode_octal": "0644", "mode_symbolic": "-rw-r--r--", "special": {"setuid": False, "setgid": False, "sticky": False}}
    listing = {"path": "/srv/lac-test", "parent": "/srv", "self": me, "entries": [f], "_source": [], "server": {"name": "fixture", "remote": False}}
    for groups in ((500, {"detail": "boom"}), {"users": [{"name": "root"}, {"name": "lac-test-u"}], "groups": [{"name": "root"}]}):
        pg = open_page("#/permissions?path=/srv/lac-test", [("**/api/files?*", listing), ("**/api/groups*", groups)])
        pg.locator(".main tbody tr", has_text="orphan.conf").first.click()
        settle(pg)
        tab = pg.locator(".main button, .main [role=tab]", has_text="권한")
        if tab.count():
            tab.first.click()
            settle(pg)
        sel = pg.locator(".main select").first
        val = sel.evaluate("e => [e.value, e.options.length, e.options[e.selectedIndex].text]") if sel.count() else None
        unread = isinstance(groups, tuple)
        check(f"audit explorer: an owner without an account stays selected ({'groups unread' if unread else 'groups read'})",
              val and val[0] == "1234" and (("계정 없음" in val[2]) != unread), val)     # 'no account' only once the list was read
        pg.close()


def dashboard_checks(open_page, settle, check, out, text):
    """The server dashboard says 'Live' only while new samples arrive."""
    pg = open_page("#/dashboard")
    badges = lambda: pg.locator(".main .badge").all_inner_texts()
    check("audit dashboard: live while samples arrive", "실시간" in badges(), badges())
    pg.route("**/api/metrics*", lambda r: r.fulfill(status=502, json={"detail": "remote:unreachable"}))
    pg.wait_for_timeout(4500)
    b = badges()
    check("audit dashboard: a failed sample turns 'Live' into 'not updated since'", "실시간" not in b and any("갱신 안 됨" in x for x in b), b)
    pg.close()


def topology_checks(open_page, settle, check, out, text):
    """Live view of a remote server and the role view's link states (the requirement: no false green)."""
    node = {"name": "lac-test-node", "address": "192.0.2.10", "remote": True, "role": "WEB", "status": "ok", "port": 2222, "last_ok_at": None}
    disc = {"node": node, "services": [], "other_listeners": [], "owners_known": True, "manager": None, "remote": True,
            "checked_at": 1797000000, "ms": 40, "cached": True, "age": 12.0, "_source": []}
    pg = open_page("#/topology?view=live", [("**/api/discovery*", disc)])
    pg.wait_for_selector(".lv-node")
    tx = text(pg)
    check("topology live: the management link names the server's real SSH port", "SSH :2222" in tx and "SSH :22 " not in tx, tx[:500])
    check("topology live: a cached read is not called 'just now'", "방금" not in tx, tx[:500])
    pg.screenshot(path=out / "fixture-topology-live-remote.png", full_page=True)
    pg.close()
    def svc(sid, title, state, unit, active, enabled):
        return {"id": sid, "title": title, "state": state, "packages": {unit: "1.0"}, "removed_packages": [], "aliases": [unit],
                "units": [{"unit": unit, "LoadState": "loaded", "ActiveState": active, "SubState": "running" if active == "active" else "dead",
                           "UnitFileState": enabled, "MainPID": "0"}], "pids": [], "ports": [], "configs_present": [f"/etc/{unit}/{unit}.conf"],
                "conflicts": [], "shares_port_with": {}}
    local = {**disc, "node": {**node, "remote": False, "port": None}, "cached": False, "services": [
        svc("nginx", "Nginx", "running_noport", "nginx", "active", "enabled"), svc("apache", "Apache", "stopped", "apache2", "inactive", "disabled")]}
    pg = open_page("#/topology?view=live", [("**/api/discovery*", local)])
    pg.wait_for_selector(".lv-node")
    pg.locator("details.lv-rest summary").click()
    hrefs = lambda sid: pg.locator(f".lv-svc[data-svc={sid}] a").evaluate_all("els => els.map(e => e.getAttribute('href'))")
    check("topology live: a card links to the service console", "#/svc/nginx" in hrefs("nginx"), hrefs("nginx"))
    check("topology live: a stopped service keeps its console link and config", "#/svc/apache" in hrefs("apache")
          and pg.locator(".lv-svc[data-svc=apache] button", has_text="설정 열기").count() == 1, hrefs("apache"))
    tx = text(pg)
    check("topology live: boot-time state (enabled/disabled) is shown", "enabled" in tx and "disabled" in tx, tx[:600])
    pg.close()
    srv = lambda i, role, host: {"id": i, "name": f"lac-test-{role.lower()}", "host": host, "role": role, "last_ok_at": None}
    nodes = [srv(1, "WEB", "192.0.2.11")]
    conf = {"tiers": ["WEB"], "nodes": nodes, "edges": [{"from": "client", "to": 1, "tier": "WEB"}], "ports": {"WEB": 80, "WAS": 8080, "DB": 3306}}
    tested = {**conf, "edges": [{"from": "client", "to": 1, "tier": "WEB", "port": 80, "state": "ok", "command": "bash -c probe", "ms": 3,
                                 "app": {"state": "skip", "detail": "curl not installed on the source", "command": ""}}]}
    pg = open_page("#/topology?view=roles", [("**/api/topology", conf), ("**/api/topology/check", tested)])
    pg.locator("[data-testid=topo-test]").click()
    settle(pg)
    b = [x.strip() for x in pg.locator(".main .badge").all_inner_texts()]
    links = pg.locator(".main .topo-link").evaluate_all("els => els.map(e => e.className)")
    check("topology roles: an open port whose application was not checked is not drawn as 'reachable' (green)",
          "연결됨" not in b and any("미검사" in x for x in b) and not any(" ok" in c or c.endswith(" ok") for c in links), [b, links])
    pg.screenshot(path=out / "fixture-topology-roles-skip.png", full_page=True)
    pg.close()


def editor_leave_checks(open_page, settle, check, out, text):
    """'Show in Files & permissions' in the editor window must not drop unsaved edits silently."""
    import tempfile
    d = Path(tempfile.mkdtemp(prefix="lac-test-ed-"))
    f = d / "lac-test.conf"
    f.write_text("key = 1\n")
    try:
        svc = {"id": "lac-test", "title": "lac-test service", "state": "running_noport", "packages": {"lac-test": "1.0"}, "removed_packages": [],
               "units": [{"unit": "lac-test", "LoadState": "loaded", "ActiveState": "active", "SubState": "running"}], "aliases": ["lac-test"],
               "pids": [1], "ports": [], "configs_present": [str(f)], "conflicts": [], "shares_port_with": {}}
        node = {"name": "fixture", "address": "127.0.0.1", "remote": False, "role": None, "status": "local", "port": None, "last_ok_at": None}
        disc = {"node": node, "services": [svc], "other_listeners": [], "owners_known": True, "manager": None, "remote": False,
                "checked_at": 1797000000, "ms": 4, "cached": False, "age": 0, "_source": []}
        pg = open_page("#/topology?view=live", [("**/api/discovery*", disc)])
        pg.wait_for_selector(".lv-node")
        pg.locator(".lv-svc button", has_text="설정 열기").first.click()
        pg.wait_for_selector("[data-testid=ed-toggle]:not([disabled])")
        pg.click("[data-testid=ed-toggle]")
        pg.click(".cm-content")
        pg.keyboard.type("# lac-test edit ")
        pg.locator(".modal a", has_text="파일과 권한에서 보기").click()
        pg.wait_for_timeout(500)
        asked = pg.locator(".modal", has_text="저장하지 않은").count() + pg.locator(".modal", has_text="버리").count()
        check("editor window: 'Show in Files' with unsaved edits asks first and stays", asked > 0 and "#/topology" in pg.url, [asked, pg.url])
        pg.close()
    finally:
        f.unlink(missing_ok=True)
        d.rmdir()


def unread_checks(open_page, settle, check, out, text):
    """A package/unit table that could not be read is 'not checked': no 'not installed', no install button (B1). Reload (B5)."""
    pat, body = _summary("nginx", "Nginx", "nginx", "nginx", "80/tcp", "/etc/nginx/nginx.conf", "nginx -t", "not_installed")
    svc = body["services"][0]
    svc["units"][0]["LoadState"] = ""
    svc["unread"] = ["systemctl: System has not been booted with systemd as init system (PID 1)."]
    svc["ports"][0]["state"] = "closed"
    pg = open_page("#/svc/nginx/sites", [(pat, body), *web("nginx")[1:]])
    tx = text(pg)
    check("unread: the console says the state was not read, not 'not installed'",
          "확인 안 됨" in tx and "설치되어 있지 않" not in tx and "systemd" in tx, tx[:500])
    check("unread: no install button when the package table is unknown", pg.locator(".svc-summary button", has_text="설치").count() == 0)
    pg.close()
    pg = open_page("#/svc/nginx/sites", web("nginx"))
    check("reload: a running web server offers 'reload' next to restart", pg.locator(".svc-summary button", has_text="다시 읽기").count() == 1,
          pg.locator(".svc-summary button").all_inner_texts())
    pg.close()


def editor_apply_checks(open_page, settle, check, out, text):
    """After a save, 'apply' (reload/restart) is offered only once the configuration check passed (B3).
    Real save of a temporary file; the service link and the check result are injected."""
    import json as _json
    import tempfile
    d = Path(tempfile.mkdtemp(prefix="lac-test-ed-"))
    f = d / "lac-test.conf"
    f.write_text("key = 1\n")
    svc_info = {"check_action": "nginx", "check": "nginx -t", "units": ["nginx"], "can_reload": {"nginx": True}}

    def inject(route):
        r = route.fetch()
        body = r.json()
        if isinstance(body, dict) and body.get("path") == str(f):
            body["service"] = svc_info
        route.fulfill(response=r, body=_json.dumps(body), headers={**r.headers, "content-type": "application/json"})
    try:
        pg = open_page("#/topology?view=live", [("**/api/discovery*", {"node": {"name": "fixture", "address": "127.0.0.1", "remote": False, "port": None, "last_ok_at": None},
            "services": [{"id": "lac-test", "title": "lac-test", "state": "running_noport", "packages": {"x": "1"}, "removed_packages": [], "aliases": [],
                          "units": [], "pids": [], "ports": [], "configs_present": [str(f)], "conflicts": [], "shares_port_with": {}}],
            "other_listeners": [], "owners_known": True, "manager": None, "checked_at": 1797000000, "ms": 1, "cached": False, "age": 0, "_source": []})])
        pg.route("**/api/editor/open*", inject)
        pg.route("**/api/actions/infra.check/run", lambda r: r.fulfill(json={"status": "failed", "action": "infra.check", "title": "nginx -t",
                                                                             "message": "nginx: [emerg] unexpected end of file", "steps": [], "checks": []}))
        pg.wait_for_selector(".lv-node")
        pg.locator(".lv-svc button", has_text="설정 열기").first.click()
        pg.wait_for_selector("[data-testid=ed-toggle]:not([disabled])")
        pg.click("[data-testid=ed-toggle]")
        pg.click(".cm-content")
        pg.keyboard.type("# lac-test ")
        pg.click("[data-testid=ed-save]")
        run = pg.locator(".modal .btn.primary", has_text="저장")
        run.last.wait_for()
        pg.wait_for_function("() => [...document.querySelectorAll('.modal .btn.primary')].some(b => !b.disabled)")
        run.last.click()
        pg.wait_for_timeout(1500)
        pg.locator(".modal button", has_text="닫기").last.click()
        nxt = pg.locator(".ed-next")
        nxt.wait_for()
        apply_ = nxt.locator("button", has_text="reload")
        check("editor apply: reload waits for the configuration check", apply_.count() == 1 and apply_.is_disabled(), nxt.inner_text())
        nxt.locator("button", has_text="nginx -t").click()
        go = pg.locator(".modal .btn.primary").last
        pg.wait_for_function("() => [...document.querySelectorAll('.modal .btn.primary')].some(b => !b.disabled)")
        go.click()
        pg.wait_for_timeout(1000)
        pg.locator(".modal button", has_text="닫기").last.click()
        pg.wait_for_timeout(500)
        check("editor apply: after a failed check reload stays disabled and says why", apply_.is_disabled() and "검사" in nxt.inner_text()
              and "실패" in nxt.inner_text(), nxt.inner_text())
        pg.close()
    finally:
        for x in d.iterdir():
            x.unlink()
        d.rmdir()


def entry_checks(open_page, settle, check, out, text):
    """§16: NFS export → its exports file, Samba share → smb.conf, DHCP subnet → dhcpd.conf, in the shared editor (B4)."""
    def opened(pg, path):
        pg.wait_for_timeout(600)
        t_ = pg.locator(".modal .modal-title, .modal h2, .modal header").all_inner_texts()
        ok = any(path in x for x in t_)
        if pg.locator(".modal").count():
            pg.keyboard.press("Escape")
        return ok, t_
    pg = open_page("#/svc/nfs/exports", nfs())
    row = pg.locator(".main tbody tr").first
    f = row.locator(".tiny.mono").first.inner_text().strip()
    row.locator("button", has_text="열기").first.click()
    ok, t_ = opened(pg, f)
    check("entry nfs: an export row opens its exports file in the editor", bool(f) and ok, [f, t_])
    pg.close()
    pg = open_page("#/svc/samba/shares", samba())
    pg.locator(".main tbody tr").first.click()
    settle(pg)
    pg.locator(".drawer button", has_text="smb.conf").first.click()
    ok, t_ = opened(pg, "/etc/samba/smb.conf")
    check("entry samba: a share opens smb.conf in the editor", ok, t_)
    pg.close()
    pg = open_page("#/svc/dhcp/pools", dhcp())
    pg.locator(".main .card", has_text="dhcpd.conf").first.locator("button", has_text="열기").first.click()
    ok, t_ = opened(pg, "/etc/dhcp/dhcpd.conf")
    check("entry dhcp: a subnet opens dhcpd.conf in the editor", ok, t_)
    pg.close()


def dns_flag_checks(open_page, settle, check, out, text):
    """§7.3: an answer says whether it is authoritative (aa) and which server answered; authority lines are not answers (B6)."""
    q = {"status": "NOERROR", "answer": ["www.lab.test.\t60\tIN\tA\t192.0.2.10"], "authority": ["lab.test.\t60\tIN\tNS\tns.lab.test."],
         "flags": ["qr", "rd", "ra"], "server": "127.0.0.53#53", "authoritative": False, "recursion_available": True, "raw": "", "returncode": 0, "_source": SRC}
    pg = open_page("#/svc/dns/query", [*dns(), (re.compile(r"/api/infra/dns/query"), q)])
    pg.locator(".main input").nth(1).fill("www.lab.test")
    pg.locator(".main button", has_text="질의").last.click()
    settle(pg)
    tx = text(pg)
    check("dns query: a recursive answer is labelled 'not authoritative' with the answering server",
          "권한 없는 응답" in tx and "127.0.0.53#53" in tx and "Authority" in tx and "SRV" in pg.locator(".main select").inner_text(), tx[-600:])
    pg.close()


def time_sync_checks(open_page, settle, check, out, text):
    """§14 'run sync now': the button previews the real command for the running client (preview only, never run) (B7)."""
    pg = open_page("#/svc/time/overview", timesync(daemon="systemd-timesyncd"))
    btn = pg.locator(".main button", has_text="지금 동기화")
    check("time: 'synchronise now' is offered for a running client", btn.count() == 1)
    if btn.count():
        btn.click()
        pg.wait_for_timeout(1500)
        pv = pg.locator(".modal .cli-panel").inner_text()
        check("time: the preview shows the command for this machine's client (timesyncd: restart)", "systemctl restart systemd-timesyncd" in pv, pv[:300])
        pg.keyboard.press("Escape")
    pg.close()


def mariadb_rights_checks(open_page, settle, check, out, text):
    """§12: an account with global ALL is shown as such (it has no per-database grant rows); resources and sizes (B8)."""
    pg = open_page("#/svc/mariadb/accounts", mariadb())
    row = pg.locator(".main tbody tr", has_text="lac_test_admin").first
    check("mariadb: global ALL is visible on an account without database grants", "*.* all" in row.inner_text(), row.inner_text())
    pg.close()
    pg = open_page("#/svc/mariadb/overview", mariadb())
    tx = text(pg)
    check("mariadb: resources since start and data size", "동시 최대 연결 수" in tx and "8.0 MiB" in tx and "2.5 MiB" in tx, tx[:700])
    pg.close()
    pg = open_page("#/svc/mariadb/overview", mariadb(known=False))
    check("mariadb: unread resources say unknown", "확인할 수 없음" in text(pg) or "알 수 없음" in text(pg), text(pg)[:500])
    pg.close()


def tomcat_ops_checks(open_page, settle, check, out, text):
    """§11: .war path, redeploy, Tomcat's own log files (B9)."""
    pg = open_page("#/svc/tomcat/apps", [*tomcat(), (re.compile(r"/api/logs/file"), {"path": "/var/log/tomcat9/catalina.2026-12-12.log",
                    "content": "SEVERE [main] org.apache.catalina.startup.HostConfig.deployWAR Error deploying web application archive", "error": "", "returncode": 0, "_source": SRC})])
    row_ = pg.locator(".main tbody tr", has_text="lac-test-app").first
    check("tomcat: the .war path is shown and the row offers redeploy", "/var/lib/tomcat9/webapps/lac-test-app.war" in row_.inner_text()
          and row_.locator("button", has_text="재배포").count() == 1, row_.inner_text())
    pg.close()
    pg = open_page("#/svc/tomcat/logs", [*tomcat(), (re.compile(r"/api/logs/file"), {"path": "/var/log/tomcat9/catalina.2026-12-12.log",
                    "content": "SEVERE [main] deployWAR Error deploying", "error": "", "returncode": 0, "_source": SRC})])
    b = pg.locator(".main button", has_text="catalina.2026-12-12.log")
    ok = b.count() == 1
    if ok:
        b.click()
        settle(pg)
    check("tomcat: catalina log file can be opened", ok and "SEVERE" in text(pg), text(pg)[-400:])
    pg.close()


def dhcp_overview_checks(open_page, settle, check, out, text):
    """§6.1: the overview shows each pool with free addresses, router/DNS and lease times, and the latest DHCP events (B10)."""
    pg = open_page("#/svc/dhcp/overview", dhcp())
    pg.wait_for_timeout(800)
    tx = text(pg)
    check("dhcp overview: pools with router, DNS and lease time", "routers" in tx.lower() or "라우터" in tx, tx[:900])
    check("dhcp overview: latest events are shown with a link to the log", "DHCPACK" in tx and pg.locator(".main a, .main button", has_text="로그").count() >= 1, tx[-600:])
    pg.screenshot(path=out / "fixture-dhcp-overview.png", full_page=True)
    pg.close()


def samba_access_checks(open_page, settle, check, out, text):
    """§9: the share's smb.conf rights next to the folder's rights per account, and a real client-side listing (B11)."""
    pg = open_page("#/svc/samba/shares", samba())
    pg.locator(".main tr", has_text="lac-test-share").first.click()
    settle(pg)
    d = pg.locator(".drawer").inner_text()
    check("samba: a share shows smb.conf vs folder rights per account with the result", "alice" in d and "쓰기 실패" in d and "group smbgroup" in d, d[:600])
    pg.keyboard.press("Escape")
    pg.locator(".main button", has_text="서버에 묻기").click()
    settle(pg)
    check("samba: the server's announced shares come from a real client request", "디스크 공유 1개" in text(pg) and "IPC$" in text(pg), text(pg)[-500:])
    pg.close()


def flow_checks(open_page, settle, check, out, text):
    """§17: each console's overview draws its service chain from the data it loaded; a link into configured data is
    dashed, a link into observed data (runtime / probe) is solid; unread data is 'unknown', never 0 (B12)."""
    cases = [("dhcp", dhcp(), 4), ("dns", dns(), 4), ("nfs", nfs(), 4), ("samba", samba(), 4), ("nginx", web("nginx"), 4),
             ("tomcat", tomcat(), 3), ("mariadb", mariadb(), 3)]
    for sid, routes, n in cases:
        pg = open_page(f"#/svc/{sid}/overview", routes)
        f = pg.locator(".card", has_text="이 서비스의 구조").locator(".svc-flow")       # web consoles also draw proxy relations
        stages = f.locator(".flow-stage").count() if f.count() else 0
        links = f.locator(".flow-row .flow-link").evaluate_all("els => els.map(e => e.className)") if f.count() else []
        check(f"flow {sid}: the overview draws the service chain ({n} stages)", stages == n, [stages, links])
        check(f"flow {sid}: every line states its evidence (observed, configured, unverified or absent)",
              bool(links) and all(len({"obs", "cfg", "unv", "down"} & set(c.split())) == 1 for c in links), links)
        # an arrow into a step that was not requested or not read is never drawn as observed (solid)
        into = f.evaluate("el => [...el.querySelectorAll('.flow-row .flow-link')].map(l => [l.className, l.nextElementSibling.className])") if f.count() else []
        bad = [x for x in into if "unknown" in x[1] and "unv" not in x[0]]
        check(f"flow {sid}: a step that was not requested or read is reached by a dotted 'not verified' line", not bad, into)
        if sid in ("dhcp", "samba") and f.count():
            f.scroll_into_view_if_needed()
            f.screenshot(path=out / f"fixture-flow-{sid}.png")
            pg.evaluate("document.documentElement.dataset.theme = 'dark'")
            f.screenshot(path=out / f"fixture-flow-{sid}-dark.png")
        pg.close()
    pg = open_page("#/svc/samba/overview", samba(known=False))
    st = pg.locator(".svc-flow .flow-stage.unknown").count()
    check("flow samba: unread sessions are an 'unknown' stage, not 0", st >= 1, st)
    into = pg.locator(".svc-flow").evaluate("el => [...el.querySelectorAll('.flow-row .flow-link')].map(l => [l.className, l.nextElementSibling.className])")
    check("flow samba: the line into unread sessions says 'not verified'", not [x for x in into if "unknown" in x[1] and "unv" not in x[0]], into)
    pg.close()


def state_word_checks(open_page, settle, check, out, text):
    """B13: the console names a service's state with the topology's words (discovery.classify, field `discovered`)."""
    routes = web("nginx")
    pat, body = routes[0]
    body = json.loads(json.dumps(body))
    body["services"][0]["discovered"] = "running_noport"
    pg = open_page("#/svc/nginx/overview", [(pat, body)] + routes[1:])
    s = pg.locator(".svc-summary").inner_text()
    check("console state uses the topology vocabulary", "LISTEN 없음" in s, s[:300])
    pg.close()


def topology_inside_checks(open_page, settle, check, out, text):
    """v1.1 PART 4: one server with several services is drawn as a topology of its own — the connections observed
    between them (ss, both ends local) — and an empty server explains how to make a service appear (B16)."""
    node = {"name": "dev-linux-01", "address": "127.0.0.1", "remote": False, "role": None, "status": "ok", "port": None, "last_ok_at": None}
    base = {"node": node, "services": [], "other_listeners": [], "owners_known": True, "manager": None, "remote": False,
            "checked_at": 1797000000, "ms": 40, "cached": False, "age": 0, "_source": [], "local_links": []}
    pg = open_page("#/topology?view=live", [("**/api/discovery*", base)])
    pg.wait_for_selector(".lv-node")
    tx = text(pg)
    check("topology live: an empty server explains how a service appears", "apt install" in tx and "ss -lntp" in tx, tx[:700])
    pg.close()
    def svc(sid, title, port):
        return {"id": sid, "title": title, "state": "running", "packages": {sid: "1.0"}, "removed_packages": [], "aliases": [sid],
                "units": [{"unit": sid, "LoadState": "loaded", "ActiveState": "active", "SubState": "running", "UnitFileState": "enabled", "MainPID": "9"}],
                "pids": [9], "ports": [{"port": f"{port}/tcp", "state": "listening", "addrs": ["127.0.0.1"], "others": []}],
                "configs_present": [], "conflicts": [], "shares_port_with": {}}
    two = {**base, "services": [svc("tomcat", "Tomcat", 8080), svc("mariadb", "MariaDB", 3306)],
           "local_links": [{"to": "mariadb", "port": "3306/tcp", "count": 3, "clients": ["127.0.0.1"]}]}
    pg = open_page("#/topology?view=live", [("**/api/discovery*", two)])
    pg.wait_for_selector(".lv-node")
    box = pg.locator(".lv-links:not(.lv-rel)")
    tx = box.inner_text() if box.count() else ""
    check("topology live: connections between services inside the server are drawn (observed)", "MariaDB" in tx and "3306/tcp" in tx and "3" in tx, tx)
    pg.screenshot(path=out / "fixture-topology-inside.png", full_page=True)
    pg.close()
    pg = open_page("#/topology?view=live", [("**/api/discovery*", {**two, "local_links": None})])
    pg.wait_for_selector(".lv-node")
    tx = pg.locator(".lv-links:not(.lv-rel)").inner_text() if pg.locator(".lv-links:not(.lv-rel)").count() else ""
    check("topology live: unread connections are unknown, not 'none'", "알 수 없음" in tx, tx)
    pg.close()


def picker_checks(open_page, settle, check, out, text):
    """v1.1 D§3.2: the file chooser (every path field: backup, compression, integrity…) shows the real rwx / octal mode,
    not only names and owners (B15)."""
    me = {"path": "/srv/lac-test", "name": "lac-test", "type": "dir", "size": 4096, "mtime": 1797000000, "uid": 0, "gid": 0, "owner": "root",
          "group": "root", "mode_octal": "0755", "mode_symbolic": "drwxr-xr-x", "inode": 1, "nlink": 2, "readable": True, "writable": False}
    f = {**me, "path": "/srv/lac-test/site.conf", "name": "site.conf", "type": "file", "size": 3, "mode_octal": "0640", "mode_symbolic": "-rw-r-----"}
    listing = {"path": "/srv/lac-test", "parent": "/srv", "self": me, "entries": [f], "_source": [], "server": {"name": "fixture", "remote": False}}
    pg = open_page("#/dashboard", [("**/api/files?*", listing)])
    pg.evaluate("import('/static/js/files.js').then(m => { m.pickPath({ mode: 'file', start: '/srv/lac-test/' }); })")   # what every path field calls
    pg.wait_for_selector(".modal .ex-table tbody tr")
    m = pg.locator(".modal .ex-table").inner_text()
    check("picker: the file chooser shows the permission column (rwx and octal)", "-rw-r-----" in m and "0640" in m, m[:300])
    pg.set_viewport_size({"width": 390, "height": 800})
    pg.wait_for_timeout(300)
    over = pg.evaluate("() => document.documentElement.scrollWidth > window.innerWidth + 1")
    check("picker: no page-wide horizontal scroll at 390px with the permission column", not over, over)
    pg.close()


CHECKS = [nfs_checks, samba_checks, web_checks, app_checks, access_checks, kernel_checks, review_checks, audit_checks, explorer_checks, dashboard_checks, review2_checks, topology_checks, editor_leave_checks, unread_checks, editor_apply_checks, entry_checks, dns_flag_checks, time_sync_checks, mariadb_rights_checks, tomcat_ops_checks, dhcp_overview_checks, samba_access_checks, flow_checks, state_word_checks, topology_inside_checks, picker_checks]
