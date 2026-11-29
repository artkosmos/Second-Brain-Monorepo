#!/usr/bin/env python3
"""Fail-closed helper for deterministic OpenSpec archiving."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any


CHANGE_ID = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$")
MARKER = "OpenSpec-Change:"


class ArchiveError(Exception):
    """An expected archive command error."""


def extract_change(body: str) -> str:
    """Extract the sole, exact OpenSpec marker from untrusted PR body text."""
    markers = [
        line[len(MARKER):].strip()
        for line in body.splitlines()
        if line.startswith(MARKER)
    ]
    if len(markers) != 1:
        raise ArchiveError("expected exactly one OpenSpec-Change marker")
    change = markers[0]
    if change == "none":
        return change
    if (
        not change
        or change == "<change-id-or-none>"
        or any(character.isspace() for character in change)
        or not CHANGE_ID.fullmatch(change)
    ):
        raise ArchiveError("invalid OpenSpec change ID")
    return change


def parse_json(output: str, context: str) -> Any:
    try:
        return json.loads(output)
    except json.JSONDecodeError as error:
        raise ArchiveError(f"{context} returned invalid JSON") from error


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
        raise ArchiveError("openspec executable unavailable") from error


def require_success(result: subprocess.CompletedProcess[str], command: str) -> None:
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        suffix = f": {detail}" if detail else ""
        raise ArchiveError(f"openspec {command} failed{suffix}")


def list_changes(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list) and all(isinstance(item, dict) for item in payload):
        return payload
    if isinstance(payload, dict):
        changes = payload.get("changes")
        if isinstance(changes, list) and all(isinstance(item, dict) for item in changes):
            return changes
    raise ArchiveError("openspec list returned invalid change data")


def task_counts(change: dict[str, Any]) -> tuple[int, int]:
    tasks = change.get("tasks")
    if not isinstance(tasks, dict):
        raise ArchiveError("active change has invalid task counts")
    total = tasks.get("total")
    completed = tasks.get("completed", tasks.get("complete"))
    if (
        type(total) is not int
        or type(completed) is not int
        or total < 0
        or completed < 0
        or completed > total
    ):
        raise ArchiveError("active change has invalid task counts")
    return total, completed


def active_change(root: Path, change: str) -> None:
    result = run_openspec(["list", "--json"], root)
    require_success(result, "list")
    changes = list_changes(parse_json(result.stdout, "openspec list"))
    matches = [item for item in changes if item.get("name") == change]
    if len(matches) != 1 or matches[0].get("status") not in {
        "active", "in-progress", "in_progress",
    }:
        raise ArchiveError("expected exactly one matching active change")
    total, completed = task_counts(matches[0])
    if completed != total:
        raise ArchiveError("active change has incomplete tasks")


def archive_result(payload: Any, change: str, root: Path) -> None:
    if not isinstance(payload, dict):
        raise ArchiveError("openspec archive returned invalid JSON")
    archived: Any = payload.get("archived", payload.get("archive", payload))
    if not isinstance(archived, dict):
        raise ArchiveError("openspec archive returned invalid result")
    name = archived.get("change", archived.get("name"))
    archived_as = archived.get("archivedAs")
    path = archived.get("path")
    if name != change or not isinstance(archived_as, str) or not isinstance(path, str):
        raise ArchiveError("openspec archive returned invalid result")
    if archived_as != change and not re.fullmatch(
        rf"\d{{4}}-\d{{2}}-\d{{2}}-{re.escape(change)}", archived_as
    ):
        raise ArchiveError("openspec archive returned unsafe archive path")
    archive_root = (root / "openspec" / "changes" / "archive").resolve()
    archived_path = (root / path).resolve()
    try:
        relative_path = archived_path.relative_to(archive_root)
    except ValueError as error:
        raise ArchiveError("openspec archive returned unsafe archive path") from error
    if not relative_path.parts or archived_path.name != archived_as:
        raise ArchiveError("openspec archive returned unsafe archive path")


def archive_change(root: Path, change: str) -> None:
    """Archive one validated, complete change without writing outside a branch."""
    if not CHANGE_ID.fullmatch(change):
        raise ArchiveError("invalid OpenSpec change ID")
    change_dir = root / "openspec" / "changes" / change
    if not change_dir.is_dir() or change_dir.is_symlink():
        raise ArchiveError("expected exactly one change directory")
    active_change(root, change)

    validation = run_openspec(["validate", change, "--strict"], root)
    require_success(validation, f"validate {change}")

    result = run_openspec(["archive", change, "--yes", "--json"], root)
    require_success(result, f"archive {change}")
    archive_result(parse_json(result.stdout, "openspec archive"), change, root)

    validation = run_openspec(["validate", "--all", "--strict"], root)
    require_success(validation, "validate --all")


def repo_root() -> Path:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            text=True,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise ArchiveError("git executable unavailable") from error
    if result.returncode:
        raise ArchiveError("must run inside a git repository")
    return Path(result.stdout.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    extract = commands.add_parser("extract-change")
    extract.add_argument("--body-file", type=Path, required=True)
    archive = commands.add_parser("archive")
    archive.add_argument("change")
    args = parser.parse_args(argv)
    try:
        if args.command == "extract-change":
            try:
                body = args.body_file.read_text(encoding="utf-8")
            except OSError as error:
                raise ArchiveError("cannot read PR body file") from error
            print(extract_change(body))
        else:
            archive_change(repo_root(), args.change)
    except ArchiveError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
