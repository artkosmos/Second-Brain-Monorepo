# openspec: t03-feature-modules 2.1
# openspec: t03-feature-modules 4.1
# openspec: t21-async-sqlalchemy 2.1
import ssl
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, mapped_column
from sqlalchemy.pool import NullPool
from sqlalchemy.sql import func

from app.core.settings import Settings


class Base(DeclarativeBase):
    pass


def async_connect_args(settings: Settings) -> dict[str, object]:
    args: dict[str, object] = {
        "prepared_statement_cache_size": 0,
        "statement_cache_size": 0,
        "server_settings": {"statement_timeout": "5000"},
    }
    if settings.postgres_sslmode is None:
        return args
    if settings.postgres_sslmode != "require":
        raise ValueError("POSTGRES_SSLMODE must be unset or require")
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    args["ssl"] = context
    return args


def create_migration_engine(settings: Settings) -> AsyncEngine:
    return create_async_engine(
        settings.database_url,
        poolclass=NullPool,
        connect_args=async_connect_args(settings),
    )


def create_engine_and_session_factory(
    settings: Settings,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(
        settings.database_url,
        echo=True,
        pool_size=5,
        max_overflow=5,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args=async_connect_args(settings),
    )
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)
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


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    session_factory: async_sessionmaker[AsyncSession] = (
        request.app.state.session_factory
    )
    async with session_factory() as session:
        yield session


type SessionDep = Annotated[AsyncSession, Depends(get_session)]
