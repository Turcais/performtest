"""Faz 4b: KVKK dökümü ve anonimleştirme, saklama süresi, birleştirme, kulüp değiştirme, denetim kaydı CSV'si."""
from __future__ import annotations

import io
import json
import uuid
import zipfile
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from performetre_api.db import RlsContext, new_session, set_rls_context
from performetre_api.engine import service
from performetre_api.models import (
    Athlete, ChangeLogEntry, Guardianship, InterestSurvey, Invitation, SessionDraft, Study, TestResult, TestSession,
)

from .conftest import _owner_engine, audit_actions, login, make_club, make_user, owner_session

T = "Dikey Sıçrama"
NAME = "Zelihan Gizlioğlu"  # başka yerde geçmeyecek bir ad


@pytest.fixture
def w(app):
    a, b = make_club("a", "A Kulübü"), make_club("b", "B Kulübü")
    parent = make_user("veli@example.org", memberships=[(a, "parent")])
    make_user("yon@example.org", memberships=[(a, "club_admin")])
    make_user("coach@example.org", memberships=[(a, "coach")])
    make_user("yonb@example.org", memberships=[(b, "club_admin")])
    make_user("root@example.org", superadmin=True)
    db = owner_session()
    kid = Athlete(club_id=a.id, first_name="Zelihan", last_name="Gizlioğlu", sex="female", birth_date=date(2015, 6, 10),
                  profile_age=9, legacy_name=NAME, group_name="4-B", extra={"Telefon": "0555-tel-0101"}, weight_kg=30,
                  weekly_training="Haftada 1-5 saat")
    other = Athlete(club_id=a.id, first_name="Öteki", last_name="Çocuk", sex="female", birth_date=date(2015, 1, 1), weight_kg=30)
    db.add_all([kid, other])
    db.flush()
    s = TestSession(club_id=a.id, name="Ön Test", held_on=date(2026, 1, 5))
    st = Study(club_id=a.id, name="Tez", design={"gruplar": {"Deney": [NAME, "Öteki Çocuk"]}})
    db.add_all([s, st])
    db.flush()
    r1 = TestResult(club_id=a.id, athlete_id=kid.id, session_id=s.id, test_name=T, measured_on=date(2026, 1, 5),
                    measures={"Deneme 1 (cm)": 20, "En İyi Değer (cm)": 20}, notes="Zelihan yorgundu")
    r2 = TestResult(club_id=a.id, athlete_id=kid.id, test_name=T, measured_on=date(2026, 7, 1), age_at_test=11,
                    measures={"Deneme 1 (cm)": 22, "En İyi Değer (cm)": 22})
    db.add_all([r1, r2, InterestSurvey(club_id=a.id, athlete_id=kid.id, surveyed_on=date(2026, 1, 5), answers={"m1": 3}),
                Guardianship(club_id=a.id, user_id=parent.id, athlete_id=kid.id)])
    db.flush()
    db.add_all([
        ChangeLogEntry(club_id=a.id, action="move", result_id=r1.id, athlete_id=other.id, field="Sporcu", note="Zelihan'ındı",
                       old_value={"id": str(other.id), "name": "Öteki Çocuk"}, new_value={"id": str(kid.id), "name": NAME}),
        ChangeLogEntry(club_id=a.id, action="move", result_id=r2.id, athlete_id=kid.id, field="Sporcu", old_value=NAME, new_value="x"),
        SessionDraft(club_id=a.id, status="submitted", submitted_session_id=s.id, submitted_at=text("now()"),
                     payload={"athletes": [str(kid.id)], "notes": {str(kid.id): {T: {"tags": [], "text": NAME}}}})])
    db.commit()
    db.close()

    def client(email):
        return login(TestClient(app, base_url="http://testserver"), email)

    return {"a": a, "b": b, "kid": kid.id, "other": other.id, "r1": r1.id, "s": s.id, "parent": parent, "client": client}


def _dump() -> str:
    """Veritabanının tamamı metin olarak: ad hiçbir yerde kalmamalı."""
    out = []
    db = owner_session()
    for (t,) in db.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public'")).all():
        out += [f"{t}: {r[0]}" for r in db.execute(text(f"SELECT to_jsonb(x)::text FROM {t} x"))]
    db.close()
    return "\n".join(out)


def _draft(w, *ids):
    db = owner_session()
    db.add(SessionDraft(club_id=w["a"].id, payload={"athletes": [str(i) for i in ids]}))
    db.commit()
    db.close()


