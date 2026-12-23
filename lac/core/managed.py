"""LAC-managed blocks in configuration files.

LAC only ever edits the text between `# BEGIN LAC <id>` and `# END LAC <id>`; everything else in the file (what the admin
wrote by hand) is kept. Locally the new file is written next to the original, checked with the program's own validator
(`%s` = the candidate file) and only then moved into place, keeping `<file>.lac-bak`. Remotely the same is done by
ansible.builtin.blockinfile (same markers, `validate`, `backup`), so both paths produce identical files.
"""
from __future__ import annotations

import bisect
import os
import re

from .registry import Step, T
from .remote import ansible_step, command_step


def markers(mid: str, c: str = "#") -> tuple[str, str]:
    return f"{c} BEGIN LAC {mid}", f"{c} END LAC {mid}"


def replace_block(text: str, mid: str, block: str | None, c: str = "#") -> str:
    """Return text with block `mid` replaced (appended if missing, removed if block is None)."""
    b, e = markers(mid, c)
    pat = re.compile(rf"^{re.escape(b)}\n.*?^{re.escape(e)}\n?", re.S | re.M)
    new = "" if block is None else f"{b}\n{block.rstrip()}\n{e}\n"
    if pat.search(text):
        return pat.sub(lambda _: new, text, count=1)
    if block is None:
        return text
    return text + ("" if not text or text.endswith("\n") else "\n") + new


def blocks(text: str, c: str = "#") -> dict[str, str]:
    """All LAC blocks in a file: {id: content}."""
    marks = list(re.finditer(rf"^{re.escape(c)} (BEGIN|END) LAC (.+)$", text, re.M))
    ends, out, after = {}, {}, 0
    for m in marks:
        if m[1] == "END":
            ends.setdefault(m[2], []).append(m)
    for m in marks:          # each block ends at the next END line with its own id
        if m[1] == "BEGIN" and m.start() >= after:
            same = ends.get(m[2], [])
            i = bisect.bisect(same, m.end(), key=re.Match.start)
            if i < len(same):
                out[m[2]] = text[m.end() + 1:same[i].start()]
                after = same[i].end()
    return out


def write_beside(path: str, suffix: str, data: bytes, like: os.stat_result | None, mode: int = 0o644, keep_times: bool = False) -> str:
    """Write <path><suffix> as a NEW file with the owner and mode of `like`, and return its name.

    Root does this in folders that a service account may write to (/var/lib/bind is root:bind 0775). A symlink planted at
    that name must not be followed: the old name is removed, the file is created with O_EXCL|O_NOFOLLOW, and owner and mode
    are set on the open descriptor, never through the name."""
    tmp = path + suffix
    try:
        os.unlink(tmp)
    except FileNotFoundError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        if like:
            os.fchown(f.fileno(), like.st_uid, like.st_gid)
        os.fchmod(f.fileno(), like.st_mode & 0o7777 if like else mode)
        if like and keep_times:
            os.utime(f.fileno(), ns=(like.st_atime_ns, like.st_mtime_ns))
    return tmp


def apply_local(ex, path: str, mid: str, block: str | None, validate: list[str] | None = None, mode: int = 0o644, c: str = "#") -> str:
    """Write the block into `path` (validated candidate -> rename). Raises RuntimeError with the validator output."""
    old = open(path).read() if os.path.exists(path) else ""
    new = replace_block(old, mid, block, c)
    if new == old:
        return f"{path}: block '{mid}' already as requested (unchanged)"
    st = os.stat(path) if os.path.exists(path) else None
    tmp = write_beside(path, ".lac-new", new.encode(errors="surrogateescape"), st, mode)
    if validate:
        r = ex.run([a.replace("%s", tmp) for a in validate])
        if r.returncode != 0:
            os.unlink(tmp)
            raise RuntimeError(f"validation failed ({' '.join(validate)}), file not changed:\n{(r.stdout + r.stderr).strip()}")
    if st:
        with open(path, "rb") as f:
            write_beside(path, ".lac-bak", f.read(), st, keep_times=True)
    os.replace(tmp, path)
    return f"{path}: block '{mid}' {'removed' if block is None else 'written'}" + (" (backup .lac-bak)" if st else " (new file)")


def root_api(fn):
    """Mark an internal API step the root helper may run: a file edit implemented in the root-owned core copy. No other API step."""
    fn.lac_managed = True
    return fn


def step(ctx, path: str, mid: str, block: str | None, validate: list[str] | None = None, c: str = "#") -> Step:
    """Local: internal API step (runs as root in the helper). Remote: use remote_step()."""
    return Step(api=root_api(lambda: apply_local(ctx.executor, path, mid, block, validate, c=c)),
                api_label=f"{'remove' if block is None else 'write'} LAC block '{mid}' in {path}"
                          + (f", validated with {' '.join(validate)}" if validate else ""))


def remote_step(ctx, path: str, mid: str, block: str | None, validate: list[str] | None = None, c: str = "#", backup: bool = True,
                mode: str | None = None) -> Step:
    args = {"path": path, "marker": c + " {mark} LAC " + mid, "backup": backup}
    if mode:
        args["mode"] = mode
    if block is None:
        args["state"] = "absent"
    else:
        args.update(block=block.rstrip(), create=True)
    if validate:
        args["validate"] = " ".join(validate)
    return ansible_step(ctx, "ansible.builtin.blockinfile", args, become=True)


def remote_staged(ctx, path: str, mid: str, block: str | None, validate: list[str], c: str = "#") -> list[Step]:
    """Remote write for validators confined by AppArmor to their config directory (dhcpd: /etc/dhcp/**), which cannot read
    blockinfile's temp file: copy to <path>.lac-new next to the original, edit that, validate it there, then move it into
    place (backup <path>.lac-bak). A failed validation stops the plan before the original is touched."""
    staged = f"{path}.lac-new"
    args = {"path": staged, "marker": c + " {mark} LAC " + mid}
    args.update({"state": "absent"} if block is None else {"block": block.rstrip(), "create": True})
    return [command_step(ctx, ["cp", "-p", "--", path, f"{path}.lac-bak"], become=True),
            command_step(ctx, ["cp", "-p", "--", path, staged], become=True),
            ansible_step(ctx, "ansible.builtin.blockinfile", args, become=True),
            command_step(ctx, [a.replace("%s", staged) for a in validate], become=True),
            command_step(ctx, ["mv", "-f", "--", staged, path], become=True)]


def cli_note(path: str, mid: str) -> dict:
    b, e = markers(mid)
    return T(f"Edit {path}: the lines between '{b}' and '{e}'", f"{path} 편집: '{b}' 와 '{e}' 사이의 줄")
