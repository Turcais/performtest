"""
/api/v1 — raporlar (Faz 3): veli raporu (7 dil), antrenör raporu ve kulüp raporu (Türkçe, eski motorun aynısı).

Yanıt bağımsız bir HTML belgesidir (A4 yazdırma CSS'i içinde). Tarayıcıda tek başına açılsa bile betik
çalışmaz: `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox`.
Web bunu ayrıca yalıtılmış bir iframe'de gösterir.

Yetki:
- Veli raporu: kulübün personeli (antrenör, kulüp yöneticisi) ya da sporcunun VELİSİ (guardianship kaydı).
  Raporun "Yaşıtlarına göre" bölümü kulüp havuzuyla hesaplanır (n ≥ 20); velinin kendi RLS bağlamı yalnız
  kendi çocuğunu gösterdiği için hesap, YALNIZ BU İSTEK İÇİN kulüp kapsamlı, salt okunur ayrı bir oturumda
  yapılır. Yanıtta yalnız o çocuğun raporu vardır; başka çocuğun adı ve değeri rapora girmez (eski kural).
- Antrenör raporu ve kulüp raporu: personel.
"""
from __future__ import annotations

import uuid
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from ..auth import DB, CurrentPrincipal, Principal, deny
from ..db import RlsContext, new_session, set_rls_context
from ..engine import load
from ..engine.service import load_club_data, report_data
from ..errors import not_found
from ..models import Athlete, Club, ClubRole, Guardianship
from ..reports.messages import DEFAULT_LOCALE, LOCALES
from ..reports.parent import parent_report_html

router = APIRouter(prefix="/api/v1", tags=["reports"])

Locale = Literal["tr", "en", "de", "fr", "es", "ru", "ar"]

REPORT_CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'none'; "
              "base-uri 'none'; form-action 'none'; sandbox")


def report_response(html: str, lang: str) -> HTMLResponse:
    return HTMLResponse(html, headers={
        "Content-Security-Policy": REPORT_CSP,
        "Content-Language": lang,
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    })


def negotiate(lang: str | None, accept_language: str | None) -> str:
    if lang in LOCALES:
        return lang
    for part in (accept_language or "").split(","):
        code = part.split(";")[0].strip().lower()[:2]
        if code in LOCALES:
            return code
    return DEFAULT_LOCALE


def _athlete(db: DB, athlete_id: uuid.UUID) -> Athlete:
    athlete = db.get(Athlete, athlete_id)  # RLS: görülemiyorsa None (başka kulüp / bağlı olmayan çocuk)
    if athlete is None:
        raise not_found("athletes.not_found")
    return athlete


def _is_guardian(db: DB, principal: Principal, athlete: Athlete) -> bool:
    if principal.club_role(athlete.club_id) != ClubRole.PARENT.value:
        return False
    return db.scalar(select(Guardianship.id).where(Guardianship.user_id == principal.id,
                                                   Guardianship.athlete_id == athlete.id)) is not None


def _club_scope_report_data(principal: Principal, athlete: Athlete) -> dict:
    """Kulüp havuzuyla rapor verisi: ayrı, salt okunur oturum; RLS kapsamı yalnız bu sporcunun kulübü."""
    scoped = new_session()
    try:
        set_rls_context(scoped, RlsContext(user_id=principal.id, staff_club_ids=frozenset({athlete.club_id})))
        data = load_club_data(scoped, athlete.club_id)
        return report_data(data, athlete.id)
    finally:
        scoped.rollback()
        scoped.close()


@router.get("/athletes/{athlete_id}/reports/parent", response_class=HTMLResponse)
def parent_report(
    athlete_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB,
    lang: Locale | None = Query(default=None, description="Rapor dili; verilmezse Accept-Language, sonra tr"),
) -> HTMLResponse:
    athlete = _athlete(db, athlete_id)
    staff = principal.has_club_role(athlete.club_id, ClubRole.COACH)
    if not staff and not _is_guardian(db, principal, athlete):
        raise deny(request, principal, "report_parent_not_guardian", athlete.club_id)
    locale = negotiate(lang, request.headers.get("accept-language"))
    if staff:
        v = report_data(load_club_data(db, athlete.club_id), athlete.id)
    else:
        v = _club_scope_report_data(principal, athlete)
    return report_response(parent_report_html(v, locale), locale)


@router.get("/athletes/{athlete_id}/reports/coach", response_class=HTMLResponse)
def coach_report(athlete_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB) -> HTMLResponse:
    """Antrenör raporu: teknik (Z, persentil, radar, güven); şimdilik Türkçe (eski fonksiyon aynen)."""
    athlete = _athlete(db, athlete_id)
    if not principal.has_club_role(athlete.club_id, ClubRole.COACH):
        raise deny(request, principal, "club_role_required:coach", athlete.club_id)
    v = report_data(load_club_data(db, athlete.club_id), athlete.id)
    return report_response(load("raporlar").antrenor_raporu_html(v), "tr")


@router.get("/clubs/{club_id}/reports/club", response_class=HTMLResponse)
def club_report(
    club_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB,
    roster: bool = Query(default=False, description="Sporcu listesini ek olarak ekle (ad, yaş, cinsiyet, oturumlar)"),
) -> HTMLResponse:
    """Kulüp raporu: sayım ve dağılım; sporcu adı yalnız istenirse ekte (değer ve sıra yok). Türkçe."""
    if not principal.has_club_role(club_id, ClubRole.COACH):
        raise deny(request, principal, "club_role_required:coach", club_id)
    club = db.get(Club, club_id)
    if club is None:
        raise not_found("clubs.not_found")
    data = load_club_data(db, club_id)
    df = data.test.copy()
    if not df.empty:
        df["Tarih_dt"] = pd.to_datetime(df["Tarih"], format="%d.%m.%Y", errors="coerce")
    bilgi = {"ad": club.name, "sehir": club.city or ""}
    html = load("kulup_raporu").kulup_raporu_html(bilgi, data.sporcular, df, sporcu_listesi=roster)
    return report_response(html, "tr")
