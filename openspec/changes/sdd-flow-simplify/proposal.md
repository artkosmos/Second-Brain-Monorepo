# Proposal

## Why

An audit of the OpenSpec + Superpowers flow found drift between the
documentation and the scripts, dead state-machine parts, contradictory entry
instructions, and gaps against the team's SDD process:

- Specs reach `openspec/specs/` only after merge, through a separate archive
  branch and pull request. `main` carries code without its current specs until
  that second PR merges.
- `awaiting_archive`, `cleanup_done`, `set-archive`, `merged_sha`, and
  `checks_green` are never needed by the lifecycle. The contract documents an
  `OpenSpec-Archive-Path` trailer and a replay path that do not exist.
- Upstream reviewer prompts return verdicts in a different format from the one
  the gates parse. The orchestrator translates them without a rule.
- `standard` mode has no review before the PR. No step maps spec scenarios to
  tests or manual checks.
- Hard-mode planning has no entry point that runs `init`, G1, and G2.
- `decision-log-rollup` edits `openspec/specs/` without a change, validation,
  or human approval.

## What Changes

- Archive the change as the closing step of a clean final review, in its own
  commit, before the feature PR opens. The archive commit may touch only
  `openspec/` since the commit that G4 approved. An `unarchive` command
  reverts that commit for PR feedback.
- Add a separate CI job, `OpenSpec / Archived`, that fails while the change
  named in the PR body is still active. A repository ruleset can then require
  it, so nobody can merge an unarchived change.
- Record the commit SHA when G4 passes. Replace `archive` and `cleanup` with an
  in-branch archive commit and a post-merge local state cleanup.
- Remove `awaiting_archive`, `cleanup_done`, `set-archive`, the archive branch,
  the cleanup tombstone, and unused pull-request fields.
- Validate task trailers for a change that the branch archived.
- Keep adapted implementer, task-reviewer, and final-reviewer prompts in the
  repository with exact verdict lines. Require `Scenario coverage: COMPLETE`
  in final-review evidence.
- Make `/openspec-sdd` the only entry point for planning and implementation.
  Read the mode from the approved proposal instead of asking again.
- Give `standard` mode its own loop and one final review before the PR.
- Rewrite the workflow document, the execution contract, and the bridge skill
  so each rule appears once.
- Turn `decision-log-rollup` into a pattern curator that writes to
  `docs/sdd/project-patterns.md` after human approval and never edits specs.
  It runs as part of every archive, and its patterns land in the archive
  commit.

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- `sdd-execution`: standard mode gains a final review; archive happens inside
  the feature PR; review verdicts and scenario coverage become exact.

## Impact

- `scripts/sdd_state.py`, `scripts/openspec_archive.py`,
  `scripts/validate_task_commits.py`, and `tests/sdd/`.
- `.github/workflows/quality-gates.yml`: the PR job passes its base branch to
  the task-commit validator. New `.github/workflows/openspec-archive.yml` and
  a rewritten `.github/pull_request_template.md`.
- `docs/sdd/`, `.cursor/skills/openspec-sdd/`,
  `.cursor/skills/openspec-superpowers-sdd/`,
  `.cursor/skills/decision-log-rollup/`, `.cursor/rules/openspec-sdd.mdc`,
  `openspec/config.yaml`, and `README.md`.
- Existing local `.sdd/` state written by the old utility loads after a
  one-way migration of removed fields.

## Scope

- Execution mode: `standard`. The change touches only repository workflow
  tooling and its documentation. It changes no product code, no auth, no
  public HTTP contract, and no database migration. The flow's own tests cover
  the state machine.
- The owner approved this plan in chat on 2026-12-10. The agent proposed
  `standard`; the owner confirms the mode before the feature PR.

## Non-goals

- A new OpenSpec schema or new artifact types.
- A Tester role with its own state stage. Scenario coverage lives in the final
  review.
- Stable requirement IDs or an ID index for code markers.
- Automatic push, pull-request creation, or merge.

## Risks

- Archiving before review means PR feedback needs `unarchive` first, then a
  fresh final review and a new archive commit. The state utility refuses to
  re-enter implementation while the change is still archived.
- The archive check protects `main` only once a ruleset requires it. An admin
  bypass can still merge an unarchived change; the contract documents an
  archive-only recovery PR for that case.
- The CI validator must find the archived change from the branch diff. A
  missing base ref would skip that check, so the PR job passes the base
  explicitly.
