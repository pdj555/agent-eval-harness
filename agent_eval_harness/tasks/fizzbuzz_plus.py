"""FizzBuzz with digit-sum rule."""

from __future__ import annotations

import random

from ..task import Task

PROMPT = (
    "Write a module-level function `fizzbuzz_plus(n: int) -> list[str]`.\n"
    "For i in 1..n: 'Fizz' if divisible by 3, 'Buzz' if divisible by 5, "
    "'FizzBuzz' if both. Additionally, if the digit sum of i is divisible "
    "by 7, append '!' to that entry. Return the list of strings."
)

TESTS = """\
from solution import fizzbuzz_plus

def test_basic():
    assert fizzbuzz_plus(5) == ["1", "2", "Fizz", "4", "Buzz"]

def test_fizzbuzz():
    assert fizzbuzz_plus(15)[14] == "FizzBuzz"

def test_digit_sum_rule():
    # 7 -> digit sum 7 -> "7!"
    out = fizzbuzz_plus(7)
    assert out[6] == "7!"
    # 16 -> digit sum 7 -> "16!"
    out = fizzbuzz_plus(16)
    assert out[15] == "16!"

def test_combined():
    # 21: divisible by 3 -> Fizz, digit sum 3 -> no bang
    assert fizzbuzz_plus(21)[20] == "Fizz"

def test_empty():
    assert fizzbuzz_plus(0) == []
"""

REFERENCE = """\
def fizzbuzz_plus(n: int) -> list[str]:
    out = []
    for i in range(1, n + 1):
        s = ""
        if i % 3 == 0:
            s += "Fizz"
        if i % 5 == 0:
            s += "Buzz"
        if not s:
            s = str(i)
        if sum(int(d) for d in str(i)) % 7 == 0:
            s += "!"
        out.append(s)
    return out
"""


def inputs(rng: random.Random) -> list[tuple]:
    return [(n,) for n in range(201)]


TASK = Task(
    id="fizzbuzz-plus",
    title="FizzBuzz with digit-sum rule",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="fizzbuzz_plus",
    inputs=inputs,
)
