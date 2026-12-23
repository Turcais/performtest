"""Sistem sağlığı (Faz 4e): her denetim tek satır — durum, kısa kod ve ekranda gösterilecek değerler."""
from __future__ import annotations

import re
import shutil
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from time import perf_counter

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from . import __version__
from . import settings_service as st
from .auth import utcnow
from .config import get_settings
from .engine import overlay
from .models import BackupRun, CatalogRelease, ServiceStatus
from .reports import pdf
from .schemas import HealthCheckOut, SystemHealthOut

WORKER_SILENT = timedelta(minutes=5)
BACKUP_OVERDUE = timedelta(hours=26)
LOW_DISK = 0.10


@lru_cache
def migration_head() -> str | None:
    """Kodun beklediği şema sürümü: göç dosyalarında kimsenin `down_revision`'ı olmayan sürüm."""
    for root in (Path(__file__).resolve().parents[1], Path.cwd()):
        files = list((root / "migrations" / "versions").glob("*.py"))
        if files:
            found = [dict(re.findall(r'^(revision|down_revision)\s*(?::[^=]+)?=\s*["\']([^"\']+)["\']', f.read_text(), re.M))
                     for f in files]
            heads = {f["revision"] for f in found if "revision" in f} - {f.get("down_revision") for f in found}
            return heads.pop() if len(heads) == 1 else None
    return None


def worker_status(db: Session) -> tuple[bool, datetime | None]:
    row = db.get(ServiceStatus, "backup")
    return (row is not None and row.seen_at >= utcnow() - WORKER_SILENT), row.seen_at if row else None


def _database(db: Session) -> HealthCheckOut:
    start = perf_counter()
    db.execute(text("SELECT 1"))
    ms = round((perf_counter() - start) * 1000, 1)
    size, version = db.execute(text("SELECT pg_database_size(current_database()), current_setting('server_version')")).one()
    return HealthCheckOut(name="database", status="warning" if ms > 250 else "ok", code="slow" if ms > 250 else "ok",
                          data={"ms": ms, "size_bytes": size, "version": version.split()[0]})


def _migrations(db: Session) -> HealthCheckOut:
    current, head = db.scalar(text("SELECT version_num FROM alembic_version")), migration_head()
    code = "unknown" if head is None else "ok" if current == head else "mismatch"
    return HealthCheckOut(name="migrations", status={"ok": "ok", "unknown": "warning", "mismatch": "error"}[code],
                          code=code, data={"current": current, "expected": head})


def _storage() -> HealthCheckOut:
    folder = get_settings().backup_dir
    if not folder or not Path(folder).is_dir():
        return HealthCheckOut(name="storage", status="off", code="off", data={})
    usage = shutil.disk_usage(folder)
    low = usage.free < usage.total * LOW_DISK
    return HealthCheckOut(name="storage", status="warning" if low else "ok", code="low" if low else "ok",
                          data={"free_bytes": usage.free, "total_bytes": usage.total})


def _pdf(db: Session) -> HealthCheckOut:
    if not st.load(db, st.FeatureSettings).server_pdf:
        return HealthCheckOut(name="pdf", status="off", code="off", data={})
    found = pdf.browser_path() is not None
    return HealthCheckOut(name="pdf", status="ok" if found else "error", code="ok" if found else "missing", data={})


def _email(db: Session) -> HealthCheckOut:
    if not st.load(db, st.SmtpSettings).enabled:
        return HealthCheckOut(name="email", status="off", code="off", data={})
    last = db.get(ServiceStatus, "email")
    if last is None:
        return HealthCheckOut(name="email", status="warning", code="untested", data={})
    return HealthCheckOut(name="email", status="ok" if last.ok else "error", code="ok" if last.ok else "failed",
                          data={"at": last.seen_at.isoformat(), "error": None if last.ok else last.detail})


def _backup(db: Session) -> HealthCheckOut:
    alive, seen = worker_status(db)
    last = db.scalar(select(func.max(BackupRun.finished_at)).where(BackupRun.status == "done"))
    latest = db.scalar(select(BackupRun.status).where(BackupRun.status.in_(("done", "failed")))
                       .order_by(BackupRun.created_at.desc()).limit(1))
    data = {"at": last.isoformat() if last else None}
    if not alive:
        return HealthCheckOut(name="backup", status="error", code="worker_down", data=data)
    if latest == "failed":
        return HealthCheckOut(name="backup", status="error", code="failed", data=data)
    if not st.load(db, st.BackupSettings).enabled:
        return HealthCheckOut(name="backup", status="warning", code="schedule_off", data=data)
    if last is None or last < utcnow() - BACKUP_OVERDUE:
        return HealthCheckOut(name="backup", status="warning", code="overdue" if last else "never", data=data)
    return HealthCheckOut(name="backup", status="ok", code="ok", data=data)


def _catalog(db: Session) -> HealthCheckOut:
    release = db.scalar(select(func.max(CatalogRelease.id))) or 0
    return HealthCheckOut(name="catalog", status="ok", code="release" if release else "builtin",
                          data={"version": overlay.version_label(), "release": release})


def check(db: Session, accounts: dict) -> SystemHealthOut:
    checks = [_database(db), _migrations(db), _backup(db), _storage(), _email(db), _pdf(db), _catalog(db),
              HealthCheckOut(name="accounts", status="ok", code="ok", data=accounts)]
    return SystemHealthOut(version=__version__, checked_at=utcnow(), checks=checks)
