"""Encrypting (or decrypting) a folder needs an unencrypted tar for a moment. No other account may read it, and a failed run
must not leave it behind."""
import getpass
import os
import shutil
import stat

import pytest

from lac.core import registry as R
from lac.core.executor import LocalExecutor
from lac.core.runner import Runner

pytestmark = pytest.mark.skipif(not shutil.which("gpg"), reason="gpg not installed")


class Watch(LocalExecutor):
    """After every command: which files below `dest` contain the plaintext and can be reached by other accounts?"""
    def __init__(self, dest):
        super().__init__("/nonexistent")
        self.dest, self.seen = str(dest), []

    def run(self, argv, **k):
        r = super().run(argv, **k)
        for root, dirs, files in os.walk(self.dest):
            dirs[:] = [d for d in dirs if stat.S_IMODE(os.stat(os.path.join(root, d)).st_mode) & 0o005]
            for f in files:
                p = os.path.join(root, f)
                if stat.S_IMODE(os.stat(p).st_mode) & 0o004 and b"TOP-SECRET" in open(p, "rb").read():
                    self.seen.append(f"{p} after {argv[0]}")
        return r


@pytest.fixture
def box(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(home))
    src, dest = tmp_path / "private", tmp_path / "shared"
    src.mkdir(mode=0o700)
    (src / "s.txt").write_text("TOP-SECRET")
    (src / "s.txt").chmod(0o600)
    dest.mkdir()
    dest.chmod(0o755)
    R.load_all()
    ex = Watch(dest)
    old = os.umask(0o022)
    yield Runner(ex, None, getpass.getuser(), str(tmp_path / "lac" / "state")), ex, src, dest
    os.umask(old)


def test_round_trip_never_exposes_the_folder(box, tmp_path):
    run, ex, src, dest = box
    r = run.run("gpg.encrypt", {"sources": [str(src)], "dest_dir": str(dest), "passphrase": "abc 12345"})
    assert r.status == "success", (r.message, [c.output for c in r.checks])
    assert not ex.seen and [p.name for p in dest.iterdir()] == ["private.tar.gpg"]
    r = run.run("gpg.decrypt", {"source": str(dest / "private.tar.gpg"), "dest_dir": str(dest), "passphrase": "abc 12345"}, confirm=True)
    assert r.status == "success", r.message
    assert not ex.seen and sorted(p.name for p in dest.iterdir()) == ["private", "private.tar.gpg"]
    assert (dest / "private" / "s.txt").read_text() == "TOP-SECRET"


def test_failed_run_leaves_no_plaintext(box):
    run, ex, src, dest = box
    (dest / "private.tar.gpg" / "x").mkdir(parents=True)          # gpg cannot write its output
    r = run.run("gpg.encrypt", {"sources": [str(src)], "dest_dir": str(dest), "passphrase": "abc 12345"}, confirm=True)
    assert r.status == "failed" and not ex.seen
    assert [p.name for p in dest.iterdir()] == ["private.tar.gpg"]
