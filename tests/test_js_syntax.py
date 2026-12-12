"""Every SPA module must parse as an ES module (the browser loads them with type=module). `node --check FILE.js` parses
a .js file as CommonJS and misses some errors, so the source goes through stdin with --input-type=module."""
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parents[1] / "lac" / "static" / "js"


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_every_module_parses():
    bad = []
    for f in sorted(JS.rglob("*.js")):
        r = subprocess.run(["node", "--input-type=module", "--check"], input=f.read_bytes(), capture_output=True, timeout=30)
        if r.returncode:
            bad.append(f"{f.relative_to(JS)}: {r.stderr.decode(errors='replace').splitlines()[:3]}")
    assert not bad, bad
