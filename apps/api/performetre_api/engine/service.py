"""
Motor hizmetleri: veritabanından okur, motoru eski uygulamanın çağırdığı gibi çağırır, sonucu JSON'a çevirir.

Hesap yapılmaz, yalnız taşınır: türetilen değerler, aykırı değer uyarıları, norm/Z/persentil, profil ve
branş eşleştirmesi `olcut/` içindeki fonksiyonlardan gelir.
"""
from __future__ import annotations

import math
import uuid
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Athlete, InterestSurvey, TestResult, TestSession
from . import frames, load

SEX_TR = frames.SEX_TR


def jsonable(x: Any) -> Any:
    """Motor çıktısını JSON'a uygun hale getirir: NaN → None, numpy → Python, demet anahtar → "a | b"."""
    if isinstance(x, float):
        return None if math.isnan(x) or math.isinf(x) else x
    if isinstance(x, dict):
        return {(" | ".join(map(str, k)) if isinstance(k, tuple) else str(k)): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (set, frozenset)):
        return sorted(jsonable(v) for v in x)
    if hasattr(x, "isoformat"):
        try:
            import pandas as pd

            if pd.isna(x):
                return None
        except (TypeError, ValueError):
            pass
        return x.isoformat()
    if hasattr(x, "item") and not isinstance(x, (str, bytes)):
        return jsonable(x.item())
    if x is None or isinstance(x, (bool, int, str)):
        return x
    try:
        import pandas as pd

        if pd.isna(x):
            return None
    except (TypeError, ValueError):
        pass
    return str(x)


# ── Veri yükleme ────────────────────────────────────────────────────────────


def load_club_data(db: Session, club_id: uuid.UUID) -> frames.EngineData:
    """Kulübün bütün sporcuları, silinmemiş sonuçları ve anketleri — kayıt sırasıyla. RLS oturumun kimliğiyle süzer."""
    athletes = db.scalars(select(Athlete).where(Athlete.club_id == club_id)
                          .order_by(Athlete.created_at, Athlete.id)).all()
    results = db.scalars(select(TestResult).where(TestResult.club_id == club_id, TestResult.deleted_at.is_(None))
                         .order_by(TestResult.created_at, TestResult.source_row, TestResult.id)).all()
    sessions = {s.id: s for s in db.scalars(select(TestSession).where(TestSession.club_id == club_id))}
    surveys = db.scalars(select(InterestSurvey).where(InterestSurvey.club_id == club_id)
                         .order_by(InterestSurvey.created_at, InterestSurvey.id)).all()
    return frames.build(athletes, results, sessions, surveys)


# ── Profil ve branş eşleştirmesi (rapor verisi) ────────────────────────────

PROFILE_FIELDS = ("zp", "fsc", "esl", "ilgi", "puan", "pen", "hacim", "hacim_tarih", "fiziksel_uc", "katman",
                  "bilesikler", "testler", "normsuz", "tarih_araligi", "sinirlar", "kaynaklar", "gelisim",
                  "gelisim_test", "konum")


def report_data(data: frames.EngineData, athlete_id: uuid.UUID) -> dict[str, Any]:
    """Eski `rapor_verisi`'nin aynısı (dosya yerine verilen tablolarla). Ham Python nesneleri döner."""
    analiz = load("analiz")
    return analiz.rapor_verisi(data.keys[athlete_id], veri=data.as_veri())


def athlete_profile(db: Session, athlete: Athlete) -> dict[str, Any]:
    data = load_club_data(db, athlete.club_id)
    raw = report_data(data, athlete.id)
    return {"athlete_id": str(athlete.id), **{k: jsonable(raw.get(k)) for k in PROFILE_FIELDS}}


# ── Tek ölçüm: türetilen değerler ve aykırı değer uyarısı ──────────────────


def previous_measurements(db: Session, athlete: Athlete, test_name: str, until: date | None,
                          exclude_result_id: uuid.UUID | None = None) -> dict[str, tuple[float, str]]:
    """Eski `onceki_olcumler`: bu testteki son değerler {değişken: (değer, 'gg.aa.yyyy')}; silinenler sayılmaz."""
    return previous_from(athlete_history(db, [athlete.id]).get(athlete.id, []), test_name, until, exclude_result_id)


