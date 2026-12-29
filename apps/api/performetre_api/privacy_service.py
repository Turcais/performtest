"""
KVKK ve sporcu bakımı: kişisel veri dökümü, anonimleştirme, saklama süresi, birleştirme, kulüp değiştirme.

Anonimleştirme (karar, Aralık 2026): kimlik silinir, ölçümler kimliksiz kalır; kulüp ortalamaları ve tez verisi
bozulmaz. Silinen: ad, doğum tarihi, grup/sınıf, notlar, tanınmayan kaynak sütunları, veli bağları, değişiklik
kaydındaki ad. Kalan: cinsiyet, yaş (yıl), boy/kilo, branş, ölçümler, ilgi anketi yanıtları.
Yaşı yazılmamış ölçümlere doğum tarihi silinmeden önce o günkü tam yaş yazılır (norm hesabı buna bakar).
İşlem geri alınamaz.
"""
from __future__ import annotations

import io
import json
import secrets
import uuid
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pandas as pd
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.orm import Session

from . import corrections_service as corrections
from .db import _RLS_KEY, RlsContext, set_rls_context
from . import studies_service
from .engine import load
from .models import (
    Athlete, AuditEvent, ChangeLogEntry, Club, Guardianship, InterestSurvey, Invitation, SessionDraft, Study,
    TestResult, TestSession,
)

_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # karışan harf/rakam yok
# Birleştirmede hedefte boşsa kaynaktan gelen profil alanları.
_FILL = ("birth_date", "profile_age", "sport", "level", "height_cm", "weight_kg", "group_name", "legacy_name")


@contextmanager
def _system(db: Session) -> Iterator[None]:
    """
    Yetki denetlendikten SONRA kullanılır: işlem birden çok kulübe değebilir (sporcu daha önce taşınmışsa adı
    eski kulübün kayıtlarında da geçer). Çıkışta isteğin kendi bağlamı geri gelir.
    """
    before = db.info[_RLS_KEY]
    db.flush()
    set_rls_context(db, RlsContext(user_id=before.user_id, superadmin=True))
    try:
        yield
        db.flush()
    finally:
        set_rls_context(db, before)


def full_years(birth: date, on: date) -> int:
    return on.year - birth.year - ((on.month, on.day) < (birth.month, birth.day))


def _names(a: Athlete) -> list[str]:
    return sorted({n for n in (a.legacy_name, f"{a.first_name} {a.last_name}", f"{a.first_name} {a.last_name}".strip()) if n})


def _count(db: Session, model: type, *where: Any) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


def _in_drafts(db: Session, athlete_id: uuid.UUID, status: str) -> list[SessionDraft]:
    return list(db.scalars(select(SessionDraft).where(
        SessionDraft.status == status, SessionDraft.payload["athletes"].contains([str(athlete_id)]))))


def impact(db: Session, a: Athlete) -> dict[str, int]:
    """Bir işlemin dokunacağı kayıtlar (ekranda onaydan önce gösterilir)."""
    return {
        "results": _count(db, TestResult, TestResult.athlete_id == a.id, TestResult.deleted_at.is_(None)),
        "deleted_results": _count(db, TestResult, TestResult.athlete_id == a.id, TestResult.deleted_at.is_not(None)),
        "surveys": _count(db, InterestSurvey, InterestSurvey.athlete_id == a.id),
        "guardians": _count(db, Guardianship, Guardianship.athlete_id == a.id),
        "open_drafts": len(_in_drafts(db, a.id, "open")),
    }


# ── Kişisel veri dökümü ────────────────────────────────────────────────────


