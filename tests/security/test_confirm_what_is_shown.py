"""A yes counts for the warnings that were on the screen, and for every one of them."""
import json

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from lac.core import registry as R  # noqa: E402
from lac.core.runner import evaluate_guards  # noqa: E402
from scripts.first_setup import first_admin  # noqa: E402
from tests.security.test_ui_scripts import node, pytestmark as needs_node  # noqa: E402


@pytest.fixture
def client(tmp_data):
    from lac.config import load_settings
    from lac.web.app import create_app
    s = load_settings()
    c = TestClient(create_app(s), base_url=f"http://127.0.0.1:{s.port}")
    assert first_admin(c, "Test-Password-1").status_code == 200
    return c


@pytest.fixture
def action(monkeypatch):
    """An action whose warnings the test can change between the preview and the run."""
    now = {"guards": [R.Guard("confirm", R.T("3 files are deleted.", "파일 3개를 지웁니다."))], "ran": 0}

    def step():
        now["ran"] += 1
        return "done"
    monkeypatch.setitem(R.load_all(), "t.x", R.Action(id="t.x", area="files", title=R.T("t", "t"), params=[], guards=lambda a, c: now["guards"],
                                                      plan=lambda a, c: [R.Step(api=step, api_label="x")]))
    return now


def ids(answer): return [g["id"] for g in answer["guards"] if g["level"] in ("confirm", "retype")]
def run(c, **body): return c.post("/api/actions/t.x/run", json={"args": {}, **body}).json()


def test_a_warning_that_came_after_the_preview_is_shown_first(client, action):
    shown = client.post("/api/actions/t.x/preview", json={"args": {}}).json()
    action["guards"] = [R.Guard("confirm", R.T("4000 files are deleted.", "파일 4000개를 지웁니다."))]
    r = run(client, confirm=True, seen=ids(shown))
    assert r["status"] == "confirmation_required" and action["ran"] == 0
    assert "4000" in r["guards"][0]["message"] and "changed since the preview" in r["message"]
    assert run(client, confirm=True, seen=ids(r))["status"] == "success" and action["ran"] == 1


def test_a_yes_without_the_warnings_it_is_for_does_not_count(client, action):
    assert run(client, confirm=True)["status"] == "confirmation_required"
    assert run(client, confirm=True, seen="all")["status"] == "confirmation_required" and action["ran"] == 0


def test_a_warning_that_is_gone_or_only_informs_needs_no_new_answer(client, action):
    two = [*action["guards"], R.Guard("retype", R.T("Really.", "정말로."), retype="lab")]
    action["guards"] = two
    shown = client.post("/api/actions/t.x/preview", json={"args": {}}, headers={"X-LAC-Lang": "ko"}).json()
    action["guards"] = [two[1], R.Guard("warn", R.T("New, but no question.", "새 안내."))]
    assert run(client, confirm=True, seen=ids(shown), confirm_text=["lab"])["status"] == "success"


def test_every_word_is_needed():
    g = [R.Guard("retype", R.T("a", "a"), retype="sdb"), R.Guard("retype", R.T("b", "b"), retype="sdc")]
    assert evaluate_guards(g, True, "sdb")[0] == "confirm" and evaluate_guards(g, True, ["sdb", " sdc "])[0] is None
    assert evaluate_guards(g[:1], True, "sdb")[0] is None and evaluate_guards(g[:1], True, None)[0] == "confirm"


