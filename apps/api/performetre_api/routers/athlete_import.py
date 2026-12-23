"""
/api/v1/clubs/{club_id}/athletes/import — toplu sporcu içe aktarma sihirbazı (Faz 2).

Durumsuz üç adım; dosya sunucuda saklanmaz:
1. parse   — dosya (base64) → başlıklar, satırlar, önerilen sütun eşlemesi.
2. preview — eşleme + satırlar → her satır için yorumlanan değerler, hatalar, uyarılar, aynı ad (kulüpte / dosyada).
3. commit  — aynı girdi + atlanacak satırlar + uyarı onayı → tek işlemde yazar. Atlanmayan bir satırda hata
             varsa hiçbir şey yazılmaz (422). Kurallar tek formla aynı (`athletes_service.check`).
"""
from __future__ import annotations

import base64
import binascii
import uuid
from typing import Any

from fastapi import APIRouter, Request
from sqlalchemy import func, select

from .. import athletes_service as rules
from .. import audit
from ..auth import DB, CurrentPrincipal
from ..engine.overlay import EngineRoute
from ..errors import ApiError, conflict
from ..models import Athlete
from ..schemas import ImportCommitOut, ImportParseIn, ImportPreviewOut, ImportRowsIn, ImportTableOut
from ..settings_service import require_feature
from ..tabular import TableError, read_table, suggest_mapping
from .athletes import _require_club_staff

router = APIRouter(prefix="/api/v1/clubs/{club_id}/athletes/import", tags=["athlete-import"], route_class=EngineRoute,
                   dependencies=[require_feature("athlete_import")])


@router.post("/parse", response_model=ImportTableOut)
def parse(club_id: uuid.UUID, body: ImportParseIn, request: Request, principal: CurrentPrincipal, db: DB) -> dict:
    _require_club_staff(request, principal, db, club_id)
    try:
        data = base64.b64decode(body.content_base64, validate=True)
    except (binascii.Error, ValueError) as e:
        raise ApiError(422, "import.unreadable", "Bad base64") from e
    try:
        table = read_table(body.filename, data)
    except TableError as e:
        raise ApiError(422, e.code, e.code, dict(e.details)) from e
    return {"columns": table.columns, "rows": table.rows, "suggested_mapping": suggest_mapping(table.columns)}


def _preview(db: DB, club_id: uuid.UUID, body: ImportRowsIn) -> dict[str, Any]:
    cols = body.columns
    unknown = [c for c in body.mapping.values() if c and c not in cols]
    if unknown:
        raise ApiError(422, "import.unknown_column", "Unknown column", {"columns": unknown})
    if not (body.mapping.get("full_name") or (body.mapping.get("first_name") and body.mapping.get("last_name"))):
        raise ApiError(422, "import.name_not_mapped", "Map full_name or first_name + last_name")
    existing = {(f.lower(), l.lower()) for f, l in db.execute(
        select(func.lower(Athlete.first_name), func.lower(Athlete.last_name)).where(Athlete.club_id == club_id))}
    skip = set(body.skip)
    seen: dict[tuple[str, str], int] = {}
    out, counts = [], {"ok": 0, "with_warnings": 0, "with_errors": 0, "skipped": 0}
    for i, raw in enumerate(body.rows):
        row = dict(zip(cols, raw + [""] * (len(cols) - len(raw)), strict=False))
        values, parse_errors = rules.row_values(row, body.mapping, body.date_order)
        c = rules.check(values)
        errors = parse_errors + [e for e in c.errors if e["field"] not in {p["field"] for p in parse_errors}]
        v = c.values
        key = (v.first_name.lower(), v.last_name.lower())
        dup_existing = key in existing
        dup_file = seen.get(key)
        warnings = list(c.warnings) if not errors else []
        if dup_existing:
            warnings.append({"kind": "duplicate_name", "count": 1})
        if dup_file is not None:
            warnings.append({"kind": "duplicate_in_file", "row": dup_file})
        if i not in skip and v.first_name:
            seen.setdefault(key, i)
        if i in skip:
            counts["skipped"] += 1
        elif errors:
            counts["with_errors"] += 1
        elif warnings:
            counts["with_warnings"] += 1
        else:
            counts["ok"] += 1
        out.append({"index": i, **{k: getattr(v, k) for k in ("first_name", "last_name", "sex", "birth_date", "age",
                                                               "height_cm", "weight_kg", "sport", "level",
                                                               "group_name", "weekly_training")},
                    "errors": errors, "warnings": warnings, "duplicate_existing": dup_existing,
                    "duplicate_in_file": dup_file, "_check": c})
    return {"rows": out, **counts}


@router.post("/preview", response_model=ImportPreviewOut)
def preview(club_id: uuid.UUID, body: ImportRowsIn, request: Request, principal: CurrentPrincipal, db: DB) -> dict:
    _require_club_staff(request, principal, db, club_id)
    return _preview(db, club_id, body)


@router.post("/commit", response_model=ImportCommitOut)
def commit(club_id: uuid.UUID, body: ImportRowsIn, request: Request, principal: CurrentPrincipal, db: DB) -> dict:
    _require_club_staff(request, principal, db, club_id)
    p = _preview(db, club_id, body)
    todo = [r for r in p["rows"] if r["index"] not in set(body.skip)]
    if any(r["errors"] for r in todo):
        raise ApiError(422, "import.has_errors", "Rows with errors",
                       {"rows": [r["index"] for r in todo if r["errors"]][:50]})
    if not todo:
        raise ApiError(422, "import.nothing_to_import", "Nothing to import")
    if any(r["warnings"] for r in todo) and not body.confirm_warnings:
        raise conflict("import.confirm_warnings", {"rows": [r["index"] for r in todo if r["warnings"]][:50]})
    for r in todo:
        c: rules.Check = r["_check"]
        athlete = Athlete(club_id=club_id, first_name="", last_name="", sex=c.values.sex)
        rules.apply(athlete, c.values)
        db.add(athlete)
    db.flush()
    audit.record(db, request, "athletes.import", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=club_id, target_type="club", target_id=str(club_id),
                 details={"created": len(todo), "skipped": len(body.skip),
                          "with_warnings": sum(1 for r in todo if r["warnings"])})
    db.commit()
    return {"created": len(todo)}
