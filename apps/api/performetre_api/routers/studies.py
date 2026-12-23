"""
/api/v1 — çalışmalar (tez deseni). Yetki: kulübün antrenörü ya da kulüp yöneticisi; veli görmez (RLS).

Ad değişince çalışmanın oturumlarının adı da değişir ("çalışma · zaman"). Oturumu ya da yarım kalan taslağı olan
ölçüm zamanı çıkarılamaz; adı değiştirilebilir. Çalışma silinince oturumlar ve ölçümler kalır, yalnız bağ kalkar.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from .. import audit
from .. import studies_service as svc
from ..auth import DB, CurrentPrincipal, Principal, deny
from ..engine.overlay import EngineRoute
from ..errors import ApiError, conflict, not_found
from ..models import Club, ClubRole, Study, TestSession
from ..schemas import StudyDesignIn, StudyOut, StudyUpdateIn

router = APIRouter(prefix="/api/v1", tags=["studies"], route_class=EngineRoute)


def _require(request: Request, principal: Principal, db: DB, club_id: uuid.UUID) -> Club:
    if not principal.has_club_role(club_id, ClubRole.COACH):
        raise deny(request, principal, "club_role_required:coach", club_id)
    club = db.get(Club, club_id)
    if club is None or club.archived_at is not None:
        raise not_found("clubs.not_found")
    return club


def _study(request: Request, principal: Principal, db: DB, study_id: uuid.UUID, lock: bool = False) -> Study:
    stmt = select(Study).where(Study.id == study_id)
    s = db.scalars(stmt.with_for_update() if lock else stmt).one_or_none()
    if s is None:
        raise not_found("studies.not_found")
    _require(request, principal, db, s.club_id)
    return s


def _design(db: DB, club_id: uuid.UUID, body: StudyDesignIn, before: svc.Design | None = None) -> svc.Design:
    d = svc.Design(body.tests, body.groups, body.times, body.assignments)
    if problems := svc.problems(db, club_id, d, before):
        raise ApiError(422, "studies.invalid", "Invalid study", {"problems": problems})
    return d


def _name_free(db: DB, club_id: uuid.UUID, name: str, but: uuid.UUID | None = None) -> None:
    taken = db.scalars(select(Study.id).where(Study.club_id == club_id, func.lower(Study.name) == name.lower()))
    if any(x != but for x in taken):
        raise conflict("studies.name_taken")


@router.get("/clubs/{club_id}/studies", response_model=list[StudyOut])
def list_studies(club_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> list[dict]:
    """Kulübün çalışmaları, en son dokunulan önce."""
    _require(request, principal, db, club_id)
    return svc.views(db, list(db.scalars(select(Study).where(Study.club_id == club_id))))


@router.get("/studies/{study_id}", response_model=StudyOut)
def get_study(study_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> dict:
    return svc.views(db, [_study(request, principal, db, study_id)])[0]


@router.post("/clubs/{club_id}/studies", response_model=StudyOut, status_code=status.HTTP_201_CREATED)
def create_study(club_id: uuid.UUID, body: StudyDesignIn, request: Request, principal: CurrentPrincipal,
                 db: DB) -> dict:
    _require(request, principal, db, club_id)
    _name_free(db, club_id, body.name)
    s = Study(club_id=club_id, name=body.name, design=_design(db, club_id, body).dump())
    db.add(s)
    try:
        db.flush()
    except IntegrityError as e:
        db.rollback()
        raise conflict("studies.name_taken") from e
    audit.record(db, request, "studies.create", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=club_id, target_type="study", target_id=str(s.id),
                 details={"tests": len(body.tests), "times": len(body.times), "athletes": len(body.assignments)})
    db.commit()
    db.refresh(s)
    return svc.views(db, [s])[0]


@router.put("/studies/{study_id}", response_model=StudyOut)
def update_study(study_id: uuid.UUID, body: StudyUpdateIn, request: Request, principal: CurrentPrincipal,
                 db: DB) -> dict:
    s = _study(request, principal, db, study_id, lock=True)
    if body.updated_at != s.updated_at:
        raise conflict("studies.changed")
    before = svc.read_design(db, s)
    after = _design(db, s.club_id, body, before)
    _name_free(db, s.club_id, body.name, s.id)
    used = {d.payload["study"]["time"] for d in svc.open_drafts(db, s.id)}
    renames: list[tuple[TestSession, str]] = []
    for time in before.times:
        new = body.renamed_times.get(time, time)
        gone = new not in after.times
        if time in used and (gone or new != time):
            raise conflict("studies.time_in_draft", {"time": time})
        linked = svc.linked_session(db, s, time)
        if linked is None:
            continue
        if gone:
            raise conflict("studies.time_in_use", {"time": time})
        name = svc.session_name(body.name, new)
        if name != linked.name:
            renames.append((linked, name))
    # Takas (Ön ↔ Son) ad tekliğine çarpmasın: önce geçici ad, sonra yenisi
    for x, _ in renames:
        x.name = f"~{x.id}"
    db.flush()
    for x, name in renames:
        x.name, x.study_id = name, s.id
    s.name, s.design = body.name, after.dump()
    s.updated_at = func.now()
    try:
        db.flush()
    except IntegrityError as e:
        db.rollback()
        raise conflict("studies.session_name_taken") from e
    audit.record(db, request, "studies.update", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=s.club_id, target_type="study", target_id=str(s.id),
                 details={"tests": len(after.tests), "times": len(after.times), "athletes": len(after.assignments),
                          "sessions_renamed": len(renames)})
    db.commit()
    db.refresh(s)
    return svc.views(db, [s])[0]


@router.delete("/studies/{study_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_study(study_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> Response:
    s = _study(request, principal, db, study_id, lock=True)
    if n := len(svc.open_drafts(db, s.id)):
        raise conflict("studies.has_open_draft", {"drafts": n})
    detached = db.execute(update(TestSession).where(TestSession.study_id == s.id).values(study_id=None)).rowcount
    audit.record(db, request, "studies.delete", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=s.club_id, target_type="study", target_id=str(s.id), details={"sessions_kept": detached})
    db.delete(s)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
