"""Remote targets (Phase 4). Stdlib only.

SSHExecutor implements the LocalExecutor interface for one registered server: the same queries,
validators, guards and verification Checks then read the *selected* server, over OpenSSH
(LAC's own key, LAC's own known_hosts, strict host key checking, BatchMode).

Changes on a remote server are Ansible ad-hoc module runs (`ansible <server> -m MODULE -a JSON`).
The ansible process runs on the manager; the step shows that exact command. The Linux command a
human would type is shown separately as the educational CLI equivalent (Action.cli).
"""
from __future__ import annotations

import json
import os
import re
import shlex
import time

from .executor import MIB, ExecError, _record, get_executor, listing
from .models import ActionResult, CheckResult, ExecResult, join_argv
from .registry import Step, T, tr


# One answer of a server (stdout + stderr); more is refused as "too_much_output". Parsed lines and JSON need many times their size.
SSH_OUTPUT = 8 * MIB
SSH_LISTING = 64 * MIB             # the few commands that list a whole archive, folder tree or journal: about 800,000 paths
SSH_SMALL = 2 * MIB                # state as JSON (lsblk, findmnt, ip …)
MAX_LINES = 300_000                # of an answer larger than any file LAC reads (2 MB), listings excepted: many short lines cost most
PAGE_LINES = MAX_LINES * 7         # of all answers for one page, and of one listing
MAX_ENTRIES = 200_000              # entries of one folder or archive that LAC keeps: about 2 KiB of memory each
# Ansible keeps the whole answer of a server in its own memory, and its worker goes on doing so after LAC has given up on it.
# The limits apply to every ansible run: what LAC keeps of its report, and the data memory of ansible and its workers.
ANSIBLE_LIMITS = {"max_output": 8 * MIB, "max_memory": 1024 * MIB}


class RemoteError(ExecError):
    """SSH itself failed (not the remote command): unreachable, auth, host key."""

    def __init__(self, kind: str, result: ExecResult):
        super().__init__(f"{kind}: {(result.stderr or '').strip()[-300:]}")
        self.kind, self.result = kind, result


def classify_ssh(r: ExecResult) -> str | None:
    """Exit 255 + an ssh client message = the connection failed; so does the manager's own time limit on the ssh process.
    Anything else is the remote command's own result. A connection that broke is never read as an empty answer."""
    if r.returncode == 124 and (r.stderr or "").rstrip().endswith("s") and "timeout after " in (r.stderr or ""):
        return "timeout"          # connected but no answer in time: shown as "timed out", never as an empty result
    if r.returncode < 0:          # the manager's ssh process was killed by a signal: the remote command gave no answer
        return "ssh_error"
    if r.returncode != 255:
        return None
    e = r.stderr
    if "REMOTE HOST IDENTIFICATION HAS CHANGED" in e:
        return "host_key_changed"
    if "Host key verification failed" in e or "host key is known" in e:
        return "host_key_unknown"
    if "Permission denied" in e or "Too many authentication failures" in e or "no such identity" in e:
        return "auth_failed"
    if any(x in e for x in ("Connection refused", "timed out", "No route to host", "Could not resolve",
                            "Network is unreachable", "Connection reset", "Connection closed by", "kex_exchange",
                            "not responding", "closed by remote host", "Shared connection to", "Broken pipe")):
        return "unreachable"
    if e.lstrip().startswith("ssh:") or "ssh_" in e or "mux_client" in e:
        return "ssh_error"
    return None


_FTYPE = {"d": "dir", "f": "file", "l": "link"}
PATH_MAX = 4096


class Budget:
    """What LAC takes from a server for ONE page, all answers together. The limit of an answer alone does not hold a server back that
    names thousands of files and fills every one of them. Not for actions: what was begun is finished and checked."""

    def __init__(self, size: int = SSH_LISTING, lines: int = PAGE_LINES, commands: int = 5000, seconds: float = 300):
        self.size, self.lines, self.commands, self.end = size, lines, commands, time.monotonic() + seconds

    def begin(self) -> str | None:
        """Why no further command may start."""
        self.commands -= 1
        return "commands" if self.commands < 0 else "time" if time.monotonic() > self.end else "bytes" if self.size <= 0 else None

    def add(self, r: ExecResult, lines: int):
        self.size -= len(r.stdout) + len(r.stderr)
        self.lines -= lines


