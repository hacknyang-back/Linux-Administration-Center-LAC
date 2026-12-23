"""The single execution layer.

Every read or change of the system goes through an Executor:
  * run(argv)            -> process execution, argv list only, never shell=True
  * file primitives      -> internal API (os/stat calls), recorded like commands
  * helper(payload)      -> privileged action through the root-owned helper (sudo -n)

Only LocalExecutor exists today. A future SSH/agent executor implements the same
interface; nothing above this layer should need to change.
"""
from __future__ import annotations

import contextlib
import contextvars
import json
import os
import pwd
import grp
import resource
import select
import selectors
import signal
import stat as statmod
import subprocess
import time
from pathlib import Path

from .models import ExecResult, join_argv

_trace: contextvars.ContextVar[list | None] = contextvars.ContextVar("lac_trace", default=None)

BASE_ENV = {
    "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    "LC_ALL": "C.UTF-8",
    "LANG": "C.UTF-8",
}


# What one command may print (stdout + stderr) before LAC stops keeping it. Everything read is held in memory, and part of it is
# written by others: a managed server answers with whatever it likes, for as long as it likes.
MIB = 1 << 20
MAX_OUTPUT = 256 * MIB            # programs of this machine: a safety net


class ExecError(Exception):
    pass


def listing(ex) -> dict:
    """run() options for a command that lists a whole archive, folder tree or journal: a server may send more for these."""
    size = getattr(ex, "listing_output", None)
    return {"max_output": size} if size else {}


def small(ex) -> dict:
    """run() options for a command whose answer is short on every healthy machine and is parsed as JSON or with a pattern: both
    need many times the memory or the time of the text itself."""
    size = getattr(ex, "small_output", None)
    return {"max_output": size} if size else {}


MAX_ITEMS = 2000


def few(ex, items: list) -> list:
    """Items that are looked at with one command each. A server that names more of them than any real one has would keep LAC asking for hours."""
    if getattr(ex, "remote", False) and len(items) > MAX_ITEMS:
        from .remote import too_much
        raise too_much(f"{len(items):,} entries, too many to look at one by one")
    return items


def new_file(path: str, text: str) -> None:
    """Write a file as a NEW one: what already has this name is removed, and a link that somebody put there is never followed."""
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o666), "w") as f:
        f.write(text)


def _collect(p: subprocess.Popen, data: bytes | None, deadline: float, limit: int, keep_running: bool) -> tuple[bytes, bytes, str]:
    """Feed stdin and read stdout/stderr until both end. At most `limit` bytes are kept, whatever the program sends.
    Returns (stdout, stderr, state): "" complete, "cut" more came and was thrown away (keep_running), "limit" more came and the
    reading stopped there, "timeout"."""
    out, err = bytearray(), bytearray()
    state, todo = "", memoryview(data or b"")
    with selectors.DefaultSelector() as sel:
        sel.register(p.stdout, selectors.EVENT_READ, out)
        sel.register(p.stderr, selectors.EVENT_READ, err)
        if p.stdin:
            if todo:
                sel.register(p.stdin, selectors.EVENT_WRITE)
            else:
                p.stdin.close()
        while sel.get_map():
            left = deadline - time.monotonic()
            if left <= 0:
                return bytes(out), bytes(err), "timeout"
            for key, _ in sel.select(left):
                if key.fileobj is p.stdin:
                    try:
                        todo = todo[os.write(key.fd, todo[:select.PIPE_BUF]):]
                    except BrokenPipeError:        # the program ended or does not read its input: its exit code tells
                        todo = todo[:0]
                    if not todo:
                        sel.unregister(p.stdin)
                        with contextlib.suppress(BrokenPipeError):
                            p.stdin.close()
                    continue
                chunk = os.read(key.fd, 65536)
                if not chunk:
                    sel.unregister(key.fileobj)
                    continue
                room = limit - len(out) - len(err)
                key.data.extend(chunk[:room])
                if len(chunk) > room:
                    state = "cut"
                    if not keep_running:
                        return bytes(out), bytes(err), "limit"
    try:
        p.wait(max(deadline - time.monotonic(), 0))
    except subprocess.TimeoutExpired:
        return bytes(out), bytes(err), "timeout"
    return bytes(out), bytes(err), state


def _stop(p: subprocess.Popen, group: bool) -> None:
    """Kill a program that is not waited for any more; group: with the programs it started (it leads its own session)."""
    try:
        if group:
            os.killpg(p.pid, signal.SIGKILL)
        else:
            p.kill()
    except ProcessLookupError:
        pass
    except PermissionError:       # sudo runs as root and cannot be killed from here: do not wait for it
        return
    p.wait()


