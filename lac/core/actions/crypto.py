"""GPG symmetric encryption of files/folders. Everything runs as the app account, on a remote target as its SSH account: no
step uses root, so a path can never reach more than that account may touch, and the results belong to it.

Passphrases go through --passphrase-fd 0 (stdin) with --pinentry-mode loopback. Remote: secret_file → --passphrase-file
(never in argv or Ansible arguments); the checks decrypt ON the target over the SSH channel's stdin.
What only exists for a moment (unencrypted tar, passphrase file, unfinished output) lies in one private folder, see _work_dir.
--no-symkey-cache stops gpg-agent from caching the passphrase, otherwise a later
'decrypt with the wrong passphrase' could falsely succeed from the cache.
"""
from __future__ import annotations

import os
import secrets
import tarfile

from .. import archive_api as A
from .. import policy
from .. import validators as V
from ..models import MASK
from ..registry import Action, Check, Guard, Param, Step, T, register, tr
from ..remote import command_step, secret_file
from .archive import LINKS, _real_dest, _some, _sources, lac_data_guard, landing

GPG_BASE = ["gpg", "--batch", "--yes", "--quiet", "--pinentry-mode", "loopback", "--passphrase-fd", "0", "--no-symkey-cache"]


def _remote(ctx) -> bool:
    return getattr(ctx.executor, "remote", False)


def _outputs(a, ctx) -> list[tuple[str, str, bool]]:
    """(source, output, is_dir)"""
    ext = ".asc" if a["armor"] else ".gpg"
    res = []
    for s in a["sources"]:
        base = os.path.basename(s)
        is_dir = ctx.executor.is_dir(s) and ctx.executor.stat(s).get("type") != "link"
        res.append((s, os.path.join(a["dest_dir"], base + (".tar" if is_dir else "") + ext), is_dir))
    return res


def _work_dir(a, ctx) -> str:
    """Private folder (0700) of one run: tar and gpg create files as 0644, so a tar lying directly in a shared folder could be
    read by every account while it exists, and stayed there when gpg failed. The undo steps remove it too.
    It is in dest_dir (same filesystem, no second copy), or in /var/tmp when others can rename what is in dest_dir: they could
    put a folder of their own in its place."""
    if "_tmpdir" not in a:
        shared = policy.changed_by_others(ctx.executor, a["dest_dir"], ctx.app_user)
        a["_tmpdir"] = os.path.join("/var/tmp" if shared else a["dest_dir"], f".lac-tmp-{secrets.token_hex(6)}")
    return a["_tmpdir"]


def _in_dest(a, ctx) -> bool:
    return os.path.dirname(_work_dir(a, ctx)) == a["dest_dir"]


def _staged(a, ctx) -> bool:
    """gpg writes into the private folder and the finished file is put in place afterwards. gpg itself opens the output by its
    path and follows a link that somebody put there; only in a local folder where nobody else can create a name is that impossible."""
    if "_staged" not in a:
        a["_staged"] = _remote(ctx) or not _in_dest(a, ctx) or policy.open_to_others(ctx.executor, a["dest_dir"], ctx.app_user)
    return a["_staged"]


def _place(a, ctx, out) -> list[list[str]]:
    """Replaces what has the name `out`, a link included, and never writes through it. The new file has the mode of the account's
    own file that it replaces (a private file stays private), otherwise the mode, group and ACL that the folder gives to new files."""
    ex, done = ctx.executor, os.path.join(_work_dir(a, ctx), os.path.basename(out))
    old = ex.stat(out) if ex.exists(out) else {}
    mode = format(int(old["mode_octal"], 8) & 0o777, "o") if old.get("type") == "file" and old["owner"] == ctx.app_user else None
    if _in_dest(a, ctx):
        return ([["chmod", mode, "--", done]] if mode else []) + [["mv", "-fT", "--", done, out]]
    # cp creates the file like any program does: from 0666 the umask or the default ACL of the folder decides. An old mode is
    # copied as it is, unless there is a default ACL: --preserve would drop it, and with one the umask does not count.
    keep = mode and not any(e[0] == "default" for e in policy.acl_entries(ex, a["dest_dir"]) or [])
    return [["chmod", mode or "666", "--", done],
            ["cp", "--remove-destination", *(["--preserve=mode"] if keep else []), "-T", "--", done, out]]


def _place_steps(a, ctx, out) -> list[Step]:
    *mode, move = _place(a, ctx, out)
    return [Step(x, note=MODE_NOTE) for x in mode] + [Step(move, timeout=3600, note=PLACE_NOTE)]


