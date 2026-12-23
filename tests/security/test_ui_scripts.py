"""Browser code under Node with a small DOM (tests/fixtures/dom.mjs)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node not installed")


def node(script):
    r = subprocess.run(["node", "--import", (ROOT / "tests/fixtures/js_register.mjs").as_uri(), "--input-type=module", "-e",
                        f"const DOM = {json.dumps((ROOT / 'tests/fixtures/dom.mjs').as_uri())}, JS = {json.dumps((ROOT / 'lac/static/js').as_uri())};\n" + script],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_data_from_a_server_is_never_html():
    """JSON from a managed server can hold an object where the page expects text; h() takes an object as properties."""
    assert node("""
const { sinks } = await import(DOM); const { h } = await import(JS + '/ui.js');
const evil = JSON.parse('{"innerHTML":"<a href=x>Session expired</a>","outerHTML":"<b>","srcdoc":"<b>"}');
h('b.mono', evil); h('span', { style: {} }, evil); console.log(JSON.stringify(sinks));""") == []


BULK = """
const { El, body, all } = await import(DOM); const calls = [];
const srv = [{ id: 1, name: 'web-01', host: 'h', port: 22, user: 'u', role: 'WEB', status: 'ok', become: 'yes', ansible: 'ok', facts: null }];
globalThis.fetch = async (u, o) => { if (o.method === 'POST') calls.push([u, JSON.parse(o.body)]);
  const j = u === '/api/servers' ? { items: srv, local: { name: 'm', os: 'x' }, manager: { public_key: 'k', key_path: 'p', known_hosts: 'k', inventory_file: 'i', ansible_cfg: 'a', ansible_bin: 'b' } }
    : /preview/.test(u) ? { ok: true, planned: [{ display: 'x', kind: 'exec' }], guards: [], cli_equivalent: [] } : { status: 'success', steps: [], checks: [] };
  return { ok: true, status: 200, json: async () => j }; };
const button = re => all(x => x.tagName === 'button' && re.test(x.textContent))[0], box = () => all(x => x.tagName === 'input' && x.attrs.type === 'checkbox').at(-1);
const page = await import(JS + '/pages/servers.js'), root = new El('div'); body.append(root); await page.render(root, { target: null, meta: {} });
const pick = all(x => x.tagName === 'input' && x.attrs.type === 'checkbox')[0]; pick.checked = true; await pick.fire('change');
await button(/Service action on selected/).click();
const unit = all(x => x.tagName === 'input' && x.placeholder === 'nginx.service')[0], verb = all(x => x.tagName === 'select')[0];
unit.value = 'nginx.service'; await unit.fire('input'); await unit.fire('change'); await button(/Preview on each server/).click();
const chk = box(); chk.checked = true; await chk.fire('change');
EDIT
await button(/Run on 1/).click(); console.log(JSON.stringify(calls.filter(c => /run$/.test(c[0]))));"""


def test_bulk_action_runs_only_what_was_previewed():
    edit = "unit.value = 'postgresql.service'; await unit.fire('input'); await unit.fire('change'); verb.value = 'stop'; await verb.fire('change');"
    assert node(BULK.replace("EDIT", edit)) == [], "changed after the preview: nothing may run until it is previewed again"
    runs = node(BULK.replace("EDIT", ""))
    assert len(runs) == 1 and runs[0][0].endswith("/service.restart/run") and runs[0][1]["args"] == {"unit": "nginx.service"}
