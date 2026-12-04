"""
Veritabanı satırları → eski uygulamanın okuduğu tablo biçimi (sporcular.xlsx, test_sonuclari.xlsx,
ilgi_anketi.xlsx). Amaç birebir aynı girdi: boş metin eski okumadaki gibi NaN, tam sayılar int, tarihler
gg.aa.yyyy, satır ve sütun sırası kayıt sırası.

Sporcu anahtarı eski uygulamadaki gibi "Ad Soyad"dır; aynı adlı iki sporcu varsa ikincisinin soyadına
" (2)" eklenir (eski sistemde bu durum ayrıştırılamıyordu; burada kimlik UUID'dir).
"""
from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

import pandas as pd

from ..models import Athlete, InterestSurvey, TestResult, TestSession

SEX_TR = {"female": "Kadın", "male": "Erkek"}
_ATHLETE_COLUMNS = ["Ad", "Soyad", "Yaş", "Cinsiyet", "Spor Dalı", "Derece", "Boy (cm)", "Kilo (kg)",
                    "Haftalık Antrenman", "Antrenman Bilgisi Tarihi", "Doğum Tarihi", "Grup/Sınıf"]
_EMPTY_RESULTS = ["Sporcu", "Test", "Tarih"]


def _num(v: Decimal | float | int | None) -> int | float | None:
    if v is None:
        return None
    f = float(v)
    return int(f) if f.is_integer() else f


def _txt(v: str | None) -> str | None:
    """Boş metin eski xlsx okumasında NaN'dı."""
    return v if v else None


def _dmy(d: date | None) -> str | None:
    return d.strftime("%d.%m.%Y") if d else None


@dataclass
class EngineData:
    sporcular: pd.DataFrame
    test: pd.DataFrame
    ilgi: pd.DataFrame | None
    keys: dict[uuid.UUID, str]  # sporcu kimliği → motorun "Sporcu" anahtarı

    def as_veri(self) -> dict[str, Any]:
        return {"sporcular": self.sporcular, "test": self.test, "ilgi": self.ilgi}


def athlete_keys(athletes: Sequence[Athlete]) -> dict[uuid.UUID, tuple[str, str]]:
    """kimlik → (Ad, Soyad); "Ad Soyad" anahtarı çakışırsa soyada sıra numarası eklenir."""
    seen: dict[str, int] = {}
    out = {}
    for a in athletes:
        first, last = a.first_name, a.last_name
        key = f"{first} {last}"
        n = seen.get(key, 0) + 1
        seen[key] = n
        if n > 1:
            last = f"{last} ({n})"
        out[a.id] = (first, last)
    return out


def athlete_row(a: Athlete, first: str, last: str) -> dict[str, Any]:
    row: dict[str, Any] = {
        "Ad": first, "Soyad": last, "Yaş": _num(a.profile_age), "Cinsiyet": SEX_TR[a.sex],
        "Spor Dalı": _txt(a.sport), "Derece": _txt(a.level), "Boy (cm)": _num(a.height_cm),
        "Kilo (kg)": _num(a.weight_kg), "Haftalık Antrenman": _txt(a.weekly_training),
        "Antrenman Bilgisi Tarihi": _dmy(a.training_info_date), "Doğum Tarihi": _dmy(a.birth_date),
        "Grup/Sınıf": _txt(a.group_name),
    }
    for k, v in (a.extra or {}).items():
        row.setdefault(k, v)
    return row


def build(athletes: Sequence[Athlete], results: Iterable[TestResult], sessions: dict[uuid.UUID, TestSession],
          surveys: Iterable[InterestSurvey] = ()) -> EngineData:
    """
    athletes: kulübün (ya da karşılaştırma kümesinin) sporcuları, kayıt sırasıyla.
    results: SİLİNMEMİŞ sonuçlar, kayıt sırasıyla (created_at, source_row).
    """
    names = athlete_keys(athletes)
    keys = {aid: f"{f} {l}" for aid, (f, l) in names.items()}
    sp_rows = [athlete_row(a, *names[a.id]) for a in athletes]
    sporcular = pd.DataFrame(sp_rows) if sp_rows else pd.DataFrame(columns=_ATHLETE_COLUMNS)

    t_rows = []
    for r in results:
        if r.deleted_at is not None or r.athlete_id not in keys:
            continue
        sess = sessions.get(r.session_id) if r.session_id else None
        row: dict[str, Any] = {
            "Sporcu": keys[r.athlete_id], "Kategori": _txt(r.category), "Batarya": _txt(r.battery),
            "Branş": _txt(r.branch), "Test": r.test_name, "Tarih": _dmy(r.measured_on), "Notlar": _txt(r.notes),
            "Oturum": sess.name if sess else None, "Yer": _txt(r.location), "Uygulayıcı": _txt(r.administrator),
            "Test Yaşı": _num(r.age_at_test),
        }
        row.update(r.measures or {})
        t_rows.append(row)
    test = pd.DataFrame(t_rows) if t_rows else pd.DataFrame(columns=_EMPTY_RESULTS)

    i_rows = [{"Sporcu": keys[s.athlete_id], "Tarih": _dmy(s.surveyed_on), "Anket": _txt(s.survey), **(s.answers or {})}
              for s in surveys if s.athlete_id in keys]
    ilgi = pd.DataFrame(i_rows) if i_rows else None
    return EngineData(sporcular=sporcular, test=test, ilgi=ilgi, keys=keys)
