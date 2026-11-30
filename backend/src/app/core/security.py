# openspec: t03-feature-modules 2.1
# openspec: t03-feature-modules 4.1
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, TypedDict
from uuid import UUID, uuid4

import jwt
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.settings import Settings, SettingsDep
from app.modules.auth.repository import RefreshTokensRepository
from app.modules.users.models import UsersORM


def _required_cookie(request: Request, name: str) -> str:
    token = request.cookies.get(name)
    if not token:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "APIKey"},
        )
    return token


def get_access_token(request: Request) -> str:
    settings: Settings = request.app.state.settings
    return _required_cookie(request, settings.jwt_cookie_name)


def get_refresh_token(request: Request) -> str:
    settings: Settings = request.app.state.settings
    return _required_cookie(request, settings.jwt_refresh_cookie_name)


def get_logout_refresh_token(request: Request) -> str | None:
    settings: Settings = request.app.state.settings
    token = request.cookies.get(settings.jwt_refresh_cookie_name)
    if not token:
        return None
    return token


type AccessTokenDep = Annotated[str, Depends(get_access_token)]
type RefreshTokenDep = Annotated[str, Depends(get_refresh_token)]
type LogoutRefreshTokenDep = Annotated[str | None, Depends(get_logout_refresh_token)]


class TokenPayload(TypedDict):
    user_id: int


class RefreshTokenPayload(TypedDict):
    user_id: int
    jti: UUID


@dataclass(frozen=True)
class RefreshToken:
    token: str
    jti: UUID
    expires_at: datetime


def decode_token(token: str, settings: SettingsDep) -> TokenPayload:
    try:
        payload = jwt.decode(
            token, key=settings.jwt_secret, algorithms=[settings.jwt_algorithm]
        )

        if payload.get("type") == "refresh":
            raise jwt.InvalidTokenError

        return TokenPayload(user_id=int(payload["sub"]))
    except jwt.InvalidTokenError as error:
        raise HTTPException(status_code=401, detail="Invalid token") from error


def get_token_payload_from_cookie(
    settings: SettingsDep, token: AccessTokenDep
) -> TokenPayload:
    return decode_token(token, settings)


def decode_refresh_token(token: str, settings: Settings) -> RefreshTokenPayload:
    try:
        payload = jwt.decode(
            token, key=settings.jwt_secret, algorithms=[settings.jwt_algorithm]
        )

        if payload.get("type") != "refresh":
            raise jwt.InvalidTokenError

        return RefreshTokenPayload(
            user_id=int(payload["sub"]), jti=UUID(payload["jti"])
        )
    except (jwt.InvalidTokenError, KeyError, ValueError) as error:
        raise HTTPException(status_code=401, detail="Invalid token") from error


def get_refresh_token_payload_from_cookie(
    settings: SettingsDep, token: RefreshTokenDep
) -> RefreshTokenPayload:
    return decode_refresh_token(token, settings)


def get_current_user(
    session: Annotated[Session, Depends(get_session)],
    token_payload: Annotated[TokenPayload, Depends(get_token_payload_from_cookie)],
) -> UsersORM:
    user = session.get(UsersORM, token_payload["user_id"])

    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    return user


def create_access_token(data: TokenPayload, settings: Settings) -> str:
    created_at = datetime.now(UTC)
    expires_delta = timedelta(seconds=settings.jwt_access_expiration_time)
    expire = created_at + expires_delta
    payload: dict[str, str | int | datetime] = {
        "sub": str(data["user_id"]),
        "exp": expire,
        "iat": created_at,
    }

    return jwt.encode(
        payload=payload, key=settings.jwt_secret, algorithm=settings.jwt_algorithm
    )


def create_refresh_token(data: TokenPayload, settings: Settings) -> RefreshToken:
    created_at = datetime.now(UTC)
    expires_delta = timedelta(seconds=settings.jwt_refresh_expiration_time)
    expire = created_at + expires_delta
    jti = uuid4()
    payload: dict[str, str | int | datetime] = {
        "sub": str(data["user_id"]),
        "exp": expire,
        "iat": created_at,
        "jti": str(jti),
        "type": "refresh",
    }
    token = jwt.encode(
        payload=payload, key=settings.jwt_secret, algorithm=settings.jwt_algorithm
    )

    return RefreshToken(token=token, jti=jti, expires_at=expire)


def set_auth_cookies(
    response: Response,
    data: TokenPayload,
    settings: Settings,
    refresh_token: str,
) -> None:
    response.set_cookie(
        key=settings.jwt_cookie_name,
        value=create_access_token(data=data, settings=settings),
        httponly=True,
        secure=settings.jwt_cookie_secure,
        samesite="lax",
        max_age=settings.jwt_access_expiration_time,
    )
    response.set_cookie(
        key=settings.jwt_refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        secure=settings.jwt_cookie_secure,
        samesite="lax",
        max_age=settings.jwt_refresh_expiration_time,
    )


def clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.jwt_cookie_name,
        path="/",
        secure=settings.jwt_cookie_secure,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        key=settings.jwt_refresh_cookie_name,
        path="/",
        secure=settings.jwt_cookie_secure,
        httponly=True,
        samesite="lax",
    )


def add_refresh_token(
    settings: Settings,
    repository: RefreshTokensRepository,
    user_id: int,
) -> str:
    refresh_token = create_refresh_token(TokenPayload(user_id=user_id), settings)
    repository.add(refresh_token.jti, user_id, refresh_token.expires_at)

    return refresh_token.token


type TokenPayloadDep = Annotated[TokenPayload, Depends(get_token_payload_from_cookie)]
type RefreshTokenPayloadDep = Annotated[
    RefreshTokenPayload, Depends(get_refresh_token_payload_from_cookie)
]
