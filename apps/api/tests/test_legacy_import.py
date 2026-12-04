"""Eski veri içe aktarma (xlsx klasörü, eski SQLite): gidiş-dönüş, kuru çalıştırma, reddetme kuralları."""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import func, select

from performetre_api.cli import run_import
from performetre_api.legacy.plan import clean, is_blank
from performetre_api.legacy.sqlite_source import read_sqlite
from performetre_api.legacy.xlsx_source import DELETED_COLUMN, META_COLUMNS, STUDIES_KEY, read_folder
from performetre_api.models import (
    Athlete,
    AuditEvent,
    ChangeLogEntry,
    Club,
    InterestSurvey,
    Study,
    TestResult,
    TestSession,
)

from .conftest import owner_session

REPO = Path(__file__).resolve().parents[3]
SEED = REPO / "tohum_veri"


def _count(db, model, **where) -> int:
    stmt = select(func.count()).select_from(model)
    for k, v in where.items():
        stmt = stmt.where(getattr(model, k) == v)
    return db.scalar(stmt)


def test_column_contract_matches_engine():
    """İçe aktarmanın meta sütun listesi motorunkiyle aynı (biri değişirse bu test düşer)."""
    sys.path.insert(0, str(REPO))
    try:
        from olcut.katalog_islemleri import CALISMA_ANAHTAR, SILINDI_KOLON
        from olcut.norm import META_KOLONLAR
    finally:
        sys.path.remove(str(REPO))
    assert tuple(META_KOLONLAR) == META_COLUMNS
    assert SILINDI_KOLON == DELETED_COLUMN
    assert CALISMA_ANAHTAR == STUDIES_KEY


def test_dry_run_writes_nothing():
    assert run_import([read_folder(SEED, "demo-genel")], apply=False, club_name="Demo Genel") == 0
    db = owner_session()
    try:
        assert _count(db, Club) == 0 and _count(db, Athlete) == 0 and _count(db, TestResult) == 0
    finally:
        db.close()


def test_round_trip_every_value_survives():
    assert run_import([read_folder(SEED, "demo-genel")], apply=True, club_name="Demo Genel") == 0
    src = pd.read_excel(SEED / "test_sonuclari.xlsx")
    sp = pd.read_excel(SEED / "sporcular.xlsx")
    db = owner_session()
    try:
        club = db.scalars(select(Club).where(Club.code == "demo-genel")).one()
        assert _count(db, Athlete, club_id=club.id) == len(sp) == 17
        assert _count(db, TestResult, club_id=club.id) == len(src) == 402
        assert _count(db, TestSession, club_id=club.id) == 2
        assert _count(db, InterestSurvey, club_id=club.id) == 11
        names = {a.id: a.legacy_name for a in db.scalars(select(Athlete))}
        results = {r.source_row: r for r in db.scalars(select(TestResult))}
        for i, row in enumerate(src.to_dict("records")):
            r = results[i + 2]
            assert names[r.athlete_id] == row["Sporcu"]
            assert r.test_name == row["Test"]
            assert r.measured_on.strftime("%d.%m.%Y") == row["Tarih"]
            expected = {k: clean(v) for k, v in row.items() if k not in META_COLUMNS and not is_blank(v)}
            assert r.measures == expected, f"satır {i + 2}"
            assert float(r.age_at_test) == float(row["Test Yaşı"])
        elif_ = db.scalars(select(Athlete).where(Athlete.legacy_name == "Elif Demo")).one()
        assert (elif_.sex, elif_.birth_date, float(elif_.height_cm)) == ("female", date(2016, 3, 14), 138.0)
        sessions = {s.name: s for s in db.scalars(select(TestSession))}
        assert sessions["Demo · Ön Test"].held_on == date(2026, 9, 15)
        assert sessions["Demo · Ön Test"].location == "Demo Salon"
        audit = db.scalars(select(AuditEvent).where(AuditEvent.action == "legacy.import")).one()
        assert audit.details["counts"]["results"] == 402
        assert db.scalars(select(ChangeLogEntry.action)).all() == ["import"]
    finally:
        db.close()


def test_second_import_into_same_club_is_refused():
    assert run_import([read_folder(SEED, "demo-genel")], apply=True, club_name="Demo Genel") == 0
    assert run_import([read_folder(SEED, "demo-genel")], apply=True) == 1
    db = owner_session()
    try:
        assert _count(db, Athlete) == 17
    finally:
        db.close()


def test_club_json_metadata_is_used():
    assert run_import([read_folder(SEED / "kulupler" / "demo-kulup-a", "demo-kulup-a")], apply=True) == 0
    db = owner_session()
    try:
        club = db.scalars(select(Club)).one()
        assert (club.name, club.city, club.comparison_consent) == ("Demo Kulüp A", "Ankara", True)
    finally:
        db.close()


