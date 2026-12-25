"""Web terminal: PTY <-> WebSocket bridge.

* Requires a valid session AND a one-time ticket obtained by re-entering the admin password.
* The shell runs as the LAC account (never root). sudo still asks for that account's password;
  only the LAC helper is NOPASSWD, and it accepts registered actions only.
* Session start/end is written to the audit log (keystrokes are not recorded).
* Everything here runs on the one event loop that also answers every page: nothing may wait for the program in the shell.
"""
from __future__ import annotations

import asyncio
import contextlib
import fcntl
import json
import os
import signal
import struct
import termios
import threading
import time

from fastapi import WebSocket, WebSocketDisconnect

from ..core.models import ActionResult

MAX_SESSIONS = 4
PAUSE_AT, RESUME_AT = 1 << 20, 1 << 18      # bytes waiting for the browser: stop / start again reading the shell
INPUT_MAX = 1 << 20                         # bytes waiting for the program: stop taking more from the browser
INPUT_STUCK = 60                            # seconds without the program reading any of them: give up
RECHECK = 15
TIOCSIG, TIOCGPTPEER = 0x40045436, 0x5441     # Linux: signal the foreground program of a pseudo-terminal; open its other end
_active: set[int] = set()
_wake: dict[asyncio.Event, asyncio.AbstractEventLoop] = {}


def recheck() -> None:
    """Have every open terminal look at its login now (called after a logout and a password change, from any thread)."""
    for event, loop in list(_wake.items()):
        loop.call_soon_threadsafe(event.set)


class Input:
    """What goes to the program: kept in order and written when the terminal takes it. A program that does not read its input
    fills the terminal's buffer after some 4 KB to 20 KB, and a plain os.write would then stand still, with all of LAC."""

    def __init__(self, fd: int, loop: asyncio.AbstractEventLoop):
        self.fd, self.loop = fd, loop
        self.waiting, self.writing = bytearray(), False
        self.room = asyncio.Event()
        self.room.set()
        self.moved = time.monotonic()

    def put(self, data: bytes) -> None:
        if not self.waiting:
            self.moved = time.monotonic()
        elif data in (b"\x03", b"\x1c", b"\x1a") and self._interrupt(data):
            return
        self.waiting += data
        if self.writing:
            self._count()
        else:
            self._write()

    def _interrupt(self, key: bytes) -> bool:
        """Ctrl+C, Ctrl+\\, Ctrl+Z behind input that the program does not read would never arrive. As at a real terminal, the key throws that
        input away, also what the terminal holds already (a shell would run the rest of a paste); then the signal goes to the program
        directly, if this terminal turns the key into one."""
        self.waiting.clear()
        index, sig = {b"\x03": (termios.VINTR, signal.SIGINT), b"\x1c": (termios.VQUIT, signal.SIGQUIT), b"\x1a": (termios.VSUSP, signal.SIGTSTP)}[key]
        try:
            termios.tcflush(self.fd, termios.TCOFLUSH)       # on its way to the program's end
            end = fcntl.ioctl(self.fd, TIOCGPTPEER, os.O_RDWR | os.O_NOCTTY | os.O_CLOEXEC)
            try:
                termios.tcflush(end, termios.TCIFLUSH)       # and what has arrived there
            finally:
                os.close(end)
            mode = termios.tcgetattr(self.fd)
            if mode[3] & termios.ISIG and mode[6][index] == key:
                fcntl.ioctl(self.fd, TIOCSIG, int(sig))
                self._write()
                return True
        except (OSError, termios.error):
            pass
        return False            # a program that reads the keys itself (ssh, an editor): it gets the key next

    def _write(self) -> None:
        try:
            while self.waiting:
                n = os.write(self.fd, bytes(self.waiting[:4096]))
                del self.waiting[:n]
                self.moved = time.monotonic()
        except BlockingIOError:
            pass                # full: the loop calls again when there is room
        except OSError:
            self.waiting.clear()        # the program has ended
        if bool(self.waiting) != self.writing:
            self.writing = not self.writing
            self.loop.add_writer(self.fd, self._write) if self.writing else self.loop.remove_writer(self.fd)
        self._count()

    def _count(self) -> None:
        self.room.set() if len(self.waiting) < INPUT_MAX else self.room.clear()

    def stuck(self) -> bool:
        return not self.room.is_set() and time.monotonic() - self.moved > INPUT_STUCK

    def close(self) -> None:
        self.waiting.clear()
        if self.writing:
            self.loop.remove_writer(self.fd)


def _set_size(fd: int, rows: int, cols: int) -> None:
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", max(rows, 2), max(cols, 10), 0, 0))


def typed_at(message: dict, now: float, before: float) -> float:
    """When a person last used the terminal. The page also sends what its terminal answers to a program by itself (where the cursor is),
    so it says with each piece how long ago somebody did something. A client that does not say so types. An odd value proves nothing."""
    idle = message.get("idle", 0)
    ok = isinstance(idle, (int, float)) and not isinstance(idle, bool) and 0 <= idle < 1e12
    return max(before, now - idle) if ok else before


