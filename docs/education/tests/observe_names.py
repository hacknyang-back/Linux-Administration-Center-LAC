"""고정 이름 localhost만 확인하고 실제 주소·설정 원문은 내보내지 않는다."""
from datetime import datetime
import ipaddress
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from lac.core.actions.network import hosts_entries
from lac.core.executor import LocalExecutor


def observe():
    if os.geteuid() == 0:
        raise SystemExit("일반 사용자로 실행하세요.")
    ex = LocalExecutor()
    policy = ex.run(["grep", "^hosts:", "/etc/nsswitch.conf"]).stdout.split()
    hosts = {e["ip"] for e in hosts_entries(ex) if "localhost" in e["names"] and ":" not in e["ip"]}
    if policy[:2] != ["hosts:", "files"] or not hosts or not all(ipaddress.ip_address(a).is_loopback for a in hosts):
        raise SystemExit("NOT RUN · 로컬 files 우선과 localhost 루프백 매핑을 먼저 확인하세요.")
    found = ex.run(["getent", "ahostsv4", "localhost"])
    addresses = {line.split()[0] for line in found.stdout.splitlines() if line.strip()}
    if found.returncode or addresses != hosts:
        raise RuntimeError("getent와 LAC hosts 조회 차이를 확인하세요.")
    print(datetime.now().astimezone().isoformat(timespec="seconds"), "files 우선 · hosts와 getent 일치",
          "행", len(found.stdout.splitlines()), "고유 IPv4", len(addresses))
    if ex.run(["systemctl", "is-active", "systemd-resolved"]).returncode:
        raise SystemExit("NOT RUN · 로컬 스텁 동작 미확인")
    settings = ex.run(["resolvectl", "dns"])
    if settings.returncode or not settings.stdout.strip():
        raise SystemExit("NOT RUN · 링크 설정 조회 불가")
    reply = ex.run(["dig", "-r", "@127.0.0.53", "localhost.", "A", "+time=1", "+tries=1", "+noall", "+comments", "+answer"])
    answers = {parts[4] for line in reply.stdout.splitlines() if len(parts := line.split()) == 5
               and parts[0] == "localhost." and parts[2:4] == ["IN", "A"]}
    if reply.returncode or "status: NOERROR," not in reply.stdout or not answers:
        raise SystemExit("NOT RUN · 로컬 스텁에서 응답과 A 레코드를 확인하지 못했습니다.")
    print("resolvectl 설정 읽음 · 로컬 스텁 NOERROR · A 있음 · getent와 주소 집합 일치", addresses == answers)


if __name__ == "__main__":
    observe()
