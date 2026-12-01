#!/usr/bin/env python3
"""Reset a rejected hard-mode task implementation commit from the branch."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# openspec: add-execution-modes-and-task-commits 1.3
TRAILER = re.compile(r"^OpenSpec-Task:\s*([^# \t]+)#([^ \t]+)\s*$")


class ResetRejectedTaskCommitError(Exception):
    """An expected reset error."""


def now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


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
        raise ResetRejectedTaskCommitError("git executable unavailable") from error
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        suffix = f": {detail}" if detail else ""
        raise ResetRejectedTaskCommitError(f"git {' '.join(args)} failed{suffix}")
    return result.stdout.strip()


def commit_records(root: Path) -> list[tuple[str, str]]:
    """Return (sha, body) pairs from HEAD backward."""
    stdout = git_command(root, "log", "--format=%H%x1f%B%x1e", "HEAD")
    if not stdout:
        return []
    records = stdout.split("\x1e")
    if records and not records[-1]:
        records.pop()
    parsed: list[tuple[str, str]] = []
    for record in records:
        sha, _, body = record.partition("\x1f")
        if not sha:
            continue
        parsed.append((sha, body))
    return parsed


def newest_rejected_commit(root: Path, change: str, task_id: str) -> str | None:
    for sha, body in commit_records(root):
        for line in body.splitlines():
            match = TRAILER.fullmatch(line)
            if match is None:
                continue
            if match.group(1) == change and match.group(2) == task_id:
                return sha
    return None


def write_reset_evidence(
    root: Path,
    change: str,
    task_id: str,
    *,
    mode: str,
    rejected_commit: str,
    task_base: str,
) -> Path:
    evidence_dir = root / ".sdd" / change / "superpowers" / "tasks" / task_id
    evidence_dir.mkdir(parents=True, exist_ok=True)
    stamp = now().replace(":", "").replace("+", "")
    evidence_file = evidence_dir / f"reset-{stamp}.md"
    evidence_file.write_text(
        "\n".join([
            f"Reset mode: {mode.upper()}",
            f"Rejected commit: {rejected_commit}",
            f"Task base: {task_base}",
            f"OpenSpec-Task: {change}#{task_id}",
            f"Recorded: {now()}",
            "",
        ]),
        encoding="utf-8",
    )
    return evidence_file


def reset_rejected_task_commit(
    root: Path,
    change: str,
    task_id: str,
    *,
    hard: bool = False,
) -> dict[str, Any]:
    """Remove the newest reachable rejected commit for one task trailer."""
    rejected = newest_rejected_commit(root, change, task_id)
    if rejected is None:
        raise ResetRejectedTaskCommitError(
            "no reachable rejected commit with matching OpenSpec-Task trailer"
        )
    try:
        task_base = git_command(root, "rev-parse", f"{rejected}^")
    except ResetRejectedTaskCommitError as error:
        raise ResetRejectedTaskCommitError(
            "rejected task commit has no parent; cannot compute task base"
        ) from error
    mode = "hard" if hard else "soft"
    git_command(root, "reset", f"--{mode}", task_base)
    evidence_file = write_reset_evidence(
        root,
        change,
        task_id,
        mode=mode,
        rejected_commit=rejected,
        task_base=task_base,
    )
    return {
        "rejected_commit": rejected,
        "task_base": task_base,
        "mode": mode,
        "evidence_file": str(evidence_file),
    }


def repo_root() -> Path:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            text=True,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise ResetRejectedTaskCommitError("git executable unavailable") from error
    if result.returncode:
        raise ResetRejectedTaskCommitError("must run inside a git repository")
    return Path(result.stdout.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("change")
    parser.add_argument("--task", required=True)
    parser.add_argument(
        "--hard",
        action="store_true",
        help="discard rejected changes instead of retaining them with a soft reset",
    )
    args = parser.parse_args(argv)
    try:
        root = repo_root()
        reset_rejected_task_commit(
            root, args.change, args.task, hard=args.hard
        )
    except ResetRejectedTaskCommitError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())