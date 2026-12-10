# OpenSpec execution contract

Each change proposal declares an approved execution mode. OpenSpec remains the
requirements and task source for both paths.

## Retrieval

Read the one section this turn needs. Do not read the rest of this file, and do not re-read a section already used for the active task.

| Turn | Section |
|---|---|
| Planning, G1, G2 | Planning and exact gates |
| Standard-mode implementation | Standard mode |
| Hard-mode task | Implementation, stable IDs, and checkbox protocol |
| Tests for that task | SDD tests |
| G3, G4, PR, archive | G3, G4, PR, and archive sequence |
| Handoff or blocked session | Handoffs, precedence, and blocked sessions |
| A state command | The matching row of Exact state commands |

## Standard mode

Use `standard` for localized, low-risk changes where the full SDD ceremony is
unnecessary.

1. From `openspec instructions apply --change <change> --json`, take the active task's id, description, sourcePath, and line. Read the spec heading that task cites. Read `proposal.md`, `design.md`, or another task only when the active task names a fact that is not in that spec heading.
2. Follow OpenSpec apply instructions (`openspec instructions apply --change
   <change>` or the repository `openspec-apply-change` skill) to obtain task
   context and progress. Complete tasks in dependency order.
3. Run the verification described in each task and in project checks before
   marking a checkbox complete.
4. Mark each significant new or changed unit with `# openspec: <change>
   <task-id>` or `// openspec: <change> <task-id>`. Keep older markers. Do not
   put `openspec:` markers in any Markdown (`.md`) file.
5. After the task's own verification passes, record exactly one completion
   commit per finished task with the footer
   `OpenSpec-Task: <change-id>#<task-id>`. Standard mode has no per-task
   Superpowers review gate; ordinary code/spec review happens on the feature PR.
6. Stop before any pull request. Ask the human whether to open the feature
   PR. Push and open it only after an explicit yes in this chat, then receive
   ordinary code/spec review. No `.sdd/` directory, local SDD state commands,
   task evidence directories, retries, handoffs, or G1–G4 gates are required
   for standard-mode completion.

## Hard mode

Use `hard` when the proposal selects it—for example authentication, security,
migrations, public contracts, destructive work, or cross-cutting changes. Hard
mode uses the `openspec-superpowers-sdd` skill, Superpowers
`subagent-driven-development`, local evidence under `.sdd/<change>/`, and the
protocol below.

Use `<change>` for the selected OpenSpec change. Run state commands from the
repository root, after confirming `.sdd/` is ignored.

## Exact state commands

| Command | Exact action | Allowed when |
|---|---|---|
| `init` | `python3 scripts/sdd_state.py init <change>` | New selected change entering discovery/planning; no state exists. |
| `show` | `python3 scripts/sdd_state.py show <change>` | Any time, including blocked sessions. |
| `transition` | `python3 scripts/sdd_state.py transition <change> <stage>` | Only the legal lifecycle edge and its gate guards; examples below. |
| `set-gate` | `python3 scripts/sdd_state.py set-gate <change> <g1\|g2\|g3\|g4> <pending\|passed\|failed> --evidence "<evidence>" [--evidence-file <path>]` | Passed gates require a non-empty summary. G1 passes only in discovery/planning, G2 only in planning, G3 only in implementation, and G4 only in verification. Passed G3/G4 additionally require their exact machine-readable evidence file. |
| `set-role` | `python3 scripts/sdd_state.py set-role <change> <role>` | When responsibility changes; set `human_owner` for escalation. |
| `set-task` | `python3 scripts/sdd_state.py set-task <change> "<task-id>"` | Implementation/verification only. Start a non-empty task only when none is active; same task is a no-op; task hopping/clearing and blocked state fail. An implementation task atomically invalidates G3/G4; a verification task invalidates G4. In `pr_open`, transition to implementation before recording feedback work. |
| `complete-task` | `python3 scripts/sdd_state.py complete-task <change> --task <id> --evidence-file <path>` | Active implementation/verification task only, after a clean review file inside that task's evidence directory and after exactly one reachable `OpenSpec-Task: <change>#<id>` commit exists. |
| `retry` | `python3 scripts/sdd_state.py retry <change> --task <id> --evidence-file <path>` | Active implementation/verification task only, immediately after a failed/changes-required review file inside that task directory. |
| `block` | `python3 scripts/sdd_state.py block <change> "<reason>"` | A blocker/spec conflict/escalation is discovered. |
| `unblock` | `python3 scripts/sdd_state.py unblock <change> --next-action "<human-approved action>"` | Only after the human resolves the blocker; it is the only route back to active work. |
| `set-pr` | `python3 scripts/sdd_state.py set-pr <change> --url <url> --head-sha <sha> [--merged-sha <sha>] [--checks-green]` | Record the feature PR URL and head SHA after the human approved opening it. `archive` later reads merge status from GitHub. |
| `set-archive` | `python3 scripts/sdd_state.py set-archive <change> [--pr-url <url>] [--head-sha <sha>] [--merged-sha <sha>] --status <pending\|failed\|open\|merged>` | Deterministic archive CI status or a recorded archive failure. |
| `prepare-handoff` | `python3 scripts/sdd_state.py prepare-handoff <change> --summary-file <path.md> --next-action "<exact next action>"` | Unfinished implementation, review, or PR-feedback session; also allowed while blocked. `--summary-file` must contain exactly these non-empty sections in order: `## Done`, `## In progress`, `## Findings`, `## Open questions`, `## Do not redo`, `## Artifact pointers`, `## Suggested skills`. Reference specs/evidence by path; do not copy requirements. |
| `archive` | `python3 scripts/sdd_state.py archive <change>` | Manual, after the human asks to archive. Reads the feature PR URL from state, asks GitHub if it is merged, moves the change with OpenSpec, commits that locally, and deletes `.sdd/<change>`. `cleanup` is the same command. |

