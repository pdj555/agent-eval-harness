"""Retry decorator with exponential backoff."""

from __future__ import annotations

import random

from ..task import Task

PROMPT = (
    "Write a decorator `retry(max_attempts: int = 3, base_delay: float = 0.1, "
    "exceptions: tuple = (Exception,))` that retries the wrapped function on "
    "the given exceptions. Delay between attempt k and k+1 is "
    "base_delay * 2**k seconds. Re-raise the last exception when attempts "
    "are exhausted. Use `time.sleep` for delays so it is testable via "
    "monkeypatching. Preserve the wrapped function's name and docstring."
)

TESTS = '''\
import time
from solution import retry

def test_eventual_success(monkeypatch):
    calls = []
    monkeypatch.setattr(time, "sleep", lambda s: calls.append(s))

    attempts = {"n": 0}
    @retry(max_attempts=3, base_delay=0.1)
    def flaky():
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise ValueError("boom")
        return "ok"

    assert flaky() == "ok"
    assert calls == [0.1, 0.2]

def test_exhaustion_reraises(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)

    @retry(max_attempts=2, base_delay=0.05)
    def always_fails():
        raise RuntimeError("nope")

    try:
        always_fails()
    except RuntimeError:
        pass
    else:
        raise AssertionError("should have raised")

def test_non_matching_exception_not_retried(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    calls = {"n": 0}

    @retry(max_attempts=3, exceptions=(ValueError,))
    def raises_type():
        calls["n"] += 1
        raise TypeError("different")

    try:
        raises_type()
    except TypeError:
        pass
    assert calls["n"] == 1

def test_preserves_metadata():
    @retry()
    def documented():
        """My docs."""
        return 1
    assert documented.__name__ == "documented"
    assert documented.__doc__ == "My docs."
'''

REFERENCE = """\
import functools
import time


def retry(max_attempts=3, base_delay=0.1, exceptions=(Exception,)):
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            last = None
            for k in range(max_attempts):
                try:
                    return fn(*args, **kwargs)
                except exceptions as e:
                    last = e
                    if k < max_attempts - 1:
                        time.sleep(base_delay * 2 ** k)
            raise last
        return wrapper
    return deco
"""


def inputs(rng: random.Random) -> list[tuple]:
    """(retry kwargs, failures before success, exception raised). Exceptions travel by name."""
    cases = []
    for _ in range(200):
        kwargs: dict = {}
        if rng.random() < 0.8:
            kwargs["max_attempts"] = rng.randint(1, 6)
        if rng.random() < 0.8:
            kwargs["base_delay"] = rng.choice([0.01, 0.05, 0.1, 0.25, 0.5, 1.0])
        if rng.random() < 0.6:
            kwargs["exceptions"] = rng.choice([["ValueError"], ["TypeError"], ["ValueError", "TypeError"]])
        cases.append((kwargs, rng.randint(0, 7), rng.choice(["ValueError", "TypeError", "UnicodeError"])))
    return cases


TASK = Task(
    id="retry-backoff",
    title="Retry decorator with exponential backoff",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="retry",
    inputs=inputs,
    observe="retry",
)
