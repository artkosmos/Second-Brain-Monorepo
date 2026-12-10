# openspec: t03-feature-modules 4.3
# openspec: t11-api-docker 1.2
# openspec: t21-async-sqlalchemy 2.1
import asyncio
from pathlib import Path
from typing import Literal

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient

from app.core.settings import load_settings
from app.main import create_app, resolve_alembic_ini

type AppEnv = Literal["dev", "staging", "prod"]


@pytest.mark.parametrize("app_env", ["dev", "staging", "prod"])
def test_lifespan_runs_alembic_check_only_in_dev(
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
    client = TestClient(application)
    try:
        with client:
            pass
    finally:
        client.close()
        asyncio.run(application.state.engine.dispose())

    if app_env == "dev":
        assert len(calls) == 1
        config = calls[0]
        assert isinstance(config, Config)
        assert Path(config.config_file_name or "") == resolve_alembic_ini()
    else:
        assert calls == []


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
