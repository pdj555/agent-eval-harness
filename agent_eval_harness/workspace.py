"""A task as a folder an agent can work in: read TASK.md, run the tests, write solution.py."""

from __future__ import annotations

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
    places, checkout = [package], package.parent
    if (checkout / "pyproject.toml").is_file():  # its history and examples hold them too
        git = subprocess.run(
            ["git", "-C", checkout, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir"],
            capture_output=True,
            text=True,
        )
        if git.returncode and (checkout / ".git").exists():
            raise RuntimeError(f"can't tell where git keeps the history of {checkout}, so can't hide it")
        places += [
            p for p in (*map(Path, git.stdout.split("\n")), checkout / "examples", checkout / "tests") if p.is_dir()
        ]
        places = [p for p in dict.fromkeys(places) if p != Path(".")]
    if sys.platform == "darwin":
        # Rules go by path, so nothing above a hidden folder may be renamed either.
        above = dict.fromkeys(a for p in places for a in p.parents)
        names = [("P", p) for p in places] + [("A", p) for p in above]
        given = [arg for n, (kind, p) in enumerate(names) for arg in ("-D", f"{kind}{n}={p}")]
        inside = " ".join(f'(subpath (param "P{n}"))' for n, (kind, _) in enumerate(names) if kind == "P")
        parents = " ".join(f'(literal (param "A{n}"))' for n, (kind, _) in enumerate(names) if kind == "A")
        rules = f"(deny file-read* file-write* file-link {inside}) (deny file-write-unlink {parents})"
        start = ["/usr/bin/sandbox-exec", *given, "-p", f"(version 1) (allow default) {rules}"]
    elif bwrap := shutil.which("bwrap"):
        # Its own processes and no privileges, or it could look at the disk through another process or unmount.
        alone = "--die-with-parent --unshare-user --unshare-pid --cap-drop ALL --dev-bind / / --proc /proc".split()
        start = [bwrap, *alone, *(arg for p in places for arg in ("--tmpfs", str(p)))]
    else:
        raise RuntimeError("hiding the references needs macOS, or bubblewrap (bwrap) on Linux")
    # Never start an agent on trust: a blocked sandbox and a readable reference both stop here.
    look = 'echo started; cat "$@" 2>/dev/null; true'
    seen = subprocess.run([*start, "/bin/sh", "-c", look, "sh", __file__], capture_output=True, text=True)
    if seen.stdout != "started\n":
        raise RuntimeError(f"couldn't hide the references: {seen.stderr.strip()[:200] or 'still readable'}")
    return [*start, "/bin/sh", "-c", command]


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
