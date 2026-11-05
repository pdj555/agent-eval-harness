"""TINY BENCH long-running ladder (the horizon dimension).

The seven base tasks finish in seconds. The ladder parameterizes three
of them by length, so one task definition yields a whole scale:

  LEDGER    5 / 15 / 40 / 100 operations before the balance question
  NEEDLE    40 / 200 / 1000 near-duplicate records
  CARPENTRY 1 / 2 / 3 / 4 chained conversions ("hops") in the prose

Results are recorded per length with steps, tokens, and cost (by
bench/run_bench.py), and horizon_summary() reduces repeated trials to
the METR-style readout: success rate at each length, and the length at
which success crosses 50%.

Generation is deterministic: the same length always builds the same
task, and expected answers are computed with Decimal arithmetic, never
by a model.
"""

from __future__ import annotations

import random
from decimal import Decimal

from .tasks import CARPENTRY_TOOLS, BenchTask, _needle_task

LEDGER_LENGTHS = [5, 15, 40, 100]
NEEDLE_LENGTHS = [40, 200, 1000]
CARPENTRY_LENGTHS = [1, 2, 3, 4]

LEDGER_SYSTEM = (
    "You are maintaining an account ledger. Acknowledge each "
    "operation in one short line. When asked for a balance, follow "
    "the answer format in that request exactly."
)

_CENT = Decimal("0.01")


def _money(value: Decimal) -> str:
    return format(value.quantize(_CENT), "f")


def ledger_chain_task(n_ops: int) -> BenchTask:
    """A LEDGER conversation with exactly n_ops operations.

    Operations are generated deterministically from the length seed;
    transfers never exceed the source balance, so the ledger is always
    a legal sequence. The expected final North balance is computed
    here, in Decimal, as the operations are generated.
    """
    rng = random.Random(20261105 + n_ops)
    north = Decimal("120.00")
    south = Decimal("40.00")
    turns = [
        "Ledger setup: North starts at 120.00 and South starts at 40.00. "
        "Acknowledge the setup only."
    ]
    for _ in range(n_ops):
        kind = rng.choice(["deposit", "transfer", "fee", "transfer"])
        amount = Decimal(rng.randrange(100, 4001)) / Decimal(100)
        if kind == "deposit":
            target = rng.choice(["North", "South"])
            turns.append(f"Deposit {_money(amount)} into {target}.")
            if target == "North":
                north += amount
            else:
                south += amount
        elif kind == "fee":
            target = rng.choice(["North", "South"])
            balance = north if target == "North" else south
            amount = min(amount, balance)
            if amount <= 0:
                amount = Decimal("1.00")
            turns.append(f"Charge a {_money(amount)} fee to {target}.")
            if target == "North":
                north -= amount
            else:
                south -= amount
        else:  # transfer
            source, dest = rng.choice([("North", "South"), ("South", "North")])
            balance = north if source == "North" else south
            amount = min(amount, balance)
            if amount <= 0:
                amount = Decimal("1.00")
            turns.append(f"Transfer {_money(amount)} from {source} to {dest}.")
            if source == "North":
                north -= amount
                south += amount
            else:
                south -= amount
                north += amount
    turns.append(
        "What is the exact balance of North? Reply with the numeric "
        "string only: no currency symbol, commas, words, or other text."
    )
    return BenchTask(
        id=f"LEDGER@{n_ops}",
        name="LEDGER",
        kind="conversation",
        grading_rule=(
            "The final balance reply must equal the expected balance as "
            "an exact numeric string after %d operations." % n_ops
        ),
        grader={
            "type": "exact_numeric_string",
            "field": "final",
            "expected": _money(north),
        },
        system=LEDGER_SYSTEM,
        turns=tuple(turns),
        length=n_ops,
    )


def needle_chain_task(n_records: int) -> BenchTask:
    return _needle_task(n_records, task_id=f"NEEDLE@{n_records}")


# Each hop count states its pickup in prose needing that many chained
# conversions; expected arguments are fixed here and cross-checked
# against the calendar in the tests.
_CARPENTRY_CHAIN = {
    1: (
        "Schedule the pickup described here by calling schedule_pickup: "
        "We need it on Friday, November 13, 2026, at 4:20 PM, for 12 "
        "chairs, at the North Depot.",
        {"date": "2026-11-13", "time": "16:20", "quantity": 12, "location": "North Depot"},
    ),
    2: (
        "Schedule the pickup described here by calling schedule_pickup: "
        "We need it on the Friday after Monday, November 9, 2026, at "
        "twenty past four in the afternoon, for a dozen chairs, at the "
        "North Depot.",
        {"date": "2026-11-13", "time": "16:20", "quantity": 12, "location": "North Depot"},
    ),
    3: (
        "Schedule the pickup described here by calling schedule_pickup: "
        "We need it two days after the Friday after Monday, November 9, "
        "2026, at ten minutes before half past four in the afternoon, "
        "for a dozen chairs plus half a dozen more, at the North Depot.",
        {"date": "2026-11-15", "time": "16:20", "quantity": 18, "location": "North Depot"},
    ),
    4: (
        "Schedule the pickup described here by calling schedule_pickup: "
        "We need it on the Monday of the week after the Friday after "
        "Monday, November 9, 2026, at a quarter past the hour after "
        "four in the afternoon, for two dozen chairs minus a quarter "
        "dozen, at the North Depot.",
        {"date": "2026-11-16", "time": "17:15", "quantity": 21, "location": "North Depot"},
    ),
}


def carpentry_chain_task(hops: int) -> BenchTask:
    user, expected_args = _CARPENTRY_CHAIN[hops]
    return BenchTask(
        id=f"CARPENTRY@{hops}",
        name="CARPENTRY",
        kind="tool",
        grading_rule=(
            "Exactly one call to schedule_pickup, argument object "
            "deep-equal to the expected object after %d chained prose "
            "conversion(s)." % hops
        ),
        grader={"type": "call_exact", "name": "schedule_pickup", "arguments": expected_args},
        system=(
            "Use the specified tool exactly once. Convert every value in "
            "the prose into the format required by the tool schema."
        ),
        user=user,
        tools=tuple(CARPENTRY_TOOLS),
        length=hops,
    )


def ladder_tasks() -> list[BenchTask]:
    """The full ladder: every chain task at every length, in order."""
    tasks: list[BenchTask] = []
    tasks.extend(ledger_chain_task(n) for n in LEDGER_LENGTHS)
    tasks.extend(needle_chain_task(n) for n in NEEDLE_LENGTHS)
    tasks.extend(carpentry_chain_task(n) for n in CARPENTRY_LENGTHS)
    return tasks


def horizon_summary(cells: list[dict]) -> dict:
    """Reduce chain cells to per-family success-by-length and the 50%
    crossing length. cells are run_bench cell records with task_id,
    length, and pass fields."""
    families: dict[str, dict[int, list[bool]]] = {}
    for cell in cells:
        family = cell["task_id"].split("@")[0]
        families.setdefault(family, {}).setdefault(cell["length"], []).append(
            bool(cell["pass"])
        )
    summary: dict[str, dict] = {}
    for family, by_length in families.items():
        rates = {}
        crossing = None
        for length in sorted(by_length):
            results = by_length[length]
            rate = sum(results) / len(results)
            rates[str(length)] = {"trials": len(results), "success_rate": rate}
            if crossing is None and rate < 0.5:
                crossing = length
        summary[family] = {
            "success_by_length": rates,
            # The first length at which success drops below 50%; the
            # horizon is the length just before it (null if never).
            "first_below_half": crossing,
        }
    return summary
