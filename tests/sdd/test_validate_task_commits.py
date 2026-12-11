# openspec: add-execution-modes-and-task-commits 2.1
"""Isolated tests for task-commit trailer validation."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from typing import Any, cast
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "validate_task_commits.py"
CHANGE = "sample-change"


def load_validator() -> types.ModuleType | None:
    if not SCRIPT.is_file():
        return None
    spec = importlib.util.spec_from_file_location("validate_task_commits", SCRIPT)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


VALIDATOR = load_validator()


class TaskCommitValidatorTests(unittest.TestCase):
    """Exercise task-commit trailer rules in an isolated git repo."""

    @property
    def validator(self) -> types.ModuleType:
        """Return the dynamically loaded validator after setUp establishes it."""
        assert VALIDATOR is not None
        return cast(types.ModuleType, VALIDATOR)

    def setUp(self) -> None:
        if VALIDATOR is None:
            self.fail(
                f"{SCRIPT.relative_to(ROOT)} is absent; implement it in task 2.2"
            )
        self.git_env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "Task Commit Test",
            "GIT_AUTHOR_EMAIL": "task-commit@test.example",
            "GIT_COMMITTER_NAME": "Task Commit Test",
            "GIT_COMMITTER_EMAIL": "task-commit@test.example",
        }
        self._reset_repo()

    def _reset_repo(self) -> None:
        if hasattr(self, "temp_dir"):
            self.temp_dir.cleanup()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp_dir.name)
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.repo, check=True)
        (self.repo / "openspec" / "changes" / CHANGE).mkdir(parents=True)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def git_commit(self, *paragraphs: str) -> None:
        message = "\n\n".join(paragraphs)
        subprocess.run(
            ["git", "commit", "-qm", message],
            cwd=self.repo,
            env=self.git_env,
            check=True,
        )

    def seed_repo(self) -> None:
        marker = self.repo / "marker.txt"
        marker.write_text("seed\n", encoding="utf-8")
        subprocess.run(["git", "add", "marker.txt"], cwd=self.repo, check=True)
        self.git_commit("chore: seed repository")

    def task_row(
        self, task_id: str, *, done: bool, description: str | None = None
    ) -> dict[str, Any]:
        return {
            "id": task_id,
            "description": description or f"{task_id} Example task",
            "done": done,
            "sourcePath": f"openspec/changes/{CHANGE}/tasks.md",
            "line": 3,
        }

    def apply_payload(self, tasks: list[dict[str, Any]]) -> dict[str, Any]:
        complete = sum(1 for task in tasks if task.get("done"))
        return {
            "tasks": tasks,
            "progress": {
                "total": len(tasks),
                "complete": complete,
                "remaining": len(tasks) - complete,
            },
        }

    def mock_apply(self, tasks: list[dict[str, Any]]) -> mock._patch[object]:
        payload = json.dumps(self.apply_payload(tasks))

        def respond(args: list[str], root: Path) -> subprocess.CompletedProcess[str]:
            self.assertEqual(root, self.repo)
            if args == ["instructions", "apply", "--change", CHANGE, "--json"]:
                return subprocess.CompletedProcess(args, 0, payload, "")
            raise AssertionError(f"unexpected openspec args: {args}")

        return mock.patch.object(self.validator, "run_openspec", side_effect=respond)

    def validate(self) -> None:
        self.validator.validate_change(self.repo, CHANGE)

    def assert_invalid_trailer(
        self, trailer: str, *, tasks: list[dict[str, Any]] | None = None
    ) -> None:
        self.seed_repo()
        marker = self.repo / "feature.txt"
        marker.write_text("done\n", encoding="utf-8")
        subprocess.run(["git", "add", "feature.txt"], cwd=self.repo, check=True)
        self.git_commit("feat: complete task", trailer)
        applied = tasks if tasks is not None else [self.task_row("2.1", done=True)]
        with (
            self.mock_apply(applied),
            self.assertRaises(self.validator.TaskCommitError),
        ):
            self.validate()

    def test_one_completed_task_with_matching_trailer_passes(self) -> None:
        # openspec: add-execution-modes-and-task-commits 2.1
        self.seed_repo()
        marker = self.repo / "feature.txt"
        marker.write_text("done\n", encoding="utf-8")
        subprocess.run(["git", "add", "feature.txt"], cwd=self.repo, check=True)
        self.git_commit(
            "feat: complete task",
            f"OpenSpec-Task: {CHANGE}#2.1",
        )
        tasks = [self.task_row("2.1", done=True)]
        with self.mock_apply(tasks):
            self.validate()

    def test_missing_trailer_fails(self) -> None:
        # openspec: add-execution-modes-and-task-commits 2.1
        self.seed_repo()
        marker = self.repo / "feature.txt"
        marker.write_text("done\n", encoding="utf-8")
        subprocess.run(["git", "add", "feature.txt"], cwd=self.repo, check=True)
        self.git_commit("feat: complete task without trailer")
        tasks = [self.task_row("2.1", done=True)]
        with (
            self.mock_apply(tasks),
            self.assertRaises(self.validator.TaskCommitError),
        ):
            self.validate()

    def test_mismatched_trailer_fails(self) -> None:
        # openspec: add-execution-modes-and-task-commits 2.1
        cases = (
            ("OpenSpec-Task: other-change#2.1", "other change ID"),
            (f"OpenSpec-Task: {CHANGE}#9.9", "other task ID"),
        )
        for index, (trailer, label) in enumerate(cases):
            with self.subTest(case=label):
                if index:
                    self._reset_repo()
                self.assert_invalid_trailer(trailer)

    def test_incomplete_tasks_are_ignored(self) -> None:
        # openspec: add-execution-modes-and-task-commits 2.2
        self.seed_repo()
        marker = self.repo / "feature.txt"
        marker.write_text("done\n", encoding="utf-8")
        subprocess.run(["git", "add", "feature.txt"], cwd=self.repo, check=True)
        self.git_commit(
            "feat: complete only tracked task",
            f"OpenSpec-Task: {CHANGE}#2.1",
        )
        tasks = [
            self.task_row("2.1", done=True),
            self.task_row("2.2", done=False),
            self.task_row("2.3", done=False),
        ]
        with self.mock_apply(tasks):
            self.validate()

    def test_one_section_commit_carries_several_ids(self) -> None:
        self.seed_repo()
        path = self.repo / "section.txt"
        path.write_text("section\n", encoding="utf-8")
        subprocess.run(["git", "add", path.name], cwd=self.repo, check=True)
        self.git_commit(
            "2. Example",
            f"OpenSpec-Task: {CHANGE}#2.1\nOpenSpec-Task: {CHANGE}#2.2",
        )
        tasks = [
            self.task_row("2.1", done=True),
            self.task_row("2.2", done=True),
        ]
        with self.mock_apply(tasks):
            self.validate()

    def test_section_split_across_commits_fails(self) -> None:
        self.seed_repo()
        for task_id in ("2.1", "2.2"):
            path = self.repo / f"task-{task_id}.txt"
            path.write_text(f"{task_id}\n", encoding="utf-8")
            subprocess.run(["git", "add", path.name], cwd=self.repo, check=True)
            self.git_commit(
                f"feat: complete {task_id}",
                f"OpenSpec-Task: {CHANGE}#{task_id}",
            )
        tasks = [
            self.task_row("2.1", done=True),
            self.task_row("2.2", done=True),
        ]
        with (
            self.mock_apply(tasks),
            self.assertRaisesRegex(
                self.validator.TaskCommitError, "section 2 tasks must share one commit"
            ),
        ):
            self.validate()

    def test_mixed_sections_in_one_commit_fail(self) -> None:
        self.seed_repo()
        path = self.repo / "mixed.txt"
        path.write_text("mixed\n", encoding="utf-8")
        subprocess.run(["git", "add", path.name], cwd=self.repo, check=True)
        self.git_commit(
            "mixed sections",
            f"OpenSpec-Task: {CHANGE}#1.1\nOpenSpec-Task: {CHANGE}#2.1",
        )
        tasks = [
            self.task_row("1.1", done=True),
            self.task_row("2.1", done=True),
        ]
        with (
            self.mock_apply(tasks),
            self.assertRaisesRegex(
                self.validator.TaskCommitError, "mixes OpenSpec sections 1 and 2"
            ),
        ):
            self.validate()

    def test_duplicate_matching_trailers_fail(self) -> None:
        # openspec: add-execution-modes-and-task-commits 2.1
        self.seed_repo()
        for index in (1, 2):
            path = self.repo / f"part-{index}.txt"
            path.write_text(f"{index}\n", encoding="utf-8")
            subprocess.run(["git", "add", path.name], cwd=self.repo, check=True)
            self.git_commit(
                f"feat: part {index}",
                f"OpenSpec-Task: {CHANGE}#2.1",
            )
        tasks = [self.task_row("2.1", done=True)]
        with (
            self.mock_apply(tasks),
            self.assertRaises(self.validator.TaskCommitError),
        ):
            self.validate()

    def archive_on_branch(self, trailer_tasks: tuple[str, ...]) -> None:
        self.seed_repo()
        subprocess.run(["git", "switch", "-qc", "feature"], cwd=self.repo, check=True)
        if trailer_tasks:
            path = self.repo / "section.txt"
            path.write_text("section\n", encoding="utf-8")
            subprocess.run(["git", "add", path.name], cwd=self.repo, check=True)
            trailers = "\n".join(
                f"OpenSpec-Task: {CHANGE}#{task_id}" for task_id in trailer_tasks
            )
            self.git_commit("1. Section", trailers)
        archived = self.repo / "openspec" / "changes" / "archive" / f"2026-12-10-{CHANGE}"
        archived.mkdir(parents=True)
        (archived / "tasks.md").write_text(
            "# Tasks\n\n- [x] 1.1 First\n- [x] 1.2 Second\n- [ ] 1.3 Open\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "add", "openspec"], cwd=self.repo, check=True)
        self.git_commit(f"chore(openspec): archive {CHANGE}", f"OpenSpec-Change: {CHANGE}")

    def no_active_changes(self) -> mock._patch[object]:
        return mock.patch.object(self.validator, "active_change_names", return_value=[])

    def test_branch_archived_change_with_all_trailers_passes(self) -> None:
        # openspec: sdd-flow-simplify 1.2
        self.archive_on_branch(("1.1", "1.2"))
        with self.no_active_changes():
            self.validator.validate_active_changes(self.repo, "main")

    def test_branch_archived_change_with_missing_trailer_fails(self) -> None:
        # openspec: sdd-flow-simplify 1.2
        self.archive_on_branch(("1.1",))
        with (
            self.no_active_changes(),
            self.assertRaisesRegex(self.validator.TaskCommitError, "1.2"),
        ):
            self.validator.validate_active_changes(self.repo, "main")
        with self.no_active_changes():
            self.validator.validate_active_changes(self.repo, None)
        with (
            self.no_active_changes(),
            self.assertRaisesRegex(self.validator.TaskCommitError, "1.2"),
        ):
            self.validator.validate_active_changes(
                self.repo, "main", section_commit=False
            )

    def test_ci_allows_a_section_split_across_commits(self) -> None:
        self.seed_repo()
        subprocess.run(["git", "switch", "-qc", "feature"], cwd=self.repo, check=True)
        for task_id in ("1.1", "1.2"):
            path = self.repo / f"task-{task_id}.txt"
            path.write_text(f"{task_id}\n", encoding="utf-8")
            subprocess.run(["git", "add", path.name], cwd=self.repo, check=True)
            self.git_commit(
                f"feat: complete {task_id}",
                f"OpenSpec-Task: {CHANGE}#{task_id}",
            )
        archived = self.repo / "openspec" / "changes" / "archive" / f"2026-12-10-{CHANGE}"
        archived.mkdir(parents=True)
        (archived / "tasks.md").write_text(
            "# Tasks\n\n## 1. Section\n\n- [x] 1.1 First\n- [x] 1.2 Second\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "add", "openspec"], cwd=self.repo, check=True)
        self.git_commit(f"chore(openspec): archive {CHANGE}", f"OpenSpec-Change: {CHANGE}")
        with self.no_active_changes():
            self.validator.validate_active_changes(
                self.repo, "main", section_commit=False
            )
        with (
            self.no_active_changes(),
            self.assertRaisesRegex(
                self.validator.TaskCommitError, "section 1 tasks must share one commit"
            ),
        ):
            self.validator.validate_active_changes(self.repo, "main")


class TaskCommitValidatorIntegrationTests(unittest.TestCase):
    """CLI and quality-gate invocation paths for the task-commit validator."""

    @property
    def validator(self) -> types.ModuleType:
        assert VALIDATOR is not None
        return cast(types.ModuleType, VALIDATOR)

    def setUp(self) -> None:
        if VALIDATOR is None:
            self.fail(
                f"{SCRIPT.relative_to(ROOT)} is absent; implement it in task 2.2"
            )

    def test_cli_validate_active_runs_all_active_changes(self) -> None:
        # openspec: add-execution-modes-and-task-commits 2.3
        with mock.patch.object(
            self.validator, "validate_active_changes"
        ) as active_mock, mock.patch.object(
            self.validator, "repo_root", return_value=ROOT
        ), mock.patch.dict(os.environ, {"GITHUB_BASE_REF": ""}):
            exit_code = self.validator.main(["validate-active"])
        self.assertEqual(exit_code, 0)
        active_mock.assert_called_once_with(ROOT, None, section_commit=True)

    def test_cli_validate_active_uses_explicit_or_ci_base(self) -> None:
        # openspec: sdd-flow-simplify 1.2
        for argv, environment, expected in (
            (["validate-active", "--base", "origin/dev"], {"GITHUB_BASE_REF": "main"}, "origin/dev"),
            (["validate-active"], {"GITHUB_BASE_REF": "main"}, "origin/main"),
        ):
            with self.subTest(argv=argv), mock.patch.object(
                self.validator, "validate_active_changes"
            ) as active_mock, mock.patch.object(
                self.validator, "repo_root", return_value=ROOT
            ), mock.patch.dict(os.environ, environment):
                self.assertEqual(self.validator.main(argv), 0)
            active_mock.assert_called_once_with(ROOT, expected, section_commit=True)

    def test_cli_validate_active_can_skip_section_commit(self) -> None:
        with mock.patch.object(
            self.validator, "validate_active_changes"
        ) as active_mock, mock.patch.object(
            self.validator, "repo_root", return_value=ROOT
        ):
            exit_code = self.validator.main(
                ["validate-active", "--no-section-commit", "--base", "origin/main"]
            )
        self.assertEqual(exit_code, 0)
        active_mock.assert_called_once_with(
            ROOT, "origin/main", section_commit=False
        )

    def test_cli_validate_single_change(self) -> None:
        # openspec: add-execution-modes-and-task-commits 2.3
        with mock.patch.object(
            self.validator, "validate_change"
        ) as change_mock, mock.patch.object(
            self.validator, "repo_root", return_value=ROOT
        ):
            exit_code = self.validator.main(["validate", CHANGE])
        self.assertEqual(exit_code, 0)
        change_mock.assert_called_once_with(ROOT, CHANGE)


if __name__ == "__main__":
    unittest.main()