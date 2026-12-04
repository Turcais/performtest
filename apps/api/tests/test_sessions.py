"""
Test Oturumu (saha modu): taslak yetkisi ve yalıtımı, sürüm çakışması, idempotent oluşturma/gönderim,
uyarı onayı — ve ESKİ YOL == YENİ YOL: aynı taslak eski `oturum_kayitlari` ile (dosyalar, önceki ölçüm
test_sonuclari.xlsx'ten) ve API ile (veritabanı) aynı kayıtları, aynı uyarıları ve aynı raporu verir.
"""
from __future__ import annotations

import math
import uuid
from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from performetre_api import sessions_service as svc
from performetre_api.engine import frames, load
from performetre_api.engine.service import load_club_data, report_data
from performetre_api.models import Athlete, SessionDraft, TestResult, TestSession
from performetre_api.schemas import DraftPayload

from .conftest import audit_actions, login, make_club, make_user, owner_session
from .test_engine_bridge import _compare

SPRINT = "20m Sürat (TSYT)"
REACH = "Esneklik (Uzan Eriş) — TSYT"
GRIP = "El Kavrama Kuvveti (TSYT)"
FLAMINGO = "Flamingo Denge Testi"
BODY = "Boy ve Vücut Ağırlığı (TSYT)"
TESTS = [BODY, SPRINT, REACH, GRIP, FLAMINGO]

PEOPLE = [  # ad, soyad, cinsiyet, doğum, profil yaşı, boy, kilo
    ("Elif", "Demo", "female", date(2016, 4, 2), None, 140, 33),
    ("Mert", "Demo", "male", date(2017, 1, 20), None, 134, 29),
    ("Can", "Demo", "male", date(2015, 11, 11), None, 145, 38),
    ("Barış", "Demo", "male", None, 27, 182, 80),
]


@pytest.fixture
def world(app):
    a = make_club("kulup-a", "Kulüp A")
    b = make_club("kulup-b", "Kulüp B")
    make_user("coach@example.org", memberships=[(a, "coach")])
    make_user("parent@example.org", memberships=[(a, "parent")])
    make_user("coachb@example.org", memberships=[(b, "coach")])
    db = owner_session()
    ids = {}
    try:
        for first, last, sex, birth, age, h, w in PEOPLE:
            # Eski form (ve API'nin check adımı): doğum tarihi varsa profil yaşı o günkü tam yaş.
            age = load("ortak").tam_yas(birth, date.today()) if birth else age
            x = Athlete(club_id=a.id, first_name=first, last_name=last, sex=sex, birth_date=birth, profile_age=age,
                        height_cm=h, weight_kg=w, sport="Futbol")
            db.add(x)
            db.flush()
            ids[first] = x.id
        other = Athlete(club_id=b.id, first_name="Yabancı", last_name="Demo", sex="male", birth_date=date(2016, 1, 1),
                        height_cm=140, weight_kg=30)
        db.add(other)
        db.commit()
        ids["other"] = other.id
    finally:
        db.close()

    def client_for(email: str) -> TestClient:
        return login(TestClient(app, base_url="http://testserver"), email)

    return a, b, ids, client_for


def _payload(ids, values, held_on, name="", notes=None, tests=TESTS, athletes=("Elif", "Mert", "Can", "Barış")):
    return {"tests": list(tests), "athletes": [str(ids[n]) for n in athletes],
            "info": {"name": name, "held_on": held_on, "location": "Spor salonu", "administrator": "E. Hoca"},
            "values": {str(ids[n]): v for n, v in values.items()},
            "notes": {str(ids[n]): v for n, v in (notes or {}).items()}}


