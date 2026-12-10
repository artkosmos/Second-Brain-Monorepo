# openspec: t21-async-sqlalchemy 5.1
import asyncio
import time

import pytest
from httpx2 import ASGITransport, AsyncClient
from psycopg import Connection
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.db import create_engine_and_session_factory
from app.core.settings import Settings, load_settings
from app.main import create_app


def _pytest_settings(postgresql: Connection) -> Settings:
    info = postgresql.info
    return load_settings().model_copy(
        update={
            "postgres_host": info.host,
            "postgres_port": int(info.port),
            "postgres_db": info.dbname,
            "postgres_user": info.user,
            "postgres_password": info.password or "",
            "postgres_sslmode": None,
        }
    )


async def test_sleep_does_not_stall_a_parallel_query(postgresql: Connection) -> None:
    engine, session_factory = create_engine_and_session_factory(
        _pytest_settings(postgresql)
    )

    async def sleep() -> None:
        async with session_factory() as session:
            await session.execute(text("SELECT pg_sleep(2)"))

    async def ping() -> float:
        await asyncio.sleep(0.2)
        async with session_factory() as session:
            started = time.perf_counter()
            await session.execute(text("SELECT 1"))
            return time.perf_counter() - started

    try:
        _, elapsed = await asyncio.gather(sleep(), ping())
    finally:
        await engine.dispose()

    assert elapsed < 0.5


async def test_overlong_statement_is_cancelled(postgresql: Connection) -> None:
    engine, session_factory = create_engine_and_session_factory(
        _pytest_settings(postgresql)
    )
    started = time.perf_counter()
    try:
        with pytest.raises(SQLAlchemyError):
            async with session_factory() as session:
                await session.execute(text("SELECT pg_sleep(10)"))
        elapsed = time.perf_counter() - started
        async with session_factory() as session:
            await session.execute(text("SELECT 1"))
    finally:
        await engine.dispose()

    assert elapsed < 7


async def test_debug_sleep_route_is_absent() -> None:
    application = create_app(load_settings().model_copy(update={"app_env": "staging"}))
    transport = ASGITransport(app=application)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/debug/slow")
    finally:
        await application.state.engine.dispose()

    assert response.status_code == 404
