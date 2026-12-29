"""
/api/v1 — sporcular, sonuçlar ve bilimsel motor (Faz 1: okuma + değerlendirme; Faz 2: ekleme, düzenleme, arşiv).

Yetki iki katmanlı:
1. Uygulama: kulüp üyeliği (liste), personel rolü (profil, değerlendirme).
2. Veritabanı (RLS): görülemeyen satır yoktur. Başka kulübün ya da bağlı olmayan çocuğun kimliği
   bilinse bile yanıt 404'tür (varlığı da sızmaz).
"""
from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Literal

from datetime import UTC, datetime

from fastapi import APIRouter, Query, Request, status
from sqlalchemy import func, or_, select

from .. import athletes_service as rules
from .. import audit
from ..auth import DB, CurrentPrincipal, Principal, deny
from ..engine import service
from ..engine.results import results_overview
from ..engine.overlay import EngineRoute
from ..errors import ApiError, conflict, not_found
from ..models import Athlete, Club, ClubRole, TestResult, TestSession
from ..schemas import (
    AthleteCheckOut, AthleteIn, AthleteListOut, AthleteOptionsOut, AthleteOut, EvaluateIn, EvaluateOut, ResultOut,
    ResultsOverviewOut, SessionRefOut,
)

router = APIRouter(prefix="/api/v1", tags=["athletes"], route_class=EngineRoute)


def _visible_athlete(db: DB, athlete_id: uuid.UUID) -> Athlete:
    athlete = db.get(Athlete, athlete_id)  # RLS: görülemiyorsa None
    if athlete is None:
        raise not_found("athletes.not_found")
    return athlete


def _require_staff(request: Request, principal: CurrentPrincipal, athlete: Athlete) -> None:
    if not principal.has_club_role(athlete.club_id, ClubRole.COACH):
        raise deny(request, principal, "club_role_required:coach", athlete.club_id)


def _not_anonymized(athlete: Athlete) -> None:
    if athlete.anonymized_at is not None:
        raise conflict("athletes.anonymized")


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
            measures=r.measures, methods=r.methods, notes=r.notes,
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


@router.get("/athletes/{athlete_id}/results-overview", response_model=ResultsOverviewOut)
def athlete_results_overview(
    athlete_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB,
    session_id: uuid.UUID | None = Query(default=None, description="Oturum süzgeci (gelişim, özet, güçlü yönler)"),
) -> dict[str, Any]:
    """
    Sonuçlar ekranı (eski dört soru kartı + ayrıntılı analiz). Yaşıt konumu ve branş bütün kayıtlarla
    hesaplanır; havuzdaki öbür sporcuların değerleri yanıta girmez. Personel.
    """
    athlete = _visible_athlete(db, athlete_id)
    _require_staff(request, principal, athlete)
    if session_id is not None:
        sess = db.get(TestSession, session_id)
        if sess is None or sess.club_id != athlete.club_id:
            raise not_found("sessions.not_found")
    return results_overview(db, athlete, session_id)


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
    db: DB,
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


# ── Faz 2: ekleme, düzenleme, arşiv ────────────────────────────────────────


@router.get("/athlete-options", response_model=AthleteOptionsOut)
def athlete_options(_: CurrentPrincipal, db: DB) -> dict:
    """Formdaki seçenekler: kod (çeviri anahtarı) + saklanan değer (motorun okuduğu eski değer)."""
    return {
        "sports": [{"code": c, "value": v} for c, v in rules.SPORTS],
        "levels": [{"code": c, "value": v} for c, v in rules.LEVELS],
        "training": [{"code": c, "value": v} for c, v in rules.training_options()],
    }


def _require_club_staff(request: Request, principal: Principal, db: DB, club_id: uuid.UUID) -> Club:
    if not principal.has_club_role(club_id, ClubRole.COACH):
        raise deny(request, principal, "club_role_required:coach", club_id)
    club = db.get(Club, club_id)
    if club is None or club.archived_at is not None:
        raise not_found("clubs.not_found")
    return club


def _values(body: AthleteIn) -> rules.AthleteValues:
    return rules.AthleteValues(**body.model_dump(exclude={"confirm_warnings"}))


def _checked(db: DB, club_id: uuid.UUID, body: AthleteIn, exclude: uuid.UUID | None = None
             ) -> tuple[rules.Check, list[uuid.UUID]]:
    c = rules.check(_values(body))
    dups = rules.duplicates(db, club_id, c.values.first_name, c.values.last_name, exclude) if c.ok else []
    if dups:
        c.warnings.append({"kind": "duplicate_name", "count": len(dups)})
    return c, dups


