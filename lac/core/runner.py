"""Action runner: validate → guards → plan → execute (local or helper) → verify → audit.

The same step executor (execute_steps / run_checks) is used inside the root helper,
so what the GUI previews is exactly what runs.
"""
from __future__ import annotations

import hashlib
import re
import dataclasses
import time
from pathlib import Path

from . import registry as R
from . import validators as V
from .models import ActionResult, CheckResult, ExecResult, join_argv
from .registry import Context, tr
from .remote import RemoteError, ansible_outcome, command_step, is_ansible_step, sudo_refused


def core_version(helper_src: bytes | None = None) -> str:
    """Hash of lac/core sources + the helper entry point. The installed helper reports its own; mismatch = reinstall."""
    h = hashlib.sha256()
    if helper_src is None:   # app side: the project's helper source (the installed helper passes its own file)
        helper_src = (Path(__file__).resolve().parents[1] / "helper" / "lac_helper.py").read_bytes()
    h.update(helper_src)
    root = Path(__file__).resolve().parent
    for p in sorted(root.rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        h.update(str(p.relative_to(root)).encode())
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


class SecretLeak(RuntimeError):
    pass


class Unsupported(Exception):
    pass


UNSUPPORTED_REMOTE = R.T("This action is not available for remote servers yet (local only).",
                         "이 작업은 아직 원격 서버에서 지원되지 않습니다 (로컬 전용).")


MAY_RUN = R.T("LAC has no report about how this ended. It may have been done, or may still be running: check the current state before you repeat it.",
              "이 작업이 어떻게 끝났는지 결과를 받지 못했습니다. 이미 실행됐거나 아직 실행 중일 수 있으니, 다시 실행하기 전에 현재 상태를 확인하세요.")


# On the target. Two timers lead to the restore service "$0.service". "$0.timer" is set before the change and gives it plenty of time
# (SAFE): it is there for a change that is cut off, or a LAC that is killed. "$0-now.timer" is the time for the answer. It is set at the end
# of the change by COUNT, on the server itself, so it runs also when the change has cut the connection.
# None of these scripts has a named variable: Ansible would put values in, and only ansible-core 2.16 or later can be told not to.
# The order matters: systemd forgets the restore service together with its stopped timer, so "start" comes first. And the timer is gone
# by itself once the restore has begun, so a "stop" that finds none, or a restore that is running, means: too late to keep.
SAFE = 600
RESTORE_RAN, RESTORE_FAILED, RESTORE_LOST = "lac-restore-ran", "lac-restore-failed", "lac-restore-lost"
_FAILED = f"""echo {RESTORE_FAILED} "$(systemctl show -p ExecMainStatus --value "$0.service")"; exit 3"""
_GONE = f"""[ -e "/run/$0" ] && echo {RESTORE_RAN} || echo {RESTORE_LOST}; exit 3"""        # /run is empty after a reboot, and so are the timers
KEEP = f"""systemctl stop "$0-now.timer" "$0-now.service" 2>/dev/null
if systemctl stop "$0.timer"; then
  case "$(systemctl is-active "$0.service")" in failed) {_FAILED};; active|activating|deactivating|reloading) echo {RESTORE_RAN}; exit 3;; esac
  rm -f "/run/$0"
else
  [ "$(systemctl is-active "$0.service")" = failed ] && {{ {_FAILED}; }}
  case "$(systemctl is-active "$0.timer")" in inactive|unknown|failed) {_GONE};; *) exit 1;; esac
fi"""
REVERT = f"""systemctl start "$0.service" || exit 1
systemctl stop "$0.timer" || echo "the timer could not be stopped" >&2
systemctl stop "$0-now.timer" 2>/dev/null
timeout 60 sh -c 'while systemctl is-active "$0.service" | grep -qx "active\\|activating\\|deactivating"; do sleep 1; done' "$0"
[ "$(systemctl is-active "$0.service")" = failed ] && {{ {_FAILED}; }}
exit 0"""
ASK = f"""case "$(systemctl is-active "$0.service")" in failed) {_FAILED};; active|activating|deactivating|reloading) exit 0;; esac
case "$(systemctl is-active "$0.timer")" in inactive|unknown|failed) {_GONE};; esac
exit 0"""
# $0 = the unit, $1 = is this the last step, $2 = the time for the answer, $3 = REVERT, then the step itself
COUNT = """systemctl -q is-active "$0.timer" || { echo "the auto-rollback on this server is not waiting any more, so nothing was changed" >&2; exit 75; }
touch "/run/$0" 2>/dev/null
if (shift 3; exec "$@"); then [ "$1" = last ] || exit 0; set -- 0 "$2" "$3"; else set -- "$?" "$2" "$3"; fi
systemd-run -q --unit="$0-now" --on-active="$2" --timer-property=AccuracySec=1s -- sh -c "$3" "$0"
exit "$1"
"""


def restore_state(r: ExecResult) -> str | None:
    """What the target says about its restore: "ran" (it has put the old state back, or is doing it now), "failed", "elsewhere" (the rules
    were changed by somebody else, so nothing was overwritten), "unknown" (it was started again, and its timers are gone), or None."""
    said = ansible_outcome(r.stdout)["msg"]
    if said.startswith(RESTORE_FAILED):
        return "elsewhere" if re.match(rf"{RESTORE_FAILED} 93(?!\d)", said) else "failed"      # Ansible adds its own words without a space
    return "ran" if said.startswith(RESTORE_RAN) else "unknown" if said.startswith(RESTORE_LOST) else None


def short(text: str, limit: int) -> str:
    """Messages are shown whole and stored in the audit log, and parts of them can come from a managed server."""
    return text if len(text) <= limit else text[:limit] + " …"


def assert_no_secret_in_argv(steps, secrets):
    for st in steps:
        for a in st.argv or []:
            for s in secrets:
                if s and s in a:
                    raise SecretLeak("a secret value would appear on a command line; refusing")


def execute_steps(steps, executor, privileged: bool = False, readonly: bool = False) -> tuple[list[ExecResult], bool]:
    """readonly: a step that prints more than LAC keeps fails, because its answer is incomplete. A step that changes something
    is never stopped for what it prints."""
    results, ok = [], True
    for st in steps:
        if st.argv:
            r = executor.run(st.argv, stdin=st.stdin, timeout=st.timeout, env=st.env, cwd=st.cwd,
                             stdin_display=st.stdin_display, **{"keep_running": not readonly, **st.limits})
            r.privileged = privileged
            step_ok = r.returncode in st.ok_codes
        else:
            t0 = time.monotonic()
            try:
                out = st.api() or ""
                rc, err = 0, ""
            except Exception as e:  # noqa: BLE001
                out, rc, err = "", 1, f"{type(e).__name__}: {e}"
            r = ExecResult(kind="api", display=f"[internal API] {st.api_label}", api=st.api_label,
                           returncode=rc, stdout=out, stderr=err,
                           duration_ms=int((time.monotonic() - t0) * 1000))
            step_ok = rc == 0
        if step_ok and r.returncode != 0:
            r.stderr = (r.stderr + f"\n(exit code {r.returncode} accepted)").strip()
        results.append(r)
        if not step_ok:
            ok = False
            if not st.continue_on_fail:
                break
    return results, ok


def run_undo(undo_steps, executor, privileged: bool = False) -> list[ExecResult]:
    """After a failed plan: run the action's undo steps (all of them, even if one fails) and label them."""
    results, _ = execute_steps([dataclasses.replace(st, continue_on_fail=True) for st in undo_steps], executor, privileged)
    for r in results:
        r.display = "[undo] " + r.display
    return results


def run_checks(checks, executor, lang: str, privileged_only: bool | None = None) -> list[CheckResult]:
    out = []
    for c in checks:
        if privileged_only is not None and c.privileged != privileged_only:
            continue
        if c.argv:
            for attempt in range(c.retries + 1):
                r = executor.run(c.argv, timeout=60, cwd=c.cwd, keep_running=True)
                # half an output proves nothing: neither one that was cut nor one that LAC stopped waiting for
                odd = ""
                try:
                    passed = (c.expect(r) and not r.truncated and r.returncode != 124) if c.expect else r.returncode == 0
                except Exception as e:  # noqa: BLE001  (an answer in another form than expected proves nothing either)
                    passed, odd = False, f"\n(this answer could not be read: {type(e).__name__}: {e})"
                if passed or attempt == c.retries:
                    break
                time.sleep(0.5)
            text = (r.stdout + (("\n" + r.stderr) if r.stderr.strip() else "")).strip() + short(odd, 500)
            out.append(CheckResult(tr(c.description, lang), c.display, bool(passed), text, r.returncode))
        else:
            try:
                passed, text = c.api()
            except Exception as e:  # noqa: BLE001
                passed, text = False, f"{type(e).__name__}: {e}"
            out.append(CheckResult(tr(c.description, lang), c.display, bool(passed), text, 0 if passed else 1))
    return out


def evaluate_guards(guards, confirm: bool, confirm_text: str | list | None, seen: list | None = None) -> tuple[str | None, list]:
    """Return (blocking_status, guards). blocking_status: 'deny' | 'confirm' | None
    confirm_text: the word that was typed, or all of them when several warnings ask for one each.
    seen: the ids of the warnings that the answer was given to. None = not compared (the terminal UI, the helper, an auto-rollback)."""
    typed = {str(x).strip() for x in (confirm_text if isinstance(confirm_text, list) else [confirm_text or ""])}
    for g in guards:
        if g.level == "deny":
            return "deny", guards
    need_confirm = any(g.level in ("confirm", "retype") for g in guards)
    if need_confirm and not confirm:
        return "confirm", guards
    for g in guards:
        if g.level == "retype" and g.retype not in typed:
            return "confirm", guards
        if g.level in ("confirm", "retype") and seen is not None and g.id not in seen:
            return "confirm", guards          # the situation has changed since the preview: nobody has agreed to this one
    return None, guards


class Runner:
    def __init__(self, executor, audit=None, app_user: str = "", state_dir: str = "", rollbacks=None, manager=None):
        self.executor = executor
        # remote target: reads/validation/verification go to executor (SSH); Ansible steps run on the manager
        self.remote = getattr(executor, "remote", False)
        self.manager = manager or executor
        self.audit = audit
        self.app_user = app_user
        self.state_dir = state_dir
        self.rollbacks = rollbacks
        R.load_all()

    def ctx(self, lang: str = "en") -> Context:
        return Context(executor=self.executor, app_user=self.executor.user if self.remote else self.app_user,
                       lang=lang, state_dir=self.state_dir)

    def _plan(self, action, args, ctx):
        if not self.remote:
            return action.plan(args, ctx)
        if action.remote:
            return action.remote(args, ctx)
        if action.readonly:     # read-only: the same argv over SSH, with `sudo -n` when root is needed
            steps = action.plan(args, ctx)
            if action.needs_privilege(args, ctx):
                for st in steps:
                    st.argv = ["sudo", "-n", "--", *st.argv] if st.argv else st.argv
            return steps
        raise Unsupported()

    def _checks(self, action, args, ctx) -> list:
        checks = action.verify(args, ctx) if action.verify else []
        if self.remote:     # root-only verification (passwd -S …) runs on the target with sudo -n, never via the local helper
            for c in checks:
                if c.privileged and c.argv and c.argv[0] != "sudo":
                    c.argv = ["sudo", "-n", "--", *c.argv]
        return checks

    def _cli(self, action, args, ctx, steps) -> list[str]:
        """Educational equivalent. Remote: the command LAC would run locally, i.e. what Ansible's module does."""
        if action.cli or not self.remote:
            return action.cli(args) if action.cli else []
        sudo = "sudo " if self._privileged(action, args, ctx, steps) else ""
        # plans that pick their own remote steps would yield ansible command lines here: never shown as the CLI equivalent
        return [sudo + s.display for s in action.plan(args, ctx) if s.argv and not is_ansible_step(s)]

    def _privileged(self, action, args, ctx, steps) -> bool:
        if self.remote:
            return any("--become" in (s.argv or []) or (s.argv or [])[:1] == ["sudo"] for s in steps)
        return action.needs_privilege(args, ctx)

    # ------------------------------------------------------------------ helper status
    def helper_status(self) -> dict:
        if not self.executor.helper_available():
            return {"installed": False, "usable": False, "current": False}
        resp = self.executor.helper({"op": "ping"}, timeout=20)
        if not resp.get("ok"):
            return {"installed": True, "usable": False, "current": False, "detail": resp.get("detail", ""), "error": resp.get("error", "")}
        return {"installed": True, "usable": True, "version": resp.get("version"),
                "current": resp.get("version") == core_version(), "app_version": core_version()}

    # ------------------------------------------------------------------ preview
    def preview(self, action_id: str, raw: dict, lang: str = "en", rollback_seconds: int | None = None) -> dict:
        action = R.get(action_id)
        ctx = self.ctx(lang)
        try:
            args = action.validate(raw, ctx)
            guards = action.all_guards(args, ctx)
            pre = action.precheck(args, ctx) if action.precheck else None
            steps = self._plan(action, args, ctx)
            spec, why = self._way_back(action, args, ctx, lang) if self.remote and action.rollback else (None, "")
            waiting = self.rollbacks.waiting(self._place(), action.area) if self.rollbacks is not None and action.rollback else ""
            if why or waiting:
                return {"ok": False, "field": None, "error": why or self._one_at_a_time(waiting, lang)}
            if spec:     # show the on-target rollback timer that run() arms first
                steps = [self._arm_step(spec, rollback_seconds or 120, tr(action.title, lang), ctx, lang)["step"]] + steps
            assert_no_secret_in_argv(steps, action.secrets(args))
            checks = self._checks(action, args, ctx)
        except V.ValidationError as e:
            if e.field == "sudo" and self.remote:
                return {"ok": False, "field": None, "error": tr(self._no_sudo(), lang)}
            return {"ok": False, "field": e.field, "error": short(e.message, 4000)}
        except Unsupported:
            return {"ok": False, "field": None, "error": tr(UNSUPPORTED_REMOTE, lang)}
        except RemoteError as e:
            return {"ok": False, "field": None, "error": f"{self.executor.target}: {e}"}
        except Exception as e:  # noqa: BLE001  (a server's answer in a form nobody expected)
            return {"ok": False, "field": None, "error": short(tr(R.T(
                f"LAC could not work with what it read ({type(e).__name__}: {e}).", f"읽은 내용을 처리할 수 없습니다 ({type(e).__name__}: {e})."), lang), 1000)}
        return {
            "ok": True, "action": action.id, "title": tr(action.title, lang), "risk": action.risk,
            "privileged": self._privileged(action, args, ctx, steps), "target": self.executor.target,
            "via": ("ssh" if action.readonly else "ansible") if self.remote else "local",   # remote reads run over SSH, changes via Ansible
            "planned": [s.preview(lang) for s in steps],
            "checks": [{"description": tr(c.description, lang), "display": c.display, "privileged": c.privileged} for c in checks],
            "guards": [g.to_dict(lang) for g in guards],
            "cli_equivalent": self._cli(action, args, ctx, steps),
            "no_change": tr(pre, lang) if isinstance(pre, (str, dict)) and not (isinstance(pre, dict) and "status" in pre) else None,
            "args": action.masked(args),
        }

    # ------------------------------------------------------------------ run
    def run(self, action_id: str, raw: dict, lang: str = "en", confirm: bool = False,
            confirm_text: str | list | None = None, actor: str = "", source: str = "web",
            rollback_seconds: int | None = None, seen: list | None = None) -> ActionResult:
        """seen: see evaluate_guards()."""
        t0 = time.monotonic()
        action = R.get(action_id)
        ctx = self.ctx(lang)
        res = ActionResult(action=action.id, status="failed", target=self.executor.target, title=tr(action.title, lang))
        secrets: list[str] = []
        remote_rb = rollback_spec = None
        started = holds = False
        written = None
        try:
            args = action.validate(raw, ctx)
            secrets = action.secrets(args)
            res.args = action.masked(args)
            guards = action.all_guards(args, ctx)
            blocking, guards = evaluate_guards(guards, confirm, confirm_text, seen)
            res.guards = [g.to_dict(lang) for g in guards]
            if blocking == "deny":
                res.status = "failed"
                res.message = "; ".join(g["message"] for g in res.guards if g["level"] == "deny")
                return self._finish(res, action, t0, actor, source, secrets, audit=True)
            if blocking == "confirm":
                res.status = "confirmation_required"
                asked = [g for g in guards if g.level in ("confirm", "retype")]
                res.message = tr(R.T("The situation has changed since the preview: read the warnings below and confirm again. Nothing was done.",
                                     "미리보기 뒤에 상황이 바뀌었습니다. 아래 경고를 읽고 다시 확인하세요. 아직 아무것도 실행하지 않았습니다.")
                                 if confirm and seen and any(g.id not in seen for g in asked) else
                                 R.T("Explicit confirmation required.", "명시적 확인이 필요합니다."), lang)
                return self._finish(res, action, t0, actor, source, secrets, audit=False)
            if action.precheck:
                pre = action.precheck(args, ctx)
                if pre:
                    if isinstance(pre, dict) and "status" in pre:
                        res.status, res.message = pre["status"], tr(pre["message"], lang)
                    else:
                        res.status, res.message = "no_change", tr(pre, lang)
                    return self._finish(res, action, t0, actor, source, secrets, audit=True)
            steps = self._plan(action, args, ctx)
            assert_no_secret_in_argv(steps, secrets)
            res.planned = [s.preview(lang) for s in steps]
            res.cli_equivalent = self._cli(action, args, ctx, steps)
            checks = self._checks(action, args, ctx)
            # the helper builds and runs its own undo for privileged local runs
            undo_steps = action.undo(args, ctx) if action.undo and (self.remote or not action.needs_privilege(args, ctx)) else []
            if not steps:
                res.status, res.message = "no_change", tr(R.T("Nothing to change.", "변경할 내용이 없습니다."), lang)
                return self._finish(res, action, t0, actor, source, secrets, audit=True)
            res.privileged = self._privileged(action, args, ctx, steps)
            if action.rollback and source != "auto-rollback" and (self.remote or rollback_seconds):      # a way back needs none of its own
                if res.privileged and not self.remote and not self._helper_ready(res, lang):      # it may be asked for the present state
                    return self._finish(res, action, t0, actor, source, secrets, audit=True)
                rollback_spec, res.message = self._way_back(action, args, ctx, lang)
                if res.message:
                    return self._finish(res, action, t0, actor, source, secrets, audit=True)
                if rollback_spec and "way_back" in rollback_spec[1]:       # the change itself saves what the way back needs, under this number
                    raw = {**raw, "way_back": rollback_spec[1]["way_back"]}
                    args = action.validate(raw, ctx)
                    steps = self._plan(action, args, ctx)
            if self.rollbacks is not None and action.rollback and source != "auto-rollback":
                waiting = self.rollbacks.begin(self._place(), action.area)
                if waiting is not None:
                    res.message = self._one_at_a_time(waiting, lang)
                    return self._finish(res, action, t0, actor, source, secrets, audit=True)
                holds = True
            if rollback_spec and not self.remote and self.rollbacks is not None:
                written = self.rollbacks.prepare(rollback_spec, rollback_seconds, res.title, actor)
            if self.remote and rollback_spec:
                remote_rb = self._arm_step(rollback_spec, rollback_seconds or 120, res.title, ctx, lang)
                unit, count = remote_rb["unit"], f"{remote_rb['seconds']}s"
                ctx.wrap = lambda argv, last: ["sh", "-c", COUNT, unit, "last" if last else "more", count, REVERT.replace("$", "$$"), *argv]
                steps = [remote_rb["step"]] + self._plan(action, args, ctx)
                res.planned = [s.preview(lang) for s in steps]
                if self.rollbacks is not None:
                    self._record_remote(res, remote_rb, rollback_spec, actor, SAFE + remote_rb["seconds"], hidden=True)
                    written = remote_rb["id"]
            changed = started = True
            if self.remote and action.readonly:
                results, ok = execute_steps(steps, self.executor, readonly=True)
                res.steps = results
                # `sudo -n` refused on the target exits 1 — for nginx -T / apache2ctl -S an accepted "configuration error" code.
                # sudo's own refusal is the only stderr that starts with "sudo:": nothing ran, so nothing is known.
                refused = [r for st, r in zip(steps, results) if (st.argv or [])[:2] == ["sudo", "-n"] and r.returncode == 1
                           and sudo_refused(r.stderr)]
                for r in refused:
                    r.stderr = r.stderr.replace("\n(exit code 1 accepted)", "").strip()
                if refused or (not ok and sudo_refused(results[-1].stderr)):
                    ok = False
                    res.status = "permission_required"
                    res.message = tr(R.T(f"{self.executor.target}: the account '{self.executor.user}' has no passwordless sudo, "
                                         "so this root-only read did not run.",
                                         f"{self.executor.target}: 계정 '{self.executor.user}' 에 비밀번호 없는 sudo 가 없어 "
                                         "root 만 읽을 수 있는 이 조회를 실행하지 않았습니다."), lang)
            elif self.remote:
                ok, changed = self._run_remote(res, steps, lang)
                if not ok and undo_steps:
                    res.steps += run_undo(undo_steps, self.manager)
            elif res.privileged:
                ok = self._run_via_helper(res, action, raw, lang, confirm, confirm_text, allow_outdated=source == "auto-rollback")
                if ok is None:
                    if res.data.get("no_report"):        # it may have run, so the way back is armed as well
                        self._arm_local(res, rollback_spec, rollback_seconds, actor, written)
                    return self._finish(res, action, t0, actor, source, secrets, audit=True)
            else:
                results, ok = execute_steps(steps, self.executor, readonly=action.readonly)
                res.steps = results
                if not ok and undo_steps:
                    res.steps += run_undo(undo_steps, self.executor)
            if not self.remote and any(r.returncode != 127 for r in res.steps if not r.display.startswith("[undo]")):
                # not only after a success: a change that was done halfway, or that broke what the check looks at, needs the way back most.
                # One command alone can do half of its work: `ufw --force enable` with a fault in its files leaves everything blocked
                self._arm_local(res, rollback_spec, rollback_seconds, actor, written)
            # privileged run: helper already ran the privileged checks, the rest run here.
            # local run: every check runs here.
            res.checks += run_checks(checks, self.executor, lang,
                                     privileged_only=False if res.privileged and not self.remote else None) if ok else []
            if not ok:
                if res.status != "permission_required":
                    res.status = "failed"
                last = next((r for r in reversed(res.steps) if not r.display.startswith("[undo]")), None)
                if not (self.remote and res.message):
                    res.message = (last.stderr or last.stdout).strip()[-500:] if last else res.message
            elif res.verified is False:
                res.status = "failed"
                res.message = tr(R.T("Command succeeded but verification failed.", "명령은 성공했지만 검증에 실패했습니다."), lang)
            elif not changed:
                res.status = "no_change"
                res.message = tr(R.T("Ansible reported no change (already in the requested state); verified on the server.",
                                     "Ansible 결과 변경 없음 (이미 요청한 상태) — 서버에서 검증했습니다."), lang)
            else:
                res.status = "success"
            if remote_rb and self._timer_set(res):      # also on failure: a change that cut SSH looks like a failure, and the armed timer is then the only way back
                self._armed_remote(res, remote_rb, rollback_spec, actor)
            if action.result and (res.status == "success" or res.verified is False):   # commands ran, verification failed: show what they found
                res.data.update(action.result(args, ctx, res.steps) or {})
        except V.ValidationError as e:
            if e.field == "sudo" and self.remote:       # _look() in actions/firewall.py
                res.status, res.message = "permission_required", tr(self._no_sudo(), lang)
                return self._finish(res, action, t0, actor, source, secrets, audit=True)
            res.status = "invalid"
            res.message = f"{e.field}: {e.message}"
            res.data["field"] = e.field
            return self._finish(res, action, t0, actor, source, secrets, audit=False)
        except SecretLeak as e:
            res.status, res.message = "failed", str(e)
        except Unsupported:
            res.status, res.message = "unsupported", tr(UNSUPPORTED_REMOTE, lang)
            return self._finish(res, action, t0, actor, source, secrets, audit=False)
        except RemoteError as e:
            res.status, res.message = "failed", f"{self.executor.target}: {e}"
            if e.result not in res.steps:
                res.steps.append(e.result)
            if remote_rb:
                self._armed_remote(res, remote_rb, rollback_spec, actor)
        except Exception as e:  # noqa: BLE001  (a server's answer in a form nobody expected, or a fault in LAC)
            # what was begun is always reported and recorded, with its way back
            why = f"{type(e).__name__}: {e}"
            res.status = "failed"
            res.message = f"{tr(MAY_RUN, lang)} ({why})" if started else tr(R.T(
                f"LAC could not work with what it read, so nothing was done ({why}).", f"읽은 내용을 처리할 수 없어 아무것도 실행하지 않았습니다 ({why})."), lang)
            if remote_rb and started:
                self._armed_remote(res, remote_rb, rollback_spec, actor)
            if written and not self.remote:
                self._arm_local(res, rollback_spec, rollback_seconds, actor, written)
        except BaseException:       # LAC itself is ending: what was written down is found at the next start
            written = None
            raise
        finally:
            if written and "rollback" not in res.data:
                self.rollbacks.drop(written)
            if holds:
                self.rollbacks.end(self._place(), action.area)
        if self.remote:
            res.data["remote"] = {"server": self.executor.target, "address": self.executor.address, "via": "ssh" if action.readonly else "ansible+ssh"}
        return self._finish(res, action, t0, actor, source, secrets, audit=True)

    @staticmethod
    def _way_back(action, args, ctx, lang) -> tuple[tuple[str, dict] | None, str]:
        """(what restores the present state, ""), or (None, why it cannot be restored): found out before the change, not when it is needed."""
        try:
            spec = action.rollback(args, ctx)
            if spec:
                R.get(spec[0]).validate(spec[1], ctx)
            return spec, ""
        except V.ValidationError as e:      # about the value that is there now, not about what was typed: no field to correct
            if e.field == "sudo":
                raise
            return None, tr(R.T(f"Nothing was done: LAC could not put the present setting back by itself ({e.field}: {e.message}). "
                                "Make this change with the system's own tool.",
                                f"아무것도 실행하지 않았습니다. 지금 설정은 LAC 가 자동으로 되돌릴 수 없습니다 ({e.field}: {e.message}). "
                                "이 변경은 시스템 명령으로 직접 하세요."), lang)

    def _place(self) -> str:
        return str(self.executor.server["id"]) if self.remote else "local"

    @staticmethod
    def _one_at_a_time(waiting: str, lang) -> str:
        """Two ways back at once undo each other: the second leads to the state between the two changes, not to the one from before."""
        return tr(R.T(f"Nothing was done: an earlier change waits for your answer ({waiting}). Keep it or undo it first.",
                      f"아무것도 실행하지 않았습니다. 앞서 한 변경({waiting})이 답을 기다리고 있습니다. 먼저 유지하거나 되돌리세요."), lang)

    def _arm_local(self, res, spec, seconds: int | None, actor: str, written: str | None = None) -> None:
        if spec and seconds and self.rollbacks is not None and "rollback" not in res.data:
            res.data["rollback"] = self.rollbacks.arm(spec, seconds, res.title, actor, written)

    def _timer_set(self, res) -> bool:
        """Did the first step set the timer on the server, or may it have? Not when there is no Ansible, or when the server refused it."""
        first = res.steps[0] if res.steps else None
        return first is not None and (first.returncode == 0 or self._no_report(first) or ansible_outcome(first.stdout)["state"] == "unreachable")

    def _armed_remote(self, res, rb: dict, spec, actor: str) -> None:
        if self.rollbacks is not None and "rollback" not in res.data:
            res.data["rollback"] = self._record_remote(res, rb, spec, actor, rb["seconds"])      # from now: the change has just ended

    def _record_remote(self, res, rb: dict, spec, actor: str, seconds: int, hidden: bool = False) -> dict:
        return self.rollbacks.arm_remote(rb["id"], self.executor.server, rb["unit"], seconds, res.title, actor, spec[0], hidden=hidden)

    def _arm_step(self, spec, seconds: int, title: str, ctx, lang) -> dict:
        """On-target auto-rollback: systemd runs the restore command ON THE SERVER unless LAC stops the timers.
        This is the first of the two, set before the change: see SAFE."""
        import secrets
        restore = R.get(spec[0])
        rsteps = restore.plan(restore.validate(spec[1], ctx), ctx)
        if not rsteps or any(not st.argv or st.stdin is not None for st in rsteps):
            raise Unsupported()
        cmd = rsteps[0].argv if len(rsteps) == 1 else ["sh", "-c", " && ".join(join_argv(st.argv) for st in rsteps)]
        cmd = [w.replace("$", "$$") for w in cmd]        # systemd puts variables into the words of a command; $$ is a plain $
        rid = secrets.token_hex(6)
        unit = f"lac-rollback-{rid}"
        argv = ["systemd-run", f"--unit={unit}", f"--on-active={int(seconds) + SAFE}s", "--timer-property=AccuracySec=1s",
                f"--description=LAC auto-rollback: {title}", "--", *cmd]
        step = command_step(ctx, argv, become=True)
        what = tr(restore.title, "en"), tr(restore.title, "ko")
        step.note = R.T(f"Arms the auto-rollback ON {self.executor.target} first ({what[0]}). It runs {seconds}s after the end of the change unless you keep "
                        f"the change, and {seconds + SAFE}s from now if the change is cut off",
                        f"먼저 {self.executor.target} 에 자동 롤백을 예약합니다({what[1]}). 변경이 끝나고 {seconds}초 안에 유지를 누르지 않으면 실행되고, "
                        f"변경이 도중에 끊기면 지금부터 {seconds + SAFE}초 뒤에 실행됩니다")
        return {"id": rid, "unit": unit, "seconds": int(seconds), "step": step}

    def remote_timer(self, unit: str, op: str, lang: str = "en") -> ExecResult:
        """keep (confirm) = stop the target's timers; revert = start the restore service now, and stop the timers so that it does not
        run a second time later; ask = only look how it ended. The exit code is 0 only if that is what happened: "keep" answers RESTORE_RAN when it came too late.
        One command for both parts, because the restore itself may cut the connection."""
        results, _ = execute_steps([command_step(self.ctx(lang), ["sh", "-c", {"confirm": KEEP, "revert": REVERT, "ask": ASK}[op], unit], become=True)], self.manager)
        return results[0]

    def _run_remote(self, res, steps, lang) -> tuple[bool, bool]:
        """Run Ansible steps on the manager. Returns (ok, changed)."""
        if not self.executor.inv.ansible_bin:
            res.message = tr(R.T("ansible-core is not installed on the manager: ./install.sh --with-ansible",
                                 "관리 서버에 ansible-core 가 없습니다: ./install.sh --with-ansible"), lang)
            return False, False
        results, ok = execute_steps(steps, self.manager)
        res.steps = results
        outs = [ansible_outcome(r.stdout) for r in results if is_ansible_step(r)]
        if ok and any(o["state"] is None for o in outs):
            ok = False     # e.g. 'No hosts matched' exits 0 without running anything
        if not ok:
            msgs = " ".join(o["msg"] for o in outs if o["msg"])
            # become failed: "Missing sudo password", or the target's own (possibly translated) "sudo: …" error
            if "Missing sudo password" in msgs or ("sudo:" in msgs and any("--become" in (st.argv or []) for st in steps)):
                res.status = "permission_required"
                res.message = tr(self._no_sudo(), lang)
            elif any(o["state"] == "unreachable" for o in outs):
                res.message = f"{self.executor.target}: unreachable — {msgs}"
            elif any(self._no_report(r) for r in results if is_ansible_step(r)):
                res.message = f"{self.executor.target}: {tr(MAY_RUN, lang)}"
            elif msgs:
                res.message = msgs
        return ok, any(o["changed"] for o in outs)

    def _no_sudo(self) -> dict:
        return R.T(f"{self.executor.target}: the account '{self.executor.user}' has no passwordless sudo, so Ansible cannot become root. Nothing was changed.",
                   f"{self.executor.target}: 계정 '{self.executor.user}' 에 비밀번호 없는 sudo 가 없어 Ansible 이 root 권한을 얻을 수 없습니다. 변경된 것은 없습니다.")

    @staticmethod
    def _no_report(r: ExecResult) -> bool:
        """Ansible was stopped or broke down before it could say what the server did (time, or memory for a very long output)."""
        return r.returncode < 0 or r.returncode == 124 or "MemoryError" in r.stdout[:2000] + r.stderr or "dead state" in r.stderr

    def _helper_ready(self, res, lang, allow_outdated=False) -> bool:
        if not self.executor.helper_available():
            res.status = "permission_required"
            res.message = tr(R.T("Administrator privileges are required, but the LAC privileged helper is not installed. "
                                 "Run: sudo scripts/setup-privileged.sh",
                                 "관리자 권한이 필요하지만 LAC 권한 헬퍼가 설치되지 않았습니다. "
                                 "실행: sudo scripts/setup-privileged.sh"), lang)
            return False
        # An outdated helper runs OLD validation/guard code as root: refuse (an armed auto-rollback still reverts).
        hs = self.helper_status()
        if hs.get("error") in ("helper_unavailable", "helper_error"):
            self._helper_refused(res, lang, hs["detail"])
            return False
        if hs.get("usable") and not hs.get("current") and not allow_outdated:
            res.status = "permission_required"
            res.message = tr(R.T(f"The installed LAC privileged helper ({hs.get('version')}) does not match this LAC version "
                                 f"({hs.get('app_version')}); it would run outdated checks as root. Run: sudo scripts/setup-privileged.sh",
                                 f"설치된 LAC 권한 헬퍼({hs.get('version')})가 현재 LAC 버전({hs.get('app_version')})과 다릅니다. "
                                 "이전 검사 코드를 root 로 실행하게 되므로 거부합니다. 실행: sudo scripts/setup-privileged.sh"), lang)
            return False
        return True

    @staticmethod
    def _helper_refused(res, lang, detail: str) -> None:
        res.status = "permission_required"
        res.message = tr(R.T("The privileged helper could not be used (sudo rule missing?): ",
                             "권한 헬퍼를 사용할 수 없습니다 (sudo 규칙 누락?): "), lang) + detail[-300:]

    def _run_via_helper(self, res, action, raw, lang, confirm, confirm_text, allow_outdated=False):
        if not self._helper_ready(res, lang, allow_outdated):
            return None
        resp = self.executor.helper({"op": "run", "action": action.id, "args": raw, "confirm": confirm,
                                     "confirm_text": confirm_text, "lang": lang})
        if resp.get("error") in ("helper_unavailable", "helper_error") and not action.readonly and not sudo_refused(resp.get("detail", "")) \
                and resp.get("returncode") != 127:
            resp = {**resp, "error": "helper_no_report"}      # it answered a moment ago and was then ended before it could report
        if not resp.get("ok") and resp.get("error") in ("helper_unavailable", "helper_error"):
            self._helper_refused(res, lang, resp.get("detail", ""))
            return None
        if resp.get("error") == "helper_no_report":
            res.message = f"{tr(MAY_RUN, lang)} ({resp.get('detail', '')})"
            res.data["no_report"] = True
            return None
        if resp.get("error"):
            res.status = resp.get("status", "failed")
            res.message = resp.get("error")
            return None
        res.steps = [ExecResult(**{k: v for k, v in s.items() if k in ExecResult.__dataclass_fields__}) for s in resp.get("steps", [])]
        for s in res.steps:
            s.privileged = True
        res.checks = [CheckResult(**{k: v for k, v in c.items() if k in CheckResult.__dataclass_fields__}) for c in resp.get("checks", [])]
        return bool(resp.get("steps_ok"))

    def _finish(self, res, action, t0, actor, source, secrets, audit: bool) -> ActionResult:
        res.duration_ms = int((time.monotonic() - t0) * 1000)
        res.message = short(res.message, 4000)
        if audit and self.audit is not None and not action.readonly:
            res.audit_id = self.audit.record(res, action.area, actor, source, secrets)
        return res

    # ------------------------------------------------------------------ privileged reads
    def read(self, action_id: str, raw: dict | None = None, lang: str = "en") -> ActionResult:
        """Run a read-only action (locally or via helper) without auditing."""
        return self.run(action_id, raw or {}, lang=lang, source="read")
