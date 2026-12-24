"""Compression actions: real CLI where safe, internal API where a CLI would leak the password."""
from __future__ import annotations

import json
import os
import secrets
import shlex

from .. import archive_api as A
from .. import policy
from .. import validators as V
from ..executor import listing
from ..remote import MAX_ENTRIES, command_step
from ..registry import Action, Check, Guard, Param, Step, T, register
from .common import exists_check

FORMAT_CHOICES = list(A.FORMATS)
DEFAULT_LEVEL = {"zip": 6, "zip-aes": 6, "tar": 0, "tar.gz": 6, "tar.bz2": 9, "tar.xz": 6, "7z": 5, "7z-aes": 5}
COMPRESSOR = {"tar.gz": "gzip", "tar.bz2": "bzip2", "tar.xz": "xz"}


def _sources(v, ctx):
    if not v:
        raise V.ValidationError("sources", "select at least one file or folder")
    paths = [V.abs_path(p, "sources") for p in v]
    parents = {os.path.dirname(p) for p in paths}
    if len(parents) != 1:
        raise V.ValidationError("sources", "all selected items must be in the same folder")
    for p in paths:
        if not ctx.executor.exists(p):
            raise V.ValidationError("sources", f"{p} does not exist")
        if not ctx.executor.access(p, "r"):
            raise V.ValidationError("sources", f"{p} is not readable by {ctx.app_user}")
    return paths


def _own_real(ctx) -> list[str]:
    """LAC's own data, configuration and installation, as real paths ([] on a remote target)."""
    return [os.path.realpath(p) for p in policy.lac_own_paths(ctx)]


def in_lac_data(path, ctx, contains: bool = False) -> bool:
    """policy.touches_lac_data for the path as typed AND for the place it leads to: a link on the way can lead into LAC's data."""
    if policy.touches_lac_data(path, ctx, contains):
        return True
    own = _own_real(ctx)
    real = ctx.executor.realpath(path) if own else ""
    return any(policy.is_under(real, o) or (contains and policy.is_under(o, real)) for o in own)


def _links_to_own(ctx) -> set[str]:
    """The links on the way to LAC's own folders (data on another disk …). Replacing one of them would put other data in LAC's place."""
    out = set()
    for p in policy.lac_own_paths(ctx):
        while p != "/":
            at = os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p))
            if os.path.islink(at):
                out.add(at)
            p = os.path.dirname(p)
    return out


def made_first(entries) -> set[str]:
    """entries: (name, is it a folder) in the order of the archive -> the folders that come before everything inside them. When tar meets
    such an entry and a link has the name, it puts a real folder in the place of the link."""
    inside, out = set(), set()
    for n, is_dir in entries:
        n = os.path.normpath(n)
        if is_dir and n not in inside:
            out.add(n)
        while (n := os.path.dirname(n)) and n not in inside:
            inside.add(n)
    return out


def replaced_guard(names) -> Guard:
    return Guard("confirm", T(f"These are links there now; tar puts a real folder in the place of each (what the link leads to stays as it is): {_some(names)}",
                              f"지금 그 자리에 있는 링크를 tar 가 실제 폴더로 바꿉니다(링크가 가리키던 내용은 그대로 남습니다): {_some(names)}"))