@contextlib.contextmanager
def trace():
    """Collect every command/API call made inside the block (for 'data source' display)."""
    calls: list[str] = []
    token = _trace.set(calls)
    try:
        yield calls
    finally:
        _trace.reset(token)


def _record(display: str) -> None:
    calls = _trace.get()
    if calls is not None and display not in calls:
        calls.append(display)


class LocalExecutor:
    target = "local"

    def __init__(self, helper_path: str = "/usr/local/libexec/lac/lac-helper"):
        self.helper_path = helper_path

    # ---------------------------------------------------------------- processes
    def run(self, argv: list[str], *, stdin: str | bytes | None = None, timeout: float = 60,
            env: dict | None = None, cwd: str | None = None, stdin_display: str | None = None,
            pass_fds: tuple = (), record: bool = True, max_output: int = MAX_OUTPUT, keep_running: bool = False,
            max_memory: int | None = None) -> ExecResult:
        """max_output: bytes of stdout + stderr that are kept. A read that prints more is stopped and fails (`truncated`, exit
        code 125): half an answer must not look like the whole one. keep_running (for commands that change something): the
        command runs to its end with its own exit code, and only the rest of its output is thrown away.
        max_memory: limit for the data memory of the program and of the programs it starts."""
        if not isinstance(argv, (list, tuple)) or not argv or not all(isinstance(a, str) for a in argv):
            raise ExecError("argv must be a non-empty list of strings")
        display = join_argv(list(argv))
        if record:
            _record(display)
        full_env = dict(BASE_ENV)
        full_env["HOME"] = os.environ.get("HOME", "/tmp")
        if env:
            full_env.update(env)
        data = stdin.encode() if isinstance(stdin, str) else stdin
        t0 = time.monotonic()
        state = ""
        try:
            with_group = not keep_running      # a read is stopped with everything it started; a change keeps the old behaviour
            p = subprocess.Popen(list(argv), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                                 env=full_env, cwd=cwd, shell=False, pass_fds=pass_fds, start_new_session=with_group)
        except FileNotFoundError:
            rc, out, err = 127, b"", f"{argv[0]}: command not found".encode()
        else:
            try:
                if max_memory:
                    with contextlib.suppress(ProcessLookupError):       # never above a limit that LAC itself was given
                        lower = [min(max_memory, x) if x != resource.RLIM_INFINITY else max_memory for x in resource.prlimit(p.pid, resource.RLIMIT_DATA)]
                        resource.prlimit(p.pid, resource.RLIMIT_DATA, tuple(lower))
                out, err, state = _collect(p, data, t0 + timeout, max_output, keep_running)
            except BaseException:
                _stop(p, with_group)
                raise
            finally:
                for f in (p.stdin, p.stdout, p.stderr):
                    if f:
                        with contextlib.suppress(BrokenPipeError):
                            f.close()
            if state in ("timeout", "limit"):
                _stop(p, with_group)
            rc = p.returncode
            size = f"{max_output // MIB} MiB" if max_output >= MIB else f"{max_output} bytes"
            if state == "timeout":
                rc, err = 124, err + f"\ntimeout after {timeout}s".encode()
            elif state == "limit":
                rc, err = 125, err[-4000:] + f"\nmore than {size} of output: stopped, the answer is not used".encode()
            elif state == "cut":
                err = err[-4000:] + f"\n(more than {size} of output: the rest is not shown)".encode()
        return ExecResult(kind="exec", display=display, argv=list(argv), returncode=rc,
                          stdout=out.decode(errors="replace"), stderr=err.decode(errors="replace"),
                          duration_ms=int((time.monotonic() - t0) * 1000), stdin_display=stdin_display,
                          truncated=state in ("limit", "cut"))

    def which(self, name: str) -> str | None:
        for d in BASE_ENV["PATH"].split(":"):
            p = os.path.join(d, name)
            if os.path.isfile(p) and os.access(p, os.X_OK):
                return p
        return None

    def spawn_pty(self, argv: list[str], env: dict, cwd: str) -> tuple[int, int]:
        """Start an interactive program on a new pseudo-terminal (web terminal).
        Returns (pid, master_fd). Runs as the app account; never elevates."""
        import pty
        pid, fd = pty.fork()
        if pid == 0:  # child
            try:
                os.chdir(cwd)
            except OSError:
                os.chdir("/")
            os.execvpe(argv[0], argv, env)
        return pid, fd

    # ---------------------------------------------------------------- helper
    def helper_available(self) -> bool:
        return os.path.isfile(self.helper_path)

    def helper(self, payload: dict, timeout: float = 900) -> dict:
        """Run a registered action through the privileged helper.

        Secrets travel inside the JSON on stdin, never on the command line."""
        argv = ["sudo", "-n", self.helper_path]
        r = self.run(argv, stdin=json.dumps(payload), timeout=timeout, record=False, keep_running=True)
        if r.returncode == 124 or r.truncated:       # the helper runs as root: LAC cannot stop it, only stop waiting
            return {"ok": False, "error": "helper_no_report", "detail": r.stderr.strip()[-300:], "returncode": r.returncode}
        try:
            return json.loads(r.stdout)
        except json.JSONDecodeError:
            msg = (r.stderr or r.stdout).strip()
            return {"ok": False, "error": "helper_unavailable" if "password" in msg or "sudo" in msg
                    or r.returncode in (1, 127) else "helper_error", "detail": msg[-2000:],
                    "returncode": r.returncode}

    # ---------------------------------------------------------------- file API
    # These are "internal API" operations. They are recorded with a pseudo-command
    # so the GUI can show where data came from without pretending a CLI ran.
    def read_text(self, path: str, max_bytes: int = 2_000_000) -> str:
        _record(f"[api] read {path}")
        with open(path, "rb") as f:
            return f.read(max_bytes).decode(errors="replace")

    def read_bytes(self, path: str, max_bytes: int = 2_000_000) -> bytes:
        _record(f"[api] read {path}")
        with open(path, "rb") as f:
            return f.read(max_bytes)

    def read_exact(self, path: str, max_bytes: int) -> dict:
        """Editor read: O_NOFOLLOW on every component, regular files only, exact bytes (lac.core.textfile.READ_PY)."""
        from . import textfile
        _record(f"[api] open {path} (O_PATH|O_NOFOLLOW per component, O_NOFOLLOW file, fstat, read ≤ {max_bytes} B)")
        return textfile.read_local(path, max_bytes)

    def exists(self, path: str) -> bool:
        return os.path.lexists(path)

    def realpath(self, path: str) -> str:
        return os.path.realpath(path)

    def is_dir(self, path: str) -> bool:
        return os.path.isdir(path)

    def stat(self, path: str, follow: bool = False) -> dict:
        _record(f"[api] stat {path}")
        st = os.stat(path) if follow else os.lstat(path)
        return stat_dict(path, st)

    def list_dir(self, path: str) -> list[dict]:
        _record(f"[api] listdir {path}")
        out = []
        with os.scandir(path) as it:
            for e in it:
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                d = stat_dict(e.path, st)
                if statmod.S_ISLNK(st.st_mode):
                    try:
                        d["link_target"] = os.readlink(e.path)
                        d["link_is_dir"] = os.path.isdir(e.path)
                    except OSError:
                        pass
                out.append(d)
        return out

    def access(self, path: str, mode: str) -> bool:
        flags = {"r": os.R_OK, "w": os.W_OK, "x": os.X_OK}
        m = 0
        for c in mode:
            m |= flags[c]
        return os.access(path, m)

    def mkdir(self, path: str, mode: int = 0o755) -> None:
        os.mkdir(path, mode)

    def create_file(self, path: str, mode: int = 0o644) -> None:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode)
        os.close(fd)

    def disk_usage(self, path: str) -> dict:
        st = os.statvfs(path)
        total = st.f_blocks * st.f_frsize
        free = st.f_bavail * st.f_frsize
        return {"total": total, "free": free, "used": total - st.f_bfree * st.f_frsize}

    def uname(self) -> dict:
        u = os.uname()
        return {"sysname": u.sysname, "nodename": u.nodename, "release": u.release,
                "version": u.version, "machine": u.machine}

    def loadavg(self) -> tuple:
        return os.getloadavg()


