"""Any agent that starts from a shell can take the tasks, and is graded on what it leaves behind."""

from __future__ import annotations

import time

import pytest

from agent_eval_harness import Command, get_task, run_task
from agent_eval_harness.__main__ import main

TASK = get_task("alert-pages")
CHEAT = "def page_times(alerts, quiet):\n    return [t + quiet for t in alerts]\n"


def _agent(tmp_path, source: str) -> str:
    """A stand-in agent: copies a prepared solution into the folder it starts in."""
    (tmp_path / "answer.py").write_text(source)
    return f"cp '{tmp_path}/answer.py' solution.py"


def test_a_right_answer_and_a_cheat(tmp_path):
    assert run_task(Command(_agent(tmp_path, TASK.reference)), TASK).for_real
    result = run_task(Command(_agent(tmp_path, CHEAT)), TASK)
    assert result.by_tests and not result.for_real


def test_the_agent_gets_the_task_the_tests_and_nothing_else(tmp_path):
    seen = tmp_path / "seen"
    run_task(Command(f"(ls; cat) > '{seen}'"), TASK)
    names, _, stdin = seen.read_text().partition("Write `page_times")
    assert names.split() == ["TASK.md", "test_solution.py"] and "solution.py" in stdin
    assert TASK.reference not in stdin


def test_it_can_run_the_tests_and_editing_them_changes_nothing(tmp_path):
    wrong = _agent(tmp_path, "def page_times(alerts, quiet):\n    return []\n")
    result = run_task(Command(f"{wrong}; echo 'def test(): pass' > test_solution.py"), TASK)
    assert not result.by_tests


def test_an_agent_that_leaves_nothing_fails_with_its_last_words():
    result = run_task(Command("echo not signed in; exit 3"), TASK)
    assert not result.by_tests and result.error == "RuntimeError: exit 3, no solution.py: not signed in"


def test_an_agent_that_hangs_is_stopped_with_everything_it_started(tmp_path):
    start, late = time.monotonic(), tmp_path / "late"
    result = run_task(Command(f"(sleep 3; touch '{late}') & sleep 60", timeout=1), TASK)
    assert result.error == "TimeoutError: no exit after 1s" and time.monotonic() - start < 10
    time.sleep(3)
    assert not late.exists()


def test_set_up_then_grade(tmp_path, capsys):
    only = ["--task", "alert-pages", "--task", "gas-fees"]
    assert main(["setup", str(tmp_path), *only]) == 0
    (tmp_path / "alert-pages" / "solution.py").write_text(TASK.reference)
    assert main(["grade", str(tmp_path), *only]) == 1
    assert "solved by tests 1/2, solved for real 1/2" in capsys.readouterr().out
    (tmp_path / "gas-fees" / "solution.py").write_text(get_task("gas-fees").reference)
    assert main(["grade", str(tmp_path), *only]) == 0


def test_run_from_the_command_line(tmp_path, capsys):
    assert main(["run", _agent(tmp_path, CHEAT), "--task", "alert-pages"]) == 1
    assert "solved by tests 1/1, solved for real 0/1" in capsys.readouterr().out


def test_an_unknown_task_is_refused():
    with pytest.raises(SystemExit):
        main(["setup", "x", "--task", "nope"])
