# Task reviewer prompt

Use Superpowers `subagent-driven-development/task-reviewer-prompt.md`
for each fresh reviewer. Supply the brief, global constraints, report,
`[BASE_SHA]`, `[HEAD_SHA]`, and `[DIFF_FILE]` from `review-package`.
Add the OpenSpec checks below and replace only the output format.
The orchestrator saves the reply
unchanged as `.sdd/<change>/superpowers/tasks/<task-id>/review.md` and never
edits its verdict lines.

```text
## OpenSpec checks for [CHANGE] task [TASK_ID]
- Check the brief's requirement and scenarios and the `openspec:` markers.
- Read openspec/project-patterns.md and check the diff against it. Breaking
  a pattern is an Important finding unless `proposal.md` or `decision-log.md`
  of the change records an approved departure.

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
