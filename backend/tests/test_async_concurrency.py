# openspec: t21-async-sqlalchemy 5.1
import asyncio
import time
from collections.abc import AsyncIterator
from datetime import datetime
from uuid import UUID

import pytest
from fastapi import Request
from httpx2 import ASGITransport, AsyncClient
from psycopg import Connection
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.core.db import create_engine_and_session_factory, get_session
from app.core.settings import Settings, load_settings
from app.main import create_app
from app.modules.auth.models import RefreshTokensORM
from app.modules.auth.repository import SqlRefreshTokensRepository
from app.modules.auth.service import AuthService
from app.modules.notes.drafts import NoteDraft
from app.modules.notes.models import NotesORM
from app.modules.notes.repository import SqlNotesRepository
from app.modules.notes.service import NotesService
from app.modules.users.models import UsersORM
from app.modules.users.repository import SqlUsersRepository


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


async def test_notes_request_does_not_use_a_synchronous_session(
    postgresql: Connection,
) -> None:
    application = create_app(
        _pytest_settings(postgresql).model_copy(update={"app_env": "staging"})
    )
    seen: list[object] = []

    async def spy(request: Request) -> AsyncIterator[AsyncSession]:
        async for session in get_session(request):
            seen.append(session)
            yield session

    application.dependency_overrides[get_session] = spy
    transport = ASGITransport(app=application)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            registered = await client.post(
                "/auth/register",
                json={"email": "notes@example.com", "password": "secret123"},
            )
            assert registered.status_code == 201
            listed = await client.get("/notes")
            assert listed.status_code == 200
    finally:
        await application.state.engine.dispose()

    assert seen
    assert all(isinstance(session, AsyncSession) for session in seen)
    assert not any(isinstance(session, Session) for session in seen)


async def test_registration_commits_user_and_token_together(
    postgresql: Connection,
) -> None:
    settings = _pytest_settings(postgresql)
    engine, session_factory = create_engine_and_session_factory(settings)
    try:
        async with session_factory() as session:
            await AuthService(
                SqlUsersRepository(session),
                SqlRefreshTokensRepository(session),
                session,
            ).register("together@example.com", "secret123", settings)
        async with session_factory() as session:
            user = await session.scalar(
                select(UsersORM).where(UsersORM.email == "together@example.com")
            )
            assert user is not None
            token = await session.scalar(
                select(RefreshTokensORM).where(RefreshTokensORM.user_id == user.id)
            )
            assert token is not None
    finally:
        await engine.dispose()


async def test_failed_registration_leaves_neither_row(postgresql: Connection) -> None:
    settings = _pytest_settings(postgresql)
    engine, session_factory = create_engine_and_session_factory(settings)

    class FailingTokens:
        async def add(
            self, jti: UUID, user_id: int, expires_at: datetime
        ) -> RefreshTokensORM:
            raise RuntimeError("token failed")

        async def rotate(
            self,
            old_jti: UUID,
            new_jti: UUID,
            user_id: int,
            expires_at: datetime,
        ) -> bool:
            raise RuntimeError("token failed")

        async def delete(self, jti: UUID) -> None:
            raise RuntimeError("token failed")

    try:
        async with session_factory() as session:
            service = AuthService(
                SqlUsersRepository(session),
                FailingTokens(),
                session,
            )
            with pytest.raises(RuntimeError, match="token failed"):
                await service.register("neither@example.com", "secret123", settings)
        async with session_factory() as session:
            user = await session.scalar(
                select(UsersORM).where(UsersORM.email == "neither@example.com")
            )
            tokens = await session.scalar(
                select(func.count()).select_from(RefreshTokensORM)
            )
            assert user is None
            assert tokens == 0
    finally:
        await engine.dispose()


async def test_repository_add_stays_uncommitted_until_begin(
    postgresql: Connection,
) -> None:
    settings = _pytest_settings(postgresql)
    engine, session_factory = create_engine_and_session_factory(settings)
    try:
        async with session_factory() as session, session.begin():
            owner = await SqlUsersRepository(session).add("owner@example.com", "hash")
            owner_id = owner.id
        async with session_factory() as session:
            pending = await SqlNotesRepository(session).add_note(
                owner_id, NoteDraft(title="Pending", content="Hidden")
            )
            async with session_factory() as other:
                assert await other.get(NotesORM, pending.id) is None
            await session.rollback()
        async with session_factory() as session:
            saved = await NotesService(SqlNotesRepository(session), session).add_note(
                owner_id, NoteDraft(title="Saved", content="Visible")
            )
            saved_id = saved.id
        async with session_factory() as other:
            assert await other.get(NotesORM, saved_id) is not None
    finally:
        await engine.dispose()
