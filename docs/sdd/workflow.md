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

## Execution modes and task commits

OpenSpec proposal rules in `openspec/config.yaml` require each change to declare
`standard` or `hard`, the rationale, and **explicit human approval of the plan
and mode before implementation**. Optional proposal metadata may record a parent
epic identifier and prerequisite or related change dependencies; an epic is a
chain of independent OpenSpec changes, each with its own tasks, feature PR, and
archive lifecycle—not a separate schema.

| Mode | Path | Local SDD / G1–G4 |
|---|---|---|
| `standard` | OpenSpec apply instructions, per-task verification, ordinary feature-PR review | Not required; see `.cursor/skills/openspec-superpowers-sdd/execution-contract.md` (Standard mode) |
| `hard` | `openspec-superpowers-sdd`, Superpowers `subagent-driven-development`, evidence under `.sdd/<change>/` | Required; protocol in the same `execution-contract.md` (Hard mode) and the sections below |

### One commit and trailer per completed task

Both modes require exactly one reachable Git commit per completed tracked task
`X.Y` whose message body contains:

```text
OpenSpec-Task: <change-id>#X.Y
```

Duplicate or missing trailers for a closed task fail validation. Feature PRs
still carry a single body marker `OpenSpec-Change: <change-id>` (or `none`); that
is separate from per-task commit trailers.

### Hard-mode commit after clean review

Hard mode keeps task changes uncommitted until task review reports
`Spec compliance: PASS` and `Task quality: APPROVED`. The review package comes
from the working-tree diff, not from a commit range. On failed or
changes-required review, record `retry` and correct the same working tree; do
not create or reset an `OpenSpec-Task` commit for that attempt. After a clean
review, flip the OpenSpec checkbox, create exactly one commit with the task
trailer (code plus checkbox), then run `complete-task`. Standard mode still
records one trailer commit after the task's own verification and receives
ordinary review only on the feature PR.

### Continuous hard-mode execution

In hard mode, after a clean task review, exact checkbox update, ledger append,
and `complete-task`, immediately `set-task` the next incomplete canonical task
and continue in the same session. Do not end the turn, ask whether to continue,
or emit a progress-only final answer between tasks. Stop only when OpenSpec apply
reports all tasks done, state is blocked, a genuine ambiguity needs the human
owner, or the user interrupts. The same rule is spelled out in
`.cursor/skills/openspec-superpowers-sdd/SKILL.md` and `execution-contract.md`.

### Task-commit validator boundaries

`scripts/validate_task_commits.py` is read-only. It reads completed task IDs
from OpenSpec apply JSON and checks reachable `OpenSpec-Task` trailers.

- **Pull requests:** `.github/workflows/quality-gates.yml` runs
  `python3 scripts/validate_task_commits.py validate-active` on every PR (active
  change inferred from the branch).
- **Hard-mode G3:** `python3 scripts/sdd_state.py set-gate <change> g3 passed`
  also runs per-change validation via the same module before the gate can pass.

Local check from the repository root:

```bash
python3 scripts/validate_task_commits.py validate <change>
python3 scripts/validate_task_commits.py validate-active
```

## Gates

- **G1:** discovery/spec completeness and strict structural validation passed.
- **G2:** a human explicitly approved the plan and the change transitioned to
  `implementation_ready`.
- **G3:** the real OpenSpec 2.2 list status is `complete`, completed and total
  counts match, latest apply-instruction tasks are complete, exact canonical
  IDs all have clean entries in the required local `progress.md`, and hard-mode
  changes pass task-commit trailer validation for the change.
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
  G4, and a recorded feature PR URL.
- `archived` is not a manual transition. `archive` deletes `.sdd/<change>` after the local archive commit. It does not wait for an archive pull request.

`archived -> cleanup_done` is logical only. Cleanup deletes the local state,
so `cleanup_done` is never written to it.

## Human decisions and handoffs

Planning to implementation always requires a manually opened new chat. The
approved planning artifacts plus local state are the contract; a prose handoff
summary is not a substitute.

During development or review interruptions, run `prepare-handoff` with a
schema `--summary-file` (`## Done`, `## In progress`, `## Findings`,
`## Open questions`, `## Do not redo`, `## Artifact pointers`,
`## Suggested skills`) and `--next-action`. The utility validates those
sections, appends active task, gates/evidence, and blockers into a
timestamped local Markdown file, then updates `next_action`. Resume by
reading the spec first, then state, then that handoff.

Mandatory human escalation is required for a spec contradiction or change,
new scope, migration, public contract change, authentication/security work,
destructive action, unresolved blocker, or retry exhaustion.

## PR, archive, failure, and cleanup

