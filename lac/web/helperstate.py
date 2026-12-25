"""Status of the installed privileged helper, without a root Python process for every request.

`Runner.helper_status()` asks the helper to `ping` (``sudo -n lac-helper``): a new root interpreter that imports the core copy,
about 100 ms, and it runs in front of *every* privileged run, reads included. A page that needs one root read therefore started
two helper processes (the ping and the read), and ``/api/meta`` started one more on every page load.

What the ping answers is the helper's *version*, a hash of the helper entry point and of the root-owned copy of ``lac/core`` it
imports (scripts/setup-privileged.sh installs both, as root, and replaces the copy as a whole). Both are root-owned, so the
version can only change when one of those files is replaced, and then their inode / mtime / ctime change. This module keeps the
last successful ping per *identity of those files* (and for at most `TTL` seconds, for a changed sudo rule or a broken
interpreter). It is used where a stale answer costs nothing:

* ``/api/meta`` (the header badge): `fresh=1` skips the cache, the badge's re-check does that;
* privileged **read-only** actions (``Action.readonly``): the answer decides only whether an *outdated* helper may run
  them; the helper still validates every argument itself.

Every action that changes the system keeps its own, fresh ping, as before. Whether the installed helper is *current* is still
compared with the app's `core_version()` on every call (2 ms): only the helper's side of the question is remembered.
Failures are never cached: after fixing the sudo rule the next request sees it.

`lac/core` is not touched on purpose: a change there changes `core_version()`, and the installed helper would be outdated until
the administrator runs setup-privileged.sh again.
"""
from __future__ import annotations

import contextvars
import os
import threading
import time
from pathlib import Path

from ..core import runner as _core_runner
from ..core.runner import Runner

DEFAULT_HELPER = "/usr/local/libexec/lac/lac-helper"
HELPER_LIB = "/usr/local/lib/lac"           # root-owned copy of lac/core that the helper imports (see lac_helper.py)
TTL = 60.0

_CORE_DIR = Path(_core_runner.__file__).resolve().parent
_HELPER_SRC = _CORE_DIR.parent / "helper" / "lac_helper.py"
_cv_lock = threading.Lock()
_cv: list = [None, None]                     # [signature of the files, core_version() computed for it]


def _core_signature() -> tuple:
    sig = []
    stack = [str(_CORE_DIR)]
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    if e.is_dir(follow_symlinks=False):
                        if e.name != "__pycache__":
                            stack.append(e.path)
                    elif e.name.endswith(".py"):
                        st = e.stat(follow_symlinks=False)
                        sig.append((e.path, st.st_ino, st.st_mtime_ns, st.st_size))
        except OSError:
            continue
    try:
        st = os.stat(_HELPER_SRC)
        sig.append((str(_HELPER_SRC), st.st_ino, st.st_mtime_ns, st.st_size))
    except OSError:
        pass
    return tuple(sorted(sig))


def core_version() -> str:
    """`lac.core.runner.core_version()` (a SHA-256 over every file of lac/core and of the helper, 14 ms on the academy node, and it ran
    two to three times per /api/meta), computed again only when one of those files changed (inode, mtime, size)."""
    sig = _core_signature()
    with _cv_lock:
        if _cv[0] == sig:
            return _cv[1]
    val = _core_runner.core_version()
    with _cv_lock:
        _cv[0], _cv[1] = sig, val
    return val


_cached_ok: contextvars.ContextVar[bool] = contextvars.ContextVar("lac_helper_cached_ok", default=False)


def identity(helper_path: str, lib: str | None = None) -> tuple | None:
    """Which helper is installed: file identity of the entry point and of the core copy. None = unknown, do not cache."""
    if helper_path != DEFAULT_HELPER:            # another layout (tests, custom install): the files that define the version are unknown
        return None
    try:
        parts = []
        for p in (helper_path, lib or HELPER_LIB):
            s = os.stat(p)
            parts.append((s.st_ino, s.st_mtime_ns, s.st_ctime_ns, s.st_size))
    except OSError:
        return None
    return tuple(parts)


class HelperProbe:
    def __init__(self, executor, ident=None, ttl: float = TTL):
        """`ident()` -> the installed helper's identity, or None when it cannot be known (never cached then)."""
        self.executor, self.ttl = executor, ttl
        self._ident_fn = ident or (lambda: identity(executor.helper_path))
        self._lock = threading.Lock()
        self._ident = None
        self._at = 0.0
        self._resp: dict | None = None
        self.pings = 0                           # real helper processes started (tests, diagnostics)

    def ping(self, cached: bool) -> dict:
        ident = self._ident_fn() if cached else None
        if ident is not None:
            with self._lock:
                if self._resp is not None and ident == self._ident and time.monotonic() - self._at < self.ttl:
                    return self._resp
        resp = self.executor.helper({"op": "ping"}, timeout=20)
        self.pings += 1
        if ident is not None and resp.get("ok"):
            with self._lock:
                self._ident, self._at, self._resp = ident, time.monotonic(), resp
        else:
            with self._lock:
                self._resp = None
        return resp


class WebRunner(Runner):
    """The local runner of the web app: `helper_status()` may answer from the probe above (see the module text)."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.probe = HelperProbe(self.executor)

    def helper_status(self, cached: bool | None = None) -> dict:
        if cached is None:
            cached = _cached_ok.get()
        if not self.executor.helper_available():
            return {"installed": False, "usable": False, "current": False}
        resp = self.probe.ping(cached)
        if not resp.get("ok"):
            return {"installed": True, "usable": False, "current": False, "detail": resp.get("detail", ""), "error": resp.get("error", "")}
        mine = core_version()
        return {"installed": True, "usable": True, "version": resp.get("version"), "current": resp.get("version") == mine, "app_version": mine}

    def _run_via_helper(self, res, action, *a, **kw):
        token = _cached_ok.set(bool(action.readonly))      # changing actions: a fresh ping, as before
        try:
            return super()._run_via_helper(res, action, *a, **kw)
        finally:
            _cached_ok.reset(token)
