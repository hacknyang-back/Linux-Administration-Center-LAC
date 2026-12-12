"""Seen on a real node: a site on a port another program held was written and enabled, nginx reload reported success,
the post-check failed, and nginx would not have started again. The action must refuse before writing anything."""
import pytest

import lac.core.actions  # noqa: F401 — registers the actions
from lac.core import registry as R
from lac.core.models import ExecResult


class Ex:
    remote = False

    def __init__(self, listeners: str):
        self.listeners, self.calls = listeners, []

    def run(self, argv, **kw):
        self.calls.append(argv)
        return ExecResult(kind="exec", display=" ".join(argv), returncode=0, stdout=self.listeners, stderr="")

    def exists(self, path):
        return False

    def read_text(self, path, *a, **kw):
        raise OSError("none")

    def listdir(self, path):
        return []


def guards(action, ex, port=8443):
    a = {"name": "x", "port": port, "server_names": ["_"], "mode": "static", "root": "/srv/x", "upstream": "", "tls": "off"}
    return R.REGISTRY[action].guards(a, R.Context(executor=ex))


FAC = 'LISTEN 0 2048 0.0.0.0:8443 0.0.0.0:* users:(("python",pid=983,fd=10))\n'


@pytest.mark.parametrize("action,own", [("web.site_set", "nginx"), ("apache.site_set", "apache2")])
def test_a_port_another_program_holds_is_refused(action, own):
    g = guards(action, Ex(FAC))
    assert [x.level for x in g] == ["deny"] and "python" in g[0].message["en"] and "8443" in g[0].message["ko"]
    assert not [x for x in guards(action, Ex(FAC.replace('"python"', f'"{own}"'))) if x.level == "deny"]   # its own port
    assert not guards(action, Ex(""))                                                               # free port
    assert not guards(action, Ex("LISTEN 0 511 0.0.0.0:80 0.0.0.0:*\n"), port=80)                   # owner unreadable