def _enc_uses_tar(a, ctx) -> bool:
    return any(is_dir for _, _, is_dir in _outputs(a, ctx))


def _tar_name(a, ctx, src) -> str:
    return os.path.join(_work_dir(a, ctx), os.path.basename(src) + ".tar")


PRIVATE_NOTE = T("A private folder (0700) for unfinished files", "완성 전 파일을 둘 비공개 폴더(0700)")
PLACE_NOTE = T("Other accounts can change this folder: the finished file replaces whatever has its name, links are not followed",
               "다른 계정도 바꿀 수 있는 폴더라, 완성된 파일로 같은 이름을 교체하고 링크는 따라가지 않습니다")
MODE_NOTE = T("The mode the finished file will have (it is still in the private folder)", "완성된 파일의 권한을 정합니다 (아직 비공개 폴더 안)")
CLEAN_NOTE = T("Remove the private folder", "비공개 폴더 삭제")


def _enc_plan(a, ctx):
    private = _staged(a, ctx) or _enc_uses_tar(a, ctx)
    steps = [Step(["mkdir", "-m", "700", "--", _work_dir(a, ctx)], note=PRIVATE_NOTE)] if private else []
    for src, out, is_dir in _outputs(a, ctx):
        target = src
        if is_dir:
            tmp = _tar_name(a, ctx, src)
            steps.append(Step(["tar", "-C", os.path.dirname(src), "-cf", tmp, "--", os.path.basename(src)], timeout=3600,
                              note=T("Folders are packed with tar first (gpg encrypts single files)", "폴더는 먼저 tar 로 묶습니다 (gpg 는 파일 단위)")))
            target = tmp
        steps.append(Step(GPG_BASE + _enc_args(a) + ["-o", _gpg_out(a, ctx, out), "--", target], stdin=a["passphrase"], stdin_display=MASK, timeout=3600))
        if _staged(a, ctx):
            steps += _place_steps(a, ctx, out)
    if private:
        steps.append(Step(["rm", "-rf", "--", _work_dir(a, ctx)], note=CLEAN_NOTE))
    return steps


def _enc_args(a) -> list[str]:
    return ["--symmetric", "--cipher-algo", a["cipher"]] + (["--armor"] if a["armor"] else [])


def _gpg_out(a, ctx, out) -> str:
    return os.path.join(_work_dir(a, ctx), os.path.basename(out)) if _staged(a, ctx) else out


def _undo(uses_tar):
    """A failed run leaves neither the passphrase file (remote) nor the unencrypted tar behind."""
    def undo(a, ctx):
        if _remote(ctx):
            return _clean_remote(a, ctx, _passphrase_file(a, ctx, "")[1])
        return [Step(["rm", "-rf", "--", _work_dir(a, ctx)])] if _staged(a, ctx) or uses_tar(a, ctx) else []
    return undo


def _in_tmp(ctx, fn):
    """Run fn(tmpdir) in a fresh mktemp -d on the executor's machine (the target for a remote server), then remove it."""
    ex = ctx.executor
    tmp = ex.run(["mktemp", "-d", "/tmp/lac-gpg-verify-XXXXXX"]).stdout.strip()
    if not tmp.startswith("/tmp/lac-gpg-verify-"):
        return False, "mktemp -d failed"
    try:
        return fn(tmp)
    finally:
        ex.run(["rm", "-rf", "--", tmp])


def _decrypt_to(ctx, path, passphrase, out) -> int:
    return ctx.executor.run(GPG_BASE + ["-o", out, "-d", "--", path], stdin=passphrase, stdin_display=MASK, timeout=3600).returncode


def _roundtrip(ctx, src, out, is_dir, passphrase):
    def check(tmp):
        ex, dec = ctx.executor, f"{tmp}/dec"
        if _decrypt_to(ctx, out, passphrase, dec) != 0:
            return False, "decryption with the correct passphrase FAILED"
        if not is_dir:
            h = [ln.split()[0] for ln in ex.run(["sha256sum", "--", src, dec]).stdout.splitlines()]
            return len(h) == 2 and h[0] == h[1], f"original  {h[0] if h else '?'}\ndecrypted {h[1] if len(h) > 1 else '?'}"
        ex.run(["mkdir", f"{tmp}/x"])
        ex.run(["tar", "-xf", dec, "-C", f"{tmp}/x"])
        r = ex.run(["diff", "-r", "--", src, f"{tmp}/x/{os.path.basename(src)}"])
        return r.returncode == 0, "diff -r: identical" if r.returncode == 0 else (r.stdout + r.stderr)[:600]
    return Check(T(f"Decrypt {os.path.basename(out)} (no cache) and compare", f"{os.path.basename(out)} 복호화(캐시 없음) 후 비교"),
                 api=lambda: _in_tmp(ctx, check), api_label="gpg --no-symkey-cache -d → mktemp -d, sha256sum / diff -r")


