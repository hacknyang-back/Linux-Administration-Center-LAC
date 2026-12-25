"""What the auto-rollback of a firewall change leads back to when the root helper gives no report: the state from before, never a weaker one.
And the nft rule that lets SSH in is deleted only after the same warning as a UFW rule. Found on 2026-12-25.

`Machine` stands for the root side of this computer: UFW with its boot setting, its rules, and the `inet lac_filter` table. The helper is the real
plan and guard code run against it, and it can die before or after the work."""
import re
import subprocess
from types import SimpleNamespace as N

import pytest

from lac.core import registry as R
from lac.core.models import ExecResult
from lac.core.rollback import RollbackManager
from lac.core.runner import Runner, evaluate_guards, execute_steps

R.load_all()
LAC = "inet lac_filter input"


class Machine:
    remote, target, user, address = False, "local", "u", "u@h"
    server = {"id": 1, "name": "n", "port": 22}
    inv = N(ansible_bin="ansible", inventory_file="inventory.ini", ansible_cfg="ansible.cfg")

    def __init__(self, on=False, boot=None, rules=(), nft=None, helper="works", remote=False):
        self.on, self.boot, self.rules = on, on if boot is None else boot, list(rules)
        self.nft, self.next = None if nft is None else [(i + 2, r) for i, r in enumerate(nft)], 2 + len(nft or [])
        self.mode, self.remote, self.asked = helper, remote, []

    # ---- as root
    def root(self, argv):
        line = " ".join(argv)
        if argv[0] == "sh":            # the restore scripts: run by a real shell, with `nft` answering from here
            return self.shell(argv)
        if line == "ufw status":
            return 0, f"Status: {'active' if self.on else 'inactive'}\n"
        if line == "ufw show added":
            return 0, "Added user rules (see 'ufw status' for running firewall):\n" + "".join(r + "\n" for r in self.rules)
        if line == "ufw --force enable":
            self.on = self.boot = True
        elif line == "ufw disable":
            self.on = self.boot = False
        elif line == "/lib/ufw/ufw-init force-stop":
            self.on = False
        elif argv[:2] == ["ufw", "delete"]:
            self.rules = [r for r in self.rules if r != "ufw allow 22/tcp"]
        elif argv[0] == "ufw":
            if "ufw allow 22/tcp" not in self.rules:
                self.rules.append("ufw allow 22/tcp")
        elif argv[0] == "nft":
            return self.nft_run(argv[1:])
        else:
            return 127, ""
        return 0, ""

    def nft_run(self, a):
        line = " ".join(a)
        if line in ("-a list chain " + LAC, "-a list table inet lac_filter", "list table inet lac_filter"):
            if self.nft is None:
                return 1, "", "Error: No such file or directory\n"
            rows = "".join(f"\t\t{r} # handle {h}\n" for h, r in self.nft)
            return 0, "table inet lac_filter {\n\tchain input { # handle 1\n\t\ttype filter hook input priority filter + 10; policy accept;\n" + rows + "\t}\n}\n"
        if line.startswith(("add table", "add chain")):
            self.nft = self.nft or []
            return 0, ""
        m = re.fullmatch(f"(add|insert) rule {LAC} (?:index ([0-9]+) )?(.*) counter (accept|drop)", line)
        if m:
            at = len(self.nft) if m[2] is None else int(m[2])
            if m[2] is not None and at >= len(self.nft):
                return 1, "", "Error: Could not process rule: No such file or directory\n"
            self.nft.insert(at, (self.next, f"{m[3]} counter packets 0 bytes 0 {m[4]}"))
            self.next += 1
            return 0, ""
        m = re.fullmatch(f"delete rule {LAC} handle ([0-9]+)", line)
        if m and any(h == int(m[1]) for h, _ in self.nft):
            self.nft = [x for x in self.nft if x[0] != int(m[1])]
            return 0, ""
        return 1, "", "Error\n"

    def shell(self, argv):
        """nft inside a script: listings are answered here, changes are written down and then done."""
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            rc, text, *err = self.nft_run(["-a", "list", "chain", *LAC.split()])
            open(f"{d}/list", "w").write(text)
            last = len(self.nft or []) - 1
            open(f"{d}/nft", "w").write(f"""#!/bin/sh
case "$*" in *list*) cat {d}/list; exit {rc};; esac
prev=; for w in "$@"; do [ "$prev" = index ] && [ "$w" -gt {last} ] && exit 1; prev=$w; done
echo "$*" >> {d}/log
""")
            open(f"{d}/log", "w").close()
            subprocess.run(["chmod", "+x", f"{d}/nft"], check=True)
            p = subprocess.run(argv, env={"PATH": f"{d}:/usr/bin:/bin"}, capture_output=True, text=True)
            for line in open(f"{d}/log").read().splitlines():
                assert self.nft_run(line.split())[0] == 0, line
            return p.returncode, p.stdout, p.stderr

    # ---- as LAC's own account
    def run(self, argv, **k):
        if argv[:3] == ["sudo", "-n", "--"]:
            argv = argv[3:]
        elif argv[0] in ("ufw", "nft", "/lib/ufw/ufw-init") and not self.inside:
            return ExecResult("exec", " ".join(argv), argv, 1, "", "ERROR: You need to be root to run this script\n")
        rc, out, *err = self.root(list(argv))
        return ExecResult("exec", " ".join(argv), list(argv), rc, out, "".join(err))
    inside = False

    def read_text(self, path, *a):
        assert path == "/etc/ufw/ufw.conf"
        return f"ENABLED={'yes' if self.boot else 'no'}\n"

    def helper_available(self):
        return self.mode != "missing"

    def helper(self, payload, timeout=900):
        if payload["op"] == "ping":
            return {"ok": True, "version": "0" if self.mode == "old" else N_VERSION}
        self.asked.append(payload["action"])
        silent = {"ok": False, "error": "helper_no_report", "detail": "timeout"}
        act = R.REGISTRY.get(payload["action"])
        change = not (act and act.readonly)
        if act is None or (self.mode == "deaf") or (change and self.mode == "dies before"):
            return silent
        self.inside = True
        try:
            ctx = R.Context(executor=self, app_user="u", in_helper=True)
            args = act.validate(payload["args"], ctx)
            blocking, guards = evaluate_guards(act.all_guards(args, ctx), bool(payload.get("confirm")), payload.get("confirm_text"))
            if blocking:
                return {"ok": False, "status": "failed", "error": "; ".join(g.message["en"] for g in guards)}
            results, ok = execute_steps(act.plan(args, ctx), self)
        finally:
            self.inside = False
        if change and self.mode == "dies after":
            return silent
        return {"ok": True, "steps_ok": ok, "steps": [r.to_dict() for r in results], "checks": []}


