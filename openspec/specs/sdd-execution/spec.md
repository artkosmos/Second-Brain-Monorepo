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
A `standard` change SHALL take tasks and progress from OpenSpec apply
instructions, run each task's specified verification, and pass one final
review before the feature PR opens. It SHALL NOT require local SDD state,
task evidence directories, retries, handoffs, or G1–G4.

#### Scenario: Standard change completes without local state
- **WHEN** a standard change completes all tracked tasks
- **THEN** it can be prepared for feature-PR review without a `.sdd` directory

#### Scenario: Standard change is reviewed before the PR
- **WHEN** a standard change completes all tracked tasks
- **THEN** one final review reports its verdicts before the agent asks to open
  the feature PR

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
A hard-mode task SHALL stay uncommitted in the working tree until its task
review is clean. After a clean review, the orchestrator SHALL create exactly
one commit with that task's `OpenSpec-Task` trailer before `complete-task`.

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

### Requirement: A change is archived inside its feature PR
A change SHALL be archived as the closing step of a clean final review, in its
own commit on the feature branch, before the feature PR opens. The archive
commit SHALL change only `openspec/`; in hard mode, nothing else SHALL differ
from the commit recorded when G4 passed. Hard mode SHALL enter `pr_open` only
from `archived`. After the merge, local state cleanup SHALL require GitHub to
report the feature PR as merged.

#### Scenario: Archive after G4 touches only OpenSpec files
- **WHEN** G4 passed on commit `A` and the branch since `A` changes only
  `openspec/`
- **THEN** the archive command commits the archived change with
  `OpenSpec-Change: <change-id>` on the current branch

#### Scenario: Code changed after G4
- **WHEN** a file outside `openspec/` changed since the G4 commit
- **THEN** the archive command fails and leaves the change unarchived

#### Scenario: PR before archive
- **WHEN** G4 passed and the hard-mode change is still in `verification`
- **THEN** the transition to `pr_open` fails

#### Scenario: Cleanup before merge
- **WHEN** the change is archived and GitHub reports the feature PR as open
- **THEN** cleanup fails and keeps the local state

### Requirement: Archive includes the pattern rollup
Every archive SHALL run one `decision-log-rollup` pass before the archive
command. Patterns the human approves SHALL be written to
`openspec/project-patterns.md` and SHALL land in the archive commit, not in a
separate commit.

#### Scenario: Rollup finds approved patterns
- **GIVEN** the rollup proposes a pattern and the human approves it
- **WHEN** the archive command runs
- **THEN** the archive commit holds the archived change and the updated
  `openspec/project-patterns.md`, and leaves other changed files out

#### Scenario: Rollup finds nothing
- **WHEN** the rollup finds no new recurring decision
- **THEN** the archive commit holds only `openspec/` changes

#### Scenario: Unarchive reverts the patterns
- **WHEN** the unarchive command reverts an archive commit that recorded
  patterns
- **THEN** `openspec/project-patterns.md` returns to its content before the
  archive

### Requirement: An archive commit can be reverted
A separate command SHALL revert the newest archive commit of a change with a
new commit, so that PR feedback can return to implementation. Implementation
SHALL NOT resume while the change is still archived.

#### Scenario: Unarchive restores the change
- **WHEN** the branch holds an archive commit for the change and the change
  directory is absent
- **THEN** the unarchive command adds a commit that reverts it and restores
  `openspec/changes/<change-id>/`

#### Scenario: Unarchive of an active change
- **WHEN** `openspec/changes/<change-id>/` exists
- **THEN** the unarchive command fails and adds no commit

#### Scenario: PR feedback after archive
- **WHEN** the change is archived and its directory is not restored under
  `openspec/changes/`
- **THEN** the transition back to implementation fails

