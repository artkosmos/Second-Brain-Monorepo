---
name: openspec-sdd
description: Invoke this skill only when the user explicitly types the slash command /openspec-sdd or the skill name openspec-sdd. Do not invoke it from natural language, from keywords such as implement or fix, or automatically.
disable-model-invocation: true
---

# OpenSpec SDD router

This is the only entry point for the OpenSpec SDD flow, for planning and for
implementation. If the user did not type `/openspec-sdd` or `openspec-sdd` in
this message, stop and do ordinary work.

Contract: `.cursor/skills/openspec-superpowers-sdd/execution-contract.md`.
Read only the section named below.

## 1. Select the change

Run `openspec list --json` and list `.sdd/*/workflow-state.yaml`.

- The user named a change: use it.
- Exactly one active change: use it and say its name.
- Several: list them and wait for the user to pick. Never guess.
- None, or the user asks for new work: go to Planning.

## 2. Pick the phase

Read only the `## Scope` section of `proposal.md` (mode and approval lines).

| Situation | Phase | Contract section |
|---|---|---|
| No change, or the proposal lacks a mode or a recorded human approval | Planning | Planning |
| Approved `standard` change with open tasks or no final review yet | Standard implementation | Standard mode |
| Approved `hard` change, state in `implementation_ready` through `verification` | Hard implementation | follow `openspec-superpowers-sdd/SKILL.md` |
| Clean final review, hard state `archived` or `pr_open`, PR feedback, a merged PR, or the human asks to archive or unarchive | PR, archive, cleanup | PR, archive, and cleanup |
| Blocked state, or the human asks for a handoff | Handoff | Handoffs and blocked state |

The mode comes from the approved proposal. Do not ask for it again. If the
human wants another mode, the change returns to Planning: update the proposal
and record that the user approved the new mode and the date.

## 3. Implementation needs a fresh chat

Planning ends with "open a new chat and run `/openspec-sdd`". Never start
implementation in the planning chat.
