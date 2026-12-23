"""chmod/chown/chgrp/setfacl follow a symlink. A link in a shared folder can lead into another account's home: the real path
must be on screen and confirmed before root changes it."""
import getpass
import grp
import os

import pytest

from lac.core import registry as R
from lac.core.executor import LocalExecutor
from lac.core.runner import Runner

R.load_all()
ME = getpass.getuser()


@pytest.mark.parametrize("through_parent", [False, True])
@pytest.mark.parametrize("aid,args", [("file.chmod", {"mode": "0777", "recursive": True}), ("file.chown", {"owner": ME}),
                                      ("file.chgrp", {"group": grp.getgrgid(os.getgid()).gr_name}),
                                      ("acl.set", {"tag": "user", "name": ME, "perms": "rwx"}), ("acl.clear", {})])
def test_real_path_is_shown_and_confirmed(tmp_path, aid, args, through_parent):
    victim = tmp_path / "victim-home"
    (victim / "docs").mkdir(parents=True)
    (tmp_path / "share").mkdir()
    (tmp_path / "share" / "project").symlink_to(victim)
    path, real = (tmp_path / "share" / "project", victim) if not through_parent else (tmp_path / "share" / "project" / "docs", victim / "docs")
    p = Runner(LocalExecutor("/nonexistent")).preview(aid, {"path": str(path), **args})
    assert p["ok"], p
    assert any(g["level"] in ("confirm", "retype") and str(real) in g["message"] for g in p["guards"]), p["guards"]


def test_a_plain_path_needs_no_extra_confirmation(tmp_path):
    f = tmp_path / "f"
    f.write_text("x")
    assert Runner(LocalExecutor("/nonexistent")).preview("file.chmod", {"path": str(f), "mode": "0640"})["guards"] == []
