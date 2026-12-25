"""Two hours without use end a session. A page that refreshes itself is not use: an open dashboard on an unattended screen used to keep
the administrator signed in until the 12-hour limit. Found on 2026-12-25."""
import asyncio
import json
import shutil
import subprocess
import time as real_time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from scripts.first_setup import first_admin

from lac.web import auth, terminal

ROOT = Path(__file__).resolve().parents[2]
PW, HOUR = "Test-Password-1", 3600


@pytest.fixture
def lac(tmp_data, monkeypatch):
    """A signed-in browser, and a clock that the test moves."""
    from lac.config import load_settings
    from lac.web.app import create_app
    clock = SimpleNamespace(now=real_time.time())
    monkeypatch.setattr(auth, "time", SimpleNamespace(time=lambda: clock.now, sleep=real_time.sleep))
    s = load_settings()
    s.helper_path = "/nonexistent/lac-helper"
    app = create_app(s)
    c = TestClient(app, base_url=f"http://127.0.0.1:{s.port}")
    assert first_admin(c, PW).status_code == 200

    def ask(after, idle=None, url="/api/users"):
        """`after` seconds later: a request of a page that nobody has touched for `idle` seconds."""
        clock.now += after
        return c.get(url, headers={} if idle is None else {"X-LAC-Idle": str(idle)}).status_code
    ask.app, ask.clock, ask.client = app, clock, c
    return ask


def test_a_page_that_refreshes_itself_does_not_keep_the_session(lac):
    codes = [lac(600, idle=600 * i) for i in range(1, 14)]          # every ten minutes, for more than two hours
    assert codes == [200] * 12 + [401]


def test_a_page_that_is_used_keeps_it(lac):
    assert [lac(HOUR, idle=5) for _ in range(6)] == [200] * 6


def test_reading_with_few_clicks_counts_from_the_last_click(lac):
    assert lac(HOUR, idle=1800) == 200                  # used half an hour ago
    assert lac(HOUR + 1700, idle=1800 + HOUR + 1700) == 200        # 1 h 58 min after that click
    assert lac(200, idle=1800 + HOUR + 1900) == 401


def test_a_forgotten_tab_does_not_shorten_the_session_of_the_one_in_use(lac):
    for _ in range(4):
        assert lac(HOUR / 2, idle=3) == 200
        assert lac(HOUR / 2, idle=9 * HOUR) == 200


def test_the_session_question_of_a_page_follows_the_same_rule(lac):
    for i in range(1, 5):
        lac(1800, idle=1800 * i, url="/api/session")
    assert lac(60, idle=2 * HOUR + 60) == 401


def test_a_request_without_the_token_is_not_use(lac):
    """The cookie alone comes from an open tab of an older version, or from another program on 127.0.0.1."""
    token = lac.client.headers.pop("X-CSRF-Token")
    assert [lac(1800) for _ in range(3)] == [403] * 3 and lac(60, url="/api/session") == 200
    lac.client.headers["X-CSRF-Token"] = token
    assert lac(1800, idle=3 * HOUR) == 401


def test_a_script_that_calls_the_api_is_use(lac):
    assert [lac(HOUR) for _ in range(4)] == [200] * 4


@pytest.mark.parametrize("odd", ["-5", "soon", "", "1e9", "9" * 400])
def test_an_answer_that_is_no_number_is_not_use(lac, odd):
    assert lac(HOUR, idle=odd) == 200
    assert lac(HOUR + 5, idle=odd) == 401


def test_the_twelve_hours_stay_the_end(lac):
    assert [lac(HOUR, idle=0) for _ in range(13)] == [200] * 12 + [401]


# ------------------------------------------------------------------ the web terminal looks at the session every 15 seconds
class Socket:
    cookies = {"lac_session": "t"}

    def __init__(self, typed):
        self.typed, self.closed = typed, None

    async def send_text(self, s): pass
    async def send_bytes(self, b): pass

    async def close(self, code=1000, reason=""):
        self.closed = code

    async def receive_text(self):
        await asyncio.sleep(0.05 if self.typed else 60)
        return json.dumps({"t": "i", "d": "x"})


