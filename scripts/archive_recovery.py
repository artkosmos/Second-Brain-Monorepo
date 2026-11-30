#!/usr/bin/env python3
"""Validate and reproduce an existing OpenSpec archive branch."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from datetime import date
from pathlib import Path


class RecoveryError(Exception):
    """An expected recovery validation error."""


CHANGE_NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?")
DATE_PREFIX = re.compile(r"(\d{4}-\d{2}-\d{2})-.+")
ARCHIVE_PREFIX = "openspec/changes/archive/"


def expected_archive_name(change: str, archive_date: str | None = None) -> str:
    if not CHANGE_NAME.fullmatch(change):
        raise RecoveryError("archive path trailer is unsafe or mismatched")
    prefix = DATE_PREFIX.fullmatch(change)
    if prefix:
        try:
            date.fromisoformat(prefix.group(1))
        except ValueError as error:
            raise RecoveryError("archive path trailer has an invalid date") from error
        return change
    if archive_date is None:
        raise RecoveryError("archive path trailer is unsafe or mismatched")
    try:
        normalized = date.fromisoformat(archive_date).isoformat()
    except ValueError as error:
        raise RecoveryError("archive path trailer has an invalid date") from error
    return f"{normalized}-{change}"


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
            r"(OpenSpec-Change|Feature-Merge-SHA|Archive-Base-SHA|"
            r"OpenSpec-Archive-Path): (.+)",
            line,
        )
        if match:
            trailers.setdefault(match.group(1), []).append(match.group(2))
    return trailers


def validate_archive_path(change: str, archive_path: str) -> str:
    if not archive_path.startswith(ARCHIVE_PREFIX):
        raise RecoveryError("archive path trailer is unsafe or mismatched")
    archived_name = archive_path.removeprefix(ARCHIVE_PREFIX)
    date_prefix = re.fullmatch(r"(\d{4}-\d{2}-\d{2})-.+", archived_name)
    archive_date = date_prefix.group(1) if date_prefix else None
    if archived_name != expected_archive_name(change, archive_date):
        raise RecoveryError("archive path trailer is unsafe or mismatched")
    return archive_path


def discover_archive_path(root: Path, change: str) -> str:
    """Find the one safe, OpenSpec-valid archive directory for ``change``."""
    archive_root = root / "openspec" / "changes" / "archive"
    if archive_root.is_symlink() or (
        archive_root.exists() and not archive_root.is_dir()
    ):
        raise RecoveryError("archive root is unsafe")
    if not archive_root.exists():
        raise RecoveryError("missing archive directory")

    candidates: list[str] = []
    for entry in archive_root.iterdir():
        if entry.name != change and not entry.name.endswith(f"-{change}"):
            continue
        if entry.is_symlink() or not entry.is_dir():
            raise RecoveryError("archive directory is unsafe")
        candidates.append(validate_archive_path(change, f"{ARCHIVE_PREFIX}{entry.name}"))

    if not candidates:
        raise RecoveryError("missing archive directory")
    if len(candidates) != 1:
        raise RecoveryError("ambiguous archive directory")
    return candidates[0]


def validate_provenance(
    root: Path,
    change: str,
    feature_sha: str,
    base_sha: str,
    archive_sha: str,
    main_ref: str,
) -> str:
    """Validate immutable provenance and allowed archive tree changes."""
    parent_line = git(root, "rev-list", "--parents", "-n", "1", archive_sha).stdout.split()
    if len(parent_line) != 2 or parent_line[1] != base_sha:
        raise RecoveryError("archive commit must have exactly the declared base parent")
    expected = {
        "OpenSpec-Change": [change],
        "Feature-Merge-SHA": [feature_sha],
        "Archive-Base-SHA": [base_sha],
        "OpenSpec-Archive-Path": [],
    }
    trailers = commit_trailers(root, archive_sha)
    archive_paths = trailers.get("OpenSpec-Archive-Path", [])
    if len(archive_paths) != 1:
        raise RecoveryError("archive commit trailers lack one archive path")
    archive_path = validate_archive_path(change, archive_paths[0])
    expected["OpenSpec-Archive-Path"] = [archive_path]
    if trailers != expected:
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
    archive_pattern = re.compile(rf"{re.escape(archive_path)}/")
    names = git(root, "ls-tree", "-r", "--name-only", archive_sha).stdout.splitlines()
    archive_roots = {
        "/".join(path.split("/")[:4])
        for path in names if archive_pattern.match(path)
    }
    if archive_roots != {archive_path}:
        raise RecoveryError("recorded archive path does not match branch tree")
    allowed = (
        lambda path: path.startswith(active_prefix)
        or path.startswith(f"{archive_path}/")
        or path.startswith("openspec/specs/")
    )
    if not changed or any(not allowed(path) for path in changed):
        raise RecoveryError("archive commit contains a disallowed changed path")
    if git(
        root, "cat-file", "-e", f"{archive_sha}:openspec/changes/{change}",
        check=False,
    ).returncode == 0:
        raise RecoveryError("archive tree still contains the active change")
    return archive_path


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


def default_strict_validator(worktree: Path) -> None:
    result = subprocess.run(
        ["openspec", "validate", "--all", "--strict"],
        cwd=worktree,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise RecoveryError("normalized archive reproduction fails strict validation")


def archive_entries(archive_root: Path) -> set[str]:
    if not archive_root.exists():
        return set()
    if not archive_root.is_dir() or archive_root.is_symlink():
        raise RecoveryError("archive root is unsafe")
    return {entry.name for entry in archive_root.iterdir()}


def normalize_generated_archive(
    worktree: Path,
    change: str,
    archive_path: str,
    before: set[str],
    current_date: str,
) -> None:
    archive_root = worktree / "openspec" / "changes" / "archive"
    expected = worktree / archive_path
    after = archive_entries(archive_root)
    generated_names = after - before
    if expected.name in before:
        raise RecoveryError("recorded archive path collision")
    if expected.name in generated_names and len(generated_names) > 1:
        raise RecoveryError("recorded archive path collision")
    if len(generated_names) != 1:
        raise RecoveryError("missing or ambiguous generated archive directory")
    generated = archive_root / next(iter(generated_names))
    generated_name = expected_archive_name(change, current_date)
    if (
        not generated.is_dir()
        or generated.is_symlink()
        or generated.name != generated_name
    ):
        raise RecoveryError("generated archive directory is unsafe or mismatched")
    if generated != expected:
        if expected.exists() or expected.is_symlink():
            raise RecoveryError("recorded archive path collision")
        generated.rename(expected)


def require_reproduced_tree(
    root: Path,
    change: str,
    base_sha: str,
    archive_sha: str,
    archive_path: str,
    archive_runner: Callable[[Path, str], None] = default_archive_runner,
    strict_validator: Callable[[Path], None] = default_strict_validator,
    current_date: str | None = None,
) -> None:
    """Re-run archive at the declared base and compare the exact Git tree."""
    temporary = Path(tempfile.mkdtemp(prefix="openspec-archive-reproduce-"))
    added = False
    try:
        git(root, "worktree", "add", "--detach", str(temporary), base_sha)
        added = True
        before = archive_entries(temporary / "openspec" / "changes" / "archive")
        archive_runner(temporary, change)
        normalize_generated_archive(
            temporary,
            change,
            archive_path,
            before,
            current_date or date.today().isoformat(),
        )
        strict_validator(temporary)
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
        archive_path = validate_provenance(
            root,
            args.change,
            args.feature_sha,
            args.base_sha,
            args.archive_sha,
            args.main_ref,
        )
        require_strict_validation(root, args.archive_sha)
        require_reproduced_tree(
            root, args.change, args.base_sha, args.archive_sha, archive_path
        )
    except (OSError, RecoveryError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
