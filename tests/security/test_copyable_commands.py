"""LAC shows the same step as a command to copy into a terminal. A file may be called `a'$(x) b`: a name in such a command must stay a name."""
import json
import shlex
import shutil

import pytest

from lac.core import registry as R

from test_ui_scripts import node

ALL = R.load_all()
NAME = "a'$(x) b;c"
PATH = f"/srv/{NAME}"
# parameters that take a path or free text, besides those of kind "path"
FREE = {"path", "paths", "sources", "source", "dest", "dest_dir", "target", "mountpoint", "home", "root", "chroot", "war", "image", "archive", "save_to",
        "baseline", "directory", "command", "document_root", "docroot"}


def live(line):
    """Would a shell run the `$(x)` of the name in this line? True when it stands outside single quotes, or a quote is not closed."""
    try:
        shlex.split(line, comments=True)
    except ValueError:
        return True
    i, quote = 0, ""
    while i < len(line):
        c = line[i]
        if quote:
            quote = "" if c == quote and not (quote == '"' and line[i - 1] == "\\") else quote
        elif c == "#" and (i == 0 or line[i - 1].isspace()):
            i = line.find("\n", i)                    # a comment: nothing in the rest of this line runs
            if i < 0:
                return False
        elif c in "'\"":
            quote = c
        elif c == "\\":
            i += 1
        if line.startswith("$(x)", i) and quote != "'":
            return True
        i += 1
    return False


def example(p):
    if p.kind == "path" or p.name in FREE:
        return [PATH] if p.kind == "list" else PATH
    if p.kind == "list":
        return ["one"]
    if p.kind == "bool":
        return True
    if p.kind == "choice":
        return p.default or (p.choices or ["x"])[0]
    if p.kind == "int":
        return 6
    return "2" if p.default is None else p.default


ACTIONS = [a.id for a in ALL.values() if a.cli and any(p.kind == "path" or p.name in FREE for p in a.params)]


@pytest.mark.parametrize("aid", ACTIONS)
def test_names_in_commands_to_copy_are_quoted(aid):
    a = R.get(aid)
    args = {p.name: example(p) for p in a.params}
    lines = a.cli(args)
    if any("$(x)" in ln for ln in lines):
        assert not [ln for ln in lines if live(ln)]


def test_the_check_above_sees_the_difference():
    assert live(f"cat {PATH}") and live(f"echo '{PATH}' > x") and live(f'cat "{PATH}"') and not live(f"cat {shlex.quote(PATH)}")
    assert not live(f"sudoedit x   # {PATH}")


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_the_browser_quotes_like_python():
    names = ["/etc/hosts", "a b", "a'b", "$(x)", "", "-n", "한글", "a;b", "a\nb", "x=1", "~", "*", "a\\b"]
    got = node(f"const {{ shq }} = await import(JS + '/ui.js'); console.log(JSON.stringify({json.dumps(names)}.map(shq)));".replace("const {", "await import(DOM); const {", 1))
    assert [shlex.split(x) for x in got] == [[n] for n in names] and got[0] == "/etc/hosts"


def test_pages_show_quoted_commands():
    """logs: the journalctl line and `tail` of a log file; editor: the lines after saving."""
    import re
    from pathlib import Path
    js = Path(__file__).resolve().parents[2] / "lac/static/js"
    for f in ("editor.js", "pages/logs.js", "pages/backup.js", "pages/integrity.js", "pages/encryption.js"):
        assert not re.findall(r"`(?:cat|ls|tail|sha\d+sum|gpg|tar)\b[^`]*\$\{(?!shq\()[^}]*path", (js / f).read_text()), f
    assert "d.command.map(shq)" in (js / "pages/logs.js").read_text()


@pytest.mark.parametrize("aid, args", [
    ("sysctl.set", {"key": "kernel.core_pattern", "value": "it's $(x)", "persist": True}),
    ("ssh.setting_set", {"key": "Banner", "value": "it's $(x)"})])
def test_free_values_in_commands_to_copy_are_quoted(aid, args):
    """These two take a value that is no path and no name, so the scan above does not reach them."""
    lines = R.get(aid).cli(args)
    assert any("$(x)" in ln for ln in lines) and not [ln for ln in lines if live(ln)]


def test_the_share_to_type_by_hand_is_shown_as_comment_lines():
    """The block belongs into an editor. Pasted into a shell, a line of it must not run."""
    a = R.get("samba.share_add")
    lines = "\n".join(a.cli({**{p.name: example(p) for p in a.params}, "name": "docs"})).splitlines()
    assert [ln for ln in lines if "path = " in ln] and all(ln.startswith("#") for ln in lines if " = " in ln)
