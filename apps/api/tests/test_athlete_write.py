"""Sporcu ekleme/düzenleme/arşiv ve toplu içe aktarma: yetki, eski form kuralları, uyarı onayı, dosya güvenliği."""
from __future__ import annotations

import base64
import io
import zipfile
from datetime import date

import openpyxl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from performetre_api.models import Athlete

from .conftest import audit_actions, login, make_club, make_user, owner_session

CHILD = {"first_name": "ali", "last_name": "demo", "sex": "male", "birth_date": "2016-03-12", "height_cm": 138,
         "weight_kg": 32, "sport": "Futbol", "level": "Amatör", "group_name": "U10",
         "weekly_training": "Haftada 1-5 saat"}


@pytest.fixture
def ctx(app):
    a = make_club("kulup-a", "Kulüp A")
    b = make_club("kulup-b", "Kulüp B")
    make_user("coach@example.org", memberships=[(a, "coach")])
    make_user("parent@example.org", memberships=[(a, "parent")])
    make_user("coachb@example.org", memberships=[(b, "coach")])

    def client_for(email: str) -> TestClient:
        return login(TestClient(app, base_url="http://testserver"), email)

    return a, b, client_for


def test_create_requires_staff_of_that_club(ctx, client):
    a, _, client_for = ctx
    url = f"/api/v1/clubs/{a.id}/athletes"
    assert client.post(url, json=CHILD).status_code in (401, 403)
    assert client_for("parent@example.org").post(url, json=CHILD).status_code == 403
    assert client_for("coachb@example.org").post(url, json=CHILD).status_code == 403
    assert "auth.denied" in audit_actions("denied")


def test_create_applies_legacy_form_rules(ctx):
    a, _, client_for = ctx
    coach = client_for("coach@example.org")
    url = f"/api/v1/clubs/{a.id}/athletes"
    r = coach.post(url, json={"sex": "male", "age": 3, "height_cm": 70})
    assert r.status_code == 422 and r.json()["error"]["code"] == "athletes.invalid"
    fields = {(f["field"], f["code"]) for f in r.json()["error"]["details"]["fields"]}
    assert {("first_name", "required"), ("last_name", "required"), ("age", "too_small"),
            ("height_cm", "too_small"), ("weight_kg", "required")} <= fields
    assert coach.post(url, json={**CHILD, "weekly_training": "her gün"}).json()["error"]["details"]["fields"] == [
        {"field": "weekly_training", "code": "invalid"}]
    assert coach.post(url, json={**CHILD, "birth_date": "2999-01-01"}).status_code == 422
    assert coach.post(url, json={**CHILD, "is_superadmin": True}).status_code == 422  # toplu atama

    r = coach.post(url, json=CHILD)
    assert r.status_code == 201, r.text
    body = r.json()
    assert (body["first_name"], body["last_name"]) == ("Ali", "Demo")
    assert body["profile_age"] == 10 or body["profile_age"] == 9  # doğum tarihinden (bugüne göre)
    assert body["training_info_date"] == date.today().isoformat()
    assert "athletes.create" in audit_actions()


def test_warnings_need_confirmation(ctx):
    a, _, client_for = ctx
    coach = client_for("coach@example.org")
    url = f"/api/v1/clubs/{a.id}/athletes"
    odd = {**CHILD, "height_cm": 190, "weight_kg": 90}
    r = coach.post(url, json=odd)
    assert r.status_code == 409 and r.json()["error"]["code"] == "athletes.confirm_warnings"
    kinds = {w["kind"] for w in r.json()["error"]["details"]["warnings"]}
    assert kinds == {"profile_norm"}
    w = r.json()["error"]["details"]["warnings"][0]
    assert w["field"] in ("height_cm", "weight_kg") and w["low"] < w["high"] and "olağandışı" in w["text_tr"]
    check = coach.post(f"/api/v1/clubs/{a.id}/athletes/check", json={**odd, "age": 5}).json()
    assert "age_birth_mismatch" in {w["kind"] for w in check["warnings"]} and check["errors"] == []
    assert coach.post(url, json={**odd, "confirm_warnings": True}).status_code == 201
    # Aynı ad soyad: uyarı (eski sistemde ad anahtardı)
    r = coach.post(url, json={**CHILD, "first_name": "ALİ", "last_name": "Demo"})
    assert r.status_code == 409 and "duplicate_name" in {w["kind"] for w in r.json()["error"]["details"]["warnings"]}