def _wrong_pw(ctx, out, passphrase):
    def check(tmp):
        rc = _decrypt_to(ctx, out, passphrase + "-wrong", f"{tmp}/x")
        return rc != 0, f"wrong passphrase → exit code {rc} ({'rejected as expected' if rc else 'ACCEPTED — passphrase caching problem!'})"
    return Check(T("A wrong passphrase is rejected", "틀린 비밀번호는 거부됨"), api=lambda: _in_tmp(ctx, check),
                 api_label="gpg -d with a wrong passphrase must fail")


def _passphrase_file(a, ctx, passphrase):
    return secret_file(ctx, a, passphrase, "gpg", folder=_work_dir(a, ctx), become=False)


def _clean_remote(a, ctx, cleanup) -> list[Step]:
    """The private folder goes with the passphrase file in it; then the manager's own copy."""
    return [command_step(ctx, ["rm", "-rf", "--", _work_dir(a, ctx)]), cleanup[-1]]


def _gpg_remote(pwfile) -> list[str]:
    """gpg argv for the target: same options, the passphrase read from the secret file instead of fd 0."""
    return [x for x in GPG_BASE if x not in ("--passphrase-fd", "0")] + ["--passphrase-file", pwfile]


def _enc_remote(a, ctx):
    send, cleanup, pwfile = _passphrase_file(a, ctx, a["passphrase"])
    steps = [command_step(ctx, ["mkdir", "-m", "700", "--", _work_dir(a, ctx)]), *send]
    for src, out, is_dir in _outputs(a, ctx):
        target = src
        if is_dir:
            target = _tar_name(a, ctx, src)
            steps.append(command_step(ctx, ["tar", "-C", os.path.dirname(src), "-cf", target, "--", os.path.basename(src)]))
        steps.append(command_step(ctx, _gpg_remote(pwfile) + _enc_args(a) + ["-o", _gpg_out(a, ctx, out), "--", target]))
        steps += [command_step(ctx, x) for x in _place(a, ctx, out)]
    return steps + _clean_remote(a, ctx, cleanup)


def _enc_verify(a, ctx):
    checks = []
    for src, out, is_dir in _outputs(a, ctx):
        checks.append(Check(T(f"{os.path.basename(out)}: OpenPGP symmetric packet", f"{os.path.basename(out)}: OpenPGP 대칭키 패킷"),
                            ["gpg", "--batch", "--pinentry-mode", "cancel", "--list-packets", "--", out],
                            lambda r: "symkey enc packet" in (r.stdout + r.stderr)))
        checks.append(_roundtrip(ctx, src, out, is_dir, a["passphrase"]))
    if a["sources"]:
        checks.append(_wrong_pw(ctx, _outputs(a, ctx)[0][1], a["passphrase"]))
    return checks


def _link_guards(ctx, outputs) -> list[Guard]:
    """An output that is a symbolic link was put there by somebody: neither replace it nor write to where it points."""
    ex = ctx.executor
    return [Guard("deny", T(f"{o} is a symbolic link to {ex.realpath(o)}. Remove the link or choose another folder.",
                            f"{o} 는 {ex.realpath(o)} 를 가리키는 심볼릭 링크입니다. 링크를 지우거나 다른 폴더를 고르세요."))
            for o in outputs if ex.stat(o).get("type") == "link"]


def _enc_guards(a, ctx):
    inside = [s for s, _, is_dir in _outputs(a, ctx) if is_dir and policy.is_under(a["dest_dir"], ctx.executor.realpath(s))]
    if inside:       # the tar would contain the private folder of this very run
        return [Guard("deny", T(f"The result folder is inside {inside[0]}, which is being encrypted. Choose a folder outside it.",
                                f"결과 폴더가 암호화할 폴더 {inside[0]} 안에 있습니다. 그 폴더 밖을 고르세요."))]
    exist = [o for _, o, _ in _outputs(a, ctx) if ctx.executor.exists(o)]
    if exist:
        return _link_guards(ctx, exist) or [Guard("confirm", T(f"Overwrite existing: {', '.join(os.path.basename(x) for x in exist)}",
                                   f"기존 파일 덮어쓰기: {', '.join(os.path.basename(x) for x in exist)}"))]
    return []