## Planning and exact gates

Use OpenSpec artifacts for proposal/spec/design/tasks. Create
`openspec/changes/<change>/decision-log.md` for material decisions and sources.
Archive moves that file with the change. Strictly validate, then:

```bash
python3 scripts/sdd_state.py init <change>
python3 scripts/sdd_state.py transition <change> planning
python3 scripts/sdd_state.py set-gate <change> g1 passed --evidence "<strict validation>"
# Explicit human approval:
python3 scripts/sdd_state.py set-gate <change> g2 passed --evidence "<owner approval>"
python3 scripts/sdd_state.py transition <change> implementation_ready
```

Tell the user to open a new implementation chat. A planning interruption or
normal planning boundary intentionally resumes from OpenSpec artifact status
plus state when available—not a prose handoff—because those are the durable
authorities and a prose summary could become a competing, stale requirement.
`prepare-handoff` is reserved for unfinished implementation, review, or
PR-feedback sessions; it is not a planning-boundary substitute.

## Implementation, stable IDs, and checkbox protocol

Require `implementation_ready` or `implementation`. From the latest `openspec instructions apply --change <change> --json`, take the active task's id, description, sourcePath, and line, plus state and the latest applicable handoff. Read the spec heading that task cites. Do not read the other contextFiles. Apply JSON supplies task, context, and progress; never run `openspec-apply-change` as an implementation engine. Dispatch with Superpowers `implementer-prompt.md`, then review with `task-reviewer-prompt.md`. Do not read `subagent-driven-development/SKILL.md`. If this chat opted out of TDD, say so in the implementer prompt. Override the upstream implementer template: the implementer must not `git commit`; the orchestrator commits after a clean review.

The canonical task ID is the number written at the start of the OpenSpec
checkbox, such as `1.1` or `2.2`. It is not the CLI list position and it does
not include the rest of the sentence. Persist this exact ID in `active_task`
and in `.sdd/<change>/superpowers/tasks/<task-id>/`. If the CLI task list,
ordinal, title, source path, or artifacts change, stop. Re-evaluate OpenSpec
requirements and G1/G2; never silently remap a task or evidence directory.

For each incomplete task:

1. Use the latest apply JSON `sourcePath` and `line` to locate the checkbox.
   Before editing, verify that line still contains the expected unchecked
   checkbox and task text.
2. Run `set-task`; create `brief.md`, `report.md`, `review.md`, diff/check
   references, and update `.sdd/<change>/superpowers/progress.md`.
3. Dispatch a fresh implementer that leaves changes uncommitted in the working
   tree. Write the review package from `git diff HEAD` plus untracked files,
   not from a commit range. Then dispatch a fresh task reviewer for both spec
   and code quality. The implementer marks each significant new or changed unit
   with `# openspec: <change> <task-id>` or `// openspec: <change> <task-id>`.
   Keep older markers. Do not mark every line, paste the spec into code, or put
   `openspec:` markers in any Markdown (`.md`) file.
   On a failure, write `review.md` with `Review outcome: FAILED` or `Review
   outcome: CHANGES REQUIRED`, run `retry --task <task-id> --evidence-file
   <review.md>`, and re-dispatch a fresh implementer on the same working tree.
   Do not create an `OpenSpec-Task` commit and do not reset the branch for that
   failure. Preserve review evidence in `.sdd`.
