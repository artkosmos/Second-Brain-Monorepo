---
name: decision-log-rollup
description: Use as the first part of every OpenSpec archive, or when the user asks to collect decision logs, to move recurring decisions into openspec/project-patterns.md after human approval.
disable-model-invocation: true
---

# Decision log rollup

Find decisions that recur across changes and propose them as project patterns
in `openspec/project-patterns.md`. Behavior never goes here: behavior belongs
in delta specs, and archive syncs it into `openspec/specs/`.

## When to run

- As part of every archive: after a clean final review, before the archive
  command. The archive commit carries the patterns file, so do not commit it
  here.
- The human asks to collect decision logs or update project patterns.

Never run on a timer, inside an implementation task, or mid-planning.

## Steps

1. List every `decision-log.md` under `openspec/changes/` and
   `openspec/changes/archive/`.
2. Read them. Collect decisions that apply beyond one change: conventions,
   tool choices, constraints, and trade-offs that two or more changes repeat,
   or that one change states as a project-wide rule.
3. Skip one-off choices, rationale for rejected options, change IDs, sizes,
   and anything already in `openspec/project-patterns.md`.
4. If a decision describes product or system behavior missing from
   `openspec/specs/`, do not write it anywhere. Report it as a spec gap for a
   new OpenSpec change.
5. No candidates: say so in one line and continue with the archive.
6. Otherwise show the human each candidate pattern with the decision-log
   paths it came from. Wait for approval.
7. Write only approved patterns into `openspec/project-patterns.md`, one short
   rule each, with its source paths.

## Rules

- One pass per request. Never loop silently.
- Never edit `openspec/specs/` or create an OpenSpec change.
- Never commit; the archive command commits the patterns file. Outside an
  archive, ask the human where to commit.
- The decision log stays the record of why. The pattern states the rule.
- Never create `docs/adr/`. A one-off choice stays in the change's decision log
  and design. Only a recurring rule is written here.
