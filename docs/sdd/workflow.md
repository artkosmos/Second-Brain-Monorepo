# OpenSpec + Superpowers SDD workflow

This document explains the flow for humans. Agents follow
`.cursor/skills/openspec-superpowers-sdd/execution-contract.md`; when the two
disagree, fix the document that is wrong.

## Sources of truth

- **OpenSpec** owns requirements and progress: `proposal.md`, delta specs,
  `design.md`, `tasks.md` checkboxes, and `decision-log.md` under
  `openspec/changes/<change>/`, and the current behavior in `openspec/specs/`.
- **Superpowers** subagents implement and review, using the prompts in
  `.cursor/skills/openspec-superpowers-sdd/prompts/`.
- **Local state** in `.sdd/<change>/` (hard mode only) enforces order and keeps
  evidence. It is ignored by Git and never replaces OpenSpec.

Authority during a conflict: `openspec/` artifacts, then state, then the latest
handoff, then chat. A decision made in chat counts once it is written into the
decision log or a spec.

## Entry point

Type `/openspec-sdd`. The router selects the change and the phase:

- No change yet, or no recorded approval: planning.
- Approved change: implementation in its recorded mode, in a fresh chat.
- Clean final review, hard change with an open PR, or a merged PR: archive,
  PR feedback, or cleanup.

The mode comes from the approved proposal. Changing it means replanning.

## Modes

| Mode | Fits | Implementation | Review before the PR |
|---|---|---|---|
| `standard` | Localized, low-risk work | The agent works through tasks in order | One final review |
| `hard` | Auth, security, migrations, public contracts, destructive or cross-cutting work | One implementer and one task reviewer per task, local state, retries, G1–G4 | Task reviews plus one final review (G4) |

Both modes: one git commit per `## N` section, with one
`OpenSpec-Task: <change-id>#<task-id>` line per subtask of that section,
`openspec:` code markers, a final review with scenario coverage, then a rollup
commit when patterns change and an archive commit, and a human yes before
every push and PR.

## Lifecycle (hard mode)

```text
discovery -> planning -> implementation_ready -> implementation -> verification -> archived -> pr_open
                                                    ^                  |              |          |
                                                    +---- findings ----+              |          |
                                                    +------ PR feedback after unarchive ---------+
```

`cleanup` deletes `.sdd/<change>` after GitHub shows the PR merged. Blocking is
a status, not a stage.

| Gate | Passes in | Requires |
|---|---|---|
| G1 | discovery or planning | `openspec validate <change> --strict` passed |
| G2 | planning | Explicit human approval of the plan and the mode, recorded as approved by the user with the date |
| G3 | implementation | OpenSpec reports the change complete; `progress.md` has one clean entry per task; each `## N` section has one commit carrying its task trailers |
| G4 | verification | `final-review.md` with clean verdicts, zero Critical and Important blockers, passing verification, and `Scenario coverage: COMPLETE`; records `HEAD` before rollup |

Starting an implementation task resets G3 and G4. Starting a verification task
resets G4. Moving back to implementation resets both. A reset gate passes
again only on fresh evidence.

## Task loop (hard mode)

1. `set-task` makes one task active. It cannot be replaced until completed.
2. The implementer leaves changes uncommitted. The reviewer reads a package of
   `git diff HEAD` plus untracked files.
3. A failed review records `retry` and goes back to a fresh implementer on the
   same working tree. After `max_review_retries` failures (default 2) the state
   blocks and waits for the human.
4. A clean review leads to the checkbox and a ledger entry. `complete-task`
   of a subtask that leaves the section open does not require a trailer. The
   last subtask of `## N` gets one commit for that section, then
   `complete-task`. The next task starts at once, in the same turn.

## Reviews and scenario coverage

Reviewers write exact verdict lines, and the orchestrator saves their replies
unchanged. The final review maps every scenario in the delta specs to an
automated test or a manual check with its result. A missing mapping blocks G4.

## PR, archive, and cleanup

1. A clean final review records `HEAD`, then one `decision-log-rollup` pass.
   The agent asks only when the pass finds candidates. No candidates: no
   commit. Approved patterns go into `openspec/project-patterns.md` and that
   pass commits only that file, `chore(openspec): rollup <change-id>`. The
   archive commit is next: `chore(openspec): archive <change-id>`. It applies
   the delta specs to `openspec/specs/` and moves the change to
   `openspec/changes/archive/`. It does not include the patterns file, and it
   refuses while that file is still dirty. It also refuses if anything outside
   `openspec/` changed since the reviewed commit, so the final review still
   covers the merged code. Planning, every implementer, and every reviewer
   read the patterns file; departing from a pattern needs the human's approval
   in the decision log.
2. The agent asks whether to push and open the feature PR. The PR body
   carries `OpenSpec-Change: <change-id>` once (`none` for work without a
   change). Title and body are in English. The reviewer sees the code and the
   updated specs in one diff, and anyone may merge.
3. PR feedback starts with
   `python3 scripts/openspec_archive.py unarchive <change-id>`, which reverts
   only the archive commit and leaves the rollup commit in place. Hard mode
   then needs fresh G3 and G4; both modes end with a new rollup, when there
   is one, and a new archive commit.
4. After the merge, `cleanup` deletes the local state. If a PR was merged
   with its change still active, an archive-only PR from `main` fixes it.

## Escalation

The agent stops and asks for: scope outside the approved spec, a spec
contradiction, an unplanned migration, public-contract, auth, or security
change, a destructive action, an unresolved blocker, or retry exhaustion.

## Handoffs

An unfinished hard-mode session ends with `prepare-handoff`. Its summary has
the sections Done, In progress, Findings, Open questions, Do not redo,
Artifact pointers, and Suggested skills. The handoff points at artifacts; it
never changes scope. Planning needs no handoff: the artifacts and state are
the contract.

## Code markers

Significant new or changed units carry `# openspec: <change-id> <task-id>` or
`// openspec: <change-id> <task-id>`. Markdown files carry none. To find the
reasoning behind marked code, open `openspec/changes/<change-id>/` or its
dated directory under `openspec/changes/archive/`, read the delta specs, and
then `design.md` and `decision-log.md`. `openspec/specs/` shows current
behavior, not the decisions.

## Checks

The **Quality gates** workflow runs on pull requests and manual dispatch:

- `openspec validate --all --strict`
- `python3 scripts/validate_task_commits.py validate-active --no-section-commit --base origin/<base>`:
  missing, duplicate, and mixed-section trailers for active changes and for
  changes the branch archived. A section split across commits does not fail
  this pull-request check. The agent gate still requires one commit per `## N`.
- `python3 -m unittest discover -s tests/sdd`
- backend `ruff` and `mypy`, frontend lint

The **OpenSpec archive** workflow runs its own job, `OpenSpec / Archived`, on
pull request open, edit, push, and reopen. It fails unless the PR body has
exactly one `OpenSpec-Change:` line and the named change exists only under
`openspec/changes/archive/` (`none` passes). A ruleset on `main` that requires
this check stops anyone from merging an unarchived change.

Local runs during a task cover only the test module for the changed files.

## Local state

State lives in `.sdd/<change>/workflow-state.yaml`. The file holds JSON text,
which is valid YAML and needs no extra dependency, and is written atomically.
The root `.gitignore` must ignore `.sdd/`; the utility refuses to run
otherwise. State written by an older utility migrates on load.
