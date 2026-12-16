"""CSV column summarizer."""

from __future__ import annotations

import random

from ..task import Task

PROMPT = (
    "Write `summarize_csv(path: str) -> dict` that reads a CSV file with a "
    'header row and returns {column: {"count": n, "nulls": m, '
    '"unique": u, "mean": f or None}}. count is non-null values, nulls '
    "is empty-string count, unique is distinct non-null values, mean is the "
    "float mean for columns where every non-null value parses as float, "
    "else None. Use only the standard library."
)

TESTS = """\
import csv
from solution import summarize_csv

def _write(tmp_path, rows):
    p = tmp_path / "d.csv"
    with open(p, "w", newline="") as f:
        csv.writer(f).writerows(rows)
    return str(p)

def test_mixed(tmp_path):
    p = _write(tmp_path, [
        ["name", "age", "city"],
        ["a", "30", "x"],
        ["b", "", "y"],
        ["a", "40", "x"],
    ])
    out = summarize_csv(p)
    assert out["name"] == {"count": 3, "nulls": 0, "unique": 2, "mean": None}
    assert out["age"] == {"count": 2, "nulls": 1, "unique": 2, "mean": 35.0}
    assert out["city"]["unique"] == 2

def test_all_null_column(tmp_path):
    p = _write(tmp_path, [["a"], [""], [""]])
    out = summarize_csv(p)
    assert out["a"]["count"] == 0
    assert out["a"]["mean"] is None
"""

REFERENCE = """\
import csv


def summarize_csv(path: str) -> dict:
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames or []
        vals = {c: [] for c in cols}
        nulls = {c: 0 for c in cols}
        for row in reader:
            for c in cols:
                v = row.get(c, "")
                if v == "":
                    nulls[c] += 1
                else:
                    vals[c].append(v)
    out = {}
    for c in cols:
        non_null = vals[c]
        mean = None
        if non_null:
            try:
                nums = [float(v) for v in non_null]
                mean = sum(nums) / len(nums)
            except ValueError:
                mean = None
        out[c] = {
            "count": len(non_null),
            "nulls": nulls[c],
            "unique": len(set(non_null)),
            "mean": mean,
        }
    return out
"""


def inputs(rng: random.Random) -> list[tuple]:
    """CSV rows, header first. Cells are ints, one-decimal numbers, words, or empty."""
    cases = []
    for _ in range(150):
        kinds = [rng.choice(["int", "decimal", "word", "mixed"]) for _ in range(rng.randint(1, 4))]
        rows = [[f"c{i}" for i in range(len(kinds))]]
        for _ in range(rng.randint(0, 8)):
            rows.append(["" if rng.random() < 0.2 else _cell(rng, k) for k in kinds])
        cases.append((rows,))
    return cases


def _cell(rng: random.Random, kind: str) -> str:
    if kind == "mixed":
        kind = rng.choice(["int", "decimal", "word"])
    if kind == "int":
        return str(rng.randint(-50, 50))
    if kind == "decimal":
        return f"{rng.randint(-500, 500) / 10:.1f}"
    return rng.choice(["a", "b", "x", "yes", "no", "N/A", "one"])


TASK = Task(
    id="csv-summary",
    title="CSV column summarizer",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="summarize_csv",
    inputs=inputs,
    observe="csv",
)
