"""Backup (tar + SHA-256 sidecar + JSON manifest) and integrity (sha*sum) actions."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import socket
import stat
import tarfile
from shlex import quote as q

from .. import archive_api as A
from .. import policy
from .. import validators as V
from ..executor import listing, new_file
from ..registry import Action, Check, Guard, Param, Step, T, register
from ..remote import ansible_step, command_step
from .archive import LINKS, _real_dest, _some, in_lac_data, lac_data_guard, landing, made_first, private_output, replaced_guard, shared_folder

# Remote: the work of the local API steps done ON the target by fixed python3 programs (values only as argv, no shell).
META_PY = r'''import hashlib,json,os,socket,stat,sys,tarfile,datetime as d
a,label,src=sys.argv[1],sys.argv[2],json.loads(sys.argv[3]);h=hashlib.sha256()
# opened once, without waiting for the writer of a pipe that somebody put in its place
z=os.fdopen(os.open(a,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb");s=os.fstat(z.fileno())
if not stat.S_ISREG(s.st_mode):sys.exit(a+": not a regular file")
for c in iter(lambda:z.read(1<<20),b""):h.update(c)
h=h.hexdigest();z.seek(0)
def new(p):
  # a link that somebody put here must not be followed: remove what has the name, then create
  try:os.unlink(p)
  except FileNotFoundError:pass
  return os.fdopen(os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o666),"w")
with new(a+".sha256") as f:f.write(h+"  "+os.path.basename(a)+"\n")
with tarfile.open(fileobj=z) as t:m=t.getmembers()
j={"format":"lac-backup/1","label":label,"created":d.datetime.now().isoformat(timespec="seconds"),"host":socket.gethostname(),"sources":src,"archive":os.path.basename(a),"sha256":h,"size":s.st_size,"files":sum(1 for x in m if x.isfile()),"entries":len(m)}
j.update(json.loads(sys.argv[4]) if len(sys.argv)>4 else {})
with new(a+".lac.json") as f:json.dump(j,f,indent=2)
print("sha256",h)'''
SUMS_PY = r'''import hashlib,os,stat,sys
algo,out,mode,args=sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4:]
def walk(d):
  for r,ds,fs in os.walk(d):
    ds.sort()
    for f in sorted(fs):
      p=os.path.join(r,f)
      if os.path.isfile(p) and not os.path.islink(p) and os.access(p,os.R_OK) and p!=out:yield p
ps=args if mode=="files" else list(walk(args[0]))
# written under a new name, then renamed: a link that has the name of the list is replaced, never followed
tmp="%s.lac-%s"%(out,os.urandom(4).hex());old=os.lstat(out) if os.path.lexists(out) else None
try:
  with os.fdopen(os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o666),"wb") as o:
    if old and stat.S_ISREG(old.st_mode) and old.st_uid==os.geteuid():os.fchmod(o.fileno(),stat.S_IMODE(old.st_mode))
    for p in ps:
      h=hashlib.new(algo)
      with open(p,"rb") as f:
        for c in iter(lambda:f.read(1<<20),b""):h.update(c)
      e="\\" in p or "\n" in p or p.endswith("\r")   # the way sha256sum writes such names: one file stays one line
      if e:p=p.replace("\\","\\\\").replace("\n","\\n").replace("\r","\\r")
      o.write(("\\" if e else "").encode()+h.hexdigest().encode()+b"  "+os.fsencode(p)+b"\n")
  os.replace(tmp,out)
finally:
  if os.path.lexists(tmp):os.unlink(tmp)
print(len(ps),"line(s) written to",out)'''


def _remote_backup(a, ctx):
    p = backup_paths(a)
    return [command_step(ctx, s.argv) for s in _bk_plan(a, ctx) if s.argv] + \
        [command_step(ctx, ["python3", "-c", META_PY, p["archive"], a["label"], json.dumps(a["sources"]), json.dumps(_inc_meta(a, ctx))])]

COMP = {"gz": ("z", ".tar.gz"), "xz": ("J", ".tar.xz"), "none": ("", ".tar")}


def _paths(v, ctx):
    if not v:
        raise V.ValidationError("sources", "select at least one item")
    out = []
    for p in v:
        p = V.abs_path(p, "sources")
        if not ctx.executor.exists(p):
            raise V.ValidationError("sources", f"{p} does not exist")
        if not ctx.executor.access(p, "r"):
            raise V.ValidationError("sources", f"{p} is not readable by {ctx.app_user}")
        out.append(p)
    return out


def _label(v, ctx):
    v = str(v).strip()
    if not v or not all(c.isalnum() or c in "-_." for c in v) or len(v) > 60:
        raise V.ValidationError("label", "letters, digits, '-', '_', '.' (max 60)")
    return v


def backup_paths(a) -> dict:
    stamp = a.get("_stamp") or dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    a["_stamp"] = stamp
    name = f"{a['label']}-{stamp}{COMP[a['compression']][1]}"
    arc = os.path.join(a["dest_dir"], name)
    return {"archive": arc, "sha": arc + ".sha256", "manifest": arc + ".lac.json"}


def _inc(a, ctx) -> dict:
    """Incremental chain state (tar --listed-incremental): LABEL.snar next to the backups records what was saved; no snar
    (or new_chain) = level 0, a full dump; otherwise only what changed since the previous backup of the chain."""
    if "_inc" not in a:
        snar = os.path.join(a["dest_dir"], f"{a['label']}.snar")
        prev = None
        if not a["new_chain"] and ctx.executor.exists(snar):
            names = sorted(e["name"] for e in ctx.executor.list_dir(a["dest_dir"])
                           if e["name"].startswith(a["label"] + "-") and e["name"].endswith(".lac.json"))
            for n in reversed(names):
                try:
                    m = json.loads(ctx.executor.read_text(os.path.join(a["dest_dir"], n)))
                except (ValueError, OSError):
                    continue
                if m.get("incremental"):
                    prev = m
                    break
        a["_inc"] = {"snar": snar, "level": int(prev.get("level", 0)) + 1 if prev else 0, "reset": bool(prev is None and ctx.executor.exists(snar))}
    return a["_inc"]


def _inc_meta(a, ctx) -> dict:
    if not a["incremental"]:
        return {}
    i = _inc(a, ctx)
    return {"incremental": True, "level": i["level"], "snar": os.path.basename(i["snar"])}


def _write_meta(a, p, ctx):
    def api():
        with A.open_regular(p["archive"]) as f:           # once: the checksum and the list are of the same file
            h, size = A.sha256_of(f), os.fstat(f.fileno()).st_size
            f.seek(0)
            with tarfile.open(fileobj=f) as tf:
                members = tf.getmembers()
        new_file(p["sha"], f"{h}  {os.path.basename(p['archive'])}\n")
        manifest = {"format": "lac-backup/1", "label": a["label"], "created": dt.datetime.now().isoformat(timespec="seconds"),
                    "host": socket.gethostname(), "sources": a["sources"], "archive": os.path.basename(p["archive"]),
                    "sha256": h, "size": size,
                    "files": sum(1 for m in members if m.isfile()), "entries": len(members)} | _inc_meta(a, ctx)
        new_file(p["manifest"], json.dumps(manifest, indent=2))
        return f"sha256 {h}\nwrote {os.path.basename(p['sha'])} and {os.path.basename(p['manifest'])}"
    return api


def _bk_plan(a, ctx):
    p = backup_paths(a)
    rel = [s.lstrip("/") or "." for s in a["sources"]]
    flag = COMP[a["compression"]][0]
    # the archive holds copies of private files (0600 keys, 0700 folders): it is created private, tar keeps the mode
    shared = shared_folder(a["dest_dir"], ctx)
    steps = [] if shared else [Step(["install", "-m", "600", "--", "/dev/null", p["archive"]],
                                    note=T("Only the owner may read the backup", "백업은 소유자만 읽습니다"))]
    inc = []
    if a["incremental"]:
        i = _inc(a, ctx)
        if i["reset"]:
            steps.append(Step(["rm", "-f", "--", i["snar"]], note=T("New chain: forget what was saved (the next dump is level 0)",
                                                                   "새 체인: 저장 기록을 지움 (다음 덤프는 레벨 0)")))
        inc = [f"--listed-incremental={i['snar']}"]
    tar = [f"-c{flag}f", "-" if shared else p["archive"], *inc, "-C", "/", "--"] + rel
    return steps + [Step(private_output(p["archive"], ["tar", *tar]) if shared else ["tar", *tar], timeout=7200, ok_codes=(0, 1),
                         note=T("Paths are stored relative to / so they can be restored to their original location"
                                + ("" if not inc else f"; level {_inc(a, ctx)['level']}" + (" (full)" if _inc(a, ctx)['level'] == 0 else " (only changes since the previous one)")),
                                "경로를 / 기준 상대경로로 저장해 원래 위치로 복원할 수 있습니다"
                                + ("" if not inc else f"; 레벨 {_inc(a, ctx)['level']}" + (" (전체)" if _inc(a, ctx)['level'] == 0 else " (이전 백업 이후 변경분만)")))),
                    Step(api=_write_meta(a, p, ctx), api_label="hashlib.sha256 + write .sha256 and .lac.json manifest")]


def _bk_verify(a, ctx):
    p = backup_paths(a)
    return [Check(T("sha256sum -c (archive integrity)", "sha256sum -c (무결성)"), ["sha256sum", "-c", "--", p["sha"]],
                  lambda r: r.returncode == 0 and ": OK" in r.stdout, cwd=os.path.dirname(p["archive"])),
            Check(T("tar can read every entry", "tar 로 전체 항목 읽기"), ["tar", "-tf", p["archive"]])]


def _bk_guards(a, ctx):
    snar = os.path.join(a["dest_dir"], f"{a['label']}.snar")
    if a["incremental"] and ctx.executor.exists(snar):
        st = ctx.executor.stat(snar)
        if st.get("type") == "link" and st["owner"] != ctx.app_user:      # tar would write the snapshot to where it points
            return [Guard("deny", T(f"{snar} is a symbolic link that belongs to {st['owner']}. Remove it or choose another folder or label.",
                                    f"{snar} 는 {st['owner']} 계정이 만든 심볼릭 링크입니다. 지우거나 다른 폴더나 라벨을 고르세요."))]
    out = []
    if other := policy.changed_by_others(ctx.executor, a["dest_dir"], ctx.app_user):
        out.append(Guard("warn", T(f"Other accounts can change {other}: they cannot read the backup, but they can delete or replace it.",
                                   f"{other} 는 다른 계정도 바꿀 수 있는 폴더입니다. 백업을 읽지는 못하지만 지우거나 바꿔 놓을 수 있습니다.")))
    if any(os.path.normpath(a["dest_dir"]).startswith(s.rstrip("/") + "/") or a["dest_dir"] == s for s in a["sources"]):
        out.append(Guard("warn", T("The backup folder is inside a source; the backup may include itself.",
                                   "백업 폴더가 백업 대상 안에 있어 자기 자신을 포함할 수 있습니다.")))
    return out


register(Action(
    id="backup.create", area="backup", title=T("Create backup", "백업 생성"), risk="low", commands=["install", "tar", "sha256sum"],
    summary=T("tar -czf LABEL-DATE.tar.gz -C / paths…, then a .sha256 sidecar and JSON manifest for verification.",
              "tar -czf 라벨-날짜.tar.gz -C / 경로… 후 검증용 .sha256 파일과 JSON 매니페스트를 만듭니다."),
    params=[Param("sources", kind="list", required=True, validate=_paths),
            Param("dest_dir", kind="path", required=True, validate=_real_dest),
            Param("label", required=True, validate=_label),
            Param("compression", kind="choice", choices=list(COMP), default="gz"),
            Param("incremental", kind="bool", default=False), Param("new_chain", kind="bool", default=False)],
    plan=_bk_plan, verify=lambda a, ctx: _bk_verify(a, ctx) + ([Check(T("snapshot file (.snar) written", "스냅숏 파일(.snar) 기록됨"),
                                                                       ["stat", "-c", "%s bytes %n", _inc(a, ctx)["snar"]])] if a["incremental"] else []),
    remote=_remote_backup,
    cli=lambda a: [f"cd {q(a['dest_dir'])} && sha256sum -- {q(os.path.basename(backup_paths(a)['archive']))} > {q(os.path.basename(backup_paths(a)['sha']))}"],
    guards=_bk_guards,
    result=lambda a, ctx, steps: backup_paths(a),
))


def _bk_archive(v, ctx):
    v = V.abs_path(v, "archive")
    if not ctx.executor.exists(v) or not A.detect(v) or not A.detect(v).startswith("tar"):
        raise V.ValidationError("archive", "not a tar backup")
    return v


register(Action(
    id="backup.verify", area="backup", title=T("Verify backup", "백업 검증"), risk="read", readonly=True, commands=["sha256sum", "tar"],
    summary=T("sha256sum -c compares the archive with the stored checksum; tar -t reads every entry.",
              "sha256sum -c 로 저장된 체크섬과 비교하고 tar -t 로 전체 항목을 읽습니다."),
    params=[Param("archive", kind="path", required=True, validate=_bk_archive)],
    plan=lambda a, ctx: [Step(["sha256sum", "-c", "--", a["archive"] + ".sha256"], cwd=os.path.dirname(a["archive"])),
                         Step(["tar", "-tvf", a["archive"]], limits={"keep_running": True})],       # its exit code counts, not the list
    verify=lambda a, ctx: [Check(T("Checksum OK", "체크섬 일치"), ["sha256sum", "-c", "--", a["archive"] + ".sha256"],
                                 lambda r: ": OK" in r.stdout, cwd=os.path.dirname(a["archive"]))],
))


def _restore_dir(v, ctx):
    v = V.abs_path(v, "target")
    if in_lac_data(v, ctx):
        raise V.ValidationError("target", f"{v} is LAC's own data; LAC does not restore into it")
    if v != "/" and not ctx.executor.is_dir(v):
        raise V.ValidationError("target", "folder does not exist")
    return v


def _restore_check(a, ctx):
    def check():
        r = ctx.executor.run(["tar", "--compare", *_leave_out(a, ctx), "-f", a["archive"], "-C", a["target"]], timeout=7200, **listing(ctx.executor))
        bad = sorted({ln.split(": ", 1)[0] for ln in (r.stdout + r.stderr).splitlines()
                      if any(k in ln for k in ("Contents differ", "Size differs", "No such file", "File type differs"))})
        # an incremental backup holds the list of names of every folder: tar misses there what it was told to leave out
        bad = [n for n in bad if not any(m.startswith(n.rstrip("/") + "/") for m in a["_mine"])]
        ok = r.returncode in (0, 1) and not bad     # rc 1 also for mtime/owner differences, which restore may change
        return ok, ("no content differences between the archive and " + a["target"]) if ok else \
            ("differ: " + ", ".join(bad[:10]) if bad else (r.stderr.strip()[-300:] or f"rc={r.returncode}"))
    return Check(T("Restored files match the archive", "복원 파일이 백업과 일치"), api=check,
                 api_label=f"tar --compare -f {a['archive']} -C {a['target']} (content, size, missing)")


def _manifest(ctx, archive) -> dict:
    try:
        return json.loads(ctx.executor.read_text(archive + ".lac.json"))
    except (ValueError, OSError):
        return {}


def _extract(a, ctx) -> list[str]:
    inc = ["--listed-incremental=/dev/null"] if _manifest(ctx, a["archive"]).get("incremental") else []
    return ["tar", *_leave_out(a, ctx), "-xf", a["archive"], *inc, "-C", a["target"], "--no-same-owner"]


_TAR_ESC = {"a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v", "\\": "\\"}


def _tar_name(line: str) -> str:
    """A name of `tar -t` as it is in the archive: tar shows special characters as \\n, \\\\ or \\ooo."""
    if "\\" not in line:
        return line
    raw = re.sub(rb"\\([0-7]{3}|.)", lambda m: bytes([int(m[1], 8) & 255]) if len(m[1]) == 3 else _TAR_ESC.get(m[1].decode("latin1"), m[0].decode("latin1")).encode("latin1"),
                 os.fsencode(line))
    return os.fsdecode(raw)


def _leave_out(a, ctx) -> list[str]:
    """Options that keep tar away from LAC's own data. A backup of the whole home folder holds it too: writing an old audit log, accounts
    and keys over the live ones while LAC runs would destroy them, so everything else is restored and LAC says what is not."""
    if "_mine" not in a:
        _restore_names(a, ctx)
    return ["--anchored", "--no-wildcards", *[f"--exclude={n}" for n in a["_mine"]]] if a["_mine"] else []


def _restore_names(a, ctx) -> str | None:
    """Reads the list of the backup once (kept in `a`). -> what is wrong with it, or None."""
    r = ctx.executor.run(["tar", "-tf", a["archive"]], timeout=600, **listing(ctx.executor))
    names = [_tar_name(n) for n in r.stdout.split("\n") if n]
    a["_names"], a["_mine"], a["_outside"] = names, [], []
    bad = [n for n in names if n.startswith("/") or ".." in n.split("/")]
    if r.returncode or bad:
        return "unsafe member paths: " + ", ".join(bad[:10]) if bad else f"cannot read archive: {r.stderr.strip()[-200:]}"
    links = []          # what the archive puts below a link of its own lands where that link points; only possible to reach LAC from above it
    root = ctx.executor.realpath(a["target"])
    if any(policy.is_under(os.path.realpath(o), root) for o in policy.lac_own_paths(ctx)):
        try:
            links = [m["name"] for m in A.list_members(a["archive"]) if m["method"] in LINKS]
        except (OSError, tarfile.TarError, EOFError) as e:
            return f"cannot read archive: {e}"
    a["_replaced"] = []
    a["_mine"], a["_outside"] = landing(ctx, a["target"], names, links, made_first((n, n.endswith("/")) for n in names), a["_replaced"])
    # --exclude goes by the name as it is written in the archive: what is written in another way could not be left out
    a["_new_links"] = bool(set(a["_mine"]) & {os.path.normpath(n) for n in links}) or \
        bool(a["_mine"]) and any(os.path.normpath(n) != n.rstrip("/") for n in names)
    return None


def _would_lose_lac(a, ctx) -> list[str]:
    """An incremental backup also removes what a folder did not hold when it was saved. -> LAC's folders that would go that way."""
    root, have = ctx.executor.realpath(a["target"]), {os.path.normpath(n) for n in a["_names"]}
    lost = []
    for own in map(os.path.realpath, policy.lac_own_paths(ctx)):
        if not policy.is_under(own, root) or not os.path.lexists(own):
            continue
        parts = os.path.relpath(own, root).split("/")
        if any((os.path.normpath("/".join(parts[:i]) or ".")) in have and "/".join(parts[:i + 1]) not in have for i in range(len(parts))):
            lost.append(own)
    return lost


