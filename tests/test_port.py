"""Default port 18710: defaults < config.json < LAC_PORT < --port, Host allow-list, management-port guard, installer leaves config alone."""
import json
import os
import re
import socket
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def env(tmp_data, monkeypatch):
    monkeypatch.delenv("LAC_PORT", raising=False)
    return tmp_data


def port():
    from lac.config import load_settings
    return load_settings().port


def served_port(monkeypatch, *argv):
    """The port `python -m lac …` hands to uvicorn and to the app (which builds the Host allow-list from it)."""
    import uvicorn
    import lac.__main__ as M
    import lac.config as C
    import lac.web.app as A
    seen = {}

    class Server:
        started = True

        def __init__(self, cfg):
            seen["uvicorn"] = cfg.port

        def run(self, sockets=None):
            seen["bound"] = sockets[0].getsockname()

    monkeypatch.setattr(C, "_settings", None)
    monkeypatch.setattr(uvicorn, "Server", Server)
    app = SimpleNamespace(state=SimpleNamespace(lac=SimpleNamespace(rollbacks=SimpleNamespace(watch=None))))
    monkeypatch.setattr(A, "create_app", lambda s: seen.__setitem__("app", s.port) or app)
    M.main(list(argv))
    assert seen["bound"] == ("127.0.0.1", seen["uvicorn"]) and seen["app"] == seen["uvicorn"]
    assert callable(app.state.lac.rollbacks.watch), "nobody would run the way back when LAC is killed"
    return seen["uvicorn"]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_default_is_18710_on_loopback(env):
    from lac.config import load_settings
    s = load_settings()
    assert (s.host, s.port) == ("127.0.0.1", 18710)


def test_precedence_default_config_env_flag(env, monkeypatch):
    cfg, var, flag = (free_port() for _ in range(3))
    (env / "config.json").write_text(json.dumps({"port": cfg}))
    assert port() == cfg == served_port(monkeypatch)
    monkeypatch.setenv("LAC_PORT", str(var))
    assert port() == var == served_port(monkeypatch, "serve")
    assert served_port(monkeypatch, "serve", "--port", str(flag)) == flag


def test_port_in_use_names_the_port_and_the_way_out(env, monkeypatch):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        n = busy.getsockname()[1]
        with pytest.raises(SystemExit) as e:
            served_port(monkeypatch, "serve", "--port", str(n))
    assert str(n) in str(e.value) and "LAC_PORT=" in str(e.value)


def test_host_header_follows_the_port(env):
    from lac.config import load_settings
    from lac.web.app import create_app
    s = load_settings()
    s.helper_path = "/nonexistent/lac-helper"
    c = TestClient(create_app(s), base_url="http://127.0.0.1:18710")
    for host, code in (("127.0.0.1:18710", 200), ("localhost:18710", 421), ("127.0.0.1:8000", 421), ("evil.example:18710", 421)):
        assert c.get("/api/session", headers={"Host": host}).status_code == code, host


@pytest.mark.parametrize("p,retype", [("22", True), ("8000", True), ("18710", True), ("9999", False)])
def test_blocking_a_management_port_needs_retype(p, retype):
    import lac.core.actions  # noqa: F401 — registers the actions
    from lac.core import registry as R
    from lac.core.executor import LocalExecutor
    a = {"rule": "deny", "direction": "in", "interface": "", "proto": "tcp", "source": "any", "destination": "any", "port": p, "comment": ""}
    g = R.REGISTRY["firewall.rule_add"].guards(a, R.Context(executor=LocalExecutor("/nonexistent/lac-helper")))
    assert bool([x for x in g if x.level == "retype"]) is retype
    if retype:
        assert "LAC 18710" in g[0].message["ko"] and "LAC 18710" in g[0].message["en"]


FAKE_PYTHON = """#!/bin/bash
# offline stand-in: `-m venv DIR` makes a DIR/bin/python that skips pip; everything else is the real interpreter
if [[ "$1 $2" == "-m venv" ]]; then
  mkdir -p "$3/bin"; printf '#!/bin/bash\\n[[ "$1 $2" == "-m pip" ]] && exit 0\\nexec {py} "$@"\\n' > "$3/bin/python"; chmod +x "$3/bin/python"
else exec {py} "$@"; fi
"""


