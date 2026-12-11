"""Integration test for the real local OpenSpec + SDD workflow."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import TypedDict

ROOT = Path(__file__).resolve().parents[2]
STATE_SCRIPT = ROOT / "scripts" / "sdd_state.py"
ARCHIVE_SCRIPT = ROOT / "scripts" / "openspec_archive.py"
VALIDATE_SCRIPT = ROOT / "scripts" / "validate_task_commits.py"
CHANGE = "workflow-test"
FEATURE_SHA = "1" * 40
ARCHIVE_SHA = "2" * 40

PROPOSAL = """# Proposal

## Why
The workflow test needs an observable, low-risk workflow capability without changing application code.

## What Changes
- Add a deterministic local documentation checklist for the workflow test.

## Capabilities

### New Capabilities
- `workflow-test`: Provides a deterministic local documentation checklist for the workflow test.

### Modified Capabilities

## Impact
OpenSpec artifacts and local workflow-test documentation only; no APIs, dependencies, or application code.
"""

SPEC = """# Spec Delta

## Purpose
Provide a deterministic local checklist that makes a documentation-only workflow test observable and reviewable.

## ADDED Requirements

### Requirement: Local workflow-test checklist
The workflow SHALL provide a local documentation checklist for a workflow test without requiring application code or hosted-service access.

#### Scenario: Reviewer reads the checklist
- **GIVEN** a reviewer opens the workflow-test artifacts in a local repository
- **WHEN** the reviewer follows the documented checklist
- **THEN** the reviewer can identify the completed local workflow evidence
"""

TASKS = """# Tasks

## 1. Workflow test evidence

- [ ] 1.1 Create local workflow-test artifacts and verify strict OpenSpec validation passes
- [ ] 1.2 Record task review evidence and verify completed checkbox progress increments
"""

DECISIONS = """# Decision log

