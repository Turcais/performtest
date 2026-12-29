"""
Kayıt düzelt: değer düzelt · başka sporcuya taşı · sil · geri al (eski Paket 38s). Her işlem önce önizlenir
(yazmaz), sonra uygulanır. Uygulamada önizlemedeki `updated_at` belirteçleri gönderilir: kayıt o arada
değiştiyse 409 `corrections.stale` (eski: "Kayıt dosyası bu arada değişmiş"). Her değişen alan değişiklik
kaydına (yalnız eklenir) yazılır; silme kalıcı değildir (`deleted_at`), geri alınabilir.
Olağandışı değer uyarısı engel değildir (eski onay penceresi istemcide).
Yetki: kaydın kulübünde antrenör/kulüp yöneticisi; veli hiçbir düzeltme ucunu kullanamaz.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Query, Request
from sqlalchemy import select

from .. import audit
from .. import corrections_service as svc
from ..auth import DB, CurrentPrincipal, Principal, deny
from ..engine.overlay import EngineRoute
from ..errors import ApiError, conflict, not_found
from ..models import Athlete, ChangeLogEntry, Club, ClubRole, TestResult, TestSession, User
from ..schemas import (
    ChangeLogOut,
    ChangeOut,
    CorrectIn,
    CorrectionDoneOut,
    CorrectionPreviewOut,
    CorrectionResultOut,
    CorrectPreviewIn,
    DeleteIn,
    MoveIn,
    MovePreviewIn,
    RestoreIn,
)

router = APIRouter(prefix="/api/v1", tags=["corrections"], route_class=EngineRoute)


def _require_club_staff(request: Request, principal: Principal, db: DB, club_id: uuid.UUID) -> Club:
    if not principal.has_club_role(club_id, ClubRole.COACH):
        raise deny(request, principal, "club_role_required:coach", club_id)
    club = db.get(Club, club_id)
    if club is None or club.archived_at is not None:
        raise not_found("clubs.not_found")
    return club


def _error(e: svc.CorrectionError) -> ApiError:
    return ApiError(422, e.code, "Correction not possible", {k: v for k, v in e.details.items()})


def _results(request: Request, principal: Principal, db: DB, ids: list[uuid.UUID]) -> list[TestResult]:
    """Kayıtlar (kilitli, istek sırasıyla); hepsi görünür ve tek kulübe ait olmalı; kullanıcı orada personel."""
    ids = list(dict.fromkeys(ids))
    rows = svc.load_results(db, ids)
    if len(rows) != len(ids):
        raise not_found("corrections.result_not_found")
    clubs = {r.club_id for r in rows}
    if len(clubs) != 1:
        raise ApiError(422, "corrections.mixed_clubs", "Results belong to different clubs")
    _require_club_staff(request, principal, db, clubs.pop())
    return rows


def _check_fresh(rows: list[TestResult], expected: dict[uuid.UUID, datetime]) -> None:
    stale = [str(r.id) for r in rows if expected.get(r.id) != r.updated_at]
    if stale:
        raise conflict("corrections.stale", {"result_ids": stale})


def _preview_out(p: svc.Preview) -> CorrectionPreviewOut:
    return CorrectionPreviewOut(result_id=p.result.id, updated_at=p.result.updated_at,
                                changes=[ChangeOut(field=f, old=svc._jsonable(o), new=svc._jsonable(n))
                                         for f, o, n in p.changes],
                                warnings=p.warnings)


def _target(db: DB, athlete_id: uuid.UUID, club_id: uuid.UUID) -> Athlete:
    a = db.get(Athlete, athlete_id)
    if a is None or a.club_id != club_id or a.anonymized_at is not None:
        raise ApiError(422, "corrections.athlete_not_found", "Target athlete not in this club")
    return a


# ── Seçim: oturum → sporcu → kayıt ─────────────────────────────────────────


@router.get("/clubs/{club_id}/results", response_model=list[CorrectionResultOut])
def club_results(
    club_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB,
    session_id: uuid.UUID | None = None,
    no_session: bool = Query(False, description="Yalnız oturumsuz kayıtlar (eski \"Oturumsuz kayıtlar\")"),
    athlete_id: uuid.UUID | None = None,
    deleted: bool = Query(False, description="true: yalnız silinmişler (geri alma için)"),
) -> list[CorrectionResultOut]:
    _require_club_staff(request, principal, db, club_id)
    stmt = select(TestResult).where(TestResult.club_id == club_id,
                                    TestResult.deleted_at.is_not(None) if deleted else TestResult.deleted_at.is_(None))
    if session_id is not None:
        stmt = stmt.where(TestResult.session_id == session_id)
    elif no_session:
        stmt = stmt.where(TestResult.session_id.is_(None))
    if athlete_id is not None:
        stmt = stmt.where(TestResult.athlete_id == athlete_id)
    rows = list(db.scalars(stmt.order_by(TestResult.created_at, TestResult.source_row).limit(2000)))
    athletes = {a.id: a for a in db.scalars(select(Athlete).where(Athlete.id.in_({r.athlete_id for r in rows})))}
    sessions = {s.id: s.name for s in db.scalars(select(TestSession).where(
        TestSession.id.in_({r.session_id for r in rows if r.session_id})))}
    out = []
    for r in rows:
        a = athletes[r.athlete_id]
        row = svc.legacy_row(r, a, sessions.get(r.session_id))
        out.append(CorrectionResultOut(
            id=r.id, athlete_id=a.id, athlete_name=svc.athlete_name(a), session_id=r.session_id,
            test_name=r.test_name, measured_on=r.measured_on,
            age_at_test=float(r.age_at_test) if r.age_at_test is not None else None, notes=r.notes,
            measures=r.measures, methods=r.methods, entered_variables=svc.entered_variables(row), deleted_at=r.deleted_at,
            updated_at=r.updated_at))
    return out


# ── Değer düzelt ────────────────────────────────────────────────────────────


@router.post("/results/{result_id}/correct/preview", response_model=CorrectionPreviewOut)
def correct_preview(result_id: uuid.UUID, body: CorrectPreviewIn, request: Request, principal: CurrentPrincipal,
                    db: DB) -> CorrectionPreviewOut:
    (r,) = _results(request, principal, db, [result_id])
    try:
        return _preview_out(svc.correct_preview(db, r, body.variable, body.value))
    except svc.CorrectionError as e:
        raise _error(e) from e


@router.post("/results/{result_id}/correct", response_model=CorrectionDoneOut)
def correct(result_id: uuid.UUID, body: CorrectIn, request: Request, principal: CurrentPrincipal,
            db: DB) -> CorrectionDoneOut:
    (r,) = _results(request, principal, db, [result_id])
    _check_fresh([r], {r.id: body.expected_updated_at})
    try:
        p = svc.correct_preview(db, r, body.variable, body.value)
    except svc.CorrectionError as e:
        raise _error(e) from e
    if not p.changes:
        return CorrectionDoneOut(results=0, changes=0)
    athlete_id = r.athlete_id
    svc.apply_changes(r, p.changes)
    svc.log_changes(db, r, "correct", p.changes, principal.id, body.note, athlete_id)
    audit.record(db, request, "results.correct", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=r.club_id, target_type="test_result", target_id=str(r.id),
                 details={"fields": [f for f, _, _ in p.changes]})
    db.commit()
    return CorrectionDoneOut(results=1, changes=len(p.changes))


# ── Başka sporcuya taşı ─────────────────────────────────────────────────────


@router.post("/results/move/preview", response_model=list[CorrectionPreviewOut])
def move_preview(body: MovePreviewIn, request: Request, principal: CurrentPrincipal, db: DB
                 ) -> list[CorrectionPreviewOut]:
    rows = _results(request, principal, db, body.result_ids)
    target = _target(db, body.target_athlete_id, rows[0].club_id)
    try:
        return [_preview_out(p) for p in svc.move_preview(db, rows, target)]
    except svc.CorrectionError as e:
        raise _error(e) from e


@router.post("/results/move", response_model=CorrectionDoneOut)
def move(body: MoveIn, request: Request, principal: CurrentPrincipal, db: DB) -> CorrectionDoneOut:
    rows = _results(request, principal, db, body.result_ids)
    _check_fresh(rows, body.expected)
    target = _target(db, body.target_athlete_id, rows[0].club_id)
    try:
        previews = svc.move_preview(db, rows, target)
    except svc.CorrectionError as e:
        raise _error(e) from e
    n = 0
    for p in previews:
        old_athlete = p.result.athlete_id
        svc.apply_changes(p.result, p.changes)
        svc.log_changes(db, p.result, "move", p.changes, principal.id, body.note, old_athlete)
        n += len(p.changes)
    audit.record(db, request, "results.move", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=rows[0].club_id, target_type="athlete", target_id=str(target.id),
                 details={"results": [str(r.id) for r in rows]})
    db.commit()
    return CorrectionDoneOut(results=len(rows), changes=n)


# ── Sil / geri al ───────────────────────────────────────────────────────────


@router.post("/results/delete", response_model=CorrectionDoneOut)
def delete(body: DeleteIn, request: Request, principal: CurrentPrincipal, db: DB) -> CorrectionDoneOut:
    """Kapsam istemcide seçilir (tek kayıt · sporcunun oturumdaki kayıtları · bütün oturum); kalıcı silme yok."""
    rows = _results(request, principal, db, body.result_ids)
    if any(r.deleted_at is not None for r in rows):
        raise ApiError(422, "corrections.deleted", "Already deleted",
                       {"result_ids": [str(r.id) for r in rows if r.deleted_at is not None]})
    _check_fresh(rows, body.expected)
    for r in rows:
        svc.log_changes(db, r, "delete", [svc.mark_deleted(r, principal.id)], principal.id, body.note, r.athlete_id)
    audit.record(db, request, "results.delete", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=rows[0].club_id, target_type="test_result", target_id=str(rows[0].id),
                 details={"results": [str(r.id) for r in rows]})
    db.commit()
    return CorrectionDoneOut(results=len(rows), changes=len(rows))


@router.post("/results/restore", response_model=CorrectionDoneOut)
def restore(body: RestoreIn, request: Request, principal: CurrentPrincipal, db: DB) -> CorrectionDoneOut:
    """Silinmemiş kayıt sessizce atlanır (eski `kayit_geri_al`)."""
    rows = [r for r in _results(request, principal, db, body.result_ids) if r.deleted_at is not None]
    for r in rows:
        svc.log_changes(db, r, "restore", [svc.unmark_deleted(r)], principal.id, body.note, r.athlete_id)
    if rows:
        audit.record(db, request, "results.restore", actor_id=principal.id, actor_email=principal.user.email,
                     club_id=rows[0].club_id, target_type="test_result", target_id=str(rows[0].id),
                     details={"results": [str(r.id) for r in rows]})
    db.commit()
    return CorrectionDoneOut(results=len(rows), changes=len(rows))


# ── Değişiklik kaydı ────────────────────────────────────────────────────────


@router.get("/clubs/{club_id}/change-log", response_model=list[ChangeLogOut])
def change_log(club_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB,
               result_id: uuid.UUID | None = None, before_id: int | None = None,
               limit: int = Query(100, ge=1, le=500)) -> list[ChangeLogOut]:
    """En yeni önce; `before_id` ile sayfalanır."""
    _require_club_staff(request, principal, db, club_id)
    # Eski değişiklik kaydındaki Sporcu ve Test sütunları: kayıt anındaki değil, bugünkü sporcu adı ve test adı.
    stmt = (select(ChangeLogEntry, User.full_name, Athlete.first_name, Athlete.last_name, TestResult.test_name)
            .outerjoin(User, User.id == ChangeLogEntry.actor_user_id)
            .outerjoin(Athlete, Athlete.id == ChangeLogEntry.athlete_id)
            .outerjoin(TestResult, TestResult.id == ChangeLogEntry.result_id)
            .where(ChangeLogEntry.club_id == club_id))
    if result_id is not None:
        stmt = stmt.where(ChangeLogEntry.result_id == result_id)
    if before_id is not None:
        stmt = stmt.where(ChangeLogEntry.id < before_id)
    rows = db.execute(stmt.order_by(ChangeLogEntry.id.desc()).limit(limit)).all()
    return [ChangeLogOut(id=e.id, occurred_at=e.occurred_at, actor_name=name, action=e.action, result_id=e.result_id,
                         athlete_id=e.athlete_id,
                         athlete_name=f"{first} {last}".strip() if first is not None else None,
                         test_name=test, field=e.field, old_value=e.old_value, new_value=e.new_value,
                         note=e.note) for e, name, first, last, test in rows]
