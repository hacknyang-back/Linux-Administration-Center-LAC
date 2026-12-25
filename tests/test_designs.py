"""The five designs: readable colours, unchanged state colours, one place that stores the choice, the shared foundation as it was released, and
nothing of one design reaching another. How the screen behaves with each saved choice: test_design_dom.py."""
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "lac/static"
HSF = STATIC / "hsf"
spec = importlib.util.spec_from_file_location("check_designs", ROOT / "scripts/check_designs.py")
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)
CSS = {f: D.strip((STATIC / f"css/{f}").read_text()) for f in ("app.css", "designs.css", "orbit.css", "skin-arena.css", "skin-dense.css")}
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


@pytest.mark.parametrize("name,theme", D.NAMES)
def test_contrast_and_untouched_state_colours(name, theme):
    assert D.check(name, theme)[0] == []


def test_contrast_formula_against_known_values():
    assert round(D.contrast("#000000", "#ffffff"), 2) == 21 and round(D.contrast("#777777", "#ffffff"), 2) == 4.48


def test_the_check_refuses_bad_tokens(tmp_path, monkeypatch):
    for d in ("hn", "hsf", "css"):
        shutil.copytree(STATIC / d, tmp_path / d)
    monkeypatch.setattr(D, "STATIC", tmp_path)
    assert D.check("orbit", "light")[0] == [] and D.check("dense", "light")[0] == []

    def spoil(f, old, new):
        text = (tmp_path / f).read_text()
        assert old in text
        (tmp_path / f).write_text(text.replace(old, new, 1))
    spoil("css/orbit.css", "--shell: linear", "--hn-ok: #df6a4a; --hn-text-3: #b8a8a0; --shell: linear")
    bad = " ".join(D.check("orbit", "light")[0])
    assert "--hn-ok is a state colour" in bad and "text-3 on bg-page" in bad
    spoil("css/skin-dense.css", "--hn-brand-text: #065f46;", "")                       # the reason this line is there
    assert "brand-text on bg-page" in " ".join(D.check("dense", "light")[0])
    spoil("hsf/dist/skins/dense.css", "--hn-text-nav: #dde1e8;", "--hn-text-nav: #5b6470;")      # a colour inside the dark frame
    assert "frame text-nav" in " ".join(D.check("dense", "light")[0])


def test_oklch_is_calculated_as_a_browser_does():
    assert D.contrast(D.with_lightness("#ff0000", .62796), "#ff0000") < 1.01      # red's own lightness gives red back
    for grey in ("#000000", "#808080", "#ffffff"):      # no chroma: only the lightness is left
        r = D.with_lightness(grey, .5)
        assert len({r[1:3], r[3:5], r[5:7]}) == 1


# ---------------------------------------------------------------- the shared foundation: as released, never edited here
RELEASED = "31caed1f78ab87f3f73ae95750bd36db69832a5995a9a8f23da7cf4324fd55c6"      # SHA256SUMS of HSF v1.3.0 (commit 750bc0de)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def test_the_vendored_foundation_is_the_released_one():
    lock = json.loads((HSF / "hn-foundation.lock.json").read_text())
    assert (lock["version"], lock["commit"]) == ("1.3.0", "750bc0de5e115c7e5000efde52b4ac99fc3c22e4")
    there = {str(p.relative_to(HSF)) for p in HSF.rglob("*") if p.is_file()} - {"hn-foundation.lock.json"}
    assert there == set(lock["files"]) and all(sha(HSF / f) == digest for f, digest in lock["files"].items())
    assert sha(HSF / "dist/SHA256SUMS") == RELEASED
    sums = {name: digest for digest, name in (ln.split("  ", 1) for ln in (HSF / "dist/SHA256SUMS").read_text().splitlines())}
    files = [f for f in there if f.startswith("dist/") and not f.endswith("SHA256SUMS")]
    assert len(files) == 5 and all(sums[f[5:]] == sha(HSF / f) for f in files)
    if (ROOT / ".git").exists():
        assert not subprocess.run(["git", "check-ignore", *(str(HSF / f) for f in there)], cwd=ROOT, capture_output=True, text=True).stdout, "an ignored file is missing from every clone and release"


