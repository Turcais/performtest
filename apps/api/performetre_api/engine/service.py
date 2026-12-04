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
    katalog = load("katalog_islemleri")
    ortak = load("ortak")
    canon = katalog.kanonik_test(test_name)
    stmt = (select(TestResult).where(TestResult.athlete_id == athlete.id, TestResult.deleted_at.is_(None))
            .order_by(TestResult.measured_on, TestResult.created_at, TestResult.source_row))
    out: dict[str, tuple[float, str]] = {}
    for r in db.scalars(stmt):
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
    warnings = kayit.makullukte_uyarilar(
        test_name, {**values, **{k: v for k, v in derived.items() if isinstance(v, (int, float))}},
        age, SEX_TR[athlete.sex], birth, measured_on, onceki=onceki)
    return jsonable({"derived": derived, "derived_notes": notes, "age_at_test": age, "warnings": warnings})


# ── Norm sorgusu ────────────────────────────────────────────────────────────


def norm_lookup(test_name: str, variable: str, age: float, sex: str, value: float,
                birth_date: date | None = None, measured_on: date | None = None) -> dict[str, Any] | None:
    """Yaş/cinsiyet normundan persentil ve Z (eski `yas_z_skoru`). Norm yoksa None."""
    norm = load("norm")
    birth = birth_date.strftime("%d.%m.%Y") if birth_date else None
    return jsonable(norm.yas_z_skoru(test_name, variable, age, SEX_TR[sex], value, birth, measured_on))