def landing(ctx, folder: str, names, links=(), folders=(), replaced: list | None = None) -> tuple[list[str], list[str]]:
    """Where do these archive members really land below `folder` (on this machine)? A parent folder can already exist there as a link.
    -> (names that would be written into LAC's own data, names that would be written outside `folder`), the first as the shortest
    beginning that is inside it. `links`: members that are links themselves; what the archive puts below one of them counts as the first.
    `folders` (tar only): made_first() of the archive; links on this machine that give way to them are added to `replaced`."""
    own, root = _own_real(ctx), os.path.realpath(folder)
    if not own:
        return [], []
    links, keep = {os.path.normpath(n) for n in links}, _links_to_own(ctx)

    seen = {"": (root, None, False)}       # folder in the archive -> (its real path here, the part of its name that is in LAC's data or None, is it new)

    def look(d):
        todo = []
        while d not in seen:
            todo.append(d)
            d = os.path.dirname(d)
        for x in reversed(todo):
            real, part, new = seen[os.path.dirname(x)]
            if part is None:
                real = at = os.path.join(real, os.path.basename(x))
                if not new and x in folders and os.path.islink(at) and at not in keep:
                    new = True          # nothing of what the link leads to is reached
                    if replaced is not None:
                        replaced.append(x)
                real = real if new else os.path.realpath(real)
                part = x if x in links or (at in keep and x in folders) or any(policy.is_under(real, o) for o in own) else None
            seen[x] = real, part, new
        return seen[d] if not todo else seen[todo[0]]

    mine, outside = {}, []
    for n in names:
        n = os.path.normpath(n)          # './a', 'a//b' and 'a/.' are the same places as 'a' and 'a/b'
        if n == ".":
            continue
        real, part, new = look(os.path.dirname(n))
        if part is None:
            p = os.path.join(real, os.path.basename(n))
            # a link that is there is followed, unless the archive has a link or (tar) a folder of that name: those take its place
            follow = not new and n not in links and n not in folders and os.path.islink(p)
            if (not new and p in keep) or any(policy.is_under(x, o) for x in ([p, os.path.realpath(p)] if follow else [p]) for o in own):
                part = n
            elif not policy.is_under(real, root):
                outside.append(n)
        if part is not None:
            mine[part] = True
    return list(mine), outside


LINKS = ("symlink", "hardlink")          # a hard link to a link is that link too


def _some(names, n=5) -> str:
    """The first names for a message, and how many more there are."""
    names = list(names)
    return ", ".join(names[:n]) + (f" … (+{len(names) - n})" if len(names) > n else "")


def lac_data_guard(names) -> Guard:
    return Guard("deny", T(f"These entries would be written into LAC's own data (accounts, audit log, keys) or over LAC itself: {_some(names)}. "
                           "Nothing is unpacked; choose an empty folder.",
                           f"다음 항목은 LAC 자체 데이터(계정, 감사 기록, 키)나 LAC 프로그램 위에 써집니다: {_some(names)}. "
                           "아무것도 풀지 않습니다. 빈 폴더를 고르세요."))


def _dest_dir(v, ctx):
    v = V.abs_path(v, "dest_dir")
    if in_lac_data(v, ctx):
        raise V.ValidationError("dest_dir", f"{v} is LAC's own data; choose another folder")
    if not ctx.executor.is_dir(v):
        raise V.ValidationError("dest_dir", "folder does not exist")
    if not ctx.executor.access(v, "w"):
        raise V.ValidationError("dest_dir", f"not writable by {ctx.app_user}")
    return v


def _real_dest(v, ctx):
    """The folder without links on the way: what was checked for other accounts is then what the commands use."""
    return ctx.executor.realpath(_dest_dir(v, ctx))


def _archive_name(v, ctx):
    v = str(v).strip()
    if not v or "/" in v or v in (".", "..") or v.startswith("-") or len(v) > 200 or any(ord(c) < 32 or c == "\x7f" for c in v):
        raise V.ValidationError("name", "invalid file name")
    return v


# Remote targets: plain zip / tar formats only (a password would have to travel in Ansible arguments); the archive is
# read ON the target by this fixed program (path as argv) so the zip-slip guard and checks see the target's file.
REMOTE_FORMATS = ("zip", "tar", "tar.gz", "tar.bz2", "tar.xz")
LIST_PY = r'''import json,sys,tarfile,zipfile
p=sys.argv[1]
def out(x):print(json.dumps(x))
if zipfile.is_zipfile(p):
  for i in zipfile.ZipFile(p).infolist():out({"name":i.filename,"size":i.file_size,"compressed":i.compress_size,"dir":i.is_dir(),"encrypted":bool(i.flag_bits&1),"method":"AES" if i.compress_type==99 else ("ZipCrypto" if i.flag_bits&1 else "")})
else:
  with tarfile.open(p) as t:
    for m in t.getmembers():out({"name":m.name,"size":m.size,"dir":m.isdir(),"encrypted":False,"method":"symlink" if m.issym() else "hardlink" if m.islnk() else ""})'''


