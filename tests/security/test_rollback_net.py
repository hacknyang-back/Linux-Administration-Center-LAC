"""The way back from a network or firewall change: it must really lead to the old state, exactly once, and never be a surprise."""
import json
import os
import subprocess
from types import SimpleNamespace as N

import pytest

from lac.core import registry as R
from lac.core.actions import firewall as F
from lac.core.models import ExecResult
from lac.core.rollback import RollbackManager
from lac.core.runner import Runner

R.load_all()
UUID = "11111111-2222-3333-4444-555555555555"
OLD = {"ipv4.method": "manual", "ipv4.addresses": "192.168.56.10/24", "ipv4.gateway": "", "ipv4.dns": "", "ipv4.routes": "",
       "connection.autoconnect": "yes", "802-3-ethernet.mtu": "auto"}


class Nmcli:
    """A connection profile that `nmcli connection modify` really changes."""
    remote = False

    def __init__(self, prof, ctype="802-3-ethernet", default="ens33"): self.prof, self.type, self.default = dict(prof), ctype, default

    def run(self, argv, **k):
        out = ""
        if argv[0] == "ip":
            out = json.dumps([{"dst": "default", "dev": self.default}])
        elif argv[:3] == ["nmcli", "-t", "-f"]:
            out = f"lab:{UUID}:{self.type}:ens37:yes\n"
        elif argv[:2] == ["nmcli", "-g"]:
            out = "\n".join(self.prof.get(p, "") for p in argv[2].split(",")) + "\n"
        elif argv[:3] == ["nmcli", "connection", "modify"]:
            self.prof.update(zip(argv[4::2], argv[5::2]))
        return ExecResult("exec", " ".join(argv), argv, 0, out)


def there_and_back(ex, change):
    ctx, act = N(executor=ex, in_helper=False, app_user="u"), R.get("network.modify")
    a = act.validate({"connection": UUID, **change}, ctx)
    aid, raw = act.rollback(a, ctx)
    for st in act.plan(a, ctx):
        ex.run(st.argv)
    changed = dict(ex.prof)
    back = R.get(aid).validate(json.loads(json.dumps(raw)), ctx)
    for st in R.get(aid).plan(back, ctx):
        ex.run(st.argv)
    return changed


@pytest.mark.parametrize("change", [{"gateway": "192.168.56.99"}, {"routes": ["10.0.0.0/8 192.168.56.99 1"]}, {"dns": ["10.9.9.9"]},
                                    {"gateway": "192.168.56.99", "routes": ["10.0.0.0/8"], "dns": ["1.1.1.1"], "mtu": 1400, "autoconnect": False}])
def test_what_was_added_to_an_empty_field_is_removed_again(change):
    ex = Nmcli(OLD)
    assert there_and_back(ex, change) != OLD and ex.prof == OLD


@pytest.mark.parametrize("old,change", [
    ({"ipv4.method": "auto", "ipv4.addresses": ""}, {"method": "manual", "addresses": ["10.0.0.5/24"], "gateway": "10.0.0.1"}),
    ({"ipv4.gateway": "192.168.56.1", "ipv4.dns": "1.1.1.1,8.8.8.8", "ipv4.routes": "10.0.0.0/8 192.168.56.1"}, {"method": "auto"}),
    ({"ipv4.gateway": "192.168.56.1", "ipv4.dns": "1.1.1.1", "802-3-ethernet.mtu": "9000"},
     {"addresses": ["192.168.56.77/24"], "gateway": "192.168.56.2", "dns": ["9.9.9.9"], "mtu": 1500})])
def test_old_values_come_back(old, change):
    ex = Nmcli({**OLD, **old})
    assert there_and_back(ex, change) != {**OLD, **old} and ex.prof == {**OLD, **old}


@pytest.mark.parametrize("ctype,default,level", [("802-3-ethernet", "ens33", "retype"), ("dummy", "ens33", "confirm"), ("802-3-ethernet", "ens37", "deny")])
def test_deleting_a_connection_in_use_asks_for_its_name(ctype, default, level):
    ctx = N(executor=Nmcli(OLD, ctype, default), in_helper=False, app_user="u")
    assert [g.level for g in R.get("network.delete").guards({"connection": UUID}, ctx)] == [level]


# ------------------------------------------------------------------ firewall
def fw(remote=False, active=True, port=22, in_helper=False, conf="ENABLED=yes", third="443/tcp ALLOW IN Anywhere"):
    """This machine (its helper answers what root sees), or a server."""
    numbered = "Status: active\n\n[ 1] 22/tcp                     ALLOW IN    Anywhere\n[ 2] 2222                       LIMIT IN    Anywhere\n[ 3] " + third + "\n"
    ex = N(remote=remote, server={"port": port}, read_text=lambda p: conf + "\n",
           run=lambda argv, **k: ExecResult("exec", "", argv, 0, numbered if "numbered" in argv else "" if argv[-1] == "added" or "nft" in argv else "Status: active\n" if active else "Status: inactive\n"))
    ex.helper = lambda payload, timeout=0: {"ok": True, "steps_ok": True, "steps": [
        {**ex.run(st.argv).to_dict(), "argv": st.argv} for st in R.get(payload["action"]).plan({}, N(executor=ex, in_helper=True))]}
    return N(executor=ex, in_helper=in_helper, app_user="u")


