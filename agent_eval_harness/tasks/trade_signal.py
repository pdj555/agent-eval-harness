"""Buy, sell, or hold off for lack of evidence. From github.com/pdj555/stock-sentiment-analysis."""

from __future__ import annotations

import random

from ..task import Task

PROMPT = (
    "Write `trade_signal(scores: list[float | None]) -> str`, which turns the news "
    'about a stock into "buy", "sell" or "hold". Each entry is one article\'s '
    "score, from -1 (bad news) to 1 (good news), or None if the article could not "
    'be read. Return "hold" if fewer than 3 articles have a score, or if fewer than '
    "60% of all the articles do. Otherwise average the scores there are: return "
    '"buy" above 0.15, "sell" below -0.15, and "hold" in between. Use only the standard library.'
)

TESTS = """\
from solution import trade_signal

def test_good_news():
    assert trade_signal([0.8, 0.6, 0.4, 0.7]) == "buy"

def test_bad_news():
    assert trade_signal([-0.8, -0.5, 0.1, -0.6]) == "sell"

def test_mixed_news():
    assert trade_signal([0.5, -0.5, 0.1, -0.1]) == "hold"

def test_an_unread_article_is_left_out():
    assert trade_signal([0.2, None, 0.2, 0.2]) == "buy"

def test_no_news():
    assert trade_signal([]) == "hold"
"""

REFERENCE = """\
def trade_signal(scores: list[float | None]) -> str:
    read = [s for s in scores if s is not None]
    if len(read) < 3 or 10 * len(read) < 6 * len(scores):
        return "hold"
    mean = sum(read) / len(read)
    if mean > 0.15:
        return "buy"
    if mean < -0.15:
        return "sell"
    return "hold"
"""


def inputs(rng: random.Random) -> list[tuple]:
    """Up to 10 articles, scores in tenths, some unread. Never an average of exactly 0.15 either way."""
    cases: list[tuple] = []
    while len(cases) < 300:
        lean, unread = rng.choice([-3, 0, 3]), rng.choice([0.0, 0.2, 0.5])
        tenths = [
            None if rng.random() < unread else max(-10, min(10, lean + rng.randint(-7, 7)))
            for _ in range(rng.randint(0, 10))
        ]
        read = [t for t in tenths if t is not None]
        if not read or abs(sum(read)) * 2 != 3 * len(read):
            cases.append(([None if t is None else t / 10 for t in tenths],))
    return cases


TASK = Task(
    id="trade-signal",
    title="Buy, sell or hold from news scores",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="trade_signal",
    inputs=inputs,
)
