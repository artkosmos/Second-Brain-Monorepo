# openspec: t03-feature-modules 3.2
# openspec: t03-feature-modules 3.3
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy.orm import Session
from sqlalchemy.sql import select

from app.modules.users.models import UsersORM


class UsersRepository(Protocol):
    def get_by_id(self, user_id: int) -> UsersORM | None: ...

    def get_by_email(self, email: str) -> UsersORM | None: ...

    def add(self, email: str, hashed_password: str) -> UsersORM: ...


@dataclass
class SqlUsersRepository:
    session: Session

    def get_by_id(self, user_id: int) -> UsersORM | None:
        return self.session.get(UsersORM, user_id)

    def get_by_email(self, email: str) -> UsersORM | None:
        return self.session.scalar(select(UsersORM).where(UsersORM.email == email))

    def add(self, email: str, hashed_password: str) -> UsersORM:
        user = UsersORM(email=email, hashed_password=hashed_password)
        self.session.add(user)
        self.session.flush()

        return user