def test_only_club_admin_of_that_club(w):
    paths = [("get", "impact", None), ("get", "personal-data", None), ("post", "anonymize", {"confirm": NAME}),
             ("post", "merge", {"source_id": str(w["other"])}), ("post", "transfer", {"club_id": str(w["b"].id)})]
    for email, expected in (("coach@example.org", 403), ("veli@example.org", 403), ("yonb@example.org", 404)):
        c = w["client"](email)
        for method, path, body in paths:
            r = c.request(method, f"/api/v1/athletes/{w['kid']}/{path}", json=body)
            assert r.status_code == (403 if path == "transfer" else 404 if (email[:4], method) == ("veli", "post") else expected), (email, path, r.text)
        assert c.get(f"/api/v1/clubs/{w['a'].id}/retention").status_code == 403
    # Kulüp yöneticisi başka kulübe taşıyamaz.
    r = w["client"]("yon@example.org").post(f"/api/v1/athletes/{w['kid']}/transfer", json={"club_id": str(w["b"].id)})
    assert r.status_code == 403


def test_personal_data_export(w):
    r = w["client"]("yon@example.org").get(f"/api/v1/athletes/{w['kid']}/personal-data")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    data = json.loads(z.read("veriler.json"))
    assert data["athlete"]["birth_date"] == "2015-06-10" and data["athlete"]["extra"] == {"Telefon": "0555-tel-0101"}
    assert len(data["results"]) == 2 and data["interest_surveys"][0]["answers"] == {"m1": 3}
    assert z.read("veriler.xlsx")[:2] == b"PK"
    assert "Öteki" not in json.dumps(data, ensure_ascii=False)  # başka çocuğun adı çıkmaz
    assert "athletes.personal_data_export" in audit_actions()


def test_anonymize_erases_identity_everywhere_and_keeps_measurements(w):
    c = w["client"]("yon@example.org")
    url = f"/api/v1/athletes/{w['kid']}/anonymize"
    c.post(f"/api/v1/clubs/{w['a'].id}/invitations", json={"email": "v2@example.org", "role": "parent", "athlete_ids": [str(w["kid"])]})
    assert c.post(url, json={"confirm": "Yanlış Ad"}).json()["error"]["code"] == "privacy.confirm_mismatch"
    r = c.post(url, json={"confirm": NAME})
    assert r.status_code == 200, r.text
    assert r.json()["results"] == 2 and r.json()["ambiguous_studies"] == 0
    dump = _dump()
    for secret in ("Zelihan", "Gizlioğlu", "2015-06-10", "4-B", "0555-tel-0101"):
        assert secret not in dump, [x for x in dump.splitlines() if secret in x]
    assert "Öteki Çocuk" in dump
    db = owner_session()
    kid = db.get(Athlete, w["kid"])
    assert kid.anonymized_at and kid.archived_at and kid.sex == "female"
    rows = list(db.scalars(select(TestResult).where(TestResult.athlete_id == kid.id).order_by(TestResult.measured_on)))
    assert [r.measures["En İyi Değer (cm)"] for r in rows] == [20, 22]
    assert [r.age_at_test for r in rows] == [Decimal(10), Decimal(11)]  # boş olan doğum tarihinden dolduruldu
    assert db.scalar(select(Guardianship)) is None
    assert db.scalar(select(Invitation)).revoked_at is not None
    assert len(service.load_club_data(db, w["a"].id).test) == 2  # grup hesaplarında kalır
    db.close()
    # Bir daha dokunulamaz.
    assert c.post(url, json={"confirm": NAME}).json()["error"]["code"] == "athletes.anonymized"
    assert c.post(f"/api/v1/athletes/{w['kid']}/unarchive").json()["error"]["code"] == "athletes.anonymized"
    assert w["client"]("veli@example.org").get(f"/api/v1/athletes/{w['kid']}").status_code == 404


def test_open_draft_blocks_and_ambiguous_study_is_reported(w):
    c = w["client"]("yon@example.org")
    _draft(w, w["kid"])
    r = c.post(f"/api/v1/athletes/{w['kid']}/anonymize", json={"confirm": NAME})
    assert r.status_code == 409 and r.json()["error"]["code"] == "privacy.in_open_draft"
    db = owner_session()
    db.execute(text("DELETE FROM session_drafts WHERE status='open'"))
    db.add(Athlete(club_id=w["a"].id, first_name="Zelihan", last_name="Gizlioğlu", sex="female"))
    db.commit()
    db.close()
    assert c.post(f"/api/v1/athletes/{w['kid']}/anonymize", json={"confirm": NAME}).json()["ambiguous_studies"] == 1


