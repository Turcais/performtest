"""
Faz 4f — çalışmalar (tez deseni), SWFT'nin saha modunda girişi, ilgi anketi.
Çalışma: yetki ve yalıtım, eski biçimin okunması, ad/zaman değişince oturumlar, taslak → "çalışma · zaman" oturumu
ve aynı zamana ekleme. Anket: eski formla aynı maddeler ve aynı saklama biçimi; rapor motoru aynen okur.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from performetre_api.engine import load
from performetre_api.engine.derive import derive
from performetre_api.engine.service import load_club_data
from performetre_api.models import Athlete, InterestSurvey, Study, TestResult, TestSession

from .conftest import audit_actions, owner_session
from .test_sessions import FLAMINGO, SPRINT, world  # noqa: F401

SWFT = "Special Wrestling Fitness Test (SWFT)"
P1, P2, P3 = (f"Periyot {i} Atış Sayısı" for i in (1, 2, 3))
MESSAGES = Path(__file__).resolve().parents[3] / "packages/i18n/messages"


def _study(coach, club, ids, **kw):
    body = {"name": "Tez", "tests": [SPRINT, FLAMINGO], "groups": ["Deney", "Kontrol"], "times": ["Ön test", "Son test"],
            "assignments": {str(ids["Elif"]): "Deney", str(ids["Mert"]): "Kontrol"}, **kw}
    return coach.post(f"/api/v1/clubs/{club.id}/studies", json=body)


def _edit(coach, s, **kw):
    body = {k: s[k] for k in ("name", "tests", "groups", "assignments", "updated_at")}
    body["times"] = [z["name"] for z in s["times"]]
    return coach.put(f"/api/v1/studies/{s['id']}", json={**body, **kw})


def _measure(coach, club, s, time, values, held_on=None):
    payload = {"tests": s["tests"], "athletes": list(values), "study": {"id": s["id"], "time": time}, "values": values,
               "info": {"name": "kullanılmaz", "held_on": held_on}}
    r = coach.post(f"/api/v1/clubs/{club.id}/session-drafts", json={"payload": payload})
    assert r.status_code == 201, r.text
    return r.json()


def _code(r):
    return r.json()["error"]["code"]


def test_study_crud_access_and_validation(world):  # noqa: F811
    a, b, ids, client_for = world
    coach, other, parent = (client_for(f"{x}@example.org") for x in ("coach", "coachb", "parent"))
    r = _study(coach, a, ids)
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["unresolved"] == 0 and [z["name"] for z in s["times"]] == ["Ön test", "Son test"]
    url = f"/api/v1/studies/{s['id']}"
    assert coach.get(url).json() == s and [x["id"] for x in coach.get(f"/api/v1/clubs/{a.id}/studies").json()] == [s["id"]]
    for c in (other, parent):
        assert c.get(url).status_code == 404 and c.delete(url).status_code == 404
        assert c.get(f"/api/v1/clubs/{a.id}/studies").status_code == 403
        assert _study(c, a, ids, name="X").status_code == 403
    assert _code(_study(coach, a, ids, name="tEZ")) == "studies.name_taken"
    r = _study(coach, a, ids, name="Y", tests=[SPRINT, SPRINT, "Yok böyle"], groups=["A", "a"], times=["Ön", "ön"],
               assignments={str(ids["other"]): "Deney"})
    assert {p["code"] for p in r.json()["error"]["details"]["problems"]} == {
        "unknown_test", "duplicate_test", "duplicate_group", "duplicate_time", "unknown_group", "unknown_athlete"}
    assert _study(coach, a, ids, name="Z", times=[]).status_code == 422
    r = _edit(coach, s, groups=["Deney"], assignments={str(ids["Can"]): "Deney"})
    assert r.status_code == 200 and r.json()["assignments"] == {str(ids["Can"]): "Deney"}
    assert _code(_edit(coach, s)) == "studies.changed"  # eski sürümle
    assert coach.delete(url).status_code == 204 and coach.get(url).status_code == 404
    assert {"studies.create", "studies.update", "studies.delete"} <= set(audit_actions())


def test_draft_with_study_becomes_the_sessions_of_its_times(world):  # noqa: F811
    a, _, ids, client_for = world
    coach = client_for("coach@example.org")
    s = _study(coach, a, ids).json()
    elif_, mert = str(ids["Elif"]), str(ids["Mert"])
    d = _measure(coach, a, s, "Ön test", {elif_: {SPRINT: {"Süre (sn)": "4,5"}}}, "2026-09-15")
    assert coach.get(f"/api/v1/clubs/{a.id}/session-drafts").json()[0]["name"] == "Tez · Ön test"
    s = coach.get(f"/api/v1/studies/{s['id']}").json()
    assert s["times"][0]["draft_id"] == d["id"] and s["times"][0]["session_id"] is None
    # Yarım kalan taslağın zamanı ve çalışması yerinden oynamaz
    assert _code(_edit(coach, s, times=["Son test"])) == "studies.time_in_draft"
    assert _code(coach.delete(f"/api/v1/studies/{s['id']}")) == "studies.has_open_draft"
    check = coach.post(f"/api/v1/session-drafts/{d['id']}/check").json()
    assert check["session_name"] == "Tez · Ön test" and check["joins"] is None
    r1 = coach.post(f"/api/v1/session-drafts/{d['id']}/submit", json={"version": 1, "confirm_warnings": True}).json()

    # Gelmeyenler başka gün: aynı oturuma eklenir, önceden ölçülen çift bildirilir
    d2 = _measure(coach, a, s, "Ön test", {elif_: {SPRINT: {"Süre (sn)": "4,4"}}, mert: {SPRINT: {"Süre (sn)": "4,7"}}},
                  "2026-09-17")
    assert coach.post(f"/api/v1/session-drafts/{d2['id']}/check").json()["joins"] == {
        "session_id": r1["session_id"], "held_on": "2026-09-15", "already_recorded": 1}
    r2 = coach.post(f"/api/v1/session-drafts/{d2['id']}/submit", json={"version": 1, "confirm_warnings": True}).json()
    assert r2["session_id"] == r1["session_id"]
    detail = coach.get(f"/api/v1/sessions/{r1['session_id']}").json()
    assert detail["study_id"] == s["id"] and detail["study_name"] == "Tez" and detail["result_count"] == 3
    assert {x["measured_on"] for x in detail["results"]} == {"2026-09-15", "2026-09-17"}

    s = coach.get(f"/api/v1/studies/{s['id']}").json()
    assert s["times"][0]["records"] == 3 and s["times"][0]["athletes"] == 2
    # Ölçülmüş zaman çıkarılamaz; adı ve çalışmanın adı değişince oturumun adı da değişir (takas dahil)
    assert _code(_edit(coach, s, times=["Son test"])) == "studies.time_in_use"
    r = _edit(coach, s, name="Doktora", times=["Son test", "Ön test"],
              renamed_times={"Ön test": "Son test", "Son test": "Ön test"})
    assert r.status_code == 200, r.text
    assert coach.get(f"/api/v1/sessions/{r1['session_id']}").json()["name"] == "Doktora · Son test"
    # Silinince oturum ve ölçümler kalır
    assert coach.delete(f"/api/v1/studies/{s['id']}").status_code == 204
    after = coach.get(f"/api/v1/sessions/{r1['session_id']}").json()
    assert after["study_id"] is None and after["result_count"] == 3


def test_draft_rejects_unknown_study_and_time(world):  # noqa: F811
    a, b, ids, client_for = world
    coach = client_for("coach@example.org")
    s = _study(coach, a, ids).json()
    foreign = client_for("coachb@example.org").post(f"/api/v1/clubs/{b.id}/studies", json={
        "name": "B", "tests": [SPRINT], "times": ["Ön test"]}).json()
    for study, code in (({"id": s["id"], "time": "Ara test"}, "unknown_time"),
                        ({"id": foreign["id"], "time": "Ön test"}, "unknown_study")):
        r = coach.post(f"/api/v1/clubs/{a.id}/session-drafts", json={"payload": {"study": study}})
        assert r.status_code == 422 and r.json()["error"]["details"]["problems"] == [{"code": code}]


def test_imported_study_is_read_and_converted_on_first_edit(world):  # noqa: F811
    a, _, ids, client_for = world
    with owner_session() as db:
        row = Study(club_id=a.id, name="Eski", design={
            "testler": [SPRINT], "gruplar": ["D"], "zamanlar": ["Ön"], "dokunuldu": "",
            "atamalar": {"Elif Demo": "D", "Artık Yok": "D", "Mert Demo": ""}})
        db.add(row)
        db.flush()
        db.add(TestSession(club_id=a.id, name="Eski · Ön", held_on=date(2026, 9, 1), study_id=row.id))
        db.commit()
        sid = row.id
    coach = client_for("coach@example.org")
    s = coach.get(f"/api/v1/studies/{sid}").json()
    assert s["tests"] == [SPRINT] and s["assignments"] == {str(ids["Elif"]): "D"} and s["unresolved"] == 1
    assert s["times"][0]["held_on"] == "2026-09-01"
    with owner_session() as db:
        assert "testler" in db.get(Study, sid).design  # okumak yazmaz
    assert _edit(coach, s).json()["unresolved"] == 0
    with owner_session() as db:
        assert db.get(Study, sid).design == {"tests": [SPRINT], "groups": ["D"], "times": ["Ön"],
                                             "assignments": {str(ids["Elif"]): "D"}}


def test_study_assignment_follows_merge_transfer_and_export(world):  # noqa: F811
    from performetre_api import privacy_service, studies_service

    a, b, ids, client_for = world
    s = _study(client_for("coach@example.org"), a, ids).json()
    with owner_session() as db:
        kid, twin = db.get(Athlete, ids["Elif"]), db.get(Athlete, ids["Can"])
        assert studies_service.studies_of(db, kid) == [{"study": "Tez", "group": "Deney"}]
        privacy_service.merge(db, twin, kid, None, apply=True)
        db.commit()
        assert db.get(Study, s["id"]).design["assignments"] == {str(ids["Can"]): "Deney", str(ids["Mert"]): "Kontrol"}
        privacy_service.transfer(db, twin, b)
        db.commit()
        db.expire_all()
        assert db.get(Study, s["id"]).design["assignments"] == {str(ids["Mert"]): "Kontrol"}


# ── SWFT ────────────────────────────────────────────────────────────────────


def test_swft_derived_only_from_complete_input():
    full = {P1: "5", P2: "6", P3: "4", "HR0 (bpm)": "180", "HR1-dk (bpm)": "150"}
    out, _ = derive(SWFT, full, {}, 80.0)
    assert out == load("norm").swft_turetilmis(full, 80.0) and out["SWFT Index"] == 2200.0
    assert derive(SWFT, {**full, P3: ""}, {}, 80.0)[0] == {}
    assert derive(SWFT, {**full, "HR1-dk (bpm)": ""}, {}, 0)[0] == {"Toplam Atış (TnThrows)": 15}
    assert "SWFT Index" not in derive(SWFT, {**full, P1: "0", P2: "0", P3: "0"}, {}, 80.0)[0]


def test_swft_in_field_mode_and_correction(world):  # noqa: F811
    a, _, ids, client_for = world
    coach, who = client_for("coach@example.org"), str(ids["Barış"])
    values = {P1: "5", P2: "6", P3: "4", "HR0 (bpm)": "180", "HR1-dk (bpm)": "150", "Manken Ağırlığı (kg)": "27"}
    r = coach.post(f"/api/v1/clubs/{a.id}/session-drafts", json={"payload": {
        "tests": [SWFT], "athletes": [who], "values": {who: {SWFT: values}}}})
    assert r.status_code == 201, r.text
    r = coach.post(f"/api/v1/session-drafts/{r.json()['id']}/submit", json={"version": 1, "confirm_warnings": True})
    assert r.status_code == 200, r.text
    with owner_session() as db:
        row = db.scalars(select(TestResult)).one()
        assert row.measures["SWFT Index"] == 2200.0 and row.measures["TnThrows/BM"] == 0.188
        rid = row.id
    r = coach.post(f"/api/v1/results/{rid}/correct/preview", json={"variable": P3, "value": "9"})
    assert {c["field"]: c["new"] for c in r.json()["changes"]}["SWFT Index"] == 1650.0, r.text


# ── İlgi anketi ─────────────────────────────────────────────────────────────


@pytest.fixture
def survey(world):  # noqa: F811
    a, b, ids, client_for = world
    coach = client_for("coach@example.org")
    d = coach.get("/api/v1/interest-survey/definition").json()
    body = {"surveyed_on": "2026-10-01", "answers": {i["code"]: 5 if i["group"] == "ball" else 2 for i in d["items"]},
            "preferences": dict.fromkeys(d["preferences"], "both") | {"T-TAKIM": "a"}}
    return a, ids, client_for, coach, d, body


def test_survey_definition_matches_the_old_form(survey):
    *_, d, _ = survey
    an = load("analiz")
    old = [m[0] for ms in an.ILGI_MADDELERI.values() for m in ms]
    codes = [i["code"] for i in d["items"]]
    assert codes == [old[(i * 7) % 24] for i in range(24)] and len(set(codes)) == 24
    assert d["preferences"] == [p[0] for p in an.ILGI_TERCIHLERI]
    # Arayüzün Türkçesi motorun metniyle aynı; öbür dillerde anahtarlar tam
    tr = json.loads((MESSAGES / "tr.json").read_text(encoding="utf-8"))["interest"]
    assert tr["item"] == {m[0]: m[1] for ms in an.ILGI_MADDELERI.values() for m in ms}
    assert tr["preference"] == {c: {"a": x, "b": y} for c, x, y in an.ILGI_TERCIHLERI}


def test_survey_is_stored_like_the_old_file_and_feeds_reports(survey):
    a, ids, client_for, coach, _, body = survey
    url = f"/api/v1/athletes/{ids['Elif']}/interest-surveys"
    r = coach.post(url, json=body)
    assert r.status_code == 201, r.text
    assert r.json()["scores"]["ball"] == 5.0 and r.json()["preferences"]["T-TAKIM"] == "a" and r.json()["answered"] == 24
    newer = coach.post(url, json={**body, "surveyed_on": "2026-11-01",
                                  "answers": dict.fromkeys(body["answers"], 0)}).json()
    assert newer["unknown"] == 24 and newer["scores"]["ball"] is None
    assert [x["surveyed_on"] for x in coach.get(url).json()] == ["2026-11-01", "2026-10-01"]
    with owner_session() as db:
        old = db.scalars(select(InterestSurvey).order_by(InterestSurvey.surveyed_on)).first()
        assert old.answers["I2-TOP1"] == 5 and old.answers["T-TAKIM"] == "Takımla oynamak"
        assert old.answers["T-YER"] == "İkisi de / fark etmez" and old.survey == load("analiz").ILGI_ANKET_ADI
    assert coach.delete(f"/api/v1/interest-surveys/{newer['id']}").status_code == 204
    with owner_session() as db:
        son = load("analiz").ilgi_son_anket("Elif Demo", df_ilgi=load_club_data(db, a.id).ilgi)
        assert load("analiz").ilgi_grup_puanlari(son)["Top sporları"] == 5.0
    assert {"interest.create", "interest.delete"} <= set(audit_actions())


def test_survey_rules_and_access(survey):
    _, ids, client_for, coach, _, body = survey
    url = f"/api/v1/athletes/{ids['Elif']}/interest-surveys"
    short = {k: v for k, v in body["answers"].items() if k != "I2-TOP1"}
    r = coach.post(url, json={**body, "answers": short})
    assert _code(r) == "interest.incomplete" and r.json()["error"]["details"]["missing"] == ["I2-TOP1"]
    assert coach.post(url, json={**body, "answers": {**body["answers"], "I2-TOP1": 6}}).status_code == 422
    for day in (date.today() + timedelta(days=1), date(2010, 1, 1)):
        assert _code(coach.post(url, json={**body, "surveyed_on": day.isoformat()})) == "interest.invalid_date"
    sid = coach.post(url, json=body).json()["id"]
    for who in ("coachb@example.org", "parent@example.org"):
        c = client_for(who)
        assert c.get(url).status_code == 404 and c.post(url, json=body).status_code == 404
        assert c.delete(f"/api/v1/interest-surveys/{sid}").status_code == 404
