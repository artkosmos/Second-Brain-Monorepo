# openspec: add-execution-modes-and-task-commits 1.3
"""Tests for resetting rejected hard-mode task implementation commits."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parents[2]
RESET_SCRIPT = ROOT / "scripts" / "reset_rejected_task_commit.py"
STATE_SCRIPT = ROOT / "scripts" / "sdd_state.py"
VALIDATE_SCRIPT = ROOT / "scripts" / "validate_task_commits.py"
CHANGE = "demo-change"
TASK_ID = "1.1"


def load_module(path: Path, name: str) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class ResetRejectedTaskCommitTests(unittest.TestCase):
    """Exercise soft/hard reset of rejected task commits."""

    @classmethod
    def setUpClass(cls) -> None:
        if not RESET_SCRIPT.is_file():
            raise unittest.SkipTest("reset_rejected_task_commit.py is missing")
        cls.reset_module = load_module(RESET_SCRIPT, "reset_rejected_task_commit")
        if VALIDATE_SCRIPT.is_file():
            cls.validator = load_module(VALIDATE_SCRIPT, "validate_task_commits")
        else:
            cls.validator = None

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp_dir.name)
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.repo, check=True)
        (self.repo / ".gitignore").write_text(".sdd/\n", encoding="utf-8")
        self.git_env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "SDD Test",
            "GIT_AUTHOR_EMAIL": "sdd@example.test",
            "GIT_COMMITTER_NAME": "SDD Test",
            "GIT_COMMITTER_EMAIL": "sdd@example.test",
        }
        self.seed()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def seed(self) -> None:
        path = self.repo / "seed.txt"
        path.write_text("seed\n", encoding="utf-8")
        subprocess.run(["git", "add", "seed.txt"], cwd=self.repo, check=True)
        self.git_commit("chore: seed")

    def git_commit(self, *paragraphs: str) -> str:
        subprocess.run(
            ["git", "commit", "-qm", "\n\n".join(paragraphs)],
            cwd=self.repo,
            env=self.git_env,
            check=True,
        )
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=self.repo, text=True
        ).strip()

    def commit_task(self, task_id: str, *, body: str = "bad impl") -> str:
        path = self.repo / f"task-{task_id}.txt"
        path.write_text(body + "\n", encoding="utf-8")
        subprocess.run(["git", "add", path.name], cwd=self.repo, check=True)
        return self.git_commit(
            f"feat: task {task_id}",
            f"OpenSpec-Task: {CHANGE}#{task_id}",
        )

    def trailer_count(self, task_id: str) -> int:
        log = subprocess.check_output(
            ["git", "log", "--format=%B", "HEAD"],
            cwd=self.repo,
            text=True,
        )
        marker = f"OpenSpec-Task: {CHANGE}#{task_id}"
        return sum(1 for line in log.splitlines() if line.strip() == marker)

    def test_soft_reset_preserves_diff_and_removes_rejected_trailer(self) -> None:
        # openspec: add-execution-modes-and-task-commits 1.3
        base = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=self.repo, text=True
        ).strip()
        rejected = self.commit_task(TASK_ID, body="rejected content")
        self.assertEqual(self.trailer_count(TASK_ID), 1)

        result = self.reset_module.reset_rejected_task_commit(
            self.repo, CHANGE, TASK_ID, hard=False
        )

        head = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=self.repo, text=True
        ).strip()
        self.assertEqual(head, base)
        self.assertEqual(self.trailer_count(TASK_ID), 0)
        self.assertFalse(
            subprocess.run(
                ["git", "merge-base", "--is-ancestor", rejected, "HEAD"],
                cwd=self.repo,
                check=False,
            ).returncode
            == 0
        )
        status = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=self.repo, text=True
        )
        self.assertIn("task-1.1.txt", status)
        self.assertEqual(result["mode"], "soft")
        evidence = Path(result["evidence_file"])
        self.assertTrue(evidence.is_file())
        self.assertIn(rejected, evidence.read_text(encoding="utf-8"))

    def test_hard_reset_discards_rejected_changes(self) -> None:
        # openspec: add-execution-modes-and-task-commits 1.3
        self.commit_task(TASK_ID, body="unsafe content")
        self.reset_module.reset_rejected_task_commit(
            self.repo, CHANGE, TASK_ID, hard=True
        )
        self.assertFalse((self.repo / f"task-{TASK_ID}.txt").exists())
        self.assertEqual(self.trailer_count(TASK_ID), 0)

    def test_replacement_commit_yields_single_reachable_trailer(self) -> None:
        # openspec: add-execution-modes-and-task-commits 1.3
        self.commit_task(TASK_ID, body="rejected")
        self.reset_module.reset_rejected_task_commit(
            self.repo, CHANGE, TASK_ID, hard=False
        )
        path = self.repo / f"task-{TASK_ID}.txt"
        path.write_text("fixed content\n", encoding="utf-8")
        subprocess.run(["git", "add", path.name], cwd=self.repo, check=True)
        self.git_commit(
            f"feat: task {TASK_ID} (replacement)",
            f"OpenSpec-Task: {CHANGE}#{TASK_ID}",
        )
        self.assertEqual(self.trailer_count(TASK_ID), 1)

    def test_missing_rejected_commit_fails(self) -> None:
        # openspec: add-execution-modes-and-task-commits 1.3
        with self.assertRaises(self.reset_module.ResetRejectedTaskCommitError):
            self.reset_module.reset_rejected_task_commit(
                self.repo, CHANGE, TASK_ID, hard=False
            )


class ResetRejectedTaskCommitWorkflowTests(unittest.TestCase):
    """Wire reset-rejected-task-commit through sdd_state after retry."""

    @classmethod
    def setUpClass(cls) -> None:
        if not RESET_SCRIPT.is_file():
            raise unittest.SkipTest("reset_rejected_task_commit.py is missing")

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp_dir.name)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        (self.repo / ".gitignore").write_text(".sdd/\n", encoding="utf-8")
        self.env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "SDD Test",
            "GIT_AUTHOR_EMAIL": "sdd@example.test",
            "GIT_COMMITTER_NAME": "SDD Test",
            "GIT_COMMITTER_EMAIL": "sdd@example.test",
        }

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def state(self, *args: str, success: bool = True) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            [sys.executable, str(STATE_SCRIPT), *args],
            cwd=self.repo,
            text=True,
            capture_output=True,
            env=self.env,
            check=False,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def review(self, task: str, content: str) -> Path:
        path = self.repo / ".sdd" / CHANGE / "superpowers" / "tasks" / task / "review.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_state_command_requires_retry_before_reset(self) -> None:
        # openspec: add-execution-modes-and-task-commits 1.3
        self.state("init", CHANGE)
        self.state("transition", CHANGE, "planning")
        self.state(
            "set-gate", CHANGE, "g1", "passed", "--evidence", "g1"
        )
        self.state(
            "set-gate", CHANGE, "g2", "passed", "--evidence", "g2"
        )
        self.state("transition", CHANGE, "implementation_ready")
        self.state("transition", CHANGE, "implementation")
        self.state("set-task", CHANGE, TASK_ID)
        marker = self.repo / "base.txt"
        marker.write_text("base\n", encoding="utf-8")
        subprocess.run(["git", "add", "base.txt"], cwd=self.repo, check=True)
        subprocess.run(
            ["git", "commit", "-qm", "chore: base"],
            cwd=self.repo,
            env=self.env,
            check=True,
        )
        failed = self.review(TASK_ID, "Review outcome: FAILED\n")
        denied = self.state(
            "reset-rejected-task-commit",
            CHANGE,
            "--task",
            TASK_ID,
            success=False,
        )
        self.assertIn("requires a recorded retry", denied.stderr)
        self.state(
            "retry", CHANGE, "--task", TASK_ID, "--evidence-file", str(failed)
        )
        impl = self.repo / "impl.txt"
        impl.write_text("impl\n", encoding="utf-8")
        subprocess.run(["git", "add", "impl.txt"], cwd=self.repo, check=True)
        subprocess.run(
            ["git", "commit", "-qm", f"bad\n\nOpenSpec-Task: {CHANGE}#{TASK_ID}"],
            cwd=self.repo,
            env=self.env,
            check=True,
        )
        self.state("reset-rejected-task-commit", CHANGE, "--task", TASK_ID)
        log = subprocess.check_output(
            ["git", "log", "--format=%B", "HEAD"], cwd=self.repo, text=True
        )
        self.assertNotIn(f"OpenSpec-Task: {CHANGE}#{TASK_ID}", log)


if __name__ == "__main__":
    unittest.main()