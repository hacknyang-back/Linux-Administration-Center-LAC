"""Configuration / text file editor core (STDLIB ONLY: the root helper imports a root-owned copy of it).

Reading
  * The same reader runs locally (in the LAC process, as the LAC account) and on a remote server (`python3 -I -c READ_PY`
    over SSH, as the SSH account): every path component is opened with O_PATH|O_NOFOLLOW from "/" (a symbolic link
    anywhere in the path is reported, never followed), the file itself with O_NOFOLLOW|O_NONBLOCK and checked with fstat
    (regular file only; FIFOs, devices and sockets are refused). Nothing is read as root: OS permissions decide.
  * Text rules: at most MAX_BYTES, no NUL byte (binary), strict UTF-8 (a UTF-8 BOM is remembered, never converted),
    line endings LF / CRLF are remembered and restored on save, mixed endings make the file read-only.
  * Policy (classify): sensitive files (shadow, private keys, credentials, LAC's own data …) are never shown;
    system files are editable only when they are on the per-service allow-list (EDITABLE_SYSTEM), everything else
    under the system trees is read-only with a reason.

Saving (safe_replace)
  version check (sha256 + device + inode + size + mtime_ns) → backup (0600, outside the config directory) →
  temporary file created O_EXCL|O_NOFOLLOW in the same directory (same file system) → owner, group, mode and every
  extended attribute (POSIX ACLs are xattrs) copied → fsync → re-check that the original is unchanged → rename() →
  fsync(directory) → read back and compare content, owner, group, mode and xattrs. Any failure leaves the original
  in place (before the rename) or restores the backup (after it). Hard-linked files (nlink > 1) are refused: a rename
  would silently split the links.
"""
from __future__ import annotations

import base64
import errno
import hashlib
import json
import os
import re
import secrets
import stat as statmod
import time

MAX_BYTES = 1_048_576          # 1 MiB: configuration files are far smaller; larger files are opened in the terminal
ROOT_BACKUP_DIR = "/var/backups/lac-editor"
BACKUPS_KEPT = 10
# on a remote server the backups are pruned by age (argv-only find, no listing and sorting over SSH): those of the same file
# older than this many days are removed after each save there; the one just made always stays
REMOTE_BACKUP_DAYS = 30
VERSION_RE = re.compile(r"^[0-9a-f]{64}:\d+:\d+:\d+:\d+$")

# ------------------------------------------------------------------ policy
# never shown, never written (prefix match on the real path)
DENY_PREFIXES = ["/proc", "/sys", "/dev", "/run", "/usr/local/libexec/lac", "/usr/local/lib/lac", "/etc/lac",
                 "/etc/sudoers", "/etc/sudoers.d", "/etc/shadow", "/etc/shadow-", "/etc/gshadow", "/etc/gshadow-",
                 "/etc/ssl/private", "/etc/NetworkManager/system-connections", "/etc/security/opasswd",
                 "/etc/ppp/chap-secrets", "/etc/ppp/pap-secrets", "/etc/mysql/debian.cnf", "/etc/krb5.keytab",
                 ROOT_BACKUP_DIR, "/root", "/var/lib/sss", "/var/lib/samba/private"]
DENY_NAMES = re.compile(
    r"^(id_(rsa|dsa|ecdsa|ed25519|ecdsa_sk|ed25519_sk)|ssh_host_\w+_key|\.netrc|\.pgpass|\.git-credentials|\.my\.cnf|"
    r"credentials|\.env|\.env\.\w+|\.(bash|zsh|mysql|psql|python|sqlite|rediscli|node_repl)_history|.*\.(key|p12|pfx|jks|"
    r"keystore|kdbx|keytab|gpg|pgp|asc|sqlite|sqlite3|db|tdb|ldb))$")
PRIVATE_KEY_RE = re.compile(rb"-----BEGIN ([A-Z0-9]+ )*PRIVATE KEY( BLOCK)?-----")

