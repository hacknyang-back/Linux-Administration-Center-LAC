"""Files LAC writes for the user: a backup is as private as what it holds, and a checksum list never replaces another file
unasked, least of all LAC's own database."""
import getpass
import os
import stat

import pytest

from lac.core import registry as R
from lac.core.executor import LocalExecutor
from lac.core.runner import Runner

R.load_all()


@pytest.fixture
def box(tmp_path):
    data = tmp_path / "lac-data"
    (data / "state").mkdir(parents=True)
    (data / "lac.db").write_text("AUDIT")
    (tmp_path / "f").write_text("x")
    old = os.umask(0o022)
    yield Runner(LocalExecutor("/nonexistent"), None, getpass.getuser(), str(data / "state")), tmp_path, data
    os.umask(old)


@pytest.mark.parametrize("extra", [{}, {"incremental": True}, {"compression": "none"}])
def test_backup_is_readable_by_its_owner_only(box, extra):
    run, d, _ = box
    (d / "src").mkdir(mode=0o700)
    (d / "src" / "id_key").write_text("SECRET")
    (d / "src" / "id_key").chmod(0o600)
    (d / "dst").mkdir()
    r = run.run("backup.create", {"sources": [str(d / "src")], "dest_dir": str(d / "dst"), "label": "x", **extra})
    assert r.status == "success", (r.message, [s.stderr for s in r.steps])
    assert stat.S_IMODE(os.stat(r.data["archive"]).st_mode) == 0o600


@pytest.mark.parametrize("aid,args,field", [("integrity.hash", {}, "save_to"), ("integrity.baseline_create", {}, "baseline")])
def test_lac_data_is_refused_and_other_files_are_confirmed(box, aid, args, field):
    run, d, data = box
    args = {"paths": [str(d / "f")]} if aid == "integrity.hash" else {"directory": str(d)}
    (d / "link").symlink_to(data / "lac.db")
    for target in (data / "lac.db", d / "link"):
        r = run.run(aid, {**args, field: str(target)}, confirm=True)
        assert r.status == "invalid" and (data / "lac.db").read_text() == "AUDIT", (target, r.status)
    (d / "important").write_text("KEEP")
    r = run.run(aid, {**args, field: str(d / "important")})
    assert r.status == "confirmation_required" and (d / "important").read_text() == "KEEP"
    assert run.run(aid, {**args, field: str(d / "new.sums")}).status in ("success", "failed")          # a new name needs no question
