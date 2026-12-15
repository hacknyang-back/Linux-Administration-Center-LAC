#!/usr/bin/env python3
"""Compare what LAC says about a server with that server's own commands. Read-only.

usage: .venv/bin/python scripts/compare_consoles.py [--markdown]                       this machine (no root of its own)
       LAC_DATA_DIR=~/.local/share/lac-dev .venv/bin/python scripts/compare_consoles.py SERVER_NAME [--markdown]
                                      a registered node over SSH: LAC's answers for that target against the node's own
                                      commands (root-only ones with `sudo -n`; the node must allow it)

The console side is the real API of a throwaway LAC instance (temporary data directory, in process). Root reads go through
the installed helper exactly as in the GUI: if it refuses, the row is 'unverified' - never 'same'. Values are compared, not
text. Connection lists change between the two reads and are then reported as 'timing', not as a fault.
"""
import ipaddress
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SAME, DIFFERS, TIMING, UNVERIFIED = "같음", "다름", "시점 차이", "미검증"


def judge(console, direct, volatile: bool = False) -> str:
    """None means 'not read' on that side."""
    if console is None or direct is None:
        return UNVERIFIED
    if console == direct:
        return SAME
    return TIMING if volatile else DIFFERS


def apache_names(text: str) -> set[str]:
    """Names in `apache2ctl -S`: a port with one virtual host is on one line, a name-based port lists them below."""
    return set(re.findall(r"(?:namevhost|default server)\s+(\S+)", text)) | set(re.findall(r"^\S+:\d+\s+(\S+)\s+\(", text, re.M))


def console_names(sites: list[dict]) -> set[str]:
    """Site names in a console answer: nginx lists server_name, Apache has one name per virtual host."""
    return {n for s in sites for n in (s.get("server_name", [s.get("name")])) if n and n != "_"}


def nginx_listens(dump: str) -> set[str]:
    """Every uncommented listen line of `nginx -T` (a server block may start on the same line)."""
    return {" ".join(m.split()) for m in re.findall(r"(?m)^(?:[^#\n]*[{;])?[ \t]*listen[ \t]+([^;#\n]+);", dump)}


def console_listens(servers: list[dict]) -> set[str]:
    return {" ".join(v.split()) for s in servers for v in s.get("listen", [])}


def listening_ports(ss_text: str) -> set[str]:
    return {m.group(1) for m in (re.match(r"^\S+\s+\d+\s+\d+\s+\S+:(\d+)\s", ln) for ln in ss_text.splitlines()) if m}


def smb_shares(testparm: str) -> set[str]:
    return {n for n in re.findall(r"^\[([^\]]+)\]", testparm, re.M) if n != "global"}


def export_paths(exportfs_s: str) -> set[str]:
    return {ln.split()[0] for ln in exportfs_s.splitlines() if ln.startswith("/")}


def zone_names(checkconf_l: str) -> set[str]:
    return {ln.split()[0].rstrip(".") or "." for ln in checkconf_l.splitlines() if ln.split()[1:]}


def dhcp_subnets(conf: str) -> set[str]:
    return {str(ipaddress.ip_network(f"{a}/{m}")) for a, m in re.findall(r"^\s*subnet\s+([\d.]+)\s+netmask\s+([\d.]+)", conf, re.M)}


def link_names(ip_o_link: str) -> set[str]:
    return {m.group(1) for m in re.finditer(r"^\d+:\s+([^:@\s]+)", ip_o_link, re.M)}


def ipv4_addrs(ip_o_addr: str) -> set[str]:
    return set(re.findall(r"\sinet\s+(\S+)", ip_o_addr))


def proto_ports(ss_tuln: str) -> set[str]:
    return {f"{f[0]}/{f[4].rsplit(':', 1)[1]}" for f in (ln.split() for ln in ss_tuln.splitlines()) if len(f) > 4 and ":" in f[4]}


