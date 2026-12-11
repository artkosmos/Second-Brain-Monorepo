## Summary

<!-- Describe the change and verification performed. -->

OpenSpec-Change: <change-id-or-none>

<!--
Replace the placeholder with the change ID, or with "none" when this PR has no
OpenSpec change. Keep exactly one such line. The "OpenSpec / Archived" check
fails while the named change is still active under openspec/changes/.
-->

## OpenSpec execution (when this PR is a change)

- The proposal declares `standard` or `hard` with the human's approval of the
  plan and mode before implementation (see `docs/sdd/workflow.md`).
- Both modes end with a clean final review. Its last step is the archive
  commit `chore(openspec): archive <change-id>`, which applies the delta specs
  to `openspec/specs/` and records approved project patterns in
  `openspec/project-patterns.md` before this PR opens.
- Review feedback: run `python3 scripts/openspec_archive.py unarchive <change-id>`,
  fix, pass the final review again, and archive again.

## Task commit trailers

Every completed task `X.Y` has exactly one reachable commit whose body holds:

```text
OpenSpec-Task: <change-id>#X.Y
```

Do not stack corrective commits for the same task ID. In hard mode, the
trailer commit comes only after a clean task review. No `openspec:` markers in
Markdown files. CI runs `python3 scripts/validate_task_commits.py validate-active`.
