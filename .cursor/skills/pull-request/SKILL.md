---
name: pull-request
description: Drafts English GitHub pull request titles and descriptions for this repo. Use when creating or editing a PR, drafting a PR body, or running gh pr create or gh pr edit.
---

# Pull requests

Write PR titles and bodies in English only.

## Title

Short phrase naming the user-visible change or the OpenSpec change theme. Not a commit subject dump.

## Body template

Use exactly these sections. Do not add OpenSpec execution notes, task-commit trailer lists, or other diary blocks.

```markdown
## Summary

<What changed, user-visible effect, and verification you ran if relevant. A few sentences is fine.>

OpenSpec-Change: <change-id-or-none>

## Test plan

- [ ] <how to verify>
```

### OpenSpec-Change

- Exactly one `OpenSpec-Change:` line in the body (inside Summary is fine)
- Use the change ID when this PR ships an archived OpenSpec change
- Use `none` when there is no OpenSpec change
- The `OpenSpec / Archived` CI check requires this line; see `.github/pull_request_template.md`

### Test plan

Short checklist for a reviewer. Unchecked boxes are fine.

## Creating PRs

When the user asks to open a PR, read `.github/pull_request_template.md` and follow the user's PR workflow (branch diff, `gh pr create`, and so on). Prefer this template over copying the old long template sections.