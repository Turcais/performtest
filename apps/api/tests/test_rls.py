"""
Satır düzeyi güvenlik (göç 0002): kulüp yalıtımı veritabanında, uygulama kodundan bağımsız olarak.

Bu testler API'nin kullandığı rolle (`performetre_app`) doğrudan SQL çalıştırır; yani bir uç noktada
kulüp süzgeci unutulsa bile ne olacağını sınar. Veri sahip rolle, sistem bağlamında kurulur.
"""
from __future__ import annotations

import uuid
from datetime import date

import pytest
from sqlalchemy import create_engine, func, select, text, update
from sqlalchemy.exc import DBAPIError

from performetre_api.db import RlsContext, database_role_problems, get_engine, new_session, set_rls_context
from performetre_api.models import (
    Athlete,
    ChangeLogEntry,
    Guardianship,
    InterestSurvey,
    Study,
    TestResult,
    TestSession,
)

from .conftest import TEST_DB, make_club, make_user, owner_session


@pytest.fixture
def world():
    """İki kulüp; A'da iki sporcu (biri velili), B'de bir sporcu; her sporcuya bir sonuç."""
    a, b = make_club("kulup-a", "Kulüp A"), make_club("kulup-b", "Kulüp B")
    parent = make_user("veli@example.org")
    db = owner_session()
    try:
        ela = Athlete(club_id=a.id, first_name="Ela", last_name="Demo", sex="female", birth_date=date(2016, 3, 1))
        can = Athlete(club_id=a.id, first_name="Can", last_name="Demo", sex="male")
        ben = Athlete(club_id=b.id, first_name="Ben", last_name="Demo", sex="male")
        db.add_all([ela, can, ben])
        db.flush()
        s_a = TestSession(club_id=a.id, name="A · Ön Test", held_on=date(2026, 9, 15))
        s_a2 = TestSession(club_id=a.id, name="A · Yalnız Can", held_on=date(2026, 9, 20))
        s_b = TestSession(club_id=b.id, name="B · Ön Test", held_on=date(2026, 9, 15))
        db.add_all([s_a, s_a2, s_b, Study(club_id=a.id, name="Tez")])
        db.flush()
        for ath, sess in ((ela, s_a), (can, s_a), (can, s_a2), (ben, s_b)):
            db.add(TestResult(club_id=ath.club_id, athlete_id=ath.id, session_id=sess.id, test_name="Dikey Sıçrama",
                              measured_on=date(2026, 9, 15), measures={"En İyi Değer (cm)": 25}))
        db.add(Guardianship(club_id=a.id, user_id=parent.id, athlete_id=ela.id))
        db.add(InterestSurvey(club_id=a.id, athlete_id=ela.id, surveyed_on=date(2026, 9, 1), answers={"I-1": 3}))
        db.add(InterestSurvey(club_id=a.id, athlete_id=can.id, surveyed_on=date(2026, 9, 1), answers={"I-1": 2}))
        db.add(ChangeLogEntry(club_id=a.id, action="import", athlete_id=can.id, note="ilk yükleme"))
        db.commit()
        return {"a": a.id, "b": b.id, "ela": ela.id, "can": can.id, "ben": ben.id, "parent": parent.id,
                "s_a": s_a.id, "s_a2": s_a2.id, "s_b": s_b.id}
    finally:
        db.close()


def app_session(ctx: RlsContext | None):
    db = new_session()
    if ctx is not None:
        set_rls_context(db, ctx)
    return db


def names(db) -> set[str]:
    return set(db.scalars(select(Athlete.first_name)))


def count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def test_without_context_nothing_is_visible_or_writable(world):
    db = app_session(None)
    try:
        for model in (Athlete, Guardianship, Study, TestSession, TestResult, InterestSurvey, ChangeLogEntry):
            assert count(db, model) == 0, model.__tablename__
        with pytest.raises(DBAPIError, match="row-level security"):
            db.add(Athlete(club_id=world["a"], first_name="X", sex="male"))
            db.flush()
        db.rollback()
        # Görmediği satırı güncelleyemez/silemez (0 satır).
        assert db.execute(update(Athlete).values(first_name="Y")).rowcount == 0
        assert db.execute(text("DELETE FROM test_results")).rowcount == 0
    finally:
        db.rollback()
        db.close()


