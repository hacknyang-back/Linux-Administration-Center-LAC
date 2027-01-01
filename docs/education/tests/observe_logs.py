"""Read journal metadata only. Exercise audit filters on synthetic records in a temporary DB."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from lac.core.audit import AuditLog
from lac.core.executor import LocalExecutor
from lac.core.models import ActionResult
from lac.core.queries import ops


def observe():
    if os.geteuid() == 0:
        raise SystemExit("일반 사용자로 실행하세요.")
    with tempfile.TemporaryDirectory(prefix="lac-test-audit-") as folder:
        audit = AuditLog(Path(folder) / "test.db")
        for target in ("local", "lac-test-node"):
            audit.record(ActionResult("lac-test-observation", "no_change", target=target), "test", "test", "fixture", [])
        if len(audit.query()) != 2 or [r["target"] for r in audit.query(target="local")] != ["local"]:
            raise RuntimeError("임시 감사 대상 필터 불일치")
    if Path(folder).exists():
        raise RuntimeError("임시 DB 정리 확인 필요")
    print("임시 감사 DB · 모의 기록 2개, 로컬 필터 1개, 정리 확인")

    ex = LocalExecutor()
    boots = ex.run(["journalctl", "--list-boots", "--no-pager"])
    print("현재 권한으로 보이는 부팅 행", len(boots.stdout.splitlines()) if not boots.returncode and boots.stdout.strip() else "미확인")
    args = ["journalctl", "--no-pager", "-o", "json", "-n", "100", "-u", "cron.service", "-b"]
    result = ex.run(args + ["--output-fields=PRIORITY,_SYSTEMD_UNIT"])
    if result.returncode:
        raise SystemExit("NOT RUN · 저널 조회 실패")

    class Replay:
        def run(self, argv, **kwargs):
            if argv != args:
                raise RuntimeError("명령 대응 확인 필요")
            return result

    parsed = ops.journal(Replay(), unit="cron.service", boot=True, lines=100)["entries"]
    timestamps = [int(json.loads(line)["__REALTIME_TIMESTAMP"]) / 1e6 for line in result.stdout.splitlines()]
    if not timestamps:
        raise SystemExit("NOT RUN · 현재 권한과 조회 범위에서 시간 대조용 행 미확인")
    if timestamps[::-1] != [entry["ts"] for entry in parsed]:
        raise RuntimeError("저널 시각 대조 불일치")
    moment = datetime.fromtimestamp(timestamps[-1], timezone.utc)
    if moment.astimezone().timestamp() != moment.timestamp():
        raise RuntimeError("시간대 변환 확인 필요")
    print(datetime.now().astimezone().isoformat(timespec="seconds"), "현재 부팅 · 최대 100행 중", len(parsed),
          "시각·역순 일치, UTC와 로컬 동일 순간 · 경고 유무", bool(result.stderr.strip()))


if __name__ == "__main__":
    observe()
