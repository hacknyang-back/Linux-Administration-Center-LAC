"""Helper protocol (run unprivileged with the dev library override): only registry actions, re-validation, deny is final."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HELPER = ROOT / "lac/helper/lac_helper.py"


def call(payload):
    env = dict(os.environ, LAC_HELPER_DEV_LIB=str(ROOT))
    r = subprocess.run(["/usr/bin/python3", "-I", str(HELPER)], input=json.dumps(payload), capture_output=True, text=True, env=env, timeout=60)
    return json.loads(r.stdout)


def test_ping_reports_version():
    from lac.core.runner import core_version
    r = call({"op": "ping"})
    assert r["ok"] and r["version"] == core_version()


def test_unknown_action_rejected():
    assert not call({"op": "run", "action": "shell.exec", "args": {"cmd": "id"}})["ok"]


def test_non_helper_action_rejected():
    r = call({"op": "run", "action": "archive.create", "args": {}})
    assert not r["ok"]


def test_deny_guard_is_final():
    r = call({"op": "run", "action": "user.delete", "args": {"username": "root"}, "confirm": True, "confirm_text": "root"})
    assert not r.get("ok") or r.get("result", {}).get("status") != "success"


def test_invalid_args_rejected():
    r = call({"op": "run", "action": "user.create", "args": {"username": "bad;name"}})
    assert not r.get("ok") or r.get("result", {}).get("status") == "invalid"


def test_a_fault_after_the_change_began_is_not_reported_as_nothing_done(tmp_path):
    """The program that called has to know that the change may have been made: only then it arms the way back."""
    done = tmp_path / "done"
    code = f"""import runpy, sys, io, json
sys.path.insert(0, {str(ROOT)!r})
import lac.core.runner as RN
from lac.core import registry as R
R.load_all()
R.REGISTRY["t.x"] = R.Action(id="t.x", area="network", title=R.T("t", "t"), params=[], helper=True, plan=lambda a, c: [R.Step(["touch", {str(done)!r}])],
                             verify=lambda a, c: [R.Check("x", ["true"], lambda r: 1 / 0, privileged=True)])
real = RN.run_checks
RN.run_checks = lambda *a, **k: 1 / 0
sys.stdin = io.StringIO(json.dumps({{"op": "run", "action": "t.x", "args": {{}}, "confirm": True}}))
runpy.run_path({str(HELPER)!r}, run_name="__main__")"""
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=dict(os.environ, LAC_HELPER_DEV_LIB=str(ROOT)), timeout=60)
    assert done.exists() and json.loads(r.stdout)["error"] == "helper_no_report", r.stderr
