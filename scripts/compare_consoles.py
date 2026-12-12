#!/usr/bin/env python3
"""Compare what the service consoles say about THIS machine with the machine's own commands. Read-only, no root of its own.

usage: .venv/bin/python scripts/compare_consoles.py [--markdown]

The console side is the real API of a throwaway LAC instance (temporary data directory, in process). Root reads go through
the installed helper exactly as in the GUI: if it refuses, the row is 'unverified' - never 'same'. Values are compared, not
text. Connection lists change between the two reads and are then reported as 'timing', not as a fault.
"""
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


def sh(argv: list[str]) -> str | None:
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
    ports = set(d["ports"]) or None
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
        out = sh(argv)
        direct = None if out is None else names_in(out) - {"_"}
        row(f"{kind}: 사이트 이름", names, direct)

    # MariaDB: a direct query needs root, which this script does not have
    d = get("/api/infra/mariadb")
    if d.get("installed"):
        out = sh(["mariadb", "-N", "-B", "-e", "SHOW DATABASES"])
        row("mariadb: 데이터베이스 목록", None if d.get("databases") is None else set(d["databases"]), None if out is None else set(out.split()))
    else:
        rows.append(("mariadb: 데이터베이스 목록", UNVERIFIED, "설치 안 됨", "설치 안 됨"))
    return rows


def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="lac-compare-"))
    os.environ["LAC_DATA_DIR"], os.environ["LAC_CONFIG"] = str(tmp / "data"), str(tmp / "config.json")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from fastapi.testclient import TestClient

    from lac.config import load_settings
    from lac.web.app import create_app
    client = TestClient(create_app(load_settings()), base_url="http://127.0.0.1:8000")
    client.post("/api/setup", json={"username": "admin", "password": os.urandom(12).hex() + "aA1-"})

    def get(path):
        r = client.get(path)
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