def test_append_only_logs_stay_closed_to_app_role(w):
    """İşlev yalnız anonim kişi için çalışır; GUC açılsa da uygulama rolü günlükleri değiştiremez."""
    for sql in ("SELECT privacy_scrub_change_log(:i, ARRAY['x'], 'y')", "SELECT privacy_scrub_audit(:i, 'x', 'y')",
                "UPDATE change_log SET note = 'x' WHERE athlete_id = :i", "UPDATE audit_events SET actor_email = 'x' WHERE actor_user_id = :i"):
        db = new_session()
        set_rls_context(db, RlsContext.system())
        db.execute(text("SELECT set_config('app.privacy_scrub', 'on', true)"))
        with pytest.raises(DBAPIError):
            db.execute(text(sql), {"i": w["kid"]})
        db.close()
    w["client"]("root@example.org")  # en az bir denetim satırı olsun
    with _owner_engine.connect() as con, pytest.raises(DBAPIError):  # tablo sahibi de doğrudan değiştiremez
        con.execute(text("SET app.superadmin = 'on'"))
        con.execute(text("UPDATE audit_events SET actor_email = 'x'"))


def test_merge_moves_everything_and_anonymize_later_removes_old_name(w):
    db = owner_session()
    twin = Athlete(club_id=w["a"].id, first_name="Zelihan", last_name="Gizlioglu", sex="female", birth_date=date(2015, 6, 10),
                   weekly_training="Bilinmiyor")
    db.add(twin)
    db.flush()
    db.add(TestResult(club_id=w["a"].id, athlete_id=twin.id, session_id=w["s"], test_name=T, measured_on=date(2026, 1, 5),
                      measures={"Deneme 1 (cm)": 21, "En İyi Değer (cm)": 21}))
    db.add(TestResult(club_id=w["a"].id, athlete_id=twin.id, test_name=T, measured_on=date(2026, 2, 5),
                      measures={"Deneme 1 (cm)": 1}, deleted_at=text("now()")))
    db.commit()
    c = w["client"]("yon@example.org")
    url, body = f"/api/v1/athletes/{twin.id}/merge", {"source_id": str(w["kid"])}
    before = _dump()
    p = c.post(url + "/preview", json=body)
    assert p.status_code == 200, p.text
    assert p.json()["results"] == 2 and p.json()["duplicates"] == 1 and "group_name" in p.json()["filled_fields"]
    strip = lambda d: [x for x in d.splitlines() if not x.startswith("auth_sessions")]  # noqa: E731
    assert strip(_dump()) == strip(before)  # önizleme yazmaz
    assert c.post(url, json=body).status_code == 200
    db.expire_all()
    db.rollback()
    assert db.get(Athlete, w["kid"]) is None
    assert len(list(db.scalars(select(TestResult).where(TestResult.athlete_id == twin.id)))) == 4
    assert db.scalar(select(Guardianship.athlete_id)) == twin.id
    assert db.scalar(select(InterestSurvey.athlete_id)) == twin.id
    assert db.get(Athlete, twin.id).group_name == "4-B"
    assert db.get(Athlete, twin.id).weekly_training == "Haftada 1-5 saat"
    db.close()
    assert c.post(f"/api/v1/athletes/{twin.id}/anonymize", json={"confirm": "Zelihan Gizlioglu"}).status_code == 200
    assert "Zelihan" not in _dump()


def test_merge_conflicts(w):
    c = w["client"]("yon@example.org")
    url = f"/api/v1/athletes/{w['kid']}/merge"
    assert c.post(url, json={"source_id": str(w["other"])}).json()["error"]["code"] == "privacy.merge_birth_conflict"
    assert c.post(url, json={"source_id": str(w["kid"])}).status_code == 422
    db = owner_session()
    db.get(Athlete, w["other"]).sex = "male"
    db.commit()
    db.close()
    r = c.post(url, json={"source_id": str(w["other"]), "confirm_birth_date": True})
    assert r.json()["error"]["code"] == "privacy.merge_sex_conflict"


