"""The most a battery can earn from a day of power prices. For github.com/pdj555/energy-markets."""

from __future__ import annotations

import random

from ..task import Task

PROMPT = (
    "Write `battery_profit(prices: list[int], capacity: int) -> int`. `prices` is "
    "the price of power in each hour, in dollars per MWh, and can be negative. A "
    "battery holds up to `capacity` MWh and starts empty. In each hour it can buy "
    "1 MWh at that hour's price, sell 1 MWh it already holds, or do nothing. Return "
    "the most money it can make. Power left in the battery at the end is worth "
    "nothing. Use only the standard library."
)

TESTS = """\
from solution import battery_profit

def test_buy_the_cheap_night_and_sell_the_evening_peak():
    assert battery_profit([20, 15, 40, 60, 90, 80], 2) == 135

def test_one_mwh_makes_one_trade():
    assert battery_profit([20, 15, 40, 60, 90, 80], 1) == 75

def test_flat_prices_earn_nothing():
    assert battery_profit([30, 30, 30], 2) == 0

def test_no_hours():
    assert battery_profit([], 4) == 0
"""

REFERENCE = """\
def battery_profit(prices: list[int], capacity: int) -> int:
    best = {0: 0}  # MWh held -> most money made so far
    for price in prices:
        after = dict(best)
        for held, money in best.items():
            if held < capacity:
                after[held + 1] = max(after.get(held + 1, money - price), money - price)
            if held > 0:
                after[held - 1] = max(after[held - 1], money + price)
        best = after
    return max(best.values())
"""


def inputs(rng: random.Random) -> list[tuple]:
    """Up to 12 hourly prices around $40, with spikes and hours below zero."""
    cases = []
    for _ in range(300):
        prices = [rng.randint(15, 65) for _ in range(rng.randint(1, 12))]
        for i in range(len(prices)):
            if rng.random() < 0.1:
                prices[i] = rng.choice([rng.randint(-30, -1), rng.randint(150, 900)])
        cases.append((prices, rng.randint(1, 4)))
    return cases


TASK = Task(
    id="battery-profit",
    title="Most a battery can earn from hourly prices",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="battery_profit",
    inputs=inputs,
)
