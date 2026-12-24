"""A made-up Linux system for guard tests: files with owners and links, accounts, and answers for the commands that guards ask.
Nothing is read from or changed on the machine that runs the tests. Used by test_guard_reach.py, test_sudo_rules.py,
test_package_removal.py and test_units_and_mounts.py (pytest puts this folder on sys.path)."""
import os
from types import SimpleNamespace

from lac.core import registry as R

R.load_all()

BASE = {"/": "dir", "/etc": "dir", "/etc/shadow": "file", "/etc/sudoers": "file", "/etc/sudoers.d": "dir", "/etc/passwd": "file", "/etc/group": "file",
        "/home": "dir", "/home/teacher": "dir teacher", "/home/teacher/notes": "dir teacher", "/home/alice": "dir alice", "/home/alice/bin": "dir alice",
        "/srv": "dir", "/srv/class": "dir alice", "/srv/class/a.txt": "file alice", "/usr": "dir", "/usr/bin": "dir", "/usr/sbin": "dir",
        "/usr/local": "dir", "/usr/local/sbin": "dir", "/usr/local/lib": "dir", "/usr/local/lib/lac": "dir", "/usr/local/libexec": "dir",
        "/usr/local/libexec/lac": "dir", "/tmp": "dir root 1777", "/var": "dir", "/var/lib": "dir", "/mnt": "dir",
        "/usr/bin/systemctl": "file root 0755", "/usr/bin/bash": "file root 0755", "/bin": "link /usr/bin"}


class Box:
    small_output = None

    def __init__(self, files=None, answers=None, remote=False, sudoers=()):
        self.remote, self.calls = remote, []
        self.files = {**BASE, **(files or {})}
        for n in sudoers:
            self.files[f"/etc/sudoers.d/lac-user-{n}"] = "file root 0440"
        self.answers = answers or {}
        self.target, self.address = "node", "192.0.2.10"
        self.inv = SimpleNamespace(ansible_bin="ansible", inventory_file="inventory.ini", ansible_cfg="ansible.cfg", dir="/nonexistent")
        self.users = {"root": 0, "teacher": 1000, "alice": 1001}
        self.groups = {"root": 0, "sudo": 27, "docker": 998, "teacher": 1000, "alice": 1001, "class": 1100}

    # ---- files
    def _entry(self, p):
        if p not in self.files:
            raise FileNotFoundError(p)
        return self.files[p].split()

    def _walk(self, p, last=True):
        cur, todo = "/", [x for x in p.split("/") if x]
        for _ in range(200):
            if not todo:
                return cur
            step = os.path.join(cur, todo.pop(0))
            e = self.files.get(step, "file").split()
            if e[0] == "link" and (todo or last):
                t = e[1]
                todo = [x for x in t.split("/") if x] + todo
                cur = "/" if t.startswith("/") else cur
            else:
                cur = os.path.normpath(step)
        raise OSError("loop")

    def realpath(self, p):
        return self._walk(p)

    def exists(self, p):
        return self._walk(p) in self.files

    def is_dir(self, p):
        return self.files.get(self._walk(p), "").startswith("dir")

    def stat(self, p, follow=False):
        q = self._walk(p, follow)
        e = self._entry(q)
        if e[0] == "link":
            e = ["link", "root", "0777"]
        owner = e[1] if len(e) > 1 else "root"
        mode = e[2] if len(e) > 2 else ("0755" if e[0] == "dir" else "0644")
        group = e[3] if len(e) > 3 else owner
        return {"type": e[0], "owner": owner, "group": group, "uid": self.users.get(owner, 5000), "gid": self.groups.get(group, 5000), "mode_octal": mode}

    def list_dir(self, p):
        return sorted({f[len(p.rstrip("/")) + 1:].split("/")[0] for f in self.files if f.startswith(p.rstrip("/") + "/")})

    def access(self, p, how="r"):
        return True

    def disk_usage(self, p):
        return {"free": 10 ** 12, "total": 10 ** 12}

    def read_text(self, p, *a, **k):
        if p in self.answers:
            return self.answers[p]
        raise FileNotFoundError(p)

    # ---- commands
    def run(self, argv, **kw):
        self.calls.append(list(argv))
        if argv[:3] == ["sudo", "-n", "--"]:
            argv = argv[3:]
        out, rc = "", 0
        for key, val in self.answers.items():
            if " ".join(argv).startswith(key):
                out, rc = val if isinstance(val, tuple) else (val, 0)
                return SimpleNamespace(stdout=out, stderr="", returncode=rc, ok=rc == 0)
        if argv[0] == "getent" and argv[1] == "passwd":
            rows = {u: f"{u}:x:{i}:{i}::{'/root' if u == 'root' else '/home/' + u}:/bin/bash" for u, i in self.users.items()}
            out = "\n".join(rows.values()) if len(argv) == 2 else rows.get(argv[2], next((v for v in rows.values() if v.split(":")[2] == argv[2]), ""))
            rc = 0 if out else 2
        elif argv[0] == "getent" and argv[1] == "group":
            rows = {g: f"{g}:x:{i}:" for g, i in self.groups.items()}
            out = "\n".join(rows.values()) if len(argv) == 2 else rows.get(argv[2], "")
            rc = 0 if out else 2
        elif argv[0] == "readlink":
            out = self.files[argv[-1]].split()[1] + "\n"
        elif argv[0] == "find":
            top = self._walk(argv[argv.index("-H") + 1])
            hit = [f for f in sorted(self.files) if (f == top or f.startswith(top.rstrip("/") + "/")) and self.files[f].split()[0] == "file"
                   and self.stat(f)["owner"] == "root"]
            out = "\n".join(hit[:1])
        elif argv[0] == "getfacl":
            out = "user::rwx\n"
        return SimpleNamespace(stdout=out, stderr="", returncode=rc, ok=rc == 0)


def ctx(box, app_user="teacher"):
    return R.Context(executor=box, app_user=app_user, state_dir="/home/teacher/.local/share/lac/state")


def ask(aid, raw, box):
    """(guards, planned commands as text) of an action, after the same validation as in a real preview."""
    c = ctx(box)
    a = R.get(aid)
    args = a.validate(raw, c)
    g = a.all_guards(args, c)
    if box.remote and any(x.level == "deny" for x in g):
        return g, []
    steps = (a.remote if box.remote else a.plan)(args, c)
    return g, [s.display for s in steps]


def levels(g):
    return [x.level for x in g]


def text(g):
    return " ".join(x.message["en"] for x in g)
