"""
/api/v1 — ilgi anketi (uygulamanın kendi anketi, 2. sürüm). Yetki: kulübün personeli; veli yalnız raporda görür.

Yanıtlar eski dosyadaki biçimde saklanır ({"I2-TOP1": 4, …, "T-TAKIM": "Takımla oynamak"}): motor ve raporlar aynı
okur. Her anket yeni kayıttır; raporlar en son tarihliyi kullanır. Yanıtlar denetim kaydına yazılmaz.
"""
from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select

from .. import audit
from ..auth import DB, CurrentPrincipal, Principal, deny
from ..engine import load
from ..engine.overlay import EngineRoute
from ..engine.results import SPORT_GROUP_CODES
from ..errors import ApiError, conflict, not_found
from ..models import Athlete, ClubRole, InterestSurvey
from ..schemas import InterestDefinitionOut, InterestSurveyIn, InterestSurveyOut

router = APIRouter(prefix="/api/v1", tags=["interest"], route_class=EngineRoute)

BOTH_TR = "İkisi de / fark etmez"  # eski form metni; saklanan değer


def items() -> list[tuple[str, str]]:
    """(madde kodu, branş grubu) eski formun sorma sırasıyla: gruplar karışık gelir."""
    rows = [(m[0], g) for g, ms in load("analiz").ILGI_MADDELERI.items() for m in ms]
    return [rows[(i * 7) % len(rows)] for i in range(len(rows))]


def preferences() -> dict[str, dict[str, str]]:
    """Tercih kodu → {a, both, b: saklanan Türkçe metin}."""
    return {code: {"a": a, "both": BOTH_TR, "b": b} for code, a, b in load("analiz").ILGI_TERCIHLERI}


def _athlete(request: Request, principal: Principal, db: DB, athlete_id: uuid.UUID) -> Athlete:
    a = db.get(Athlete, athlete_id)
    if a is None:
        raise not_found("athletes.not_found")
    if not principal.has_club_role(a.club_id, ClubRole.COACH):
        raise deny(request, principal, "club_role_required:coach", a.club_id)
    return a


def _out(s: InterestSurvey) -> InterestSurveyOut:
    answers, codes = s.answers or {}, [c for c, _ in items()]
    given = [int(float(answers[c])) for c in codes if str(answers.get(c, "")).strip() not in ("", "None")]
    back = {code: {v: k for k, v in sides.items()} for code, sides in preferences().items()}
    return InterestSurveyOut(
        id=s.id, surveyed_on=s.surveyed_on, current=bool(given), answered=sum(1 for v in given if v),
        unknown=sum(1 for v in given if not v),
        scores={SPORT_GROUP_CODES[g]: p for g, p in load("analiz").ilgi_grup_puanlari(answers).items()},
        preferences={c: sides[answers[c]] for c, sides in back.items() if answers.get(c) in sides})


@router.get("/interest-survey/definition", response_model=InterestDefinitionOut)
def definition(principal: CurrentPrincipal, db: DB) -> dict:
    return {"items": [{"code": c, "group": SPORT_GROUP_CODES[g]} for c, g in items()], "preferences": list(preferences())}


@router.get("/athletes/{athlete_id}/interest-surveys", response_model=list[InterestSurveyOut])
def list_surveys(athlete_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> list:
    """En yeni önce; ilki raporların kullandığıdır."""
    a = _athlete(request, principal, db, athlete_id)
    rows = db.scalars(select(InterestSurvey).where(InterestSurvey.athlete_id == a.id)
                      .order_by(InterestSurvey.surveyed_on.desc(), InterestSurvey.created_at.desc()))
    return [_out(s) for s in rows]


@router.post("/athletes/{athlete_id}/interest-surveys", response_model=InterestSurveyOut,
             status_code=status.HTTP_201_CREATED)
def add_survey(athlete_id: uuid.UUID, body: InterestSurveyIn, request: Request, principal: CurrentPrincipal,
               db: DB) -> InterestSurveyOut:
    a = _athlete(request, principal, db, athlete_id)
    if a.anonymized_at is not None:
        raise conflict("athletes.anonymized")
    codes, prefs = [c for m in load("analiz").ILGI_MADDELERI.values() for c, *_ in m], preferences()
    if set(body.answers) != set(codes) or set(body.preferences) != set(prefs):
        raise ApiError(422, "interest.incomplete", "Every question must be answered", {
            "missing": sorted((set(codes) - set(body.answers)) | (set(prefs) - set(body.preferences))),
            "unknown": sorted((set(body.answers) - set(codes)) | (set(body.preferences) - set(prefs)))})
    if body.surveyed_on > date.today() or (a.birth_date and body.surveyed_on < a.birth_date):
        raise ApiError(422, "interest.invalid_date", "Invalid survey date")
    s = InterestSurvey(club_id=a.club_id, athlete_id=a.id, surveyed_on=body.surveyed_on,
                       survey=load("analiz").ILGI_ANKET_ADI,
                       answers={**{c: body.answers[c] for c in codes},
                                **{c: prefs[c][body.preferences[c]] for c in prefs}})
    db.add(s)
    db.flush()
    audit.record(db, request, "interest.create", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=a.club_id, target_type="athlete", target_id=str(a.id), details={"survey_id": str(s.id)})
    db.commit()
    return _out(s)


@router.delete("/interest-surveys/{survey_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_survey(survey_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> Response:
    """Yanlış sporcuya ya da yanlış girilen anket için (anket düzenlenmez, yenisi eklenir)."""
    s = db.get(InterestSurvey, survey_id)
    if s is None:
        raise not_found("interest.not_found")
    a = _athlete(request, principal, db, s.athlete_id)
    audit.record(db, request, "interest.delete", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=a.club_id, target_type="athlete", target_id=str(a.id),
                 details={"survey_id": str(s.id), "surveyed_on": s.surveyed_on.isoformat()})
    db.delete(s)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