4. On retry exhaustion, state is blocked: do not start another task, alter the
   checkbox, or continue under deadline pressure. Set `human_owner`, prepare a
   handoff, and wait for an explicit `unblock`.
5. Only after `review.md` has exactly one full-line
   `Spec compliance: PASS` header and exactly one full-line
   `Task quality: APPROVED` header, with no failed/changes-required verdict or
   Critical/Important blocker, fetch the latest apply JSON again and verify its
   `sourcePath`/`line` still contains the expected unchecked task text. Flip
   that exact checkbox to `[x]`, stage the task's code changes together with the
   checkbox update, and create exactly one commit whose message body contains
   `OpenSpec-Task: <change-id>#<task-id>`. Rerun
   `openspec instructions apply --change <change> --json`, and confirm
   progress incremented for that task. Append ledger evidence, then run
   `complete-task --task <task-id> --evidence-file <review.md>` to clear the
   active task and reset retries. `complete-task` refuses when that trailer is
   missing. If source verification, checkbox update, commit, or progress
   confirmation fails, stop with the active task intact.
6. After `complete-task` succeeds, inspect the latest apply JSON. If incomplete
   tasks remain, immediately `set-task` the next incomplete canonical ID and
   continue the loop in the same session. Do not pause for confirmation, write a
   progress-only final answer, or wait for the human between tasks. Stop only on
   `all_done`, blocked state, genuine ambiguity, or an explicit user interrupt.

## SDD tests

`python3 -m unittest discover -s tests/sdd` runs in CI
(`.github/workflows/quality-gates.yml` on pull requests, pushes to `main`, and
manual dispatch) and once as G4 verification evidence when the change touches
`scripts/sdd_state.py`, `scripts/validate_task_commits.py`,
`scripts/openspec_archive.py`, or `tests/sdd/`.

Do not run that full discovery before each task commit. Pre-commit does not
run it. A task runs the test module that covers the files it changed. A
product task does not run `tests/sdd`.

When dispatching an implementer, say this explicitly. It overrides the generic
Superpowers line that says to run the full suite once before committing, for
this suite only. Project tests named by the task still run as that task says.


## G3, G4, PR, and archive sequence

G3 queries real `openspec list --json` and latest apply instructions itself.
The change must have exact `complete` status and equal task counts, with no
active task or blocked state. Its required evidence file is exactly
`.sdd/<change>/superpowers/progress.md`; it has one entry for every canonical
apply task ID and no extra entries:

```text
## Task 1.1
Completion: COMPLETE
Spec compliance: PASS
Task quality: APPROVED
Evidence: tasks/1.1/diff-evidence.md
```

The evidence value must be non-empty and should reference the task's
brief/report/review and diff/check evidence. Pass G3 with:

```bash
python3 scripts/sdd_state.py set-gate <change> g3 passed \
  --evidence "<ledger summary>" \
  --evidence-file ".sdd/<change>/superpowers/progress.md"
python3 scripts/sdd_state.py transition <change> verification
```

After whole-branch review and project checks have no blocking finding, write a
Markdown file named `final-review*.md` inside
`.sdd/<change>/superpowers/`. Verdict lines are unique, exact, and
machine-readable:

```text
Spec compliance: PASS
Task quality: APPROVED
Critical blockers: 0
Important blockers: 0
Verification: PASS
Verification evidence: <non-empty commands/results>
```

`FAIL`, `FAILED`, `CHANGES REQUIRED`, duplicate/conflicting verdicts, or any
Critical/Important blocker reject the evidence. Then:

```bash
python3 scripts/sdd_state.py set-gate <change> g4 passed \
  --evidence "<review and checks>" \
  --evidence-file ".sdd/<change>/superpowers/final-review.md"
```

Stop there. Ask whether to open the feature pull request. Do not push, do not
run `gh pr create`, and do not transition to `pr_open` until the human gives
an explicit yes in this chat. The same stop applies in standard mode, during
implementation, and on any later stage. The PR title and body are English, for
feature and archive pull requests. After that yes:

```bash
# push the feature branch, then:
# gh pr create ...
python3 scripts/sdd_state.py transition <change> pr_open
python3 scripts/sdd_state.py set-pr <change> --url <pr-url> --head-sha <head-sha>
```

When the human asks to archive, and GitHub shows that feature PR as merged:

