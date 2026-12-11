# Local SDD workflow test

`tests/sdd/test_workflow.py` is an integration test. It runs the installed
OpenSpec 2.2 CLI and the local SDD utilities in a fresh temporary Git
repository. It makes no network calls, writes nothing to GitHub, and leaves
this repository's OpenSpec state alone. It models a **hard**-mode lifecycle;
`docs/sdd/workflow.md` describes both modes.

## What it proves

- Planning: the test creates a change through the CLI with a SHALL
  requirement, a GIVEN/WHEN/THEN scenario, tasks, and a decision log that
  explains why `design.md` is omitted. `openspec validate --strict` passes
  before G1 and G2.
- Task loop: for each task the test reads real apply JSON, checks the
  `sourcePath` line, flips only that checkbox, and confirms progress grows by
  one. The first task fails review once, records `retry`, and has no
  `OpenSpec-Task` commit until a clean review of the section's last subtask.
  `complete-task` of an earlier subtask does not require a trailer. The last
  subtask's `complete-task` refuses without the section commit.
- G3: `validate-active` passes, then G3 passes through the production checks:
  OpenSpec completion, the exact `progress.md` ledger, and task trailers.
- Verification: a finding exhausts its retries, blocks the state, and rejects
  task switching. A handoff still works. Human `unblock` keeps the active task
  and retry count, and a clean review completes it. G4 accepts the final-review
  verdict block with `Scenario coverage: COMPLETE`. A manual block stops
  `archive`, and `verification -> pr_open` is refused.
- Archive before the PR: `check-pr` fails while the change is active. After
  G4, `archive` commits the archived change on the same branch with
  `OpenSpec-Change`, syncs the delta into `openspec/specs/`, and
  `openspec validate --all --strict` and `check-pr` pass. Then `pr_open` and
  `set-pr`. `validate-active --base base` validates the trailers of the
  archived change from its `tasks.md`.
- Cleanup: with a fake `gh` reporting the PR open, `cleanup` fails and keeps
  `.sdd/`. Once the PR is merged, `cleanup` deletes `.sdd/<change>`, and a
  second run does nothing.

The unit suite in `tests/sdd/test_sdd_state.py` adds the edge cases: gates
pass only in their stages, archive refuses a dirty
`openspec/project-patterns.md`, leaves a committed patterns file out of the
archive commit, refuses any other file changed since the G4 commit, and
refuses every unready state. `pr_open` needs an archived change, feedback
after archive needs `unarchive`, and old state files migrate on load.
`tests/sdd/test_openspec_archive.py` covers the archive commit, `unarchive`,
and `check-pr`. `tests/sdd/test_validate_task_commits.py` covers one commit
per section, mixed sections, duplicates, and archived changes.

## Not covered

The test is local and file-only. It does not exercise a live GitHub PR; the
first real feature PR does.
