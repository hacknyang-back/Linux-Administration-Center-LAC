"""Boot setting of every unit (enabled, disabled, masked …) without stopping systemd for it.

The cost. For EVERY unit file, systemd 249 opens and reads all unit directories again to look for links to it (about 240 `openat`
and 350 `readlinkat` per unit, ~20 ms of CPU; strace on a copy of the unit files). On the academy node (374 unit files)
`systemctl list-unit-files` therefore takes 7.8 s. It is not D-Bus: the same code run without it (`--root=`) takes as long.
What made it harmful is WHO does the work: asked the usual way, PID 1 does it, and PID 1 answers nothing else meanwhile. A plain
`systemctl is-active cron` waited 8.3 s, and so did every start, stop and status on the machine.

What this module does instead, on this machine:
  * `systemctl --root=/ list-unit-files PATTERN` evaluates the same files with the same systemd code in a process of its own, as the
    LAC account. PID 1 stays free. The units are split by name into a few runs side by side; the patterns cover every possible name.
  * What this account cannot read (netplan writes mode 0640 units) is never guessed: those units, or everything when a directory is
    closed, are asked from PID 1 by name.
  * The answer is a function of the files, so it is kept exactly as long as they are unchanged: name, inode, size, mtime and ctime
    of every entry in the unit directories and one level below (`*.wants`, `*.requires`, `*.d`), and of what each link points to.
    The files are looked at on every request, and again after a run: an answer the files changed under is read again.
    There is no "show the old answer for now": when it is not valid the caller is told `pending`.
  * Whether a service RUNS is never remembered: `systemctl list-units` is run on every request.

A remote server has no cheap way to look at its files: always read live, over SSH, with a name pattern (same rows, less work).
A hit is shown as a hit in the "data source" line of the page: a command is never presented as having run when it did not.
"""
from __future__ import annotations

import concurrent.futures
import os
import threading
import time

from ..core.executor import _record
from ..core.models import ExecResult

FALLBACK_PATHS = ("/etc/systemd/system.control", "/run/systemd/system.control", "/run/systemd/transient", "/run/systemd/generator.early",
                  "/etc/systemd/system", "/etc/systemd/system.attached", "/run/systemd/system", "/run/systemd/system.attached",
                  "/run/systemd/generator", "/usr/local/lib/systemd/system", "/lib/systemd/system", "/usr/lib/systemd/system",
                  "/run/systemd/generator.late")
MAX_AGE = 900.0         # only a second line of defence: the files decide
ATTEMPTS = 3            # reads of one answer while the files keep changing
KINDS = ("service", "timer")
# Every name matches exactly one pattern of its kind (tested); about equal parts of a desktop's ~230 services.
PATTERNS = {"service": (("[a-f]*.service",), ("[g-r]*.service",), ("s.service", "s[!y]*.service"), ("sy*.service",), ("[!a-s]*.service",)),
            "timer": (("*.timer",),)}
FLAGS = ("--no-legend", "--no-pager")
PENDING = "?"           # the state column of a unit whose boot setting is still being read (never a word systemctl prints)


def unit_paths(ex) -> tuple[str, ...]:
    """The directories systemd searches (the executor runs it, like every other command)."""
    r = ex.run(["systemd-analyze", "unit-paths"], timeout=10, record=False)
    paths = tuple(x.strip() for x in r.stdout.splitlines() if x.strip().startswith("/"))
    return paths if r.returncode == 0 and paths else FALLBACK_PATHS


def _sig(st: os.stat_result) -> tuple:
    return (st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)      # ctime: also after `touch -d` / `cp -p` of other content


class Scan:
    """One look at the unit directories: `identity` (what the answer depends on), `names` of the unit files, the units this account
    cannot read completely (`unreadable`), and `closed`: something unreadable that cannot be tied to one unit."""

    def __init__(self, paths):
        acc, dropins = [], []
        self.names: set[str] = set()
        self.unreadable: set[str] = set()
        self.closed = False
        for base in paths:
            for e, sig, readable, is_dir in self._entries(base, acc):
                acc.append((base, e.name, sig))
                if not is_dir:
                    self.names.add(e.name)
                    if not readable:
                        self.unreadable.add(e.name)
                    continue
                for f, fsig, freadable, _ in self._entries(e.path, acc):
                    acc.append((e.name, f.name, fsig))
                    if not freadable and e.name.endswith(".d"):
                        dropins.append(e.name[:-2])
        for unit in dropins:                     # "service.d" or "foo-.service.d" belong to many units
            if unit in self.names:
                self.unreadable.add(unit)
            else:
                self.closed = True
        self.identity = hash(tuple(sorted(acc)))

    def _entries(self, path, acc):
        try:
            acc.append((path, "", _sig(os.stat(path))))
            with os.scandir(path) as it:
                entries = list(it)
        except (FileNotFoundError, NotADirectoryError):
            return
        except OSError:
            self.closed = True
            return
        for e in entries:
            try:
                st = e.stat(follow_symlinks=False)
                sig = _sig(st)
            except OSError:
                continue
            is_dir = e.is_dir(follow_symlinks=False)
            readable = True
            if not is_dir:
                try:
                    if e.is_symlink():
                        sig += _sig(os.stat(e.path))
                    # rrr for everyone is readable without asking; anything else is asked (netplan: 0640)
                    readable = st.st_mode & 0o444 == 0o444 and not e.is_symlink() or os.access(e.path, os.R_OK)
                except FileNotFoundError:
                    sig += (0,)                  # a link to nothing; its target appearing changes this
                except OSError:
                    readable = False
            yield e, sig, readable, is_dir


