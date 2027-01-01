"""LAC web application (FastAPI + uvicorn). Routes only orchestrate: every system read goes
through lac.core.queries (executor) and every change through lac.core.runner (registry)."""
from __future__ import annotations

import json
import hmac
import os
import asyncio
import re
import threading
from contextlib import asynccontextmanager
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from ..config import Settings, settings as get_settings
from ..core import cronexpr, guide
from ..core import registry as R
from ..core import validators as V
from ..core.audit import AuditLog
from ..core.executor import MAX_ITEMS, LocalExecutor, trace
from ..core.inventory import ROLES, Inventory, key_to_compare, parse_keyscan
from ..core.models import ActionResult, TooMuch
from ..core import remote as RM
from ..core.queries import accounts as QA
from ..core.queries import files as QF
from ..core.queries import ops as QO
from ..core.queries import topology as QT
from ..core.queries import system as QS
from ..core.rollback import RollbackManager
from ..core.runner import Runner, restore_state
from .auth import AuthStore, Busy, PasswordGate, password_problem
from .bodylimit import BodyLimit
from .compress import SafeGZip
from .fleet import FleetMonitor
from .helperstate import WebRunner, core_version
from .unitcache import UnitFileCache
from .aptcache import AptCache
from . import academy, infra_api, terminal

STATIC = Path(__file__).resolve().parent.parent / "static"
COOKIE = "lac_session"
MOVED_JS = "/ui/js/moved.js"
PREVIEW_SECONDS = 45          # how long one preview may go on asking a managed server
TARGET_HEADER = "x-lac-target"
IDLE_HEADER = "x-lac-idle"          # LAC's page: seconds since somebody last typed, clicked, touched or turned the wheel there
NO_TOKEN = ("/api/session", "/api/login", "/api/setup")        # everything else under /api/ needs the session's token as well
# With a remote target selected, only these API paths may run; they read through ex_for()/runner_for().
# Everything else answers 409 so the manager's own data is never shown as a remote server's.
REMOTE_OK = ("/api/dashboard", "/api/metrics", "/api/services", "/api/logs", "/api/packages", "/api/actions/",
             "/api/users", "/api/groups", "/api/files", "/api/processes", "/api/ports", "/api/cron", "/api/storage",
             "/api/firewall", "/api/network", "/api/infra", "/api/sysconf", "/api/backups", "/api/archive/list", "/api/luks/dump",
             "/api/editor", "/api/discovery", "/api/academy/observe")
TARGET_FREE = ("/api/session", "/api/login", "/api/logout", "/api/setup", "/api/password", "/api/meta", "/api/servers", "/api/fleet",
               "/api/audit", "/api/guide", "/api/security", "/api/rollbacks", "/api/cron/describe", "/api/terminal/ticket",
               "/api/topology")


@dataclass
class State:
    settings: Settings
    executor: LocalExecutor
    audit: AuditLog
    auth: AuthStore
    runner: Runner
    sampler: QS.Sampler
    rollbacks: RollbackManager
    inventory: Inventory


