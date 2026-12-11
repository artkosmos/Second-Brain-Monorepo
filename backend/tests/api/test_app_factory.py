# openspec: t03-feature-modules 4.1
# openspec: t11-api-docker 1.1
# openspec: t11-api-docker 3.2
# openspec: t21-async-sqlalchemy 2.1
# openspec: t21-async-sqlalchemy 4.1
import asyncio
from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.db import get_session
from app.core.settings import Settings, load_settings
from app.main import create_app


async def test_app_uses_settings_passed_to_create_app(
    db_engine: AsyncEngine,
) -> None:
    process_cookie_name = load_settings().jwt_cookie_name
    settings = load_settings().model_copy(
        update={
            "jwt_cookie_name": "task41_access",
            "jwt_refresh_cookie_name": "task41_refresh",
            "jwt_cookie_secure": False,
        }
    )
    application = create_app(settings)

    session_factory = async_sessionmaker(db_engine, expire_on_commit=False)

    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    application.dependency_overrides[get_session] = override_get_session
    transport = ASGITransport(app=application)
    try:
        async with (
            application.router.lifespan_context(application),
            AsyncClient(transport=transport, base_url="http://test") as client,
        ):
            assert application.state.settings is settings
            response = await client.post(
                "/auth/register",
                json={"email": "factory@example.com", "password": "secret123"},
            )
            assert response.status_code == 201
            assert client.cookies.get("task41_access")
            assert client.cookies.get("task41_refresh")
            assert client.cookies.get(process_cookie_name) is None
            assert (await client.get("/user/me")).status_code == 200
    finally:
        await application.state.engine.dispose()


def test_create_app_without_settings_loads_process_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loaded = load_settings()
    calls: list[Settings] = []

    def spy_load_settings() -> Settings:
        calls.append(loaded)
        return loaded

    monkeypatch.setattr("app.main.load_settings", spy_load_settings)
    application = create_app()
    try:
        assert calls == [loaded]
        assert application.state.settings == loaded
    finally:
        asyncio.run(application.state.engine.dispose())


def test_create_app_with_settings_does_not_load_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = load_settings().model_copy(update={"app_name": "passed-settings"})

    def fail_load_settings() -> Settings:
        raise AssertionError("load_settings must not be called")

    monkeypatch.setattr("app.main.load_settings", fail_load_settings)
    application = create_app(settings)
    try:
        assert application.state.settings is settings
    finally:
        asyncio.run(application.state.engine.dispose())


def test_create_app_logs_database_host(caplog: pytest.LogCaptureFixture) -> None:
    settings = load_settings().model_copy(
        update={"postgres_host": "postgres", "postgres_password": "not-the-host"}
    )
    with caplog.at_level("INFO", logger="uvicorn.error"):
        application = create_app(settings)
    try:
        assert "database host postgres" in caplog.text
        assert "not-the-host" not in caplog.text
    finally:
        asyncio.run(application.state.engine.dispose())


def test_importing_app_main_does_not_build_an_app() -> None:
    import app.main as main

    built = [value for value in vars(main).values() if isinstance(value, FastAPI)]
    assert built == []