def identity(paths) -> int:
    """One number for what is below `paths` (files, or directories with one level of sub-directories)."""
    return Scan(paths).identity


def _kind(argv) -> str | None:
    """"service" for `systemctl list-unit-files --type=service --no-legend --no-pager` (and "timer"); None for anything else."""
    a = tuple(argv)
    if len(a) == 5 and a[:2] == ("systemctl", "list-unit-files") and a[3:] == FLAGS and a[2].startswith("--type="):
        return a[2][7:] if a[2][7:] in KINDS else None
    return None


def _failed(r) -> bool:
    return r.returncode != 0 and not (r.returncode == 1 and not r.stdout.strip() and not r.stderr.strip())      # 1 and silent = no such unit


def _why(r) -> str:
    return ((r.stderr or r.stdout).strip().splitlines() or [f"rc={r.returncode}"])[-1][:200]


class UnitFileCache:
    def __init__(self, paths=None, max_age: float = MAX_AGE, workers: int | None = None):
        self._paths = tuple(paths) if paths is not None else None
        self.max_age = max_age
        self.workers = workers or max(1, min(3, (os.cpu_count() or 2) - 1))     # one core stays free for everything else
        self._lock = threading.Lock()
        self._entry: dict[str, tuple] = {}       # kind -> (identity, monotonic time, wall time, rows text, display)
        self._flight: dict[tuple, concurrent.futures.Future] = {}               # (kind, identity) -> the read in progress
        self.hits = self.runs = self.joins = 0

    # ---------------------------------------------------------------- the files
    def paths_for(self, ex):
        if self._paths is None:
            seen, out = set(), []
            for p in unit_paths(ex):             # /lib is /usr/lib on Ubuntu: look at a directory once, not once per name
                real = os.path.realpath(p)
                if real not in seen:
                    seen.add(real)
                    out.append(p)
            self._paths = tuple(out)
        return self._paths

    def valid(self, kind, ident):
        with self._lock:
            e = self._entry.get(kind)
        return e if e and e[0] == ident and time.monotonic() - e[1] < self.max_age else None

    # ---------------------------------------------------------------- reading
    def _ask(self, ex, kind, scan) -> ExecResult:
        """The rows of one kind, read now. rc 0, or the failing command's result."""
        pid1 = ["systemctl", "list-unit-files", *FLAGS]
        own = ["systemctl", "--root=/", "list-unit-files", *FLAGS]
        run = lambda argv: ex.run(argv, timeout=120, record=False)
        pats, shown = PATTERNS[kind], f"'*.{kind}'" + (f" ({len(PATTERNS[kind])} parts by name)" if len(PATTERNS[kind]) > 1 else "")
        results = None
        if not scan.closed:
            with concurrent.futures.ThreadPoolExecutor(self.workers, thread_name_prefix="lac-unitfiles") as pool:
                results = list(pool.map(lambda p: run([*own, *p]), pats))
            display = f"{' '.join(own)} {shown}"
        if results is None or any(_failed(r) for r in results):
            results = [run([*pid1, *p]) for p in pats]            # PID 1, part by part: it answers others in between
            display = f"{' '.join(pid1)} {shown}"
            bad = next((r for r in results if _failed(r)), None)
            if bad:
                return bad
        rows = {}
        for ln in "\n".join(r.stdout for r in results).splitlines():
            p = ln.split()
            if len(p) >= 2:
                rows[p[0]] = p[1]
        unsure = sorted(u for u, state in rows.items() if state == "bad" or u in scan.unreadable) if "--root=/" in display else []
        if unsure:
            r = run([*pid1, "--", *unsure])
            if _failed(r):
                return r
            for u in unsure:
                del rows[u]
            rows.update(p[:2] for p in (ln.split() for ln in r.stdout.splitlines()) if len(p) >= 2)
            display += f" + {' '.join(pid1)} -- {' '.join(unsure[:3])}{' …' if len(unsure) > 3 else ''}"
        return ExecResult(kind="exec", display=display, argv=own, returncode=0, stdout="".join(f"{u} {s}\n" for u, s in sorted(rows.items())))

    def _read(self, ex, kind, scan):
        """Reads until the files did not change meanwhile. Returns an entry, or the failing ExecResult."""
        for _ in range(ATTEMPTS):
            r = self._ask(ex, kind, scan)
            self.runs += 1
            if r.returncode != 0:
                return r
            entry = (scan.identity, time.monotonic(), time.time(), r.stdout, r.display)
            after = Scan(self.paths_for(ex))
            if after.identity == scan.identity:
                with self._lock:
                    self._entry[kind] = entry
                return entry
            scan = after
        return ExecResult(kind="exec", display=r.display, argv=r.argv, returncode=75, stderr="the unit files keep changing while they are read")

    def flight(self, ex, kind, scan) -> concurrent.futures.Future:
        """The read of exactly these files: the one in progress, or a new one in a thread."""
        key = (kind, scan.identity)
        with self._lock:
            fut = self._flight.get(key)
            if fut:
                self.joins += 1
                return fut
            fut = self._flight[key] = concurrent.futures.Future()

        def work():
            try:
                fut.set_result(self._read(ex, kind, scan))
            except BaseException as e:  # noqa: BLE001 - handed to whoever waits
                fut.set_exception(e)
            finally:
                with self._lock:
                    self._flight.pop(key, None)
        threading.Thread(target=work, name="lac-unitfiles", daemon=True).start()
        return fut

    def wrap(self, ex, defer: bool = False):
        """`ex` for one request, with `systemctl list-unit-files --type=service|timer` answered by this module.
        `defer`: do not wait for a read; `boot` of the returned executor then says `pending`."""
        return (_Local if getattr(ex, "target", None) == "local" else _Remote)(ex, self, defer)