N_VERSION = Runner.__init__.__globals__["core_version"]()


def do(tmp_path, m, action, args=None, **kw):
    """Run it as the web page does. Returns the result and the manager with the armed way back (its timer is stopped)."""
    rb = RollbackManager(tmp_path)
    rb.runner = Runner(m, None, "u", str(tmp_path), rb)
    r = rb.runner.run(action, args or {}, confirm=True, rollback_seconds=60, **kw)
    for t in rb.timers.values():
        t.cancel()
    return r, rb


def time_is_up(m, r, rb):
    m.mode = "works"
    if "rollback" in r.data:
        rb._fire(r.data["rollback"]["id"])
        assert rb.history[-1]["status"] in ("success", "no_change"), rb.history


# ------------------------------------------------------------------ switching UFW on
@pytest.mark.parametrize("on,boot", [(True, True), (True, False), (False, False), (False, True)])
@pytest.mark.parametrize("helper", ["works", "dies before", "dies after"])
def test_without_an_answer_ufw_returns_to_what_it_was(tmp_path, on, boot, helper):
    """(False, True) is `systemctl stop ufw`: off now, on again at the next boot."""
    m = Machine(on, boot, helper=helper)
    r, rb = do(tmp_path, m, "firewall.enable")
    assert ("rollback" in r.data) is (not on)
    time_is_up(m, r, rb)
    assert (m.on, m.boot) == (on, boot)


def test_ufw_is_not_switched_on_while_its_state_cannot_be_read(tmp_path):
    m = Machine(on=True, helper="deaf")
    r, rb = do(tmp_path, m, "firewall.enable")
    assert r.status == "failed" and "Nothing was done" in r.message and "rollback" not in r.data and not rb.pending()
    assert m.asked == ["firewall.look"]


