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
        if line == "ufw status numbered":
            return 0, "Status: inactive\n"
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
        m = re.fullmatch(f"(add|insert) rule {LAC} (?:handle ([0-9]+) )?(.*) counter (accept|drop)", line)
        if m:
            at = (len(self.nft) if m[1] == "add" else 0) if m[2] is None else [h for h, _ in self.nft].index(int(m[2])) + (m[1] == "add")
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
            open(f"{d}/nft", "w").write(f"""#!/bin/sh
case "$*" in *list*) cat {d}/list; exit {rc};; esac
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
            if self.mode == "no sudo":
                return {"ok": False, "error": "helper_unavailable", "detail": "sudo: a password is required"}
            return {"ok": True, "version": "0" if self.mode == "old" else N_VERSION}
        self.asked.append(payload["action"])
        silent = {"killed": {"ok": False, "error": "helper_unavailable", "detail": "", "returncode": 1},
                  "killed (137)": {"ok": False, "error": "helper_error", "detail": "", "returncode": 137}}.get(
                      self.mode, {"ok": False, "error": "helper_no_report", "detail": "timeout"})
        act = R.REGISTRY.get(payload["action"])
        change = not (act and act.readonly)
        if self.mode == "no sudo":
            return {"ok": False, "error": "helper_unavailable", "detail": "sudo: a password is required"}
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
        if change and self.mode in ("dies after", "killed", "killed (137)"):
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
@pytest.mark.parametrize("helper", ["works", "dies before", "dies after", "killed", "killed (137)"])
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


@pytest.mark.parametrize("helper,why", [("missing", "not installed"), ("old", "does not match"), ("no sudo", "a password is required")])
def test_a_missing_or_old_helper_is_named_as_before(tmp_path, helper, why):
    r, _ = do(tmp_path, Machine(helper=helper), "firewall.enable")
    assert r.status == "permission_required" and why in r.message


def test_a_server_whose_ufw_cannot_be_read_is_not_changed(monkeypatch):
    m = Machine(remote=True)
    monkeypatch.setattr(m, "run", lambda argv, **k: ExecResult("exec", "", argv, 1, "", "sudo: a password is required\n"))
    r = Runner(m, manager=N(run=lambda *a, **k: pytest.fail("something ran")))
    res = r.run("firewall.enable", {}, confirm=True, rollback_seconds=60)
    assert res.status == "permission_required" and "Nothing was changed" in res.message
    p = r.preview("firewall.enable", {})
    assert not p["ok"] and p["field"] is None and "sudo" in p["error"]                 # no field of the form is wrong


# ------------------------------------------------------------------ adding what is there already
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


@pytest.mark.parametrize("rules,first,second", [([WEB, SSH, SHUT], 3, 2), (["ip saddr 10.0.0.5 " + SSH, SSH, SHUT], 3, 2), ([SSH, WEB, SHUT], 2, 3), ([WEB, SSH, SHUT, SHUT], 3, 4)])
def test_it_never_comes_back_behind_the_drop(tmp_path, rules, first, second):
    """Another rule is deleted in a terminal before the time is up: a place that was only a number is then a different place."""
    m = Machine(nft=rules)
    r, rb = do(tmp_path, m, "firewall.nft_rule_delete", {"handle": first}, confirm_text="delete")
    m.nft = [x for x in m.nft if x[0] != second]
    time_is_up(m, r, rb)
    left = now(m)
    assert left.index(now(Machine(nft=[SSH]))[0]) < left.index(now(Machine(nft=[SHUT]))[0]), left


@pytest.mark.parametrize("address", ["::ffff:1.2.3.4", "::1.2.3.4", "::ffff:1.2.3.0/120", "fd00::/8", "10.1.2.3"])
def test_an_address_is_written_as_nft_prints_it(address):
    """Otherwise the undo does not find the rule that LAC added. Python writes ::ffff:102:304."""
    from lac.core.actions import firewall as F
    a = R.get("firewall.nft_rule_add").validate({"port": "80", "source": address}, R.Context(executor=Machine(), app_user="u"))
    assert F._nft_match(a)[2] == address


def test_the_port_of_the_server_counts():
    m = Machine(nft=[SSH.replace("22", "2222")], remote=True)
    m.server = {**m.server, "port": 2222}
    assert [g.level for g in guards(m, 2)] == ["retype"]


@pytest.mark.parametrize("rule", [WEB, SHUT])
def test_other_nft_rules_are_named_and_confirmed(tmp_path, rule):
    m = Machine(nft=[SSH, rule])
    (g,) = guards(m, 3)
    assert g.level == "confirm" and " ".join(rule.split()[:3]) in g.message["en"] and "packets" not in g.message["en"]     # a counter that moves is no new situation
    r, rb = do(tmp_path, m, "firewall.nft_rule_delete", {"handle": 3})
    assert r.status == "success" and now(m) == now(Machine(nft=[SSH]))
    # LAC cannot know every way in (sshd on 2222, a proxy on 443): what opened something comes back, what closed something does not
    assert ("rollback" in r.data) is ("comes back" in g.message["en"]) is rule.endswith("accept")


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


def test_the_number_of_the_table_is_not_taken_for_the_deleted_rule():
    """nft numbers tables, chains and rules apart: `table inet lac_filter { # handle 3`."""
    act = R.get("firewall.nft_rule_delete")
    (gone,) = act.verify({"handle": 3}, R.Context(executor=Machine(), app_user="u"))
    listing = "table inet lac_filter { # handle 3\n\tchain input { # handle 1\n\t\ttcp dport { 22, 80 } accept # handle %d\n\t}\n}\n"
    assert gone.expect(ExecResult("exec", "", [], 0, listing % 30, ""))
    assert not gone.expect(ExecResult("exec", "", [], 0, listing % 3, ""))


@pytest.mark.parametrize("nft", [None, [SSH]])
def test_a_handle_that_does_not_exist_is_refused(nft):
    assert [g.level for g in guards(Machine(nft=nft), 9)] == ["deny"]
    assert [g.level for g in guards(Machine(nft=nft), 1)] == ["deny"]          # 1 is the chain itself


def test_the_restore_takes_only_rules_that_lac_writes():
    """It runs as root with what LAC's own account sends."""
    from lac.core.validators import ValidationError
    act, ctx = R.get("firewall.nft_rule_restore"), R.Context(executor=Machine(), app_user="u")
    good = {"proto": "tcp", "port": "22", "source": "any", "verdict": "accept", "before": "2 7", "count": 1}
    assert act.validate(good, ctx)
    for bad in ({"port": "22 accept; flush ruleset"}, {"source": "$(id)"}, {"verdict": "jump x"}, {"before": "2; id"}, {"before": "$(id)"}, {"before": " 2"}, {"count": 0}, {"proto": "tcp;"}):
        with pytest.raises(ValidationError):
            act.validate({**good, **bad}, ctx)


# ------------------------------------------------------------------ one change at a time
def test_a_second_change_waits_for_the_answer_to_the_first(tmp_path):
    """Two ways back at once undo each other: delete the rule for SSH and add it again by hand, and in the end it was gone."""
    m = Machine(nft=[SSH, SHUT])
    r, rb = do(tmp_path, m, "firewall.nft_rule_delete", {"handle": 2}, confirm_text="delete")
    was = now(m)
    r2, _ = do(tmp_path, m, "firewall.nft_rule_add", {"port": "22"})
    assert r2.status == "failed" and "Nothing was done" in r2.message and r.title in r2.message and now(m) == was
    assert "Nothing was done" in rb.runner.preview("firewall.enable", {})["error"]
    assert rb.runner.run("firewall.look", {}).status == "success"          # looking is always possible
    time_is_up(m, r, rb)
    r3, _ = do(tmp_path, m, "firewall.nft_rule_add", {"port": "80"})
    assert r3.status == "success"


def test_the_answer_makes_room_for_the_next_change(tmp_path):
    m = Machine(nft=[SSH, WEB])
    r, rb = do(tmp_path, m, "firewall.nft_rule_delete", {"handle": 2}, confirm_text="delete")
    assert rb.confirm(r.data["rollback"]["id"])
    assert do(tmp_path, m, "firewall.nft_rule_delete", {"handle": 3})[0].status == "success"


def test_other_machines_and_other_areas_do_not_wait(tmp_path):
    rb = RollbackManager(tmp_path)
    rb.arm_remote("0" * 12, {"id": 7, "name": "n7"}, "unit", 60, "a change", "", "firewall.disable")
    assert rb.waiting("7", "firewall") == "a change" and rb.waiting("local", "firewall") == rb.waiting("7", "network") == ""


def test_two_requests_at_the_same_moment_are_not_both_let_in(tmp_path):
    rb = RollbackManager(tmp_path)
    assert rb.begin("local", "firewall") is None and rb.begin("local", "firewall") is not None and rb.begin("7", "firewall") is None
    rb.end("local", "firewall")
    assert rb.begin("local", "firewall") is None


def test_a_refused_or_failed_change_leaves_nothing_waiting(tmp_path):
    m = Machine(on=True, helper="deaf")
    rb = RollbackManager(tmp_path)
    rb.runner = Runner(m, None, "u", str(tmp_path), rb)
    for _ in range(2):
        r = rb.runner.run("firewall.enable", {}, confirm=True, rollback_seconds=60)
        assert "could not be read" in r.message


# ------------------------------------------------------------------ the rule that is there already
@pytest.mark.parametrize("there", ["ufw allow 22/tcp", "ufw allow log 22/tcp", "ufw limit log-all 22/tcp", "ufw allow in log 22/tcp", "ufw allow 22/tcp comment 'x'"])
@pytest.mark.parametrize("source", ["any", "0.0.0.0/0", "::/0"])
def test_a_rule_that_ufw_would_replace_is_recognised(tmp_path, there, source):
    """ufw replaces it, and the way back takes the new one out: neither is left."""
    m = Machine(on=True, rules=[there])
    r, _ = do(tmp_path, m, "firewall.rule_add", {"rule": "allow", "proto": "tcp", "port": "22", "source": source})
    assert r.status == "failed" and "already has a rule" in r.message and m.rules == [there]


def test_the_policy_is_not_changed_while_the_present_one_cannot_be_read(tmp_path):
    m = Machine(on=True)
    m.read_text = lambda p, *a: "# nothing here\n"
    r, _ = do(tmp_path, m, "firewall.default", {"direction": "incoming", "policy": "allow"})
    assert r.status == "failed" and "Nothing was done" in r.message


# ------------------------------------------------------------------ the rules of UFW: its two files are saved, and put back as they were
class Ufw:
    """The real scripts of LAC, run by a shell on files of a test. `ufw`, `iptables` and `iptables-restore` are stand-ins: the first one
    changes the files, the last ones write down what the kernel was given."""
    FILES = ("user.rules", "user6.rules")

    def __init__(self, d, on=True):
        self.d, self.etc, self.lib = d, d / "etc", d / "lib"
        for x in (self.etc, self.lib, d / "bin"):
            x.mkdir()
        (self.etc / "user.rules").write_text("allow 22\ndeny 9.9.9.9\n")
        (self.etc / "user6.rules").write_text("allow 22 v6\n")
        self.tool("ufw", f'''case "$1" in status) echo "Status: {'active' if on else 'inactive'}";; delete) sed -i /22/d {self.etc}/user.rules {self.etc}/user6.rules;;
half) sed -i /22/d {self.etc}/user.rules; exit 1;; add) echo "$2" >> {self.etc}/user.rules;; esac''')
        self.tool("iptables-restore", f"cat > {d}/kernel")
        self.tool("ip6tables-restore", f"cat > {d}/kernel6")
        self.tool("ip6tables", "exit 0")

    def tool(self, name, text):
        (self.d / "bin" / name).write_text("#!/bin/sh\n" + text + "\n")
        (self.d / "bin" / name).chmod(0o755)

    def sh(self, argv):
        words = [w.replace("/var/lib/lac-ufw", str(self.lib)).replace("/etc/ufw", str(self.etc)) for w in argv]
        return subprocess.run(words, env={"PATH": f"{self.d}/bin:/usr/bin:/bin"}, capture_output=True, text=True)

    def change(self, *ufw, rid="a" * 12):
        from lac.core.actions import firewall as F
        return self.sh(F._saved(rid, ["ufw", *ufw]))

    def back(self, rid="a" * 12):
        act, ctx = R.get("firewall.rules_restore"), R.Context(executor=Machine(), app_user="u")
        (step,) = act.plan(act.validate({"way_back": rid}, ctx), ctx)
        return self.sh(step.argv)

    def files(self):
        return [(self.etc / f).read_text() for f in self.FILES]


@pytest.fixture
def ufw(tmp_path):
    return Ufw(tmp_path)


def test_the_rules_come_back_exactly_and_the_kernel_gets_them(ufw):
    was = ufw.files()
    assert ufw.change("delete").returncode == 0 and ufw.files() != was
    assert ufw.back().returncode == 0 and ufw.files() == was
    assert [(ufw.d / k).read_text() for k in ("kernel", "kernel6")] == was
    assert ufw.back().returncode == 0 and ufw.files() == was                 # twice is once
    assert sorted(x.name for x in ufw.etc.iterdir()) == ["user.rules", "user6.rules"]


def test_the_kernel_gets_the_rules_also_when_ufw_gives_no_status(ufw):
    """Only "inactive" means that there is nothing to load."""
    was = ufw.files()
    ufw.change("delete")
    ufw.tool("ufw", "echo 'ERROR: problem running' >&2; exit 1")
    assert ufw.back().returncode == 0 and ufw.files() == was and (ufw.d / "kernel").read_text() == was[0]


def test_what_somebody_else_changed_meanwhile_is_not_overwritten(ufw):
    ufw.change("delete")
    ufw.sh(["ufw", "add", "allow 443"])
    now_ = ufw.files()
    r = ufw.back()
    assert r.returncode == 93 and "lac-rules-changed" in r.stderr and ufw.files() == now_ and not (ufw.d / "kernel").exists()


def test_a_change_that_failed_or_was_cut_off_in_the_middle_comes_back(ufw):
    was = ufw.files()
    assert ufw.change("half").returncode == 1 and ufw.files() != was
    assert ufw.back().returncode == 0 and ufw.files() == was
    ufw.change("delete", rid="b" * 12)
    subprocess.run(["rm", "-r", str(ufw.lib / ("b" * 12) / "after")], check=True)          # killed before it could write down how it ended
    assert ufw.back("b" * 12).returncode == 0 and ufw.files() == was


def test_a_way_back_that_was_killed_halfway_is_finished_later(ufw):
    was = ufw.files()
    ufw.change("delete")
    (ufw.etc / "user.rules").write_text(was[0])               # the first file is back, the second one is not
    assert ufw.back().returncode == 0 and ufw.files() == was


def test_nothing_is_changed_when_the_rules_cannot_be_saved(ufw):
    was = ufw.files()
    ufw.lib.chmod(0o500)
    r = ufw.change("delete")
    ufw.lib.chmod(0o700)
    assert r.returncode != 0 and ufw.files() == was and "nothing was changed" in r.stderr


def test_a_change_that_never_began_needs_nothing(ufw):
    was = ufw.files()
    assert ufw.back("c" * 12).returncode == 0 and ufw.files() == was and not (ufw.d / "kernel").exists()


def test_a_ufw_that_is_off_stays_off(tmp_path):
    m = Ufw(tmp_path, on=False)
    was = m.files()
    m.change("delete")
    assert m.back().returncode == 0 and m.files() == was and not (tmp_path / "kernel").exists()


def test_a_kernel_that_refuses_the_rules_is_reported(ufw):
    ufw.change("delete")
    ufw.tool("iptables-restore", "exit 1")
    assert ufw.back().returncode == 1


def test_a_machine_without_ipv6_rules(ufw):
    (ufw.etc / "user6.rules").unlink()
    ufw.tool("ip6tables", "exit 1")
    was = (ufw.etc / "user.rules").read_text()
    ufw.sh(["ufw", "status"])
    assert ufw.change("add", "allow 443").returncode == 0 and ufw.back().returncode == 0 and (ufw.etc / "user.rules").read_text() == was


@pytest.mark.parametrize("bad", ["../../etc", "a" * 11, "A" * 12, "$(id)", ""])
def test_the_saved_rules_are_named_by_a_plain_number(bad):
    from lac.core.validators import ValidationError
    with pytest.raises(ValidationError):
        R.get("firewall.rules_restore").validate({"way_back": bad}, R.Context(executor=Machine(), app_user="u"))


@pytest.mark.parametrize("action,args,word", [("firewall.rule_add", {"rule": "allow", "port": "80"}, None),
                                              ("firewall.rule_delete_spec", {"rule": "allow", "port": "22"}, "delete")])
def test_the_helper_saves_before_it_changes_and_the_number_is_the_same(tmp_path, action, args, word):
    m = Machine(on=True, rules=["ufw allow 22/tcp", "ufw allow 22"])
    ran = []
    m.root = lambda argv, real=m.root: (ran.append(argv), (0, ""))[1] if argv[0] == "sh" else real(argv)
    r, rb = do(tmp_path, m, action, args, confirm_text=word)
    (saved,) = [a for a in ran if a[0] == "sh"]
    (item,) = rb.pending(raw=True)
    assert item["action"] == "firewall.rules_restore" and saved[3] == item["args"]["way_back"] and saved[4] == "ufw", (r.message, saved)
    assert not r.args["way_back"]


def test_the_preview_shows_the_plain_command(tmp_path):
    m = Machine(on=True)
    p = Runner(m, None, "u", str(tmp_path), RollbackManager(tmp_path)).preview("firewall.rule_add", {"rule": "allow", "port": "80"}, rollback_seconds=60)
    assert p["planned"][0]["display"].startswith("ufw allow in") and "Unless" not in str(p["planned"])


def test_deleting_a_rule_that_is_not_there_needs_no_way_back():
    m = Machine(on=True)
    act, ctx = R.get("firewall.rule_delete_spec"), R.Context(executor=m, app_user="u")
    assert act.rollback(act.validate({"rule": "allow", "proto": "tcp", "port": "22"}, ctx), ctx) is None


UFW = ["80/tcp ALLOW IN Anywhere", "22/tcp ALLOW IN Anywhere"]
TABLE = lambda rows: "Status: active\n\n" + "".join(f"[{i:2}] {t}\n" for i, t in enumerate(rows, 1))  # noqa: E731


def test_a_rule_whose_text_is_part_of_another_is_seen_as_gone():
    act, ctx = R.get("firewall.rule_delete"), R.Context(executor=Machine(), app_user="u")
    (gone,) = act.verify({"number": 1, "expect": "80/tcp ALLOW IN Anywhere"}, ctx)
    say = lambda *rows: ExecResult("exec", "", [], 0, TABLE(rows), "")  # noqa: E731
    assert gone.expect(say("8080/tcp                   ALLOW IN    Anywhere")) and not gone.expect(say("22 ALLOW IN Anywhere", "80/tcp        ALLOW IN    Anywhere"))


def test_a_long_list_of_rules_reaches_lac_whole():
    """The helper shortens what it shows. What LAC decides by is not shown."""
    r = ExecResult("exec", "", [], 0, "x" * 90_000, "")
    assert R.get("firewall.look").whole and len(r.to_dict(whole=True)["stdout"]) == 90_000 > len(r.to_dict()["stdout"])
