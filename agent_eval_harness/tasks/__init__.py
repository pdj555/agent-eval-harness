"""The twelve tasks. Each defines its prompt, visible tests, reference and hidden inputs."""

from __future__ import annotations

from ..task import Task
from . import (
    balanced_parens,
    consolidate_order_module,
    csv_summary,
    dependency_toposort,
    fix_binary_search,
    fix_misleading_traceback,
    fix_race_condition,
    fizzbuzz_plus,
    json_schema_validator,
    log_parser_aggregator,
    lru_cache,
    retry_backoff,
)

TASKS: list[Task] = [
    m.TASK
    for m in (
        fizzbuzz_plus,
        fix_binary_search,
        retry_backoff,
        lru_cache,
        csv_summary,
        balanced_parens,
        fix_misleading_traceback,
        consolidate_order_module,
        dependency_toposort,
        fix_race_condition,
        json_schema_validator,
        log_parser_aggregator,
    )
]


def get_task(task_id: str) -> Task:
    for t in TASKS:
        if t.id == task_id:
            return t
    raise KeyError(f"unknown task: {task_id}")
