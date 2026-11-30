# openspec: t03-feature-modules 2.1
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal, NoReturn

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError


class ValidationErrorDetail(BaseModel):
    msg: str
    loc: str


class HTTPValidationError(BaseModel):
    details: ValidationErrorDetail


class AppError(BaseModel):
    details: str


class NotesError(Exception):
    """Base application error."""


class NotFoundError(NotesError):
    """Entity was not found (HTTP 404)."""


class StorageError(NotesError):
    """Read or write failed (HTTP 500)."""


type ErrorStatusCode = Literal[404, 422, 500]

ERROR_RESPONSES: dict[ErrorStatusCode, type[BaseModel]] = {
    404: AppError,
    422: HTTPValidationError,
    500: AppError,
}

ERROR_DESCRIPTIONS: dict[ErrorStatusCode, str] = {
    404: "Not found",
    422: "Validation Error",
    500: "Storage error",
}

ERROR_RESPONSES_SCHEMAS: dict[int | str, dict[str, str | type[BaseModel]]] = {
    code: {"model": schema, "description": ERROR_DESCRIPTIONS[code]}
    for code, schema in ERROR_RESPONSES.items()
}


def _error_response(
    status_code: ErrorStatusCode, details: dict[str, str | dict[str, str]]
) -> JSONResponse:
    model = ERROR_RESPONSES[status_code]

    return JSONResponse(
        status_code=status_code, content=model.model_validate(details).model_dump()
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(NotFoundError)
    async def not_found_error(_request: Request, exc: NotFoundError) -> JSONResponse:
        return _error_response(404, {"details": str(exc)})

    @app.exception_handler(StorageError)
    async def storage_error(_request: Request, exc: StorageError) -> JSONResponse:
        return _error_response(500, {"details": str(exc)})

    @app.exception_handler(RequestValidationError)
    async def validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        first_error = exc.errors()[0]
        loc = first_error["loc"]
        field = loc[-1] if len(loc) > 1 and isinstance(loc[-1], str) else ""

        return _error_response(
            422, {"details": {"msg": first_error["msg"], "loc": field}}
        )


def raise_not_found_note_error(note_id: int) -> NoReturn:
    raise NotFoundError(f"Note with id {note_id} was not found")


@contextmanager
def catch_storage_error() -> Iterator[None]:
    try:
        yield
    except SQLAlchemyError as error:
        raise StorageError("Failed to complete the database operation") from error