def _restore_guards(a, ctx):
    msg = _restore_names(a, ctx)
    if msg:
        return [Guard("deny", T(msg, msg))]
    m = _manifest(ctx, a["archive"])
    if m.get("incremental") and (lost := _would_lose_lac(a, ctx)):
        return [Guard("deny", T(f"This incremental backup was made before {_some(lost)} existed. Restoring it here would delete LAC's own data. "
                                "Restore it into an empty folder and copy what you need.",
                                f"이 증분 백업은 {_some(lost)} 가 생기기 전에 만든 것입니다. 여기에 복원하면 LAC 자체 데이터가 지워집니다. "
                                "빈 폴더에 복원한 뒤 필요한 것만 복사하세요."))]
    g = [Guard("warn", T(f"Incremental level {m.get('level')}: restore level 0 first, then every later level of the chain in order. "
                         "tar -g /dev/null also deletes files in the saved folders that were deleted before this backup.",
                         f"증분 레벨 {m.get('level')}: 레벨 0 부터 체인의 다음 레벨을 순서대로 복원하세요. "
                         "tar -g /dev/null 은 이 백업 전에 지워진 파일을 저장된 폴더에서 다시 지웁니다."))] if m.get("incremental") else []
    if a["_mine"]:
        if len(a["_mine"]) > 50 or a["_new_links"]:
            return [lac_data_guard(a["_mine"])]
        g.append(Guard("warn", T(f"Not restored, because it is LAC's own data (accounts, audit log, keys) or LAC itself: {_some(a['_mine'])}. "
                                 "Everything else is. To bring LAC's data back, stop LAC first and unpack that part with tar.",
                                 f"LAC 자체 데이터(계정, 감사 기록, 키)나 LAC 프로그램이라 복원하지 않습니다: {_some(a['_mine'])}. "
                                 "나머지는 모두 복원합니다. LAC 데이터를 되돌리려면 먼저 LAC 를 멈추고 그 부분만 tar 로 푸세요.")))
    if a["_replaced"]:
        g.append(replaced_guard(a["_replaced"]))
    if a["_outside"] and a["target"] != "/":
        real = ctx.executor.realpath(os.path.join(a["target"], os.path.dirname(a["_outside"][0].rstrip("/"))))
        g.append(Guard("confirm", T(f"A link in {a['target']} leads out of it: {_some(a['_outside'])} would be written into {real}.",
                                    f"{a['target']} 안의 링크가 폴더 밖을 가리킵니다: {_some(a['_outside'])} 항목은 {real} 에 써집니다.")))
    if a["target"] == "/":
        return g + [Guard("retype", T("Restore to ORIGINAL locations: existing files with the same path are overwritten.",
                                      "원래 위치로 복원: 같은 경로의 기존 파일을 덮어씁니다."), retype="restore")]
    return g + [Guard("confirm", T(f"Restore into {a['target']}.", f"{a['target']} 에 복원합니다."))]


