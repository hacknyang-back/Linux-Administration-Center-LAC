"""Small builders shared by action modules."""
from __future__ import annotations

import re
import unicodedata

from .. import validators as V
from ..registry import Check, T


def config_path(v: str, field: str = "path") -> str:
    """A path that is written into a configuration file. Every program has its own rules there (nginx ends a value at a space, a TAB or
    ';' and reads {} and $; exports(5) splits at every blank and reads \\, # and quotes; Apache expands * ? [ ] and ${}; Samba replaces %U
    and joins lines at a final \\), and a folder can be made and named by anybody who may write next to it. So only what means nothing to
    any of them is taken: letters of every language, digits and . _ - + @ : , = ~"""
    v = V.abs_path(v, field)
    bad = sorted({c for c in v if not (c.isalnum() or c in "/._-+@:,=~" or unicodedata.category(c) in ("Mn", "Mc"))})
    if bad:
        shown = " ".join("space" if c == " " else c if c.isprintable() else f"U+{ord(c):04X}" for c in bad[:5])
        raise V.ValidationError(field, f"the name has characters that mean something else in a configuration file ({shown}): "
                                       "use letters, digits and . _ - + @ : , = ~ only")
    return v


def check_rc(desc: dict, argv: list[str], ok: bool = True, privileged: bool = False) -> Check:
    return Check(desc, argv, (lambda r: r.returncode == 0) if ok else (lambda r: r.returncode != 0),
                 privileged=privileged)


def check_contains(desc: dict, argv: list[str], needle: str, present: bool = True,
                   privileged: bool = False, word: bool = False) -> Check:
    def expect(r):
        if word:
            found = re.search(rf"(^|[\s,:]){re.escape(needle)}($|[\s,:])", r.stdout) is not None
        else:
            found = needle in r.stdout
        return r.returncode == 0 and found == present if present else found == present
    return Check(desc, argv, expect, privileged=privileged)


def check_regex(desc: dict, argv: list[str], pattern: str, privileged: bool = False) -> Check:
    return Check(desc, argv, lambda r: r.returncode == 0 and re.search(pattern, r.stdout, re.M) is not None,
                 privileged=privileged)


def exists_check(path: str) -> Check:
    return check_rc(T(f"{path} exists", f"{path} 존재 확인"), ["stat", "-c", "%A %U:%G %s %n", path])


def absent_check(path: str) -> Check:
    return check_rc(T(f"{path} no longer exists", f"{path} 삭제 확인"), ["stat", path], ok=False)


def csv_names(values: list[str], validator, field: str) -> list[str]:
    out = []
    for v in values or []:
        v = validator(v, field)
        if v not in out:
            out.append(v)
    return out
