"""Brace-and-semicolon configurations (dhcpd.conf, nginx -T, the output of named-checkconf -p). Stdlib only.

The text can come from a managed server, so the time to read it must grow with its size, not with the square of its size: a pattern
that looks for an end far away ("…}", "…;") from every possible beginning would keep the whole program busy for minutes.

parse(text) -> (nodes, problems): problems is empty when every brace and ';' was where it belongs. A node is (head, children): children is None for a 'head;' statement and a list for
'head { … }'. Quoted strings are kept whole (a '#' or '}' inside them means nothing) and '#' starts a comment."""
from __future__ import annotations

import re

from .models import TooMuch

# (closing quote): "" when a string does not end on its line
_TOKEN = re.compile(r'("(?:\\.|[^"\\\n])*("?))|(#[^\n]*)|([{};])|([^"#{};]+)', re.S)


def parse(text: str) -> tuple[list, list[str]]:
    root: list = []
    stack, head, balanced, problems = [root], [], True, []

    def take() -> str:
        words = "".join(head).strip()
        head.clear()
        return words

    for token in _TOKEN.finditer(text):
        quoted, closed, comment, mark, plain = token.groups("")
        if quoted and not closed:
            problems.append("a quoted string that does not end")
        if comment:
            head.append(" ")
        elif mark == "{":
            kids: list = []
            stack[-1].append((take(), kids))
            stack.append(kids)
        elif mark == ";":
            if words := take():
                stack[-1].append((words, None))
        elif mark == "}":
            if words := take():          # dropped, so the caller must not treat the result as the whole configuration
                problems.append(f"statement without ';': {words}")
            if len(stack) == 1:
                balanced = False
            else:
                stack.pop()
        else:
            head.append(quoted or re.sub(r"\s+", " ", plain))
    if not (balanced and len(stack) == 1 and not "".join(head).strip()):
        problems.insert(0, "unbalanced braces")
    return root, problems


def values(text: str, name: str, before: str = r"(?:^|\s)", ends: str = ";") -> list[str]:
    """The arguments of every statement `name …;`. ends: the characters that end a statement; what ends with another one than ';' is not one."""
    word, out, start = re.compile(rf"{before}{name}\s+(?=\S)"), [], 0
    for end in re.finditer(f"[{ends}]", text):
        if end[0] == ";":
            part = text[start:end.start()]
            if m := word.search(part):
                out.append(part[m.end():].strip())
        start = end.end()
    return out


def spans(mask: str, heads: re.Pattern) -> list[tuple[int, int, int, int]]:
    """(start, end of the match, start of the body, end) of every block whose head begins with a match of `heads`: up to the next '{' if no
    ';' comes first, then to the '}' that belongs to it. A body that never ends goes to the end of the text."""
    marks = [(m.start(), m[0]) for m in re.finditer(r"[{};]", mask)]
    closing, open_ = {}, []
    for at, c in marks:
        if c == "{":
            open_.append(at)
        elif c == "}" and open_:
            closing[open_.pop()] = at
    out, i, after = [], 0, 0
    marks = [x for x in marks if x[1] != "}"]
    for m in heads.finditer(mask):
        if m.start() < after:          # inside the head of the block before
            continue
        while i < len(marks) and marks[i][0] < m.end():
            i += 1
        if i == len(marks):
            break
        at, c = marks[i]
        if c == "{":
            out.append((m.start(), m.end(), at + 1, closing.get(at, len(mask) - 1) + 1))
            after = at + 1
    return out


def bodies(text: str, found: list[tuple[int, int, int, int]]) -> list[str]:
    """The text inside each of these blocks. Blocks lie in each other in a real configuration two or three deep; the sum of thousands of
    them, each inside the one before, would be far more than the text itself."""
    if sum(end - body for _, _, body, end in found) > 8 * len(text) + (1 << 20):
        raise TooMuch("blocks are nested too deeply")
    return [text[body:end - 1] for _, _, body, end in found]
