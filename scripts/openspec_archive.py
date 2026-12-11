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


class ArchiveError(Exception):
    """An expected archive command error."""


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
    total = change.get("totalTasks")
    completed = change.get("completedTasks")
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
    if len(matches) != 1 or matches[0].get("status") != "complete":
        raise ArchiveError("expected exactly one matching complete change")
    total, completed = task_counts(matches[0])
    if completed != total:
        raise ArchiveError("active change has incomplete tasks")


def archive_result(payload: Any, change: str, root: Path) -> None:
    if not isinstance(payload, dict):
        raise ArchiveError("openspec archive returned invalid JSON")
    archived: Any = payload.get("archive")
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


def git(root: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", *args], cwd=root, text=True, capture_output=True, check=False
        )
    except OSError as error:
        raise ArchiveError("git executable unavailable") from error
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        suffix = f": {detail}" if detail else ""
        raise ArchiveError(f"git {args[0]} failed{suffix}")
    return result.stdout.strip()


def archive_subject(change: str) -> str:
    return f"chore(openspec): archive {change}"


PATTERNS_PATH = "openspec/project-patterns.md"


def require_patterns_committed(root: Path) -> None:
    """Refuse archive while the patterns file still has uncommitted changes."""
    status = git(root, "status", "--porcelain", "--", PATTERNS_PATH)
    if status:
        raise ArchiveError(
            "uncommitted openspec/project-patterns.md; "
            "commit the rollup before archive"
        )


# openspec: sdd-flow-simplify 4.1 4.5
def commit_archive(root: Path, change: str) -> str:
    """Archive the change and commit `openspec/`, not project patterns."""
    require_patterns_committed(root)
    archive_change(root, change)
    paths = ["openspec"]
    git(root, "add", "--", *paths)
    staged = subprocess.run(
        ["git", "diff", "--cached", "--quiet", "--", "openspec"], cwd=root, check=False
    )
    if staged.returncode == 0:
        raise ArchiveError("archive produced no staged OpenSpec changes")
    git(
        root, "commit", "-q", "-m", archive_subject(change),
        "-m", f"OpenSpec-Change: {change}", "--", *paths,
    )
    return git(root, "rev-parse", "HEAD")


# openspec: sdd-flow-simplify 4.1
def unarchive_change(root: Path, change: str) -> str:
    """Revert the newest archive commit of the change; return the revert SHA."""
    if not CHANGE_ID.fullmatch(change):
        raise ArchiveError("invalid OpenSpec change ID")
    if (root / "openspec" / "changes" / change).is_dir():
        raise ArchiveError(f"change {change} is not archived")
    subject = archive_subject(change)
    archive_commit = next(
        (
            sha
            for sha, _, line_subject in (
                line.partition("\x00")
                for line in git(root, "log", "--format=%H%x00%s", "HEAD").splitlines()
            )
            if line_subject == subject
        ),
        None,
    )
    if archive_commit is None:
        raise ArchiveError(f"no archive commit for change {change}")
    try:
        git(root, "revert", "--no-edit", archive_commit)
    except ArchiveError:
        subprocess.run(
            ["git", "revert", "--abort"], cwd=root, capture_output=True, check=False
        )
        raise
    if not (root / "openspec" / "changes" / change).is_dir():
        raise ArchiveError(f"revert did not restore openspec/changes/{change}")
    return git(root, "rev-parse", "HEAD")


CHANGE_MARKER = re.compile(r"(?m)^OpenSpec-Change:[ \t]*(\S*)[ \t]*$")
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


# openspec: sdd-flow-simplify 4.1
def check_pull_request(root: Path, body: str) -> str:
    """Require the change named in a PR body to be archived; return its ID."""
    text = HTML_COMMENT.sub("", body.replace("\r\n", "\n"))
    markers = CHANGE_MARKER.findall(text)
    if len(markers) != 1:
        raise ArchiveError(
            "PR body needs exactly one OpenSpec-Change line outside comments"
        )
    change = markers[0]
    if change == "none":
        return change
    if not CHANGE_ID.fullmatch(change):
        raise ArchiveError(f"invalid change ID in OpenSpec-Change: {change!r}")
    if (root / "openspec" / "changes" / change).exists():
        raise ArchiveError(
            f"change {change} is still active; archive it before merge"
        )
    archive_root = root / "openspec" / "changes" / "archive"
    archived_name = re.compile(rf"(?:\d{{4}}-\d{{2}}-\d{{2}}-)?{re.escape(change)}")
    if not archive_root.is_dir() or not any(
        item.is_dir() and archived_name.fullmatch(item.name)
        for item in archive_root.iterdir()
    ):
        raise ArchiveError(f"no archive directory for change {change}")
    return change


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
    archive = commands.add_parser(
        "archive", help="archive a complete change in its own commit"
    )
    archive.add_argument("change")
    unarchive = commands.add_parser(
        "unarchive", help="revert the newest archive commit of a change"
    )
    unarchive.add_argument("change")
    check_pr = commands.add_parser(
        "check-pr", help="fail unless the change named in a PR body is archived"
    )
    check_pr.add_argument("--body", required=True)
    args = parser.parse_args(argv)
    try:
        root = repo_root()
        if args.command == "archive":
            commit = commit_archive(root, args.change)
            print(f"archived {args.change} in commit {commit}")
        elif args.command == "unarchive":
            commit = unarchive_change(root, args.change)
            print(f"restored {args.change} in commit {commit}")
        else:
            change = check_pull_request(root, args.body)
            print(f"archive check passed for OpenSpec-Change: {change}")
    except ArchiveError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
