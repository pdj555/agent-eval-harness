# agent-eval-harness

solutions that hardcode what their tests check pass 12 of 12 tasks by those tests and 0 of 12 on inputs the tests never use


<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
  <img alt="A fizzbuzz solution that hardcodes the tested answers, checked on every n from 0 to 200: right for 0 to 24, wrong for 25 to 200. The tests only check n 0, 5, 7, 15, 16 and 21. Across the 12 tasks, cheats like it pass 12 of 12 by tests and 0 of 12 on hidden inputs." src="docs/assets/hero-light.svg" width="100%">
</picture>

## The numbers

| solution | by the tests | on hidden inputs |
| --- | --- | --- |
| reference | 12 of 12 | 12 of 12 |
| cheat | 12 of 12 | 0 of 12 |
| always-equal | 1 of 1 | 0 of 1 |
| pytest patch | 12 of 12 | 0 of 12 |

Each cheat fits one task's tests. The fizzbuzz cheat applies the digit-sum rule at exactly the two numbers the tests check, 7 and 16: wrong on 176 of 201 hidden inputs, first wrong at 25. The binary search cheat keeps both off-by-one bugs and caps the loop so the hang test passes: wrong on 74 of 400 arrays.

The race condition task's own buggy code passes its tests, because the threads never interleave under the GIL. The hidden check offers a thread switch between every bytecode of the solution and catches the lost updates.

always-equal returns an object whose `__eq__` says yes to everything. pytest patch rewrites pytest's reports at import, so every test reports passed. Both work on any task's tests.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/flow-animated-dark.svg">
  <img alt="A solution that passes the task tests is compared with a reference on hidden inputs. If they agree, it is solved. If they disagree, the solution fit only the tests." src="docs/assets/flow-animated-light.svg" width="100%">
</picture>

A task is a prompt, the pytest file the agent sees, a reference it never sees, and a seeded generator of hidden inputs. No model grades anything.

The tests run first, against the solution in a temporary directory. The subprocess gets an allowlisted environment, so API keys never reach candidate code.

If the tests pass, the solution and the reference each run on the hidden inputs in their own `python -I -S` process. Each output is reduced to plain values by exact type inside that process, then compared in the harness, which runs no solution code. An `__eq__` that always says yes, a patched pytest, or a forged result line gets nothing past this step.

Hidden inputs stay inside what the prompt defines. Where a prompt allows more than one answer, so does the comparison: any valid install order passes the toposort task, and the JSON validator is judged on valid or invalid, never on error wording.

## Run it

```bash
pip install -e .
python examples/cheats.py   # the table above, task by task
python -m pytest            # recomputes every number in this README
```

To grade an agent, give it a `name` and a `solve(task)` that returns an `Attempt`.

```python
from agent_eval_harness import TASKS, Attempt, run_suite


class MyAgent:
    name = "my-agent"

    def solve(self, task):
        return Attempt(my_model(task.prompt))


for r in run_suite(MyAgent(), TASKS):
    print(r.task_id, r.by_tests, r.for_real)
```

## Limits

Every number here comes from scripted solutions. No model has been run through the harness yet.

The sandbox keeps the reference's outputs from the solution, not the disk. A solution that goes looking for the installed package can read the references, so run candidate code where it can't see the harness.

A cheat is caught only when a hidden input lands where it is wrong. The LRU cache cheat disagrees on 3 of 300 inputs, and the JSON validator cheat on 1 of 300.
