"""python -m lac [serve|tui|set-admin|helper-status]"""
from __future__ import annotations

import argparse
import getpass
import sys
import os
import re
import socket
import errno
import subprocess
from pathlib import Path


def main(argv=None):
    p = argparse.ArgumentParser(prog="lac", description="Linux Administration Center")
    sub = p.add_subparsers(dest="cmd")
    sv = sub.add_parser("serve", help="run the web server (uvicorn)")
    sv.add_argument("--host")
    sv.add_argument("--port", type=int)
    sub.add_parser("tui", help="terminal UI")
    sa = sub.add_parser("set-admin", help="create/reset the LAC admin account")
    sa.add_argument("username")
    sub.add_parser("helper-status", help="check the privileged helper")
    wb = sub.add_parser("way-back", help="(started by LAC itself) run the way back of a change when LAC was killed")
    wb.add_argument("id")
    wb.add_argument("pid", type=int)
    a = p.parse_args(argv)
    from .config import settings
    if os.geteuid() == 0:
        sys.exit("일반 사용자로 실행하세요. root 권한은 LAC 헬퍼에서만 사용합니다.")
    try:
        s = settings()
    except (OSError, ValueError, TypeError) as exc:
        sys.exit(f"LAC 설정 또는 데이터 디렉터리를 확인하세요 ({exc}).")
    if a.cmd in (None, "serve"):
        import uvicorn
        from . import portcheck
        from .web.app import create_app
        from .web.auth import AuthStore
        from .web.conns import Protocol, raise_file_limit
        if getattr(a, "host", None):
            s.host = a.host
        if getattr(a, "port", None) is not None:
            s.port = a.port
        if s.host != "127.0.0.1" or not isinstance(s.port, int) or not 1 <= s.port <= 65535:
            sys.exit("LAC_HOST는 127.0.0.1, LAC_PORT는 1~65535 사이 정수로 설정하세요.")
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((s.host, s.port))
                sock.listen()
            except OSError as exc:
                if exc.errno == errno.EADDRINUSE and portcheck.owner(s.port) == "foreign":
                    sys.exit(portcheck.warning(s.port))
                if exc.errno == errno.EADDRINUSE:
                    sys.exit(f"{s.port} 포트를 사용 중입니다. LAC_PORT=<다른 포트> ./run.sh 로 실행하세요.")
                sys.exit(f"{s.host}:{s.port} 연결 준비 실패 ({exc}).")
            raise_file_limit()
            app = create_app(s)
            app.state.lac.rollbacks.watch = lambda rid: subprocess.Popen(
                [sys.executable, "-m", "lac", "way-back", rid, str(os.getpid())], cwd=Path(__file__).parent.parent, start_new_session=True,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            config = uvicorn.Config(app, http=Protocol, host=s.host, port=s.port, proxy_headers=False,
                                    server_header=False, ws="websockets")
            server = uvicorn.Server(config)
            print(f"브라우저 접속 주소 http://{s.host}:{s.port}  (종료 Ctrl+C)", flush=True)
            code = AuthStore(s.db_path).setup_code()
            if code:      # to a terminal only: a log file or the journal can be readable for others
                print(f"최초 설정 코드  {code}  (브라우저의 최초 설정 화면에 입력)" if sys.stdout.isatty() else
                      "최초 설정이 아직입니다. 설정 코드 보기: ./run.sh setup-code", flush=True)
            try:
                server.run(sockets=[sock])
            except KeyboardInterrupt:
                return
            if not server.started:
                sys.exit("LAC 시작 실패. 위 오류 메시지를 확인하세요.")
    elif a.cmd == "tui":
        from .tui.app import run
        run()
    elif a.cmd == "set-admin":
        from .web.auth import AuthStore, password_problem
        pw = getpass.getpass("New LAC admin password: ")
        if password_problem(pw) or pw != getpass.getpass("Repeat: "):
            sys.exit("password too short (min 8) or mismatch")
        st = AuthStore(s.db_path)
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", a.username):
            sys.exit("username: 3-32 letters, digits, . _ -")
        st.reset_admin(a.username, pw)
        print(f"admin '{a.username}' saved in {s.db_path}")
    elif a.cmd == "helper-status":
        from .core.executor import LocalExecutor
        from .core.runner import Runner
        print(Runner(LocalExecutor(s.helper_path), None, s.app_user).helper_status())
    elif a.cmd == "way-back":
        from .core.audit import AuditLog
        from .core.executor import LocalExecutor
        from .core.rollback import RollbackManager, watch
        from .core.runner import Runner
        rb = RollbackManager(s.state_dir)
        rb.runner = Runner(LocalExecutor(s.helper_path), AuditLog(s.db_path), s.app_user, str(s.state_dir), rb)
        watch(rb, a.id, a.pid)


if __name__ == "__main__":
    main()
