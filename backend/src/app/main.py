# openspec: t03-feature-modules 2.2
# openspec: t03-feature-modules 2.3
# openspec: t03-feature-modules 4.1
# openspec: t03-feature-modules 4.3
# openspec: t11-api-docker 1.1
# openspec: t11-api-docker 1.2
# openspec: t11-api-docker 3.2
# openspec: t21-async-sqlalchemy 2.1
# openspec: t21-async-sqlalchemy 3.1
import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from alembic.command import check
from alembic.config import Config
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.db import create_engine_and_session_factory
from app.core.errors import ERROR_RESPONSES_SCHEMAS, register_exception_handlers
from app.core.settings import Settings, load_settings
from app.modules.auth.router import router as security_router
from app.modules.health.router import router as health_router
from app.modules.notes.router import router as notes_router
from app.modules.users.router import router as user_router


def resolve_alembic_ini(start: Path | None = None) -> Path:
    origin = (start or Path(__file__)).resolve()
    for parent in origin.parents:
        candidate = parent / "alembic.ini"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"alembic.ini not found from {origin}")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if app.state.settings.app_env == "dev":
        await asyncio.to_thread(check, Config(resolve_alembic_ini()))
    yield
    await app.state.engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is None:
        settings = load_settings()
    logging.getLogger("uvicorn.error").info("database host %s", settings.postgres_host)
    application = FastAPI(title="Fast API", version="0.1.0", lifespan=lifespan)
    engine, session_factory = create_engine_and_session_factory(settings)
    application.state.settings = settings
    application.state.engine = engine
    application.state.session_factory = session_factory

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)
    application.include_router(notes_router, responses=ERROR_RESPONSES_SCHEMAS)
    application.include_router(security_router, responses=ERROR_RESPONSES_SCHEMAS)
    application.include_router(user_router, responses=ERROR_RESPONSES_SCHEMAS)
    application.include_router(health_router, responses=ERROR_RESPONSES_SCHEMAS)
    return application


if __name__ == "__main__":
    uvicorn.run(create_app(load_settings()))
