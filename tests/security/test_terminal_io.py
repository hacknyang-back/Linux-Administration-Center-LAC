"""The web terminal shares one event loop with every page: a program that does not read its input must not stop LAC, input must arrive complete and
in order, and every shell that was started is ended and recorded."""
import asyncio
import hashlib
import json
import os
import signal
import threading
import time
from types import SimpleNamespace

import pytest

from lac.core.executor import LocalExecutor
from lac.web import terminal


class Browser:
    """The WebSocket. `messages` go in one after the other; what the shell prints is kept in `out`."""
    def __init__(self, *messages):
        self.cookies, self.inbox, self.out, self.closed, self.taken = {}, asyncio.Queue(), b"", None, 0
        for m in messages:
            self.type(m)

    def type(self, text):
        self.inbox.put_nowait(json.dumps({"t": "i", "d": text}))

    async def send_text(self, s):
        pass

    async def send_bytes(self, b):
        self.out += b

    async def receive_text(self):
        m = await self.inbox.get()
        self.taken += 1
        return m

    async def close(self, code=1000, reason=""):
        self.closed = (code, reason)

    async def sees(self, text, seconds=8):
        end = time.monotonic() + seconds
        while text not in self.out:
            assert time.monotonic() < end and self.closed is None, (text, self.closed, self.out[-300:])
            await asyncio.sleep(0.02)


@pytest.fixture
def lab(tmp_path):
    records = []

    def make(script=None):
        shell = "/bin/bash"
        if script:
            f = tmp_path / "shell"
            f.write_text("#!/bin/sh\n" + script)
            f.chmod(0o755)
            shell = str(f)
        state = SimpleNamespace(executor=LocalExecutor("/nonexistent"), audit=SimpleNamespace(record=lambda res, *a: records.append(res.title)), logged_in=True,
                                settings=SimpleNamespace(app_user="u", terminal_idle_minutes=5))
        state.auth = SimpleNamespace(get_session=lambda c, idle=0: state.logged_in)
        return state, {"home": str(tmp_path), "shell": shell}
    make.records = records
    yield make
    assert not terminal._active


def run(made, ws, during):
    """Run the session with `during(task)` beside it. Returns the longest time that the event loop did nothing else."""
    async def go():
        task = asyncio.create_task(terminal.terminal_session(ws, *made, "admin"))
        late = [0.0]

        async def beat():
            while True:
                t = time.monotonic()
                await asyncio.sleep(0.05)
                late[0] = max(late[0], time.monotonic() - t)
        heart = asyncio.create_task(beat())
        try:
            await during(task)
        finally:
            await asyncio.sleep(0.1)
            heart.cancel()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        return late[0]

    def alarm(*_):
        raise AssertionError("the event loop stands still")
    old = signal.signal(signal.SIGALRM, alarm)            # a signal also ends an os.write that waits for ever
    signal.alarm(35)
    try:
        return asyncio.run(go())
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def test_a_program_that_does_not_read_does_not_stop_lac(lab):
    ws = Browser()

    async def during(task):
        await ws.sees(b"READY")
        for _ in range(30):
            ws.type("\x1b[?1;2c" * 1000)
        await asyncio.sleep(1.5)
        assert ws.taken == 30 and not task.done()
    cpu = time.process_time()
    assert run(lab("stty raw -echo\nprintf READY\nexec sleep 60\n"), ws, during) < 1
    assert time.process_time() - cpu < 1                    # waiting costs nothing: no busy loop


def test_a_large_paste_reaches_a_slow_program_complete_and_in_order(lab, tmp_path):
    text = "".join(f"line {i:06d} 가\n" for i in range(60_000))          # 1.1 MB
    data, out = text.encode(), tmp_path / "out"
    script = f"""stty raw -echo
exec python3 -u -c '
import os, time
print("READY", end="", flush=True)
time.sleep(1)
n, f = {len(data)}, open("{out}", "wb")
while n:
    b = os.read(0, 65536); f.write(b); n -= len(b)
f.close(); print("DONE", flush=True)'
"""
    ws = Browser()

    async def during(task):
        await ws.sees(b"READY")
        for i in range(0, len(text), 50_000):
            ws.type(text[i:i + 50_000])
        await ws.sees(b"DONE", 30)
    assert run(lab(script), ws, during) < 1
    assert hashlib.sha256(out.read_bytes()).digest() == hashlib.sha256(data).digest()