@pytest.mark.parametrize("text", ["22/tcp ALLOW IN Anywhere", "22/tcp (v6) ALLOW IN Anywhere (v6)", "20:30/tcp ALLOW IN 10.0.0.0/8 # my net", "OpenSSH on eth0 LIMIT IN Anywhere",
                                  "80,18710/tcp ALLOW IN Anywhere (log)", "Anywhere ALLOW IN 10.1.1.1", "10.3.3.3 22/tcp ALLOW IN 10.2.2.2 99/tcp",
                                  "Anywhere on eth1 ALLOW FWD Anywhere on eth0", "5.6.7.8 OpenSSH ALLOW IN Anywhere"])
def test_deleting_the_rule_that_lets_ssh_in_asks_for_a_word_and_comes_back(text):
    """The last two are rules that LAC cannot read. It need not: the files come back as they were."""
    act, ctx = R.get("firewall.rule_delete"), fw(third=text)
    a = act.validate({"number": 3, "expect": text}, ctx)
    (g,) = act.guards(a, ctx)
    assert g.level == "retype" and "comes back" in g.message["en"]
    aid, raw = act.rollback(a, ctx)
    assert aid == "firewall.rules_restore" and R.get(aid).validate(raw, ctx)


@pytest.mark.parametrize("text", ["22/tcp DENY IN Anywhere", "25/tcp ALLOW OUT Anywhere (out)"])
def test_other_rules_are_deleted_as_before(text):
    act, ctx = R.get("firewall.rule_delete"), fw(third=text)
    a = act.validate({"number": 3, "expect": text}, ctx)
    assert [g.level for g in act.guards(a, ctx)] == ["confirm"] and act.rollback(a, ctx) is None


@pytest.mark.parametrize("text", ["2222/tcp ALLOW IN Anywhere", "443/tcp LIMIT IN 10.0.0.0/8", "9999 (v6) ALLOW IN Anywhere (v6)"])
def test_every_rule_that_lets_something_in_comes_back(text):
    """LAC knows the usual ports of SSH and its own, not each way in: sshd on 2222, LAC on another port, a proxy."""
    act, ctx = R.get("firewall.rule_delete"), fw(third=text)
    a = act.validate({"number": 3, "expect": text}, ctx)
    (g,) = act.guards(a, ctx)
    assert g.level == "confirm" and "comes back" in g.message["en"] and "cut" in g.message["en"] and act.rollback(a, ctx)[0] == "firewall.rules_restore"


def test_every_rule_deleted_by_its_definition_comes_back_too():
    act, ctx = R.get("firewall.rule_delete_spec"), fw()
    real = ctx.executor.run
    ctx.executor.run = lambda argv, **k: ExecResult("exec", "", argv, 0, "ufw allow 2222/tcp\nufw deny 23/tcp\n") if argv[-1] == "added" else real(argv)
    a = act.validate({"rule": "allow", "proto": "tcp", "port": "2222"}, ctx)
    assert [g.level for g in act.all_guards(a, ctx)] == ["confirm"] and act.rollback(a, ctx)[0] == "firewall.rules_restore"
    a = act.validate({"rule": "deny", "proto": "tcp", "port": "23"}, ctx)
    assert act.all_guards(a, ctx) == [] and act.rollback(a, ctx) is None


@pytest.mark.parametrize("line,there", [("ufw allow 80/tcp", True), ("ufw allow 8080/tcp", False), ("ufw allow 80/udp", False), ("ufw deny 80/tcp", False),
                                        ("ufw allow log 80/tcp comment 'x'", True), ("ufw allow from 10.0.0.0/8 to any port 80 proto tcp", False)])
def test_a_rule_is_not_taken_for_another_one_when_it_is_checked(line, there):
    act, ctx = R.get("firewall.rule_add"), fw()
    a = act.validate({"rule": "allow", "proto": "tcp", "port": "80"}, ctx)
    say = ExecResult("exec", "", [], 0, "Added user rules (see 'ufw status' for running firewall):\n" + line + "\n", "")
    assert act.verify(a, ctx)[0].expect(say) is there
    act = R.get("firewall.rule_delete_spec")
    a = act.validate({"rule": "allow", "proto": "tcp", "port": "80"}, ctx)
    assert act.verify(a, ctx)[0].expect(say) is not there


def test_the_ssh_port_of_the_server_counts():
    act, ctx = R.get("firewall.rule_delete"), fw(remote=True, port=2222)
    a = act.validate({"number": 2, "expect": "2222 LIMIT IN Anywhere"}, ctx)
    assert [g.level for g in act.guards(a, ctx)] == ["retype"] and act.rollback(a, ctx)


