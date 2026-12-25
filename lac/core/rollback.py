"""Auto-rollback for network/firewall changes (the 'netplan try' principle).

After a risky change succeeds, the old state (computed BEFORE the change) is armed with
a deadline. If the user does not confirm in time, the restore action runs automatically.
Pending rollbacks are persisted to the state dir, so a server restart still rolls back.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path


class RollbackManager:
    def __init__(self, state_dir: Path):
        self.dir = Path(state_dir) / "rollbacks"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.runner = None
        self.timers: dict[str, threading.Timer] = {}
        self.history: list[dict] = []
        self._lock = threading.Lock()
        self._written: set[str] = set()                 # not for the page: the change is still being made, or the way back is running
        self.watch = None                               # serve: starts the program that takes over when LAC is killed (see watch() below)
        self._busy: set[tuple[str, str]] = set()        # (machine, area) that is being changed right now

    def attach(self, runner):
        self.runner = runner
        for f in self.dir.glob("*.json"):           # recover after restart
            try:
                item = json.loads(f.read_text())
            except ValueError:
                f.unlink(missing_ok=True)
                continue
            if item.get("remote"):                  # remote rollbacks are timed by systemd on the target itself
                continue
            if item.get("begun"):                   # its value is the time for the answer. LAC ended during the change: it may still be running, and nobody could answer yet
                with contextlib.suppress(OSError):
                    item = self._write(item["id"], (item["action"], item["args"]), item["begun"], item["title"], item["actor"])
            self._schedule(item, max(0.0, item["deadline"] - time.time()))

    # ---- one change at a time: the way back of a second one would lead to the state between the two
    def waiting(self, place: str, area: str) -> str:
        """The title of a change on this machine ("local" or the id of a server) and in this area that waits for an answer, or ""."""
        from . import registry as R
        for item in self.pending(raw=True):
            back = R.REGISTRY.get(item.get("action") or item.get("restore", ""))
            if back and back.area == area and str((item.get("remote") or {}).get("id", "local")) == place:
                return item["title"]
        return ""

    def begin(self, place: str, area: str) -> str | None:
        """None: go on, and end() afterwards. Else the change that is in the way ("…": it is being made at this moment)."""
        with self._lock:
            title = "…" if (place, area) in self._busy else self.waiting(place, area)
            if not title:
                self._busy.add((place, area))
            return title or None

    def end(self, place: str, area: str) -> None:
        with self._lock:
            self._busy.discard((place, area))

    def _write(self, rid: str, spec: tuple[str, dict], seconds: int, title: str, actor: str, **more) -> dict:
        return self._store({"id": rid, "action": spec[0], "args": spec[1], "title": title, "actor": actor,
                            "created": time.time(), "deadline": time.time() + seconds, **more})

    def _store(self, item: dict) -> dict:
        new = self.dir / f"{item['id']}.new"
        new.write_text(json.dumps(item))
        new.replace(self.dir / f"{item['id']}.json")           # never half of it
        return item

    def prepare(self, spec: tuple[str, dict], seconds: int, title: str, actor: str) -> str:
        """Before the change: if LAC is killed while it is being made, the next start finds the way back. Then arm(…, rid) or drop(rid)."""
        rid = secrets.token_hex(6)
        self._written.add(rid)
        self._write(rid, spec, seconds, title, actor, begun=seconds)
        if self.watch:
            with contextlib.suppress(OSError):      # no process or memory left: the next start of LAC still finds what is written here
                self.watch(rid)
        return rid

    def drop(self, rid: str) -> None:
        (self.dir / f"{rid}.json").unlink(missing_ok=True)
        self._written.discard(rid)

    def arm(self, spec: tuple[str, dict], seconds: int, title: str, actor: str, rid: str | None = None) -> dict:
        prepared = self.get(rid) if rid else None
        rid = rid or secrets.token_hex(6)
        try:
            item = self._write(rid, spec, seconds, title, actor)
        except OSError:                 # the disk is full: what was written down before the change is as good
            if not prepared:
                raise
            item = {**prepared, "deadline": time.time() + seconds}
        self._written.discard(rid)
        self._schedule(item, seconds)
        return {"id": rid, "deadline": item["deadline"], "seconds": seconds, "restore_action": spec[0]}

    def arm_remote(self, rid: str, server: dict, unit: str, seconds: int, title: str, actor: str, restore: str,
                   armed_at: float | None = None, hidden: bool = False) -> dict:
        """Record a rollback that systemd ON THE TARGET runs, so it works even if the change cuts the manager's SSH.
        Keep = stop the timers there; revert now = start the service there. hidden: written down before the change, see prepare()."""
        armed_at = armed_at or time.time()
        if hidden:
            self._written.add(rid)
        item = {"id": rid, "title": title, "actor": actor, "created": armed_at, "deadline": armed_at + seconds,
                "remote": {"id": server["id"], "name": server["name"]}, "unit": unit, "restore": restore}
        self._store(item)
        if not hidden:
            self._written.discard(rid)
        return {"id": rid, "deadline": item["deadline"], "seconds": seconds, "restore_action": restore,
                "remote": server["name"], "unit": unit}

    def get(self, rid: str) -> dict | None:
        if not re.fullmatch(r"[0-9a-f]{12}", rid or ""):     # ids come from the URL; never build other paths
            return None
        f = self.dir / f"{rid}.json"
        try:
            return json.loads(f.read_text()) if f.exists() else None
        except ValueError:
            return None

    def forget(self, rid: str, status: str) -> None:
        item = self.get(rid)
        if item:
            (self.dir / f"{rid}.json").unlink(missing_ok=True)
            self._remember(rid, item["title"], status, f"{item['remote']['name']}: {item['unit']}")

    def _schedule(self, item, delay):
        t = threading.Timer(delay, self._fire, args=(item["id"],))
        t.daemon = True
        with self._lock:
            self.timers[item["id"]] = t
        t.start()

    @contextlib.contextmanager
    def _claim(self, rid: str, wait: bool):
        """The item, for one program and one thread at a time: LAC, a LAC that was started again, or watch(). None: it is done or answered,
        or (without `wait`) somebody has it. The lock ends with the program that holds it, and the file stays until the work is done."""
        path = self.dir / f"{rid}.json"
        try:
            f = open(path)
        except OSError:
            yield None
            return
        with f:
            item = None
            with contextlib.suppress(BlockingIOError, ValueError):
                fcntl.flock(f, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
                if path.exists():
                    item = json.loads(f.read())
            yield item

    def _fire(self, rid):
        from . import registry as R
        with self._lock:
            self.timers.pop(rid, None)
        with self._claim(rid, wait=True) as item:
            if not item:
                return
            here = ("local", R.get(item["action"]).area)
            with self._lock:
                self._written.add(rid)
                self._busy.add(here)
            try:
                res = self.runner.run(item["action"], item["args"], lang="en", confirm=True,
                                      confirm_text=self._retype_value(item), actor=item.get("actor", ""), source="auto-rollback")
                self._remember(rid, item["title"], res.status, res.message, res.audit_id)
                (self.dir / f"{rid}.json").unlink(missing_ok=True)      # only now: a LAC that is killed meanwhile does it at its next start
            finally:
                with self._lock:
                    self._written.discard(rid)
                self.end(*here)

    def _remember(self, rid: str, title: str, status: str, message: str = "", audit_id=None) -> None:
        """state: "kept" | "restored" | "elsewhere" (somebody else changed the rules meanwhile, nothing was overwritten) |
        "failed" (the way back ran, not completely) | "unknown"."""
        state = "elsewhere" if "lac-rules-changed" in message else {
            "kept": "kept", "success": "restored", "no_change": "restored", "fired_on_target": "restored", "reverted_on_target": "restored",
            "elsewhere": "elsewhere", "unknown": "unknown"}.get(status, "failed")
        self.history.append({"id": rid, "title": title, "time": time.time(), "status": status, "state": state, "audit_id": audit_id, "message": message})

    def _retype_value(self, item):
        """Rollback restores a previous state the user already had; satisfy its re-type guards automatically."""
        from . import registry as R
        action = R.get(item["action"])
        ctx = self.runner.ctx()
        try:
            args = action.validate(item["args"], ctx)
            words = {g.retype for g in action.all_guards(args, ctx) if g.level == "retype"}
            return list(words) if len(words) > 1 else next(iter(words), None)       # one word as text: a helper of 1.2.4 reads no list
        except Exception:  # noqa: BLE001
            pass
        return None

    def confirm(self, rid: str) -> bool:
        with self._claim(rid, wait=False) as item:       # None also while it is running: too late
            if not item:
                return False
            (self.dir / f"{rid}.json").unlink(missing_ok=True)
        with self._lock:
            t = self.timers.pop(rid, None)
        if t:
            t.cancel()
        self._remember(rid, item["title"], "kept")
        return True

    def outcome(self, rid: str) -> dict:
        """For an answer that nothing waits for any more. state: see _remember(); "unknown" also while it is running."""
        done = next((h for h in reversed(self.history) if h["id"] == rid), None)
        state = done["state"] if done else "unknown"
        return {"ok": False, "state": state, "late": state == "restored", "history": [done] if done else []}

    def rollback_now(self, rid: str) -> bool:
        with self._lock:
            t = self.timers.get(rid)
        if not t:
            return False
        t.cancel()
        self._fire(rid)
        done = next((h for h in reversed(self.history) if h["id"] == rid), None)
        return bool(done) and done["status"] in ("success", "no_change")

    def pending(self, raw: bool = False) -> list[dict]:
        out = []
        for f in self.dir.glob("*.json"):
            try:
                item = json.loads(f.read_text())
                if item["id"] in self._written:
                    continue
                if item.get("remote") and time.time() > item["deadline"] + 900:
                    self.forget(item["id"], "unknown")          # the server never answered: see overdue()
                    continue
                out.append(item if raw else {"id": item["id"], "title": item["title"], "deadline": item["deadline"],
                            "remaining": max(0, int(item["deadline"] - time.time())),
                            "remote": (item.get("remote") or {}).get("name")})
            except (ValueError, FileNotFoundError):       # answered or dropped a moment ago
                pass
        return out

    def overdue(self) -> list[dict]:
        """Changes on servers whose time is up. The servers know how it ended: ask them."""
        return [x for x in self.pending(raw=True) if x.get("remote") and time.time() > x["deadline"] + 1]


def _born(pid: int) -> str:
    """When this process was started ("" = there is none): another one can have the same number later."""
    try:
        return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[19]
    except (OSError, IndexError):
        return ""


def watch(rb: RollbackManager, rid: str, pid: int, every: float = 1.0) -> None:
    """A program of its own beside LAC (pid) while one change waits for its answer. When LAC is killed and nobody starts it again, this
    runs the way back when its time is up."""
    born, dead_at = _born(pid), 0.0
    while item := rb.get(rid):
        if not dead_at and (not born or _born(pid) != born):
            dead_at = time.time()
        if dead_at and time.time() >= (dead_at + item["begun"] if item.get("begun") else item["deadline"]):
            rb._fire(rid)
            return
        time.sleep(every)
