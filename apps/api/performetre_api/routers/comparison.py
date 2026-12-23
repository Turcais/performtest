"""
/api/v1 — karşılaştırma (Faz 3): Genel (sporcular arası), Oturumlar arası, Kulüpler arası; Excel/CSV dışa aktarma.

Seçimler uzun olabildiği için istekler POST gövdesindedir (okuma işlemidir, hiçbir şey yazılmaz). Yetki: kulübün
personeli (antrenör, kulüp yöneticisi). Seçilen sporcu ve oturum kimlikleri kulübe ait olmalıdır (değilse 422).

Kulüpler arası, yalıtımın BİLİNÇLİ tek istisnasıdır (eski `kulup_verisi` gibi): seçili kulüp onay vermişse,
onay vermiş ve arşivde olmayan kulüplerin verisi YALNIZ BU İSTEK İÇİN, yalnız o kulüplere bakan salt okunur ayrı
bir oturumda okunur; yanıta yalnız toplu değerler girer (hücre n ≥ 10, en küçük/en büyük yok, sporcu adı yok,
öbür kulüplerin adı yok: "Kulüp 1, 2…"). Her hesap denetim kaydına yazılır.
"""
from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import Response
from sqlalchemy import select

from .. import audit
from ..auth import DB, CurrentPrincipal, Principal, deny
from ..db import RlsContext, new_session, set_rls_context
from ..engine import comparison as cmp
from ..engine import comparison_export as export
from ..engine.overlay import EngineRoute
from ..errors import ApiError, not_found
from ..models import Athlete, Club, ClubRole
from ..reports.messages import Messages
from ..schemas import (
    CompareAthletesIn,
    CompareAthletesOptionsOut,
    CompareAthletesOut,
    CompareAthletesSelectionIn,
    CompareClubsIn,
    CompareClubsOptionsOut,
    CompareClubsOut,
    CompareSessionsIn,
    CompareSessionsOptionsOut,
    CompareSessionsOut,
    CompareSessionsSelectionIn,
    Locale,
)
from ..settings_service import require_feature
from ..text_service import catalog_translator
from .reports import fresh_report_texts, negotiate

router = APIRouter(prefix="/api/v1", tags=["comparison"], route_class=EngineRoute,
                   dependencies=[Depends(fresh_report_texts)])

ExportFormat = Literal["xlsx", "csv"]


def _require_club_staff(request: Request, principal: Principal, db: DB, club_id: uuid.UUID) -> Club:
    if not principal.has_club_role(club_id, ClubRole.COACH):
        raise deny(request, principal, "club_role_required:coach", club_id)
    club = db.get(Club, club_id)
    if club is None or club.archived_at is not None:
        raise not_found("clubs.not_found")
    return club


def _invalid(code: str, message: str) -> ApiError:
    return ApiError(422, code, message)


def _check_ids(cd: cmp.ClubData, athlete_ids: Sequence[uuid.UUID], session_ids: Sequence[uuid.UUID]) -> None:
    if any(a not in cd.data.keys for a in athlete_ids):
        raise _invalid("comparison.unknown_athlete", "Athlete not in this club")
    if any(s not in cd.sessions for s in session_ids):
        raise _invalid("comparison.unknown_session", "Session not in this club")


def _check_variable(cd: cmp.ClubData, df, test: str, variable: str, tests: list[str]) -> None:
    if test not in tests:
        raise _invalid("comparison.test_not_available", "Test not available for this selection")
    if variable not in {v["name"] for v in cmp.variables_out(df, test)}:
        raise _invalid("comparison.variable_not_available", "Variable has no numeric values")


def _names(db: DB, club_id: uuid.UUID) -> dict[uuid.UUID, str]:
    return cmp.display_names(db.scalars(select(Athlete).where(Athlete.club_id == club_id)).all())


