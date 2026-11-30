# openspec: t03-feature-modules 2.2
# openspec: t03-feature-modules 3.2
from typing import Annotated

from fastapi import Depends

from app.core.db import SessionDep
from app.core.security import get_current_user
from app.modules.users.models import UsersORM
from app.modules.users.repository import SqlUsersRepository
from app.modules.users.service import UsersService

type CurrentUserDep = Annotated[UsersORM, Depends(get_current_user)]


def get_users_service(session: SessionDep) -> UsersService:
    return UsersService(SqlUsersRepository(session))


type UsersServiceDep = Annotated[UsersService, Depends(get_users_service)]
