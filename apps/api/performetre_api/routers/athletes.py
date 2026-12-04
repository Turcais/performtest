"""
/api/v1 — sporcular, sonuçlar ve bilimsel motor (Faz 1: okuma + değerlendirme; yazma Faz 2'de).

Yetki iki katmanlı:
1. Uygulama: kulüp üyeliği (liste), personel rolü (profil, değerlendirme).
2. Veritabanı (RLS): görülemeyen satır yoktur. Başka kulübün ya da bağlı olmayan çocuğun kimliği
   bilinse bile yanıt 404'tür (varlığı da sızmaz).
"""
from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, or_, select

from ..auth import DB, CurrentPrincipal, deny
from ..engine import service
from ..errors import not_found
from ..models import Athlete, ClubRole, TestResult, TestSession
from ..schemas import AthleteListOut, AthleteOut, EvaluateIn, EvaluateOut, ResultOut, SessionRefOut

router = APIRouter(prefix="/api/v1", tags=["athletes"])


def _visible_athlete(db: DB, athlete_id: uuid.UUID) -> Athlete:
    athlete = db.get(Athlete, athlete_id)  # RLS: görülemiyorsa None
    if athlete is None:
        raise not_found("athletes.not_found")
    return athlete


def _require_staff(request: Request, principal: CurrentPrincipal, athlete: Athlete) -> None:
    if not principal.has_club_role(athlete.club_id, ClubRole.COACH):
        raise deny(request, principal, "club_role_required:coach", athlete.club_id)


def _escape_like(q: str) -> str:
    return q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/clubs/{club_id}/athletes", response_model=AthleteListOut)
def list_athletes(
    club_id: uuid.UUID,
    request: Request,
    principal: CurrentPrincipal,
    db: DB,
    q: str | None = Query(default=None, max_length=100),
    include_archived: bool = False,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=100_000),
) -> AthleteListOut:
    """Kulübün sporcuları. Veli yalnız bağlı olduğu sporcuları görür (veritabanı süzer)."""
    if not (principal.is_superadmin or club_id in principal.roles):
        raise deny(request, principal, "club_membership_required", club_id)
    stmt = select(Athlete).where(Athlete.club_id == club_id)
    if not include_archived:
        stmt = stmt.where(Athlete.archived_at.is_(None))
    if q and q.strip():
        pattern = f"%{_escape_like(q.strip().lower())}%"
        stmt = stmt.where(or_(func.lower(Athlete.first_name).like(pattern, escape="\\"),
                              func.lower(Athlete.last_name).like(pattern, escape="\\")))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(func.lower(Athlete.last_name), func.lower(Athlete.first_name), Athlete.id)
                      .limit(limit).offset(offset)).all()
    return AthleteListOut(items=[AthleteOut.model_validate(a) for a in rows], total=total or 0)


@router.get("/athletes/{athlete_id}", response_model=AthleteOut)
def get_athlete(athlete_id: uuid.UUID, _: CurrentPrincipal, db: DB) -> AthleteOut:
    return AthleteOut.model_validate(_visible_athlete(db, athlete_id))


@router.get("/athletes/{athlete_id}/results", response_model=list[ResultOut])
def athlete_results(
    athlete_id: uuid.UUID,
    _: CurrentPrincipal,
    db: DB,
    test_name: str | None = Query(default=None, max_length=300),
) -> list[ResultOut]:
    """Silinmemiş sonuçlar, en yeniden eskiye."""
    athlete = _visible_athlete(db, athlete_id)
    stmt = select(TestResult).where(TestResult.athlete_id == athlete.id, TestResult.deleted_at.is_(None))
    if test_name:
        stmt = stmt.where(TestResult.test_name == test_name)
    results = db.scalars(stmt.order_by(TestResult.measured_on.desc(), TestResult.created_at.desc())).all()
    session_ids = {r.session_id for r in results if r.session_id}
    sessions = ({s.id: s for s in db.scalars(select(TestSession).where(TestSession.id.in_(session_ids)))}
                if session_ids else {})
    return [
        ResultOut(
            id=r.id, test_name=r.test_name, category=r.category, battery=r.battery, measured_on=r.measured_on,
            age_at_test=float(r.age_at_test) if r.age_at_test is not None else None,
            session=SessionRefOut.model_validate(sessions[r.session_id]) if r.session_id in sessions else None,
            measures=r.measures, notes=r.notes,
        )
        for r in results
    ]


@router.get("/athletes/{athlete_id}/profile")
def athlete_profile(athlete_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> dict[str, Any]:
    """
    Bilimsel profil (antrenör görünümü): Z profili, bileşik Z, branş eşleştirmesi, ilgi × fiziksel pencere,
    gelişim, grup içi konum, sınır notları. Eski `rapor_verisi` ile aynı hesap; anahtarlar motorunkiler.
    Veli görünümü (veli dili kuralları) Faz 3'te raporla gelir; burada yalnız personel.
    """
    athlete = _visible_athlete(db, athlete_id)
    _require_staff(request, principal, athlete)
    return service.athlete_profile(db, athlete)


@router.post("/athletes/{athlete_id}/evaluate", response_model=EvaluateOut)
def evaluate(athlete_id: uuid.UUID, body: EvaluateIn, request: Request, principal: CurrentPrincipal,
             db: DB) -> dict[str, Any]:
    """Ölçümü kaydetmeden değerlendirir: türetilen değerler, ölçüm yaşı, olağandışı değer uyarısı (engel değil)."""
    athlete = _visible_athlete(db, athlete_id)
    _require_staff(request, principal, athlete)
    return service.evaluate_entry(db, athlete, body.test_name, body.values, body.measured_on)


@router.get("/norms/lookup")
def norm_lookup(
    _: CurrentPrincipal,
    test_name: str = Query(min_length=1, max_length=300),
    variable: str = Query(min_length=1, max_length=200),
    age: float = Query(ge=2, le=110),
    sex: Literal["female", "male"] = Query(),
    value: float = Query(),
    birth_date: date | None = None,
    measured_on: date | None = None,
) -> dict[str, Any]:
    """Yayımlanmış yaş/cinsiyet normundan persentil ve Z. Norm yoksa `norm: null`."""
    return {"norm": service.norm_lookup(test_name, variable, age, sex, value, birth_date, measured_on)}
