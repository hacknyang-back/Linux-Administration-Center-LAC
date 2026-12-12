#!/usr/bin/env python3
"""Build packages/hacknyang-design-system/ from the files LAC actually runs (lac/static/hn), so the package can never drift.

  python3 scripts/build_design_package.py            write / refresh the generated files
  python3 scripts/build_design_package.py --check    exit 1 if the package differs from what would be generated (used by tests)
  python3 scripts/build_design_package.py --tarball  also write dist/hacknyang-design-system-<version>.tar.gz (+ .sha256), fonts included

Generated: VERSION, css/*, js/*, examples/*, SHA256SUMS.  Hand-written (never overwritten): README.md, INTEGRATION.md, LICENSES.md, fonts/README.md.
The LAC mascot (Prompt) is NOT copied: it is LAC's official asset. Examples use a neutral placeholder.
Stdlib only. No network, no Juice."""
from __future__ import annotations
import hashlib, re, sys, tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "lac/static/hn"
REF = ROOT / "docs/design-system/reference"
PKG = ROOT / "packages/hacknyang-design-system"
FONTS = ROOT / "lac/static/vendor/fonts"
VERSION = "1.0.0"
PLACEHOLDER = "data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw=="

FONT_CSS = f"""/* HackNyang Admin Design System v{VERSION} — font declarations. Paths are relative to this file: copy the fonts/ folder next to css/ (see fonts/README.md).
   Pretendard Variable and JetBrains Mono are SIL OFL 1.1 (LICENSES.md). Self-hosted on purpose: no CDN, works offline and under a strict CSP. */
@font-face {{ font-family: "Pretendard Variable"; src: url(../fonts/PretendardVariable.woff2) format("woff2-variations"); font-weight: 45 920; font-display: swap; }}
@font-face {{ font-family: "JetBrains Mono"; src: url(../fonts/JetBrainsMono-Regular.woff2) format("woff2"); font-weight: 400; font-display: swap; }}
@font-face {{ font-family: "JetBrains Mono"; src: url(../fonts/JetBrainsMono-SemiBold.woff2) format("woff2"); font-weight: 600; font-display: swap; }}
"""

NEUTRAL_BRAND_JS = """function brand() {   // neutral template <-> the LAC accent (colour only: the package ships no official mascot)
  const l = document.getElementById('brand'), neutral = l.getAttribute('href').endsWith('_template.css');
  l.setAttribute('href', '../css/brands/' + (neutral ? 'lac.css' : '_template.css'));
  document.getElementById('wordmark').innerHTML = neutral ? '<span>HackNyang</span><b>LAC (colour demo)</b>' : '<span>HackNyang</span><b>Product</b>';
}
"""


def example(name: str) -> str:
    s = (REF / name).read_text()
    s = s.replace("../../../lac/static/hn/brands/lac.css", "../css/brands/_template.css")
    for f in ("hn-tokens.css", "hn-components.css", "hn-gauge.css"):
        s = s.replace(f"../../../lac/static/hn/{f}", f"../css/{f}")
    s = s.replace("../../../lac/static/hn/hn-theme.js", "../js/hn-theme.js")
    s = s.replace("../../../lac/static/vendor/fonts/", "../fonts/")
    s = s.replace("../../../lac/static/img/prompt-64.png", PLACEHOLDER).replace("../../../lac/static/img/prompt-96.png", PLACEHOLDER)
    s = re.sub(r'class="hn-mascot"', 'class="hn-mascot placeholder"', s)
    s = s.replace("<b>LAC</b>", "<b>Product</b>")
    a = s.index("function brand() {"); b = s.index("</script>", a)
    s = s[:a] + NEUTRAL_BRAND_JS + s[b:]
    s = s.replace("Built ONLY from lac/static/hn/*.css (tokens + brand + components).", f"Built ONLY from the hacknyang-design-system v{VERSION} css/ + js/ files (neutral brand template, placeholder mascot).")
    s = s.replace("brand (LAC / neutral template)", "brand (neutral template / LAC accent colour demo)")
    assert "lac/static" not in s, name
    return s


def generated() -> dict[str, bytes]:
    out: dict[str, bytes] = {"VERSION": (VERSION + "\n").encode()}
    for f in ("hn-tokens.css", "hn-components.css", "hn-gauge.css"):
        out[f"css/{f}"] = (SRC / f).read_bytes()
    out["css/hn-fonts.css"] = FONT_CSS.encode()
    for f in ("_template.css", "lac.css"):
        out[f"css/brands/{f}"] = (SRC / "brands" / f).read_bytes()
    for f in ("hn-gauge.js", "hn-theme.js"):
        out[f"js/{f}"] = (SRC / f).read_bytes()
    for f in ("dashboard.html", "files.html"):
        out[f"examples/{f}"] = example(f).encode()
    sums = "".join(f"{hashlib.sha256(v).hexdigest()}  {k}\n" for k, v in sorted(out.items()))
    out["SHA256SUMS"] = sums.encode()
    return out


def main() -> int:
    check, tar = "--check" in sys.argv, "--tarball" in sys.argv
    gen = generated()
    bad = []
    for rel, data in gen.items():
        p = PKG / rel
        if check:
            if not p.exists() or p.read_bytes() != data:
                bad.append(rel)
        else:
            p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
    if check:
        if bad:
            print("package out of date (run scripts/build_design_package.py):", *bad, sep="\n  "); return 1
        print(f"package in sync with lac/static/hn ({len(gen)} generated files)"); return 0
    print(f"wrote {len(gen)} files to {PKG.relative_to(ROOT)}")
    if tar:
        dist = ROOT / "dist"; dist.mkdir(exist_ok=True)
        name = f"hacknyang-design-system-{VERSION}"; tp = dist / f"{name}.tar.gz"
        with tarfile.open(tp, "w:gz") as t:
            for p in sorted(PKG.rglob("*")):
                if p.is_file():
                    ti = t.gettarinfo(str(p), f"{name}/{p.relative_to(PKG)}"); ti.uid = ti.gid = 0; ti.uname = ti.gname = ""; ti.mtime = 0
                    with p.open("rb") as fh: t.addfile(ti, fh)
            for f in sorted(FONTS.iterdir()):
                if f.is_file():
                    ti = t.gettarinfo(str(f), f"{name}/fonts/{f.name}"); ti.uid = ti.gid = 0; ti.uname = ti.gname = ""; ti.mtime = 0
                    with f.open("rb") as fh: t.addfile(ti, fh)
        (dist / f"{name}.tar.gz.sha256").write_text(f"{hashlib.sha256(tp.read_bytes()).hexdigest()}  {tp.name}\n")
        print(f"tarball {tp.relative_to(ROOT)} ({tp.stat().st_size // 1024} KB, fonts included) + .sha256")
    return 0


if __name__ == "__main__":
    sys.exit(main())