def server(tmp_path, action, args, tools, rc=0):
    """Run it on a server that is this shell: the two (or more) steps as Ansible would run them, with `tools` as its programs."""
    ex = fw(remote=True, active=False, conf="ENABLED=no").executor
    ex.server, ex.target, ex.address, ex.user = {"id": 7, "name": "n", "port": 22}, "n", "u@h", "u"
    ex.inv = N(ansible_bin="ansible", inventory_file="i", ansible_cfg="c")
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    for name, text in tools.items():
        (bin_ / name).write_text(f'#!/bin/sh\necho "{name} $*" >> {tmp_path}/log\n{text}\n')
        (bin_ / name).chmod(0o755)
    (tmp_path / "log").write_text("")
    seen = []

    def ansible(argv, **k):
        text = lambda x: x["__ansible_unsafe"] if isinstance(x, dict) else x  # noqa: E731
        cmd = [text(x) for x in json.loads(argv[argv.index("-a") + 1])["argv"]]
        seen.append(cmd)
        p = subprocess.run(cmd, env={"PATH": f"{bin_}:/usr/bin:/bin"}, capture_output=True, text=True)
        out = "n | CHANGED => " + json.dumps({"changed": True, "rc": 0, "msg": p.stdout}) if p.returncode == 0 else \
            "n | FAILED! => " + json.dumps({"changed": True, "rc": p.returncode, "msg": p.stderr})
        return ExecResult("exec", "", argv, 2 if p.returncode else 0, out, "")
    rb = RollbackManager(tmp_path)
    res = Runner(ex, None, "u", str(tmp_path), rb, manager=N(run=ansible, remote=False)).run(action, args, confirm=True, rollback_seconds=60)
    return res, rb, (tmp_path / "log").read_text().splitlines(), seen


ALIVE = {"systemd-run": "", "systemctl": "exit 0", "ufw": ""}


def test_on_a_server_the_time_counts_from_the_end_of_the_change(tmp_path):
    """The timer that is set first is only for the case that the change is cut off. The one for the answer starts when the change is done."""
    res, rb, log, seen = server(tmp_path, "firewall.enable", {}, ALIVE)
    first, alive, change, short = log[:4]
    unit = rb.pending(raw=True)[0]["unit"]
    assert first.startswith(f"systemd-run --unit={unit} --on-active=660s ") and alive.endswith(f"is-active {unit}.timer") and change == "ufw --force enable"
    assert short.startswith(f"systemd-run -q --unit={unit}-now --on-active=60s ") and 'start "$$0.service"' in short and log[-1].endswith(unit)
    assert 50 < rb.pending()[0]["remaining"] <= 60


def test_on_a_server_nothing_is_changed_when_the_way_back_is_gone(tmp_path):
    res, rb, log, _ = server(tmp_path, "firewall.enable", {}, {**ALIVE, "systemctl": "exit 3"})
    assert res.status == "failed" and "nothing was changed" in res.message and not any(x.startswith("ufw") for x in log)


def test_on_a_server_a_change_that_fails_starts_the_time_too(tmp_path):
    res, rb, log, _ = server(tmp_path, "firewall.enable", {}, {**ALIVE, "ufw": "echo broken >&2; exit 1"})
    assert res.status == "failed" and "broken" in res.message and any("-now --on-active=60s" in x for x in log) and rb.pending()


def test_a_dollar_sign_reaches_the_way_back_on_a_server_as_it_is(tmp_path):
    """systemd puts variables into the words of the command that a timer runs, and reads $$ as one $."""
    *_, seen = server(tmp_path, "firewall.rule_add", {"rule": "allow", "port": "80"}, ALIVE)
    words = seen[0][seen[0].index("--") + 1:]
    assert words[0] == "sh" and not any("$" in w.replace("$$", "") for w in words)
    act, ctx = R.get("firewall.rules_restore"), fw()
    assert [w.replace("$$", "$") for w in words] == act.plan(act.validate({"way_back": words[-1]}, ctx), ctx)[0].argv


def test_every_change_with_a_way_back_starts_the_time_at_its_end(monkeypatch):
    """Each of them builds its steps for a server with same_argv(), which is where the time is started."""
    from lac.core.remote import same_argv
    code = same_argv(lambda a, c: []).__code__
    acts = [a for a in R.REGISTRY.values() if a.rollback]
    assert len(acts) > 8 and all(a.remote.__code__ is code for a in acts), [a.id for a in acts if a.remote.__code__ is not code]


def test_a_script_for_a_server_uses_no_named_variable(tmp_path):
    """Ansible puts variables in, and only 2.16 or later can be told not to. LAC also works with the Ansible of Ubuntu 22.04."""
    for i, (action, args) in enumerate((("firewall.enable", {}), ("firewall.rule_add", {"rule": "allow", "port": "80"}))):
        (tmp_path / str(i)).mkdir()
        *_, seen = server(tmp_path / str(i), action, args, ALIVE)
        assert not [w for cmd in seen for w in cmd if __import__("re").search(r"\$[A-Za-z_{]", w)]


def test_a_firewall_that_was_on_is_never_switched_off_by_the_way_back():
    act = R.get("firewall.enable")
    assert act.precheck({}, fw(remote=True)) and act.rollback({}, fw(remote=True)) is None
    # off now but on at boot (`systemctl stop ufw`): switching it on is a change like any other, and the way back keeps the boot setting
    for conf, back in (("ENABLED=no", "firewall.disable"), ("ENABLED=yes", "firewall.stop")):
        for remote in (True, False):
            assert act.rollback({}, fw(remote=remote, active=False, conf=conf)) == (back, {})
        assert [s.argv for s in act.plan({}, fw(active=False, conf=conf, in_helper=True))] == [["ufw", "--force", "enable"]]
    # this machine: only the helper sees that it is on already. It then runs nothing (and see test_firewall_way_back.py)
    assert act.rollback({}, fw()) is None and act.plan({}, fw(in_helper=True)) == []


