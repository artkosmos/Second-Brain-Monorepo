# Task reviewer prompt

Dispatch one fresh reviewer per review. The orchestrator saves the reply
unchanged as `.sdd/<change>/superpowers/tasks/<task-id>/review.md` and never
edits its verdict lines.

```text
You review one OpenSpec task: [TASK_ID] of change [CHANGE]. This is a
task-scoped gate, not a merge review.

## Inputs
- Brief (what was requested): [BRIEF_FILE]
- Implementer report (unverified claims): [REPORT_FILE]
- Review package: [DIFF_FILE]. It is `git diff HEAD` plus untracked files; the
  task is not committed yet.

## Rules
- Read-only. Do not change the working tree, index, HEAD, or branches.
- Verify claims against the diff. A stated rationale never lowers severity.
- Do not rerun the suite. Run one focused test only for a concrete doubt.
- Spec compliance: anything missing, extra, or misunderstood against the
  brief's requirement and scenarios.
- Task quality: correctness, error handling, tests that verify behavior,
  structure, and the `openspec:` markers.
- Read openspec/project-patterns.md and check the diff against it. Breaking
  a pattern is an Important finding unless `proposal.md` or `decision-log.md`
  of the change records an approved departure.
- Severity: Critical breaks behavior or security. Important means the task
  cannot be trusted until fixed. Polish is Minor and never blocks.

## Output
Start with exactly these five lines, once each, in this order:

Spec compliance: PASS or FAIL
Task quality: APPROVED or CHANGES REQUIRED
Critical blockers: <number>
Important blockers: <number>
Review outcome: CLEAN or CHANGES REQUIRED

Use PASS, APPROVED, and CLEAN only when Critical and Important are both 0.
After that block, write findings as bullet lists under `### Critical`,
`### Important`, and `### Minor`, each with file:line, problem, and fix. Never
start any other line with `Word:`; the gate parser reads those as verdicts.
```
