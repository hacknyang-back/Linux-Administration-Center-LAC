"""`apt list --upgradable` without its 0.8 s.

Reading the package cache and the dpkg status for every call is ~800 ms on the academy node (measured, one CPU core) and the Packages
page asks for it every time it is opened. The answer is a function of a small set of files: what is installed (`/var/lib/dpkg/status`,
also where `apt-mark hold` writes), what the archives offer (`/var/lib/apt/lists/*`, rewritten by every `apt update`), the apt
configuration (`/etc/apt`: sources, pins, options) and the binary cache. The last answer is kept per *identity of those files* (name,
size, mtime, inode, one directory level deep, the same idea as lac/web/unitcache.py), so an install, removal, hold, `apt update` or a
changed source/pin makes the next request run the command again. `MAX_AGE` bounds the rest.

Only the local executor is wrapped (a remote server is always read live) and only this exact command. A hit is shown as a hit in the
"data source" line: the command is never presented as having run when it did not. LAC's own verification of a package change
(lac/core/actions/services.py) uses the plain executor and always reads live.
"""
from __future__ import annotations

import dataclasses
import threading
import time

from ..core.executor import _record
from .unitcache import identity      # files, or directories with one level below them

PATHS = ("/var/lib/dpkg/status", "/var/lib/apt/lists", "/etc/apt", "/var/cache/apt/pkgcache.bin", "/var/cache/apt/srcpkgcache.bin")
MAX_AGE = 300.0
ARGV = ("apt", "list", "--upgradable")


class AptCache:
    def __init__(self, paths=PATHS, max_age: float = MAX_AGE):
        self.paths, self.max_age = tuple(paths), max_age
        self._lock = threading.Lock()
        self._entry: tuple | None = None          # (identity, monotonic time, wall time, ExecResult)
        self.hits = 0
        self.runs = 0

    def run(self, ex, argv, **kw):
        ident = identity(self.paths)
        with self._lock:
            e = self._entry
        if e and e[0] == ident and time.monotonic() - e[1] < self.max_age:
            self.hits += 1
            _record(f"{e[3].display}  [cached: dpkg status, apt lists and /etc/apt unchanged since {time.strftime('%H:%M:%S', time.localtime(e[2]))}]")
            return dataclasses.replace(e[3])
        r = ex.run(argv, **kw)
        self.runs += 1
        if r.returncode == 0:
            with self._lock:
                self._entry = (ident, time.monotonic(), time.time(), dataclasses.replace(r))
        return r

    def wrap(self, ex):
        return _Wrapped(ex, self) if getattr(ex, "target", None) == "local" else ex


class _Wrapped:
    def __init__(self, ex, cache: AptCache):
        self._ex, self._cache = ex, cache

    def run(self, argv, **kw):
        if tuple(argv) == ARGV:
            return self._cache.run(self._ex, argv, **kw)
        return self._ex.run(argv, **kw)

    def __getattr__(self, name):
        return getattr(self._ex, name)