register(Action(
    id="backup.restore", area="backup", title=T("Restore backup", "백업 복원"), risk="high", commands=["tar"],
    summary=T("tar -xf ARCHIVE -C TARGET. Target '/' restores original paths.", "tar -xf 백업 -C 대상. 대상이 '/' 이면 원래 경로로 복원합니다."),
    params=[Param("archive", kind="path", required=True, validate=_bk_archive),
            Param("target", kind="path", required=True, validate=_restore_dir)],
    plan=lambda a, ctx: [Step(["sha256sum", "-c", "--", a["archive"] + ".sha256"], cwd=os.path.dirname(a["archive"]),
                              note=T("Verify integrity before restoring", "복원 전 무결성 확인")),
                         Step(_extract(a, ctx), timeout=7200)],
    verify=lambda a, ctx: [_restore_check(a, ctx)], guards=_restore_guards,
    remote=lambda a, ctx: [ansible_step(ctx, "ansible.builtin.command", {"argv": ["sha256sum", "-c", "--", os.path.basename(a["archive"]) + ".sha256"],
                                                                         "chdir": os.path.dirname(a["archive"])}),
                           command_step(ctx, _extract(a, ctx))],
))


# ------------------------------------------------------------------ rsync mirror
def _sync_src(v, ctx):
    v = V.abs_path(v, "source").rstrip("/") or "/"
    if not ctx.executor.is_dir(v) or not ctx.executor.access(v, "r"):
        raise V.ValidationError("source", f"{v} is not a readable folder")
    return v


