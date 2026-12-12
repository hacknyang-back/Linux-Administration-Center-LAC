"""The firewall page's parser. On a remote server each step displays as `ssh … 'sudo -n -- ufw status verbose'`: matching
outputs by that text found nothing, so every remote server showed "UFW inactive, 0 rules, 0 tables" whatever it had."""
import pytest

from lac.core.models import ActionResult, ExecResult
from lac.core.queries import ops as QO

PLAN = ("ufw status verbose", "ufw status numbered", "nft list ruleset", "iptables -S", "ip6tables -S", "iptables-legacy -S")
OUT = ("Status: active\nLogging: on (low)\nDefault: deny (incoming), allow (outgoing), disabled (routed)\n",
       "Status: active\n\n     To                         Action      From\n[ 1] 22/tcp                     ALLOW IN    Anywhere\n",
       "table inet filter {\n\tchain input {\n\t}\n}\n", "-P INPUT DROP\n-N ufw-user-input\n", "-P INPUT DROP\n", "")


class Ex:
    def run(self, argv, **kw):
        return ExecResult(kind="exec", display=" ".join(argv), returncode=0, stdout="")

    def read_text(self, path, *a, **kw):
        raise OSError("none")

    def which(self, name):
        return "/usr/sbin/" + name


def read(status="success", remote=True, rc=(0,) * 6, out=OUT):
    wrap = "ssh -p 22 guru@10.0.0.5 'sudo -n -- {}'" if remote else "{}"
    steps = [ExecResult(kind="exec", display=wrap.format(c), returncode=r, stdout=o if not r else "") for c, o, r in zip(PLAN, out, rc)]
    return ActionResult(action="firewall.read", status=status, steps=steps)


@pytest.mark.parametrize("remote", [True, False])
def test_local_and_remote_reads_are_parsed_alike(remote):
    d = QO.firewall(Ex(), read(remote=remote))
    assert d["privileged"] is True and d["ufw_active"] is True and [r["to"] for r in d["ufw_rules"]] == ["22/tcp"]
    assert d["nft_tables"] == [{"family": "inet", "name": "filter", "ufw_chains": 0}] and d["iptables_ufw_chains"] == ["ufw-user-input"]
    assert d["ufw_defaults"].startswith("deny (incoming)")


def test_a_refused_read_claims_nothing():
    d = QO.firewall(Ex(), read("permission_required", rc=(1,) * 6))
    assert d["privileged"] is False
    assert not {"ufw_active", "ufw_rules", "nft_tables", "nft_ufw_chain_count", "iptables_ufw_chains", "iptables_rules"} & set(d)


def test_a_command_that_failed_claims_nothing_but_the_others_are_shown():
    d = QO.firewall(Ex(), read("failed", rc=(1, 1, 0, 0, 0, 127)))
    assert d["privileged"] is True and d["nft_tables"] and not {"ufw_active", "ufw_rules"} & set(d)
