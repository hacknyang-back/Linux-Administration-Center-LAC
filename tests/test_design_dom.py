"""The real app.js in a DOM without a browser: people who saved a look before the update get a whole, working screen, and changing between the five designs
keeps the page, asks the server nothing and loses no tool. Needs node and jsdom (not part of LAC); without them the tests are skipped:

  npm install --prefix ~/lac-dom jsdom && LAC_JSDOM=~/lac-dom/node_modules python -m pytest tests/test_design_dom.py

A DOM has no layout and no colours. What only an eye can judge is listed in docs/DESIGNS.md; the colours are calculated by scripts/check_designs.py."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts.first_setup import first_admin

ROOT = Path(__file__).resolve().parent.parent
JSDOM = Path(os.environ.get("LAC_JSDOM", ROOT / "node_modules")).expanduser()
pytestmark = [pytest.mark.skipif(shutil.which("node") is None, reason="node not installed"),
              pytest.mark.skipif(not (JSDOM / "jsdom").is_dir(), reason="jsdom not found: npm install --prefix ~/lac-dom jsdom, then LAC_JSDOM=~/lac-dom/node_modules")]
FIVE = ["ember", "classic", "arena", "dense", "orbit"]


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    """-> run(scenario, **arg); the API's answers are those of the real web app with an empty data folder and no helper"""
    tmp, mp = tmp_path_factory.mktemp("dom"), pytest.MonkeyPatch()
    mp.setenv("LAC_DATA_DIR", str(tmp / "data")); mp.setenv("LAC_CONFIG", str(tmp / "config.json"))
    from lac.config import load_settings
    from lac.web.app import create_app
    s = load_settings(); s.helper_path = "/nonexistent/lac-helper"
    c = TestClient(create_app(s), base_url=f"http://127.0.0.1:{s.port}")
    assert first_admin(c, "Test-Password-1").status_code == 200
    answers = {p: c.get(p).json() for p in ("/api/session", "/api/meta", "/api/dashboard", "/api/metrics", "/api/audit", "/api/rollbacks", "/api/servers", "/api/fleet")}
    answers["/api/logout"] = {"ok": True}
    (tmp / "answers.json").write_text(json.dumps(answers)); mp.undo()
    shutil.copytree(ROOT / "lac/static", tmp / "static", ignore=shutil.ignore_patterns("fonts"))
    (tmp / "static/package.json").write_text('{"type": "module"}')      # node reads .js as modules, like the browser does

    def run(scenario, **arg):
        r = subprocess.run(["node", str(ROOT / "tests/dom/scenarios.mjs"), scenario, str(tmp / "static"), str(tmp / "answers.json"), json.dumps(arg)],
                           capture_output=True, text=True, timeout=60, env={**os.environ, "JSDOM": str(JSDOM)})
        assert r.returncode == 0, r.stderr[-3000:]
    return run


@pytest.mark.parametrize("store,want,theme", [
    ({}, "ember", "light"), ({"lac.design": "ember"}, "ember", "light"), ({"lac.design": "ember", "lac.theme": "dark"}, "ember", "dark"),
    ({"lac.design": "orbit"}, "orbit", "light"), ({"lac.design": "orbit", "lac.theme": "dark", "lac.nav.folded": '["nav.s.system"]'}, "orbit", "dark"),
    ({"lac.design": "classic"}, "classic", "light"), ({"lac.design": "classic", "lac.theme": "dark", "lac.nav": "rail"}, "classic", "dark"),
    ({"lac.preset": "orbit"}, "orbit", "light"), ({"lac.preset": "classic"}, "classic", "light"), ({"lac.design": "neon", "lac.theme": "pink"}, "ember", "light"), ({"lac.design": "neon", "lac.preset": "orbit"}, "orbit", "light"),
    ({"lac.design": "arena"}, "arena", "light"), ({"lac.design": "arena", "lac.theme": "dark"}, "arena", "dark"), ({"lac.design": "dense"}, "dense", "light"), ({"lac.design": "dense", "lac.theme": "dark", "lac.nav": "full"}, "dense", "dark"),
], ids=lambda v: "+".join(f"{k[4:]}={x[:8]}" for k, x in v.items()) or "nothing" if isinstance(v, dict) else None)
def test_a_saved_look_opens_a_whole_screen_and_is_not_rewritten(page, store, want, theme):
    page("saved", store=store, want=want, theme=theme)


def test_without_a_choice_the_dark_setting_of_the_os_is_followed(page):
    page("saved", store={"lac.design": "orbit"}, want="orbit", theme="dark", dark=True)


@pytest.mark.parametrize("start", ["ember", "orbit"])
def test_changing_the_design_keeps_the_page_the_focus_and_asks_nothing(page, start):
    way = ["classic", "arena", "dense", "orbit", "ember", "orbit", "arena", "orbit", "dense", "classic", "orbit", "ember"]
    page("switching", **{"from": start}, way=[w for w in way if w != start or w != way[0]])


def test_the_dashboard_is_composed_again_only_where_it_differs(page):
    page("dashboard")


@pytest.mark.parametrize("start,to", [("ember", ["orbit", "dense"]), ("orbit", ["arena", "orbit", "classic"])])
def test_the_picker_offers_five_and_keeps_the_keyboard(page, start, to):
    page("picker", **{"from": start}, to=to)


@pytest.mark.parametrize("design", FIVE)
def test_every_tool_works_in_every_design(page, design):
    page("tools", design=design)


@pytest.mark.parametrize("design", ["classic", "orbit"])
def test_keeping_one_change_shows_the_next_that_waits(page, design):
    page("waiting", design=design)


def test_the_folded_menu_is_one_choice_for_every_design_that_folds(page):
    page("folding")


@pytest.mark.parametrize("design", FIVE)
def test_the_menu_is_a_drawer_on_a_phone(page, design):
    page("phone", design=design)


@pytest.mark.parametrize("design", FIVE)
def test_a_remote_server_is_named_in_every_design(page, design):
    page("target", design=design)


@pytest.mark.parametrize("design", FIVE)
def test_sign_in_and_first_setup_in_every_design(page, design):
    page("signin", design=design)
    page("signin", design=design, setup=True)


@pytest.mark.parametrize("saved,missing,want", [("orbit", "orbit.css", "classic"), ("arena", "skins/arena.css", "ember"), ("dense", "skin-dense.css", "classic")])
def test_a_stylesheet_that_does_not_come_leaves_a_whole_screen(page, saved, missing, want):
    page("unreadable", saved=saved, missing=missing, want=want)


def test_of_quick_choices_the_last_one_counts(page):
    page("quick")


def test_a_choice_in_another_tab_and_the_os_setting_are_followed(page):
    page("tab")