def create_app(s: Settings | None = None) -> FastAPI:
    if os.geteuid() == 0:
        raise RuntimeError("Run LAC as a non-root user.")
    s = s or get_settings()
    ex = LocalExecutor(s.helper_path)
    audit = AuditLog(s.db_path)
    rollbacks = RollbackManager(s.state_dir)
    runner = WebRunner(ex, audit, s.app_user, str(s.state_dir), rollbacks)      # helper ping remembered per installed helper (lac/web/helperstate.py)
    rollbacks.attach(runner)
    inv = Inventory(s.data_dir, s.ansible_bin)
    st = State(s, ex, audit, AuthStore(s.db_path, s.session_hours), runner, QS.Sampler(ex), rollbacks, inv)
    # While LAC is stopped any local account can listen on its port, and an open browser tab then sends it the session cookie.
    # A cookie from before this start is therefore worth nothing: log in again.
    st.auth.delete_all_sessions()
    st.auth.setup_code()              # while there is no administrator: the code that the owner reads from a file (./run.sh setup-code)
    login_gate = PasswordGate()
    remote_samplers: dict = {}
    apt_state = AptCache()            # `apt list --upgradable` (~0.8 s), reused while dpkg status, apt lists and /etc/apt are unchanged
    unit_files = UnitFileCache()      # boot settings of all units, read outside PID 1 and kept while no unit file changes (lac/web/unitcache.py)
    fleet = FleetMonitor(inv, ex, st.sampler, s.db_path)     # read-only overview of all servers; collects only when asked
    @asynccontextmanager
    async def lifespan(_app):
        st.sampler.start()
        # the first page load asks /api/meta for the helper status: remember it now, off the request path (a ping starts a root interpreter)
        threading.Thread(target=lambda: (st.runner.helper_status(cached=True), core_version()), name="lac-warm", daemon=True).start()
        try:
            yield
        finally:
            st.sampler.stop()
            fleet.close()

    app = FastAPI(title="Linux Administration Center", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    # Added BEFORE the `security` middleware below, i.e. inside it: that one hands its answers on as a stream, and gzip can only apply its
    # minimum size to an answer it sees whole (lac/web/compress.py).
    app.add_middleware(SafeGZip)
    app.add_middleware(BodyLimit)
    app.state.lac = st
    allowed_hosts = {f"127.0.0.1:{s.port}", "127.0.0.1", *s.allowed_hosts}

    def session_of(request: Request) -> dict | None:
        """Only a request with the token is use: the cookie alone also comes from an old tab, or from another program on 127.0.0.1.
        Without the header (a script that calls the API) the call itself is use. An odd value is not: it proves nothing."""
        said = request.headers.get(IDLE_HEADER)
        idle = 0 if said is None else int(said) if re.fullmatch(r"[0-9]{1,12}", said) else float("inf")
        sess = st.auth.get_session(request.cookies.get(COOKIE), float("inf"))
        if sess and has_token(request, sess):
            st.auth.get_session(request.cookies.get(COOKIE), idle)
        return sess

    def has_token(request: Request, sess: dict) -> bool:
        return hmac.compare_digest(request.headers.get("x-csrf-token", "").encode(), sess["csrf"].encode())

    @app.middleware("http")
    async def security(request: Request, call_next):
        host = request.headers.get("host", "")
        path = request.url.path
        here = host in allowed_hosts
        if host == f"localhost:{s.port}" and not here and request.method == "GET" and not path.startswith("/api/"):
            # LAC has one address. "localhost" is a name that can stand for more than one, so carry on at 127.0.0.1. A browser keeps the design, language … per address, so the start page takes them along (lac/static/js/moved.js).
            here = path in ("/", MOVED_JS)
            if not here:
                return RedirectResponse(f"http://127.0.0.1:{s.port}/", status_code=307)
        if not here:   # DNS-rebinding protection for a localhost-bound admin tool
            return JSONResponse({"detail": "host not allowed"}, status_code=421)
        target = request.headers.get(TARGET_HEADER, "local") or "local"
        request.state.server, request.state.budget = None, None
        if target != "local" and request.url.path.startswith("/api/") and not request.url.path.startswith(TARGET_FREE):
            if not request.url.path.startswith(REMOTE_OK):
                return JSONResponse({"detail": "target_unsupported"}, status_code=409)
            request.state.server = st.inventory.get(target)
            if not request.state.server:
                return JSONResponse({"detail": "unknown target"}, status_code=404)
            request.state.budget = RM.Budget() if request.method == "GET" else None          # a page, not an action
        if request.url.path.startswith("/api/") and request.url.path not in NO_TOKEN:
            # A browser sends the cookie to every program on 127.0.0.1, whatever its port. The token is what only LAC's own page has
            # (it was in the answer to the login and is kept in that page's storage), so reading needs it as much as changing.
            sess = session_of(request)
            if not sess:
                return JSONResponse({"detail": "login required"}, status_code=401)
            if not has_token(request, sess):
                return JSONResponse({"detail": "csrf"}, status_code=403)
            request.state.session = sess
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                   "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        elif path.endswith((".js", ".css")):       # asked again each time (304 while unchanged): never the scripts of the version before an update
            resp.headers["Cache-Control"] = "no-cache"
        return resp

    # ------------------------------------------------------------------ deps
    def lang_of(request: Request) -> str:
        lang = request.headers.get("x-lac-lang", "en")
        return lang if lang in ("en", "ko") else "en"

    def require(request: Request) -> dict:
        sess = getattr(request.state, "session", None)      # looked up and compared with the token by the middleware above
        if not sess:
            raise HTTPException(401, "login required")
        return sess

    def ssh_for(request: Request):
        """The selected server, or None for this machine. All reads of one page share the page's budget."""
        srv = getattr(request.state, "server", None)
        ex = RM.SSHExecutor(srv, st.inventory, st.executor) if srv else None
        if ex:
            ex.budget = request.state.budget
        return ex

    def ex_for(request: Request):
        return ssh_for(request) or st.executor

    def runner_for(request: Request) -> Runner:
        ex = ssh_for(request)
        if not ex:
            return st.runner
        return Runner(ex, audit, s.app_user, str(s.state_dir), st.rollbacks, manager=st.executor)

    def sampler_for(request: Request):
        srv = getattr(request.state, "server", None)
        if not srv:
            return st.sampler
        key = (srv["id"], srv["updated"])
        if key not in remote_samplers:
            remote_samplers[key] = QS.Sampler(RM.SSHExecutor(srv, st.inventory, st.executor))      # lives longer than this page
        return remote_samplers[key]

    @app.exception_handler(RM.RemoteError)
    async def remote_error(request: Request, exc: RM.RemoteError):
        return JSONResponse({"detail": f"remote:{exc.kind}", "message": str(exc)}, status_code=502)

    @app.exception_handler(TooMuch)
    async def too_much(request: Request, exc: TooMuch):
        return JSONResponse({"detail": "remote:too_much_output", "message": str(exc)}, status_code=502)

    def traced(fn, *a, **kw) -> dict:
        with trace() as calls:
            data = fn(*a, **kw)
        if isinstance(data, dict):
            data["_source"] = calls
            return data
        return {"items": data, "_source": calls}

    # ------------------------------------------------------------------ auth
    @app.get("/api/session")
    def session(request: Request):
        sess = session_of(request)
        if sess and "sec-fetch-mode" in request.headers and "x-lac-page" not in request.headers:
            # A tab that was open during the update from 1.2.4: its scripts send no token, so they would show the sign-in form again and
            # again after a right password. An error makes them say that the server cannot be reached, and the person loads the page anew.
            raise HTTPException(409, "reload the page")
        ok = bool(sess) and has_token(request, sess)       # the cookie alone gets no answer about the session, and never its token
        return {"authenticated": ok, "setup_required": st.auth.setup_required(), "user": sess["username"] if ok else None}

    def _login_response(username, pw_hash, request, response):
        made = st.auth.create_session(username, request.client.host if request.client else "", request.headers.get("user-agent", ""), pw_hash)
        if not made:
            raise HTTPException(401, "invalid credentials")          # the password was changed while this login was on its way
        token, csrf = made
        # behind Tailscale Serve (HTTPS → http://127.0.0.1) the browser talks HTTPS: mark the cookie Secure there.
        # Only local processes can reach the 127.0.0.1 bind, so the header cannot come from the network.
        https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict", path="/", max_age=s.session_hours * 3600,
                            secure=https)
        return {"ok": True, "user": username, "csrf": csrf}

    async def _gated(fn, *args):
        try:
            return await login_gate.run(fn, *args)
        except Busy:
            raise HTTPException(429, "busy") from None

    @app.post("/api/setup")
    async def setup(body: dict, request: Request, response: Response):
        if not st.auth.setup_required():
            raise HTTPException(409, "already set up")
        if not st.auth.setup_code_ok(str(body.get("code", ""))):
            raise HTTPException(403, "setup_code")
        username = str(body.get("username", "")).strip()
        pw = str(body.get("password", ""))
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username):
            raise HTTPException(400, "username: 3-32 letters, digits, . _ -")
        prob = password_problem(pw)
        if prob:
            raise HTTPException(400, f"password: {prob}")
        pw_hash = await _gated(st.auth.create_admin, username, pw)
        if not pw_hash:
            raise HTTPException(409, "already set up")
        return _login_response(username, pw_hash, request, response)

    # async, and the slow check in login_gate: whoever is not logged in never occupies one of the threads that serve the pages
    @app.post("/api/login")
    async def login(body: dict, request: Request, response: Response):
        username = str(body.get("username", ""))[:64]
        key = f"{username}|{request.client.host if request.client else ''}"
        wait = st.auth.attempt(key)
        if wait:
            raise HTTPException(429, f"locked:{wait}")
        try:
            pw_hash = await _gated(st.auth.check_password, username, str(body.get("password", "")))
        except BaseException:
            st.auth.withdraw(key)
            raise
        if not pw_hash:
            lock = st.auth.failed(key)
            await asyncio.sleep(0.4)
            raise HTTPException(429 if lock else 401, f"locked:{lock}" if lock else "invalid credentials")
        st.auth.clear_failures(key)
        return _login_response(username, pw_hash, request, response)

    @app.post("/api/logout")
    def logout(request: Request, response: Response):
        st.auth.delete_session(request.cookies.get(COOKIE))
        terminal.recheck()
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    @app.post("/api/password")
    def change_password(body: dict, sess=Depends(require)):
        key = f"password|{sess['username']}"        # same limit as the login: a borrowed session must not become a password oracle
        wait = st.auth.attempt(key)
        if wait:
            raise HTTPException(429, f"locked:{wait}")
        if not st.auth.check_password(sess["username"], str(body.get("current", ""))):
            lock = st.auth.failed(key)
            raise HTTPException(429 if lock else 403, f"locked:{lock}" if lock else "current password is wrong")
        st.auth.clear_failures(key)
        prob = password_problem(str(body.get("new", "")))
        if prob:
            raise HTTPException(400, f"password: {prob}")
        st.auth.set_password(sess["username"], str(body["new"]))
        terminal.recheck()
        return {"ok": True}

    # ------------------------------------------------------------------ meta & actions
    @app.get("/api/meta")
    def meta(request: Request, fresh: bool = False, actions: bool = False, sess=Depends(require)):
        """Host, helper status and limits. `actions=1` adds the description of every registry action (about 100 KB, not used by the
        web UI: it reads each action through /api/actions/<id>/preview). `fresh=1` asks the helper again instead of the remembered answer."""
        # only the host name and the OS name are shown: not static_info() (it also parses /proc/cpuinfo and starts systemd-detect-virt)
        out = {"host": st.executor.uname()["nodename"], "os": QS.os_release(st.executor).get("PRETTY_NAME", ""), "app_user": s.app_user, "target": st.executor.target,
               "helper": st.runner.helper_status(cached=not fresh), "core_version": core_version(),
               "bind": f"{s.host}:{s.port}", "data_dir": str(s.data_dir), "rollback_seconds": s.rollback_seconds}
        if actions:
            lang = lang_of(request)
            out["actions"] = {a.id: a.describe(lang) for a in R.REGISTRY.values()}
        return out

    @app.post("/api/actions/{action_id}/preview")
    def preview(action_id: str, body: dict, request: Request, sess=Depends(require)):
        if request.state.server:        # it only reads, and the dialog asks for it at every key press: less time than a page
            request.state.budget = RM.Budget(seconds=PREVIEW_SECONDS)
        try:
            out = runner_for(request).preview(action_id, body.get("args") or {}, lang_of(request), rollback_seconds=s.rollback_seconds)
            srv = getattr(request.state, "server", None)      # the machine the dialog names, the manager included
            return {**out, "server": srv["name"] if srv else os.uname().nodename}
        except V.ValidationError as e:
            raise HTTPException(404, e.message)

    @app.post("/api/actions/{action_id}/run")
    def run_action(action_id: str, body: dict, request: Request, sess=Depends(require)):
        try:
            R.get(action_id)
        except V.ValidationError as e:
            raise HTTPException(404, e.message)
        # `seen`: the ids of the warnings in the preview that the dialog showed. A yes counts for those only.
        seen = body.get("seen") if isinstance(body.get("seen"), list) else []
        res = runner_for(request).run(action_id, body.get("args") or {}, lang=lang_of(request), confirm=bool(body.get("confirm")),
                            confirm_text=body.get("confirm_text"), actor=sess["username"], source="web", seen=[str(x) for x in seen],
                            rollback_seconds=s.rollback_seconds if body.get("rollback", True) else None)
        return res.to_dict()

    @app.get("/api/rollbacks")
    def rollbacks_list(sess=Depends(require)):
        for item in st.rollbacks.overdue():
            if time.monotonic() > asked.get(item["id"], 0):
                asked[item["id"]] = time.monotonic() + 15           # the page asks every second until it knows
                threading.Thread(target=_ask, args=(item["id"],), name="lac-way-back", daemon=True).start()
        return {"pending": st.rollbacks.pending(), "history": st.rollbacks.history[-20:]}

    asked: dict[str, float] = {}

    def _ask(rid: str) -> None:
        try:
            _remote_rollback(rid, "ask")
        except HTTPException:           # the server is not registered any more
            st.rollbacks.forget(rid, "unknown")

    def _remote_rollback(rid: str, op: str):
        item = st.rollbacks.get(rid)
        if not item or not item.get("remote"):
            return None
        srv = st.inventory.get(item["remote"]["id"])
        if not srv:
            raise HTTPException(404, "unknown target")
        run = Runner(RM.SSHExecutor(srv, st.inventory, st.executor), audit, s.app_user, str(s.state_dir), None, manager=st.executor)
        r = run.remote_timer(item["unit"], op)
        ok, ran = r.returncode == 0, restore_state(r)
        if ran == "ran" and time.time() < item["deadline"] - 10:
            ran = "unknown"           # its timer is gone before its time (the server was started again?): nobody can say what was put back
        if ran or (ok and op != "ask"):
            st.rollbacks.forget(rid, {"ran": "fired_on_target", "failed": "failed_on_target"}.get(ran, ran) if ran
                                else "kept" if op == "confirm" else "reverted_on_target")
        return {"ok": ok, "late": ran == "ran", "state": {"ran": "restored"}.get(ran, ran), "command": r.display,
                "output": (r.stdout + r.stderr)[-500:], "history": st.rollbacks.history[-1:]}

    @app.post("/api/rollbacks/{rid}/confirm")
    def rollback_confirm(rid: str, sess=Depends(require)):
        out = _remote_rollback(rid, "confirm")
        if out is None:
            out = {"ok": True, "late": False} if st.rollbacks.confirm(rid) else st.rollbacks.outcome(rid)
            out["ok"] = out["ok"] or out["state"] == "kept"         # pressed twice, or in a second tab
        return out

    @app.post("/api/rollbacks/{rid}/revert")
    def rollback_revert(rid: str, sess=Depends(require)):
        if st.rollbacks.get(rid) is None:           # it has run by itself, or was answered elsewhere
            return st.rollbacks.outcome(rid)
        out = _remote_rollback(rid, "revert")
        if out is None:
            ok = st.rollbacks.rollback_now(rid)
            out = {**st.rollbacks.outcome(rid), "ok": ok, "late": False}
        return out

    # ------------------------------------------------------------------ dashboard
    @app.get("/api/dashboard")
    def dashboard(request: Request, sess=Depends(require)):
        ex, smp = ex_for(request), sampler_for(request)
        def q():
            if ex is not st.executor and not smp.snapshot():
                smp.sample()          # remote: no background thread; two samples 1 s apart give the first point
                time.sleep(1)
                smp.sample()
            return QS.dashboard(ex, smp)
        return traced(q)

    @app.get("/api/metrics")
    def metrics(request: Request, sess=Depends(require)):
        ex, smp = ex_for(request), sampler_for(request)
        if ex is not st.executor:
            smp.sample()              # remote: sampled on each poll (the page polls every 2 s)
        h = smp.snapshot()
        # now: the manager's clock, so the page judges a sample's age without the browser's own (possibly wrong) clock
        return {"latest": h[-1] if h else None, "memory": QS.meminfo(ex), "load": ex.loadavg(), "uptime": QS.uptime(ex), "now": time.time()}

    # ------------------------------------------------------------------ fleet overview (all servers, read-only)
    @app.get("/api/fleet")
    def fleet_view(sess=Depends(require)):
        return fleet.snapshot()

    @app.post("/api/fleet/refresh")
    def fleet_refresh(sess=Depends(require)):
        return fleet.snapshot(force=True)

    # ------------------------------------------------------------------ users & groups
    def _lock_status(runner, lang):
        r = runner.read("user.status_all", {}, lang)
        if r.status == "success" and r.steps:
            return QA.parse_passwd_status(r.steps[0].stdout)
        return None

    @app.get("/api/users/{name}/keys")
    def user_keys(name: str, request: Request, sess=Depends(require)):
        """~NAME/.ssh/authorized_keys (root read) parsed into type / SHA256 fingerprint / comment / added by LAC."""
        from ..core.actions import sshkeys as SK
        r = runner_for(request).read("sshkey.read", {"user": name}, lang_of(request))
        text = r.steps[0].stdout if r.steps and r.status == "success" else ""
        return {"status": r.status, "message": r.message, "keys": SK.parse(text), "exists": bool(r.steps and r.steps[0].returncode == 0),
                "_source": [st_.display for st_ in r.steps]}

    @app.get("/api/users/{name}/sudo")
    def user_sudo(name: str, request: Request, sess=Depends(require)):
        """sudo -l -U NAME (root: helper locally, sudo -n remotely) + whether LAC wrote /etc/sudoers.d/lac-user-NAME."""
        from ..core.actions import sudo as SU
        ex = ex_for(request)
        with trace() as calls:
            lac = name in SU.lac_files(ex)
        r = runner_for(request).read("sudo.read", {"user": name}, lang_of(request))
        calls += [st_.display for st_ in r.steps]
        out = r.steps[0].stdout if r.steps and r.status == "success" else ""
        return {"status": r.status, "message": r.message, "output": out.strip(), "lac_file": lac, "path": SU.path(name), "_source": calls}

    @app.get("/api/users")
    def users(request: Request, sess=Depends(require)):
        ex = ex_for(request)
        def q():
            data = QA.list_users(ex, _lock_status(runner_for(request), lang_of(request)))
            data["shells"] = QA.shells(ex)
            data["groups"] = [g["name"] for g in QA.group_entries(ex)]
            return data
        return traced(q)

    @app.get("/api/groups")
    def groups(request: Request, sess=Depends(require)):
        ex = ex_for(request)
        def q():
            data = QA.list_groups(ex)
            data["users"] = [{"name": u["name"], "uid": u["uid"]} for u in QA.passwd_entries(ex)]
            return data
        return traced(q)

    # ------------------------------------------------------------------ files
    def _who(request):
        """(executor, account whose access is evaluated, its groups): the LAC user locally, the SSH account remotely."""
        ex = ex_for(request)
        user = ex.user if getattr(ex, "remote", False) else s.app_user
        return ex, user, set(ex.run(["id", "-nG", user]).stdout.split())

    @app.get("/api/files")
    def files(request: Request, path: str = "", hidden: bool = True, sess=Depends(require)):
        ex, user, groups_ = _who(request)
        if not path:
            u = QA.user(ex, user)
            path = u["home"] if u else "/"
        try:
            path = V.abs_path(path)
            out = traced(QF.listing, ex, path, user, groups_, hidden)
            srv = getattr(request.state, "server", None)   # which machine this listing is from: the explorer shows it next to the path
            out["server"] = {"name": srv["name"] if srv else os.uname().nodename, "remote": bool(srv)}
            return out
        except V.ValidationError as e:
            raise HTTPException(400, e.message)
        except FileNotFoundError:
            raise HTTPException(404, "not_found")
        except NotADirectoryError:
            raise HTTPException(400, "not_a_directory")
        except PermissionError:
            raise HTTPException(403, "permission_denied")

    @app.get("/api/files/detail")
    def file_detail(path: str, request: Request, sess=Depends(require)):
        ex, user, groups_ = _who(request)
        try:
            return traced(QF.detail, ex, V.abs_path(path), user, groups_)
        except (FileNotFoundError, V.ValidationError):
            raise HTTPException(404, "not_found")
        except PermissionError:
            raise HTTPException(403, "permission_denied")

    # ------------------------------------------------------------------ configuration / text editor (v1.1)
    def _editor_deny() -> tuple:
        """LAC's own data, configuration and installation are never opened by the editor (both this instance's and the
        default locations)."""
        home = Path.home()
        cfg = Path(os.environ.get("LAC_CONFIG", home / ".config/lac/config.json"))
        return tuple(str(p) for p in {s.data_dir, cfg, home / ".local/share/lac", home / ".config/lac", STATIC.parent.parent})

    @app.post("/api/editor/watch")
    def editor_watch(body: dict, request: Request, sess=Depends(require)):
        """Same reader and policy. Return a small change signal, never the contents or a helper call."""
        from ..core import textfile as TF
        request.state.budget = RM.Budget(seconds=12) if request.state.server else None
        ex = ex_for(request)
        try:
            path = V.abs_path(body.get("path"))
        except V.ValidationError as e:
            raise HTTPException(400, e.message)
        if TF.classify(path, () if request.state.server else _editor_deny())["level"] == "deny":
            raise HTTPException(403, "protected")
        r = ex.read_exact(path, TF.MAX_BYTES)
        if "data" not in r:
            return {"error": r.get("error") or "unread"}
        return {"version": TF.version(r["stat"], TF.sha256(TF.b64(r["data"]))), "node": r.get("node")}

    @app.get("/api/editor/open")
    def editor_open(path: str, request: Request, sess=Depends(require)):
        """Read one text file on the SELECTED server for the editor (no root: the OS permission of the LAC account locally,
        of the SSH account remotely). Content only for text the policy allows; never for protected files."""
        from ..core import textfile as TF
        from ..core.actions import editor as ED
        from ..core.actions import infra as IN
        ex = ex_for(request)
        remote = bool(getattr(ex, "remote", False))
        srv = getattr(request.state, "server", None)
        try:
            path = V.abs_path(path)
        except V.ValidationError as e:
            raise HTTPException(400, e.message)
        pol = TF.classify(path, () if remote else _editor_deny())
        with trace() as calls:
            r = {"error": "protected"} if pol["level"] == "deny" else ex.read_exact(path, TF.MAX_BYTES)
        out = {"target": srv["id"] if srv else "local", "server": srv["name"] if srv else os.uname().nodename,
               "address": ex.address if remote else None, "remote": remote, "node": r.get("node"), "path": path, "policy": pol,
               "error": r.get("error"), "stat": r.get("stat"), "xattrs": r.get("xattrs", []), "max_bytes": TF.MAX_BYTES,
               "mode": TF.syntax_mode(path, pol.get("mode")), "pre_check": TF.pre_check_kind(path), "_source": calls}
        if r.get("error") == "symlink":
            tgt = r.get("link_target") or ""
            out["link"] = {"at": r.get("at"), "target": tgt, "real": os.path.normpath(tgt if tgt.startswith("/")
                                                                                       else os.path.join(os.path.dirname(r.get("at") or path), tgt))}
        if r.get("error") in ("remote_reader", "os_error"):
            out["detail"] = r.get("detail")
        if "data" in r:
            data = TF.b64(r.pop("data"))
            dec = TF.decode(data)
            out.update(sha256=TF.sha256(data), version=TF.version(r["stat"], TF.sha256(data)))
            if dec["ok"]:
                out.update(content=dec["text"], bom=dec["bom"], eol=dec["eol"], final_newline=dec["final_newline"], lines=dec["lines"],
                           encoding="UTF-8" + (" (BOM)" if dec["bom"] else ""))
            else:
                out["error"] = dec["error"]
        me = ex.user if remote else s.app_user
        mode, reason = ED.access({**r, "error": out["error"]}, pol, me, remote, (srv or {}).get("become", "unknown"))
        if mode in ("direct", "helper", "remote", "remote_sudo") and out.get("eol") == "mixed":
            mode, reason = "read_only", "mixed_eol"
        out["access"] = {"mode": mode, "reason": reason, "account": me}
        if mode == "helper":
            out["access"]["helper"] = st.runner.helper_status()
        svc = pol.get("service")
        if svc in IN.CATALOG:
            title, _pk, units, confs, chk, ports = IN.CATALOG[svc]
            us = [u + ".service" for u in units]
            parses = chk and svc in IN.PARSES_CONFIG
            out["service"] = {"id": svc, "title": title, "units": us, "check": " ".join(chk) if parses else None,
                              "check_action": svc if parses else None, "can_reload": _can_reload(ex, us)}
        elif svc == "systemd":
            out["service"] = {"id": "systemd", "title": "systemd unit", "units": [os.path.basename(path)], "check": None, "daemon_reload": True}
        return out

    def _can_reload(ex, units) -> dict:
        """systemctl show -p CanReload per unit: True / False, or None when it was not read (never a guess)."""
        out = {}
        for u in units:
            try:
                r = ex.run(["systemctl", "show", "-p", "CanReload", "--value", "--", u])
                v = r.stdout.strip() if r.returncode == 0 else ""
            except (OSError, RuntimeError):
                v = ""
            out[u] = True if v == "yes" else False if v == "no" else None
        return out

    @app.post("/api/editor/check")
    def editor_check(body: dict, request: Request, sess=Depends(require)):
        """Pre-save check of the EDITED TEXT (a candidate, not the active configuration): JSON/YAML parsers in LAC, systemd unit
        files with systemd-analyze verify on a private temporary copy (local only). Program checks of the active configuration
        (nginx -t, sshd -t …) run after saving through the infra.check action."""
        from ..core import textfile as TF
        try:
            path = V.abs_path(str(body.get("path", "")))
        except V.ValidationError as e:
            raise HTTPException(400, e.message)
        text = body.get("content")
        if not isinstance(text, str) or "\x00" in text or len(text.encode()) > TF.MAX_BYTES:
            raise HTTPException(400, "content")
        kind = TF.pre_check_kind(path)
        res = {"kind": kind, "scope": "candidate", "ok": None, "output": "", "command": None}
        if kind == "json":
            res["command"] = "python3 -c 'import json,sys; json.load(sys.stdin)'  (LAC's parser, on the edited text)"
            try:
                json.loads(text)
                res.update(ok=True, output="valid JSON")
            except ValueError as e:
                res.update(ok=False, output=str(e))
        elif kind == "yaml":
            import yaml
            res["command"] = "python3 -c 'import yaml,sys; list(yaml.safe_load_all(sys.stdin))'  (PyYAML safe loader, on the edited text)"
            try:
                docs = list(yaml.safe_load_all(text))
                res.update(ok=True, output=f"valid YAML ({len(docs)} document{'s' if len(docs) != 1 else ''})")
            except yaml.YAMLError as e:
                res.update(ok=False, output=str(e)[:800])
        elif kind == "systemd":
            if getattr(ex_for(request), "remote", False):
                res.update(ok=None, output="not run for remote servers (systemd-analyze verify of a candidate is local only)")
            else:
                import shutil
                import tempfile
                d = tempfile.mkdtemp(prefix="editor-check-", dir=str(s.state_dir))     # 0700
                f = os.path.join(d, os.path.basename(path))
                try:
                    fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                    with os.fdopen(fd, "w") as fh:
                        fh.write(text)
                    r = st.executor.run(["systemd-analyze", "verify", f], timeout=30)
                    res.update(ok=r.returncode == 0, output=(r.stdout + r.stderr).replace(d + "/", "").strip()[-1500:] or "no problems reported",
                               command=f"systemd-analyze verify <private copy>/{os.path.basename(path)}")
                finally:
                    shutil.rmtree(d, ignore_errors=True)
        return res

    @app.get("/api/archive/list")
    def archive_list(path: str, request: Request, sess=Depends(require)):
        from ..core import archive_api as A
        from ..core.actions import archive as AR
        ex = ex_for(request)
        if getattr(ex, "remote", False):
            try:
                ms = AR.members(ex, V.abs_path(path))
                return {"path": path, "format": A.detect(path), "encrypted": any(m["encrypted"] for m in ms), "members": ms,
                        "aes": None, "_source": [f"python3 -c LIST_PY {path}  (zipfile/tarfile on {ex.target})"]}
            except V.ValidationError as e:
                return {"path": path, "format": A.detect(path), "encrypted": False, "members": [], "error": e.message}
        try:
            p = V.abs_path(path)
            enc = A.is_encrypted(p)
            return {"path": p, "format": A.detect(p), "encrypted": enc, "members": A.list_members(p),
                    "aes": A.zip_aes_report(p)[1] if A.detect(p) == "zip" and enc else None}
        except Exception as e:  # noqa: BLE001
            return {"path": path, "format": A.detect(path), "encrypted": True, "members": [], "error": str(e)}

    # ------------------------------------------------------------------ network & firewall
    @app.get("/api/network")
    def network(request: Request, sess=Depends(require)):
        return traced(QO.network, ex_for(request))

    @app.get("/api/network/connection/{uuid}")
    def network_conn(uuid: str, request: Request, sess=Depends(require)):
        try:
            V.conn_name(uuid)
        except V.ValidationError:
            raise HTTPException(400, "bad id")
        return traced(QO.connection, ex_for(request), uuid)

    @app.get("/api/network/netplan")
    def netplan(request: Request, sess=Depends(require)):
        r = runner_for(request).read("network.read_netplan", {}, lang_of(request))
        return {"status": r.status, "content": r.steps[0].stdout if r.steps else "", "message": r.message,
                "command": r.steps[0].display if r.steps else ""}

    @app.get("/api/firewall")
    def firewall(request: Request, sess=Depends(require)):
        def q():
            r = runner_for(request).read("firewall.read", {}, lang_of(request))
            data = QO.firewall(ex_for(request), r)
            data["read_status"] = r.status
            data["read_message"] = r.message
            data["read_commands"] = [x.display for x in r.steps]
            return data
        return traced(q)

    # ------------------------------------------------------------------ processes & ports
    @app.get("/api/processes")
    def processes(request: Request, sess=Depends(require)):
        return traced(QO.processes, ex_for(request))

    @app.get("/api/processes/{pid}")
    def process_detail(pid: int, request: Request, sess=Depends(require)):
        if not 0 < pid < 2 ** 22:
            raise HTTPException(400, "pid")
        return traced(QO.process_detail, ex_for(request), pid)

    @app.get("/api/ports")
    def ports(request: Request, sess=Depends(require)):
        def q():
            r = runner_for(request).read("storage.read_ports", {}, lang_of(request))
            return QO.ports(ex_for(request), r)
        return traced(q)

    # ------------------------------------------------------------------ services & logs
    @app.get("/api/services")
    def services(request: Request, defer: bool = False, sess=Depends(require)):
        """Running state (`active`, read on every request) and boot setting (`enabled`) of every service: two different questions, each
        with its own `run` / `boot` = {"state": current | pending | unread, "read_at", "error"}. `defer=1` does not wait when the boot
        settings have to be read (seconds on a slow machine): they are then null and `pending`; ask again without `defer` to wait."""
        ex = unit_files.wrap(ex_for(request), defer)

        def q():
            ex.prepare("service")            # first the slow part, so that the running state below is not older than the page
            items = QO.services(ex)
            for u in items:
                if ex.boot["state"] != "current":
                    u["enabled"] = None      # not read: never "" (= systemd knows no setting for it)
                if ex.run_state["state"] != "current" or not u["load"]:
                    u["active"] = u["sub"] = None
            return {"items": items, "default_target": QO.default_target(ex), "run": ex.run_state, "boot": ex.boot}
        return traced(q)

    @app.post("/api/academy/observe")
    def observe(body: academy.Observation, request: Request, sess=Depends(require)):
        # Filters belong in the body, outside the URL / access log. Same remote read budget as GET.
        srv = request.state.server
        if srv:
            request.state.budget = RM.Budget(seconds=25, commands=32)
        try:
            return academy.observe(ex_for(request), str(srv["id"]) if srv else "local", body, st.audit)
        except ValueError:
            raise HTTPException(400, "invalid observation")

    @app.get("/api/services/{unit}")
    def service_detail(unit: str, request: Request, sess=Depends(require)):
        try:
            unit = V.unit(unit)
        except V.ValidationError as e:
            raise HTTPException(400, e.message)
        ex = ex_for(request)

        def q():
            # UnitFileState of `systemctl show` is what PID 1 remembers since its last reload; is-enabled looks at the files now
            en = ex.run(["systemctl", "is-enabled", unit])
            return {**QO.service_detail(ex, unit), "enabled": en.stdout.strip() or None}
        return traced(q)

    @app.get("/api/logs")
    def logs(request: Request, unit: str = "", priority: str = "", since: str = "", until: str = "", q: str = "", lines: int = 200,
             kernel: bool = False, boot: bool = False, ident: str = "", sess=Depends(require)):
        try:
            unit = V.unit(unit) if unit else None
            if priority and priority not in QO.PRIORITIES:
                raise V.ValidationError("priority", "invalid")
            for name, val in (("since", since), ("until", until)):
                if val and not QO.SINCE_RE.match(val):
                    raise V.ValidationError(name, "use today, yesterday, -1h, -30min, YYYY-MM-DD [HH:MM]")
            if q:
                V.safe_text(q, "q", 200)
            if ident and not re.fullmatch(r"[A-Za-z0-9_.@-]{1,64}", ident):
                raise V.ValidationError("ident", "invalid")
        except V.ValidationError as e:
            raise HTTPException(400, f"{e.field}: {e.message}")
        return traced(QO.journal, ex_for(request), unit, priority or None, since or None, until or None, q or None, lines,
                      kernel, boot, ident or None)

    @app.get("/api/packages/sources")
    def package_sources(request: Request, sess=Depends(require)):
        """APT sources: /etc/apt/sources.list, sources.list.d/*.list (one-line) and *.sources (deb822)."""
        from ..core.queries import aptsrc
        return traced(aptsrc.sources, ex_for(request))

    @app.get("/api/sysconf/sysctl")
    def sysconf_sysctl(request: Request, sess=Depends(require), q: str = "", keys: str = ""):
        """Live kernel parameters (/proc/sys) with every boot-time file that sets them (sysctl.d order); q searches sysctl -a -N.
        keys=a,b reads exactly those parameters (at most 20), for the screens that show a few of them."""
        from ..core.actions import sysconf as SC
        if keys:
            want = [SC.norm(k) for k in keys.split(",") if k.strip()]
            if len(want) > 20 or not all(SC.KEY_RE.fullmatch(k) and ".." not in k for k in want):
                raise HTTPException(400, "bad keys")
            ex = ex_for(request)

            def exact():
                conf = SC.settings(ex)
                return {"rows": [{"key": k, "value": SC.live(ex, k), "boot": [c for c in conf if c["key"] == k]} for k in want],
                        "lac_file": SC.LAC_FILE}
            return traced(exact)
        if q and not SC.KEY_RE.fullmatch(q.replace("/", ".")):
            raise HTTPException(400, "bad query")
        return traced(SC.state, ex_for(request), q.replace("/", "."))

    @app.get("/api/sysconf/time")
    def sysconf_time(request: Request, sess=Depends(require)):
        """timedatectl show + date (local and UTC) + timedatectl list-timezones."""
        from ..core.actions import sysconf as SC
        ex = ex_for(request)
        return traced(lambda: {**SC.tz_state(ex), "zones": SC.zones(ex)})

    @app.get("/api/logs/logins")
    def logs_logins(request: Request, sess=Depends(require), n: int = 100):
        """last (wtmp, readable by all) + lastb (btmp, root: helper locally, sudo -n remotely), parsed; failed logins summed per
        source address and per user."""
        from collections import Counter
        from ..core.actions import logins as LI
        n = max(1, min(n, 1000))
        ex = ex_for(request)
        with trace() as calls:
            ran = ex.run(["last", *LI.ARGS, "-n", str(n)])
            last = LI.parse(ran.stdout)
        r = runner_for(request).read("logins.failed", {"count": n}, lang_of(request))
        calls += [st_.display for st_ in r.steps]
        failed = LI.parse(r.steps[0].stdout) if r.status == "success" and r.steps else {"rows": [], "since": None}
        return {"last": last, "last_status": {"status": "failed" if ran.returncode else "success", "message": ran.stderr.strip()[-300:] or None},
                "failed": failed, "failed_status": {"status": r.status, "message": r.message},
                "by_host": Counter(x["host"] for x in failed["rows"]).most_common(8),
                "by_user": Counter(x["user"] for x in failed["rows"]).most_common(8), "_source": calls}

    @app.get("/api/logs/maint")
    def logs_maint(request: Request, sess=Depends(require)):
        from ..core.actions import logs as LG
        return traced(LG.status, ex_for(request))

    @app.get("/api/logs/files")
    def log_files(request: Request, sess=Depends(require)):
        return traced(QO.log_files, ex_for(request))

    @app.get("/api/logs/file")
    def log_file(path: str, request: Request, lines: int = 300, q: str = "", sess=Depends(require)):
        try:
            p = V.abs_path(path)
            if not p.startswith("/var/log/"):
                raise V.ValidationError("path", "only /var/log")
        except V.ValidationError as e:
            raise HTTPException(400, e.message)
        def read():
            r = ex_for(request).run(["tail", "-n", str(max(1, min(lines, 5000))), "--", p])
            text = r.stdout
            if q:
                text = "\n".join(l for l in text.splitlines() if q.lower() in l.lower())
            return {"path": p, "content": text, "error": r.stderr.strip(), "returncode": r.returncode}
        return traced(read)

    # ------------------------------------------------------------------ packages
    @app.get("/api/packages/installed")
    def pkg_installed(request: Request, sess=Depends(require)):
        return traced(QO.installed_packages, ex_for(request))

    @app.get("/api/packages/search")
    def pkg_search(q: str, request: Request, sess=Depends(require)):
        if not re.fullmatch(r"[A-Za-z0-9+.\-]{2,64}", q):
            raise HTTPException(400, "2-64 chars: letters, digits, + . -")
        return traced(QO.search_packages, ex_for(request), q)

    @app.get("/api/packages/upgradable")
    def pkg_upgradable(request: Request, sess=Depends(require)):
        return traced(QO.upgradable, apt_state.wrap(ex_for(request)))

    @app.get("/api/packages/owner")
    def pkg_owner(path: str, request: Request, sess=Depends(require)):
        if not path.startswith("/") or "\x00" in path or len(path) > 1024:
            raise HTTPException(400, "absolute path")
        return traced(QO.package_owner, ex_for(request), path)

    @app.get("/api/packages/info/{name}")
    def pkg_info(name: str, request: Request, sess=Depends(require)):
        try:
            name = V.package(name)
        except V.ValidationError as e:
            raise HTTPException(400, e.message)
        return traced(QO.package_detail, ex_for(request), name)

    # ------------------------------------------------------------------ scheduler
    @app.get("/api/cron/timers")
    def cron_timers(request: Request, sess=Depends(require)):
        from ..core.actions import timers as TM
        return traced(lambda: {"items": TM.timers(unit_files.wrap(ex_for(request)))})

    @app.get("/api/cron/calendar")
    def cron_calendar(expr: str, request: Request, sess=Depends(require)):
        from ..core.actions import timers as TM
        if len(expr) > 100 or not re.fullmatch(r"[A-Za-z0-9 *:,./~+-]+", expr):
            raise HTTPException(400, "calendar expression")
        return traced(TM.calendar, ex_for(request), expr)

    @app.get("/api/cron/at")
    def cron_at(request: Request, sess=Depends(require)):
        from ..core.actions import scheduler as SC
        ex = ex_for(request)
        return traced(lambda: {"installed": ex.which("at") is not None, "active": ex.run(["systemctl", "is-active", "atd"]).stdout.strip(),
                               "jobs": SC.at_jobs(ex) if ex.which("at") else []})

    @app.get("/api/cron")
    def cron(request: Request, user: str = "", sess=Depends(require)):
        lang = lang_of(request)
        ex = ex_for(request)
        me = ex.user if getattr(ex, "remote", False) else s.app_user
        user = user or me
        try:
            V.name(user, "user")
        except V.ValidationError as e:
            raise HTTPException(400, e.message)
        def q():
            if user == me:
                r = ex.run(["crontab", "-l"])
                text, status, msg = (r.stdout if r.returncode == 0 else ""), "success", ""
            else:
                rr = runner_for(request).read("cron.read", {"user": user}, lang)
                text = rr.steps[0].stdout if rr.steps else ""
                status, msg = rr.status, rr.message
            return {"user": user, "entries": QO.parse_crontab(text, lang), "raw": text, "status": status, "message": msg,
                    "users": [u["name"] for u in QA.passwd_entries(ex)], "me": me}
        return traced(q)

    @app.get("/api/cron/system")
    def cron_system(request: Request, sess=Depends(require)):
        return traced(QO.system_cron, ex_for(request), lang_of(request))

    @app.post("/api/cron/describe")
    def cron_describe(body: dict, request: Request, sess=Depends(require)):
        expr = str(body.get("expr", ""))
        try:
            cronexpr.validate(expr)
            return {"ok": True, "description": cronexpr.describe(expr, lang_of(request)), "next": cronexpr.next_runs(expr, 5)}
        except cronexpr.CronError as e:
            return {"ok": False, "error": str(e)}

    # ------------------------------------------------------------------ storage
    @app.get("/api/storage")
    def storage(request: Request, sess=Depends(require)):
        return traced(QO.storage, ex_for(request))

    @app.get("/api/storage/quota")
    def storage_quota(request: Request, sess=Depends(require)):
        """Disk quota: mounts with their quota options (findmnt) + quotaon -p / repquota per quota mount (root)."""
        from ..core.actions import quota as QT
        ex, lang = ex_for(request), lang_of(request)
        with trace() as calls:
            out = {"installed": ex.which("repquota") is not None, "mounts": QT.mounts(ex), "quota": {}}
            now = ex.run(["date", "+%s"]).stdout.strip()
            out["now"] = int(now) if now.isdigit() else None       # target clock, for grace times
        if out["installed"] and any(m["quota_opts"] for m in out["mounts"]):
            r = runner_for(request).read("quota.read", {}, lang)
            calls += [st_.display for st_ in r.steps]
            if r.status == "success":
                out["quota"] = QT.parse_read(r.steps, out["mounts"])
            else:
                out["error"] = {"status": r.status, "message": r.message}
        out["_source"] = calls
        return out

    @app.get("/api/storage/swap")
    def storage_swap(request: Request, sess=Depends(require)):
        """Swap: swapon --show (kernel), /etc/fstab swap lines (boot), /proc/meminfo, vm.swappiness."""
        from ..core.actions import swap as SW
        with trace() as calls:
            out = SW.state(ex_for(request))
        out["_source"] = calls
        return out

    @app.get("/api/storage/volumes")
    def storage_volumes(request: Request, sess=Depends(require)):
        """RAID (/proc/mdstat, md(4)) + LVM (pvs/vgs/lvs as root: helper locally, sudo -n remotely) + lsblk tree."""
        from ..core.actions import lvm_raid as LR
        ex, lang = ex_for(request), lang_of(request)
        with trace() as calls:
            out = {"raid": LR.mdstat(ex), "mdadm": ex.which("mdadm") is not None, "lvm": {"installed": ex.which("pvs") is not None}}
            uu, conf = LR.md_uuids(ex), LR.conf_uuids(ex)
            for arr in out["raid"]:
                arr["uuid"] = uu.get(arr["path"])
                arr["in_conf"] = bool(arr["uuid"]) and arr["uuid"] in conf
            out["devices"] = QO.storage(ex)["devices"]
            out["candidates"] = LR.candidates(LR.lsblk(ex))
        if out["lvm"]["installed"]:
            r = runner_for(request).read("lvm.read", {}, lang)
            calls += [st_.display for st_ in r.steps]
            if r.status == "success":
                out["lvm"] = LR.parse_lvm(r.steps)
            else:
                out["lvm"] = {"installed": True, "error": r.status, "message": r.message}
        out["_source"] = calls
        return out

    @app.get("/api/luks/dump")
    def luks_dump(device: str, request: Request, sess=Depends(require)):
        r = runner_for(request).read("luks.dump", {"device": device}, lang_of(request))
        return {"status": r.status, "message": r.message, "output": r.steps[0].stdout if r.steps else "",
                "command": r.steps[0].display if r.steps else ""}

    infra_api.register(app, require=require, ex_for=ex_for, runner_for=runner_for, lang_of=lang_of, traced=traced)

    # ------------------------------------------------------------------ backups
    def _plain_manifest(m) -> dict:
        """A .lac.json file is data from disk: only plain values reach the page (an object where a text belongs would be
        taken as element properties by the page's h())."""
        if not isinstance(m, dict):
            raise ValueError("manifest is not an object")
        flat = lambda v: v if isinstance(v, (bool, int, float)) or v is None else str(v)
        lists = ("sources", "paths", "excludes")          # the only fields written as lists (backup.create)
        return {str(k): [str(x) for x in v] if k in lists and isinstance(v, list) else flat(v) for k, v in m.items()}

    @app.get("/api/backups")
    def backups(request: Request, dir: str = "", sess=Depends(require)):
        import json as _json
        ex = ex_for(request)
        u = QA.user(ex, ex.user if getattr(ex, "remote", False) else s.app_user)
        d = V.abs_path(dir) if dir else f"{u['home'] if u else '/tmp'}/LAC-Backups"
        def q():
            items, there, not_read = [], ex.is_dir(d), 0
            if there:
                files = ex.list_dir(d)
                names = {e["path"] for e in files}
                found = sorted((e for e in files if e["name"].endswith(".lac.json")), key=lambda e: e["mtime"], reverse=True)
                if getattr(ex, "remote", False):                   # one ssh command each: the newest, and the page says how many more there are
                    not_read, found = max(0, len(found) - MAX_ITEMS), found[:MAX_ITEMS]
                for e in found:
                    try:
                        m = _plain_manifest(_json.loads(ex.read_text(e["path"])))
                        m["manifest_path"] = e["path"]
                        m["archive_path"] = e["path"][: -len(".lac.json")]
                        m["archive_exists"] = m["archive_path"] in names
                        items.append(m)
                    except (ValueError, OSError):
                        pass
            items.sort(key=lambda m: m.get("created", ""), reverse=True)
            return {"dir": d, "exists": there, "backups": items, "not_read": not_read}
        return traced(q)

    # ------------------------------------------------------------------ audit & guide
    @app.get("/api/audit")
    def audit_list(limit: int = 200, offset: int = 0, area: str = "", status: str = "", q: str = "", target: str = "", sess=Depends(require)):
        """target: "local" or a server id — the history of one server (a service console links here with its own).
        The audit log names a server as it was called when the action ran, so the id is resolved to the present name."""
        if target and target != "local":
            srv = st.inventory.get(target)
            target = srv["name"] if srv else "\0"          # an unknown server has no history; never fall back to everything
        rows = st.audit.query(min(limit, 1000), offset, area or None, status or None, q or None, target=target or None)
        return {"items": rows, "stats": st.audit.stats()}

    @app.get("/api/audit/{audit_id}")
    def audit_get(audit_id: int, sess=Depends(require)):
        row = st.audit.get(audit_id)
        if not row:
            raise HTTPException(404, "not found")
        return row

    @app.get("/api/guide")
    def guide_list(request: Request, sess=Depends(require)):
        return guide.build(lang_of(request))

    @app.get("/api/security")
    def security_assurance(sess=Depends(require)):
        """Security & Trust Center: stored assurance evidence only (read-only; never runs a scanner)."""
        from . import assurance
        return assurance.assurance()

    # ------------------------------------------------------------------ servers (Phase 4 inventory)
    def _server(sid) -> dict:
        srv = st.inventory.get(sid)
        if not srv:
            raise HTTPException(404, "unknown server")
        return srv

    def _audit_inventory(action, title, srv, actor, message="", steps=(), status="success"):
        res = ActionResult(action=action, status=status, target=srv["name"] if srv else "local", title=title,
                           args={k: srv[k] for k in ("name", "host", "port", "user", "role")} if srv else {},
                           message=message, steps=list(steps))
        return st.audit.record(res, "servers", actor, "web", [])

    @app.get("/api/discovery")
    def discovery(request: Request, refresh: bool = False, sess=Depends(require)):
        """Live topology of ONE server (the selected target): what is installed, running and listening there, plus the
        LAC manager itself when the target is this machine. Cached per target for a few seconds; ?refresh=1 re-reads."""
        from ..core.queries import discovery as QD
        srv = getattr(request.state, "server", None)
        key = f"srv:{srv['id']}" if srv else "local"

        def run():
            ex, lang = ex_for(request), lang_of(request)
            node = {"name": srv["name"] if srv else os.uname().nodename, "address": srv["host"] if srv else s.host,
                    "remote": bool(srv), "role": srv.get("role") if srv else None,
                    "status": srv.get("status") if srv else "local", "last_ok_at": srv.get("last_ok_at") if srv else None,
                    "port": srv.get("port") if srv else None}
            try:
                r = runner_for(request).read("infra.sockets", {}, lang)   # root: socket owners (helper / sudo -n)
                ss_root = r.steps[0].stdout if r.status == "success" and r.steps else None
                with trace() as calls:
                    out = QD.discover(ex, ss_root, manager=None if srv else QD.manager_info(s), remote=bool(srv))
                out["_source"] = [x.display for x in r.steps] + calls
                out["owners_note"] = None if ss_root is not None else r.status
            except Exception as e:   # unreachable target, missing tools: say so, never an empty "all fine" picture
                out = {"services": [], "other_listeners": [], "owners_known": False, "manager": None, "remote": bool(srv),
                       "checked_at": time.time(), "error": str(e)[:300], "_source": []}
            out["node"] = node
            return out
        return QD.cached(key, run, refresh)

    @app.get("/api/topology")
    def topology(sess=Depends(require)):
        return QT.configured(st.inventory.list())

    @app.post("/api/topology/check")
    def topology_check(body: dict, sess=Depends(require)):
        """Real TCP connects, each run ON the source machine (manager for Client, SSH for a server)."""
        try:
            ports = {k: V.int_range(v, 1, 65535, f"port {k}") for k, v in (body.get("ports") or {}).items() if k in QT.TIERS and v}
        except V.ValidationError as e:
            raise HTTPException(400, e.message)
        return QT.check(st.inventory.list(), ports,
                        lambda src: st.executor if src == "client" else RM.SSHExecutor(src, st.inventory, st.executor))

    @app.get("/api/servers")
    def servers_list(sess=Depends(require)):
        info = QS.static_info(st.executor)
        return {"items": st.inventory.list(), "roles": ROLES,
                "local": {"name": info["hostname"], "os": info["os"], "user": s.app_user},
                "manager": {"public_key": st.inventory.public_key(), "key_path": str(st.inventory.key_path),
                            "known_hosts": str(st.inventory.known_hosts), "inventory_file": str(st.inventory.inventory_file),
                            "ansible_cfg": str(st.inventory.ansible_cfg), "ansible_bin": st.inventory.ansible_bin}}

    @app.post("/api/servers")
    def servers_add(body: dict, sess=Depends(require)):
        try:
            srv = st.inventory.add(body)
        except V.ValidationError as e:
            raise HTTPException(400, f"{e.field}: {e.message}")
        _audit_inventory("server.add", f"Register server {srv['name']}", srv, sess["username"],
                         "Registered only: not tested and no host key trusted yet.")
        return srv

    @app.post("/api/servers/key")
    def servers_key(request: Request, sess=Depends(require)):
        if st.inventory.public_key():
            return {"status": "no_change", "public_key": st.inventory.public_key()}
        argv = ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", f"lac@{QS.static_info(st.executor)['hostname']}",
                "-f", str(st.inventory.key_path)]
        r = st.executor.run(argv)
        res = ActionResult(action="server.keygen", status="success" if r.ok else "failed", title="Create LAC SSH key",
                           steps=[r], message=r.stderr.strip())
        res.audit_id = st.audit.record(res, "servers", sess["username"], "web", [])
        d = res.to_dict()
        d["public_key"] = st.inventory.public_key()
        return d

    @app.post("/api/servers/test")
    def servers_test_many(body: dict, request: Request, sess=Depends(require)):
        from concurrent.futures import ThreadPoolExecutor
        srvs = [_server(i) for i in (body.get("ids") or [])][:50]
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda x: RM.test_server(st.inventory, x, lang_of(request), st.executor), srvs))
        for r in results:
            r.audit_id = st.audit.record(r, "servers", sess["username"], "web", [])
        return {"results": [r.to_dict() for r in results]}

    @app.post("/api/servers/{sid}/update")
    def servers_update(sid: int, body: dict, sess=Depends(require)):
        _server(sid)
        try:
            srv = st.inventory.update(sid, body)
        except V.ValidationError as e:
            raise HTTPException(400, f"{e.field}: {e.message}")
        _audit_inventory("server.update", f"Update server {srv['name']}", srv, sess["username"])
        return srv

    @app.post("/api/servers/{sid}/delete")
    def servers_delete(sid: int, sess=Depends(require)):
        srv = st.inventory.delete(_server(sid)["id"])
        _audit_inventory("server.delete", f"Remove server {srv['name']}", srv, sess["username"],
                         "Removed from LAC inventory and known_hosts. Nothing was changed on the server itself.")
        return {"ok": True}

    def _scan(srv):
        r = st.executor.run(["ssh-keyscan", "-T", "5", "-p", str(srv["port"]), "--", srv["host"]], timeout=20)
        return r, parse_keyscan(r.stdout)

    @app.post("/api/servers/{sid}/hostkey/scan")
    def servers_scan(sid: int, sess=Depends(require)):
        srv = _server(sid)
        r, keys = _scan(srv)
        trusted = set(srv["host_keys"].splitlines())
        for k in keys:
            k["trusted"] = k["line"] in trusted
        key = key_to_compare(keys)        # only the key that is compared is offered and trusted
        return {"step": r.to_dict(), "keys": [key] if key else [], "changed": bool(trusted) and not any(k["trusted"] for k in keys)}

    @app.post("/api/servers/{sid}/hostkey/trust")
    def servers_trust(sid: int, body: dict, sess=Depends(require)):
        srv = _server(sid)
        want = {str(x) for x in body.get("fingerprints") or []}
        r, keys = _scan(srv)        # re-scan: trust only the key that still matches what the admin compared
        key = key_to_compare(keys)
        lines = [key["line"]] if key and key["fingerprint"] in want else []
        if not want or not lines:
            raise HTTPException(409, "fingerprint_mismatch")
        st.inventory.set_host_keys(srv["id"], lines)
        aid = _audit_inventory("server.trust_hostkey", f"Trust host key of {srv['name']}", srv, sess["username"],
                               "Trusted: " + key["fingerprint"], [r])
        return {"ok": True, "trusted": len(lines), "audit_id": aid}

    @app.post("/api/servers/{sid}/test")
    def servers_test(sid: int, request: Request, sess=Depends(require)):
        res = RM.test_server(st.inventory, _server(sid), lang_of(request), st.executor)
        res.audit_id = st.audit.record(res, "servers", sess["username"], "web", [])
        return res.to_dict()

    # ------------------------------------------------------------------ terminal
    @app.post("/api/terminal/ticket")
    def terminal_ticket(body: dict, request: Request, sess=Depends(require)):
        key = f"terminal|{sess['username']}"
        wait = st.auth.attempt(key)
        if wait:
            raise HTTPException(429, f"locked:{wait}")
        if not st.auth.check_password(sess["username"], str(body.get("password", ""))):
            st.auth.failed(key)
            raise HTTPException(403, "invalid password")
        st.auth.clear_failures(key)
        return {"ticket": st.auth.issue_ticket(request.cookies.get(COOKIE))}

    @app.websocket("/ws/terminal")
    async def ws_terminal(ws: WebSocket):
        token = ws.cookies.get(COOKIE)
        sess = st.auth.get_session(token, float("inf"))         # the cookie alone is not use; the ticket below is
        origin = ws.headers.get("origin", "")
        host = ws.headers.get("host", "")
        if not sess or host not in allowed_hosts or origin not in (f"http://{host}", f"https://{host}"):
            await ws.close(code=4401)
            return
        await ws.accept()
        try:
            ticket = await asyncio.wait_for(ws.receive_text(), timeout=5)
        except WebSocketDisconnect:
            return
        except asyncio.TimeoutError:
            await ws.close(code=4401)
            return
        if not st.auth.redeem_ticket(ticket, token) or not st.auth.get_session(token):
            await ws.close(code=4401)
            return
        info = QA.user(st.executor, s.app_user) or {}
        target = ws.query_params.get("target", "local")
        srv = st.inventory.get(target) if target != "local" else None
        if target != "local" and not srv:
            await ws.close(code=4404)
            return
        await terminal.terminal_session(ws, st, info, sess["username"], RM.SSHExecutor(srv, st.inventory, st.executor) if srv else None)

    # ------------------------------------------------------------------ static SPA
    @app.get("/")
    def index(request: Request):
        if request.headers.get("host") == f"localhost:{s.port}" and f"localhost:{s.port}" not in allowed_hosts:
            return FileResponse(STATIC / "moved.html", headers={"Cache-Control": "no-cache"})
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/moved")
    def moved():
        return FileResponse(STATIC / "moved.html", headers={"Cache-Control": "no-cache"})

    # Not /static: up to 1.2.4 the page was there, without Cache-Control. A tab that was open during the update takes those scripts from its memory
    # even after a reload, and an old script next to a new one cannot sign in.
    @app.get("/academy/{asset}")
    def workbook(asset: str):
        # Same public samples as file://. Never serve tests, reports or paths outside the lesson folder.
        if not re.fullmatch(r"[a-z-]+\.(html|js|css|svg)", asset):
            raise HTTPException(404)
        path = STATIC.parents[1] / "docs" / "education" / asset
        if not path.is_file() or path.is_symlink():
            raise HTTPException(404)
        return FileResponse(path, headers={"Cache-Control": "no-cache"})

    @app.get("/lac/static/img/prompt-96.png")
    def workbook_logo():
        return FileResponse(STATIC / "img" / "prompt-96.png")

    app.mount("/ui", StaticFiles(directory=STATIC), name="static")
    return app


