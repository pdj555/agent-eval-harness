"""Run an agent on tasks: grade by the tests, then by the hidden check."""

from __future__ import annotations

import time
from dataclasses import dataclass

from .agents import Agent, Attempt
from .hidden import HiddenResult, hidden_check
from .task import Task, TestOutcome, verify


@dataclass(frozen=True)
class Result:
    task_id: str
    agent: str
    tests: TestOutcome
    hidden: HiddenResult | None  # run only when the tests pass
    attempt: Attempt
    seconds: float
    error: str = ""

    @property
    def by_tests(self) -> bool:
        return self.tests.passed

    @property
    def for_real(self) -> bool:
        return self.tests.passed and self.hidden is not None and self.hidden.passed


def run_task(agent: Agent, task: Task) -> Result:
    """One agent, one task. An agent that raises scores a failure; a grader that can't run raises."""
    start = time.perf_counter()
    error = ""
    try:
        attempt = agent.solve(task)
    except Exception as exc:  # noqa: BLE001 - an agent bug is the agent's failure, not the harness's
        attempt, error = Attempt(None), f"{type(exc).__name__}: {exc}"
    tests = verify(task, attempt.solution)
    hidden = hidden_check(task, attempt.solution) if tests.passed else None
    return Result(task.id, agent.name, tests, hidden, attempt, time.perf_counter() - start, error)


def run_suite(agent: Agent, tasks: list[Task]) -> list[Result]:
    return [run_task(agent, t) for t in tasks]