def test_staff_sees_and_writes_only_own_club(world):
    db = app_session(RlsContext(user_id=uuid.uuid4(), staff_club_ids=frozenset({world["a"]})))
    try:
        assert names(db) == {"Ela", "Can"}
        assert count(db, TestResult) == 3
        assert count(db, TestSession) == 2
        assert count(db, Study) == 1
        assert count(db, ChangeLogEntry) == 1
        # Kimliği bilinse bile B'nin sporcusu okunamaz ve değiştirilemez.
        assert db.get(Athlete, world["ben"]) is None
        assert db.execute(update(Athlete).where(Athlete.id == world["ben"]).values(first_name="Z")).rowcount == 0
        # Kendi kulübüne yazar; başka kulübe satır ekleyemez, kendi satırını başka kulübe taşıyamaz.
        db.add(Athlete(club_id=world["a"], first_name="Yeni", sex="female"))
        db.flush()
        with pytest.raises(DBAPIError, match="row-level security"):
            db.add(Athlete(club_id=world["b"], first_name="Sızma", sex="female"))
            db.flush()
        db.rollback()
        with pytest.raises(DBAPIError, match="row-level security"):
            db.execute(update(Study).values(club_id=world["b"]))
        db.rollback()
    finally:
        db.rollback()
        db.close()


def test_parent_sees_only_linked_athlete(world):
    db = app_session(RlsContext(user_id=world["parent"], parent_club_ids=frozenset({world["a"]})))
    try:
        assert names(db) == {"Ela"}
        rows = db.scalars(select(TestResult)).all()
        assert {r.athlete_id for r in rows} == {world["ela"]}
        assert count(db, InterestSurvey) == 1
        assert count(db, Guardianship) == 1
        # Yalnız çocuğunun ölçüldüğü oturum; çalışma tasarımı ve değişiklik kaydı personel içindir.
        assert set(db.scalars(select(TestSession.name))) == {"A · Ön Test"}
        assert count(db, Study) == 0
        assert count(db, ChangeLogEntry) == 0
        # Veli yazamaz.
        with pytest.raises(DBAPIError, match="row-level security"):
            db.add(TestResult(club_id=world["a"], athlete_id=world["ela"], test_name="X",
                              measured_on=date(2026, 9, 1), measures={}))
            db.flush()
        db.rollback()
        assert db.execute(update(TestResult).values(notes="x")).rowcount == 0
    finally:
        db.rollback()
        db.close()


def test_parent_link_in_other_club_role_does_not_leak(world):
    """Veli bağı A'da; kullanıcı B'de veli rolündeymiş gibi bağlam kurulsa da A'nın verisini görmez."""
    db = app_session(RlsContext(user_id=world["parent"], parent_club_ids=frozenset({world["b"]})))
    try:
        assert names(db) == set()
        assert count(db, TestResult) == 0
    finally:
        db.close()


def test_superadmin_sees_all_clubs(world):
    db = app_session(RlsContext(user_id=uuid.uuid4(), superadmin=True))
    try:
        assert names(db) == {"Ela", "Can", "Ben"}
        assert count(db, TestResult) == 4
    finally:
        db.close()


def test_context_is_transaction_local_and_does_not_leak_through_pool(world):
    """Bağlam işlem sonunda düşer: havuzdan aynı bağlantıyı alan bağlamsız oturum hiçbir şey görmez."""
    engine = get_engine()
    with engine.connect() as con:
        with con.begin():
            con.execute(text("SELECT set_config('app.superadmin', 'on', true)"))
            assert con.execute(text("SELECT count(*) FROM athletes")).scalar() == 3
        with con.begin():
            assert con.execute(text("SELECT count(*) FROM athletes")).scalar() == 0
    db = app_session(RlsContext.system())
    db.scalar(select(func.count()).select_from(Athlete))
    db.commit()
    db.close()
    db2 = app_session(None)
    try:
        assert count(db2, Athlete) == 0
    finally:
        db2.close()


