# openspec: t21-async-sqlalchemy 2.1
# openspec: t21-async-sqlalchemy 3.1
# openspec: t21-async-sqlalchemy 4.1
import asyncio
from logging.config import fileConfig

from sqlalchemy.engine import Connection

import app.modules
from alembic import context
from app.core.db.aliases import Base
from app.core.db.engine import create_migration_engine
from app.core.settings import load_settings

config = context.config

if config.config_file_name is not None:
    # Keep application loggers enabled. The dev lifespan runs this check.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

_ = app.modules
target_metadata = Base.metadata
_settings = load_settings()


def _do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def _run_migrations() -> None:
    connectable = create_migration_engine(_settings)
    async with connectable.connect() as connection:
        await connection.run_sync(_do_run_migrations)
    await connectable.dispose()


def apply_migrations_async() -> None:
    asyncio.run(_run_migrations())


apply_migrations_async()
