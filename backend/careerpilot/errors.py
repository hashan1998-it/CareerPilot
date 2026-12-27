"""Consistent error envelope: {code, message, details}."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

log = logging.getLogger(__name__)
CODES = {404: "not_found", 405: "method_not_allowed", 409: "conflict", 413: "too_large"}


class AppError(Exception):
    """An expected problem. The message is shown to the user."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def error_response(status: int, code: str, message: str, details: Any = None) -> JSONResponse:
    return JSONResponse({"code": code, "message": message, "details": details}, status)


def _problem(error: Any) -> str:
    match error["type"]:
        case "string_too_short" | "missing":
            return "This is required"
        case "string_too_long":
            return f"Use at most {error['ctx']['max_length']} characters"
        case "too_long":
            return f"Use at most {error['ctx']['max_length']} entries"
    return str(error["msg"]).removeprefix("Value error, ")


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException) -> JSONResponse:
        return error_response(
            exc.status_code, CODES.get(exc.status_code, "http_error"), str(exc.detail)
        )

    @app.exception_handler(AppError)
    async def expected(_request: Request, exc: AppError) -> JSONResponse:
        return error_response(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def invalid(_request: Request, exc: RequestValidationError) -> JSONResponse:
        # Leave out the submitted values: they can contain personal data.
        details = [{"field": list(e["loc"]), "problem": _problem(e)} for e in exc.errors()]
        return error_response(422, "invalid_input", "Some values are not valid.", details)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        # Exception text can also contain personal data, so log only its type and location.
        frame = exc.__traceback__
        while frame and frame.tb_next:
            frame = frame.tb_next
        where = f"{frame.tb_frame.f_code.co_filename}:{frame.tb_lineno}" if frame else "unknown"
        log.error(
            "Unhandled %s at %s during %s", type(exc).__name__, where, request.scope["method"]
        )
        return error_response(500, "internal_error", "Something went wrong. See the log file.")
