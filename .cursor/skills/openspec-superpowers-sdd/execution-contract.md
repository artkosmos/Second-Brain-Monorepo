# OpenSpec execution contract

Procedures for agents. `docs/sdd/workflow.md` explains the flow to humans.
Each rule appears once; other sections point here.

## Retrieval

Read the one section the current phase needs. Do not reread a section already
used in this chat.

| Phase | Section |
|---|---|
| Planning, G1, G2 | Planning |
| Any implementation | Shared implementation rules, then the mode section |
| Standard implementation | Standard mode |
| Hard task loop, G3, G4 | Hard mode |
| PR, archive, cleanup | PR, archive, and cleanup |
| Handoff or blocked state | Handoffs and blocked state |

## Planning

1. Discovery: default to `openspec-explore`. Use Superpowers `brainstorming`
   only for new or ambiguous product or UX work. Use `grilling` only for
   contradictory, migration, public-contract, or auth/security plans.
2. Read `openspec/project-patterns.md`. Treat each pattern as decided.
   Departing from one needs the human's approval, recorded in the decision
   log.
3. Author `proposal.md`, delta specs, `design.md` (when `openspec/config.yaml`
   requires it), and `tasks.md` with `openspec-propose`, or one artifact at a
   time with `openspec new change` and `openspec instructions <artifact>`.
   Follow the `rules` in `openspec/config.yaml`.
4. Record material decisions and their sources in
   `openspec/changes/<change>/decision-log.md`. Every decision that changes
   behavior must also appear as a requirement or scenario in a delta spec.
5. Propose `standard` or `hard` with a rationale in the proposal's `## Scope`.
   `hard` fits auth, security, migrations, public contracts, destructive work,
   or cross-cutting changes.
6. Run `openspec validate <change> --strict`.
7. Ask the human to approve the plan and the mode. After an explicit yes,
   write that the user approved the plan and mode, with the date, in `## Scope`
   and in the decision log.
8. Hard mode only, from the repository root:

   ```bash
   python3 scripts/sdd_state.py init <change> --max-review-retries 2
   python3 scripts/sdd_state.py transition <change> planning
   python3 scripts/sdd_state.py set-gate <change> g1 passed --evidence "<strict validation result>"
   python3 scripts/sdd_state.py set-gate <change> g2 passed --evidence "<approval date>"
   python3 scripts/sdd_state.py transition <change> implementation_ready
   ```

9. Tell the human to open a new chat and run `/openspec-sdd`. The artifacts
   and state are the contract; write no prose handoff for planning.

## Shared implementation rules

These hold in both modes.

- Task source: `openspec instructions apply --change <change> --json`. Keep
  the active task's `id`, `description`, `sourcePath`, and `line`. The
  canonical task ID is the number at the start of the checkbox text, such as
  `1.1`. Never run the `openspec-apply-change` loop as the engine.
- Context: read the delta-spec requirement and scenarios the task names, and
  any `design.md` section it cites. Read other artifacts only for a fact the
  task needs and those do not contain. Read `openspec/project-patterns.md`
  before changing code. A task that would break a pattern is an escalation.
- Checkbox: before flipping, confirm the line at `sourcePath:line` still holds
  the unchecked task text. If the task list, numbering, or text changed, stop
  and return to Planning. Never remap tasks.
- Markers: each significant new or changed module, class, function, or test
  gets one `# openspec: <change> <task-id>` or `// openspec: <change> <task-id>`
  comment. Keep older markers. No markers in Markdown files.
- Every task and final reviewer must check `openspec/project-patterns.md`
  and the required `openspec:` markers in the reviewed range, including on
  re-review. Report an unapproved pattern departure as Important. Perform
  these checks within the normal Superpowers review, not before commit.
- Record the starting commit of each main task (`## N` section) before its
  first subtask. Keep that SHA across retries and resumes. Implementers
  commit in English with one message that says what changed (see
  `.cursor/skills/commit-message/SKILL.md`). Only the final history
  requires one git commit per `## N` section.
- Tests: run the checks the task names. Superpowers TDD applies unless
  the human opted out in this chat; then write no new tests and say so in
  every implementer prompt.
- Escalation: stop and ask the human for scope outside the approved spec, a
  spec contradiction, an unplanned migration, public-contract, auth, or
  security change, a destructive action, a conflict with a project pattern,
  or an unresolved blocker.
- Speed or deadlines never skip review, gates, or escalation.
- Before each whole-branch review, run the Superpowers
  `subagent-driven-development/scripts/review-package` script with
  `$(git merge-base main HEAD) HEAD <outfile>`. Pass the output path as
  `[DIFF_FILE]` to the final reviewer. Use a temporary file outside the
  working tree in standard mode and `.sdd/<change>/superpowers/final.diff`
  in hard mode.

### Section squash — before starting the next main task

