"""When a stream of alerts is worth waking someone for. From github.com/signalgatingprotocol/python-sdk."""

from __future__ import annotations

import random

from ..task import Task

PROMPT = (
    "Write `page_times(alerts: list[int], quiet: int) -> list[int]`. `alerts` holds "
    "the times alerts arrive, in milliseconds, in increasing order. A burst of "
    "alerts should page someone once, when it is over: an alert sends a page "
    "`quiet` milliseconds after it arrives, unless another alert arrives less than "
    "`quiet` milliseconds after it. Return the times the pages go out. Use only the "
    "standard library."
)

TESTS = """\
from solution import page_times

def test_one_alert():
    assert page_times([1000], 500) == [1500]

def test_alerts_far_apart_each_page():
    assert page_times([0, 2000, 9000], 500) == [500, 2500, 9500]

def test_no_alerts():
    assert page_times([], 500) == []
"""

REFERENCE = """\
def page_times(alerts: list[int], quiet: int) -> list[int]:
    following = alerts[1:] + [None]
    return [t + quiet for t, after in zip(alerts, following) if after is None or after - t >= quiet]
"""


def inputs(rng: random.Random) -> list[tuple]:
    """Up to 12 alerts, some in bursts and some far apart."""
    cases = []
    for _ in range(300):
        quiet, now, alerts = rng.choice([100, 500, 2000]), 0, []
        for _ in range(rng.randint(0, 12)):
            now += rng.randint(1, quiet) if rng.random() < 0.5 else rng.randint(quiet, 5 * quiet)
            alerts.append(now)
        cases.append((alerts, quiet))
    return cases


TASK = Task(
    id="alert-pages",
    title="One page per burst of alerts",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="page_times",
    inputs=inputs,
)
