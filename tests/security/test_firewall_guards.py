"""ufw replaces a rule for the same traffic. The auto-rollback deletes the new rule, so without a check `deny 22` over
`allow 22` ended with neither, and SSH stayed closed on a default-deny host. Output format: ufw 0.36.2 `ufw show added`."""
from types import SimpleNamespace as N

import pytest

from lac.core import registry as R
from lac.core.actions import firewall as F
from lac.core.models import ExecResult

R.load_all()
ADDED = """Added user rules (see 'ufw status' for running firewall):
ufw allow 22/tcp
ufw allow from 10.0.0.0/8 to any port 20:30 proto tcp
ufw allow in on eth0 to any port 53 comment 'my dns'
ufw allow Samba
"""
BASE = {"rule": "deny", "direction": "in", "interface": None, "proto": "tcp", "source": "any", "destination": "any", "port": "22", "comment": None}


def ctx(in_helper=True, rc=0):
    ex = N(run=lambda argv, **k: ExecResult("exec", " ".join(argv), argv, rc, ADDED))
    return N(executor=ex, in_helper=in_helper)


def levels(aid, a, c): return [g.level for g in R.get(aid).guards(a, c)]


@pytest.mark.parametrize("change", [{}, {"rule": "allow"}, {"rule": "allow", "comment": "x"},
                                    {"source": "10.0.0.0/8", "port": "20:30"},
                                    {"interface": "eth0", "proto": "any", "port": "53"}])
def test_a_rule_for_the_same_traffic_is_not_replaced(change):
    assert "deny" in levels("firewall.rule_add", {**BASE, **change}, ctx())


@pytest.mark.parametrize("change", [{"port": "23"}, {"proto": "udp"}, {"source": "10.0.0.0/8"}, {"interface": "eth0"}, {"direction": "out"}])
def test_other_rules_can_still_be_added(change):
    assert "deny" not in levels("firewall.rule_add", {**BASE, **change}, ctx())


def test_unprivileged_preview_does_not_read_ufw():
    c = ctx(in_helper=False)
    c.executor.run = lambda *a, **k: pytest.fail("needs root")
    assert "deny" not in levels("firewall.rule_add", BASE, c)


@pytest.mark.parametrize("port,asked", [("22", True), ("20:30", True), ("18000:19000", True), ("", True), ("23:30", False), ("80", False)])
def test_blocking_a_range_with_a_management_port_asks_for_the_word(port, asked):
    assert ("retype" in levels("firewall.rule_add", {**BASE, "port": port}, ctx(rc=1))) is asked


@pytest.mark.parametrize("port,asked", [("22", True), ("20-30", True), ("80", False)])
def test_nft_drop_range(port, asked):
    assert ("retype" in levels("firewall.nft_rule_add", {"proto": "tcp", "port": port, "source": "any", "verdict": "drop"}, ctx())) is asked
