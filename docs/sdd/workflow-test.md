# Local SDD workflow test

`tests/sdd/test_workflow.py` is an integration test that exercises the
installed OpenSpec 2.2 CLI and the local SDD utilities in a fresh temporary Git
repository. It makes no network calls, does not write to GitHub, and does not
modify application code or this repository's active OpenSpec state.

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

Planning and implementation context separation is simulated by an independent
Python subprocess and file-only recovery. The parent passes it only the
temporary repository path and change ID; the child itself reads the versioned
OpenSpec `tasks.md`, workflow-state JSON/YAML, and latest handoff file, then
emits structured recovery facts. After task one completes and task two is
active, the test deliberately makes the handoff stale: it names completed task
one as active, while workflow state keeps task two active, and its continuation
point differs from a newer state next action. The child parses both task
records and both next-action values, reports that the stale handoff task was
ignored, selects state task two, and selects the newer state next action.
Checked `1.1` and pending `1.2` facts demonstrate why task one is not
reselected or resumed.

## Safety and lifecycle evidence

At verification, starting each preparation/finding task atomically leaves G4
pending and records two distinct failed-review evidence files for a finding.
Retry exhaustion blocks the state, records its retry-exhaustion blocker, and
rejects task switching. A handoff remains available. Human `unblock` preserves
the active task and retry history; a passing review completes that same task
and resets retries. Only a fresh final review then passes G4. The test applies
a new manual block with no active task and asserts that verification-to-PR is
denied by the distinct blocked-only transition message.

For the main workflow test, G3 passes only through the production command's real
OpenSpec status/instruction checks and progress ledger. G4 consumes the exact
production final-review headers, blocker counts, and verification evidence.
Only then is deterministic fake PR metadata recorded. The test invokes the
real `scripts/openspec_archive.py archive`
command, verifies the canonical specification and dated archive directory,
and reruns `openspec validate --all --strict`. It records deterministic fake
archive metadata, transitions to archived, then runs guarded cleanup with the
exact feature and archive SHAs. A second cleanup invocation proves idempotency
and, immediately after that subprocess returns, asserts that both the change
state and cleanup tombstone are absent.

The unit suite complements the workflow test with lifecycle defenses: G3/G4 cannot
pass outside implementation/verification, direct task work in `pr_open` is
rejected, and unresolved feedback re-enters implementation with G3/G4
invalidation while PR metadata remains intact. It also proves that active,
blocked, or stale-G4 PR state cannot await archive, and that resolved feedback
requires fresh G3/G4 before returning to `pr_open`. Archive recovery covers
both ordinary dated archive names and change IDs that already begin with a
valid date, without adding a second date prefix.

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
feature PR, the archive Action, archive PR creation and merge, and guarded
local cleanup after those real merged SHAs are available.