@pytest.mark.parametrize("helper,why", [("missing", "not installed"), ("old", "does not match")])
def test_a_missing_or_old_helper_is_named_as_before(tmp_path, helper, why):
    r, _ = do(tmp_path, Machine(helper=helper), "firewall.enable")
    assert r.status == "permission_required" and why in r.message


def test_a_server_whose_ufw_cannot_be_read_is_not_changed(monkeypatch):
    m = Machine(remote=True)
    monkeypatch.setattr(m, "run", lambda argv, **k: ExecResult("exec", "", argv, 1, "", "sudo: a password is required\n"))
    r = Runner(m, manager=N(run=lambda *a, **k: pytest.fail("something ran")))
    res = r.run("firewall.enable", {}, confirm=True, rollback_seconds=60)
    assert res.status == "failed" and "Nothing was done" in res.message
    p = r.preview("firewall.enable", {})
    assert not p["ok"] and p["field"] is None                  # no field of the form is wrong


def test_the_way_back_itself_is_not_stopped_by_a_question(tmp_path):
    """The restore of a deleted rule is an ordinary `rule_add`: it must not need a way back of its own."""
    m = Machine(rules=["ufw allow 22/tcp"])
    r, rb = do(tmp_path, m, "firewall.rule_delete_spec", {"rule": "allow", "port": "22"}, confirm_text="delete")
    assert r.status == "success" and m.rules == []
    m.asked.clear()
    time_is_up(m, r, rb)
    assert m.rules == ["ufw allow 22/tcp"] and m.asked == ["firewall.rule_add"]


# ------------------------------------------------------------------ adding what is there already
def test_a_rule_that_was_there_before_survives_a_helper_without_an_answer(tmp_path):
    m = Machine(rules=["ufw allow 22/tcp"], helper="dies before")
    r, rb = do(tmp_path, m, "firewall.rule_add", {"rule": "allow", "port": "22"})
    time_is_up(m, r, rb)
    assert m.rules == ["ufw allow 22/tcp"]
    m = Machine(helper="dies after")
    r, rb = do(tmp_path, m, "firewall.rule_add", {"rule": "allow", "port": "22"})
    assert m.rules
    time_is_up(m, r, rb)
    assert m.rules == []


SSH, WEB, SHUT = ("tcp dport 22 counter packets 7 bytes 420 accept", "tcp dport 80 counter packets 0 bytes 0 accept", "tcp dport 22 counter packets 0 bytes 0 drop")
now = lambda m: [re.sub(r"packets \d+ bytes \d+", "", r) for _, r in m.nft]  # noqa: E731


@pytest.mark.parametrize("helper", ["works", "dies before", "dies after"])
@pytest.mark.parametrize("before", [None, [], [WEB], [WEB, SSH], [WEB, WEB]])
def test_an_nft_rule_that_was_there_before_survives(tmp_path, helper, before):
    m = Machine(nft=before, helper=helper)
    r, rb = do(tmp_path, m, "firewall.nft_rule_add", {"port": "80"})
    if before is None and helper == "dies before":
        return                       # no table: nothing to take out, and nothing was there
    time_is_up(m, r, rb)
    assert now(m) == now(Machine(nft=before or []))


# ------------------------------------------------------------------ deleting the nft rule that lets SSH in
def guards(m, handle):
    act, ctx = R.get("firewall.nft_rule_delete"), R.Context(executor=m, app_user="u")
    return act.all_guards(act.validate({"handle": handle}, ctx), ctx)


@pytest.mark.parametrize("rule", [SSH, SSH.replace("22", "20-30"), SSH.replace("22", "18710"), "ip saddr 10.0.0.0/8 " + SSH])
@pytest.mark.parametrize("remote", [False, True])
def test_deleting_the_nft_rule_that_lets_ssh_in_asks_for_a_word_and_comes_back(tmp_path, rule, remote):
    m = Machine(nft=[WEB, rule, SHUT], remote=remote)
    (g,) = guards(m, 3)
    assert (g.level, g.retype) == ("retype", "delete") and "SSH" in g.message["en"] and "dport" in g.message["ko"]
    if remote:
        return
    was = now(m)
    r, rb = do(tmp_path, m, "firewall.nft_rule_delete", {"handle": 3})
    assert r.status == "confirmation_required" and now(m) == was
    r, rb = do(tmp_path, m, "firewall.nft_rule_delete", {"handle": 3}, confirm_text="delete")
    assert r.status == "success" and len(m.nft) == 2 and r.data["rollback"]["restore_action"] == "firewall.nft_rule_restore"
    time_is_up(m, r, rb)
    assert now(m) == was                       # at its old place: behind the drop it would let nobody in