async def terminal_session(ws: WebSocket, state, user_info: dict, actor: str, remote=None):
    """remote: an SSHExecutor -> the PTY runs `ssh -tt` to that server (as its configured account) instead of a local shell."""
    if len(_active) >= MAX_SESSIONS:
        await ws.close(code=4429, reason="too many terminal sessions")
        return
    home = user_info.get("home") or "/"
    shell = user_info.get("shell") or "/bin/bash"
    if shell.endswith(("nologin", "false")):
        shell = "/bin/bash"
    env = {"HOME": home, "USER": state.settings.app_user, "LOGNAME": state.settings.app_user, "SHELL": shell,
           "TERM": "xterm-256color", "COLORTERM": "truecolor", "LANG": os.environ.get("LANG", "C.UTF-8"),
           "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/snap/bin", "LAC_TERMINAL": "1"}
    argv = remote.ssh_argv(tty=True) if remote else [shell, "-l"]
    target = remote.target if remote else "local"
    pid, fd = state.executor.spawn_pty(argv, env, home)
    _active.add(pid)
    started, tasks = time.time(), []
    loop = asyncio.get_running_loop()
    os.set_blocking(fd, False)
    typed, wake = Input(fd, loop), asyncio.Event()
    _wake[wake] = loop
    queue: asyncio.Queue[bytes | None] = asyncio.Queue()
    waiting, reading, ended = 0, True, False

    def on_read():
        """A program that prints faster than the browser takes it waits, as in any terminal; LAC does not store its output."""
        nonlocal waiting, reading, ended
        try:
            data = os.read(fd, 65536)
        except BlockingIOError:
            return               # nothing yet; this is not the end
        except OSError:
            data = b""
        queue.put_nowait(data if data else None)
        waiting, ended = waiting + len(data), not data
        if ended or waiting >= PAUSE_AT:
            loop.remove_reader(fd)
            reading = False

    async def pump_out():
        nonlocal waiting, reading
        while True:
            data = await queue.get()
            if data is None:
                await ws.close(code=1000, reason="shell exited")
                return
            await ws.send_bytes(data)
            waiting -= len(data)
            if not reading and waiting <= RESUME_AT and not ended:
                loop.add_reader(fd, on_read)
                reading = True

    async def pump_in():
        nonlocal last_input
        while True:
            await typed.room.wait()
            msg = await ws.receive_text()
            try:
                m = json.loads(msg)
            except ValueError:
                continue
            if m.get("t") == "i":
                last_input = typed_at(m, time.time(), last_input)
                typed.put(str(m.get("d", "")).encode())
            elif m.get("t") == "r":
                _set_size(fd, int(m.get("r", 24)), int(m.get("c", 80)))

    async def idle_watch():
        limit = state.settings.terminal_idle_minutes * 60
        while True:
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(wake.wait(), RECHECK)
            wake.clear()
            if not state.auth.get_session(ws.cookies.get("lac_session"), time.time() - last_input):
                await ws.close(code=4401, reason="session expired")
                return
            if typed.stuck():
                await ws.close(code=1000, reason="the program does not read its input")
                return
            if time.time() - last_input > limit:
                await ws.send_text("\r\n\x1b[33m[LAC] idle timeout — session closed\x1b[0m\r\n")
                await ws.close(code=1000, reason="idle timeout")
                return

    last_input = time.time()
    try:         # from here on the shell exists: whatever happens, also a browser that is gone already, it is ended and recorded below
        _audit(state, actor, "started", f"pid {pid}, " + (f"ssh {remote.address}" if remote else f"shell {shell}"), 0, target)
        loop.add_reader(fd, on_read)
        await ws.send_text(f"\x1b[36m[LAC] SSH to {remote.target} ({remote.address}) with LAC's key; trusted host keys only. "
                           f"Idle timeout {state.settings.terminal_idle_minutes} min.\x1b[0m\r\n" if remote else
                           f"\x1b[36m[LAC] Shell for '{state.settings.app_user}' (not root). sudo asks for the account password. "
                           f"Idle timeout {state.settings.terminal_idle_minutes} min.\x1b[0m\r\n")
        tasks = [asyncio.create_task(pump_out()), asyncio.create_task(pump_in()), asyncio.create_task(idle_watch())]
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    except WebSocketDisconnect:
        pass
    finally:
        for t in tasks:
            t.cancel()
        _wake.pop(wake, None)
        typed.close()
        try:
            loop.remove_reader(fd)
        except (ValueError, OSError):
            pass
        try:
            os.kill(pid, signal.SIGHUP)
        except ProcessLookupError:
            pass
        os.close(fd)
        threading.Thread(target=_reap, args=(pid,), daemon=True).start()   # avoid zombies
        _active.discard(pid)
        _audit(state, actor, "ended", f"pid {pid}", int((time.time() - started) * 1000), target)


def _reap(pid):
    try:
        os.waitpid(pid, 0)
    except ChildProcessError:
        pass


def _audit(state, actor, what, detail, ms, target="local"):
    res = ActionResult(action="terminal.session", status="success", title=f"Web terminal {what}", target=target,
                       message=detail, duration_ms=ms)
    state.audit.record(res, "terminal", actor, "web", [])
