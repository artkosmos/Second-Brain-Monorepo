---
name: openspec-superpowers-sdd
description: Use when creating or discussing an OpenSpec change, starting or resuming implementation, reviewing tasks, handing off development, addressing PR feedback, recovering an archive, or cleaning up a completed change.
disable-model-invocation: true
---

# OpenSpec + Superpowers SDD orchestrator

<!-- openspec: add-execution-modes-and-task-commits 1.2 -->
<!-- openspec: add-execution-modes-and-task-commits 3.1 -->

OpenSpec owns requirements and checkboxes. Superpowers owns implementation and
review. Use this skill for **hard**-mode changes. Each proposal's execution mode
selects `standard` (OpenSpec apply loop and ordinary PR review) or **hard**
(Superpowers orchestration below). `execution-contract.md` defines both modes;
the hard-mode sections contain the detailed lifecycle protocol.

## Select the change

1. Locate the repository root. Inspect `openspec list --json` and ignored
   `.sdd/*/workflow-state.yaml`.
2. If no relevant change exists, take the discovery/planning path.
3. If exactly one active change/state exists, select it and announce it.
4. If several exist, ask the human owner to select one. Never guess.

Authority is: `openspec/` > workflow state > latest applicable handoff > chat.

## Phases

| Phase | Required action |
|---|---|
| Discovery | Default to OpenSpec explore; use brainstorming only for new or ambiguous product/UX work; use grilling only for high-risk, contradictory, migration, public-contract, or auth/security escalation. |
| Planning | Author proposal/spec/design/tasks; record material decisions and sources in `openspec/changes/<change>/decision-log.md`; run strict validation before G1; initialize local state and set G1 only in discovery/planning with evidence. |
| Approval | In planning, set G2 only after explicit human approval, transition to `implementation_ready`, and ask the user to open a new implementation chat. Planning interruption/boundary intentionally uses authoritative OpenSpec artifacts plus state—not a prose handoff, which could become stale competing requirements. |
| Implementation | Require `implementation_ready` or `implementation`. Read the contract section "Implementation, stable IDs, and checkbox protocol" only. From the latest apply JSON, keep the active task. Read the spec section that task cites. Follow that contract section for dispatch and review. |
| Verification | Pass G3 only in implementation through real OpenSpec completion checks and the exact `progress.md` ledger format; transition to `verification`; only there may exact final-review verdicts and verification evidence pass G4 before `pr_open`. |
| PR feedback | Preserve PR metadata/history; unresolved feedback transitions `pr_open -> implementation`, invalidating G3/G4. Run the normal task/review/retry/checkbox/evidence loop, then fresh G3, verification, fresh G4, and return to `pr_open`. |
| Archive | After the human asks to archive and the feature PR is merged, `archive` moves the change with OpenSpec, commits, and deletes `.sdd/<change>`. Then offer a merge request for that branch. Push and `gh pr create` only if the human says yes. |

## Non-negotiable rules

- Continuous hard-mode execution: after a clean task review, checkbox update,
  ledger append, and `complete-task`, immediately `set-task` the next incomplete
  OpenSpec task and continue. Do not end the turn, ask whether to continue, or
  emit a progress-only final answer between tasks. Final answers are allowed
  only when OpenSpec apply reports `all_done`, the change is blocked, a
  genuine ambiguity needs the human owner, or the user interrupts.

- Run `openspec instructions apply --json` only to obtain task/context/progress
  and update the exact task checkbox. Never run its generated
  `openspec-apply-change` loop as a second implementation engine.
- Implementation and review always use Superpowers
  `subagent-driven-development`. Do not load `writing-plans` or
  `test-driven-development` unless the active OpenSpec task explicitly
  requires that skill.
- Speed or deadlines never bypass review, retries, gates, or escalation.
- After clean review, verify and update the exact OpenSpec checkbox, confirm
  apply progress, and append evidence before `complete-task` clears state.
- Passed gates reject empty evidence. G3/G4 require `--evidence-file` and the
  machine-readable formats in `execution-contract.md`; prose or substring matches cannot
  satisfy them.
- Starting implementation work invalidates G3/G4; starting a verification
  finding invalidates G4. Returning from verification to implementation also
  invalidates both. PR feedback must first transition `pr_open` to
  implementation, which retains PR metadata while invalidating both gates.
  Never reuse a stale pass after fixes.
- Do not change/relax the spec, absorb scope, resolve a spec conflict, continue
  blocked work, mutate main during archive failure, or delete `.sdd` early.
- Before changing behavior in code marked `openspec: <change-id>`, read the
  spec section that states the behavior you are changing, under
  `openspec/changes/<change-id>/specs/` or `openspec/changes/archive/`. Open
  `design.md` or `decision-log.md` only for a trade-off the spec does not
  state. There is no separate ID index. PRs with `OpenSpec-Change: none` add
  no marker.
- Before ending unfinished implementation/review, write a schema
  `--summary-file` (`## Done` … `## Suggested skills`, all non-empty; link
  artifacts, do not copy requirements), then run `prepare-handoff` with that
  file and one exact `--next-action`.

## Common mistakes

- Treating chat or a handoff as stronger than OpenSpec artifacts.
- Marking a checkbox before clean spec and quality review evidence.
- Starting another task without `set-task`, or failing to call `retry` after a
  failed review.
- Ending the turn after one completed task while incomplete OpenSpec tasks remain.
- Calling G3 from a green aggregate check without per-task evidence.
- Auto-resolving archive conflicts or archiving before GitHub shows the feature PR merged.

Read one section of [execution-contract.md](execution-contract.md): Implementation for a task, "G3, G4, PR, and archive sequence" for verification or archive, "Handoffs, precedence, and blocked sessions" for a handoff, "Planning and exact gates" for planning, "Standard mode" for a standard change. Do not read the rest of the file in the same turn.
