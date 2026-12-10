# openspec: t21-async-sqlalchemy 2.1
# openspec: t21-async-sqlalchemy 3.1
# openspec: t21-async-sqlalchemy 4.1
import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

import app.modules
from alembic import context
from app.core.db import Base, async_connect_args
from app.core.settings import load_settings

config = context.config

if config.config_file_name is not None:
    # Keep application loggers enabled. The dev lifespan runs this check.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

_ = app.modules
target_metadata = Base.metadata
_settings = load_settings()
database_url = _settings.database_url


def run_migrations_offline() -> None:
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def _do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def _run_migrations_online() -> None:
    connectable = create_async_engine(
        database_url,
        poolclass=pool.NullPool,
        connect_args=async_connect_args(_settings),
    )
    async with connectable.connect() as connection:
        await connection.run_sync(_do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(_run_migrations_online())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