def test_no_more_than_a_limit_is_kept_for_a_program_that_does_not_read(lab, monkeypatch):
    monkeypatch.setattr(terminal, "INPUT_STUCK", 1, raising=False)
    monkeypatch.setattr(terminal, "RECHECK", 0.5, raising=False)
    ws = Browser()

    async def during(task):
        await ws.sees(b"READY")
        for _ in range(60):
            ws.type("x" * 100_000)
        await asyncio.wait_for(asyncio.shield(task), 10)
    run(lab("stty raw -echo\nprintf READY\nexec sleep 60\n"), ws, during)
    assert ws.taken < 15 and "does not read" in ws.closed[1]


def test_ctrl_c_gets_through_unread_input_and_the_rest_of_the_paste_is_not_run(lab, tmp_path):
    ws = Browser()

    async def during(task):
        ws.type("PS1=; stty -echo; echo RE''ADY\n")
        await ws.sees(b"READY")
        ws.type("sleep 50\n")
        await asyncio.sleep(0.5)
        ws.type(f"touch {tmp_path}/pasted\n" * 3000)               # more than the terminal holds
        await asyncio.sleep(0.5)
        ws.type("\x03")
        await asyncio.sleep(0.3)
        ws.type("echo AF''TER\n")
        await ws.sees(b"AFTER")
    run(lab(), ws, during)
    assert not (tmp_path / "pasted").exists()


def test_a_program_that_reads_the_key_itself_gets_it(lab):
    """ssh and editors put the terminal in raw mode: Ctrl+C is a byte for them, not a signal."""
    ws = Browser()
    script = """stty raw -echo
printf READY
sleep 2
exec python3 -u -c '
import os
while True:
    b = os.read(0, 65536)
    if b"\\x03" in b: print("GOTKEY", flush=True)'
"""

    async def during(task):
        await ws.sees(b"READY")
        ws.type("x" * 100_000)
        await asyncio.sleep(0.2)
        ws.type("\x03")
        await ws.sees(b"GOTKEY")
    run(lab(script), ws, during)


def test_a_browser_that_leaves_before_the_first_line_takes_no_slot_with_it(lab):
    class Gone(Browser):
        async def send_text(self, s):
            raise terminal.WebSocketDisconnect(1006)

    async def during(task):
        await asyncio.wait([task], timeout=5)
    for _ in range(terminal.MAX_SESSIONS + 1):
        run(lab(), Gone(), during)
        assert not terminal._active
    assert lab.records == ["Web terminal started", "Web terminal ended"] * (terminal.MAX_SESSIONS + 1)


def test_logout_closes_the_terminal_at_once(lab):
    ws, made = Browser(), lab()

    async def during(task):
        ws.type("echo RE''ADY\n")
        await ws.sees(b"READY")
        await asyncio.sleep(0.1)
        terminal.recheck()                          # still logged in: nothing happens
        await asyncio.sleep(0.2)
        assert ws.closed is None
        made[0].logged_in = False
        threading.Thread(target=terminal.recheck).start()       # routes run on other threads
        await asyncio.wait_for(asyncio.shield(task), 3)
    run(made, ws, during)
    assert ws.closed == (4401, "session expired")


def test_logout_and_password_change_ask_for_the_recheck(tmp_data, monkeypatch):
    from fastapi.testclient import TestClient
    from lac.config import load_settings
    from lac.web.app import create_app
    from scripts.first_setup import first_admin, sign_in
    calls = []
    monkeypatch.setattr(terminal, "recheck", lambda: calls.append(1), raising=False)
    s = load_settings()
    s.helper_path = "/nonexistent/lac-helper"
    c = TestClient(create_app(s), base_url=f"http://127.0.0.1:{s.port}")
    first_admin(c, "Test-Password-1")
    assert c.post("/api/password", json={"current": "Test-Password-1", "new": "Another-Pass-2"}).status_code == 200 and calls == [1]
    sign_in(c, "Another-Pass-2")
    assert c.post("/api/logout").status_code == 200 and calls == [1, 1]
