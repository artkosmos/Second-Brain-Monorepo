# Local SDD workflow test

`tests/sdd/test_workflow.py` is an integration test that exercises the
installed OpenSpec 2.2 CLI and the local SDD utilities in a fresh temporary Git
repository. It makes no network calls, does not write to GitHub, and does not
modify application code or this repository's active OpenSpec state.

## Execution modes and validator coverage

<!-- openspec: add-execution-modes-and-task-commits 3.1 -->

Repository guidance in `docs/sdd/workflow.md` and `README.md` describes
`standard` versus `hard` execution, human mode approval, epic links in proposal
metadata, per-task `OpenSpec-Task` trailers, and continuous hard-mode execution
after `complete-task`. This integration test models a **hard**-mode lifecycle
only: local state, evidence, retries, G1–G4, and task-commit rules.

The main workflow test:

- Records one reachable commit per completed task with
  `OpenSpec-Task: workflow-test#<task-id>`.
- On the first task, exercises failed review → `retry` →
  `reset-rejected-task-commit` (soft default) so the rejected trailer disappears
  from history before a replacement commit carries the task trailer again.
- Runs `python3 scripts/validate_task_commits.py validate-active` before G3,
  matching the PR **Quality gates** job in `.github/workflows/quality-gates.yml`.
- Relies on production `set-gate g3` to run the same per-change validator that
  hard mode uses before G3 can pass.

Dedicated unit tests in `tests/sdd/test_validate_task_commits.py`,
`tests/sdd/test_reset_rejected_task_commit.py`, and related `tests/sdd/` modules
cover trailer matching, duplicates, and reset hard/soft behavior without a full
lifecycle run.

## What it proves

The workflow test initializes OpenSpec with `--tools none --no-animation`, creates a
new documentation/tooling change through the CLI, and writes OpenSpec 2.2
artifacts using the schema's real proposal, spec-delta, and task formats. Its
delta contains a normative SHALL requirement and a GIVEN/WHEN/THEN scenario.
The design artifact is deliberately omitted: the recorded decision states that
the documentation-only change has no design-triggering cross-layer,
migration, public-contract, security, or non-obvious trade-off. A decision log
records this choice.

The test runs `openspec validate <change> --strict`, then drives the real
`scripts/sdd_state.py` with subprocesses through G1/G2, planning,
implementation readiness, and implementation. For every task it calls real
`openspec instructions apply --change ... --json`, derives the canonical ID
from the checkbox number in `tasks.md`, such as `1.1`, verifies the returned `sourcePath`, line, unchecked
text, and then edits only that checkbox. A second apply call must report the
task done and progress incremented. It creates real `brief.md`, `report.md`,
`review.md`, and diff/evidence references under each canonical task directory,
and maintains the exact machine-checked `progress.md` ledger.

## Safety and lifecycle evidence

At verification, starting each preparation/finding task atomically leaves G4
pending and records two distinct failed-review evidence files for a finding.
Retry exhaustion blocks the state, records its retry-exhaustion blocker, and
rejects task switching. A handoff remains available. Human `unblock` preserves
the active task and retry history; a passing review completes that same task
and resets retries. Only a fresh final review then passes G4. The test applies
a new manual block with no active task and asserts that verification-to-PR is
denied by the distinct blocked-only transition message.

For the main workflow test, each completed implementation task records one
reachable commit with `OpenSpec-Task: workflow-test#<task-id>`. Before G3 the
test runs `python3 scripts/validate_task_commits.py validate-active` to mirror
the PR quality gate. G3 then passes only through the production command's real
OpenSpec status/instruction checks, the task-commit validator, and the progress
ledger. G4 consumes the exact
production final-review headers, blocker counts, and verification evidence.
Only then is deterministic fake PR metadata recorded. `archive` asks a fake
`gh` whether the feature PR is merged. When it is, the command runs the real
`scripts/openspec_archive.py archive`, opens the archive PR, and deletes local
state. A second invocation proves idempotency and, immediately after that
subprocess returns, asserts that both the change state and cleanup tombstone
are absent.

The unit suite complements the workflow test with lifecycle defenses: G3/G4 cannot
pass outside implementation/verification, direct task work in `pr_open` is
rejected, and unresolved feedback re-enters implementation with G3/G4
invalidation while PR metadata remains intact. It also proves that active,
blocked, or stale-G4 PR state cannot await archive, and that resolved feedback
requires fresh G3/G4 before returning to `pr_open`.

## Observed checks

- `openspec --version` matches `2.2.x`; the test skips only when the executable
  is absent.
- `openspec validate workflow-test --strict` passes before task execution.
- Real apply JSON reports the latest source line and `0/2`, `1/2`, then `2/2`
  progress around exact checkbox updates; `openspec list --json` agrees.
- Production G3 and G4 commands accept the exact local evidence artifacts.
- `openspec validate --all --strict` passes after real archiving.

## Remaining hosted validation

This is intentionally a local, file-only workflow test. It does not claim that a live
GitHub lifecycle was tested. The remaining hosted validation is the first real
feature PR. Archive PR creation is a manual `archive` command, not a GitHub
Action.
