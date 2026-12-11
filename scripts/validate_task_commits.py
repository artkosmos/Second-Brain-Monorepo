#!/usr/bin/env python3
"""Read-only validation of OpenSpec-Task commit trailers for completed tasks."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

# openspec: add-execution-modes-and-task-commits 2.3
TRAILER = re.compile(r"^OpenSpec-Task:\s*([^# \t]+)#([^ \t]+)\s*$")
_TASK_NUMBER = re.compile(r"^(\d+(?:\.\d+)+)\b")
_SECTION = re.compile(r"^(\d+)\.")
CHECKED_TASK = re.compile(r"(?m)^\s*- \[[xX]\] (\d+(?:\.\d+)+)\b")
ARCHIVE_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}-")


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


def section_of(task_id: str) -> str | None:
    """Return the `## N` number for a `N.M` task id."""
    match = _SECTION.match(task_id)
    if match is None:
        return None
    return match.group(1)


def trailers_by_commit(bodies: list[str], change: str) -> list[list[str]]:
    """Task ids for `change` in each reachable commit, newest first."""
    grouped: list[list[str]] = []
    for body in bodies:
        ids: list[str] = []
        for line in body.splitlines():
            match = TRAILER.fullmatch(line)
            if match is None:
                continue
            trailer_change, task_id = match.groups()
            if trailer_change == change:
                ids.append(task_id)
        grouped.append(ids)
    return grouped


def trailer_counts(bodies: list[str], change: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for ids in trailers_by_commit(bodies, change):
        for task_id in ids:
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


def validate_change(
    root: Path, change: str, *, section_commit: bool = True
) -> None:
    """Validate task-commit trailers for one change against reachable history."""
    result = run_openspec(["instructions", "apply", "--change", change, "--json"], root)
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        suffix = f": {detail}" if detail else ""
        raise TaskCommitError(f"openspec apply failed{suffix}")

    require_trailers(
        root,
        change,
        completed_task_ids(parse_apply_tasks(result.stdout)),
        section_commit=section_commit,
    )


def require_trailers(
    root: Path, change: str, expected: list[str], *, section_commit: bool = True
) -> None:
    """Require each expected id once. The agent also requires one commit per section."""
    if not expected:
        return

    grouped = trailers_by_commit(commit_bodies(root), change)
    for ids in grouped:
        sections: set[str] = set()
        for task_id in ids:
            section = section_of(task_id)
            if section is not None:
                sections.add(section)
        if len(sections) > 1:
            raise TaskCommitError(
                "commit mixes OpenSpec sections " + " and ".join(sorted(sections))
            )

    counts: dict[str, int] = {}
    for ids in grouped:
        for task_id in ids:
            counts[task_id] = counts.get(task_id, 0) + 1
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

    if not section_commit:
        return
    by_section: dict[str, list[str]] = {}
    for task_id in expected:
        section = section_of(task_id)
        if section is None:
            continue
        by_section.setdefault(section, []).append(task_id)
    for section, ids in by_section.items():
        holders = [
            commit_ids
            for commit_ids in grouped
            if any(task_id in commit_ids for task_id in ids)
        ]
        if len(holders) != 1:
            raise TaskCommitError(f"section {section} tasks must share one commit")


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


# openspec: sdd-flow-simplify 1.2
def archived_changes(root: Path, base: str) -> dict[str, Path]:
    """Map change IDs to archive directories that the branch added since base."""
    try:
        result = subprocess.run(
            [
                "git", "diff", "--name-only", "--diff-filter=A", f"{base}...HEAD",
                "--", "openspec/changes/archive/",
            ],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise TaskCommitError("git executable unavailable") from error
    if result.returncode:
        raise TaskCommitError(f"git diff against base {base} failed")
    changes: dict[str, Path] = {}
    for line in result.stdout.splitlines():
        parts = Path(line).parts
        if len(parts) < 5 or parts[4] != "tasks.md":
            continue
        name = parts[3]
        change = ARCHIVE_NAME.sub("", name)
        changes[change] = root / "openspec" / "changes" / "archive" / name
    return changes


def checked_task_ids(tasks_file: Path) -> list[str]:
    try:
        text = tasks_file.read_text(encoding="utf-8")
    except OSError as error:
        raise TaskCommitError(f"cannot read {tasks_file}") from error
    return CHECKED_TASK.findall(text)


def validate_active_changes(
    root: Path, base: str | None = None, *, section_commit: bool = True
) -> None:
    """Validate active changes, plus changes the branch archived since base.

    `section_commit` is the agent rule that every closed task of a `## N`
    section shares one commit. CI passes false so a later human commit does
    not fail the pull request. Missing, duplicate, and mixed-section trailers
    still fail.
    """
    for change in active_change_names(root):
        validate_change(root, change, section_commit=section_commit)
    if not base:
        return
    for change, directory in sorted(archived_changes(root, base).items()):
        require_trailers(
            root,
            change,
            checked_task_ids(directory / "tasks.md"),
            section_commit=section_commit,
        )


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
    active = commands.add_parser(
        "validate-active",
        help="validate every active OpenSpec change (PR quality gate)",
    )
    active.add_argument(
        "--base",
        help=(
            "also validate changes archived since this ref; "
            "defaults to origin/$GITHUB_BASE_REF when set"
        ),
    )
    active.add_argument(
        "--no-section-commit",
        action="store_true",
        help=(
            "do not fail when one section's tasks span more than one commit; "
            "CI uses this, the agent gate does not"
        ),
    )
    args = parser.parse_args(argv)
    try:
        root = repo_root()
        if args.command == "validate":
            validate_change(root, args.change)
        else:
            base_ref = os.environ.get("GITHUB_BASE_REF")
            base = args.base or (f"origin/{base_ref}" if base_ref else None)
            validate_active_changes(
                root, base, section_commit=not args.no_section_commit
            )
    except TaskCommitError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
