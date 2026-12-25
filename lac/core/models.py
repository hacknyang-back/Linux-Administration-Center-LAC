"""Common result model shared by Web GUI, TUI, helper and audit."""
from __future__ import annotations

import json
import shlex
from dataclasses import asdict, dataclass, field
from typing import Any

STATUSES = ("success", "failed", "no_change", "permission_required", "unsupported",
            "confirmation_required", "invalid", "conflict")   # conflict: the file changed since it was opened (editor)

class TooMuch(ValueError):
    """An answer with more in it than any healthy machine has: working through it would take LAC minutes or gigabytes."""


MASK = "********"


def join_argv(argv: list[str]) -> str:
    return shlex.join(argv)


@dataclass
class ExecResult:
    """One real execution (a process, or an internal API call)."""
    kind: str                      # "exec" | "api" | "helper"
    display: str                   # human readable command (never contains secrets)
    argv: list[str] = field(default_factory=list)
    returncode: int = 0
    stdout: str = ""
    stderr: str = ""
    duration_ms: int = 0
    privileged: bool = False
    stdin_display: str | None = None   # masked description of stdin, if any
    api: str | None = None             # e.g. "pyzipper.AESZipFile" for kind == "api"
    truncated: bool = False            # the command printed more than LAC keeps (LocalExecutor.run): stdout is only its beginning

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    def to_dict(self, whole: bool = False) -> dict:
        d = asdict(self)
        d["ok"] = self.ok
        if not whole:
            d["stdout"] = _trim(self.stdout)
            d["stderr"] = _trim(self.stderr)
        return d


@dataclass
class CheckResult:
    """A verification: command + expectation + outcome."""
    description: str
    display: str
    passed: bool
    output: str = ""
    returncode: int = 0

    def to_dict(self) -> dict:
        d = asdict(self)
        d["output"] = _trim(self.output, 4000)
        return d


@dataclass
class ActionResult:
    action: str
    status: str
    target: str = "local"
    title: str = ""
    args: dict[str, Any] = field(default_factory=dict)       # masked
    steps: list[ExecResult] = field(default_factory=list)    # what really ran
    planned: list[dict] = field(default_factory=list)        # preview of what would run
    checks: list[CheckResult] = field(default_factory=list)
    cli_equivalent: list[str] = field(default_factory=list)  # educational only (not executed)
    guards: list[dict] = field(default_factory=list)
    message: str = ""
    duration_ms: int = 0
    privileged: bool = False
    data: dict[str, Any] = field(default_factory=dict)
    audit_id: int | None = None

    @property
    def verified(self) -> bool | None:
        if not self.checks:
            return None
        return all(c.passed for c in self.checks)

    def to_dict(self) -> dict:
        return {
            "action": self.action, "status": self.status, "target": self.target,
            "title": self.title, "args": self.args, "message": self.message,
            "steps": [s.to_dict() for s in self.steps], "planned": self.planned,
            "checks": [c.to_dict() for c in self.checks], "verified": self.verified,
            "cli_equivalent": self.cli_equivalent, "guards": self.guards,
            "duration_ms": self.duration_ms, "privileged": self.privileged,
            "data": self.data, "audit_id": self.audit_id,
        }


def _trim(s: str, limit: int = 20000) -> str:
    if s and len(s) > limit:
        return s[:limit] + f"\n… ({len(s) - limit} more characters truncated)"
    return s


# JSON of a managed server: the only names under which a list is expected. Everything else must be plain text or a number: the browser code
# takes an object where text belongs for properties of the element ("innerHTML"), and a list or object breaks the pages.
_JSON_ROWS = {"blockdevices", "children", "filesystems", "loopdevices", "addr_info", "nexthops", "metrics"}      # lists of objects
_JSON_WORDS = {"flags", "mountpoints", "fsroots"}                                                               # lists of words


def _plain(row: dict) -> dict:
    def value(k, v):
        if k in _JSON_ROWS and v is not None:
            return [_plain(x) for x in v if isinstance(x, dict)] if isinstance(v, list) else []
        if k in _JSON_WORDS and v is not None:
            return [_word(x) for x in v] if isinstance(v, list) else []
        return _word(v)
    return {k: value(k, v) for k, v in row.items()}


def _word(v):
    return v if v is None or isinstance(v, (str, int, float)) else str(v)[:500]


def plain_json(text: str, default):
    """The JSON answer of lsblk, findmnt, losetup or ip with plain values in the places of plain values. `default` ([] or {}) when it is
    empty, no JSON, or not the kind of thing `default` is."""
    try:
        data = json.loads(text) if text.strip() else default
    except (ValueError, RecursionError):
        return default
    if isinstance(default, list):
        return [_plain(x) for x in data if isinstance(x, dict)] if isinstance(data, list) else default
    return _plain(data) if isinstance(data, dict) else default