def test_context_reapplied_after_commit(world):
    db = app_session(RlsContext(staff_club_ids=frozenset({world["a"]})))
    try:
        assert names(db) == {"Ela", "Can"}
        db.commit()
        assert names(db) == {"Ela", "Can"}  # yeni işlem, bağlam yeniden yazıldı
    finally:
        db.close()


def test_composite_keys_block_cross_club_references(world):
    """Sistem bağlamında bile: A'nın sonucu B'nin sporcusuna/oturumuna bağlanamaz."""
    db = owner_session()
    try:
        with pytest.raises(DBAPIError, match="fk_test_results_athlete_club"):
            db.add(TestResult(club_id=world["a"], athlete_id=world["ben"], test_name="X",
                              measured_on=date(2026, 9, 1), measures={}))
            db.flush()
        db.rollback()
        with pytest.raises(DBAPIError, match="fk_test_results_session_club"):
            db.add(TestResult(club_id=world["a"], athlete_id=world["ela"], session_id=world["s_b"], test_name="X",
                              measured_on=date(2026, 9, 1), measures={}))
            db.flush()
        db.rollback()
        with pytest.raises(DBAPIError, match="fk_guardianships_athlete_club"):
            db.add(Guardianship(club_id=world["a"], user_id=world["parent"], athlete_id=world["ben"]))
            db.flush()
        db.rollback()
    finally:
        db.close()


def test_change_log_is_append_only_but_survives_athlete_deletion(world):
    staff = app_session(RlsContext(staff_club_ids=frozenset({world["a"]})))
    try:
        for sql in ("UPDATE change_log SET note = 'x'", "DELETE FROM change_log"):
            with pytest.raises(DBAPIError, match="permission denied"):
                staff.execute(text(sql))
            staff.rollback()
    finally:
        staff.close()

    db = owner_session()
    try:
        # 1. katman: UPDATE/DELETE politikası yok → RLS satırları gizler, hiçbir satır değişmez.
        assert db.execute(text("UPDATE change_log SET note = 'x'")).rowcount == 0
        assert db.execute(text("DELETE FROM change_log")).rowcount == 0
        db.rollback()
        # 2. katman: RLS bir şekilde kapansa bile tetikleyici reddeder (ALTER işlemle birlikte geri alınır).
        for sql in ("UPDATE change_log SET note = 'x'", "DELETE FROM change_log",
                    "UPDATE change_log SET athlete_id = gen_random_uuid()"):
            db.execute(text("ALTER TABLE change_log NO FORCE ROW LEVEL SECURITY"))
            with pytest.raises(DBAPIError, match="append-only"):
                db.execute(text(sql))
            db.rollback()
        # Bağlı sporcu silinince (ileride KVKK silme) kayıt kalır, bağlantı boşalır.
        db.execute(text("DELETE FROM interest_surveys WHERE athlete_id = :a"), {"a": world["can"]})
        db.execute(text("DELETE FROM test_results WHERE athlete_id = :a"), {"a": world["can"]})
        db.execute(text("DELETE FROM athletes WHERE id = :a"), {"a": world["can"]})
        db.commit()
        entry = db.scalars(select(ChangeLogEntry)).one()
        assert entry.athlete_id is None and entry.note == "ilk yükleme"
    finally:
        db.close()


def test_app_role_cannot_bypass_or_disable_rls():
    app_engine = get_engine()
    with app_engine.connect() as con:
        assert database_role_problems(con) == []
        con.rollback()
        for sql in ("ALTER TABLE athletes DISABLE ROW LEVEL SECURITY", "SET row_security = off; SELECT * FROM athletes",
                    "TRUNCATE athletes CASCADE"):
            with pytest.raises(DBAPIError):
                with con.begin():
                    con.execute(text(sql))


def test_owner_role_is_flagged_by_startup_check():
    owner = create_engine(TEST_DB)
    try:
        with owner.connect() as con:
            assert any("sahibi" in p for p in database_role_problems(con))
    finally:
        owner.dispose()