def test_update_archive_and_isolation(ctx):
    a, _, client_for = ctx
    coach = client_for("coach@example.org")
    aid = coach.post(f"/api/v1/clubs/{a.id}/athletes", json=CHILD).json()["id"]
    r = coach.put(f"/api/v1/athletes/{aid}", json={**CHILD, "group_name": "U11", "weight_kg": 33.5})
    assert r.status_code == 200 and r.json()["group_name"] == "U11" and r.json()["weight_kg"] == 33.5
    db = owner_session()
    try:
        from performetre_api.models import AuditEvent
        ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "athletes.update")).one()
        assert ev.details["fields"] == ["group_name", "weight_kg"]  # değer değil, alan adı
    finally:
        db.close()
    assert client_for("parent@example.org").put(f"/api/v1/athletes/{aid}", json=CHILD).status_code == 404
    assert client_for("coachb@example.org").put(f"/api/v1/athletes/{aid}", json=CHILD).status_code == 404
    assert client_for("coachb@example.org").post(f"/api/v1/athletes/{aid}/archive").status_code == 404

    assert coach.post(f"/api/v1/athletes/{aid}/archive").json()["archived_at"]
    assert coach.get(f"/api/v1/clubs/{a.id}/athletes").json()["total"] == 0
    assert coach.get(f"/api/v1/clubs/{a.id}/athletes", params={"include_archived": True}).json()["total"] == 1
    assert coach.post(f"/api/v1/athletes/{aid}/unarchive").json()["archived_at"] is None
    # Yeni sporcu motorla değerlendirilebilir (köprü API ile eklenen kaydı da okur).
    r = coach.post(f"/api/v1/athletes/{aid}/evaluate", json={"test_name": "20m Sürat (TSYT)", "measured_on": "2026-10-01",
                                                            "values": {"Süre (sn)": 4.5}})
    assert r.status_code == 200 and r.json()["age_at_test"] in (9, 10)


def test_options(ctx):
    _, _, client_for = ctx
    o = client_for("coach@example.org").get("/api/v1/athlete-options").json()
    assert {"code": "football", "value": "Futbol"} in o["sports"]
    assert [t["code"] for t in o["training"]] == ["unknown", "5h_plus", "1_5h", "1h_or_less"]


