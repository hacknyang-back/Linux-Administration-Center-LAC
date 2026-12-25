"""App authentication: one LAC admin account (scrypt hash), a one-time code for the first set-up, server-side sessions,
CSRF tokens, login throttling, and short-lived one-time tickets for the web terminal (re-authentication)."""
from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import hmac
import os
import secrets
import sqlite3
import stat
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS admin (username TEXT PRIMARY KEY, pw_hash TEXT NOT NULL, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, username TEXT, csrf TEXT, created REAL,
                                     last_seen REAL, expires REAL, ip TEXT, ua TEXT);
"""
MAX_FAILS = 5
FAIL_WINDOW = 900
LOCK_SECONDS = 300
MAX_NAMES = 10_000                # user names with failed logins that are remembered; anybody can invent new ones
CODE_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"      # no 0/O, 1/I/L: the code is typed by hand
# what an unknown user name is checked against, so that it costs exactly one scrypt run, like a known one
NOBODY = "scrypt$32768$8$1$bGFjLW5vLXN1Y2gtdXNlcg==$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="


def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    n, r, p = 2 ** 15, 8, 1
    dk = hashlib.scrypt(pw.encode(), salt=salt, n=n, r=r, p=p, maxmem=64 * 1024 * 1024, dklen=32)
    return f"scrypt${n}${r}${p}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, dk = stored.split("$")
        if algo != "scrypt":
            return False
        cand = hashlib.scrypt(pw.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
                              maxmem=64 * 1024 * 1024, dklen=32)
        return hmac.compare_digest(cand, base64.b64decode(dk))
    except (ValueError, TypeError):
        return False


def _h(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def password_problem(pw: str) -> str | None:
    if len(pw) < 8:
        return "min_length"
    if len(pw) > 256:
        return "max_length"
    return None


class Busy(Exception):
    """Too many logins are being checked at this moment."""


class PasswordGate:
    """Password checks for somebody who is not logged in. One check takes 32 MiB and a tenth of a second or more by design, so at
    most two run at once, on threads of their own, and only a few wait: a flood of logins must not use up the threads that
    answer everybody else."""

    def __init__(self, at_once: int = 2, waiting: int = 8):
        self.limit, self.count = at_once + waiting, 0
        self.pool = ThreadPoolExecutor(max_workers=at_once, thread_name_prefix="lac-login")

    async def run(self, fn, *args):
        if self.count >= self.limit:
            raise Busy
        self.count += 1
        try:
            return await asyncio.get_running_loop().run_in_executor(self.pool, fn, *args)
        finally:
            self.count -= 1


class AuthStore:
    def __init__(self, db_path: Path, session_hours: int = 12):
        self.db_path = Path(db_path)
        self.code_path = self.db_path.with_name("setup-code")
        self.session_seconds = session_hours * 3600
        self.idle_seconds = 2 * 3600
        self._fails: dict[str, list[float]] = {}
        self._locked: dict[str, float] = {}
        self._tickets: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()
        with self._conn() as c:
            c.executescript(SCHEMA)
        try:
            self.db_path.chmod(0o600)
        except OSError:
            pass

    def _conn(self):
        c = sqlite3.connect(self.db_path, timeout=10)
        c.row_factory = sqlite3.Row
        return c

    # ---------------------------------------------------------------- first set-up
    # Every account of the machine can reach 127.0.0.1, so being first at /api/setup proves nothing. Being able to read a 0600 file
    # of the LAC account does.
    def setup_code(self) -> str | None:
        """The code that /api/setup asks for: made on first use, the same until an administrator exists. None = no set-up is open."""
        if not self.setup_required():
            self._drop_code()
            return None
        code = self._read_code()
        if code is None:
            self._drop_code()             # not LAC's own file (a link, another owner, open to others, empty): never used
            code = "-".join("".join(secrets.choice(CODE_CHARS) for _ in range(4)) for _ in range(3))
            try:
                fd = os.open(self.code_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            except FileExistsError:       # the server and ./run.sh asked at the same moment: the other one's code counts
                time.sleep(0.1)
                return self._read_code()
            with os.fdopen(fd, "w") as f:
                f.write(code + "\n")
        return code

    def _read_code(self) -> str | None:
        try:
            with os.fdopen(os.open(self.code_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)) as f:
                st = os.fstat(f.fileno())
                if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                    return None
                return f.read(100).strip() or None
        except (OSError, ValueError):
            return None

    def _drop_code(self) -> None:
        with contextlib.suppress(FileNotFoundError):
            self.code_path.unlink()

    def setup_code_ok(self, given: str) -> bool:
        """No lock after wrong codes: guessing 31^12 codes is hopeless, and a lock would only let others block the owner."""
        plain = lambda v: "".join(c for c in v.upper() if c.isalnum()).encode()
        want = self.setup_code()
        return bool(want) and hmac.compare_digest(plain(given[:100]), plain(want))

    # ---------------------------------------------------------------- admin account
    def setup_required(self) -> bool:
        with self._conn() as c:
            return c.execute("SELECT COUNT(*) FROM admin").fetchone()[0] == 0

    def create_admin(self, username: str, password: str) -> str | None:
        """The stored hash (create_session wants it), or None when there is an administrator already."""
        pw_hash = hash_password(password)
        with self._conn() as c:
            cursor = c.execute("INSERT INTO admin SELECT ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM admin)",
                               (username, pw_hash, time.time(), time.time()))
        if cursor.rowcount != 1:
            return None
        self._drop_code()
        return pw_hash

    def reset_admin(self, username: str, password: str) -> None:
        pw_hash = hash_password(password)
        with self._conn() as c:
            c.execute("DELETE FROM admin")
            c.execute("DELETE FROM sessions")
            c.execute("INSERT INTO admin VALUES (?, ?, ?, ?)", (username, pw_hash, time.time(), time.time()))
        self._drop_code()

    def set_password(self, username: str, password: str) -> None:
        pw_hash = hash_password(password)
        with self._conn() as c:
            c.execute("UPDATE admin SET pw_hash = ?, updated = ? WHERE username = ?", (pw_hash, time.time(), username))
            c.execute("DELETE FROM sessions WHERE username = ?", (username,))

    def check_password(self, username: str, password: str) -> str | None:
        """The hash that the password matched, or None. create_session takes it: see there."""
        with self._conn() as c:
            row = c.execute("SELECT pw_hash FROM admin WHERE username = ?", (username,)).fetchone()
        stored = row["pw_hash"] if row else NOBODY
        return stored if verify_password(password, stored) and row else None

    # ---------------------------------------------------------------- throttling
    # An attempt counts from the moment it starts: 40 guesses sent together must not all be checked before the first one has failed.
    def attempt(self, key: str) -> int:
        """Start one password check. 0 = go ahead (then call failed(), clear_failures() or withdraw()); otherwise wait that many seconds."""
        now = time.time()
        with self._lock:
            left = self._locked.get(key, 0) - now
            if left > 0:
                return max(1, int(left))
            fails = [t for t in self._fails.pop(key, []) if now - t < FAIL_WINDOW]
            if len(fails) >= MAX_FAILS:         # as many as allowed are being checked right now
                self._fails[key] = fails
                return 1
            self._fails[key] = fails + [now]    # at the end: the names used longest ago come first
            if len(self._fails) > MAX_NAMES:
                self._forget(now)
        return 0

    def _forget(self, now: float) -> None:
        self._locked = {k: t for k, t in self._locked.items() if t > now}
        self._fails = {k: v for k, v in self._fails.items() if now - v[-1] < FAIL_WINDOW}
        while len(self._fails) > MAX_NAMES:
            del self._fails[next(iter(self._fails))]

    def failed(self, key: str) -> int:
        """The attempt was wrong. Returns the seconds of the lock that this starts, or 0."""
        with self._lock:
            if len(self._fails.get(key, [])) < MAX_FAILS:
                return 0
            del self._fails[key]
            now = time.time()
            self._locked = {k: t for k, t in self._locked.items() if t > now}
            self._locked[key] = now + LOCK_SECONDS
            return LOCK_SECONDS

    def withdraw(self, key: str) -> None:
        """The attempt was not checked after all."""
        with self._lock:
            if self._fails.get(key):
                self._fails[key].pop()

    def clear_failures(self, key: str) -> None:
        with self._lock:
            self._fails.pop(key, None)
            self._locked.pop(key, None)

    # ---------------------------------------------------------------- sessions
    def create_session(self, username: str, ip: str, ua: str, pw_hash: str) -> tuple[str, str] | None:
        """pw_hash: what the password was checked against. If the administrator changed the password meanwhile there is no session
        (None): a login that was on its way with the old password must not outlive the change."""
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
        now = time.time()
        with self._conn() as c:
            c.execute("DELETE FROM sessions WHERE expires < ?", (now,))
            made = c.execute("INSERT INTO sessions SELECT ?,?,?,?,?,?,?,? WHERE EXISTS (SELECT 1 FROM admin WHERE username = ? AND pw_hash = ?)",
                             (_h(token), username, csrf, now, now, now + self.session_seconds, ip, ua[:200], username, pw_hash)).rowcount
        return (token, csrf) if made == 1 else None

    def get_session(self, token: str | None, idle: float = 0) -> dict | None:
        """idle: seconds since a person last used what asks. A page that refreshes itself keeps asking on an unattended screen, so a
        session lives from the last use and not from the last question."""
        if not token:
            return None
        now = time.time()
        with self._conn() as c:
            row = c.execute("SELECT * FROM sessions WHERE token_hash = ?", (_h(token),)).fetchone()
            if not row:
                return None
            if row["expires"] < now or now - row["last_seen"] > self.idle_seconds:
                c.execute("DELETE FROM sessions WHERE token_hash = ?", (_h(token),))
                return None
            used = now - max(idle, 0)
            if used - row["last_seen"] > 30:
                c.execute("UPDATE sessions SET last_seen = ? WHERE token_hash = ? AND last_seen < ?", (used, _h(token), used))
        return dict(row)

    def delete_all_sessions(self) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM sessions")

    def delete_session(self, token: str | None) -> None:
        if token:
            with self._conn() as c:
                c.execute("DELETE FROM sessions WHERE token_hash = ?", (_h(token),))

    # ---------------------------------------------------------------- terminal tickets
    def issue_ticket(self, session_token: str) -> str:
        t = secrets.token_urlsafe(24)
        with self._lock:
            now = time.time()
            self._tickets = {k: v for k, v in self._tickets.items() if v[1] > now}
            self._tickets[t] = (_h(session_token), now + 60)
        return t

    def redeem_ticket(self, ticket: str, session_token: str) -> bool:
        with self._lock:
            v = self._tickets.pop(ticket, None)
        return bool(v and v[1] > time.time() and hmac.compare_digest(v[0], _h(session_token)))
