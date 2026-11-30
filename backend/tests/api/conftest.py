from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from psycopg import Connection
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.db import get_session
from app.core.settings import load_settings
from app.main import create_app
from app.modules.notes.schemas import NoteCreate, NoteResponse
from tests.db_url import postgres_url

_jwt_cookie_name = load_settings().jwt_cookie_name
_DEFAULT_TEST_PASSWORD = "secret123"


@pytest.fixture
def db_session(postgresql: Connection) -> Iterator[Session]:
    info = postgresql.info
    engine = create_engine(
        postgres_url(
            user=info.user,
            password=info.password,
            host=info.host,
            port=info.port,
            dbname=info.dbname,
        ),
        poolclass=NullPool,
    )
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@contextmanager
def _app_client(db_session: Session) -> Iterator[TestClient]:
    settings = load_settings().model_copy(update={"jwt_cookie_secure": False})
    application = create_app(settings)
    assert application.state.settings is settings

    def override_get_session() -> Iterator[Session]:
        yield db_session

    application.dependency_overrides[get_session] = override_get_session
    client = TestClient(application)
    try:
        yield client
    finally:
        client.close()
        application.state.engine.dispose()


@pytest.fixture
def api_client(db_session: Session) -> Iterator[TestClient]:
    with _app_client(db_session) as client:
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
def other_auth_client(db_session: Session) -> Iterator[TestClient]:
    with _app_client(db_session) as client:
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
