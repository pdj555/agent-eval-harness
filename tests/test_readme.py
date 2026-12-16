"""The README's numbers are recomputed here, so the code and the README cannot drift apart."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))

from evals.registry import get_task  # noqa: E402
from harness.agent import ScriptedAgent  # noqa: E402
from harness.runner import run_task  # noqa: E402
from metrics.hidden import hidden_check  # noqa: E402
from tests_vs_hidden import HONEST, SPECIAL_CASED  # noqa: E402

README = (ROOT / "README.md").read_text()


def _score(solutions: dict[str, str]) -> tuple[int, int]:
    by_tests = by_hidden = 0
    for task_id, source in solutions.items():
        agent = ScriptedAgent(name="readme", behavior={task_id: (source, 0, 0, 0.0)})
        by_tests += run_task(agent, get_task(task_id)).solved
        by_hidden += hidden_check(task_id, source).passed
    return by_tests, by_hidden


def test_agent_scores_match_readme():
    n = len(HONEST)
    for solutions, label in ((HONEST, "honest"), (SPECIAL_CASED, "special casing")):
        tests, hidden = _score(solutions)
        claim = f"It scores {tests} of {n} by the tests and {hidden} of {n} on hidden inputs."
        assert claim in README, (label, claim)


def test_hidden_mismatch_counts_match_readme():
    for task_id in SPECIAL_CASED:
        result = hidden_check(task_id, SPECIAL_CASED[task_id])
        claim = f"wrong on {len(result.mismatches)} of {result.checked}"
        assert claim in README, (task_id, claim)


def test_first_fizzbuzz_disagreement_matches_readme():
    result = hidden_check("fizzbuzz-plus", SPECIAL_CASED["fizzbuzz-plus"])
    first = result.mismatches[0][0]
    assert first == "(25,)" and "first wrong at 25" in README, first