ENC_REMOTE = "this archive is encrypted; extracting it needs the password, which LAC does not send to a remote server"


def _remote(ctx) -> bool:
    return getattr(ctx.executor, "remote", False)


def members(ex, path: str, password=None) -> list[dict]:
    """Archive listing from the machine that holds it (local library, or LIST_PY over SSH)."""
    if not getattr(ex, "remote", False):
        return A.list_members(path, password)
    if A.detect(path) not in REMOTE_FORMATS:
        raise V.ValidationError("archive", "on a remote server only zip and tar archives are supported")
    r = ex.run(["python3", "-c", LIST_PY, path], timeout=300, **listing(ex))
    if r.returncode:
        raise V.ValidationError("archive", f"cannot read archive: {r.stderr.strip()[-200:]}")
    out = []
    for ln in r.stdout.splitlines():          # one entry per line, so that one answer is never one huge JSON value
        if len(ln) > 100_000 or len(out) > MAX_ENTRIES:
            raise V.ValidationError("archive", f"the list of its contents is too long (more than {MAX_ENTRIES:,} entries)")
        x = json.loads(ln)
        out += x if isinstance(x, list) else [x]
    return out


def _remote_fmt(a):
    if a.get("password") or a.get("format", "zip") not in REMOTE_FORMATS:
        raise V.ValidationError("format", "on a remote server: zip or tar formats without a password "
                                          "(LAC never puts passwords into Ansible arguments)")


def out_path(a) -> str:
    ext = A.FORMATS[a["format"]]
    name = a["name"]
    if not name.lower().endswith(ext):
        name += ext
    return os.path.join(a["dest_dir"], name)


def unzip_name(path: str) -> str:
    """The archive argument for unzip, which reads it as a wildcard: `unzip 'report[1].zip'` opens report1.zip, so the file that
    was checked and previewed is not the one extracted. unzip matches only the last component; each special character there
    becomes a class of one ('[' → '[[]'). A path without * ? [ is taken literally."""
    if not any(c in path for c in "*?["):
        return path
    d, name = os.path.split(path)
    return os.path.join(d, "".join({"[": "[[]", "*": "[*]", "?": "[?]", "\\": "\\\\"}.get(c, c) for c in name))


def _base_names(a):
    base = os.path.dirname(a["sources"][0])
    return base, [os.path.basename(p) for p in a["sources"]]


# Where other accounts can create or replace names, a program must not open its output by its name: between two commands somebody can
# put a file, a link or a pipe of their own there and would get the private content. O_EXCL creates the file (only the owner may read it)
# or fails if anything has the name; the program gets it already open. Not `set -C` of the shell: that refuses files but opens a pipe.
NEW_PRIVATE_FILE = r'''import os,sys
try:
  f=os.open(sys.argv[1],os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.dup2(f,1);os.execvp(sys.argv[2],sys.argv[2:])
except OSError as e:sys.stderr.write("%s\n"%e);sys.exit(2)'''
UMASK = ["sh", "-c", 'umask 077; exec "$@"', "sh"]          # programs that create the archive themselves (zip, 7z)
PRIVATE = T("Only you may read the archive, like a backup; `chmod` it to share it",
            "백업처럼 압축 파일은 나만 읽을 수 있습니다. 나누려면 chmod 로 권한을 바꾸세요")


def private_output(out: str, argv: list[str]) -> list[str]:
    """argv, with its standard output going to the new file `out`."""
    return ["python3", "-I", "-c", NEW_PRIVATE_FILE, out, *argv]


def shared_folder(folder, ctx) -> bool:
    """Can another account put something in place of a file that is written there by its name? A folder on the way can be exchanged too."""
    who = ctx.executor, folder, ctx.app_user
    return bool(policy.changed_by_others(*who) or policy.open_to_others(*who))


def _7z_names(names):
    return [f"./{n}" if n.startswith("@") else n for n in names]          # @NAME is a file with a list of names for 7z


WORK = "/var/tmp"            # sticky: nobody can replace a private folder there