@pytest.mark.parametrize("helper", ["dies before", "dies after"])
@pytest.mark.parametrize("rules,handle", [([SSH, SHUT], 2), ([WEB, SSH], 3), ([SSH, SSH, SHUT], 3), ([SSH], 2)])
def test_the_deleted_nft_rule_is_there_exactly_once_again(tmp_path, helper, rules, handle):
    m = Machine(nft=rules, helper=helper)
    was = now(m)
    r, rb = do(tmp_path, m, "firewall.nft_rule_delete", {"handle": handle}, confirm_text="delete")
    time_is_up(m, r, rb)
    assert now(m) == was


def test_the_port_of_the_server_counts():
    m = Machine(nft=[SSH.replace("22", "2222")], remote=True)
    m.server = {**m.server, "port": 2222}
    assert [g.level for g in guards(m, 2)] == ["retype"]


@pytest.mark.parametrize("rule", [WEB, SHUT])
def test_other_nft_rules_are_named_and_confirmed(tmp_path, rule):
    m = Machine(nft=[SSH, rule])
    (g,) = guards(m, 3)
    assert g.level == "confirm" and " ".join(rule.split()[:3]) in g.message["en"] and "packets" not in g.message["en"]     # a counter that moves is no new situation
    r, _ = do(tmp_path, m, "firewall.nft_rule_delete", {"handle": 3})
    assert r.status == "success" and "rollback" not in r.data and now(m) == now(Machine(nft=[SSH]))


@pytest.mark.parametrize("rule", ["ct state established,related accept", "accept", "tcp dport { 22, 80 } accept", "tcp dport 22 jump other", SSH + ' comment "x"'])
def test_an_nft_rule_that_lac_did_not_write_is_not_called_reversible(tmp_path, rule):
    m = Machine(nft=[rule])
    (g,) = guards(m, 2)
    assert g.level == "retype" and "no auto-rollback" in g.message["en"] and re.sub(r" packets \d+ bytes \d+", "", rule) in g.message["en"]
    r, _ = do(tmp_path, m, "firewall.nft_rule_delete", {"handle": 2}, confirm_text="delete")
    assert r.status == "success" and "rollback" not in r.data and m.nft == []


def test_nothing_is_deleted_while_the_nft_table_cannot_be_read(tmp_path, monkeypatch):
    (g,) = guards(Machine(nft=[WEB], helper="deaf"), 2)
    assert g.level == "deny" and "could not read" in g.message["en"] and "helper" in g.message["en"]
    # readable for the warning, and a moment later no more: the promise "it is put back" cannot be kept
    m = Machine(nft=[SSH, SHUT])
    real, m.asked = m.helper, []
    def helper(payload, timeout=900):
        if m.asked.count("firewall.look") == 1 and payload["op"] == "run":
            m.mode = "deaf"
        return real(payload, timeout)
    monkeypatch.setattr(m, "helper", helper)
    r, _ = do(tmp_path, m, "firewall.nft_rule_delete", {"handle": 2}, confirm_text="delete")
    assert r.status == "failed" and "Nothing was done" in r.message and len(m.nft) == 2


@pytest.mark.parametrize("nft", [None, [SSH]])
def test_a_handle_that_does_not_exist_is_refused(nft):
    assert [g.level for g in guards(Machine(nft=nft), 9)] == ["deny"]
    assert [g.level for g in guards(Machine(nft=nft), 1)] == ["deny"]          # 1 is the chain itself


def test_the_restore_takes_only_rules_that_lac_writes():
    """It runs as root with what LAC's own account sends."""
    from lac.core.validators import ValidationError
    act, ctx = R.get("firewall.nft_rule_restore"), R.Context(executor=Machine(), app_user="u")
    good = {"proto": "tcp", "port": "22", "source": "any", "verdict": "accept", "index": 0, "count": 1}
    assert act.validate(good, ctx)
    for bad in ({"port": "22 accept; flush ruleset"}, {"source": "$(id)"}, {"verdict": "jump x"}, {"index": -1}, {"count": 0}, {"proto": "tcp;"}):
        with pytest.raises(ValidationError):
            act.validate({**good, **bad}, ctx)