- Use a documentation-only capability to keep the workflow test low risk and local.
- Omit design.md because this change has no cross-layer, migration, public-contract, security, or non-obvious trade-off.
"""


class _ApplyTask(TypedDict):
    id: str
    description: str
    done: bool
    sourcePath: str
    line: int


class _ApplyProgress(TypedDict):
    total: int
    complete: int
    remaining: int


class _ApplyInstructions(TypedDict):
    tasks: list[_ApplyTask]
    progress: _ApplyProgress


class _WorkflowRetry(TypedDict):
    attempts: int


class _WorkflowState(TypedDict):
    stage: str
    status: str
    active_task: str | None
    retry: _WorkflowRetry
    blockers: list[str]


class WorkflowTests(unittest.TestCase):
    """Exercise OpenSpec 2.2 and the local SDD lifecycle in an isolated repo."""

    def setUp(self) -> None:
        executable = shutil.which("openspec")
        if executable is None:
            self.skipTest("openspec executable is absent; CI installs OpenSpec 2.2.0")
        version = subprocess.run(
            [executable, "--version"], text=True, capture_output=True, check=True
        ).stdout.strip()
        self.assertRegex(
            version, r"^2\.2\.\d+$", f"expected OpenSpec 2.2, got {version!r}"
        )
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp_dir.name)
        self.execute(["git", "init", "-q"])
        (self.repo / ".gitignore").write_text(
            ".sdd/\nbin/\n.gh-pr-views.json\n", encoding="utf-8"
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def execute(
        self, command: list[str], *, success: bool = True
    ) -> subprocess.CompletedProcess[str]:
        environment = os.environ.copy()
        # The temp repo has no origin. CI exports GITHUB_BASE_REF, and
        # validate-active would then diff origin/<base> and fail.
        environment.pop("GITHUB_BASE_REF", None)
        result = subprocess.run(
            command,
            cwd=self.repo,
            text=True,
            capture_output=True,
            env=environment,
            check=False,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def state(self, change: str) -> _WorkflowState:
        result = self.execute([sys.executable, str(STATE_SCRIPT), "show", change])
        return json.loads(result.stdout)

    def state_command(
        self, *arguments: str, success: bool = True
    ) -> subprocess.CompletedProcess[str]:
        environment = os.environ.copy()
        environment.pop("GITHUB_BASE_REF", None)
        environment.setdefault("GIT_AUTHOR_NAME", "SDD Test")
        environment.setdefault("GIT_AUTHOR_EMAIL", "sdd@example.test")
        environment.setdefault("GIT_COMMITTER_NAME", "SDD Test")
        environment.setdefault("GIT_COMMITTER_EMAIL", "sdd@example.test")
        fake_bin = self.repo / "bin"
        if fake_bin.is_dir():
            environment["PATH"] = f"{fake_bin}:{environment['PATH']}"
        result = subprocess.run(
            [sys.executable, str(STATE_SCRIPT), *arguments],
            cwd=self.repo,
            text=True,
            capture_output=True,
            env=environment,
            check=False,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def write_review(
        self, change: str, task: str, content: str, filename: str = "review.md"
    ) -> Path:
        review = self.repo / ".sdd" / change / "superpowers" / "tasks" / task / filename
        review.parent.mkdir(parents=True, exist_ok=True)
        review.write_text(content, encoding="utf-8")
        return review

    def task_counts(self) -> tuple[int, int]:
        payload = json.loads(self.execute(["openspec", "list", "--json"]).stdout)
        change = next(item for item in payload["changes"] if item["name"] == CHANGE)
        return change["completedTasks"], change["totalTasks"]

    def apply_instructions(self) -> _ApplyInstructions:
        return json.loads(
            self.execute(
                ["openspec", "instructions", "apply", "--change", CHANGE, "--json"]
            ).stdout
        )

    def replace_checkbox_from_latest_instructions(self, task_id: str) -> None:
        before = self.apply_instructions()
        task = next(item for item in before["tasks"] if item["id"] == task_id)
        source = Path(task["sourcePath"]).resolve()
        source.relative_to(self.repo.resolve())
        lines = source.read_text(encoding="utf-8").splitlines(keepends=True)
        line_index = task["line"] - 1
        expected = f"- [ ] {task['description']}"
        self.assertEqual(lines[line_index].rstrip("\n"), expected)
        completed_before = before["progress"]["complete"]
        lines[line_index] = lines[line_index].replace("- [ ]", "- [x]", 1)
        source.write_text("".join(lines), encoding="utf-8")
        after = self.apply_instructions()
        updated = next(item for item in after["tasks"] if item["id"] == task_id)
        self.assertTrue(updated["done"])
        self.assertEqual(after["progress"]["complete"], completed_before + 1)

    def write_task_artifacts(self, task: str, review: str) -> Path:
        directory = self.repo / ".sdd" / CHANGE / "superpowers" / "tasks" / task
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "brief.md").write_text("OpenSpec task brief.\n", encoding="utf-8")
        (directory / "report.md").write_text(
            "Implementation report.\n", encoding="utf-8"
        )
        (directory / "diff-evidence.md").write_text(
            "Diff/evidence: local workflow-test artifact changes and strict validation.\n",
            encoding="utf-8",
        )
        path = directory / "review.md"
        path.write_text(review, encoding="utf-8")
        return path

    def write_progress(self, task_ids: list[str]) -> Path:
        progress = self.repo / ".sdd" / CHANGE / "superpowers" / "progress.md"
        entries = []
        for task_id in task_ids:
            entries.append(
                f"## Task {task_id}\n"
                "Completion: COMPLETE\n"
                "Spec compliance: PASS\n"
                "Task quality: APPROVED\n"
                f"Evidence: tasks/{task_id}/diff-evidence.md\n"
            )
        progress.write_text("\n".join(entries), encoding="utf-8")
        return progress

    def initialize_change(self) -> None:
        self.execute(["openspec", "init", "--tools", "none", "--no-animation"])
        self.execute(["openspec", "new", "change", CHANGE])
        change_dir = self.repo / "openspec" / "changes" / CHANGE
        (change_dir / "proposal.md").write_text(PROPOSAL, encoding="utf-8")
        spec_path = change_dir / "specs" / "workflow-test" / "spec.md"
        spec_path.parent.mkdir(parents=True)
        spec_path.write_text(SPEC, encoding="utf-8")
        (change_dir / "tasks.md").write_text(TASKS, encoding="utf-8")
        (change_dir / "decision-log.md").write_text(DECISIONS, encoding="utf-8")
        self.assertFalse((change_dir / "design.md").exists())
        self.assertIn("Omit design.md", (change_dir / "decision-log.md").read_text())
        self.execute(["openspec", "validate", CHANGE, "--strict"])

    def commit_section_trailers(self, change: str, *task_ids: str) -> None:
        identity = os.environ.copy()
        identity.update({
            "GIT_AUTHOR_NAME": "SDD Test",
            "GIT_AUTHOR_EMAIL": "sdd@example.test",
            "GIT_COMMITTER_NAME": "SDD Test",
            "GIT_COMMITTER_EMAIL": "sdd@example.test",
        })
        path = self.repo / "section.txt"
        path.write_text("section\n", encoding="utf-8")
        self.execute(["git", "add", path.name])
        trailers = "\n".join(
            f"OpenSpec-Task: {change}#{task_id}" for task_id in task_ids
        )
        subprocess.run(
            ["git", "commit", "-qm", f"1. Workflow test evidence\n\n{trailers}"],
            cwd=self.repo,
            check=True,
            env=identity,
        )

    def commit_task_trailer(self, change: str, task_id: str) -> None:
        identity = os.environ.copy()
        identity.update({
            "GIT_AUTHOR_NAME": "SDD Test",
            "GIT_AUTHOR_EMAIL": "sdd@example.test",
            "GIT_COMMITTER_NAME": "SDD Test",
            "GIT_COMMITTER_EMAIL": "sdd@example.test",
        })
        path = self.repo / f"task-{task_id.replace('.', '-')}.txt"
        path.write_text(f"{task_id}\n", encoding="utf-8")
        self.execute(["git", "add", path.name])
        subprocess.run(
            [
                "git", "commit", "-qm",
                f"Complete task {task_id}\n\nOpenSpec-Task: {change}#{task_id}",
            ],
            cwd=self.repo,
            check=True,
            env=identity,
        )

    def ensure_repository_base(self) -> None:
        probe = subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD"],
            cwd=self.repo,
            capture_output=True,
            check=False,
        )
        if probe.returncode == 0:
            return
        self.execute(["git", "add", ".gitignore", "openspec"])
        identity = os.environ.copy()
        identity.update({
            "GIT_AUTHOR_NAME": "SDD Test",
            "GIT_AUTHOR_EMAIL": "sdd@example.test",
            "GIT_COMMITTER_NAME": "SDD Test",
            "GIT_COMMITTER_EMAIL": "sdd@example.test",
        })
        subprocess.run(
            ["git", "commit", "-qm", "chore: workflow test repository base"],
            cwd=self.repo,
            check=True,
            env=identity,
        )
        self.execute(["git", "branch", "base"])

    def prepare_implementation(self, change: str) -> None:
        self.state_command("init", change)
        self.state_command("transition", change, "planning")
        self.state_command(
            "set-gate",
            change,
            "g1",
            "passed",
            "--evidence",
            "strict spec validation passed",
        )
        self.state_command(
            "set-gate",
            change,
            "g2",
            "passed",
            "--evidence",
            "human plan approval recorded",
        )
        self.state_command("transition", change, "implementation_ready")
        self.state_command("transition", change, "implementation")

    # openspec: sdd-flow-simplify 1.3
    def test_real_openspec_and_file_only_sdd_lifecycle(self) -> None:
        contract = (
            ROOT / ".cursor/skills/openspec-superpowers-sdd/execution-contract.md"
        ).read_text(encoding="utf-8")
        self.assertNotIn("one commit per completed task", contract)
        self.assertNotIn("create its trailer commit", contract)
        self.assertIn("one git commit per `## N` section", contract)

        self.initialize_change()
        self.ensure_repository_base()
        self.prepare_implementation(CHANGE)

        instructions = self.apply_instructions()
        self.assertEqual(
            instructions["progress"], {"total": 2, "complete": 0, "remaining": 2}
        )
        first_task = "1.1"
        self.state_command("set-task", CHANGE, first_task)
        failed_review = self.write_task_artifacts(
            first_task, "Review outcome: FAILED\n"
        )
        self.state_command(
            "retry", CHANGE, "--task", first_task, "--evidence-file", str(failed_review)
        )
        log = subprocess.check_output(
            ["git", "log", "--format=%B", "HEAD"],
            cwd=self.repo,
            text=True,
        )
        self.assertNotIn(f"OpenSpec-Task: {CHANGE}#{first_task}", log)
        passed_review = self.write_task_artifacts(
            first_task, "Spec compliance: PASS\nTask quality: APPROVED\n"
        )
        self.replace_checkbox_from_latest_instructions("1")
        self.assertEqual(self.task_counts(), (1, 2))
        self.state_command(
            "complete-task",
            CHANGE,
            "--task",
            first_task,
            "--evidence-file",
            str(passed_review),
        )
        log = subprocess.check_output(
            ["git", "log", "--format=%B", "HEAD"], cwd=self.repo, text=True
        )
        self.assertNotIn(f"OpenSpec-Task: {CHANGE}#{first_task}", log)

        second_task = "1.2"
        self.state_command("set-task", CHANGE, second_task)
        passed_review = self.write_task_artifacts(
            second_task, "Spec compliance: PASS\nTask quality: APPROVED\n"
        )
        self.replace_checkbox_from_latest_instructions("2")
        self.assertEqual(self.task_counts(), (2, 2))
        missing = self.state_command(
            "complete-task",
            CHANGE,
            "--task",
            second_task,
            "--evidence-file",
            str(passed_review),
            success=False,
        )
        self.assertIn("complete-task requires task commit", missing.stderr)
        self.commit_section_trailers(CHANGE, first_task, second_task)
        self.state_command(
            "complete-task",
            CHANGE,
            "--task",
            second_task,
            "--evidence-file",
            str(passed_review),
        )
        progress = self.write_progress([first_task, second_task])
        pr_gate = self.execute(
            [sys.executable, str(VALIDATE_SCRIPT), "validate-active"],
            success=True,
        )
        self.assertEqual(pr_gate.returncode, 0)
        self.state_command(
            "set-gate",
            CHANGE,
            "g3",
            "passed",
            "--evidence",
            "two tasks reviewed cleanly",
            "--evidence-file",
            str(progress),
        )
        self.state_command("transition", CHANGE, "verification")

        preparation_task = "pre-verification-task"
        self.state_command("set-task", CHANGE, preparation_task)
        clean_preparation = self.write_review(
            CHANGE, preparation_task, "Spec compliance: PASS\nTask quality: APPROVED\n"
        )
        self.commit_task_trailer(CHANGE, preparation_task)
        self.state_command(
            "complete-task",
            CHANGE,
            "--task",
            preparation_task,
            "--evidence-file",
            str(clean_preparation),
        )
        retry_task = "verification-finding"
        self.state_command("set-task", CHANGE, retry_task)
        first_rejected = self.write_review(
            CHANGE,
            retry_task,
            "Review outcome: CHANGES REQUIRED\n",
            "failed-attempt-1.md",
        )
        self.state_command(
            "retry",
            CHANGE,
            "--task",
            retry_task,
            "--evidence-file",
            str(first_rejected),
        )
        second_rejected = self.write_review(
            CHANGE, retry_task, "Review outcome: FAILED\n", "failed-attempt-2.md"
        )
        second_retry = self.state_command(
            "retry",
            CHANGE,
            "--task",
            retry_task,
            "--evidence-file",
            str(second_rejected),
            success=False,
        )
        blocked = self.state(CHANGE)
        self.assertEqual(blocked["status"], "blocked")
        self.assertEqual(blocked["retry"]["attempts"], 2)
        self.assertIn(
            "review retry limit exhausted; human escalation required",
            blocked["blockers"],
        )
        self.assertIn("retry limit exhausted", second_retry.stderr)
        self.assertTrue(first_rejected.is_file())
        self.assertTrue(second_rejected.is_file())
        self.assertNotEqual(first_rejected, second_rejected)
        task_switch = self.state_command(
            "set-task", CHANGE, "another-task", success=False
        )
        self.assertIn("cannot set task while state is blocked", task_switch.stderr)
        summary = self.repo / ".sdd" / CHANGE / "handoff-summary.md"
        summary.write_text(
            (
                "## Done\nRetry limit reached; escalation required.\n\n"
                "## In progress\nBlocked on human escalation.\n\n"
                "## Findings\nReview retry limit exhausted.\n\n"
                "## Open questions\nHow should the active task resume?\n\n"
                "## Do not redo\nDo not reset retry history without human unblock.\n\n"
                f"## Artifact pointers\n- openspec/changes/{CHANGE}/tasks.md\n\n"
                "## Suggested skills\n- openspec-superpowers-sdd\n"
            ),
            encoding="utf-8",
        )
        self.state_command(
            "prepare-handoff",
            CHANGE,
            "--summary-file",
            str(summary),
            "--next-action",
            "Human owner decides how to resume the active task.",
        )
        self.state_command(
            "unblock",
            CHANGE,
            "--next-action",
            "Resume the existing task after human decision.",
        )
        unblocked = self.state(CHANGE)
        self.assertEqual(unblocked["active_task"], retry_task)
        self.assertEqual(unblocked["retry"]["attempts"], 2)
        passing_resolution = self.write_review(
            CHANGE,
            retry_task,
            "Spec compliance: PASS\nTask quality: APPROVED\n",
            "resolution.md",
        )
        self.commit_task_trailer(CHANGE, retry_task)
        self.state_command(
            "complete-task",
            CHANGE,
            "--task",
            retry_task,
            "--evidence-file",
            str(passing_resolution),
        )
        resolved = self.state(CHANGE)
        self.assertIsNone(resolved["active_task"])
        self.assertEqual(resolved["retry"]["attempts"], 0)

        final_review = self.repo / ".sdd" / CHANGE / "superpowers" / "final-review.md"
        final_review.write_text(
            "Spec compliance: PASS\n"
            "Task quality: APPROVED\n"
            "Critical blockers: 0\n"
            "Important blockers: 0\n"
            "Verification: PASS\n"
            "Verification evidence: strict validation and workflow-test lifecycle passed\n"
            "Scenario coverage: COMPLETE\n",
            encoding="utf-8",
        )
        self.state_command(
            "set-gate",
            CHANGE,
            "g4",
            "passed",
            "--evidence",
            "workflow-test verification green",
            "--evidence-file",
            str(final_review),
        )
        self.state_command("block", CHANGE, "manual verification hold")
        blocked_only = self.state_command("archive", CHANGE, success=False)
        self.assertIn("archive requires an idle active change", blocked_only.stderr)
        self.state_command(
            "unblock", CHANGE, "--next-action", "Archive after final review."
        )
        early_pr = self.state_command("transition", CHANGE, "pr_open", success=False)
        self.assertIn("illegal transition: verification -> pr_open", early_pr.stderr)
        pr_body = f"## Summary\n\nWorkflow test.\n\nOpenSpec-Change: {CHANGE}\n"
        unarchived_check = self.execute(
            [sys.executable, str(ARCHIVE_SCRIPT), "check-pr", "--body", pr_body],
            success=False,
        )
        self.assertIn("still active", unarchived_check.stderr)
        # openspec: sdd-flow-simplify 4.2
        archived = self.state_command("archive", CHANGE)
        self.assertIn(f"archived {CHANGE}", archived.stdout)
        self.assertEqual(self.state(CHANGE)["stage"], "archived")
        self.execute(
            [sys.executable, str(ARCHIVE_SCRIPT), "check-pr", "--body", pr_body]
        )
        self.state_command("transition", CHANGE, "pr_open")
        self.state_command(
            "set-pr",
            CHANGE,
            "--url",
            "https://example.test/pr/101",
            "--head-sha",
            FEATURE_SHA,
        )
        self.assertIn(
            f"OpenSpec-Change: {CHANGE}",
            self.execute(["git", "log", "-1", "--format=%B"]).stdout,
        )
        self.assertTrue(
            (self.repo / "openspec" / "specs" / "workflow-test" / "spec.md").is_file()
        )
        archive_dirs = list(
            (self.repo / "openspec" / "changes" / "archive").glob(f"*-{CHANGE}")
        )
        self.assertEqual(len(archive_dirs), 1)
        self.execute(["openspec", "validate", "--all", "--strict"])
        self.execute(
            [sys.executable, str(VALIDATE_SCRIPT), "validate-active", "--base", "base"]
        )

        fake_bin = self.repo / "bin"
        fake_bin.mkdir()
        (fake_bin / "gh").write_text(
            "#!/usr/bin/env python3\n"
            "import json, sys\n"
            "from pathlib import Path\n"
            "views = json.loads(Path('.gh-pr-views.json').read_text(encoding='utf-8'))\n"
            "print(json.dumps(views[sys.argv[3]]))\n",
            encoding="utf-8",
        )
        (fake_bin / "gh").chmod(0o755)
        views = self.repo / ".gh-pr-views.json"
        views.write_text(
            json.dumps({
                "https://example.test/pr/101": {
                    "state": "OPEN", "mergedAt": None, "mergeCommit": None,
                },
            }),
            encoding="utf-8",
        )
        self.state_command("cleanup", CHANGE, success=False)
        self.assertTrue((self.repo / ".sdd" / CHANGE).exists())
        views.write_text(
            json.dumps({
                "https://example.test/pr/101": {
                    "state": "MERGED",
                    "mergedAt": "2026-11-30T00:00:00Z",
                    "mergeCommit": {"oid": FEATURE_SHA},
                },
            }),
            encoding="utf-8",
        )
        self.state_command("cleanup", CHANGE)
        self.assertFalse((self.repo / ".sdd" / CHANGE).exists())
        self.state_command("cleanup", CHANGE)


if __name__ == "__main__":
    unittest.main()
