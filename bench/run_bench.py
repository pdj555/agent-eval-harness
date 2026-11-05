"""TINY BENCH CLI.

  python -m bench.run_bench --model gpt-6-luna [--task LEDGER] [--repeats 3]
  python -m bench.run_bench --model gpt-6-luna --chain [--top-repeats 3]

Runs the seven bench tasks (bench/tasks.py) and, with --chain, the
long-running ladder (bench/chain.py) for the named model, through the
model-plugins bridge (bench/agent.py). Providers are called from the
harness side only; no key ever enters this repo.

Every cell is appended to bench/results/lab-runs.jsonl (the history.py
pattern: one JSON line per scored run) and bench/results/latest.json
is rewritten as the merged record the page renders: per-model score
n/7, totals, per-task cells, hero models marked, and roster models
with no runs yet rendered as not-yet-run -- no score, no estimate.

Cell records are RunResult-shaped (harness/runner.py): task_id,
agent_name, solved, detail, latency, steps, input/output tokens,
cost_usd -- plus the bench's grader checks and the raw response.
A provider error is retried once per cell, then recorded as the
cell's result. Tokens a provider omits stay null; cost is then null.
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from . import chain as chain_mod
from . import prices
from .agent import BenchAgent
from .graders import grade_task
from .tasks import TASKS, TASKS_BY_ID

RESULTS_DIR = Path(__file__).resolve().parent / "results"
LATEST_PATH = RESULTS_DIR / "latest.json"
LOG_PATH = RESULTS_DIR / "lab-runs.jsonl"

TRUTH_LINE = (
    "CHECKED runs executed on the author's own API keys through "
    "model-plugins and are shown from their logs. Nothing on this "
    "page is simulated."
)


# ------------------------------------------------------------ execution ---

def execute_cell(agent: BenchAgent, task, model: str, repeat: int = 1) -> dict:
    """One cell, at most one retry of the whole cell on provider error."""
    started = time.perf_counter()
    attempts = 0
    while True:
        attempts += 1
        try:
            executed = agent.execute_task(task)
            calls = executed["calls"]
            grade = grade_task(task, executed["outcome"])
            if any(c.input_tokens is None or c.output_tokens is None for c in calls):
                input_tokens = output_tokens = None
            else:
                input_tokens = sum(c.input_tokens for c in calls)
                output_tokens = sum(c.output_tokens for c in calls)
            cost = prices.cost_usd(model, input_tokens, output_tokens)
            return {
                "model": model,
                "provider": prices.provider_for(model),
                "task_id": task.id,
                "task_name": task.name,
                "kind": "chain" if task.length is not None else "task",
                "length": task.length,
                "repeat": repeat,
                "status": "pass" if grade.passed else "fail",
                "pass": bool(grade.passed),
                "solved": bool(grade.passed),
                "detail": grade.detail,
                "checks": grade.checks,
                "latency_ms": sum(c.elapsed_ms for c in calls),
                "steps": len(calls),
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cost_usd": format(cost, "f") if cost is not None else None,
                "cost_arithmetic": prices.cost_arithmetic(model, input_tokens, output_tokens),
                "attempts": attempts,
                "response": executed["response"],
                "provider_calls": [c.record() for c in calls],
                "error": None,
            }
        except Exception as exc:  # provider failure: one retry, then record
            if attempts >= 2:
                return {
                    "model": model,
                    "provider": prices.provider_for(model),
                    "task_id": task.id,
                    "task_name": task.name,
                    "kind": "chain" if task.length is not None else "task",
                    "length": task.length,
                    "repeat": repeat,
                    "status": "error",
                    "pass": False,
                    "solved": False,
                    "detail": f"provider error: {exc}",
                    "checks": {},
                    "latency_ms": int(round((time.perf_counter() - started) * 1000)),
                    "steps": 0,
                    "input_tokens": None,
                    "output_tokens": None,
                    "cost_usd": None,
                    "cost_arithmetic": None,
                    "attempts": attempts,
                    "response": None,
                    "provider_calls": [],
                    "error": f"{type(exc).__name__}: {exc}",
                }


# -------------------------------------------------------------- results ---

def _git_sha() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(Path(__file__).resolve().parent.parent),
            capture_output=True,
            text=True,
            timeout=10,
        )
        return out.stdout.strip() or None
    except Exception:
        return None


def _model_entry(model: str, cells: list[dict], chain_cells: list[dict]) -> dict:
    info = prices.MODELS[model]
    entry = {
        "provider": info["provider"],
        "hero": info["hero"],
        "status": info["status"],
        "price_per_1m_usd": (
            {
                "input": format(info["input_per_1m"], "f"),
                "output": format(info["output_per_1m"], "f"),
                "source": info["source"],
                "read_date": info["read_date"],
            }
            if info["input_per_1m"] is not None
            else None
        ),
    }
    if not cells and not chain_cells:
        entry.update(
            {
                "run_status": "not-yet-run",
                "score": None,
                "score_text": None,
                "total_cost_usd": None,
                "median_ms": None,
                "cells": [],
                "chains": {},
            }
        )
        return entry
    latest_by_task: dict[str, dict] = {}
    for cell in cells:
        latest_by_task[cell["task_id"]] = cell
    task_cells = [latest_by_task[t.id] for t in TASKS if t.id in latest_by_task]
    score = sum(1 for c in task_cells if c["pass"])
    costs = [Decimal(c["cost_usd"]) for c in task_cells if c["cost_usd"] is not None]
    entry.update(
        {
            "run_status": "checked",
            "score": score,
            "n_tasks": len(task_cells),
            "score_text": f"{score}/{len(task_cells)}" if task_cells else None,
            "total_cost_usd": format(sum(costs, Decimal(0)), "f") if costs else None,
            "total_cost_complete": len(costs) == len(task_cells) and bool(task_cells),
            "median_ms": statistics.median(c["latency_ms"] for c in task_cells)
            if task_cells
            else None,
            "cells": task_cells,
            "chains": _chain_record(chain_cells),
        }
    )
    return entry


def _chain_record(chain_cells: list[dict]) -> dict:
    by_key: dict[tuple[str, int], list[dict]] = {}
    for cell in chain_cells:
        by_key.setdefault((cell["task_id"], cell["length"]), []).append(cell)
    record: dict[str, dict] = {}
    flat = []
    for (task_id, length), cells in sorted(by_key.items()):
        family = task_id.split("@")[0]
        costs = [Decimal(c["cost_usd"]) for c in cells if c["cost_usd"] is not None]
        record.setdefault(family, {})[str(length)] = {
            "task_id": task_id,
            "trials": len(cells),
            "passes": sum(1 for c in cells if c["pass"]),
            "success_rate": sum(1 for c in cells if c["pass"]) / len(cells),
            "median_ms": statistics.median(c["latency_ms"] for c in cells),
            "median_steps": statistics.median(c["steps"] for c in cells),
            "total_cost_usd": format(sum(costs, Decimal(0)), "f") if costs else None,
            "cells": cells,
        }
        flat.extend(cells)
    record["_horizon"] = chain_mod.horizon_summary(flat)
    return record


def write_results(new_cells: list[dict], log_path: Path = LOG_PATH, latest_path: Path = LATEST_PATH):
    """Append cells to the JSONL lab log; rewrite merged latest.json."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as log:
        for cell in new_cells:
            log.write(json.dumps({"event": "cell", **cell}, ensure_ascii=False) + "\n")

    # Merge with every cell the bench has ever logged, per model.
    all_cells: list[dict] = []
    if log_path.exists():
        for line in log_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("event") == "cell":
                all_cells.append(record)

    models: dict[str, dict] = {}
    for model in prices.ROSTER:
        task_cells = [
            c for c in all_cells if c["model"] == model and c.get("kind") == "task"
        ]
        chain_cells = [
            c for c in all_cells if c["model"] == model and c.get("kind") == "chain"
        ]
        models[model] = _model_entry(model, task_cells, chain_cells)

    payload = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "truth_line": TRUTH_LINE,
        "hero_models": prices.HERO_MODELS,
        "models": models,
        "tasks": [
            {"id": t.id, "name": t.name, "grading_rule": t.grading_rule}
            for t in TASKS
        ],
        "lab_runs_log": "bench/results/lab-runs.jsonl",
    }
    latest_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return payload


