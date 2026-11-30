# openspec: t03-feature-modules 2.1
from collections.abc import Iterator
from datetime import datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, mapped_column, sessionmaker
from sqlalchemy.sql import func

from app.core.settings import get_settings


class Base(DeclarativeBase):
    pass


engine = create_engine(get_settings().database_url, echo=True)
local_session = sessionmaker(bind=engine, expire_on_commit=False)

int_pk = Annotated[int, mapped_column(primary_key=True)]
created_at_datetime = Annotated[
    datetime,
    mapped_column(
        server_default=func.timezone("utc", func.now()),
    ),
]
updated_at_datetime = Annotated[
    datetime,
    mapped_column(
        server_default=func.timezone("utc", func.now()),
        onupdate=func.timezone("utc", func.now()),
    ),
]


def create_tables() -> None:
    Base.metadata.create_all(engine)


def delete_tables() -> None:
    Base.metadata.drop_all(engine)


def get_session() -> Iterator[Session]:
    with local_session() as session:
        yield session


type SessionDep = Annotated[Session, Depends(get_session)]