def _tmp(a) -> str:
    return a.setdefault("_tmpdir", f"{WORK}/.lac-tmp-{secrets.token_hex(6)}")


def _inside_source(a, ctx) -> bool:
    return any(policy.is_under(a["dest_dir"], ctx.executor.realpath(s)) for s in a["sources"])


def _links(a, ctx) -> tuple[list[str], list[str]]:
    """(selected items that are links themselves, links below the selected folders that lead out of everything selected). Links are stored as
    links, so what they lead to is missing in the archive. Nothing is claimed when the folders cannot be read in time."""
    tops = [s for s in a["sources"] if ctx.executor.stat(s)["type"] == "link"]
    try:
        r = ctx.executor.run(["find", *a["sources"], "-mindepth", "1", "-type", "l", "-printf", r"%p\0%l\0"], timeout=20)
        found = r.stdout.split("\0")
    except Exception:  # noqa: BLE001
        found = []
    out = [p for p, to in zip(found[::2], found[1::2])
           if not any(policy.is_under(os.path.normpath(os.path.join(os.path.dirname(p), to)), s) for s in a["sources"])]
    return tops, out


def _level(a) -> int:
    return DEFAULT_LEVEL[a["format"]] if a["level"] is None else a["level"]


def _create_plan(a, ctx):
    out = out_path(a)
    base, names = _base_names(a)
    fmt, lvl, pw = a["format"], _level(a), a["password"]
    if fmt in ("zip-aes", "7z-aes") and not pw:
        raise V.ValidationError("password", "required for encrypted formats")
    shared = shared_folder(a["dest_dir"], ctx)
    if fmt == "zip" and shared and _inside_source(a, ctx):      # zip would read its own output as one more file and never come to an end
        tmp = _tmp(a)
        return [Step(["mkdir", "-m", "700", "--", tmp], note=T("The result goes into the folder that is being compressed: zip writes into a private one first",
                                                               "압축하는 폴더 안에 결과를 두므로 zip 은 먼저 비공개 폴더에 씁니다")),
                Step([*UMASK, "zip", "-r", "-q", "-X", "-y", f"-{lvl}", f"{tmp}/a.zip", "--", *names], cwd=base, timeout=3600),
                Step(private_output(out, ["cat", f"{tmp}/a.zip"]), timeout=3600, note=PRIVATE), Step(["rm", "-rf", "--", tmp])]
    if fmt == "zip":           # -y: a link is stored as a link. Without it zip follows it and stores a copy of the file it points to
        zip_ = ["zip", "-r", "-q", "-X", "-y", f"-{lvl}"]
        return [Step(private_output(out, [*zip_, "-", "--", *names]) if shared else [*UMASK, *zip_, out, "--", *names], cwd=base, timeout=3600,
                     note=PRIVATE)]
    if fmt == "tar" or fmt in COMPRESSOR:
        how = ["-I", f"{COMPRESSOR[fmt]} -{lvl}"] if fmt in COMPRESSOR else []
        note = T(f"-I runs '{COMPRESSOR[fmt]} -{lvl}' as the compressor (level {lvl})",
                 f"-I 로 압축 프로그램 '{COMPRESSOR[fmt]} -{lvl}' 지정 (수준 {lvl})") if how else None
        tar = ["tar", *how, "-C", base, "-cf", "-" if shared else out, "--", *names]
        if shared:
            return [Step(private_output(out, tar), timeout=3600, note=note or PRIVATE)]
        return [Step(["install", "-m", "600", "--", "/dev/null", out], note=PRIVATE), Step(tar, timeout=3600, note=note)]
    if fmt == "7z" and ctx.executor.which("7z"):       # -snl: links as links; -spd: names are names, not patterns
        def add(to):
            return [*UMASK, "7z", "a", f"-mx={lvl}", "-bd", "-y", "-snl", "-spd", to, "--", *_7z_names(names)]
        if not shared:
            return [Step(add(out), cwd=base, timeout=3600, note=PRIVATE)]
        tmp = _tmp(a)                               # 7z cannot write to its standard output: it writes into a private folder first
        return [Step(["mkdir", "-m", "700", "--", tmp], note=T("Other accounts can change the result folder: 7z writes into a private one",
                                                               "결과 폴더를 다른 계정도 바꿀 수 있어 7z 는 비공개 폴더에 씁니다")),
                Step(add(f"{tmp}/a.7z"), cwd=base, timeout=3600), Step(private_output(out, ["cat", f"{tmp}/a.7z"]), timeout=3600, note=PRIVATE),
                Step(["rm", "-rf", "--", tmp])]
    if fmt == "7z":
        return [Step(api=lambda: A.create_7z(out, base, names, None, lvl),
                     api_label=f"py7zr.SevenZipFile('{out}', 'w', LZMA2 preset {lvl})",
                     note=T("7z CLI (p7zip-full) not installed: using py7zr", "7z CLI(p7zip-full) 미설치: py7zr 사용"))]
    if fmt == "zip-aes":
        return [Step(api=lambda: A.create_zip_aes(out, base, names, pw, lvl),
                     api_label=f"pyzipper.AESZipFile('{out}', 'w', encryption=WZ_AES, nbits=256)",
                     note=T("Internal API: no CLI ran, so the password never appears in the process list. "
                            "(zip -e would produce weak ZipCrypto, not AES.)",
                            "내부 API: CLI 를 실행하지 않아 비밀번호가 프로세스 목록에 노출되지 않습니다. "
                            "(zip -e 는 AES 가 아닌 약한 ZipCrypto 입니다.)"))]
    if fmt == "7z-aes":
        return [Step(api=lambda: A.create_7z(out, base, names, pw, lvl),
                     api_label=f"py7zr.SevenZipFile('{out}', 'w', AES-256-SHA256, header_encryption=True)",
                     note=T("Internal API: 7z -pPASSWORD would expose the password in ps.",
                            "내부 API: 7z -p비밀번호 는 ps 에 비밀번호가 노출됩니다."))]
    raise V.ValidationError("format", "unsupported")


