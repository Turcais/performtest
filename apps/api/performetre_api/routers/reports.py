"""
/api/v1 — raporlar: veli, antrenör ve kulüp raporu, 7 dilde (Türkçesi eski motorun raporuyla bayt bayt aynı).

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
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import select

from .. import audit, text_service
from ..athletes_service import SPORTS
from ..auth import DB, CurrentPrincipal, Principal, deny
from ..db import RlsContext, new_session, set_rls_context
from ..engine.overlay import EngineRoute, applied_release, version_label
from ..engine.service import load_club_data, report_data
from ..errors import ApiError, not_found
from ..models import Athlete, Club, ClubRole, Guardianship
from ..reports import pdf
from ..reports.club import club_report_html
from ..reports.coach import coach_report_html
from ..reports.messages import DEFAULT_LOCALE, LOCALES, Messages
from ..reports.parent import brand_html, parent_report_html
from ..settings_service import BrandSettings, ensure_feature, load as load_setting, logo_data_uri


def fresh_report_texts(db: DB) -> None:
    """Rapor ve dışa aktarma: yöneticinin son metin düzeltmeleri bu süreçte yüklü olsun (Faz 4d)."""
    text_service.ensure_reports_current(db)


router = APIRouter(prefix="/api/v1", tags=["reports"], route_class=EngineRoute,
                   dependencies=[Depends(fresh_report_texts)])

Locale = Literal["tr", "en", "de", "fr", "es", "ru", "ar"]
Format = Literal["html", "pdf"]
LANG_QUERY = Query(default=None, description="Rapor dili; verilmezse Accept-Language, sonra tr")
FORMAT_QUERY = Query(default="html", description="html: ekranda gösterim; pdf: A4 PDF (sunucuda başsız Chromium)")

REPORT_CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'none'; "
              "base-uri 'none'; form-action 'none'; sandbox")


_END = "</div></body></html>"


def stamped(html: str, locale: str) -> str:
    """Raporun sonuna norm/katalog sürümü: rapor, hangi sürümle üretildiyse onu taşır (sürüm geçmişinden bulunur)."""
    if not html.endswith(_END):
        raise RuntimeError("rapor sonu beklenen biçimde değil")
    line = Messages(locale).h("parent.normVersion", version=version_label())
    return f'{html.removesuffix(_END)}<p class="kucuk">{line}</p>{_END}'


def _brand(db: DB, locale: str) -> str:
    return brand_html(locale, load_setting(db, BrandSettings).org_name, logo_data_uri(db))


def _check_format(db: DB, fmt: str) -> None:
    if fmt == "pdf":
        ensure_feature(db, "server_pdf")


def _record_pdf(db: DB, request: Request, principal: Principal, kind: str, lang: str, club_id: uuid.UUID,
                athlete_id: uuid.UUID | None = None) -> None:
    """PDF dosya olarak dışarı çıkar: kimin hangi sürümle ürettiği denetim kaydına yazılır (ad yok, yalnız kimlik)."""
    audit.record(db, request, "report.pdf", actor_id=principal.id, actor_email=principal.user.email, club_id=club_id,
                 target_type="athlete" if athlete_id else "club", target_id=str(athlete_id or club_id),
                 details={"kind": kind, "lang": lang, "norm_version": version_label(),
                          "catalog_release": applied_release()})
    db.commit()


def report_response(html: str, lang: str, fmt: str = "html", file_parts: tuple[str, ...] = ()) -> Response:
    headers = {
        "Content-Security-Policy": REPORT_CSP,
        "Content-Language": lang,
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    }
    if fmt != "pdf":
        return HTMLResponse(html, headers=headers)
    try:
        data = pdf.html_to_pdf(html)
    except pdf.PdfUnavailable as exc:
        # Yazdırıcı yok / meşgul / süre doldu: istemci HTML'i gösterip tarayıcıda yazdırmayı önerebilir.
        raise ApiError(503, str(exc), "PDF şu an üretilemiyor.") from None
    name = pdf.file_name(*file_parts)
    headers["Content-Disposition"] = f'attachment; filename="{name}"'
    return Response(data, media_type="application/pdf", headers=headers)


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
    lang: Locale | None = LANG_QUERY,
    format: Format = FORMAT_QUERY,
) -> Response:
    athlete = _athlete(db, athlete_id)
    staff = principal.has_club_role(athlete.club_id, ClubRole.COACH)
    if not staff and not _is_guardian(db, principal, athlete):
        raise deny(request, principal, "report_parent_not_guardian", athlete.club_id)
    if not staff:
        ensure_feature(db, "parent_reports")
    _check_format(db, format)
    locale = negotiate(lang, request.headers.get("accept-language"))
    if staff:
        v = report_data(load_club_data(db, athlete.club_id), athlete.id)
    else:
        v = _club_scope_report_data(principal, athlete)
    stem = Messages(locale).t("parent.fileStem")
    html = parent_report_html(v, locale, brand_html=_brand(db, locale),
                              translator=text_service.catalog_translator(db, locale), curves=True)
    out = report_response(stamped(html, locale), locale, format,
                          (stem, athlete.first_name, athlete.last_name))
    if format == "pdf":
        _record_pdf(db, request, principal, "parent", locale, athlete.club_id, athlete.id)
    return out


def _sport_name(db: DB, locale: str, name: str | None) -> str | None:
    """Sporcunun branşı kayıtta Türkçedir; listedeyse arayüzdeki çevirisi, değilse yazıldığı gibi."""
    code = next((c for c, tr in SPORTS if tr == name), None)
    return text_service.interface_text(db, locale, f"athleteOptions.sports.{code}") if code and locale != "tr" else None


@router.get("/athletes/{athlete_id}/reports/coach", response_class=HTMLResponse)
def coach_report(athlete_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB,
                 lang: Locale | None = LANG_QUERY, format: Format = FORMAT_QUERY) -> Response:
    """Antrenör raporu: teknik (Z, persentil, radar, güven); 7 dilde."""
    athlete = _athlete(db, athlete_id)
    if not principal.has_club_role(athlete.club_id, ClubRole.COACH):
        raise deny(request, principal, "club_role_required:coach", athlete.club_id)
    _check_format(db, format)
    locale = negotiate(lang, request.headers.get("accept-language"))
    v = report_data(load_club_data(db, athlete.club_id), athlete.id)
    html = coach_report_html(v, locale, brand_html=_brand(db, locale),
                             translator=text_service.catalog_translator(db, locale),
                             sport=_sport_name(db, locale, v["bilgi"].get("Spor Dalı")), curves=True)
    out = report_response(stamped(html, locale), locale, format,
                          (Messages(locale).t("coach.fileStem"), athlete.first_name, athlete.last_name))
    if format == "pdf":
        _record_pdf(db, request, principal, "coach", locale, athlete.club_id, athlete.id)
    return out


@router.get("/clubs/{club_id}/reports/club", response_class=HTMLResponse)
def club_report(
    club_id: uuid.UUID, request: Request, principal: CurrentPrincipal, db: DB,
    roster: bool = Query(default=False, description="Sporcu listesini ek olarak ekle (ad, yaş, cinsiyet, oturumlar)"),
    lang: Locale | None = LANG_QUERY, format: Format = FORMAT_QUERY,
) -> Response:
    """Kulüp raporu: sayım ve dağılım; sporcu adı yalnız istenirse ekte (değer ve sıra yok). 7 dilde."""
    if not principal.has_club_role(club_id, ClubRole.COACH):
        raise deny(request, principal, "club_role_required:coach", club_id)
    _check_format(db, format)
    club = db.get(Club, club_id)
    if club is None:
        raise not_found("clubs.not_found")
    locale = negotiate(lang, request.headers.get("accept-language"))
    data = load_club_data(db, club_id)
    df = data.test.copy()
    if not df.empty:
        df["Tarih_dt"] = pd.to_datetime(df["Tarih"], format="%d.%m.%Y", errors="coerce")
    html = club_report_html({"ad": club.name, "sehir": club.city or ""}, data.sporcular, df, locale,
                            brand_html=_brand(db, locale), roster=roster,
                            translator=text_service.catalog_translator(db, locale))
    out = report_response(stamped(html, locale), locale, format, (Messages(locale).t("club.fileStem"), club.name))
    if format == "pdf":
        _record_pdf(db, request, principal, "club", locale, club_id)
    return out
