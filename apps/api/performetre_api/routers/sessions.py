"""
Test Oturumu (saha modu): sunucudaki taslak, gönderim öncesi denetim, gönderim; kaydedilmiş oturumlar.

Yetki: yalnız kulübün antrenörü/kulüp yöneticisi (ve sistem yöneticisi). Veli taslağı hiç görmez (RLS).
Taslak sürümlüdür: her yazma `version` ile gelir; eski sürümle gelen yazma 409 `sessions.draft_conflict`
alır ve yanıtta güncel taslak döner (iki tablet aynı taslağı sessizce ezmez).
Gönderim idempotenttir: aynı taslak ikinci kez gönderilirse aynı oturum döner, yeni kayıt yazılmaz.
"""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from .. import audit
from .. import sessions_service as svc
from .. import studies_service
from ..auth import DB, CurrentPrincipal, Principal, deny
from ..engine.overlay import EngineRoute
from ..errors import ApiError, conflict, not_found
from ..models import Club, ClubRole, SessionDraft, Study, TestResult, TestSession
from ..settings_service import ensure_feature
from ..schemas import (
    DraftCheckOut,
    DraftCreateIn,
    DraftOut,
    DraftPayload,
    DraftSubmitIn,
    DraftSubmitOut,
    DraftSummaryOut,
    DraftUpdateIn,
    JoinedSessionOut,
    SessionDetailOut,
    SessionResultOut,
    SessionSummaryOut,
)

router = APIRouter(prefix="/api/v1", tags=["sessions"], route_class=EngineRoute)


def _require_club_staff(request: Request, principal: Principal, db: DB, club_id: uuid.UUID) -> Club:
    if not principal.has_club_role(club_id, ClubRole.COACH):
        raise deny(request, principal, "club_role_required:coach", club_id)
    club = db.get(Club, club_id)
    if club is None or club.archived_at is not None:
        raise not_found("clubs.not_found")
    return club


def _draft(request: Request, principal: Principal, db: DB, draft_id: uuid.UUID, lock: bool = False) -> SessionDraft:
    stmt = select(SessionDraft).where(SessionDraft.id == draft_id)
    if lock:
        stmt = stmt.with_for_update()
    d = db.scalars(stmt).one_or_none()  # RLS: başka kulübün ya da velinin göremediği taslak → yok
    if d is None:
        raise not_found("sessions.draft_not_found")
    _require_club_staff(request, principal, db, d.club_id)
    return d


def _out(d: SessionDraft) -> DraftOut:
    return DraftOut(id=d.id, club_id=d.club_id, client_id=d.client_id, version=d.version, status=d.status,
                    payload=DraftPayload.model_validate(d.payload), submitted_session_id=d.submitted_session_id,
                    created_at=d.created_at, updated_at=d.updated_at)


def _validated(db: DB, club_id: uuid.UUID, p: DraftPayload, previous: dict) -> dict:
    problems = svc.structural_problems(db, club_id, p, previous.get("tests") or [])
    if problems:
        raise ApiError(422, "sessions.invalid_draft", "Invalid draft", {"problems": _jsonable(problems)})
    if p.methods and svc.has_new_methods(p, previous):
        ensure_feature(db, "camera_measurement")
    return p.model_dump(mode="json")


def _jsonable(problems: list[dict]) -> list[dict]:
    return [{k: (str(v) if isinstance(v, uuid.UUID) else v) for k, v in p.items()} for p in problems]


