#!/usr/bin/env python3
"""The GUI configuration editor on a registered test node through the LAC HTTP API (as the GUI calls it).

usage: .venv/bin/python scripts/verify_editor.py SERVER_NAME        (nginx must be installed on the node)

Open → the node's own content, owner and mode; save → new content, owner/mode kept, 0600 backup of the old text; a change made on
the node after opening → conflict, nothing replaced; a broken nginx file → `nginx -t` fails through infra.check (the GUI keeps
"apply" off), a fixed one passes and reload works; protected, symlink and ACL files are refused or read-only.
Only /etc/nginx/conf.d/lac-test-edit.conf, /etc/lac-test-edit* and the backups this run made are touched; all are removed.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from remote_harness import FX, NAME, RESULTS, add_server, c, do, fixture, srv, summary  # noqa: E402  (puts the repo on sys.path)
from lac.core import textfile as TF  # noqa: E402

# PLAIN is outside the editor's allow-list (read-only); ACL is inside it, so only the ACL can make it read-only
CONF, ACL = "/etc/nginx/conf.d/lac-test-edit.conf", "/etc/nginx/conf.d/lac-test-edit-acl.conf"
PLAIN, LINK = "/etc/lac-test-edit.conf", "/etc/lac-test-edit.link"
T = None
BACKUPS: list[str] = []


def check(label, ok, extra=""):
    print(f"{'OK  ' if ok else 'FAIL'} {label}  {str(extra)[:220]}")
    RESULTS.append(bool(ok))


def root(argv):
    return FX.run(["sudo", "-n", "--", *argv])


def cat(path):
    return root(["cat", path]).stdout


def stat(path):
    return root(["stat", "-c", "%U:%G %a", path]).stdout.strip()


def opened(path):
    return c.get("/api/editor/open", params={"path": path}, headers={"X-LAC-Target": str(T)}).json()


def save(d, content, want, label):
    r = do(T, "file.save_text", {"path": d["path"], "content": content, "expect": d["version"], "host": d["node"]}, want,
           confirm=True, label=label)
    for st in r.get("steps") or []:       # a step may name the backup by full path or by name only
        for n in re.findall(r"[0-9a-f]{10}-lac-test-edit[\w.-]*-[0-9-]+-[0-9a-f]+\.bak", st["display"]):
            if (p := f"{TF.ROOT_BACKUP_DIR}/{n}") not in BACKUPS:
                BACKUPS.append(p)
    return r


def main():
    global T
    T = add_server(NAME, srv["user"])
    if root(["test", "-d", "/etc/nginx/conf.d"]).returncode:
        sys.exit("nginx is not installed on the node: install it first (scripts/verify_infra.py)")

    print("\n== A. open: what the node really has")
    good = "# lac test file\nserver_names_hash_bucket_size 64;\n"
    fixture(["sh", "-c", f"printf '%s' '{good}' > {CONF}; chmod 640 {CONF}; chgrp adm {CONF}"])
    d = opened(CONF)
    check("content = the node's file", d.get("content") == cat(CONF), d.get("error"))
    check("owner:group mode = stat on the node", f"{d['stat']['owner']}:{d['stat']['group']} {int(d['stat']['mode_octal'], 8):o}" == stat(CONF),
          (d.get("stat") or {}).get("mode_octal"))
    check("root file of another account: saved with sudo on the node; nginx check offered",
          d["access"]["mode"] == "remote_sudo" and (d.get("service") or {}).get("check_action") == "nginx", (d["access"]["mode"], d.get("service")))

    print("\n== B. save: content, owner/mode kept, backup of the old text")
    new = good + "# changed by LAC\n"
    r = save(d, new, "success", "(save)")
    check("node has the new text", cat(CONF) == new)
    check("owner:group and mode kept", stat(CONF) == "root:adm 640", stat(CONF))
    check("a backup with the old text exists, 0600", len(BACKUPS) == 1 and cat(BACKUPS[0]) == good and stat(BACKUPS[0]).endswith(" 600"),
          (BACKUPS, BACKUPS and stat(BACKUPS[0])))
    save(opened(CONF), new, "no_change", "(same text)")

    print("\n== C. conflict: the file changes on the node after it was opened")
    d = opened(CONF)
    fixture(["sh", "-c", f"echo '# edited on the server' >> {CONF}"])
    r = save(d, "# mine\n", "conflict", "(stale)")
    check("node keeps the server's edit", "# edited on the server" in cat(CONF) and "# mine" not in cat(CONF), r.get("message"))

    print("\n== D. syntax check before apply")
    d = opened(CONF)
    save(d, "this_is_not_an_nginx_directive yes;\n", "success", "(broken on purpose)")
    do(T, "infra.check", {"service": "nginx"}, "failed", label="(nginx -t fails)")
    check("the running nginx still answers with its old configuration", FX.run(["systemctl", "is-active", "nginx"]).stdout.strip() == "active")
    save(opened(CONF), new, "success", "(fixed)")
    do(T, "infra.check", {"service": "nginx"}, "success", label="(nginx -t passes)")
    do(T, "service.reload", {"unit": "nginx.service"}, "success", confirm=True, label="(apply)")
    check("nginx active after reload", FX.run(["systemctl", "is-active", "nginx"]).stdout.strip() == "active")

    print("\n== E. files that must not be written")
    check("/etc/shadow is protected", opened("/etc/shadow").get("error") == "protected")
    fixture(["sh", "-c", f"printf 'a = 1\\n' > {PLAIN}; ln -sfn {PLAIN} {LINK}; printf 'b = 2\\n' > {ACL}; setfacl -m u:{srv['user']}:r {ACL}"])
    check("a file outside the editor's folders is read-only", (opened(PLAIN).get("access") or {}).get("mode") == "read_only", opened(PLAIN).get("access"))
    d = opened(LINK)
    check("a symlink is not opened; its target is named", d.get("error") == "symlink" and (d.get("link") or {}).get("real") == PLAIN, d.get("link"))
    d = opened(ACL)
    check("a file with an ACL is read-only on a remote server", d.get("access") == {**(d.get("access") or {}), "mode": "read_only", "reason": "remote_xattr"}, d.get("access"))
    for path in (PLAIN, ACL):       # read-only in the GUI must also be refused by the action
        before = cat(path)
        save(opened(path), "a = 2\n", "failed", f"(read-only: {os.path.basename(path)})")
        check(f"{path} unchanged", cat(path) == before)
    check("LAC's manager kept no copy of the text", not any(n.startswith("lac-edit-") for n in os.listdir(os.environ["LAC_DATA_DIR"] + "/state")))


def cleanup():
    fixture(["sh", "-c", f"rm -f {CONF} {PLAIN} {LINK} {ACL} {' '.join(BACKUPS)}; nginx -t -q && systemctl reload nginx; true"])
    left = FX.run(["sh", "-c", f"ls -1 /etc/nginx/conf.d /etc/lac-test-edit* 2>/dev/null | grep -c lac-test-edit; sudo -n ls {TF.ROOT_BACKUP_DIR} 2>/dev/null | grep -c lac-test-edit; true"])
    print("   leftovers (files, backups):", left.stdout.split())


try:
    main()
finally:
    cleanup()
    summary()
