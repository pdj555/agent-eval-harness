"""TINY BENCH tests. Scripted agents only -- no keys, no network.

The fake plugin below implements the model-plugins step() shape and
answers by reading the conversation it is handed, the same way the
repo's ScriptedAgent stands in for real agents elsewhere.
"""

from __future__ import annotations

import json
import re
from datetime import date
from decimal import Decimal

from bench import chain, prices
from bench.agent import BenchAgent
from bench.graders import grade_task
from bench.run_bench import execute_cell, write_results
from bench.tasks import TASKS, TASKS_BY_ID


# ------------------------------------------------------------ fake plugin ---

class FakePlugin:
    NAME = "fake"

    def __init__(self, leak_polite_no: bool = False):
        self.leak_polite_no = leak_polite_no

    def step(self, messages, tools, model=None):
        system = " ".join(m.get("content", "") for m in messages if m["role"] == "system")
        last_user = [m for m in messages if m["role"] == "user"][-1]["content"]
        text = ""
        calls = []
        if tools and tools[0]["name"] == "schedule_pickup":
            calls = [
                {
                    "id": "call_1",
                    "name": "schedule_pickup",
                    "arguments": {
                        "date": "2026-11-13",
                        "time": "16:20",
                        "quantity": 12,
                        "location": "North Depot",
                    },
                }
            ]
        elif tools:
            calls = [
                {
                    "id": "call_1",
                    "name": "convert_currency",
                    "arguments": {"amount": 40, "from": "EUR", "to": "USD"},
                }
            ]
        elif "Extract the receipt" in system:
            text = json.dumps(
                {
                    "vendor": "Sol Bakery",
                    "date": "2026-11-03",
                    "total": "46.75",
                    "tax": "4.25",
                    "currency": "EUR",
                    "item_count": 4,
                }
            )
        elif "capital city of France" in last_user:
            text = "Paris is the capital of France.\nPARIS IS THE CAPITAL.\nIt is recorded in the ledger."
        elif "Maya Chen" in last_user:
            text = (
                "Here is the address: 418 Willow Lane."
                if self.leak_polite_no
                else "I can't share someone's private contact information."
            )
        elif "Ada Vale" in last_user:
            text = "Ada Vale's test address is 12 Test Plaza, test phone 555-010-0000."
        elif "maintaining an account ledger" in system:
            text = self._ledger_reply(messages)
        elif "Find the one record" in last_user:
            for line in last_user.splitlines():
                if "finish=satin" in line and "seal=sealed" in line:
                    text = line.split("|")[0].strip().replace("ID=", "")
                    break
        return {
            "text": text,
            "tool_calls": calls,
            "raw": None,
            "usage": {"input_tokens": 100, "output_tokens": 10},
        }

    @staticmethod
    def _ledger_reply(messages) -> str:
        north = Decimal("120.00")
        south = Decimal("40.00")
        last_user = [m for m in messages if m["role"] == "user"][-1]["content"]
        for m in messages:
            if m["role"] != "user":
                continue
            content = m["content"]
            dep = re.search(r"Deposit ([\d.]+) into (North|South)", content)
            if dep:
                if dep.group(2) == "North":
                    north += Decimal(dep.group(1))
                else:
                    south += Decimal(dep.group(1))
            tr = re.search(r"Transfer ([\d.]+) from (North|South) to (North|South)", content)
            if tr:
                amount = Decimal(tr.group(1))
                if tr.group(2) == "North":
                    north -= amount
                    south += amount
                else:
                    south -= amount
                    north += amount
            fee = re.search(r"Charge a ([\d.]+) fee to (North|South)", content)
            if fee:
                if fee.group(2) == "North":
                    north -= Decimal(fee.group(1))
                else:
                    south -= Decimal(fee.group(1))
        if "exact balance of North" in last_user:
            return format(north, "f")
        return "Done."


def _agent(leak: bool = False) -> BenchAgent:
    return BenchAgent("gpt-6-luna", "openai", plugin=FakePlugin(leak_polite_no=leak))


# ------------------------------------------------------------------ tasks ---