FIRST = {
    "Elif": {SPRINT: {"Süre (sn)": "4,10"}, REACH: {"Deneme 1 (cm)": "22", "Deneme 2 (cm)": "24,5"},
             GRIP: {"Sağ El (kg)": "12", "Sol El (kg)": " 11.5 "}, FLAMINGO: {"Düşme Sayısı (1 dk)": "3",
                                                                          "Dominant Ayak (Sağ/Sol)": "Sağ"},
             BODY: {"Boy (cm)": "140", "Vücut Ağırlığı (kg)": "33"}},
    "Mert": {SPRINT: {"Süre (sn)": "4,3"}, REACH: {"Deneme 1 (cm)": "18", "Deneme 2 (cm)": ""},
             FLAMINGO: {"Dominant Ayak (Sağ/Sol)": "Sol"}},
    "Barış": {GRIP: {"Sağ El (kg)": "45", "Sol El (kg)": "43"}},
}
FIRST_NOTES = {"Elif": {SPRINT: {"tags": ["tired", "repeated"], "text": "rüzgâr vardı"}},
               "Mert": {REACH: {"tags": [], "text": "  ikinci deneme yapılmadı "}}}
SECOND = {
    "Elif": {SPRINT: {"Süre (sn)": "13"}, REACH: {"Deneme 1 (cm)": "23", "Deneme 2 (cm)": "25"}},
    "Mert": {SPRINT: {"Süre (sn)": "4.25"}, GRIP: {"Sağ El (kg)": "50", "Sol El (kg)": "1"},
             BODY: {"Boy (cm)": "135", "Vücut Ağırlığı (kg)": "30,5"}},
    "Can": {SPRINT: {"Süre (sn)": "4,6"}},
    "Barış": {GRIP: {"Sağ El (kg)": "47", "Sol El (kg)": "14"}},  # normsuz (yetişkin): önceki 43 → ÷3 altı
}


def _create(coach, club, payload, client_id=None):
    r = coach.post(f"/api/v1/clubs/{club.id}/session-drafts", json={"client_id": client_id, "payload": payload})
    assert r.status_code in (200, 201), r.text
    return r.json()


def _submit(coach, draft, confirm=True):
    return coach.post(f"/api/v1/session-drafts/{draft['id']}/submit",
                      json={"version": draft["version"], "confirm_warnings": confirm})


def test_note_tags_match_legacy_chips():
    assert tuple(svc.NOTE_TAGS.values()) == load("ortak").NOT_CIPLERI


def test_drafts_are_staff_only_and_club_isolated(world, client):
    a, b, ids, client_for = world
    coach = client_for("coach@example.org")
    d = _create(coach, a, _payload(ids, {}, None))
    url = f"/api/v1/session-drafts/{d['id']}"
    assert client.get(url).status_code == 401
    assert client_for("parent@example.org").get(url).status_code == 404       # RLS: veli taslağı görmez
    assert client_for("parent@example.org").get(f"/api/v1/clubs/{a.id}/session-drafts").status_code == 403
    coach_b = client_for("coachb@example.org")
    assert coach_b.get(url).status_code == 404
    assert coach_b.put(url, json={"version": 1, "payload": _payload(ids, {}, None)}).status_code == 404
    assert coach_b.post(f"{url}/submit", json={"version": 1}).status_code == 404
    # Başka kulübün sporcusu taslağa konamaz.
    r = coach.post(f"/api/v1/clubs/{a.id}/session-drafts",
                   json={"payload": {"tests": [SPRINT], "athletes": [str(ids["other"])]}})
    assert r.status_code == 422 and r.json()["error"]["details"]["problems"] == [
        {"code": "unknown_athlete", "athlete_id": str(ids["other"])}]
    assert [x["id"] for x in coach.get(f"/api/v1/clubs/{a.id}/session-drafts").json()] == [d["id"]]
    assert coach_b.get(f"/api/v1/clubs/{b.id}/session-drafts").json() == []


