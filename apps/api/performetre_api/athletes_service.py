"""
Sporcu ekleme/düzenleme kuralları (Faz 2) — tek form, toplu içe aktarma ve düzenleme aynı yoldan geçer.

Kurallar eski "Sporcu Girişi" formunun aynısı (Paket 38a, 38c):
- Ad ve soyad zorunlu; ad biçimi (`ad_bicimi`: "ahmet YILMAZ" → "Ahmet Yılmaz" değil, sözcük sözcük).
- Yaş (ya da doğum tarihi), boy ve kilo zorunlu; alt sınırlar yaş 4, boy 80 cm, kilo 10 kg (varsayılan sayı
  kaydedilmez). Doğum tarihi varsa yaş ondan hesaplanır.
- Uyarılar (engellemez, onay ister): boy/kilo yaş normunda ≈P1–P99 dışı, yaş ↔ doğum tarihi uyuşmazlığı, boy = kilo.
  Ek olarak (yeni): kulüpte aynı ad soyadlı sporcu varsa uyarı — eski sistemde ad anahtardı, ikinci kayıt olamazdı.

Saklanan metin değerleri (branş, derece, haftalık antrenman) eski uygulamanın Türkçe değerleridir: motor bunlarla
çalışır (ör. antrenman süresi branş eşleştirmesinin güven düzeyidir). Ekranda kod üzerinden çevrilir.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .engine import load
from .engine.service import plausibility_warning
from .models import Athlete

SEX_TR = {"female": "Kadın", "male": "Erkek"}

# (kod, saklanan değer) — eski formdaki listeler, aynı sırayla (yinelenenler bir kez).
SPORTS: list[tuple[str, str]] = [
    ("general", "Genel/Yok"),
    ("wrestling_freestyle", "Güreş (Serbest)"), ("wrestling_greco", "Güreş (Grekoromen)"), ("judo", "Judo"),
    ("karate", "Karate"), ("taekwondo", "Taekwondo"), ("kickboxing", "Kickboks"), ("muay_thai", "Muay Thai"),
    ("boxing", "Boks"), ("bjj", "Jiujitsu (BJJ)"), ("sambo", "Sambo"), ("mma", "MMA"),
    ("football", "Futbol"), ("basketball", "Basketbol"), ("volleyball", "Voleybol"), ("handball", "Hentbol"),
    ("rugby", "Rugbi"), ("american_football", "Amerikan Futbolu"), ("ice_hockey", "Buz Hokeyi"),
    ("water_polo", "Su Topu"), ("baseball", "Beyzbol"),
    ("athletics_sprint", "Atletizm (Sprint)"), ("athletics_middle", "Atletizm (Orta Mesafe)"),
    ("athletics_long", "Atletizm (Uzun Mesafe)"), ("athletics_jumps", "Atletizm (Atlama)"),
    ("athletics_throws", "Atletizm (Atma)"), ("swimming", "Yüzme"), ("cycling", "Bisiklet"), ("triathlon", "Triatlon"),
    ("rowing", "Kürek"), ("canoe_kayak", "Kano/Kayak"), ("weightlifting", "Halter"), ("gymnastics", "Jimnastik"),
    ("tennis", "Tenis"), ("table_tennis", "Masa Tenisi"), ("badminton", "Badminton"), ("squash", "Squash"),
    ("golf", "Golf"), ("archery", "Okçuluk"), ("fencing", "Eskrim"), ("biathlon", "Biatlon"),
    ("alpine_skiing", "Kayak (Alp)"), ("nordic_skiing", "Kayak (Nordik)"), ("skating", "Paten"),
    ("other", "Diğer"),
]
LEVELS: list[tuple[str, str]] = [
    ("student", "Okul Öncesi/Öğrenci"), ("recreational", "Rekreasyonel"), ("amateur", "Amatör"),
    ("semi_pro", "Yarı Profesyonel"), ("professional", "Profesyonel"), ("national", "Milli Sporcu"),
]
_TRAINING_CODES = {"Bilinmiyor": "unknown", "Haftada 5 saat ve üzeri": "5h_plus", "Haftada 1-5 saat": "1_5h",
                   "Haftada 1 saat veya daha az": "1h_or_less"}


def training_options() -> list[tuple[str, str]]:
    """Eski ANTRENMAN_SECENEKLERI (Bilinmiyor + güven düzeyleri), motorla aynı değerler."""
    values = load("analiz").ANTRENMAN_SECENEKLERI
    return [(_TRAINING_CODES.get(v, f"opt_{i}"), v) for i, v in enumerate(values)]


MIN = {"age": 4, "height_cm": 80, "weight_kg": 10}
MAX = {"age": 100, "height_cm": 250, "weight_kg": 200}
EARLIEST_BIRTH = date(1940, 1, 1)


@dataclass
class AthleteValues:
    first_name: str = ""
    last_name: str = ""
    sex: str | None = None
    birth_date: date | None = None
    age: float | None = None
    sport: str = ""
    level: str = ""
    height_cm: float | None = None
    weight_kg: float | None = None
    group_name: str = ""
    weekly_training: str = "Bilinmiyor"


@dataclass
class Check:
    values: AthleteValues
    errors: list[dict[str, Any]] = field(default_factory=list)  # {field, code, limit?}
    warnings: list[dict[str, Any]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _fmt_name(s: str) -> str:
    return load("ortak").ad_bicimi(s or "").strip()


def check(v: AthleteValues, *, today: date | None = None) -> Check:
    """Engelleyen hatalar + onay isteyen uyarılar. Ad/soyad biçimlenir; doğum tarihi varsa yaş ondan."""
    today = today or date.today()
    ortak = load("ortak")
    kayit = load("kayit")
    v = AthleteValues(**{**v.__dict__})
    v.first_name, v.last_name = _fmt_name(v.first_name), _fmt_name(v.last_name)
    v.group_name = (v.group_name or "").strip()
    c = Check(values=v)
    err = c.errors.append
    for f in ("first_name", "last_name"):
        if not getattr(v, f):
            err({"field": f, "code": "required"})
        elif len(getattr(v, f)) > 100:
            err({"field": f, "code": "too_long", "limit": 100})
    if v.sex not in SEX_TR:
        err({"field": "sex", "code": "required" if not v.sex else "invalid"})
    if v.birth_date is not None:
        if v.birth_date > today:
            err({"field": "birth_date", "code": "future"})
        elif v.birth_date < EARLIEST_BIRTH:
            err({"field": "birth_date", "code": "too_early"})
    age_from_birth = ortak.tam_yas(v.birth_date, today) if v.birth_date and v.birth_date <= today else None
    for f in ("age", "height_cm", "weight_kg"):
        x = age_from_birth if f == "age" and age_from_birth is not None else getattr(v, f)
        if x is None:
            if f != "age" or v.birth_date is None:
                err({"field": f, "code": "required"})
        elif x < MIN[f]:
            err({"field": f, "code": "too_small", "limit": MIN[f]})
        elif x > MAX[f]:
            err({"field": f, "code": "too_large", "limit": MAX[f]})
    if v.weekly_training not in dict((val, code) for code, val in training_options()):
        err({"field": "weekly_training", "code": "invalid"})
    for f in ("sport", "level", "group_name"):
        if len(getattr(v, f) or "") > 120:
            err({"field": f, "code": "too_long", "limit": 120})
    if c.errors:
        return c

    given_age = v.age
    if age_from_birth is not None:
        v.age = float(age_from_birth)
    birth = v.birth_date.strftime("%d.%m.%Y") if v.birth_date else None
    for a in kayit.profil_ayrinti(v.height_cm, v.weight_kg, given_age if given_age is not None else v.age,
                                  SEX_TR[v.sex], birth):
        if a["tur"] == "yas_dogum":
            c.warnings.append({"kind": "age_birth_mismatch", "age": a["yas"], "age_from_birth": a["yas_dogumdan"]})
        elif a["tur"] == "boy_kilo":
            c.warnings.append({"kind": "height_equals_weight", "value": a["deger"]})
        else:
            w = plausibility_warning(a)
            c.warnings.append({**w, "kind": "profile_" + w["kind"],
                               "field": "height_cm" if a["alan"] == "Boy (cm)" else "weight_kg"})
    return c


def duplicates(db: Session, club_id: uuid.UUID, first: str, last: str,
               exclude: uuid.UUID | None = None) -> list[uuid.UUID]:
    stmt = select(Athlete.id).where(Athlete.club_id == club_id,
                                    func.lower(Athlete.first_name) == first.lower(),
                                    func.lower(Athlete.last_name) == last.lower())
    if exclude:
        stmt = stmt.where(Athlete.id != exclude)
    return list(db.scalars(stmt))


def _dec(x: float | None) -> Decimal | None:
    return None if x is None else Decimal(str(round(float(x), 1)))


def apply(athlete: Athlete, v: AthleteValues, *, today: date | None = None) -> dict[str, tuple[Any, Any]]:
    """Değerleri sporcuya yazar; değişen alanlar {alan: (eski, yeni)} döner (denetim kaydı için)."""
    today = today or date.today()
    new = {
        "first_name": v.first_name, "last_name": v.last_name, "sex": v.sex, "birth_date": v.birth_date,
        "profile_age": _dec(v.age), "sport": v.sport or "", "level": v.level or "",
        "height_cm": _dec(v.height_cm), "weight_kg": _dec(v.weight_kg), "group_name": v.group_name or "",
        "weekly_training": v.weekly_training,
    }
    changed: dict[str, tuple[Any, Any]] = {}
    for k, val in new.items():
        old = getattr(athlete, k, None)
        if old != val:
            changed[k] = (old, val)
            setattr(athlete, k, val)
    # Eski form: antrenman bilgisi girilince o günün tarihi yazılır (bilgi ne zamandan).
    if "weekly_training" in changed:
        athlete.training_info_date = today if v.weekly_training != "Bilinmiyor" else None
    return changed


def jsonable_changes(changed: dict[str, tuple[Any, Any]]) -> dict[str, list[Any]]:
    def j(x: Any) -> Any:
        if isinstance(x, Decimal):
            return float(x)
        if isinstance(x, date):
            return x.isoformat()
        return x

    return {k: [j(a), j(b)] for k, (a, b) in changed.items()}


# ── Toplu içe aktarma: satır → değerler ────────────────────────────────────

_SEX_WORDS = {
    "male": {"e", "erkek", "m", "male", "man", "boy", "h", "homme", "masculin", "hombre", "masculino", "mannlich",
             "mann", "м", "муж", "мужской", "мужчина", "ذكر", "رجل"},
    "female": {"k", "kadin", "kiz", "f", "female", "woman", "girl", "w", "weiblich", "frau", "femme", "feminin",
               "mujer", "femenino", "ж", "жен", "женский", "женщина", "انثى", "أنثى", "امرأة"},
}


def parse_sex(s: str) -> str | None:
    from .tabular import fold

    f = fold(s)
    for code, words in _SEX_WORDS.items():
        if f in {fold(w) for w in words}:
            return code
    return None


def parse_number(s: str) -> float | None:
    s = (s or "").strip().replace(" ", "").replace(",", ".")
    if not s:
        return None
    try:
        x = float(s)
    except ValueError as e:
        raise ValueError("invalid") from e
    if x != x or x in (float("inf"), float("-inf")):
        raise ValueError("invalid")
    return x


def parse_date(s: str, order: str = "dmy") -> date | None:
    """ISO (Excel tarih hücresi) her zaman; metinde gg.aa.yyyy (dmy), aa/gg/yyyy (mdy) ya da yyyy-aa-gg."""
    s = (s or "").strip()
    if not s:
        return None
    import re as _re

    m = _re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:T.*)?", s)
    if m:
        y, mo, d = map(int, m.groups())
        return date(y, mo, d)
    m = _re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})", s)
    if not m:
        raise ValueError("invalid")
    a, b, y = map(int, m.groups())
    if y < 100:
        raise ValueError("invalid")  # iki haneli yıl belirsiz
    d, mo = (a, b) if order == "dmy" else (b, a)
    return date(y, mo, d)


def _match_option(s: str, options: list[tuple[str, str]]) -> str | None:
    from .tabular import fold

    f = fold(s)
    for code, value in options:
        if f in (fold(value), fold(code)):
            return value
    return None


def row_values(row: dict[str, str], mapping: dict[str, str | None], date_order: str = "dmy"
               ) -> tuple[AthleteValues, list[dict[str, Any]]]:
    """Eşlenmiş satırı yorumlar. Yorumlanamayan hücre hata olur (alan + kod); eksik alanı `check` bulur."""
    def cell(f: str) -> str:
        col = mapping.get(f)
        return (row.get(col) or "").strip() if col else ""

    errors: list[dict[str, Any]] = []
    v = AthleteValues()
    if mapping.get("full_name"):
        parts = cell("full_name").split()
        v.first_name, v.last_name = (" ".join(parts[:-1]), parts[-1]) if len(parts) > 1 else (" ".join(parts), "")
    else:
        v.first_name, v.last_name = cell("first_name"), cell("last_name")
    sx = cell("sex")
    if sx:
        v.sex = parse_sex(sx)
        if v.sex is None:
            errors.append({"field": "sex", "code": "invalid"})
    for f in ("age", "height_cm", "weight_kg"):
        try:
            setattr(v, f, parse_number(cell(f)))
        except ValueError:
            errors.append({"field": f, "code": "invalid"})
    try:
        v.birth_date = parse_date(cell("birth_date"), date_order)
    except ValueError:
        errors.append({"field": "birth_date", "code": "invalid"})
    sp, lv = cell("sport"), cell("level")
    v.sport = _match_option(sp, SPORTS) or sp if sp else ""
    v.level = _match_option(lv, LEVELS) or lv if lv else ""
    v.group_name = cell("group_name")
    tr = cell("weekly_training")
    if tr:
        m = _match_option(tr, training_options())
        if m is None:
            errors.append({"field": "weekly_training", "code": "invalid"})
        else:
            v.weekly_training = m
    return v, errors
