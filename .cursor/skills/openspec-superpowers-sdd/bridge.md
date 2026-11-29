# OpenSpec → Superpowers execution bridge

## Setup and planning

Run all state mutations through `python3 scripts/sdd_state.py` after confirming
`.sdd/` is ignored. For a new change, use OpenSpec artifacts for
proposal/spec/design/tasks. Create `decision-log.md` for material decisions and
their sources. Run strict validation, then initialize state and record G1
evidence. G2 requires explicit human approval. Only then transition to
`implementation_ready` and direct the user to start a new implementation chat.

## Implementation and resume

Require stage `implementation_ready` or `implementation`. Read, in order:

1. all OpenSpec files returned as `contextFiles` by
   `openspec instructions apply --change <change> --json`;
2. `.sdd/<change>/workflow-state.yaml`;
3. the latest applicable handoff.

Use the apply JSON as task/context/progress data only. It is not permission to
run `openspec-apply-change`; that loop must never run in parallel with or
instead of Superpowers SDD.

For each OpenSpec task, derive a stable task ID and:

1. Run `set-task <change> <task-id>` before dispatch.
2. Create `.sdd/<change>/superpowers/tasks/<task-id>/brief.md`, `report.md`,
   and `review.md`. Store or reference the diff package and check evidence
   there. Maintain `.sdd/<change>/superpowers/progress.md`.
3. Dispatch a fresh Superpowers `subagent-driven-development` implementer,
   then a fresh task reviewer. Review both the spec and code quality.
4. If review fails, invoke `scripts/sdd_state.py retry <change>`, fix with a
   fresh implementer, and re-review. If the configured limit is exhausted,
   stop: keep the task checkbox unchecked, prepare a handoff, and escalate to
   the human owner.
5. Only after clean spec and quality review, update that exact OpenSpec task
   checkbox to `[x]`, append the evidence, and clear the active task with
   `set-task <change> ""`.

No human confirmation is required between ordinary tasks. `set-task` resets
retry attempts only for a newly selected non-empty task; clearing or selecting
the same task preserves them.

## Gates, review, and PR

G3 requires OpenSpec to report every task complete plus a clean per-task
ledger: brief, implementation report/diff evidence, review, and checks.
Then transition to `verification`. Perform a whole-branch review and
project-specific checks. G4 needs evidence and no blocking finding before
transitioning to `pr_open`. A final-review finding returns work to
implementation and follows the same retry/escalation rules.

Keep `.sdd/<change>` while handling PR feedback. After the feature PR merges,
record the feature merged SHA and green checks, then transition to
`awaiting_archive`. Deterministic CI creates the archive PR; the normal archive
path uses no LLM. On conflict or validation failure, stop and record it.
Human/agent remediation begins from main; never mutate main or delete state.
After the archive PR merges, record its SHA, transition to `archived`, and run
guarded cleanup only with both exact SHA confirmations.

## Handoffs and escalation

On an interrupted implementation/review—or before an unfinished chat ends—run
`prepare-handoff`. Include branch, commit, diff, completed tasks, active task,
checks, findings, blockers, and the exact next action. The planning-to-
implementation boundary uses approved artifacts plus state, not a handoff.

Escalate rather than improvising for scope/spec conflicts, new requirements,
blocked work, retry exhaustion, sensitive or destructive changes, migration,
public contract, or auth/security work. Deadlines do not change these rules.
