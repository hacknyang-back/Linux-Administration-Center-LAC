"""unzip reads its archive argument as a wildcard: for 'report[1].zip' it opened report1.zip, an archive nobody had checked."""
import getpass
import shutil
import zipfile

import pytest

from lac.core import registry as R
from lac.core.executor import LocalExecutor
from lac.core.runner import Runner

R.load_all()


@pytest.mark.skipif(not shutil.which("unzip"), reason="unzip not installed")
@pytest.mark.parametrize("name,decoy", [("report[1].zip", "report1.zip"), ("a*b.zip", "axb.zip"), ("a?b.zip", "axb.zip"),
                                        ("c\\[1].zip", "c1.zip"), ("back\\s.zip", "backs.zip"), ("plain.zip", "x.zip")])
def test_the_checked_archive_is_the_extracted_one(tmp_path, monkeypatch, name, decoy):
    from lac.core import archive_api
    monkeypatch.setattr(archive_api, "is_encrypted", lambda *a: False)
    d, dest = tmp_path / "dir[1]", tmp_path / "dest"
    d.mkdir()
    dest.mkdir()
    (dest / ".bashrc").write_text("ORIGINAL")
    with zipfile.ZipFile(d / decoy, "w") as z:
        z.writestr(".bashrc", "EVIL")
    with zipfile.ZipFile(d / name, "w") as z:
        z.writestr("readme.txt", "good")
    run = Runner(LocalExecutor("/nonexistent"), None, getpass.getuser(), str(tmp_path / "lac" / "state"))
    r = run.run("archive.extract", {"archive": str(d / name), "dest_dir": str(dest)})
    assert r.status == "success", (r.message, [s.stderr for s in r.steps])
    assert (dest / "readme.txt").read_text() == "good" and (dest / ".bashrc").read_text() == "ORIGINAL"
