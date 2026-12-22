"""
Arayüz ve rapor metinleri (Faz 4d).

- `GET /api/v1/texts/{dil}`: herkese açık; giriş ekranı da çevrilir. Yalnız arayüz metni düzeltmeleri, kişisel veri yok.
- `/api/v1/admin/texts`: çeviri editörü, yalnız sistem yöneticisi. Kayıt hemen geçerlidir; geçmişten geri alınır.
"""
from __future__ import annotations

import base64
import binascii
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import select

from .. import audit
from .. import text_service as svc
from ..auth import DB, Principal, SuperAdmin
from ..engine.catalog import fold as _fold
from ..engine.overlay import EngineRoute
from ..errors import ApiError, conflict
from ..models import TextRevision, User
from ..reports import icu
from ..reports.messages import DEFAULT_LOCALE, LOCALES
from ..schemas import (
    Locale, PublicTextsOut, TextArea, TextEntryOut, TextImportIn, TextImportOut, TextKey, TextListOut, TextOverviewOut,
    TextReviewIn, TextReviewOut, TextSaveIn,
)

router = APIRouter(prefix="/api/v1", tags=["texts"])
# Katalog metinlerinin anahtarları yürürlükteki katalogdan gelir: editör uçları EngineRoute.
admin_router = APIRouter(prefix="/api/v1", tags=["texts"], route_class=EngineRoute)

StatusFilter = Literal["missing", "unreviewed", "outdated", "reviewed", "edited", "open"]


@router.get("/texts/{locale}", response_model=PublicTextsOut)
def public_texts(locale: Locale, db: DB) -> dict:
    return {"revision": svc.revision(db), "messages": svc.usable_overrides(db, "messages", locale).get(locale, {})}


@admin_router.get("/admin/texts/overview", response_model=TextOverviewOut)
def overview(_: SuperAdmin, db: DB) -> dict:
    rows = []
    for locale in LOCALES:
        row = {"locale": locale, "total": 0, "edited": 0, **dict.fromkeys(svc.STATUSES, 0)}
        for area in svc.areas(locale):
            book = svc.Book(db, area, locale)
            row["total"] += len(book.source)
            row["edited"] += len(book.overrides)
            for key in book.source:
                status = book.status(key)
                if status != "source":
                    row[status] += 1
        rows.append(row)
    return {"locales": rows, "sections": {a: svc.sections(a) for a in svc.AREAS}}


