"""time.sync_now: ask the running NTP client to synchronise now, never a client that is not running."""
from types import SimpleNamespace

import pytest

from lac.core import registry as R
from lac.core import validators as V
from lac.core.actions import timesync  # noqa: F401  (registers the actions)


def ctx(active: set[str]):
    def run(argv, **kw):
        if argv[:2] == ["systemctl", "is-active"]:  # is-active --quiet UNIT
            unit = argv[-1]
            return SimpleNamespace(returncode=0 if unit in active else 3, stdout="active\n" if unit in active else "inactive\n", stderr="")
        raise AssertionError(argv)
    return SimpleNamespace(executor=SimpleNamespace(run=run))


def test_chrony_burst_then_step():
    a = R.REGISTRY["time.sync_now"]
    plan = [s.argv for s in a.plan({}, ctx({"chrony"}))]
    assert plan == [["chronyc", "burst", "4/4"], ["chronyc", "waitsync", "6", "0", "0", "2"], ["chronyc", "makestep"]]
    assert a.privileged and a.helper
    assert any("jump" in str(g.message) for g in a.guards({}, ctx({"chrony"})))     # warn: the clock may step


def test_timesyncd_restart_starts_a_new_exchange():
    plan = [s.argv for s in R.REGISTRY["time.sync_now"].plan({}, ctx({"systemd-timesyncd"}))]
    assert plan == [["systemctl", "restart", "systemd-timesyncd"]]


def test_no_running_client_is_refused_not_started():
    with pytest.raises(V.ValidationError):
        R.REGISTRY["time.sync_now"].guards({}, ctx(set()))


def test_verify_reads_ntp_synchronized():
    chk, = R.REGISTRY["time.sync_now"].verify({}, ctx({"chrony"}))
    assert chk.argv == ["timedatectl", "show", "-p", "NTPSynchronized", "--value"] and chk.retries >= 3
    assert chk.expect(SimpleNamespace(stdout="yes\n", returncode=0)) and not chk.expect(SimpleNamespace(stdout="no\n", returncode=0))
