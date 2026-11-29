"""Tests for deterministic, fail-closed OpenSpec archiving."""

from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "openspec_archive.py"
SPEC = importlib.util.spec_from_file_location("openspec_archive", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
ARCHIVE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = ARCHIVE
SPEC.loader.exec_module(ARCHIVE)


class ExtractChangeTests(unittest.TestCase):
    def test_extracts_a_valid_marker(self) -> None:
        self.assertEqual(
            ARCHIVE.extract_change("Title\nOpenSpec-Change: useful-change-2\n"),
            "useful-change-2",
        )

    def test_allows_none(self) -> None:
        self.assertEqual(ARCHIVE.extract_change("OpenSpec-Change: none\n"), "none")

    def test_rejects_missing_placeholder_invalid_and_duplicate_markers(self) -> None:
        for body in (
            "",
            "OpenSpec-Change: <change-id-or-none>\n",
            "OpenSpec-Change: has space\n",
            "OpenSpec-Change: ../escape\n",
            "OpenSpec-Change: one\nOpenSpec-Change: two\n",
            "openspec-change: lower-case-marker\n",
        ):
            with self.subTest(body=body):
                with self.assertRaises(ARCHIVE.ArchiveError):
                    ARCHIVE.extract_change(body)

    def test_cli_reports_invalid_marker_without_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            body = Path(temporary) / "body.md"
            body.write_text("OpenSpec-Change: ../unsafe\n", encoding="utf-8")
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                result = ARCHIVE.main(["extract-change", "--body-file", str(body)])
        self.assertEqual(result, 1)
        self.assertIn("error: invalid OpenSpec change ID", stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())


class ArchiveChangeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "openspec" / "changes" / "demo-change").mkdir(parents=True)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def complete_change(self) -> dict:
        return {
            "name": "demo-change",
            "status": "active",
            "tasks": {"total": 2, "completed": 2},
        }

    def completed(self, args: list[str], stdout: str = "") -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 0, stdout, "")

    def test_rejects_no_matching_active_change(self) -> None:
        with mock.patch.object(
            ARCHIVE, "run_openspec",
            return_value=self.completed([], json.dumps({"changes": []})),
        ):
            with self.assertRaisesRegex(ARCHIVE.ArchiveError, "active change"):
                ARCHIVE.archive_change(self.root, "demo-change")

    def test_rejects_incomplete_or_malformed_task_counts(self) -> None:
        for tasks in (
            {"total": 2, "completed": 1},
            {"total": "2", "completed": 2},
            {"total": 2},
            {"total": -1, "completed": -1},
        ):
            with self.subTest(tasks=tasks):
                change = self.complete_change()
                change["tasks"] = tasks
                with mock.patch.object(
                    ARCHIVE, "run_openspec",
                    return_value=self.completed([], json.dumps({"changes": [change]})),
                ):
                    with self.assertRaises(ARCHIVE.ArchiveError):
                        ARCHIVE.archive_change(self.root, "demo-change")

    def test_rejects_malformed_list_json_and_list_command_failure(self) -> None:
        with mock.patch.object(
            ARCHIVE, "run_openspec", return_value=self.completed([], "not json")
        ):
            with self.assertRaisesRegex(ARCHIVE.ArchiveError, "invalid JSON"):
                ARCHIVE.archive_change(self.root, "demo-change")
        with mock.patch.object(
            ARCHIVE, "run_openspec",
            return_value=subprocess.CompletedProcess([], 1, "", "boom"),
        ):
            with self.assertRaisesRegex(ARCHIVE.ArchiveError, "openspec list failed"):
                ARCHIVE.archive_change(self.root, "demo-change")

    def test_rejects_missing_openspec_executable_concisely(self) -> None:
        with mock.patch.object(
            ARCHIVE.subprocess, "run", side_effect=FileNotFoundError("openspec")
        ):
            with self.assertRaisesRegex(ARCHIVE.ArchiveError, "unavailable"):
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
                with mock.patch.object(ARCHIVE, "run_openspec", side_effect=responses):
                    with self.assertRaisesRegex(
                        ARCHIVE.ArchiveError, f"openspec {failing_command}"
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
                        "change": "demo-change",
                        "archivedAs": "2026-11-29-demo-change",
                        "path": "openspec/changes/archive/2026-11-29-demo-change",
                    }
                ),
            ),
            subprocess.CompletedProcess([], 1, "", "post validation failed"),
        ]
        with mock.patch.object(ARCHIVE, "run_openspec", side_effect=responses):
            with self.assertRaisesRegex(ARCHIVE.ArchiveError, "validate --all"):
                ARCHIVE.archive_change(self.root, "demo-change")

    def test_rejects_malformed_archive_json_and_unsafe_archive_paths(self) -> None:
        cases = (
            ("not json", "invalid JSON"),
            (
                json.dumps(
                    {
                        "change": "demo-change",
                        "archivedAs": "demo-change",
                        "path": "../outside/demo-change",
                    }
                ),
                "archive path",
            ),
            (
                json.dumps(
                    {
                        "change": "demo-change",
                        "archivedAs": "demo-change",
                        "path": "openspec/changes/archive/other-change",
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
                with mock.patch.object(ARCHIVE, "run_openspec", side_effect=responses):
                    with self.assertRaisesRegex(ARCHIVE.ArchiveError, message):
                        ARCHIVE.archive_change(self.root, "demo-change")

    def test_accepts_standard_unprefixed_archive_name(self) -> None:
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
                        "change": "demo-change",
                        "archivedAs": "2026-11-29-demo-change",
                        "path": "openspec/changes/archive/2026-11-29-demo-change",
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
