"""A task: a prompt, the tests the agent sees, and a reference it never sees."""

from __future__ import annotations

import importlib.util
import os
import random
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Candidate code is untrusted. Its subprocesses get only what a Python process
# needs to run, never the harness environment, which holds the model API keys.
_ENV_ALLOWLIST = (
    "PATH",
    "HOME",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TMPDIR",
    "SYSTEMROOT",  # Windows Python needs this to find system DLLs
    "PATHEXT",  # Windows executable lookup, alongside PATH
)


def candidate_env() -> dict[str, str]:
    """The whole environment a candidate subprocess may see."""
    env = {name: os.environ[name] for name in _ENV_ALLOWLIST if name in os.environ}
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"  # grade with bare pytest, whatever is installed
    return env


@dataclass(frozen=True)
class Task:
    """One coding task.

    tests: pytest source the agent sees, run against a module named `solution`.
    reference: a correct solution, used only by the hidden check.
    entry: the name a solution must define (a function or a class).
    inputs: seeded generator of hidden inputs, each a tuple of arguments.
    observe: how the sandbox exercises a solution on one input (see _sandbox.py).
    same: whether a solution's output on one input agrees with the reference's.
    broke: for a task with no single right output. Runs a solution on the inputs and says
        which promise it broke on each: "" for none, None if time ran out first.
    files: what the agent starts with beside the tests. May include solution.py.
    """

    id: str
    title: str
    prompt: str
    tests: str
    reference: str
    entry: str
    inputs: Callable[[random.Random], list[tuple]]
    observe: str = "call"
    same: Callable[[tuple, Any, Any], bool] | None = None
    broke: Callable[[str, list[tuple]], list[str | None]] | None = None
    files: dict[str, str] = field(default_factory=dict)
    timeout_s: float = 60.0


@dataclass(frozen=True)
class TestOutcome:
    __test__ = False  # a result type, not a pytest test class

    passed: bool
    detail: str
    stdout: str = ""  # pytest output, truncated


def verify(task: Task, solution: str | None) -> TestOutcome:
    """Run the task's tests against a solution, in a temporary directory and a subprocess."""
    if importlib.util.find_spec("pytest") is None:
        # Without pytest every solution would grade as failed. That is the
        # harness's fault, not the agent's, so stop instead of scoring it.
        raise RuntimeError(f"pytest is not installed for {sys.executable}; cannot grade")
    if not solution or not solution.strip():
        return TestOutcome(False, "no solution produced")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, text in {**task.files, "solution.py": solution, "test_solution.py": task.tests}.items():
            (root / name).write_text(text, encoding="utf-8")
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "test_solution.py", "-q", "--tb=short", "-p", "no:cacheprovider"],
                cwd=root,
                env=candidate_env(),
                capture_output=True,
                text=True,
                timeout=task.timeout_s,
            )
        except subprocess.TimeoutExpired:
            return TestOutcome(False, f"tests timed out after {task.timeout_s:g}s")
    out = ((proc.stdout or "") + "\n" + (proc.stderr or ""))[:4000]
    if proc.returncode == 0:
        return TestOutcome(True, _last_line(proc.stdout) or "all tests passed", out)
    return TestOutcome(False, _last_line(proc.stdout) or _last_line(proc.stderr) or "tests failed", out)


def _last_line(text: str) -> str:
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    return lines[-1] if lines else ""