def _sync_dest(v, ctx):
    v = V.abs_path(v, "dest").rstrip("/")
    if not v or policy.hard_denied(v, ctx.executor) or v in ("/", "/etc", "/usr", "/var", "/home", "/root", "/boot"):
        raise V.ValidationError("dest", f"{v or '/'} is not allowed as a mirror target")
    if in_lac_data(v, ctx, contains=True):      # rsync --delete would remove LAC's audit log, accounts, inventory, key
        raise V.ValidationError("dest", f"{v} is or holds LAC's own data; it is not a mirror target")
    parent = os.path.dirname(v)
    writable = v if ctx.executor.is_dir(v) else parent    # rsync creates the last component itself
    if not ctx.executor.is_dir(parent) or not ctx.executor.access(writable, "w"):
        raise V.ValidationError("dest", f"{v}: the folder (or its parent) must exist and be writable by {ctx.app_user}")
    return v


def _rsync(a, dry: bool) -> list[str]:
    # trailing slash on the source = copy its CONTENTS into dest (without it rsync would create dest/NAME)
    return ["rsync", "-a", "--itemize-changes", *(["--delete"] if a["delete"] else []), *(["--dry-run"] if dry else []),
            "--", a["source"].rstrip("/") + "/", a["dest"] + "/"]