register(Action(
    id="gpg.encrypt", area="encryption", title=T("Encrypt with GPG", "GPG 암호화"), risk="low",
    commands=["gpg", "tar", "mkdir"],
    summary=T("gpg --symmetric --cipher-algo AES256 encrypts with a passphrase. Original files are kept.",
              "gpg --symmetric --cipher-algo AES256 으로 비밀번호 암호화합니다. 원본은 유지됩니다."),
    params=[Param("sources", kind="list", required=True, validate=_sources),
            Param("dest_dir", kind="path", required=True, validate=_real_dest),
            Param("passphrase", kind="secret", required=True),
            Param("cipher", kind="choice", choices=["AES256", "AES192", "AES", "CAMELLIA256", "TWOFISH"], default="AES256"),
            Param("armor", kind="bool", default=False)],
    plan=_enc_plan, verify=_enc_verify, guards=_enc_guards, remote=_enc_remote, undo=_undo(_enc_uses_tar),
    result=lambda a, ctx, steps: {"outputs": [o for _, o, _ in _outputs(a, ctx)]},
))


def _gpg_file(v, ctx):
    v = V.abs_path(v, "source")
    if not ctx.executor.exists(v):
        raise V.ValidationError("source", "does not exist")
    if not v.endswith((".gpg", ".asc", ".pgp")):
        raise V.ValidationError("source", "expected a .gpg / .asc / .pgp file")
    if not ctx.executor.access(v, "r"):
        raise V.ValidationError("source", f"not readable by {ctx.app_user}")
    return v


def _dec_out(a) -> str:
    base = os.path.basename(a["source"])
    for ext in (".gpg", ".asc", ".pgp"):
        if base.endswith(ext):
            base = base[: -len(ext)]
    return os.path.join(a["dest_dir"], base)


def _dec_uses_tar(a, ctx=None) -> bool:
    return bool(a["extract_tar"]) and _dec_out(a).endswith(".tar")


def _dec_target(a, ctx) -> str:
    """Where gpg writes: a tar that is only unpacked always goes to the private folder."""
    return os.path.join(_work_dir(a, ctx), os.path.basename(_dec_out(a))) if _dec_uses_tar(a) else _gpg_out(a, ctx, _dec_out(a))


# What the decrypted tar holds is known only now, after the question to the user. Nothing that is there is ever replaced: if one of the
# files exists, nothing is unpacked at all. (tar --keep-old-files alone would stop in the middle and say only "File exists".)
CHECK_TAR_PY = r'''import os,sys,tarfile
t,d=sys.argv[1:3]
try:m=tarfile.open(t).getmembers()
except (OSError,tarfile.TarError,EOFError) as e:sys.exit("%s: not a readable tar: %s"%(os.path.basename(t),e))
bad=[x.name for x in m if x.name.startswith("/") or ".." in x.name.split("/")]
if bad:sys.exit("unsafe member paths: "+", ".join(bad[:10]))
old=[x.name for x in m if os.path.lexists(os.path.join(d,x.name)) and not (x.isdir() and os.path.isdir(os.path.join(d,x.name)))]
if old:sys.exit("%d file(s) already exist in %s, nothing was unpacked: %s / 이미 있는 파일이 있어 아무것도 풀지 않았습니다"%(len(old),d,", ".join(old[:5])))
print(len(m),"entries, none of them exists yet")'''
CHECK_NOTE = T("Before unpacking: would any of the files replace one that is there?", "풀기 전에 이미 있는 파일을 바꾸게 되는지 확인합니다")


def _unpack(a, tar) -> list[str]:
    return ["tar", "--keep-old-files", "-xf", tar, "-C", a["dest_dir"], "--no-same-owner"]


