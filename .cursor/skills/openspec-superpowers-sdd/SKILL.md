---
name: openspec-superpowers-sdd
description: Hard-mode orchestration for an approved OpenSpec change. Reached only through the /openspec-sdd router; never invoked on its own.
disable-model-invocation: true
---

# Hard-mode SDD orchestrator

Reached from `/openspec-sdd` for an approved `hard` change. OpenSpec owns
requirements and checkboxes. Superpowers subagents implement and review. The
local state in `.sdd/<change>/` enforces order and evidence.

Procedures live in [execution-contract.md](execution-contract.md). Read
"Shared implementation rules" and "Hard mode" for the task loop, G3, and G4.
Read another section only when the phase changes.

## Roles

- Orchestrator (this chat): state commands, briefs, review packages,
  checkboxes, section squash, and gates. It never implements and never edits
  reviewer verdicts.
- Implementer: one fresh subagent per attempt, from
  [prompts/implementer.md](prompts/implementer.md).
- Task reviewer: one fresh subagent per review, from
  [prompts/task-reviewer.md](prompts/task-reviewer.md).
- Final reviewer: one subagent per final review, from
  [prompts/final-reviewer.md](prompts/final-reviewer.md).
- Human owner: approves the plan, unblocks, answers escalations, and says yes
  to every push and PR.

Follow Superpowers `subagent-driven-development/SKILL.md` and its upstream
templates. The local prompts supply OpenSpec context, checks, and evidence
formats. Use the execution contract for section squash, gates, archive and
PR handling. Pick subagent models from the workspace subagent-model rule.

## Common mistakes

- Treating chat or a handoff as stronger than OpenSpec artifacts.
- Flipping a checkbox or squashing a section before a clean review.
- Rewriting a reviewer's verdict lines instead of saving the reply unchanged.
- Skipping `retry` after a failed review, or starting another task without
  `set-task`.
- Ending the turn after one task while tasks remain.
- Reusing a gate pass after new work reset it.
- Archiving with code changes after the G4 commit, or opening the PR before
  the archive commit.
- Fixing PR feedback without `openspec_archive.py unarchive` first.
