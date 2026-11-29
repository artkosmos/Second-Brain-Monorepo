#!/usr/bin/env python3
"""Manage local SDD workflow state.

The .yaml state file deliberately contains JSON text: JSON is valid YAML 1.2,
and this keeps the command dependency-free.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


STAGES = (
    "discovery", "planning", "implementation_ready", "implementation",
    "verification", "pr_open", "awaiting_archive", "archived",
)
GATES = ("g1", "g2", "g3", "g4")
ROLES = (
    "analyst_spec_author", "sdd_orchestrator", "implementer",
    "task_reviewer", "final_reviewer", "human_owner",
)


class StateError(Exception):
    """An expected command error."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def repo_root() -> Path:
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], text=True, capture_output=True
    )
    if result.returncode:
        raise StateError("must run inside a git repository")
    return Path(result.stdout.strip())


def require_ignored(root: Path) -> None:
    result = subprocess.run(
        ["git", "check-ignore", "-v", "--no-index", ".sdd/probe"],
        cwd=root,
        text=True,
        capture_output=True,
    )
    if result.returncode:
        raise StateError("refusing state: root .gitignore must ignore .sdd/")
    try:
        rule, _ = result.stdout.rstrip("\n").rsplit("\t", 1)
        source, _, _ = rule.rsplit(":", 2)
    except ValueError as error:
        raise StateError("refusing state: cannot verify .sdd/ ignore rule") from error
    source_path = Path(source)
    if not source_path.is_absolute():
        source_path = root / source_path
    if source_path.resolve() != (root / ".gitignore").resolve():
        raise StateError("refusing state: root .gitignore must ignore .sdd/")


def change_path(root: Path, change: str) -> Path:
    if not change or change in {".", ".."} or "/" in change or "\\" in change:
        raise StateError("change must be a single directory name")
    return root / ".sdd" / change


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def state_file(root: Path, change: str) -> Path:
    return change_path(root, change) / "workflow-state.yaml"


def cleanup_tombstone(root: Path, change: str) -> Path:
    return root / ".sdd" / f"{change}.cleanup-tombstone"


def default_state(change: str, retries: int) -> dict[str, Any]:
    timestamp = now()
    return {
        "version": 1,
        "change_id": change,
        "stage": "discovery",
        "status": "active",
        "current_role": "sdd_orchestrator",
        "gates": {
            gate: {"status": "pending", "evidence": "", "updated_at": timestamp}
            for gate in GATES
        },
        "active_task": None,
        "retry": {"attempts": 0, "max_review_retries": retries, "task": None},
        "blockers": [],
        "pull_request": {
            "url": None, "head_sha": None, "merged_sha": None, "checks_green": False,
        },
        "archive": {
            "pr_url": None, "head_sha": None, "merged_sha": None, "status": "pending",
        },
        "next_action": "Complete discovery and planning artifacts.",
        "created_at": timestamp,
        "updated_at": timestamp,
    }


def load_state(root: Path, change: str) -> tuple[Path, dict[str, Any]]:
    path = state_file(root, change)
    if not path.is_file():
        raise StateError(f"state not found for change: {change}")
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise StateError("invalid state JSON") from error
    retry = state.get("retry") if isinstance(state, dict) else None
    if isinstance(retry, dict) and set(retry) == {"attempts", "max_review_retries"}:
        retry["task"] = state.get("active_task")
    validate_state(state)
    if state["version"] != 1 or state["change_id"] != change:
        raise StateError("unsupported or mismatched state")
    return path, state


