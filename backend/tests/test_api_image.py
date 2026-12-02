# openspec: t11-api-docker 2.1
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_dockerignore_names_excluded_inputs() -> None:
    text = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    for token in (
        ".git",
        ".venv",
        "backend/tests",
        "tests",
        "frontend",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".env*",
    ):
        assert token in text


def test_api_dockerfile_names_required_inputs() -> None:
    text = (ROOT / "infra" / "docker" / "api.Dockerfile").read_text(encoding="utf-8")
    bind_host = "0.0.0.0"  # noqa: S104
    for token in (
        "python:3.14-slim-bookworm",
        "ghcr.io/astral-sh/uv",
        "uv sync --frozen --no-dev --no-install-project",
        "uv sync --frozen --no-dev --no-editable",
        "backend/src",
        "backend/alembic.ini",
        "backend/alembic",
        "--mount=type=cache,target=/root/.cache/uv",
        "groupadd --gid 10001",
        "useradd --uid 10001 --gid 10001",
        "USER 10001:10001",
        "/app/.venv/bin",
        "app.main:create_app",
        "--factory",
        bind_host,
        "--proxy-headers",
        "127.0.0.1",
        "8000",
    ):
        assert token in text
    assert "/health" not in text
    assert text.index("--no-install-project") < text.index("backend/src")
    assert text.index("backend/src") < text.index("--no-editable")