@admin_router.get("/admin/texts", response_model=TextListOut)
def list_texts(
    _: SuperAdmin, db: DB, area: TextArea, locale: Locale,
    section: Annotated[str, Query(max_length=60)] = "",
    status: StatusFilter | None = None,
    q: Annotated[str, Query(max_length=200)] = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    book = svc.Book(db, area, locale)
    words = _fold(q).split()

    def wanted(key: str) -> bool:
        if section and key.split(".", 1)[0] != section:
            return False
        if status == "edited":
            if key not in book.overrides:
                return False
        elif status == "open":
            if book.status(key) in ("reviewed", "source"):
                return False
        elif status and book.status(key) != status:
            return False
        if words:
            text = _fold(f"{key} {book.source[key]} {book.values.get(key, '')}")
            return all(w in text for w in words)
        return True

    keys = [k for k in book.source if wanted(k)]
    return {"items": [book.item(k) for k in keys[offset:offset + limit]], "total": len(keys)}


def _entry(db: DB, area: str, key: str, locale: str) -> dict[str, Any]:
    svc.require_key(area, key)
    history = db.execute(
        select(TextRevision, User.full_name).join(User, User.id == TextRevision.changed_by, isouter=True)
        .where(TextRevision.area == area, TextRevision.key == key, TextRevision.locale == locale)
        .order_by(TextRevision.id.desc()).limit(20)).all()
    return {
        **svc.Book(db, area, locale).item(key),
        "placeholders": [] if area == "catalog" else sorted(icu.arguments(svc.builtin(area, DEFAULT_LOCALE)[key])),
        "others": {o: v for o in LOCALES if o not in (locale, DEFAULT_LOCALE)
                   and (v := svc.Book(db, area, o).values.get(key)) is not None},
        "history": [{"id": r.id, "action": r.action, "old_value": r.old_value, "new_value": r.new_value,
                     "reviewed": r.reviewed, "changed_by": name or "", "changed_at": r.changed_at} for r, name in history],
    }


@admin_router.get("/admin/texts/entry", response_model=TextEntryOut)
def get_entry(_: SuperAdmin, db: DB, area: TextArea, key: Annotated[TextKey, Query()], locale: Locale) -> dict:
    return _entry(db, area, key, locale)


def _audit(db: DB, request: Request, admin: Principal, action: str, target: str, details: dict[str, Any]) -> None:
    audit.record(db, request, action, actor_id=admin.id, actor_email=admin.user.email, target_type="text",
                 target_id=target[:80], details=details)


@admin_router.put("/admin/texts/entry", response_model=TextEntryOut)
def save_entry(body: TextSaveIn, request: Request, admin: SuperAdmin, db: DB) -> dict:
    """Tek metni kaydeder (hemen yayında). `value: null` yerleşik metne döndürür."""
    if svc.save(db, body.area, body.key, body.locale, body.value, body.reviewed, body.fingerprint, admin.id):
        _audit(db, request, admin, "texts.save", body.key,
               {"area": body.area, "locale": body.locale, "reverted": body.value is None, "reviewed": body.reviewed})
    db.commit()
    return _entry(db, body.area, body.key, body.locale)


@admin_router.post("/admin/texts/review", response_model=TextReviewOut)
def review(body: TextReviewIn, request: Request, admin: SuperAdmin, db: DB) -> dict:
    """Görülen metinleri değiştirmeden "gözden geçirildi" sayar; bu arada değişen atlanır."""
    done, skipped = svc.mark_reviewed(db, body.area, body.locale, {i.key: i.fingerprint for i in body.items}, admin.id)
    if done:
        _audit(db, request, admin, "texts.review", body.locale, {"area": body.area, "locale": body.locale, "count": done})
    db.commit()
    return {"reviewed": done, "skipped": skipped}


@admin_router.get("/admin/texts/export", response_class=Response)
def export(_: SuperAdmin, db: DB, locale: Locale, format: Literal["xliff", "json"] = "xliff",
           only_open: bool = False) -> Response:
    """Bütün metinler (arayüz + rapor + katalog) tek dosyada; çevirmene gönderilip geri alınabilir."""
    if locale == DEFAULT_LOCALE and format == "xliff":
        raise ApiError(422, "texts.no_source_xliff", "Source language has no translation file")
    books = [svc.Book(db, area, locale) for area in svc.areas(locale)]
    data, media, ext = ((svc.export_xliff(books, only_open), "application/xliff+xml", "xlf") if format == "xliff"
                        else (svc.export_json(books, only_open), "application/json", "json"))
    return Response(data, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="performetre-{locale}.{ext}"', "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff"})


@admin_router.post("/admin/texts/import", response_model=TextImportOut)
def import_file(body: TextImportIn, request: Request, admin: SuperAdmin, db: DB) -> dict:
    """Önce önizleme (`apply_revision` yok), sonra aynı dosyayla uygulama. Arada metinler değiştiyse 409."""
    try:
        data = base64.b64decode(body.content_base64, validate=True)
    except (binascii.Error, ValueError) as e:
        raise ApiError(422, "texts.unreadable", "Bad base64") from e
    locale, units = svc.parse_file(data)
    if locale != body.locale:
        raise ApiError(422, "texts.other_locale", "File is for another language", {"locale": locale})
    apply = body.apply_revision is not None
    svc.lock(db)
    revision = svc.revision(db)
    if apply and body.apply_revision != revision:
        raise conflict("texts.conflict")
    result = svc.import_units(db, locale, units, body.reviewed, admin.id, apply)
    if apply:
        _audit(db, request, admin, "texts.import", locale,
               {"locale": locale, "changes": len(result["changes"]), "reviewed": result["reviewed"],
                "problems": len(result["problems"])})
        db.commit()
        revision = svc.revision(db)
    else:
        db.rollback()  # kilidi bırak
    return {**result, "revision": revision, "applied": apply}
