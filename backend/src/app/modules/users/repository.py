# openspec: t03-feature-modules 3.2
# openspec: t03-feature-modules 3.3
# openspec: t21-async-sqlalchemy 2.1
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import select

from app.modules.users.models import UsersORM


class UsersRepository(Protocol):
    async def get_by_id(self, user_id: int) -> UsersORM | None: ...

    async def get_by_email(self, email: str) -> UsersORM | None: ...

    async def add(self, email: str, hashed_password: str) -> UsersORM: ...


@dataclass
class SqlUsersRepository:
    session: AsyncSession

    async def get_by_id(self, user_id: int) -> UsersORM | None:
        return await self.session.get(UsersORM, user_id)

    async def get_by_email(self, email: str) -> UsersORM | None:
        return await self.session.scalar(
            select(UsersORM).where(UsersORM.email == email)
        )

    async def add(self, email: str, hashed_password: str) -> UsersORM:
        user = UsersORM(email=email, hashed_password=hashed_password)
        self.session.add(user)
        await self.session.flush()

        return user
