"""The terminal UI writes its texts with markup. What comes from the system (names, command output, errors) must be shown, never read as markup:
any account of the machine can start a process called "[/x]" or create a file with "[@click=app.quit]" in its name."""
import asyncio

import pytest
from textual.app import App
from textual.content import Content
from textual.widgets import Static

EVIL = ["[red]x[/red]", "[/x]", "[/]", "[@click=app.quit]x[/]", "a\\[b]", "x\\", "\\", "[b", "[$primary]", "[[b]]", "]", "[1]", "[link='x']"]


@pytest.mark.parametrize("value", EVIL)
def test_a_value_is_shown_as_it_is(value):
    from lac.tui.app import E
    c = Content.from_markup(f"[dim]{E(value)}[/dim] [b]end[/b]")
    assert c.plain.replace("\u2060", "") == f"{value} end" and [s.style for s in c.spans] == ["dim", "b"]


@pytest.fixture
def screen_text(tmp_data, monkeypatch):
    """What an ActionScreen shows for a preview and a result made of hostile text."""
    from types import SimpleNamespace as N
    from lac.core import registry as R
    from lac.tui.app import ActionScreen
    R.load_all()

    def show(value):
        step = N(kind="exec", ok=False, returncode=1, privileged=False, display=f"cat {value}", stdout=f"out {value}", stderr="")
        res = N(status="failed", message=f"message {value}", duration_ms=1, audit_id=1, steps=[step], checks=[N(passed=False, description=f"desc {value}", display=f"check {value}")])
        preview = {"ok": True, "privileged": True, "planned": [{"kind": "exec", "display": f"cmd {value}", "stdin": f"in {value}"}],
                   "checks": [{"display": f"verify {value}"}], "cli_equivalent": [f"cli {value}"], "guards": [{"level": "confirm", "message": f"guard {value}"}]}
        seen = {}

        class Host(App):
            async def on_mount(self):
                await self.push_screen(ActionScreen(N(preview=lambda *a: preview), "user.lock", [], {"username": "x"}, title=f"title {value}"))

        async def go():
            app = Host()
            async with app.run_test(size=(200, 60)) as pilot:
                await pilot.pause()
                app.screen.show_result(res)
                await pilot.pause()
                for name in ("preview", "guards", "result"):
                    seen[name] = app.screen.query_one(f"#{name}", Static).visual.plain.replace("\u2060", "")
        asyncio.run(go())
        return seen
    return show


@pytest.mark.parametrize("value", ["[/x]", "[red]x[/red]", "x\\"])
def test_the_action_screen_shows_hostile_text(screen_text, value):
    s = screen_text(value)
    for part in (f"cmd {value}", f"in {value}", f"verify {value}", f"cli {value}"):
        assert part in s["preview"]
    assert f"guard {value}" in s["guards"]
    for part in (f"message {value}", f"cat {value}", f"out {value}", f"desc {value}", f"check {value}"):
        assert part in s["result"]


def test_tables_and_dashboard_show_hostile_text(tmp_data, monkeypatch):
    from textual.widgets import DataTable
    from lac.core.queries import ops as QO, system as QS
    from lac.tui.app import LacTUI
    evil = "[/x][red]n[/red]"
    proc = {"pid": 7, "user": "u", "cpu": 1.0, "mem": 1.0, "args": evil}
    monkeypatch.setattr(QO, "processes", lambda ex: [proc])
    real = QS.dashboard

    def dash(*a):
        d = real(*a)
        return {**d, "info": {**d["info"], "hostname": evil}, "disks": [{"target": evil, "percent": 5}], "services": [{"unit": evil, "active": evil}]}
    monkeypatch.setattr(QS, "dashboard", dash)

    async def go():
        app = LacTUI()
        async with app.run_test(size=(160, 50)) as pilot:
            await pilot.pause()
            cell = app.query_one("#procs", DataTable).get_cell_at((0, 4))
            assert str(cell) == evil and not isinstance(cell, str)       # a str is read as markup by the table
            assert app.query_one("#dash", Static).visual.plain.count(evil) == 4
    asyncio.run(go())
