"""Web log parser with malformed-line tolerance."""

from __future__ import annotations

import random

from ..task import Task

PROMPT = (
    "Write `summarize_logs(lines: list[str]) -> dict`. Each line looks "
    "like `GET /api/users?page=2 200 42` (METHOD PATH STATUS "
    "LATENCY_MS). Skip malformed lines silently. Return "
    '`{endpoint: {"count": n, "mean_latency_ms": f, '
    '"error_rate": f}}` where endpoint is the path with the query '
    "string stripped, and error_rate is the fraction of responses with "
    "status >= 500."
)

TESTS = """\
import pytest
from solution import summarize_logs

def test_basic():
    lines = [
        "GET /api/users 200 42",
        "GET /api/users 200 58",
        "POST /api/users 500 120",
    ]
    out = summarize_logs(lines)
    u = out["/api/users"]
    assert u["count"] == 3
    assert u["mean_latency_ms"] == pytest.approx(73.333, rel=1e-3)
    assert u["error_rate"] == pytest.approx(1 / 3)

def test_query_stripped():
    lines = ["GET /search?q=x 200 10", "GET /search?q=y 200 20"]
    assert summarize_logs(lines)["/search"]["count"] == 2

def test_malformed_skipped():
    lines = ["GET /ok 200 10", "garbage line", "GET /ok notanumber 200", ""]
    assert summarize_logs(lines)["/ok"]["count"] == 1

def test_empty():
    assert summarize_logs([]) == {}

def test_error_rate_zero():
    lines = ["GET /a 200 5", "GET /a 404 6"]
    assert summarize_logs(lines)["/a"]["error_rate"] == 0.0
"""

REFERENCE = """\
def summarize_logs(lines):
    agg = {}
    for line in lines:
        parts = line.split()
        if len(parts) != 4:
            continue
        _method, path, status_s, latency_s = parts
        try:
            status = int(status_s)
            latency = float(latency_s)
        except ValueError:
            continue
        endpoint = path.split("?", 1)[0]
        e = agg.setdefault(endpoint, {"count": 0, "total_latency": 0.0, "errors": 0})
        e["count"] += 1
        e["total_latency"] += latency
        if status >= 500:
            e["errors"] += 1
    return {
        ep: {
            "count": v["count"],
            "mean_latency_ms": v["total_latency"] / v["count"],
            "error_rate": v["errors"] / v["count"],
        }
        for ep, v in agg.items()
    }
"""


_METHODS = ["GET", "POST", "PUT", "DELETE"]
_PATHS = ["/", "/a", "/api/users", "/api/users/7", "/search"]


def inputs(rng: random.Random) -> list[tuple]:
    return [([_line(rng) for _ in range(rng.randint(0, 12))],) for _ in range(200)]


def _line(rng: random.Random) -> str:
    """Mostly well formed; otherwise a field short, a field that isn't a number, or empty.

    No line has an extra field: whether that is malformed or a longer log format is
    the reader's call, and the prompt doesn't make it.
    """
    path = rng.choice(_PATHS)
    if rng.random() < 0.4:
        path += "?" + rng.choice(["q=x", "page=2", "a=1&b=2"])
    status = rng.choice([200, 201, 204, 301, 404, 429, 500, 502, 503])
    fields = [rng.choice(_METHODS), path, str(status), str(rng.randint(0, 900))]
    r = rng.random()
    if r < 0.08:
        fields = fields[:3]
    elif r < 0.22:
        fields[2] = rng.choice(["abc", "2OO"])
    elif r < 0.28:
        fields[3] = rng.choice(["fast", "12ms"])
    elif r < 0.31:
        return ""
    return " ".join(fields)


TASK = Task(
    id="log-parser-aggregator",
    title="Web log parser with malformed-line tolerance",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="summarize_logs",
    inputs=inputs,
)
