# openspec: t03-feature-modules 4.1
from collections.abc import Iterator

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.settings import load_settings
from app.main import create_app


def test_app_uses_settings_passed_to_create_app(db_session: Session) -> None:
    process_cookie_name = load_settings().jwt_cookie_name
    settings = load_settings().model_copy(
        update={
            "jwt_cookie_name": "task41_access",
            "jwt_refresh_cookie_name": "task41_refresh",
            "jwt_cookie_secure": False,
        }
    )
    application = create_app(settings)

    def override_get_session() -> Iterator[Session]:
        yield db_session

    application.dependency_overrides[get_session] = override_get_session
    client = TestClient(application)
    try:
        assert application.state.settings is settings
        response = client.post(
            "/auth/register",
            json={"email": "factory@example.com", "password": "secret123"},
        )
        assert response.status_code == 201
        assert client.cookies.get("task41_access")
        assert client.cookies.get("task41_refresh")
        assert client.cookies.get(process_cookie_name) is None
        assert client.get("/user/me").status_code == 200
    finally:
        client.close()
        application.state.engine.dispose()