@pytest.mark.parametrize("typed", [True, False])
def test_an_open_terminal_is_use_only_while_somebody_types(tmp_path, monkeypatch, typed):
    from lac.core.executor import LocalExecutor
    monkeypatch.setattr(terminal, "RECHECK", 0.1)
    said = []

    def get_session(token, idle=0):
        said.append(idle)
        return {"username": "u"}
    shell = tmp_path / "shell"
    shell.write_text("#!/bin/sh\nstty raw -echo\nexec cat > /dev/null\n")
    shell.chmod(0o755)
    state = SimpleNamespace(executor=LocalExecutor("/nonexistent"), audit=SimpleNamespace(record=lambda *a: None), auth=SimpleNamespace(get_session=get_session),
                            settings=SimpleNamespace(app_user="u", terminal_idle_minutes=5))

    async def go():
        task = asyncio.create_task(terminal.terminal_session(Socket(typed), state, {"home": str(tmp_path), "shell": str(shell)}, "admin"))
        await asyncio.sleep(1.2)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    asyncio.run(go())
    assert len(said) > 4 and (max(said) < 0.5 if typed else said[-1] > 0.8), said


def test_the_programs_own_answers_are_not_typing():
    """A program in the terminal asks where the cursor is, and the page answers like a keyboard. It says how long ago a person did something."""
    assert terminal.typed_at({"t": "i", "d": "\x1b[1;1R", "idle": 700}, 1000.0, 200.0) == 300.0
    assert terminal.typed_at({"t": "i", "d": "ls"}, 1000.0, 200.0) == 1000.0                     # another client
    assert terminal.typed_at({"t": "i", "d": "x", "idle": 9000}, 1000.0, 200.0) == 200.0         # never earlier than already known
    for odd in (-5, "soon", None, True, float("nan"), float("inf")):
        assert terminal.typed_at({"t": "i", "d": "x", "idle": odd}, 1000.0, 200.0) == 200.0


def test_the_terminal_page_says_how_long_ago_a_person_did_something():
    assert "send({ t: 'i', d, idle: idle() })" in (ROOT / "lac/static/js/pages/terminal.js").read_text()


def test_knocking_at_the_terminal_with_the_cookie_alone_is_not_use(lac):
    from starlette.websockets import WebSocketDisconnect
    cookie = "; ".join(f"{k}={v}" for k, v in lac.client.cookies.items())
    assert cookie, "starlette sends the cookie of 127.0.0.1 to no other name, and its web socket uses `testserver`"
    for _ in range(3):
        lac.clock.now += 1800
        with pytest.raises(WebSocketDisconnect):
            with lac.client.websocket_connect("/ws/terminal", headers={"Origin": "http://127.0.0.1:9999", "Host": "127.0.0.1:9999", "Cookie": cookie}) as ws:
                ws.receive_text()
    assert lac(1860, idle=3 * HOUR) == 401


# ------------------------------------------------------------------ what the page says about itself
@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_the_page_says_how_long_ago_a_person_used_it():
    """Keys, clicks, touches and the wheel are use. Pointer movements are not: a browser reports them also when the page moves below a
    pointer that lies still, and that is what a page that refreshes itself does."""
    script = f"""
const heard = {{}}; let now = 1e9; Date.now = () => now;
await import({json.dumps((ROOT / 'tests/fixtures/dom.mjs').as_uri())});
globalThis.window.addEventListener = (e, f) => {{ (heard[e] ??= []).push(f); }};
const sent = []; globalThis.fetch = async (u, o) => {{ sent.push(o.headers['X-LAC-Idle']); return {{ ok: true, status: 200, json: async () => ({{}}) }}; }};
const {{ api }} = await import({json.dumps((ROOT / 'lac/static/js/api.js').as_uri())});
const ask = async s => {{ now += s * 1000; await api.get('/api/metrics'); }};
const person = (e, isTrusted = true) => (heard[e] || []).forEach(f => f({{ type: e, isTrusted }}));
await ask(0); await ask(600); await ask(600);
for (const e of ['mousemove', 'pointermove', 'scroll', 'focus', 'visibilitychange']) person(e);
await ask(600);
for (const e of ['click', 'input']) person(e, false);          // a script pressed the button
for (const e of ['pointerdown', 'keydown', 'wheel', 'click', 'input']) {{ person(e); await ask(7); }}
now -= 1e6; await ask(0);
console.log(JSON.stringify(sent));"""
    r = subprocess.run(["node", "--import", (ROOT / "tests/fixtures/js_register.mjs").as_uri(), "--input-type=module", "-e", script],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert [str(x) for x in json.loads(r.stdout)] == ["0", "600", "1200", "1800", "7", "7", "7", "7", "7", "0"]