class _Wrapped:
    """`boot`: {"state": "current" | "pending" | "unread", "read_at", "error"} - the boot settings;
    `run_state`: the same for `systemctl list-units`, which is always read live."""

    def __init__(self, ex, cache: UnitFileCache, defer: bool):
        self._ex, self._cache, self._defer = ex, cache, defer
        self.boot = {"state": "unread", "read_at": None, "error": None}
        self.run_state = {"state": "unread", "read_at": None, "error": None}

    def __getattr__(self, name):
        return getattr(self._ex, name)

    def run(self, argv, **kw):
        kind = _kind(argv)
        if kind:
            return self._list(kind, argv, kw)
        r = self._ex.run(argv, **kw)
        if tuple(argv[:2]) == ("systemctl", "list-units"):
            self.run_state = {"state": "unread" if r.returncode else "current", "read_at": time.time(), "error": _why(r) if r.returncode else None}
        return r

    def _answer(self, argv, display, rows="", rc=0, err="", **boot):
        self.boot = {"read_at": None, "error": None, **boot}
        _record(display)
        return ExecResult(kind="exec", display=display, argv=list(argv), returncode=rc, stdout=rows, stderr=err)


class _Local(_Wrapped):
    def prepare(self, kind):
        """Gets a valid answer (waits for the read if there is none) for the `run` that follows in the same request, so that the
        running state, read in between, is as fresh as the page. The files are looked at once per request, not twice."""
        if not self._defer:
            self._early = self._entry(kind, Scan(self._cache.paths_for(self._ex)))

    def _entry(self, kind, scan):
        e = self._cache.valid(kind, scan.identity)
        return (e, True) if e else (self._cache.flight(self._ex, kind, scan).result(timeout=400), False)

    def _list(self, kind, argv, kw):
        c = self._cache
        early = self.__dict__.pop("_early", None)
        if early:
            return self._give(argv, *early)
        scan = Scan(c.paths_for(self._ex))
        e = c.valid(kind, scan.identity)
        if self._defer and not e:
            c.flight(self._ex, kind, scan)
            names = sorted(n for n in scan.names if n.endswith("." + kind))
            return self._answer(argv, f"[api] list the unit directories (names of *.{kind}; boot settings are being read)",
                                "".join(f"{n} {PENDING}\n" for n in names), state="pending")
        return self._give(argv, *((e, True) if e else self._entry(kind, scan)))

    def _give(self, argv, e, hit):
        if isinstance(e, ExecResult):
            return self._answer(argv, e.display, rc=e.returncode or 1, err=e.stderr, state="unread", error=_why(e))
        if hit:
            self._cache.hits += 1
        since = time.strftime("%H:%M:%S", time.localtime(e[2]))
        return self._answer(argv, e[4] + (f"  [read at {since}, unit files unchanged since]" if hit else ""), e[3], state="current", read_at=e[2])


class _Remote(_Wrapped):
    def prepare(self, kind):
        if not self._defer:
            self._early = self._live(kind, {})

    def _live(self, kind, kw):
        argv = ["systemctl", "list-unit-files", f"--type={kind}", *FLAGS, f"*.{kind}"]
        return self._ex.run(argv, **kw), time.time()

    def _list(self, kind, argv, kw):
        if self._defer:
            return self._answer(argv, "systemctl list-unit-files (being read)", state="pending")
        r, at = self.__dict__.pop("_early", None) or self._live(kind, kw)
        bad = _failed(r)
        return self._answer(argv, r.display, r.stdout, r.returncode, r.stderr, state="unread" if bad else "current",
                            read_at=None if bad else at, error=_why(r) if bad else None)
