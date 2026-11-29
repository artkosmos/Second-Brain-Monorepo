#!/usr/bin/env python3
"""Validate and reproduce an existing OpenSpec archive branch."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable


class RecoveryError(Exception):
    """An expected recovery validation error."""


def git(
    root: Path, *arguments: str, check: bool = True
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", *arguments], cwd=root, text=True, capture_output=True, check=False
    )
    if check and result.returncode:
        raise RecoveryError(f"git {' '.join(arguments[:2])} failed")
    return result


def require_ancestor(root: Path, ancestor: str, descendant: str, message: str) -> None:
    if git(root, "merge-base", "--is-ancestor", ancestor, descendant, check=False).returncode:
        raise RecoveryError(message)


def commit_trailers(root: Path, commit: str) -> dict[str, list[str]]:
    body = git(root, "show", "-s", "--format=%B", commit).stdout
    trailers: dict[str, list[str]] = {}
    for line in body.splitlines():
        match = re.fullmatch(
            r"(OpenSpec-Change|Feature-Merge-SHA|Archive-Base-SHA): (.+)", line
        )
        if match:
            trailers.setdefault(match.group(1), []).append(match.group(2))
    return trailers


def validate_provenance(
    root: Path,
    change: str,
    feature_sha: str,
    base_sha: str,
    archive_sha: str,
    main_ref: str,
) -> None:
    """Validate immutable provenance and allowed archive tree changes."""
    parent_line = git(root, "rev-list", "--parents", "-n", "1", archive_sha).stdout.split()
    if len(parent_line) != 2 or parent_line[1] != base_sha:
        raise RecoveryError("archive commit must have exactly the declared base parent")
    expected = {
        "OpenSpec-Change": [change],
        "Feature-Merge-SHA": [feature_sha],
        "Archive-Base-SHA": [base_sha],
    }
    if commit_trailers(root, archive_sha) != expected:
        raise RecoveryError("archive commit trailers do not match provenance")
    require_ancestor(
        root, feature_sha, base_sha, "feature SHA is not an ancestor of archive base"
    )
    require_ancestor(
        root, base_sha, main_ref, "archive base is not an ancestor of current main"
    )

    changed = git(
        root, "diff", "--name-only", "--diff-filter=ACDMRTUXB", base_sha, archive_sha
    ).stdout.splitlines()
    active_prefix = f"openspec/changes/{change}/"
    archive_pattern = re.compile(
        rf"openspec/changes/archive/\d{{4}}-\d{{2}}-\d{{2}}-{re.escape(change)}/"
    )
    allowed = (
        lambda path: path.startswith(active_prefix)
        or bool(archive_pattern.match(path))
        or path.startswith("openspec/specs/")
    )
    if not changed or any(not allowed(path) for path in changed):
        raise RecoveryError("archive commit contains a disallowed changed path")
    if git(
        root, "cat-file", "-e", f"{archive_sha}:openspec/changes/{change}",
        check=False,
    ).returncode == 0:
        raise RecoveryError("archive tree still contains the active change")
    names = git(root, "ls-tree", "-r", "--name-only", archive_sha).stdout.splitlines()
    archive_roots = {
        "/".join(path.split("/")[:4])
        for path in names if archive_pattern.match(path)
    }
    if len(archive_roots) != 1:
        raise RecoveryError("archive tree lacks exactly one dated archive")


def default_archive_runner(worktree: Path, change: str) -> None:
    script = worktree / "scripts" / "openspec_archive.py"
    result = subprocess.run(
        [sys.executable, str(script), "archive", change],
        cwd=worktree,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise RecoveryError("archive reproduction command failed")


def require_reproduced_tree(
    root: Path,
    change: str,
    base_sha: str,
    archive_sha: str,
    archive_runner: Callable[[Path, str], None] = default_archive_runner,
) -> None:
    """Re-run archive at the declared base and compare the exact Git tree."""
    temporary = Path(tempfile.mkdtemp(prefix="openspec-archive-reproduce-"))
    added = False
    try:
        git(root, "worktree", "add", "--detach", str(temporary), base_sha)
        added = True
        archive_runner(temporary, change)
        git(temporary, "add", "-A", "openspec")
        reproduced = git(temporary, "write-tree").stdout.strip()
        expected = git(root, "rev-parse", f"{archive_sha}^{{tree}}").stdout.strip()
        if reproduced != expected:
            raise RecoveryError("reproduced archive tree does not match branch tree")
    finally:
        if added:
            git(root, "worktree", "remove", "--force", str(temporary), check=False)
        shutil.rmtree(temporary, ignore_errors=True)


def require_strict_validation(root: Path, archive_sha: str) -> None:
    temporary = Path(tempfile.mkdtemp(prefix="openspec-archive-validate-"))
    added = False
    try:
        git(root, "worktree", "add", "--detach", str(temporary), archive_sha)
        added = True
        result = subprocess.run(
            ["openspec", "validate", "--all", "--strict"],
            cwd=temporary,
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode:
            raise RecoveryError("archive branch fails strict OpenSpec validation")
    finally:
        if added:
            git(root, "worktree", "remove", "--force", str(temporary), check=False)
        shutil.rmtree(temporary, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--change", required=True)
    parser.add_argument("--feature-sha", required=True)
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--archive-sha", required=True)
    parser.add_argument("--main-ref", default="origin/main")
    parser.add_argument("--branch-ref")
    args = parser.parse_args(argv)
    try:
        root = args.repo.resolve()
        if args.branch_ref:
            branch_sha = git(root, "rev-parse", args.branch_ref).stdout.strip()
            if branch_sha != args.archive_sha:
                raise RecoveryError("archive branch head does not match expected SHA")
        validate_provenance(
            root,
            args.change,
            args.feature_sha,
            args.base_sha,
            args.archive_sha,
            args.main_ref,
        )
        require_strict_validation(root, args.archive_sha)
        require_reproduced_tree(root, args.change, args.base_sha, args.archive_sha)
    except (OSError, RecoveryError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
