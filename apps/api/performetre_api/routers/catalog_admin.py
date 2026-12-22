"""
/api/v1/admin/catalog — katalog ve norm editörü (Faz 4c; yalnız sistem yöneticisi).

Her değişiklik önce taslağa yazılır (`version`: iki yönetici birbirinin üstüne yazmaz, 409), yayınlanınca değiştirilemez
bir sürüm olur ve bütün kulüplerde geçerlidir. Test adları "/" içerdiği için yolda değil sorguda/gövdede taşınır.
"""
from __future__ import annotations

import base64
import binascii
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request, Response, status
from sqlalchemy import select

from .. import audit
from .. import catalog_service as svc
from ..auth import DB, Principal, SuperAdmin
from ..engine import overlay
from ..errors import ApiError, not_found
from ..models import CatalogRelease, User
from ..reports.pdf import file_name
from ..schemas import (
    AdminNormIn, AdminNormListOut, AdminNormOut, AdminNormRefIn, AdminTestCreateIn, AdminTestIn, AdminTestListOut,
    AdminTestOut, AdminTestRefIn, CatalogDraftOut, CatalogPublishIn, CatalogReleaseOut, CatalogRestoreOut,
    DraftVersionIn, ImportParseIn, NormParseOut, TestName, VariableName,
)
from ..tabular import TableError, read_table

router = APIRouter(prefix="/api/v1/admin/catalog", tags=["catalog-admin"])

NameQuery = Annotated[TestName, Query()]
VariableQuery = Annotated[VariableName, Query()]


def _state(db: DB) -> tuple[int, dict, dict]:
    draft = svc.get_draft(db)
    db.commit()  # satır ilk kez oluştuysa kalsın
    return draft.version, svc._normal(draft.payload), svc.live_payload(db)


def _write(db: DB, request: Request, admin: Principal, version: int, action: str, target: str, change: Any) -> None:
    """Kilitli taslağa tek değişiklik: change(taslak, yayındaki) → yeni içerik."""
    draft = svc.locked_draft(db, version)
    svc.save_draft(draft, change(svc._normal(draft.payload), svc.live_payload(db)), admin.id)
    audit.record(db, request, action, actor_id=admin.id, actor_email=admin.user.email, target_type="catalog",
                 target_id=target[:80], details={"name": target, "draft_version": draft.version})
    db.commit()


@router.get("/draft", response_model=CatalogDraftOut)
def get_draft(_: SuperAdmin, db: DB) -> dict:
    """Yayınlanmamış değişiklikler: özet, etkilenen ölçüm sayısı, hatalar (yayını engeller) ve uyarılar."""
    draft = svc.get_draft(db)
    db.commit()
    return svc.draft_view(db, draft)


@router.post("/discard", response_model=CatalogDraftOut)
def discard_draft(body: DraftVersionIn, request: Request, admin: SuperAdmin, db: DB) -> dict:
    """Taslağı yayındaki içeriğe döndürür."""
    _write(db, request, admin, body.version, "catalog.draft_discard", "", lambda _draft, live: live)
    return svc.draft_view(db, svc.get_draft(db))


# ── Testler ────────────────────────────────────────────────────────────────


@router.get("/tests", response_model=AdminTestListOut)
def admin_tests(_: SuperAdmin, db: DB) -> dict:
    version, draft, live = _state(db)
    return {"version": version, "tests": svc.list_tests(draft, live), "shelves": svc.shelves(draft)}


def _test(db: DB, name: str) -> dict:
    version, draft, live = _state(db)
    return {"version": version, **svc.test_view(db, draft, live, name)}


@router.get("/test", response_model=AdminTestOut)
def admin_test(_: SuperAdmin, db: DB, name: NameQuery) -> dict:
    return _test(db, name)


@router.post("/test", response_model=AdminTestOut, status_code=status.HTTP_201_CREATED)
def create_test(body: AdminTestCreateIn, request: Request, admin: SuperAdmin, db: DB) -> dict:
    _write(db, request, admin, body.version, "catalog.draft_test", body.name,
           lambda d, live: svc.set_test(db, d, live, body.model_dump(), create=True))
    return _test(db, body.name)


@router.put("/test", response_model=AdminTestOut)
def update_test(body: AdminTestIn, request: Request, admin: SuperAdmin, db: DB) -> dict:
    _write(db, request, admin, body.version, "catalog.draft_test", body.name,
           lambda d, live: svc.set_test(db, d, live, body.model_dump(), create=False))
    return _test(db, body.name)


@router.post("/test/revert", response_model=CatalogDraftOut)
def revert_test(body: AdminTestRefIn, request: Request, admin: SuperAdmin, db: DB) -> dict:
    """Yerleşik testte özgün içeriğe döner; eklenmiş testi (ölçümü yoksa) kaldırır."""
    _write(db, request, admin, body.version, "catalog.draft_test", body.name,
           lambda d, live: svc.revert_test(db, d, live, body.name))
    return svc.draft_view(db, svc.get_draft(db))


# ── Normlar ────────────────────────────────────────────────────────────────


@router.get("/norms", response_model=AdminNormListOut)
def admin_norms(_: SuperAdmin, db: DB) -> dict:
    version, draft, live = _state(db)
    return {"version": version, "norms": svc.list_norms(draft, live)}