### Requirement: A pull request merges only an archived change
A separate CI job SHALL check every pull request on open, edit, push, and
reopen. It SHALL fail unless the PR body holds exactly one
`OpenSpec-Change:` line outside HTML comments. For a change ID, it SHALL fail
while `openspec/changes/<change-id>/` exists or when no archive directory for
that change exists. `OpenSpec-Change: none` SHALL pass.

#### Scenario: PR with an active change
- **WHEN** the PR body names a change whose directory is still under
  `openspec/changes/`
- **THEN** the archive check fails

#### Scenario: PR with an archived change
- **WHEN** the PR body names a change that exists only under
  `openspec/changes/archive/`
- **THEN** the archive check passes

#### Scenario: PR without an OpenSpec change
- **WHEN** the PR body holds `OpenSpec-Change: none`
- **THEN** the archive check passes

#### Scenario: PR without a valid marker
- **WHEN** the PR body has no marker, several markers, or the template
  placeholder
- **THEN** the archive check fails

### Requirement: Review verdicts use exact lines
Task review and final review SHALL report `Spec compliance: PASS|FAIL` and
`Task quality: APPROVED|CHANGES REQUIRED` as exact lines produced by the
reviewer. A final review SHALL also report `Critical blockers`, `Important
blockers`, `Verification`, `Verification evidence`, and `Scenario coverage`.
G4 SHALL reject evidence without `Scenario coverage: COMPLETE`.

#### Scenario: Final review without scenario coverage
- **WHEN** a final-review file has clean verdicts but no
  `Scenario coverage: COMPLETE` line
- **THEN** G4 fails

#### Scenario: Final review maps every scenario
- **WHEN** every scenario in the change's delta specs maps to a test or a
  manual check and the final review reports `Scenario coverage: COMPLETE`
- **THEN** G4 can pass

### Requirement: Archived changes keep task-commit validation
The task-commit validator SHALL validate a change that the branch archived,
reading completed task IDs from the archived `tasks.md`.

#### Scenario: Branch archived a change with a missing trailer
- **WHEN** the branch diff adds `openspec/changes/archive/<date>-<change>/`
  and a checked task in its `tasks.md` has no trailer
- **THEN** PR task-commit validation fails

### Requirement: Recorded project patterns constrain new work
Planning SHALL read `openspec/project-patterns.md` before it writes the
proposal and specs, and SHALL NOT re-decide a recorded pattern without the
human's approval recorded in the decision log. The implementer, the task
reviewer, and the final reviewer SHALL read the same file. A task that cannot
follow a pattern SHALL stop, and a review SHALL treat an unapproved departure
as an Important finding.

#### Scenario: Planning meets an existing pattern
- **GIVEN** `openspec/project-patterns.md` records a rule that covers the
  new change
- **WHEN** the agent writes the proposal and delta specs
- **THEN** the artifacts follow the rule, or the proposal names the pattern in
  `## Risks` and the decision log records the human's approval to depart

#### Scenario: Task conflicts with a pattern
- **GIVEN** a task that cannot be done without breaking a recorded pattern
- **WHEN** the implementer reads the patterns file before changing code
- **THEN** the implementer stops and reports BLOCKED with the pattern name

#### Scenario: Review finds a broken pattern
- **GIVEN** a diff that breaks a recorded pattern and no approved departure in
  the change's proposal or decision log
- **WHEN** the task reviewer or the final reviewer checks the diff
- **THEN** the review reports an Important finding and is not clean

### Requirement: One-off architecture choices stay in the change
Planning and implementation SHALL record a one-off architecture choice in that
change's decision log and design. They SHALL NOT create a file under
`docs/adr/`.

#### Scenario: An architecture choice is recorded
- **WHEN** planning records why a driver, pool, or similar constraint was chosen
- **THEN** the change's decision log and design hold that choice and no file is
  created under `docs/adr/`

#### Scenario: An ADR path is proposed
- **WHEN** a task or design names a new file under `docs/adr/`
- **THEN** the change does not add that file and keeps the choice in the
  decision log and design