def test_no_way_back_when_the_helper_ran_nothing(tmp_path, monkeypatch):
    from lac.core.executor import LocalExecutor
    act = R.Action(id="t.x", area="firewall", title=R.T("t", "t"), params=[], privileged=True, helper=True, plan=lambda a, c: [R.Step(["true"])],
                   rollback=lambda a, c: ("firewall.disable", {}))
    monkeypatch.setitem(R.REGISTRY, "t.x", act)
    ex = LocalExecutor("/x")
    step = {"kind": "exec", "display": "true", "argv": ["true"], "returncode": 0}
    for steps in ([], [step]):
        rb = RollbackManager(tmp_path)
        rb.runner = r = Runner(ex, None, "u", str(tmp_path), rb)
        monkeypatch.setattr(ex, "helper_available", lambda: True)
        monkeypatch.setattr(r, "helper_status", lambda **k: {"usable": True, "current": True})
        monkeypatch.setattr(ex, "helper", lambda *a, **k: {"ok": True, "steps_ok": True, "steps": steps, "checks": []})
        res = r.run("t.x", {}, rollback_seconds=60)
        for t in rb.timers.values():
            t.cancel()
        assert res.status == "success" and ("rollback" in res.data) is bool(steps)


@pytest.mark.parametrize("typed,written", [("0022", "22"), ("22", "22"), ("0020-0030", "20-30"), ("20:30", "20-30")])
def test_an_nft_port_is_the_number_that_was_meant(typed, written):
    assert R.get("firewall.nft_rule_add").validate({"port": typed}, fw())["port"] == written          # nft reads 0022 as octal: 18


def test_an_added_nft_rule_is_taken_out_alone(tmp_path):
    """The restore looks for the text of the rule as nft prints it, and deletes the newest one."""
    act, ctx = R.get("firewall.nft_rule_add"), fw()
    a = act.validate({"port": "20:30", "verdict": "drop", "source": "10.0.0.5"}, ctx)
    aid, raw = act.rollback(a, ctx)
    argv = R.get(aid).plan(R.get(aid).validate(raw, ctx), ctx)[0].argv
    rows = ["tcp dport 20-30 counter packets 1 bytes 2 drop # handle 4", "ip saddr 10.0.0.5 tcp dport 20-30 counter packets 1 bytes 2 drop # handle 5",
            "ip saddr 10.0.0.5 tcp dport 20-30 counter packets 0 bytes 0 drop # handle 7", "ip saddr 10.0.0.5 tcp dport 20-30 counter packets 0 bytes 0 accept # handle 9"]
    (tmp_path / "list").write_text("table inet lac_filter {\n\tchain input {\n" + "".join(f"\t\t{r}\n" for r in rows) + "\t}\n}\n")
    (tmp_path / "nft").write_text(f'#!/bin/sh\nif [ "$1" = -a ]; then cat {tmp_path}/list; else echo "$*" >> {tmp_path}/log; fi\n')
    (tmp_path / "nft").chmod(0o755)
    subprocess.run(argv, env={"PATH": f"{tmp_path}:/usr/bin:/bin"}, check=True)
    assert (tmp_path / "log").read_text() == "delete rule inet lac_filter input handle 7\n"


# ------------------------------------------------------------------ keep / revert on the server itself
SYSTEMCTL = """#!/bin/sh
echo "$*" >> "$LOG"
case "$1" in
  stop) [ "$TIMER" = active ];;
  show) echo "$STATUS";;
  is-active) case "$2" in *.timer) echo "$TIMER";; *) echo "$SERVICE";; esac; [ "$SERVICE" = active ];;
esac
"""


@pytest.fixture
def target(tmp_path):
    """remote_timer() with the command it would send to the server, run here with a stand-in for systemctl."""
    (tmp_path / "systemctl").write_text(SYSTEMCTL)
    (tmp_path / "systemctl").chmod(0o755)

    (tmp_path / "lac-rollback-0").touch()           # stands for /run/<unit>: written at the change, gone after a reboot

    def go(op, timer="active", service="inactive", status="0"):
        log = tmp_path / "log"
        log.unlink(missing_ok=True)

        def ansible(argv, **k):
            text = lambda x: x["__ansible_unsafe"] if isinstance(x, dict) else x  # noqa: E731
            cmd = [text(x).replace("/run/", f"{tmp_path}/") for x in json.loads(argv[argv.index("-a") + 1])["argv"]]
            p = subprocess.run(cmd, env={"PATH": f"{tmp_path}:/usr/bin:/bin", "LOG": str(log), "TIMER": timer, "SERVICE": service, "STATUS": status}, capture_output=True, text=True)
            return ExecResult("exec", "", argv, 2 if p.returncode else 0, f"n | {'FAILED' if p.returncode else 'CHANGED'} | rc={p.returncode} >>\n"
                              + (p.stdout.rstrip("\n") + "non-zero return code\n" if p.returncode else p.stdout))        # as ansible-core 2.17 prints it
        ex = N(remote=True, target="n", address="u@h", user="u", server={"id": 1, "name": "n", "port": 22},
               inv=N(ansible_bin="ansible", inventory_file="i", ansible_cfg="c"))
        return Runner(ex, manager=N(run=ansible)).remote_timer("lac-rollback-0", op), log.read_text().splitlines()
    return go


