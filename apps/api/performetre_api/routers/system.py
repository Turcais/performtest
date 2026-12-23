"""/api/v1/health ve /api/v1/dashboard."""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import or_, select, text

from .. import __version__
from ..auth import DB, CurrentPrincipal
from ..models import AuditEvent
from ..schemas import AuditEventOut, DashboardOut
from .admin import overview
from .auth import principal_me

router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get("/health")
def health() -> dict[str, str]:
    """Canlılık: süreç ayakta mı. Ayrıntı (sürüm dışında) sızdırmaz."""
    return {"status": "ok", "version": __version__}


@router.get("/health/ready")
def ready(db: DB) -> JSONResponse:
    """Hazırlık: veritabanına ulaşılıyor mu."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return JSONResponse({"status": "ok"})


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(principal: CurrentPrincipal, db: DB) -> DashboardOut:
    stmt = select(AuditEvent).order_by(AuditEvent.id.desc()).limit(8)
    if not principal.is_superadmin:
        # Kullanıcı yalnız kendi hareketlerini görür (kulüp akışı Faz 1'de).
        stmt = stmt.where(or_(AuditEvent.actor_user_id == principal.id))
    return DashboardOut(
        user=principal_me(db, principal),
        overview=overview(db) if principal.is_superadmin else None,
        recent_activity=[AuditEventOut.model_validate(e) for e in db.scalars(stmt)],
    )