# ------------------------------------------------------------------ CLI ---

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bench.run_bench", description="TINY BENCH")
    parser.add_argument("--model", action="append", required=True, help="model id; repeatable")
    parser.add_argument("--task", default=None, help="run only this task id")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--chain", action="store_true", help="also run the long-running ladder")
    parser.add_argument(
        "--top-repeats",
        type=int,
        default=1,
        help="repeats at each ladder family's top length (chain only)",
    )
    args = parser.parse_args(argv)

    for model in args.model:
        if model not in prices.MODELS:
            print(f"unknown model: {model}", file=sys.stderr)
            return 2

    cells: list[dict] = []
    for model in args.model:
        provider = prices.provider_for(model)
        agent = BenchAgent(model, provider)
        if args.task:
            task_ids = [args.task]
            selected = []
            for tid in task_ids:
                if tid in TASKS_BY_ID:
                    selected.append(TASKS_BY_ID[tid])
                else:
                    chain_tasks = {t.id: t for t in chain_mod.ladder_tasks()}
                    if tid in chain_tasks:
                        selected.append(chain_tasks[tid])
                    else:
                        print(f"unknown task: {tid}", file=sys.stderr)
                        return 2
        else:
            selected = list(TASKS)
        for task in selected:
            for repeat in range(1, args.repeats + 1):
                cell = execute_cell(agent, task, model, repeat)
                cell["ts"] = datetime.now().astimezone().isoformat(timespec="seconds")
                cells.append(cell)
                print(
                    "%s | %s | %s | %d ms | in=%s out=%s | cost=%s"
                    % (
                        model,
                        task.id,
                        cell["status"],
                        cell["latency_ms"],
                        cell["input_tokens"],
                        cell["output_tokens"],
                        cell["cost_usd"],
                    ),
                    flush=True,
                )
        if args.chain:
            ladder = chain_mod.ladder_tasks()
            top_lengths = {
                "LEDGER": max(chain_mod.LEDGER_LENGTHS),
                "NEEDLE": max(chain_mod.NEEDLE_LENGTHS),
                "CARPENTRY": max(chain_mod.CARPENTRY_LENGTHS),
            }
            for task in ladder:
                family = task.id.split("@")[0]
                repeats = (
                    args.top_repeats
                    if task.length == top_lengths[family]
                    else args.repeats
                )
                for repeat in range(1, repeats + 1):
                    cell = execute_cell(agent, task, model, repeat)
                    cell["ts"] = datetime.now().astimezone().isoformat(timespec="seconds")
                    cells.append(cell)
                    print(
                        "%s | %s | %s | %d ms | steps=%d | in=%s out=%s | cost=%s"
                        % (
                            model,
                            task.id,
                            cell["status"],
                            cell["latency_ms"],
                            cell["steps"],
                            cell["input_tokens"],
                            cell["output_tokens"],
                            cell["cost_usd"],
                        ),
                        flush=True,
                    )

    payload = write_results(cells)
    print(
        json.dumps(
            {
                "latest": str(LATEST_PATH),
                "log": str(LOG_PATH),
                "scores": {
                    m: payload["models"][m]["score_text"] for m in args.model
                },
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