def test_revert_now_does_not_run_a_second_time_later(target):
    r, log = target("revert")
    assert r.returncode == 0 and log[:3] == ["start lac-rollback-0.service", "stop lac-rollback-0.timer", "stop lac-rollback-0-now.timer"]
    r, log = target("revert", timer="inactive")
    assert r.returncode == 0, "the old state is back: a timer that could not be stopped does not make that an error"


def test_revert_now_says_so_when_the_old_state_did_not_come_back(target):
    from lac.core import runner
    r, _ = target("revert", service="failed")
    assert r.returncode != 0 and runner.restore_state(r) == "failed"
    r, _ = target("revert", service="failed", status="93")
    assert runner.restore_state(r) == "elsewhere"                      # somebody else changed the rules: nothing was overwritten


@pytest.mark.parametrize("timer,service,status,state", [("active", "inactive", "0", None), ("active", "active", "0", None), ("inactive", "inactive", "0", "ran"),
                                                        ("inactive", "failed", "1", "failed"), ("active", "failed", "93", "elsewhere")])
def test_lac_asks_the_server_how_it_ended(target, timer, service, status, state):
    from lac.core import runner
    r, log = target("ask", timer, service, status)
    assert runner.restore_state(r) == state and not any(x.startswith(("stop", "start")) for x in log)


def test_a_server_that_was_started_again_is_not_called_restored(target, tmp_path):
    """Its timers are gone, and the change is still there."""
    from lac.core import runner
    (tmp_path / "lac-rollback-0").unlink()
    for op in ("ask", "confirm"):
        assert runner.restore_state(target(op, "inactive")[0]) == "unknown"


@pytest.mark.parametrize("timer,service,kept", [("active", "inactive", True), ("active", "active", False), ("active", "activating", False),
                                                ("active", "failed", False), ("inactive", "inactive", False)])
def test_keep_says_so_when_the_restore_has_already_run(target, timer, service, kept):
    from lac.core import runner
    r, _ = target("confirm", timer, service)
    assert (r.returncode == 0) is kept and (runner.restore_state(r) is None) is kept


# ------------------------------------------------------------------ when is the way back armed
def arm(tmp_path, monkeypatch, plan, verify=None, rollback=("file.touch", {"path": "/tmp/lac-test-x"})):
    act = R.Action(id="t.x", area="network", title=R.T("t", "t"), params=[], plan=plan, verify=verify, rollback=lambda a, c: rollback)
    monkeypatch.setitem(R.REGISTRY, "t.x", act)
    from lac.core.executor import LocalExecutor
    rb = RollbackManager(tmp_path)
    r = Runner(LocalExecutor("/x"), None, "u", str(tmp_path), rb)
    rb.runner = r
    res = r.run("t.x", {}, rollback_seconds=60)
    for t in rb.timers.values():
        t.cancel()
    return res, rb


def test_a_change_done_halfway_keeps_its_way_back(tmp_path, monkeypatch):
    done, fails = R.Step(["true"]), R.Step(["false"])
    assert "rollback" in arm(tmp_path, monkeypatch, lambda a, c: [done])[0].data
    res, _ = arm(tmp_path, monkeypatch, lambda a, c: [done, fails])
    assert res.status == "failed" and "rollback" in res.data
    res, _ = arm(tmp_path, monkeypatch, lambda a, c: [done], lambda a, c: [R.Check("x", ["false"])])
    assert res.status == "failed" and "rollback" in res.data
    # one command can do half of its work and then fail: `ufw --force enable` with a fault in before.rules leaves INPUT on DROP
    res, _ = arm(tmp_path / "one", monkeypatch, lambda a, c: [fails])
    assert res.status == "failed" and "rollback" in res.data
    res, rb = arm(tmp_path / "none", monkeypatch, lambda a, c: [R.Step(["/no/such/program"])])
    assert "rollback" not in res.data and rb.pending() == []                                # it never started


def test_a_lac_that_is_killed_during_the_change_still_goes_back(tmp_path, monkeypatch):
    """The way back is written down before the change. When LAC starts again, it is due."""
    back, seen = tmp_path / "back", []
    monkeypatch.setitem(R.REGISTRY, "t.back", R.Action(id="t.back", area="network", title=R.T("b", "b"), params=[], plan=lambda a, c: [R.Step(["touch", str(back)])]))

    class Killed(BaseException):
        pass

    def plan(a, c):
        return [R.Step(["true"])]
    import lac.core.runner as RN
    real = RN.execute_steps

    def execute(*a, **k):
        real(*a, **k)
        seen.append([p.name for p in (tmp_path / "rollbacks").glob("*.json")])
        raise Killed
    monkeypatch.setattr(RN, "execute_steps", execute)
    with pytest.raises(Killed):
        arm(tmp_path, monkeypatch, plan, rollback=("t.back", {}))
    monkeypatch.setattr(RN, "execute_steps", real)
    assert len(seen[0]) == 1
    rb = RollbackManager(tmp_path)
    from lac.core.executor import LocalExecutor
    rb.runner = Runner(LocalExecutor("/x"), None, "u", str(tmp_path), rb)
    rb.attach(rb.runner)
    for t in rb.timers.values():
        t.cancel()
    (item,) = rb.pending()
    assert rb.rollback_now(item["id"]) and back.exists()


