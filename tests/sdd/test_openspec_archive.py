"""Tests for deterministic, fail-closed OpenSpec archiving."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "openspec_archive.py"
SPEC = importlib.util.spec_from_file_location("openspec_archive", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
ARCHIVE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = ARCHIVE
SPEC.loader.exec_module(ARCHIVE)

OPENSPEC_2_2_COMPLETE_FIXTURE = {
    "name": "demo-change",
    "completedTasks": 1,
    "totalTasks": 1,
    "lastModified": "2026-11-29T15:52:13.846Z",
    "status": "complete",
}


class ArchiveChangeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "openspec" / "changes" / "demo-change").mkdir(parents=True)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def complete_change(self) -> dict:
        return dict(OPENSPEC_2_2_COMPLETE_FIXTURE)

    def completed(self, args: list[str], stdout: str = "") -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 0, stdout, "")

    def test_rejects_no_matching_active_change(self) -> None:
        with (
            mock.patch.object(
                ARCHIVE, "run_openspec",
                return_value=self.completed([], json.dumps({"changes": []})),
            ),
            self.assertRaisesRegex(ARCHIVE.ArchiveError, "matching complete change"),
        ):
            ARCHIVE.archive_change(self.root, "demo-change")

    def test_rejects_incomplete_realistic_open_spec_entry(self) -> None:
        change = self.complete_change()
        change.update({"completedTasks": 0, "totalTasks": 1, "status": "in-progress"})
        with (
            mock.patch.object(
                ARCHIVE, "run_openspec",
                return_value=self.completed([], json.dumps({"changes": [change]})),
            ),
            self.assertRaisesRegex(ARCHIVE.ArchiveError, "matching complete change"),
        ):
            ARCHIVE.archive_change(self.root, "demo-change")

    def test_rejects_invalid_top_level_task_counts(self) -> None:
        for completed, total in (
            ("1", 1),
            (1, "1"),
            (2, 1),
            (-1, 1),
        ):
            with self.subTest(completed=completed, total=total):
                change = self.complete_change()
                change["completedTasks"] = completed
                change["totalTasks"] = total
                with (
                    mock.patch.object(
                        ARCHIVE, "run_openspec",
                        return_value=self.completed([], json.dumps({"changes": [change]})),
                    ),
                    self.assertRaises(ARCHIVE.ArchiveError),
                ):
                    ARCHIVE.archive_change(self.root, "demo-change")

    def test_rejects_non_complete_status_even_with_complete_counts(self) -> None:
        change = self.complete_change()
        change["status"] = "no-tasks"
        with (
            mock.patch.object(
                ARCHIVE, "run_openspec",
                return_value=self.completed([], json.dumps({"changes": [change]})),
            ),
            self.assertRaisesRegex(ARCHIVE.ArchiveError, "matching complete change"),
        ):
            ARCHIVE.archive_change(self.root, "demo-change")

    def test_rejects_malformed_list_json_and_list_command_failure(self) -> None:
        with (
            mock.patch.object(
                ARCHIVE, "run_openspec", return_value=self.completed([], "not json")
            ),
            self.assertRaisesRegex(ARCHIVE.ArchiveError, "invalid JSON"),
        ):
            ARCHIVE.archive_change(self.root, "demo-change")
        with (
            mock.patch.object(
                ARCHIVE, "run_openspec",
                return_value=subprocess.CompletedProcess([], 1, "", "boom"),
            ),
            self.assertRaisesRegex(ARCHIVE.ArchiveError, "openspec list failed"),
        ):
            ARCHIVE.archive_change(self.root, "demo-change")

    def test_rejects_missing_openspec_executable_concisely(self) -> None:
        with (
            mock.patch.object(
                ARCHIVE.subprocess, "run", side_effect=FileNotFoundError("openspec")
            ),
            self.assertRaisesRegex(ARCHIVE.ArchiveError, "unavailable"),
        ):
            ARCHIVE.run_openspec(["list", "--json"], self.root)

    def test_rejects_pre_validation_and_archive_command_failures(self) -> None:
        for failing_command in ("validate", "archive"):
            with self.subTest(failing_command=failing_command):
                responses = [
                    self.completed([], json.dumps({"changes": [self.complete_change()]})),
                    (
                        subprocess.CompletedProcess([], 1, "", "validation failed")
                        if failing_command == "validate"
                        else self.completed([], "")
                    ),
                ]
                if failing_command == "archive":
                    responses.append(subprocess.CompletedProcess([], 1, "", "archive failed"))
                with (
                    mock.patch.object(ARCHIVE, "run_openspec", side_effect=responses),
                    self.assertRaisesRegex(
                        ARCHIVE.ArchiveError, f"openspec {failing_command}"
                    ),
                ):
                    ARCHIVE.archive_change(self.root, "demo-change")

    def test_rejects_post_validation_failure(self) -> None:
        responses = [
            self.completed([], json.dumps({"changes": [self.complete_change()]})),
            self.completed([], ""),
            self.completed(
                [],
                json.dumps(
                    {
                        "archive": {
                            "change": "demo-change",
                            "archivedAs": "2026-11-29-demo-change",
                            "path": "openspec/changes/archive/2026-11-29-demo-change",
                        }
                    }
                ),
            ),
            subprocess.CompletedProcess([], 1, "", "post validation failed"),
        ]
        with (
            mock.patch.object(ARCHIVE, "run_openspec", side_effect=responses),
            self.assertRaisesRegex(ARCHIVE.ArchiveError, "validate --all"),
        ):
            ARCHIVE.archive_change(self.root, "demo-change")

    def test_rejects_malformed_archive_json_and_unsafe_archive_paths(self) -> None:
        cases = (
            ("not json", "invalid JSON"),
            (
                json.dumps(
                    {
                        "archive": {
                            "change": "demo-change",
                            "archivedAs": "demo-change",
                            "path": "../outside/demo-change",
                        }
                    }
                ),
                "archive path",
            ),
            (
                json.dumps(
                    {
                        "archive": {
                            "change": "demo-change",
                            "archivedAs": "demo-change",
                            "path": "openspec/changes/archive/other-change",
                        }
                    }
                ),
                "archive path",
            ),
        )
        for archive_output, message in cases:
            with self.subTest(archive_output=archive_output):
                responses = [
                    self.completed([], json.dumps({"changes": [self.complete_change()]})),
                    self.completed([], ""),
                    self.completed([], archive_output),
                ]
                with (
                    mock.patch.object(ARCHIVE, "run_openspec", side_effect=responses),
                    self.assertRaisesRegex(ARCHIVE.ArchiveError, message),
                ):
                    ARCHIVE.archive_change(self.root, "demo-change")

    def test_accepts_standard_unprefixed_archive_name(self) -> None:
        ARCHIVE.archive_result(
            {
                "archive": {
                    "change": "demo-change",
                    "archivedAs": "demo-change",
                    "path": "openspec/changes/archive/demo-change",
                }
            },
            "demo-change",
            self.root,
        )

    def test_rejects_unwrapped_archive_response(self) -> None:
        with self.assertRaisesRegex(ARCHIVE.ArchiveError, "invalid result"):
            ARCHIVE.archive_result(
                {
                    "change": "demo-change",
                    "archivedAs": "demo-change",
                    "path": "openspec/changes/archive/demo-change",
                },
                "demo-change",
                self.root,
            )

    def test_archives_in_order_with_standard_date_prefixed_output(self) -> None:
        responses = [
            self.completed([], json.dumps({"changes": [self.complete_change()]})),
            self.completed([], ""),
            self.completed(
                [],
                json.dumps(
                    {
                        "archive": {
                            "change": "demo-change",
                            "archivedAs": "2026-11-29-demo-change",
                            "path": "openspec/changes/archive/2026-11-29-demo-change",
                        }
                    }
                ),
            ),
            self.completed([], ""),
        ]
        with mock.patch.object(ARCHIVE, "run_openspec", side_effect=responses) as runner:
            ARCHIVE.archive_change(self.root, "demo-change")
        self.assertEqual(
            [call.args[0] for call in runner.call_args_list],
            [
                ["list", "--json"],
                ["validate", "demo-change", "--strict"],
                ["archive", "demo-change", "--yes", "--json"],
                ["validate", "--all", "--strict"],
            ],
        )


GIT_IDENTITY = {
    "GIT_AUTHOR_NAME": "SDD Test",
    "GIT_AUTHOR_EMAIL": "sdd@example.test",
    "GIT_COMMITTER_NAME": "SDD Test",
    "GIT_COMMITTER_EMAIL": "sdd@example.test",
}


class ArchiveCommitTests(unittest.TestCase):
    # openspec: sdd-flow-simplify 4.1
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.environment = mock.patch.dict(os.environ, GIT_IDENTITY)
        self.environment.start()
        self.git("init", "-q")
        change = self.root / "openspec" / "changes" / "demo-change"
        change.mkdir(parents=True)
        (change / "tasks.md").write_text("- [x] 1.1 Done\n", encoding="utf-8")
        self.git("add", "openspec")
        self.git("commit", "-qm", "feature work")

    def tearDown(self) -> None:
        self.environment.stop()
        self.temp_dir.cleanup()

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=self.root, text=True, capture_output=True, check=True
        ).stdout.strip()

    def fake_archive(self, root: Path, change: str) -> None:
        destination = root / "openspec" / "changes" / "archive" / f"2026-12-10-{change}"
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(root / "openspec" / "changes" / change), str(destination))

    def commit_archive(self) -> str:
        with mock.patch.object(ARCHIVE, "archive_change", side_effect=self.fake_archive):
            return ARCHIVE.commit_archive(self.root, "demo-change")

    def test_archive_creates_its_own_commit(self) -> None:
        before = self.git("rev-parse", "HEAD")
        commit = self.commit_archive()
        self.assertEqual(commit, self.git("rev-parse", "HEAD"))
        self.assertEqual(self.git("rev-parse", "HEAD~1"), before)
        self.assertEqual(
            self.git("log", "-1", "--format=%s"), "chore(openspec): archive demo-change"
        )
        self.assertIn("OpenSpec-Change: demo-change", self.git("log", "-1", "--format=%b"))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_archive_commit_holds_only_openspec_files(self) -> None:
        (self.root / "app.py").write_text("x = 1\n", encoding="utf-8")
        self.commit_archive()
        files = self.git("show", "--name-only", "--format=", "HEAD").splitlines()
        self.assertTrue(files)
        self.assertTrue(all(name.startswith("openspec/") for name in files))
        self.assertIn("app.py", self.git("status", "--porcelain"))

    def test_archive_refuses_dirty_patterns_and_unarchive_keeps_rollup(self) -> None:
        patterns = self.root / "openspec" / "project-patterns.md"
        patterns.write_text("# Project patterns\n\n- New rule.\n", encoding="utf-8")
        with self.assertRaisesRegex(ARCHIVE.ArchiveError, "project-patterns.md"):
            self.commit_archive()
        self.assertTrue((self.root / "openspec" / "changes" / "demo-change").is_dir())
        self.git("add", "openspec/project-patterns.md")
        self.git(
            "commit", "-qm",
            "chore(openspec): rollup demo-change\n\nOpenSpec-Change: demo-change",
        )
        stale = self.root / "docs" / "sdd" / "project-patterns.md"
        stale.parent.mkdir(parents=True)
        stale.write_text("# old\n\n- should not archive\n", encoding="utf-8")
        (self.root / "app.py").write_text("x = 1\n", encoding="utf-8")
        self.commit_archive()
        files = self.git("show", "--name-only", "--format=", "HEAD").splitlines()
        self.assertNotIn("openspec/project-patterns.md", files)
        self.assertNotIn("docs/sdd/project-patterns.md", files)
        self.assertNotIn("app.py", files)
        recorded = patterns.read_text(encoding="utf-8")
        ARCHIVE.unarchive_change(self.root, "demo-change")
        self.assertEqual(patterns.read_text(encoding="utf-8"), recorded)
        self.assertIn("should not archive", stale.read_text(encoding="utf-8"))

    def test_archive_without_staged_changes_fails(self) -> None:
        with (
            mock.patch.object(ARCHIVE, "archive_change"),
            self.assertRaisesRegex(ARCHIVE.ArchiveError, "no staged OpenSpec changes"),
        ):
            ARCHIVE.commit_archive(self.root, "demo-change")

    def test_unarchive_reverts_the_archive_commit(self) -> None:
        archive_commit = self.commit_archive()
        ARCHIVE.unarchive_change(self.root, "demo-change")
        self.assertTrue((self.root / "openspec" / "changes" / "demo-change").is_dir())
        self.assertFalse((self.root / "openspec" / "changes" / "archive").exists())
        self.assertEqual(self.git("rev-parse", "HEAD~1"), archive_commit)
        self.assertIn(archive_commit, self.git("log", "-1", "--format=%b"))

    def test_unarchive_reverts_the_newest_archive_commit(self) -> None:
        self.commit_archive()
        ARCHIVE.unarchive_change(self.root, "demo-change")
        second = self.commit_archive()
        ARCHIVE.unarchive_change(self.root, "demo-change")
        self.assertTrue((self.root / "openspec" / "changes" / "demo-change").is_dir())
        self.assertEqual(self.git("rev-parse", "HEAD~1"), second)

    def test_unarchive_of_an_active_change_fails_without_commit(self) -> None:
        before = self.git("rev-parse", "HEAD")
        with self.assertRaisesRegex(ARCHIVE.ArchiveError, "not archived"):
            ARCHIVE.unarchive_change(self.root, "demo-change")
        self.assertEqual(self.git("rev-parse", "HEAD"), before)

    def test_unarchive_without_archive_commit_fails(self) -> None:
        shutil.rmtree(self.root / "openspec" / "changes" / "demo-change")
        with self.assertRaisesRegex(ARCHIVE.ArchiveError, "no archive commit"):
            ARCHIVE.unarchive_change(self.root, "other-change")


class CheckPullRequestTests(unittest.TestCase):
    # openspec: sdd-flow-simplify 4.1
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "openspec" / "changes" / "archive").mkdir(parents=True)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def body(self, marker: str) -> str:
        return f"## Summary\n\nWork.\n\n{marker}\n\n## Notes\n"

    def test_active_change_fails(self) -> None:
        (self.root / "openspec" / "changes" / "demo-change").mkdir()
        with self.assertRaisesRegex(ARCHIVE.ArchiveError, "still active"):
            ARCHIVE.check_pull_request(self.root, self.body("OpenSpec-Change: demo-change"))

    def test_archived_change_passes(self) -> None:
        (self.root / "openspec" / "changes" / "archive" / "2026-12-10-demo-change").mkdir()
        ARCHIVE.check_pull_request(self.root, self.body("OpenSpec-Change: demo-change"))
        ARCHIVE.check_pull_request(
            self.root, self.body("OpenSpec-Change: demo-change").replace("\n", "\r\n")
        )

    def test_change_missing_from_archive_fails(self) -> None:
        (self.root / "openspec" / "changes" / "archive" / "2026-12-10-other").mkdir()
        with self.assertRaisesRegex(ARCHIVE.ArchiveError, "no archive directory"):
            ARCHIVE.check_pull_request(self.root, self.body("OpenSpec-Change: demo-change"))

    def test_none_passes(self) -> None:
        ARCHIVE.check_pull_request(self.root, self.body("OpenSpec-Change: none"))

    def test_invalid_markers_fail(self) -> None:
        cases = (
            ("missing", self.body("")),
            ("placeholder", self.body("OpenSpec-Change: <change-id-or-none>")),
            ("two markers", self.body("OpenSpec-Change: none\nOpenSpec-Change: demo")),
            ("commented", self.body("<!--\nOpenSpec-Change: none\n-->")),
            ("empty body", ""),
        )
        for name, body in cases:
            with self.subTest(name=name), self.assertRaises(ARCHIVE.ArchiveError):
                ARCHIVE.check_pull_request(self.root, body)

    def test_cli_reports_failure(self) -> None:
        (self.root / "openspec" / "changes" / "demo-change").mkdir()
        output = io.StringIO()
        with (
            mock.patch.object(ARCHIVE, "repo_root", return_value=self.root),
            redirect_stdout(output),
            redirect_stderr(output),
        ):
            failed = ARCHIVE.main(["check-pr", "--body", "OpenSpec-Change: demo-change"])
            passed = ARCHIVE.main(["check-pr", "--body", "OpenSpec-Change: none"])
        self.assertEqual(failed, 1)
        self.assertEqual(passed, 0)
        self.assertIn("still active", output.getvalue())


if __name__ == "__main__":
    unittest.main()
