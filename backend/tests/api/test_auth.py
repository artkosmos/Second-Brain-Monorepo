# openspec: t21-async-sqlalchemy 4.1
from httpx2 import AsyncClient, Response

from app.core.settings import load_settings
from app.modules.users.schemas import UserResponse

_jwt_cookie_name = load_settings().jwt_cookie_name
_refresh_cookie_name = load_settings().jwt_refresh_cookie_name


async def test_register_sets_cookie(api_client: AsyncClient) -> None:
    response: Response = await api_client.post(
        "/auth/register",
        json={"email": "new@example.com", "password": "secret123"},
    )
    assert response.status_code == 201
    assert api_client.cookies.get(_jwt_cookie_name)


async def test_register_duplicate_email(auth_client: AsyncClient) -> None:
    response: Response = await auth_client.post(
        "/auth/register",
        json={"email": "user@example.com", "password": "secret123"},
    )
    assert response.status_code == 409


async def test_login_sets_cookie(api_client: AsyncClient) -> None:
    register: Response = await api_client.post(
        "/auth/register",
        json={"email": "login@example.com", "password": "secret123"},
    )
    assert register.status_code == 201
    api_client.cookies.clear()

    response: Response = await api_client.post(
        "/auth/login",
        json={"email": "login@example.com", "password": "secret123"},
    )
    assert response.status_code == 200
    assert api_client.cookies.get(_jwt_cookie_name)


async def test_refresh_rejects_used_token(api_client: AsyncClient) -> None:
    await api_client.post(
        "/auth/register",
        json={"email": "refresh@example.com", "password": "secret123"},
    )
    old_refresh = api_client.cookies.get(_refresh_cookie_name) or ""
    refreshed = await api_client.post("/auth/refresh")
    assert refreshed.status_code == 200
    assert api_client.cookies.get(_refresh_cookie_name) != old_refresh

    api_client.cookies.delete(_refresh_cookie_name)
    api_client.cookies.set(_refresh_cookie_name, old_refresh)
    reused = await api_client.post("/auth/refresh")
    assert reused.status_code == 401


async def test_login_invalid_credentials(api_client: AsyncClient) -> None:
    await api_client.post(
        "/auth/register",
        json={"email": "badlogin@example.com", "password": "secret123"},
    )
    response: Response = await api_client.post(
        "/auth/login",
        json={"email": "badlogin@example.com", "password": "wrongpass"},
    )
    assert response.status_code == 401


async def test_me_returns_current_user(auth_client: AsyncClient) -> None:
    response: Response = await auth_client.get("/user/me")
    assert response.status_code == 200
    data = UserResponse.model_validate(response.json())
    assert data.email == "user@example.com"
    assert "hashed_password" not in response.json()


async def test_me_without_cookie_returns_401(api_client: AsyncClient) -> None:
    response: Response = await api_client.get("/user/me")
    assert response.status_code == 401


async def test_me_invalid_token_returns_401(api_client: AsyncClient) -> None:
    api_client.cookies.delete(_jwt_cookie_name)
    api_client.cookies.set(_jwt_cookie_name, "not-a-token")
    response: Response = await api_client.get("/user/me")
    assert response.status_code == 401


async def test_me_rejects_refresh_token_as_access(api_client: AsyncClient) -> None:
    await api_client.post(
        "/auth/register",
        json={"email": "swap@example.com", "password": "secret123"},
    )
    refresh_token = api_client.cookies.get(_refresh_cookie_name) or ""
    api_client.cookies.delete(_jwt_cookie_name)
    api_client.cookies.set(_jwt_cookie_name, refresh_token)
    response: Response = await api_client.get("/user/me")
    assert response.status_code == 401


async def test_notes_without_cookie_returns_401(api_client: AsyncClient) -> None:
    # APIKeyCookie(auto_error=True) → 401 Not authenticated
    response: Response = await api_client.get("/notes")
    assert response.status_code == 401