After G4, stop. Ask whether to open the feature PR. Push, `gh pr create`,
`transition pr_open`, and `set-pr` run only after an explicit yes in this chat.
The same stop applies before any feature or archive pull request, in standard
mode and on every later stage. Title and body are English.

Nothing archives the change automatically. When the human asks to archive and
that feature PR is merged, run `python3 scripts/sdd_state.py archive <change>`.
The command reads the recorded URL, asks GitHub if the PR is merged, and
otherwise leaves state untouched. If it is merged, OpenSpec moves the change
into `openspec/changes/archive/`, the command commits that move locally, and
deletes `.sdd/<change>`. Then offer a merge request for the printed branch.
Push and `gh pr create` only if the human says yes.

Unresolved PR feedback cannot be worked directly in `pr_open`. Transition back
to implementation, then use the same single-flight implementer, reviewer,
retry, checkbox, and evidence flow as any other task. Fresh G3 permits
verification; fresh G4 permits returning to `pr_open`. Active, blocked, or
stale-G4 feedback state cannot enter `awaiting_archive`.

A feature PR for an OpenSpec change uses `OpenSpec-Change: <change-id>` once.
`none` is only for a PR that is not an OpenSpec change. An archive PR does not
use that marker; the change id is already in the archive commit.

GitHub Actions runs **Quality gates** for pull requests, pushes to `main`, and
explicit dispatches. It validates OpenSpec/SDS artifacts, runs
`python3 -m unittest discover -s tests/sdd`, and runs backend static checks
and frontend linting. That SDD suite also runs once as G4 evidence when the
change touches the SDD scripts or `tests/sdd`. It does not run before each
task commit, and pre-commit does not run it. A task runs the test module for
the files it changed. Product tasks do not run `tests/sdd`. CI does not create
archive branches or archive pull requests.

The archive command works on
`openspec/archive-<change>-<feature-merge-short-sha>`, never directly on
`main`. Its commit records `OpenSpec-Change` and `Feature-Merge-SHA`. The
archive directory name is `YYYY-MM-DD-<change>` unless the change id already
begins with a date. The archive PR body does not repeat an OpenSpec marker.

Failures must remain visible: mark the relevant gate failed or set blocked,
record evidence/reason, remediate, and re-run the applicable review or
verification. Commands are safe to retry when their preconditions still hold;
`archive` is idempotent after it succeeds. A second run finds no local state and
does nothing. It refuses while GitHub says the feature PR is not merged, and
then changes nothing. It atomically renames the state directory to a
deterministic cleanup tombstone before recursive deletion; a later retry
finishes deleting that tombstone after a deletion failure.

## Code markers

Implementation that belongs to an OpenSpec change marks each significant new
or changed unit — module, class, function, or test — with one comment. Do not
mark every line, and do not copy the spec into the comment. Do not put
`openspec:` markers in any Markdown (`.md`) file.

```text
# openspec: <change-id> <task-id>
// openspec: <change-id> <task-id>
```

`<change-id>` is the OpenSpec change name. `<task-id>` is the task number
from `tasks.md`, such as `1.1` or `2.2`. A later change adds its
own marker and leaves older markers in place.

There is no ID index. To recover the spec and the decisions behind marked
code, search `<change-id>` in `openspec/changes/<change-id>/` and, after
archive, in `openspec/changes/archive/`. Read that change's `specs/`,
`design.md`, and `decision-log.md`. Use `tasks.md` when the task ID matters.
`openspec/specs/` is the synced current behavior, not the decision record.
A change with `OpenSpec-Change: none` gets no marker.

Planning records material decisions in
`openspec/changes/<change>/decision-log.md`. After a successful `archive`, or
when the human asks to collect decision logs, run
`.cursor/skills/decision-log-rollup/SKILL.md` once over every
`openspec/changes/**/decision-log.md`. The skill writes durable behavior that
is still missing straight into `openspec/specs/`. It does not open another
OpenSpec change.

## Local state and tracking

State lives at `.sdd/<change>/workflow-state.yaml`. Despite the `.yaml`
extension, the file is JSON text; JSON is valid YAML 1.2 and avoids a runtime
YAML dependency. Writes use a temporary file and `os.replace`.

`.sdd/` is local and must be ignored by the repository root `.gitignore`; the
utility refuses to operate otherwise. Git tracks this workflow document, the
dependency-free utility, and its tests. It does not track state files,
handoffs, or sample changes.

At the next local session, archive only when the human asks. `archive` uses
the feature PR URL already stored in that change's state. OpenSpec moves the
change, the command commits, and `.sdd/<change>` is deleted. Then offer a
merge request. Create a remediation branch from `main` only after a human
resolves an archive failure.
