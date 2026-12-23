"""
API hata sözleşmesi.

Her hata şu biçimdedir:
    {"error": {"code": "auth.invalid_credentials", "message": "...", "details": {...}, "request_id": "..."}}

`code` sabittir ve ön yüzde kullanıcının diline çevrilir; `message` yalnız
geliştiriciler içindir (İngilizce). İç ayrıntı (yığın izi, SQL) asla dönmez.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg.errors import ReadOnlySqlTransaction
from sqlalchemy.exc import DataError, InternalError
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("performetre.errors")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str = "", details: dict[str, Any] | None = None,
                 headers: dict[str, str] | None = None) -> None:
        super().__init__(message or code)
        self.status = status
        self.code = code
        self.message = message or code
        self.details = details or {}
        self.headers = headers


def unauthorized(code: str = "auth.required") -> ApiError:
    return ApiError(401, code, "Authentication required")


def forbidden(code: str = "auth.forbidden") -> ApiError:
    return ApiError(403, code, "Not allowed")


def not_found(code: str = "common.not_found") -> ApiError:
    return ApiError(404, code, "Not found")


def conflict(code: str, details: dict[str, Any] | None = None) -> ApiError:
    return ApiError(409, code, "Conflict", details)


def _body(request: Request, code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "request_id": getattr(request.state, "request_id", ""),
        }
    }


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(_body(request, exc.code, exc.message, exc.details), status_code=exc.status, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = []
        for err in exc.errors():
            loc = [str(p) for p in err.get("loc", ()) if p not in ("body", "query", "path")]
            fields.append({"field": ".".join(loc), "type": err.get("type", "")})
        return JSONResponse(_body(request, "common.validation", "Validation failed", {"fields": fields}), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "common.not_found", 405: "common.method_not_allowed"}.get(exc.status_code, "common.http_error")
        return JSONResponse(_body(request, code, str(exc.detail)), status_code=exc.status_code)

    @app.exception_handler(InternalError)
    async def _database(request: Request, exc: InternalError) -> JSONResponse:
        if isinstance(exc.orig, ReadOnlySqlTransaction):  # kimliğe bürünmüşken yazma denemesi
            return JSONResponse(_body(request, "auth.impersonation_read_only", "Read-only while impersonating"), status_code=403)
        return await _unhandled(request, exc)

    @app.exception_handler(DataError)
    async def _bad_data(request: Request, exc: DataError) -> JSONResponse:
        """Veritabanının saklayamayacağı değer (NUL karakteri, sınır dışı sayı): istemcinin hatasıdır, 500 değil."""
        log.warning("rejected by database: %s", type(exc.orig).__name__,
                    extra={"request_id": getattr(request.state, "request_id", "")})
        return JSONResponse(_body(request, "common.validation", "Validation failed", {"fields": []}), status_code=422)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error", extra={"request_id": getattr(request.state, "request_id", "")})
        return JSONResponse(_body(request, "common.internal", "Internal server error"), status_code=500)