# system files the editor may change (through the root helper locally, Ansible --become remotely):
# (directory, basename glob, service id from infra.CATALOG or a pseudo id, syntax mode)
EDITABLE_SYSTEM = [
    ("/etc/nginx", "nginx.conf", "nginx", "nginx"), ("/etc/nginx/conf.d", "*.conf", "nginx", "nginx"),
    ("/etc/nginx/sites-available", "*", "nginx", "nginx"), ("/etc/nginx/snippets", "*.conf", "nginx", "nginx"),
    ("/etc/apache2", "apache2.conf", "apache", "apache"), ("/etc/apache2", "ports.conf", "apache", "apache"),
    ("/etc/apache2/sites-available", "*.conf", "apache", "apache"), ("/etc/apache2/conf-available", "*.conf", "apache", "apache"),
    ("/etc/ssh", "sshd_config", "ssh", "sshd"), ("/etc/ssh/sshd_config.d", "*.conf", "ssh", "sshd"),
    ("/etc/samba", "smb.conf", "samba", "ini"),
    ("/etc/bind", "named.conf.local", "dns", "bind"), ("/etc/bind", "named.conf.options", "dns", "bind"),
    ("/etc/bind", "db.*", "dns", "zone"), ("/etc/bind/zones", "*", "dns", "zone"),
    ("/etc/dhcp", "dhcpd.conf", "dhcp", "bind"),
    ("/etc", "exports", "nfs", "plain"), ("/etc/exports.d", "*.exports", "nfs", "plain"),
    ("/etc/chrony", "chrony.conf", "time", "plain"), ("/etc/chrony/conf.d", "*.conf", "time", "plain"),
    ("/etc/systemd", "timesyncd.conf", "time", "ini"),
    ("/etc/mysql/mariadb.conf.d", "*.cnf", "mariadb", "ini"),
    ("/etc/tomcat9", "server.xml", "tomcat", "xml"),
    ("/etc/systemd/system", "*.service", "systemd", "ini"), ("/etc/systemd/system", "*.socket", "systemd", "ini"),
    ("/etc/systemd/system", "*.timer", "systemd", "ini"),
    ("/etc", "sysctl.conf", "sysctl", "ini"), ("/etc/sysctl.d", "*.conf", "sysctl", "ini"),
    ("/var/www/html", "*", "web", None),
]
# read-only with a specific reason (prefix → reason code); every other system path: "system_not_allowed"
READONLY_REASONS = [("/etc/netplan", "network_rollback"), ("/etc/NetworkManager", "network_rollback"),
                    ("/etc/network", "network_rollback"), ("/etc/ufw", "firewall_rollback"), ("/etc/fstab", "boot_risk"),
                    ("/etc/crypttab", "boot_risk"), ("/boot", "boot_risk"), ("/etc/default/grub", "boot_risk"),
                    ("/etc/passwd", "use_accounts"), ("/etc/group", "use_accounts"), ("/etc/pam.d", "auth_stack"),
                    ("/etc/security", "auth_stack"), ("/etc/hosts", "name_resolution"), ("/etc/resolv.conf", "name_resolution")]
SYSTEM_TREES = ["/etc", "/boot", "/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/var", "/root", "/snap", "/opt", "/srv"]
OWN_TREES = ["/home", "/tmp", "/var/tmp", "/srv", "/opt"]     # outside the system trees: the OS permission decides
BACKUP_NAME = re.compile(r"(~|\.(bak|orig|old|swp|save|dpkg-(old|new|dist|bak)|ucf-(old|new|dist))|\.lac-(bak|new|edit-\w+))$")


def is_under(path: str, root: str) -> bool:
    path, root = os.path.normpath(path), os.path.normpath(root)
    return path == root or path.startswith(root.rstrip("/") + "/")


def _glob(name: str, pattern: str) -> bool:
    import fnmatch
    return not name.startswith(".") and fnmatch.fnmatchcase(name, pattern)


def classify(path: str, extra_deny: tuple = ()) -> dict:
    """Policy for one REAL path (no symbolic links in it). level: deny | system_edit | system_ro | normal."""
    p = os.path.normpath(path)
    name = os.path.basename(p)
    if any(is_under(p, d) for d in [*DENY_PREFIXES, *extra_deny]):
        return {"level": "deny", "reason": "protected"}
    if DENY_NAMES.match(name):
        return {"level": "deny", "reason": "credentials"}
    d = os.path.dirname(p)
    for adir, pattern, service, mode in EDITABLE_SYSTEM:
        if d == adir and _glob(name, pattern) and not BACKUP_NAME.search(name):
            return {"level": "system_edit", "reason": "allow_list", "service": service, "mode": mode}
    for prefix, reason in READONLY_REASONS:
        if is_under(p, prefix):
            return {"level": "system_ro", "reason": reason}
    if any(is_under(p, t) for t in SYSTEM_TREES) and not any(is_under(p, o) for o in OWN_TREES):
        return {"level": "system_ro", "reason": "system_not_allowed"}
    return {"level": "normal", "reason": ""}


