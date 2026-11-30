"""Tests for deterministic, fail-closed OpenSpec archiving."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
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


if __name__ == "__main__":
    unittest.main()
