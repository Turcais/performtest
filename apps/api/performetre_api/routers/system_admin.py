"""
Sistem (Faz 4e): marka, e-posta (SMTP), özellikler, yedek ve sağlık. Yalnız sistem yöneticisi.

Marka (ad, renk, logo) giriş sayfasında da göründüğü için okuma ucu herkese açıktır; başka hiçbir ayar değildir.
"""
from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from .. import audit, email_service, health_service
from .. import settings_service as st
from ..auth import DB, Principal, SuperAdmin, utcnow
from ..config import get_settings
from ..engine.overlay import EngineRoute
from ..errors import ApiError, conflict, not_found
from ..models import BackupRun, BrandLogo, ServiceStatus
from ..schemas import (
    BackupConfig,
    BackupRunOut,
    BackupsOut,
    BrandIn,
    BrandOut,
    FeaturesIn,
    FeaturesOut,
    LogoIn,
    ReauthIn,
    SmtpIn,
    SmtpOut,
    SystemHealthOut,
)
from ..security import secretbox
from .admin import overview
from .auth import reauth
from .reports import fresh_report_texts

router = APIRouter(prefix="/api/v1/brand", tags=["brand"])
# EngineRoute: sağlık ekranı katalog sürümünü de yazar.
admin_router = APIRouter(prefix="/api/v1/admin/system", tags=["system-admin"], route_class=EngineRoute)


def _record(db: DB, request: Request, admin: Principal, action: str, details: dict | None = None, target_id: str = "") -> None:
    audit.record(db, request, f"system.{action}", actor_id=admin.id, actor_email=admin.user.email,
                 target_type="system", target_id=target_id, details=details)


# ── Marka ──────────────────────────────────────────────────────────────────


def _brand_out(db: DB) -> BrandOut:
    brand = st.load(db, st.BrandSettings)
    return BrandOut(org_name=brand.org_name, accent=brand.accent, logo_version=st.logo_version(db))


@router.get("", response_model=BrandOut)
def get_brand(db: DB) -> BrandOut:
    return _brand_out(db)


@router.get("/logo")
def get_logo(db: DB, v: str | None = None) -> Response:
    logo = db.get(BrandLogo, 1)
    if logo is None:
        raise not_found()
    fresh = v is not None and logo.sha256.startswith(v)
    return Response(logo.data, media_type=logo.content_type, headers={
        "Cache-Control": "public, max-age=31536000, immutable" if fresh else "no-cache",
        "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'",
    })


@admin_router.put("/brand", response_model=BrandOut)
def set_brand(body: BrandIn, request: Request, admin: SuperAdmin, db: DB) -> BrandOut:
    st.store(db, st.BrandSettings(**body.model_dump()), admin.id)
    _record(db, request, admin, "brand", body.model_dump())
    db.commit()
    return _brand_out(db)


@admin_router.put("/brand/logo", response_model=BrandOut)
def set_logo(body: LogoIn, request: Request, admin: SuperAdmin, db: DB) -> BrandOut:
    content_type, data = st.checked_logo(body.content_base64)
    db.merge(BrandLogo(id=1, content_type=content_type, data=data, sha256=hashlib.sha256(data).hexdigest(), updated_at=utcnow()))
    _record(db, request, admin, "logo", {"content_type": content_type, "bytes": len(data)})
    db.commit()
    return _brand_out(db)


@admin_router.delete("/brand/logo", response_model=BrandOut)
def delete_logo(request: Request, admin: SuperAdmin, db: DB) -> BrandOut:
    logo = db.get(BrandLogo, 1)
    if logo is not None:
        db.delete(logo)
        _record(db, request, admin, "logo", {"removed": True})
        db.commit()
    return _brand_out(db)


# ── E-posta ────────────────────────────────────────────────────────────────


def _smtp_out(db: DB) -> SmtpOut:
    cfg = st.load(db, st.SmtpSettings)
    last = db.get(ServiceStatus, "email", populate_existing=True)
    return SmtpOut(**cfg.model_dump(exclude={"password_sealed"}), has_password=bool(cfg.password_sealed),
                   public_url=get_settings().web_url, last_ok=last.ok if last else None,
                   last_code=last.detail if last else None, last_at=last.seen_at if last else None)


@admin_router.get("/smtp", response_model=SmtpOut)
def get_smtp(_: SuperAdmin, db: DB) -> SmtpOut:
    return _smtp_out(db)


@admin_router.put("/smtp", response_model=SmtpOut)
def set_smtp(body: SmtpIn, request: Request, admin: SuperAdmin, db: DB) -> SmtpOut:
    old = st.load(db, st.SmtpSettings)
    values = body.model_dump(exclude={"password"})
    if body.password is None:
        # Kayıtlı parola yalnız kaydedildiği sunucuya gider: adres değişince yeniden istenir (parolayı dışarı çekme yolu).
        if old.password_sealed and (old.host, old.port, old.username) != (body.host, body.port, body.username):
            raise ApiError(422, "system.smtp_password_required", "Re-enter the password when the server or user changes")
        sealed = old.password_sealed
    else:
        sealed = secretbox.seal(body.password, email_service.PURPOSE, get_settings().secret_key) if body.password else ""
    st.store(db, st.SmtpSettings(**values, password_sealed=sealed), admin.id)
    _record(db, request, admin, "smtp", {**values, "password_changed": body.password is not None})
    db.commit()
    return _smtp_out(db)