def validate_state(state: Any) -> None:
    required = {
        "version", "change_id", "stage", "status", "current_role", "gates",
        "active_task", "retry", "blockers", "pull_request", "archive",
        "next_action", "created_at", "updated_at",
    }
    if not isinstance(state, dict) or set(state) != required:
        raise StateError("invalid state structure")
    if type(state["version"]) is not int or state["version"] != 1:
        raise StateError("invalid state version")
    if not isinstance(state["change_id"], str) or not state["change_id"]:
        raise StateError("invalid state change_id")
    if (
        not isinstance(state["stage"], str)
        or state["stage"] not in STAGES
        or not isinstance(state["status"], str)
        or state["status"] not in ("active", "blocked")
    ):
        raise StateError("invalid state stage or status")
    if not isinstance(state["current_role"], str) or state["current_role"] not in ROLES:
        raise StateError("invalid state role")
    if state["active_task"] is not None and not isinstance(state["active_task"], str):
        raise StateError("invalid state active_task")
    if not isinstance(state["next_action"], str):
        raise StateError("invalid state next_action")
    if not all(isinstance(state[key], str) for key in ("created_at", "updated_at")):
        raise StateError("invalid state timestamps")
    gates = state["gates"]
    if not isinstance(gates, dict) or set(gates) != set(GATES):
        raise StateError("invalid state gates")
    for gate in gates.values():
        if not isinstance(gate, dict) or set(gate) != {"status", "evidence", "updated_at"}:
            raise StateError("invalid state gate")
        if not isinstance(gate["status"], str) or gate["status"] not in (
            "pending", "passed", "failed",
        ):
            raise StateError("invalid state gate status")
        if not isinstance(gate["evidence"], str) or not isinstance(gate["updated_at"], str):
            raise StateError("invalid state gate values")
    retry = state["retry"]
    if not isinstance(retry, dict) or set(retry) != {"attempts", "max_review_retries", "task"}:
        raise StateError("invalid state retry")
    if (
        type(retry["attempts"]) is not int or retry["attempts"] < 0
        or type(retry["max_review_retries"]) is not int
        or retry["max_review_retries"] < 1
        or (retry["task"] is not None and not isinstance(retry["task"], str))
    ):
        raise StateError("invalid state retry values")
    if not isinstance(state["blockers"], list) or not all(
        isinstance(blocker, str) for blocker in state["blockers"]
    ):
        raise StateError("invalid state blockers")
    validate_reference(
        state["pull_request"],
        {"url", "head_sha", "merged_sha", "checks_green"},
        "pull request",
        boolean="checks_green",
    )
    validate_reference(
        state["archive"],
        {"pr_url", "head_sha", "merged_sha", "status"},
        "archive",
        enum=("status", {"pending", "failed", "open", "merged"}),
    )


def validate_reference(
    value: Any,
    fields: set[str],
    name: str,
    *,
    boolean: str | None = None,
    enum: tuple[str, set[str]] | None = None,
) -> None:
    if not isinstance(value, dict) or set(value) != fields:
        raise StateError(f"invalid state {name}")
    for field, item in value.items():
        if field == boolean:
            if type(item) is not bool:
                raise StateError(f"invalid state {name}")
        elif enum and field == enum[0]:
            if not isinstance(item, str) or item not in enum[1]:
                raise StateError(f"invalid state {name}")
        elif item is not None and not isinstance(item, str):
            raise StateError(f"invalid state {name}")


def save_state(path: Path, state: dict[str, Any]) -> None:
    state["updated_at"] = now()
    atomic_write(path, json.dumps(state, indent=2, sort_keys=True) + "\n")


