# openspec: t03-feature-modules 2.2
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, created_at_datetime, int_pk


class UsersORM(Base):
    __tablename__ = "users"

    id: Mapped[int_pk]
    email: Mapped[str] = mapped_column(nullable=False, unique=True)
    hashed_password: Mapped[str] = mapped_column(nullable=False)
    created_at: Mapped[created_at_datetime]