def _norm(db: DB, test: str, variable: str) -> dict:
    version, draft, live = _state(db)
    return {"version": version, **svc.norm_view(db, draft, live, test, variable)}


@router.get("/norm", response_model=AdminNormOut)
def admin_norm(_: SuperAdmin, db: DB, test: NameQuery, variable: VariableQuery) -> dict:
    """Tablo + yayındaki tablo (değişen hücreleri göstermek için). Norm yoksa boş form."""
    return _norm(db, test, variable)


@router.get("/norm/table", response_class=Response)
def norm_table(_: SuperAdmin, db: DB, test: NameQuery, variable: VariableQuery) -> Response:
    """Taslaktaki tablo CSV olarak; norm yoksa boş şablon."""
    rows = _norm(db, test, variable)["rows"]
    name = file_name("Norm", test[:60], variable[:40]).removesuffix(".pdf") + ".csv"
    return Response(svc.table_csv(rows).encode(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


@router.post("/norm/parse", response_model=NormParseOut)
def parse_norm_table(body: ImportParseIn, _: SuperAdmin) -> dict:
    """Dosyayı okur ve denetler; hiçbir şey yazmaz ve dosyayı saklamaz."""
    try:
        table = read_table(body.filename, base64.b64decode(body.content_base64, validate=True))
    except (binascii.Error, ValueError) as e:
        if isinstance(e, TableError):
            raise ApiError(422, e.code, e.code, dict(e.details)) from e
        raise ApiError(422, "import.unreadable", "Bad base64") from e
    rows, problems = svc.parse_table(table)
    return {"rows": [] if problems and any(p["code"] in {"bad_age", "bad_number"} for p in problems) else rows,
            "problems": problems}


@router.put("/norm", response_model=AdminNormOut)
def update_norm(body: AdminNormIn, request: Request, admin: SuperAdmin, db: DB) -> dict:
    _write(db, request, admin, body.version, "catalog.draft_norm", overlay.norm_key(body.test, body.variable),
           lambda d, live: svc.set_norm(db, d, live, body.model_dump()))
    return _norm(db, body.test, body.variable)


@router.post("/norm/revert", response_model=CatalogDraftOut)
def revert_norm(body: AdminNormRefIn, request: Request, admin: SuperAdmin, db: DB) -> dict:
    _write(db, request, admin, body.version, "catalog.draft_norm", overlay.norm_key(body.test, body.variable),
           lambda d, live: svc.revert_norm(db, d, live, body.test, body.variable))
    return svc.draft_view(db, svc.get_draft(db))


# ── Yayın ve sürüm geçmişi ─────────────────────────────────────────────────


@router.post("/publish", response_model=CatalogReleaseOut, status_code=status.HTTP_201_CREATED)
def publish(body: CatalogPublishIn, request: Request, admin: SuperAdmin, db: DB) -> dict:
    draft = svc.locked_draft(db, body.version)
    release = svc.publish(db, draft, body.note, admin.id)
    audit.record(db, request, "catalog.publish", actor_id=admin.id, actor_email=admin.user.email, target_type="catalog",
                 target_id=str(release.id), details={"changes": len(release.changes)})
    db.commit()
    overlay.ensure_current(db, timeout=2)  # bu süreçte hemen; öbür süreçler ilk isteklerinde
    return {"id": release.id, "published_at": release.published_at, "published_by": admin.user.email,
            "note": release.note, "changes": release.changes, "live": True}


@router.get("/releases", response_model=list[CatalogReleaseOut])
def releases(_: SuperAdmin, db: DB, limit: int = Query(default=50, ge=1, le=200)) -> list[dict]:
    """Yeniden eskiye; sonuncusu yerleşik içerik (0)."""
    rows = db.execute(select(CatalogRelease.id, CatalogRelease.published_at, CatalogRelease.note, CatalogRelease.changes,
                             User.full_name).join(User, User.id == CatalogRelease.published_by, isouter=True)
                      .order_by(CatalogRelease.id.desc()).limit(limit)).all()
    out = [{"id": r.id, "published_at": r.published_at, "published_by": r.full_name or "", "note": r.note,
            "changes": r.changes, "live": i == 0} for i, r in enumerate(rows)]
    return [*out, {"id": 0, "published_at": None, "published_by": "", "note": "", "changes": [], "live": not out}]


@router.post("/releases/{release_id}/restore", response_model=CatalogRestoreOut)
def restore_release(release_id: int, body: DraftVersionIn, request: Request, admin: SuperAdmin, db: DB) -> dict:
    """Eski sürümün içeriğini TASLAĞA koyar; yürürlüğe girmesi için yayınlanması gerekir (geçmiş silinmez)."""
    target = overlay.EMPTY
    if release_id:
        row = db.get(CatalogRelease, release_id)
        if row is None:
            raise not_found("catalog_admin.release_not_found")
        target = row.payload
    kept: list[str] = []

    def change(_draft: dict, live: dict) -> dict:
        payload, names = svc.restored_payload(db, target, live)
        kept.extend(names)
        return payload

    _write(db, request, admin, body.version, "catalog.draft_restore", str(release_id), change)
    return {"draft": svc.draft_view(db, svc.get_draft(db)), "kept": kept}