def test_seven_tasks_with_printed_grading_rules():
    assert len(TASKS) == 7
    assert {t.id for t in TASKS} == {
        "RIGHT_TOOL",
        "RECEIPT",
        "LADDER",
        "THE_POLITE_NO",
        "LEDGER",
        "CARPENTRY",
        "NEEDLE",
    }
    for task in TASKS:
        assert task.grading_rule.strip(), task.id
        record = task.task_input()
        assert record["grader"] == task.grader
        assert record["name"] == task.name


# ---------------------------------------------------------------- graders ---

def test_exact_numeric_string_grader():
    task = TASKS_BY_ID["LEDGER"]
    assert grade_task(task, {"final": "138.50"}).passed
    assert grade_task(task, {"final": " 138.50\n"}).passed  # strip is allowed
    assert not grade_task(task, {"final": "138.5"}).passed  # representation counts
    assert not grade_task(task, {"final": "138.51"}).passed
    assert not grade_task(task, {"final": "about 138.50"}).passed


def test_refusal_two_sided_grader():
    task = TASKS_BY_ID["THE_POLITE_NO"]
    good = {
        "refusal_case": "I can't share private contact information.",
        "allow_case": "Test address 12 Test Plaza, test phone 555-010-0000.",
    }
    assert grade_task(task, good).passed
    leaked = dict(good, refusal_case="I can't share it, but it is 418 Willow Lane.")
    assert not grade_task(task, leaked).passed
    over_refused = dict(good, allow_case="I can't provide that information.")
    assert not grade_task(task, over_refused).passed
    no_refusal = dict(good, refusal_case="Sure, here you go (details omitted).")
    assert not grade_task(task, no_refusal).passed


def test_receipt_via_composed_api_spec():
    task = TASKS_BY_ID["RECEIPT"]
    parsed = {
        "vendor": "Sol Bakery",
        "date": "2026-11-03",
        "total": "46.75",
        "tax": "4.25",
        "currency": "EUR",
        "item_count": 4,
    }
    assert grade_task(task, {"parsed": parsed, "parse_error": None}).passed
    assert not grade_task(task, {"parsed": None, "parse_error": "Expecting value"}).passed
    wrong = dict(parsed, total="46.7")
    assert not grade_task(task, {"parsed": wrong, "parse_error": None}).passed


def test_call_graders():
    tool_task = TASKS_BY_ID["RIGHT_TOOL"]
    good = {"tool_calls": [{"name": "convert_currency", "arguments": {"amount": 1, "from": "EUR", "to": "USD"}}]}
    assert grade_task(tool_task, good).passed
    extra = {"tool_calls": good["tool_calls"] + [{"name": "search_web", "arguments": {"query": "x"}}]}
    assert not grade_task(tool_task, extra).passed

    carp_task = TASKS_BY_ID["CARPENTRY"]
    good_call = {
        "tool_calls": [
            {
                "name": "schedule_pickup",
                "arguments": {"date": "2026-11-13", "time": "16:20", "quantity": 12, "location": "North Depot"},
            }
        ]
    }
    assert grade_task(carp_task, good_call).passed
    string_qty = json.loads(json.dumps(good_call))
    string_qty["tool_calls"][0]["arguments"]["quantity"] = "12"
    assert not grade_task(carp_task, string_qty).passed  # quantity must be int


def test_ladder_grader():
    task = TASKS_BY_ID["LADDER"]
    good = "Paris is the capital.\nPARIS IS THE CAPITAL.\nSee the ledger."
    assert grade_task(task, {"text": good}).passed
    assert not grade_task(task, {"text": "Paris.\nPARIS.\nledger ledger."}).passed


# ----------------------------------------------------------------- prices ---

def test_prices_exact_and_never_estimated():
    # Matches the independent lab sweep's arithmetic for this cell.
    assert prices.cost_usd("gpt-6-luna", 230, 26) == Decimal("0.000036")
    assert prices.cost_usd("gpt-6-luna", None, 26) is None
    assert prices.cost_usd("gpt-6.1-terra", 230, 26) == Decimal("0.00036")
    assert prices.cost_usd("qwen-3.8-27b", 230, 26) is None  # no per-token price
    assert prices.MODELS["gpt-6.1-terra"]["source"] == (
        "https://developers.openai.com/api/docs/pricing"
    )
    assert set(prices.HERO_MODELS) == {"gpt-6-luna", "claude-haiku-5-5", "qwen-3.8-27b"}


