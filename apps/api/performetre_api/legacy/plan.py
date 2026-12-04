"""
İçe aktarma planı: kaynak (xlsx klasörü ya da eski SQLite) önce bu yapıya okunur, sonra yazılır.

Okuma ve yazma ayrıdır: kuru çalıştırma (varsayılan) planı kurar, raporlar ve yazmayı bir işlem
içinde deneyip GERİ ALIR — veritabanı kısıtları da sınanmış olur, hiçbir şey kalmaz.
Raporda tek bir HATA varsa yazma yapılmaz: önce kaynak düzeltilir.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

# Eski uygulama yerel saatle yazıyordu (gg.aa.yyyy SS:DD:ss); kurulumlar Türkiye'de.
LEGACY_TZ = ZoneInfo("Europe/Istanbul")

SEX_MAP = {"kadın": "female", "kadin": "female", "k": "female", "erkek": "male", "e": "male"}
CHANGE_ACTIONS = {"düzeltme": "correct", "taşıma": "move", "silme": "delete", "geri alma": "restore"}


# ── Değer temizleme ─────────────────────────────────────────────────────────


def is_blank(v: Any) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    if isinstance(v, str) and v.strip().lower() in ("", "nan", "nat", "none"):
        return True
    try:  # pandas NaT / NA
        import pandas as pd

        return bool(pd.isna(v)) if not isinstance(v, (list, dict, tuple)) else False
    except (TypeError, ValueError, ImportError):
        return False


def clean(v: Any) -> Any:
    """Hücre değerini JSON'a uygun yalın Python değerine çevirir; boş → None. Tam sayı değerli float → int."""
    if is_blank(v):
        return None
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):  # numpy skaler
        v = v.item()
    if isinstance(v, bool):
        return v
    if isinstance(v, float):
        return int(v) if v.is_integer() else v
    if isinstance(v, (int, str)):
        return v.strip() if isinstance(v, str) else v
    if isinstance(v, Decimal):
        return clean(float(v))
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return str(v)


def text_value(v: Any, limit: int | None = None) -> str:
    c = clean(v)
    s = "" if c is None else str(c)
    return s[:limit] if limit else s


def number(v: Any) -> float | None:
    """Sayı ya da None; virgüllü ondalık da kabul edilir. Sayı olmayan metin → ValueError."""
    c = clean(v)
    if c is None:
        return None
    if isinstance(c, (int, float)) and not isinstance(c, bool):
        return float(c)
    s = str(c).replace(",", ".")
    return float(s)


_DMY = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})$")


def parse_date(v: Any) -> date | None:
    """gg.aa.yyyy, yyyy-aa-gg ya da tarih nesnesi; boş → None; çözülemezse ValueError."""
    if is_blank(v):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if hasattr(v, "to_pydatetime"):
        return v.to_pydatetime().date()
    s = str(v).strip().split(" ")[0]
    m = _DMY.match(s)
    if m:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    return date.fromisoformat(s[:10])


def parse_local_timestamp(v: Any) -> datetime | None:
    """Eski uygulamanın yerel zaman damgası (gg.aa.yyyy SS:DD:ss ya da ISO) → saat dilimli."""
    if is_blank(v):
        return None
    if hasattr(v, "to_pydatetime"):
        v = v.to_pydatetime()
    if isinstance(v, datetime):
        dt = v
    else:
        s = str(v).strip()
        for fmt in ("%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%d.%m.%Y"):
            try:
                dt = datetime.strptime(s, fmt)
                break
            except ValueError:
                continue
        else:
            dt = datetime.fromisoformat(s)
    return dt if dt.tzinfo else dt.replace(tzinfo=LEGACY_TZ)


# ── Plan ────────────────────────────────────────────────────────────────────


@dataclass
class ClubPlan:
    code: str
    name: str = ""
    city: str = ""
    comparison_consent: bool = False
    archived: bool = False
    extra: dict[str, Any] = field(default_factory=dict)  # branşlar, iletişim, sözleşme (Faz 2'de alanlara)