def _write_folder(tmp: Path, athletes: list[dict], results: list[dict], **extra) -> Path:
    pd.DataFrame(athletes).to_excel(tmp / "sporcular.xlsx", index=False)
    pd.DataFrame(results).to_excel(tmp / "test_sonuclari.xlsx", index=False)
    if "changes" in extra:
        pd.DataFrame(extra["changes"]).to_excel(tmp / "degisiklik_kaydi.xlsx", index=False)
    if "settings" in extra:
        (tmp / "ayarlar.json").write_text(json.dumps(extra["settings"]), encoding="utf-8")
    return tmp


ATH = {"Ad": "Ela", "Soyad": "Demo", "Yaş": 10, "Cinsiyet": "Kadın", "Doğum Tarihi": "01.03.2016"}
RES = {"Sporcu": "Ela Demo", "Test": "Dikey Sıçrama", "Tarih": "15.09.2026", "Test Yaşı": 10, "Oturum": "",
       "En İyi Değer (cm)": 24.5}


def test_bad_source_is_reported_and_nothing_is_written(tmp_path):
    athletes = [ATH, dict(ATH), {"Ad": "Can", "Soyad": "Demo", "Cinsiyet": "?"}, {"Ad": "Boy", "Soyad": "X",
                                                                                 "Cinsiyet": "Erkek", "Boy (cm)": 1800}]
    results = [RES, dict(RES, Sporcu="Hayalet Demo"), dict(RES, Tarih="31.02.2026")]
    plan = read_folder(_write_folder(tmp_path, athletes, results), "kulup-x")
    text = "\n".join(plan.report.errors)
    assert "Aynı sporcu iki kez" in text
    assert "cinsiyet tanınmadı" in text
    assert "Boy (cm)" in text or "boy 1800" in text
    assert "Hayalet Demo" in text
    assert "tarih çözülemedi" in text
    assert run_import([plan], apply=True, club_name="X") == 1
    db = owner_session()
    try:
        assert _count(db, Club) == 0 and _count(db, Athlete) == 0
    finally:
        db.close()


def test_deleted_rows_change_log_and_study_links(tmp_path):
    results = [
        dict(RES, Oturum="Tez · Ön", **{"Oturum Adı": "Tez ön ölçüm"}),
        dict(RES, Oturum="Tez · Ön", **{DELETED_COLUMN: "16.09.2026 10:00:00"}),
        dict(RES, Oturum="OT-20261001-101500", Tarih="01.10.2026"),
    ]
    changes = [{"Zaman": "16.09.2026 10:00:00", "İşlem": "Silme", "Satır": 3, "Sporcu": "Ela Demo",
                "Test": "Dikey Sıçrama", "Tarih": "15.09.2026", "Oturum": "Tez · Ön", "Alan": "Silindi",
                "Eski değer": "", "Yeni değer": "16.09.2026 10:00:00", "Açıklama": "yanlış giriş"}]
    settings = {STUDIES_KEY: {"Tez": {"testler": ["Dikey Sıçrama"], "gruplar": ["D"], "zamanlar": ["Ön", "Son"]}}}
    folder = _write_folder(tmp_path, [ATH], results, changes=changes, settings=settings)
    assert run_import([read_folder(folder, "kulup-x")], apply=True, club_name="X") == 0
    db = owner_session()
    try:
        study = db.scalars(select(Study)).one()
        sessions = {s.name: s for s in db.scalars(select(TestSession))}
        assert set(sessions) == {"Tez ön ölçüm", "OT-20261001-101500"}
        assert sessions["Tez ön ölçüm"].study_id == study.id
        assert sessions["OT-20261001-101500"].study_id is None
        deleted = db.scalars(select(TestResult).where(TestResult.deleted_at.is_not(None))).one()
        assert deleted.source_row == 3
        assert deleted.deleted_at.isoformat() == "2026-09-16T07:00:00+00:00"  # İstanbul 10:00 → UTC
        entry = db.scalars(select(ChangeLogEntry).where(ChangeLogEntry.action == "delete")).one()
        assert entry.result_id == deleted.id and entry.note == "yanlış giriş"
        assert entry.athlete_id == deleted.athlete_id
    finally:
        db.close()


