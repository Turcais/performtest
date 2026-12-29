"""
Test Oturumu (saha modu): taslak denetimi ve taslaktan sonuç kaydına çeviri.

Çeviri eski uygulamanın kayıt yolunu ADIM ADIM izler (`test_oturumu.taslak_kayitlari` → `kayit.oturum_kayitlari`):
  - sayı girdisi: virgül ya da nokta ondalık, boşluk yok sayılır; sayı değilse hata (`sayi_girdisi`),
    kayda `deger_metni` biçimiyle ("17", "18.5") girer; metin değişkenleri ("(Sağ/Sol)" …) olduğu gibi;
  - sporcunun bir testte en az bir dolu değeri varsa o test kaydedilir (kısmi kayıt normaldir);
  - türetilen değerler `norm.turetilmis_degerler` (SWFT'de `engine.derive`), test yaşı ve kayıt `kayit.test_kaydi_olustur`;
  - olağandışı değer `kayit.makullukte_ayrinti` (önceki ölçümler dosyadan değil veritabanından);
  - test notu (hazır etiketler + serbest metin) `ortak.not_metni` ile "Notlar"a.
Uyarı kaydı ENGELLEMEZ; kullanıcı onaylayınca yazılır (eski "Yine de kaydet").
"""
from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import studies_service
from .engine import catalog, frames, load
from .engine.derive import derive
from .engine.service import athlete_history, plausibility_warning, previous_from
from .legacy.plan import clean, is_blank
from .legacy.xlsx_source import META_COLUMNS
from .models import Athlete, Study, TestResult, TestSession
from .schemas import DraftNote, DraftPayload

# Hazır not etiketleri: istemci kodu → eski Türkçe ad (ortak.NOT_CIPLERI ile aynı sıra; test denetler).
NOTE_TAGS = {"tired": "Yorgun", "suspected_injury": "Sakatlık şüphesi", "slippery_surface": "Zemin kaygan",
             "repeated": "Tekrar edildi"}
MAX_PROBLEMS = 50


def is_text_variable(variable: str) -> bool:
    return bool(load("ortak").METIN_DEGISKEN_KALIBI.search(variable))


def number_input(text: str) -> tuple[str, bool]:
    """Eski `sayi_girdisi`: ("kayıt metni", geçerli mi). Boş → ("", True)."""
    kayit = load("kayit")
    m = str(text or "").strip().replace(" ", "")
    if not m:
        return "", True
    try:
        f = float(m.replace(",", "."))
    except ValueError:
        return m, False
    if f != f or f in (float("inf"), float("-inf")):
        return m, False
    return kayit.deger_metni(f), True


def cell_value(variable: str, text: str) -> tuple[str, bool]:
    if is_text_variable(variable):
        return str(text or "").strip(), True
    return number_input(text)


def note_text(note: DraftNote | None) -> str:
    """Taslaktaki not → eski "Notlar" metni ("Yorgun; Zemin kaygan; serbest not")."""
    if note is None:
        return ""
    return load("ortak").not_metni({"etiketler": [NOTE_TAGS[t] for t in note.tags], "metin": note.text})


def default_session_name(now: datetime) -> str:
    """Serbest seçimde eski oturum kimliği: "OT-yyyymmdd-ssddss" (`kayit.oturum_kimligi`)."""
    return load("kayit").oturum_kimligi(None, None, now)


# ── Yapısal denetim (taslak her yazıldığında) ───────────────────────────────


