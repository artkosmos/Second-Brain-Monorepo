# openspec: t03-feature-modules 2.2
# openspec: t03-feature-modules 3.2
# openspec: t21-async-sqlalchemy 2.1
from typing import Annotated

from fastapi import Depends, HTTPException

from app.core.db import SessionDep
from app.core.security import TokenPayload, get_token_payload_from_cookie
from app.modules.users.models import UsersORM
from app.modules.users.repository import SqlUsersRepository
from app.modules.users.service import UsersService


async def get_current_user(
    session: SessionDep,
    token_payload: Annotated[TokenPayload, Depends(get_token_payload_from_cookie)],
) -> UsersORM:
    user = await session.get(UsersORM, token_payload["user_id"])

    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    # The lookup autobegins a transaction. End it so a later write can
    # open session.begin() on this same session.
    session.expunge(user)
    await session.rollback()
    return user


type CurrentUserDep = Annotated[UsersORM, Depends(get_current_user)]


def get_users_service(session: SessionDep) -> UsersService:
    return UsersService(SqlUsersRepository(session))


type UsersServiceDep = Annotated[UsersService, Depends(get_users_service)]
