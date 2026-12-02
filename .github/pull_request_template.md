## Summary

<!-- Describe the change and verification performed. -->

OpenSpec-Change: <change-id-or-none>

<!--
Feature PRs for OpenSpec work must replace the placeholder with one active
change ID. Use "none" only when this PR has no OpenSpec change. An archive
merge request is offered after `scripts/sdd_state.py archive` finishes, and
opened only if the human says yes. It does not use this marker.
-->

<!-- openspec: add-execution-modes-and-task-commits 3.1 -->

## OpenSpec execution (when this PR is a change)

- The change proposal must declare `standard` or `hard`, its rationale, and
  **human approval of the plan and mode before implementation** (see
  `openspec/config.yaml` and `docs/sdd/workflow.md`).
- **Standard:** OpenSpec apply loop and ordinary code/spec review; no `.sdd/`
  ceremony required.
- **Hard:** `.cursor/skills/openspec-superpowers-sdd` and
  `execution-contract.md`; local evidence, retries, and G1–G4 as documented in
  `docs/sdd/workflow.md`.

## Task commit trailers

For every completed tracked task `X.Y` on this branch, include exactly one
reachable commit whose message body contains:

```text
OpenSpec-Task: <change-id>#X.Y
```

Do not stack corrective commits for the same task ID. After a failed hard-mode
task review, reset/replace the rejected task commit
(`python3 scripts/sdd_state.py reset-rejected-task-commit <change> --task X.Y`;
use `--hard` only when keeping the diff is unsafe) before the replacement commit
carries the trailer.

CI runs `python3 scripts/validate_task_commits.py validate-active` on pull
requests. Hard-mode G3 runs the same checks for the change before the gate passes.

Linked epics: record parent epic and prerequisite changes in the OpenSpec
proposal metadata; each linked change keeps its own tasks, this marker, and
archive lifecycle.
