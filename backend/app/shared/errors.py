"""Stable API error shape and the handlers that produce it.

Every error response has the form ``{"error": {"code": ..., "message": ...}}``.
Validation errors list field locations and messages but never echo the
submitted input, which may contain personal data.
"""

import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class FieldError(BaseModel):
    location: list[str | int]
    message: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    fields: list[FieldError] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


def _error_response(status_code: int, detail: ErrorDetail) -> JSONResponse:
    body = ErrorResponse(error=detail).model_dump(mode="json", exclude_none=True)
    return JSONResponse(status_code=status_code, content=body)


def _status_code_name(status_code: int) -> str:
    try:
        return HTTPStatus(status_code).name.lower()
    except ValueError:
        return "http_error"


async def _handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    message = exc.detail if isinstance(exc.detail, str) else HTTPStatus(exc.status_code).phrase
    response = _error_response(
        exc.status_code,
        ErrorDetail(code=_status_code_name(exc.status_code), message=message),
    )
    if exc.headers:
        response.headers.update(exc.headers)
    return response


async def _handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    fields = [
        FieldError(location=list(error.get("loc", ())), message=str(error.get("msg", "")))
        for error in exc.errors()
    ]
    return _error_response(
        HTTPStatus.UNPROCESSABLE_CONTENT,
        ErrorDetail(code="validation_error", message="Request validation failed.", fields=fields),
    )


async def _handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "Unhandled error on %s %s: %s",
        request.method,
        request.url.path,
        type(exc).__name__,
        exc_info=exc,
    )
    return _error_response(
        HTTPStatus.INTERNAL_SERVER_ERROR,
        ErrorDetail(code="internal_error", message="An unexpected error occurred."),
    )


def register_error_handlers(app: FastAPI) -> None:
    app.exception_handler(StarletteHTTPException)(_handle_http_exception)
    app.exception_handler(RequestValidationError)(_handle_validation_error)
    app.exception_handler(Exception)(_handle_unexpected_error)