@pytest.mark.parametrize("config", [None, {"allowed_hosts": ["node.example"]}, {"port": 8000}])
def test_installer_never_touches_an_existing_config(tmp_path, config):
    inst, home, fake = tmp_path / "lac-new", tmp_path / "home", tmp_path / "bin"
    for d in (inst, home / ".config/lac", home / ".local/share/lac", fake):
        d.mkdir(parents=True)
    for n in ("install.sh", "run.sh", "requirements.txt", "lac", "scripts"):
        (inst / n).symlink_to(ROOT / n)
    ver = "9.8.7"                                     # not the real version: a number written into install.sh cannot pass
    (inst / "VERSION").write_text(ver + "\n")
    (fake / "python3").write_text(FAKE_PYTHON.replace("{py}", sys.executable))
    (fake / "python3").chmod(0o755)
    cfg, db = home / ".config/lac/config.json", home / ".local/share/lac/lac.db"
    env = {k: v for k, v in os.environ.items() if not k.startswith("LAC_")} | {"HOME": str(home), "PATH": f"{fake}:{os.environ['PATH']}"}

    def install():
        r = subprocess.run(["bash", "./install.sh", "--unsupported-os"], cwd=inst, env=env, capture_output=True, text=True, timeout=120)
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout

    if config is not None:
        cfg.write_text(json.dumps(config))
    out = install()                                   # no data yet: a new install gets no upgrade note
    assert "기존 데이터 발견" not in out and f"http://127.0.0.1:{(config or {}).get('port', 18710)}" in out
    db.write_bytes(b"existing data")
    out = install()
    assert out.count("기존 데이터 발견") == 1
    # both upgrade paths name the version being installed (v1.2.2 still sent v1.1.0 users to 1.2.0)
    lines = [ln for ln in out.splitlines() if "./run.sh update" in ln]
    assert [ln for ln in lines if "v1.1.0 이하" in ln and f"LAC_PORT=18710 ./run.sh update {ver}" in ln]
    assert [ln for ln in lines if "v1.2.0 이상" in ln and f"./run.sh update {ver}" in ln and "LAC_PORT" not in ln]
    assert set(re.findall(r"update (\d+\.\d+\.\d+)", out)) == {ver}
    assert db.read_bytes() == b"existing data"
    assert (json.loads(cfg.read_text()) if cfg.exists() else None) == config


GUIDES = ["README.md", "README.en.md", "SECURITY.md", "TROUBLESHOOTING.md", "CHANGELOG.md", "install.sh", "run.sh",
          *(str(p.relative_to(ROOT)) for d, g in (("docs", "*.md"), ("scripts", "*"), ("lac", "**/*.py"), ("lac/static/js", "**/*.js"))
            for p in sorted((ROOT / d).glob(g)) if p.is_file())]


def test_no_guide_names_a_version_to_update_to():
    """`./run.sh update` without a number installs the latest release from every published version, so a guide never needs one."""
    found = [f"{f}: {m[0]}" for f in GUIDES for m in re.finditer(r"run\.sh update v?\d[\d.]*", (ROOT / f).read_text())]
    assert not found, found


def test_download_commands_name_this_version():
    ver = (ROOT / "VERSION").read_text().strip()
    for f in ("README.md", "README.en.md", "docs/INSTALLATION.md"):
        text = (ROOT / f).read_text()
        assert re.findall(r"^V=(.*)$", text, re.M) == [ver], f
        assert set(re.findall(r"lac-(\d+\.\d+\.\d+)\.tar\.gz: OK|git checkout v(\d+\.\d+\.\d+)|badge/version-(\d+\.\d+\.\d+)", text)) <= {
            (ver, "", ""), ("", ver, ""), ("", "", ver)}, f


STEPS = ["sudo apt update && sudo apt install -y wget python3-venv openssh-client", "mkdir -p ~/lac && cd ~/lac", "V=", "wget lac-$V.tar.gz", "wget SHA256SUMS",
         "sha256sum -c SHA256SUMS && tar xzf lac-$V.tar.gz && cd lac-$V", "./install.sh --with-ansible --service", "sudo bash scripts/setup-privileged.sh",
         "sudo loginctl enable-linger $USER", "./run.sh status"]


@pytest.mark.parametrize("guide", ["README.md", "README.en.md", "docs/INSTALLATION.md"])
def test_every_guide_installs_with_the_same_commands_in_the_same_order(guide):
    text = (ROOT / guide).read_text()
    text = text[text.index("\n## 설치\n" if guide == "README.md" else "\n## Install\n" if guide == "README.en.md" else "\n## 2. "):]
    lines = [re.sub(r"\s+#.*", "", ln).strip() for block in re.findall(r"```bash\n(.*?)```", text, re.S) for ln in block.splitlines()]
    lines = [re.sub(r"^wget \S+/", "wget ", re.sub(r"^V=.*", "V=", ln)) for ln in lines if ln and not ln.startswith("#")]
    assert lines[:len(STEPS)] == STEPS


def test_the_installer_names_the_next_steps_in_that_order():
    text = (ROOT / "install.sh").read_text()
    text = text[text.index("설치 완료."):]
    places = [text.index(x) for x in ("setup-privileged.sh", "enable-linger", "run.sh status", "최초 관리자", "setup-code", "ssh -N -L")]
    assert places == sorted(places)


def test_no_address_with_the_old_name_of_the_repository():
    found = [f for f in subprocess.run(["git", "-C", ROOT, "ls-files"], capture_output=True, text=True).stdout.split("\n") if f and (ROOT / f).is_file()
             and f != "tests/test_port.py" and b"hacknyang-back/linux-administration-center" in (ROOT / f).read_bytes()]
    assert not found, found