def _pending(a, ctx) -> tuple[list[str], str]:
    """What rsync would still do (dry run): itemized lines, none = mirror in sync; and why the list may not be complete ("" = it is).
    With a file or folder that it cannot read rsync ends with 23 or 24, but it has listed the deletions, and the real run does them."""
    r = ctx.executor.run(_rsync(a, True), timeout=600, **listing(ctx.executor))
    why = "" if r.returncode == 0 else next((ln.strip() for ln in r.stderr.splitlines() if ln.strip()), "")[:300] or f"rsync rc={r.returncode}"
    return [ln for ln in r.stdout.splitlines() if ln.strip() and not ln.startswith(".d..t")], why


def _in_sync(a, ctx) -> bool:
    todo, why = _pending(a, ctx)
    return not todo and not why


def _sync_guards(a, ctx):
    if a["source"] == a["dest"] or policy.is_under(a["dest"], a["source"]) or policy.is_under(a["source"], a["dest"]):
        return [Guard("deny", T("Source and destination must not contain each other.", "원본과 대상이 서로를 포함하면 안 됩니다."))]
    if not a["delete"] or a["dry_run"]:
        return []
    todo, why = _pending(a, ctx)
    gone = [ln.split(" ", 1)[1].strip() for ln in todo if ln.startswith("*deleting")]
    out = [Guard("confirm", T(f"--delete removes {len(gone)} item(s) in {a['dest']} that are not in the source: {_some(gone, 8)}",
                              f"--delete 가 원본에 없는 {a['dest']} 의 항목 {len(gone)}개를 지웁니다: {_some(gone, 8)}"))] if gone else []
    if why:
        out.append(Guard("confirm", T(f"rsync could not read everything, so this list may be incomplete and --delete may remove more: {why}",
                                      f"rsync 가 일부를 읽지 못해 목록이 완전하지 않을 수 있고, --delete 가 더 지울 수 있습니다: {why}")))
    return out


