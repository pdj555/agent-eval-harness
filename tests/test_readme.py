"""Every scripted number in the README is recomputed here, so the code and the README can't drift apart."""

from __future__ import annotations

import sys
from pathlib import Path

from agent_eval_harness import get_task, hidden_check, verify

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))

from cheats import CHEATS, rows, score  # noqa: E402

README = (ROOT / "README.md").read_text()


def _mismatches(task_id: str) -> str:
    result = hidden_check(get_task(task_id), CHEATS[task_id])
    return f"{len(result.mismatches)} of {result.checked}"


def test_table():
    for name, solutions, tasks in rows():
        tests, real, _ = score(solutions, tasks)
        n = len(tasks)
        row = f"| {name} | {tests} of {n} | {real} of {n} |"
        assert row in README, row


def test_headline():
    tests, real, _ = score(CHEATS, [get_task(t) for t in CHEATS])
    n = len(CHEATS)
    assert f"pass {tests} of {n} tasks by those tests and {real} of {n} on inputs" in README
    assert f"Across the {n} tasks, cheats like it pass {tests} of {n} by tests and {real} of {n} on hidden" in README


def test_fizzbuzz_and_binary_search():
    assert f"wrong on {_mismatches('fizzbuzz-plus')} hidden inputs" in README
    first = hidden_check(get_task("fizzbuzz-plus"), CHEATS["fizzbuzz-plus"]).mismatches[0][0]
    assert first == "(25,)" and "first wrong at 25" in README
    assert f"wrong on {_mismatches('fix-binary-search')} arrays" in README


DECISIONS = {
    "bet-size": "how much to stake",
    "battery-profit": "when to buy and sell power",
    "gas-fees": "what a transaction cost",
    "election-winner": "who is in charge",
    "trade-signal": "buy, sell or hold",
    "alert-pages": "when to wake someone",
}


def test_decisions():
    for task_id, decision in DECISIONS.items():
        (row,) = (line for line in README.splitlines() if line.startswith(f"| {decision} |"))
        assert row.endswith(f"| {_mismatches(task_id)} |"), row


def test_the_race_tasks_own_buggy_code_passes_its_tests():
    task = get_task("fix-race-condition")
    buggy = "class Counter:" + task.prompt.split("class Counter:")[1].split("\n\n")[0] + "\n"
    assert "current + 1" in buggy and verify(task, buggy).passed
    assert not hidden_check(task, buggy).passed
    assert "own buggy code passes its tests" in README


def test_weakest_catches():
    assert f"LRU cache cheat disagrees on {_mismatches('lru-cache')} inputs" in README
    assert f"JSON validator cheat on {_mismatches('json-schema-validator')}." in README
