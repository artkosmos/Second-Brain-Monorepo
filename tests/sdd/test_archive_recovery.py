"""Tests for archive branch provenance and deterministic tree recovery."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "archive_recovery.py"
SPEC = importlib.util.spec_from_file_location("archive_recovery", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
RECOVERY = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = RECOVERY
SPEC.loader.exec_module(RECOVERY)


class ArchiveRecoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.repo = Path(self.temporary.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.test")
        active = self.repo / "openspec" / "changes" / "demo"
        active.mkdir(parents=True)
        (active / "tasks.md").write_text("- [x] 1.1 Done\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "feature")
        self.feature = self.git("rev-parse", "HEAD").stdout.strip()
        (self.repo / "README.md").write_text("main advanced\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD").stdout.strip()
        self.git("branch", "main")
        archive = self.repo / "openspec" / "changes" / "archive" / "2026-11-29-demo"
        archive.parent.mkdir(parents=True)
        shutil.move(str(active), str(archive))
        self.git("add", "openspec")
        self.git(
            "commit", "-qm",
            "chore(openspec): archive demo\n\n"
            "OpenSpec-Change: demo\n"
            f"Feature-Merge-SHA: {self.feature}\n"
            f"Archive-Base-SHA: {self.base}",
        )
        self.archive = self.git("rev-parse", "HEAD").stdout.strip()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def git(self, *args: str, success: bool = True) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            ["git", *args], cwd=self.repo, text=True, capture_output=True
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def validate(self) -> None:
        RECOVERY.validate_provenance(
            self.repo, "demo", self.feature, self.base, self.archive, "main"
        )

    def test_accepts_one_deterministic_archive_commit(self) -> None:
        self.validate()

    def test_rejects_tampered_trailers_and_tree(self) -> None:
        self.git(
            "commit", "--amend", "-qm",
            "chore(openspec): archive demo\n\n"
            "OpenSpec-Change: other\n"
            f"Feature-Merge-SHA: {self.feature}\n"
            f"Archive-Base-SHA: {self.base}",
        )
        tampered = self.git("rev-parse", "HEAD").stdout.strip()
        with self.assertRaisesRegex(RECOVERY.RecoveryError, "trailers"):
            RECOVERY.validate_provenance(
                self.repo, "demo", self.feature, self.base, tampered, "main"
            )

    def test_rejects_ancestry_base_mismatch_and_disallowed_path(self) -> None:
        with self.assertRaisesRegex(RECOVERY.RecoveryError, "parent"):
            RECOVERY.validate_provenance(
                self.repo, "demo", self.feature, self.feature, self.archive, "main"
            )
        (self.repo / "unexpected.txt").write_text("tamper\n", encoding="utf-8")
        self.git("add", "unexpected.txt")
        self.git("commit", "--amend", "--no-edit", "-q")
        tampered = self.git("rev-parse", "HEAD").stdout.strip()
        with self.assertRaisesRegex(RECOVERY.RecoveryError, "path"):
            RECOVERY.validate_provenance(
                self.repo, "demo", self.feature, self.base, tampered, "main"
            )

    def test_reproduces_tree_and_cleans_worktree_after_failure(self) -> None:
        def reproduce(worktree: Path, change: str) -> None:
            source = worktree / "openspec" / "changes" / change
            destination = (
                worktree / "openspec" / "changes" / "archive" / "2026-11-29-demo"
            )
            destination.parent.mkdir(parents=True)
            shutil.move(str(source), str(destination))

        RECOVERY.require_reproduced_tree(
            self.repo, "demo", self.base, self.archive, reproduce
        )
        before = self.git("worktree", "list", "--porcelain").stdout

        def fail(_worktree: Path, _change: str) -> None:
            raise RECOVERY.RecoveryError("injected reproduction failure")

        with self.assertRaisesRegex(RECOVERY.RecoveryError, "injected"):
            RECOVERY.require_reproduced_tree(
                self.repo, "demo", self.base, self.archive, fail
            )
        after = self.git("worktree", "list", "--porcelain").stdout
        self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