After checking the last subtask of a numbered section, squash all its local
commits since the recorded section start, including attempts that failed
review and subsequent fixes. Include the section's checkbox updates. Use one
English commit message describing that section's work, then a blank line,
then exactly one `OpenSpec-Task: <change>#<task-id>` line per subtask of
this section only (see `.cursor/skills/commit-message/SKILL.md`). Verify the
resulting code matches the reviewed code. Never include unrelated changes or
rewrite published history; stop if the section boundary is uncertain.

Do this before the next section, or before final verification for the last
section. In hard mode it precedes the last subtask's `complete-task` check.
`## Workflow follow-up` gets no commit. Post-final-review fixes are outside
the section squash and carry no `OpenSpec-Task` trailer.

## Standard mode

1. For each incomplete task in dependency order: implement, verify, commit,
   self-review, and flip its checkbox. Apply Section squash at each boundary.
2. After the last task, build the final review from
   `prompts/final-reviewer.md` with `BASE_SHA` = `git merge-base main HEAD`
   and `HEAD_SHA` = `HEAD`. Dispatch it once.
3. Fix Critical and Important findings, then rerun the final review. Show the
   human the final verdict block.
4. A clean final review ends with the archive commit: go to PR, archive, and
   cleanup, step 1. Standard mode uses no `.sdd/`, no state commands, no
   retries, no handoffs, and no gates.

## Hard mode

Run state commands from the repository root; the utility refuses to run unless
the root `.gitignore` ignores `.sdd/`. `show` and `prepare-handoff` work in any
state.

### Task loop

Require `implementation_ready` or `implementation`
(`transition <change> implementation` once). For each incomplete task:

1. `python3 scripts/sdd_state.py set-task <change> "<task-id>"`. Only one task
   may be active; replacing or clearing it fails.
2. In `.sdd/<change>/superpowers/tasks/<task-id>/` write `brief.md`: the exact
   task line, the requirement and scenarios it covers, and cited design
   constraints.
3. Follow Superpowers `subagent-driven-development`. Record `HEAD` as
   this subtask's `BASE_SHA` in the brief before its first dispatch.
   Keep it across retries and resumes. Dispatch the upstream implementer
   with `prompts/implementer.md` for OpenSpec context.
4. For every review, run Superpowers `scripts/review-package BASE_SHA HEAD`
   from the skill with the recorded base and current commit. Never substitute
   `HEAD~1`. Pass the resulting path and both SHAs to a fresh task reviewer
   using `prompts/task-reviewer.md`. The range includes all attempts and fixes.
5. Save the reviewer reply unchanged as `review.md` in the task directory.
   Record Minor findings as bullets in the task's progress ledger entry
   as you go, including findings from earlier attempts. If a finding
   conflicts with the plan, present both to the human for a decision.
6. Not clean: run
   `python3 scripts/sdd_state.py retry <change> --task <task-id> --evidence-file <review.md>`,
   and keep the review file. On the second failed review of the same task,
   stop in `blocked` state and require a human decision before any further
   dispatch, completion, or next task. Follow Handoffs and blocked state.
   Only if `retry` succeeds, dispatch a fresh implementer on the same
   working tree with the Critical and Important findings. Before re-review,
   confirm the fix report contains the covering tests, command, and output.
   Fixes may be separate commits. Repeat from step 4 with the original base.
7. Clean (`Spec compliance: PASS`, `Task quality: APPROVED`, zero Critical and
   Important): flip the checkbox, rerun apply JSON and confirm progress grew
   by one, complete the single ledger entry, retaining its Minor bullets.
   If this closes `## N`, apply Section squash before proceeding. Open
   sections need no trailer yet. In either case run
   `python3 scripts/sdd_state.py complete-task <change> --task <task-id> --evidence-file <review.md>`.
   For a closing subtask the section commit must be reachable. If any step
   fails, stop with the task still active.
8. Immediately `set-task` the next incomplete task in the same turn. Do not
   end the turn, ask to continue, or post a progress-only answer. Stop only on
   `all_done`, blocked state, a question only the human can answer, or a user
   interrupt.

Ledger entry in `.sdd/<change>/superpowers/progress.md`, one per task ID:

```text
## Task 1.1
Completion: COMPLETE
Spec compliance: PASS
Task quality: APPROVED
Evidence: tasks/1.1/review.md
- Minor — <file:line, problem, fix, if any>
```

### G3 and G4

```bash
python3 scripts/sdd_state.py set-gate <change> g3 passed \
  --evidence "<ledger summary>" \
  --evidence-file ".sdd/<change>/superpowers/progress.md"
python3 scripts/sdd_state.py transition <change> verification
```

G3 checks that OpenSpec reports the change `complete`, that the ledger has
exactly one clean entry per task ID, and that each `## N` section has one
reachable commit carrying every one of its task trailers and no other
section's. G4 still records the current `HEAD`, the last work commit, before
rollup.

