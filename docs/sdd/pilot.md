# Reproducible local SDD pilot

`tests/sdd/test_workflow_pilot.py` is an integration pilot that exercises the
installed OpenSpec 2.2 CLI and the local SDD utilities in a fresh temporary Git
repository. It makes no network calls, does not write to GitHub, and does not
modify application code or this repository's active OpenSpec state.

## What it proves

The pilot initializes OpenSpec with `--tools none --no-animation`, creates a
new documentation/tooling change through the CLI, and writes OpenSpec 2.2
artifacts using the schema's real proposal, spec-delta, and task formats. Its
delta contains a normative SHALL requirement and a GIVEN/WHEN/THEN scenario.
The design artifact is deliberately omitted: the recorded decision states that
the documentation-only change has no design-triggering cross-layer,
migration, public-contract, security, or non-obvious trade-off. A decision log
records this choice.

The test runs `openspec validate <change> --strict`, then drives the real
`scripts/sdd_state.py` with subprocesses through G1/G2, planning,
implementation readiness, and implementation. It creates local task evidence,
records a failed review and retry, records a clean review, updates each exact
OpenSpec checkbox, and verifies that `openspec list --json` advances from one
of two to two of two completed tasks.

Planning and implementation context separation is simulated by independent
subprocesses and file-only recovery. After task one completes, the pilot
creates a handoff while task two is active. A fresh process reads the OpenSpec
tasks artifact, workflow state, and latest handoff, confirms task one remains
complete, and resumes only task two.

## Safety and lifecycle evidence

A separate local state exercises retry exhaustion at the maximum of two failed
reviews. It becomes blocked; task switching and stage/PR transitions are
rejected; a handoff remains available; and human `unblock` preserves the
active task and both retry attempts.

For the main pilot, G3 and G4 pass before deterministic, fake PR metadata is
recorded. The test invokes the real `scripts/openspec_archive.py archive`
command, verifies the canonical specification and dated archive directory,
and reruns `openspec validate --all --strict`. It records deterministic fake
archive metadata, transitions to archived, then runs guarded cleanup with the
exact feature and archive SHAs. A second cleanup invocation proves idempotency.

## Observed checks

- `openspec --version` matches `2.2.x`; the test skips only when the executable
  is absent.
- `openspec validate pilot-docs-tooling --strict` passes before task execution.
- `openspec list --json` reports `1/2`, then `2/2` completed tasks after the
  exact checkbox updates.
- `openspec validate --all --strict` passes after real archiving.

## Remaining hosted validation

This is intentionally a local, file-only pilot. It does not claim that a live
GitHub lifecycle was tested. The remaining hosted validation is the first real
feature PR, the archive Action, archive PR creation and merge, and guarded
local cleanup after those real merged SHAs are available.
