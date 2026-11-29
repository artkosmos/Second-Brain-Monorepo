# OpenSpec + Superpowers SDD workflow

OpenSpec owns durable requirements and change artifacts. Superpowers owns
implementation and review. The local state machine coordinates work but never
replaces either source of truth.

## Ownership and roles

- **Analyst/spec author:** discovers the problem and authors OpenSpec artifacts.
- **SDD orchestrator:** maintains lifecycle state, gates, handoffs, and escalation.
- **Implementer:** changes code only after approved planning.
- **Task reviewer:** records evidence and review for each implementation task.
- **Final reviewer:** performs final review and validates project verification.
- **Human owner:** approves the plan and resolves mandatory escalations.

The authority order during an interruption or contradiction is:
**spec > state > handoff**. A handoff is a continuation aid, not authority to
change scope.

## Gates

- **G1:** discovery/spec completeness and strict structural validation passed.
- **G2:** a human explicitly approved the plan and the change transitioned to
  `implementation_ready`.
- **G3:** every implementation task is complete with per-task evidence and review.
- **G4:** final review and project verification are green before opening a PR.

Default `max_review_retries` is 2 and can be configured per change at
initialization. Once the limit is reached, state becomes `blocked`, a blocker
is recorded, and work escalates to the human owner. It must never continue
silently.

An active task is single-flight: it cannot be replaced or cleared with
`set-task`. A clean review must be recorded in that task's local evidence
directory, then `complete-task` clears it and resets retry attempts. A failed
or changes-required review must be recorded there before `retry` increments
the counter. While blocked, `show` and `prepare-handoff` remain available, but
task selection, retry, and completion fail until a human-approved `unblock`;
unblocking preserves the active task and retry history.

## Lifecycle

The stages and their permitted normal transitions are:

```text
discovery -> planning -> implementation_ready -> implementation
  -> verification -> pr_open -> awaiting_archive -> archived -> cleanup_done
                       \-> implementation  (review fixes)
```

Blocking is not a stage: it is `status: blocked`. The CLI enforces these
additional guards:

- `planning -> implementation_ready`: G1 and G2 passed.
- `implementation_ready -> implementation`: G2 passed.
- `implementation -> verification`: G3 passed and no active task.
- `verification -> pr_open`: G4 passed, no active task, and status is not
  blocked.
- `pr_open -> awaiting_archive`: feature PR has a merged SHA and green checks.
- `awaiting_archive -> archived`: archive PR is merged and has a merged SHA.

`archived -> cleanup_done` is logical only. Cleanup deletes the local state,
so `cleanup_done` is never written to it.

## Human decisions and handoffs

Planning to implementation always requires a manually opened new chat. The
approved planning artifacts plus local state are the contract; a prose handoff
summary is not a substitute.

During development or review interruptions, run `prepare-handoff`. It records
completed work, active task, gates/evidence, blockers, and the continuation
point in a timestamped local Markdown file, then updates `next_action`.
Resume by reading the spec first, then state, then that handoff.

Mandatory human escalation is required for a spec contradiction or change,
new scope, migration, public contract change, authentication/security work,
destructive action, unresolved blocker, or retry exhaustion.

## PR, archive, failure, and cleanup

After G4, open the feature PR. Record its URL, head SHA, merged SHA, and check
status. After it merges, transition to `awaiting_archive`; only a merged
archive PR with its own merged SHA permits `archived`.

Failures must remain visible: mark the relevant gate failed or set blocked,
record evidence/reason, remediate, and re-run the applicable review or
verification. Commands are safe to retry when their preconditions still hold;
`cleanup` is idempotent after it succeeds. Cleanup requires `archived`, a
merged archive, and exact feature/archive SHA confirmations before deleting
local state. It atomically renames validated state to a deterministic cleanup
tombstone before recursive deletion; a later cleanup retry finishes deleting
that tombstone after a deletion failure.

## Local state and tracking

State lives at `.sdd/<change>/workflow-state.yaml`. Despite the `.yaml`
extension, the file is JSON text; JSON is valid YAML 1.2 and avoids a runtime
YAML dependency. Writes use a temporary file and `os.replace`.

`.sdd/` is local and must be ignored by the repository root `.gitignore`; the
utility refuses to operate otherwise. Git tracks this workflow document, the
state JSON Schema, the dependency-free utility, and its tests. It does not
track state files, handoffs, or sample changes.