def too_much(what: str) -> RemoteError:
    return RemoteError("too_much_output", ExecResult(kind="exec", display="", returncode=125, stderr=what))


class SSHExecutor:
    remote = True
    max_output, listing_output, small_output = SSH_OUTPUT, SSH_LISTING, SSH_SMALL
    budget: Budget | None = None

    def __init__(self, server: dict, inventory, local=None):
        self.server, self.inv = server, inventory
        self.local = local or get_executor()
        self.target = server["name"]
        self.user = server["user"]
        self.address = f"{server['user']}@{server['host']}:{server['port']}"

    def ssh_argv(self, tty: bool = False) -> list[str]:
        s = self.server
        return ["ssh", *self.inv.ssh_options(), *(["-tt"] if tty else []), "-p", str(s["port"]), "-l", s["user"], "--", s["host"]]

    # ---------------------------------------------------------------- processes
    def run(self, argv, *, stdin=None, timeout: float = 60, env: dict | None = None, cwd: str | None = None,
            stdin_display: str | None = None, pass_fds: tuple = (), record: bool = True, max_output: int | None = None,
            keep_running: bool = False) -> ExecResult:
        """max_output, keep_running: as in LocalExecutor.run, but an answer that was cut raises RemoteError("too_much_output")
        instead of being returned. With keep_running the beginning is returned, marked `truncated`."""
        if not isinstance(argv, (list, tuple)) or not argv or not all(isinstance(a, str) for a in argv):
            raise ExecError("argv must be a non-empty list of strings")
        if pass_fds:
            raise ExecError("file descriptors cannot be passed to a remote server")
        argv = list(argv)
        if env:
            argv = ["env", *[f"{k}={v}" for k, v in env.items()], *argv]
        cmd = join_argv(argv)     # quoted for the remote login shell
        # same C locale as LocalExecutor (BASE_ENV), so parsed output (stat %F, ss, passwd -S …) is not translated;
        # like the local BASE_ENV it is left out of the displayed command
        real = "env LC_ALL=C.UTF-8 LANG=C.UTF-8 " + cmd
        if cwd:
            cmd, real = f"cd {shlex.quote(cwd)} && {cmd}", f"cd {shlex.quote(cwd)} && {real}"
        s = self.server
        display = join_argv(["ssh", "-p", str(s["port"]), f"{s['user']}@{s['host']}", cmd])
        if record:
            _record(display)
        ssh = self.ssh_argv()
        limits = {"max_output": max_output or self.max_output, "keep_running": keep_running}
        most_lines = MAX_LINES if limits["max_output"] <= self.max_output else PAGE_LINES
        if self.budget:
            if why := self.budget.begin():
                raise too_much(f"this page needs too much from {self.target} ({why}); stopped before: {display[:300]}")
            limits["max_output"] = min(limits["max_output"], self.budget.size)
        r = self.local.run(ssh + [real], stdin=stdin, timeout=timeout, record=False, **limits)
        if r.returncode == -13 and not r.stdout:
            # OpenSSH connection sharing race: the master (ControlPersist) exits as this client attaches, and the client dies
            # of SIGPIPE before anything was asked. Every command run here only reads, so ask again on a connection of its own.
            own = ssh.index("--")          # first -o wins in ssh, so the override goes first
            r = self.local.run([ssh[0], "-o", "ControlPath=none", *ssh[1:own], *ssh[own:], real], stdin=stdin, timeout=timeout,
                               record=False, **limits)
        r.display, r.stdin_display = display, stdin_display
        lines = r.stdout.count("\n")
        many = len(r.stdout) > 2_100_000 and lines > most_lines
        if self.budget:
            self.budget.add(r, lines)
            many |= self.budget.lines < 0
        if many and not r.truncated and not keep_running:
            raise too_much(f"{self.target} answered with too many lines ({lines:,}): {display[:300]}")
        kind = "too_much_output" if r.truncated and not keep_running else classify_ssh(r)
        if kind:
            raise RemoteError(kind, r)
        return r

    def which(self, name: str) -> str | None:
        r = self.run(["sh", "-c", 'command -v "$1"', "sh", name])
        return r.stdout.strip() or None

    def helper_available(self) -> bool:
        return False      # the manager's root helper never acts on another machine

    def helper(self, payload: dict, timeout: float = 900) -> dict:
        return {"ok": False, "error": "helper_unavailable", "detail": "no LAC helper on remote servers"}

    def spawn_pty(self, *a, **kw):
        raise ExecError("use ssh_argv(tty=True) with the local executor")

    # ---------------------------------------------------------------- file API (as remote commands)
    def _fail(self, r: ExecResult, path: str):
        e = r.stderr
        if "No such file" in e:
            raise FileNotFoundError(path)
        if "Permission denied" in e:
            raise PermissionError(path)
        if "Not a directory" in e:
            raise NotADirectoryError(path)
        raise OSError(f"{path}: {e.strip()[-200:]}")

    def read_bytes(self, path: str, max_bytes: int = 2_000_000) -> bytes:
        return self.read_text(path, max_bytes).encode()

    def read_text(self, path: str, max_bytes: int = 2_000_000) -> str:
        r = self.run(["head", "-c", str(max_bytes), "--", path], max_output=max_bytes + 65536)      # + stderr
        if r.returncode:
            self._fail(r, path)
        return r.stdout

    def read_exact(self, path: str, max_bytes: int) -> dict:
        """Editor read on the server itself, as the SSH account: the same reader as locally (textfile.READ_PY)."""
        from . import textfile
        s = self.server
        _record(join_argv(["ssh", "-p", str(s["port"]), f"{s['user']}@{s['host']}", f"python3 -I -c READ_PY {shlex.quote(path)} {max_bytes}"])
                + "   # READ_PY = lac/core/textfile.py: O_NOFOLLOW open, fstat, read")
        return textfile.read_remote(self, path, max_bytes)

    def exists(self, path: str) -> bool:
        return self.run(["stat", "-c", "%i", "--", path]).returncode == 0     # like os.path.lexists

    def realpath(self, path: str) -> str:
        r = self.run(["readlink", "-m", "--", path])     # -m: also for paths that do not exist yet
        real = r.stdout.removesuffix("\n")
        return real if r.returncode == 0 and real.startswith("/") and len(real) <= PATH_MAX else path     # shown and stored in the audit log

    def is_dir(self, path: str) -> bool:
        return self.run(["test", "-d", path]).returncode == 0

    def access(self, path: str, mode: str) -> bool:
        return all(self.run(["test", f"-{c}", path]).returncode == 0 for c in mode)

    _STAT = "%s|%Y|%u|%g|%U|%G|%a|%A|%i|%h|%F|%n"

    def _stat_line(self, line: str) -> dict:
        size, mtime, uid, gid, owner, group, mode, sym, ino, nlink, ftype, path = line.split("|", 11)
        t = {"directory": "dir", "symbolic link": "link"}.get(ftype, "file" if "regular" in ftype else "special")
        return {"path": path, "name": path.rstrip("/").rsplit("/", 1)[-1] or "/", "type": t, "size": int(size),
                "mtime": int(mtime), "uid": int(uid), "gid": int(gid), "owner": owner, "group": group,
                "mode_octal": format(int(mode, 8), "04o"), "mode_symbolic": sym, "inode": int(ino), "nlink": int(nlink)}

    def stat(self, path: str, follow: bool = False) -> dict:
        r = self.run(["stat", *(["-L"] if follow else []), "-c", self._STAT, "--", path])
        if r.returncode:
            self._fail(r, path)
        return self._stat_line(r.stdout.rstrip("\n"))

    def list_dir(self, path: str) -> list[dict]:
        # -H: a folder given as a symbolic link (/bin, /lib on Ubuntu) is listed, not taken as an empty link.
        # The access of the SSH account to each entry comes from the same call (r/w or -), not from one ssh per entry.
        r = self.run(["find", "-H", path, "-mindepth", "1", "-maxdepth", "1", "(", "-readable", "-printf", "r", "-o", "-printf", "-", ")",
                      "(", "-writable", "-printf", "w", "-o", "-printf", "-", ")", "-printf",
                      "|%s|%T@|%U|%G|%u|%g|%m|%M|%i|%n|%y|%Y|%p|%l\\0"], **listing(self))
        if r.returncode and not r.stdout:
            self._fail(r, path)
        if r.stdout.count("\0") > MAX_ENTRIES:
            raise too_much(f"{path}: more than {MAX_ENTRIES:,} entries, too many to show")
        out = []
        for rec in r.stdout.split("\0"):
            if not rec:
                continue
            acc, size, mtime, uid, gid, owner, group, mode, sym, ino, nlink, y, target_y, rest = rec.split("|", 13)
            p, _, link = rest.rpartition("|") if y == "l" else (rest.rsplit("|", 1)[0], "", "")
            d = {"path": p, "name": p.rsplit("/", 1)[-1], "type": _FTYPE.get(y, "special"), "size": int(size),
                 "mtime": int(float(mtime)), "uid": int(uid), "gid": int(gid), "owner": owner, "group": group,
                 "mode_octal": format(int(mode, 8), "04o"), "mode_symbolic": sym, "inode": int(ino), "nlink": int(nlink),
                 "access": {"r": acc[:1] == "r", "w": acc[1:2] == "w"}}
            if y == "l":
                d["link_target"] = link
                d["link_is_dir"] = target_y == "d"
            out.append(d)
        return out

    def disk_usage(self, path: str) -> dict:
        r = self.run(["df", "-B1", "--output=size,used,avail", "--", path])
        size, used, avail = map(int, r.stdout.splitlines()[-1].split())
        return {"total": size, "free": avail, "used": used}

    def uname(self) -> dict:
        n, r, m = self.run(["uname", "-n", "-r", "-m"]).stdout.split()[:3]
        return {"sysname": "Linux", "nodename": n, "release": r, "version": "", "machine": m}

    def loadavg(self) -> tuple:
        return tuple(float(x) for x in self.read_text("/proc/loadavg").split()[:3])


