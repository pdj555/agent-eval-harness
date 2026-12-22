"""Grade coding agents by their tests, then against a reference on inputs the tests never use."""

from .agents import Agent, Attempt, Scripted
from .hidden import HiddenResult, hidden_check
from .run import Result, run_suite, run_task
from .task import Task, TestOutcome, verify
from .tasks import TASKS, get_task
from .workspace import Command

__all__ = [
    "TASKS",
    "Agent",
    "Attempt",
    "Command",
    "HiddenResult",
    "Result",
    "Scripted",
    "Task",
    "TestOutcome",
    "get_task",
    "hidden_check",
    "run_suite",
    "run_task",
    "verify",
]
