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
- **G3:** the real OpenSpec 2.2 list status is `complete`, completed and total
  counts match, latest apply-instruction tasks are complete, and exact canonical
  IDs all have clean entries in the required local `progress.md`.
- **G4:** an in-tree local final-review evidence file has unique exact PASS /
  APPROVED headers, zero Critical/Important blockers, and non-empty successful
  verification evidence before opening a PR.

Gate passes are stage-bound: G1 only in discovery/planning, G2 only in
planning, G3 only in implementation, and G4 only in verification.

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

Starting an implementation task atomically resets G3 and G4 to `pending`;
starting a verification/final-review finding task resets G4. The
`verification -> implementation` fix path also resets both gates. Each reset
records its reason and timestamp in current state while the prior durable
progress and review files remain available. Completing a finding does not
restore a gate: a fresh G4 pass after the last reset is mandatory for
`pr_open`.

## Lifecycle

The stages and their permitted normal transitions are:

```text
discovery -> planning -> implementation_ready -> implementation
  -> verification -> pr_open -> awaiting_archive -> archived -> cleanup_done
                       \-> implementation  (verification fixes)
                             ^
                             \--- pr_open  (unresolved PR feedback)
```

Blocking is not a stage: it is `status: blocked`. The CLI enforces these
additional guards:

- `planning -> implementation_ready`: G1 and G2 passed.
- `implementation_ready -> implementation`: G2 passed.
- `implementation -> verification`: G3 passed and no active task.
- `verification -> pr_open`: G4 passed, no active task, and status is not
  blocked.
- `pr_open -> implementation`: unresolved PR feedback; G3/G4 are invalidated
  while PR metadata/history is retained.
- `pr_open -> awaiting_archive`: no active task, active status, fresh passed
  G4, and feature PR merged SHA plus green checks.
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

Unresolved PR feedback cannot be worked directly in `pr_open`. Transition back
to implementation, then use the same single-flight implementer, reviewer,
retry, checkbox, and evidence flow as any other task. Fresh G3 permits
verification; fresh G4 permits returning to `pr_open`. Active, blocked, or
stale-G4 feedback state cannot enter `awaiting_archive`.

Every PR uses the `OpenSpec-Change: <change-id-or-none>` marker exactly once.
Feature PRs implementing an OpenSpec change replace the placeholder with one
active change ID; `none` is only for PRs with no OpenSpec change. Archive PRs
always use `OpenSpec-Change: none`.

GitHub Actions runs **Quality gates** for pull requests, pushes to `main`, and
explicit dispatches. It validates OpenSpec/SDS artifacts, backend static
checks, and frontend linting. After a merged feature PR, **Archive OpenSpec
change** reads the marker as untrusted input and fail-closes unless it names one
complete active change and all required quality-gate checks are green.

The archive action works only on
`openspec/archive-<change>-<feature-merge-short-sha>`, never directly on
`main`. Its sole archive commit records exact `OpenSpec-Change`,
`Feature-Merge-SHA`, `Archive-Base-SHA`, and `OpenSpec-Archive-Path` trailers.
The archive path is the exact safe `openspec/changes/archive/<archive-name>`
directory generated by the first commit. If a change already begins with a
valid `YYYY-MM-DD-`, OpenSpec keeps that name unchanged; otherwise archive name
is `YYYY-MM-DD-<change>`. Before any existing branch or PR is
reused, the helper verifies the remote/head/base metadata, single-parent
provenance, feature/base/main ancestry, allowed OpenSpec-only paths,
active-change removal, recorded archive path without a doubled date, and strict validation. It
then reruns the pinned archive command from the declared base in a temporary
worktree. If the current date differs, the helper atomically normalizes the
one newly generated safe archive directory to the recorded path before strict
validation, staging, and exact Git tree comparison. Missing, ambiguous,
mismatched, unsafe, or colliding paths fail closed; cleanup is unconditional.
A validated
merged PR exits without dispatching a deleted branch; only a validated open or
orphan branch can be dispatched or receive a new PR. New archive PRs link the
merged feature PR and SHA and explicitly dispatch **Quality gates** because
`GITHUB_TOKEN` PR activity does not trigger ordinary PR workflows.

Failures must remain visible: mark the relevant gate failed or set blocked,
record evidence/reason, remediate, and re-run the applicable review or
verification. Commands are safe to retry when their preconditions still hold;
`cleanup` is idempotent after it succeeds. Cleanup requires `archived`, a
merged archive, and exact feature/archive SHA confirmations before deleting
local state. It atomically renames validated state to a deterministic cleanup
tombstone before recursive deletion; a later cleanup retry finishes deleting
that tombstone after a deletion failure.

## Code markers

Implementation that belongs to an OpenSpec change marks each significant new
or changed unit — module, class, function, or test — with one comment. Do not
mark every line, and do not copy the spec into the comment.

```text
# openspec: <change-id> <task-id>
// openspec: <change-id> <task-id>
```

`<change-id>` is the OpenSpec change name. `<task-id>` is the canonical task
ID from this workflow, such as `003-add-search-index`. A later change adds its
own marker and leaves older markers in place.

There is no ID index. To recover the spec and the decisions behind marked
code, search `<change-id>` in `openspec/changes/<change-id>/` and, after
archive, in `openspec/changes/archive/`. Read that change's `specs/`,
`design.md`, and `decision-log.md`. Use `tasks.md` when the task ID matters.
`openspec/specs/` is the synced current behavior, not the decision record.
A change with `OpenSpec-Change: none` gets no marker.

## Local state and tracking

State lives at `.sdd/<change>/workflow-state.yaml`. Despite the `.yaml`
extension, the file is JSON text; JSON is valid YAML 1.2 and avoids a runtime
YAML dependency. Writes use a temporary file and `os.replace`.

`.sdd/` is local and must be ignored by the repository root `.gitignore`; the
utility refuses to operate otherwise. Git tracks this workflow document, the
dependency-free utility, and its tests. It does not track state files,
handoffs, or sample changes.

At the next local session, record archive status as `failed`, `open`, or
`merged` in local state. Create a remediation branch from `main` only after a
human resolves an archive failure. After archive PR merge, local cleanup must
be guarded by the recorded feature and archive SHAs.
