# openspec: t21-async-sqlalchemy 2.1
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.settings import Settings


def async_connect_args(settings: Settings) -> dict[str, object]:
    args: dict[str, object] = {
        "prepared_statement_cache_size": 0,
        "statement_cache_size": 0,
        "server_settings": {"statement_timeout": "5000"},
    }
    if settings.app_env == "prod" and settings.postgres_sslmode == "require":
        args["ssl"] = "require"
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
