# Design

## Context

The current bridge makes Superpowers the only implementation engine, and
`sdd_state.py` validates local evidence only for hard-style work. OpenSpec's
apply instructions already expose canonical task numbers and completion status,
but no project policy links those tasks to Git commits. The configured apply
guidance is also ignored by OpenSpec 2.2 because it is a scalar instead of an
array.

## Goals / Non-Goals

**Goals:**
- Preserve OpenSpec as the requirements and task source for both modes.
- Make `standard` practical for localized changes without `.sdd` ceremony.
- Retain the existing state-machine protections for `hard`.
- Enforce one reversible, discoverable task commit per completed checkbox.

**Non-Goals:**
- Add a custom OpenSpec epic schema or a persistent epic tracker.
- Store task SHA values in workflow state or task evidence.
- Infer whether a commit's code semantically belongs to its trailer; review
  remains responsible for that judgment.
- Change application runtime behavior.

## Decisions

### Record mode in the proposal

Each proposal has an **Execution mode** section containing `standard` or
`hard`, the risk rationale, and the explicit human approval. The project
configuration teaches artifact authors this requirement. `standard` invokes
the normal OpenSpec apply skill; `hard` invokes the renamed local execution
contract and Superpowers.

### Use one custom Git trailer

The footer `OpenSpec-Task: <change-id>#<task-id>` maps a task to its one
completion commit. It is stable across commit-message formatting and does not
require OpenSpec schema changes. Existing `openspec:` source comments continue
to map code units to their requirements; they are not commit identifiers.

### Validate at PR and G3 boundaries

A standalone read-only Python validator takes one active change or all active
changes. It obtains canonical completed task IDs from OpenSpec apply JSON and
scans commits reachable from `HEAD` for task trailers. It fails on a missing,
mismatched, or duplicate mapping. GitHub Actions invokes it for active changes
on pull requests; the hard-mode contract invokes it immediately before G3.

This boundary validation deliberately does not change `complete-task`, its
evidence grammar, or state schema. A missing trailer is caught before a PR or
G3, where it can be corrected without introducing SHA bookkeeping.

### Replace rejected task commits

Hard-mode review is a commit-acceptance gate. On a failed review, the
orchestrator resets the rejected task commit before dispatching a fresh
implementation attempt: `git reset --soft <task-base>` is the default because
it preserves the diff for correction. The agent may choose `git reset --hard
<task-base>` only when retaining the rejected changes is unsafe or misleading.
The replacement is the only reachable commit with that task's trailer; review
artifacts retain the rejected-review evidence.

### Link epics through proposal metadata

No new OpenSpec artifact or schema is needed. Proposal sections record an
optional parent epic identifier and a list of related/prerequisite changes.
Each change remains independently reviewable, mergeable, and archivable.

## Risks / Trade-offs

- [A trailer is forgotten during implementation] → CI and the hard G3
  precondition reject the change before it proceeds.
- [History rewrite changes a SHA] → validation reads the current reachable
  branch history and trailers rather than persisting stale SHAs.
- [A single commit contains work beyond its declared task] → independent review
  and small task design remain required; a trailer alone cannot infer intent.
- [The validator sees prior history] → change IDs are unique and validation
  matches both the active change ID and canonical task ID.

## Migration Plan

1. Introduce the validator and run it in CI.
2. Update project artifacts, skills, README, and repository SDD guidance together.
3. New changes declare an execution mode and use task trailers.
4. Archived changes are historical records and are not backfilled.
