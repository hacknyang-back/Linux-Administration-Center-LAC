"""Configuration / text file editor: save (file.save_text).

Saving is an ordinary registry action, so it gets validation, guards, preview, the helper re-check, audit and the
GUI-CLI result for free. What is special:
  * `content` is a Param of kind "content": never audited or logged (only size + sha256 are recorded).
  * The write is lac.core.textfile.safe_replace (an internal-API step, marked lac_managed so the helper accepts it):
    version check → backup → temp file + fsync → rename → read back. No shell, no `tee`, no generic root write.
  * Who writes: the LAC account itself for its own files outside the system trees; the root helper ONLY for paths on
    textfile.EDITABLE_SYSTEM (re-checked as root inside the helper); remotely Ansible `copy` (with --become only for
    allow-listed system files). Everything else is refused by a deny guard (read-only in the editor).
  * Saving never reloads or restarts a service: the configuration check and "apply" are separate actions.
"""
from __future__ import annotations

import os
import re
import secrets
import shlex

from .. import policy
from .. import textfile as TF
from .. import validators as V
from ..registry import Action, Check, Guard, Param, Step, T, register
from ..remote import ansible_step

HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,252}$")


def _path(v, ctx):
    return V.abs_path(v, "path")


def _expect(v, ctx):
    if not TF.VERSION_RE.fullmatch(str(v)):
        raise V.ValidationError("expect", "invalid file version (reopen the file)")
    return str(v)


def _host(v, ctx):
    if not HOST_RE.fullmatch(str(v)):
        raise V.ValidationError("host", "invalid host name")
    return str(v)


def _content(v, ctx):
    if len(v.encode()) > TF.MAX_BYTES:
        raise V.ValidationError("content", f"larger than {TF.MAX_BYTES} bytes")
    return v


def state(a: dict, ctx) -> dict:
    """The file as it is now on the target (read once per run/preview and kept in the args)."""
    if "_state" not in a:
        r = ctx.executor.read_exact(a["path"], TF.MAX_BYTES)
        st = {"read": r, "policy": TF.classify(a["path"], policy.lac_own_paths(ctx)), "remote": bool(getattr(ctx.executor, "remote", False))}
        if not r.get("error"):
            data = TF.b64(r["data"])
            st["sha"] = TF.sha256(data)
            st["version"] = TF.version(r["stat"], st["sha"])
            st["decoded"] = TF.decode(data)
            r.pop("data", None)
        a["_state"] = st
    return a["_state"]


def _owner_ok(ctx, s) -> bool:
    """The account that would write (LAC locally, the SSH user remotely) owns the file and may replace it."""
    r = s["read"]
    me = ctx.executor.user if s["remote"] else ctx.app_user
    return r["stat"]["owner"] == me and r.get("writable") and r.get("parent_writable")


def _needs_root(a, ctx) -> bool:
    s = state(a, ctx)
    if s["read"].get("error"):
        return False
    return not (s["policy"]["level"] == "normal" and _owner_ok(ctx, s))


def access(read: dict, policy: dict, me: str, remote: bool, become: str = "unknown") -> tuple[str, str]:
    """What the editor may do with a file it has read: (mode, reason). mode: direct | helper | remote | remote_sudo |
    read_only | none. Mirrors _guards (which stay authoritative when saving)."""
    if policy["level"] == "deny":
        return "none", "protected"
    if read.get("error"):
        return "none", read["error"]
    st = read["stat"]
    if st["nlink"] > 1:
        return "read_only", "hardlinks"
    own = st["owner"] == me and read.get("writable") and read.get("parent_writable")
    if policy["level"] == "system_ro":
        return "read_only", policy["reason"]
    if policy["level"] == "normal":
        if not own:
            return "read_only", "not_owner" if st["owner"] != me else "not_writable"
        return ("remote", "") if remote else ("direct", "")
    if remote and read.get("xattrs"):
        return "read_only", "remote_xattr"
    if remote:
        if own:
            return "remote", ""
        return ("read_only", "no_sudo") if become == "no" else ("remote_sudo", "")
    return "helper", ""


