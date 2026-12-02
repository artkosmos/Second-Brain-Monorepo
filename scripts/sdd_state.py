#!/usr/bin/env python3
"""Manage local SDD workflow state.

The .yaml state file deliberately contains JSON text: JSON is valid YAML 1.2,
and this keeps the command dependency-free.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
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
HANDOFF_SUMMARY_SECTIONS = (
    "Done",
    "In progress",
    "Findings",
    "Open questions",
    "Do not redo",
    "Artifact pointers",
    "Suggested skills",
)
HANDOFF_PRECEDENCE_BANNER = (
    "Non-authoritative. Precedence: `openspec/` > `workflow-state.yaml` > "
    "this handoff > chat. A handoff never changes scope."
)
HANDOFF_SECTION_HEADING = re.compile(r"^## (.+?)\s*$", re.MULTILINE)


class StateError(Exception):
    """An expected command error."""


def validate_handoff_summary(text: str) -> str:
    """Require the fixed schema sections, in order, each with a non-empty body."""
    matches = list(HANDOFF_SECTION_HEADING.finditer(text))
    expected = list(HANDOFF_SUMMARY_SECTIONS)
    found = [match.group(1).strip() for match in matches]
    if found != expected:
        raise StateError(
            "handoff summary sections must be exactly "
            + ", ".join(f"## {name}" for name in expected)
            + " in that order"
        )
    preamble = text[: matches[0].start()].strip()
    if preamble:
        raise StateError("handoff summary must start with ## Done")
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        if not text[start:end].strip():
            raise StateError(
                f"handoff summary section empty: ## {match.group(1).strip()}"
            )
    return text.strip() + "\n"


def load_handoff_summary(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise StateError(f"cannot read handoff summary file: {path}") from error
    return validate_handoff_summary(text)


def now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def repo_root() -> Path:
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        text=True,
        capture_output=True,
        check=False,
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
        check=False,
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
            gate: {
                "status": "pending", "evidence": "", "evidence_file": None,
                "updated_at": timestamp,
            }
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
    gates = state.get("gates") if isinstance(state, dict) else None
    if isinstance(gates, dict):
        for gate in gates.values():
            if isinstance(gate, dict) and "evidence_file" not in gate:
                gate["evidence_file"] = None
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
        if not isinstance(gate, dict) or set(gate) != {
            "status", "evidence", "evidence_file", "updated_at",
        }:
            raise StateError("invalid state gate")
        if not isinstance(gate["status"], str) or gate["status"] not in (
            "pending", "passed", "failed",
        ):
            raise StateError("invalid state gate status")
        if (
            not isinstance(gate["evidence"], str)
            or (
                gate["evidence_file"] is not None
                and not isinstance(gate["evidence_file"], str)
            )
            or not isinstance(gate["updated_at"], str)
        ):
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


def invalidate_gates(
    state: dict[str, Any], gates: tuple[str, ...], reason: str
) -> None:
    timestamp = now()
    for gate_name in gates:
        state["gates"][gate_name] = {
            "status": "pending",
            "evidence": reason,
            "evidence_file": None,
            "updated_at": timestamp,
        }


def run_openspec(args: list[str], root: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["openspec", *args], cwd=root, text=True, capture_output=True, check=False
        )
    except OSError as error:
        raise StateError("openspec executable unavailable") from error


def openspec_json(args: list[str], root: Path, context: str) -> Any:
    result = run_openspec(args, root)
    if result.returncode:
        raise StateError(f"{context} failed")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise StateError(f"{context} returned invalid JSON") from error


def exact_headers(content: str) -> dict[str, str]:
    headers: dict[str, str] = {}
    duplicates: set[str] = set()
    for line in content.splitlines():
        match = re.fullmatch(r"([A-Za-z][A-Za-z -]*):[ \t]*(.*)", line)
        if not match:
            continue
        key, value = match.groups()
        if key in headers:
            duplicates.add(key)
        headers[key] = value.strip()
    if duplicates:
        raise StateError(
            "review evidence has duplicate verdict header: "
            + ", ".join(sorted(duplicates))
        )
    return headers


def require_clean_review(content: str, context: str = "review evidence") -> None:
    headers = exact_headers(content)
    if (
        headers.get("Spec compliance") != "PASS"
        or headers.get("Task quality") != "APPROVED"
    ):
        raise StateError(f"{context} lacks exact clean verdict headers")
    if headers.get("Review outcome") in {"FAILED", "CHANGES REQUIRED"}:
        raise StateError(f"{context} contains a failed verdict")
    for key, value in headers.items():
        if key.lower().startswith(("critical", "important")) and value.lower() not in {
            "0", "none",
        }:
            raise StateError(f"{context} contains a critical/important blocker")
    verdict_values = {
        value.upper() for key, value in headers.items()
        if key in {"Spec compliance", "Task quality", "Review outcome"}
    }
    if verdict_values & {"FAIL", "FAILED", "CHANGES REQUIRED"}:
        raise StateError(f"{context} contains a failed verdict")


_TASK_NUMBER = re.compile(r"^(\d+(?:\.\d+)+)\b")


def task_number(description: str) -> str:
    match = _TASK_NUMBER.match(description.strip())
    if match is None:
        raise StateError(
            "task description must start with its tasks.md number, such as 1.1"
        )
    return match.group(1)


def instruction_tasks(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or not isinstance(payload.get("tasks"), list):
        raise StateError("openspec apply instructions returned invalid task data")
    tasks = payload["tasks"]
    if not tasks or not all(isinstance(task, dict) for task in tasks):
        raise StateError("openspec apply instructions returned invalid task data")
    for task in tasks:
        if (
            not isinstance(task.get("description"), str)
            or not task["description"].strip()
            or not isinstance(task.get("sourcePath"), str)
            or type(task.get("line")) is not int
            or task["line"] < 1
        ):
            raise StateError("openspec apply instructions returned invalid task data")
    return tasks


def canonical_task_ids(tasks: list[dict[str, Any]]) -> list[str]:
    result = []
    seen: set[str] = set()
    for task in tasks:
        number = task_number(task["description"])
        if number in seen:
            raise StateError(f"duplicate task number: {number}")
        seen.add(number)
        result.append(number)
    return result


def require_complete_change(root: Path, change: str) -> list[dict[str, Any]]:
    version = run_openspec(["--version"], root)
    if version.returncode or not re.fullmatch(r"2\.2\.\d+", version.stdout.strip()):
        raise StateError("G3 requires OpenSpec CLI 2.2.x")
    listing = openspec_json(["list", "--json"], root, "openspec list")
    if not isinstance(listing, dict) or not isinstance(listing.get("changes"), list):
        raise StateError("openspec list returned invalid change data")
    matches = [
        item for item in listing["changes"]
        if isinstance(item, dict) and item.get("name") == change
    ]
    if len(matches) != 1:
        raise StateError("G3 requires exactly one active OpenSpec change")
    item = matches[0]
    total, completed = item.get("totalTasks"), item.get("completedTasks")
    if (
        item.get("status") != "complete"
        or type(total) is not int
        or type(completed) is not int
        or completed != total
    ):
        raise StateError("G3 requires complete OpenSpec task status")
    instructions = openspec_json(
        ["instructions", "apply", "--change", change, "--json"],
        root,
        "openspec apply instructions",
    )
    tasks = instruction_tasks(instructions)
    for task in tasks:
        if task.get("status") != "complete" and task.get("done") is not True:
            raise StateError("G3 requires every OpenSpec instruction task complete")
    if len(tasks) != total:
        raise StateError("G3 OpenSpec task sources disagree")
    return tasks


def read_gate_evidence(
    root: Path, change: str, evidence_file: str | None, expected_name: str | None
) -> tuple[Path, str]:
    if not evidence_file:
        raise StateError("passed gate requires --evidence-file")
    superpowers = (change_path(root, change) / "superpowers").resolve()
    candidate = Path(evidence_file)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        path = candidate.resolve(strict=True)
        path.relative_to(superpowers)
    except (OSError, ValueError):
        raise StateError("gate evidence file must be inside change superpowers directory")
    if expected_name and path != superpowers / expected_name:
        raise StateError(f"G3 evidence file must be {expected_name}")
    if not path.is_file():
        raise StateError("gate evidence must be a regular file")
    content = path.read_text(encoding="utf-8")
    if not content.strip():
        raise StateError("gate evidence file must be non-empty")
    return path, content


def progress_entries(content: str) -> dict[str, dict[str, str]]:
    entries: dict[str, dict[str, str]] = {}
    matches = list(re.finditer(r"(?m)^## Task ([^\s]+)[ \t]*$", content))
    if not matches:
        raise StateError("G3 progress ledger has no task entries")
    for index, match in enumerate(matches):
        task_id = match.group(1)
        if task_id in entries:
            raise StateError("G3 progress ledger has duplicate task IDs")
        end = matches[index + 1].start() if index + 1 < len(matches) else len(content)
        entries[task_id] = exact_headers(content[match.end():end])
    return entries


def require_g3_evidence(root: Path, change: str, evidence_file: str | None) -> None:
    tasks = require_complete_change(root, change)
    _, content = read_gate_evidence(root, change, evidence_file, "progress.md")
    entries = progress_entries(content)
    expected = canonical_task_ids(tasks)
    if set(entries) != set(expected):
        raise StateError("G3 progress ledger task IDs do not match OpenSpec tasks")
    for task_id in expected:
        entry = entries[task_id]
        if (
            entry.get("Completion") != "COMPLETE"
            or entry.get("Spec compliance") != "PASS"
            or entry.get("Task quality") != "APPROVED"
            or not entry.get("Evidence")
        ):
            raise StateError(f"G3 progress ledger entry is not clean: {task_id}")


# openspec: add-execution-modes-and-task-commits 1.3
def load_reset_rejected_task_commit() -> Any:
    script = Path(__file__).resolve().parent / "reset_rejected_task_commit.py"
    if not script.is_file():
        raise StateError("reset-rejected-task-commit script is missing")
    spec = importlib.util.spec_from_file_location("reset_rejected_task_commit", script)
    if spec is None or spec.loader is None:
        raise StateError("reset-rejected-task-commit script failed to load")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# openspec: add-execution-modes-and-task-commits 2.3
def load_task_commit_validator() -> Any:
    script = Path(__file__).resolve().parent / "validate_task_commits.py"
    if not script.is_file():
        raise StateError("task-commit validator script is missing")
    spec = importlib.util.spec_from_file_location("validate_task_commits", script)
    if spec is None or spec.loader is None:
        raise StateError("task-commit validator failed to load")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require_task_commit_trailers(root: Path, change: str) -> None:
    """Validate OpenSpec-Task trailers immediately before hard-mode G3 passes."""
    validator = load_task_commit_validator()
    try:
        validator.validate_change(root, change)
    except validator.TaskCommitError as error:
        raise StateError(f"G3 task-commit validation failed: {error}") from error


def require_g4_evidence(root: Path, change: str, evidence_file: str | None) -> None:
    path, content = read_gate_evidence(root, change, evidence_file, None)
    if not path.name.startswith("final-review") or path.suffix != ".md":
        raise StateError("G4 requires a final-review Markdown evidence file")
    require_clean_review(content, "G4 final-review evidence")
    headers = exact_headers(content)
    required = {
        "Critical blockers": "0",
        "Important blockers": "0",
        "Verification": "PASS",
    }
    if any(headers.get(key) != value for key, value in required.items()):
        raise StateError("G4 final-review evidence has blocking verdicts")
    if not headers.get("Verification evidence"):
        raise StateError("G4 final-review evidence lacks verification evidence")


def allowed_transition(state: dict[str, Any], target: str) -> None:
    current = state["stage"]
    pairs = {
        ("discovery", "planning"), ("planning", "implementation_ready"),
        ("implementation_ready", "implementation"), ("implementation", "verification"),
        ("verification", "implementation"), ("verification", "pr_open"),
        ("pr_open", "implementation"),
        ("pr_open", "awaiting_archive"),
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
        if state["active_task"] is not None:
            raise StateError("active_task must be empty before awaiting_archive")
        if state["status"] == "blocked":
            raise StateError("state is blocked before awaiting_archive")
        if gates["g4"]["status"] != "passed":
            raise StateError("fresh G4 must pass before awaiting_archive")
        if not pr["url"]:
            raise StateError("feature pull request URL is required")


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
    previous_stage = state["stage"]
    allowed_transition(state, args.target_stage)
    if (
        previous_stage in ("verification", "pr_open")
        and args.target_stage == "implementation"
    ):
        invalidate_gates(
            state,
            ("g3", "g4"),
            f"Invalidated by transition {previous_stage} -> implementation; "
            "implementation fixes require fresh task and final review evidence.",
        )
    state["stage"] = args.target_stage
    save_state(path, state)


def command_set_gate(args: argparse.Namespace, root: Path) -> None:
    path, state = load_state(root, args.change)
    if args.status == "passed" and not args.evidence.strip():
        raise StateError("passed gate requires non-empty evidence")
    if args.status == "passed":
        allowed_stages = {
            "g1": ("discovery", "planning"),
            "g2": ("planning",),
            "g3": ("implementation",),
            "g4": ("verification",),
        }
        if state["stage"] not in allowed_stages[args.gate]:
            stages = " or ".join(allowed_stages[args.gate])
            raise StateError(
                f"{args.gate.upper()} can pass only in {stages} stage"
            )
    if args.status == "passed" and args.gate == "g3":
        if state["active_task"] is not None or state["status"] == "blocked":
            raise StateError("cannot pass G3 with an active task or blocked state")
        require_g3_evidence(root, args.change, args.evidence_file)
        require_task_commit_trailers(root, args.change)
    if args.status == "passed" and args.gate == "g4":
        if state["status"] == "blocked" or state["active_task"] is not None:
            raise StateError("cannot pass G4 with an active task or blocked state")
        require_g4_evidence(root, args.change, args.evidence_file)
    state["gates"][args.gate] = {
        "status": args.status,
        "evidence": args.evidence,
        "evidence_file": args.evidence_file,
        "updated_at": now(),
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
    if state["stage"] not in ("implementation", "verification"):
        raise StateError("task action requires implementation or verification stage")
    task = args.task
    active_task = state["active_task"]
    if active_task is not None:
        if task == active_task:
            return
        raise StateError("cannot replace or clear active task; complete it first")
    if not task:
        raise StateError("task must be non-empty")
    if state["stage"] == "implementation":
        invalidate_gates(
            state,
            ("g3", "g4"),
            f"Invalidated by starting implementation task: {task}.",
        )
    elif state["stage"] == "verification":
        invalidate_gates(
            state,
            ("g4",),
            f"Invalidated by starting verification task: {task}.",
        )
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
    require_clean_review(evidence)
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


def command_reset_rejected_task_commit(args: argparse.Namespace, root: Path) -> None:
    path, state = load_state(root, args.change)
    require_active_task(state, args.task)
    if state["retry"]["attempts"] < 1:
        raise StateError(
            "reset-rejected-task-commit requires a recorded retry after failed review"
        )
    module = load_reset_rejected_task_commit()
    try:
        module.reset_rejected_task_commit(
            root, args.change, args.task, hard=args.hard
        )
    except module.ResetRejectedTaskCommitError as error:
        raise StateError(str(error)) from error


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
    summary = load_handoff_summary(Path(args.summary_file))
    timestamp = now()
    gates = "\n".join(
        f"- {name.upper()}: {item['status']} — {item['evidence']}"
        for name, item in state["gates"].items()
    )
    blockers = "\n".join(f"- {blocker}" for blocker in state["blockers"]) or "- None"
    content = (
        f"# SDD handoff: {args.change}\n\n"
        f"{HANDOFF_PRECEDENCE_BANNER}\n\n"
        f"Created: {timestamp}\n\n"
        f"{summary}\n"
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


def github_pull_request(url: str) -> str:
    """Return the merge commit from GitHub. A missing merge is an error."""
    if not url:
        raise StateError("pull request URL is required")
    try:
        result = subprocess.run(
            ["gh", "pr", "view", url, "--json", "state,mergedAt,mergeCommit"],
            text=True,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise StateError("gh executable unavailable") from error
    if result.returncode:
        raise StateError("cannot read pull request from GitHub")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise StateError("gh returned invalid pull request JSON") from error
    merge_commit = payload.get("mergeCommit")
    merged_sha = merge_commit.get("oid") if isinstance(merge_commit, dict) else None
    if payload.get("state") != "MERGED" or not payload.get("mergedAt") or not merged_sha:
        raise StateError("pull request is not merged")
    return merged_sha


def git_command(root: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise StateError("git executable unavailable") from error
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        suffix = f": {detail}" if detail else ""
        raise StateError(f"git {' '.join(args)} failed{suffix}")
    return result.stdout.strip()


def archive_branch_name(change: str, feature_sha: str) -> str:
    return f"openspec/archive-{change}-{feature_sha[:12]}"


def git_ref_exists(root: Path, ref: str) -> bool:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", ref],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise StateError("git executable unavailable") from error
    return result.returncode == 0


def archive_base_branch(root: Path, branch: str) -> str:
    parent = git_command(root, "rev-parse", "HEAD^")
    listed = git_command(
        root,
        "for-each-ref",
        "--points-at",
        parent,
        "--format=%(refname:short)",
        "refs/heads",
    )
    bases = [name for name in listed.splitlines() if name and name != branch]
    if len(bases) != 1:
        raise StateError("archive base branch is ambiguous")
    return bases[0]


def commit_archive(root: Path, change: str, feature_sha: str) -> None:
    script = Path(__file__).resolve().parent / "openspec_archive.py"
    try:
        archived = subprocess.run(
            [sys.executable, str(script), "archive", change],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise StateError("archive command unavailable") from error
    if archived.returncode:
        detail = archived.stderr.strip() or archived.stdout.strip()
        suffix = f": {detail}" if detail else ""
        raise StateError(f"archive command failed{suffix}")
    git_command(root, "add", "openspec")
    quiet = subprocess.run(
        ["git", "diff", "--cached", "--quiet"],
        cwd=root,
        check=False,
    )
    if quiet.returncode == 0:
        raise StateError("archive command produced no staged OpenSpec changes")
    git_command(
        root,
        "commit",
        "-m",
        f"chore(openspec): archive {change} ({feature_sha[:12]})",
        "-m",
        f"OpenSpec-Change: {change}",
        "-m",
        f"Feature-Merge-SHA: {feature_sha}",
    )


def prepare_archive(root: Path, change: str, feature_sha: str) -> dict[str, str]:
    """Commit the archive locally. Do not push or open a pull request."""
    git_command(root, "rev-parse", "--verify", "HEAD")
    branch = archive_branch_name(change, feature_sha)
    active = root / "openspec" / "changes" / change
    if git_ref_exists(root, f"refs/heads/{branch}"):
        git_command(root, "switch", branch)
        message = git_command(root, "log", "-1", "--format=%B")
        if active.exists() or f"chore(openspec): archive {change}" not in message:
            if not active.exists():
                raise StateError("archive command produced no staged OpenSpec changes")
            commit_archive(root, change, feature_sha)
        base = archive_base_branch(root, branch)
    else:
        current = git_command(root, "rev-parse", "--abbrev-ref", "HEAD")
        if current in ("HEAD", branch) or not current:
            raise StateError("archive requires a named feature branch")
        git_command(root, "switch", "-c", branch)
        if not active.exists():
            raise StateError("archive command produced no staged OpenSpec changes")
        commit_archive(root, change, feature_sha)
        base = current
    commit = git_command(root, "rev-parse", "HEAD")
    message = git_command(root, "log", "-1", "--format=%B")
    if f"chore(openspec): archive {change}" not in message:
        raise StateError("archive command produced no staged OpenSpec changes")
    return {"base": base, "branch": branch, "commit": commit}


def release_tombstone(directory: Path, tombstone: Path) -> bool:
    """Finish a leftover cleanup, or report that no active state remains."""
    if tombstone.exists():
        if directory.exists():
            raise StateError("cleanup tombstone conflicts with active state")
        remove_tombstone(tombstone)
        return True
    return not directory.exists()


def require_archive_ready(root: Path, change: str) -> tuple[Path, dict[str, Any], str]:
    path, state = load_state(root, change)
    if state["status"] == "blocked" or state["active_task"] is not None:
        raise StateError("archive requires an idle active change")
    if state["stage"] not in ("pr_open", "awaiting_archive", "archived"):
        raise StateError("archive requires the feature pull request stage")
    if state["gates"]["g4"]["status"] != "passed":
        raise StateError("fresh G4 must pass before archive")
    feature_url = state["pull_request"]["url"]
    if not feature_url:
        raise StateError("feature pull request URL is required")
    return path, state, github_pull_request(feature_url)


def finish_archived(
    path: Path, state: dict[str, Any], directory: Path, tombstone: Path,
) -> None:
    save_state(path, state)
    try:
        os.replace(directory, tombstone)
    except OSError as error:
        raise StateError("cleanup preparation failed") from error
    remove_tombstone(tombstone)


def command_archive(args: argparse.Namespace, root: Path) -> None:
    directory = change_path(root, args.change)
    tombstone = cleanup_tombstone(root, args.change)
    if release_tombstone(directory, tombstone):
        return
    path, state, feature_sha = require_archive_ready(root, args.change)
    request = prepare_archive(root, args.change, feature_sha)
    finish_archived(path, state, directory, tombstone)
    print(
        f"archived {args.change} commit {request['commit']} "
        f"on {request['branch']} from {request['base']}"
    )


def command_cleanup(args: argparse.Namespace, root: Path) -> None:
    command_archive(args, root)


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
    gate.add_argument("--evidence-file")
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
    reset_rejected = commands.add_parser("reset-rejected-task-commit")
    reset_rejected.add_argument("change")
    reset_rejected.add_argument("--task", required=True)
    reset_rejected.add_argument(
        "--hard",
        action="store_true",
        help="discard rejected changes instead of a soft reset",
    )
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
    handoff.add_argument(
        "--summary-file",
        required=True,
        help=(
            "Markdown file with required sections in order: "
            + ", ".join(f"## {name}" for name in HANDOFF_SUMMARY_SECTIONS)
        ),
    )
    handoff.add_argument("--next-action", required=True)
    archive = commands.add_parser("archive")
    archive.add_argument("change")
    cleanup = commands.add_parser("cleanup")
    cleanup.add_argument("change")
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