def syntax_mode(path: str, hint: str | None = None) -> str:
    """Highlighting mode for the editor (a hint from the allow-list wins)."""
    if hint:
        return hint
    n = os.path.basename(path).lower()
    ext = n.rsplit(".", 1)[-1] if "." in n.lstrip(".") else ""
    if ext in ("yaml", "yml"):
        return "yaml"
    if ext == "json":
        return "json"
    if ext in ("sh", "bash") or n in (".bashrc", ".bash_profile", ".bash_aliases", ".profile", ".bash_logout", ".zshrc", "envvars"):
        return "shell"
    if ext in ("ini", "cnf", "cfg", "service", "socket", "timer", "mount", "path", "target", "network", "netdev", "link", "desktop"):
        return "ini"
    if ext == "toml":
        return "toml"
    if ext in ("xml", "html", "htm"):
        return "xml" if ext == "xml" else "html"
    if ext == "md":
        return "markdown"
    if n in (".vimrc", "vimrc") or ext == "vim":
        return "vim"
    if ext == "conf" and "nginx" in path:
        return "nginx"
    if ext in ("conf", "properties"):
        return "conf"
    return "plain"


def pre_check_kind(path: str) -> str | None:
    """Checks LAC can run on the edited text itself, before saving (a candidate, not the active configuration)."""
    n = os.path.basename(path).lower()
    if n.endswith(".json"):
        return "json"
    if n.endswith((".yaml", ".yml")):
        return "yaml"
    if n.endswith((".service", ".socket", ".timer")):
        return "systemd"
    return None