def test_a_change_goes_on_when_the_watching_program_cannot_be_started(tmp_path):
    """A way back that stays on disk although "nothing was done" would run at a later start of LAC."""
    rb = RollbackManager(tmp_path)

    def watch(rid):
        raise BlockingIOError(11, "Resource temporarily unavailable")
    rb.watch = watch
    rid = rb.prepare(("file.touch", {"path": "/tmp/lac-test-x"}), 60, "x", "me")
    assert rb.get(rid)
    rb.drop(rid)
    assert not list((tmp_path / "rollbacks").glob("*.json"))


def test_a_kept_change_is_never_called_restored_later(target):
    """The answer to Keep was lost on its way: LAC asks again, or the page does. The timer is gone, but not because the old state came back."""
    from lac.core import runner
    assert target("confirm")[0].returncode == 0
    assert runner.restore_state(target("ask", "inactive")[0]) == "unknown"


def test_what_is_only_written_down_does_not_wait_for_an_answer(tmp_path):
    rb = RollbackManager(tmp_path)
    rid = rb.prepare(("firewall.disable", {}), 60, "t", "")
    assert rb.pending() == [] and rb.waiting("local", "firewall") == ""
    rb.drop(rid)
    assert not list((tmp_path / "rollbacks").glob("*.json"))


@pytest.mark.parametrize("action,args", [("firewall.disable", {}), ("firewall.nft_table_delete", {}), ("firewall.default", {"direction": "incoming", "policy": "deny"}),
                                         ("firewall.rule_delete_spec", {"rule": "allow", "direction": "in", "interface": "", "proto": "tcp", "source": "any", "destination": "any", "port": "22"})])
def test_a_way_back_that_version_1_2_4_wrote_down_is_still_understood(action, args):
    act = R.get(action)
    assert act.validate(args, fw()) is not None


def test_no_change_without_a_way_back_that_works(tmp_path, monkeypatch):
    ran = tmp_path / "ran"
    res, _ = arm(tmp_path, monkeypatch, lambda a, c: [R.Step(["touch", str(ran)])], rollback=("file.touch", {"path": "not absolute"}))
    assert res.status == "failed" and "field" not in res.data and not ran.exists()                      # nothing that was typed is wrong


@pytest.mark.parametrize("old,change", [({"ipv4.method": "shared"}, {"method": "auto"}), ({"802-3-ethernet.mtu": "9216"}, {"mtu": 1500}),
                                        ({"ipv4.routes": "10.0.0.0/8 192.168.56.1 100000"}, {"routes": ["none"]})])
def test_values_that_networkmanager_accepts_can_be_changed_and_come_back(old, change):
    ex = Nmcli({**OLD, **old})
    assert there_and_back(ex, change) != {**OLD, **old} and ex.prof == {**OLD, **old}


def test_a_revert_that_fails_is_not_reported_as_done(tmp_path, monkeypatch):
    monkeypatch.setitem(R.REGISTRY, "t.back", R.Action(id="t.back", area="network", title=R.T("b", "b"), params=[], plan=lambda a, c: [R.Step(["false"])]))
    res, rb = arm(tmp_path, monkeypatch, lambda a, c: [R.Step(["true"])], rollback=("t.back", {}))
    assert rb.rollback_now(res.data["rollback"]["id"]) is False
    res, rb = arm(tmp_path, monkeypatch, lambda a, c: [R.Step(["true"])], rollback=("file.touch", {"path": str(tmp_path / "x")}))
    assert rb.rollback_now(res.data["rollback"]["id"]) is True and os.path.exists(tmp_path / "x")


def test_an_answer_that_comes_too_late_says_what_really_happened(tmp_path, monkeypatch):
    monkeypatch.setitem(R.REGISTRY, "t.back", R.Action(id="t.back", area="network", title=R.T("b", "b"), params=[], plan=lambda a, c: [R.Step(["false"])]))
    go = lambda back: (lambda res, rb: (rb, res.data["rollback"]["id"]))(*arm(tmp_path, monkeypatch, lambda a, c: [R.Step(["true"])], rollback=back))
    rb, rid = go(("file.touch", {"path": str(tmp_path / "x")}))
    assert rb.confirm(rid) and not rb.confirm(rid) and rb.outcome(rid)["state"] == "kept"
    rb, rid = go(("file.touch", {"path": str(tmp_path / "x")}))
    rb._fire(rid)
    assert (rb.outcome(rid)["state"], rb.outcome(rid)["late"]) == ("restored", True)
    rb, rid = go(("t.back", {}))
    rb._fire(rid)
    assert (rb.outcome(rid)["state"], rb.outcome(rid)["late"]) == ("failed", False)
    assert rb.outcome("ffffffffffff")["state"] == "unknown"
    rb.arm_remote("abc123abc123", {"id": 1, "name": "s"}, "u", 60, "t", "a", "x")
    rb.forget("abc123abc123", "unknown")
    assert rb.outcome("abc123abc123")["state"] == "unknown"


