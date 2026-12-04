"""
Planı veritabanına yazar. Tablo sahibi rolle ve sistem RLS bağlamında, TEK işlemde çalışır:
ya hepsi yazılır ya hiçbiri. Kuru çalıştırmada aynı yazma yapılır ve işlem geri alınır.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (
    Athlete,
    AuditEvent,
    ChangeLogEntry,
    Club,
    InterestSurvey,
    Study,
    TestResult,
    TestSession,
)
from .plan import ImportPlan


class ImportRefused(Exception):
    """Yazma başlamadan reddedildi (ör. kulüpte zaten veri var)."""


@dataclass
class ImportResult:
    club_id: uuid.UUID
    club_created: bool
    counts: dict[str, int] = field(default_factory=dict)


def _club(db: Session, plan: ImportPlan, club_name: str | None) -> tuple[Club, bool]:
    club = db.scalar(select(Club).where(Club.code == plan.club.code))
    if club is not None:
        has_data = db.scalar(select(func.count()).select_from(Athlete).where(Athlete.club_id == club.id))
        if has_data:
            raise ImportRefused(f"'{club.code}' kulübünde zaten {has_data} sporcu var; içe aktarma yalnız boş "
                                "kulübe yapılır (tekrar çalıştırma veri çoğaltmasın).")
        return club, False
    name = (club_name or plan.club.name or "").strip()
    if not name:
        raise ImportRefused(f"'{plan.club.code}' kulübü yok; oluşturmak için ad verin (--club-name).")
    club = Club(code=plan.club.code, name=name[:200], city=plan.club.city[:120],
                comparison_consent=plan.club.comparison_consent,
                archived_at=datetime.now(UTC) if plan.club.archived else None)
    db.add(club)
    db.flush()
    return club, True


def write_plan(db: Session, plan: ImportPlan, *, club_name: str | None = None) -> ImportResult:
    if plan.report.errors:
        raise ImportRefused("Raporda hata var; önce kaynağı düzeltin.")
    club, created = _club(db, plan, club_name)
    cid = club.id

    studies: dict[str, uuid.UUID] = {}
    for s in plan.studies:
        row = Study(club_id=cid, name=s.name, design=s.design)
        db.add(row)
        db.flush()
        studies[s.key] = row.id

    athletes: dict[str, uuid.UUID] = {}
    for a in plan.athletes:
        row = Athlete(
            club_id=cid, first_name=a.first_name, last_name=a.last_name, sex=a.sex, birth_date=a.birth_date,
            profile_age=a.profile_age, sport=a.sport, level=a.level, height_cm=a.height_cm, weight_kg=a.weight_kg,
            weekly_training=a.weekly_training, training_info_date=a.training_info_date, group_name=a.group_name,
            legacy_name=a.legacy_name[:220], extra=a.extra,
            archived_at=datetime.now(UTC) if a.archived else None,
        )
        db.add(row)
        db.flush()
        athletes[a.key] = row.id

    sessions: dict[str, uuid.UUID] = {}
    for s in plan.sessions:
        row = TestSession(club_id=cid, name=s.name, held_on=s.held_on, location=s.location,
                          administrator=s.administrator, study_id=studies.get(s.study_key) if s.study_key else None)
        db.add(row)
        db.flush()
        sessions[s.key] = row.id

    by_row: dict[int, uuid.UUID] = {}
    for r in plan.results:
        row = TestResult(
            club_id=cid, athlete_id=athletes[r.athlete_key], session_id=sessions.get(r.session_key) if r.session_key else None,
            test_name=r.test_name, category=r.category, battery=r.battery, branch=r.branch, measured_on=r.measured_on,
            age_at_test=r.age_at_test, notes=r.notes, location=r.location, administrator=r.administrator,
            measures=r.measures, source=plan.source, source_row=r.source_row, deleted_at=r.deleted_at,
        )
        db.add(row)
        db.flush()
        if r.source_row is not None:
            by_row[r.source_row] = row.id

    for s in plan.surveys:
        db.add(InterestSurvey(club_id=cid, athlete_id=athletes[s.athlete_key], surveyed_on=s.surveyed_on,
                              survey=s.survey, answers=s.answers))

    # Eski değişiklik kaydı: satır → yeni sonuç kimliği; sporcu adı → yeni sporcu kimliği.
    name_to_id = {a.legacy_name: athletes[a.key] for a in plan.athletes}
    for c in plan.changes:
        db.add(ChangeLogEntry(
            club_id=cid, occurred_at=c.occurred_at or datetime.now(UTC), action=c.action,
            result_id=by_row.get(c.result_row) if c.result_row else None,
            athlete_id=name_to_id.get(c.athlete_key) if c.athlete_key else None,
            field=c.field_name, old_value=c.old_value, new_value=c.new_value, note=c.note,
        ))
    counts = plan.counts()
    db.add(ChangeLogEntry(club_id=cid, action="import", note=f"{plan.source}: {counts}"))
    db.add(AuditEvent(action="legacy.import", outcome="success", club_id=cid, target_type="club",
                      target_id=str(cid), details={"source": plan.source, "counts": counts, "club_created": created}))
    db.flush()
    return ImportResult(club_id=cid, club_created=created, counts=counts)
