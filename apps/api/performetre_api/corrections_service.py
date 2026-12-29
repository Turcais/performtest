"""
Kayıt düzelt (eski Paket 38s, `olcut/duzeltme.py`): değer düzeltme, başka sporcuya taşıma, silme, geri alma.

Hesap eski modülün yardımcılarıyla ve AYNI sırayla yapılır (`_yeniden_hesapla`'nın birebir karşılığı):
  - yalnız GİRİLEN değişken değişir (`girilen_degiskenler`: katalogdaki değişkenler; katalogda yoksa dolu
    alanlar − türetilenler); girilen metin sayıya çevrilir (`_sayi_ya_da_metin`, ondalık virgül);
  - türetilenler (`_turet`, SWFT dahil) eski ve yeni değerlerle hesaplanır, farklı olanlar değişikliktir;
  - test yaşı doğum tarihinden (`_test_yasi`; düzeltmede doğum yoksa eskisi, taşımada yeni sporcunun profil yaşı);
  - olağandışı değer uyarısı (`makullukte_ayrinti`); düzeltilen kaydın kendisi "önceki ölçüm" sayılmaz.
Eskiden farkı: satır numarası yerine kayıt kimliği; dosyanın "bu arada değişmesi" denetimi yerine kaydın
`updated_at` belirteci; yedek dosyası yerine yalnız eklenen değişiklik kaydı (change_log) + silme işaret
olduğu için (`deleted_at`) hiçbir değer kaybolmaz.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .engine import frames, load
from .engine.derive import derive, is_swft
from .engine.service import athlete_history, plausibility_warning, previous_from
from .models import Athlete, ChangeLogEntry, TestResult, TestSession

AGE_FIELD = "Test Yaşı"
ATHLETE_FIELD = "Sporcu"
DELETED_FIELD = "Silindi"


class CorrectionError(ValueError):
    """code: corrections.not_entered_variable / would_be_empty / deleted / same_athlete / athlete_not_found."""

    def __init__(self, code: str, **details: Any) -> None:
        super().__init__(code)
        self.code = code
        self.details = details


@dataclass
class Preview:
    result: TestResult
    changes: list[tuple[str, Any, Any]] = field(default_factory=list)  # (alan, eski, yeni)
    warnings: list[dict[str, Any]] = field(default_factory=list)


def _d():
    return load("duzeltme")


def athlete_name(a: Athlete) -> str:
    return f"{a.first_name} {a.last_name}"


def profile(a: Athlete) -> dict[str, Any]:
    """Eski `_profil`: sporcular.xlsx satırının karşılığı + "_ad"."""
    p = frames.athlete_row(a, a.first_name, a.last_name)
    p["_ad"] = athlete_name(a)
    return p


def legacy_row(r: TestResult, a: Athlete, session_name: str | None) -> dict[str, Any]:
    """Kaydın eski tablo satırı karşılığı (motorun okuduğu biçim)."""
    row: dict[str, Any] = {
        "Sporcu": athlete_name(a), "Kategori": r.category, "Batarya": r.battery, "Branş": r.branch,
        "Test": r.test_name, "Tarih": r.measured_on.strftime("%d.%m.%Y"), "Notlar": r.notes,
        "Oturum": session_name or "", "Yer": r.location, "Uygulayıcı": r.administrator,
        AGE_FIELD: float(r.age_at_test) if r.age_at_test is not None else None,
    }
    row.update(r.measures or {})
    return row


def _derived(test: str, values: dict[str, Any], prof: dict[str, Any]) -> dict[str, Any]:
    """Eski `_turet`; SWFT'de girdisi eksik türetilen yazılmaz (`engine.derive`)."""
    if not is_swft(test):
        return _d()._turet(test, values, prof)
    ortak = load("ortak")
    weight = ortak.guvenli_float(prof.get("Kilo (kg)", 0)) if ortak._girildi(prof.get("Kilo (kg)")) else 0
    return derive(test, values, prof, weight)[0]


def _recompute(db: Session, r: TestResult, row: dict[str, Any], entered: dict[str, Any], prof: dict[str, Any],
               old_prof: dict[str, Any], target: Athlete, moving: bool = False) -> Preview:
    d, ortak, kayit = _d(), load("ortak"), load("kayit")
    test = str(row.get("Test", ""))
    old_h = _derived(test, {k: kayit.deger_metni(row.get(k)) for k in entered}, old_prof)
    new_h = _derived(test, {k: kayit.deger_metni(v) for k, v in entered.items()}, prof)
    changes: list[tuple[str, Any, Any]] = []
    for k, v in entered.items():
        if not d._ayni(row.get(k), v):
            changes.append((k, row.get(k), v))
    for k in list(dict.fromkeys(list(old_h) + list(new_h))):
        if k in entered:
            continue
        new = new_h.get(k, "")
        if not d._ayni(row.get(k), new):
            changes.append((k, row.get(k), new))
    tarih = r.measured_on
    ty = d._test_yasi(prof, tarih, row.get(AGE_FIELD), moving)
    if not d._ayni(row.get(AGE_FIELD), ty):
        changes.append((AGE_FIELD, row.get(AGE_FIELD), ty))
    yas = ty if ortak._girildi(ty) else None
    tum = {**{k: v for k, v in entered.items() if ortak._girildi(v)}, **new_h}
    onceki = previous_from(athlete_history(db, [target.id])[target.id], test, tarih, exclude_result_id=r.id)
    warnings = kayit.makullukte_ayrinti(test, tum, yas, str(prof.get("Cinsiyet", "") or "").strip(),
                                        prof.get(ortak.DOGUM_KOLON), tarih, onceki=onceki)
    return Preview(result=r, changes=changes, warnings=[plausibility_warning(w) for w in warnings])