def _guards(a, ctx) -> list[Guard]:
    s, path = state(a, ctx), a["path"]
    r, pol = s["read"], s["policy"]
    deny = lambda en, ko: [Guard("deny", T(en, ko))]      # noqa: E731
    if pol["level"] == "deny":
        return deny(f"{path} is protected (credentials or LAC/system security files): never shown or changed by the editor.",
                    f"{path} 는 보호 대상(자격증명 또는 LAC/시스템 보안 파일)이라 편집기에서 열거나 바꿀 수 없습니다.")
    if r.get("error") == "symlink":
        return deny(f"{r.get('at', path)} is a symbolic link (→ {r.get('link_target')}). Open the real file instead.",
                    f"{r.get('at', path)} 는 심볼릭 링크입니다 (→ {r.get('link_target')}). 실제 파일을 여세요.")
    if r.get("error"):
        return deny(f"{path}: cannot be opened ({r['error']}).", f"{path}: 열 수 없습니다 ({r['error']}).")
    if r.get("node") and a.get("host") and r["node"] != a["host"]:
        return deny(f"The file was opened on {a['host']}, but this target is {r['node']}. Nothing is saved to another machine.",
                    f"파일은 {a['host']} 에서 열었지만 현재 대상은 {r['node']} 입니다. 다른 컴퓨터에는 저장하지 않습니다.")
    d = s["decoded"]
    if not d["ok"]:
        return deny(f"{path} is not editable text ({d['error']}).", f"{path} 는 편집 가능한 텍스트가 아닙니다 ({d['error']}).")
    if d["eol"] == "mixed":
        return deny(f"{path} mixes CRLF and LF line endings; saving would change them. Read-only.",
                    f"{path} 는 CRLF 와 LF 줄바꿈이 섞여 있어 저장하면 바뀌게 됩니다. 읽기 전용입니다.")
    if r["stat"]["nlink"] > 1:
        return deny(f"{path} has {r['stat']['nlink']} hard links; replacing it would split them.",
                    f"{path} 는 하드 링크가 {r['stat']['nlink']} 개라 교체하면 링크가 끊어집니다.")
    if s["remote"] and r.get("xattrs"):
        return deny(f"{path} has extended attributes/ACLs ({', '.join(r['xattrs'])}); a remote save (Ansible copy) would not keep them.",
                    f"{path} 에 확장 속성/ACL({', '.join(r['xattrs'])})이 있어 원격 저장(Ansible copy)으로는 보존되지 않습니다.")
    if pol["level"] == "system_ro":
        return deny(f"{path} is a system file outside the editor's allow-list ({pol['reason']}): read-only in LAC.",
                    f"{path} 는 편집 허용 목록 밖의 시스템 파일입니다 ({pol['reason']}). LAC 에서는 읽기 전용입니다.")
    if pol["level"] == "normal":
        if ctx.in_helper:     # the root helper writes ONLY allow-listed system configuration
            return deny(f"{path} is not on the editor's system allow-list; the root helper does not write it.",
                        f"{path} 는 시스템 편집 허용 목록에 없어 root 헬퍼가 쓰지 않습니다.")
        if not _owner_ok(ctx, s):
            who = ctx.executor.user if s["remote"] else ctx.app_user
            return deny(f"{path} belongs to {r['stat']['owner']} (or its folder is not writable for {who}). LAC writes other "
                        "accounts' files only for allow-listed system configuration: read-only.",
                        f"{path} 는 {r['stat']['owner']} 소유이거나 {who} 가 그 폴더에 쓸 수 없습니다. LAC 는 허용 목록의 "
                        "시스템 설정이 아닌 다른 계정의 파일은 쓰지 않습니다: 읽기 전용.")
        return []
    if s["remote"] and not _owner_ok(ctx, s) and ctx.executor.server.get("become") == "no":
        return deny(f"{ctx.executor.target}: '{ctx.executor.user}' has no passwordless sudo (connection test), so this system file "
                    "cannot be written there.", f"{ctx.executor.target}: '{ctx.executor.user}' 에 비밀번호 없는 sudo 가 없어(연결 "
                    "테스트 결과) 이 시스템 파일을 쓸 수 없습니다.")
    svc = pol.get("service")
    if svc == "ssh":
        return [Guard("retype", T(f"{path} configures sshd. A wrong value can lock out SSH logins (and LAC's remote access). Saving does "
                                  "NOT reload sshd: check with sshd -t and keep a session open before you apply it.",
                                  f"{path} 는 sshd 설정입니다. 잘못된 값은 SSH 로그인(LAC 원격 접속 포함)을 막을 수 있습니다. 저장해도 sshd 는 "
                                  "다시 읽지 않습니다: sshd -t 로 검사하고 세션을 열어 둔 채 적용하세요."), retype=os.path.basename(path))]
    return [Guard("confirm", T(f"System configuration ({svc}). Saving only writes the file: the service keeps its old settings until "
                               "you run the configuration check and apply (reload) it separately.",
                               f"시스템 설정({svc})입니다. 저장은 파일만 바꿉니다: 설정 검사 후 별도로 적용(reload)하기 전까지 서비스는 이전 설정을 "
                               "사용합니다."))]