# ── Toplu içe aktarma ──────────────────────────────────────────────────────


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _xlsx(rows: list[list[object]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_import_csv_flow(ctx):
    a, _, client_for = ctx
    coach = client_for("coach@example.org")
    base = f"/api/v1/clubs/{a.id}/athletes/import"
    csv_text = ("Adı Soyadı;Cinsiyet;Doğum Tarihi;Boy;Kilo;Grup\n"
                "Zeynep Kaya;K;12.03.2016;136,5;30;U10\n"
                "Mert Ak;E;01.11.2015;140;34;U10\n"
                "Hatalı Satır;X;31.02.2015;;;U10\n"
                "Ece Demir;Kız;2016-05-01;210;31;U10\n"
                "Mert Ak;Erkek;01.11.2015;140;34;U10\n")
    r = coach.post(f"{base}/parse", json={"filename": "liste.csv", "content_base64": _b64(csv_text.encode("cp1254"))})
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["columns"][0] == "Adı Soyadı" and len(t["rows"]) == 5
    m = t["suggested_mapping"]
    assert (m["full_name"], m["sex"], m["birth_date"], m["height_cm"], m["weight_kg"], m["group_name"]) == (
        "Adı Soyadı", "Cinsiyet", "Doğum Tarihi", "Boy", "Kilo", "Grup")
    body = {"columns": t["columns"], "rows": t["rows"], "mapping": m}
    p = coach.post(f"{base}/preview", json=body).json()
    assert (p["ok"], p["with_warnings"], p["with_errors"]) == (2, 2, 1)
    rows = p["rows"]
    assert rows[0]["first_name"] == "Zeynep" and rows[0]["height_cm"] == 136.5 and rows[0]["sex"] == "female"
    assert {(e["field"], e["code"]) for e in rows[2]["errors"]} >= {("sex", "invalid"), ("birth_date", "invalid")}
    assert {w["kind"] for w in rows[3]["warnings"]} == {"profile_norm"}
    assert rows[4]["duplicate_in_file"] == 1

    r = coach.post(f"{base}/commit", json=body)
    assert r.status_code == 422 and r.json()["error"]["details"]["rows"] == [2]
    r = coach.post(f"{base}/commit", json={**body, "skip": [2]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "import.confirm_warnings"
    r = coach.post(f"{base}/commit", json={**body, "skip": [2, 4], "confirm_warnings": True})
    assert r.status_code == 200 and r.json() == {"created": 3}
    assert coach.get(f"/api/v1/clubs/{a.id}/athletes").json()["total"] == 3
    assert "athletes.import" in audit_actions()
    # İkinci kez: kulüpte aynı adlar → uyarı
    p = coach.post(f"{base}/preview", json={**body, "skip": [2]}).json()
    assert p["rows"][0]["duplicate_existing"] is True


def test_import_xlsx_dates_and_permissions(ctx):
    a, _, client_for = ctx
    data = _xlsx([["Ad", "Soyad", "Cinsiyet", "Doğum Tarihi", "Boy (cm)", "Kilo (kg)"],
                  ["Can", "Demo", "Erkek", date(2015, 4, 2), 141, 35.5]])
    coach = client_for("coach@example.org")
    base = f"/api/v1/clubs/{a.id}/athletes/import"
    t = coach.post(f"{base}/parse", json={"filename": "x.xlsx", "content_base64": _b64(data)}).json()
    assert t["rows"][0][3] == "2015-04-02" and t["suggested_mapping"]["first_name"] == "Ad"
    p = coach.post(f"{base}/preview", json={"columns": t["columns"], "rows": t["rows"],
                                            "mapping": t["suggested_mapping"]}).json()
    assert p["ok"] == 1 and p["rows"][0]["birth_date"] == "2015-04-02"
    assert client_for("parent@example.org").post(f"{base}/parse", json={
        "filename": "x.xlsx", "content_base64": _b64(data)}).status_code == 403
    assert client_for("coachb@example.org").post(f"{base}/preview", json={
        "columns": t["columns"], "rows": t["rows"], "mapping": t["suggested_mapping"]}).status_code == 403


def test_import_rejects_bad_files(ctx):
    a, _, client_for = ctx
    coach = client_for("coach@example.org")
    url = f"/api/v1/clubs/{a.id}/athletes/import/parse"

    def code(filename: str, data: bytes) -> str:
        r = coach.post(url, json={"filename": filename, "content_base64": _b64(data)})
        assert r.status_code == 422, r.text
        return r.json()["error"]["code"]

    assert code("a.pdf", b"%PDF-1.4") == "import.unsupported"
    assert code("a.xlsx", b"PK\x03\x04bozuk") == "import.unreadable"
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"0" * (45 * 1024 * 1024))
    assert code("a.xlsx", bomb.getvalue()) == "import.unreadable"
    assert code("a.csv", b"Ad;Soyad\n") == "import.empty"
    many = "Ad;Soyad\n" + "x;y\n" * 2001
    assert code("a.csv", many.encode()) == "import.too_many_rows"
    r = coach.post(url, json={"filename": "a.csv", "content_base64": "!!!"})
    assert r.status_code == 422
    # İstek gövdesi sınırı (4 MB): uygulamaya ulaşmadan 413.
    r = coach.post(url, content=b"{" + b" " * (5 * 1024 * 1024) + b"}", headers={"Content-Type": "application/json"})
    assert r.status_code == 413 and r.json()["error"]["code"] == "common.payload_too_large"


def test_import_mapping_validation(ctx):
    a, _, client_for = ctx
    coach = client_for("coach@example.org")
    base = f"/api/v1/clubs/{a.id}/athletes/import"
    body = {"columns": ["A"], "rows": [["x"]], "mapping": {"sex": "A"}}
    assert coach.post(f"{base}/preview", json=body).json()["error"]["code"] == "import.name_not_mapped"
    body = {"columns": ["A"], "rows": [["x"]], "mapping": {"full_name": "B"}}
    assert coach.post(f"{base}/preview", json=body).json()["error"]["code"] == "import.unknown_column"
    body = {"columns": ["A"], "rows": [["x"]], "mapping": {"full_name": "A", "is_admin": "A"}}
    assert coach.post(f"{base}/preview", json=body).status_code == 422
    db = owner_session()
    try:
        assert db.scalar(select(Athlete).limit(1)) is None
    finally:
        db.close()
