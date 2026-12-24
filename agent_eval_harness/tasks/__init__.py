"""The nineteen tasks. Each defines its prompt, visible tests, reference and hidden inputs."""

from __future__ import annotations

from ..task import Task
from . import (
    alert_pages,
    balanced_parens,
    battery_profit,
    bet_size,
    consolidate_order_module,
    csv_summary,
    dependency_toposort,
    election_winner,
    fix_binary_search,
    fix_misleading_traceback,
    fix_race_condition,
    fix_raft_cluster,
    fizzbuzz_plus,
    gas_fees,
    json_schema_validator,
    log_parser_aggregator,
    lru_cache,
    retry_backoff,
    trade_signal,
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
        bet_size,
        battery_profit,
        gas_fees,
        election_winner,
        trade_signal,
        alert_pages,
        fix_raft_cluster,
    )
]


def get_task(task_id: str) -> Task:
    for t in TASKS:
        if t.id == task_id:
            return t
    raise KeyError(f"unknown task: {task_id}")
