"""Any local account can write journal entries with fields of its own choice and give a process any name. Neither may break or
empty a page the administrator uses to look for exactly that account."""
import json

import pytest

from lac.core.queries import ops

OK = {"MESSAGE": "sshd: Failed password", "PRIORITY": "4", "__REALTIME_TIMESTAMP": "1000000", "SYSLOG_IDENTIFIER": "sshd", "_PID": "7"}


class Ex:
    def __init__(self, out): self.out = out
    def run(self, argv, **k):
        class R: stdout, stderr, returncode = self.out, "", 0
        return R


@pytest.mark.parametrize("bad", [{"PRIORITY": "abc"}, {"PRIORITY": ["3", "4"]}, {"PRIORITY": "99"}, {"MESSAGE": ["a", "b"]}, {"MESSAGE": [300]},
                                 {"MESSAGE": [[97], "b"]}, {"MESSAGE": None}, {"SYSLOG_IDENTIFIER": ["x", "y"]}])
def test_one_odd_entry_does_not_hide_the_log(bad):
    d = ops.journal(Ex(json.dumps({**OK, **bad}) + "\n[1]\n" + json.dumps(OK)))["entries"]
    assert len(d) == 2 and d[0]["message"] == OK["MESSAGE"] and d[0]["priority"] == 4
    assert all(0 <= e["priority"] <= 7 and isinstance(e["message"], str) and isinstance(e["ident"], str) for e in d)


def test_binary_message_is_still_text():
    assert ops.journal(Ex(json.dumps({**OK, "MESSAGE": [104, 105]})))["entries"][0]["message"] == "hi"


def test_a_process_cannot_pass_for_a_kernel_thread():
    ps = ("    2     0 root 0.0 0.0 0 S 0 99 kthreadd [kthreadd]\n   15     2 root 0.0 0.0 0 I< 0 99 kworker/0:0H [kworker/0:0H]\n"
          " 4242     1 mallory 99.0 0.1 1000 R 0 60 kworker/0:1 [kworker/0:1]\n")
    assert [p["kernel"] for p in ops.processes(Ex(ps))] == [True, True, False]