def _precheck(a, ctx):
    s = state(a, ctx)
    if s["read"].get("error") or not s["decoded"]["ok"]:
        return None                   # the guards explain it
    if s["version"] != a["expect"]:
        return {"status": "conflict", "message": T(
            f"{a['path']} changed after you opened it (now sha256 {s['sha'][:12]}, {s['read']['stat']['size']} bytes). "
            "Nothing was saved: reload it, compare, and apply your edit again.",
            f"{a['path']} 가 연 뒤에 바뀌었습니다 (현재 sha256 {s['sha'][:12]}, {s['read']['stat']['size']} 바이트). 저장하지 "
            "않았습니다: 다시 불러와 비교한 뒤 변경을 다시 적용하세요.")}
    d = s["decoded"]
    if TF.encode(a["content"], d["bom"], d["eol"]) == TF.encode(d["text"], d["bom"], d["eol"]):
        return T("The text is identical to the file: nothing to save.", "파일과 내용이 같습니다: 저장할 변경이 없습니다.")
    return None


def _new_bytes(a, ctx) -> bytes:
    d = state(a, ctx)["decoded"]
    return TF.encode(a["content"], d["bom"], d["eol"])


def _plan(a, ctx):
    path, expect = a["path"], a["expect"]

    def save():
        new = _new_bytes(a, ctx)
        bdir = TF.ROOT_BACKUP_DIR if os.geteuid() == 0 else os.path.join(ctx.state_dir or os.path.expanduser("~/.local/share/lac/state"),
                                                                            "editor-backups")
        try:
            return TF.safe_replace(path, new, expect, bdir)["summary"]
        except TF.EditConflict as e:
            raise RuntimeError(f"CONFLICT: {e}") from None
    save.lac_managed = True
    # the preview runs in the app process: say where the save that will really run (helper or not) puts the backup
    where = TF.ROOT_BACKUP_DIR if (ctx.in_helper or _needs_root(a, ctx)) else "<LAC data>/state/editor-backups"
    return [Step(api=save, api_label=f"textfile.safe_replace({path}): version check, backup → {where} (0600), temp file "
                                     "O_EXCL|O_NOFOLLOW + fsync, keep owner/group/mode/xattrs, rename, read back")]