def _session_name(db: Session, r: TestResult) -> str | None:
    if r.session_id is None:
        return None
    s = db.get(TestSession, r.session_id)
    return s.name if s else None


def entered_variables(row: dict[str, Any]) -> list[str]:
    return list(_d().girilen_degiskenler(row))


def correct_preview(db: Session, r: TestResult, variable: str, value: str) -> Preview:
    """Eski `duzeltme_onizleme`."""
    d, ortak, kayit = _d(), load("ortak"), load("kayit")
    if r.deleted_at is not None:
        raise CorrectionError("corrections.deleted")
    a = db.get(Athlete, r.athlete_id)
    row = legacy_row(r, a, _session_name(db, r))
    names = entered_variables(row)
    if variable not in names:
        raise CorrectionError("corrections.not_entered_variable", entered=names)
    entered = {k: row.get(k) for k in names}
    entered[variable] = d._sayi_ya_da_metin(value)
    if not any(ortak._girildi(v) and kayit.deger_metni(v) != "" for v in entered.values()):
        raise CorrectionError("corrections.would_be_empty")
    p = profile(a)
    return _recompute(db, r, row, entered, p, p, a)


def move_preview(db: Session, results: list[TestResult], target: Athlete) -> list[Preview]:
    """Eski `tasima_onizleme`: test yaşı ve kiloya bağlı türetilenler yeni sporcuya göre."""
    new_p = profile(target)
    out = []
    for r in results:
        if r.deleted_at is not None:
            raise CorrectionError("corrections.deleted", result_id=str(r.id))
        if r.athlete_id == target.id:
            raise CorrectionError("corrections.same_athlete", result_id=str(r.id))
        a = db.get(Athlete, r.athlete_id)
        row = legacy_row(r, a, _session_name(db, r))
        entered = {k: row.get(k) for k in entered_variables(row)}
        pv = _recompute(db, r, row, entered, new_p, profile(a), target, moving=True)
        pv.changes.insert(0, (ATHLETE_FIELD, {"id": str(a.id), "name": athlete_name(a)},
                              {"id": str(target.id), "name": athlete_name(target)}))
        out.append(pv)
    return out


# ── Yazma ──────────────────────────────────────────────────────────────────


def _blank(v: Any) -> bool:
    return load("kayit").deger_metni(v) == "" if not isinstance(v, dict) else False


def apply_changes(r: TestResult, changes: list[tuple[str, Any, Any]]) -> None:
    """Değişiklikleri kayda yazar: girilen/türetilen alanlar measures'ta (boş → alan çıkar; sıra korunur)."""
    measures = dict(r.measures or {})
    for f, _, new in changes:
        if f == ATHLETE_FIELD:
            r.athlete_id = uuid.UUID(new["id"])
        elif f == AGE_FIELD:
            r.age_at_test = None if _blank(new) else Decimal(str(round(float(new), 1)))
        elif _blank(new):
            measures.pop(f, None)
        else:
            measures[f] = new
    r.measures = measures
    if r.methods:  # elle düzeltilen değer artık kameranın ölçtüğü değer değildir
        changed = {f for f, _, _ in changes}
        r.methods = {v: m for v, m in r.methods.items() if v not in changed and v in measures} or None


def _jsonable(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, float) and v != v:
        return None
    if isinstance(v, (str, int, float, bool, dict, list)) or v is None:
        return v
    if hasattr(v, "item"):
        return _jsonable(v.item())
    return str(v)


def log_changes(db: Session, r: TestResult, action: str, changes: list[tuple[str, Any, Any]], actor: uuid.UUID,
                note: str, athlete_id: uuid.UUID) -> None:
    for f, old, new in changes:
        db.add(ChangeLogEntry(club_id=r.club_id, actor_user_id=actor, action=action, result_id=r.id,
                              athlete_id=athlete_id, field=f, old_value=_jsonable(old), new_value=_jsonable(new),
                              note=note))


def mark_deleted(r: TestResult, actor: uuid.UUID, now: datetime | None = None) -> tuple[str, Any, Any]:
    now = now or datetime.now(UTC)
    r.deleted_at, r.deleted_by = now, actor
    return (DELETED_FIELD, "", now.isoformat(timespec="seconds"))


def unmark_deleted(r: TestResult) -> tuple[str, Any, Any]:
    old = r.deleted_at.isoformat(timespec="seconds") if r.deleted_at else ""
    r.deleted_at, r.deleted_by = None, None
    return (DELETED_FIELD, old, "")


def load_results(db: Session, ids: list[uuid.UUID]) -> list[TestResult]:
    """İstenen sırayla, kilitli (eşzamanlı ikinci düzeltme beklesin). RLS görünmeyeni döndürmez."""
    rows = {r.id: r for r in db.scalars(select(TestResult).where(TestResult.id.in_(ids)).with_for_update())}
    return [rows[i] for i in ids if i in rows]