def device_names(devs: list[dict]) -> set[str]:
    return {n for d in devs for n in {d["name"]} | device_names(d.get("children") or [])}


REMOTE = None          # SSHExecutor of the node being compared; None = this machine


def sh(argv: list[str], root: bool = False) -> str | None:
    """stdout of a command on the compared server, or None when it did not succeed (never an empty answer for a failure)."""
    if REMOTE is not None:
        r = REMOTE.run((["sudo", "-n", "--"] if root else []) + argv, timeout=60)
        return r.stdout if r.returncode == 0 else None
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=30, env={**os.environ, "LC_ALL": "C.UTF-8", "LANG": "C.UTF-8"})   # as the app's executor
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def short(x) -> str:
    if x is None:
        return "읽지 못함"
    s = ", ".join(sorted(map(str, x))) if isinstance(x, (set, list)) else str(x)
    return (s[:70] + "…") if len(s) > 70 else s or "(없음)"


def compare(get) -> list[tuple[str, str, object, object]]:
    rows = []

    def row(item, console, direct, volatile=False):
        rows.append((item, judge(console, direct, volatile), console, direct))

    # packages and units of every service
    for s in get("/api/infra")["services"]:
        for pkg, ver in s["packages"].items():
            direct = sh(["dpkg-query", "-W", "-f=${db:Status-Abbrev}|${Version}", pkg])
            row(f"{s['id']}: 패키지 {pkg}", ver or "", direct.split("|")[1] if direct and direct.startswith("ii") else "")
        for u in s["units"]:
            out = sh(["systemctl", "show", "-p", "LoadState", "-p", "ActiveState", f"{u['unit']}.service"])
            kv = dict(ln.split("=", 1) for ln in out.splitlines() if "=" in ln) if out is not None else None
            if u["LoadState"] == "loaded" or (kv or {}).get("LoadState") == "loaded":
                row(f"{s['id']}: 유닛 {u['unit']}", u.get("ActiveState"), kv and kv.get("ActiveState"))

    # SSH: sessions, listening port, and the Port written in the main file
    d = get("/api/infra/ssh/sessions")
    who = sh(["who"])
    row("ssh: 로그인 세션 (who)", None if d["logins"] is None else {(x["user"], x["tty"]) for x in d["logins"]},
        None if who is None else {tuple(ln.split()[:2]) for ln in who.splitlines() if re.search(r"\d{4}-\d\d-\d\d", ln)}, volatile=True)
    listen = sh(["ss", "-Htln"])
    ports = set(d["ports"] or []) or None          # None = not readable without root
    row("ssh: 유효 포트가 실제로 열려 있음 (sshd -T ↔ ss)", None if ports is None or listen is None else True,
        None if ports is None or listen is None else all(re.search(rf"[:\]]{p}\s", listen) for p in ports))
    cfg = get("/api/infra/ssh")
    main = sh(["grep", "-iE", r"^\s*passwordauthentication\s", "/etc/ssh/sshd_config"]) or ""
    if main:                                        # only a value that is really written there can be compared
        row("ssh: 파일의 PasswordAuthentication (본 파일)", (cfg["file_values"] or {}).get("passwordauthentication"), main.split()[1])

    # time
    d = get("/api/infra/time")
    out = sh(["timedatectl", "show"])
    kv = dict(ln.split("=", 1) for ln in out.splitlines() if "=" in ln) if out is not None else {}
    row("time: NTP 동기화 여부", d["show"].get("NTPSynchronized"), kv.get("NTPSynchronized"))
    row("time: 시간대", d["show"].get("Timezone"), kv.get("Timezone"))
    if d.get("daemon") == "systemd-timesyncd":
        t = sh(["timedatectl", "timesync-status"])
        m = re.search(r"Server:\s*(.+)", t or "")
        row("time: timesyncd 서버", (d.get("timesync") or {}).get("Server"), m.group(1).strip() if m else None, volatile=True)

    # web servers: the names the server itself reports
    nginx_names = lambda text: {n for m in re.finditer(r"^\s*server_name\s+([^;]+);", text, re.M) for n in m.group(1).split()}
    for kind, argv, names_in in (("nginx", ["nginx", "-T"], nginx_names), ("apache", ["apache2ctl", "-S"], apache_names)):
        d = get(f"/api/infra/{kind}")
        if not d.get("installed"):
            rows.append((f"{kind}: 사이트 이름", UNVERIFIED, "설치 안 됨", "설치 안 됨"))
            continue
        sites = d.get("servers", d.get("vhosts"))
        names = None if sites is None else console_names(sites)
        out = sh(argv, root=True)
        direct = None if out is None else names_in(out) - {"_"}
        row(f"{kind}: 사이트 이름", names, direct)
        if kind == "nginx":
            row("nginx: server 블록의 listen", None if sites is None else console_listens(sites), None if out is None else nginx_listens(out))

    # MariaDB: a direct query needs root, which this script does not have
    d = get("/api/infra/mariadb")
    if d.get("installed"):
        out = sh(["mariadb", "-N", "-B", "-e", "SHOW DATABASES"], root=True)
        row("mariadb: 데이터베이스 목록", None if d.get("databases") is None else set(d["databases"]), None if out is None else set(out.split()))
        users = sh(["mariadb", "-N", "-B", "-e", "SELECT User, Host FROM mysql.user"], root=True)
        row("mariadb: 계정 목록", None if d.get("users") is None else {f"{u['user']}@{u['host']}" for u in d["users"]},
            None if users is None else {"@".join(ln.split("\t")[:2]) for ln in users.splitlines() if ln})
    else:
        rows.append(("mariadb: 데이터베이스 목록", UNVERIFIED, "설치 안 됨", "설치 안 됨"))

    # general administration pages
    host = sh(["hostname"])
    row("시스템: 호스트 이름", get("/api/dashboard")["info"].get("hostname"), host and host.strip())
    units = get("/api/services")["items"]
    failed = sh(["systemctl", "--failed", "--type=service", "--no-legend", "--plain"])
    row("서비스: 실패한 유닛", {u["unit"] for u in units if u["active"] == "failed"},
        None if failed is None else {ln.split()[0] for ln in failed.splitlines() if ln.strip()}, volatile=True)
    listed = sh(["systemctl", "list-unit-files", "--type=service", "--no-legend"])
    row("서비스: 부팅 시 사용 유닛", {u["unit"] for u in units if u.get("enabled") == "enabled"},
        None if listed is None else {ln.split()[0] for ln in listed.splitlines() if ln.split()[1:2] == ["enabled"]})
    pw = sh(["getent", "passwd"])
    row("계정: 일반 사용자", {u["name"] for u in get("/api/users")["users"] if not u["system"]},
        None if pw is None else {f[0] for f in (ln.split(":") for ln in pw.splitlines()) if 1000 <= int(f[2]) <= 60000})
    gr = sh(["getent", "group"])
    row("계정: 그룹", {g["name"] for g in get("/api/groups")["groups"]}, None if gr is None else {ln.split(":")[0] for ln in gr.splitlines()})

    # listening TCP ports: everything the topology shows as open must be open, and nothing open may be missing
    d = get("/api/discovery")
    shown = {p["port"].split("/")[0] for svc in d["services"] for p in svc["ports"] if p["state"] in ("listening", "other", "unknown") and p["port"].endswith("/tcp")}   # unknown = listening, owner unread
    shown |= {o["port"].split("/")[0] for o in d["other_listeners"] if o["port"].endswith("/tcp")}
    ss = sh(["ss", "-Htln"])
    row("토폴로지: 열린 TCP 포트", shown, None if ss is None else listening_ports(ss), volatile=True)

    # sshd effective values (root)
    eff = get("/api/infra/ssh")["effective"]
    T = sh(["sshd", "-T"], root=True)
    tv = {ln.split(None, 1)[0].lower(): ln.split(None, 1)[1].strip() for ln in T.splitlines() if ln.split()[1:]} if T else {}
    for key in ("permitrootlogin", "passwordauthentication", "maxauthtries", "x11forwarding"):
        row(f"ssh: sshd -T {key}", eff.get(key), tv.get(key))

    # per-service configuration objects, only for installed services
    d = get("/api/infra/nfs")
    if d.get("installed"):
        out = sh(["exportfs", "-s"], root=True)
        row("nfs: 실제 공유 경로", {e["path"] for e in d["active"]} if d["active_known"] else None, None if out is None else export_paths(out))
    d = get("/api/infra/samba")
    if d.get("installed"):
        out = sh(["testparm", "-s", "--suppress-prompt"])
        row("samba: 공유 이름", None if d.get("shares") is None else {x["name"] for x in d["shares"]}, None if out is None else smb_shares(out))
    d = get("/api/infra/dns")
    if d.get("installed"):
        out = sh(["named-checkconf", "-l"], root=True)
        row("dns: 영역 이름", {z["zone"].rstrip(".") or "." for z in d["zones"]} if not d.get("error") else None,
            None if out is None else zone_names(out))
    d = get("/api/infra/dhcp")
    if d.get("installed"):
        out = sh(["cat", "/etc/dhcp/dhcpd.conf"], root=True)
        row("dhcp: 서브넷", None if d.get("conf_error") else {s_["subnet"] for s_ in d["subnets"]}, None if out is None else dhcp_subnets(out))
    d = get("/api/infra/tomcat")
    if d.get("installed"):
        out = sh(["ls", "-1", "/var/lib/tomcat9/webapps"], root=True)
        row("tomcat: 애플리케이션", {w["name"] for w in d["webapps"]},
            None if out is None else {n[:-4] if n.endswith(".war") else n for n in out.split()})
    pages(get, row)
    return rows