DIALOG = """
const { all, El } = await import(DOM); const calls = []; let runs = ANSWERS;
Object.defineProperty(El.prototype, 'lastChild', { get() { return this.childNodes.at(-1); } });
El.prototype.querySelector = function (s) { return s === 'h2' ? [...this.walk()].find(x => x.tagName === s) : null; };
Object.defineProperty(Object.getPrototypeOf(document.createTextNode('')), 'textContent', { get() { return this.data; }, set(v) { this.data = String(v); } });
const preview = { ok: true, planned: [{ kind: 'exec', display: 'x' }], checks: [], cli_equivalent: [], target: 'local', guards: GUARDS };
globalThis.fetch = async (u, o) => { const b = JSON.parse(o.body); if (/run$/.test(u)) calls.push(b); const j = /preview$/.test(u) ? preview : runs.shift();
  return { ok: true, status: 200, json: async () => j }; };
const { runAction, runBatch } = await import(JS + '/actions.js'), wait = ms => new Promise(r => setTimeout(r, ms));
const go = () => all(x => x.tagName === 'button' && /primary/.test(x.className)).at(-1), boxes = () => all(x => x.tagName === 'input' && x.attrs.type === 'checkbox');
const words = () => all(x => x.tagName === 'input' && x.dataset.want), out = [];
const tick = async b => { b.checked = true; await b.fire('change'); out.push(go().disabled); }, type = async (w, v) => { w.value = v; await w.fire('input'); out.push(go().disabled); };
BODY
console.log(JSON.stringify({ out, calls })); process.exit(0);"""
FOUR = [{"level": "confirm", "message": "goes through a link", "id": "a"}, {"level": "confirm", "message": "setuid", "id": "b"},
        {"level": "retype", "message": "disk", "retype": "sdb", "id": "c"}, {"level": "retype", "message": "disk 2", "retype": "sdc", "id": "d"}]


def dialog(guards, answers, body):
    return node(DIALOG.replace("GUARDS", json.dumps(guards)).replace("ANSWERS", json.dumps(answers)).replace("BODY", body))


OK = {"status": "success", "steps": [], "checks": []}
OPEN = "runAction({ action: 'file.chmod', title: 'x' }); await wait(400);"


@needs_node
def test_the_dialog_waits_for_every_box_and_every_word():
    r = dialog(FOUR, [OK], OPEN + "await tick(boxes()[1]); await type(words()[1], 'sdc'); await tick(boxes()[0]); await type(words()[0], 'sdb'); await go().click();")
    assert r["out"] == [True, True, True, False]
    assert r["calls"] == [{"args": {}, "confirm": True, "seen": ["a", "b", "c", "d"], "confirm_text": ["sdb", "sdc"]}]


@needs_node
def test_the_dialog_shows_the_new_warning_and_asks_again():
    new = {"status": "confirmation_required", "guards": [{"level": "confirm", "message": "4000 files", "id": "n"}], "message": "m"}
    r = dialog(FOUR[:1], [new, OK], OPEN + "await tick(boxes()[0]); await go().click(); out.push(go().disabled, all(x => /4000 files/.test(x.textContent)).length > 0); "
               "await tick(boxes()[0]); await go().click();")
    assert r["out"] == [False, True, True, False] and [c["seen"] for c in r["calls"]] == [["a"], ["n"]]


@needs_node
def test_a_refusal_without_a_new_warning_is_shown_as_the_result():
    """The root helper can ask for something that LAC's own account did not see: asking the same again would never end."""
    r = dialog(FOUR[:1], [{**OK, "status": "confirmation_required", "guards": FOUR[:1], "message": "helper says no"}],
               OPEN + "await tick(boxes()[0]); await go().click(); out.push(all(x => /helper says no/.test(x.textContent)).length > 0);")
    assert r["out"] == [False, True] and len(r["calls"]) == 1


@needs_node
def test_the_list_of_several_actions_sends_what_it_showed():
    r = dialog(FOUR[:1], [OK, OK], "const p = runBatch('x', [{ action: 'user.lock', args: { username: 'a' }, label: 'a' }, { action: 'user.lock', args: { username: 'b' }, label: 'b' }], 'local');"
               "await wait(100); await tick(boxes().at(-1)); await go().click(); await p;")
    assert [c["seen"] for c in r["calls"]] == [["a"], ["a"]] and all(c["confirm"] for c in r["calls"])
