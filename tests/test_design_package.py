"""hacknyang-design-system package: in sync with lac/static/hn, product-neutral, no colour literals in shared CSS, rule boundaries."""
import re, shutil, subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "packages/hacknyang-design-system"
SRC = ROOT / "lac/static/hn"


def test_package_in_sync():
    r = subprocess.run(["python3", str(ROOT / "scripts/build_design_package.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_no_colour_literals_in_shared_components():
    for f in ("hn-components.css", "hn-gauge.css"):
        txt = re.sub(r"/\*.*?\*/", "", (SRC / f).read_text(), flags=re.S)
        assert not re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", txt), f"{f}: colours belong in tokens/brand files"


def test_package_is_product_neutral():
    for p in list((PKG / "css").glob("*.css")) + list((PKG / "js").glob("*.js")) + list((PKG / "examples").glob("*.html")):
        if p.name == "lac.css":
            continue
        txt = p.read_text()
        assert not re.search(r"""(?:href|src)=["']?/|url\(\s*["']?/|fetch\(|XMLHttpRequest|lac/static""", txt), f"{p}: no root-relative asset or API dependency"
        assert "prompt-64" not in txt and "prompt-176" not in txt, f"{p}: the LAC mascot is not part of the shared package"
    assert not list(PKG.rglob("*.png")) and not list(PKG.rglob("*.woff2")), "images/fonts are not duplicated in git (tarball adds fonts)"
    assert (PKG / "css/brands/_template.css").read_text().count("TODO") >= 1


def test_state_colours_not_overridden_by_brand():
    for f in (SRC / "brands").glob("*.css"):
        assert not re.search(r"--hn-(ok|warn|err)\b", f.read_text().split("*/", 1)[-1]), f"{f.name}: brand files must not redefine state colours"


def test_helper_untouched_by_design_work():
    # design work is static-only: core/helper contract files must not mention the design layer
    for f in ("lac/core", "lac/helper"):
        for p in (ROOT / f).rglob("*.py"):
            assert "hn-gauge" not in p.read_text() and "hacknyang-design-system" not in p.read_text()


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_usage_rule_boundaries_node():
    js = """import {usageState,sustained} from '%s';
const c=[[0,'ok'],[74.99,'ok'],[75,'warn'],[89.99,'warn'],[90,'crit'],[100,'crit'],[NaN,'unknown']];
for (const [v,e] of c) if (usageState(v)!==e) { console.error('FAIL',v); process.exit(1); }
if (usageState(sustained([...Array(14).fill(10),99]))!=='ok') process.exit(2);
if (usageState(sustained(Array(15).fill(92)))!=='crit') process.exit(3);""" % (PKG / "js/hn-gauge.js")
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
