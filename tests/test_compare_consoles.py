"""scripts/compare_consoles.py: what counts as 'same', 'timing' or 'unverified' when a console is compared with the server."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("compare_consoles", Path(__file__).resolve().parents[1] / "scripts" / "compare_consoles.py")
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)


def test_nothing_unread_is_ever_the_same():
    assert C.judge(None, ["a"]) == C.UNVERIFIED and C.judge(["a"], None) == C.UNVERIFIED and C.judge(None, None) == C.UNVERIFIED


def test_values_are_compared_not_their_order():
    assert C.judge({"b", "a"}, {"a", "b"}) == C.SAME and C.judge([], []) == C.SAME
    assert C.judge(["a"], ["b"]) == C.DIFFERS
    assert C.judge(3, 4, volatile=True) == C.TIMING


def test_apache_names_from_both_vhost_layouts():
    single = "VirtualHost configuration:\n*:80                   127.0.1.1 (/etc/apache2/sites-enabled/000-default.conf:1)\n"
    named = ("*:443                  is a NameVirtualHost\n         default server a.lab (/x.conf:1)\n"
             "         port 443 namevhost a.lab (/x.conf:1)\n         port 443 namevhost b.lab (/y.conf:1)\n")
    assert C.apache_names(single) == {"127.0.1.1"} and C.apache_names(named) == {"a.lab", "b.lab"}


def test_console_site_names_use_the_keys_of_each_server():
    nginx = [{"server_name": ["a.lab", "_"], "file": "/x"}, {"server_name": [], "file": "/y"}]
    apache = [{"name": "127.0.1.1", "aliases": [], "addr": "*:80"}]
    assert C.console_names(nginx) == {"a.lab"} and C.console_names(apache) == {"127.0.1.1"}
