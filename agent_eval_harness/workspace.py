"""A task as a folder an agent can work in: read TASK.md, run the tests, write solution.py."""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from contextlib import suppress
from importlib.util import decode_source
from pathlib import Path

from .agents import Attempt
from .task import Task

INSTRUCTIONS = """\
{prompt}

Write your solution to solution.py in this folder. Only that file is graded, so
put everything in it. Use only the standard library and return plain built-in
types. The tests in test_solution.py are a start, not the whole job: run them
with `python -m pytest`. Your solution will also be checked on inputs they don't
cover. Work only in this folder.
"""


def write(task: Task, folder: Path) -> None:
    """Set the folder up: the task, its files and its visible tests, nothing about how it is graded."""
    folder.mkdir(parents=True, exist_ok=True)
    instructions = INSTRUCTIONS.format(prompt=task.prompt)
    for name, text in {**task.files, "TASK.md": instructions, "test_solution.py": task.tests}.items():
        (folder / name).write_text(text, encoding="utf-8")


def read(folder: Path) -> str | None:
    """What the agent left in solution.py, if anything."""
    path = folder / "solution.py"
    return decode_source(path.read_bytes()) if path.is_file() else None


class Folder:
    """An agent that has already worked: one folder per task, from `setup`."""

    def __init__(self, root: Path) -> None:
        self.name = str(root)
        self.root = root

    def solve(self, task: Task) -> Attempt:
        return Attempt(read(self.root / task.id))


def hidden_from(command: str) -> list[str]:
    """`command`, started where this package can't be read: the references are in it."""
    package = Path(__file__).resolve().parent
    places = [package]
    if (package.parent / "pyproject.toml").is_file():  # a checkout holds them in its history and examples too
        places += [p for name in (".git", "examples", "tests") if (p := package.parent / name).is_dir()]
    shell = ["/bin/sh", "-c", command]
    if sys.platform == "darwin":
        denied = " ".join(f"(subpath {json.dumps(str(p))})" for p in places)
        return ["/usr/bin/sandbox-exec", "-p", f"(version 1)(allow default)(deny file-read* {denied})", *shell]
    if bwrap := shutil.which("bwrap"):
        return [bwrap, "--dev-bind", "/", "/", *(a for p in places for a in ("--tmpfs", str(p))), *shell]
    raise RuntimeError("hiding the references needs macOS, or bubblewrap (bwrap) on Linux")


class Command:
    """Any agent you can start from a shell.

    It starts in the task's folder with TASK.md on stdin and your environment, API
    keys included. Whatever solution.py holds when it exits is its answer. Its
    process group is killed then, or at the timeout. With `hide`, it can't read this
    package, so it can't copy a reference from there.
    """

    def __init__(self, command: str, *, timeout: float = 900.0, hide: bool = False) -> None:
        self.name = command.split()[0] if command.split() else "agent"
        self.command = hidden_from(command) if hide else ["/bin/sh", "-c", command]
        self.timeout = timeout
        self._running: set[int] = set()
        self._stopped = False

    def solve(self, task: Task) -> Attempt:
        # Output goes to a file, not a pipe: a background child that keeps a pipe
        # open would hold the answer up long after the agent has finished.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, tempfile.TemporaryFile() as log:
            folder = Path(tmp)
            write(task, folder)
            with (folder / "TASK.md").open("rb") as stdin:
                proc = subprocess.Popen(
                    self.command,
                    cwd=folder,
                    stdin=stdin,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
            self._running.add(proc.pid)
            if self._stopped:  # it was starting while stop() ran
                _kill(proc.pid)
            try:
                proc.wait(self.timeout)
            except subprocess.TimeoutExpired:
                raise TimeoutError(f"no exit after {self.timeout:g}s") from None
            finally:
                _kill(proc.pid)
                proc.wait()
                self._running.discard(proc.pid)
            solution = read(folder)
            log.seek(0)
            output = log.read().decode(errors="replace")
        if solution is None:
            last = output.strip().splitlines()[-1:] or ["no output"]
            raise RuntimeError(f"exit {proc.returncode}, no solution.py: {last[0][:200]}")
        return Attempt(solution, transcript=[{"output": output}])

    def stop(self) -> None:
        """Kill every agent still running. They don't hear a Ctrl-C themselves."""
        self._stopped = True
        for pid in list(self._running):
            _kill(pid)


def _kill(group: int) -> None:
    with suppress(ProcessLookupError, PermissionError):
        os.killpg(group, signal.SIGKILL)