def test_transfer_moves_results_and_leaves_no_access_behind(w):
    db = owner_session()
    db.add(TestSession(club_id=w["b"].id, name="ön test", held_on=date(2025, 3, 3)))  # aynı ad, başka gün
    db.commit()
    root = w["client"]("root@example.org")
    r = root.post(f"/api/v1/athletes/{w['kid']}/transfer", json={"club_id": str(w["b"].id)})
    assert r.status_code == 200, r.text
    assert {k: r.json()[k] for k in ("results", "sessions", "guardians_removed")} == {"results": 2, "sessions": 1, "guardians_removed": 1}
    db.rollback()
    names = list(db.scalars(select(TestSession.name).where(TestSession.club_id == w["b"].id).order_by(TestSession.name)))
    assert sorted(names) == ["ön test", "Ön Test (A Kulübü)"] or set(names) == {"ön test", "Ön Test (A Kulübü)"}
    assert {x.club_id for x in db.scalars(select(TestResult))} == {w["b"].id}
    db.close()
    assert w["client"]("yon@example.org").get(f"/api/v1/athletes/{w['kid']}").status_code == 404
    b = w["client"]("yonb@example.org")
    assert len(b.get(f"/api/v1/athletes/{w['kid']}/results").json()) == 2
    # Yeni kulüpte anonimleştirme eski kulüpteki izi de siler.
    assert b.post(f"/api/v1/athletes/{w['kid']}/anonymize", json={"confirm": NAME}).status_code == 200
    assert "Zelihan" not in _dump()


def test_retention_lists_only_overdue(w):
    db = owner_session()
    old = Athlete(club_id=w["a"].id, first_name="Eski", last_name="Kayıt", sex="male")
    db.add(old)
    db.flush()
    db.add(TestResult(club_id=w["a"].id, athlete_id=old.id, test_name=T, measured_on=date(2015, 1, 1), measures={"x": 1}))
    db.commit()
    db.close()
    c, url = w["client"]("yon@example.org"), f"/api/v1/clubs/{w['a'].id}/retention"
    assert c.get(url).json() == {"retention_years": None, "due": []}
    assert c.put(url, json={"retention_years": 0}).status_code == 422
    r = c.put(url, json={"retention_years": 5}).json()
    assert [(x["athlete"]["last_name"], x["last_activity"]) for x in r["due"]] == [("Kayıt", "2015-01-01")]
    assert "club.retention_update" in audit_actions()


def test_anonymize_user(w):
    root = w["client"]("root@example.org")
    uid = str(w["parent"].id)
    w["client"]("veli@example.org")
    root.patch(f"/api/v1/admin/users/{uid}", json={"full_name": "Hülya Velioğlu"})
    root.patch(f"/api/v1/admin/users/{uid}", json={"full_name": "Hülya Velioğlu2"})
    assert root.post(f"/api/v1/admin/users/{uid}/anonymize", json={"confirm": "x"}).status_code == 422
    r = root.post(f"/api/v1/admin/users/{uid}/anonymize", json={"confirm": "Veli@example.org"})
    assert r.status_code == 200, r.text
    assert r.json()["anonymized_at"] and not r.json()["is_active"] and r.json()["memberships"] == []
    dump = _dump()
    assert "veli@example.org" not in dump and "Velioğlu" not in dump
    assert audit_actions().count("auth.login") >= 2  # olaylar duruyor
    assert root.patch(f"/api/v1/admin/users/{uid}", json={"is_active": True}).json()["error"]["code"] == "admin.user_anonymized"
    me = root.get("/api/v1/auth/me").json()
    own = me.get("user", me)["id"]
    assert root.post(f"/api/v1/admin/users/{own}/anonymize", json={"confirm": "root@example.org"}).status_code == 409


def test_audit_export_csv(w, app):
    TestClient(app, base_url="http://testserver").post("/api/v1/auth/login", json={"email": "root@example.org", "password": "yanlış-parola"},
                                                       headers={"User-Agent": "=HYPERLINK(1)"})
    root = w["client"]("root@example.org")
    r = root.get("/api/v1/admin/audit/export", params={"action": "auth.", "date_from": "2020-01-01"})
    assert r.status_code == 200 and r.text.startswith("\ufeffid;occurred_at")
    assert "'=HYPERLINK(1)" in r.text and ";=HYPERLINK" not in r.text
    assert root.get("/api/v1/admin/audit/export", params={"date_to": "2020-01-01"}).text.count("\r\n") == 1
    assert "admin.audit_export" in audit_actions()
    assert w["client"]("yon@example.org").get("/api/v1/admin/audit/export").status_code == 403
    assert root.get("/api/v1/admin/audit", params={"date_to": "2020-01-01"}).json()["items"] == []
    assert uuid.UUID(root.get("/api/v1/admin/audit").json()["items"][0]["actor_user_id"])
