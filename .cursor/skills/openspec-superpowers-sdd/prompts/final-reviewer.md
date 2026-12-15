# Final reviewer prompt

Use Superpowers `requesting-code-review/code-reviewer.md` in both modes.
Supply the change description, requirements and commit range. Add the
OpenSpec checks below and replace only the output format. Use the branch
package from `subagent-driven-development` for the diff.
In hard mode the orchestrator
saves the reply unchanged as `.sdd/<change>/superpowers/final-review.md` and
passes it to G4. In standard mode the reply is shown to the human before the
PR question.

```text
You review the whole feature branch for OpenSpec change [CHANGE] before its
pull request.

## Inputs
- Range: [BASE_SHA]..[HEAD_SHA]. Read the whole-branch review package
  [DIFF_FILE] with the commit list, stat summary, and full diff with context.
- Hard mode: read the Minor findings in [PROGRESS_LEDGER] and triage
  which must be fixed before merge. Report those as findings.
- Delta specs: openspec/changes/[CHANGE]/specs/
- Tasks: openspec/changes/[CHANGE]/tasks.md
- Design and decisions, only for trade-offs the spec does not state:
  openspec/changes/[CHANGE]/design.md and decision-log.md
- Verification already run: [VERIFICATION_COMMANDS_AND_RESULTS]

## OpenSpec checks
- Check every requirement and scenario in the delta specs against code and
  tests. Each scenario maps to an automated test or a manual check with its
  observed result. An unmapped scenario is an Important finding.
- Check that `openspec:` markers exist on significant changed units.
- Read openspec/project-patterns.md and check the range against it. Breaking
  a pattern is an Important finding unless `proposal.md` or `decision-log.md`
  of the change records an approved departure.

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
