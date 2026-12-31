"""자기 프로세스와 임시 루프백 소켓만 대조한다. 운영 서비스나 외부 서버에 요청하지 않는다."""

import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from lac.core.executor import LocalExecutor
from lac.core.queries.ops import parse_ss

LOOPBACK = "127.0.0.1"


class OnlyNote(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_head(self):
        if self.path != "/note.txt":
            self.send_error(404)
            return None
        return super().send_head()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def observe():
    require(os.geteuid() != 0, "일반 사용자로만 실행하세요.")
    ex = LocalExecutor()
    pid = os.getpid()

    def run(*argv):
        result = ex.run(list(argv))
        require(result.returncode == 0, f"{argv[0]} 조회를 확인하세요.")
        return result.stdout.strip()

    def check(tcp, udp):
        require(run("ps", "-p", str(pid), "-o", "pid=") == str(pid), "자기 PID 미확인")
        text = run("ss", "-H", "-tulpn", "src", LOOPBACK, "sport", "=", ":" + str(port))
        sockets = parse_ss(text)
        expected = ({"tcp": "LISTEN"} if tcp else {}) | ({"udp": "UNCONN"} if udp else {})
        require(len(sockets) == len(expected), "조회 범위 또는 포트 재사용 확인 필요")
        for row in sockets:
            require(expected.get(row["proto"]) == row["state"], "프로토콜과 상태 확인 필요")
            require(row["address"] == LOOPBACK and row["port"] == str(port), "소켓 대상 불일치")
            require([p["pid"] for p in row["processes"]] == [pid], "소유 PID 확인 불가")
        print("ps · ss · LAC 소켓 해석 일치", [(s["proto"], s["state"]) for s in sockets])

    def request():
        return run("curl", "-q", "--noproxy", "*", "--max-time", "3", "--silent",
                   "--output", os.devnull, "--write-out", "%{http_code}",
                   f"http://{LOOPBACK}:{port}/note.txt")

    with tempfile.TemporaryDirectory(prefix="lac-test-local-http-") as temp:
        handler = functools.partial(OnlyNote, directory=temp)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as datagram:
            with ThreadingHTTPServer((LOOPBACK, 0), handler) as server:
                port = server.server_port
                datagram.bind((LOOPBACK, port))
                thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
                thread.start()
                try:
                    check(tcp=True, udp=True)
                    before = request()
                    (Path(temp) / "note.txt").write_text("LAC\n", encoding="utf-8")
                    after = request()
                    check(tcp=True, udp=True)
                    print("같은 GET의 실제 HTTP 상태 코드 · 임시 파일 생성 전후", before, after)
                    require((before, after) == ("404", "200"), "응답 코드 예상과 다름")
                finally:
                    server.shutdown()
                    thread.join(timeout=3)
                    require(not thread.is_alive(), "임시 HTTP 종료 확인 필요")
            check(tcp=False, udp=True)
        check(tcp=False, udp=False)
    require(not os.path.exists(temp), "임시 폴더 정리 확인 필요")


if __name__ == "__main__":
    observe()
