"""What Ethereum transactions really cost. From github.com/pdj555/ethereum-blocks."""

from __future__ import annotations

import random
from typing import Any

from ..task import Task

PROMPT = (
    "Write `fees_paid(transactions: list[dict]) -> int`, the total fee, in wei, that "
    'a list of Ethereum transactions paid. Each has "gas_limit", the most gas it '
    'was allowed to use, "gas_used", the gas it did use, and "gas_price", the wei '
    "it paid for each unit of gas it used. Gas that is allowed but not used costs "
    "nothing. Every wei counts. Use only the standard library."
)

TESTS = """\
from solution import fees_paid

def _transfer(gas_price):
    return {"gas_limit": 21000, "gas_used": 21000, "gas_price": gas_price}

def test_one_transfer():
    assert fees_paid([_transfer(30_000_000_000)]) == 630_000_000_000_000

def test_two_transfers():
    assert fees_paid([_transfer(10), _transfer(25)]) == 735_000

def test_no_transactions():
    assert fees_paid([]) == 0
"""

REFERENCE = """\
def fees_paid(transactions: list[dict]) -> int:
    return sum(t["gas_used"] * t["gas_price"] for t in transactions)
"""


def inputs(rng: random.Random) -> list[tuple]:
    """Up to 6 transactions: plain transfers, and contract calls that use part of their limit."""
    cases = []
    for _ in range(300):
        transactions = []
        for _ in range(rng.randint(0, 6)):
            limit = used = 21000
            if rng.random() < 0.6:
                limit = rng.randint(50_000, 500_000)
                used = rng.randint(limit // 3, limit)
            transactions.append({"gas_limit": limit, "gas_used": used, "gas_price": rng.randint(1, 200) * 10**9})
        cases.append((transactions,))
    return cases


def exact(args: tuple, want: Any, got: Any) -> bool:
    """To the wei. A float counts if its value is exactly right."""
    if isinstance(got, dict) and got.keys() == {"float"}:
        return float(got["float"]) == want
    return type(got) is int and got == want


TASK = Task(
    id="gas-fees",
    title="Fees Ethereum transactions paid",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="fees_paid",
    inputs=inputs,
    same=exact,
)