def _create_cli(a):
    out = out_path(a)
    base, names = _base_names(a)
    q = " ".join(shlex.quote(n) for n in names)
    lvl = _level(a)
    q7 = " ".join(shlex.quote(n) for n in _7z_names(names))
    if a["format"] == "zip":
        return [f"cd {shlex.quote(base)} && zip -r -y -{lvl} {shlex.quote(out)} -- {q}   # -y: links stay links",
                f"chmod 600 {shlex.quote(out)}"]
    if a["format"] == "zip-aes":
        return [f"cd {shlex.quote(base)} && 7z a -tzip -mem=AES256 -mx={lvl} -snl -spd -p {shlex.quote(out)} -- {q7}   # -p alone prompts for the password",
                f"# NOT AES: zip -e -r -y {shlex.quote(out)} -- {q}   (ZipCrypto, easily cracked)"]
    if a["format"] == "7z-aes":
        return [f"cd {shlex.quote(base)} && 7z a -mhe=on -mx={lvl} -snl -spd -p {shlex.quote(out)} -- {q7}   # prompts; never write -pSECRET"]
    if a["format"] == "7z":
        return [f"cd {shlex.quote(base)} && 7z a -mx={lvl} -snl -spd {shlex.quote(out)} -- {q7}"]
    return []