def allowed_transition(state: dict[str, Any], target: str) -> None:
    current = state["stage"]
    pairs = {
        ("discovery", "planning"), ("planning", "implementation_ready"),
        ("implementation_ready", "implementation"), ("implementation", "verification"),
        ("verification", "implementation"), ("verification", "pr_open"),
        ("pr_open", "awaiting_archive"), ("awaiting_archive", "archived"),
    }
    if (current, target) not in pairs:
        raise StateError(f"illegal transition: {current} -> {target}")
    gates = state["gates"]
    if (current, target) == ("planning", "implementation_ready"):
        if not all(gates[key]["status"] == "passed" for key in ("g1", "g2")):
            raise StateError("G1 and G2 must pass before implementation_ready")
    elif (current, target) == ("implementation_ready", "implementation"):
        if gates["g2"]["status"] != "passed":
            raise StateError("G2 must pass before implementation")
    elif (current, target) == ("implementation", "verification"):
        if gates["g3"]["status"] != "passed" or state["active_task"] is not None:
            raise StateError("G3 must pass and active_task must be empty")
    elif (current, target) == ("verification", "pr_open"):
        if gates["g4"]["status"] != "passed":
            raise StateError("G4 must pass before pr_open")
        if state["active_task"] is not None:
            raise StateError("active_task must be empty before pr_open")
        if state["status"] == "blocked":
            raise StateError("state is blocked before pr_open")
    elif (current, target) == ("pr_open", "awaiting_archive"):
        pr = state["pull_request"]
        if not pr["merged_sha"] or not pr["checks_green"]:
            raise StateError("merged feature SHA and green checks are required")
    elif (current, target) == ("awaiting_archive", "archived"):
        archive = state["archive"]
        if archive["status"] != "merged" or not archive["merged_sha"]:
            raise StateError("merged archive PR SHA is required")


def command_init(args: argparse.Namespace, root: Path) -> None:
    if args.max_review_retries < 1:
        raise StateError("max review retries must be at least 1")
    path = state_file(root, args.change)
    if path.exists():
        raise StateError(f"state already exists for change: {args.change}")
    atomic_write(path, json.dumps(default_state(args.change, args.max_review_retries), indent=2, sort_keys=True) + "\n")


def command_show(args: argparse.Namespace, root: Path) -> None:
    path, _ = load_state(root, args.change)
    print(path.read_text(encoding="utf-8"), end="")


def command_transition(args: argparse.Namespace, root: Path) -> None:
    path, state = load_state(root, args.change)
    allowed_transition(state, args.target_stage)
    state["stage"] = args.target_stage
    save_state(path, state)


def command_set_gate(args: argparse.Namespace, root: Path) -> None:
    path, state = load_state(root, args.change)
    if args.status == "passed" and args.gate == "g3":
        if state["active_task"] is not None or state["status"] == "blocked":
            raise StateError("cannot pass G3 with an active task or blocked state")
    if args.status == "passed" and args.gate == "g4":
        if state["status"] == "blocked" or state["active_task"] is not None:
            raise StateError("cannot pass G4 with an active task or blocked state")
    state["gates"][args.gate] = {
        "status": args.status, "evidence": args.evidence, "updated_at": now(),
    }
    save_state(path, state)


def command_set_role(args: argparse.Namespace, root: Path) -> None:
    path, state = load_state(root, args.change)
    state["current_role"] = args.role
    save_state(path, state)


def command_set_task(args: argparse.Namespace, root: Path) -> None:
    path, state = load_state(root, args.change)
    if state["status"] == "blocked":
        raise StateError("cannot set task while state is blocked; unblock first")
    task = args.task
    active_task = state["active_task"]
    if active_task is not None:
        if task == active_task:
            return
        raise StateError("cannot replace or clear active task; complete it first")
    if not task:
        raise StateError("task must be non-empty")
    state["active_task"] = task
    state["retry"]["attempts"] = 0
    state["retry"]["task"] = task
    save_state(path, state)


def require_active_task(state: dict[str, Any], task: str) -> None:
    if state["status"] != "active":
        raise StateError("state is blocked; unblock first")
    if state["stage"] not in ("implementation", "verification"):
        raise StateError("task action requires implementation or verification stage")
    if state["active_task"] != task:
        raise StateError("task does not match active task")


