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
    status: str
    active_task: str | None
    retry: _WorkflowRetry
    blockers: list[str]


class WorkflowTests(unittest.TestCase):
    """Exercise OpenSpec 2.2 and file-only SDD recovery in an isolated repo."""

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
        (self.repo / ".gitignore").write_text(".sdd/\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def execute(
        self, command: list[str], *, success: bool = True
    ) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            command, cwd=self.repo, text=True, capture_output=True, check=False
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

    def recover_in_fresh_process(self, change: str) -> dict[str, object]:
        recovery_program = """
import json
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
change = sys.argv[2]
tasks = (root / "openspec" / "changes" / change / "tasks.md").read_text(encoding="utf-8")
state = json.loads((root / ".sdd" / change / "workflow-state.yaml").read_text(encoding="utf-8"))
handoff = max((root / ".sdd" / change / "handoffs").glob("*.md"))
handoff_text = handoff.read_text(encoding="utf-8")
checked = re.findall(r"^- \\[x\\] (\\d+\\.\\d+)", tasks, flags=re.MULTILINE | re.IGNORECASE)
pending = re.findall(r"^- \\[ \\] (\\d+\\.\\d+)", tasks, flags=re.MULTILINE)
handoff_active = re.search(r"## Active task\\n(.+)", handoff_text).group(1)
handoff_next_action = re.search(r"## Continuation point\\n(.+)", handoff_text).group(1)
print(json.dumps({
    "completed_task_numbers": checked,
    "pending_task_numbers": pending,
    "state_active_task": state["active_task"],
    "handoff_active_task": handoff_active,
    "selected_active_task": state["active_task"],
    "stale_handoff_task_ignored": handoff_active != state["active_task"],
    "handoff_task_is_completed": handoff_active in checked,
    "state_next_action": state["next_action"],
    "handoff_next_action": handoff_next_action,
    "selected_next_action": state["next_action"],
    "handoff_path": handoff.name,
}))
"""
        result = self.execute(
            [sys.executable, "-c", recovery_program, str(self.repo), change]
        )
        return json.loads(result.stdout)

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

    def test_real_openspec_and_file_only_sdd_lifecycle(self) -> None:
        self.initialize_change()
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

        second_task = "1.2"
        self.state_command("set-task", CHANGE, second_task)
        self.state_command(
            "prepare-handoff",
            CHANGE,
            "--summary",
            "Completed task 1.1 after one recorded failed review and a clean review.",
            "--next-action",
            "Resume task 1.2 without repeating completed task 1.1.",
        )
        state_path = self.repo / ".sdd" / CHANGE / "workflow-state.yaml"
        stale_handoff_state = json.loads(state_path.read_text(encoding="utf-8"))
        stale_handoff_state["next_action"] = (
            "Use updated state continuation after handoff."
        )
        state_path.write_text(json.dumps(stale_handoff_state), encoding="utf-8")
        handoff_path = max((self.repo / ".sdd" / CHANGE / "handoffs").glob("*.md"))
        stale_handoff = handoff_path.read_text(encoding="utf-8").replace(
            f"## Active task\n{second_task}",
            f"## Active task\n{first_task}",
        )
        handoff_path.write_text(stale_handoff, encoding="utf-8")

        # The child receives only the repo and change names and reads every recovery file itself.
        recovered = self.recover_in_fresh_process(CHANGE)
        self.assertEqual(recovered["state_active_task"], second_task)
        self.assertEqual(recovered["handoff_active_task"], first_task)
        self.assertEqual(recovered["selected_active_task"], second_task)
        self.assertTrue(recovered["stale_handoff_task_ignored"])
        self.assertEqual(recovered["completed_task_numbers"], ["1.1"])
        self.assertEqual(recovered["pending_task_numbers"], ["1.2"])
        self.assertTrue(recovered["handoff_task_is_completed"])
        self.assertNotEqual(recovered["selected_active_task"], first_task)
        self.assertEqual(
            recovered["handoff_next_action"],
            "Resume task 1.2 without repeating completed task 1.1.",
        )
        self.assertEqual(
            recovered["state_next_action"],
            "Use updated state continuation after handoff.",
        )
        self.assertEqual(
            recovered["selected_next_action"],
            "Use updated state continuation after handoff.",
        )

        passed_review = self.write_task_artifacts(
            second_task, "Spec compliance: PASS\nTask quality: APPROVED\n"
        )
        self.replace_checkbox_from_latest_instructions("2")
        self.assertEqual(self.task_counts(), (2, 2))
        self.state_command(
            "complete-task",
            CHANGE,
            "--task",
            second_task,
            "--evidence-file",
            str(passed_review),
        )
        progress = self.write_progress([first_task, second_task])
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
        self.state_command(
            "prepare-handoff",
            CHANGE,
            "--summary",
            "Retry limit reached; escalation required.",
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
            "Verification evidence: strict validation and workflow-test lifecycle passed\n",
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
        blocked_only = self.state_command(
            "transition", CHANGE, "pr_open", success=False
        )
        self.assertIn("state is blocked before pr_open", blocked_only.stderr)
        self.state_command(
            "unblock", CHANGE, "--next-action", "Proceed to PR after final review."
        )
        self.state_command("transition", CHANGE, "pr_open")
        self.state_command(
            "set-pr",
            CHANGE,
            "--url",
            "https://example.test/pr/101",
            "--head-sha",
            FEATURE_SHA,
            "--merged-sha",
            FEATURE_SHA,
            "--checks-green",
        )
        self.state_command("transition", CHANGE, "awaiting_archive")
        identity = os.environ.copy()
        identity.update({
            "GIT_AUTHOR_NAME": "SDD Test",
            "GIT_AUTHOR_EMAIL": "sdd@example.test",
            "GIT_COMMITTER_NAME": "SDD Test",
            "GIT_COMMITTER_EMAIL": "sdd@example.test",
        })
        self.execute(["git", "add", ".gitignore"])
        subprocess.run(
            ["git", "commit", "-qm", "init"], cwd=self.repo, check=True, env=identity
        )
        bare = self.repo / "origin.git"
        self.execute(["git", "init", "-q", "--bare", str(bare)])
        self.execute(["git", "remote", "add", "origin", str(bare)])
        self.execute(["git", "push", "-q", "-u", "origin", "HEAD"])
        fake_bin = self.repo / "bin"
        fake_bin.mkdir()
        (fake_bin / "gh").write_text(
            "#!/usr/bin/env python3\n"
            "import json, sys\n"
            "from pathlib import Path\n"
            "if sys.argv[1:3] == ['pr', 'create']:\n"
            " print('https://example.test/pr/102')\n"
            " raise SystemExit\n"
            "views = json.loads(Path('.gh-pr-views.json').read_text(encoding='utf-8'))\n"
            "print(json.dumps(views[sys.argv[3]]))\n",
            encoding="utf-8",
        )
        (fake_bin / "gh").chmod(0o755)
        (self.repo / ".gh-pr-views.json").write_text(
            json.dumps({
                "https://example.test/pr/101": {
                    "state": "MERGED",
                    "mergedAt": "2026-11-30T00:00:00Z",
                    "mergeCommit": {"oid": FEATURE_SHA},
                },
            }),
            encoding="utf-8",
        )
        self.state_command("archive", CHANGE)
        self.assertTrue(
            (self.repo / "openspec" / "specs" / "workflow-test" / "spec.md").is_file()
        )
        archive_dirs = list(
            (self.repo / "openspec" / "changes" / "archive").glob(f"*-{CHANGE}")
        )
        self.assertEqual(len(archive_dirs), 1)
        self.execute(["openspec", "validate", "--all", "--strict"])
        second_cleanup = self.state_command("archive", CHANGE)
        self.assertEqual(second_cleanup.returncode, 0)
        self.assertFalse((self.repo / ".sdd" / CHANGE).exists())
        self.assertFalse((self.repo / ".sdd" / f"{CHANGE}.cleanup-tombstone").exists())


if __name__ == "__main__":
    unittest.main()
