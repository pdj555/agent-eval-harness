"""run_task: grade by the tests, then by the hidden check, and blame the right party."""

from __future__ import annotations

import dataclasses
import importlib.util

import pytest

from agent_eval_harness import Attempt, Scripted, TestOutcome, get_task, run_task, verify


class Raises:
    name = "raises"

    def solve(self, task):
        raise ValueError("model call failed")


def test_a_correct_solution_is_solved_for_real():
    task = get_task("fizzbuzz-plus")
    result = run_task(Scripted("ref", {task.id: task.reference}), task)
    assert result.by_tests and result.for_real and result.hidden.checked == 201


def test_a_solution_that_fails_its_tests_skips_the_hidden_check():
    task = get_task("fizzbuzz-plus")
    result = run_task(Scripted("wrong", {task.id: "def fizzbuzz_plus(n):\n    return []\n"}), task)
    assert not result.by_tests and result.hidden is None and not result.for_real


def test_an_agent_that_raises_scores_a_failure():
    result = run_task(Raises(), get_task("fizzbuzz-plus"))
    assert not result.by_tests and result.error == "ValueError: model call failed"
    assert result.attempt == Attempt(None)


def test_missing_grader_is_a_harness_error_not_an_agent_failure(monkeypatch):
    real = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a: None if name == "pytest" else real(name, *a))
    task = get_task("fizzbuzz-plus")
    with pytest.raises(RuntimeError, match="pytest is not installed"):
        run_task(Scripted("ref", {task.id: task.reference}), task)


def test_the_candidate_gets_no_credentials(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-must-not-leak")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-must-not-leak")
    task = get_task("fizzbuzz-plus")
    tests = (
        "import os\n"
        "def test_no_keys():\n"
        "    assert os.environ.get('ANTHROPIC_API_KEY') is None\n"
        "    assert os.environ.get('OPENAI_API_KEY') is None\n"
        "    assert os.environ.get('PATH')\n"
    )

    assert verify(dataclasses.replace(task, tests=tests), "x = 1\n").passed


def test_result_types_are_not_collected_as_tests():
    assert TestOutcome.__test__ is False
