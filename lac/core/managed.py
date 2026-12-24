"""LAC-managed blocks in configuration files.

LAC only ever edits the text between `# BEGIN LAC <id>` and `# END LAC <id>`; everything else in the file (what the admin
wrote by hand) is kept. Locally the new file is written next to the original, checked with the program's own validator
(`%s` = the candidate file) and only then moved into place, keeping `<file>.lac-bak`. Remotely the same is done by
ansible.builtin.blockinfile (same markers, `validate`, `backup`), so both paths produce identical files.
"""
from __future__ import annotations

import bisect
import contextlib
import errno
import os
import re
import stat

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


def _trusted_folder(fd: int) -> bool:
    """Nobody but root (or this account itself) can put a link into the folder."""
    st = os.fstat(fd)
    return st.st_uid in (0, os.geteuid()) and not st.st_mode & 0o022


def open_folder(path: str) -> int:
    """The folder `path`, opened one name at a time from "/" (O_PATH). A link on the way is followed only where nobody but root
    could have put it: in a folder that a service account may write to, it can change between two looks at the same name."""
    fd = os.open("/", os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
    todo, links = [p for p in path.split("/") if p], 0
    try:
        while todo:
            name = todo.pop(0)
            try:
                nfd = os.open(name, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
            except OSError as e:
                if e.errno not in (errno.ELOOP, errno.ENOTDIR) or not stat.S_ISLNK(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode):
                    raise
                target, links = os.readlink(name, dir_fd=fd), links + 1
                if links > 20 or not _trusted_folder(fd):
                    raise RuntimeError(f"{path}: '{name}' is a symbolic link (-> {target}) in a folder that other accounts can write to; "
                                       "not followed, nothing was changed") from None
                todo = [p for p in target.split("/") if p] + todo
                nfd = os.open("/" if target.startswith("/") else ".", os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC, dir_fd=fd)
            os.close(fd)
            fd = nfd
        return fd
    except BaseException:
        os.close(fd)
        raise


class Original:
    """The file that root is about to replace. It is opened once, never through a link, and content, owner and mode are all taken
    from that open file: root edits files in folders that a service account may write to (/var/lib/bind is root:bind 0775), and
    there the name can become a link to /usr/bin/su between two looks. New files are created in the same open folder."""

    def __init__(self, path: str):
        self.path, self.name = path, os.path.basename(path)
        self.data: bytes | None = None          # None = there is no such file yet
        self.st: os.stat_result | None = None
        self.dir = open_folder(os.path.dirname(path))
        try:
            self._read()
        except BaseException:
            os.close(self.dir)
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        os.close(self.dir)

    def _read(self) -> None:
        try:
            fd = os.open(self.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC, dir_fd=self.dir)
        except FileNotFoundError:
            return
        except OSError as e:
            if e.errno == errno.ELOOP:
                try:
                    target = os.readlink(self.name, dir_fd=self.dir)
                except OSError:
                    target = "changed meanwhile"
                raise RuntimeError(f"{self.path} is a symbolic link (-> {target}). LAC does not edit through links: edit the real "
                                   "file, or put a regular file here. Nothing was changed") from None
            raise
        with os.fdopen(fd, "rb") as f:
            self.st = os.fstat(f.fileno())
            if not stat.S_ISREG(self.st.st_mode):
                raise RuntimeError(f"{self.path} is not a regular file; nothing was changed")
            self.data = f.read()

    def text(self) -> str:
        return (self.data or b"").decode(errors="surrogateescape")

    def beside(self, suffix: str, data: bytes, mode: int = 0o644, keep_times: bool = False) -> str:
        """Write <path><suffix> as a NEW file with the owner and permissions of the original, and return its path.

        A link planted at that name is not followed: the old name is removed, the file is created with O_EXCL|O_NOFOLLOW, and owner
        and mode are set on the open file. Only rwx permissions are taken over: a configuration file is never setuid."""
        name = self.name + suffix
        self.remove(suffix)
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=self.dir)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            if self.st:
                os.fchown(f.fileno(), self.st.st_uid, self.st.st_gid)
            os.fchmod(f.fileno(), self.st.st_mode & 0o777 if self.st else mode)
            if self.st and keep_times:
                os.utime(f.fileno(), ns=(self.st.st_atime_ns, self.st.st_mtime_ns))
        return self.path + suffix

    def remove(self, suffix: str) -> None:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(self.name + suffix, dir_fd=self.dir)

    def replace_with(self, suffix: str) -> None:
        """Move <path><suffix> into place, unless the original has become another file or was written to meanwhile."""
        try:
            now = os.stat(self.name, dir_fd=self.dir, follow_symlinks=False)
        except FileNotFoundError:
            now = None
        same = lambda s: s and (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)  # noqa: E731
        if same(now) != same(self.st):
            self.remove(suffix)
            raise RuntimeError(f"{self.path} changed while LAC was editing it; nothing was replaced. Try again")
        os.replace(self.name + suffix, self.name, src_dir_fd=self.dir, dst_dir_fd=self.dir)


def apply_local(ex, path: str, mid: str, block: str | None, validate: list[str] | None = None, mode: int = 0o644, c: str = "#") -> str:
    """Write the block into `path` (validated candidate -> rename). Raises RuntimeError with the validator output."""
    with Original(path) as orig:
        old = orig.text()
        new = replace_block(old, mid, block, c)
        if new == old:
            return f"{path}: block '{mid}' already as requested (unchanged)"
        tmp = orig.beside(".lac-new", new.encode(errors="surrogateescape"), mode)
        if validate:
            r = ex.run([a.replace("%s", tmp) for a in validate])
            if r.returncode != 0:
                orig.remove(".lac-new")
                raise RuntimeError(f"validation failed ({' '.join(validate)}), file not changed:\n{(r.stdout + r.stderr).strip()}")
        if orig.st:
            orig.beside(".lac-bak", orig.data, keep_times=True)
        orig.replace_with(".lac-new")
        return f"{path}: block '{mid}' {'removed' if block is None else 'written'}" + (" (backup .lac-bak)" if orig.st else " (new file)")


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
