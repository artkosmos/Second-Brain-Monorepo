# openspec: t03-feature-modules 4.3
from typing import Literal

import pytest
from fastapi.testclient import TestClient

from app.core.settings import load_settings
from app.main import create_app

type AppEnv = Literal["dev", "test", "staging", "prod"]


@pytest.mark.parametrize("app_env", ["dev", "test", "staging", "prod"])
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
        application.state.engine.dispose()

    if app_env == "dev":
        assert len(calls) == 1
    else:
        assert calls == []
