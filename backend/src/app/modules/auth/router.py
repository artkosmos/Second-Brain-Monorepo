# openspec: t03-feature-modules 2.2
# openspec: t03-feature-modules 3.3
# openspec: t21-async-sqlalchemy 2.1
from fastapi import APIRouter, HTTPException, Response

from app.core.security import (
    LogoutRefreshTokenDep,
    RefreshTokenPayloadDep,
    TokenPayload,
    clear_auth_cookies,
    decode_refresh_token,
    set_auth_cookies,
)
from app.core.settings import SettingsDep
from app.modules.auth.dependencies import AuthServiceDep
from app.modules.auth.errors import InvalidCredentials, UserAlreadyExists
from app.modules.auth.schemas import LoginRequest, RegistrationRequest

router = APIRouter(prefix="/auth", tags=["Auth 🔒"])


@router.post("/login", summary="Login")
async def login(
    payload: LoginRequest,
    settings: SettingsDep,
    service: AuthServiceDep,
    response: Response,
) -> None:
    try:
        user_id, refresh_token = await service.login(
            payload.email,
            payload.password.get_secret_value(),
            settings,
        )
    except InvalidCredentials as error:
        raise HTTPException(status_code=401, detail="Invalid credentials") from error

    set_auth_cookies(
        response=response,
        data=TokenPayload(user_id=user_id),
        settings=settings,
        refresh_token=refresh_token,
    )


@router.post("/register", summary="Register", status_code=201)
async def register(
    payload: RegistrationRequest,
    settings: SettingsDep,
    service: AuthServiceDep,
    response: Response,
) -> None:
    try:
        user_id, refresh_token = await service.register(
            payload.email,
            payload.password.get_secret_value(),
            settings,
        )
    except UserAlreadyExists as error:
        raise HTTPException(status_code=409, detail="User already exists") from error

    set_auth_cookies(
        response=response,
        data=TokenPayload(user_id=user_id),
        settings=settings,
        refresh_token=refresh_token,
    )


@router.post("/refresh", summary="Refresh access token")
async def refresh_token(
    settings: SettingsDep,
    response: Response,
    service: AuthServiceDep,
    token_payload: RefreshTokenPayloadDep,
) -> None:
    refreshed = await service.refresh(
        token_payload["user_id"], token_payload["jti"], settings
    )

    if refreshed is None:
        clear_auth_cookies(response=response, settings=settings)
        raise HTTPException(status_code=401, detail="Invalid token")

    set_auth_cookies(
        response=response,
        data=TokenPayload(user_id=token_payload["user_id"]),
        settings=settings,
        refresh_token=refreshed,
    )


@router.post("/logout", summary="Logout")
async def logout(
    settings: SettingsDep,
    response: Response,
    service: AuthServiceDep,
    refresh_token: LogoutRefreshTokenDep,
) -> None:
    if refresh_token is not None:
        try:
            payload = decode_refresh_token(refresh_token, settings)
        except HTTPException:
            payload = None

        if payload is not None:
            await service.logout(payload["jti"])

    clear_auth_cookies(response=response, settings=settings)
