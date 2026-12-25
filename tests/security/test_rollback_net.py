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


RULES = {"22/tcp ALLOW IN Anywhere": "allow in proto tcp from any to 0.0.0.0/0 port 22",
         "22/tcp (v6) ALLOW IN Anywhere (v6)": "allow in proto tcp from any to ::/0 port 22",
         "20:30/tcp ALLOW IN 10.0.0.0/8 # my net": "allow in proto tcp from 10.0.0.0/8 to any port 20:30 comment 'my net'",
         "OpenSSH on eth0 LIMIT IN Anywhere": "limit in on eth0 from any to 0.0.0.0/0 app OpenSSH",
         "80,18710/tcp ALLOW IN Anywhere (log)": "allow in log proto tcp from any to 0.0.0.0/0 port 80,18710",
         "Anywhere ALLOW IN 10.1.1.1": "allow in from 10.1.1.1 to any",
         "10.3.3.3 22/tcp ALLOW IN 10.2.2.2 99/tcp": "allow in proto tcp from 10.2.2.2 port 99 to 10.3.3.3 port 22"}


@pytest.mark.parametrize("text", RULES)
def test_deleting_the_rule_that_lets_ssh_in_asks_for_a_word_and_comes_back(text):
    act, ctx = R.get("firewall.rule_delete"), fw(third=text)
    a = act.validate({"number": 3, "expect": text}, ctx)
    assert [g.level for g in act.guards(a, ctx)] == ["retype"]
    aid, raw = act.rollback(a, ctx)
    back = R.get(aid)
    argv = back.plan(back.validate(raw, ctx), ctx)[0].argv
    assert argv[:2] == ["sh", "-c"] and argv[2].endswith(f'|| at=3; ufw insert "$at" {RULES[text]} || ufw {RULES[text]}') and argv[4] == text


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
    assert g.level == "confirm" and "put back" in g.message["en"] and "cut" in g.message["en"] and act.rollback(a, ctx)[1]["numbers"] == [3]


def test_every_rule_deleted_by_its_definition_comes_back_too():
    act, ctx = R.get("firewall.rule_delete_spec"), fw(third="2222/tcp ALLOW IN Anywhere")
    a = act.validate({"rule": "allow", "proto": "tcp", "port": "2222"}, ctx)
    assert [g.level for g in act.all_guards(a, ctx)] == ["confirm"] and act.rollback(a, ctx)[1]["numbers"] == [3]
    a = act.validate({"rule": "deny", "proto": "tcp", "port": "2222"}, ctx)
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


def test_a_rule_that_cannot_be_read_is_not_called_reversible():
    act, ctx = R.get("firewall.rule_delete"), fw()
    a = act.validate({"number": 1, "expect": "Anywhere on eth1 ALLOW FWD Anywhere on eth0"}, ctx)
    g = act.guards(a, ctx)
    assert g[0].level == "retype" and "no auto-rollback" in g[0].message["en"] and act.rollback(a, ctx) is None


def test_the_ssh_port_of_the_server_counts():
    act, ctx = R.get("firewall.rule_delete"), fw(remote=True, port=2222)
    a = act.validate({"number": 2, "expect": "2222 LIMIT IN Anywhere"}, ctx)
    assert [g.level for g in act.guards(a, ctx)] == ["retype"] and act.rollback(a, ctx)


def test_delete_by_definition_too():
    act, ctx = R.get("firewall.rule_delete_spec"), fw()
    a = act.validate({"rule": "allow", "port": "22"}, ctx)
    assert [g.level for g in act.all_guards(a, ctx)] == ["retype"]
    aid, raw = act.rollback(a, ctx)
    assert aid == "firewall.rule_restore" and raw["numbers"] == [1] and raw["rules"][0] == "22/tcp ALLOW IN Anywhere"


def test_a_dollar_sign_reaches_the_way_back_on_a_server_as_it_is():
    """systemd puts variables into the words of the command that a timer runs, and reads $$ as one $."""
    ctx = fw(remote=True, third="22/tcp DENY IN 9.9.9.9 # a $$ ${HOME} b")
    act = R.get("firewall.rule_delete")
    spec = act.rollback(act.validate({"number": 2, "expect": "2222 LIMIT IN Anywhere"}, fw(remote=True, port=2222)), fw(remote=True, port=2222, third="22/tcp DENY IN 9.9.9.9 # a $$ ${HOME} b"))
    ctx.executor.server["port"], ctx.executor.target = 2222, "n"
    runner = Runner.__new__(Runner)
    runner.executor = ctx.executor
    seen = {}
    import lac.core.runner as RN
    old, RN.command_step = RN.command_step, lambda c, argv, become: seen.setdefault("argv", argv) and R.Step(["true"])
    try:
        runner._arm_step(spec, 60, "t", ctx, "en")
    finally:
        RN.command_step = old
    words = seen["argv"][seen["argv"].index("--") + 1:]
    assert not any("$" in w.replace("$$", "") for w in words)
    plan = R.get(spec[0]).plan(R.get(spec[0]).validate(spec[1], ctx), ctx)[0].argv
    assert [w.replace("$$", "$") for w in words] == plan and plan[-1].endswith("# a $$ ${HOME} b")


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
  is-active) case "$2" in *.timer) echo "$TIMER";; *) echo "$SERVICE";; esac; [ "$SERVICE" = active ];;
esac
"""


@pytest.fixture
def target(tmp_path):
    """remote_timer() with the command it would send to the server, run here with a stand-in for systemctl."""
    (tmp_path / "systemctl").write_text(SYSTEMCTL)
    (tmp_path / "systemctl").chmod(0o755)

    def go(op, timer="active", service="inactive"):
        log = tmp_path / "log"
        log.unlink(missing_ok=True)

        def ansible(argv, **k):
            text = lambda x: x["__ansible_unsafe"] if isinstance(x, dict) else x  # noqa: E731
            cmd = [text(x) for x in json.loads(argv[argv.index("-a") + 1])["argv"]]
            p = subprocess.run(cmd, env={"PATH": f"{tmp_path}:/usr/bin:/bin", "LOG": str(log), "TIMER": timer, "SERVICE": service}, capture_output=True, text=True)
            return ExecResult("exec", "", argv, 2 if p.returncode else 0, f"n | {'FAILED' if p.returncode else 'CHANGED'} | rc={p.returncode} >>\n{p.stdout}")
        ex = N(remote=True, target="n", address="u@h", user="u", server={"id": 1, "name": "n", "port": 22},
               inv=N(ansible_bin="ansible", inventory_file="i", ansible_cfg="c"))
        return Runner(ex, manager=N(run=ansible)).remote_timer("lac-rollback-0", op), log.read_text().splitlines()
    return go


def test_revert_now_does_not_run_a_second_time_later(target):
    r, log = target("revert")
    assert r.returncode == 0 and log == ["start lac-rollback-0.service", "stop lac-rollback-0.timer"]
    r, log = target("revert", timer="inactive")
    assert r.returncode == 0, "the old state is back: a timer that could not be stopped does not make that an error"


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
