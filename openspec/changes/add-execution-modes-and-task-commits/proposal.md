# Proposal

## Why

The current SDD bridge forces every OpenSpec change through the same
subagent-and-evidence lifecycle, including small, low-risk work. It also has
no enforceable link between a completed `tasks.md` checkbox and a reversible
Git commit.

## Execution mode

- **Mode:** `hard`
- **Rationale:** This change rewires the cross-cutting SDD execution contract,
  adds task-commit validation into CI and G3, and introduces
  `reset-rejected-task-commit` with an optional `git reset --hard` path. That
  is multi-component workflow and destructive-local-git risk, so Superpowers
  evidence and G1–G4 are required.
- **Human approval:** Human owner approved this plan and its `hard` execution
  mode in chat on 2026-12-01 before implementation began (G2 evidence).

## What Changes

- Add `standard` and `hard` execution modes, selected in each change proposal:
  `standard` uses the OpenSpec apply loop with tests and ordinary PR review;
  `hard` retains the Superpowers orchestration, evidence, retries, and G1–G4.
- Require a human to approve the mode proposed by the agent.
- Treat an epic as a chain of linked OpenSpec changes, not as a new OpenSpec
  schema or a single oversized change.
- Require every completed tracked task `X.Y` to have one commit carrying
  `OpenSpec-Task: <change-id>#<X.Y>`.
- Require a failed hard-mode task review to replace its implementation commit
  before reimplementation and re-review, rather than adding a corrective commit.
- Add a read-only validator that checks all closed tasks against Git history
  before a feature PR and before G3 for hard-mode changes.
- Rename the locally maintained Superpowers bridge to
  `execution-contract.md` and align repository documentation.

## Capabilities

### New Capabilities

- `sdd-execution`: Selects and enforces the repository's execution mode,
  task-commit traceability, and linked-change epic conventions.

### Modified Capabilities

- None.

## Impact

Updates OpenSpec configuration, the project SDD skill and documentation, CI,
the feature PR template, and a new local validator with tests. It does not
change backend or frontend runtime behavior, public APIs, or dependencies.