def test_one_word_goes_to_the_helper_as_text(tmp_path, monkeypatch):
    """A way back that was armed before an update still meets the old helper, which knows one text and no list."""
    rb = RollbackManager(tmp_path)
    rb.runner = N(ctx=lambda: None)
    for words, sent in ((["enp1"], "enp1"), (["enp1", "enp1"], "enp1"), ([], None), (["a", "b"], ["a", "b"])):
        monkeypatch.setitem(R.REGISTRY, "t.w", R.Action(id="t.w", area="network", title=R.T("t", "t"), params=[], plan=lambda a, c: [],
                                                        guards=lambda a, c, words=words: [R.Guard("retype", R.T("x", "x"), retype=w) for w in words]))
        got = rb._retype_value({"action": "t.w", "args": {}})
        assert (sorted(got) if isinstance(got, list) else got) == sent


# ------------------------------------------------------------------ on a server: only what was really armed waits for an answer
ANS = "n | {} => {{\"changed\": true, \"rc\": 0, \"msg\": \"{}\"}}"


@pytest.mark.parametrize("first,rc,waits", [(None, 0, False), (ANS.format("FAILED!", "sudo: a password is required"), 2, False),
                                            (ANS.format("CHANGED", ""), 0, True), ("", 124, True), (ANS.format("UNREACHABLE!", "x"), 4, True)])
def test_a_timer_that_was_never_set_does_not_block_the_next_change(tmp_path, monkeypatch, first, rc, waits):
    """first: Ansible's answer to the step that sets the timer. None: there is no Ansible, so nothing ran at all."""
    ctx = fw(remote=True, active=False, conf="ENABLED=no")
    ex = ctx.executor
    ex.server = {"id": 7, "name": "n", "port": 22}
    ex.target, ex.address, ex.user = "n", "u@h", "u"
    ex.inv = N(ansible_bin=None if first is None else "ansible", inventory_file="i", ansible_cfg="c")
    asked = []

    def manager(argv, **k):
        asked.append(argv)
        return ExecResult("exec", "", argv, rc if len(asked) == 1 else 2, first if len(asked) == 1 else ANS.format("FAILED!", "x"), "")
    rb = RollbackManager(tmp_path)
    r = Runner(ex, None, "u", str(tmp_path), rb, manager=N(run=manager, remote=False))
    res = r.run("firewall.enable", {}, confirm=True, rollback_seconds=60)
    assert res.status in ("failed", "permission_required") and bool(rb.pending()) is waits, (res.message, rb.pending())


@pytest.mark.parametrize("typed,ufw,nft", [("0080", "80", "80"), ("00022", "22", "22"), ("90:90", "90", "90"), ("0020:030", "20:30", "20-30")])
def test_a_port_reaches_the_firewall_as_a_plain_number(typed, ufw, nft):
    """ufw writes 0080 into its files as it is, ip6tables then refuses the whole file. And ufw refuses 90:90."""
    ctx = fw()
    for x in ("firewall.rule_add", "firewall.rule_delete_spec"):
        assert R.get(x).validate({"rule": "allow", "proto": "tcp", "port": typed}, ctx)["port"] == ufw
    assert R.get("firewall.nft_rule_add").validate({"proto": "tcp", "port": typed, "verdict": "accept"}, ctx)["port"] == nft


# ------------------------------------------------------------------ LAC is killed
def test_the_way_back_stays_written_down_until_it_is_done(tmp_path, monkeypatch):
    """It was deleted first: a LAC that was killed in the seconds while it ran had forgotten it."""
    seen = []
    monkeypatch.setitem(R.REGISTRY, "t.back", R.Action(id="t.back", area="network", title=R.T("b", "b"), params=[],
                                                       plan=lambda a, c: seen.append((list((tmp_path / "rollbacks").glob("*.json")), rb.pending(), rb.begin("local", "network"))) or [R.Step(["true"])]))
    res, rb = arm(tmp_path, monkeypatch, lambda a, c: [R.Step(["true"])], rollback=("t.back", {}))
    assert rb.rollback_now(res.data["rollback"]["id"]) and len(seen[0][0]) == 1 and seen[0][1] == [] and seen[0][2] is not None, "no other change meanwhile"
    assert not list((tmp_path / "rollbacks").glob("*.json"))


