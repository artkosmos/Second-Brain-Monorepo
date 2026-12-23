---
name: commit-message
description: Drafts English git commit messages for this repo. Use when the user asks to commit, when drafting a commit message, or when running git commit during OpenSpec SDD work.
---

# Commit messages

Write commit messages in English only.

## Shape

- One continuous message: what changed, plus a little scope or reason if the first line alone is unclear
- Do not use section numbers, task IDs, or copies of `tasks.md` headings in that text
- After one blank line, add only required OpenSpec trailers (`OpenSpec-Task:` or `OpenSpec-Change:`)
- Do not add extra titled blocks or split "subject" and "body" in prose; git uses the first line as the headline and the rest as body automatically

Aim for a bit more than a bare one-liner, not a changelog.

## OpenSpec trailers

Section squash or the last subtask of a `## N` section:

```text
<text describing the section work in one or more sentences on the lines above>

OpenSpec-Task: <change-id>#<task-id>
```

One `OpenSpec-Task:` line per subtask in that section. No trailers from other sections.

Archive and rollup commits keep the existing subjects:

- `chore(openspec): archive <change-id>`
- `chore(openspec): rollup <change-id>`

Body: `OpenSpec-Change: <change-id>` only (plus trailer rules from the archive script).

Intermediate implementer commits during a section follow the same English message rule. Trailers appear only on the squashed section commit unless the workflow step says otherwise.

## Example

```text
Add normalized tag names to note schemas. Trim, lowercase, dedupe, and sort tags on write. Drop unused comma-separated helpers.

OpenSpec-Task: persist-note-tags#1.1
OpenSpec-Task: persist-note-tags#1.2
OpenSpec-Task: persist-note-tags#1.3
```

## Safety

Follow the user's git safety rules: no `git config` changes, no `--no-verify`, no amend unless their rules allow it, no force push unless explicitly requested.