# openspec: t03-feature-modules 2.2
# openspec: t03-feature-modules 3.3
# openspec: t21-async-sqlalchemy 2.1
from typing import Annotated

from fastapi import Depends

from app.core.db import SessionDep
from app.modules.auth.repository import SqlRefreshTokensRepository
from app.modules.auth.service import AuthService
from app.modules.users.repository import SqlUsersRepository


def get_auth_service(session: SessionDep) -> AuthService:
    return AuthService(
        SqlUsersRepository(session),
        SqlRefreshTokensRepository(session),
        session,
    )


type AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
