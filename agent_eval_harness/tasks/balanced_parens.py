"""Balanced delimiters ignoring string literals."""

from __future__ import annotations

import random

from ..task import Task

PROMPT = (
    "Write `is_balanced(src: str) -> bool` returning True iff every "
    "opening bracket ({[( is matched by the correct closing bracket "
    ")]}, ignoring brackets inside single-quoted, double-quoted, and "
    "triple-quoted string literals. Handle escaped quotes (\\\\' and "
    '\\\\") inside strings. A # starts a line comment: ignore the rest '
    "of the line unless inside a string."
)

TESTS = '''\
from solution import is_balanced

def test_simple():
    assert is_balanced("([]{})")
    assert not is_balanced("([)]")

def test_strings_ignored():
    assert is_balanced('x = "("')
    assert is_balanced("y = ']'")

def test_escaped_quotes():
    assert is_balanced('s = "a\\\\"(" + ")"')

def test_triple_quoted():
    assert is_balanced('s = """([{"'') + ""')

def test_comment():
    assert is_balanced("x = 1  # )")
    assert not is_balanced("x = (1  # )")

def test_empty():
    assert is_balanced("")
'''

REFERENCE = """\
def is_balanced(src: str) -> bool:
    pairs = {")": "(", "]": "[", "}": "{"}
    opening = set("([{")
    stack = []
    i, n = 0, len(src)
    triple_single = "'" * 3
    triple_double = '"' * 3
    while i < n:
        if src.startswith(triple_single, i) or src.startswith(triple_double, i):
            q = src[i:i + 3]
            i += 3
            while i < n and not src.startswith(q, i):
                if src[i] == "\\\\":
                    i += 1
                i += 1
            i += 3
            continue
        ch = src[i]
        if ch in ("'", '"'):
            i += 1
            while i < n and src[i] != ch:
                if src[i] == "\\\\":
                    i += 1
                i += 1
            i += 1
            continue
        if ch == "#":
            while i < n and src[i] != "\\n":
                i += 1
            continue
        if ch in opening:
            stack.append(ch)
        elif ch in pairs:
            if not stack or stack.pop() != pairs[ch]:
                return False
        i += 1
    return not stack
"""


_CLOSE = {"(": ")", "[": "]", "{": "}"}


def inputs(rng: random.Random) -> list[tuple]:
    """Source made of brackets, complete string literals and line comments, space separated.

    Strings never contain a newline or a stray backslash, and every literal is
    closed, so the spec decides every case.
    """
    return [(_source(rng),) for _ in range(300)]


def _source(rng: random.Random) -> str:
    parts: list[str] = []
    open_: list[str] = []
    for _ in range(rng.randint(0, 14)):
        r = rng.random()
        if r < 0.25:
            open_.append(rng.choice("([{"))
            parts.append(open_[-1])
        elif r < 0.45 and open_:
            parts.append(_CLOSE[open_.pop()])
        elif r < 0.6:
            parts.append(rng.choice(["x", "=", "1", "+", "\n", ","]))
        elif r < 0.78:
            parts.append(_quoted(rng))
        elif r < 0.86:
            parts.append(_triple(rng))
        else:
            parts.append("# " + "".join(rng.choice("()[]{}'\"# x") for _ in range(rng.randint(0, 6))) + "\n")
    parts += [_CLOSE[o] for o in reversed(open_)]
    brackets = [i for i, p in enumerate(parts) if p in "()[]{}" and p]
    if brackets and rng.random() < 0.4:
        i = rng.choice(brackets)
        parts[i] = rng.choice(["(", ")", "[", "]", "{", "}", ""])
    return " ".join(parts)


def _quoted(rng: random.Random) -> str:
    q = rng.choice("'\"")
    other = '"' if q == "'" else "'"
    pieces = [rng.choice(["(", ")", "]", "{", "#", other, " ", "a", "\\" + q]) for _ in range(rng.randint(0, 6))]
    return q + "".join(pieces) + q


def _triple(rng: random.Random) -> str:
    q = rng.choice("'\"")
    other = '"' if q == "'" else "'"
    pieces = [rng.choice(["(", ")", "[", "}", "#", other, "\n", " ", "b"]) for _ in range(rng.randint(0, 8))]
    return q * 3 + "".join(pieces) + q * 3


TASK = Task(
    id="balanced-parens",
    title="Balanced delimiters ignoring string literals",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="is_balanced",
    inputs=inputs,
)
