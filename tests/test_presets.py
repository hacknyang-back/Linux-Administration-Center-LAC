"""Design presets (Ember / Orbit Refined): CSS may only redefine allowed tokens with enough contrast; theme.js switches exactly as specified."""
import importlib.util
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "lac/static"
spec = importlib.util.spec_from_file_location("check_presets", ROOT / "scripts/check_presets.py")
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)


@pytest.mark.parametrize("name", ["ember", "orbit"])
def test_tokens_contrast_and_distance_from_state_colours(name):
    assert P.names() == ["ember", "orbit"]
    assert P.check(name)[0] == []


def test_contrast_formula_against_known_values():
    assert round(P.contrast("#000000", "#ffffff"), 2) == 21 and round(P.contrast("#777777", "#ffffff"), 2) == 4.48


def test_the_check_refuses_state_tokens(tmp_path, monkeypatch):
    (tmp_path / "presets").mkdir()
    (tmp_path / "brands").mkdir()
    for f in ("hn-tokens.css", "brands/lac.css"):
        (tmp_path / f).write_text((P.HN / f).read_text())
    css = (P.HN / "presets/ember.css").read_text()
    (tmp_path / "presets/ember.css").write_text(css.replace("--hn-chart-grid:", "--hn-ok: #df6a4a; --hn-text-3: #b8a8a0; --hn-chart-grid:", 1))
    monkeypatch.setattr(P, "HN", tmp_path)
    bad = " ".join(P.check("ember")[0])
    assert "--hn-ok must not be redefined" in bad and "text-3 on bg-page" in bad


def test_load_order_and_no_extra_script():
    html = (STATIC / "index.html").read_text()
    css = re.findall(r'<link rel="stylesheet" href="/static/([^"]+)"', html)
    assert css == ["hn/hn-tokens.css", "hn/brands/lac.css", "hn/presets/ember.css", "hn/presets/orbit.css", "hn/hn-gauge.css", "css/app.css"]
    assert html.count("<script") == 1                      # CSP script-src 'self': no inline theme script


def test_theme_state_is_written_in_one_place():
    for f in (STATIC / "js").rglob("*.js"):
        if f.name != "theme.js":
            txt = f.read_text()
            assert "'lac.theme'" not in txt and "'lac.preset'" not in txt and not re.search(r"dataset\.(theme|preset)\s*=[^=]", txt), f.name


JS = r"""
import { readFileSync } from 'node:fs';
const src = readFileSync('THEME', 'utf8'), url = 'data:text/javascript;base64,' + Buffer.from(src).toString('base64');
const store = new Map(); let events = 0, osDark = false;
globalThis.localStorage = { getItem: k => store.has(k) ? store.get(k) : null, setItem: (k, v) => store.set(k, String(v)), removeItem: k => store.delete(k) };
globalThis.document = { documentElement: { dataset: {} } };
globalThis.matchMedia = () => ({ matches: osDark });
globalThis.window = { dispatchEvent: e => { if (e.type === 'lac:theme') events++; } };
const T = await import(url), ds = document.documentElement.dataset;
const is = (what, theme, preset, sTheme, sPreset) => {
  const got = [ds.theme, ds.preset, store.get('lac.theme'), store.get('lac.preset')], want = [theme, preset, sTheme, sPreset];
  if (JSON.stringify(got) !== JSON.stringify(want)) { console.error(what, 'got', got, 'want', want); process.exit(1); }
};
const load = kv => { store.clear(); for (const [k, v] of Object.entries(kv)) store.set(k, v); delete ds.theme; delete ds.preset; T.applyMode(T.storedMode()); };
// first visit follows the OS; a saved classic theme is kept as it is
osDark = true; load({}); is('first visit, dark OS', 'dark', undefined, 'dark', undefined);
osDark = false; load({}); is('first visit, light OS', 'light', undefined, 'light', undefined);
osDark = true; load({ 'lac.theme': 'light' }); is('existing user', 'light', undefined, 'light', undefined);
// the sun/moon button in the classic modes
T.toggleClassic(); is('light -> dark', 'dark', undefined, 'dark', undefined);
T.toggleClassic(); is('dark -> light', 'light', undefined, 'light', undefined);
// palette: classic -> Ember -> Orbit -> Ember, lac.theme untouched
for (const base of ['light', 'dark']) {
  load({ 'lac.theme': base });
  T.cyclePreset(); is(base + ' -> ember', 'light', 'ember', base, 'ember');
  T.cyclePreset(); is('ember -> orbit', 'light', 'orbit', base, 'orbit');
  T.cyclePreset(); is('orbit -> ember', 'light', 'ember', base, 'ember');
  T.toggleClassic(); is('ember -> saved ' + base, base, undefined, base, undefined);
  T.cyclePreset(); T.cyclePreset(); T.toggleClassic(); is('orbit -> saved ' + base, base, undefined, base, undefined);
  load({ 'lac.theme': base, 'lac.preset': 'orbit' }); is('reload in orbit', 'light', 'orbit', base, 'orbit');
}
// unknown values are ignored; a preset without a saved theme does not invent one
load({ 'lac.theme': 'dark', 'lac.preset': 'neon' }); is('unknown preset', 'dark', undefined, 'dark', undefined);
load({ 'lac.preset': 'ember' }); is('preset only', 'light', 'ember', undefined, 'ember');
T.toggleClassic(); is('back without a saved theme = OS', 'dark', undefined, 'dark', undefined);
events = 0; T.cyclePreset(); T.toggleClassic(); if (events !== 2) { console.error('events', events); process.exit(1); }
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_mode_switching_node():
    r = subprocess.run(["node", "--input-type=module", "-e", JS.replace("THEME", str(STATIC / "js/theme.js"))], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
