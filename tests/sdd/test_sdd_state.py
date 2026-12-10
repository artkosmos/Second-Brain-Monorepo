"""End-to-end tests for the local SDD workflow-state command."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "sdd_state.py"
SPEC = importlib.util.spec_from_file_location("sdd_state", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
SDD_STATE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = SDD_STATE
SPEC.loader.exec_module(SDD_STATE)


class SddStateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp_dir.name)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        (self.repo / ".gitignore").write_text(".sdd/\n", encoding="utf-8")
        executable = self.repo / "bin" / "openspec"
        executable.parent.mkdir()
        executable.write_text(
            "#!/usr/bin/env python3\n"
            "import json, sys\n"
            "if sys.argv[1:] == ['--version']:\n"
            " print('2.2.0')\n"
            "elif sys.argv[1:3] == ['list', '--json']:\n"
            " print(json.dumps({'changes':[{'name':'demo','status':'complete',"
            "'completedTasks':1,'totalTasks':1}]}))\n"
            "elif sys.argv[1:3] == ['instructions', 'apply']:\n"
            " print(json.dumps({'tasks':[{'id':'1','description':'1.1 Test task',"
            "'done':True,'sourcePath':'openspec/changes/demo/tasks.md','line':1}]}))\n"
            "elif sys.argv[1] == 'validate':\n"
            " sys.exit(0)\n"
            "elif sys.argv[1] == 'archive':\n"
            " from pathlib import Path\n"
            " change = sys.argv[2]\n"
            " src = Path('openspec/changes') / change\n"
            " dest = Path('openspec/changes/archive') / ('2026-11-30-' + change)\n"
            " dest.parent.mkdir(parents=True, exist_ok=True)\n"
            " src.rename(dest)\n"
            " print(json.dumps({'archive': {'change': change,\n"
            "  'archivedAs': dest.name, 'path': str(dest)}}))\n"
            "else: sys.exit(2)\n",
            encoding="utf-8",
        )
        executable.chmod(0o755)
        gh = executable.parent / "gh"
        gh.write_text(
            "#!/usr/bin/env python3\n"
            "import json, sys\n"
            "from pathlib import Path\n"
            "if sys.argv[1:3] == ['pr', 'create']:\n"
            " print('https://example.test/pr/archive')\n"
            " sys.exit(0)\n"
            "if sys.argv[1:3] != ['pr', 'view']:\n"
            " sys.exit(2)\n"
            "views = json.loads(Path('.gh-pr-views.json').read_text(encoding='utf-8'))\n"
            "print(json.dumps(views[sys.argv[3]]))\n",
            encoding="utf-8",
        )
        gh.chmod(0o755)
        self.environment = dict(os.environ)
        self.environment["PATH"] = f"{executable.parent}:{self.environment['PATH']}"
        self.environment["GIT_AUTHOR_NAME"] = "SDD Test"
        self.environment["GIT_AUTHOR_EMAIL"] = "sdd@example.test"
        self.environment["GIT_COMMITTER_NAME"] = "SDD Test"
        self.environment["GIT_COMMITTER_EMAIL"] = "sdd@example.test"

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def command(self, *args: str, success: bool = True) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=self.repo,
            text=True,
            capture_output=True,
            env=self.environment,
            check=False,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
        return result

    def state_path(self, change: str = "demo") -> Path:
        return self.repo / ".sdd" / change / "workflow-state.yaml"

    def state(self, change: str = "demo") -> dict:
        return json.loads(self.state_path(change).read_text(encoding="utf-8"))

    def review_file(self, task: str, content: str) -> Path:
        path = self.repo / ".sdd" / "demo" / "superpowers" / "tasks" / task / "review.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def write_openspec_change(self, task_lines: list[str]) -> None:
        change = self.repo / "openspec" / "changes" / "demo"
        change.mkdir(parents=True, exist_ok=True)
        (change / "tasks.md").write_text("\n".join(task_lines) + "\n", encoding="utf-8")

    def gate_file(self, filename: str, content: str) -> Path:
        path = self.repo / ".sdd" / "demo" / "superpowers" / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def handoff_summary_file(
        self,
        *,
        done: str = "Implemented parser.",
        in_progress: str = "None.",
        findings: str = "None.",
        open_questions: str = "None.",
        do_not_redo: str = "None.",
        artifact_pointers: str = "- openspec/changes/demo/tasks.md",
        suggested_skills: str = "- openspec-superpowers-sdd",
        name: str = "handoff-summary.md",
    ) -> Path:
        path = self.repo / name
        path.write_text(
            (
                f"## Done\n{done}\n\n"
                f"## In progress\n{in_progress}\n\n"
                f"## Findings\n{findings}\n\n"
                f"## Open questions\n{open_questions}\n\n"
                f"## Do not redo\n{do_not_redo}\n\n"
                f"## Artifact pointers\n{artifact_pointers}\n\n"
                f"## Suggested skills\n{suggested_skills}\n"
            ),
            encoding="utf-8",
        )
        return path

    def commit_task_trailer(self, change: str, task_id: str) -> None:
        marker = f"OpenSpec-Task: {change}#{task_id}"
        history = subprocess.run(
            ["git", "log", "--format=%B", "HEAD"],
            cwd=self.repo,
            text=True,
            capture_output=True,
            check=False,
        )
        if history.returncode == 0 and marker in history.stdout:
            return
        path = self.repo / f"task-{task_id.replace('.', '-')}.txt"
        path.write_text(f"{task_id}\n", encoding="utf-8")
        subprocess.run(["git", "add", path.name], cwd=self.repo, check=True)
        subprocess.run(
            [
                "git", "commit", "-qm",
                f"Complete task {task_id}\n\nOpenSpec-Task: {change}#{task_id}",
            ],
            cwd=self.repo,
            env=self.environment,
            check=True,
        )

    def pass_g3(self, evidence: str = "all reviewed") -> None:
        progress = self.gate_file(
            "progress.md",
            "## Task 1.1\nCompletion: COMPLETE\n"
            "Spec compliance: PASS\nTask quality: APPROVED\n"
            "Evidence: tasks/1.1/report.md\n",
        )
        self.commit_task_trailer("demo", "1.1")
        self.command(
            "set-gate", "demo", "g3", "passed", "--evidence", evidence,
            "--evidence-file", str(progress),
        )

    def pass_g4(self, evidence: str = "verification green") -> None:
        final = self.gate_file(
            "final-review.md",
            "Spec compliance: PASS\nTask quality: APPROVED\n"
            "Critical blockers: 0\nImportant blockers: 0\n"
            "Verification: PASS\nVerification evidence: tests passed\n",
        )
        self.command(
            "set-gate", "demo", "g4", "passed", "--evidence", evidence,
            "--evidence-file", str(final),
        )

    def initialize_to_implementation(self) -> None:
        self.command("init", "demo")
        self.command("transition", "demo", "planning")
        self.command("set-gate", "demo", "g1", "passed", "--evidence", "spec validated")
        self.command("set-gate", "demo", "g2", "passed", "--evidence", "human approved")
        self.command("transition", "demo", "implementation_ready")
        self.command("transition", "demo", "implementation")

    def archive_state(self) -> None:
        self.initialize_to_implementation()
        self.pass_g3()
        self.command("transition", "demo", "verification")
        self.pass_g4()
        self.command("transition", "demo", "pr_open")
        self.command(
            "set-pr", "demo", "--url", "https://example.test/pr/1", "--head-sha", "abc"
        )
        self.command("transition", "demo", "awaiting_archive")
        self.write_openspec_change(["# Tasks", "", "- [x] 1.1 Done"])
        (self.repo / "openspec" / "changes" / "demo" / "proposal.md").write_text(
            "# Proposal\n", encoding="utf-8"
        )
        self.write_github()
        self.prepare_git_remote()

    def write_github(
        self, *, feature_merged: bool = True, archive_merged: bool = True
    ) -> None:
        def view(oid: str, merged: bool) -> dict:
            if not merged:
                return {"state": "OPEN", "mergedAt": None, "mergeCommit": None}
            return {
                "state": "MERGED",
                "mergedAt": "2026-11-30T00:00:00Z",
                "mergeCommit": {"oid": oid},
            }

        (self.repo / ".gh-pr-views.json").write_text(
            json.dumps({
                "https://example.test/pr/1": view("def", feature_merged),
                "https://example.test/pr/2": view("fed", archive_merged),
            }),
            encoding="utf-8",
        )

    def prepare_git_remote(self) -> None:
        subprocess.run(
            ["git", "add", ".gitignore"], cwd=self.repo, check=True, env=self.environment
        )
        subprocess.run(
            ["git", "commit", "-qm", "init"], cwd=self.repo, check=True, env=self.environment
        )
        bare = self.repo / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        subprocess.run(
            ["git", "remote", "add", "origin", str(bare)], cwd=self.repo, check=True
        )
        branch = subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=self.repo, text=True, capture_output=True, check=True,
        ).stdout.strip()
        subprocess.run(
            ["git", "push", "-q", "-u", "origin", f"HEAD:refs/heads/{branch}"],
            cwd=self.repo, check=True, env=self.environment,
        )

    def remote_heads(self) -> str:
        result = subprocess.run(
            ["git", "ls-remote", "--heads", "origin"],
            cwd=self.repo,
            text=True,
            capture_output=True,
            check=True,
        )
        return result.stdout

    def write_archive_files(self) -> None:
        archived = self.repo / "openspec" / "changes" / "archive" / "2026-11-30-demo"
        archived.mkdir(parents=True)
        (archived / "proposal.md").write_text("# Proposal\n", encoding="utf-8")
        (archived / "tasks.md").write_text("- [x] 1.1 Done\n", encoding="utf-8")

    def test_init_creates_default_json_yaml_state(self) -> None:
        self.command("init", "demo")
        state = self.state()
        self.assertEqual(state["version"], 1)
        self.assertEqual(state["change_id"], "demo")
        self.assertEqual(state["stage"], "discovery")
        self.assertEqual(state["status"], "active")
        self.assertEqual(
            state["retry"],
            {"attempts": 0, "max_review_retries": 2, "task": None},
        )
        self.assertEqual(state["gates"]["g1"]["status"], "pending")

    def test_refuses_state_when_sdd_is_not_ignored(self) -> None:
        (self.repo / ".gitignore").write_text("", encoding="utf-8")
        result = self.command("init", "demo", success=False)
        self.assertIn(".sdd/", result.stderr)
        self.assertFalse(self.state_path().exists())

    def test_refuses_info_exclude_without_root_ignore_rule(self) -> None:
        (self.repo / ".gitignore").write_text("", encoding="utf-8")
        (self.repo / ".git" / "info" / "exclude").write_text(".sdd/\n", encoding="utf-8")
        result = self.command("init", "demo", success=False)
        self.assertIn("root .gitignore", result.stderr)
        self.assertFalse(self.state_path().exists())

    def test_transitions_enforce_order_and_gate_requirements(self) -> None:
        self.command("init", "demo")
        self.command("transition", "demo", "implementation_ready", success=False)
        self.command("transition", "demo", "planning")
        self.command("transition", "demo", "implementation_ready", success=False)
        self.command("set-gate", "demo", "g1", "passed", "--evidence", "validated")
        self.command("set-gate", "demo", "g2", "passed", "--evidence", "approved")
        self.command("transition", "demo", "implementation_ready")
        self.command("transition", "demo", "implementation")
        self.command("set-task", "demo", "task-1")
        review = self.review_file("task-1", "Spec compliance: PASS\nTask quality: APPROVED\n")
        self.commit_task_trailer("demo", "task-1")
        self.command(
            "complete-task", "demo", "--task", "task-1", "--evidence-file", str(review)
        )
        self.pass_g3("reviewed")
        self.command("transition", "demo", "verification")
        self.command("transition", "demo", "implementation")

    def test_retry_blocks_at_configured_limit(self) -> None:
        self.initialize_to_implementation()
        self.command("set-task", "demo", "task-1")
        review = self.review_file("task-1", "Review outcome: CHANGES REQUIRED\n")
        self.command(
            "retry", "demo", "--task", "task-1", "--evidence-file", str(review)
        )
        result = self.command(
            "retry", "demo", "--task", "task-1", "--evidence-file", str(review),
            success=False,
        )
        state = self.state()
        self.assertEqual(state["retry"]["attempts"], 2)
        self.assertEqual(state["status"], "blocked")
        self.assertIn("retry", result.stderr.lower())
        self.assertTrue(state["blockers"])

    def test_set_task_prevents_hopping_or_clearing_active_task(self) -> None:
        self.initialize_to_implementation()
        self.command("set-task", "demo", "task-1")
        review = self.review_file("task-1", "Review outcome: CHANGES REQUIRED\n")
        self.command(
            "retry", "demo", "--task", "task-1", "--evidence-file", str(review)
        )
        self.command("set-task", "demo", "task-1")
        self.assertEqual(self.state()["retry"]["attempts"], 1)
        self.assertEqual(self.state()["active_task"], "task-1")
        self.command("set-task", "demo", "", success=False)
        self.command("set-task", "demo", "task-2", success=False)
        self.assertEqual(self.state()["active_task"], "task-1")

    def test_set_task_starts_new_task_with_reset_attempts(self) -> None:
        self.initialize_to_implementation()
        self.command("set-task", "demo", "task-1")
        review = self.review_file("task-1", "Spec compliance: PASS\nTask quality: APPROVED\n")
        self.commit_task_trailer("demo", "task-1")
        self.command(
            "complete-task", "demo", "--task", "task-1", "--evidence-file", str(review)
        )
        self.state()["retry"]
        self.command("set-task", "demo", "task-2")
        self.assertEqual(self.state()["retry"]["attempts"], 0)

    def test_blocked_state_rejects_task_switch_until_unblocked(self) -> None:
        self.initialize_to_implementation()
        self.command("set-task", "demo", "task-1")
        review = self.review_file("task-1", "Review outcome: CHANGES REQUIRED\n")
        self.command(
            "retry", "demo", "--task", "task-1", "--evidence-file", str(review)
        )
        self.command("block", "demo", "human decision required")
        result = self.command("set-task", "demo", "task-2", success=False)
        self.assertIn("blocked", result.stderr)
        self.command(
            "complete-task", "demo", "--task", "task-1", "--evidence-file", str(review),
            success=False,
        )
        self.assertEqual(self.state()["active_task"], "task-1")
        self.command("show", "demo")
        summary = self.handoff_summary_file(done="Blocked task.")
        self.command(
            "prepare-handoff",
            "demo",
            "--summary-file",
            str(summary),
            "--next-action",
            "Obtain a human decision.",
        )
        self.command("unblock", "demo", "--next-action", "Resume task-1.")
        self.assertEqual(self.state()["active_task"], "task-1")
        self.assertEqual(self.state()["retry"]["attempts"], 1)

    def test_retry_requires_active_implementation_task_and_failed_review(self) -> None:
        self.command("init", "demo")
        outside = self.repo / "review.md"
        outside.write_text("Review outcome: CHANGES REQUIRED\n", encoding="utf-8")
        self.command(
            "retry", "demo", "--task", "task-1", "--evidence-file", str(outside),
            success=False,
        )
        self.command("set-task", "demo", "task-1", success=False)
        self.command("transition", "demo", "planning")
        self.command("set-gate", "demo", "g1", "passed", "--evidence", "spec validated")
        self.command("set-gate", "demo", "g2", "passed", "--evidence", "human approved")
        self.command("transition", "demo", "implementation_ready")
        self.command("transition", "demo", "implementation")
        self.command("set-task", "demo", "task-1")
        review = self.review_file("task-1", "Spec compliance: PASS\nTask quality: APPROVED\n")
        self.command(
            "retry", "demo", "--task", "task-2", "--evidence-file", str(review),
            success=False,
        )
        self.command(
            "retry", "demo", "--task", "task-1", "--evidence-file", str(outside),
            success=False,
        )
        self.command(
            "retry", "demo", "--task", "task-1", "--evidence-file", str(review),
            success=False,
        )
        failed = self.review_file("task-1", "Review outcome: CHANGES REQUIRED\n")
        self.command(
            "retry", "demo", "--task", "task-1", "--evidence-file", str(failed)
        )

    def test_complete_task_enforces_evidence_and_resets(self) -> None:
        self.initialize_to_implementation()
        self.command("set-task", "demo", "task-1")
        outside = self.repo / "review.md"
        outside.write_text("Spec compliance: PASS\nTask quality: APPROVED\n", encoding="utf-8")
        self.command(
            "complete-task", "demo", "--task", "task-2", "--evidence-file", str(outside),
            success=False,
        )
        self.command(
            "complete-task", "demo", "--task", "task-1", "--evidence-file", str(outside),
            success=False,
        )
        empty = self.review_file("task-1", "")
        self.command(
            "complete-task", "demo", "--task", "task-1", "--evidence-file", str(empty),
            success=False,
        )
        failed = self.review_file("task-1", "Review outcome: CHANGES REQUIRED\n")
        self.command(
            "complete-task", "demo", "--task", "task-1", "--evidence-file", str(failed),
            success=False,
        )
        passed = self.review_file("task-1", "Spec compliance: PASS\nTask quality: APPROVED\n")
        missing = self.command(
            "complete-task", "demo", "--task", "task-1", "--evidence-file", str(passed),
            success=False,
        )
        self.assertIn("complete-task requires task commit", missing.stderr)
        self.commit_task_trailer("demo", "task-1")
        self.command(
            "complete-task", "demo", "--task", "task-1", "--evidence-file", str(passed)
        )
        self.assertIsNone(self.state()["active_task"])
        self.assertEqual(self.state()["retry"]["attempts"], 0)

    def test_complete_task_requires_exact_unique_clean_verdict_headers(self) -> None:
        self.initialize_to_implementation()
        self.command("set-task", "demo", "task-1")
        rejected = (
            "Prefix Spec compliance: PASS suffix\nTask quality: APPROVED\n",
            "Spec compliance: PASS\nSpec compliance: FAIL\nTask quality: APPROVED\n",
            "Spec compliance: PASS\nTask quality: APPROVED\nTask quality: APPROVED\n",
            "Spec compliance: PASS\nTask quality: CHANGES REQUIRED\n",
            "Spec compliance: PASS\nTask quality: APPROVED\nReview outcome: FAILED\n",
            "Spec compliance: PASS\nTask quality: APPROVED\nCritical blockers: 1\n",
            "Spec compliance: PASS\nTask quality: APPROVED\nImportant blockers: unresolved\n",
            "Spec compliance: PASS\nTask quality: APPROVED\nCritical: unresolved finding\n",
            "Spec compliance: PASS\nTask quality: APPROVED\nImportant finding: unresolved\n",
        )
        for index, content in enumerate(rejected):
            with self.subTest(content=content):
                if self.state()["active_task"] is None:
                    self.command("set-task", "demo", "task-1")
                review = self.review_file("task-1", content)
                result = self.command(
                    "complete-task", "demo", "--task", "task-1",
                    "--evidence-file", str(review), success=False,
                )
                self.assertIn("review evidence", result.stderr)
                self.assertEqual(self.state()["active_task"], "task-1")

    def test_passed_gate_rejects_empty_evidence(self) -> None:
        self.command("init", "demo")
        for evidence in ("", " \t "):
            with self.subTest(evidence=evidence):
                result = self.command(
                    "set-gate", "demo", "g1", "passed", "--evidence", evidence,
                    success=False,
                )
                self.assertIn("evidence", result.stderr)

    def test_canonical_task_id_is_the_tasks_md_number(self) -> None:
        self.assertEqual(
            SDD_STATE.canonical_task_ids([
                {"description": "1.1 Add package", "sourcePath": "tasks.md", "line": 1},
                {"description": "2.2 Move modules", "sourcePath": "tasks.md", "line": 4},
            ]),
            ["1.1", "2.2"],
        )
        with self.assertRaisesRegex(SDD_STATE.StateError, "1.1"):
            SDD_STATE.canonical_task_ids([
                {"description": "1.1 First", "sourcePath": "tasks.md", "line": 1},
                {"description": "1.1 Second", "sourcePath": "tasks.md", "line": 2},
            ])
        with self.assertRaisesRegex(SDD_STATE.StateError, "tasks.md number"):
            SDD_STATE.canonical_task_ids([
                {"description": "Add package", "sourcePath": "tasks.md", "line": 1},
            ])

    def test_g3_rejects_missing_task_commit_trailer(self) -> None:
        self.initialize_to_implementation()
        progress = self.gate_file(
            "progress.md",
            "## Task 1.1\n"
            "Completion: COMPLETE\n"
            "Spec compliance: PASS\n"
            "Task quality: APPROVED\n"
            "Evidence: tasks/1.1/report.md\n",
        )
        result = self.command(
            "set-gate", "demo", "g3", "passed", "--evidence", "clean ledger",
            "--evidence-file", str(progress), success=False,
        )
        self.assertIn("task-commit validation failed", result.stderr)

    def test_g3_requires_real_complete_openspec_and_clean_progress_ledger(self) -> None:
        self.initialize_to_implementation()
        progress = self.gate_file(
            "progress.md",
            "## Task 1.1\n"
            "Completion: COMPLETE\n"
            "Spec compliance: PASS\n"
            "Task quality: APPROVED\n"
            "Evidence: tasks/1.1/report.md\n",
        )
        self.commit_task_trailer("demo", "1.1")
        complete = {
            "changes": [{
                "name": "demo", "status": "complete",
                "completedTasks": 1, "totalTasks": 1,
            }]
        }
        instructions = {
            "tasks": [{
                "id": "1.1", "description": "1.1 Create file", "status": "complete",
                "sourcePath": "openspec/changes/demo/tasks.md", "line": 3,
            }]
        }
        responses = [
            subprocess.CompletedProcess([], 0, "2.2.0\n", ""),
            subprocess.CompletedProcess([], 0, json.dumps(complete), ""),
            subprocess.CompletedProcess([], 0, json.dumps(instructions), ""),
        ]
        args = SDD_STATE.argparse.Namespace(
            change="demo", gate="g3", status="passed",
            evidence="clean ledger", evidence_file=str(progress),
        )
        with (
            mock.patch.object(SDD_STATE, "run_openspec", side_effect=responses),
            mock.patch.object(SDD_STATE, "require_task_commit_trailers"),
        ):
            SDD_STATE.command_set_gate(args, self.repo)
        self.assertEqual(self.state()["gates"]["g3"]["status"], "passed")

        progress.write_text(
            "## Task 001-wrong\nCompletion: COMPLETE\n"
            "Spec compliance: PASS\nTask quality: APPROVED\nEvidence: report.md\n",
            encoding="utf-8",
        )
        responses = [
            subprocess.CompletedProcess([], 0, "2.2.0\n", ""),
            subprocess.CompletedProcess([], 0, json.dumps(complete), ""),
            subprocess.CompletedProcess([], 0, json.dumps(instructions), ""),
        ]
        with (
            mock.patch.object(SDD_STATE, "run_openspec", side_effect=responses),
            mock.patch.object(SDD_STATE, "require_task_commit_trailers"),
            self.assertRaisesRegex(SDD_STATE.StateError, "ledger"),
        ):
            SDD_STATE.command_set_gate(args, self.repo)

    def test_g3_rejects_non_openspec_2_2_cli(self) -> None:
        self.initialize_to_implementation()
        progress = self.gate_file("progress.md", "non-empty\n")
        args = SDD_STATE.argparse.Namespace(
            change="demo", gate="g3", status="passed",
            evidence="clean ledger", evidence_file=str(progress),
        )
        response = subprocess.CompletedProcess([], 0, "3.0.0\n", "")
        with (
            mock.patch.object(SDD_STATE, "run_openspec", return_value=response),
            self.assertRaisesRegex(SDD_STATE.StateError, "2.2"),
        ):
            SDD_STATE.command_set_gate(args, self.repo)

    def test_g4_requires_exact_final_review_and_verification_evidence(self) -> None:
        self.initialize_to_implementation()
        self.pass_g3()
        self.command("transition", "demo", "verification")
        final_review = self.gate_file(
            "final-review.md",
            "Spec compliance: PASS\n"
            "Task quality: APPROVED\n"
            "Critical blockers: 0\n"
            "Important blockers: 0\n"
            "Verification: PASS\n"
            "Verification evidence: full quality command exited 0\n",
        )
        args = SDD_STATE.argparse.Namespace(
            change="demo", gate="g4", status="passed",
            evidence="whole branch approved", evidence_file=str(final_review),
        )
        SDD_STATE.command_set_gate(args, self.repo)
        self.assertEqual(self.state()["gates"]["g4"]["status"], "passed")
        final_review.write_text(
            "Spec compliance: PASS\nTask quality: APPROVED\n"
            "Critical blockers: 0\nImportant blockers: 1\n"
            "Verification: PASS\nVerification evidence: tests\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(SDD_STATE.StateError, "final-review"):
            SDD_STATE.command_set_gate(args, self.repo)

    def test_g3_and_g4_pass_guards(self) -> None:
        self.initialize_to_implementation()
        self.command("set-task", "demo", "task-1")
        self.command(
            "set-gate", "demo", "g3", "passed", "--evidence", "reviewed", success=False
        )
        self.command("block", "demo", "decision required")
        self.command(
            "set-gate", "demo", "g3", "passed", "--evidence", "reviewed", success=False
        )
        self.command("unblock", "demo", "--next-action", "Resume.")
        review = self.review_file("task-1", "Spec compliance: PASS\nTask quality: APPROVED\n")
        self.commit_task_trailer("demo", "task-1")
        self.command(
            "complete-task", "demo", "--task", "task-1", "--evidence-file", str(review)
        )
        self.pass_g3("reviewed")
        self.command("transition", "demo", "verification")
        self.command("set-task", "demo", "final-review")
        self.command(
            "set-gate", "demo", "g4", "passed", "--evidence", "reviewed", success=False
        )
        state = self.state()
        state["gates"]["g4"]["status"] = "passed"
        self.state_path().write_text(json.dumps(state), encoding="utf-8")
        self.command("transition", "demo", "pr_open", success=False)
        review = self.review_file(
            "final-review", "Spec compliance: PASS\nTask quality: APPROVED\n"
        )
        self.commit_task_trailer("demo", "final-review")
        self.command(
            "complete-task", "demo", "--task", "final-review", "--evidence-file", str(review)
        )
        self.pass_g4("reviewed")
        self.command("transition", "demo", "pr_open")

    def test_g3_and_g4_pass_only_in_their_bound_stages(self) -> None:
        self.command("init", "demo")
        g3 = self.command(
            "set-gate", "demo", "g3", "passed", "--evidence", "reviewed",
            success=False,
        )
        self.assertIn("G3 can pass only in implementation stage", g3.stderr)

        self.command("transition", "demo", "planning")
        self.command("set-gate", "demo", "g1", "passed", "--evidence", "validated")
        self.command("set-gate", "demo", "g2", "passed", "--evidence", "approved")
        self.command("transition", "demo", "implementation_ready")
        self.command("transition", "demo", "implementation")
        g4 = self.command(
            "set-gate", "demo", "g4", "passed", "--evidence", "reviewed",
            success=False,
        )
        self.assertIn("G4 can pass only in verification stage", g4.stderr)

    def test_g4_pass_rejects_blocked_state(self) -> None:
        self.initialize_to_implementation()
        self.pass_g3("reviewed")
        self.command("transition", "demo", "verification")
        self.command("block", "demo", "decision required")
        self.command(
            "set-gate", "demo", "g4", "passed", "--evidence", "reviewed", success=False
        )

    def test_verification_task_invalidates_g4_until_fresh_final_review(self) -> None:
        self.initialize_to_implementation()
        self.pass_g3()
        self.command("transition", "demo", "verification")
        self.pass_g4()
        passed_at = self.state()["gates"]["g4"]["updated_at"]

        self.command("set-task", "demo", "verification-finding")
        invalidated = self.state()["gates"]["g4"]
        self.assertEqual(invalidated["status"], "pending")
        self.assertIsNone(invalidated["evidence_file"])
        self.assertIn("verification task", invalidated["evidence"])
        self.assertIn("verification-finding", invalidated["evidence"])
        self.assertNotEqual(invalidated["updated_at"], passed_at)
        self.command("transition", "demo", "pr_open", success=False)

        review = self.review_file(
            "verification-finding", "Spec compliance: PASS\nTask quality: APPROVED\n"
        )
        self.commit_task_trailer("demo", "verification-finding")
        self.command(
            "complete-task", "demo", "--task", "verification-finding",
            "--evidence-file", str(review),
        )
        self.command("transition", "demo", "pr_open", success=False)
        self.pass_g4("fresh review after finding")
        self.command("transition", "demo", "pr_open")

    def test_verification_to_implementation_invalidates_g3_and_g4(self) -> None:
        self.initialize_to_implementation()
        self.pass_g3()
        self.command("transition", "demo", "verification")
        self.pass_g4()

        self.command("transition", "demo", "implementation")

        for gate_name in ("g3", "g4"):
            gate = self.state()["gates"][gate_name]
            self.assertEqual(gate["status"], "pending")
            self.assertIsNone(gate["evidence_file"])
            self.assertIn("verification -> implementation", gate["evidence"])

    def test_implementation_task_invalidates_g3_and_g4(self) -> None:
        self.initialize_to_implementation()
        self.pass_g3()

        self.command("set-task", "demo", "implementation-fix")

        for gate_name in ("g3", "g4"):
            gate = self.state()["gates"][gate_name]
            self.assertEqual(gate["status"], "pending")
            self.assertIsNone(gate["evidence_file"])
            self.assertIn("implementation task", gate["evidence"])
            self.assertIn("implementation-fix", gate["evidence"])

    def test_pr_transition_reports_each_failed_precondition(self) -> None:
        self.initialize_to_implementation()
        self.pass_g3("reviewed")
        self.command("transition", "demo", "verification")
        missing_g4 = self.command("transition", "demo", "pr_open", success=False)
        self.assertIn("G4 must pass before pr_open", missing_g4.stderr)

        self.pass_g4("reviewed")
        self.command("set-task", "demo", "verification-finding")
        state = self.state()
        state["gates"]["g4"]["status"] = "passed"
        self.state_path().write_text(json.dumps(state), encoding="utf-8")
        active_task = self.command("transition", "demo", "pr_open", success=False)
        self.assertIn("active_task must be empty before pr_open", active_task.stderr)

        review = self.review_file(
            "verification-finding", "Spec compliance: PASS\nTask quality: APPROVED\n"
        )
        self.commit_task_trailer("demo", "verification-finding")
        self.command(
            "complete-task", "demo", "--task", "verification-finding", "--evidence-file", str(review)
        )
        self.command("block", "demo", "manual verification hold")
        blocked = self.command("transition", "demo", "pr_open", success=False)
        self.assertIn("state is blocked before pr_open", blocked.stderr)

    def test_loads_legacy_retry_state(self) -> None:
        self.command("init", "demo")
        state = self.state()
        state["retry"].pop("task")
        self.state_path().write_text(json.dumps(state), encoding="utf-8")
        self.command("show", "demo")

    def test_prepare_handoff_writes_complete_markdown_and_updates_state(self) -> None:
        self.initialize_to_implementation()
        self.command("set-task", "demo", "task-2")
        self.command("block", "demo", "waiting for decision")
        summary = self.handoff_summary_file(
            done="Implemented parser.",
            open_questions="waiting for decision",
            artifact_pointers="- openspec/changes/demo/tasks.md",
            suggested_skills="- openspec-superpowers-sdd",
        )
        self.command(
            "prepare-handoff",
            "demo",
            "--summary-file",
            str(summary),
            "--next-action",
            "Resolve decision.",
        )
        handoffs = list((self.repo / ".sdd" / "demo" / "handoffs").glob("*.md"))
        self.assertEqual(len(handoffs), 1)
        content = handoffs[0].read_text(encoding="utf-8")
        for text in (
            "Non-authoritative",
            "Implemented parser.",
            "## Suggested skills",
            "openspec-superpowers-sdd",
            "task-2",
            "waiting for decision",
            "Resolve decision.",
        ):
            self.assertIn(text, content)
        self.assertEqual(self.state()["next_action"], "Resolve decision.")

    def test_prepare_handoff_rejects_missing_or_empty_sections(self) -> None:
        self.command("init", "demo")
        missing = self.repo / "bad-summary.md"
        missing.write_text("## Done\nOnly one section.\n", encoding="utf-8")
        result = self.command(
            "prepare-handoff",
            "demo",
            "--summary-file",
            str(missing),
            "--next-action",
            "Fix summary.",
            success=False,
        )
        self.assertIn("handoff summary sections must be exactly", result.stderr)

        empty = self.repo / "empty-section.md"
        empty.write_text(
            (
                "## Done\nDone.\n\n"
                "## In progress\nNone.\n\n"
                "## Findings\n\n"
                "## Open questions\nNone.\n\n"
                "## Do not redo\nNone.\n\n"
                "## Artifact pointers\n- path\n\n"
                "## Suggested skills\n- skill\n"
            ),
            encoding="utf-8",
        )
        empty_result = self.command(
            "prepare-handoff",
            "demo",
            "--summary-file",
            str(empty),
            "--next-action",
            "Fix summary.",
            success=False,
        )
        self.assertIn("handoff summary section empty: ## Findings", empty_result.stderr)

    def test_prepare_handoff_rolls_back_when_state_write_fails(self) -> None:
        self.command("init", "demo")
        original_state = self.state_path().read_text(encoding="utf-8")
        real_atomic_write = SDD_STATE.atomic_write
        summary = self.handoff_summary_file(done="Completed work.")

        def fail_state_write(path: Path, text: str) -> None:
            if path == self.state_path():
                raise OSError("injected state write failure")
            real_atomic_write(path, text)

        args = SDD_STATE.argparse.Namespace(
            change="demo",
            summary_file=str(summary),
            next_action="Resume work.",
        )
        with (
            mock.patch.object(SDD_STATE, "atomic_write", side_effect=fail_state_write),
            self.assertRaisesRegex(
                SDD_STATE.StateError, "handoff preparation failed"
            ),
        ):
            SDD_STATE.command_prepare_handoff(args, self.repo)
        self.assertEqual(self.state_path().read_text(encoding="utf-8"), original_state)
        self.assertFalse((self.repo / ".sdd" / "demo" / "handoffs").exists())

    def test_malformed_state_returns_concise_domain_error(self) -> None:
        self.command("init", "demo")
        self.state_path().write_text('{"version": 1, "change_id": "demo"}', encoding="utf-8")
        result = self.command("show", "demo", success=False)
        self.assertIn("invalid state", result.stderr)
        self.assertNotIn("traceback", result.stderr.lower())

    def test_atomic_write_oserror_is_concise_at_cli_boundary(self) -> None:
        stderr = io.StringIO()
        with (
            mock.patch.object(SDD_STATE, "repo_root", return_value=self.repo),
            mock.patch.object(SDD_STATE, "require_ignored"),
            mock.patch.object(SDD_STATE, "atomic_write", side_effect=OSError("injected")),
            mock.patch.object(sys, "argv", ["sdd_state.py", "init", "demo"]),
            redirect_stderr(stderr),
        ):
            self.assertEqual(SDD_STATE.main(), 1)
        self.assertIn("filesystem operation failed", stderr.getvalue())
        self.assertNotIn("traceback", stderr.getvalue().lower())

    def test_archive_transition_requires_merged_feature_and_archive_evidence(self) -> None:
        self.initialize_to_implementation()
        self.pass_g3()
        self.command("transition", "demo", "verification")
        self.pass_g4()
        self.command("transition", "demo", "pr_open")
        missing_pr = self.command("transition", "demo", "awaiting_archive", success=False)
        self.assertIn("feature pull request URL is required", missing_pr.stderr)
        self.command(
            "set-pr", "demo", "--url", "https://example.test/pr/1", "--head-sha", "abc"
        )
        self.command("transition", "demo", "awaiting_archive")
        self.write_openspec_change(["# Tasks", "", "- [x] 1.1 Done"])
        (self.repo / "openspec" / "changes" / "demo" / "proposal.md").write_text(
            "# Proposal\n", encoding="utf-8"
        )
        self.prepare_git_remote()
        self.write_github(feature_merged=False)
        not_merged = self.command("archive", "demo", success=False)
        self.assertIn("pull request is not merged", not_merged.stderr)
        self.assertEqual(self.state()["stage"], "awaiting_archive")
        self.assertFalse((self.repo / "openspec" / "changes" / "archive").exists())
        self.write_github()
        prepared = self.command("archive", "demo")
        self.assertIn("archived demo", prepared.stdout)
        self.assertNotIn("pull request", prepared.stdout.lower())
        self.assertFalse(self.state_path().parent.exists())
        self.assertFalse((self.repo / ".sdd" / "demo.cleanup-tombstone").exists())
        self.assertNotIn("openspec/archive-demo-", self.remote_heads())
        self.assertTrue(
            (self.repo / "openspec" / "changes" / "archive" / "2026-11-30-demo" / "tasks.md").is_file()
        )

    def test_pr_feedback_requires_reentry_and_fresh_gates(self) -> None:
        self.initialize_to_implementation()
        self.pass_g3()
        self.command("transition", "demo", "verification")
        self.pass_g4()
        self.command("transition", "demo", "pr_open")
        self.command(
            "set-pr", "demo", "--url", "https://example.test/pr/1",
            "--head-sha", "abc",
        )

        direct = self.command("set-task", "demo", "pr-feedback", success=False)
        self.assertIn(
            "task action requires implementation or verification stage",
            direct.stderr,
        )

        self.command("transition", "demo", "implementation")
        state = self.state()
        self.assertEqual(
            state["pull_request"],
            {
                "url": "https://example.test/pr/1",
                "head_sha": "abc",
                "merged_sha": None,
                "checks_green": False,
            },
        )
        for gate_name in ("g3", "g4"):
            self.assertEqual(state["gates"][gate_name]["status"], "pending")
            self.assertIn("pr_open -> implementation", state["gates"][gate_name]["evidence"])

        self.command("set-task", "demo", "pr-feedback")
        review = self.review_file(
            "pr-feedback", "Spec compliance: PASS\nTask quality: APPROVED\n"
        )
        self.commit_task_trailer("demo", "pr-feedback")
        self.command(
            "complete-task", "demo", "--task", "pr-feedback",
            "--evidence-file", str(review),
        )
        self.command("transition", "demo", "verification", success=False)
        self.pass_g3("fresh review after PR feedback")
        self.command("transition", "demo", "verification")
        self.command("transition", "demo", "pr_open", success=False)
        self.pass_g4("fresh final review after PR feedback")
        self.command("transition", "demo", "pr_open")
        self.assertEqual(self.state()["pull_request"]["url"], "https://example.test/pr/1")

    def test_awaiting_archive_rejects_unresolved_feedback_state(self) -> None:
        self.initialize_to_implementation()
        self.pass_g3()
        self.command("transition", "demo", "verification")
        self.pass_g4()
        self.command("transition", "demo", "pr_open")
        self.command(
            "set-pr", "demo", "--url", "https://example.test/pr/1",
            "--head-sha", "abc", "--merged-sha", "def", "--checks-green",
        )
        clean = self.state()

        cases = (
            ("active task", {"active_task": "pr-feedback"}, "active_task must be empty"),
            ("blocked", {"status": "blocked"}, "state is blocked"),
            (
                "stale G4",
                {"gates": {**clean["gates"], "g4": {
                    **clean["gates"]["g4"], "status": "pending",
                }}},
                "fresh G4 must pass",
            ),
        )
        for name, changes, expected in cases:
            with self.subTest(name=name):
                state = json.loads(json.dumps(clean))
                state.update(changes)
                self.state_path().write_text(json.dumps(state), encoding="utf-8")
                result = self.command(
                    "transition", "demo", "awaiting_archive", success=False
                )
                self.assertIn(expected, result.stderr)

        self.state_path().write_text(json.dumps(clean), encoding="utf-8")
        self.command("transition", "demo", "awaiting_archive")

    def test_cleanup_requires_matching_shas_and_is_idempotent(self) -> None:
        self.archive_state()
        prepared = self.command("archive", "demo")
        self.assertIn("archived demo", prepared.stdout)
        self.assertNotIn("pull request", prepared.stdout.lower())
        self.assertFalse(self.state_path().parent.exists())
        self.assertNotIn("openspec/archive-demo-", self.remote_heads())
        self.command("archive", "demo")

    def test_cleanup_recovers_after_rmtree_failure(self) -> None:
        self.archive_state()
        args = SDD_STATE.argparse.Namespace(change="demo")
        with (
            mock.patch.object(SDD_STATE, "github_pull_request", return_value="def"),
            mock.patch.object(
                SDD_STATE, "prepare_archive",
                return_value={
                    "base": "main",
                    "branch": "openspec/archive-demo-def",
                    "commit": "abc",
                },
            ),
            mock.patch("shutil.rmtree", side_effect=OSError("injected delete failure")),
            self.assertRaisesRegex(SDD_STATE.StateError, "cleanup deletion failed"),
        ):
            SDD_STATE.command_archive(args, self.repo)
        tombstone = self.repo / ".sdd" / "demo.cleanup-tombstone"
        self.assertFalse(self.state_path().parent.exists())
        self.assertTrue(tombstone.exists())
        recorded = json.loads(
            (tombstone / "workflow-state.yaml").read_text(encoding="utf-8")
        )
        self.assertEqual(recorded["stage"], "awaiting_archive")
        self.assertIsNone(recorded["archive"]["pr_url"])
        self.assertEqual(recorded["archive"]["status"], "pending")
        self.command("archive", "demo")
        self.assertFalse(tombstone.exists())


if __name__ == "__main__":
    unittest.main()
