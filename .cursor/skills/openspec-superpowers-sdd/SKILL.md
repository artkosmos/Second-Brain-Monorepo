---
name: openspec-superpowers-sdd
description: Use when creating or discussing an OpenSpec change, starting or resuming implementation, reviewing tasks, handing off development, addressing PR feedback, recovering an archive, or cleaning up a completed change.
---

# OpenSpec + Superpowers SDD orchestrator

OpenSpec owns requirements and checkboxes. Superpowers owns implementation and
review. This skill owns the lifecycle bridge; `bridge.md` contains the detailed
execution contract.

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
| Implementation | Require `implementation_ready` or `implementation`; read state, latest applicable handoff, and every OpenSpec `contextFiles`; follow `bridge.md`. |
| Verification | Pass G3 only in implementation through real OpenSpec completion checks and the exact `progress.md` ledger format; transition to `verification`; only there may exact final-review verdicts and verification evidence pass G4 before `pr_open`. |
| PR feedback | Preserve PR metadata/history; unresolved feedback transitions `pr_open -> implementation`, invalidating G3/G4. Run the normal task/review/retry/checkbox/evidence loop, then fresh G3, verification, fresh G4, and return to `pr_open`. |
| Archive | Preserve `.sdd/<change>` through PR feedback. Only with no active task/block, fresh passed G4, merged feature SHA, and green checks may `pr_open` transition to `awaiting_archive`; deterministic CI owns archive creation. |
| Cleanup | Use guarded cleanup only after archive PR merge and exact SHA confirmation. |

## Non-negotiable rules

- Run `openspec instructions apply --json` only to obtain task/context/progress
  and update the exact task checkbox. Never run its generated
  `openspec-apply-change` loop as a second implementation engine.
- Implementation and review always use Superpowers
  `subagent-driven-development`.
- Speed or deadlines never bypass review, retries, gates, or escalation.
- After clean review, verify and update the exact OpenSpec checkbox, confirm
  apply progress, and append evidence before `complete-task` clears state.
- Passed gates reject empty evidence. G3/G4 require `--evidence-file` and the
  machine-readable formats in `bridge.md`; prose or substring matches cannot
  satisfy them.
- Starting implementation work invalidates G3/G4; starting a verification
  finding invalidates G4. Returning from verification to implementation also
  invalidates both. PR feedback must first transition `pr_open` to
  implementation, which retains PR metadata while invalidating both gates.
  Never reuse a stale pass after fixes.
- Do not change/relax the spec, absorb scope, resolve a spec conflict, continue
  blocked work, mutate main during archive failure, or delete `.sdd` early.
- Before changing behavior in code marked `openspec: <change-id>`, read that
  change's `specs/`, `design.md`, and `decision-log.md` under
  `openspec/changes/<change-id>/` or `openspec/changes/archive/`. There is no
  separate ID index. PRs with `OpenSpec-Change: none` add no marker.
- Before ending unfinished implementation/review, run `prepare-handoff` with
  branch/commit/diff, completed and active tasks, checks, findings, blockers,
  and one exact next action.

## Common mistakes

- Treating chat or a handoff as stronger than OpenSpec artifacts.
- Marking a checkbox before clean spec and quality review evidence.
- Starting another task without `set-task`, or failing to call `retry` after a
  failed review.
- Calling G3 from a green aggregate check without per-task evidence.
- Auto-resolving archive conflicts or using cleanup before both merged SHAs.

Read [bridge.md](bridge.md) before implementation, resume, review, handoff, or
archive actions.
