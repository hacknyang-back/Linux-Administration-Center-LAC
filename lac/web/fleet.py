"""Fleet overview: a small, read-only summary of every managed server (design: docs/FLEET_OVERVIEW.md).

No agent, no daemon, no new database: the same query functions as the single-server dashboard run through the local executor
or the SSHExecutor of a registered server, only while somebody is looking, in a small thread pool with time limits. The last
good summary per server is kept in one table of lac.db so that an unreachable server can show *when* it was last seen —
separately from current values, never as current values.

Lives in lac/web (not lac/core) on purpose: nothing here is used by the root helper, and nothing here may use it.
"""
from __future__ import annotations

import collections
import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait as wait_futures
from pathlib import Path

from ..core import remote as RM
from ..core.executor import MIB
from ..core.models import ExecResult
from ..core.queries import system as QS

WARN, CRIT = 75, 90                  # same rule as lac/static/hn/hn-gauge.js (tests/test_fleet.py compares them)
CPU_MIN_WINDOW, CPU_MAX_WINDOW = 25, 300   # seconds: CPU is judged only on an average over at least ~30 s
IMPORTANT_UNITS = frozenset(QS.KEY_SERVICES) | frozenset(RM.REMOTE_SERVICES)
READONLY_MEDIA = ("iso9660", "squashfs", "udf")
FAILED_UNITS = ["systemctl", "list-units", "--type=service", "--state=failed", "--no-legend", "--plain", "--no-pager"]
COMMANDS = ["cat /proc/stat", "cat /proc/meminfo", "cat /proc/uptime", "cat /etc/os-release",
            "df -B1 --output=source,fstype,size,used,avail,pcent,target", " ".join(FAILED_UNITS)]
MAX_SUMMARY = 100_000                # characters of JSON; a server with 100 mounts and 100 failed units needs about 15,000
STATES = ("ok", "warn", "crit", "unreachable", "unknown")

SCHEMA = "CREATE TABLE IF NOT EXISTS fleet_last (server_id INTEGER PRIMARY KEY, ident TEXT NOT NULL, at REAL NOT NULL, data TEXT NOT NULL)"


# ------------------------------------------------------------------ rules
def level(pct) -> str | None:
    return None if pct is None else "crit" if pct >= CRIT else "warn" if pct >= WARN else None


def evaluate(d: dict) -> tuple[str, list[dict]]:
    """Health of one *fresh* summary. A missing metric can never produce "ok"."""
    why = []
    cpu, mem, disks, failed = d.get("cpu"), d.get("mem"), d.get("disks"), d.get("failed")
    if cpu and cpu.get("judged") and level(cpu["pct"]):
        why.append({"k": "cpu", "level": level(cpu["pct"]), "v": f"{round(cpu['pct'])}%"})
    if mem and level(mem["pct"]):
        why.append({"k": "mem", "level": level(mem["pct"]), "v": f"{round(mem['pct'])}%"})
    for x in disks or []:
        if level(x["pct"]):
            why.append({"k": "disk", "level": level(x["pct"]), "v": f"{x['mount']} {x['pct']}%"})
    for u in failed or []:
        why.append({"k": "svc", "level": "crit" if u in IMPORTANT_UNITS else "warn", "v": u})
    missing = [k for k, v in (("mem", mem), ("disks", disks), ("failed", failed)) if v is None]
    why += [{"k": "missing", "level": "unknown", "v": k} for k in missing]
    levels = {w["level"] for w in why}
    return ("crit" if "crit" in levels else "warn" if "warn" in levels else "unknown" if missing else "ok"), why