# -------------------------------------------------------------------- Ansible
def _data(value):
    """Module arguments as data only. Ansible templates every string argument on the MANAGER (Jinja2, lookups included),
    and LAC's arguments carry text that comes from the managed server or from a form: file names, a user's crontab, old
    file content, comments. '{{ lookup("pipe", …) }}' in any of them would run a command here, as the LAC account.
    {"__ansible_unsafe": s} is Ansible's JSON form of !unsafe: the string is passed to the module as it is."""
    if isinstance(value, str):
        return {"__ansible_unsafe": value}
    if isinstance(value, dict):
        return {k: _data(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_data(v) for v in value]
    return value


def ansible_step(ctx, module: str, args: dict, become: bool = False, timeout: float = 600) -> Step:
    """One Ansible ad-hoc module run against the selected server (ctx.executor is its SSHExecutor)."""
    ex = ctx.executor
    inv = ex.inv
    argv = [inv.ansible_bin or "ansible", ex.target, "-i", str(inv.inventory_file), "-m", module]
    if args:      # ansible rejects an empty '-a {}' as "extra params"
        argv += ["-a", json.dumps(_data(args), ensure_ascii=False, separators=(", ", ": "))]
    argv += ["--become"] if become else []
    note = T(f"Runs on the manager with ANSIBLE_CONFIG={inv.ansible_cfg}; Ansible connects over SSH to {ex.address}"
             + (" and uses sudo (--become) there." if become else "."),
             f"관리 서버에서 ANSIBLE_CONFIG={inv.ansible_cfg} 로 실행되며, Ansible 이 SSH 로 {ex.address} 에 접속"
             + ("하여 그곳에서 sudo(--become)를 사용합니다." if become else "합니다."))
    return Step(argv, env={"ANSIBLE_CONFIG": str(inv.ansible_cfg)}, timeout=timeout, note=note, limits=ANSIBLE_LIMITS)


# '=> {json}' for most modules; 'rc=N >>' + raw output for command/shell
_ANS_LINE = re.compile(r"^(\S+) \| (SUCCESS|CHANGED|FAILED!?|UNREACHABLE!)(?: \| rc=\d+)? (=>|>>)", re.M)


# sudo's refusals (the SSH command runs with LC_ALL=C.UTF-8). "sudo: X: command not found" or "unable to resolve host"
# also start with "sudo:" but mean something else: they must not read as missing permission.
SUDO_REFUSAL = re.compile(r"^sudo: a (password|terminal) is required|is not in the sudoers file|is not allowed to (execute|run sudo)", re.M)


def sudo_refused(stderr: str) -> bool:
    return bool(SUDO_REFUSAL.search(stderr or ""))


def command_step(ctx, argv: list[str], become: bool = False, stdin: str | None = None) -> Step:
    """ansible.builtin.command with an argv list (no shell) — for tools without an idempotent module (gpasswd, kill).
    stdin travels inside the module arguments, so it must never carry a secret."""
    args = {"argv": argv}
    if any(re.search(r"^~|\$[A-Za-z_{]", x) for x in argv):      # a file can be called '$HOME': Ansible would put the value there
        args["expand_argument_vars"] = False                  # (ansible-core 2.16+; an older one refuses the step)
    if stdin is not None:
        assert stdin, "Ansible passes no stdin for an empty string; the command would wait on an open stdin"
        args |= {"stdin": stdin, "stdin_add_newline": False}
    return ansible_step(ctx, "ansible.builtin.command", args, become=become)


def root_argv(ctx, argv: list[str]) -> list[str]:
    """A root-only read inside an action helper: as-is locally (the helper re-plans as root), `sudo -n` on a remote target."""
    return ["sudo", "-n", "--", *argv] if getattr(ctx.executor, "remote", False) else argv


def same_argv(plan, become=True):
    """Remote plan = the local plan's argv steps, each through ansible.builtin.command (no shell).
    Only for steps without stdin: secrets (LUKS/GPG passphrases) never go into Ansible arguments."""
    def remote(a, ctx):
        steps = plan(a, ctx)
        assert all(st.argv and st.stdin is None for st in steps), "same_argv: API or stdin step"
        b = become(a, ctx) if callable(become) else become
        wrap = getattr(ctx, "wrap", None) or (lambda argv, last: argv)
        return [command_step(ctx, wrap(st.argv, st is steps[-1]), become=b) for st in steps]
    return remote


def ansible_outcome(stdout: str) -> dict:
    """Parse the default (minimal) ad-hoc output: 'host | CHANGED => {json}'."""
    m = _ANS_LINE.search(stdout or "")
    if not m:
        return {"state": None, "changed": False, "msg": ""}
    state = m.group(2).rstrip("!").lower()
    if m.group(3) == ">>":
        return {"state": state, "changed": state == "changed", "msg": stdout[m.end():].strip()[:500], "host": m.group(1)}
    try:
        data, _ = json.JSONDecoder().raw_decode(stdout, m.end() + 1)
    except ValueError:
        data = {}
    return {"state": state, "changed": bool(data.get("changed", state == "changed")),       # no JSON: its end was cut
            # MODULE FAILURE hides the cause (e.g. "sudo: a password is required") in module_stdout/stderr
            "msg": " ".join(str(data[k]).strip() for k in ("msg", "stderr", "module_stderr", "module_stdout")
                            if data.get(k))[:500], "host": m.group(1)}


def is_ansible_step(r: ExecResult) -> bool:
    return bool(r.argv) and r.argv[0].rsplit("/", 1)[-1] == "ansible"


# -------------------------------------------------------------------- connection test & facts
REMOTE_SERVICES = ["ssh.service", "sshd.service", "cron.service", "systemd-journald.service", "rsyslog.service", "ufw.service",
                   "nginx.service", "apache2.service", "tomcat9.service", "tomcat10.service", "mariadb.service", "mysql.service",
                   "named.service", "isc-dhcp-server.service", "chrony.service", "nfs-server.service", "smbd.service",
                   "docker.service", "lac.service"]


def collect_facts(ex) -> dict:
    """Overview of one server from its own /proc and tools (same query code as the local dashboard)."""
    from .queries import system as QS
    s = QS.Sampler(ex)
    s.sample()
    time.sleep(1)
    point = s.sample() or {}
    ifaces = []
    for line in ex.run(["ip", "-br", "addr"]).stdout.splitlines():
        p = line.split()
        if len(p) >= 2 and p[0] != "lo":
            ifaces.append({"name": p[0], "state": p[1], "addrs": p[2:]})
    return {"info": QS.static_info(ex), "uptime": QS.uptime(ex), "memory": QS.meminfo(ex), "disks": QS.disks(ex),
            "load": list(ex.loadavg()), "cpu": point.get("cpu"), "mem_pct": point.get("mem"),
            "services": QS.services_status(ex, REMOTE_SERVICES), "ifaces": ifaces}


STATUS_TEXT = {
    "ok": T("SSH connection and public-key authentication work.", "SSH 연결과 공개키 인증이 정상입니다."),
    "auth_failed": T("The server answered but rejected LAC's key. Install the LAC public key for this account (ssh-copy-id).",
                     "서버는 응답했지만 LAC 키를 거부했습니다. 해당 계정에 LAC 공개키를 등록하세요 (ssh-copy-id)."),
    "unreachable": T("No SSH connection (address, port, firewall or the server is down).",
                     "SSH 연결 불가 (주소, 포트, 방화벽 또는 서버 중지)."),
    "host_key_unknown": T("The host key is not trusted yet. Scan it and compare the fingerprint on the server before trusting.",
                          "호스트 키가 아직 신뢰되지 않았습니다. 스캔 후 서버에서 지문을 비교하고 신뢰하세요."),
    "host_key_changed": T("The host key CHANGED since it was trusted. Possible reinstall or man-in-the-middle: LAC refuses to connect.",
                          "신뢰한 이후 호스트 키가 바뀌었습니다. 재설치 또는 중간자 공격일 수 있어 LAC 는 접속을 거부합니다."),
    "ssh_error": T("SSH failed.", "SSH 오류."),
    "too_much_output": T("The server answered with far more data than the question needs. LAC stopped reading and used none of it.",
                         "서버가 필요한 것보다 훨씬 많은 데이터를 보냈습니다. LAC 는 읽기를 멈췄고 그 응답을 쓰지 않았습니다."),
}


def test_server(inv, server: dict, lang: str = "en", local=None) -> ActionResult:
    """Real connection test: ssh + key auth, remote account, passwordless sudo, Ansible ping, facts."""
    from .executor import trace
    t0 = time.monotonic()
    local = local or get_executor()
    ex = SSHExecutor(server, inv, local)
    res = ActionResult(action="server.test", status="failed", target=server["name"],
                       title=tr(T("Connection test", "연결 테스트"), lang) + f": {server['name']}",
                       args={"server": server["name"], "address": ex.address})
    res.cli_equivalent = [f"ssh -p {server['port']} {server['user']}@{server['host']} id -un",
                          f"ssh -p {server['port']} {server['user']}@{server['host']} sudo -n true",
                          f"ansible {server['name']} -m ansible.builtin.ping"]
    become, ansible, facts, status, odd = "unknown", "unknown", None, "ok", ""
    if not inv.public_key():
        res.status, res.message = "failed", tr(T("LAC has no SSH key yet. Create it on the Servers page first.",
                                                 "LAC SSH 키가 아직 없습니다. 서버 화면에서 먼저 생성하세요."), lang)
        inv.record_check(server["id"], "auth_failed", res.message, become, ansible, None)
        return res
    try:
        r = ex.run(["id", "-un"])
        res.steps.append(r)
        res.checks.append(CheckResult(tr(T("SSH public-key login as the configured account", "설정한 계정으로 SSH 공개키 로그인"), lang),
                                      r.display, r.returncode == 0 and r.stdout.strip() == server["user"], r.stdout.strip(), r.returncode))
        r = ex.run(["sudo", "-n", "true"])
        res.steps.append(r)
        become = "yes" if r.returncode == 0 else "no"
        if inv.ansible_bin:
            st = ansible_step(type("C", (), {"executor": ex})(), "ansible.builtin.ping", {}, timeout=90)
            a = local.run(st.argv, env=st.env, timeout=st.timeout, **st.limits)
            res.steps.append(a)
            o = ansible_outcome(a.stdout)
            ansible = "ok" if a.returncode == 0 and o["state"] == "success" else "failed"
            res.checks.append(CheckResult(tr(T("Ansible ping (module runs with the server's Python)", "Ansible ping (서버의 Python 으로 모듈 실행)"), lang),
                                          a.display, ansible == "ok", (a.stdout + a.stderr).strip()[-1500:], a.returncode))
        else:
            ansible = "missing"
        with trace() as calls:
            facts = collect_facts(ex)
        res.data["facts_source"] = calls
    except RemoteError as e:
        res.steps.append(e.result)
        status = e.kind
    except (ValueError, KeyError, IndexError, TypeError, OSError) as e:
        # an answer that no real server gives (its `df` or /proc text is only parsed here): this server failed, the others go on
        why = f"{type(e).__name__}: {e}"[:200]
        status, facts = "ssh_error", None
        odd = tr(T(f"The answer of this server could not be read ({why}).", f"이 서버의 응답을 해석할 수 없습니다 ({why})."), lang)
    res.duration_ms = int((time.monotonic() - t0) * 1000)
    res.data.update(status=status, become=become, ansible=ansible, facts=facts)
    msg = tr(STATUS_TEXT.get(status, STATUS_TEXT["ssh_error"]), lang)
    if status == "ok":
        msg += " " + tr(T("Passwordless sudo: available." if become == "yes" else
                          "Passwordless sudo: NOT available — read-only and unprivileged actions only.",
                          "비밀번호 없는 sudo: 사용 가능." if become == "yes" else
                          "비밀번호 없는 sudo: 사용 불가 — 조회와 일반 권한 작업만 가능합니다."), lang)
        if ansible != "ok":
            msg += " " + tr(T("Ansible: " + ("not installed on the manager (./install.sh --with-ansible)." if ansible == "missing" else "failed."),
                              "Ansible: " + ("관리 서버에 설치되지 않음 (./install.sh --with-ansible)." if ansible == "missing" else "실패.")), lang)
    res.message = msg
    res.status = "success" if status == "ok" and res.verified is not False else "failed"
    detail = msg if status != "ok" else ""
    if odd:
        res.message = detail = odd
    elif status != "ok" and res.steps:
        detail = (res.steps[-1].stderr or "").strip()[-300:] or msg
    inv.record_check(server["id"], status, detail, become, ansible, facts)
    return res


def secret_file(ctx, a: dict, content: str, tag: str, folder: str = "/root", become: bool = True) -> tuple[list[Step], list[Step], str]:
    """Get a secret to a remote command without any command line or Ansible argument holding it: the manager writes it to
    a 0600 file in its state dir, ansible.builtin.copy (src=path) sends the file over SSH to a 0600 root file on the target.
    become=False, for a command that runs as the SSH account: the file is that account's own; `folder` must be private to it.
    Returns (send_steps, cleanup_steps, remote_path); put cleanup at the end of the plan AND into Action.undo.
    The random name is kept in `a` so plan and undo (built separately) agree on it."""
    import secrets as _s
    name = a.setdefault("_secret_name", f"lac-secret-{tag}-{_s.token_hex(6)}")
    local, remote = os.path.join(ctx.state_dir, name), f"{folder}/{name}"
    owner = {"owner": "root", "group": "root"} if become else {}

    def write():
        os.makedirs(ctx.state_dir, mode=0o700, exist_ok=True)
        fd = os.open(local, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(content)
        return f"wrote {local} (0600, content not shown)"

    def unlink():
        if os.path.exists(local):
            os.unlink(local)
        return f"removed {local}"
    send = [Step(api=write, api_label=f"write the secret to {local} (0600 on the manager, not shown)"),
            ansible_step(ctx, "ansible.builtin.copy", {"src": local, "dest": remote, "mode": "0600", **owner}, become=become)]
    cleanup = [ansible_step(ctx, "ansible.builtin.file", {"path": remote, "state": "absent"}, become=become),
               Step(api=unlink, api_label=f"remove {local}")]
    return send, cleanup, remote