```bash
python3 scripts/sdd_state.py archive <change>
```

That command uses OpenSpec to move the change into
`openspec/changes/archive/`, commits the move on a local branch, and deletes
`.sdd/<change>`. Then offer to open a merge request for the printed branch.
Push and `gh pr create` only if the human says yes. Do not record that request
in SDD state. In the same session, also offer one
`.cursor/skills/decision-log-rollup/SKILL.md` pass over all
`openspec/changes/**/decision-log.md` files (active and archived). Run that
pass only if the human says yes. It writes missing durable behavior into
`openspec/specs/` and does not open another OpenSpec change.

Every feature PR must contain exactly one
`OpenSpec-Change: <change-id-or-none>` marker. Replace the placeholder with
the active change ID for OpenSpec work; use `none` only when no OpenSpec change
is involved. Archive PRs do not use this marker.

`quality-gates.yml` runs OpenSpec/SDS validation, SDD tests, and backend and
frontend static checks. Merging a feature PR does not create an archive PR.
Run `python3 scripts/sdd_state.py archive <change>` only after the human asks
to archive and GitHub shows that feature PR as merged. After it finishes,
offer a merge request. Push and `gh pr create` only if the human says yes.

Unresolved feature-PR feedback re-enters the implementation loop:

```bash
python3 scripts/sdd_state.py transition <change> implementation
python3 scripts/sdd_state.py set-task <change> "<feedback-task-id>"
# implement, review/retry, update the exact checkbox and ledger, then complete-task
python3 scripts/sdd_state.py set-gate <change> g3 passed \
  --evidence "<fresh ledger summary>" \
  --evidence-file ".sdd/<change>/superpowers/progress.md"
python3 scripts/sdd_state.py transition <change> verification
python3 scripts/sdd_state.py set-gate <change> g4 passed \
  --evidence "<fresh final review and checks>" \
  --evidence-file ".sdd/<change>/superpowers/final-review.md"
python3 scripts/sdd_state.py transition <change> pr_open
```

The `pr_open -> implementation` transition invalidates G3/G4 but retains
feature PR metadata and evidence history. Direct task work in `pr_open` fails.
`pr_open -> awaiting_archive` additionally rejects an active task, blocked
state, a missing feature PR URL, or non-passed fresh G4.

On the next local session, run `archive` only after the human asks. It reads
the feature PR URL stored when that PR was opened and asks GitHub whether it
is merged. On success OpenSpec has moved the change, the commit exists, and
local state is deleted. Then offer a merge request. A remediation branch
begins from `main` only after human resolution. There is no automatic archive
pipeline.

For a final-review finding, set or retain an active verification task when it
can be addressed in verification; otherwise transition `verification` to
`implementation`. Follow the same review evidence, retry, block, and human
escalation loop. Starting the verification task resets G4 to `pending`;
transitioning back to implementation resets both G3 and G4. The state records
an explicit invalidation reason and timestamp while existing progress/review
artifacts preserve prior evidence. Completing the task does not restore a
gate. G3 must be freshly passed before returning to verification after
implementation, and G4 must be freshly passed after the last invalidating
event before `pr_open`.

On archive conflict/validation failure, record `set-archive ... --status
failed`, preserve `.sdd`, and stop. Human/agent remediation starts on a branch
from main; never mutate main, resolve conflicts automatically, or clean early.
Archive commits record `OpenSpec-Archive-Path:
openspec/changes/archive/<archive-name>`. OpenSpec uses `<change>` unchanged
when it already begins with a valid `YYYY-MM-DD-`; otherwise the name is
`YYYY-MM-DD-<change>`. Recovery validates both exact safe forms without
doubling a date and, when replay occurs on another date, atomically renames the
one newly generated current-date directory to the recorded path before strict
validation, staging, and exact tree comparison.

## Handoffs, precedence, and blocked sessions

The utility alone generates
`.sdd/<change>/handoffs/<timestamp>.md` from a schema `--summary-file` plus
state. The summary file must include the fixed sections above (Done through
Suggested skills). The utility appends active task, gates/evidence, blockers,
and one exact `--next-action`. The written handoff is non-authoritative and
must not change scope.

Precedence is exact: `openspec/` > `workflow-state.yaml` > latest applicable
handoff > chat. A handoff never changes scope. Under deadline pressure the
same order, reviews, gates, retry limit, and escalation apply. While blocked,
`show` and `prepare-handoff` remain available, but task selection, retry, and
completion fail; only a human-approved `unblock` returns the change to active
work. Unblocking deliberately preserves the active task and retry history.