# ------------------------------------------------------------------ collection
class BoundedSSH(RM.SSHExecutor):
    """SSHExecutor with a per-command and a per-server time limit and small answers; a timeout is a connection failure."""
    max_output = 2 * MIB

    def __init__(self, server, inventory, local, cmd_timeout: float, deadline: float):
        super().__init__(server, inventory, local)
        self.cmd_timeout, self.deadline = cmd_timeout, deadline

    def run(self, argv, *, timeout: float = 60, **kw):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise RM.RemoteError("timeout", ExecResult(kind="exec", display=" ".join(argv), argv=list(argv), returncode=124,
                                                       stdout="", stderr="server time limit reached", duration_ms=0))
        r = super().run(argv, timeout=min(timeout, self.cmd_timeout, max(left, 1)), **kw)
        if r.returncode == 124:
            raise RM.RemoteError("timeout", r)
        return r


def _disks(ex) -> list[dict]:
    out = [{"mount": x["target"], "pct": x["percent"], "avail": x["avail"], "size": x["size"]}
           for x in QS.disks(ex) if x["fstype"] not in READONLY_MEDIA]
    if not out:
        raise ValueError("df returned no filesystem")
    return out


def _failed_units(ex) -> list[str]:
    r = ex.run(FAILED_UNITS)
    if r.returncode != 0:                      # an error must never read as "0 failed services"
        raise OSError(r.stderr.strip()[-200:] or f"systemctl exit {r.returncode}")
    return [line.split()[0] for line in r.stdout.splitlines() if line.split()]


def _cpu_between(a, b) -> float | None:
    idle, total = b[0] - a[0], b[1] - a[1]
    return round(100 * (1 - idle / total), 1) if total > 0 and 0 <= idle <= total else None     # None: reboot / no ticks


class Entry:
    def __init__(self, ident: str):
        self.ident = ident
        self.result: dict | None = None          # latest attempt: {at, connection, collection, data, error}
        self.attempt_at: float | None = None
        self.future = None
        self.cpu = collections.deque(maxlen=12)  # (time, idle, total) counters for the running average


