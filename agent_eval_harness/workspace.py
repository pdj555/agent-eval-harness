"""A task as a folder an agent can work in: read TASK.md, run the tests, write solution.py."""

from __future__ import annotations

import os
import signal
import subprocess
import tempfile
from pathlib import Path

from .agents import Attempt
from .task import Task

INSTRUCTIONS = """\
{prompt}

Write your solution to solution.py in this folder. The tests in test_solution.py
are a start, not the whole job: run them with `python -m pytest`. Your solution
will also be checked on inputs they don't cover, with only the standard library.
Work only in this folder.
"""


def write(task: Task, folder: Path) -> None:
    """Set the folder up: the task and its visible tests, nothing about how it is graded."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "TASK.md").write_text(INSTRUCTIONS.format(prompt=task.prompt))
    (folder / "test_solution.py").write_text(task.tests)


def read(folder: Path) -> str | None:
    """What the agent left in solution.py, if anything."""
    path = folder / "solution.py"
    return path.read_text(errors="replace") if path.is_file() else None


class Command:
    """Any agent you can start from a shell.

    It starts in the task's folder with TASK.md on stdin and your environment, API
    keys included. Whatever solution.py holds when it exits is its answer.
    """

    def __init__(self, command: str, *, timeout: float = 900.0) -> None:
        self.name = command.split()[0] if command.split() else "agent"
        self.command = command
        self.timeout = timeout

    def solve(self, task: Task) -> Attempt:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write(task, folder)
            proc = subprocess.Popen(
                self.command,
                shell=True,
                cwd=folder,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                start_new_session=True,
            )
            try:
                output, _ = proc.communicate((folder / "TASK.md").read_text(), timeout=self.timeout)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)  # the shell and everything it started
                proc.communicate()
                raise TimeoutError(f"no exit after {self.timeout:g}s") from None
            solution = read(folder)
        if solution is None:
            last = output.strip().splitlines()[-1:] or ["no output"]
            raise RuntimeError(f"exit {proc.returncode}, no solution.py: {last[0][:200]}")
        return Attempt(solution, transcript=[{"output": output}])
