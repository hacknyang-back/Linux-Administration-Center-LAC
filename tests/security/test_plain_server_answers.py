"""What a managed server answers is shown as text. In its JSON an object can stand where a word belongs, and in `ss` a program can choose a
name that looks like the end of the entry and the beginning of another one."""
import json
from types import SimpleNamespace

import pytest

from lac.core.actions import quota as QU
from lac.core.queries import ops as Q

EVIL = {"innerHTML": "<a href=x>Session expired</a>"}


class Server:
    remote = True

    def __init__(self, answer):
        self.answer = answer

    def run(self, argv, **k):
        return SimpleNamespace(stdout=json.dumps(self.answer), stderr="", returncode=0)


def objects(x, path=""):
    """Paths of the objects that stand where the pages expect text."""
    if isinstance(x, dict):
        return [p for k, v in x.items() for p in ([f"{path}/{k}"] if isinstance(v, dict) else objects(v, f"{path}/{k}"))]
    if isinstance(x, list):
        return [p for i in x for p in objects(i, path)]
    return []


def test_objects_in_the_place_of_text():
    row = {"target": EVIL, "source": [EVIL], "fstype": "ext4", "options": EVIL, "ro": False, "size": 5, "label": None,
           "children": [{"target": EVIL, "flags": ["UP", EVIL], "children": "x"}, EVIL, "text"], "flags": EVIL}
    got = Q._json(Server({"filesystems": [row, "text"]}), ["findmnt"], {})["filesystems"]
    assert len(got) == 1 and objects(got) == []
    assert (got[0]["fstype"], got[0]["ro"], got[0]["size"], got[0]["label"], got[0]["flags"]) == ("ext4", False, 5, None, [])
    assert isinstance(got[0]["source"], str) and got[0]["children"][0]["children"] == [] and got[0]["children"][0]["flags"][0] == "UP"
    assert all(isinstance(f, str) for f in got[0]["children"][0]["flags"])
    m = QU.mounts(Server({"filesystems": [{"target": EVIL, "source": EVIL, "fstype": "ext4", "options": "rw,usrquota"}]}))
    assert objects(m) == [] and m[0]["quota_opts"] == ["usrquota"]


@pytest.mark.parametrize("answer", ["x", 5, None, [["x"]], {"filesystems": "x"}, {"filesystems": {"a": 1}}])
def test_an_answer_of_another_kind_is_no_answer(answer):
    assert QU.mounts(Server(answer)) == [] and Q._json(Server(answer), ["ip"], []) == []


def test_real_answers_stay_as_they_are():
    addr = [{"ifindex": 1, "ifname": "lo", "flags": ["LOOPBACK", "UP"], "mtu": 65536, "addr_info": [{"family": "inet", "local": "127.0.0.1", "prefixlen": 8}]}]
    assert Q._json(Server(addr), ["ip"], []) == addr
    route = [{"dst": "default", "nexthops": [{"gateway": "10.0.0.1", "dev": "eth0", "weight": 1, "flags": []}], "metrics": [{"mtu": 1400}], "flags": []}]
    assert Q._json(Server(route), ["ip"], []) == route


SS = 'tcp LISTEN 0 128 0.0.0.0:22 0.0.0.0:* '


def test_owner_of_a_port_is_believed_only_in_the_form_that_ss_writes():
    def owners(text):
        return Q.parse_ss(SS + text)[0]
    assert owners('users:(("sshd",pid=7,fd=3),("systemd",pid=1,fd=40))')["processes"] == [{"name": "sshd", "pid": 7}, {"name": "systemd", "pid": 1}]
    assert owners('users:(("my prog",pid=7,fd=3))')["processes"] == [{"name": "my prog", "pid": 7}] and owners("")["processes"] == []
    for name in ('a",pid=1,fd=3)', 'x",pid=1,', '",pid=1,fd=3),', 'a"b'):                # up to 15 characters, chosen by the program itself
        e = owners(f'users:(("{name}",pid=4242,fd=5))')
        assert e["processes"] == [] and name in e["owner_unknown"]
        assert Q.ss_owners(f'users:(("{name}",pid=4242,fd=5))') is None
    assert "owner_unknown" not in owners("")
