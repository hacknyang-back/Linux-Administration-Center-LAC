"""`systemctl show a.timer tmpl@.timer b.timer` prints a, fails on the template and drops everything after it: the page
silently lost every timer behind the first template (10 of 26 on the development machine)."""
from lac.core.actions.timers import timers
from lac.core.models import ExecResult

UNITS = ["a.timer", "m-resort@.timer", "z.timer"]


class Systemd:
    """The behaviour of the real systemctl that matters here."""
    def run(self, argv, **kw):
        if argv[1] == "list-unit-files":
            return ExecResult(kind="exec", display="x", returncode=0, stdout="".join(f"{u} enabled enabled\n" for u in UNITS))
        out, rc = [], 0
        for u in argv[argv.index("--") + 1:]:
            if "@." in u:
                rc = 1
                break
            out.append(f"Id={u}\nActiveState=active\n")
        return ExecResult(kind="exec", display="x", returncode=rc, stdout="\n".join(out))


def test_a_template_timer_does_not_cut_off_the_list():
    assert [r["Id"] for r in timers(Systemd())] == ["a.timer", "z.timer"]
