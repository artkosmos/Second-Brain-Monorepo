---
name: decision-log-rollup
description: Use after a successful OpenSpec archive, or when the user asks to collect decision logs, to write missing durable behavior from those logs into openspec/specs/.
disable-model-invocation: true
---

# Decision log rollup

Read decision logs and write missing current behavior into the base specs at
`openspec/specs/`. Do not open another OpenSpec change. Never invent
requirements that the logs do not state as current behavior.

## When to run

- The human asks to collect decision logs, roll up decisions, or sync decisions
  into the base / main specs.
- Immediately after a successful `python3 scripts/sdd_state.py archive <change>`
  in the same session, and only when the human says yes to this pass (same
  pattern as offering a merge request).

Do not run on a timer, inside an implementation task, or mid-planning.

## Steps

1. Locate every `decision-log.md` under `openspec/changes/` (active changes and
   `openspec/changes/archive/`). List the paths you will read.
2. Read those logs. Extract only decisions that describe **current** product or
   system behavior that should live in a main spec.
3. Skip:
   - rationale, rejected alternatives, and process notes
   - execution mode (`standard` / `hard`) and local workflow ceremony
   - one-off change IDs, branch names, and transient sizes or measurements
   - anything already present in `openspec/specs/`
4. Compare candidates against the matching capability files under
   `openspec/specs/`. Prefer the capability path already used by related deltas.
5. If nothing is missing, say so and stop. Do not create a change. Do not edit
   specs.
6. If something durable is missing, edit `openspec/specs/` directly. Add or
   extend the matching capability spec with normative SHALL requirements and
   scenarios for that behavior. Create the capability file only when none
   exists. Do not create `openspec/changes/<new-change>/`. Do not paste the
   decision log into the spec.
7. Show the human the spec files changed and the decision-log paths each
   requirement came from.

## Non-negotiable rules

- The output is the base spec, not a new task or change.
- One pass per request or post-archive offer. Do not loop silently.
- Keep the decision log as the record of why. The spec states the behavior.