def test_the_foundation_brings_no_fonts_and_lac_declares_the_ones_it_names():
    assert not list(HSF.rglob("*.woff2")) and "@font-face" not in (HSF / "dist/hn-foundation.css").read_text()
    names = set(re.findall(r'@font-face \{ font-family: "([^"]+)"', CSS["app.css"]))
    t = D.tokens((HSF / "dist/hn-foundation.css").read_text(), ":root")
    assert {t["--hn-font-sans"].split(",")[0].strip('"'), t["--hn-font-mono"].split(",")[0].strip('"')} == names


def test_load_order_and_no_inline_script():
    html = (STATIC / "index.html").read_text()
    css = re.findall(r'<link rel="stylesheet" href="/static/([^"]+)"', html)
    assert css == ["hsf/dist/hn-foundation.css", "hn/brands/lac.css", "css/app.css", "css/designs.css"]      # orbit.css and the skins: only when chosen
    scripts = re.findall(r"<script\b([^>]*)>(.*?)</script>", html, re.S)
    assert [re.search(r'src="/static/([^"]+)"', a)[1] for a, body in scripts] == ["hsf/dist/hn-boot.js", "js/app.js"] and not any(body.strip() for a, body in scripts)      # CSP script-src 'self'
    assert html.index("hn-boot.js") < html.index('rel="stylesheet"')
    # the boot script and theme.js read the same keys and the same addresses
    boot, theme = scripts[0][0], (STATIC / "js/theme.js").read_text()
    assert f"""const SKINS = '{re.search(r'data-hn-skins="([^"]+)"', boot)[1]}'""" in theme
    assert "themeKey: 'lac.theme', designKey: 'lac.design'" in theme and 'data-hn-theme-key="lac.theme" data-hn-design-key="lac.design"' in boot
    for look in D.SKINS:
        for address in re.search(r'data-hn-skins="([^"]+)"', boot)[1].split():
            assert (STATIC / address.replace("{}", look).removeprefix("/static/")).is_file()


def test_preloads_are_exactly_the_static_imports_of_the_app():
    seen, todo = set(), [STATIC / "js/app.js"]
    while todo:
        f = todo.pop().resolve()
        if f not in seen:
            seen.add(f)
            todo += [f.parent / m for m in re.findall(r"^(?:import|export)\b[^;]*?from '(\.[^']+)'", f.read_text(), re.M)]
    want = {str(f.relative_to(STATIC.resolve())) for f in seen}
    assert set(re.findall(r'rel="modulepreload" href="/static/([^"]+)"', (STATIC / "index.html").read_text())) == want


# ---------------------------------------------------------------- which rule belongs to which design
def selectors(css):
    """Every single selector outside @keyframes; nested rules with the selector they stand in."""
    out, stack, buf = [], [], ""
    for ch in css:
        if ch == "{":
            head = buf.strip().split(";")[-1].split("}")[-1].strip(); stack.append(head); buf = ""
            if not head.startswith("@") and not any(s.startswith("@keyframes") for s in stack):
                outer = " ".join(s for s in stack[:-1] if not s.startswith("@"))
                out += [f"{outer} {one.strip()}".strip() for one in re.split(r",(?![^(\[]*[)\]])", head)]
        elif ch == "}":
            stack.pop(); buf = ""
        else:
            buf += ch
    assert not stack
    return out


def test_what_is_fetched_on_demand_stays_inside_its_design():
    """orbit.css stays in the page when another design is chosen, and a skin file may still be there for a moment: neither may reach beyond its own."""
    orbit = re.compile(r"^(\[data-design=\"orbit\"\]|\.shell-orbit\b|\.app\.shell-orbit\b|:where\(\.shell-orbit\)|\.(ob|ob-[a-z]+|fold|fold-[a-z]|rg|rg-s)\b)|^\[data-theme=\"dark\"\] \.fold")
    assert [s for s in selectors(CSS["orbit.css"]) if not orbit.search(s)] == []
    for look in D.SKINS:
        assert [s for s in selectors(CSS[f"skin-{look}.css"]) if not s.startswith(f':root[data-skin="{look}"]')] == []
    for cls in ("ob", "fold", "rg"):
        assert not re.search(rf"\.{cls}(?![\w-])", CSS["app.css"] + CSS["designs.css"]), f".{cls} already means something elsewhere"


