# openspec: t03-feature-modules 2.2
# openspec: t03-feature-modules 2.3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from alembic.command import check
from alembic.config import Config
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.errors import ERROR_RESPONSES_SCHEMAS, register_exception_handlers
from app.modules.auth.router import router as security_router
from app.modules.notes.router import router as notes_router
from app.modules.users.router import router as user_router

_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    check(Config(_ALEMBIC_INI))
    yield


app = FastAPI(title="Fast API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)
app.include_router(notes_router, responses=ERROR_RESPONSES_SCHEMAS)
app.include_router(security_router, responses=ERROR_RESPONSES_SCHEMAS)
app.include_router(user_router, responses=ERROR_RESPONSES_SCHEMAS)

if __name__ == "__main__":
    uvicorn.run("app.main:app", reload=True)