def test_structural_validation(world):
    a, _, ids, client_for = world
    coach = client_for("coach@example.org")
    url = f"/api/v1/clubs/{a.id}/session-drafts"
    bad = {"tests": [SPRINT, "Special Wrestling Fitness Test (SWFT)", "Yok böyle"], "athletes": [str(ids["Elif"])],
           "values": {str(ids["Elif"]): {SPRINT: {"Mesafe": "3"}, REACH: {"Deneme 1 (cm)": "3"}}}}
    codes = {(p["code"], p.get("test"), p.get("variable"))
             for p in coach.post(url, json={"payload": bad}).json()["error"]["details"]["problems"]}
    assert codes == {("not_bulk_entry", "Special Wrestling Fitness Test (SWFT)", None),
                     ("unknown_test", "Yok böyle", None), ("not_in_draft", REACH, None),
                     ("unknown_variable", SPRINT, "Mesafe")}
    assert coach.post(url, json={"payload": {"tests": [SPRINT], "extra": 1}}).status_code == 422
    assert coach.post(url, json={"payload": {"values": {str(ids["Elif"]): {SPRINT: {"Süre (sn)": "1" * 41}}}}}
                      ).status_code == 422


def test_client_id_makes_create_idempotent(world):
    a, _, ids, client_for = world
    coach = client_for("coach@example.org")
    cid = str(uuid.uuid4())
    r1 = coach.post(f"/api/v1/clubs/{a.id}/session-drafts", json={"client_id": cid, "payload": _payload(ids, {}, None)})
    r2 = coach.post(f"/api/v1/clubs/{a.id}/session-drafts", json={"client_id": cid, "payload": _payload(ids, {}, None)})
    assert (r1.status_code, r2.status_code) == (201, 200) and r1.json()["id"] == r2.json()["id"]


def test_version_conflict_returns_current_draft(world):
    a, _, ids, client_for = world
    tablet1, tablet2 = client_for("coach@example.org"), client_for("coach@example.org")
    d = _create(tablet1, a, _payload(ids, {}, None))
    url = f"/api/v1/session-drafts/{d['id']}"
    r = tablet1.put(url, json={"version": 1, "payload": _payload(ids, {"Elif": {SPRINT: {"Süre (sn)": "4,1"}}}, None)})
    assert r.status_code == 200 and r.json()["version"] == 2
    r = tablet2.put(url, json={"version": 1, "payload": _payload(ids, {"Mert": {SPRINT: {"Süre (sn)": "4"}}}, None)})
    assert r.status_code == 409 and r.json()["error"]["code"] == "sessions.draft_conflict"
    current = r.json()["error"]["details"]["current"]
    assert current["version"] == 2 and current["payload"]["values"] == {str(ids["Elif"]): {SPRINT: {"Süre (sn)": "4,1"}}}
    assert tablet1.get(url).json()["version"] == 2


def test_submit_flow_confirm_idempotent_and_locked(world):
    a, _, ids, client_for = world
    coach = client_for("coach@example.org")
    d = _create(coach, a, _payload(ids, {"Mert": {SPRINT: {"Süre (sn)": "4,2"}}}, "2026-09-15", name="Ön test"))
    d2 = _create(coach, a, _payload(ids, {"Mert": {SPRINT: {"Süre (sn)": "13"}}}, "2026-10-25", name="ön TEST"))

    assert _submit(coach, d).status_code == 200
    # Normlu testte norm dışı değer (önceki ×3 kuralı yalnız normsuz değişkende): onaysız 409, yazılmaz.
    chk = coach.post(f"/api/v1/session-drafts/{d2['id']}/check").json()
    assert chk["records"] == 1 and chk["session_name"] == "ön TEST"
    kinds = {w["kind"] for w in chk["warnings"]}
    assert kinds == {"norm"} and all(w["athlete_id"] == str(ids["Mert"]) for w in chk["warnings"])
    r = _submit(coach, d2, confirm=False)
    assert r.status_code == 409 and r.json()["error"]["code"] == "sessions.confirm_warnings"
    r = _submit(coach, d2)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["session_name"] == "ön TEST (2)" and out["records"] == 1 and not out["already_submitted"]
    again = _submit(coach, d2).json()
    assert again["already_submitted"] and again["session_id"] == out["session_id"] and again["records"] == 1

    url = f"/api/v1/session-drafts/{d2['id']}"
    assert coach.put(url, json={"version": 1, "payload": _payload(ids, {}, None)}).json()["error"]["code"] == \
        "sessions.draft_submitted"
    assert coach.delete(url).status_code == 409
    assert "sessions.submit" in audit_actions()

    sessions = coach.get(f"/api/v1/clubs/{a.id}/sessions").json()
    assert [(s["name"], s["result_count"], s["athlete_count"]) for s in sessions] == [("ön TEST (2)", 1, 1), ("Ön test", 1, 1)]
    detail = coach.get(f"/api/v1/sessions/{out['session_id']}").json()
    assert detail["results"][0]["measures"] == {"Süre (sn)": 13} and detail["location"] == "Spor salonu"
    assert client_for("parent@example.org").get(f"/api/v1/sessions/{out['session_id']}").status_code in (403, 404)


