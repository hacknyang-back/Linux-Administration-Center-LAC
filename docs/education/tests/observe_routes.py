"""로컬 커널의 경로 결정만 조회한다. 연결하지 않고 실제 주소와 장치명은 출력하지 않는다."""
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from lac.core.executor import LocalExecutor
from lac.core.queries import ops


def observe():
    if os.geteuid() == 0:
        raise SystemExit("일반 사용자로 실행하세요.")
    ex = LocalExecutor()

    def ip(*args):
        result = ex.run(["ip", *args])
        if result.returncode or not result.stdout.strip():
            raise RuntimeError("경로 조회 실패 또는 빈 응답 · 대상과 실행 환경을 확인하세요.")
        return result.stdout

    raw = ip("-j", "route", "show")
    routes = json.loads(raw)
    if not routes:
        raise SystemExit("NOT RUN · 기본 표에 비교할 경로가 없습니다.")

    class Replay:
        def run(self, argv, **kwargs):
            return SimpleNamespace(stdout=raw if argv == ["ip", "-j", "route", "show"] else "")

        def read_text(self, path):
            raise OSError

    if ops.network(Replay())["routes4"] != routes:
        raise RuntimeError("LAC 경로 변환 확인 필요")
    print(datetime.now().astimezone().isoformat(timespec="seconds"), "경로 표 대조 일치")
    for target in ("127.0.0.1", "192.0.2.17"):
        line = ip("route", "get", target).splitlines()[0].split()
        result, = json.loads(ip("-j", "route", "get", target))
        for key, field in [("dev", "dev"), ("via", "gateway"), ("src", "prefsrc")]:
            value = line[line.index(key) + 1] if key in line else None
            if value != result.get(field):
                raise RuntimeError("요약과 JSON의 조회 시점 또는 필드 확인 필요")
        if not result.get("dev") or result.get("dst") != target:
            raise RuntimeError("장치와 목적지를 확인하세요.")
        print("루프백" if target.startswith("127.") else "문서용 목적지",
              "local", result.get("type") == "local", "dev 확인", "via", "gateway" in result,
              "src", "prefsrc" in result, "기본 경로와 장치 일치",
              any(r.get("dst") == "default" and r.get("dev") == result["dev"] for r in routes))


if __name__ == "__main__":
    observe()