def _remote(a, ctx):
    s, path = state(a, ctx), a["path"]
    st = s["read"]["stat"]
    become = not _owner_ok(ctx, s)
    local = _local_tmp(a, ctx)
    bdir = TF.ROOT_BACKUP_DIR if become else "~/.cache/lac-editor-backups"
    bname = f"{bdir}/{TF.backup_name(path)}"

    def write():
        os.makedirs(ctx.state_dir, mode=0o700, exist_ok=True)
        fd = os.open(local, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(_new_bytes(a, ctx))
        return f"wrote the new text to {local} (0600 on the manager, {os.path.getsize(local)} bytes)"

    def unlink():
        if os.path.exists(local):
            os.unlink(local)
        return f"removed {local}"

    def recheck():
        # the version was compared when the run began; read the server's file again right before it is replaced, so a
        # change made meanwhile (while the backup was copied) stops the save. A change inside the last SSH round trip
        # can still be lost: Ansible copy has no compare-and-swap.
        r = ctx.executor.read_exact(path, TF.MAX_BYTES)
        now = None if r.get("error") else TF.version(r["stat"], TF.sha256(TF.b64(r["data"])))
        if now != a["expect"]:
            raise RuntimeError(f"CONFLICT: {path} changed on the server after you opened it: not replaced (the backup was made)")
        return f"{path} on the server is still the version you opened"
    return [Step(api=write, api_label=f"write the new text to {local} (0600, on the manager)"),
            ansible_step(ctx, "ansible.builtin.file", {"path": bdir, "state": "directory", "mode": "0700"}, become=become),
            ansible_step(ctx, "ansible.builtin.copy", {"src": path, "dest": bname, "remote_src": True, "mode": "0600"}, become=become),
            # copy keeps the original's mtime: stamp the backup with the time it was made, so pruning counts backup age
            ansible_step(ctx, "ansible.builtin.file", {"path": bname, "state": "touch", "modification_time": "now", "access_time": "now"},
                         become=become),
            Step(api=recheck, api_label=f"read {path} on the server again: still the version you opened?"),
            ansible_step(ctx, "ansible.builtin.copy", {"src": local, "dest": path, "owner": st["owner"], "group": st["group"],
                                                       "mode": st["mode_octal"], "force": True}, become=become),
            # this file's backups older than REMOTE_BACKUP_DAYS (never the one just made, never other files'); argv only
            # find -mtime +N = more than N whole days, i.e. at least N+1: +29 = 30 days or older. The new backup is excluded by name too.
            ansible_step(ctx, "ansible.builtin.command", {"argv": ["find", ".", "-maxdepth", "1", "-type", "f", "-name", f"{TF.path_key(path)}-*.bak",
                                                                   "!", "-name", os.path.basename(bname),
                                                                   "-mtime", f"+{TF.REMOTE_BACKUP_DAYS - 1}", "-delete"], "chdir": bdir}, become=become),
            Step(api=unlink, api_label=f"remove {local}")]


def _local_tmp(a, ctx) -> str:
    """The manager-side copy of the new text; the name is kept in the args so plan and undo agree."""
    return os.path.join(ctx.state_dir, a.setdefault("_local_tmp", f"lac-edit-{secrets.token_hex(6)}"))


def _undo(a, ctx):
    """Local: nothing (the original is only replaced by the final rename). Remote: remove the manager-side temp file
    (Ansible copy itself is atomic on the server: the original stays unless the copy completed)."""
    if not getattr(ctx.executor, "remote", False):
        return []
    local = _local_tmp(a, ctx)

    def unlink():
        if os.path.exists(local):
            os.unlink(local)
        return f"removed {local}"
    return [Step(api=unlink, api_label=f"remove {local}")]


def _verify(a, ctx):
    s = state(a, ctx)
    if s["read"].get("error"):
        return []
    st, path = s["read"]["stat"], a["path"]
    new_sha = TF.sha256(_new_bytes(a, ctx))
    want = f"{st['owner']}:{st['group']} {int(st['mode_octal'], 8):o}"
    checks = [Check(T(f"Content on disk = the saved text (sha256 {new_sha[:12]}…)", f"디스크의 내용 = 저장한 텍스트 (sha256 {new_sha[:12]}…)"),
                    ["sha256sum", "--", path], lambda r: r.returncode == 0 and r.stdout.split()[:1] == [new_sha]),
              Check(T(f"Owner, group and mode kept ({want})", f"소유자·그룹·권한 유지 ({want})"),
                    ["stat", "-c", "%U:%G %a", "--", path], lambda r: r.stdout.strip() == want)]
    if "system.posix_acl_access" in (s["read"].get("xattrs") or []) and not s["remote"]:
        before = ctx.executor.run(["getfacl", "-cp", "--", path]).stdout
        checks.append(Check(T("ACL kept (getfacl)", "ACL 유지 (getfacl)"), ["getfacl", "-cp", "--", path], lambda r: r.stdout == before))
    return checks


def _cli(a):
    p, bak = shlex.quote(a["path"]), shlex.quote(a["path"] + ".bak")
    edit = f"sudoedit -- {p}" if TF.classify(a["path"])["level"] == "system_edit" else f"vi -- {p}"
    return [f"cp -a -- {p} {bak}", edit, f"diff -u -- {bak} {p}"]


register(Action(
    id="file.save_text", area="files", title=T("Save file (editor)", "파일 저장 (편집기)"), risk="medium",
    privileged=_needs_root, helper=True, commands=["sha256sum", "stat", "diff", "sudoedit"],
    summary=T("Writes the edited text safely: checks that the file did not change since it was opened (else: conflict), keeps a 0600 "
              "backup, writes a temporary file in the same folder, keeps owner/group/mode/ACL, renames it over the original and reads it "
              "back. Does not reload or restart any service.",
              "편집한 텍스트를 안전하게 씁니다: 연 뒤에 파일이 바뀌지 않았는지 확인(바뀌었으면 충돌), 0600 백업, 같은 폴더의 임시 파일, "
              "소유자·그룹·권한·ACL 유지, 원본 위로 rename, 다시 읽어 확인. 서비스를 reload/restart 하지 않습니다."),
    params=[Param("path", kind="path", required=True, validate=_path),
            Param("content", kind="content", required=False, default="", validate=_content),
            Param("expect", required=True, validate=_expect),
            Param("host", required=True, validate=_host)],
    guards=_guards, precheck=_precheck, plan=_plan, remote=_remote, undo=_undo, verify=_verify, cli=_cli,
))