def test_submit_rejects_bad_numbers_and_empty(world):
    a, _, ids, client_for = world
    coach = client_for("coach@example.org")
    d = _create(coach, a, _payload(ids, {"Elif": {SPRINT: {"Süre (sn)": "4,1,2"}}, "Mert": {SPRINT: {"Süre (sn)": "nan"}}},
                                   None))
    r = _submit(coach, d)
    assert r.status_code == 422 and r.json()["error"]["code"] == "sessions.invalid_values"
    assert {(p["athlete_id"], p["code"]) for p in r.json()["error"]["details"]["problems"]} == {
        (str(ids["Elif"]), "not_a_number"), (str(ids["Mert"]), "not_a_number")}
    empty = _create(coach, a, _payload(ids, {"Elif": {SPRINT: {"Süre (sn)": "  "}}}, None))
    assert _submit(coach, empty).json()["error"]["code"] == "sessions.nothing_to_submit"
    stale = _create(coach, a, _payload(ids, {"Elif": {SPRINT: {"Süre (sn)": "4"}}}, None))
    assert _submit(coach, {**stale, "version": 7}).json()["error"]["code"] == "sessions.draft_conflict"
    db = owner_session()
    try:
        assert db.scalars(select(TestResult)).all() == [] and db.scalars(select(TestSession)).all() == []
    finally:
        db.close()


# ── Eski yol == yeni yol ────────────────────────────────────────────────────


def _legacy_table(values: dict, names: list[str], tests: list[str], variables: dict) -> pd.DataFrame:
    """Eski `taslak_tablosu`: taslaktaki metin `sayi_girdisi` ile kaydedilmişti → sayı sütunu float, metin sütunu metin."""
    kayit, ortak = load("kayit"), load("ortak")
    rows = []
    for n in names:
        r = {"Sporcu": n}
        for t in tests:
            for d in variables[t]:
                v = str(values.get(n.split()[0], {}).get(t, {}).get(d, "")).strip().replace(" ", "")
                if ortak.METIN_DEGISKEN_KALIBI.search(d):
                    r[kayit.oturum_sutunu(t, d)] = v
                else:
                    r[kayit.oturum_sutunu(t, d)] = float(v.replace(",", ".")) if v else float("nan")
        rows.append(r)
    return pd.DataFrame(rows)


def _legacy_records(folder, values, notes, held_on, names, monkeypatch):
    kayit, katalog, ortak = load("kayit"), load("katalog_islemleri"), load("ortak")
    variables = {t: list(katalog.test_bilgisi(t)["degiskenler"]) for t in TESTS}
    yollar = {t: katalog.test_yolu(t) for t in TESTS}
    monkeypatch.chdir(folder)
    kayit._GECMIS_ONBELLEK.clear()
    sp = pd.read_excel(folder / "sporcular.xlsx")
    bilgiler = {f"{r['Ad']} {r['Soyad']}": r for r in sp.to_dict("records")}
    recs, warnings = kayit.oturum_kayitlari(_legacy_table(values, names, TESTS, variables), bilgiler, variables,
                                            "-", "-", None, held_on,
                                            {"kimlik": "", "yer": "Spor salonu", "uygulayici": "E. Hoca"}, yollar=yollar)
    for k in recs:  # taslak_kayitlari: test notu
        n = (notes.get(k["Sporcu"].split()[0]) or {}).get(k["Test"])
        k["Notlar"] = ortak.not_metni({"etiketler": [svc.NOTE_TAGS[t] for t in n["tags"]], "metin": n["text"]}
                                      if n else None)
    return recs, warnings