@dataclass
class AthletePlan:
    key: str  # eski kimlik: "Ad Soyad" (xlsx) ya da sporcu id (SQLite)
    legacy_name: str
    first_name: str
    last_name: str
    sex: str
    birth_date: date | None = None
    profile_age: float | None = None
    sport: str = ""
    level: str = ""
    height_cm: float | None = None
    weight_kg: float | None = None
    weekly_training: str = ""
    training_info_date: date | None = None
    group_name: str = ""
    extra: dict[str, Any] = field(default_factory=dict)
    archived: bool = False
    source_row: int | None = None


@dataclass
class SessionPlan:
    key: str  # eski "Oturum" değeri
    name: str
    held_on: date | None = None
    location: str = ""
    administrator: str = ""
    study_key: str | None = None


@dataclass
class ResultPlan:
    athlete_key: str
    session_key: str | None
    test_name: str
    measured_on: date
    measures: dict[str, Any]
    category: str = ""
    battery: str = ""
    branch: str = ""
    age_at_test: float | None = None
    notes: str = ""
    location: str = ""
    administrator: str = ""
    deleted_at: datetime | None = None
    source_row: int | None = None


@dataclass
class SurveyPlan:
    athlete_key: str
    surveyed_on: date
    survey: str
    answers: dict[str, Any]


@dataclass
class StudyPlan:
    key: str
    name: str
    design: dict[str, Any]


@dataclass
class ChangePlan:
    occurred_at: datetime | None
    action: str
    result_row: int | None
    athlete_key: str | None
    field_name: str
    old_value: Any
    new_value: Any
    note: str


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    info: list[str] = field(default_factory=list)

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


@dataclass
class ImportPlan:
    club: ClubPlan
    source: str  # legacy-xlsx | legacy-sqlite
    athletes: list[AthletePlan] = field(default_factory=list)
    sessions: list[SessionPlan] = field(default_factory=list)
    results: list[ResultPlan] = field(default_factory=list)
    surveys: list[SurveyPlan] = field(default_factory=list)
    studies: list[StudyPlan] = field(default_factory=list)
    changes: list[ChangePlan] = field(default_factory=list)
    report: Report = field(default_factory=Report)

    def counts(self) -> dict[str, int]:
        return {
            "athletes": len(self.athletes),
            "sessions": len(self.sessions),
            "results": len(self.results),
            "results_deleted": sum(1 for r in self.results if r.deleted_at),
            "surveys": len(self.surveys),
            "studies": len(self.studies),
            "change_log": len(self.changes),
        }

    def validate_links(self) -> None:
        """Sonuç, anket, oturum bağlantılarının çözüldüğünü ve sınırların tuttuğunu denetler."""
        rep = self.report
        keys = [a.key for a in self.athletes]
        dup = sorted({k for k in keys if keys.count(k) > 1})
        for k in dup:
            rep.error(f"Aynı sporcu iki kez kayıtlı: {k!r} (eski sistemde ad kimlikti; kayıtlar ayrıştırılamaz)")
        known = set(keys)
        missing = sorted({r.athlete_key for r in self.results if r.athlete_key not in known})
        if missing:
            n = sum(1 for r in self.results if r.athlete_key not in known)
            rep.error(f"{n} sonuç kaydının sporcusu sporcu listesinde yok: " + ", ".join(map(repr, missing[:10]))
                      + (" …" if len(missing) > 10 else ""))
        missing_s = sorted({s.athlete_key for s in self.surveys if s.athlete_key not in known})
        if missing_s:
            rep.error("İlgi anketi sporcusu sporcu listesinde yok: " + ", ".join(map(repr, missing_s[:10])))
        names = [s.name.lower() for s in self.sessions]
        for n in sorted({x for x in names if names.count(x) > 1}):
            rep.error(f"Aynı adlı iki ölçüm oturumu: {n!r}")
        for a in self.athletes:
            for label, val, lo, hi in (("boy", a.height_cm, 30, 260), ("kilo", a.weight_kg, 5, 300),
                                       ("yaş", a.profile_age, 2, 110)):
                if val is not None and not lo <= val <= hi:
                    rep.error(f"{a.legacy_name}: {label} {val} makul aralıkta değil ({lo}–{hi})")
        for r in self.results:
            if r.age_at_test is not None and not 2 <= r.age_at_test <= 110:
                rep.error(f"Satır {r.source_row}: test yaşı {r.age_at_test} makul aralıkta değil")
