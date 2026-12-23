"""
Çalışmalar (tez deseni): gruplar, ölçüm zamanları (ön/ara/son), sıralı testler, sporcu → grup.

Tasarım `studies.design` içindedir: `{tests, groups, times, assignments: {sporcu kimliği: grup}}`. Dosyadan aktarılan
çalışmalar eski biçimdedir (`testler, gruplar, zamanlar, atamalar: {sporcu adı: grup}`); okurken çevrilir, ilk
düzenlemede yeni biçimle yazılır (GET yazmaz). Bir ölçüm zamanının oturumu, çalışmaya bağlı ve adı
"çalışma · zaman" olan oturumdur (eski `kayit.calisma_oturum_adi`).
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .engine import catalog, load
from .models import Athlete, SessionDraft, Study, TestResult, TestSession


@dataclass
class Design:
    tests: list[str] = field(default_factory=list)
    groups: list[str] = field(default_factory=list)
    times: list[str] = field(default_factory=list)
    assignments: dict[uuid.UUID, str] = field(default_factory=dict)
    unresolved: int = 0  # eski biçimde, kulüpte tek bir sporcuya bağlanamayan ad

    def dump(self) -> dict[str, Any]:
        return {"tests": self.tests, "groups": self.groups, "times": self.times,
                "assignments": {str(k): v for k, v in self.assignments.items()}}


def is_legacy(design: dict[str, Any]) -> bool:
    return "testler" in design or "atamalar" in design


def read_design(db: Session, s: Study, members: dict[str, list[uuid.UUID]] | None = None) -> Design:
    d = s.design or {}
    if not is_legacy(d):
        ids = {uuid.UUID(k): v for k, v in (d.get("assignments") or {}).items()}
        return Design(list(d.get("tests") or []), list(d.get("groups") or []), list(d.get("times") or []), ids)
    texts = lambda k: list(dict.fromkeys(str(x).strip() for x in d.get(k) or [] if str(x).strip()))  # noqa: E731
    canonical = load("katalog_islemleri").kanonik_test
    out = Design(list(dict.fromkeys(canonical(t) for t in texts("testler"))), texts("gruplar"), texts("zamanlar"))
    members = members if members is not None else names_in_club(db, s.club_id)
    for name, group in (d.get("atamalar") or {}).items():
        if not str(group or "").strip():
            continue
        ids = members.get(str(name).strip(), [])
        if len(ids) == 1:
            out.assignments[ids[0]] = str(group).strip()
        else:
            out.unresolved += 1
    return out


def names_in_club(db: Session, club_id: uuid.UUID) -> dict[str, list[uuid.UUID]]:
    """Sporcunun adı (dosyadaki ve bugünkü) → kimlikleri."""
    out: dict[str, set[uuid.UUID]] = defaultdict(set)
    for a in db.scalars(select(Athlete).where(Athlete.club_id == club_id)):
        for n in {a.legacy_name.strip(), f"{a.first_name} {a.last_name}".strip()} - {""}:
            out[n].add(a.id)
    return {n: sorted(ids) for n, ids in out.items()}


def session_name(study: str, time: str) -> str:
    return load("kayit").calisma_oturum_adi(study, time)[:200]


def same(a: str, b: str) -> bool:
    return a.casefold() == b.casefold()


def linked_session(db: Session, s: Study, time: str) -> TestSession | None:
    """Bu zamanın oturumu. Kulüpte oturum adı tektir: adı uyan ama çalışmaya bağlanmamış oturum da budur
    (eski uygulamada bağ yalnız addı)."""
    return db.scalars(select(TestSession).where(
        TestSession.club_id == s.club_id, func.lower(TestSession.name) == func.lower(session_name(s.name, time)),
        (TestSession.study_id == s.id) | TestSession.study_id.is_(None))).one_or_none()


def open_drafts(db: Session, study_id: uuid.UUID) -> list[SessionDraft]:
    return list(db.scalars(select(SessionDraft).where(
        SessionDraft.status == "open", SessionDraft.payload["study"]["id"].astext == str(study_id))
        .order_by(SessionDraft.updated_at.desc())))


# ── Denetim ────────────────────────────────────────────────────────────────


def duplicates(xs: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    return [x for x in xs if x.casefold() in seen or seen.add(x.casefold())]


def problems(db: Session, club_id: uuid.UUID, d: Design, before: Design | None = None) -> list[dict[str, Any]]:
    """Kaydı engelleyenler (eski `calisma_dogrula`): bilinmeyen ya da kapatılmış test, tekrar, tanımsız grup,
    kulüpte olmayan sporcu. Çalışmada önceden bulunan kapatılmış test kalabilir."""
    out: list[dict[str, Any]] = []
    tests, kept = catalog.bulk_entry_tests(), set(before.tests if before else ())
    for t in d.tests:
        if t not in tests:
            out.append({"code": "unknown_test", "test": t})
        elif tests[t]["closed"] and t not in kept:
            out.append({"code": "closed_test", "test": t})
    out += [{"code": "duplicate_test", "test": t} for t in duplicates(d.tests)]
    out += [{"code": "duplicate_group", "name": g} for g in duplicates(d.groups)]
    out += [{"code": "duplicate_time", "name": z} for z in duplicates(d.times)]
    out += [{"code": "unknown_group", "athlete_id": str(a), "name": g} for a, g in d.assignments.items()
            if g not in d.groups]
    if d.assignments:
        found = set(db.scalars(select(Athlete.id).where(Athlete.club_id == club_id, Athlete.id.in_(d.assignments))))
        out += [{"code": "unknown_athlete", "athlete_id": str(a)} for a in d.assignments if a not in found]
    return out[:50]


# ── Görünüm ────────────────────────────────────────────────────────────────


def views(db: Session, studies: list[Study]) -> list[dict[str, Any]]:
    """`StudyOut` alanları; ölçüm zamanlarının oturumu ve yarım kalan taslağıyla. En son dokunulan önce."""
    if not studies:
        return []
    clubs = {s.club_id for s in studies}
    legacy = {c: names_in_club(db, c) for c in {s.club_id for s in studies if is_legacy(s.design or {})}}
    sessions = {(x.club_id, x.name.lower()): x for x in db.scalars(select(TestSession).where(
        TestSession.club_id.in_(clubs),
        TestSession.study_id.in_([s.id for s in studies]) | TestSession.study_id.is_(None)))}
    counts = {sid: (n, a) for sid, n, a in db.execute(
        select(TestResult.session_id, func.count(), func.count(func.distinct(TestResult.athlete_id)))
        .where(TestResult.club_id.in_(clubs), TestResult.deleted_at.is_(None)).group_by(TestResult.session_id))}
    drafts: dict[tuple[str, str], uuid.UUID] = {}
    for d in db.scalars(select(SessionDraft).where(SessionDraft.club_id.in_(clubs), SessionDraft.status == "open")
                        .order_by(SessionDraft.updated_at)):
        if st := d.payload.get("study"):
            drafts[(st["id"], st["time"])] = d.id
    out = []
    for s in studies:
        design = read_design(db, s, legacy.get(s.club_id))
        touched, times = s.updated_at, []
        for z in design.times:
            x = sessions.get((s.club_id, session_name(s.name, z).lower()))
            if x is not None and x.study_id not in (None, s.id):
                x = None
            n, a = counts.get(x.id, (0, 0)) if x else (0, 0)
            if x is not None:
                touched = max(touched, x.created_at)
            times.append({"name": z, "session_id": x.id if x else None, "held_on": x.held_on if x else None,
                          "athletes": a, "records": n, "draft_id": drafts.get((str(s.id), z))})
        out.append((touched, {
            "id": s.id, "club_id": s.club_id, "name": s.name, "tests": design.tests, "groups": design.groups,
            "times": times, "assignments": design.assignments, "unresolved": design.unresolved,
            "updated_at": s.updated_at}))
    return [v for _, v in sorted(out, key=lambda r: r[0], reverse=True)]


# ── Sporcu birleştirme, kulüp değiştirme, döküm ────────────────────────────


def reassign_athlete(db: Session, club_id: uuid.UUID, old: uuid.UUID, new: uuid.UUID | None) -> None:
    """Kimlik değişince (birleştirme: new) ya da sporcu kulüpten ayrılınca (None) atamalar güncellenir."""
    for s in db.scalars(select(Study).where(Study.club_id == club_id)):
        a = dict((s.design or {}).get("assignments") or {})
        if str(old) in a:
            group = a.pop(str(old))
            if new is not None:
                a.setdefault(str(new), group)
            s.design = {**s.design, "assignments": a}


def studies_of(db: Session, a: Athlete) -> list[dict[str, str]]:
    """Sporcunun atandığı çalışmalar (kişisel veri dökümü)."""
    out = []
    for s in db.scalars(select(Study).where(Study.club_id == a.club_id).order_by(Study.name)):
        if g := read_design(db, s).assignments.get(a.id):
            out.append({"study": s.name, "group": g})
    return out
