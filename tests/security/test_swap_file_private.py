"""A swap file holds pages of any process. It must be private before the first byte: whoever opened it while it was 0644 keeps
a descriptor that reads it after chmod 600."""
import os
import stat

from lac.core import registry as R
from lac.core.executor import LocalExecutor

R.load_all()


def test_file_is_never_readable_by_others(tmp_path):
    ex, p = LocalExecutor("/nonexistent"), str(tmp_path / "lac-swap")
    steps = R.get("swap.file_create").plan({"path": p, "size_mb": 1, "persist": False}, R.Context(executor=ex))
    old = os.umask(0o022)          # as in the root helper
    try:
        for s in steps:
            if s.argv[0] in ("mkswap", "swapon"):
                break
            r = ex.run(s.argv)
            assert r.returncode == 0, r.stderr
            assert os.path.exists(p) and stat.S_IMODE(os.stat(p).st_mode) == 0o600, f"after {s.display}"
    finally:
        os.umask(old)
    assert os.stat(p).st_size == 1048576 and os.stat(p).st_blocks * 512 >= 1048576      # full size, no holes