def test_component_rules_name_their_design():
    """designs.css: a rule names a design, or styles a part that only the two new dashboards or the picker have."""
    own = re.compile(r"^(\[data-theme=\"dark\"\] )?\.(ds-|mascot|trk|go\b|eb\b|eb-|bento|sv\b|sv-|fsx|fsl|cks?\b|cores?-?|run\b|run-|runs|net-n|cap\b|attn|mon\b|srv\b|netx|log\b|lanes?\b|lane-|big\b)|^\.legend b$")
    named = re.compile(r"^(:where\(|:is\(|)\[data-design=")
    assert [s for s in selectors(CSS["designs.css"]) if not named.search(s) and not own.search(s)] == []
    assert not re.search(r"\[data-design\]", CSS["designs.css"]), "Classic has an attribute of its own now: a rule for 'any design' would reach it"
    assert not re.search(r"\.(sidebar|topbar|host-card|tgt-chip|nav-collapsed)\b", CSS["app.css"] + CSS["designs.css"]), "the frames of v1.2 are gone; Orbit's is in orbit.css"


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
// theme.js and the foundation without a DOM: just what they touch
const store = new Map(); let events = [], osDark = false, broken = false; const sheets = [];
globalThis.localStorage = { getItem: k => store.has(k) ? store.get(k) : null, setItem: (k, v) => store.set(k, String(v)), removeItem: k => store.delete(k) };
globalThis.window = new EventTarget(); const send = window.dispatchEvent.bind(window); window.dispatchEvent = e => { if (e.type.startsWith('lac:')) events.push(e.type); return send(e); };
const link = () => Object.assign(new EventTarget(), { dataset: {}, isConnected: false, setAttribute() {}, remove() { sheets.splice(sheets.indexOf(this), 1); this.isConnected = false; } });
globalThis.document = Object.assign(new EventTarget(), { documentElement: { dataset: {} }, readyState: 'complete', createElement: link, querySelectorAll: q => q.startsWith('link') ? sheets.filter(l => l.dataset.hnSkin) : [],
  head: { append(l) { sheets.push(l); l.isConnected = true; setTimeout(() => { const e = new Event(broken ? 'error' : 'load'); l['on' + e.type]?.(e); l.dispatchEvent(e); }, 1); } } });
