"""Sporcu/sonuç/motor uçları: yetki matrisi (personel, veli, başka kulüp, arşiv) ve motorun uçtan uca sonucu."""
from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from performetre_api.cli import run_import
from performetre_api.engine.frames import EngineData
from performetre_api.engine.service import PROFILE_FIELDS, jsonable, load_club_data, report_data
from performetre_api.legacy.xlsx_source import read_folder
from performetre_api.models import Athlete, Club, Guardianship, Membership, TestResult

from .conftest import login, make_club, make_user, owner_session

SEED = Path(__file__).resolve().parents[3] / "tohum_veri" / "kulupler"


@pytest.fixture
def setup(app):
    assert run_import([read_folder(SEED / "demo-kulup-a", "demo-kulup-a")], apply=True) == 0
    other = make_club("kulup-b", "Kulüp B")
    coach = make_user("coach@example.org", memberships=[])
    parent = make_user("parent@example.org", memberships=[])
    coach_b = make_user("coachb@example.org", memberships=[])
    db = owner_session()
    try:
        club = db.scalars(select(Club).where(Club.code == "demo-kulup-a")).one()
        athletes = db.scalars(select(Athlete).where(Athlete.club_id == club.id).order_by(Athlete.created_at)).all()
        child, other_child = athletes[0], athletes[1]
        db.add_all([Membership(user_id=coach.id, club_id=club.id, role="coach"),
                    Membership(user_id=parent.id, club_id=club.id, role="parent"),
                    Membership(user_id=coach_b.id, club_id=other.id, role="coach"),
                    Guardianship(club_id=club.id, user_id=parent.id, athlete_id=child.id)])
        db.commit()
        ids = {"club": club.id, "other": other.id, "child": child.id, "other_child": other_child.id,
               "n": len(athletes)}
    finally:
        db.close()

    def client_for(email: str) -> TestClient:
        return login(TestClient(app, base_url="http://testserver"), email)

    return ids, client_for


def test_requires_login(client, setup):
    ids, _ = setup
    assert client.get(f"/api/v1/athletes/{ids['child']}").status_code == 401
    assert client.get(f"/api/v1/clubs/{ids['club']}/athletes").status_code == 401


def test_coach_sees_club_and_engine_profile(setup):
    ids, client_for = setup
    coach = client_for("coach@example.org")
    r = coach.get(f"/api/v1/clubs/{ids['club']}/athletes")
    assert r.status_code == 200 and r.json()["total"] == ids["n"] == 5
    results = coach.get(f"/api/v1/athletes/{ids['child']}/results").json()
    assert results and all(x["session"]["name"].startswith("Demo · ") for x in results)

    prof = coach.get(f"/api/v1/athletes/{ids['child']}/profile")
    assert prof.status_code == 200
    body = prof.json()
    assert set(PROFILE_FIELDS) <= set(body)
    # Uçtaki sonuç, köprünün doğrudan hesabıyla aynı (JSON serileştirmesi bir şey kaybetmiyor).
    db = owner_session()
    try:
        data: EngineData = load_club_data(db, ids["club"])
        direct = report_data(data, ids["child"])
    finally:
        db.close()
    assert body["esl"] == jsonable(direct["esl"])
    assert body["zp"] == jsonable(direct["zp"])


def test_other_club_cannot_see_or_probe(setup):
    ids, client_for = setup
    coach_b = client_for("coachb@example.org")
    assert coach_b.get(f"/api/v1/clubs/{ids['club']}/athletes").status_code == 403
    # Kimliği bilse bile: 404 (RLS), varlığı sızmaz.
    for path in ("", "/results", "/profile"):
        assert coach_b.get(f"/api/v1/athletes/{ids['child']}{path}").status_code == 404
    r = coach_b.post(f"/api/v1/athletes/{ids['child']}/evaluate",
                     json={"test_name": "20m Sürat (TSYT)", "measured_on": "2026-10-01", "values": {"Süre (sn)": 4}})
    assert r.status_code == 404