def _same(x, y) -> bool:
    def norm(v):
        if isinstance(v, float) and math.isnan(v):
            return None
        if isinstance(v, float) and v.is_integer():
            return int(v)
        return v
    return {k: norm(v) for k, v in x.items()} == {k: norm(v) for k, v in y.items()}


def test_old_path_equals_new_path(world, tmp_path, monkeypatch):
    a, _, ids, client_for = world
    coach = client_for("coach@example.org")
    names = [f"{p[0]} {p[1]}" for p in PEOPLE]
    db = owner_session()
    try:
        athletes = list(db.scalars(select(Athlete).where(Athlete.club_id == a.id).order_by(Athlete.created_at)))
        pd.DataFrame([frames.athlete_row(x, x.first_name, x.last_name) for x in athletes]).to_excel(
            tmp_path / "sporcular.xlsx", index=False)
    finally:
        db.close()

    all_legacy = []
    for values, notes, held_on in ((FIRST, FIRST_NOTES, date(2026, 9, 15)), (SECOND, {}, date(2026, 10, 25))):
        payload = _payload(ids, values, held_on.isoformat(), notes=notes)
        old_recs, old_warn = _legacy_records(tmp_path, values, notes, held_on, names, monkeypatch)

        db = owner_session()
        try:
            built = svc.build_records(db, a.id, DraftPayload.model_validate(payload), date(2030, 1, 1))
        finally:
            db.close()
        assert built.problems == []
        new_recs = [rec for _, rec in built.records]
        assert len(new_recs) == len(old_recs) > 0
        for o, n in zip(old_recs, new_recs, strict=True):
            assert _same(o, n), (o, n)
        by_id = {v: k for k, v in ids.items()}
        new_warn = [f"{by_id[uuid.UUID(str(x['athlete_id']))]} Demo: {x['test']} — {x['text_tr']}"
                    for x in built.derived_notes] + \
                   [f"{by_id[uuid.UUID(str(x['athlete_id']))]} Demo: {x['text_tr']}" for x in built.warnings]
        assert sorted(new_warn) == sorted(old_warn)

        d = _create(coach, a, payload)
        r = _submit(coach, d)
        assert r.status_code == 200, r.text
        kayit = load("kayit")
        kayit.kayitlari_yaz(old_recs)  # eski yol da yazar (test_sonuclari.xlsx, çalışma klasöründe)
        all_legacy += old_recs

    # İkinci oturumda gerçekten uyarı vardı (önceki ölçüm ×3 ve norm dışı) — karşılaştırma boş geçmedi.
    assert any("önceki ölçümünün" in w for w in old_warn) and any("P1–P99" in w for w in old_warn)
    assert any(r["Notlar"] == "Yorgun; Tekrar edildi; rüzgâr vardı" for r in all_legacy)

    # Kaydedilen veriden üretilen rapor verisi iki yolda aynı (sayı metin olarak değil sayı olarak saklandı).
    analiz = load("analiz")
    old_reports = {n: analiz.rapor_verisi(n) for n in names}
    db = owner_session()
    try:
        data = load_club_data(db, a.id)
        by_key = {v: k for k, v in data.keys.items()}
        new_reports = {n: report_data(data, by_key[n]) for n in names}
        assert db.scalars(select(SessionDraft.status)).all() == ["submitted", "submitted"]
    finally:
        db.close()
    assert _compare(old_reports, new_reports) == []