@router.get("/clubs/{club_id}/session-drafts", response_model=list[DraftSummaryOut])
def list_drafts(club_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> list[DraftSummaryOut]:
    """Açık (gönderilmemiş) taslaklar, en son yazılan önce — "Yarım kalan oturum"."""
    _require_club_staff(request, principal, db, club_id)
    drafts = db.scalars(select(SessionDraft).where(SessionDraft.club_id == club_id, SessionDraft.status == "open")
                        .order_by(SessionDraft.updated_at.desc()).limit(100))
    studies = {str(i): n for i, n in db.execute(select(Study.id, Study.name).where(Study.club_id == club_id))}
    out = []
    for d in drafts:
        p, st = d.payload, d.payload.get("study") or {}
        name = studies_service.session_name(studies[st["id"]], st["time"]) if st.get("id") in studies else \
            (p.get("info") or {}).get("name", "")
        out.append(DraftSummaryOut(
            id=d.id, name=name, study_id=st.get("id"), held_on=(p.get("info") or {}).get("held_on"),
            tests=len(p.get("tests", [])), athletes=len(p.get("athletes", [])),
            values=sum(1 for by_t in (p.get("values") or {}).values() for vals in by_t.values()
                       for v in vals.values() if str(v).strip()),
            version=d.version, updated_at=d.updated_at))
    return out


@router.post("/clubs/{club_id}/session-drafts", response_model=DraftOut, status_code=status.HTTP_201_CREATED)
def create_draft(club_id: uuid.UUID, body: DraftCreateIn, request: Request, response: Response,
                 principal: CurrentPrincipal, db: DB) -> DraftOut:
    """`client_id` aynıysa yeni taslak açılmaz, var olan döner (200): çevrimdışı oluşturulan taslak iki kez oluşmaz."""
    _require_club_staff(request, principal, db, club_id)
    if body.client_id is not None:
        existing = db.scalars(select(SessionDraft).where(SessionDraft.club_id == club_id,
                                                         SessionDraft.client_id == body.client_id)).one_or_none()
        if existing is not None:
            response.status_code = status.HTTP_200_OK
            return _out(existing)
    payload = _validated(db, club_id, body.payload, {})
    d = SessionDraft(club_id=club_id, client_id=body.client_id, created_by=principal.id, updated_by=principal.id,
                     payload=payload, version=1, status="open")
    db.add(d)
    try:
        db.flush()
    except IntegrityError:  # aynı client_id ile eşzamanlı ikinci istek
        db.rollback()
        existing = db.scalars(select(SessionDraft).where(SessionDraft.club_id == club_id,
                                                         SessionDraft.client_id == body.client_id)).one()
        response.status_code = status.HTTP_200_OK
        return _out(existing)
    audit.record(db, request, "sessions.draft_create", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=club_id, target_type="session_draft", target_id=str(d.id))
    db.commit()
    db.refresh(d)
    return _out(d)


@router.get("/session-drafts/{draft_id}", response_model=DraftOut)
def get_draft(draft_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> DraftOut:
    return _out(_draft(request, principal, db, draft_id))


@router.put("/session-drafts/{draft_id}", response_model=DraftOut)
def update_draft(draft_id: uuid.UUID, body: DraftUpdateIn, request: Request, principal: CurrentPrincipal,
                 db: DB) -> DraftOut:
    """Bütün taslak gönderilir (ölçüm sırasında her değerde). Denetim kaydına yazılmaz (çok sık; değer içerir)."""
    d = _draft(request, principal, db, draft_id, lock=True)
    if d.status != "open":
        raise conflict("sessions.draft_submitted", {"session_id": str(d.submitted_session_id)})
    if body.version != d.version:
        raise conflict("sessions.draft_conflict", {"current": _out(d).model_dump(mode="json")})
    d.payload = _validated(db, d.club_id, body.payload, d.payload)
    d.version += 1
    d.updated_by = principal.id
    db.commit()
    db.refresh(d)
    return _out(d)


@router.delete("/session-drafts/{draft_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_draft(draft_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> Response:
    """Yalnız açık taslak silinir (eski "Taslağı sil"); gönderilmiş taslak oturumun izidir, kalır."""
    d = _draft(request, principal, db, draft_id, lock=True)
    if d.status != "open":
        raise conflict("sessions.draft_submitted", {"session_id": str(d.submitted_session_id)})
    audit.record(db, request, "sessions.draft_delete", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=d.club_id, target_type="session_draft", target_id=str(d.id))
    db.delete(d)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _joins(db: DB, built: svc.Built, study: Study | None, p: DraftPayload) -> JoinedSessionOut | None:
    s = studies_service.linked_session(db, study, p.study.time) if study else None
    if s is None:
        return None
    have = set(db.execute(select(TestResult.athlete_id, TestResult.test_name).where(
        TestResult.session_id == s.id, TestResult.deleted_at.is_(None))))
    return JoinedSessionOut(session_id=s.id, held_on=s.held_on,
                            already_recorded=len({(a.id, r["Test"]) for a, r in built.records} & have))


def _check_out(built: svc.Built, name: str, joins: JoinedSessionOut | None) -> DraftCheckOut:
    return DraftCheckOut(
        joins=joins,
        records=len(built.records), athletes=len({a.id for a, _ in built.records}), session_name=name,
        held_on=built.held_on, warnings=built.warnings, derived_notes=built.derived_notes,
        problems=built.problems)


@router.post("/session-drafts/{draft_id}/check", response_model=DraftCheckOut)
def check_draft(draft_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> DraftCheckOut:
    """Gönderim öncesi özet: yazmaz. Olağandışı değerler kaydı engellemez; hatalı hücreler engeller."""
    d = _draft(request, principal, db, draft_id)
    p = DraftPayload.model_validate(d.payload)
    built = svc.build_records(db, d.club_id, p, date.today())
    study = svc.study_of(db, d.club_id, p)
    name = studies_service.session_name(study.name, p.study.time) if study else p.info.name.strip()
    return _check_out(built, name or svc.default_session_name(datetime.now()), _joins(db, built, study, p))


@router.post("/session-drafts/{draft_id}/submit", response_model=DraftSubmitOut)
def submit_draft(draft_id: uuid.UUID, body: DraftSubmitIn, request: Request, principal: CurrentPrincipal,
                 db: DB) -> DraftSubmitOut:
    d = _draft(request, principal, db, draft_id, lock=True)
    if d.status == "submitted":
        s = db.get(TestSession, d.submitted_session_id)
        n = db.scalar(select(func.count()).select_from(TestResult).where(TestResult.session_id == s.id))
        a = db.scalar(select(func.count(func.distinct(TestResult.athlete_id))).where(TestResult.session_id == s.id))
        return DraftSubmitOut(session_id=s.id, session_name=s.name, records=n or 0, athletes=a or 0,
                              already_submitted=True)
    if body.version != d.version:
        raise conflict("sessions.draft_conflict", {"current": _out(d).model_dump(mode="json")})
    p = DraftPayload.model_validate(d.payload)
    built = svc.build_records(db, d.club_id, p, date.today())
    if built.problems:
        raise ApiError(422, "sessions.invalid_values", "Draft has invalid cells",
                       {"problems": _jsonable(built.problems)})
    if not built.records:
        raise ApiError(422, "sessions.nothing_to_submit", "No values entered")
    if built.warnings and not body.confirm_warnings:
        raise conflict("sessions.confirm_warnings", {"warnings": len(built.warnings)})
    now = datetime.now()
    try:
        session = svc.write_session(db, d.club_id, p, built, principal.id, now)
    except IntegrityError as e:  # aynı adla eşzamanlı gönderim: istemci yeniden dener
        db.rollback()
        raise conflict("sessions.retry") from e
    d.status, d.submitted_session_id, d.submitted_at = "submitted", session.id, datetime.now(UTC)
    d.updated_by = principal.id
    athletes = len({a.id for a, _ in built.records})
    audit.record(db, request, "sessions.submit", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=d.club_id, target_type="test_session", target_id=str(session.id),
                 details={"draft_id": str(d.id), "records": len(built.records), "athletes": athletes,
                          "warnings_confirmed": len(built.warnings)})
    db.commit()
    return DraftSubmitOut(session_id=session.id, session_name=session.name, records=len(built.records),
                          athletes=athletes)


# ── Kaydedilmiş oturumlar ───────────────────────────────────────────────────


def _summaries(db: DB, sessions: list[TestSession]) -> list[SessionSummaryOut]:
    ids = [s.id for s in sessions]
    counts = {sid: (n, a) for sid, n, a in db.execute(
        select(TestResult.session_id, func.count(), func.count(func.distinct(TestResult.athlete_id)))
        .where(TestResult.session_id.in_(ids), TestResult.deleted_at.is_(None)).group_by(TestResult.session_id))} \
        if ids else {}
    study_ids = {s.study_id for s in sessions if s.study_id}
    names = {i: n for i, n in db.execute(select(Study.id, Study.name).where(Study.id.in_(study_ids)))} if study_ids else {}
    return [SessionSummaryOut(id=s.id, name=s.name, held_on=s.held_on, location=s.location,
                              administrator=s.administrator, result_count=counts.get(s.id, (0, 0))[0],
                              athlete_count=counts.get(s.id, (0, 0))[1], study_id=s.study_id,
                              study_name=names.get(s.study_id), created_at=s.created_at) for s in sessions]


@router.get("/clubs/{club_id}/sessions", response_model=list[SessionSummaryOut])
def list_sessions(club_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB
                  ) -> list[SessionSummaryOut]:
    """Kulübün oturumları, en yeni önce (eski oturum süzgecindeki sıra). Sayılar silinmemiş kayıtlardan."""
    _require_club_staff(request, principal, db, club_id)
    sessions = list(db.scalars(select(TestSession).where(TestSession.club_id == club_id)
                               .order_by(TestSession.created_at.desc()).limit(500)))
    return _summaries(db, sessions)


@router.get("/sessions/{session_id}", response_model=SessionDetailOut)
def get_session(session_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> SessionDetailOut:
    s = db.get(TestSession, session_id)
    if s is None:
        raise not_found("sessions.not_found")
    _require_club_staff(request, principal, db, s.club_id)
    results = db.scalars(select(TestResult).where(TestResult.session_id == s.id, TestResult.deleted_at.is_(None))
                         .order_by(TestResult.created_at, TestResult.source_row))
    return SessionDetailOut(
        **_summaries(db, [s])[0].model_dump(),
        results=[SessionResultOut(id=r.id, athlete_id=r.athlete_id, test_name=r.test_name, measured_on=r.measured_on,
                                  age_at_test=float(r.age_at_test) if r.age_at_test is not None else None,
                                  notes=r.notes, measures=r.measures, methods=r.methods) for r in results])