def _enforce(c: rules.Check, confirm: bool) -> None:
    if c.errors:
        raise ApiError(422, "athletes.invalid", "Invalid athlete", {"fields": c.errors})
    if c.warnings and not confirm:
        raise conflict("athletes.confirm_warnings", {"warnings": c.warnings})


@router.post("/clubs/{club_id}/athletes/check", response_model=AthleteCheckOut)
def check_athlete(club_id: uuid.UUID, body: AthleteIn, request: Request, principal: CurrentPrincipal,
                  db: DB, athlete_id: uuid.UUID | None = None) -> dict:
    """Kaydetmeden denetler: engelleyen hatalar, onay isteyen uyarılar, aynı adlı sporcular."""
    _require_club_staff(request, principal, db, club_id)
    c, dups = _checked(db, club_id, body, athlete_id)
    return {"errors": c.errors, "warnings": c.warnings, "duplicates": dups, "first_name": c.values.first_name,
            "last_name": c.values.last_name, "age": c.values.age}


@router.post("/clubs/{club_id}/athletes", response_model=AthleteOut, status_code=status.HTTP_201_CREATED)
def create_athlete(club_id: uuid.UUID, body: AthleteIn, request: Request, principal: CurrentPrincipal,
                   db: DB) -> AthleteOut:
    """Uyarı varsa `confirm_warnings: true` olmadan 409 (eski formdaki "Değerleri kontrol ettim")."""
    _require_club_staff(request, principal, db, club_id)
    c, _ = _checked(db, club_id, body)
    _enforce(c, body.confirm_warnings)
    athlete = Athlete(club_id=club_id, first_name="", last_name="", sex=c.values.sex)
    rules.apply(athlete, c.values)
    athlete.legacy_name = ""
    db.add(athlete)
    db.flush()
    audit.record(db, request, "athletes.create", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=club_id, target_type="athlete", target_id=str(athlete.id),
                 details={"warnings_confirmed": [w["kind"] for w in c.warnings]})
    db.commit()
    return AthleteOut.model_validate(athlete)


@router.put("/athletes/{athlete_id}", response_model=AthleteOut)
def update_athlete(athlete_id: uuid.UUID, body: AthleteIn, request: Request, principal: CurrentPrincipal,
                   db: DB) -> AthleteOut:
    """Bütün profil alanları birlikte gönderilir (form). Değişen alan adları denetim kaydına (değerler değil)."""
    athlete = _visible_athlete(db, athlete_id)
    _require_staff(request, principal, athlete)
    _not_anonymized(athlete)
    c, _ = _checked(db, athlete.club_id, body, athlete.id)
    _enforce(c, body.confirm_warnings)
    changed = rules.apply(athlete, c.values)
    if changed:
        audit.record(db, request, "athletes.update", actor_id=principal.id, actor_email=principal.user.email,
                     club_id=athlete.club_id, target_type="athlete", target_id=str(athlete.id),
                     details={"fields": sorted(changed), "warnings_confirmed": [w["kind"] for w in c.warnings]})
    db.commit()
    return AthleteOut.model_validate(athlete)


@router.post("/athletes/{athlete_id}/archive", response_model=AthleteOut)
def archive_athlete(athlete_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> AthleteOut:
    """Arşivlenen sporcu listelerde ve yeni oturumlarda görünmez; ölçümleri silinmez. Geri alınabilir."""
    return _set_archived(athlete_id, request, principal, db, True)


@router.post("/athletes/{athlete_id}/unarchive", response_model=AthleteOut)
def unarchive_athlete(athlete_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> AthleteOut:
    return _set_archived(athlete_id, request, principal, db, False)


def _set_archived(athlete_id: uuid.UUID, request: Request, principal: Principal, db: DB, archived: bool) -> AthleteOut:
    athlete = _visible_athlete(db, athlete_id)
    _require_staff(request, principal, athlete)
    _not_anonymized(athlete)
    if (athlete.archived_at is not None) != archived:
        athlete.archived_at = datetime.now(UTC) if archived else None
        audit.record(db, request, "athletes.archive" if archived else "athletes.unarchive", actor_id=principal.id,
                     actor_email=principal.user.email, club_id=athlete.club_id, target_type="athlete",
                     target_id=str(athlete.id))
    db.commit()
    return AthleteOut.model_validate(athlete)
