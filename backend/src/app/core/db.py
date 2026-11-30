# openspec: t03-feature-modules 2.1
# openspec: t03-feature-modules 4.1
from collections.abc import Iterator
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, mapped_column, sessionmaker
from sqlalchemy.sql import func

from app.core.settings import Settings


class Base(DeclarativeBase):
    pass


def create_engine_and_session_factory(
    settings: Settings,
) -> tuple[Engine, sessionmaker[Session]]:
    engine = create_engine(settings.database_url, echo=True)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    return engine, session_factory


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


def create_tables(engine: Engine) -> None:
    Base.metadata.create_all(engine)


def delete_tables(engine: Engine) -> None:
    Base.metadata.drop_all(engine)


def get_session(request: Request) -> Iterator[Session]:
    session_factory: sessionmaker[Session] = request.app.state.session_factory
    with session_factory() as session:
        yield session


type SessionDep = Annotated[Session, Depends(get_session)]
