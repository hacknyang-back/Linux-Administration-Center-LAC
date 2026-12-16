"""The designs (Ember, Orbit, Classic): readable colours, unchanged state colours, one place that stores the choice, classic left alone."""
import importlib.util
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "lac/static"
spec = importlib.util.spec_from_file_location("check_designs", ROOT / "scripts/check_designs.py")
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)
CSS = D.strip((STATIC / "css/designs.css").read_text())


@pytest.mark.parametrize("name,theme", D.NAMES)
def test_contrast_and_untouched_state_colours(name, theme):
    assert D.check(name, theme)[0] == []


def test_contrast_formula_against_known_values():
    assert round(D.contrast("#000000", "#ffffff"), 2) == 21 and round(D.contrast("#777777", "#ffffff"), 2) == 4.48


def test_the_check_refuses_bad_tokens(tmp_path, monkeypatch):
    shutil.copytree(STATIC / "hn", tmp_path / "hn")
    (tmp_path / "css").mkdir()
    css = (STATIC / "css/designs.css").read_text()
    (tmp_path / "css/designs.css").write_text(css.replace("--rail: #221f1c;", "--hn-ok: #df6a4a; --hn-text-3: #b8a8a0; --rail: #221f1c;", 1))
    monkeypatch.setattr(D, "STATIC", tmp_path)
    bad = " ".join(D.check("ember", "light")[0])
    assert "--hn-ok is a state colour" in bad and "text-3 on bg-page" in bad


def test_load_order_and_single_script():
    html = (STATIC / "index.html").read_text()
    css = re.findall(r'<link rel="stylesheet" href="/static/([^"]+)"', html)
    assert css == ["hn/hn-tokens.css", "hn/brands/lac.css", "hn/hn-gauge.css", "css/app.css", "css/designs.css"]
    assert html.count("<script") == 1                      # CSP script-src 'self': no inline theme script


def test_preloads_are_exactly_the_static_imports_of_the_app():
    js, seen, todo = STATIC / "js", set(), [STATIC / "js/app.js"]
    while todo:
        f = todo.pop().resolve()
        if f not in seen:
            seen.add(f)
            todo += [f.parent / m for m in re.findall(r"^(?:import|export)\b[^;]*?from '(\.[^']+)'", f.read_text(), re.M)]
    want = {str(f.relative_to(js.resolve())) for f in seen}
    assert set(re.findall(r'rel="modulepreload" href="/static/js/([^"]+)"', (STATIC / "index.html").read_text())) == want


# values that change every 2 s are not animated in any design (docs/PERFORMANCE.md): the gauge ring no longer glides for 0.35 s
MOTION_ONLY = {".hn-gauge .val"}


def test_classic_is_left_alone():
    """Every rule either names a design or styles an element that the classic layout does not contain."""
    classic = (STATIC / "css/app.css").read_text()
    new = re.compile(r"\.(shell-(ember|orbit)|ds-|nsec|pills|mascot|trk|go\b|eb\b|eb-|sv\b|sv-|fsx|fsl|cks?\b|cores?-?|run\b|run-|net-n|bento|cap\b|attn|mon\b|srv\b|netx|log\b|lanes?\b|lane-|big\b|ob\b|ob-|fold|rg\b|rg-|crumb \.tgt|app \.search)|^\.legend b$")
    flat = re.sub(r"@media[^{]*\{", "", CSS)
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", flat):
        for one in re.split(r",(?![^(]*\))", sel):
            one = one.strip()
            if one in MOTION_ONLY:      # the one rule that also reaches Classic: it changes how a value *moves*, never how it looks
                assert body.strip().startswith("transition:") and body.count(":") == 1, one
                continue
            assert "[data-design" in one or new.search(one), one
    for cls in ("eb", "ob", "bento", "attn", "lanes", "fold", "trk", "sv", "fsx", "ck", "run", "pills", "nsec", "netx", "mon", "cap"):
        assert not re.search(rf"\.{cls}(?![\w-])", classic), f".{cls} already means something in app.css"


def test_look_is_stored_in_one_place():
    for f in (STATIC / "js").rglob("*.js"):
        if f.name != "theme.js":
            txt = f.read_text()
            assert "'lac.theme'" not in txt and "'lac.design'" not in txt and not re.search(r"dataset\.(theme|design)\s*=[^=]", txt), f.name


def test_every_design_draws_the_same_facts():
    """Same controller, same judgement: no view asks the server itself or decides a limit of its own."""
    views = (STATIC / "js/pages/dashboard-views.js").read_text()
    assert "api." not in views.replace("s.api", "") and "fetch(" not in views and "setInterval" not in views and "Math.random" not in views
    assert not re.search(r">=\s*\d\d|<\s*\d\d\b", views)


JS = r"""
import { readFileSync } from 'node:fs';
const url = 'data:text/javascript;base64,' + Buffer.from(readFileSync('THEME', 'utf8')).toString('base64');
const store = new Map(); let events = [], osDark = false;
globalThis.localStorage = { getItem: k => store.has(k) ? store.get(k) : null, setItem: (k, v) => store.set(k, String(v)), removeItem: k => store.delete(k) };
globalThis.document = { documentElement: { dataset: {} } };
globalThis.matchMedia = () => ({ matches: osDark });
globalThis.window = { dispatchEvent: e => events.push(e.type) };
const T = await import(url), ds = document.documentElement.dataset;
const is = (what, ...want) => {          // shown brightness, shown design, stored brightness, stored design
  const got = [ds.theme, ds.design, store.get('lac.theme'), store.get('lac.design')];
  if (JSON.stringify(got) !== JSON.stringify(want)) { console.error(what, 'got', got, 'want', want); process.exit(1); }
};
const u = undefined, load = kv => { store.clear(); events = []; for (const [k, v] of Object.entries(kv)) store.set(k, v); delete ds.theme; delete ds.design; T.initLook(); };
osDark = true; load({}); is('first visit, dark OS', 'dark', 'ember', u, u);
osDark = false; load({}); is('first visit, light OS', 'light', 'ember', u, u);
load({ 'lac.theme': 'dark' }); is('a saved brightness is kept', 'dark', 'ember', 'dark', u);
// brightness and design are independent
T.setDesign('orbit'); is('orbit keeps dark', 'dark', 'orbit', 'dark', 'orbit'); T.toggleTheme(); is('brightness keeps orbit', 'light', 'orbit', 'light', 'orbit');
T.setDesign('classic'); is('classic = no attribute', 'light', u, 'light', 'classic'); T.toggleTheme(); is('classic dark', 'dark', u, 'dark', 'classic');
if (T.nextDesign() !== 'ember') { console.error('next', T.nextDesign()); process.exit(1); }
load({ 'lac.design': 'neon' }); is('unknown design', 'light', 'ember', u, 'neon');
load({ 'lac.preset': 'orbit' }); is('earlier preset choice', 'light', 'orbit', u, u); T.setDesign('classic'); if (store.has('lac.preset')) process.exit(1);
events = []; T.setDesign('classic'); if (events.length) { console.error('no change must not rebuild', events); process.exit(1); }
T.setDesign('ember'); if (events.join() !== 'lac:design,lac:theme') { console.error(events); process.exit(1); }
events = []; T.toggleTheme(); if (events.join() !== 'lac:theme') { console.error(events); process.exit(1); }
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_switching_node():
    r = subprocess.run(["node", "--input-type=module", "-e", JS.replace("THEME", str(STATIC / "js/theme.js"))], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
