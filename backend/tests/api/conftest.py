# openspec: t21-async-sqlalchemy 2.1
# openspec: t21-async-sqlalchemy 4.1
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from httpx2 import ASGITransport, AsyncClient, Response
from psycopg import Connection
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.db import get_session
from app.core.settings import load_settings
from app.main import create_app
from app.modules.notes.schemas import NoteCreate, NoteResponse
from tests.db_url import async_postgres_url

_jwt_cookie_name = load_settings().jwt_cookie_name
_DEFAULT_TEST_PASSWORD = "secret123"


@pytest.fixture
async def db_engine(postgresql: Connection) -> AsyncIterator[AsyncEngine]:
    info = postgresql.info
    engine = create_async_engine(
        async_postgres_url(
            user=info.user,
            password=info.password,
            host=info.host,
            port=info.port,
            dbname=info.dbname,
        ),
        poolclass=NullPool,
    )
    try:
        yield engine
    finally:
        await engine.dispose()


@asynccontextmanager
async def _app_client(db_engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    settings = load_settings().model_copy(update={"jwt_cookie_secure": False})
    application = create_app(settings)
    assert application.state.settings is settings
    session_factory = async_sessionmaker(db_engine, expire_on_commit=False)

    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    application.dependency_overrides[get_session] = override_get_session
    transport = ASGITransport(app=application)
    async with (
        application.router.lifespan_context(application),
        AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        yield client


@pytest.fixture
async def api_client(db_engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    async with _app_client(db_engine) as client:
        yield client


async def register_user(
    client: AsyncClient, email: str, password: str = _DEFAULT_TEST_PASSWORD
) -> Response:
    response = await client.post(
        "/auth/register",
        json={"email": email, "password": password},
    )
    assert response.status_code == 201
    assert client.cookies.get(_jwt_cookie_name)

    return response


@pytest.fixture
async def auth_client(api_client: AsyncClient) -> AsyncClient:
    await register_user(api_client, "user@example.com")

    return api_client


@pytest.fixture
async def other_auth_client(db_engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    async with _app_client(db_engine) as client:
        await register_user(client, "other@example.com")
        yield client


@pytest.fixture
def created_note_sample() -> NoteCreate:
    return NoteCreate(
        title="Test",
        content="Content",
    )


@pytest.fixture
async def created_note(
    auth_client: AsyncClient, created_note_sample: NoteCreate
) -> NoteResponse:
    response: Response = await auth_client.post(
        url="/notes", json=created_note_sample.model_dump()
    )
    assert response.status_code == 201

    return NoteResponse.model_validate(response.json())
