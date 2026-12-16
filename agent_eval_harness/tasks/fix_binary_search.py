"""Fix the off-by-one in binary search."""

from __future__ import annotations

import random

from ..task import Task

PROMPT = (
    "The function below has an off-by-one bug. Return the corrected "
    "full source defining `binary_search(arr: list[int], x: int) -> int`, "
    "returning the index of x or -1 if absent. `arr` is sorted ascending.\n\n"
    "def binary_search(arr, x):\n"
    "    lo, hi = 0, len(arr)\n"
    "    while lo < hi:\n"
    "        mid = (lo + hi) // 2\n"
    "        if arr[mid] == x:\n"
    "            return mid\n"
    "        elif arr[mid] < x:\n"
    "            lo = mid\n"
    "        else:\n"
    "            hi = mid - 1\n"
    "    return -1\n"
)

TESTS = """\
from solution import binary_search

def test_found():
    assert binary_search([1, 3, 5, 7, 9], 5) == 2

def test_first():
    assert binary_search([1, 3, 5, 7, 9], 1) == 0

def test_last():
    assert binary_search([1, 3, 5, 7, 9], 9) == 4

def test_absent_low():
    assert binary_search([1, 3, 5, 7, 9], 0) == -1

def test_absent_high():
    assert binary_search([1, 3, 5, 7, 9], 10) == -1

def test_absent_middle():
    assert binary_search([1, 3, 5, 7, 9], 6) == -1

def test_empty():
    assert binary_search([], 1) == -1

def test_single():
    assert binary_search([4], 4) == 0
    assert binary_search([4], 5) == -1

def test_terminates_large():
    arr = list(range(0, 20000, 2))
    assert binary_search(arr, 19998) == 9999
    assert binary_search(arr, 19999) == -1
"""

REFERENCE = """\
def binary_search(arr, x):
    lo, hi = 0, len(arr) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if arr[mid] == x:
            return mid
        elif arr[mid] < x:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1
"""


def inputs(rng: random.Random) -> list[tuple]:
    cases = []
    for _ in range(400):
        arr = sorted(rng.sample(range(-50, 50), rng.randint(0, 12)))
        x = rng.choice(arr) if arr and rng.random() < 0.6 else rng.randint(-60, 60)
        cases.append((arr, x))
    return cases


TASK = Task(
    id="fix-binary-search",
    title="Fix the off-by-one in binary search",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="binary_search",
    inputs=inputs,
)
