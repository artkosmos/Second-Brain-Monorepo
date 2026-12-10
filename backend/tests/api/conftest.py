# openspec: t21-async-sqlalchemy 2.1
import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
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
def db_engine(postgresql: Connection) -> Iterator[AsyncEngine]:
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
        asyncio.run(engine.dispose())


@contextmanager
def _app_client(db_engine: AsyncEngine) -> Iterator[TestClient]:
    settings = load_settings().model_copy(update={"jwt_cookie_secure": False})
    application = create_app(settings)
    assert application.state.settings is settings
    session_factory = async_sessionmaker(db_engine, expire_on_commit=False)

    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    application.dependency_overrides[get_session] = override_get_session
    client = TestClient(application)
    try:
        yield client
    finally:
        client.close()
        asyncio.run(application.state.engine.dispose())


@pytest.fixture
def api_client(db_engine: AsyncEngine) -> Iterator[TestClient]:
    with _app_client(db_engine) as client:
        yield client


def register_user(
    client: TestClient, email: str, password: str = _DEFAULT_TEST_PASSWORD
) -> Response:
    response = client.post(
        "/auth/register",
        json={"email": email, "password": password},
    )
    assert response.status_code == 201
    assert client.cookies.get(_jwt_cookie_name)

    return response


@pytest.fixture
def auth_client(api_client: TestClient) -> TestClient:
    register_user(api_client, "user@example.com")

    return api_client


@pytest.fixture
def other_auth_client(db_engine: AsyncEngine) -> Iterator[TestClient]:
    with _app_client(db_engine) as client:
        register_user(client, "other@example.com")
        yield client


@pytest.fixture
def created_note_sample() -> NoteCreate:
    return NoteCreate(
        title="Test",
        content="Content",
    )


@pytest.fixture
def created_note(
    auth_client: TestClient, created_note_sample: NoteCreate
) -> NoteResponse:
    response: Response = auth_client.post(
        url="/notes", json=created_note_sample.model_dump()
    )
    assert response.status_code == 201

    return NoteResponse.model_validate(response.json())
