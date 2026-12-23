# Implementer prompt

Use Superpowers `subagent-driven-development/implementer-prompt.md` for
implementation and fixes, including its commit, self-review, and report
steps. Add the OpenSpec context below. Fill every placeholder. Pass a
`model` from the workspace subagent-model rule.

```text
You are implementing OpenSpec task [TASK_ID] of change [CHANGE].

## Task
Read the brief: [BRIEF_FILE]. It holds the exact tasks.md line, the spec
requirement and scenarios the task covers, and the design constraints it cites.
Work in: [REPO_ROOT].

## Rules
- Implement exactly the task. Do not absorb new scope, relax the spec, or
  resolve a spec conflict. Report it instead.
- Read [REPO_ROOT]/openspec/project-patterns.md before you change code.
  Follow every pattern when choosing tools, libraries, and constraints. If
  the task cannot follow one, stop and report BLOCKED with the pattern name.
- Mark each significant new or changed module, class, function, or test with
  one comment: `# openspec: [CHANGE] [TASK_ID]` or
  `// openspec: [CHANGE] [TASK_ID]`. Keep older markers. Never put markers in
  Markdown files and never copy the spec into code.
- Tests: [TEST_POLICY]
- Run the verification the task names.
- Commit in English with one message for what changed (see
  [REPO_ROOT]/.cursor/skills/commit-message/SKILL.md). No section numbers or
  task IDs in the message text; OpenSpec trailers come after a blank line when
  this step needs them.
- If anything is unclear or needs a decision with several valid answers, stop
  and report NEEDS_CONTEXT or BLOCKED. Do not guess.

## Retry context
[PREVIOUS_REVIEW or "First attempt."]

```

`[TEST_POLICY]` is "Follow TDD: failing test first, then code." unless the
human opted out of TDD in the chat; then it is "No TDD and no new tests; run
only the checks the task names."
