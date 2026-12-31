"""대상은 로컬 lo. 주소와 원문은 프로세스 밖에 내보내지 않는다."""
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from lac.core.executor import LocalExecutor
from lac.core.queries import ops


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def observe():
    require(os.geteuid() != 0, "일반 사용자로 실행하세요.")
    ex = LocalExecutor()

    def ip(*args):
        result = ex.run(["ip", *args])
        require(result.returncode == 0, "ip 조회 실패 · 실행 환경과 권한을 확인하세요.")
        return result.stdout

    def lo(text):
        match = re.search(r"^\d+: lo: <([^>]*)>.*? state (\S+).*\n((?:[ \t].*\n)*)", text, re.M)
        require(match, "lo 또는 운용 상태를 읽지 못했습니다.")
        return set(match[1].split(",")), match[2], match[3]

    start = datetime.now().astimezone().isoformat(timespec="seconds")
    flags, state, _ = lo(ip("link"))
    other, status, body = lo(ip("addr"))
    brief = [s.split() for s in ip("-br", "addr").splitlines() if s.split()[:1] == ["lo"]]
    raw = ip("-j", "addr", "show")
    require(len(brief) == 1 and len(brief[0]) >= 2, "lo 요약 행을 확인하세요.")
    require(flags == other and state == status == brief[0][1], "시점별 상태가 다릅니다. 다시 읽으세요.")
    addresses = re.findall(r"^\s+(inet6?) (\S+)", body, re.M)
    require(sorted(addr for _, addr in addresses) == sorted(brief[0][2:]), "요약 주소와 상세 주소를 다시 확인하세요.")
    rows = [row for row in json.loads(raw) if row.get("ifname") == "lo"]
    require(len(rows) == 1 and isinstance(rows[0].get("addr_info"), list), "lo 주소 목록 미확인")

    # 같은 JSON을 실제 LAC 변환 함수에 넣는다. 다른 명령과 파일은 조회하지 않는다.
    class Replay:
        def run(self, argv, **kwargs):
            return SimpleNamespace(stdout=raw if argv == ["ip", "-j", "addr", "show"] else "")

        def read_text(self, path):
            raise OSError

    model = next(i for i in ops.network(Replay())["interfaces"] if i["name"] == "lo")
    require(set(model["flags"]) == flags and model["state"] == state, "LAC 상태 불일치")
    for family, key in [("inet", "ipv4"), ("inet6", "ipv6")]:
        require(sorted(model[key]) == sorted(a for f, a in addresses if f == family), "LAC 주소 목록 불일치")
    print(start, "PASS · lo ·", state, sorted(flags), "IPv4", len(model["ipv4"]), "IPv6", len(model["ipv6"]))
    print("ip link · ip addr · ip -br addr · ip -j addr show와 LAC 변환 대조 · 운영 GUI 미실시")


if __name__ == "__main__":
    observe()