def _plain(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    return v.isoformat() if isinstance(v, (date, datetime)) else v


def export_athlete(db: Session, a: Athlete) -> tuple[bytes, str]:
    """Zip: `veriler.json` (makinece okunur, eksiksiz) + `veriler.xlsx` (okumak için). Başka kişinin adı girmez."""
    club = db.get(Club, a.club_id)
    results = list(db.scalars(select(TestResult).where(TestResult.athlete_id == a.id)
                              .order_by(TestResult.measured_on, TestResult.created_at)))
    sessions = {s.id: s for s in db.scalars(select(TestSession).where(
        TestSession.id.in_({r.session_id for r in results if r.session_id})))}
    surveys = list(db.scalars(select(InterestSurvey).where(InterestSurvey.athlete_id == a.id)
                              .order_by(InterestSurvey.surveyed_on)))
    log = list(db.scalars(select(ChangeLogEntry).where(
        ChangeLogEntry.result_id.in_([r.id for r in results])).order_by(ChangeLogEntry.id))) if results else []

    def logged(v: Any) -> Any:  # taşıma kaydında öbür sporcunun adı yazmasın
        if isinstance(v, dict) and "name" in v:
            return v["name"] if v.get("id") == str(a.id) else "(başka sporcu)"
        return v

    profile = {k: _plain(getattr(a, k)) for k in (
        "id", "first_name", "last_name", "sex", "birth_date", "profile_age", "sport", "level", "height_cm", "weight_kg",
        "weekly_training", "training_info_date", "group_name", "extra", "created_at", "updated_at", "archived_at")}
    profile["id"] = str(a.id)
    out = {
        "generated_at": datetime.now(UTC).isoformat(), "club": club.name if club else None, "athlete": profile,
        "results": [{
            "test": r.test_name, "category": r.category, "measured_on": _plain(r.measured_on),
            "age_at_test": _plain(r.age_at_test), "session": sessions[r.session_id].name if r.session_id in sessions else None,
            "location": r.location, "measures": r.measures, "methods": r.methods, "notes": r.notes, "recorded_at": _plain(r.created_at),
            "deleted_at": _plain(r.deleted_at)} for r in results],
        "interest_surveys": [{"date": _plain(s.surveyed_on), "survey": s.survey, "answers": s.answers} for s in surveys],
        "studies": studies_service.studies_of(db, a),
        "changes": [{"at": _plain(e.occurred_at), "action": e.action, "field": e.field, "old": logged(e.old_value),
                     "new": logged(e.new_value), "note": e.note} for e in log],
        "linked_guardian_accounts": _count(db, Guardianship, Guardianship.athlete_id == a.id),
    }
    sheets = {
        "Profil": pd.DataFrame([(lab, profile[k]) for k, lab in (
            ("first_name", "Ad"), ("last_name", "Soyad"), ("sex", "Cinsiyet"), ("birth_date", "Doğum tarihi"),
            ("profile_age", "Yaş (kayıttaki)"), ("sport", "Spor dalı"), ("level", "Derece"), ("height_cm", "Boy (cm)"),
            ("weight_kg", "Kilo (kg)"), ("weekly_training", "Haftalık antrenman"), ("group_name", "Grup/Sınıf"))]
            + [(k, str(v)) for k, v in (a.extra or {}).items()], columns=["Alan", "Değer"], dtype=object),
        "Ölçümler": pd.DataFrame([{
            "Tarih": r["measured_on"], "Test": r["test"], "Oturum": r["session"], "Test yaşı": r["age_at_test"],
            "Değişken": k, "Değer": v, "Not": r["notes"], "Silindi": r["deleted_at"]}
            for r in out["results"] for k, v in (r["measures"] or {}).items()], dtype=object),
        "İlgi anketi": pd.DataFrame([{"Tarih": s["date"], "Anket": s["survey"], "Madde": k, "Yanıt": v}
                                     for s in out["interest_surveys"] for k, v in (s["answers"] or {}).items()], dtype=object),
    }
    da = load("disa_aktarma")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("veriler.json", json.dumps(out, ensure_ascii=False, indent=2))
        z.writestr("veriler.xlsx", da.tablo_xlsx(sheets))
    return buf.getvalue(), f"{da.guvenli_dosya_adi('Kisisel_veri', f'{a.first_name} {a.last_name}', da.tarih_eki())}.zip"


# ── Ortak: adın geçtiği yerler ─────────────────────────────────────────────


def _swap(x: Any, names: set[str], new: str) -> Any:
    if isinstance(x, str):
        return new if x in names else x
    if isinstance(x, list):
        return [_swap(v, names, new) for v in x]
    if isinstance(x, dict):
        return {(new if k in names else k): _swap(v, names, new) for k, v in x.items()}
    return x


def _rename_in_studies(db: Session, a: Athlete, clubs: set[uuid.UUID], names: list[str], new: str) -> int:
    """
    Dosyadan aktarılmış, henüz düzenlenmemiş çalışma sporcuyu adıyla anar (yeni biçimde kimliğiyle). Kulüpte aynı adlı başka sporcu varsa ad kime ait
    bilinemez: dokunulmaz ve sayısı döner (elle bakılır).
    """
    ambiguous = 0
    for club_id in clubs:
        same = db.scalar(select(func.count()).select_from(Athlete).where(
            Athlete.club_id == club_id, Athlete.id != a.id,
            func.trim(func.concat(Athlete.first_name, " ", Athlete.last_name)).in_([n.strip() for n in names])))
        for s in db.scalars(select(Study).where(Study.club_id == club_id)):
            swapped = _swap(s.design, set(names), new)
            if swapped == s.design:
                continue
            if same:
                ambiguous += 1
            else:
                s.design = swapped
    return ambiguous


def _clear_draft_notes(db: Session, athlete_id: uuid.UUID) -> None:
    """Gönderilmiş taslaktaki serbest not (ad içerebilir). Not zaten ölçüm kaydındadır; taslaktaki yalnız kopya."""
    for d in _in_drafts(db, athlete_id, "submitted"):
        if str(athlete_id) in (d.payload.get("notes") or {}):
            d.payload = {**d.payload, "notes": {k: v for k, v in d.payload["notes"].items() if k != str(athlete_id)}}


def _drop_from_invitations(db: Session, athlete_id: uuid.UUID) -> None:
    """Davetlerden sporcu çıkar; yalnız onun için açılmış bekleyen davet iptal olur."""
    for inv in db.scalars(select(Invitation).where(Invitation.athlete_ids.contains([athlete_id]))):
        inv.athlete_ids = [x for x in inv.athlete_ids if x != athlete_id]
        if not inv.athlete_ids and inv.accepted_at is None and inv.revoked_at is None:
            inv.revoked_at = datetime.now(UTC)


# ── Anonimleştirme ─────────────────────────────────────────────────────────


def anonymize_athlete(db: Session, a: Athlete) -> dict[str, int]:
    """Kimliği siler (bkz. modül açıklaması). Açık taslak denetimi ve yetki çağıranda."""
    with _system(db):
        names = _names(a)
        label = "Anonim " + "".join(secrets.choice(_CODE_ALPHABET) for _ in range(6))
        clubs = {a.club_id} | set(db.scalars(select(AuditEvent.club_id).where(
            AuditEvent.action == "athletes.transfer", AuditEvent.target_id == str(a.id), AuditEvent.club_id.is_not(None))))
        ambiguous = _rename_in_studies(db, a, clubs, names, label)
        n = 0
        for r in db.scalars(select(TestResult).where(TestResult.athlete_id == a.id)):
            if r.age_at_test is None and a.birth_date and 2 <= full_years(a.birth_date, r.measured_on) <= 110:
                r.age_at_test = Decimal(full_years(a.birth_date, r.measured_on))
            r.notes = ""
            n += 1
        _clear_draft_notes(db, a.id)
        db.execute(delete(Guardianship).where(Guardianship.athlete_id == a.id))
        _drop_from_invitations(db, a.id)
        now = datetime.now(UTC)
        if a.birth_date and 2 <= full_years(a.birth_date, now.date()) <= 110:
            a.profile_age = Decimal(full_years(a.birth_date, now.date()))
        a.first_name, a.last_name = label.split(" ")
        a.birth_date, a.legacy_name, a.group_name, a.extra = None, "", "", {}
        a.anonymized_at, a.archived_at = now, a.archived_at or now
        db.flush()
        db.execute(text("SELECT privacy_scrub_change_log(:a, :n, :l)"), {"a": a.id, "n": names, "l": label})
    return {"results": n, "ambiguous_studies": ambiguous}


# ── Saklama süresi ─────────────────────────────────────────────────────────


def _years_ago(years: int, today: date) -> date:
    try:
        return today.replace(year=today.year - years)
    except ValueError:  # 29 Şubat
        return today.replace(year=today.year - years, day=28)


def retention_due(db: Session, club: Club, limit: int = 500) -> list[tuple[Athlete, date]]:
    """Son ölçümü, anketi ve kaydı saklama süresinden eski sporcular. Kendiliğinden silinmez: kişi karar verir."""
    if club.retention_years is None:
        return []
    last_result = (select(func.max(TestResult.measured_on)).where(TestResult.athlete_id == Athlete.id)
                   .correlate(Athlete).scalar_subquery())
    last_survey = (select(func.max(InterestSurvey.surveyed_on)).where(InterestSurvey.athlete_id == Athlete.id)
                   .correlate(Athlete).scalar_subquery())
    # Ölçümü olan sporcuda kayıt tarihi değil son ölçüm sayılır (içe aktarılan eski veri "yeni kayıt" görünmesin).
    last = func.coalesce(func.greatest(last_result, last_survey), func.date(Athlete.created_at))
    rows = db.execute(select(Athlete, last).where(
        Athlete.club_id == club.id, Athlete.anonymized_at.is_(None),
        last < _years_ago(club.retention_years, datetime.now(UTC).date())).order_by(last, Athlete.id).limit(limit))
    return [(a, d) for a, d in rows]


# ── Birleştirme (aynı kişinin iki kaydı) ───────────────────────────────────


def _filled(target: Athlete, source: Athlete) -> dict[str, Any]:
    out = {f: getattr(source, f) for f in _FILL if getattr(target, f) in (None, "") and getattr(source, f) not in (None, "")}
    if target.weekly_training in ("", "Bilinmiyor") and source.weekly_training not in ("", "Bilinmiyor"):
        out.update(weekly_training=source.weekly_training, training_info_date=source.training_info_date)
    return out


def merge(db: Session, target: Athlete, source: Athlete, actor: uuid.UUID, apply: bool) -> dict[str, Any]:
    """
    source'un bütün kayıtları target'a geçer, source silinir. Ölçümler "başka sporcuya taşı" kuralıyla geçer (test
    yaşı ve kiloya bağlı türetilenler hedef profile göre). `apply=False`: yazmadan ne olacağını döner.
    """
    filled = _filled(target, source)
    rows = list(db.scalars(select(TestResult).where(TestResult.athlete_id == source.id)
                           .order_by(TestResult.created_at, TestResult.source_row).with_for_update()))
    own = {(r.test_name, r.measured_on, r.session_id) for r in db.scalars(select(TestResult).where(
        TestResult.athlete_id == target.id, TestResult.deleted_at.is_(None)))}
    live = [r for r in rows if r.deleted_at is None]
    with db.no_autoflush:
        before = {f: getattr(target, f) for f in filled}
        for f, v in filled.items():
            setattr(target, f, v)
        previews = corrections.move_preview(db, live, target)
        out = {
            "results": len(live), "duplicates": sum((r.test_name, r.measured_on, r.session_id) in own for r in live),
            "recalculated": sum(len(p.changes) > 1 for p in previews), "filled_fields": sorted(filled),
            "sex_conflict": target.sex != source.sex,
            "birth_date_conflict": bool(target.birth_date and source.birth_date and target.birth_date != source.birth_date),
            "open_drafts": len(_in_drafts(db, source.id, "open")), "ambiguous_studies": 0,
        }
        if not apply:
            for f, v in before.items():
                setattr(target, f, v)
            return out
    for p in previews:
        corrections.apply_changes(p.result, p.changes)
        corrections.log_changes(db, p.result, "move", p.changes, actor, "", target.id)
    for r in rows:
        r.athlete_id = target.id  # silinmiş kayıtlar da geçer (geri alınabilir kalır)
    for s in db.scalars(select(InterestSurvey).where(InterestSurvey.athlete_id == source.id)):
        s.athlete_id = target.id
    linked = set(db.scalars(select(Guardianship.user_id).where(Guardianship.athlete_id == target.id)))
    for g in db.scalars(select(Guardianship).where(Guardianship.athlete_id == source.id)):
        if g.user_id not in linked:
            g.athlete_id = target.id
    for inv in db.scalars(select(Invitation).where(Invitation.athlete_ids.contains([source.id]))):
        inv.athlete_ids = list(dict.fromkeys(target.id if x == source.id else x for x in inv.athlete_ids))
    out["ambiguous_studies"] = _rename_in_studies(db, source, {source.club_id}, _names(source),
                                                  f"{target.first_name} {target.last_name}")
    studies_service.reassign_athlete(db, source.club_id, source.id, target.id)
    _clear_draft_notes(db, source.id)  # source kimliği silinince bu nota bir daha ulaşılamaz
    if source.extra:
        target.extra = {**source.extra, **(target.extra or {})}
    db.flush()
    db.delete(source)
    db.flush()
    return out


# ── Kulüp değiştirme ───────────────────────────────────────────────────────


def _target_session(db: Session, s: TestSession, club: Club, old_club: Club) -> TestSession:
    """Hedef kulüpte aynı ad ve tarihli oturum varsa o; yoksa kopyası. Ad başka güne aitse kulüp adı eklenir."""
    def named(name: str) -> TestSession | None:
        return db.scalars(select(TestSession).where(TestSession.club_id == club.id,
                                                    func.lower(TestSession.name) == name.lower())).one_or_none()

    base, n = s.name, 1
    name = base
    while (found := named(name)) is not None:
        if found.held_on == s.held_on:
            return found
        suffix = f" ({old_club.name[:80]}{f' {n}' if n > 1 else ''})"
        name, n = base[:200 - len(suffix)] + suffix, n + 1
    new = TestSession(club_id=club.id, name=name, held_on=s.held_on, location=s.location, administrator=s.administrator)
    db.add(new)
    db.flush()
    return new


def transfer(db: Session, a: Athlete, club: Club) -> dict[str, int]:
    """
    Sporcu bütün ölçümleriyle başka kulübe geçer (yalnız sistem yöneticisi). Veli bağları düşer: velinin üyeliği
    eski kulüptedir, yeni kulüp yeniden davet eder. Değişiklik kaydı eski kulüpte kalır.
    """
    old = db.get(Club, a.club_id)
    guardians = _count(db, Guardianship, Guardianship.athlete_id == a.id)
    db.execute(delete(Guardianship).where(Guardianship.athlete_id == a.id))
    _drop_from_invitations(db, a.id)
    studies_service.reassign_athlete(db, a.club_id, a.id, None)
    session_ids = set(db.scalars(select(TestResult.session_id).where(TestResult.athlete_id == a.id).distinct()))
    mapping = {sid: _target_session(db, db.get(TestSession, sid), club, old).id for sid in session_ids if sid}
    db.flush()
    db.execute(text("SET CONSTRAINTS fk_test_results_athlete_club, fk_interest_surveys_athlete_club DEFERRED"))
    a.club_id = club.id
    db.flush()
    n = 0
    for sid in session_ids:
        where = TestResult.session_id == sid if sid else TestResult.session_id.is_(None)
        n += db.execute(update(TestResult).where(TestResult.athlete_id == a.id, where)
                        .values(club_id=club.id, session_id=mapping.get(sid))).rowcount
    db.execute(update(InterestSurvey).where(InterestSurvey.athlete_id == a.id).values(club_id=club.id))
    db.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    return {"results": n, "sessions": len(mapping), "guardians_removed": guardians}
