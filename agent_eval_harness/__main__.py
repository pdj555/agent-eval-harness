"""Run an agent on the tasks from the command line, or set the folders up and grade them yourself."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

from . import workspace
from .agents import Scripted
from .run import Result, run_task
from .task import Task
from .tasks import TASKS, get_task


def report(results: Iterable[Result]) -> int:
    """Print each result as it lands. 0 if every task was solved for real, 1 if not."""
    print(f"{'task':<25} {'tests':<6} {'hidden inputs':<14} detail")
    done = []
    for r in results:
        done.append(r)
        if r.hidden:
            verdict, detail = r.hidden.verdict, r.hidden.example()
        else:
            verdict, detail = "-", r.error or r.tests.detail
        print(f"{r.task_id:<25} {'pass' if r.by_tests else 'fail':<6} {verdict:<14} {detail[:90]}".rstrip(), flush=True)
    tests, real = sum(r.by_tests for r in done), sum(r.for_real for r in done)
    print(f"\nsolved by tests {tests}/{len(done)}, solved for real {real}/{len(done)}")
    return 0 if real == len(done) else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agent_eval_harness", description=__doc__)
    commands = parser.add_subparsers(dest="do", required=True)
    run = commands.add_parser("run", help="start an agent in each task's folder, then grade it")
    run.add_argument("command", help="shell command that starts the agent; the task arrives on stdin")
    run.add_argument("--jobs", type=int, default=4, help="tasks at a time (default 4)")
    run.add_argument("--timeout", type=float, default=900, help="seconds per task (default 900)")
    setup = commands.add_parser("setup", help="write one folder per task")
    grade = commands.add_parser("grade", help="grade the solution.py in each folder")
    for p in (setup, grade):
        p.add_argument("folder", type=Path)
    for p in (run, setup, grade):
        p.add_argument("--task", action="append", metavar="ID", choices=[t.id for t in TASKS], help="only this task")
    args = parser.parse_args(argv)
    tasks: list[Task] = [get_task(i) for i in args.task] if args.task else TASKS

    if args.do == "setup":
        for task in tasks:
            workspace.write(task, args.folder / task.id)
        print(f"{len(tasks)} tasks in {args.folder}")
        return 0
    if args.do == "grade":
        found = {t.id: workspace.read(args.folder / t.id) for t in tasks}
        agent = Scripted(str(args.folder), {i: s for i, s in found.items() if s is not None})
        jobs = 4
    else:
        agent, jobs = workspace.Command(args.command, timeout=args.timeout), args.jobs
    with ThreadPoolExecutor(max(1, jobs)) as pool:
        return report(pool.map(partial(run_task, agent), tasks))


if __name__ == "__main__":
    sys.exit(main())
