"""Consolidate duplicated accumulation into one pass."""

from __future__ import annotations

import random
from fractions import Fraction

from ..task import Task

PROMPT = (
    "Two modules duplicate the same accumulation loop:\n\n"
    "# module_a.py\n"
    "def total_price(items):\n"
    "    total = 0.0\n"
    "    for it in items:\n"
    '        total += it["price"] * it["qty"]\n'
    "    return round(total, 2)\n\n"
    "# module_b.py\n"
    "def total_weight(items):\n"
    "    total = 0.0\n"
    "    for it in items:\n"
    '        total += it["weight"] * it["qty"]\n'
    "    return round(total, 2)\n\n"
    "Write ONE module exposing `summarize_order(items) -> dict` that "
    'returns {"total_price": ..., "total_weight": ..., "line_count": ...}. '
    "Accumulate both totals in a single pass over items (exactly one "
    "`for` loop). Round money and weight to 2 decimals."
)

TESTS = """\
import inspect
from solution import summarize_order

def test_totals():
    items = [
        {"price": 10.0, "weight": 2.0, "qty": 3},
        {"price": 4.5, "weight": 1.0, "qty": 2},
    ]
    out = summarize_order(items)
    assert out["total_price"] == 39.0
    assert out["total_weight"] == 8.0
    assert out["line_count"] == 2

def test_empty():
    out = summarize_order([])
    assert out == {"total_price": 0.0, "total_weight": 0.0, "line_count": 0}

def test_rounding():
    items = [{"price": 0.1, "weight": 0.2, "qty": 3}]
    out = summarize_order(items)
    assert out["total_price"] == 0.3
    assert out["total_weight"] == 0.6

def test_single_pass():
    src = inspect.getsource(summarize_order)
    assert src.count("for ") == 1, "must accumulate in a single pass"
"""

REFERENCE = """\
def summarize_order(items):
    total_price = 0.0
    total_weight = 0.0
    for it in items:
        qty = it["qty"]
        total_price += it["price"] * qty
        total_weight += it["weight"] * qty
    return {
        "total_price": round(total_price, 2),
        "total_weight": round(total_weight, 2),
        "line_count": len(items),
    }
"""


def inputs(rng: random.Random) -> list[tuple]:
    """Orders whose exact totals never sit on a half cent, so every correct rounding agrees."""
    cases: list[tuple] = []
    while len(cases) < 200:
        items = [
            {"price": rng.randint(0, 99999) / 1000, "weight": rng.randint(0, 99999) / 1000, "qty": rng.randint(1, 9)}
            for _ in range(rng.randint(0, 6))
        ]
        totals = [sum(Fraction(str(it[f])) * it["qty"] for it in items) for f in ("price", "weight")]
        if all((t * 100) % 1 != Fraction(1, 2) for t in totals):
            cases.append((items,))
    return cases


TASK = Task(
    id="consolidate-order-module",
    title="Consolidate duplicated accumulation into one pass",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="summarize_order",
    inputs=inputs,
)