def _create_verify(a, ctx):
    out = out_path(a)
    base, names = _base_names(a)
    pw = a["password"]
    checks = [exists_check(out)]
    if a["format"] == "zip-aes":
        checks.append(Check(T("Every entry is WinZip AES-256 (method 99), not ZipCrypto", "모든 항목이 ZipCrypto 가 아닌 WinZip AES-256(방식 99)"),
                            api=lambda: A.zip_aes_report(out), api_label="zipfile: inspect compress_type & AE-x extra field"))
        if ctx.executor.which("7z"):
            checks.append(Check(T("7z reports AES-256", "7z 가 AES-256 으로 표시"), ["7z", "l", "-slt", "-spd", out],
                                lambda r: "AES-256" in r.stdout))
    elif a["format"] == "7z-aes":
        checks.append(Check(T("Archive requires a password", "압축 파일에 비밀번호 필요"),
                            api=lambda: (A.is_encrypted(out), "needs_password() = %s" % A.is_encrypted(out)),
                            api_label="py7zr.SevenZipFile.needs_password()"))
    elif a["format"] == "zip":
        checks.append(Check(T("unzip integrity test", "unzip 무결성 테스트"), ["unzip", "-tq", unzip_name(out)]))
    elif a["format"].startswith("tar"):
        checks.append(Check(T("tar can list the archive", "tar 목록 확인"), ["tar", "-tf", out]))
    elif a["format"] == "7z" and ctx.executor.which("7z"):
        checks.append(Check(T("7z integrity test", "7z 무결성 테스트"), ["7z", "t", "-spd", out]))
    if _remote(ctx):
        if a["format"].startswith("tar"):
            checks.append(Check(T("Archive content equals the originals (tar --compare)", "압축 내용이 원본과 같음 (tar --compare)"),
                                ["tar", "--compare", "-f", out, "-C", base]))
        return checks
    checks.append(Check(T("Test-extract to a temp dir and compare SHA-256 with originals", "임시 폴더에 해제 후 원본과 SHA-256 비교"),
                        api=lambda: A.roundtrip_check(out, base, names, pw), api_label="extract + hashlib.sha256 compare"))
    return checks


def _create_guards(a, ctx):
    out = out_path(a)
    if ctx.executor.exists(out):
        return [Guard("deny", T(f"{out} already exists. Choose another name.", f"{out} 가 이미 있습니다. 다른 이름을 선택하세요."))]
    if a["format"] == "zip" and a["password"]:
        return [Guard("deny", T("Plain ZIP has no password option here; choose 'ZIP (AES-256)'.",
                                "일반 ZIP 에는 비밀번호를 쓰지 않습니다. 'ZIP (AES-256)' 을 선택하세요."))]
    tops, leading_out = _links(a, ctx)
    hint = (" 7z refuses to unpack such links; tar.gz keeps them.", " 7z 는 이런 링크를 풀지 않습니다. 링크를 보존하려면 tar.gz 를 쓰세요.") if a["format"].startswith("7z") else ("", "")
    g = []
    if tops:
        g.append(Guard("confirm", T(f"Only the link is stored, not what it leads to: {_some(tops)}. Select the real folder or file to save its content.",
                                    f"링크만 저장하고 링크가 가리키는 내용은 담지 않습니다: {_some(tops)}. 내용을 담으려면 실제 폴더나 파일을 고르세요.")))
    if leading_out:
        g.append(Guard("warn", T(f"Links that lead out of what you compress are stored as links, without the content: {_some(leading_out)}.{hint[0]}",
                                 f"선택한 폴더 밖을 가리키는 링크는 내용 없이 링크로만 저장합니다: {_some(leading_out)}.{hint[1]}")))
    if _inside_source(a, ctx):
        g.append(Guard("warn", T("The archive is being written inside a folder that is being compressed.",
                                 "압축 대상 폴더 안에 결과 파일을 저장합니다.")))
    return g


def _create_result(a, ctx, steps):
    out = out_path(a)
    try:
        st = ctx.executor.stat(out)
        return {"output": out, "size": st["size"]}
    except OSError:
        return {"output": out}


register(Action(
    id="archive.create", area="compression", title=T("Compress", "압축"), risk="low",
    commands=["zip", "tar", "gzip", "bzip2", "xz", "7z", "unzip"],
    summary=T("Creates ZIP / TAR(.gz/.bz2/.xz) / 7z archives. Encrypted ZIP uses real AES-256 (pyzipper), encrypted 7z uses py7zr. "
              "Only you may read the archive; links are stored as links.",
              "ZIP / TAR(.gz/.bz2/.xz) / 7z 압축을 만듭니다. 암호화 ZIP 은 실제 AES-256(pyzipper), 암호화 7z 는 py7zr 을 사용합니다. "
              "압축 파일은 나만 읽을 수 있고, 링크는 링크로 저장합니다."),
    params=[Param("sources", kind="list", required=True, validate=_sources),
            Param("dest_dir", kind="path", required=True, validate=_real_dest),
            Param("name", required=True, validate=_archive_name),
            Param("format", kind="choice", choices=FORMAT_CHOICES, default="zip"),
            Param("level", kind="int", validate=lambda v, c: V.int_range(v, 0, 9, "level")),
            Param("password", kind="secret")],
    plan=_create_plan, verify=_create_verify, guards=_create_guards, cli=_create_cli, result=_create_result,
    undo=lambda a, ctx: [Step(["rm", "-rf", "--", a["_tmpdir"]])] if "_tmpdir" in a else [],
    # `env -C` instead of the module's chdir: command_step takes every name as it is ('$HOME' can be a file)
    remote=lambda a, ctx: _remote_fmt(a) or [command_step(ctx, [*(["env", "-C", st.cwd] if st.cwd else []), *st.argv])
                                             for st in _create_plan(a, ctx)],
))


