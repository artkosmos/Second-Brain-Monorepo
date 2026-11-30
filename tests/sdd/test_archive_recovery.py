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
            f"Archive-Base-SHA: {self.base}\n"
            "OpenSpec-Archive-Path: openspec/changes/archive/2026-11-29-demo",
        )
        self.archive = self.git("rev-parse", "HEAD").stdout.strip()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def git(self, *args: str, success: bool = True) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            ["git", *args],
            cwd=self.repo,
            text=True,
            capture_output=True,
            check=False,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def validate(self) -> None:
        RECOVERY.validate_provenance(
            self.repo, "demo", self.feature, self.base, self.archive, "main"
        )

    def date_prefixed_fixture(
        self, change: str, archived_name: str
    ) -> tuple[tempfile.TemporaryDirectory, Path, str, str, str]:
        temporary = tempfile.TemporaryDirectory()
        repo = Path(temporary.name)

        def run(*args: str) -> str:
            result = subprocess.run(
                ["git", *args],
                cwd=repo,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout.strip()

        run("init", "-q")
        run("config", "user.name", "Test")
        run("config", "user.email", "test@example.test")
        active = repo / "openspec" / "changes" / change
        active.mkdir(parents=True)
        (active / "tasks.md").write_text("- [x] 1.1 Done\n", encoding="utf-8")
        run("add", ".")
        run("commit", "-qm", "feature")
        feature = run("rev-parse", "HEAD")
        (repo / "README.md").write_text("main advanced\n", encoding="utf-8")
        run("add", ".")
        run("commit", "-qm", "base")
        base = run("rev-parse", "HEAD")
        run("branch", "main")
        archive = repo / "openspec" / "changes" / "archive" / archived_name
        archive.parent.mkdir(parents=True)
        shutil.move(str(active), str(archive))
        run("add", "openspec")
        run(
            "commit", "-qm",
            f"chore(openspec): archive {change}\n\n"
            f"OpenSpec-Change: {change}\n"
            f"Feature-Merge-SHA: {feature}\n"
            f"Archive-Base-SHA: {base}\n"
            f"OpenSpec-Archive-Path: openspec/changes/archive/{archived_name}",
        )
        return temporary, repo, feature, base, run("rev-parse", "HEAD")

    def test_accepts_one_deterministic_archive_commit(self) -> None:
        self.validate()

    def test_discovers_ordinary_change_archive_path(self) -> None:
        self.assertEqual(
            RECOVERY.discover_archive_path(self.repo, "demo"),
            "openspec/changes/archive/2026-11-29-demo",
        )

    def test_discovers_date_prefixed_change_archive_path(self) -> None:
        change = "2026-11-29-demo"
        temporary, repo, _feature, _base, _archive = self.date_prefixed_fixture(
            change, change
        )
        try:
            self.assertEqual(
                RECOVERY.discover_archive_path(repo, change),
                f"openspec/changes/archive/{change}",
            )
        finally:
            temporary.cleanup()

    def test_discovery_rejects_missing_or_ambiguous_archive_directories(self) -> None:
        with self.assertRaisesRegex(RECOVERY.RecoveryError, "missing"):
            RECOVERY.discover_archive_path(self.repo, "missing")

        (
            self.repo / "openspec" / "changes" / "archive" / "2026-11-30-demo"
        ).mkdir()
        with self.assertRaisesRegex(RECOVERY.RecoveryError, "ambiguous"):
            RECOVERY.discover_archive_path(self.repo, "demo")

    def test_discovery_rejects_symlink_archive_directory(self) -> None:
        archive = self.repo / "openspec" / "changes" / "archive" / "2026-11-29-demo"
        target = self.repo / "outside"
        target.mkdir()
        shutil.rmtree(archive)
        archive.symlink_to(target, target_is_directory=True)

        with self.assertRaisesRegex(RECOVERY.RecoveryError, "unsafe"):
            RECOVERY.discover_archive_path(self.repo, "demo")

    def test_discovery_rejects_malformed_archive_date(self) -> None:
        archive_root = self.repo / "openspec" / "changes" / "archive"
        (archive_root / "2026-11-29-demo").rename(archive_root / "2026-02-30-demo")

        with self.assertRaisesRegex(RECOVERY.RecoveryError, "invalid date"):
            RECOVERY.discover_archive_path(self.repo, "demo")

    def test_rejects_invalid_or_missing_archive_path_trailer(self) -> None:
        for archive_path in (
            None,
            "openspec/changes/archive/not-a-date-demo",
            "openspec/changes/archive/2026-11-29-other",
            "openspec/changes/archive/2026-11-30-demo",
            "../2026-11-29-demo",
        ):
            with self.subTest(archive_path=archive_path):
                message = (
                    "chore(openspec): archive demo\n\n"
                    "OpenSpec-Change: demo\n"
                    f"Feature-Merge-SHA: {self.feature}\n"
                    f"Archive-Base-SHA: {self.base}"
                )
                if archive_path is not None:
                    message += f"\nOpenSpec-Archive-Path: {archive_path}"
                self.git("commit", "--amend", "-qm", message)
                tampered = self.git("rev-parse", "HEAD").stdout.strip()
                with self.assertRaisesRegex(RECOVERY.RecoveryError, "archive path|trailers"):
                    RECOVERY.validate_provenance(
                        self.repo, "demo", self.feature, self.base, tampered, "main"
                    )

        self.git(
            "commit", "--amend", "-qm",
            "chore(openspec): archive demo\n\n"
            "OpenSpec-Change: other\n"
            f"Feature-Merge-SHA: {self.feature}\n"
            f"Archive-Base-SHA: {self.base}\n"
            "OpenSpec-Archive-Path: openspec/changes/archive/2026-11-29-demo",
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

    def test_reproduces_tree_across_calendar_days_and_cleans_after_failure(self) -> None:
        def reproduce(worktree: Path, change: str) -> None:
            source = worktree / "openspec" / "changes" / change
            destination = (
                worktree / "openspec" / "changes" / "archive" / "2026-11-30-demo"
            )
            destination.parent.mkdir(parents=True)
            shutil.move(str(source), str(destination))

        RECOVERY.require_reproduced_tree(
            self.repo, "demo", self.base, self.archive,
            "openspec/changes/archive/2026-11-29-demo", reproduce, lambda _path: None,
            current_date="2026-11-30",
        )
        before = self.git("worktree", "list", "--porcelain").stdout

        def fail(_worktree: Path, _change: str) -> None:
            raise RECOVERY.RecoveryError("injected reproduction failure")

        with self.assertRaisesRegex(RECOVERY.RecoveryError, "injected"):
            RECOVERY.require_reproduced_tree(
                self.repo, "demo", self.base, self.archive,
                "openspec/changes/archive/2026-11-29-demo", fail, lambda _path: None,
            )
        after = self.git("worktree", "list", "--porcelain").stdout
        self.assertEqual(after, before)

    def test_reproduction_rejects_expected_archive_path_collision(self) -> None:
        def collide(worktree: Path, change: str) -> None:
            archive_root = worktree / "openspec" / "changes" / "archive"
            expected = archive_root / "2026-11-29-demo"
            generated = archive_root / "2026-11-30-demo"
            expected.mkdir(parents=True)
            source = worktree / "openspec" / "changes" / change
            shutil.move(str(source), str(generated))

        with self.assertRaisesRegex(RECOVERY.RecoveryError, "collision"):
            RECOVERY.require_reproduced_tree(
                self.repo, "demo", self.base, self.archive,
                "openspec/changes/archive/2026-11-29-demo", collide, lambda _path: None,
            )

    def test_reproduction_rejects_missing_ambiguous_or_mismatched_directory(self) -> None:
        def missing(_worktree: Path, _change: str) -> None:
            return

        def ambiguous(worktree: Path, change: str) -> None:
            archive_root = worktree / "openspec" / "changes" / "archive"
            archive_root.mkdir(parents=True)
            (archive_root / "2026-11-30-demo").mkdir()
            (archive_root / "2026-12-01-demo").mkdir()
            shutil.rmtree(worktree / "openspec" / "changes" / change)

        def mismatched(worktree: Path, change: str) -> None:
            archive_root = worktree / "openspec" / "changes" / "archive"
            archive_root.mkdir(parents=True)
            shutil.move(
                str(worktree / "openspec" / "changes" / change),
                str(archive_root / "2026-11-30-other"),
            )

        for runner in (missing, ambiguous, mismatched):
            with (
                self.subTest(runner=runner.__name__),
                self.assertRaisesRegex(
                    RECOVERY.RecoveryError, "generated archive directory"
                ),
            ):
                RECOVERY.require_reproduced_tree(
                        self.repo, "demo", self.base, self.archive,
                        "openspec/changes/archive/2026-11-29-demo", runner,
                        lambda _path: None,
                    )

    def test_accepts_date_prefixed_change_without_doubling_date(self) -> None:
        change = "2026-11-29-demo"
        temporary, repo, feature, base, archive = self.date_prefixed_fixture(
            change, change
        )
        try:
            path = RECOVERY.validate_provenance(
                repo, change, feature, base, archive, "main"
            )
            self.assertEqual(path, f"openspec/changes/archive/{change}")

            def reproduce(worktree: Path, selected_change: str) -> None:
                source = worktree / "openspec" / "changes" / selected_change
                destination = (
                    worktree / "openspec" / "changes" / "archive" / selected_change
                )
                destination.parent.mkdir(parents=True)
                shutil.move(str(source), str(destination))

            RECOVERY.require_reproduced_tree(
                repo, change, base, archive, path, reproduce, lambda _path: None,
                current_date="2026-11-30",
            )
        finally:
            temporary.cleanup()

    def test_rejects_malformed_or_mismatched_date_prefixed_archive_names(self) -> None:
        rejected = (
            ("2026-02-30-demo", "2026-02-30-demo"),
            ("2026-11-29-demo", "2026-11-29-2026-11-29-demo"),
            ("2026-11-29-demo", "2026-11-30-demo"),
        )
        for change, archived_name in rejected:
            with self.subTest(change=change, archived_name=archived_name):
                temporary, repo, feature, base, archive = self.date_prefixed_fixture(
                    change, archived_name
                )
                try:
                    with self.assertRaisesRegex(
                        RECOVERY.RecoveryError, "archive path"
                    ):
                        RECOVERY.validate_provenance(
                            repo, change, feature, base, archive, "main"
                        )
                finally:
                    temporary.cleanup()


if __name__ == "__main__":
    unittest.main()
