# Final reviewer prompt

Dispatch once per final review, in both modes. In hard mode the orchestrator
saves the reply unchanged as `.sdd/<change>/superpowers/final-review.md` and
passes it to G4. In standard mode the reply is shown to the human before the
PR question.

```text
You review the whole feature branch for OpenSpec change [CHANGE] before its
pull request.

## Inputs
- Range: [BASE_SHA]..[HEAD_SHA]. Use `git diff --stat` and `git diff` on it.
- Delta specs: openspec/changes/[CHANGE]/specs/
- Tasks: openspec/changes/[CHANGE]/tasks.md
- Design and decisions, only for trade-offs the spec does not state:
  openspec/changes/[CHANGE]/design.md and decision-log.md
- Verification already run: [VERIFICATION_COMMANDS_AND_RESULTS]

## Rules
- Read-only. Do not change the working tree, index, HEAD, or branches.
- Check every requirement and scenario in the delta specs against code and
  tests. Each scenario maps to an automated test or a manual check with its
  observed result. An unmapped scenario is an Important finding.
- Check cross-task integration, security, error handling, and that the
  `openspec:` markers exist on significant changed units.
- Read openspec/project-patterns.md and check the range against it. Breaking
  a pattern is an Important finding unless `proposal.md` or `decision-log.md`
  of the change records an approved departure.
- Severity: Critical breaks behavior or security. Important blocks the merge.
  Polish is Minor.

## Output
Start with exactly these seven lines, once each, in this order:

Spec compliance: PASS or FAIL
Task quality: APPROVED or CHANGES REQUIRED
Critical blockers: <number>
Important blockers: <number>
Verification: PASS or FAIL
Verification evidence: <commands and results in one line>
Scenario coverage: COMPLETE or INCOMPLETE

Then a table `| Scenario | Check | Result |` with one row per delta-spec
scenario. Then findings as bullet lists under `### Critical`, `### Important`,
and `### Minor`, each with file:line, problem, and fix. Never start any other
line with `Word:`; the gate parser reads those as verdicts.
```