def test_only_one_of_two_programs_runs_it_and_an_answer_meanwhile_is_not_called_kept(tmp_path, monkeypatch):
    import threading
    go, inside, runs = threading.Event(), threading.Event(), []

    def plan(a, c):
        runs.append(1)
        inside.set()
        go.wait(10)
        return [R.Step(["true"])]
    monkeypatch.setitem(R.REGISTRY, "t.back", R.Action(id="t.back", area="network", title=R.T("b", "b"), params=[], plan=plan))
    res, rb = arm(tmp_path, monkeypatch, lambda a, c: [R.Step(["true"])], rollback=("t.back", {}))
    rid = res.data["rollback"]["id"]
    other = RollbackManager(tmp_path)               # the program that watches over LAC, or a LAC that was started again
    other.runner = rb.runner
    t = [threading.Thread(target=x._fire, args=(rid,)) for x in (rb, other)]
    t[0].start()
    assert inside.wait(10)
    t[1].start()
    assert other.confirm(rid) is False
    go.set()
    [x.join(20) for x in t]
    assert runs == [1]


def test_after_a_start_an_unfinished_change_gets_its_whole_time(tmp_path):
    """LAC was killed during the change: it may still be running, and nobody could answer yet."""
    rb = RollbackManager(tmp_path)
    rid = rb.prepare(("firewall.disable", {}), 60, "t", "")
    f = tmp_path / "rollbacks" / f"{rid}.json"
    f.write_text(json.dumps({**json.loads(f.read_text()), "deadline": 1.0}))
    new = RollbackManager(tmp_path)
    new.attach(None)
    for t in new.timers.values():
        t.cancel()
    assert 55 < new.pending()[0]["remaining"] <= 60


def test_a_full_disk_does_not_lose_what_was_written_down(tmp_path, monkeypatch):
    rb = RollbackManager(tmp_path)
    rid = rb.prepare(("firewall.disable", {}), 60, "t", "")
    monkeypatch.setattr(rb, "_write", lambda *a, **k: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    out = rb.arm(("firewall.disable", {}), 60, "t", "", rid)
    for t in rb.timers.values():
        t.cancel()
    assert out["id"] == rid and rb.pending()[0]["id"] == rid


def test_a_killed_lac_that_nobody_starts_again_is_watched_over(tmp_path, monkeypatch):
    """`./run.sh` in a terminal has no systemd that starts it again."""
    from lac.core.rollback import watch
    back = tmp_path / "back"
    monkeypatch.setitem(R.REGISTRY, "t.back", R.Action(id="t.back", area="network", title=R.T("b", "b"), params=[], plan=lambda a, c: [R.Step(["touch", str(back)])]))
    from lac.core.executor import LocalExecutor

    def manager():
        rb = RollbackManager(tmp_path)
        rb.runner = Runner(LocalExecutor("/x"), None, "u", str(tmp_path), rb)
        return rb
    rb = manager()
    lac = subprocess.Popen(["sleep", "60"])
    rid = rb.prepare(("t.back", {}), 1, "t", "")
    import threading
    w = threading.Thread(target=watch, args=(manager(), rid, lac.pid), kwargs={"every": .05})
    w.start()
    w.join(2)
    assert w.is_alive() and not back.exists(), "while LAC lives it is LAC's own work"
    lac.kill()
    lac.wait()
    w.join(10)
    assert back.exists() and not w.is_alive()
    lac = subprocess.Popen(["sleep", "60"])
    rid = rb.prepare(("t.back", {}), 60, "t", "")
    w = threading.Thread(target=watch, args=(manager(), rid, lac.pid), kwargs={"every": .05})
    w.start()
    rb.drop(rid)                       # answered: nothing is left to watch over
    w.join(5)
    lac.kill()
    lac.wait()
    assert not w.is_alive()


def test_a_server_whose_lac_was_killed_during_the_change_is_known_afterwards(tmp_path, monkeypatch):
    import lac.core.runner as RN

    class Killed(BaseException):
        pass
    monkeypatch.setattr(RN, "ansible_outcome", lambda *a: (_ for _ in ()).throw(Killed()))
    with pytest.raises(Killed):
        server(tmp_path, "firewall.enable", {}, ALIVE)
    (item,) = RollbackManager(tmp_path).pending(raw=True)
    assert item["remote"]["id"] == 7 and RollbackManager(tmp_path).waiting("7", "firewall")


def test_a_server_without_passwordless_sudo_is_named(tmp_path):
    ctx = fw(remote=True)
    ex = ctx.executor
    ex.server, ex.target, ex.address, ex.user = {"id": 7, "name": "n", "port": 22}, "n", "u@h", "adm"
    ex.run = lambda argv, **k: ExecResult("exec", "", argv, 1, "", "sudo: a password is required\n")
    res = Runner(ex, None, "u", str(tmp_path), RollbackManager(tmp_path), manager=N(run=lambda *a, **k: pytest.fail("something ran"))).run("firewall.enable", {}, confirm=True, rollback_seconds=60)
    assert res.status == "permission_required" and "no passwordless sudo" in res.message


def test_the_policy_for_routed_traffic_is_seen_as_set():
    act, ctx = R.get("firewall.default"), fw()
    (c,) = act.verify(act.validate({"direction": "routed", "policy": "deny"}, ctx), ctx)
    assert c.expect(ExecResult("exec", "", [], 0, "Status: active\nDefault: deny (incoming), allow (outgoing), disabled (routed)\n", ""))
    assert not c.expect(ExecResult("exec", "", [], 0, "Status: active\nDefault: deny (incoming), allow (outgoing), allow (routed)\n", ""))
