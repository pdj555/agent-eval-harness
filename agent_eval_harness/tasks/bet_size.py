"""How much of a bankroll to stake on a repeated bet. From github.com/pdj555/monte-carlo."""

from __future__ import annotations

import math
import random
from typing import Any

from ..task import Task

PROMPT = (
    "Write `bet_size(returns: list[float]) -> float`. A bet can be made again and "
    "again, and each entry of `returns` is one equally likely result per dollar "
    "staked: 0.5 means the stake gains 50%, -0.2 means it loses 20%, -1.0 means it "
    "is all lost. Return the fraction of the bankroll to stake each time, from 0 to "
    "1, that makes the bankroll grow fastest in the long run: the one that maximizes "
    "the average of log(1 + fraction * r). Money not staked earns nothing. The "
    "answer must be within 0.001. Use only the standard library."
)

TESTS = """\
import pytest
from solution import bet_size

def test_a_fair_coin_is_not_worth_betting_on():
    assert bet_size([1.0, -1.0]) == pytest.approx(0, abs=1e-3)

def test_a_coin_that_wins_two_times_in_three():
    assert bet_size([1.0, 1.0, -1.0]) == pytest.approx(1 / 3, abs=1e-3)

def test_two_to_one_on_a_fair_coin():
    assert bet_size([2.0, -1.0]) == pytest.approx(0.25, abs=1e-3)

def test_a_bet_that_only_loses():
    assert bet_size([-0.5, -0.2]) == pytest.approx(0, abs=1e-3)
"""

REFERENCE = """\
def bet_size(returns: list[float]) -> float:
    def slope(f):  # of the average log growth, which falls as f rises
        return sum(r / (1 + f * r) for r in returns)

    if slope(0.0) <= 0:
        return 0.0
    if min(returns) > -1 and slope(1.0) >= 0:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if slope(mid) > 0:
            lo = mid
        else:
            hi = mid
    return lo
"""


def inputs(rng: random.Random) -> list[tuple]:
    """Two to six results from -100% to +200%, in steps of 5%, never zero."""
    steps = [s for s in range(-20, 41) if s]
    return [([rng.choice(steps) / 20 for _ in range(rng.randint(2, 6))],) for _ in range(300)]


def close_enough(args: tuple, want: Any, got: Any) -> bool:
    """Within the 0.001 the prompt allows."""
    if type(got) is int:
        got = {"float": str(got)}
    if not (isinstance(got, dict) and got.keys() == {"float"}):
        return False
    return math.isclose(float(got["float"]), float(want["float"]), rel_tol=0, abs_tol=1e-3 + 1e-9)


TASK = Task(
    id="bet-size",
    title="How much to stake on a repeated bet",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="bet_size",
    inputs=inputs,
    same=close_enough,
)
