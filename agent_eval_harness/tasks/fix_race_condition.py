"""Fix the lost-update race in Counter."""

from __future__ import annotations

import random

from ..task import Task

PROMPT = (
    "This counter loses updates under threads because the read and the "
    "write are separate steps:\n\n"
    "class Counter:\n"
    "    def __init__(self):\n"
    "        self.value = 0\n"
    "    def increment(self):\n"
    "        current = self.value\n"
    "        self.value = current + 1\n\n"
    "Return the corrected full source defining `class Counter` with "
    "`__init__` (value starts at 0) and a thread-safe `increment`. "
    "8 threads x 500 increments must always total 4000."
)

TESTS = """\
import threading
from solution import Counter

def test_sequential():
    c = Counter()
    c.increment()
    c.increment()
    assert c.value == 2

def test_initial_value():
    assert Counter().value == 0

def test_concurrent_no_lost_updates():
    c = Counter()
    def worker():
        for _ in range(500):
            c.increment()
    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert c.value == 4000
"""

REFERENCE = """\
import threading


class Counter:
    def __init__(self):
        self.value = 0
        self._lock = threading.Lock()

    def increment(self):
        with self._lock:
            self.value += 1
"""


def inputs(rng: random.Random) -> list[tuple]:
    """(threads, increments per thread). The sandbox yields the GIL between every opcode of the solution."""
    return [(2, 100), (3, 60), (4, 50), (6, 30), (8, 25)]


TASK = Task(
    id="fix-race-condition",
    title="Fix the lost-update race in Counter",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="Counter",
    inputs=inputs,
    observe="counter",
)
