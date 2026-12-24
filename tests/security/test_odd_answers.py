"""Answers in a form that no real server or program gives: the one question fails, and what was begun is still reported and recorded."""
import json
import time
from types import SimpleNamespace as N

import pytest

from lac.core import registry as R
from lac.core import remote as RM
from lac.core.actions import infra, sysconf, web
from lac.core.audit import AuditLog
from lac.core.executor import MAX_ITEMS, LocalExecutor
from lac.core.inventory import Inventory
from lac.core.models import ExecResult
from lac.core.queries import ops
from lac.core.rollback import RollbackManager
from lac.core.runner import MAY_RUN, Runner, run_checks

R.load_all()


def boom(*a, **k): raise IndexError("list index out of range")


def test_a_check_that_cannot_read_the_answer_is_a_failed_check():
    c = run_checks([R.Check("size", ["echo", "hello"], boom), R.Check("next", ["true"])], LocalExecutor("/x"), "en")
    assert [x.passed for x in c] == [False, True] and "hello" in c[0].output and "IndexError" in c[0].output


class Server(LocalExecutor):
    """A managed server: commands run here. `ansible` answers that everything went well."""
    remote, target, user, address, server = True, "web1", "lac", "lac@10.0.0.1:22", {"id": 1, "name": "web1", "port": 22}
    inv = N(ansible_bin="ansible", inventory_file="i", ansible_cfg="c")

    def run(self, argv, **k):
        return ExecResult("exec", "", argv, 0, "web1 | CHANGED | rc=0 >>\n") if argv[0] == "ansible" else super().run(argv, **k)


@pytest.mark.parametrize("broken", ["verify", "result", "plan"])
def test_what_was_begun_is_recorded_with_its_way_back(tmp_path, monkeypatch, broken):
    step = lambda a, c: [RM.command_step(c, ["true"], become=True)]  # noqa: E731
    act = R.Action(id="t.x", area="network", title=R.T("t", "t"), params=[], plan=step, remote=boom if broken == "plan" else step,
                   verify=lambda a, c: [R.Check("x", ["echo", "1"], boom if broken == "verify" else None)],
                   result=boom if broken == "result" else None, rollback=lambda a, c: ("firewall.disable", {}))
    monkeypatch.setitem(R.REGISTRY, "t.x", act)
    ex, rb, log = Server("/x"), RollbackManager(tmp_path), AuditLog(tmp_path / "a.db")
    res = Runner(ex, log, "lac", str(tmp_path), rb, manager=ex).run("t.x", {}, rollback_seconds=60)
    assert res.status == "failed" and log.query(limit=5)[0]["status"] == "failed"
    if broken == "plan":
        assert "nothing was done" in res.message and not rb.pending()
    else:
        assert "rollback" in res.data and len(rb.pending()) == 1
        assert (MAY_RUN["en"] in res.message) is (broken == "result")
    assert Runner(ex, log, "lac", str(tmp_path), rb, manager=ex).preview("t.x", {})["ok"] is (broken != "plan")


def test_a_server_that_names_thousands_of_files_is_not_asked_for_each():
    asked = []
    ex = N(remote=True, list_dir=lambda d: [f"{i}.conf" for i in range(MAX_ITEMS + 1)], read_text=lambda p: asked.append(p) or "")
    with pytest.raises(RM.RemoteError):
        sysconf.settings(ex)
    assert not asked


pytest.importorskip("fastapi")
from tests.security.test_confirm_what_is_shown import client  # noqa: E402,F401


def test_a_preview_does_not_go_on_for_minutes(client, monkeypatch):  # noqa: F811
    from lac.web import app
    sid, budgets = client.app.state.lac.inventory.add({"name": "s1", "host": "10.0.0.1", "user": "lac"})["id"], []
    monkeypatch.setattr(RM.SSHExecutor, "run", lambda self, argv, **k: budgets.append(self.budget) or ExecResult("exec", "", argv))
    h, body = {"X-LAC-Target": str(sid)}, {"args": {"unit": "cron.service"}}
    client.post("/api/actions/service.restart/preview", json=body, headers=h)
    assert budgets and len({id(b) for b in budgets}) == 1 and budgets[0].end - time.monotonic() <= app.PREVIEW_SECONDS < 60


# ------------------------------------------------------------------ whose socket is it
def ss(owners): return f'tcp LISTEN 0 511 0.0.0.0:8080 0.0.0.0:* users:({owners})'