# ----------------------------------------------------------------- extract
def _archive(v, ctx):
    v = V.abs_path(v, "archive")
    if not ctx.executor.exists(v):
        raise V.ValidationError("archive", "does not exist")
    if not A.detect(v):
        raise V.ValidationError("archive", "unsupported archive type (zip, tar, tar.gz, tar.bz2, tar.xz, 7z)")
    return v


def _needs_api(a, ctx) -> bool:
    fmt = A.detect(a["archive"])
    if _remote(ctx):
        return any(m["encrypted"] for m in members(ctx.executor, a["archive"]))
    if fmt in ("zip", "7z"):
        try:
            if A.is_encrypted(a["archive"]):
                return True
        except Exception:  # noqa: BLE001
            return True
    return fmt == "7z" and not ctx.executor.which("7z")


def _extract_plan(a, ctx):
    arc, dest = a["archive"], a["dest_dir"]
    fmt = A.detect(arc)
    if _needs_api(a, ctx):
        if fmt == "zip" or fmt == "7z":
            enc = A.is_encrypted(arc)
            if enc and not a["password"]:
                raise V.ValidationError("password", "this archive is encrypted; enter the password")
            lib = "pyzipper.AESZipFile" if fmt == "zip" else "py7zr.SevenZipFile"
            return [Step(api=lambda: A.extract_api(arc, dest, a["password"]), api_label=f"{lib}('{arc}').extractall('{dest}')",
                         note=T("Internal API keeps the password out of the process list.",
                                "내부 API 로 비밀번호가 프로세스 목록에 노출되지 않습니다."))]
    if fmt == "zip":
        return [Step(["unzip", "-q", "-o", unzip_name(arc), "-d", dest], timeout=3600)]
    if fmt == "7z":
        return [Step(["7z", "x", "-y", "-bd", "-spd", f"-o{dest}", "--", arc], timeout=3600)]
    return [Step(["tar", "-xf", arc, "-C", dest, "--no-same-owner"], timeout=3600,
                 note=T("tar detects gzip/bzip2/xz automatically", "tar 가 gzip/bzip2/xz 를 자동 감지"))]


