"""Every scripted solution on every task, run once for all the tests that look."""

from __future__ import annotations

import sys
from functools import cache
from pathlib import Path

from agent_eval_harness import Result

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))

from cheats import rows, score  # noqa: E402


@cache
def table() -> dict[str, tuple[int, int, list[Result]]]:
    return {name: score(solutions, tasks) for name, solutions, tasks in rows()}


def result(name: str, task_id: str) -> Result:
    (found,) = (r for r in table()[name][2] if r.task_id == task_id)
    return found
