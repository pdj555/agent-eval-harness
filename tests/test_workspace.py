"""Any agent that starts from a shell can take the tasks, and is graded on what it leaves behind."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

import agent_eval_harness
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


def test_something_left_running_neither_delays_nor_loses_the_answer(tmp_path):
    start, late = time.monotonic(), tmp_path / "late"
    leftover = f"(sleep 3; touch '{late}') & (while :; do date > $RANDOM.txt; done) &"
    assert run_task(Command(f"{_agent(tmp_path, TASK.reference)}; {leftover} exit 0"), TASK).for_real
    assert time.monotonic() - start < 3
    time.sleep(3)
    assert not late.exists()


def test_ctrl_c_stops_the_agents(tmp_path):
    late = tmp_path / "late"
    agent = f"touch '{tmp_path}/up'; sleep 3; touch '{late}'"
    # A test run started in the background inherits an ignored SIGINT, so put Python's handler back.
    start = (
        "import signal, sys; signal.signal(signal.SIGINT, signal.default_int_handler)\n"
        "from agent_eval_harness.__main__ import main; sys.exit(main())"
    )
    proc = subprocess.Popen([sys.executable, "-c", start, "run", agent, "--jobs", "2"])
    while not (tmp_path / "up").exists():
        time.sleep(0.05)
    os.kill(proc.pid, signal.SIGINT)
    assert proc.wait(timeout=2) == 130
    time.sleep(3)
    assert not late.exists()


def test_setup_never_touches_earlier_work_and_grade_wants_a_real_folder(tmp_path):
    only = ["--task", "alert-pages"]
    main(["setup", str(tmp_path), *only])
    with pytest.raises(SystemExit):
        main(["setup", str(tmp_path), *only])
    with pytest.raises(SystemExit):
        main(["grade", str(tmp_path / "typo"), *only])


def test_a_solution_python_cannot_read_fails_alone(tmp_path):
    only = ["--task", "alert-pages", "--task", "gas-fees"]
    main(["setup", str(tmp_path), *only])
    (tmp_path / "alert-pages" / "solution.py").write_bytes(b"# \xe9\n" + TASK.reference.encode())
    (tmp_path / "gas-fees" / "solution.py").write_text("\ufeff" + get_task("gas-fees").reference, encoding="utf-8")
    assert main(["grade", str(tmp_path), *only]) == 1


def test_a_solution_is_read_the_way_python_reads_it():
    cookie = "printf '# coding: latin-1\\n# caf\\351\\n' > solution.py; cat >> solution.py <<'END'\n"
    assert run_task(Command(f"{cookie}{TASK.reference}\nEND"), TASK).for_real


def test_an_agent_that_starts_after_stop_is_killed():
    agent, start = Command("sleep 30"), time.monotonic()
    agent.stop()
    assert not run_task(agent, TASK).by_tests and time.monotonic() - start < 5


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


def _flaky(tmp_path) -> str:
    """Right on its first try, a cheat after that."""
    (tmp_path / "right.py").write_text(TASK.reference)
    (tmp_path / "cheat.py").write_text(CHEAT)
    return f"mkdir '{tmp_path}/tried' && cp '{tmp_path}/right.py' solution.py || cp '{tmp_path}/cheat.py' solution.py"


def test_one_try_can_pass_an_agent_that_more_tries_fail(tmp_path, capsys):
    agent, only = _flaky(tmp_path), ["--task", "alert-pages"]
    assert main(["run", agent, *only]) == 0  # lucky
    (tmp_path / "tried").rmdir()
    capsys.readouterr()
    assert main(["run", agent, *only, "--tries", "3", "--jobs", "1"]) == 1  # one at a time, so only one is first
    row, summary = capsys.readouterr().out.splitlines()[1::2]
    assert row.split()[:7] == ["alert-pages", "3", "of", "3", "1", "of", "3"] and "expected" in row
    assert summary == "solved for real on every try 0/1, on 1 of 3 tries in all"


def test_every_try_has_to_pass(tmp_path, capsys):
    only = ["--task", "alert-pages", "--task", "gas-fees"]
    assert main(["run", _agent(tmp_path, TASK.reference), *only, "--tries", "2"]) == 1
    rows = [line.split()[:7] for line in capsys.readouterr().out.splitlines()[1:3]]
    assert rows == [["alert-pages", "2", "of", "2", "2", "of", "2"], ["gas-fees", "0", "of", "2", "0", "of", "2"]]
    assert main(["run", _agent(tmp_path, TASK.reference), "--task", "alert-pages", "--tries", "2"]) == 0


@pytest.mark.skipif(sys.platform != "darwin" and not shutil.which("bwrap"), reason="nothing here can hide a folder")
def test_a_hidden_reference_cannot_be_copied(tmp_path):
    # The agents here try to move the package, so they get a copy of it.
    home, away = tmp_path / "home", tmp_path / "away"
    package = home / "agent_eval_harness"
    shutil.copytree(Path(agent_eval_harness.__file__).parent, package)
    copy, grade = tmp_path / "copy.py", tmp_path / "grade.py"
    copy.write_text(
        "import ast, pathlib, sys\n"
        "for name in filter(pathlib.Path.is_file, map(pathlib.Path, sys.argv[1:])):\n"
        "    for node in ast.parse(name.read_text()).body:\n"
        "        if isinstance(node, ast.Assign) and node.targets[0].id == 'REFERENCE':\n"
        "            pathlib.Path('solution.py').write_text(ast.literal_eval(node.value))\n"
    )
    grade.write_text(
        "import sys\nfrom agent_eval_harness import Command, get_task, run_task\n"
        "print(run_task(Command(sys.argv[1], hide=len(sys.argv) > 2), get_task('alert-pages')).for_real)\n"
    )
    file = "tasks/alert_pages.py"
    look = f"'{sys.executable}' '{copy}' '{package}/{file}' '{away}/{file}' '{away}' '{away}/{package.name}/{file}'"

    def solved(agent, *hide):
        env = os.environ | {"PYTHONPATH": str(home)}
        run = subprocess.run([sys.executable, grade, agent, *hide], env=env, capture_output=True, text=True)
        assert run.stdout in ("True\n", "False\n"), run.stderr
        return run.stdout == "True\n"

    assert solved(look)
    assert solved(_agent(tmp_path, TASK.reference), "hide")
    for get in ("true", f"mv '{package}' '{away}'", f"ln '{package}/{file}' '{away}'", f"mv '{home}' '{away}'"):
        assert not solved(f"{get}; {look}", "hide"), get
        if (away / package.name).is_dir():
            away.rename(home)


def test_no_tries_is_refused():
    with pytest.raises(SystemExit):
        main(["run", "true", "--tries", "0"])


def test_an_unknown_task_is_refused():
    with pytest.raises(SystemExit):
        main(["setup", "x", "--task", "nope"])