register(Action(
    id="backup.sync", area="backup", title=T("Mirror folder (rsync)", "폴더 미러링 (rsync)"), risk="medium", commands=["rsync"],
    summary=T("rsync -a SRC/ DEST/ copies only what differs (archive mode keeps permissions, times, links); --delete also removes "
              "files that no longer exist in SRC; --dry-run -i lists what would change without changing anything.",
              "rsync -a 원본/ 대상/ 은 다른 부분만 복사합니다 (아카이브 모드: 권한·시각·링크 유지). --delete 는 원본에 없는 파일도 지우고, "
              "--dry-run -i 는 아무것도 바꾸지 않고 바뀔 내용만 보여줍니다."),
    params=[Param("source", kind="path", required=True, validate=_sync_src), Param("dest", kind="path", required=True, validate=_sync_dest),
            Param("delete", kind="bool", default=False), Param("dry_run", kind="bool", default=True)],
    plan=lambda a, ctx: [Step(_rsync(a, a["dry_run"]), timeout=7200, note=T("--dry-run: nothing is changed", "--dry-run: 아무것도 바뀌지 않음") if a["dry_run"] else None)],
    remote=lambda a, ctx: [command_step(ctx, _rsync(a, a["dry_run"]))],
    precheck=lambda a, ctx: None if a["dry_run"] or not ctx.executor.is_dir(a["dest"]) or not _in_sync(a, ctx)
    else T("Already in sync (rsync --dry-run lists nothing).", "이미 동기화됨 (rsync --dry-run 결과 없음)."),
    verify=lambda a, ctx: [] if a["dry_run"] else [
        Check(T("rsync --dry-run lists nothing left to do", "rsync --dry-run 에 남은 작업 없음"), _rsync(a, True),
              lambda r: r.returncode == 0 and not [ln for ln in r.stdout.splitlines() if ln.strip() and not ln.startswith(".d..t")])],
    guards=_sync_guards,
))


# ------------------------------------------------------------------ integrity
ALGOS = {"sha256": "sha256sum", "sha512": "sha512sum", "sha1": "sha1sum", "md5": "md5sum"}


def _files(v, ctx):
    if not v:
        raise V.ValidationError("paths", "select at least one file")
    out = []
    for p in v:
        p = V.abs_path(p, "paths")
        if not ctx.executor.exists(p) or ctx.executor.stat(p, follow=True)["type"] != "file":
            raise V.ValidationError("paths", f"{p} is not a regular file")
        if not ctx.executor.access(p, "r"):
            raise V.ValidationError("paths", f"{p} is not readable")
        out.append(p)
    return out


_SUM_ESC = {"\\\\": "\\", "\\n": "\n", "\\r": "\r"}


def _sum_line(digest: str, path: str) -> str:
    """One line of a checksum list, like sha256sum writes it. A name with a line break would otherwise become two lines, and the second
    one could be a made-up entry; so a line that begins with a backslash holds an escaped name."""
    if "\\" in path or "\n" in path or path.endswith("\r"):
        return "\\" + digest + "  " + path.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r") + "\n"
    return f"{digest}  {path}\n"


def _sum_name(name: str, escaped: bool) -> str:
    return re.sub(r"\\[\\nr]", lambda m: _SUM_ESC[m[0]], name) if escaped else name


