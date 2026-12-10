# sdd-execution Specification

## Purpose

Defines selectable execution paths and traceable Git commits for repository
changes without changing OpenSpec's built-in planning schema.

## Requirements

### Requirement: A change declares an approved execution mode
Every change proposal SHALL declare `standard` or `hard` as its execution mode,
state the reason for the selection, and record the human approval before
implementation begins.

#### Scenario: Human approves a standard change
- **WHEN** a proposal identifies a localized, low-risk change as `standard`
- **THEN** the approved proposal records `standard` and its selection reason

#### Scenario: Risk requires hard mode
- **WHEN** a change affects authentication, security, a migration, a public
  contract, destructive behavior, or multiple cross-cutting components
- **THEN** its proposal requires `hard` mode unless the human owner explicitly
  records another decision

### Requirement: Standard mode uses the OpenSpec apply loop
A `standard` change SHALL use OpenSpec apply instructions, run its specified
verification, and receive ordinary feature-PR review without requiring local
SDD state, evidence, or G1–G4.

#### Scenario: Standard change completes without local state
- **WHEN** a standard change completes all tracked tasks
- **THEN** it can be prepared for feature-PR review without a `.sdd` directory

### Requirement: Hard mode uses the SDD execution contract
A `hard` change SHALL use the repository execution contract, including
Superpowers implementation and independent review, local evidence, retries,
handoffs, and G1–G4.

#### Scenario: Hard change begins implementation
- **WHEN** a hard change enters implementation
- **THEN** its execution follows the local SDD state and task-review protocol

### Requirement: Completed tasks have traceable commits
Each completed tracked task SHALL map to exactly one reachable Git commit whose
message has `OpenSpec-Task: <change-id>#<task-id>`. A validator SHALL reject
missing, mismatched, or duplicate mappings before feature-PR validation and
before G3 in hard mode.

#### Scenario: One task has one matching commit
- **WHEN** task `2.1` is complete for change `sample-change`
- **THEN** one reachable commit contains `OpenSpec-Task: sample-change#2.1`

#### Scenario: A completed task has no matching commit
- **WHEN** a closed task has no matching task trailer
- **THEN** task-commit validation fails

#### Scenario: A task trailer is duplicated
- **WHEN** two reachable commits contain the same change ID and task ID trailer
- **THEN** task-commit validation fails

### Requirement: Hard-mode commits after a clean task review
A hard-mode task SHALL keep implementation changes in the working tree until
task review reports clean Spec compliance and Task quality. The workflow SHALL
NOT create the task's `OpenSpec-Task` commit before that clean review. After a
failed or changes-required review, the workflow SHALL record `retry` and keep
correcting the same working tree without resetting a task commit. After a clean
review, the orchestrator SHALL create exactly one reachable commit with that
task's `OpenSpec-Task` trailer before `complete-task`.

#### Scenario: A hard-mode task review requires changes
- **WHEN** a task review reports failed or changes-required findings
- **THEN** no `OpenSpec-Task` commit for that task exists yet, and
  reimplementation continues on the same working tree after `retry`

#### Scenario: A hard-mode task review passes
- **WHEN** a task review reports Spec compliance PASS and Task quality APPROVED
- **THEN** exactly one reachable commit with that task's `OpenSpec-Task`
  trailer is created before `complete-task` clears the active task

### Requirement: An epic links independent changes
An epic SHALL be represented by related OpenSpec changes. Each linked change
SHALL identify its parent epic and dependencies in its proposal while retaining
its own tasks, feature PR, and archive lifecycle.

#### Scenario: A linked epic change is planned
- **WHEN** a change belongs to an epic
- **THEN** its proposal records the parent epic and any prerequisite changes
