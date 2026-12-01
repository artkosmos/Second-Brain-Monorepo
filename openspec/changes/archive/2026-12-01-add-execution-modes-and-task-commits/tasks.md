# Tasks

## 1. Execution-mode contract

- [x] 1.1 Update `openspec/config.yaml` so proposal rules require execution mode, rationale, approval, and optional epic links; make `operations.apply.guidance` a valid string array. Verify `openspec context --json` emits no guidance warning.
- [x] 1.2 Rename the local bridge to `execution-contract.md` and update its skill link. Document `standard` as OpenSpec apply with normal PR review and `hard` as the existing Superpowers/state-machine path. Verify all repository references resolve to the new filename.
- [x] 1.3 Update the execution contract and SDD workflow tests so failed hard-mode reviews reset and replace task commits; use soft reset by default and hard reset only when rejected changes are unsafe to retain.

## 2. Task-commit validation

- [x] 2.1 Add failing isolated tests for task-commit validation: a completed task has one matching trailer, and missing, mismatched, or duplicate trailers fail. Verify the new tests fail before the validator exists.
- [x] 2.2 Implement `scripts/validate_task_commits.py` to read completed canonical task IDs from OpenSpec apply JSON and validate reachable `OpenSpec-Task: <change>#<task>` trailers. Verify the validator tests pass.
- [x] 2.3 Run task-commit validation for active changes in the PR quality gate and before hard-mode G3. Verify the workflow test and validator integration test cover both invocation paths.

## 3. Project guidance

- [x] 3.1 Update the README, SDD workflow documentation, workflow-test documentation, and PR template for mode selection, task trailers, corrective tasks, linked epic changes, and validator boundaries. Verify documented commands and paths exist.

## 4. Integration check

- [x] 4.1 Run `openspec validate add-execution-modes-and-task-commits --strict`, `python3 -m unittest discover -s tests/sdd -v`, and the changed quality-gate static checks. Verify all commands exit 0.

## Workflow follow-up

- Obtain human approval of this plan and its `hard` execution mode before implementation.
- Open a new implementation chat after approval.
- Archive the change only after its feature PR is merged and checks are green.