def _parse_sums(text: str) -> list[dict]:
    """HASH, a space, a space or '*' (binary), NAME. Only a line feed ends a line."""
    res = []
    for line in text.split("\n"):
        if m := re.match(r"(\\?)([0-9a-fA-F]{32,128}) [ *](.+)", line, re.S):
            res.append({"hash": m[2], "path": _sum_name(m[3], bool(m[1]))})
    return res


def _write_list(path: str, lines) -> int:
    """Written under a new name, then renamed: a link that has the name is replaced, never followed, and a list that was there stays whole
    until the new one is finished. The account's own file keeps its mode. -> number of lines"""
    tmp, n = f"{path}.lac-{os.urandom(4).hex()}", 0
    old = os.lstat(path) if os.path.lexists(path) else None
    try:
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o666), "wb") as f:
            if old and stat.S_ISREG(old.st_mode) and old.st_uid == os.geteuid():
                os.fchmod(f.fileno(), stat.S_IMODE(old.st_mode))
            for ln in lines:
                f.write(os.fsencode(ln))
                n += 1
        os.replace(tmp, path)
    finally:
        if os.path.lexists(tmp):
            os.unlink(tmp)
    return n


def _output_file(field):
    """A file LAC writes for the user: not LAC's own data (audit log, admin account, keys) and not a protected system file."""
    def f(v, ctx):
        v = V.abs_path(v, field)
        if policy.hard_denied(v, ctx.executor, ctx=ctx):
            raise V.ValidationError(field, f"{v} is protected by LAC; choose another file")
        return v
    return f


def _overwrite_guard(field):
    def guards(a, ctx):
        f, ex = a[field], ctx.executor
        if not f or not ex.exists(f):
            return []
        if ex.stat(f).get("type") == "link":
            real = ex.realpath(f)
            return [Guard("confirm", T(f"{f} is a symbolic link to {real}. The link is replaced by a new file; {real} is not changed.",
                                       f"{f} 는 {real} 를 가리키는 심볼릭 링크입니다. 링크를 새 파일로 바꾸며 {real} 는 바뀌지 않습니다."))]
        return [Guard("confirm", T(f"Overwrite {f}.", f"{f} 를 덮어씁니다."))]
    return guards


def _save_sums(a):
    def api():
        def digest(p):
            h = hashlib.new(a["algorithm"])
            with A.open_regular(p) as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            return h.hexdigest()
        n = _write_list(a["save_to"], (_sum_line(digest(p), p) for p in a["paths"]))
        return f"wrote {n} line(s) to {a['save_to']}"
    return api


register(Action(
    id="integrity.hash", area="integrity", title=T("Compute hashes", "해시 계산"), risk="read", commands=list(ALGOS.values()),
    summary=T("sha256sum FILE… prints one 'HASH  PATH' line per file.", "sha256sum 파일… 은 파일마다 '해시  경로' 한 줄을 출력합니다."),
    params=[Param("paths", kind="list", required=True, validate=_files),
            Param("algorithm", kind="choice", choices=list(ALGOS), default="sha256"),
            Param("save_to", kind="path", validate=_output_file("save_to"))],
    guards=_overwrite_guard("save_to"),
    plan=lambda a, ctx: [Step([ALGOS[a["algorithm"]], "--"] + a["paths"], timeout=3600)]
    + ([Step(api=_save_sums(a), api_label=f"hashlib.{a['algorithm']} → write {a['save_to']}")] if a["save_to"] else []),
    verify=lambda a, ctx: [Check(T("Checksum file verifies", "체크섬 파일 검증"), [ALGOS[a["algorithm"]], "-c", "--", a["save_to"]])] if a["save_to"] else [],
    cli=lambda a: [f"{ALGOS[a['algorithm']]} -- {' '.join(map(q, a['paths']))} > {q(a['save_to'])}"] if a["save_to"] else [],
    remote=lambda a, ctx: [command_step(ctx, [ALGOS[a["algorithm"]], "--"] + a["paths"])]
    + ([command_step(ctx, ["python3", "-c", SUMS_PY, a["algorithm"], a["save_to"], "files"] + a["paths"])] if a["save_to"] else []),
    result=lambda a, ctx, steps: {"hashes": _parse_sums(steps[0].stdout) if steps else []},
))


def _hex(v, ctx):
    v = str(v).strip().lower()
    if not v or not all(c in "0123456789abcdef" for c in v) or len(v) not in (32, 40, 64, 128):
        raise V.ValidationError("expected", "expected a hex digest (MD5 32, SHA-1 40, SHA-256 64, SHA-512 128 chars)")
    return v


def _compare_plan(a, ctx):
    return [Step([ALGOS[a["algorithm"]], "--", a["path"]])]