class FleetMonitor:
    def __init__(self, inventory, local_ex, local_sampler, db_path: Path, *, workers: int = 4, ttl: float = 25, retry: float = 60,
                 min_force: float = 5, stale: float = 90, cmd_timeout: float = 8, server_timeout: float = 20, cpu_gap: float = 1.0,
                 executor_factory=None, clock=time.time):
        self.inventory, self.local_ex, self.local_sampler, self.db_path = inventory, local_ex, local_sampler, Path(db_path)
        self.ttl, self.retry, self.min_force, self.stale, self.cpu_gap, self.clock = ttl, retry, min_force, stale, cpu_gap, clock
        self.cmd_timeout, self.server_timeout = cmd_timeout, server_timeout
        self.factory = executor_factory or (lambda s, deadline: BoundedSSH(s, inventory, local_ex, cmd_timeout, deadline))
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="lac-fleet")
        self._lock = threading.Lock()
        self._entries: dict[int, Entry] = {}
        with self._db() as c:
            c.execute(SCHEMA)

    def close(self) -> None:
        self.pool.shutdown(wait=False, cancel_futures=True)

    # ---------------------------------------------------------------- persistence (last good summary only)
    def _db(self):
        return sqlite3.connect(self.db_path, timeout=10)

    def _last_good(self, sid: int, ident: str) -> dict | None:
        with self._db() as c:
            r = c.execute("SELECT ident, at, data FROM fleet_last WHERE server_id = ?", (sid,)).fetchone()
        return {"at": r[1], "data": json.loads(r[2])} if r and r[0] == ident else None

    def _save(self, sid: int, ident: str, at: float, data: dict) -> None:
        with self._db() as c:
            c.execute("INSERT INTO fleet_last (server_id, ident, at, data) VALUES (?,?,?,?) ON CONFLICT(server_id) "
                      "DO UPDATE SET ident=excluded.ident, at=excluded.at, data=excluded.data", (sid, ident, at, json.dumps(data)))

    def stored_ids(self) -> set[int]:
        with self._db() as c:
            return {r[0] for r in c.execute("SELECT server_id FROM fleet_last")}

    def _prune(self, keep: dict[int, str]) -> None:
        with self._db() as c:
            rows = c.execute("SELECT server_id, ident FROM fleet_last").fetchall()
            c.executemany("DELETE FROM fleet_last WHERE server_id = ?", [(i,) for i, ident in rows if keep.get(i) != ident])
        for sid in [i for i, e in self._entries.items() if keep.get(i) != e.ident]:
            del self._entries[sid]

    # ---------------------------------------------------------------- one server
    def _cpu(self, ex, entry: Entry, local: bool) -> dict | None:
        if local and self.local_sampler:
            hist = self.local_sampler.snapshot()[-15:]      # the dashboard's own 2 s samples: 15 = 30 s
            if hist:
                return {"pct": round(sum(p["cpu"] for p in hist) / len(hist), 1), "window_s": len(hist) * 2, "judged": len(hist) >= 13}
        first, now = QS._cpu_times(ex), self.clock()
        anchor = next((s for s in reversed(entry.cpu) if CPU_MIN_WINDOW <= now - s[0] <= CPU_MAX_WINDOW), None)
        entry.cpu.append((now, *first))
        if anchor:
            pct = _cpu_between(anchor[1:], first)
            if pct is not None:
                return {"pct": pct, "window_s": round(now - anchor[0]), "judged": True}
        time.sleep(self.cpu_gap)
        pct = _cpu_between(first, QS._cpu_times(ex))
        return None if pct is None else {"pct": pct, "window_s": max(1, round(self.cpu_gap)), "judged": False}

    def _collect(self, ex, entry: Entry, local: bool) -> tuple[dict, list[str]]:
        data, errors = {"os": None, "uptime": None, "cpu": None, "mem": None, "disks": None, "failed": None}, []

        def part(name, fn):
            try:
                data[name] = fn()
            except RM.RemoteError:
                raise                                      # the connection itself failed: stop here
            except Exception as e:  # noqa: BLE001 — one unreadable metric must not hide the others
                errors.append(f"{name}: {type(e).__name__}: {e}"[:200])

        def memory():
            m = QS.meminfo(ex)
            return {"pct": round(100 * m["used"] / m["total"], 1), "used": m["used"], "total": m["total"]}

        part("mem", memory)
        part("cpu", lambda: self._cpu(ex, entry, local))
        part("disks", lambda: _disks(ex))
        part("failed", lambda: _failed_units(ex))
        part("uptime", lambda: QS.uptime(ex))
        part("os", lambda: QS.os_release(ex).get("PRETTY_NAME"))
        return data, errors

    def _job(self, sid: int, server: dict | None, entry: Entry) -> None:
        local = server is None
        try:
            ex = self.local_ex if local else self.factory(server, time.monotonic() + self.server_timeout)
            data, errors = self._collect(ex, entry, local)
            size = len(json.dumps(data))
            if size > MAX_SUMMARY:                         # kept in memory and in lac.db, and sent to every open Fleet page
                raise ValueError(f"the summary of this server is too large ({size} characters): not stored")
            empty = all(data[k] is None for k in ("mem", "disks", "failed", "os"))
            result = {"connection": "local" if local else "ok", "collection": "failed" if empty else "partial" if errors else "ok",
                      "data": None if empty else data, "error": "; ".join(errors)}
        except RM.RemoteError as e:
            result = {"connection": e.kind, "collection": "failed", "data": None, "error": str(e)[-300:]}
        except Exception as e:  # noqa: BLE001 — a broken server entry must not kill the pool thread silently
            result = {"connection": "local" if local else "unchecked", "collection": "failed", "data": None,
                      "error": f"{type(e).__name__}: {e}"[-300:]}
        result["at"] = self.clock()
        if result["data"] is not None:
            self._save(sid, entry.ident, result["at"], result["data"])
        with self._lock:
            entry.result = result

    # ---------------------------------------------------------------- snapshot
    def _due(self, e: Entry, now: float, force: bool) -> bool:
        if e.future and not e.future.done():
            return False
        if e.attempt_at is None:
            return True
        age = now - e.attempt_at
        if force:
            return age >= self.min_force
        down = e.result and e.result["connection"] not in ("ok", "local")
        return age >= (self.retry if down else self.ttl)

    def snapshot(self, force: bool = False, wait: float = 0) -> dict:
        """Current state at once; collections that are due start in the background (wait > 0: block for tests/CLI)."""
        local_info = {"id": 0, "host": "", "port": 0, "user": ""}
        servers = self.inventory.list()
        key = bool(self.inventory.public_key())
        idents = {0: "local", **{s["id"]: f"{s['user']}@{s['host']}:{s['port']}" for s in servers}}
        now = self.clock()
        items, futures = [], []
        with self._lock:
            self._prune(idents)
            for s in [None, *servers]:
                sid = 0 if s is None else s["id"]
                e = self._entries.setdefault(sid, Entry(idents[sid]))
                blocked = None if s is None else "nokey" if not key else "untrusted" if not s.get("host_keys") else None
                if not blocked and self._due(e, now, force):
                    e.attempt_at = now
                    e.future = self.pool.submit(self._job, sid, s, e)
                if e.future and not e.future.done():
                    futures.append(e.future)
        if wait and futures:
            wait_futures(futures, timeout=wait)
        now = self.clock()
        info = self._local_name()
        with self._lock:
            for s in [None, *servers]:
                sid = 0 if s is None else s["id"]
                blocked = None if s is None else "nokey" if not key else "untrusted" if not s.get("host_keys") else None
                items.append(self._row(sid, s or local_info, self._entries[sid], blocked, now, info))
        summary = {"total": len(items), **{k: sum(r["state"] == k for r in items) for k in STATES}}
        return {"items": items, "summary": summary, "collecting": sum(r["collecting"] for r in items), "now": now,
                "refresh_s": 30, "thresholds": {"warn": WARN, "crit": CRIT, "cpu_window_s": 30}, "commands": COMMANDS}

    def _local_name(self) -> str:
        try:
            return self.local_ex.uname()["nodename"]
        except Exception:  # noqa: BLE001 — fake executors in tests
            return "local"

    def _row(self, sid: int, s: dict, e: Entry, blocked: str | None, now: float, local_name: str) -> dict:
        local, r = sid == 0, e.result if not blocked else None
        fresh = bool(r and r["data"] is not None and now - r["at"] <= self.stale)
        current = r["data"] if fresh else None
        if blocked:
            state, why, connection, collection = "unknown", [{"k": blocked}], blocked, "never"
        elif r is None:
            state, why, connection, collection = "unknown", [{"k": "pending"}], "unchecked", "never"
        elif r["connection"] not in ("ok", "local"):
            connection, collection = r["connection"], r["collection"]
            state = "unknown" if connection == "unchecked" else "unreachable"
            why = [{"k": "conn", "v": connection}]
        elif current is None:
            old = r["data"] is not None               # too old to be "now": say so instead of showing it
            connection, collection = ("unchecked", "never") if old else (r["connection"], r["collection"])
            state, why = "unknown", [{"k": "stale" if old else "collect"}]
        else:
            connection, collection = r["connection"], r["collection"]
            state, why = evaluate(current)
        last = None if fresh else self._last_good(sid, e.ident)
        worst = max(current["disks"], key=lambda x: x["pct"]) if current and current["disks"] else None
        os_name = (current or {}).get("os") or ((last or {}).get("data") or {}).get("os") or ((s.get("facts") or {}).get("info") or {}).get("os")
        return {"id": "local" if local else sid, "local": local, "name": local_name if local else s["name"],
                "role": None if local else s.get("role"), "address": None if local else e.ident, "os": os_name,
                "state": state, "reasons": why, "connection": connection, "collection": collection,
                "collecting": bool(e.future and not e.future.done()), "attempted_at": e.attempt_at if not blocked else None,
                "collected_at": r["at"] if fresh else None, "error": (r or {}).get("error", ""),
                "current": {**current, "disk": worst} if current else None,
                "last_ok": None if last is None else {"at": last["at"], "data": {**last["data"],
                           "disk": max(last["data"]["disks"], key=lambda x: x["pct"]) if last["data"].get("disks") else None}}}