def _check_tar(a, ctx, tar):
    """CHECK_TAR_PY on this machine, where LAC's own data must stay out of reach too."""
    def api():
        dest = a["dest_dir"]
        try:
            ms = A.list_members(tar)
        except (OSError, tarfile.TarError, EOFError) as e:
            raise RuntimeError(f"{os.path.basename(tar)}: not a readable tar: {e}")
        names = [m["name"] for m in ms]
        if bad := [n for n in names if n.startswith("/") or ".." in n.split("/")]:
            raise RuntimeError(f"unsafe member paths: {_some(bad)}")
        mine, outside = landing(ctx, dest, names, [m["name"] for m in ms if m["method"] in LINKS])
        if mine:
            raise RuntimeError(tr(lac_data_guard(mine).message, ctx.lang))
        if outside:
            raise RuntimeError(tr(T(f"A link in {dest} leads out of it, nothing was unpacked: {_some(outside)}. Choose another folder.",
                                    f"{dest} 안의 링크가 폴더 밖을 가리켜 아무것도 풀지 않았습니다: {_some(outside)}. 다른 폴더를 고르세요."), ctx.lang))
        old = [m["name"] for m in ms if os.path.lexists(p := os.path.join(dest, m["name"])) and not (m["dir"] and os.path.isdir(p))]
        if old:
            raise RuntimeError(tr(T(f"{len(old)} file(s) already exist in {dest}, nothing was unpacked: {_some(old)}. "
                                    "Choose an empty folder, or move them away first.",
                                    f"{dest} 에 같은 이름의 파일이 {len(old)}개 있어 아무것도 풀지 않았습니다: {_some(old)}. "
                                    "빈 폴더를 고르거나 먼저 다른 곳으로 옮기세요."), ctx.lang))
        return f"{len(names)} entries, none of them exists in {dest} yet"
    return api


def _dec_plan(a, ctx):
    out, private = _dec_target(a, ctx), _staged(a, ctx) or _dec_uses_tar(a)
    steps = [Step(["mkdir", "-m", "700", "--", _work_dir(a, ctx)], note=PRIVATE_NOTE)] if private else []
    steps.append(Step(GPG_BASE + ["-o", out, "-d", "--", a["source"]], stdin=a["passphrase"], stdin_display=MASK, timeout=3600))
    if _dec_uses_tar(a):
        steps += [Step(api=_check_tar(a, ctx, out), api_label=f"tarfile: is any entry already in {a['dest_dir']}?", note=CHECK_NOTE),
                  Step(_unpack(a, out), timeout=3600)]
    elif private:
        steps += _place_steps(a, ctx, _dec_out(a))
    if private:
        steps.append(Step(["rm", "-rf", "--", _work_dir(a, ctx)], note=CLEAN_NOTE))
    return steps


def _dec_remote(a, ctx):
    out = _dec_target(a, ctx)
    send, cleanup, pwfile = _passphrase_file(a, ctx, a["passphrase"])
    return [command_step(ctx, ["mkdir", "-m", "700", "--", _work_dir(a, ctx)]), *send,
            command_step(ctx, _gpg_remote(pwfile) + ["-o", out, "-d", "--", a["source"]]),
            *[command_step(ctx, x) for x in ([["python3", "-I", "-c", CHECK_TAR_PY, out, a["dest_dir"]], _unpack(a, out)] if _dec_uses_tar(a)
                                             else _place(a, ctx, _dec_out(a)))],
            *_clean_remote(a, ctx, cleanup)]


def _dec_guards(a, ctx):
    out = _dec_out(a)
    if _dec_uses_tar(a):
        return [Guard("confirm", T(f"The decrypted folder is unpacked into {a['dest_dir']}. If one of its files is already there, nothing is unpacked.",
                                   f"복호화한 폴더를 {a['dest_dir']} 에 풉니다. 같은 이름의 파일이 하나라도 있으면 아무것도 풀지 않습니다."))]
    if not ctx.executor.exists(out):
        return []
    return _link_guards(ctx, [out]) or [Guard("confirm", T(f"{out} exists and will be overwritten.", f"{out} 가 있어 덮어씁니다."))]


def _dec_verify(a, ctx):
    out = _dec_out(a)
    if _dec_uses_tar(a):
        return [Check(T("Extracted folder exists", "해제된 폴더 존재"), ["ls", "-la", "--", a["dest_dir"]])]
    return [Check(T("Decrypted file exists", "복호화 파일 존재"), ["stat", "-c", "%s bytes %n", out]),
            Check(T("File type", "파일 형식"), ["file", "-b", "--", out], lambda r: True)]


register(Action(
    id="gpg.decrypt", area="encryption", title=T("Decrypt with GPG", "GPG 복호화"), risk="low", commands=["gpg", "tar", "mkdir"],
    summary=T("gpg -d decrypts; a wrong passphrase fails with 'Bad session key'.", "gpg -d 로 복호화합니다. 비밀번호가 틀리면 'Bad session key' 로 실패합니다."),
    params=[Param("source", kind="path", required=True, validate=_gpg_file),
            Param("dest_dir", kind="path", required=True, validate=_real_dest),
            Param("passphrase", kind="secret", required=True),
            Param("extract_tar", kind="bool", default=True)],
    plan=_dec_plan, verify=_dec_verify, remote=_dec_remote, undo=_undo(_dec_uses_tar),
    guards=_dec_guards,
))