def read_review_evidence(root: Path, change: str, task: str, evidence_file: str) -> str:
    task_directory = (
        change_path(root, change) / "superpowers" / "tasks" / task
    ).resolve()
    candidate = Path(evidence_file)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        evidence_path = candidate.resolve(strict=True)
        evidence_path.relative_to(task_directory)
    except (OSError, ValueError):
        raise StateError("review evidence must be inside the active task directory")
    if not evidence_path.is_file():
        raise StateError("review evidence must be a regular file")
    try:
        content = evidence_path.read_text(encoding="utf-8")
    except OSError as error:
        raise StateError("cannot read review evidence") from error
    if not content.strip():
        raise StateError("review evidence must be non-empty")
    return content


def command_complete_task(args: argparse.Namespace, root: Path) -> None:
    path, state = load_state(root, args.change)
    require_active_task(state, args.task)
    evidence = read_review_evidence(root, args.change, args.task, args.evidence_file)
    if "Spec compliance: PASS" not in evidence or "Task quality: APPROVED" not in evidence:
        raise StateError("review evidence lacks clean spec and quality approval")
    state["active_task"] = None
    state["retry"]["attempts"] = 0
    state["retry"]["task"] = None
    save_state(path, state)


def command_retry(args: argparse.Namespace, root: Path) -> None:
    path, state = load_state(root, args.change)
    require_active_task(state, args.task)
    evidence = read_review_evidence(root, args.change, args.task, args.evidence_file)
    if "Review outcome: FAILED" not in evidence and "Review outcome: CHANGES REQUIRED" not in evidence:
        raise StateError("review evidence lacks failed or changes-required outcome")
    retry = state["retry"]
    retry["attempts"] += 1
    if retry["attempts"] >= retry["max_review_retries"]:
        state["status"] = "blocked"
        state["blockers"].append("review retry limit exhausted; human escalation required")
        save_state(path, state)
        raise StateError("review retry limit exhausted; state blocked")
    save_state(path, state)


def command_block(args: argparse.Namespace, root: Path) -> None:
    path, state = load_state(root, args.change)
    state["status"] = "blocked"
    state["blockers"].append(args.reason)
    save_state(path, state)


def command_unblock(args: argparse.Namespace, root: Path) -> None:
    path, state = load_state(root, args.change)
    state["status"] = "active"
    state["next_action"] = args.next_action
    save_state(path, state)


def command_set_pr(args: argparse.Namespace, root: Path) -> None:
    path, state = load_state(root, args.change)
    state["pull_request"] = {
        "url": args.url, "head_sha": args.head_sha, "merged_sha": args.merged_sha,
        "checks_green": args.checks_green,
    }
    save_state(path, state)


def command_set_archive(args: argparse.Namespace, root: Path) -> None:
    path, state = load_state(root, args.change)
    state["archive"] = {
        "pr_url": args.pr_url, "head_sha": args.head_sha, "merged_sha": args.merged_sha,
        "status": args.status,
    }
    save_state(path, state)


def command_prepare_handoff(args: argparse.Namespace, root: Path) -> None:
    path, state = load_state(root, args.change)
    timestamp = now()
    gates = "\n".join(
        f"- {name.upper()}: {item['status']} — {item['evidence']}"
        for name, item in state["gates"].items()
    )
    blockers = "\n".join(f"- {blocker}" for blocker in state["blockers"]) or "- None"
    content = (
        f"# SDD handoff: {args.change}\n\n"
        f"Created: {timestamp}\n\n## Completed work\n{args.summary}\n\n"
        f"## Active task\n{state['active_task'] or 'None'}\n\n"
        f"## Evidence and gates\n{gates}\n\n## Blockers\n{blockers}\n\n"
        f"## Continuation point\n{args.next_action}\n"
    )
    handoff = path.parent / "handoffs" / f"{timestamp.replace(':', '').replace('+', '')}.md"
    previous_action = state["next_action"]
    try:
        atomic_write(handoff, content)
        state["next_action"] = args.next_action
        save_state(path, state)
    except (OSError, TypeError, ValueError) as error:
        state["next_action"] = previous_action
        try:
            handoff.unlink()
            handoff.parent.rmdir()
        except FileNotFoundError:
            pass
        except OSError as cleanup_error:
            raise StateError("handoff preparation cleanup failed") from cleanup_error
        raise StateError("handoff preparation failed") from error