# ------------------------------------------------------------------ reading (same source locally and over SSH)
READ_PY = r'''
import base64, errno, grp, json, os, pwd, stat, sys
class Link(Exception):
    def __init__(self, at, target):
        self.at, self.target = at, target
def parent(path):
    parts = [p for p in path.split("/") if p]
    if not parts:
        raise IsADirectoryError(path)
    fd = os.open("/", os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
    cur = ""
    try:
        for comp in parts[:-1]:
            cur += "/" + comp
            try:
                nfd = os.open(comp, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
            except OSError as e:
                if e.errno in (errno.ELOOP, errno.ENOTDIR):
                    st = os.stat(comp, dir_fd=fd, follow_symlinks=False)
                    if stat.S_ISLNK(st.st_mode):
                        raise Link(cur, os.readlink(comp, dir_fd=fd))
                    raise NotADirectoryError(cur)
                raise
            os.close(fd)
            fd = nfd
        return fd, parts[-1]
    except BaseException:
        os.close(fd)
        raise
def meta(path, st):
    try:
        owner = pwd.getpwuid(st.st_uid).pw_name
    except KeyError:
        owner = str(st.st_uid)
    try:
        group = grp.getgrgid(st.st_gid).gr_name
    except KeyError:
        group = str(st.st_gid)
    m = st.st_mode
    kind = "file" if stat.S_ISREG(m) else "dir" if stat.S_ISDIR(m) else "link" if stat.S_ISLNK(m) else "fifo" if stat.S_ISFIFO(m) \
        else "socket" if stat.S_ISSOCK(m) else "device" if (stat.S_ISCHR(m) or stat.S_ISBLK(m)) else "special"
    return {"path": path, "name": os.path.basename(path), "type": kind, "size": st.st_size, "mtime": int(st.st_mtime),
            "mtime_ns": st.st_mtime_ns, "uid": st.st_uid, "gid": st.st_gid, "owner": owner, "group": group,
            "mode_octal": format(stat.S_IMODE(m), "04o"), "mode_symbolic": stat.filemode(m), "inode": st.st_ino,
            "dev": st.st_dev, "nlink": st.st_nlink}
def read(path, maxb):
    try:
        return _read(path, maxb)
    except OSError as e:     # ENAMETOOLONG, EIO, ELOOP deep in a path...: an answer, never a crash
        return {"node": os.uname().nodename, "euid": os.geteuid(), "error": "os_error",
                "detail": errno.errorcode.get(e.errno, str(e.errno))}
def _read(path, maxb):
    out = {"node": os.uname().nodename, "euid": os.geteuid()}
    try:
        pfd, name = parent(path)
    except Link as e:
        return dict(out, error="symlink", at=e.at, link_target=e.target)
    except FileNotFoundError:
        return dict(out, error="not_found")
    except PermissionError:
        return dict(out, error="permission_denied")
    except (NotADirectoryError, IsADirectoryError):
        return dict(out, error="not_regular")
    try:
        try:
            st = os.stat(name, dir_fd=pfd, follow_symlinks=False)
        except FileNotFoundError:
            return dict(out, error="not_found")
        info = meta(path, st)
        out["stat"] = info
        out["parent_writable"] = os.access(".", os.W_OK | os.X_OK, dir_fd=pfd)
        if stat.S_ISLNK(st.st_mode):
            return dict(out, error="symlink", at=path, link_target=os.readlink(name, dir_fd=pfd))
        if not stat.S_ISREG(st.st_mode):
            return dict(out, error="not_regular")
        if st.st_size > maxb:
            return dict(out, error="too_large")
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC, dir_fd=pfd)
        except PermissionError:
            return dict(out, error="permission_denied")
        try:
            fst = os.fstat(fd)
            if (fst.st_dev, fst.st_ino) != (st.st_dev, st.st_ino) or not stat.S_ISREG(fst.st_mode):
                return dict(out, error="changed")
            out["stat"] = meta(path, fst)
            chunks, total = [], 0
            while total <= maxb:
                b = os.read(fd, min(65536, maxb + 1 - total))
                if not b:
                    break
                chunks.append(b)
                total += len(b)
            data = b"".join(chunks)
            if len(data) > maxb:
                return dict(out, error="too_large")
            try:
                names = sorted(os.listxattr(fd))
            except OSError:
                names = []
            out["writable"] = os.access(name, os.W_OK, dir_fd=pfd)
            return dict(out, data=base64.b64encode(data).decode(), xattrs=names)
        finally:
            os.close(fd)
    finally:
        os.close(pfd)
if __name__ == "__main__":
    print(json.dumps(read(sys.argv[1], int(sys.argv[2]))))
'''
_NS: dict = {}


def _ns() -> dict:
    if not _NS:
        exec(compile(READ_PY, "lac-textfile-read", "exec"), _NS)   # noqa: S102 — the constant source defined above
    return _NS


def read_local(path: str, max_bytes: int = MAX_BYTES) -> dict:
    """Run READ_PY's reader in this process (identical code to the remote reader)."""
    return _ns()["read"](path, max_bytes)


def read_remote(ex, path: str, max_bytes: int = MAX_BYTES) -> dict:
    """Same reader on a remote server over SSH (as the SSH account; no sudo)."""
    r = ex.run(["python3", "-I", "-c", READ_PY, path, str(max_bytes)], timeout=60, record=False)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"error": "remote_reader", "detail": (r.stderr or r.stdout).strip()[-300:] or f"rc={r.returncode}"}


def decode(data: bytes) -> dict:
    """bytes -> {ok, text (LF), bom, eol, final_newline} or {ok: False, error}. Never converts an encoding."""
    if b"\x00" in data:
        return {"ok": False, "error": "binary"}
    if PRIVATE_KEY_RE.search(data):
        return {"ok": False, "error": "private_key"}
    bom = data.startswith(b"\xef\xbb\xbf")
    body = data[3:] if bom else data
    try:
        text = body.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return {"ok": False, "error": "encoding"}
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    cr = text.count("\r") - crlf
    eol = "mixed" if cr or (crlf and lf) else "crlf" if crlf else "lf" if lf else "none"
    return {"ok": True, "text": text.replace("\r\n", "\n") if eol == "crlf" else text, "bom": bom, "eol": eol,
            "final_newline": text.endswith("\n"), "lines": text.count("\n") + (0 if text.endswith("\n") or not text else 1)}


