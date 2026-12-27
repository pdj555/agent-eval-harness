"""The hidden check: does a solution that passes its tests agree with a reference elsewhere?

Tests look only at the inputs they name, so a solution can pass them by fitting
those inputs. This check runs the solution and the task's reference, each in its
own sandboxed interpreter, on seeded inputs the tests never use, and compares
the results here, in a process that runs no solution code.

Some tasks have no single right output: two correct clusters can elect different
leaders. Those say which promise a solution broke instead (`Task.broke`).
"""

from __future__ import annotations

import json
import math
import random
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import _inside, _sandbox
from .task import Task, candidate_env

_SANDBOX = "\n".join(Path(m.__file__).read_text(encoding="utf-8") for m in (_inside, _sandbox))


@dataclass(frozen=True)
class HiddenResult:
    task_id: str
    passed: bool
    checked: int
    mismatches: list[tuple[str, str, str]] = field(default_factory=list)  # (args, expected, got)

    @property
    def verdict(self) -> str:
        if self.passed:
            return "pass"
        return f"fail {len(self.mismatches)}/{self.checked}" if self.checked else "no result"

    def example(self) -> str:
        """The first disagreement, trimmed to where the two values differ."""
        if not self.mismatches:
            return ""
        args, want, got = self.mismatches[0]
        if not self.checked:
            return got
        if not want:  # a broken promise, already a sentence
            return f"{args}: {got}"
        want, got = _near_diff(want, got)
        return f"{args}: expected {want}, got {got}"


def hidden_check(task: Task, solution: str | None, *, seed: int = 0, timeout: float = 30.0) -> HiddenResult:
    """Compare a solution with the task's reference on inputs its tests never use."""
    cases = task.inputs(random.Random(seed))
    if not solution or not solution.strip():
        return HiddenResult(task.id, False, 0, [("-", "a solution", "no solution")])
    if task.broke:
        return _promises(task, solution, cases)
    want = _observe(task, task.reference, cases, timeout)
    if "outputs" not in want:
        raise RuntimeError(f"{task.id}: the reference failed the hidden run: {want}")
    got = _observe(task, solution, cases, timeout)
    if "outputs" not in got:
        return HiddenResult(task.id, False, 0, [("-", "a result", got["error"])])
    agree = task.same or (lambda args, w, g: same(w, g))
    mismatches = [
        (repr(tuple(args)), _show(w), _show(g))
        for args, w, g in zip(cases, want["outputs"], got["outputs"], strict=True)
        if not agree(args, w, g)
    ]
    return HiddenResult(task.id, not mismatches, len(cases), mismatches)


def _promises(task: Task, solution: str, cases: list[tuple]) -> HiddenResult:
    broke = task.broke(solution, cases)
    mismatches = [(repr(c), "", b) for c, b in zip(cases, broke, strict=True) if b]
    checked = sum(b is not None for b in broke)
    if checked < len(cases) and not mismatches:  # too slow to judge, which is not the same as wrong
        return HiddenResult(
            task.id, False, 0, [("-", "", f"{checked} of {len(cases)} runs finished before time ran out")]
        )
    return HiddenResult(task.id, not mismatches, checked, mismatches)


def same(want: Any, got: Any) -> bool:
    """Equality on plain values from the sandbox. Numbers compare by value, floats closely."""
    if _number(want) and _number(got):
        a, b = _num(want), _num(got)
        return (math.isnan(a) and math.isnan(b)) or math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)
    if isinstance(want, list) and isinstance(got, list):
        return len(want) == len(got) and all(map(same, want, got))
    if isinstance(want, dict) and isinstance(got, dict) and want.keys() == got.keys():
        ((tag, w),) = want.items()
        g = got[tag]
        if tag == "tuple":
            return same(w, g)
        if tag == "dict":
            gk = {json.dumps(k, sort_keys=True): v for k, v in g}
            return len(w) == len(g) and all(same(v, gk.get(json.dumps(k, sort_keys=True), _MISSING)) for k, v in w)
    return type(want) is type(got) and want == got


_MISSING = {"opaque": "missing"}


def _number(v: Any) -> bool:
    return (type(v) is int) or (isinstance(v, dict) and v.keys() == {"float"})


def _num(v: Any) -> float:
    return float(v["float"]) if isinstance(v, dict) else float(v)


def _observe(task: Task, source: str, cases: list[tuple], timeout: float) -> dict:
    spec = {"source": source, "entry": task.entry, "observe": task.observe, "inputs": _sandbox.plain(cases)}
    with tempfile.TemporaryDirectory() as box:
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-S", "-c", _SANDBOX],
                input=json.dumps(spec),
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=box,
                env=candidate_env(),
            )
        except subprocess.TimeoutExpired:
            return {"error": f"timed out after {timeout:g}s"}
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        return {"error": (proc.stderr or f"exit {proc.returncode}, no result").strip()[-200:]}


def _show(v: Any) -> str:
    if isinstance(v, dict) and v.keys() == {"raises"}:
        return f"raises {v['raises']}"
    if isinstance(v, dict) and v.keys() == {"opaque"}:
        return f"<{v['opaque']} object>"
    return repr(_sandbox.unplain(v))


def _near_diff(want: str, got: str, context: int = 12) -> tuple[str, str]:
    """Trim two long reprs to the region where they first differ."""
    if len(want) <= 40 and len(got) <= 40:
        return want, got
    i = next((k for k, (a, b) in enumerate(zip(want, got, strict=False)) if a != b), min(len(want), len(got)))
    start = max(0, i - context)
    lead = "..." if start else ""

    def cut(s: str) -> str:
        return lead + s[start : i + context] + ("..." if i + context < len(s) else "")

    return cut(want), cut(got)