def command_cleanup(args: argparse.Namespace, root: Path) -> None:
    directory = change_path(root, args.change)
    tombstone = cleanup_tombstone(root, args.change)
    if tombstone.exists():
        if directory.exists():
            raise StateError("cleanup tombstone conflicts with active state")
        remove_tombstone(tombstone)
        return
    if not directory.exists():
        return
    _, state = load_state(root, args.change)
    archive = state["archive"]
    if state["stage"] != "archived":
        raise StateError("cleanup requires archived stage")
    if archive["status"] != "merged" or not archive["merged_sha"]:
        raise StateError("cleanup requires merged archive evidence")
    if state["pull_request"]["merged_sha"] != args.confirm_feature_sha:
        raise StateError("feature SHA confirmation does not match")
    if archive["merged_sha"] != args.confirm_archive_sha:
        raise StateError("archive SHA confirmation does not match")
    try:
        os.replace(directory, tombstone)
    except OSError as error:
        raise StateError("cleanup preparation failed") from error
    remove_tombstone(tombstone)


def remove_tombstone(tombstone: Path) -> None:
    try:
        shutil.rmtree(tombstone)
    except OSError as error:
        raise StateError("cleanup deletion failed") from error


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    commands = result.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init")
    init.add_argument("change")
    init.add_argument("--max-review-retries", type=int, default=2)
    show = commands.add_parser("show")
    show.add_argument("change")
    transition = commands.add_parser("transition")
    transition.add_argument("change")
    transition.add_argument("target_stage", choices=STAGES)
    gate = commands.add_parser("set-gate")
    gate.add_argument("change")
    gate.add_argument("gate", choices=GATES)
    gate.add_argument("status", choices=("pending", "passed", "failed"))
    gate.add_argument("--evidence", required=True)
    role = commands.add_parser("set-role")
    role.add_argument("change")
    role.add_argument("role", choices=ROLES)
    task = commands.add_parser("set-task")
    task.add_argument("change")
    task.add_argument("task")
    complete = commands.add_parser("complete-task")
    complete.add_argument("change")
    complete.add_argument("--task", required=True)
    complete.add_argument("--evidence-file", required=True)
    retry = commands.add_parser("retry")
    retry.add_argument("change")
    retry.add_argument("--task", required=True)
    retry.add_argument("--evidence-file", required=True)
    block = commands.add_parser("block")
    block.add_argument("change")
    block.add_argument("reason")
    unblock = commands.add_parser("unblock")
    unblock.add_argument("change")
    unblock.add_argument("--next-action", required=True)
    pr = commands.add_parser("set-pr")
    pr.add_argument("change")
    pr.add_argument("--url", required=True)
    pr.add_argument("--head-sha", required=True)
    pr.add_argument("--merged-sha")
    pr.add_argument("--checks-green", action="store_true")
    archive = commands.add_parser("set-archive")
    archive.add_argument("change")
    archive.add_argument("--pr-url")
    archive.add_argument("--head-sha")
    archive.add_argument("--merged-sha")
    archive.add_argument("--status", choices=("pending", "failed", "open", "merged"), default="pending")
    handoff = commands.add_parser("prepare-handoff")
    handoff.add_argument("change")
    handoff.add_argument("--summary", required=True)
    handoff.add_argument("--next-action", required=True)
    cleanup = commands.add_parser("cleanup")
    cleanup.add_argument("change")
    cleanup.add_argument("--confirm-feature-sha", required=True)
    cleanup.add_argument("--confirm-archive-sha", required=True)
    return result


def main() -> int:
    args = parser().parse_args()
    try:
        root = repo_root()
        require_ignored(root)
        command = globals()[f"command_{args.command.replace('-', '_')}"]
        command(args, root)
        return 0
    except StateError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except OSError:
        print("error: filesystem operation failed", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
