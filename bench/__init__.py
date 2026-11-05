"""TINY BENCH: real-model agentic evals for tiny, cheap models.

Seven deterministic tasks (tasks.py), graded by code (graders.py,
composed with api/app/graders.py), priced from a verified table
(prices.py), executed through the model-plugins bridge (agent.py) so
no provider key ever enters this repo, with a long-running ladder
(chain.py) and a CLI (run_bench.py) that records every run to
bench/results/lab-runs.jsonl and bench/results/latest.json.
"""