FORGED = [ss('("nginx",pid=1,fd=3)",pid=999,fd=3)'), ss('("a",pid=1",pid=999,fd=3)'), ss('("x")),(("nginx",pid=999,fd=3)')]


@pytest.mark.parametrize("line", FORGED)
def test_a_program_cannot_name_another_owner(line):
    assert not ops.ss_owners(line) and infra.parse_ss(line.replace("tcp LISTEN", "tcp LISTEN"))[0]["procs"] == []
    assert ops.parse_ss(line)[0]["processes"] == []
    ctx = N(executor=N(run=lambda *a, **k: ExecResult("exec", "", [], 0, line)))
    g = web.port_guard(ctx, 8080, "nginx")
    assert [x.level for x in g] == ["deny"] and "cannot be read" in g[0].message["en"] and "알 수 없는" in g[0].message["ko"]


def test_real_owners_are_read_as_before():
    line = ss('("nginx",pid=12,fd=6),("nginx",pid=13,fd=6)')
    assert ops.ss_owners(line) == [{"name": "nginx", "pid": 12}, {"name": "nginx", "pid": 13}] == infra.parse_ss(line)[0]["procs"]
    for daemon, denied in (("nginx", False), ("apache2", True)):
        ctx = N(executor=N(run=lambda *a, **k: ExecResult("exec", "", [], 0, line + "\n" + FORGED[0])))
        assert bool(web.port_guard(ctx, 8080, daemon)) is denied
    assert not web.port_guard(N(executor=N(run=lambda *a, **k: ExecResult("exec", "", [], 0, line.split(" users")[0]))), 8080, "nginx")


# ------------------------------------------------------------------ connection test
def test_one_odd_server_does_not_take_the_others_with_it(client, monkeypatch):  # noqa: F811
    inv = client.app.state.lac.inventory
    a, b = (inv.add({"name": n, "host": h, "user": "lac"}) for n, h in (("odd", "10.0.0.1"), ("fine", "10.0.0.2")))
    monkeypatch.setattr(Inventory, "public_key", lambda self: "k")
    inv.record_check(a["id"], "ok", "", "yes", "ok", {"info": {}})
    monkeypatch.setattr(RM.SSHExecutor, "run", lambda self, argv, **k: ExecResult("exec", "", argv, 0, "lac\n"))
    monkeypatch.setattr(RM, "collect_facts", lambda ex: int("not a number") if ex.target == "odd" else {"info": {}})
    r = client.post("/api/servers/test", json={"ids": [a["id"], b["id"]]})
    assert r.status_code == 200, r.text
    odd, fine = r.json()["results"]
    assert odd["status"] == "failed" and "could not be read (ValueError" in odd["message"]
    assert (inv.get(a["id"])["status"], inv.get(b["id"])["status"]) == ("ssh_error", "ok") and json.dumps(fine["data"]["facts"]) == '{"info": {}}'


@pytest.mark.parametrize("rc,word,age,ok,late,status", [(0, "", 0, True, False, "kept"), (3, "RESTORE_RAN", 60, False, True, "fired_on_target"),
                                                       (3, "RESTORE_FAILED", 60, False, False, "failed_on_target"),
                                                       (3, "RESTORE_RAN", 5, False, False, "unknown"),          # gone long before its time: started again?
                                                       (1, "", 0, False, False, None)])
def test_keep_reports_what_the_server_says(client, monkeypatch, rc, word, age, ok, late, status):  # noqa: F811
    from lac.core import runner
    st = client.app.state.lac
    srv = st.inventory.add({"name": "s1", "host": "10.0.0.1", "user": "lac"})
    st.rollbacks.arm_remote("abc123abc123", srv, "lac-rollback-abc123abc123", 60, "t", "a", "firewall.disable", armed_at=time.time() - age)
    out = f"s1 | {'FAILED' if rc else 'CHANGED'} | rc={rc} >>\n" + (getattr(runner, word) if word else "")
    monkeypatch.setattr(Runner, "remote_timer", lambda self, unit, op: ExecResult("exec", "", [], 2 if rc else 0, out))
    r = client.post("/api/rollbacks/abc123abc123/confirm").json()
    assert (r["ok"], r["late"]) == (ok, late) and [h["status"] for h in st.rollbacks.history] == ([status] if status else [])
    assert len(st.rollbacks.pending()) == (0 if status else 1)
    assert client.post("/api/rollbacks/ffffffffffff/confirm").json() == {"ok": False, "state": "unknown", "late": False, "history": []}
