"""Brace-and-semicolon configurations (dhcpd.conf, the output of named-checkconf -p) as a tree. Stdlib only.

parse(text) -> (nodes, problems): problems is empty when every brace and ';' was where it belongs. A node is (head, children): children is None for a 'head;' statement and a list for
'head { … }'. Quoted strings are kept whole (a '#' or '}' inside them means nothing) and '#' starts a comment."""
from __future__ import annotations

import re

_TOKEN = re.compile(r'("(?:\\.|[^"\\\n])*")|(#[^\n]*)|([{};])|([^"#{};]+)|(.)', re.S)


def parse(text: str) -> tuple[list, list[str]]:
    root: list = []
    stack, head, balanced, problems = [root], [], True, []

    def take() -> str:
        words = "".join(head).strip()
        head.clear()
        return words

    for quoted, comment, mark, plain, other in _TOKEN.findall(text):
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
            head.append(quoted or re.sub(r"\s+", " ", plain) or other)
    if not (balanced and len(stack) == 1 and not "".join(head).strip()):
        problems.insert(0, "unbalanced braces")
    return root, problems
