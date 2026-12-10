#!/usr/bin/env python3
"""Read-only validation of OpenSpec-Task commit trailers for completed tasks."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

# openspec: add-execution-modes-and-task-commits 2.3
TRAILER = re.compile(r"^OpenSpec-Task:\s*([^# \t]+)#([^ \t]+)\s*$")
_TASK_NUMBER = re.compile(r"^(\d+(?:\.\d+)+)\b")


class TaskCommitError(Exception):
    """An expected task-commit validation error."""


def run_openspec(args: list[str], root: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["openspec", *args],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise TaskCommitError("openspec executable unavailable") from error


def parse_apply_tasks(stdout: str) -> list[dict[str, Any]]:
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError as error:
        raise TaskCommitError("openspec apply returned invalid JSON") from error
    if not isinstance(payload, dict):
        raise TaskCommitError("openspec apply returned invalid JSON")
    tasks = payload.get("tasks")
    if not isinstance(tasks, list):
        raise TaskCommitError("openspec apply returned invalid JSON")
    parsed: list[dict[str, Any]] = []
    for task in tasks:
        if not isinstance(task, dict):
            raise TaskCommitError("openspec apply returned invalid JSON")
        parsed.append(task)
    return parsed


def canonical_task_id(task: dict[str, Any]) -> str:
    description = task.get("description")
    if not isinstance(description, str) or not description.strip():
        raise TaskCommitError("openspec apply returned invalid task description")
    match = _TASK_NUMBER.match(description.strip())
    if match is None:
        raise TaskCommitError("openspec apply task lacks canonical number")
    return match.group(1)


def completed_task_ids(tasks: list[dict[str, Any]]) -> list[str]:
    ids: list[str] = []
    for task in tasks:
        if not task.get("done"):
            continue
        ids.append(canonical_task_id(task))
    return ids


def commit_bodies(root: Path) -> list[str]:
    try:
        result = subprocess.run(
            ["git", "log", "--format=%B%x1e", "HEAD"],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise TaskCommitError("git executable unavailable") from error
    if result.returncode:
        raise TaskCommitError("git log failed")
    if not result.stdout:
        return []
    bodies = result.stdout.split("\x1e")
    if bodies and not bodies[-1]:
        bodies.pop()
    return bodies


def trailer_counts(bodies: list[str], change: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for body in bodies:
        for line in body.splitlines():
            match = TRAILER.fullmatch(line)
            if match is None:
                continue
            trailer_change, task_id = match.groups()
            if trailer_change != change:
                continue
            counts[task_id] = counts.get(task_id, 0) + 1
    return counts


def require_exact_task_trailer(root: Path, change: str, task_id: str) -> None:
    """Require exactly one reachable OpenSpec-Task trailer for one task."""
    counts = trailer_counts(commit_bodies(root), change)
    seen = counts.get(task_id, 0)
    if seen == 1:
        return
    if seen == 0:
        raise TaskCommitError(
            f"missing OpenSpec-Task trailer for completed task {task_id}"
        )
    raise TaskCommitError(
        f"duplicate OpenSpec-Task trailer for completed task {task_id}"
    )


def validate_change(root: Path, change: str) -> None:
    """Validate task-commit trailers for one change against reachable history."""
    result = run_openspec(["instructions", "apply", "--change", change, "--json"], root)
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        suffix = f": {detail}" if detail else ""
        raise TaskCommitError(f"openspec apply failed{suffix}")

    expected = completed_task_ids(parse_apply_tasks(result.stdout))
    if not expected:
        return

    counts = trailer_counts(commit_bodies(root), change)
    for task_id in expected:
        seen = counts.get(task_id, 0)
        if seen == 1:
            continue
        if seen == 0:
            raise TaskCommitError(
                f"missing OpenSpec-Task trailer for completed task {task_id}"
            )
        raise TaskCommitError(
            f"duplicate OpenSpec-Task trailer for completed task {task_id}"
        )


def list_changes(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list) and all(isinstance(item, dict) for item in payload):
        return payload
    if isinstance(payload, dict):
        changes = payload.get("changes")
        if isinstance(changes, list) and all(isinstance(item, dict) for item in changes):
            return changes
    raise TaskCommitError("openspec list returned invalid change data")


def active_change_names(root: Path) -> list[str]:
    result = run_openspec(["list", "--json"], root)
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        suffix = f": {detail}" if detail else ""
        raise TaskCommitError(f"openspec list failed{suffix}")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise TaskCommitError("openspec list returned invalid JSON") from error
    names: list[str] = []
    for item in list_changes(payload):
        name = item.get("name")
        if isinstance(name, str) and name:
            names.append(name)
    return names


def validate_active_changes(root: Path) -> None:
    """Validate task-commit trailers for every active OpenSpec change."""
    for change in active_change_names(root):
        validate_change(root, change)


def repo_root() -> Path:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            text=True,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise TaskCommitError("git executable unavailable") from error
    if result.returncode:
        raise TaskCommitError("must run inside a git repository")
    return Path(result.stdout.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser(
        "validate", help="validate one active change by change ID"
    )
    validate.add_argument("change")
    commands.add_parser(
        "validate-active",
        help="validate every active OpenSpec change (PR quality gate)",
    )
    args = parser.parse_args(argv)
    try:
        root = repo_root()
        if args.command == "validate":
            validate_change(root, args.change)
        else:
            validate_active_changes(root)
    except TaskCommitError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