def encode(text: str, bom: bool, eol: str) -> bytes:
    if "\r" in text and eol != "mixed":
        raise ValueError("content must use LF line endings (the original endings are restored on save)")
    if eol == "crlf":
        text = text.replace("\n", "\r\n")
    return (b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def version(st: dict, digest: str) -> str:
    return f"{digest}:{st['dev']}:{st['inode']}:{st['size']}:{st['mtime_ns']}"


# ------------------------------------------------------------------ saving
class EditConflict(Exception):
    """The file changed since it was opened (HTTP 409 semantics)."""


class EditRefused(Exception):
    """Saving would not keep the file's identity/metadata or would leave the policy."""


def _parent(path: str):
    ns = _ns()
    try:
        return ns["parent"](path)
    except ns["Link"] as e:
        raise EditRefused(f"{e.at} is a symbolic link (→ {e.target}); open the real path instead") from None


def _same(a: os.stat_result, b: os.stat_result) -> bool:
    return (a.st_dev, a.st_ino, a.st_size, a.st_mtime_ns) == (b.st_dev, b.st_ino, b.st_size, b.st_mtime_ns)


def _read_fd(fd: int) -> bytes:
    chunks = []
    while True:
        b = os.read(fd, 65536)
        if not b:
            return b"".join(chunks)
        chunks.append(b)


def path_key(path: str) -> str:
    """The prefix every backup of one file carries (so only that file's backups are pruned)."""
    return hashlib.sha256(path.encode()).hexdigest()[:10]


def backup_name(path: str) -> str:
    """KEY-BASENAME-YYYYmmdd-HHMMSS-RAND.bak: sorts by time, same on the manager and on a remote server."""
    return f"{path_key(path)}-{os.path.basename(path)}-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}.bak"


def _backup(backup_dir: str, path: str, data: bytes) -> str:
    os.makedirs(backup_dir, mode=0o700, exist_ok=True)
    st = os.lstat(backup_dir)
    if not statmod.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid():
        raise EditRefused(f"backup directory {backup_dir} is not a directory owned by this account")
    if statmod.S_IMODE(st.st_mode) & 0o077:
        os.chmod(backup_dir, 0o700)
    key = path_key(path)
    name = backup_name(path)
    dfd = os.open(backup_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=dfd)
        try:
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
            os.fsync(fd)
        finally:
            os.close(fd)
        olds = sorted(n for n in os.listdir(dfd) if n.startswith(key + "-") and n.endswith(".bak"))
        for n in olds[:-BACKUPS_KEPT]:
            os.unlink(n, dir_fd=dfd)
    finally:
        os.close(dfd)
    return os.path.join(backup_dir, name)


def _xattrs(fd: int) -> dict:
    try:
        return {n: os.getxattr(fd, n) for n in os.listxattr(fd)}
    except OSError:
        return {}


def _write_tmp(pfd: int, name: str, data: bytes, fst: os.stat_result, xattrs: dict) -> str:
    tmp = f".{name}.lac-edit-{secrets.token_hex(4)}"
    tfd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=pfd)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(tfd, view):]
        try:
            os.fchown(tfd, fst.st_uid, fst.st_gid)
        except PermissionError:
            raise EditRefused("owner/group cannot be kept by this account; not saved") from None
        os.fchmod(tfd, statmod.S_IMODE(fst.st_mode))
        for k, v in xattrs.items():
            try:
                os.setxattr(tfd, k, v)
            except OSError as e:
                raise EditRefused(f"extended attribute {k} cannot be kept ({e.strerror}); not saved") from None
        os.fsync(tfd)
    except BaseException:
        os.close(tfd)
        os.unlink(tmp, dir_fd=pfd)
        raise
    os.close(tfd)
    return tmp