def _file(data: bytes, kind: str, fmt: str) -> Response:
    return Response(data, media_type=export.MEDIA[fmt], headers={
        "Content-Disposition": f'attachment; filename="{export.file_name(kind, fmt)}"',
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


# ── Genel (sporcular arası) ────────────────────────────────────────────────


def _athletes_ready(request: Request, principal: Principal, db: DB, club_id: uuid.UUID,
                    body: CompareAthletesSelectionIn) -> cmp.ClubData:
    _require_club_staff(request, principal, db, club_id)
    cd = cmp.load_club(db, club_id)
    _check_ids(cd, [*body.group_a, *body.group_b], body.session_ids)
    return cd


@router.post("/clubs/{club_id}/comparison/athletes/options", response_model=CompareAthletesOptionsOut)
def athletes_options(club_id: uuid.UUID, body: CompareAthletesSelectionIn, request: Request,
                     principal: CurrentPrincipal, db: DB) -> dict:
    """Seçilen sporcuların HEPSİNİN yaptığı testler (oturum süzgeciyle), değişkenleri; karışık yaş/cinsiyet."""
    cd = _athletes_ready(request, principal, db, club_id, body)
    return cmp.athletes_options(cd, body.group_a, body.group_b, body.session_ids)


def _athletes_run(request: Request, principal: Principal, db: DB, club_id: uuid.UUID, body: CompareAthletesIn):
    cd = _athletes_ready(request, principal, db, club_id, body)  # önce yetki
    if not body.group_a:
        raise _invalid("comparison.group_a_required", "Group A needs at least one athlete")
    opts = cmp.athletes_options(cd, body.group_a, body.group_b, body.session_ids)
    _check_variable(cd, cmp._session_filtered(cd, body.session_ids), body.test, body.variable,
                    [t["test"] for t in opts["tests"]])
    out, raw = cmp.athletes_compare(cd, _names(db, club_id), body.group_a, body.group_b, body.session_ids,
                                    body.test, body.variable, body.z)
    return cd, out, raw


@router.post("/clubs/{club_id}/comparison/athletes", response_model=CompareAthletesOut)
def compare_athletes(club_id: uuid.UUID, body: CompareAthletesIn, request: Request, principal: CurrentPrincipal,
                     db: DB) -> dict:
    """Genel: sporcu başına (seçilen oturumlarda) son ölçüm, grup özeti; 11 yaş altında sıralama yok."""
    return _athletes_run(request, principal, db, club_id, body)[1]


@router.post("/clubs/{club_id}/comparison/athletes/export")
def export_athletes(club_id: uuid.UUID, body: CompareAthletesIn, request: Request, principal: CurrentPrincipal,
                    db: DB, format: ExportFormat = Query(default="xlsx"), lang: Locale | None = None,
                    accept_language: str | None = Header(default=None)) -> Response:
    cd, _, raw = _athletes_run(request, principal, db, club_id, body)
    sessions = tuple(cd.session_keys(body.session_ids)) if body.session_ids else None
    m = Messages(negotiate(lang, accept_language))
    data = export.athletes_export(cd.df, raw, body.test, body.variable, sessions, format, m,
                                  catalog_translator(db, m.locale))
    return _file(data, "sporcular", format)


# ── Oturumlar arası ────────────────────────────────────────────────────────


def _sessions_ready(request: Request, principal: Principal, db: DB, club_id: uuid.UUID,
                    body: CompareSessionsSelectionIn) -> cmp.ClubData:
    _require_club_staff(request, principal, db, club_id)
    cd = cmp.load_club(db, club_id)
    _check_ids(cd, [], [*body.before, *body.after])
    if set(body.before) & set(body.after):
        raise _invalid("comparison.same_session", "Before and after must be different sessions")
    return cd


@router.post("/clubs/{club_id}/comparison/sessions/options", response_model=CompareSessionsOptionsOut)
def sessions_options(club_id: uuid.UUID, body: CompareSessionsSelectionIn, request: Request,
                     principal: CurrentPrincipal, db: DB) -> dict:
    """İki tarafta da ölçülen testler ve değişkenleri."""
    cd = _sessions_ready(request, principal, db, club_id, body)
    return cmp.sessions_options(cd, body.before, body.after)


def _sessions_run(request: Request, principal: Principal, db: DB, club_id: uuid.UUID, body: CompareSessionsIn):
    cd = _sessions_ready(request, principal, db, club_id, body)
    tests = [t["test"] for t in cmp.sessions_options(cd, body.before, body.after)["tests"]]
    _check_variable(cd, cd.df, body.test, body.variable, tests)
    out, raw, w = cmp.sessions_compare(cd, _names(db, club_id), body.before, body.after, body.test, body.variable)
    return cd, out, raw, w


@router.post("/clubs/{club_id}/comparison/sessions", response_model=CompareSessionsOut)
def compare_sessions(club_id: uuid.UUID, body: CompareSessionsIn, request: Request, principal: CurrentPrincipal,
                     db: DB) -> dict:
    """Aynı sporcu için Önce / Sonra / Fark; Wilcoxon işaretli sıra testi yalnız değişen sporcu ≥ 6."""
    return _sessions_run(request, principal, db, club_id, body)[1]


@router.post("/clubs/{club_id}/comparison/sessions/export")
def export_sessions(club_id: uuid.UUID, body: CompareSessionsIn, request: Request, principal: CurrentPrincipal,
                    db: DB, format: ExportFormat = Query(default="xlsx"), lang: Locale | None = None,
                    accept_language: str | None = Header(default=None)) -> Response:
    cd, _, raw, w = _sessions_run(request, principal, db, club_id, body)
    m = Messages(negotiate(lang, accept_language))
    data = export.sessions_export(cd.df, raw, w if body.stats else None, body.test, body.variable,
                                  cd.session_keys(body.before), cd.session_keys(body.after), format, m, catalog_translator(db, m.locale))
    return _file(data, "oturumlar", format)


# ── Kulüpler arası ─────────────────────────────────────────────────────────


def _participants(db: DB, club: Club) -> tuple[str, list[Club]]:
    """(durum, katılan kulüpler). Seçili kulüp onaysızsa ötekiler de gösterilmez (karşılıklılık)."""
    consenting = cmp.club_rows(db)
    if not club.comparison_consent:
        return "no_consent", consenting
    if len(consenting) < 2:
        return "too_few_clubs", consenting
    return "ok", consenting


def _clubs_data(principal: Principal, clubs: list[Club]) -> dict[str, cmp.ClubData]:
    """Onaylı kulüplerin verisi: ayrı, salt okunur oturum; RLS kapsamı YALNIZ bu kulüpler."""
    scoped = new_session()
    try:
        set_rls_context(scoped, RlsContext(user_id=principal.id, staff_club_ids=frozenset(c.id for c in clubs)))
        by_id = cmp.load_clubs(scoped, [c.id for c in clubs])
        return {c.code: by_id[c.id] for c in clubs}
    finally:
        scoped.rollback()
        scoped.close()


@router.get("/clubs/{club_id}/comparison/clubs/options", response_model=CompareClubsOptionsOut,
            dependencies=[require_feature("club_comparison")])
def clubs_options(club_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> dict:
    club = _require_club_staff(request, principal, db, club_id)
    status, clubs = _participants(db, club)
    labels = cmp.kulup_etiketleri([c.code for c in clubs], club.code)
    k = cmp._k()
    base = {"status": status, "consenting": len(clubs), "min_n": int(k.KULUPLER_ARASI_EN_AZ_N),
            "participants": [], "tests": []}
    if status != "ok":
        return base
    tests = cmp.clubs_options(None, _clubs_data(principal, clubs))
    base["participants"] = [{**labels[c], "name": club.name if labels[c]["own"] else None} for c in labels]
    if not tests:
        base["status"] = "no_common_test"
        return base
    base["tests"] = tests
    return base


@router.post("/clubs/{club_id}/comparison/clubs", response_model=CompareClubsOut,
             dependencies=[require_feature("club_comparison")])
def compare_clubs(club_id: uuid.UUID, body: CompareClubsIn, request: Request, principal: CurrentPrincipal,
                  db: DB) -> dict:
    """Yaş bandı × cinsiyet hücresinde n ve (n ≥ 10) ortalama; sıra bant → cinsiyet → kulüp (başarıya göre değil)."""
    club = _require_club_staff(request, principal, db, club_id)
    status, clubs = _participants(db, club)
    if status != "ok":
        raise ApiError(403, f"comparison.{status}", "Cross-club comparison unavailable for this club")
    datas = _clubs_data(principal, clubs)
    tests = cmp.clubs_options(None, datas)
    test = next((t for t in tests if t["test"] == body.test), None)
    if test is None:
        raise _invalid("comparison.test_not_available", "Test not measured in at least two clubs")
    if body.variable not in {v["name"] for v in test["variables"]}:
        raise _invalid("comparison.variable_not_available", "Variable has no numeric values")
    labels = cmp.kulup_etiketleri([c.code for c in clubs], club.code)
    z = body.z and bool(cmp._k().normlu_degisken(body.test, body.variable))
    out = cmp.clubs_compare(datas, labels, {club.code: club.name}, body.test, body.variable, z)
    audit.record(db, request, "comparison.clubs", actor_id=principal.id, actor_email=principal.user.email,
                 club_id=club_id, target_type="test", target_id=body.test[:200],
                 details={"variable": body.variable, "clubs": len(clubs), "z": z})
    db.commit()
    return out