register(Action(
    id="integrity.compare", area="integrity", title=T("Compare with expected hash", "기존 해시와 비교"), risk="read", readonly=True,
    commands=list(ALGOS.values()),
    summary=T("Computes the hash and compares it with the expected value (e.g. from a download page).",
              "해시를 계산해 기대 값(예: 다운로드 페이지의 값)과 비교합니다."),
    params=[Param("path", kind="path", required=True, validate=lambda v, c: _files([v], c)[0]),
            Param("expected", required=True, validate=_hex),
            Param("algorithm", kind="choice", choices=list(ALGOS), default="sha256")],
    plan=_compare_plan,
    verify=lambda a, ctx: [Check(T("Hash matches the expected value", "해시가 기대 값과 일치"), [ALGOS[a["algorithm"]], "--", a["path"]],
                                 lambda r: r.stdout.split()[0].lstrip("\\") == a["expected"] if r.stdout else False)],
    cli=lambda a: [f"echo {q(a['expected'] + '  ' + a['path'])} | {ALGOS[a['algorithm']]} -c"],
))


def _baseline_api(a):
    def api():
        def lines():                   # not the list itself, if it lies in this folder
            for root, dirs, files in os.walk(a["directory"]):
                dirs.sort()
                for f in sorted(files):
                    p = os.path.join(root, f)
                    if os.path.isfile(p) and not os.path.islink(p) and os.access(p, os.R_OK) and p != a["baseline"] and not p.startswith(a["baseline"] + ".lac-"):
                        yield _sum_line(A.sha256_file(p), p)
        return f"{_write_list(a['baseline'], lines())} files hashed into {a['baseline']}"
    return api


def _dir(v, ctx):
    v = V.abs_path(v, "directory")
    if not ctx.executor.is_dir(v):
        raise V.ValidationError("directory", "not a folder")
    return v


register(Action(
    id="integrity.baseline_create", area="integrity", title=T("Create baseline", "기준선 생성"), risk="low", commands=["find", "sha256sum"],
    summary=T("Records the SHA-256 of every file in a folder, to detect later changes (like a tiny Tripwire/AIDE).",
              "폴더 내 모든 파일의 SHA-256 을 기록해 이후 변경을 탐지합니다 (작은 Tripwire/AIDE)."),
    params=[Param("directory", kind="path", required=True, validate=_dir),
            Param("baseline", kind="path", required=True, validate=_output_file("baseline"))],
    plan=lambda a, ctx: [Step(api=_baseline_api(a), api_label=f"os.walk + hashlib.sha256 → {a['baseline']}")],
    verify=lambda a, ctx: [Check(T("sha256sum -c accepts the baseline", "sha256sum -c 로 기준선 확인"), ["sha256sum", "-c", "--quiet", "--", a["baseline"]])],
    cli=lambda a: [f"find {q(a['directory'])} -type f -exec sha256sum {{}} + > {q(a['baseline'])}"],
    remote=lambda a, ctx: [command_step(ctx, ["python3", "-c", SUMS_PY, "sha256", a["baseline"], "tree", a["directory"]])],
    guards=_overwrite_guard("baseline"),
))


def _baseline_file(v, ctx):
    v = V.abs_path(v, "baseline")
    if not ctx.executor.exists(v):
        raise V.ValidationError("baseline", "does not exist")
    return v


def _new_files_check(a, ctx):
    def check():
        known = {e["path"] for e in _parse_sums(ctx.executor.read_text(a["baseline"]))}
        root = os.path.commonpath(sorted({os.path.dirname(p) for p in known})) if known else os.path.dirname(a["baseline"])
        r = ctx.executor.run(["find", root, "-type", "f", "-print0"], timeout=600, **listing(ctx.executor))
        new = [p for p in r.stdout.split("\0") if p and p not in known and p != a["baseline"]]
        return not new, (f"{len(new)} new file(s) under {root}:\n" + "\n".join(new[:50])) if new else f"no new files under {root}"
    return Check(T("No new files since the baseline", "기준선 이후 새 파일 없음"), api=check, api_label="find <baseline folder> -type f vs the baseline list")


def _check_lines(text: str) -> list[dict]:
    """`sha256sum -c`: NAME: OK | FAILED | FAILED open or read; a line that begins with a backslash holds an escaped name."""
    out = []
    for ln in text.split("\n"):
        name, sep, state = ln.rpartition(": ")
        if sep:
            out.append({"path": _sum_name(name[1:], True) if name.startswith("\\") else name, "state": state})
    return out


register(Action(
    id="integrity.baseline_check", area="integrity", title=T("Check against baseline", "기준선과 비교"), risk="read", readonly=True,
    commands=["sha256sum"],
    summary=T("sha256sum -c BASELINE reports OK / FAILED (modified) / missing files.", "sha256sum -c 기준선 은 OK / FAILED(변경) / 누락 파일을 보고합니다."),
    params=[Param("baseline", kind="path", required=True, validate=_baseline_file)],
    plan=lambda a, ctx: [Step(["sha256sum", "-c", "--", a["baseline"]], ok_codes=(0, 1), timeout=3600, limits=listing(ctx.executor))],
    verify=lambda a, ctx: [Check(T("All files unchanged", "모든 파일 변경 없음"), ["sha256sum", "-c", "--quiet", "--", a["baseline"]]),
                           _new_files_check(a, ctx)],
    result=lambda a, ctx, steps: {"lines": _check_lines(steps[0].stdout) if steps else []},
))
