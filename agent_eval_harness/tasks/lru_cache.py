"""LRU cache with O(1) operations."""

from __future__ import annotations

import random

from ..task import Task

PROMPT = (
    "Implement `class LRUCache` with `__init__(self, capacity: int)`, "
    "`get(self, key: int) -> int`, and `put(self, key: int, value: int) -> None`. "
    "get returns -1 on miss. put evicts the least recently used entry when "
    "over capacity. Both operations must be O(1) amortized; do not use "
    "functools.lru_cache."
)

TESTS = """\
from solution import LRUCache

def test_basic():
    c = LRUCache(2)
    c.put(1, 1)
    c.put(2, 2)
    assert c.get(1) == 1
    c.put(3, 3)
    assert c.get(2) == -1
    c.put(4, 4)
    assert c.get(1) == -1
    assert c.get(3) == 3
    assert c.get(4) == 4

def test_update_refreshes():
    c = LRUCache(2)
    c.put(1, 1)
    c.put(2, 2)
    c.put(1, 10)
    c.put(3, 3)
    assert c.get(2) == -1
    assert c.get(1) == 10

def test_capacity_one():
    c = LRUCache(1)
    c.put(1, 1)
    c.put(2, 2)
    assert c.get(1) == -1
    assert c.get(2) == 2

def test_miss():
    c = LRUCache(3)
    assert c.get(99) == -1

def test_no_functools():
    import inspect
    src = inspect.getsource(LRUCache)
    assert "lru_cache" not in src
"""

REFERENCE = """\
from collections import OrderedDict


class LRUCache:
    def __init__(self, capacity: int):
        self.capacity = capacity
        self._d = OrderedDict()

    def get(self, key: int) -> int:
        if key not in self._d:
            return -1
        self._d.move_to_end(key)
        return self._d[key]

    def put(self, key: int, value: int) -> None:
        if key in self._d:
            self._d.move_to_end(key)
        self._d[key] = value
        if len(self._d) > self.capacity:
            self._d.popitem(last=False)
"""


def inputs(rng: random.Random) -> list[tuple]:
    """(capacity, operations); the observed value is every get's result, in order."""
    cases = []
    for _ in range(300):
        ops: list[tuple] = []
        for _ in range(rng.randint(1, 40)):
            key = rng.randint(0, 7)
            ops.append(("put", key, rng.randint(-100, 100)) if rng.random() < 0.5 else ("get", key))
        cases.append((rng.randint(1, 5), ops))
    return cases


TASK = Task(
    id="lru-cache",
    title="LRU cache with O(1) operations",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="LRUCache",
    inputs=inputs,
    observe="lru",
)
