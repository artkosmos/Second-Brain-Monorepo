# openspec: t03-feature-modules 2.2
from typing import Annotated

from fastapi import Depends

from app.core.security import get_current_user
from app.modules.users.models import UsersORM

type CurrentUserDep = Annotated[UsersORM, Depends(get_current_user)]