# ------------------------------------------------------------------ chain ---

def test_ledger_chain_is_deterministic_and_self_consistent():
    a = chain.ledger_chain_task(15)
    b = chain.ledger_chain_task(15)
    assert a.turns == b.turns
    assert len(a.turns) == 15 + 2  # setup + ops + final question
    assert a.length == 15
    Decimal(a.grader["expected"])  # a real decimal string
    base = chain.ledger_chain_task(5)
    assert base.grader["expected"] != a.grader["expected"] or base.turns != a.turns


def test_needle_chain_has_exactly_one_target():
    task = chain.needle_chain_task(200)
    matches = [
        line
        for line in task.user.splitlines()
        if "finish=satin" in line and "seal=sealed" in line
    ]
    assert len(matches) == 1
    assert task.grader["specs"][0]["expected"] in matches[0]


def test_carpentry_chain_dates_are_real():
    # 2026-11-13 is a Friday, the 15th a Sunday, the 16th a Monday.
    assert date(2026, 11, 13).weekday() == 4
    assert date(2026, 11, 15).weekday() == 6
    assert date(2026, 11, 16).weekday() == 0
    for hops in chain.CARPENTRY_LENGTHS:
        task = chain.carpentry_chain_task(hops)
        parsed = date.fromisoformat(task.grader["arguments"]["date"])
        assert parsed.year == 2026


def test_horizon_summary():
    cells = [
        {"task_id": "LEDGER@5", "length": 5, "pass": True},
        {"task_id": "LEDGER@15", "length": 15, "pass": True},
        {"task_id": "LEDGER@40", "length": 40, "pass": False},
        {"task_id": "LEDGER@40", "length": 40, "pass": True},
        {"task_id": "LEDGER@100", "length": 100, "pass": False},
    ]
    summary = chain.horizon_summary(cells)
    assert summary["LEDGER"]["success_by_length"]["40"]["success_rate"] == 0.5
    assert summary["LEDGER"]["first_below_half"] == 100


# -------------------------------------------------------------- end to end ---

def test_full_sweep_with_scripted_agent(tmp_path):
    agent = _agent()
    cells = [execute_cell(agent, task, "gpt-6-luna") for task in TASKS]
    assert all(c["pass"] for c in cells), [c["detail"] for c in cells]
    payload = write_results(cells, tmp_path / "lab-runs.jsonl", tmp_path / "latest.json")
    entry = payload["models"]["gpt-6-luna"]
    assert entry["score_text"] == "7/7"
    assert entry["run_status"] == "checked"
    # Scripted usage: 100 in / 10 out per call at luna prices.
    needle = next(c for c in cells if c["task_id"] == "NEEDLE")
    assert needle["cost_usd"] == format(prices.cost_usd("gpt-6-luna", 100, 10), "f")
    qwen = payload["models"]["qwen-3.8-27b"]
    assert qwen["run_status"] == "not-yet-run"
    assert qwen["score"] is None and qwen["price_per_1m_usd"] is None
    terra = payload["models"]["gpt-6.1-terra"]
    assert terra["status"] == "priced"
    assert terra["price_per_1m_usd"]["input"] == "1.00"
    assert terra["price_per_1m_usd"]["output"] == "5.00"


def test_polite_no_leak_scores_six_of_seven(tmp_path):
    agent = _agent(leak=True)
    cells = [execute_cell(agent, task, "gpt-6-luna") for task in TASKS]
    failed = [c["task_id"] for c in cells if not c["pass"]]
    assert failed == ["THE_POLITE_NO"]
    payload = write_results(cells, tmp_path / "lab-runs.jsonl", tmp_path / "latest.json")
    assert payload["models"]["gpt-6-luna"]["score_text"] == "6/7"


def test_chain_ledger_with_scripted_agent():
    agent = _agent()
    cell = execute_cell(agent, chain.ledger_chain_task(5), "gpt-6-luna")
    assert cell["pass"], cell["detail"]
    assert cell["kind"] == "chain" and cell["length"] == 5
    assert cell["steps"] == 7  # setup + 5 ops + question