Then run the project checks. For every final review, pass
`.sdd/<change>/superpowers/progress.md` as `[PROGRESS_LEDGER]` to
`prompts/final-reviewer.md` for triage of all accumulated Minor findings.
Use `BASE_SHA` = `git merge-base main HEAD` and `HEAD_SHA` = `HEAD`.
Save the reply unchanged as
`.sdd/<change>/superpowers/final-review.md`:

```bash
python3 scripts/sdd_state.py set-gate <change> g4 passed \
  --evidence "<review and checks>" \
  --evidence-file ".sdd/<change>/superpowers/final-review.md"
```

G4 needs the seven verdict lines from the final-reviewer prompt, including
`Scenario coverage: COMPLETE`, and records `HEAD` as the reviewed commit,
before rollup. A passed G4 ends with rollup, then the archive commit: go to
PR, archive, and cleanup, step 1.

A final-review finding becomes a verification task (`set-task` in
`verification`, which resets G4) or, for larger work,
`transition <change> implementation`, which resets G3 and G4. Use the same
review, retry, and block loop. A completed finding never restores a gate; pass
it again.

## PR, archive, and cleanup

Both modes must complete step 1 before pushing or opening the feature PR.

1. Archive right after a clean final review; each of these commits is local.
   G4 has already recorded `HEAD`, before rollup. First run one
   `decision-log-rollup` pass. It asks the human only when it finds candidate
   patterns. No candidates: no commit. Approved patterns go only into
   `openspec/project-patterns.md`, and that pass commits only that file:
   subject `chore(openspec): rollup <change>`, body `OpenSpec-Change: <change>`.
   Then the archive command applies the delta specs to `openspec/specs/`,
   moves the change to `openspec/changes/archive/`, and makes one commit
   `chore(openspec): archive <change>` with `OpenSpec-Change: <change>`.
   That commit does not include `openspec/project-patterns.md`. It refuses
   if that file still has uncommitted changes.
   - Hard: `python3 scripts/sdd_state.py archive <change>`. It refuses unless
     the state is `verification`, idle, with a passed G4 and no file outside
     `openspec/` changed since the G4 commit. It sets
     the stage to `archived`.
   - Standard: confirm that nothing else changed since the final review, then
     run `python3 scripts/openspec_archive.py archive <change>`.
2. Ask the human whether to push and open the feature PR. Push and run
   `gh pr create` only after an explicit yes in this chat. The title and body
   are English and follow `.github/pull_request_template.md` and
   `.cursor/skills/pull-request/SKILL.md`: Summary, Test plan, and exactly
   one `OpenSpec-Change:` line (`none` when there is no OpenSpec change).
   The `OpenSpec / Archived` CI job fails while the named change is still
   active.
3. Hard mode, after the PR exists:

   ```bash
   python3 scripts/sdd_state.py transition <change> pr_open
   python3 scripts/sdd_state.py set-pr <change> --url <pr-url> --head-sha <sha>
   ```

4. PR feedback: first `python3 scripts/openspec_archive.py unarchive <change>`.
   It reverts the newest archive commit with a new commit and refuses while
   the change is active. It does not revert the rollup commit. Hard mode
   then runs
   `transition <change> implementation` (resets G3 and G4, keeps PR data), the
   normal task loop, fresh G3 and G4, step 1, and `transition <change> pr_open`.
   Standard mode fixes, commits, reruns the final review, and goes to step 1.
   Ask before pushing.
5. After GitHub shows the PR merged, hard mode runs
   `python3 scripts/sdd_state.py cleanup <change>`. It deletes `.sdd/<change>`
   and is safe to repeat.
6. A PR merged with its change still active (the archive check was bypassed):
   with the human's yes, branch from `main`, run
   `python3 scripts/openspec_archive.py archive <change>`, and open an
   archive-only PR with the same `OpenSpec-Change` marker. Then cleanup.

Never resolve an archive or spec conflict automatically. On a failure, report
it, keep `.sdd/`, and wait for the human.

## Handoffs and blocked state

- `python3 scripts/sdd_state.py block <change> "<reason>"` records a blocker.
  While blocked, task selection, retry, and completion fail.
- Only the human resolves a blocker:
  `python3 scripts/sdd_state.py unblock <change> --next-action "<approved action>"`.
  The active task and retry count stay.
- Before ending an unfinished implementation, review, or PR-feedback session,
  write a summary file with these non-empty sections in order: `## Done`,
  `## In progress`, `## Findings`, `## Open questions`, `## Do not redo`,
  `## Artifact pointers`, `## Suggested skills`. Link specs and evidence by
  path; do not copy requirements. Then run
  `python3 scripts/sdd_state.py prepare-handoff <change> --summary-file <path> --next-action "<exact next step>"`.
- Authority: `openspec/` artifacts, then `workflow-state.yaml`, then the latest
  handoff, then chat. A human decision made in chat becomes authoritative once
  it is written into the decision log or a spec. A handoff never changes scope.
- `set-role <change> <role>` records who acts; set `human_owner` when waiting
  on the human.
