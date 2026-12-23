"""Root rewrites files in folders a service account can write to (/var/lib/bind is root:bind 0775). A symlink planted at
FILE.lac-new or FILE.lac-bak must not make root write, chmod or chown another file."""
import os
import stat

import pytest

from lac.core import managed
from lac.core.actions import dns
from lac.core.models import ExecResult

ZONE = "$TTL 60\n@ IN SOA ns. root. ( 5 ; serial\n 60 60 60 60 )\n@ IN NS ns.\n"


class Ex:
    def __init__(self, rc): self.rc = rc
    def run(self, argv, **k): return ExecResult("exec", " ".join(argv), argv, self.rc)


def bump(ex, path): return dns.bump_local(ex, path, 5, "lab.test")
def block(ex, path): return managed.apply_local(ex, path, "rr www", "www IN A 192.0.2.1", ["named-checkzone", "lab.test", "%s"], c=";")


@pytest.mark.parametrize("edit", [bump, block])
@pytest.mark.parametrize("rc", [0, 1])
@pytest.mark.parametrize("suffix", [".lac-new", ".lac-bak"])
def test_planted_link_is_not_followed(tmp_path, edit, rc, suffix):
    victim, zone = tmp_path / "victim", tmp_path / "db.lab"
    victim.write_text("root only")
    victim.chmod(0o600)
    zone.write_text(ZONE)
    zone.chmod(0o664)
    (tmp_path / ("db.lab" + suffix)).symlink_to(victim)
    try:
        edit(Ex(rc), str(zone))
    except RuntimeError:
        assert rc == 1 and zone.read_text() == ZONE
    else:
        assert rc == 0 and zone.read_text() != ZONE and not zone.is_symlink()
        assert stat.S_IMODE(zone.stat().st_mode) == 0o664
    assert victim.read_text() == "root only" and stat.S_IMODE(victim.stat().st_mode) == 0o600


def test_backup_keeps_content_mode_and_time(tmp_path):
    zone = tmp_path / "db.lab"
    zone.write_text(ZONE)
    zone.chmod(0o640)
    os.utime(zone, (1000, 2000))
    block(Ex(0), str(zone))
    bak = tmp_path / "db.lab.lac-bak"
    assert bak.read_text() == ZONE and stat.S_IMODE(bak.stat().st_mode) == 0o640 and bak.stat().st_mtime == 2000