def pages(get, row) -> None:
    """The pages that are not service consoles: each value against the tool an administrator would type."""
    def direct(argv, parse, root=False):
        out = sh(argv, root=root)
        return None if out is None else parse(out)

    words = lambda out: set(out.split())
    net = get("/api/network")
    row("네트워크: 인터페이스", {i["name"] for i in net["interfaces"]}, direct(["ip", "-o", "link", "show"], link_names))
    row("네트워크: IPv4 주소", {a for i in net["interfaces"] for a in i["ipv4"]}, direct(["ip", "-4", "-o", "addr", "show"], ipv4_addrs))
    row("네트워크: 기본 게이트웨이", {r.get("gateway") for r in net["routes4"] if r.get("dst") == "default"},
        direct(["ip", "-4", "route", "show", "default"], lambda o: set(re.findall(r"default via (\S+)", o))))
    row("프로세스: 수신 포트", {f"{p['proto'][:3]}/{p['port']}" for p in get("/api/ports")["listening"]}, direct(["ss", "-Htuln"], proto_ports), volatile=True)
    row("작업 예약: systemd 타이머 (설치됨)", {x["Id"] for x in get("/api/cron/timers")["items"]},          # includes disabled ones
        direct(["systemctl", "list-unit-files", "--type=timer", "--no-legend", "--no-pager"], lambda o: {ln.split()[0] for ln in o.splitlines() if ln.split() and not ln.split()[0].endswith("@.timer")}))
    periodic = get("/api/cron/system")["periodic"]
    for k in ("daily", "weekly"):
        row(f"작업 예약: /etc/cron.{k}", set(periodic.get(k) or []), direct(["ls", "-1", f"/etc/cron.{k}"], words))
    st = get("/api/storage")
    row("저장소: 블록 장치", device_names(st["devices"]), direct(["lsblk", "-rn", "-o", "NAME"], words))
    row("저장소: / 의 장치", {m["source"] for m in st["mounts"] if m["target"] == "/"}, direct(["findmnt", "-n", "-o", "SOURCE", "/"], words))
    row("패키지: 업그레이드 가능", {p["name"] for p in get("/api/packages/upgradable")["items"]},
        direct(["apt", "list", "--upgradable"], lambda o: {ln.split("/")[0] for ln in o.splitlines() if "/" in ln}))
    row("파일: /etc/ssh 항목", {e["name"] for e in get("/api/files?path=/etc/ssh")["entries"]},
        direct(["ls", "-1A", "/etc/ssh"], lambda o: set(o.splitlines())))


