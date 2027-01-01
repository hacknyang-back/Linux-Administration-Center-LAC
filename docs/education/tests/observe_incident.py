"""한 임시 루프백 서버에서 상태 변경 없이 서로 다른 두 경로를 관찰한다."""
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from lac.core.executor import LocalExecutor
from lac.core.queries.ops import parse_ss


class Lesson(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.send_response(200 if self.path == "/lesson" else 404)
        self.send_header("Content-Length", "0")
        self.end_headers()


def observe():
    if os.geteuid() == 0:
        raise SystemExit("일반 사용자로만 실행하세요.")
    ex = LocalExecutor()
    loop = "127.0.0.1"
    pid = os.getpid()

    def run(*args):
        result = ex.run(list(args))
        if result.returncode:
            raise RuntimeError(args[0] + " 조회 실패")
        return result.stdout.strip()

    def listening():
        rows = parse_ss(run("ss", "-H", "-tulpn", "src", loop, "sport", "=", ":" + str(port)))
        return any(r["proto"] == "tcp" and r["state"] == "LISTEN" and r["address"] == loop and r["port"] == str(port)
                   and any(p["pid"] == pid for p in r["processes"]) for r in rows)

    with ThreadingHTTPServer((loop, 0), Lesson) as server:
        port = server.server_port
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            for path, expected in [("/lesson", "200"), ("/missing", "404"), ("/lesson", "200")]:
                if run("ps", "-p", str(pid), "-o", "pid=") != str(pid) or not listening():
                    raise RuntimeError("대상 PID와 소켓 소유 관계 미확인")
                status = run("curl", "-q", "--noproxy", "*", "--max-time", "3", "-sS", "-o", os.devnull,
                             "-w", "%{http_code}", f"http://{loop}:{port}{path}")
                if status != expected or not listening():
                    raise RuntimeError("예상한 응답 또는 수신 상태 불일치")
                print(datetime.now().astimezone().isoformat(timespec="seconds"),
                      "같은 PID · TCP LISTEN · 경로", "가" if path == "/lesson" else "나", status)
        finally:
            server.shutdown()
            thread.join(timeout=3)
    if thread.is_alive() or listening():
        raise RuntimeError("임시 서버 정리 확인 필요")
    print("임시 서버 종료 · 해당 PID의 수신 소켓 정리 확인")


if __name__ == "__main__":
    observe()
