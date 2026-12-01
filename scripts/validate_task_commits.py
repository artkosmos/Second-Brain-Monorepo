#!/usr/bin/env python3
"""Read-only validation of OpenSpec-Task commit trailers for completed tasks."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

# openspec: add-execution-modes-and-task-commits 2.2
TRAILER = re.compile(r"^OpenSpec-Task:\s*([^# \t]+)#([^ \t]+)\s*$")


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


def completed_task_ids(tasks: list[dict[str, Any]]) -> list[str]:
    ids: list[str] = []
    for task in tasks:
        if not task.get("done"):
            continue
        task_id = task.get("id")
        if not isinstance(task_id, str) or not task_id:
            raise TaskCommitError("openspec apply returned invalid task id")
        ids.append(task_id)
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