def main() -> None:
    global REMOTE
    name = next((a for a in sys.argv[1:] if not a.startswith("-")), None)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    srv = real_inv = None
    if name:                                  # read the admin's inventory before the throwaway data dir replaces it
        from lac.config import load_settings as real_settings
        from lac.core.inventory import Inventory
        real = real_settings()
        real_inv = Inventory(real.data_dir, real.ansible_bin)
        srv = next((x for x in real_inv.list() if x["name"] == name), None) or sys.exit(f"{name} is not registered")
    tmp = Path(tempfile.mkdtemp(prefix="lac-compare-"))
    os.environ["LAC_DATA_DIR"], os.environ["LAC_CONFIG"] = str(tmp / "data"), str(tmp / "config.json")
    if name:
        (tmp / "data" / "ssh").mkdir(parents=True, mode=0o700)
        for f in ("id_ed25519", "id_ed25519.pub"):          # the LAC key is referenced, not copied
            (tmp / "data" / "ssh" / f).symlink_to(real_inv.ssh_dir / f)
    from fastapi.testclient import TestClient

    from lac.config import load_settings
    from lac.web.app import create_app
    s = load_settings()
    client = TestClient(create_app(s), base_url=f"http://127.0.0.1:{s.port}")
    r = client.post("/api/setup", json={"username": "admin", "password": os.urandom(12).hex() + "aA1-"})
    client.headers["X-CSRF-Token"] = r.json()["csrf"]
    headers = {}
    if name:
        from lac.core.executor import LocalExecutor
        from lac.core.inventory import parse_keyscan
        from lac.core.remote import SSHExecutor
        REMOTE = SSHExecutor(srv, real_inv, LocalExecutor(load_settings().helper_path))
        t = client.post("/api/servers", json={k: srv[k] for k in ("name", "host", "port", "user", "role")}).json()
        trusted = {k["fingerprint"] for k in parse_keyscan(srv["host_keys"])}
        fps = [k["fingerprint"] for k in client.post(f"/api/servers/{t['id']}/hostkey/scan").json()["keys"] if k["fingerprint"] in trusted]
        client.post(f"/api/servers/{t['id']}/hostkey/trust", json={"fingerprints": fps}).raise_for_status()   # only the admin-trusted keys
        headers = {"X-LAC-Target": str(t["id"])}
        print(f"대상: {name} ({srv['user']}@{srv['host']})")

    def get(path):
        r = client.get(path, headers=headers)
        r.raise_for_status()
        return r.json()

    rows = compare(get)
    md = "--markdown" in sys.argv
    if md:
        print("| 항목 | 판정 | 콘솔 | 직접 명령 |\n|---|---|---|---|")
    for item, verdict, a, b in rows:
        print(f"| {item} | {verdict} | {short(a)} | {short(b)} |" if md else f"{verdict:6} {item}: 콘솔={short(a)} / 명령={short(b)}")
    n = {v: sum(1 for r in rows if r[1] == v) for v in (SAME, DIFFERS, TIMING, UNVERIFIED)}
    print(f"\n{len(rows)} 항목: " + ", ".join(f"{k} {v}" for k, v in n.items()))
    sys.exit(1 if n[DIFFERS] else 0)


if __name__ == "__main__":
    main()
