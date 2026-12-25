"""Auto-rollback for network/firewall changes (the 'netplan try' principle).

After a risky change succeeds, the old state (computed BEFORE the change) is armed with
a deadline. If the user does not confirm in time, the restore action runs automatically.
Pending rollbacks are persisted to the state dir, so a server restart still rolls back.
"""
from __future__ import annotations

import json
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
        self._written: set[str] = set()                 # prepare()d, and the change is still being made
        self._busy: set[tuple[str, str]] = set()        # (machine, area) that is being changed right now

    def attach(self, runner):
        self.runner = runner
        for f in self.dir.glob("*.json"):           # recover after restart
            try:
                item = json.loads(f.read_text())
            except ValueError:
                f.unlink(missing_ok=True)
                continue
            if not item.get("remote"):              # remote rollbacks are timed by systemd on the target itself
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

    def _write(self, rid: str, spec: tuple[str, dict], seconds: int, title: str, actor: str) -> dict:
        item = {"id": rid, "action": spec[0], "args": spec[1], "title": title, "actor": actor,
                "created": time.time(), "deadline": time.time() + seconds}
        new = self.dir / f"{rid}.new"
        new.write_text(json.dumps(item))
        new.replace(self.dir / f"{rid}.json")           # never half of it
        return item

    def prepare(self, spec: tuple[str, dict], seconds: int, title: str, actor: str) -> str:
        """Before the change: if LAC is killed while it is being made, the next start finds the way back. Then arm(…, rid) or drop(rid)."""
        rid = secrets.token_hex(6)
        self._written.add(rid)
        self._write(rid, spec, seconds, title, actor)
        return rid

    def drop(self, rid: str) -> None:
        (self.dir / f"{rid}.json").unlink(missing_ok=True)
        self._written.discard(rid)

    def arm(self, spec: tuple[str, dict], seconds: int, title: str, actor: str, rid: str | None = None) -> dict:
        rid = rid or secrets.token_hex(6)
        item = self._write(rid, spec, seconds, title, actor)
        self._written.discard(rid)
        self._schedule(item, seconds)
        return {"id": rid, "deadline": item["deadline"], "seconds": seconds, "restore_action": spec[0]}

    def arm_remote(self, rid: str, server: dict, unit: str, seconds: int, title: str, actor: str, restore: str,
                   armed_at: float | None = None) -> dict:
        """Record a rollback that a systemd timer ON THE TARGET runs (armed before the change, so it works even if the
        change cuts the manager's SSH). Keep = stop the timer there; revert now = start its service there."""
        armed_at = armed_at or time.time()     # the target's timer started when the arm step ran, not now
        item = {"id": rid, "title": title, "actor": actor, "created": armed_at, "deadline": armed_at + seconds,
                "remote": {"id": server["id"], "name": server["name"]}, "unit": unit, "restore": restore}
        (self.dir / f"{rid}.json").write_text(json.dumps(item))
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
            self.history.append({"id": rid, "title": item["title"], "time": time.time(), "status": status,
                                 "audit_id": None, "message": f"{item['remote']['name']}: {item['unit']}"})

    def _schedule(self, item, delay):
        t = threading.Timer(delay, self._fire, args=(item["id"],))
        t.daemon = True
        with self._lock:
            self.timers[item["id"]] = t
        t.start()

    def _fire(self, rid):
        from . import registry as R
        f = self.dir / f"{rid}.json"
        with self._lock:
            self.timers.pop(rid, None)
            if not f.exists():
                return
            item = json.loads(f.read_text())
            f.unlink(missing_ok=True)
            here = ("local", R.get(item["action"]).area)
            self._busy.add(here)
        try:
            res = self.runner.run(item["action"], item["args"], lang="en", confirm=True,
                                  confirm_text=self._retype_value(item), actor=item.get("actor", ""), source="auto-rollback")
        finally:
            self.end(*here)
        self.history.append({"id": rid, "title": item["title"], "time": time.time(), "status": res.status,
                             "audit_id": res.audit_id, "message": res.message})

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
        with self._lock:
            t = self.timers.pop(rid, None)
            f = self.dir / f"{rid}.json"
            item = json.loads(f.read_text()) if f.exists() else None
            f.unlink(missing_ok=True)
        if t:
            t.cancel()
        if item:
            self.history.append({"id": rid, "title": item["title"], "time": time.time(), "status": "kept", "audit_id": None, "message": ""})
        return item is not None

    def outcome(self, rid: str) -> dict:
        """For an answer that nothing waits for any more. state: "kept" | "restored" | "failed" (the way back ran, not completely) |
        "unknown" (it is running now, or LAC was started again since)."""
        done = next((h for h in reversed(self.history) if h["id"] == rid), None)
        state = {"kept": "kept", "success": "restored", "no_change": "restored", "fired_on_target": "restored",
                 "reverted_on_target": "restored", "unknown": "unknown"}.get(done["status"], "failed") if done else "unknown"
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
                if item.get("remote") and time.time() > item["deadline"] + 30:
                    self.forget(item["id"], "fired_on_target")   # the target's timer ran the restore
                    continue
                out.append(item if raw else {"id": item["id"], "title": item["title"], "deadline": item["deadline"],
                            "remaining": max(0, int(item["deadline"] - time.time())),
                            "remote": (item.get("remote") or {}).get("name")})
            except (ValueError, FileNotFoundError):       # answered or dropped a moment ago
                pass
        return out
