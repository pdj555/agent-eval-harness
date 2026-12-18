# Evidence

Repository: https://github.com/pdj555/agent-eval-harness

## What it does

`agent-eval-harness` checks whether a coding solution only fits the tests it can see.

Each task gives the solution a prompt and a test file. The harness also holds a reference solution and generates inputs the solution never sees. It runs the visible tests first. If they pass, it runs the solution and the reference on the hidden inputs in separate isolated Python processes and compares plain outputs. No model grades the result.

The point is the split between two results: solved by the visible tests, and solved on hidden inputs.

## Verified state

Checked on December 17, 2026 against `main` at commit `88ef1e6e1c673705c12bf79ec3d0b34616e5e1d9`.

- The repository is public.
- Pull request 5, "Make a clean install reproduce the README, and prove it in CI," merged on December 16, 2026. Its merge commit is `8867edfb7fe6eadcf981b36de95e4cd81e3e4cec`.
- Pull request 6, "Give every task a hidden check that a cheat can't talk past," merged on December 16, 2026. Its merge commit is the current `main` commit above.
- GitHub CI run 49796347681 for that commit completed with success on December 16, 2026. The passing jobs were tests on Python 3.11, tests on Python 3.14, and the README run on a clean install.
- A local check of the same commit on December 17, 2026 returned `54 passed`. Ruff check passed, and Ruff format check passed with 24 files already formatted.
- The example run at the same commit returned: reference solved 12 of 12 by tests and 12 of 12 on hidden inputs; cheat solved 12 of 12 by tests and 0 of 12 on hidden inputs; always equal solved 1 of 1 by tests and 0 of 1 on hidden inputs; pytest patch solved 12 of 12 by tests and 0 of 12 on hidden inputs.

## Limits

- Every result above comes from scripted solutions. No model has been run through the harness yet.
- No external user or adoption claim is made here.
- Candidate code should run where it cannot see the installed harness. A solution that goes looking for the package can read the reference material.

## Source links

- Repository: https://github.com/pdj555/agent-eval-harness
- Current commit: https://github.com/pdj555/agent-eval-harness/commit/88ef1e6e1c673705c12bf79ec3d0b34616e5e1d9
- Pull request 5: https://github.com/pdj555/agent-eval-harness/pull/5
- Pull request 6: https://github.com/pdj555/agent-eval-harness/pull/6
- CI run: https://github.com/pdj555/agent-eval-harness/actions/runs/49796347681
