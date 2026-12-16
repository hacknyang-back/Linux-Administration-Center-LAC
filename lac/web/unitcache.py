"""`systemctl list-unit-files` without its ~900 ms.

On Ubuntu 22.04 (systemd 249) this one command takes about a second while PID 1 evaluates every unit file, and it is most of the
time of the Services page (``/api/services``) and of the timers list (``/api/cron/timers``); the other commands of those pages take
5 to 40 ms. LAC only needs the two first columns (unit, state), and the answer is a function of the unit files on disk.

So the last answer is kept per *identity of the unit files*: for every directory systemd searches for units (``systemd-analyze
unit-paths``) the name, size, mtime and inode of every entry, and the same for the ``*.wants`` / ``*.requires`` / ``*.d``
directories inside them (that is where enable, disable, mask and drop-ins change things). Anything that adds, removes, links,
masks or rewrites a unit file gives a different identity and the command runs again. Computing the identity takes a few ms
(measured in docs/PERFORMANCE.md). `MAX_AGE` bounds the rest (a link target outside the unit paths edited in place).

Only the local executor is wrapped: a remote server has no cheap way to ask for the identity, and is always read live.
A hit is *shown* as a hit in the "data source" line of the page: the command is never presented as having run when it did not.
"""
from __future__ import annotations

import dataclasses
import os
import threading
import time

from ..core.executor import _record

FALLBACK_PATHS = ("/etc/systemd/system.control", "/run/systemd/system.control", "/run/systemd/transient", "/run/systemd/generator.early",
                  "/etc/systemd/system", "/etc/systemd/system.attached", "/run/systemd/system", "/run/systemd/system.attached",
                  "/run/systemd/generator", "/usr/local/lib/systemd/system", "/lib/systemd/system", "/usr/lib/systemd/system",
                  "/run/systemd/generator.late")
MAX_AGE = 300.0
LIST_UNIT_FILES = ("systemctl", "list-unit-files")


def unit_paths(ex) -> tuple[str, ...]:
    """The directories systemd searches (the executor runs it, like every other command)."""
    r = ex.run(["systemd-analyze", "unit-paths"], timeout=10, record=False)
    paths = tuple(x.strip() for x in r.stdout.splitlines() if x.strip().startswith("/"))
    return paths if r.returncode == 0 and paths else FALLBACK_PATHS


def _sig(st: os.stat_result) -> tuple:
    return (st.st_ino, st.st_mtime_ns, st.st_size)


def identity(paths) -> int:
    """One number for the unit files below `paths` (and one level of sub-directories: *.wants, *.requires, *.d)."""
    acc = []
    for base in paths:
        try:
            top = os.stat(base)
        except OSError:
            continue
        acc.append((base, _sig(top)))
        try:
            with os.scandir(base) as it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    acc.append((e.name, _sig(st)))
                    if e.is_dir(follow_symlinks=False):
                        try:
                            with os.scandir(e.path) as sub:
                                for f in sub:
                                    try:
                                        acc.append((f.name, _sig(f.stat(follow_symlinks=False))))
                                    except OSError:
                                        continue
                        except OSError:
                            continue
        except OSError:
            continue
    return hash(tuple(acc))


class UnitFileCache:
    def __init__(self, paths=None, max_age: float = MAX_AGE):
        self._paths = paths
        self.max_age = max_age
        self._lock = threading.Lock()
        self._store: dict[tuple, tuple] = {}     # argv -> (identity, monotonic time, wall time, ExecResult)
        self.hits = 0
        self.runs = 0

    def paths_for(self, ex):
        if self._paths is None:
            self._paths = unit_paths(ex)
        return self._paths

    def run(self, ex, argv, **kw):
        ident = identity(self.paths_for(ex))
        key = tuple(argv)
        with self._lock:
            hit = self._store.get(key)
        if hit and hit[0] == ident and time.monotonic() - hit[1] < self.max_age:
            self.hits += 1
            _record(f"{hit[3].display}  [cached: unit files unchanged since {time.strftime('%H:%M:%S', time.localtime(hit[2]))}]")
            return dataclasses.replace(hit[3])
        r = ex.run(argv, **kw)
        self.runs += 1
        if r.returncode == 0:
            with self._lock:
                self._store[key] = (ident, time.monotonic(), time.time(), dataclasses.replace(r))     # a copy: the caller may change `r`
        return r

    def wrap(self, ex):
        """`ex` with this cache in front of `systemctl list-unit-files`; anything but the local executor is returned as it is."""
        return _Wrapped(ex, self) if getattr(ex, "target", None) == "local" else ex


class _Wrapped:
    def __init__(self, ex, cache: UnitFileCache):
        self._ex, self._cache = ex, cache

    def run(self, argv, **kw):
        if tuple(argv[:2]) == LIST_UNIT_FILES:
            return self._cache.run(self._ex, argv, **kw)
        return self._ex.run(argv, **kw)

    def __getattr__(self, name):
        return getattr(self._ex, name)