def structural_problems(db: Session, club_id: uuid.UUID, p: DraftPayload,
                        previous_tests: Iterable[str] | None = None) -> list[dict[str, Any]]:
    """Taslağın anahtarları tutarlı mı: testler katalogda ve toplu girişe açık, sporcular bu kulübün,
    değer/not/durum anahtarları seçili test, sporcu ve testin değişkenleri içinde. Değerin kendisi denetlenmez
    (yazarken yarım bırakılabilir); sayı denetimi gönderimde.
    `previous_tests`: taslağın kayıtlı halindeki testler; kapatılmış bir test yalnız orada varsa kalabilir
    (None: denetlenmez — gönderimde yarım kalan oturum tamamlanabilsin)."""
    out: list[dict[str, Any]] = []
    tests = catalog.bulk_entry_tests()
    all_names = {i["name"] for i in catalog._all_items()}
    for t in p.tests:
        if t not in tests:
            out.append({"code": "not_bulk_entry" if t in all_names else "unknown_test", "test": t})
        elif previous_tests is not None and tests[t]["closed"] and t not in previous_tests:
            out.append({"code": "closed_test", "test": t})
    if len(set(p.tests)) != len(p.tests):
        out.append({"code": "duplicate", "test": next(t for t in p.tests if p.tests.count(t) > 1)})
    if len(set(p.athletes)) != len(p.athletes):
        out.append({"code": "duplicate", "athlete_id": next(a for a in p.athletes if p.athletes.count(a) > 1)})
    if p.athletes:
        found = set(db.scalars(select(Athlete.id).where(Athlete.club_id == club_id, Athlete.id.in_(p.athletes),
                                                         Athlete.anonymized_at.is_(None))))
        out += [{"code": "unknown_athlete", "athlete_id": a} for a in p.athletes if a not in found]
    chosen_a, chosen_t = set(p.athletes), set(p.tests)
    for section in (p.values, p.methods, p.notes, p.state):
        for a, by_test in section.items():
            if a not in chosen_a:
                out.append({"code": "not_in_draft", "athlete_id": a})
                continue
            for t in by_test:
                if t not in chosen_t:
                    out.append({"code": "not_in_draft", "athlete_id": a, "test": t})
    for section in (p.values, p.methods):
        for a, by_test in section.items():
            for t, vals in by_test.items():
                variables = set(tests.get(t, {}).get("variables", []))
                out += [{"code": "unknown_variable", "athlete_id": a, "test": t, "variable": v}
                        for v in vals if t in tests and v not in variables]
    if p.study:
        s = study_of(db, club_id, p)
        if s is None:
            out.append({"code": "unknown_study"})
        elif p.study.time not in studies_service.read_design(db, s).times:
            out.append({"code": "unknown_time"})
    if p.position and (p.position.test not in chosen_t or p.position.athlete_id not in chosen_a):
        out.append({"code": "not_in_draft", "athlete_id": p.position.athlete_id, "test": p.position.test})
    return out[:MAX_PROBLEMS]


def has_new_methods(p: DraftPayload, previous: dict[str, Any]) -> bool:
    """Taslağa, kayıtlı halinde olmayan bir kamera ölçümü mü ekleniyor (özellik kapalıyken eskiler kalabilir)."""
    old = previous.get("methods") or {}
    return any(m.model_dump(mode="json") != (old.get(str(a)) or {}).get(t, {}).get(v)
               for a, by_test in p.methods.items() for t, ms in by_test.items() for v, m in ms.items())


def _methods(p: DraftPayload, athlete_id: uuid.UUID, test: str, measures: dict[str, Any]) -> dict[str, Any] | None:
    got = (p.methods.get(athlete_id) or {}).get(test) or {}
    return {v: m.model_dump(mode="json") for v, m in got.items() if v in measures} or None


def study_of(db: Session, club_id: uuid.UUID, p: DraftPayload, lock: bool = False) -> Study | None:
    if p.study is None:
        return None
    stmt = select(Study).where(Study.id == p.study.id, Study.club_id == club_id)
    return db.scalars(stmt.with_for_update() if lock else stmt).one_or_none()


# ── Taslak → kayıtlar ───────────────────────────────────────────────────────


@dataclass
class Built:
    held_on: date
    records: list[tuple[Athlete, dict[str, Any]]] = field(default_factory=list)  # (sporcu, eski kayıt sözlüğü)
    warnings: list[dict[str, Any]] = field(default_factory=list)
    derived_notes: list[dict[str, Any]] = field(default_factory=list)
    problems: list[dict[str, Any]] = field(default_factory=list)