LEGACY_SQLITE_SCHEMA = """
CREATE TABLE kulupler (kod TEXT PRIMARY KEY, ad TEXT NOT NULL, sehir TEXT DEFAULT '', branslar_json TEXT DEFAULT '[]',
  iletisim TEXT DEFAULT '', sozlesme_baslangic TEXT DEFAULT '', sozlesme_bitis TEXT DEFAULT '',
  karsilastirma_onayi INTEGER DEFAULT 1, arsiv INTEGER DEFAULT 0, olusturma_zamani TEXT NOT NULL);
CREATE TABLE kullanicilar (id TEXT PRIMARY KEY, eposta TEXT UNIQUE NOT NULL, parola_hash TEXT NOT NULL,
  ad_soyad TEXT NOT NULL, rol TEXT NOT NULL, kulup_kodu TEXT, aktif INTEGER DEFAULT 1, son_giris TEXT,
  olusturma_zamani TEXT NOT NULL);
CREATE TABLE sporcular (id TEXT PRIMARY KEY, kulup_kodu TEXT NOT NULL, ad TEXT NOT NULL, soyad TEXT NOT NULL,
  tam_ad TEXT NOT NULL, yas REAL, dogum_tarihi TEXT DEFAULT '', cinsiyet TEXT NOT NULL, spor_dali TEXT DEFAULT '',
  derece TEXT DEFAULT '', boy_cm REAL, kilo_kg REAL, haftalik_antrenman REAL, antrenman_bilgisi_tarihi TEXT DEFAULT '',
  grup_sinif TEXT DEFAULT '', kvkk_onayli INTEGER DEFAULT 1, kvkk_onay_tarihi TEXT, anonimlestirildi INTEGER DEFAULT 0,
  silindi_mi INTEGER DEFAULT 0, olusturma_zamani TEXT NOT NULL, UNIQUE(kulup_kodu, tam_ad));
CREATE TABLE test_sonuclari (id TEXT PRIMARY KEY, kulup_kodu TEXT NOT NULL, sporcu_id TEXT, sporcu_adi TEXT NOT NULL,
  kategori TEXT DEFAULT '', batarya TEXT DEFAULT '', brans TEXT DEFAULT '', test_adi TEXT NOT NULL, tarih TEXT NOT NULL,
  notlar TEXT DEFAULT '', test_yasi REAL, oturum TEXT DEFAULT '', yer TEXT DEFAULT '', uygulayici TEXT DEFAULT '',
  olcumler_json TEXT NOT NULL, silindi_mi INTEGER DEFAULT 0, olusturma_zamani TEXT NOT NULL);
CREATE TABLE ilgi_anketleri (id TEXT PRIMARY KEY, kulup_kodu TEXT NOT NULL, sporcu_adi TEXT NOT NULL,
  tarih TEXT NOT NULL, anket_turu TEXT DEFAULT '', yanitlar_json TEXT NOT NULL, olusturma_zamani TEXT NOT NULL);
"""


def test_sqlite_import(tmp_path):
    path = tmp_path / "olcut_yerli.db"
    con = sqlite3.connect(path)
    con.executescript(LEGACY_SQLITE_SCHEMA)
    t = "2026-01-01T00:00:00"
    con.execute("INSERT INTO kulupler VALUES ('arslan-sk','Arslan SK','Konya','[\"Futbol\"]','','','',1,0,?)", (t,))
    con.execute("INSERT INTO kullanicilar VALUES ('u1','a@x.org','eski-ozet','A','antrenor','arslan-sk',1,NULL,?)", (t,))
    con.executemany(
        "INSERT INTO sporcular (id,kulup_kodu,ad,soyad,tam_ad,yas,dogum_tarihi,cinsiyet,boy_cm,silindi_mi,olusturma_zamani)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        [("s1", "arslan-sk", "Ali", "Demo", "Ali Demo", 10, "2016-05-01", "Erkek", 140, 0, t),
         ("s2", "arslan-sk", "Gizli", "Demo", "Gizli Demo", 10, "", "Kadın", None, 1, t)])
    con.executemany(
        "INSERT INTO test_sonuclari (id,kulup_kodu,sporcu_id,sporcu_adi,test_adi,tarih,test_yasi,oturum,olcumler_json,"
        "silindi_mi,olusturma_zamani) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        [("r1", "arslan-sk", "s1", "Ali Demo", "Dikey Sıçrama", "15.09.2026", 10, "Ön", '{"En İyi Değer (cm)": 26.0}', 0, t),
         ("r2", "arslan-sk", None, "Ali Demo", "Dikey Sıçrama", "25.10.2026", 10, "Son", '{"En İyi Değer (cm)": 28}', 1, t),
         ("r3", "arslan-sk", "s2", "Gizli Demo", "Dikey Sıçrama", "15.09.2026", 10, "Ön", "{}", 0, t)])
    con.execute("INSERT INTO ilgi_anketleri VALUES ('i1','arslan-sk','Ali Demo','25.10.2026','v2','{\"I-TOP1\": 4}',?)", (t,))
    con.commit()
    con.close()

    plans, notes = read_sqlite(path)
    assert any("aktarılmaz" in n and "antrenor: 1" in n for n in notes)
    assert run_import(plans, apply=True, notes=notes) == 0
    db = owner_session()
    try:
        club = db.scalars(select(Club)).one()
        assert (club.code, club.name, club.comparison_consent) == ("arslan-sk", "Arslan SK", True)
        assert [a.legacy_name for a in db.scalars(select(Athlete))] == ["Ali Demo"]
        results = db.scalars(select(TestResult).order_by(TestResult.measured_on)).all()
        assert [r.measures for r in results] == [{"En İyi Değer (cm)": 26}, {"En İyi Değer (cm)": 28}]
        assert results[0].deleted_at is None and results[1].deleted_at is not None
        assert _count(db, InterestSurvey) == 1
        assert {s.name for s in db.scalars(select(TestSession))} == {"Ön", "Son"}
    finally:
        db.close()
