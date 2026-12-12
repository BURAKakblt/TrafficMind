"""API errors with a uniform JSON body: {"error": {"code", "message", "details"}}."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend.core.logging import get_logger

log = get_logger("errors")


class ApiError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, details: Any = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class NotFoundError(ApiError):
    status_code, code = 404, "not_found"


class InvalidRequestError(ApiError):
    status_code, code = 422, "invalid_request"


class OriginNotAllowedError(ApiError):
    status_code, code = 403, "origin_not_allowed"


class ConflictError(ApiError):
    status_code, code = 409, "conflict"


class ControllerUnavailableApiError(ApiError):
    status_code, code = 409, "controller_unavailable"


class SimulationFailedError(ApiError):
    status_code, code = 500, "simulation_error"


def _body(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details}}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError) -> JSONResponse:
        if exc.status_code >= 500:
            log.error("%s %s failed: %s", request.method, request.url.path, exc.message)
        return JSONResponse(_body(exc.code, exc.message, exc.details), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {"location": list(err.get("loc", ())), "message": err.get("msg"), "type": err.get("type")}
            for err in exc.errors()
        ]
        return JSONResponse(_body("invalid_request", "request validation failed", details), status_code=422)
