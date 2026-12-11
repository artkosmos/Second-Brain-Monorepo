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
- Both modes end with a clean final review. G4 records `HEAD`. A rollup
  commit, when patterns change, contains only `openspec/project-patterns.md`.
  The archive commit `chore(openspec): archive <change-id>` applies the delta
  specs to `openspec/specs/` and does not include that file.
- Review feedback: run `python3 scripts/openspec_archive.py unarchive <change-id>`,
  fix, pass the final review again, and archive again.

## Task commit trailers

Each `## N` section has exactly one reachable commit. Its body holds one line
per subtask of that section and no subtask of another section:

```text
OpenSpec-Task: <change-id>#X.Y
```

Do not put two sections in one commit, and do not repeat a task ID. In hard
mode, that commit comes only after a clean review of the section's last
subtask. No `openspec:` markers in Markdown files. CI runs
`python3 scripts/validate_task_commits.py validate-active --no-section-commit`
and does not fail when a section's tasks span more than one commit.
