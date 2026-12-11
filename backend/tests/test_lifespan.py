# openspec: t03-feature-modules 4.3
# openspec: t11-api-docker 1.2
# openspec: t21-async-sqlalchemy 2.1
# openspec: t21-async-sqlalchemy 4.1
from pathlib import Path
from typing import Literal

import pytest
from alembic.config import Config
from sqlalchemy.pool import NullPool

from app.core.db import create_engine_and_session_factory, create_migration_engine
from app.core.settings import load_settings
from app.main import create_app, resolve_alembic_ini

type AppEnv = Literal["dev", "staging", "prod"]


@pytest.mark.parametrize("app_env", ["dev", "staging", "prod"])
async def test_lifespan_runs_alembic_check_only_in_dev(
    monkeypatch: pytest.MonkeyPatch,
    app_env: AppEnv,
) -> None:
    calls: list[object] = []

    def spy_check(config: object) -> None:
        calls.append(config)

    monkeypatch.setattr("app.main.check", spy_check)

    if app_env == "prod":
        settings = load_settings().model_copy(
            update={"app_env": app_env, "jwt_cookie_secure": True}
        )
    else:
        settings = load_settings().model_copy(update={"app_env": app_env})

    application = create_app(settings)
    try:
        async with application.router.lifespan_context(application):
            pass
    finally:
        await application.state.engine.dispose()

    if app_env == "dev":
        assert len(calls) == 1
        config = calls[0]
        assert isinstance(config, Config)
        assert Path(config.config_file_name or "") == resolve_alembic_ini()
    else:
        assert calls == []


def _migration_runner_source() -> str:
    return (Path(__file__).resolve().parents[1] / "alembic" / "env.py").read_text(
        encoding="utf-8"
    )


async def test_online_upgrade_avoids_the_application_pool() -> None:
    assert "create_migration_engine" in _migration_runner_source()
    settings = load_settings().model_copy(update={"postgres_sslmode": None})
    app_engine, _session_factory = create_engine_and_session_factory(settings)
    migration = create_migration_engine(settings)
    try:
        assert isinstance(migration.pool, NullPool)
        assert not isinstance(app_engine.pool, NullPool)
        assert migration is not app_engine
    finally:
        await app_engine.dispose()
        await migration.dispose()


def test_resolve_alembic_ini_finds_backend_file() -> None:
    resolved = resolve_alembic_ini()
    expected = Path(__file__).resolve().parents[1] / "alembic.ini"
    assert resolved == expected
    assert resolved.is_file()


def test_resolve_alembic_ini_uses_nearest_parent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    nearer = tmp_path / "pkg" / "app"
    nearer.mkdir(parents=True)
    start = nearer / "main.py"
    start.write_text("", encoding="utf-8")
    expected = tmp_path / "alembic.ini"
    expected.write_text("[alembic]\n", encoding="utf-8")
    (nearer / "alembic.ini").write_text("[alembic]\n", encoding="utf-8")

    assert resolve_alembic_ini(start) == (nearer / "alembic.ini").resolve()

    (nearer / "alembic.ini").unlink()
    monkeypatch.chdir(tmp_path)
    assert resolve_alembic_ini(start) == expected.resolve()