def test_parent_sees_only_own_child_and_no_staff_views(setup):
    ids, client_for = setup
    parent = client_for("parent@example.org")
    listing = parent.get(f"/api/v1/clubs/{ids['club']}/athletes").json()
    assert [a["id"] for a in listing["items"]] == [str(ids["child"])] and listing["total"] == 1
    assert parent.get(f"/api/v1/athletes/{ids['child']}").status_code == 200
    assert parent.get(f"/api/v1/athletes/{ids['child']}/results").status_code == 200
    assert parent.get(f"/api/v1/athletes/{ids['other_child']}").status_code == 404
    assert parent.get(f"/api/v1/athletes/{ids['other_child']}/results").status_code == 404
    # Personel görünümleri veliye kapalı (veli dili Faz 3'te raporla).
    assert parent.get(f"/api/v1/athletes/{ids['child']}/profile").status_code == 403
    r = parent.post(f"/api/v1/athletes/{ids['child']}/evaluate",
                    json={"test_name": "20m Sürat (TSYT)", "measured_on": "2026-10-01", "values": {"Süre (sn)": 4}})
    assert r.status_code == 403


def test_archived_club_membership_grants_nothing(setup):
    ids, client_for = setup
    db = owner_session()
    try:
        club = db.get(Club, ids["club"])
        club.archived_at = datetime.now(UTC)
        db.commit()
    finally:
        db.close()
    coach = client_for("coach@example.org")
    assert coach.get(f"/api/v1/clubs/{ids['club']}/athletes").status_code == 403
    assert coach.get(f"/api/v1/athletes/{ids['child']}").status_code == 404


def test_evaluate_matches_single_entry_flow(setup):
    ids, client_for = setup
    coach = client_for("coach@example.org")
    r = coach.post(f"/api/v1/athletes/{ids['child']}/evaluate", json={
        "test_name": "Dikey Sıçrama (TSYT, kollar serbest)", "measured_on": "2026-10-01",
        "values": {"Deneme 1 (cm)": 24, "Deneme 2 (cm)": 26}})
    assert r.status_code == 200, r.text
    assert r.json()["derived"]["En İyi Değer (cm)"] == 26
    r = coach.post(f"/api/v1/athletes/{ids['child']}/evaluate", json={
        "test_name": "20m Sürat (TSYT)", "measured_on": "2026-10-01", "values": {"Süre (sn)": 15}})
    body = r.json()
    assert len(body["warnings"]) == 1
    w = body["warnings"][0]
    assert w["kind"] == "norm" and w["value"] == 15 and w["low"] < w["high"] < 15 and "olağandışı" in w["text_tr"]
    assert body["age_at_test"] is not None
    # Yazmaz.
    db = owner_session()
    try:
        assert db.scalar(select(TestResult).where(TestResult.measured_on == date(2026, 10, 1))) is None
    finally:
        db.close()


def test_evaluate_rejects_bad_input(setup):
    ids, client_for = setup
    coach = client_for("coach@example.org")
    url = f"/api/v1/athletes/{ids['child']}/evaluate"
    for body in ({"test_name": "", "measured_on": "2026-10-01", "values": {}},
                 {"test_name": "X", "measured_on": "2026-10-01", "values": {"a": {"nested": 1}}},
                 {"test_name": "X", "measured_on": "2026-10-01", "values": {f"k{i}": 1 for i in range(101)}},
                 {"test_name": "X", "measured_on": "2026-10-01", "values": {}, "club_id": str(ids["other"])}):
        assert coach.post(url, json=body).status_code == 422, body


def test_norm_lookup(setup):
    _, client_for = setup
    coach = client_for("coach@example.org")
    r = coach.get("/api/v1/norms/lookup", params={"test_name": "20m Sürat (TSYT)", "variable": "Süre (sn)",
                                                   "age": 10, "sex": "female", "value": 4.4})
    assert r.status_code == 200 and r.json()["norm"]["z"] is not None
    r = coach.get("/api/v1/norms/lookup", params={"test_name": "Yok", "variable": "Yok", "age": 10, "sex": "male",
                                                   "value": 1})
    assert r.json() == {"norm": None}
