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
ARCHIVE_SCRIPT = SCRIPT.with_name("openspec_archive.py")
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
        (self.repo / ".gitignore").write_text(
            ".sdd/\nbin/\n.gh-pr-views.json\n", encoding="utf-8"
        )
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
        self.git("add", ".gitignore")
        self.git("commit", "-qm", "repository base")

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
            "Verification: PASS\nVerification evidence: tests passed\n"
            "Scenario coverage: COMPLETE\n",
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

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=self.repo, text=True, capture_output=True,
            check=True, env=self.environment,
        ).stdout.strip()

    def archive_state(self) -> None:
        self.write_openspec_change(["# Tasks", "", "- [x] 1.1 Done"])
        (self.repo / "openspec" / "changes" / "demo" / "proposal.md").write_text(
            "# Proposal\n", encoding="utf-8"
        )
        self.git("add", "openspec")
        self.git("commit", "-qm", "init")
        self.initialize_to_implementation()
        self.pass_g3()
        self.command("transition", "demo", "verification")
        self.pass_g4()
        self.write_github(feature_merged=False)

    def archive_and_open_pr(self) -> None:
        if not (self.repo / "openspec" / "changes" / "demo").is_dir():
            self.write_openspec_change(["# Tasks", "", "- [x] 1.1 Done"])
            self.git("add", "openspec")
            self.git("commit", "-qm", "change artifacts")
        self.command("archive", "demo")
        self.command("transition", "demo", "pr_open")

    def unarchive(self, *, success: bool = True) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            [sys.executable, str(ARCHIVE_SCRIPT), "unarchive", "demo"],
            cwd=self.repo, text=True, capture_output=True,
            env=self.environment, check=False,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
        return result

    def write_github(self, *, feature_merged: bool = True) -> None:
        def view(oid: str, merged: bool) -> dict:
            if not merged:
                return {"state": "OPEN", "mergedAt": None, "mergeCommit": None}
            return {
                "state": "MERGED",
                "mergedAt": "2026-11-30T00:00:00Z",
                "mergeCommit": {"oid": oid},
            }

        (self.repo / ".gh-pr-views.json").write_text(
            json.dumps({"https://example.test/pr/1": view("def", feature_merged)}),
            encoding="utf-8",
        )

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

    def test_intermediate_subtask_skips_trailer_until_section_commit(self) -> None:
        self.initialize_to_implementation()
        self.write_openspec_change([
            "# Tasks",
            "",
            "## 1. Section",
            "",
            "- [x] 1.1 First",
            "- [ ] 1.2 Second",
        ])
        self.command("set-task", "demo", "1.1")
        review = self.review_file(
            "1.1", "Spec compliance: PASS\nTask quality: APPROVED\n"
        )
        self.command(
            "complete-task", "demo", "--task", "1.1", "--evidence-file", str(review)
        )
        self.assertNotIn("OpenSpec-Task: demo#1.1", self.git("log", "--format=%B"))
        self.write_openspec_change([
            "# Tasks",
            "",
            "## 1. Section",
            "",
            "- [x] 1.1 First",
            "- [x] 1.2 Second",
        ])
        self.command("set-task", "demo", "1.2")
        closing = self.review_file(
            "1.2", "Spec compliance: PASS\nTask quality: APPROVED\n"
        )
        missing = self.command(
            "complete-task", "demo", "--task", "1.2",
            "--evidence-file", str(closing), success=False,
        )
        self.assertIn("complete-task requires task commit", missing.stderr)
        path = self.repo / "section.txt"
        path.write_text("section\n", encoding="utf-8")
        self.git("add", "section.txt")
        self.git(
            "commit", "-qm",
            "1. Section\n\nOpenSpec-Task: demo#1.1\nOpenSpec-Task: demo#1.2",
        )
        self.command(
            "complete-task", "demo", "--task", "1.2", "--evidence-file", str(closing)
        )
        (self.repo / "bin" / "openspec").write_text(
            "#!/usr/bin/env python3\n"
            "import json, sys\n"
            "if sys.argv[1:] == ['--version']:\n"
            " print('2.2.0')\n"
            "elif sys.argv[1:3] == ['list', '--json']:\n"
            " print(json.dumps({'changes':[{'name':'demo','status':'complete',"
            "'completedTasks':2,'totalTasks':2}]}))\n"
            "elif sys.argv[1:3] == ['instructions', 'apply']:\n"
            " print(json.dumps({'tasks':["
            "{'id':'1','description':'1.1 First','done':True,"
            "'sourcePath':'openspec/changes/demo/tasks.md','line':5},"
            "{'id':'2','description':'1.2 Second','done':True,"
            "'sourcePath':'openspec/changes/demo/tasks.md','line':6}"
            "]}))\n"
            "else: sys.exit(0)\n",
            encoding="utf-8",
        )
        progress = self.gate_file(
            "progress.md",
            "## Task 1.1\nCompletion: COMPLETE\n"
            "Spec compliance: PASS\nTask quality: APPROVED\n"
            "Evidence: tasks/1.1/review.md\n\n"
            "## Task 1.2\nCompletion: COMPLETE\n"
            "Spec compliance: PASS\nTask quality: APPROVED\n"
            "Evidence: tasks/1.2/review.md\n",
        )
        self.command(
            "set-gate", "demo", "g3", "passed", "--evidence", "section committed",
            "--evidence-file", str(progress),
        )
        self.assertEqual(self.state()["gates"]["g3"]["status"], "passed")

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
            "Verification evidence: full quality command exited 0\n"
            "Scenario coverage: COMPLETE\n",
        )
        args = SDD_STATE.argparse.Namespace(
            change="demo", gate="g4", status="passed",
            evidence="whole branch approved", evidence_file=str(final_review),
        )
        SDD_STATE.command_set_gate(args, self.repo)
        g4 = self.state()["gates"]["g4"]
        self.assertEqual(g4["status"], "passed")
        self.assertEqual(g4["head_sha"], self.git("rev-parse", "HEAD"))
        important_blocker = (
            "Spec compliance: PASS\nTask quality: APPROVED\n"
            "Critical blockers: 0\nImportant blockers: 1\n"
            "Verification: PASS\nVerification evidence: tests\n"
            "Scenario coverage: COMPLETE\n"
        )
        missing_coverage = (
            "Spec compliance: PASS\nTask quality: APPROVED\n"
            "Critical blockers: 0\nImportant blockers: 0\n"
            "Verification: PASS\nVerification evidence: tests\n"
        )
        for content in (important_blocker, missing_coverage):
            final_review.write_text(content, encoding="utf-8")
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
        self.command("archive", "demo", success=False)
        review = self.review_file(
            "final-review", "Spec compliance: PASS\nTask quality: APPROVED\n"
        )
        self.commit_task_trailer("demo", "final-review")
        self.command(
            "complete-task", "demo", "--task", "final-review", "--evidence-file", str(review)
        )
        self.pass_g4("reviewed")
        self.archive_and_open_pr()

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
        self.command("archive", "demo", success=False)

        review = self.review_file(
            "verification-finding", "Spec compliance: PASS\nTask quality: APPROVED\n"
        )
        self.commit_task_trailer("demo", "verification-finding")
        self.command(
            "complete-task", "demo", "--task", "verification-finding",
            "--evidence-file", str(review),
        )
        self.command("archive", "demo", success=False)
        self.pass_g4("fresh review after finding")
        self.archive_and_open_pr()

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

    def test_archive_reports_each_failed_precondition(self) -> None:
        self.initialize_to_implementation()
        self.pass_g3("reviewed")
        self.command("transition", "demo", "verification")
        missing_g4 = self.command("archive", "demo", success=False)
        self.assertIn("fresh G4", missing_g4.stderr)

        self.pass_g4("reviewed")
        self.command("set-task", "demo", "verification-finding")
        state = self.state()
        state["gates"]["g4"]["status"] = "passed"
        self.state_path().write_text(json.dumps(state), encoding="utf-8")
        active_task = self.command("archive", "demo", success=False)
        self.assertIn("idle active change", active_task.stderr)

        review = self.review_file(
            "verification-finding", "Spec compliance: PASS\nTask quality: APPROVED\n"
        )
        self.commit_task_trailer("demo", "verification-finding")
        self.command(
            "complete-task", "demo", "--task", "verification-finding", "--evidence-file", str(review)
        )
        self.command("block", "demo", "manual verification hold")
        blocked = self.command("archive", "demo", success=False)
        self.assertIn("idle active change", blocked.stderr)

    def test_pr_open_requires_archived_change(self) -> None:
        # openspec: sdd-flow-simplify 4.2
        self.archive_state()
        early = self.command("transition", "demo", "pr_open", success=False)
        self.assertIn("illegal transition: verification -> pr_open", early.stderr)
        self.command("archive", "demo")
        self.write_openspec_change(["# Tasks", "", "- [x] 1.1 Done"])
        restored = self.command("transition", "demo", "pr_open", success=False)
        self.assertIn("must be archived", restored.stderr)
        self.git("clean", "-fdq", "openspec/changes/demo")
        self.command("transition", "demo", "pr_open")
        self.assertEqual(self.state()["stage"], "pr_open")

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

    def test_pr_feedback_requires_reentry_and_fresh_gates(self) -> None:
        self.initialize_to_implementation()
        self.pass_g3()
        self.command("transition", "demo", "verification")
        self.pass_g4()
        self.archive_and_open_pr()
        self.command(
            "set-pr", "demo", "--url", "https://example.test/pr/1",
            "--head-sha", "abc",
        )

        direct = self.command("set-task", "demo", "pr-feedback", success=False)
        self.assertIn(
            "task action requires implementation or verification stage",
            direct.stderr,
        )

        archived = self.command("transition", "demo", "implementation", success=False)
        self.assertIn("openspec_archive.py unarchive demo", archived.stderr)
        self.unarchive()
        self.command("transition", "demo", "implementation")
        state = self.state()
        self.assertEqual(
            state["pull_request"],
            {"url": "https://example.test/pr/1", "head_sha": "abc"},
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
        self.command("archive", "demo", success=False)
        self.pass_g4("fresh final review after PR feedback")
        self.archive_and_open_pr()
        self.assertEqual(self.state()["pull_request"]["url"], "https://example.test/pr/1")

    def test_archive_commits_on_feature_branch_after_g4(self) -> None:
        # openspec: sdd-flow-simplify 1.1
        self.archive_state()
        branch = self.git("branch", "--show-current")
        archived = self.command("archive", "demo")
        self.assertIn("archived demo", archived.stdout)
        self.assertEqual(self.git("branch", "--show-current"), branch)
        message = self.git("log", "-1", "--format=%B")
        self.assertIn("OpenSpec-Change: demo", message)
        self.assertNotIn("Feature-Merge-SHA", message)
        self.assertFalse((self.repo / "openspec" / "changes" / "demo").exists())
        self.assertTrue(
            (self.repo / "openspec" / "changes" / "archive" / "2026-11-30-demo" / "tasks.md").is_file()
        )
        self.assertEqual(self.state()["stage"], "archived")
        self.command("archive", "demo", success=False)

    def test_archive_rejects_files_outside_openspec_changed_after_g4(self) -> None:
        # openspec: sdd-flow-simplify 1.1
        self.archive_state()
        (self.repo / "untracked.py").write_text("x = 1\n", encoding="utf-8")
        untracked = self.command("archive", "demo", success=False)
        self.assertIn("untracked.py", untracked.stderr)
        self.git("add", "untracked.py")
        self.git("commit", "-qm", "late code")
        committed = self.command("archive", "demo", success=False)
        self.assertIn("files outside openspec/ changed since G4", committed.stderr)
        self.assertEqual(self.state()["stage"], "verification")
        self.assertTrue((self.repo / "openspec" / "changes" / "demo").is_dir())

    def test_archive_rejects_dirty_patterns_and_omits_committed_ones(self) -> None:
        self.archive_state()
        proposal = self.repo / "openspec" / "changes" / "demo" / "proposal.md"
        proposal.write_text("# Proposal\n\nClarified.\n", encoding="utf-8")
        patterns = self.repo / "openspec" / "project-patterns.md"
        patterns.write_text("# Project patterns\n\n- New rule.\n", encoding="utf-8")
        dirty = self.command("archive", "demo", success=False)
        self.assertIn("uncommitted openspec/project-patterns.md", dirty.stderr)
        self.assertEqual(self.state()["stage"], "verification")
        self.assertTrue((self.repo / "openspec" / "changes" / "demo").is_dir())
        self.git("add", "openspec/project-patterns.md")
        self.git(
            "commit", "-qm",
            "chore(openspec): rollup demo\n\nOpenSpec-Change: demo",
        )
        self.command("archive", "demo")
        self.assertEqual(self.state()["stage"], "archived")
        files = self.git("show", "--name-only", "--format=", "HEAD").splitlines()
        self.assertNotIn("openspec/project-patterns.md", files)
        self.assertTrue(any(name.endswith("proposal.md") for name in files))
        self.assertIn("- New rule.", patterns.read_text(encoding="utf-8"))

    def test_archive_rejects_docs_patterns_file_after_g4(self) -> None:
        self.archive_state()
        patterns = self.repo / "docs" / "sdd" / "project-patterns.md"
        patterns.parent.mkdir(parents=True)
        patterns.write_text("# Project patterns\n\n- later\n", encoding="utf-8")
        rejected = self.command("archive", "demo", success=False)
        self.assertIn("files outside openspec/ changed since G4", rejected.stderr)
        self.assertIn("docs/sdd/project-patterns.md", rejected.stderr)
        self.assertEqual(self.state()["stage"], "verification")

    def test_archive_rejects_unready_state(self) -> None:
        # openspec: sdd-flow-simplify 1.1
        self.archive_state()
        clean = self.state()
        cases = (
            ("active task", {"active_task": "pr-feedback"}, "idle active change"),
            ("blocked", {"status": "blocked"}, "idle active change"),
            ("stale G4", {"gates": {**clean["gates"], "g4": {
                **clean["gates"]["g4"], "status": "pending", "head_sha": None,
            }}}, "fresh G4"),
            ("wrong stage", {"stage": "pr_open"}, "verification stage"),
        )
        for name, changes, expected in cases:
            with self.subTest(name=name):
                state = json.loads(json.dumps(clean))
                state.update(changes)
                self.state_path().write_text(json.dumps(state), encoding="utf-8")
                result = self.command("archive", "demo", success=False)
                self.assertIn(expected, result.stderr)
        self.assertTrue((self.repo / "openspec" / "changes" / "demo").is_dir())

    def test_cleanup_requires_merged_pr_and_is_idempotent(self) -> None:
        # openspec: sdd-flow-simplify 1.1
        self.archive_state()
        early = self.command("cleanup", "demo", success=False)
        self.assertIn("archived or pr_open stage", early.stderr)
        self.archive_and_open_pr()
        no_url = self.command("cleanup", "demo", success=False)
        self.assertIn("pull request URL is required", no_url.stderr)
        self.command(
            "set-pr", "demo", "--url", "https://example.test/pr/1", "--head-sha", "abc"
        )
        open_pr = self.command("cleanup", "demo", success=False)
        self.assertIn("pull request is not merged", open_pr.stderr)
        self.assertTrue(self.state_path().is_file())
        self.write_github(feature_merged=True)
        self.command("cleanup", "demo")
        self.assertFalse(self.state_path().parent.exists())
        self.command("cleanup", "demo")

    def test_cleanup_finishes_after_partial_delete(self) -> None:
        # openspec: sdd-flow-simplify 1.1
        self.command("init", "demo")
        self.state_path().unlink()
        (self.state_path().parent / "handoffs").mkdir()
        self.command("cleanup", "demo")
        self.assertFalse(self.state_path().parent.exists())

    def test_pr_feedback_after_archive_requires_revert(self) -> None:
        # openspec: sdd-flow-simplify 1.1
        self.archive_state()
        self.command("archive", "demo")
        blocked = self.command("transition", "demo", "implementation", success=False)
        self.assertIn("openspec_archive.py unarchive demo", blocked.stderr)
        self.unarchive()
        self.unarchive(success=False)
        self.command("transition", "demo", "implementation")
        state = self.state()
        self.assertEqual(state["stage"], "implementation")
        for gate_name in ("g3", "g4"):
            self.assertEqual(state["gates"][gate_name]["status"], "pending")
            self.assertIsNone(state["gates"][gate_name]["head_sha"])

    def test_migrates_state_from_older_utility(self) -> None:
        # openspec: sdd-flow-simplify 1.1
        self.command("init", "demo")
        state = self.state()
        state["stage"] = "awaiting_archive"
        state["archive"] = {
            "pr_url": None, "head_sha": None, "merged_sha": None, "status": "pending",
        }
        state["pull_request"].update({"merged_sha": None, "checks_green": False})
        for gate in state["gates"].values():
            gate.pop("head_sha")
        self.state_path().write_text(json.dumps(state), encoding="utf-8")
        self.command("set-role", "demo", "human_owner")
        migrated = self.state()
        self.assertEqual(migrated["stage"], "pr_open")
        self.assertNotIn("archive", migrated)
        self.assertEqual(set(migrated["pull_request"]), {"url", "head_sha"})
        self.assertIsNone(migrated["gates"]["g1"]["head_sha"])


if __name__ == "__main__":
    unittest.main()
