"""
Performetre API giriş noktası.

Geliştirme:  uvicorn performetre_api.main:app --reload --port 8000
Belgeler:    /api/docs (yalnız geliştirme ortamında)
"""
from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .config import get_settings
from .db import database_role_problems, get_engine
from .errors import install_error_handlers
from .middleware import BodySizeLimitMiddleware, RequestContextMiddleware
from .routers import admin, athlete_import, athletes, auth, catalog, catalog_admin, comparison, corrections, interest, privacy, reports, sessions, studies, system, system_admin, team, texts


log = logging.getLogger("performetre.startup")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Açılışta veritabanı rolünü denetler: üretimde RLS'i aşabilecek bir rolle API başlamaz."""
    settings = get_settings()
    try:
        with get_engine().connect() as conn:
            problems = database_role_problems(conn)
    except Exception:
        if settings.is_production:
            raise
        log.warning("Veritabanına ulaşılamadı; rol denetimi atlandı (geliştirme).")
        problems = []
    if problems:
        message = "Güvensiz veritabanı rolü: " + "; ".join(problems)
        if settings.is_production:
            raise RuntimeError(message)
        log.warning(message)
    yield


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
        lifespan=lifespan,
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
    app.add_middleware(BodySizeLimitMiddleware)

    app.include_router(system.router)
    app.include_router(auth.router)
    app.include_router(admin.router)
    app.include_router(catalog_admin.router)
    app.include_router(system_admin.router)
    app.include_router(system_admin.admin_router)
    app.include_router(texts.router)
    app.include_router(texts.admin_router)
    app.include_router(team.router)
    app.include_router(athletes.router)
    app.include_router(catalog.router)
    app.include_router(athlete_import.router)
    app.include_router(sessions.router)
    app.include_router(studies.router)
    app.include_router(corrections.router)
    app.include_router(interest.router)
    app.include_router(privacy.router)
    app.include_router(reports.router)
    app.include_router(comparison.router)
    return app


app = create_app()