@admin_router.post("/smtp/test", response_model=SmtpOut, dependencies=[Depends(fresh_report_texts)])
def test_smtp(request: Request, admin: SuperAdmin, db: DB) -> SmtpOut:
    """Yöneticinin KENDİ adresine deneme iletisi (kayıtlı ayarlarla; gönderim kapalıyken de denenebilir)."""
    try:
        email_service.send_test(db, admin.user.email, admin.user.preferred_locale)
    except email_service.EmailError as exc:
        _record(db, request, admin, "smtp_test", {"result": exc.code})
        db.commit()
        raise ApiError(409, f"system.email_{exc.code}", "Test e-mail could not be sent") from exc
    _record(db, request, admin, "smtp_test", {"result": "sent"})
    db.commit()
    return _smtp_out(db)


# ── Özellikler ─────────────────────────────────────────────────────────────


@admin_router.get("/features", response_model=FeaturesOut)
def get_features(_: SuperAdmin, db: DB) -> dict:
    return st.load(db, st.FeatureSettings).model_dump()


@admin_router.put("/features", response_model=FeaturesOut)
def set_features(body: FeaturesIn, request: Request, admin: SuperAdmin, db: DB) -> dict:
    old, new = st.load(db, st.FeatureSettings).model_dump(), body.model_dump()
    st.store(db, st.FeatureSettings(**new), admin.id)
    _record(db, request, admin, "features", {k: v for k, v in new.items() if old[k] != v})
    db.commit()
    return new


# ── Yedek ──────────────────────────────────────────────────────────────────


@admin_router.get("/backups", response_model=BackupsOut)
def get_backups(_: SuperAdmin, db: DB) -> BackupsOut:
    alive, seen = health_service.worker_status(db)
    folder = get_settings().backup_dir
    return BackupsOut(
        config=BackupConfig(**st.load(db, st.BackupSettings).model_dump()),
        worker_alive=alive, worker_seen_at=seen, can_download=bool(folder) and Path(folder).is_dir(),
        runs=[BackupRunOut.model_validate(r)
              for r in db.scalars(select(BackupRun).order_by(BackupRun.created_at.desc()).limit(60))],
    )


@admin_router.put("/backups/config", response_model=BackupConfig)
def set_backup_config(body: BackupConfig, request: Request, admin: SuperAdmin, db: DB) -> BackupConfig:
    st.store(db, st.BackupSettings(**body.model_dump()), admin.id)
    _record(db, request, admin, "backup_config", body.model_dump())
    db.commit()
    return body


@admin_router.post("/backups", response_model=BackupRunOut, status_code=status.HTTP_202_ACCEPTED)
def request_backup(request: Request, admin: SuperAdmin, db: DB) -> BackupRunOut:
    if not health_service.worker_status(db)[0]:
        raise conflict("system.backup_worker_down")
    try:
        run_id = db.scalar(insert(BackupRun).values(kind="manual", requested_by=admin.id).returning(BackupRun.id))
    except IntegrityError:  # uq_backup_runs_active
        db.rollback()
        raise conflict("system.backup_already_running") from None
    _record(db, request, admin, "backup_request", target_id=str(run_id))
    db.commit()
    return BackupRunOut.model_validate(db.get(BackupRun, run_id))


@admin_router.post("/backups/{run_id}/download")
def download_backup(run_id: uuid.UUID, body: ReauthIn, request: Request, admin: SuperAdmin, db: DB) -> FileResponse:
    """Yedek BÜTÜN kulüplerin kişisel verisini içerir: parola (ve ikinci adım) yeniden istenir, indirme kaydedilir."""
    reauth(db, request, admin, body.password, body.code, "system.backup_download")
    run = db.get(BackupRun, run_id)
    folder = get_settings().backup_dir
    if run is None or run.status != "done" or not run.file_name or not folder:
        raise not_found("system.backup_not_found")
    path = Path(folder) / run.file_name  # ad veritabanı kısıtıyla denetli: yol parçası içeremez
    if not path.is_file():
        raise not_found("system.backup_not_found")
    _record(db, request, admin, "backup_download", {"file": run.file_name}, str(run.id))
    db.commit()
    return FileResponse(path, media_type="application/octet-stream", filename=run.file_name,
                        headers={"Cache-Control": "no-store"})


# ── Sağlık ─────────────────────────────────────────────────────────────────


@admin_router.get("/health", response_model=SystemHealthOut)
def system_health(_: SuperAdmin, db: DB) -> SystemHealthOut:
    o = overview(db)
    return health_service.check(db, {"sessions_active": o.sessions_active, "failed_logins_24h": o.failed_logins_24h,
                                     "denied_24h": o.denied_24h})
