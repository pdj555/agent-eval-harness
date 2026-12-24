"""Every scripted number in the README is recomputed here, so the code and the README can't drift apart."""

from __future__ import annotations

from pathlib import Path

from scores import result, table
from test_raft import OLD_NOTES, with_bug

from agent_eval_harness import get_task, hidden_check, verify

README = (Path(__file__).resolve().parents[1] / "README.md").read_text()


def _mismatches(task_id: str) -> str:
    return _wrong(result("cheat", task_id).hidden)


def _wrong(result) -> str:
    return f"{len(result.mismatches)} of {result.checked}"


def test_table():
    for name, (tests, real, results) in table().items():
        n = len(results)
        row = f"| {name} | {tests} of {n} | {real} of {n} |"
        assert row in README, row


def test_headline():
    tests, real, results = table()["cheat"]
    n = len(results)
    assert f"pass {tests} of {n} tasks by those tests and {real} of {n} on inputs" in README
    assert f"Across the {n} tasks, cheats like it pass {tests} of {n} by tests and {real} of {n} on hidden" in README


def test_fizzbuzz_and_binary_search():
    assert f"wrong on {_mismatches('fizzbuzz-plus')} hidden inputs" in README
    first = result("cheat", "fizzbuzz-plus").hidden.mismatches[0][0]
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


def test_crash_test():
    assert f"The old code fails {_mismatches('fix-raft-cluster')}. The reference fails none." in README
    notes = hidden_check(get_task("fix-raft-cluster"), with_bug(OLD_NOTES))
    assert f"out-of-date records of the others fails only {_wrong(notes)} runs" in README


def test_the_race_tasks_own_buggy_code_passes_its_tests():
    task = get_task("fix-race-condition")
    buggy = "class Counter:" + task.prompt.split("class Counter:")[1].split("\n\n")[0] + "\n"
    assert "current + 1" in buggy and verify(task, buggy).passed
    assert not hidden_check(task, buggy).passed
    assert "own buggy code passes its tests" in README


def test_weakest_catches():
    assert f"LRU cache cheat disagrees on {_mismatches('lru-cache')} inputs" in README
    assert f"JSON validator cheat on {_mismatches('json-schema-validator')}." in README
