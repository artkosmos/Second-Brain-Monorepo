# openspec: t03-feature-modules 2.2
# openspec: t03-feature-modules 2.3
# openspec: t03-feature-modules 4.1
# openspec: t03-feature-modules 4.3
# openspec: t11-api-docker 1.1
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
from app.modules.notes.router import router as notes_router
from app.modules.users.router import router as user_router

_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if app.state.settings.app_env == "dev":
        check(Config(_ALEMBIC_INI))
    yield


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is None:
        settings = load_settings()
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
    return application


if __name__ == "__main__":
    uvicorn.run(create_app(load_settings()))
