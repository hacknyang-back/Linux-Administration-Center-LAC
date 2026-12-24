"""Crontab lines and at commands often hold a password or a token. On the way to a server they must not stand in a command line (every
account of the manager can read it with ps) nor in the audit log."""
import getpass
import json
import os

import pytest

from lac.core import registry as R
from lac.core import remote as RM
from lac.core.actions import scheduler as S

from test_remote_gpg import client, real_ssh, remote, sshd, umask  # noqa: F401  (fixtures)

R.load_all()
ME = getpass.getuser()
TOKEN = "T0KEN-in-the-crontab"

FAKE = {  # the programs as the server has them: they keep what they were given, no real crontab or queue is touched
    "crontab": '#!/bin/sh\nD=%s\ncase " $* " in *" -l "*) [ -s "$D/tab" ] && cat "$D/tab" || { echo "no crontab for x" >&2; exit 1; };; *" -r "*) : > "$D/tab";;'
               ' *) for f; do :; done; cat "$f" > "$D/tab.new" && mv "$D/tab.new" "$D/tab";; esac\n',
    "at": '#!/bin/sh\nD=%s\n[ "$1" = -c ] && { cat "$D/job"; exit 0; }\nif [ "$1" = -f ]; then cat "$2" > "$D/job"; else cat > "$D/job"; fi\n',
    "atq": '#!/bin/sh\nprintf "1\\tThu Jan  1 00:00:00 2026 a x\\n"\n'}


def leftovers(tmp_path):
    return [os.path.join(d, n) for d, dirs, files in os.walk(tmp_path) for n in dirs + files if n.startswith((".lac-tmp-", "lac-secret-"))]


@pytest.fixture
def server(remote, tmp_path, monkeypatch):  # noqa: F811
    """Commands on the 'server' find the programs above first."""
    run, manager, _, _ = remote
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for name, text in FAKE.items():
        (bin_ / name).write_text(text.replace("%s", str(bin_)))
        (bin_ / name).chmod(0o755)
    (bin_ / "tab").write_text(f"0 1 * * * curl -H 'Authorization: {TOKEN}' https://example.org\n")
    monkeypatch.setattr(S, "WORK", str(tmp_path))
    real, step = RM.SSHExecutor.run, S.command_step

    def here(argv):
        return [str(bin_ / argv[0]), *argv[1:]] if argv[0] in FAKE else ["env", f"PATH={bin_}:/usr/bin:/bin", *argv]
    monkeypatch.setattr(RM.SSHExecutor, "run", lambda self, argv, **k: real(self, here(argv), **k))
    monkeypatch.setattr(S, "command_step", lambda ctx, argv, **k: step(ctx, here(argv), **k))
    monkeypatch.setattr(RM.SSHExecutor, "which", lambda self, n: str(bin_ / n))
    return run, manager, bin_


@real_ssh
def test_the_whole_crontab_is_in_no_command_line(server, tmp_path):
    run, manager, d = server
    r = run.run("cron.add", {"user": ME, "schedule": "5 * * * *", "command": "/bin/true"})
    assert r.status == "success", (r.message, [s.stdout + s.stderr for s in r.steps])
    assert (d / "tab").read_text().count("\n") == 2 and TOKEN in (d / "tab").read_text()
    assert manager.lines and not any(TOKEN in x for x in manager.lines)
    assert TOKEN not in json.dumps([s.to_dict() for s in r.steps]) and TOKEN not in json.dumps(r.planned)
    lines = (d / "tab").read_text().splitlines()
    r = run.run("cron.delete", {"user": ME, "line": 2, "line_hash": S.line_hash(lines[1])}, confirm=True)
    assert r.status == "success" and (d / "tab").read_text().splitlines() == lines[:1], r.message
    r = run.run("cron.delete", {"user": ME, "line": 1, "line_hash": S.line_hash(lines[0])}, confirm=True)
    assert (d / "tab").read_text() == "" and leftovers(tmp_path) == []
    assert not any(TOKEN in x for x in manager.lines)


@real_ssh
def test_an_at_job_is_in_no_command_line(server, tmp_path):
    run, manager, d = server
    r = run.run("at.add", {"when": "now + 5 minutes", "command": f"curl -u me:{TOKEN} https://example.org"})
    assert r.status == "success", (r.message, [s.stdout + s.stderr for s in r.steps])
    assert TOKEN in (d / "job").read_text() and not any(TOKEN in x for x in manager.lines) and leftovers(tmp_path) == []


@real_ssh
def test_a_failed_run_leaves_the_text_nowhere(server, tmp_path):
    run, manager, d = server
    (d / "crontab").write_text((d / "crontab").read_text().replace("for f; do", "exit 1; for f; do"))
    r = run.run("cron.add", {"user": ME, "schedule": "5 * * * *", "command": "/bin/true"})
    assert r.status == "failed" and leftovers(tmp_path) == []


class Ex:
    remote, target, address, user = True, "s1", "amy@10.0.0.1", "amy"
    inv = type("Inv", (), {"ansible_bin": "ansible", "inventory_file": "/i", "ansible_cfg": "/c"})


def test_the_crontab_of_another_account_goes_through_a_file_of_root(tmp_path):
    ctx, a = R.Context(executor=Ex(), app_user="amy", state_dir=str(tmp_path)), {"user": "bob"}
    steps = S._remote_write(a, ctx, f"* * * * * {TOKEN}\n")
    shown = [s.display for s in steps]
    assert not any(TOKEN in x or TOKEN in str(s.argv) for x, s in zip(shown, steps))
    sent = [x for x in shown if "/root/lac-secret-" in x]
    assert len(sent) == 3 and all("--become" in x for x in sent)              # copy, crontab, remove
