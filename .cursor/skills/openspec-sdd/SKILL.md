---
name: openspec-sdd
description: Invoke this skill only when the user explicitly types the slash command /openspec-sdd or the skill name openspec-sdd. Do not invoke it from natural language, from keywords such as implement or fix, or automatically.
disable-model-invocation: true
---

# OpenSpecSDD

This is the only entry point for the OpenSpec SDD flow. If the user did not type `/openspec-sdd` or the skill name `openspec-sdd` in this message, stop. Do not start OpenSpec. Do not read a proposal, spec, or the bridge skill. Do ordinary work.

## 1. Select the change

Run `openspec list --json`.

- The user named a change: use that name.
- One active change: use it and say the name.
- Several active changes: list the names and wait for the user to pick one.
- None: say so and wait. Do not create a change in this step.

## 2. Load and judge scope

Read that change's `proposal.md` and the spec files under its `specs/` directory. Do not read `design.md`, `tasks.md`, or `decision-log.md` yet.

From the proposal and specs, state in a short paragraph: what the change covers, what it excludes, and whether it touches auth, a public contract, a migration, or destructive work.

## 3. Ask for the mode

Ask the user to choose `standard` or `hard`. Mention the mode already written in the proposal when one is there. Wait for the answer. Do not choose the mode yourself.

## 4. Route

**standard.** Follow `.agents/skills/openspec-apply-change/SKILL.md`. OpenSpec apply is the engine. Do not start subagent-driven development.

**hard.** Follow `.cursor/skills/openspec-superpowers-sdd/SKILL.md` and only the current section of `.cursor/skills/openspec-superpowers-sdd/execution-contract.md`. Superpowers `subagent-driven-development` is the engine: one implementer, then one task reviewer, and one final review. Do not use test-driven development. Do not write red-green cycles. Do not follow or load `writing-plans`; that block in the execution contract stays in force. Do not run the full test suite on every sub-agent change.
