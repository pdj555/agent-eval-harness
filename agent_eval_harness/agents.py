"""Agents: anything that turns a task into a solution."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from .task import Task


@dataclass
class Attempt:
    solution: str | None
    input_tokens: int = 0
    output_tokens: int = 0
    transcript: list[dict] = field(default_factory=list)


class Agent(Protocol):
    name: str

    def solve(self, task: Task) -> Attempt: ...


@dataclass
class Scripted:
    """Returns a fixed solution per task id. No model, no keys, no randomness."""

    name: str
    solutions: dict[str, str]

    def solve(self, task: Task) -> Attempt:
        return Attempt(self.solutions.get(task.id))
