# OpenSpec → Superpowers execution bridge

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
| `complete-task` | `python3 scripts/sdd_state.py complete-task <change> --task <id> --evidence-file <path>` | Active implementation/verification task only, after a clean review file inside that task's evidence directory. |
| `retry` | `python3 scripts/sdd_state.py retry <change> --task <id> --evidence-file <path>` | Active implementation/verification task only, immediately after a failed/changes-required review file inside that task directory. |
| `block` | `python3 scripts/sdd_state.py block <change> "<reason>"` | A blocker/spec conflict/escalation is discovered. |
| `unblock` | `python3 scripts/sdd_state.py unblock <change> --next-action "<human-approved action>"` | Only after the human resolves the blocker; it is the only route back to active work. |
| `set-pr` | `python3 scripts/sdd_state.py set-pr <change> --url <url> --head-sha <sha> [--merged-sha <sha>] [--checks-green]` | Record feature PR facts; merged SHA and green checks precede `awaiting_archive`. |
| `set-archive` | `python3 scripts/sdd_state.py set-archive <change> [--pr-url <url>] [--head-sha <sha>] [--merged-sha <sha>] --status <pending\|failed\|open\|merged>` | Deterministic archive CI status or a recorded archive failure. |
| `prepare-handoff` | `python3 scripts/sdd_state.py prepare-handoff <change> --summary "<branch, commit, diff, tasks, checks, findings, blockers>" --next-action "<exact next action>"` | Unfinished implementation, review, or PR-feedback session; also allowed while blocked. |
| `cleanup` | `python3 scripts/sdd_state.py cleanup <change> --confirm-feature-sha <sha> --confirm-archive-sha <sha>` | Only `archived`, after merged archive and exact feature/archive SHA confirmation. |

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

Require `implementation_ready` or `implementation`. Read all `contextFiles`
from the latest `openspec instructions apply --change <change> --json`, then
state, then the latest applicable handoff. Apply JSON supplies only
task/context/progress; never run `openspec-apply-change` as an implementation
engine. Superpowers `subagent-driven-development` is the sole engine.

The canonical task ID is the zero-padded OpenSpec CLI task ordinal plus the
normalized task-title slug: `003-add-search-index`. Normalize by lowercasing,
transliterating or dropping non-alphanumeric characters, collapsing each
non-alphanumeric run to one `-`, and trimming `-`. Persist this exact ID in
`active_task` and in `.sdd/<change>/superpowers/tasks/<task-id>/`. If the CLI
task list, ordinal, title, source path, or artifacts change, stop. Re-evaluate
OpenSpec requirements and G1/G2; never silently remap a task or evidence
directory.

For each incomplete task:

1. Use the latest apply JSON `sourcePath` and `line` to locate the checkbox.
   Before editing, verify that line still contains the expected unchecked
   checkbox and task text.
2. Run `set-task`; create `brief.md`, `report.md`, `review.md`, diff/check
   references, and update `.sdd/<change>/superpowers/progress.md`.
3. Dispatch a fresh implementer, then a fresh task reviewer for both spec and
   code quality. The implementer marks each significant new or changed unit
   with `# openspec: <change> <task-id>` or `// openspec: <change> <task-id>`.
   Keep older markers. Do not mark every line or paste the spec into code.
   On a failure, write `review.md` with
   `Review outcome: FAILED` or `Review outcome: CHANGES REQUIRED`, then run
   `retry --task <task-id> --evidence-file <review.md>` and start a fresh
   fix/review cycle.
4. On retry exhaustion, state is blocked: do not start another task, alter the
   checkbox, or continue under deadline pressure. Set `human_owner`, prepare a
   handoff, and wait for an explicit `unblock`.
5. Only after `review.md` has exactly one full-line
   `Spec compliance: PASS` header and exactly one full-line
   `Task quality: APPROVED` header, with no failed/changes-required verdict or
   Critical/Important blocker, fetch the latest apply JSON again and verify its
   `sourcePath`/`line` still contains the expected unchecked task text. Flip
   that exact checkbox to `[x]`, rerun
   `openspec instructions apply --change <change> --json`, and confirm
   progress incremented for that task. Append ledger evidence, then run
   `complete-task --task <task-id> --evidence-file <review.md>` to clear the
   active task and reset retries. If source verification, checkbox update, or
   progress confirmation fails, stop with the active task intact.

## G3, G4, PR, and archive sequence

G3 queries real `openspec list --json` and latest apply instructions itself.
The change must have exact `complete` status and equal task counts, with no
active task or blocked state. Its required evidence file is exactly
`.sdd/<change>/superpowers/progress.md`; it has one entry for every canonical
apply task ID and no extra entries:

```text
## Task 001-normalized-title
Completion: COMPLETE
Spec compliance: PASS
Task quality: APPROVED
Evidence: tasks/001-normalized-title/diff-evidence.md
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
python3 scripts/sdd_state.py transition <change> pr_open
python3 scripts/sdd_state.py set-pr <change> --url <pr-url> --head-sha <head-sha> --merged-sha <feature-sha> --checks-green
python3 scripts/sdd_state.py transition <change> awaiting_archive
# Deterministic CI owns normal archive creation; no LLM.
python3 scripts/sdd_state.py set-archive <change> --pr-url <archive-pr-url> --merged-sha <archive-sha> --status merged
python3 scripts/sdd_state.py transition <change> archived
python3 scripts/sdd_state.py cleanup <change> --confirm-feature-sha <feature-sha> --confirm-archive-sha <archive-sha>
```

Every feature PR must contain exactly one
`OpenSpec-Change: <change-id-or-none>` marker. Replace the placeholder with
the active change ID for OpenSpec work; use `none` only when no OpenSpec change
is involved. Archive PRs use `OpenSpec-Change: none`.

`quality-gates.yml` runs OpenSpec/SDS validation, SDD tests, and backend and
frontend static checks. When a feature PR merges, `archive-openspec.yml`
deterministically creates or reuses its archive PR. An archive failure comments
on the merged feature PR that triggered the run, not an archive PR.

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
state, or non-passed fresh G4 even when merged-SHA/check metadata is present.

On the next local session, record archive status with `set-archive` as
`failed`, `open`, or `merged`. A remediation branch begins from `main` only
after human resolution. Cleanup remains SHA-guarded: confirm both the recorded
feature SHA and archive SHA before deleting local state.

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
`.sdd/<change>/handoffs/<timestamp>.md`. Its summary must include branch,
commit, diff, completed tasks, active task, checks, findings, blockers, and
one exact next action.

Precedence is exact: `openspec/` > `workflow-state.yaml` > latest applicable
handoff > chat. A handoff never changes scope. Under deadline pressure the
same order, reviews, gates, retry limit, and escalation apply. While blocked,
`show` and `prepare-handoff` remain available, but task selection, retry, and
completion fail; only a human-approved `unblock` returns the change to active
work. Unblocking deliberately preserves the active task and retry history.
