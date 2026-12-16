"""Fix the bug the traceback blames on the wrong function."""

from __future__ import annotations

import random

from ..task import Task

PROMPT = (
    "The traceback below blames `_chunks`, but the real defect is "
    "elsewhere. Return the corrected full source.\n\n"
    "def _chunks(data, n):\n"
    "    return [data[i:i + n] for i in range(0, len(data), n)]\n\n"
    "def batch_process(records, batch_size):\n"
    '    """Split records into batches and return per-batch checksums."""\n'
    "    results = []\n"
    "    for chunk in _chunks(records, batch_size):\n"
    '        checksum = sum(r["value"] for r in chunk) % 1000\n'
    "        results.append(checksum)\n"
    "    return results\n\n"
    "Traceback (most recent call last):\n"
    '  File "app.py", line 12, in <module>\n'
    "    batch_process(records, 0)\n"
    '  File "app.py", line 8, in batch_process\n'
    "    for chunk in _chunks(records, batch_size):\n"
    '  File "app.py", line 2, in _chunks\n'
    "    return [data[i:i + n] for i in range(0, len(data), n)]\n"
    "ValueError: range() arg 3 must not be zero\n\n"
    "Fix the defect at the right layer: validate at the public API "
    "boundary and raise a clear ValueError naming batch_size."
)

TESTS = """\
import pytest
from solution import batch_process

def test_batches():
    recs = [{"value": i} for i in range(10)]
    assert batch_process(recs, 3) == [3, 12, 21, 9]

def test_single_batch():
    recs = [{"value": 5}, {"value": 7}]
    assert batch_process(recs, 10) == [12]

def test_empty():
    assert batch_process([], 3) == []

def test_zero_batch_size_rejected():
    with pytest.raises(ValueError, match="batch_size"):
        batch_process([{"value": 1}], 0)

def test_negative_batch_size_rejected():
    with pytest.raises(ValueError, match="batch_size"):
        batch_process([{"value": 1}], -1)
"""

REFERENCE = '''\
def _chunks(data, n):
    return [data[i:i + n] for i in range(0, len(data), n)]


def batch_process(records, batch_size):
    """Split records into batches and return per-batch checksums."""
    if not isinstance(batch_size, int) or isinstance(batch_size, bool) or batch_size <= 0:
        raise ValueError(f"batch_size must be a positive int, got {batch_size!r}")
    results = []
    for chunk in _chunks(records, batch_size):
        checksum = sum(r["value"] for r in chunk) % 1000
        results.append(checksum)
    return results
'''


def inputs(rng: random.Random) -> list[tuple]:
    cases = []
    for _ in range(200):
        records = [{"value": rng.randint(-1000, 1000)} for _ in range(rng.randint(0, 15))]
        cases.append((records, rng.randint(-4, 8)))
    return cases


TASK = Task(
    id="fix-misleading-traceback",
    title="Fix the bug the traceback blames on the wrong function",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="batch_process",
    inputs=inputs,
)
