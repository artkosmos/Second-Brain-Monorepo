"""End-to-end tests for the local SDD workflow-state command."""

from __future__ import annotations

import json
import importlib.util
import io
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

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def command(self, *args: str, success: bool = True) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=self.repo,
            text=True,
            capture_output=True,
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

    def initialize_to_implementation(self) -> None:
        self.command("init", "demo")
        self.command("set-gate", "demo", "g1", "passed", "--evidence", "spec validated")
        self.command("set-gate", "demo", "g2", "passed", "--evidence", "human approved")
        self.command("transition", "demo", "planning")
        self.command("transition", "demo", "implementation_ready")
        self.command("transition", "demo", "implementation")

    def archive_state(self) -> None:
        self.initialize_to_implementation()
        self.command("set-gate", "demo", "g3", "passed", "--evidence", "all reviewed")
        self.command("transition", "demo", "verification")
        self.command("set-gate", "demo", "g4", "passed", "--evidence", "verification green")
        self.command("transition", "demo", "pr_open")
        self.command(
            "set-pr", "demo", "--url", "https://example.test/pr/1", "--head-sha", "abc", "--merged-sha", "def", "--checks-green"
        )
        self.command("transition", "demo", "awaiting_archive")
        self.command(
            "set-archive", "demo", "--pr-url", "https://example.test/pr/2", "--merged-sha", "fed", "--status", "merged"
        )
        self.command("transition", "demo", "archived")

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
        self.command(
            "complete-task", "demo", "--task", "task-1", "--evidence-file", str(review)
        )
        self.command("set-gate", "demo", "g3", "passed", "--evidence", "reviewed")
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
        self.command(
            "prepare-handoff",
            "demo",
            "--summary",
            "Blocked task.",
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
        self.command("set-task", "demo", "task-1")
        self.command(
            "retry", "demo", "--task", "task-1", "--evidence-file", str(outside),
            success=False,
        )
        self.command("set-gate", "demo", "g1", "passed", "--evidence", "spec validated")
        self.command("set-gate", "demo", "g2", "passed", "--evidence", "human approved")
        self.command("transition", "demo", "planning")
        self.command("transition", "demo", "implementation_ready")
        self.command("transition", "demo", "implementation")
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
        self.command(
            "complete-task", "demo", "--task", "task-1", "--evidence-file", str(passed)
        )
        self.assertIsNone(self.state()["active_task"])
        self.assertEqual(self.state()["retry"]["attempts"], 0)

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
        self.command(
            "complete-task", "demo", "--task", "task-1", "--evidence-file", str(review)
        )
        self.command("set-gate", "demo", "g3", "passed", "--evidence", "reviewed")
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
        self.command(
            "complete-task", "demo", "--task", "final-review", "--evidence-file", str(review)
        )
        self.command("set-gate", "demo", "g4", "passed", "--evidence", "reviewed")
        self.command("transition", "demo", "pr_open")

    def test_g4_pass_rejects_blocked_state(self) -> None:
        self.initialize_to_implementation()
        self.command("set-gate", "demo", "g3", "passed", "--evidence", "reviewed")
        self.command("transition", "demo", "verification")
        self.command("block", "demo", "decision required")
        self.command(
            "set-gate", "demo", "g4", "passed", "--evidence", "reviewed", success=False
        )

    def test_pr_transition_reports_each_failed_precondition(self) -> None:
        self.initialize_to_implementation()
        self.command("set-gate", "demo", "g3", "passed", "--evidence", "reviewed")
        self.command("transition", "demo", "verification")
        missing_g4 = self.command("transition", "demo", "pr_open", success=False)
        self.assertIn("G4 must pass before pr_open", missing_g4.stderr)

        self.command("set-gate", "demo", "g4", "passed", "--evidence", "reviewed")
        self.command("set-task", "demo", "verification-finding")
        active_task = self.command("transition", "demo", "pr_open", success=False)
        self.assertIn("active_task must be empty before pr_open", active_task.stderr)

        review = self.review_file(
            "verification-finding", "Spec compliance: PASS\nTask quality: APPROVED\n"
        )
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
        self.command(
            "prepare-handoff",
            "demo",
            "--summary",
            "Implemented parser.",
            "--next-action",
            "Resolve decision.",
        )
        handoffs = list((self.repo / ".sdd" / "demo" / "handoffs").glob("*.md"))
        self.assertEqual(len(handoffs), 1)
        content = handoffs[0].read_text(encoding="utf-8")
        for text in ("Implemented parser.", "task-2", "waiting for decision", "Resolve decision."):
            self.assertIn(text, content)
        self.assertEqual(self.state()["next_action"], "Resolve decision.")

    def test_prepare_handoff_rolls_back_when_state_write_fails(self) -> None:
        self.command("init", "demo")
        original_state = self.state_path().read_text(encoding="utf-8")
        real_atomic_write = SDD_STATE.atomic_write

        def fail_state_write(path: Path, text: str) -> None:
            if path == self.state_path():
                raise OSError("injected state write failure")
            real_atomic_write(path, text)

        args = SDD_STATE.argparse.Namespace(
            change="demo", summary="Completed work.", next_action="Resume work."
        )
        with mock.patch.object(SDD_STATE, "atomic_write", side_effect=fail_state_write):
            with self.assertRaisesRegex(SDD_STATE.StateError, "handoff preparation failed"):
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
        self.command("set-gate", "demo", "g3", "passed", "--evidence", "all reviewed")
        self.command("transition", "demo", "verification")
        self.command("set-gate", "demo", "g4", "passed", "--evidence", "verification green")
        self.command("transition", "demo", "pr_open")
        self.command("transition", "demo", "awaiting_archive", success=False)
        self.command(
            "set-pr", "demo", "--url", "https://example.test/pr/1", "--head-sha", "abc", "--merged-sha", "def", "--checks-green"
        )
        self.command("transition", "demo", "awaiting_archive")
        self.command("transition", "demo", "archived", success=False)
        self.command(
            "set-archive", "demo", "--pr-url", "https://example.test/pr/2", "--merged-sha", "fed", "--status", "merged"
        )
        self.command("transition", "demo", "archived")

    def test_cleanup_requires_matching_shas_and_is_idempotent(self) -> None:
        self.archive_state()
        self.command("cleanup", "demo", "--confirm-feature-sha", "bad", "--confirm-archive-sha", "fed", success=False)
        self.assertTrue(self.state_path().exists())
        self.command("cleanup", "demo", "--confirm-feature-sha", "def", "--confirm-archive-sha", "fed")
        self.assertFalse(self.state_path().parent.exists())
        self.command("cleanup", "demo", "--confirm-feature-sha", "def", "--confirm-archive-sha", "fed")

    def test_cleanup_recovers_after_rmtree_failure(self) -> None:
        self.archive_state()
        args = SDD_STATE.argparse.Namespace(
            change="demo", confirm_feature_sha="def", confirm_archive_sha="fed"
        )
        with mock.patch("shutil.rmtree", side_effect=OSError("injected delete failure")):
            with self.assertRaisesRegex(SDD_STATE.StateError, "cleanup deletion failed"):
                SDD_STATE.command_cleanup(args, self.repo)
        tombstone = self.repo / ".sdd" / "demo.cleanup-tombstone"
        self.assertFalse(self.state_path().parent.exists())
        self.assertTrue(tombstone.exists())
        self.command("cleanup", "demo", "--confirm-feature-sha", "def", "--confirm-archive-sha", "fed")
        self.assertFalse(tombstone.exists())


if __name__ == "__main__":
    unittest.main()
