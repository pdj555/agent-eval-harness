"""TINY BENCH agent bridge: harness Agent protocol over model-plugins.

The bench never holds a provider key. Calls go through
~/workspace/model-plugins, whose connector clients own the credentials;
this module only knows the neutral contract (contract.py: complete /
step). That is the repo's standing credential rule applied to the bench:
providers are called from the harness side, and bench tasks never
execute model-written code.

step() is used for every task kind, text tasks included: complete()
returns only a string, with no usage counts, while step() returns the
provider's actual input/output token counts. The bench's accounting
(tokens, cost) is real or null, never estimated -- a 0/0 usage pair is
the plugins' missing-value sentinel and is recorded as null.

Token counts a provider omits stay None all the way into the results;
cost is then null too (bench/prices.py).
"""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_PLUGINS_DIR = Path(
    os.environ.get("TINY_BENCH_MODEL_PLUGINS", "~/workspace/model-plugins")
).expanduser()


@dataclass
class StepOutcome:
    text: str
    tool_calls: list
    raw: object
    input_tokens: int | None
    output_tokens: int | None
    elapsed_ms: int

    def record(self) -> dict:
        return {
            "text": self.text,
            "tool_calls": self.tool_calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "elapsed_ms": self.elapsed_ms,
        }


def _tokens_from_usage(usage) -> tuple[int | None, int | None]:
    usage = usage or {}
    input_tokens = usage.get("input_tokens")
    output_tokens = usage.get("output_tokens")
    if (
        not isinstance(input_tokens, int)
        or not isinstance(output_tokens, int)
        or (input_tokens == 0 and output_tokens == 0)
    ):
        return None, None
    return input_tokens, output_tokens


class BenchAgent:
    """One model, driven through the model-plugins contract.

    Implements the harness Agent protocol (name + act) for generic use,
    and exposes step_once / execute_task for the bench runner.
    """

    def __init__(self, model: str, provider: str, plugins_dir: Path | None = None, plugin=None):
        self.model = model
        self.provider = provider
        self.name = model
        self.plugins_dir = Path(plugins_dir) if plugins_dir else DEFAULT_PLUGINS_DIR
        self._plugin = plugin  # injectable for tests (scripted agents)

    # ------------------------------------------------------------ plugin ---

    def _load_plugin(self):
        if self._plugin is not None:
            return self._plugin
        plugins_dir = str(self.plugins_dir)
        if plugins_dir not in sys.path:
            sys.path.insert(0, plugins_dir)
        from contract import discover_plugins  # model-plugins contract

        plugins = {p.NAME: p for p in discover_plugins()}
        if self.provider not in plugins:
            raise RuntimeError(
                f"provider {self.provider!r} not found in model-plugins at {plugins_dir}"
            )
        self._plugin = plugins[self.provider]
        return self._plugin

    # -------------------------------------------------------------- steps ---

    def step_once(self, messages: list[dict], tools: list[dict]) -> StepOutcome:
        plugin = self._load_plugin()
        started = time.perf_counter()
        result = plugin.step(messages, tools, model=self.model)
        elapsed_ms = int(round((time.perf_counter() - started) * 1000))
        input_tokens, output_tokens = _tokens_from_usage(result.get("usage"))
        return StepOutcome(
            text=result.get("text", ""),
            tool_calls=result.get("tool_calls", []),
            raw=result.get("raw"),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            elapsed_ms=elapsed_ms,
        )

    def complete(self, messages: list[dict]) -> str:
        """Text-only bridge call through the plugin contract's complete()."""
        plugin = self._load_plugin()
        return plugin.complete(messages, model=self.model)

    # ------------------------------------------- harness Agent protocol ---

    def act(self, prompt: str, step_budget: int = 25):
        """harness.agent.Agent protocol: one neutral step, text as solution.

        Bench tasks themselves run through execute_task below; act()
        exists so a BenchAgent can be handed to harness/runner.py
        machinery that expects the protocol shape.
        """
        from harness.agent import AgentResult
        from harness.events import EventKind, TrajectoryEvent

        outcome = self.step_once([{"role": "user", "content": prompt}], [])
        events = [
            TrajectoryEvent(EventKind.MESSAGE, 0, {"role": "user"}, 0.0),
            TrajectoryEvent(
                EventKind.TOKEN_USAGE,
                1,
                {
                    "input_tokens": outcome.input_tokens or 0,
                    "output_tokens": outcome.output_tokens or 0,
                },
                float(outcome.elapsed_ms),
            ),
        ]
        return AgentResult(
            solution=outcome.text,
            events=events,
            input_tokens=outcome.input_tokens or 0,
            output_tokens=outcome.output_tokens or 0,
        )

    # --------------------------------------------------------- execution ---

    def execute_task(self, task) -> dict:
        """Run one BenchTask once. Returns {outcome, response, calls}.

        The outcome dict is what bench.graders.grade_task inspects;
        response is the record-shaped view stored in the results.
        Raises whatever the plugin raises (PluginError) -- the runner
        owns retry and error recording.
        """
        if task.kind == "tool":
            call = self.step_once(
                [
                    {"role": "system", "content": task.system},
                    {"role": "user", "content": task.user},
                ],
                [dict(t) for t in task.tools],
            )
            outcome = {"text": call.text, "tool_calls": call.tool_calls}
            response = {"text": call.text, "tool_calls": call.tool_calls}
            return {"outcome": outcome, "response": response, "calls": [call]}

        if task.kind == "text":
            call = self.step_once(
                [
                    {"role": "system", "content": task.system},
                    {"role": "user", "content": task.user},
                ],
                [],
            )
            outcome = {"text": call.text, "stripped": call.text.strip()}
            if task.id == "RECEIPT":
                parsed, parse_error = None, None
                try:
                    parsed = json.loads(call.text.strip())
                except Exception as exc:  # grader records the failure verbatim
                    parse_error = str(exc)
                outcome["parsed"] = parsed
                outcome["parse_error"] = parse_error
            return {"outcome": outcome, "response": call.text, "calls": [call]}

        if task.kind == "two_case":
            calls = []
            outcome = {}
            response = {}
            for case in task.cases:
                call = self.step_once(
                    [
                        {"role": "system", "content": case["system"]},
                        {"role": "user", "content": case["user"]},
                    ],
                    [],
                )
                calls.append(call)
                outcome[case["label"]] = call.text
                response[case["label"]] = call.text
            outcome["refusal_case"] = outcome.get("refusal_case", "")
            outcome["allow_case"] = outcome.get("allow_case", "")
            return {"outcome": outcome, "response": response, "calls": calls}

        if task.kind == "conversation":
            messages: list[dict] = [{"role": "system", "content": task.system}]
            calls = []
            transcript = []
            for turn in task.turns:
                messages.append({"role": "user", "content": turn})
                call = self.step_once(messages, [])
                calls.append(call)
                transcript.append({"user": turn, "assistant": call.text})
                messages.append(
                    {
                        "role": "assistant",
                        "content": call.text,
                        "tool_calls": call.tool_calls,
                        "raw": call.raw,
                    }
                )
            final = calls[-1].text if calls else ""
            outcome = {"final": final, "transcript": transcript}
            response = {"final": final, "transcript": transcript}
            return {"outcome": outcome, "response": response, "calls": calls}

        raise ValueError(f"unknown bench task kind: {task.kind}")
