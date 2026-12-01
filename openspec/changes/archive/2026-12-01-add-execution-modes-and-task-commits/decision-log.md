# Decision log

## 2026-12-01 — Two execution modes

**Decision:** Every change declares `standard` or `hard` in its proposal.

**Rationale:** Small localized work needs a lower-ceremony OpenSpec path, while
security, migration, public-contract, destructive, and cross-cutting work keeps
the established Superpowers and SDD state-machine controls.

**Approval:** Human owner selected proposal-based mode approval.

## 2026-12-01 — Boundary validation for task commits

**Decision:** Use one `OpenSpec-Task: <change-id>#<task-id>` Git trailer and a
read-only validator at PR/G3 boundaries. Do not add SHA fields to state or
evidence and do not change `complete-task`.

**Rationale:** The validator makes task-level reversibility enforceable without
turning local SDD state into a Git commit ledger.

**Approval:** Human owner selected the balanced approach.

## 2026-12-01 — Replace rejected hard-mode task commits

**Decision:** A failed hard-mode task review resets the rejected task commit
before reimplementation. Use soft reset by default; allow hard reset only when
the rejected diff is unsafe to preserve.

**Rationale:** Corrective commits leave rejected implementation in reachable
history and make the task trailer an incomplete acceptance boundary.

**Approval:** Human owner approved this policy in chat on 2026-12-01.

## 2026-12-01 — Linked changes for epics

**Decision:** Model an epic as related OpenSpec changes rather than installing
or creating a custom epic schema.

**Rationale:** Each change remains independently reviewable, mergeable, and
archivable while proposals document their dependencies.

## 2026-12-01 — Proposal Execution mode section for this change

- Decision: Record this change itself as `hard` in `proposal.md`, with
  cross-cutting/destructive-reset rationale and the 2026-12-01 human approval.
- Why now: Final review blocked G4 because the proposal described the feature
  but never declared this change's own mode.
- Alternatives: Rely on G2 state evidence / tasks.md follow-up only — rejected;
  the spec requires the section on the proposal.