globalThis.matchMedia = () => Object.assign(new EventTarget(), { matches: osDark });
globalThis.getComputedStyle = () => ({ getPropertyValue: () => document.documentElement.dataset.skin || '' });
const T = await import(process.argv[1]), ds = document.documentElement.dataset, u = undefined, nap = () => new Promise(r => setTimeout(r, 8));
const fail = (...a) => { console.error(...a); process.exit(1); };
const is = (what, ...want) => {          // shown brightness, design, skin; stored brightness, stored design
  const got = [ds.theme, ds.design, ds.skin, store.get('lac.theme'), store.get('lac.design')];
  if (JSON.stringify(got) !== JSON.stringify(want)) fail(what, 'got', got, 'want', want);
};
const load = async kv => { store.clear(); for (const [k, v] of Object.entries(kv)) store.set(k, v); send(Object.assign(new Event('storage'), { key: null })); delete ds.theme; delete ds.design; delete ds.skin; await T.initLook(); await nap(); events = []; };
osDark = true; await load({}); is('first visit, dark OS', 'dark', 'ember', u, u, u);
osDark = false; await load({}); is('first visit, light OS', 'light', 'ember', u, u, u);
await load({ 'lac.theme': 'dark' }); is('a saved brightness is kept', 'dark', 'ember', u, 'dark', u);
// brightness and design are independent
await T.setDesign('orbit'); is('orbit keeps dark', 'dark', 'orbit', u, 'dark', 'orbit'); T.toggleTheme(); is('brightness keeps orbit', 'light', 'orbit', u, 'light', 'orbit');
await T.setDesign('classic'); is('classic', 'light', 'classic', u, 'light', 'classic'); T.toggleTheme(); is('classic dark', 'dark', 'classic', u, 'dark', 'classic');
await T.setDesign('arena'); is('arena sits on ember', 'dark', 'ember', 'arena', 'dark', 'arena'); await T.setDesign('orbit'); is('orbit puts the skin away', 'dark', 'orbit', u, 'dark', 'orbit');
await T.setDesign('dense'); is('one screen sits on classic', 'dark', 'classic', 'dense', 'dark', 'dense'); if (T.nextDesign() !== 'orbit') fail('next', T.nextDesign());
await T.setDesign('orbit'); if (T.nextDesign() !== 'ember') fail('next', T.nextDesign());
await load({ 'lac.design': 'neon' }); is('unknown design', 'light', 'ember', u, u, 'neon');
await load({ 'lac.design': 'orbit' }); is('saved orbit', 'light', 'orbit', u, u, 'orbit');
await load({ 'lac.design': 'classic' }); is('saved classic', 'light', 'classic', u, u, 'classic');
await load({ 'lac.preset': 'orbit' }); is('earlier preset choice', 'light', 'orbit', u, u, u); await T.setDesign('classic'); if (store.has('lac.preset')) fail('preset kept');
events = []; await T.setDesign('classic'); if (events.length) fail('no change must not rebuild', events);
await T.setDesign('ember'); if (events.join() !== 'lac:design,lac:theme') fail(events);
events = []; T.toggleTheme(); if (events.join() !== 'lac:theme') fail(events);
events = []; await T.setDesign('orbit'); T.toggleTheme(); if (events.join() !== 'lac:design,lac:theme,lac:theme') fail('orbit is announced once', events);
broken = true; if (await T.setDesign('arena') !== false) fail('a file that does not come is said'); is('and nothing changes', 'light', 'orbit', u, 'light', 'orbit');
process.exit(0);
"""


@needs_node
def test_switching_node(tmp_path):
    shutil.copytree(STATIC / "hsf", tmp_path / "hsf"); (tmp_path / "js").mkdir()
    shutil.copy(STATIC / "js/theme.js", tmp_path / "js"); (tmp_path / "package.json").write_text('{"type": "module"}')
    r = subprocess.run(["node", "--input-type=module", "-e", JS, str(tmp_path / "js/theme.js")], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr


@needs_node
def test_going_back_to_the_version_before(tmp_path):
    """v1.2.4 knows neither Arena nor One screen: it shows its first design and leaves the stored choice for the next update."""
    shutil.copy(ROOT / "tests/fixtures/theme-v1.2.4.js", tmp_path / "theme.js"); (tmp_path / "package.json").write_text('{"type": "module"}')
    js = """const store = new Map(); globalThis.localStorage = { getItem: k => store.get(k) ?? null, setItem: (k, v) => store.set(k, v), removeItem: k => store.delete(k) };
globalThis.document = { documentElement: { dataset: {} } }; globalThis.matchMedia = () => ({ matches: false }); globalThis.window = { dispatchEvent() {} };
const T = await import(process.argv[1]), out = {};
for (const d of ['ember', 'classic', 'orbit', 'arena', 'dense']) { store.set('lac.design', d); store.set('lac.theme', 'dark'); T.initLook(); out[d] = [T.getDesign(), document.documentElement.dataset.theme, store.get('lac.design')]; }
console.log(JSON.stringify(out));"""
    r = subprocess.run(["node", "--input-type=module", "-e", js, str(tmp_path / "theme.js")], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == {d: [d if d in ("ember", "classic", "orbit") else "ember", "dark", d] for d in D.LAYOUT}


def test_the_limits_are_the_same_everywhere():
    """The dashboard takes the gauge and its limits from the foundation, the older design package and the server have their own copy."""
    read = lambda f: [re.search(p, f.read_text())[1] for p in (r"THRESHOLDS = (?:Object\.freeze\()?(\{[^}]*\})", r"CPU_WINDOW = (\d+)")]
    assert read(HSF / "dist/hn-foundation.esm.js") == read(STATIC / "hn/hn-gauge.js")


def test_the_browser_scripts_wait_for_something_every_frame_has():
    """`.app` is Orbit's frame alone: a script that waited for it stopped after the login in the other four designs."""
    shell = (ROOT / "lac/static/js/shell.js").read_text()
    assert shell.count("'div.app") == 1 and "h('main.main'" in (ROOT / "lac/static/js/app.js").read_text()
    waits = {f.name: re.findall(r"""wait_for_selector\((["'][^"']*\.app\b[^"']*["'])""", f.read_text()) for f in (ROOT / "scripts").glob("*.py")}
    assert not {f: w for f, w in waits.items() if w}