def athlete_history(db: Session, athlete_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[TestResult]]:
    """Sporcuların silinmemiş sonuçları, kayıt sırasıyla (tek sorgu; oturum gönderiminde sporcu × test sorgusu yok)."""
    out: dict[uuid.UUID, list[TestResult]] = {a: [] for a in athlete_ids}
    if not athlete_ids:
        return out
    stmt = (select(TestResult).where(TestResult.athlete_id.in_(athlete_ids), TestResult.deleted_at.is_(None))
            .order_by(TestResult.measured_on, TestResult.created_at, TestResult.source_row))
    for r in db.scalars(stmt):
        out[r.athlete_id].append(r)
    return out


def previous_from(rows: list[TestResult], test_name: str, until: date | None,
                  exclude_result_id: uuid.UUID | None = None) -> dict[str, tuple[float, str]]:
    katalog = load("katalog_islemleri")
    ortak = load("ortak")
    canon = katalog.kanonik_test(test_name)
    out: dict[str, tuple[float, str]] = {}
    for r in rows:
        if katalog.kanonik_test(r.test_name) != canon or r.id == exclude_result_id:
            continue
        if until is not None and r.measured_on > until:
            continue
        for k, v in (r.measures or {}).items():
            if not ortak._girildi(v):
                continue
            try:
                out[k] = (float(str(v).replace(",", ".")), r.measured_on.strftime("%d.%m.%Y"))
            except (TypeError, ValueError):
                pass
    return out


def evaluate_entry(db: Session, athlete: Athlete, test_name: str, values: dict[str, Any], measured_on: date,
                   exclude_result_id: uuid.UUID | None = None) -> dict[str, Any]:
    """Tekli girişteki akış (Test Uygula): türetilen değerler, ölçüm yaşı, olağandışı değer uyarıları. Yazmaz."""
    norm = load("norm")
    kayit = load("kayit")
    ortak = load("ortak")
    first, last = frames.athlete_keys([athlete])[athlete.id]
    bilgi = frames.athlete_row(athlete, first, last)
    kilo = float(athlete.weight_kg) if athlete.weight_kg is not None else 0.0
    if norm.kanonik_test(test_name) == norm.SWFT_TEST:
        derived, notes = norm.swft_turetilmis(values, kilo), []
    else:
        derived, notes = norm.turetilmis_degerler(test_name, values, bilgi, kilo)
    birth = bilgi["Doğum Tarihi"]
    age = ortak.tam_yas(birth, measured_on) or bilgi["Yaş"]
    onceki = previous_measurements(db, athlete, test_name, measured_on, exclude_result_id)
    warnings = kayit.makullukte_ayrinti(
        test_name, {**values, **{k: v for k, v in derived.items() if isinstance(v, (int, float))}},
        age, SEX_TR[athlete.sex], birth, measured_on, onceki=onceki)
    return jsonable({"derived": derived, "derived_notes": notes, "age_at_test": age,
                     "warnings": [plausibility_warning(w) for w in warnings]})


_SEX_CODE = {v: k for k, v in SEX_TR.items()}


def plausibility_warning(a: dict[str, Any]) -> dict[str, Any]:
    """Motorun yapısal uyarısı (kayit.makullukte_ayrinti) → API biçimi; `text_tr` eski Türkçe metin."""
    kayit = load("kayit")
    out: dict[str, Any] = {"test": a["test"], "variable": a["degisken"], "value": a["deger"], "unit": a["birim"] or "",
                           "sex": _SEX_CODE.get(a.get("cinsiyet")), "text_tr": kayit.uyari_metni(a)}
    if a["tur"] == "norm":
        out.update(kind="norm", low=a["alt"], high=a["ust"], norm_age=a["yas"], birth_quarter=a.get("ceyrek"))
    elif a["tur"] == "rekor":
        out.update(kind="world_record", record=a["rekor"], record_holder=a["sahibi"])
    else:
        out.update(kind="previous", previous=a["onceki"], previous_date=a["onceki_tarih"] or None,
                   direction="above" if a["yon"] == "fazla" else "below")
    return out


# ── Norm sorgusu ────────────────────────────────────────────────────────────


def norm_lookup(test_name: str, variable: str, age: float, sex: str, value: float,
                birth_date: date | None = None, measured_on: date | None = None) -> dict[str, Any] | None:
    """Yaş/cinsiyet normundan persentil ve Z (eski `yas_z_skoru`). Norm yoksa None."""
    norm = load("norm")
    birth = birth_date.strftime("%d.%m.%Y") if birth_date else None
    return jsonable(norm.yas_z_skoru(test_name, variable, age, SEX_TR[sex], value, birth, measured_on))