def _extract_guards(a, ctx):
    if _remote(ctx):
        _remote_fmt({"password": a["password"], "format": A.detect(a["archive"])})
        if _needs_api(a, ctx):     # encrypted: the password would have to travel in Ansible arguments
            raise V.ValidationError("archive", ENC_REMOTE)
    elif _needs_api(a, ctx) and A.is_encrypted(a["archive"]) and not a["password"]:
        raise V.ValidationError("password", "this archive is encrypted; enter the password")
    if _remote(ctx):
        ms = members(ctx.executor, a["archive"])
        bad = [m["name"] for m in ms if m["name"].startswith("/") or ".." in m["name"].replace("\\", "/").split("/")]
        ok, msg = not bad, "unsafe member paths: " + ", ".join(bad[:10])
    else:
        ok, msg = A.safe_member_names(a["archive"], a["password"])
    if not ok:
        return [Guard("deny", T(f"Refusing to extract: {msg}", f"해제 거부: {msg}"))]
    try:
        ms = members(ctx.executor, a["archive"], a["password"])
    except Exception:  # noqa: BLE001
        ms = []
    replaced, is_tar = [], (A.detect(a["archive"]) or "").startswith("tar")
    mine, outside = landing(ctx, a["dest_dir"], [m["name"] for m in ms], [m["name"] for m in ms if m.get("method") in LINKS],
                            made_first((m["name"], m.get("dir")) for m in ms) if is_tar else (), replaced)
    if mine:
        return [lac_data_guard(mine)]
    g = [replaced_guard(replaced)] if replaced else []
    if outside:
        real = ctx.executor.realpath(os.path.join(a["dest_dir"], os.path.dirname(outside[0].rstrip("/"))))
        g.append(Guard("confirm", T(f"A link in {a['dest_dir']} leads out of it: {_some(outside)} would be written into {real}.",
                                    f"{a['dest_dir']} 안의 링크가 폴더 밖을 가리킵니다: {_some(outside)} 항목은 {real} 에 써집니다.")))
    names = {m["name"].split("/")[0] for m in ms}
    clash = [n for n in names if n and ctx.executor.exists(os.path.join(a["dest_dir"], n))]
    if clash:
        g.append(Guard("confirm", T(f"Existing items will be overwritten in {a['dest_dir']}: {', '.join(sorted(clash)[:5])}",
                                   f"{a['dest_dir']} 의 기존 항목을 덮어씁니다: {', '.join(sorted(clash)[:5])}")))
    return g


def _extract_verify(a, ctx):
    def check():
        try:
            ms = members(ctx.executor, a["archive"], a["password"])
        except Exception as e:  # noqa: BLE001
            return False, str(e)
        paths = [os.path.join(a["dest_dir"], m["name"].rstrip("/")) for m in ms]
        if _remote(ctx):   # shortcut: lists the whole destination once; fine for test folders, slow for huge trees
            have = set(ctx.executor.run(["find", a["dest_dir"]], timeout=600, **listing(ctx.executor)).stdout.splitlines())
            missing = [m["name"] for m, p in zip(ms, paths) if p not in have]
        else:
            missing = [m["name"] for m, p in zip(ms, paths) if not os.path.lexists(p)]
        return (not missing, f"{len(ms) - len(missing)}/{len(ms)} entries present in {a['dest_dir']}"
                + ("\nmissing: " + ", ".join(missing[:10]) if missing else ""))
    return [Check(T("Every archive entry exists in the destination", "모든 항목이 대상 폴더에 존재"), api=check,
                  api_label="compare archive listing with destination"),
            Check(T("Destination listing", "대상 폴더 목록"), ["ls", "-la", "--", a["dest_dir"]])]


def _remote_extract(a, ctx):
    if _needs_api(a, ctx):
        raise V.ValidationError("archive", ENC_REMOTE)
    return [command_step(ctx, st.argv) for st in _extract_plan(a, ctx)]


def _extract_cli(a):
    arc, dest = shlex.quote(a["archive"]), shlex.quote(a["dest_dir"])
    fmt = A.detect(a["archive"])
    if fmt == "zip":
        return [f"7z x -spd -o{dest} {arc}   # prompts for the password if encrypted (unzip cannot open AES zips)"]
    if fmt == "7z":
        return [f"7z x -spd -o{dest} {arc}   # prompts for the password if encrypted"]
    return []


register(Action(
    id="archive.extract", area="compression", title=T("Extract", "압축 해제"), risk="medium",
    commands=["unzip", "tar", "7z"],
    summary=T("Extracts an archive. Member paths are checked for '..' and absolute paths first (zip-slip).",
              "압축을 해제합니다. 먼저 '..' 이나 절대 경로 항목이 없는지 검사합니다 (zip-slip 방지)."),
    params=[Param("archive", kind="path", required=True, validate=_archive),
            Param("dest_dir", kind="path", required=True, validate=_dest_dir),
            Param("password", kind="secret")],
    plan=_extract_plan, verify=_extract_verify, guards=_extract_guards, cli=_extract_cli,
    remote=lambda a, ctx: _remote_fmt({"password": a["password"], "format": A.detect(a["archive"])}) or _remote_extract(a, ctx),
))