def stat_dict(path: str, st: os.stat_result) -> dict:
    mode = st.st_mode
    try:
        owner = pwd.getpwuid(st.st_uid).pw_name
    except KeyError:
        owner = str(st.st_uid)
    try:
        group = grp.getgrgid(st.st_gid).gr_name
    except KeyError:
        group = str(st.st_gid)
    if statmod.S_ISDIR(mode):
        ftype = "dir"
    elif statmod.S_ISLNK(mode):
        ftype = "link"
    elif statmod.S_ISREG(mode):
        ftype = "file"
    else:
        ftype = "special"
    return {
        "path": path, "name": os.path.basename(path.rstrip("/")) or "/", "type": ftype,
        "size": st.st_size, "mtime": int(st.st_mtime), "uid": st.st_uid, "gid": st.st_gid,
        "owner": owner, "group": group, "mode_octal": format(statmod.S_IMODE(mode), "04o"),
        "mode_symbolic": statmod.filemode(mode), "inode": st.st_ino, "nlink": st.st_nlink,
    }


_default: LocalExecutor | None = None


def get_executor() -> LocalExecutor:
    global _default
    if _default is None:
        _default = LocalExecutor(os.environ.get("LAC_HELPER", "/usr/local/libexec/lac/lac-helper"))
    return _default