def build_records(db: Session, club_id: uuid.UUID, p: DraftPayload, today: date) -> Built:
    """Eski `taslak_kayitlari` (yazmadan). Kayıt sözlükleri eski xlsx satırının aynısıdır (Sporcu adı dahil)."""
    kayit = load("kayit")
    ortak = load("ortak")
    katalog = load("katalog_islemleri")

    built = Built(held_on=p.info.held_on or today)
    built.problems = structural_problems(db, club_id, p)
    if built.problems:
        return built
    tarih = built.held_on
    tests = catalog.bulk_entry_tests()
    variables = {t: list(tests[t]["variables"]) for t in p.tests}
    routes = {t: katalog.test_yolu(t) for t in p.tests}
    athletes = {a.id: a for a in db.scalars(select(Athlete).where(Athlete.club_id == club_id,
                                                                  Athlete.id.in_(p.athletes)))}
    history = athlete_history(db, list(p.athletes))
    oturum = {"kimlik": "", "yer": p.info.location.strip(), "uygulayici": p.info.administrator.strip()}

    for aid in p.athletes:
        a = athletes[aid]
        bilgi = frames.athlete_row(a, a.first_name, a.last_name)
        name = f"{a.first_name} {a.last_name}"
        kilo = ortak.guvenli_float(bilgi.get("Kilo (kg)", 0)) if ortak._girildi(bilgi.get("Kilo (kg)")) else 0
        cins = str(bilgi.get("Cinsiyet", "")).strip()
        dogum = bilgi.get(ortak.DOGUM_KOLON)
        yas = ortak.tam_yas(dogum, tarih) or bilgi.get("Yaş")
        entered = p.values.get(aid, {})
        for test in p.tests:
            raw = entered.get(test, {})
            degerler: dict[str, str] = {}
            for d in variables[test]:
                v, ok = cell_value(d, raw.get(d, ""))
                if not ok:
                    built.problems.append({"code": "not_a_number", "athlete_id": aid, "test": test, "variable": d})
                    v = ""
                degerler[d] = v
            if not any(degerler.values()):
                continue
            hesaplanan, h_uyari = derive(test, degerler, bilgi, kilo)
            built.derived_notes += [{"athlete_id": aid, "test": test, "text_tr": u} for u in h_uyari]
            tum = {**degerler, **{k: v for k, v in hesaplanan.items() if isinstance(v, (int, float))}}
            onceki = previous_from(history[aid], test, tarih)
            for w in kayit.makullukte_ayrinti(test, tum, yas, cins, dogum, tarih, onceki=onceki):
                built.warnings.append({**plausibility_warning(w), "athlete_id": aid})
            kat, bat, br = routes[test] or ("-", "-", None)
            rec = kayit.test_kaydi_olustur(name, bilgi, kat, bat, br, test, tarih, degerler, hesaplanan,
                                           note_text((p.notes.get(aid) or {}).get(test)), oturum)
            built.records.append((a, rec))
    built.problems = built.problems[:MAX_PROBLEMS]
    return built


def measures_of(rec: dict[str, Any]) -> dict[str, Any]:
    """Eski kayıt sözlüğü → `measures` (içe aktarıcıyla aynı kural: üst alanlar ve boşlar çıkar).
    Sayısal metin ("17", "18.5") sayı olarak saklanır; metin değişkenleri metin kalır."""
    out: dict[str, Any] = {}
    for k, v in rec.items():
        if k in META_COLUMNS or is_blank(v):
            continue
        if isinstance(v, str) and not is_text_variable(k):
            try:
                v = float(v)
            except ValueError:
                pass
        out[k] = clean(v)
    return out


def _age(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if f != f else round(f, 1)


def unique_session_name(db: Session, club_id: uuid.UUID, wanted: str) -> str:
    """Kulüpte oturum adı benzersizdir (büyük/küçük harf duyarsız); çakışırsa " (2)", " (3)"…"""
    base = wanted[:190]
    taken = {n.lower() for n in db.scalars(select(TestSession.name).where(
        TestSession.club_id == club_id, func.lower(TestSession.name).like(func.lower(base) + "%")))}
    if base.lower() not in taken:
        return base
    n = 2
    while f"{base} ({n})".lower() in taken:
        n += 1
    return f"{base} ({n})"


def write_session(db: Session, club_id: uuid.UUID, p: DraftPayload, built: Built, user_id: uuid.UUID,
                  now: datetime) -> TestSession:
    """Oturumu ve sonuçları yazar (çağıran işlemi tamamlar). Sonuç sırası eski dosyadaki satır sırasıdır.
    Çalışmada aynı ölçüm zamanı ikinci kez ölçülürse (gelmeyenler başka gün) kayıtlar var olan oturuma eklenir."""
    study = study_of(db, club_id, p, lock=True)  # kilit: aynı zamanı iki tablet birden gönderirse tek oturum
    session = studies_service.linked_session(db, study, p.study.time) if study else None
    if session is None:
        wanted = studies_service.session_name(study.name, p.study.time) if study else p.info.name.strip()
        session = TestSession(club_id=club_id, name=unique_session_name(db, club_id, wanted or default_session_name(now)),
                              held_on=built.held_on, location=p.info.location.strip(),
                              administrator=p.info.administrator.strip(), created_by=user_id)
        db.add(session)
    if study:
        session.study_id = study.id
    db.flush()
    for athlete, rec in built.records:
        measures = measures_of(rec)
        db.add(TestResult(
            club_id=club_id, athlete_id=athlete.id, session_id=session.id, test_name=rec["Test"],
            category=str(rec.get("Kategori") or ""), battery=str(rec.get("Batarya") or ""),
            branch=str(rec.get("Branş") or ""), measured_on=built.held_on, age_at_test=_age(rec.get("Test Yaşı")),
            notes=rec.get("Notlar") or "", location=rec.get("Yer") or "", administrator=rec.get("Uygulayıcı") or "",
            measures=measures, methods=_methods(p, athlete.id, rec["Test"], measures), source="session", created_by=user_id))
        db.flush()  # created_at satır başına ilerler: sıra korunur
    return session
