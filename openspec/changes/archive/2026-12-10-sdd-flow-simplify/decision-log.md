# Decision log

## Sources

- Audit of `docs/sdd/workflow.md`, `.cursor/skills/openspec-superpowers-sdd/`,
  `.cursor/skills/openspec-sdd/`, `.cursor/skills/decision-log-rollup/`,
  `.cursor/rules/openspec-sdd.mdc`, `openspec/config.yaml`, `scripts/`, and
  `.github/workflows/quality-gates.yml` on 2026-12-10.
- Notion page "SDD (агентная разработка)": sync and archive happen before the
  final gate in the same PR; the final gate confirms the final SHA; a docs-only
  diff after a check keeps earlier results valid.
- Superpowers `subagent-driven-development/task-reviewer-prompt.md` and
  `requesting-code-review/code-reviewer.md` output formats.

## Decisions

- Archive inside the feature PR, as its last commit. The owner chose this over
  the post-merge archive PR on 2026-12-10.
- The archive commit is allowed only when the diff since the G4 commit touches
  `openspec/` alone. G4 then stays valid for the merged SHA.
- PR feedback after the archive commit requires `git revert` of that commit.
  The utility checks that `openspec/changes/<change>/` exists again before
  `archived -> implementation`.
- G4 records `HEAD` in the gate as `head_sha`. Gates other than G4 keep
  `head_sha: null`.
- Old state files migrate on load: `awaiting_archive` becomes `pr_open`, the
  `archive` block and the `merged_sha`/`checks_green` fields are dropped, and
  gates gain `head_sha: null`.
- Cleanup deletes `.sdd/<change>` directly. The tombstone is removed: a failed
  delete leaves a directory that the next cleanup deletes.
- The task-commit validator finds archived changes from
  `git diff --diff-filter=A <base>...HEAD`. The base is `--base`, otherwise
  `origin/$GITHUB_BASE_REF`. Without a base it validates active changes only.
- Reviewer prompts live in `.cursor/skills/openspec-superpowers-sdd/prompts/`.
  They replace the upstream templates for this repository, so upstream format
  changes cannot break the gates.
- Final review adds `Scenario coverage: COMPLETE`. This covers the Tester role
  from the Notion process without a new stage.
- `standard` mode stops using the vendor `openspec-apply-change` skill as its
  engine. It uses apply JSON like hard mode, plus one final review.
- `/openspec-sdd` routes both planning and implementation. The mode comes from
  the proposal; changing it returns the change to planning.
- `decision-log-rollup` writes recurring decisions to
  `docs/sdd/project-patterns.md` after human approval. Behavior belongs in
  delta specs at G1, so the rollup no longer edits `openspec/specs/`.
- Planning reads `docs/sdd/project-patterns.md` before the proposal and specs,
  through `openspec/config.yaml` and the contract's Planning section. The
  implementer, task reviewer, and final reviewer prompts read it too. A
  departure needs the human's approval in the decision log; reviewers treat an
  unapproved one as Important. Owner requested this in chat on 2026-12-10.
- Execution mode is `standard`: workflow tooling only, covered by
  `tests/sdd`. The owner confirms the mode before the feature PR.
- CI keeps its current triggers. The documentation stops claiming a push
  trigger on `main`.
- Archive closes the final review and comes before the PR, not after
  approval. Anyone may then merge, and the reviewer sees code and the updated
  `openspec/specs/` in one diff. Owner requested this in chat on 2026-12-10,
  after finding that a PR merged by someone else skipped the archive.
- The agent archives without a separate question: the archive commit is local
  and reverts with one command. The human's yes before push and PR covers it.
- `scripts/openspec_archive.py` owns the archive commit, `unarchive`, and the
  PR check, so standard and hard mode share them. `unarchive` reverts the
  newest commit whose subject is exactly `chore(openspec): archive <change>`.
- Hard mode: `archive` runs in `verification` after G4, and `pr_open` is
  reachable only from `archived`. The PR URL is no longer an archive
  precondition.
- The PR archive check is its own workflow, `openspec-archive.yml`, because it
  must rerun when the PR body is edited; adding `edited` to Quality gates
  would rerun every job. It reads files only and needs no OpenSpec CLI.
- The `decision-log-rollup` pass is part of every archive and runs before the
  archive command. Approved patterns land in the archive commit: patterns
  derive from the specs and decision logs that the archive settles, and
  `unarchive` then reverts both. Owner decided this in chat on 2026-12-10;
  it replaces the post-cleanup rollup, which had no branch to commit to.
- A PR merged without archive (admin bypass) gets an archive-only PR from
  `main`. No automatic post-merge archive bot: it needs write access and
  leaves `main` without current specs between two merges.