def safe_replace(path: str, new: bytes, expect: str, backup_dir: str, root_parent: bool | None = None) -> dict:
    """Replace a regular file's content keeping its identity metadata. Raises EditConflict / EditRefused / OSError.
    root_parent: require the directory to be root-owned and not group/other-writable (always when running as root)."""
    if len(new) > MAX_BYTES:
        raise EditRefused(f"content larger than {MAX_BYTES} bytes")
    pfd, name = _parent(path)
    try:
        pst = os.fstat(pfd)
        if (os.geteuid() == 0 if root_parent is None else root_parent) and (pst.st_uid != 0 or statmod.S_IMODE(pst.st_mode) & 0o022):
            raise EditRefused(f"{os.path.dirname(path)} is not a root-owned, non-group/other-writable directory")
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC, dir_fd=pfd)
        except OSError as e:
            if e.errno == errno.ELOOP:
                raise EditRefused(f"{path} is a symbolic link; open the real path instead") from None
            raise
        try:
            fst = os.fstat(fd)
            if not statmod.S_ISREG(fst.st_mode):
                raise EditRefused(f"{path} is not a regular file")
            if fst.st_nlink != 1:
                raise EditRefused(f"{path} has {fst.st_nlink} hard links; replacing it would split them")
            old = _read_fd(fd)
            cur = version({"dev": fst.st_dev, "inode": fst.st_ino, "size": fst.st_size, "mtime_ns": fst.st_mtime_ns}, sha256(old))
            if cur != expect:
                raise EditConflict(f"{path} changed since it was opened (now sha256 {sha256(old)[:12]}, "
                                   f"{fst.st_size} bytes); reload and apply your edit again")
            xattrs = _xattrs(fd)
        finally:
            os.close(fd)
        if old == new:
            return {"changed": False, "summary": f"{path}: content identical, nothing written"}
        bak = _backup(backup_dir, path, old)
        tmp = _write_tmp(pfd, name, new, fst, xattrs)
        try:
            now = os.stat(name, dir_fd=pfd, follow_symlinks=False)
            if not _same(now, fst):
                raise EditConflict(f"{path} changed while saving; nothing was replaced")
            os.rename(tmp, name, src_dir_fd=pfd, dst_dir_fd=pfd)
        except BaseException:
            try:
                os.unlink(tmp, dir_fd=pfd)
            except OSError:
                pass
            raise
        try:
            dfd = os.open(".", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC, dir_fd=pfd)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
            dsync = "directory fsync"
        except OSError:
            dsync = "directory fsync skipped (no read permission on the directory)"
        problems = _verify(pfd, name, new, fst, xattrs)
        if problems:
            restore = _restore(pfd, name, old, fst, xattrs)
            raise EditRefused(f"verification after replace failed ({'; '.join(problems)}); {restore}; backup {bak}")
        return {"changed": True, "backup": bak, "old_sha256": sha256(old), "new_sha256": sha256(new),
                "summary": (f"{path}: {len(old)} → {len(new)} bytes, sha256 {sha256(old)[:12]} → {sha256(new)[:12]}; "
                            f"kept {pwd_name(fst.st_uid)}:{grp_name(fst.st_gid)} {format(statmod.S_IMODE(fst.st_mode), '04o')}"
                            f"{', ' + str(len(xattrs)) + ' xattr(s) (ACL/SELinux…)' if xattrs else ''}; temp file + fsync + rename, "
                            f"{dsync}; backup {bak} (0600)")}
    finally:
        os.close(pfd)


def _verify(pfd, name, new, fst, xattrs) -> list[str]:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=pfd)
    try:
        st = os.fstat(fd)
        problems = []
        if sha256(_read_fd(fd)) != sha256(new):
            problems.append("content differs")
        if (st.st_uid, st.st_gid) != (fst.st_uid, fst.st_gid):
            problems.append("owner/group differ")
        if statmod.S_IMODE(st.st_mode) != statmod.S_IMODE(fst.st_mode):
            problems.append("mode differs")
        if _xattrs(fd) != xattrs:
            problems.append("extended attributes differ")
        return problems
    finally:
        os.close(fd)


def _restore(pfd, name, old, fst, xattrs) -> str:
    try:
        tmp = _write_tmp(pfd, name, old, fst, xattrs)
        os.rename(tmp, name, src_dir_fd=pfd, dst_dir_fd=pfd)
        return "original content restored"
    except Exception as e:  # noqa: BLE001
        return f"RESTORE FAILED ({type(e).__name__}: {e}) — restore the backup by hand"


def pwd_name(uid: int) -> str:
    import pwd
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def grp_name(gid: int) -> str:
    import grp
    try:
        return grp.getgrgid(gid).gr_name
    except KeyError:
        return str(gid)


def b64(data: str) -> bytes:
    return base64.b64decode(data)
