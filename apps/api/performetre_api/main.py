"""
Performetre API giriş noktası.

Geliştirme:  uvicorn performetre_api.main:app --reload --port 8000
Belgeler:    /api/docs (yalnız geliştirme ortamında)
"""
from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .config import get_settings
from .errors import install_error_handlers
from .middleware import RequestContextMiddleware
from .routers import admin, auth, system


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    docs = not settings.is_production
    app = FastAPI(
        title="Performetre API",
        version=__version__,
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs else None,
    )
    install_error_handlers(app)

    if settings.cors_origins:
        # Web normalde aynı kökenden (Next.js vekili) gelir; CORS yalnız açıkça izinli kökenler için.
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Content-Type", "Authorization", "X-CSRF-Token", "X-Request-ID"],
            expose_headers=["X-Request-ID"],
            max_age=600,
        )
    app.add_middleware(RequestContextMiddleware)

    app.include_router(system.router)
    app.include_router(auth.router)
    app.include_router(admin.router)
    return app


app = create_app()
