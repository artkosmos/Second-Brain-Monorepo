# openspec: t03-feature-modules 3.2
# openspec: t21-async-sqlalchemy 2.1
from dataclasses import dataclass

from app.modules.users.models import UsersORM
from app.modules.users.repository import UsersRepository


@dataclass
class UsersService:
    repository: UsersRepository

    async def get_by_id(self, user_id: int) -> UsersORM | None:
        return await self.repository.get_by_id(user_id)
