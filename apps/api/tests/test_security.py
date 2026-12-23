"""
Faz 6 — güvenlik testleri (OWASP ASVS 4.0 Düzey 2; özet: docs/GUVENLIK.md).

1. Yetki matrisi: kulüp verisine dokunan HER uç × (oturumsuz, bağsız veli, başka kulübün yöneticisi, yetkisi yetmeyen
   antrenör), gerçek kayıtlar ve geçerli gövdeyle. Yeni uç bu tabloya yazılmadan testler geçmez.
2. Gövdedeki yabancı kimlik (IDOR): yetkili kişi kendi kulübünün ucuna başka kulübün kaydını veremez.
3. CSRF, oturum sabitleme, kaba kuvvet (eşzamanlı deneme dahil).
4. Düşmanca girdi: hiçbir uç 500 vermez; SQL/HTML/formül girdileri veri olarak kalır.
"""
from __future__ import annotations

import base64
import io
import json
import re
import threading
import time
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from performetre_api.config import get_settings
from performetre_api.models import (AuthSession, Club, Guardianship, InterestSurvey, Invitation, LoginAttempt, SessionDraft,
                                    Study, TestResult, TestSession)
from performetre_api.security.tokens import hash_token

from .conftest import PASSWORD, login, make_user, owner_session
from .test_sessions import SPRINT, world  # noqa: F401
from .test_studies import survey  # noqa: F401

V1 = "/api/v1"
INVITE_TOKEN = "davet-" + "x" * 40

# Oturum istemeyen uçlar (bilinçli). Buraya ekleme yapmak bir güvenlik kararıdır.
PUBLIC = {("GET", f"{V1}/health"), ("GET", f"{V1}/health/ready"), ("POST", f"{V1}/auth/login"), ("GET", f"{V1}/brand"),
          ("GET", f"{V1}/brand/logo"), ("GET", f"{V1}/texts/{{locale}}"), ("POST", f"{V1}/invitations/preview"),
          ("POST", f"{V1}/invitations/register")}
# Girişli herkes: yalnız kendi hesabı ya da kulüp verisi içermeyen katalog.
ANY_USER = {("GET", f"{V1}/dashboard"), ("GET", f"{V1}/norms/lookup"), ("GET", f"{V1}/athlete-options"),
            ("GET", f"{V1}/interest-survey/definition"), ("POST", f"{V1}/invitations/accept"),
            ("POST", f"{V1}/catalog/order-warnings")}
ANY_USER_PREFIXES = (f"{V1}/auth/", f"{V1}/catalog/")


@pytest.fixture
def full(survey, app):  # noqa: F811
    """A kulübünde her türden bir kayıt; B kulübünün yöneticisi, A'nın antrenörü ve başka çocuğun velisi."""
    a, ids, client_for, *_, answers = survey
    with owner_session() as db:
        b = db.execute(text("SELECT id FROM clubs WHERE code = 'kulup-b'")).scalar_one()
        mert = ids["Mert"]
        parent = db.execute(text("SELECT id FROM users WHERE email = 'parent@example.org'")).scalar_one()
        db.add(Guardianship(club_id=a.id, user_id=parent, athlete_id=ids["Elif"]))
        sess = TestSession(club_id=a.id, name="Gizli oturum", held_on=datetime(2026, 9, 1).date())
        sess2 = TestSession(club_id=a.id, name="Gizli oturum 2", held_on=datetime(2026, 10, 1).date())
        db.add_all([sess, sess2])
        db.flush()
        res = TestResult(club_id=a.id, athlete_id=mert, session_id=sess.id, test_name=SPRINT,
                         measured_on=sess.held_on, measures={"Süre (sn)": 4.5})
        res2 = TestResult(club_id=a.id, athlete_id=mert, session_id=sess2.id, test_name=SPRINT,
                          measured_on=sess2.held_on, measures={"Süre (sn)": 4.4})
        gone = TestResult(club_id=a.id, athlete_id=mert, session_id=sess.id, test_name=SPRINT,
                          measured_on=sess.held_on, measures={"Süre (sn)": 4.6}, deleted_at=datetime.now(UTC))
        inv = Invitation(club_id=a.id, email="davetli@example.org", role="coach", token_hash=hash_token(INVITE_TOKEN),
                         expires_at=datetime.now(UTC) + timedelta(days=5))
        db.add_all([res, res2, gone, inv])
        db.commit()
        out = {"a": a.id, "b": b, "mert": mert, "elif": ids["Elif"], "can": ids["Can"], "other": ids["other"],
               "session": sess.id, "session2": sess2.id, "result": res.id, "stamp": res.updated_at.isoformat(),
               "gone": gone.id, "invitation": inv.id, "parent": parent, "answers": answers}
    make_user("admin@example.org", memberships=[(a, "club_admin")])
    db = owner_session()
    club_b = db.get(Club, b)
    db.close()
    make_user("adminb@example.org", memberships=[(club_b, "club_admin")])
    coach = client_for("coach@example.org")
    r = coach.post(f"{V1}/clubs/{a.id}/studies", json={"name": "Gizli tez", "tests": [SPRINT], "times": ["Ön"]})
    out["study"], out["study_stamp"] = r.json()["id"], r.json()["updated_at"]
    r = coach.post(f"{V1}/clubs/{a.id}/session-drafts", json={"payload": {"tests": [SPRINT], "athletes": [str(out["can"])]}})
    out["draft"] = r.json()["id"]
    r = coach.post(f"{V1}/athletes/{mert}/interest-surveys", json=answers)
    assert r.status_code == 201, r.text
    out["survey"] = r.json()["id"]
    return {k: (v if isinstance(v, (dict, str)) else str(v)) for k, v in out.items()}, client_for


def club_requests(x: dict) -> list[tuple[str, str, str, str, object]]:
    """(en az rol, yöntem, şablon, sorgu, geçerli gövde). Şablondaki kimlikler A kulübünün gerçek kayıtlarıdır."""
    athlete = {"first_name": "Yeni", "last_name": "Kişi", "sex": "male", "birth_date": "2015-01-01", "height_cm": 140,
               "weight_kg": 32, "confirm_warnings": True}
    rows = {"columns": ["Ad", "Soyad", "Cinsiyet", "Yaş", "Boy", "Kilo"], "rows": [["Ab", "Cd", "Erkek", "11", "141", "33"]],
            "mapping": {"first_name": "Ad", "last_name": "Soyad", "sex": "Cinsiyet", "age": "Yaş", "height_cm": "Boy",
                        "weight_kg": "Kilo"}, "confirm_warnings": True}
    pick = {"test": SPRINT, "variable": "Süre (sn)"}
    who = {"group_a": [x["mert"]]}
    when = {"before": [x["session"]], "after": [x["session2"]]}
    fix = {"variable": "Süre (sn)", "value": "4,7"}
    csv = "QWQ7U295YWQKQWxpO1ZlbGkK"
    study = {"name": "Yeni tez", "tests": [SPRINT], "times": ["Ön"]}
    c, at = "/clubs/{club_id}", "/athletes/{athlete_id}"
    return [
        ("club_admin", "GET", c + "/members", "", None),
        ("club_admin", "GET", c + "/invitations", "", None),
        ("club_admin", "POST", c + "/invitations", "", {"email": "n@example.org", "role": "coach"}),
        ("club_admin", "POST", c + "/invitations/{invitation_id}/renew", "", None),
        ("club_admin", "PATCH", c + "/members/{user_id}", "", {"role": "parent"}),
        ("club_admin", "GET", c + "/retention", "", None),
        ("club_admin", "PUT", c + "/retention", "", {"retention_years": 5}),
        ("club_admin", "GET", at + "/impact", "", None),
        ("club_admin", "GET", at + "/personal-data", "", None),
        ("club_admin", "POST", at + "/merge/preview", "", {"source_id": x["can"]}),
        ("coach", "GET", c + "/athletes", "", None),
        ("coach", "POST", c + "/athletes", "", athlete),
        ("coach", "POST", c + "/athletes/check", "", athlete),
        ("coach", "GET", at, "", None),
        ("coach", "PUT", at, "", {**athlete, "first_name": "Mert", "last_name": "Demo"}),
        ("coach", "GET", at + "/results", "", None),
        ("coach", "GET", at + "/profile", "", None),
        ("coach", "GET", at + "/results-overview", "", None),
        ("coach", "POST", at + "/evaluate", "", {"test_name": SPRINT, "measured_on": "2026-10-01", "values": {"Süre (sn)": 4.5}}),
        ("coach", "POST", at + "/archive", "", None),
        ("coach", "POST", at + "/unarchive", "", None),
        ("coach", "GET", at + "/interest-surveys", "", None),
        ("coach", "POST", at + "/interest-surveys", "", x["answers"]),
        ("coach", "GET", at + "/reports/parent", "", None),
        ("coach", "GET", at + "/reports/coach", "", None),
        ("coach", "POST", c + "/athletes/import/parse", "", {"filename": "a.csv", "content_base64": csv}),
        ("coach", "POST", c + "/athletes/import/preview", "", rows),
        ("coach", "POST", c + "/athletes/import/commit", "", rows),
        ("coach", "GET", c + "/session-drafts", "", None),
        ("coach", "POST", c + "/session-drafts", "", {"payload": {"tests": [SPRINT], "athletes": [x["can"]]}}),
        ("coach", "GET", "/session-drafts/{draft_id}", "", None),
        ("coach", "PUT", "/session-drafts/{draft_id}", "", {"version": 1, "payload": {
            "tests": [SPRINT], "athletes": [x["can"]], "values": {x["can"]: {SPRINT: {"Süre (sn)": "4,9"}}}}}),
        ("coach", "POST", "/session-drafts/{draft_id}/check", "", None),
        ("coach", "POST", "/session-drafts/{draft_id}/submit", "", {"version": 2, "confirm_warnings": True}),
        ("coach", "GET", c + "/sessions", "", None),
        ("coach", "GET", "/sessions/{session_id}", "", None),
        ("coach", "GET", c + "/studies", "", None),
        ("coach", "POST", c + "/studies", "", study),
        ("coach", "GET", "/studies/{study_id}", "", None),
        ("coach", "PUT", "/studies/{study_id}", "", {**study, "name": "Gizli tez 2", "updated_at": x["study_stamp"]}),
        ("coach", "GET", c + "/results", "?session_id=" + x["session"], None),
        ("coach", "GET", c + "/change-log", "", None),
        ("coach", "POST", "/results/{result_id}/correct/preview", "", fix),
        ("coach", "POST", "/results/move/preview", "", {"result_ids": [x["result"]], "target_athlete_id": x["can"]}),
        ("coach", "GET", c + "/reports/club", "", None),
        ("coach", "POST", c + "/comparison/athletes/options", "", who),
        ("coach", "POST", c + "/comparison/athletes", "", {**who, **pick}),
        ("coach", "POST", c + "/comparison/athletes/export", "?format=csv", {**who, **pick}),
        ("coach", "POST", c + "/comparison/sessions/options", "", when),
        ("coach", "POST", c + "/comparison/sessions", "", {**when, **pick}),
        ("coach", "POST", c + "/comparison/sessions/export", "?format=csv", {**when, **pick}),
        ("coach", "GET", c + "/comparison/clubs/options", "", None),
        ("coach", "POST", c + "/comparison/clubs", "", pick),
        # Kaydı değiştirenler ve silenler sonda (yetkili denemesi sırayla yürür)
        ("coach", "POST", "/results/{result_id}/correct", "", {**fix, "expected_updated_at": x["stamp"]}),
        ("coach", "POST", "/results/move", "", {"result_ids": [x["result"]], "target_athlete_id": x["can"],
                                                 "expected": {x["result"]: x["stamp"]}}),
        ("coach", "POST", "/results/delete", "", {"result_ids": [x["result"]], "expected": {x["result"]: x["stamp"]}}),
        ("coach", "POST", "/results/restore", "", {"result_ids": [x["gone"]]}),
        ("coach", "DELETE", "/session-drafts/{draft_id}", "", None),
        ("coach", "DELETE", "/studies/{study_id}", "", None),
        ("coach", "DELETE", "/interest-surveys/{survey_id}", "", None),
        ("club_admin", "DELETE", c + "/invitations/{invitation_id}", "", None),
        ("club_admin", "DELETE", c + "/members/{user_id}", "", None),
        ("superadmin", "POST", at + "/transfer", "", {"club_id": x["b"]}),
        ("club_admin", "POST", at + "/merge", "", {"source_id": x["can"], "confirm_birth_date": True}),
        ("club_admin", "POST", at + "/anonymize", "", {"confirm": "Mert Demo"}),
    ]


def _url(template: str, query: str, x: dict) -> str:
    values = {"club_id": x["a"], "athlete_id": x["mert"], "user_id": x["parent"], "session_id": x["session"],
              "invitation_id": x["invitation"], "draft_id": x["draft"], "study_id": x["study"],
              "result_id": x["result"], "survey_id": x["survey"]}
    return V1 + template.format(**values) + query


TABLES = ("athletes", "test_sessions", "test_results", "studies", "interest_surveys", "guardianships", "session_drafts",
          "change_log", "memberships", "invitations", "clubs")


def _snapshot() -> dict[str, str]:
    with owner_session() as db:
        return {t: db.scalar(text(f"SELECT md5(coalesce(string_agg(x::text, '|' ORDER BY x::text), '')) FROM {t} x"))
                for t in TABLES}


# ── 1. Yetki matrisi ───────────────────────────────────────────────────────


def test_every_route_is_classified(app, full):
    x, _ = full
    known = {(m, V1 + t) for _, m, t, _, _ in club_requests(x)} | PUBLIC | ANY_USER
    routes = {(m.upper(), p) for p, ops in app.openapi()["paths"].items() for m in ops}
    rest = {(m, p) for m, p in routes - known
            if not p.startswith((f"{V1}/admin/", *ANY_USER_PREFIXES))}  # admin: test_admin.py
    assert not rest, f"yetki matrisine eklenmemiş uç: {sorted(rest)}"
    assert not known - routes


def test_only_public_routes_answer_without_a_session(app):
    c = TestClient(app, base_url="http://testserver")
    for path, ops in app.openapi()["paths"].items():
        url = re.sub(r"\{[^}]*\}", str(uuid.uuid4()), path)
        for method in ops:
            if (method.upper(), path) not in PUBLIC:
                assert c.request(method, url, json={}).status_code == 401, (method, path)


@pytest.mark.parametrize("who", ["anonim", "parent@example.org", "adminb@example.org", "coach@example.org"])
def test_matrix_denies_and_changes_nothing(full, app, who):
    x, client_for = full
    c = TestClient(app, base_url="http://testserver") if who == "anonim" else client_for(who)
    before = _snapshot()
    for need, method, template, query, body in club_requests(x):
        if who == "coach@example.org" and need == "coach":
            continue
        if who == "parent@example.org" and (method, template) == ("GET", "/clubs/{club_id}/athletes"):
            names = [i["first_name"] for i in c.get(_url(template, "", x)).json()["items"]]
            assert names == ["Elif"]  # yalnız kendi çocuğu
            continue
        r = c.request(method, _url(template, query, x), json=body)
        assert r.status_code in ((401,) if who == "anonim" else (403, 404)), (method, template, r.status_code, r.text[:200])
        assert "Mert" not in r.text and "Gizli" not in r.text
    assert _snapshot() == before


def test_matrix_requests_are_valid_for_the_right_role(full, app):
    """Olumlu denetim: tablodaki istekler yetkiliye çalışır (reddin nedeni bozuk istek değil, yetkidir)."""
    x, client_for = full
    make_user("root@example.org", superadmin=True)
    people = {"coach": client_for("coach@example.org"), "club_admin": client_for("admin@example.org"),
              "superadmin": client_for("root@example.org")}
    bad, moved = [], False
    for need, method, template, query, body in club_requests(x):
        if template in ("/athletes/{athlete_id}/transfer",):
            continue  # kaydı B'ye taşır; test_privacy.py'de denenir
        if template.startswith("/results") and body and "expected" in " ".join(body):
            with owner_session() as db:
                stamp = db.scalar(select(TestResult.updated_at).where(TestResult.id == uuid.UUID(x["result"]))).isoformat()
            body = {**body, **({"expected_updated_at": stamp} if "expected_updated_at" in body
                               else {"expected": {x["result"]: stamp}})}
        if method == "DELETE" and template.startswith("/session-drafts") or (template.endswith("/merge") and not moved):
            # Gönderilen taslak silinemez, açık taslaktaki sporcu birleştirilemez: yerine yeni taslak / temizlik.
            coach, club = people["coach"], f"{V1}/clubs/{x['a']}/session-drafts"
            if method == "DELETE":
                x = {**x, "draft": coach.post(club, json={"payload": {"tests": [SPRINT]}}).json()["id"]}
            else:
                moved = True
                for d in coach.get(club).json():
                    coach.delete(f"{V1}/session-drafts/{d['id']}")
        r = people[need].request(method, _url(template, query, x), json=body)
        if r.status_code >= 300:
            bad.append((method, template, r.status_code, r.text[:300]))
    # Kulüpler arası karşılaştırma onay ister: yetkili de olsa kapalıdır.
    allowed = {("POST", "/clubs/{club_id}/comparison/clubs")}
    assert not [b for b in bad if (b[0], b[1]) not in allowed], bad


# ── 2. Gövdede ve sorguda yabancı kimlik ───────────────────────────────────


def test_foreign_ids_in_body_or_query_are_refused(full):
    """B'nin yöneticisi kendi kulübünün uçlarına A'nın kimliklerini verir; A'nın yöneticisi B'nin sporcusunu."""
    x, client_for = full
    b, a = client_for("adminb@example.org"), client_for("admin@example.org")
    before = _snapshot()
    mine, pick = f"{V1}/clubs/{x['b']}", {"test": SPRINT, "variable": "Süre (sn)"}
    tries = [
        b.post(f"{mine}/comparison/athletes", json={"group_a": [x["mert"]], **pick}),
        b.post(f"{mine}/comparison/athletes/options", json={"group_a": [x["other"]], "session_ids": [x["session"]]}),
        b.post(f"{mine}/comparison/sessions", json={"before": [x["session"]], "after": [x["session2"]], **pick}),
        b.post(f"{mine}/studies", json={"name": "T", "tests": [SPRINT], "times": ["Ön"], "groups": ["G"],
                                        "assignments": {x["mert"]: "G"}}),
        b.post(f"{mine}/invitations", json={"email": "v@example.org", "role": "parent", "athlete_ids": [x["mert"]]}),
        b.patch(f"{mine}/members/{x['parent']}", json={"role": "coach"}),
        b.delete(f"{mine}/members/{x['parent']}"),
        b.delete(f"{mine}/invitations/{x['invitation']}"),
        b.post(f"{mine}/invitations/{x['invitation']}/renew"),
        b.post(f"{V1}/athletes/{x['other']}/merge", json={"source_id": x["mert"]}),
        a.post(f"{V1}/athletes/{x['mert']}/merge", json={"source_id": x["other"]}),
        a.post(f"{V1}/results/move", json={"result_ids": [x["result"]], "target_athlete_id": x["other"],
                                           "expected": {x["result"]: x["stamp"]}}),
        a.patch(f"{V1}/clubs/{x['a']}/members/{x['parent']}", json={"athlete_ids": [x["other"]]}),
    ]
    for i, r in enumerate(tries):
        assert r.status_code in (403, 404, 422), (i, r.status_code, r.text[:200])
        assert "Mert" not in r.text and "Yabancı" not in r.text
    r = b.get(f"{mine}/results?session_id={x['session']}")
    assert r.status_code in (404, 422) or r.json() == [] or r.json().get("items") == []
    r = b.get(f"{V1}/athletes/{x['other']}/results-overview?session_id={x['session']}")
    assert r.status_code == 404
    assert _snapshot() == before
    # Taslağa yabancı sporcu/çalışma yazılsa bile kayda dönüşmez
    r = b.post(f"{mine}/session-drafts", json={"payload": {
        "tests": [SPRINT], "athletes": [x["mert"]], "values": {x["mert"]: {SPRINT: {"Süre (sn)": "4,1"}}},
        "info": {"name": "Sızma", "held_on": "2026-11-01"}}})
    if r.status_code == 201:
        d = r.json()
        assert "Mert" not in r.text
        r = b.post(f"{V1}/session-drafts/{d['id']}/submit", json={"version": d["version"], "confirm_warnings": True})
    assert r.status_code == 422 and "Mert" not in r.text
    with owner_session() as db:
        assert db.scalar(select(func.count()).select_from(TestSession).where(TestSession.name == "Sızma")) == 0


def test_mass_assignment_is_refused(full):
    x, client_for = full
    a = client_for("admin@example.org")
    base = {"first_name": "Mert", "last_name": "Demo", "sex": "male", "age": 10, "height_cm": 140, "weight_kg": 33}
    for extra in ({"club_id": x["b"]}, {"id": x["other"]}, {"anonymized_at": None}, {"archived_at": None}):
        assert a.put(f"{V1}/athletes/{x['mert']}", json={**base, **extra}).status_code == 422
    for extra in ({"is_superadmin": True}, {"is_active": True}, {"password_hash": "x"}, {"email": "x@example.org"}):
        assert a.patch(f"{V1}/auth/me", json=extra).status_code == 422
    assert a.patch(f"{V1}/clubs/{x['a']}/members/{x['parent']}", json={"role": "super_admin"}).status_code == 422
    assert a.patch(f"{V1}/clubs/{x['a']}/members/{x['parent']}", json={"is_superadmin": True}).status_code == 422


# ── 3. CSRF, oturum, kaba kuvvet ───────────────────────────────────────────


def test_every_write_needs_csrf_and_own_origin(app, world):  # noqa: F811
    c = world[3]("coach@example.org")
    token = c.headers.pop("X-CSRF-Token")
    for path, ops in app.openapi()["paths"].items():
        url = re.sub(r"\{[^}]*\}", str(uuid.uuid4()), path)
        for method in ops:
            if method == "get" or (method.upper(), path) in PUBLIC:
                continue
            for headers in ({}, {"X-CSRF-Token": "0" * 64}, {"X-CSRF-Token": token, "Origin": "https://kotu.example"},
                            {"X-CSRF-Token": token, "Origin": "null"}):
                r = c.request(method, url, json={}, headers=headers)
                assert r.status_code == 403, (method, path, headers)
                assert r.json()["error"]["code"] in ("auth.csrf_failed", "auth.origin_rejected")


def test_session_fixation_and_token_handling(app):
    make_user()
    c = TestClient(app, base_url="http://testserver")
    planted = "a" * 43
    c.cookies.set("pf_session", planted)
    assert c.get(f"{V1}/auth/me").status_code == 401
    login(c, "user@example.org")
    first = [k.value for k in c.cookies.jar if k.name == "pf_session" and k.value != planted]
    assert len(first) == 1 and len(first[0]) >= 43  # yerleştirilen kimlik benimsenmez
    # Belirteç yalnız çerezde ya da Authorization'da: adreste kabul edilmez
    bare = TestClient(app, base_url="http://testserver")
    assert bare.get(f"{V1}/auth/me?token={first[0]}&access_token={first[0]}").status_code == 401
    assert bare.get(f"{V1}/auth/me", headers={"Authorization": f"Basic {first[0]}"}).status_code == 401
    # Veritabanında belirtecin kendisi yoktur
    with owner_session() as db:
        dump = db.scalar(text("SELECT string_agg(s::text, '') FROM auth_sessions s"))
        assert first[0] not in dump and db.scalar(select(func.count()).select_from(AuthSession)) == 1


def test_password_change_counts_wrong_attempts(app):
    """Çalınmış açık oturumla şimdiki parola sınırsız denenemez."""
    make_user()
    c = login(TestClient(app, base_url="http://testserver"), "user@example.org")
    limit = get_settings().login_max_failures_per_account
    body = {"current_password": "yanlis-parola", "new_password": "Baska-Uzun-Parola-7"}
    assert [c.post(f"{V1}/auth/password", json=body).status_code for _ in range(limit + 1)] == [400] * limit + [429]
    assert c.post(f"{V1}/auth/password", json={**body, "current_password": PASSWORD}).status_code == 429


def test_lockout_holds_under_parallel_attempts(app):
    make_user()
    limit, n, codes = get_settings().login_max_failures_per_account, 24, []
    gate = threading.Barrier(n)

    def attempt(i):
        c = TestClient(app, base_url="http://testserver")
        gate.wait()
        codes.append(c.post(f"{V1}/auth/login", json={"email": "user@example.org", "password": f"yanlis-{i}"}).status_code)

    threads = [threading.Thread(target=attempt, args=(i,)) for i in range(n)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(set(codes)) == [401, 429] and codes.count(401) == limit
    with owner_session() as db:
        assert db.scalar(select(func.count()).select_from(LoginAttempt)) == limit


def test_common_passwords_are_refused(app):
    make_user()
    c = login(TestClient(app, base_url="http://testserver"), "user@example.org")
    for weak in ("1234567890", "qwertyuiop", "Password123", "galatasaray", "1q2w3e4r5t", "QWERTYUIOP"):
        r = c.post(f"{V1}/auth/password", json={"current_password": PASSWORD, "new_password": weak})
        assert r.status_code == 422, weak
        assert {"field": "new_password", "type": "password.too_common"} in r.json()["error"]["details"]["fields"], weak


# ── 4. Düşmanca girdi ──────────────────────────────────────────────────────

HOSTILE = ["\x00", "a\x00b", "' OR 1=1 --", "'; DROP TABLE athletes; --", "<script>alert(1)</script>", "{{7*7}}",
           "../../etc/passwd", "%00", "\ud83d", "\u202e" + "x" * 90, "=cmd|' /C calc'!A0", "NaN", "1e999", "-1"]


def _params(op, value):
    return {p["name"]: value for p in op.get("parameters", []) if p["in"] == "query"}


def test_hostile_input_never_breaks_the_server(full, app):
    """Bütün GET sorguları ve yollar × düşmanca metin: 5xx yok, iç ayrıntı sızmaz."""
    x, client_for = full
    make_user("root@example.org", superadmin=True)
    c = client_for("root@example.org")
    for path, ops in app.openapi()["paths"].items():
        for value in HOSTILE:
            safe = value.encode("utf-8", "replace").decode()
            if "get" in ops:
                url = path if "{" not in path else _url(path.removeprefix(V1), "", {**x, "run_id": x["study"]}) \
                    if all(k in URL_KEYS for k in re.findall(r"\{(\w+)\}", path)) else re.sub(r"\{[^}]*\}", "1", path)
                if (query := _params(ops["get"], safe)):
                    for name in query:  # tek tek: birinin 422'si öbürünü gizlemesin
                        r = c.get(url, params={**{k: v for k, v in GOOD_QUERY.items() if k in query}, name: safe})
                        assert r.status_code < 500, (path, name, value, r.text[:300])
            if "{" in path:
                for method in ops:
                    r = c.request(method, re.sub(r"\{[^}]*\}", quote(safe, safe=""), path), json={})
                    assert r.status_code < 500, (method, path, value, r.text[:300])


URL_KEYS = {"club_id", "athlete_id", "user_id", "session_id", "invitation_id", "draft_id", "study_id", "result_id", "survey_id"}
GOOD_QUERY = {"test_name": SPRINT, "variable": "Süre (sn)", "age": "10", "sex": "male", "value": "4.5", "name": SPRINT,
              "lang": "tr"}


def test_hostile_text_in_bodies_never_breaks_the_server(full):
    """Geçerli gövdelerdeki her metin alanı tek tek düşmanca metinle değiştirilir."""
    x, client_for = full
    clients = {"coach": client_for("coach@example.org"), "club_admin": client_for("admin@example.org")}

    def variants(node, value):
        if isinstance(node, str):
            yield value
        elif isinstance(node, dict):
            for k, v in node.items():
                for new in variants(v, value):
                    yield {**node, k: new}
        elif isinstance(node, list):
            for i, v in enumerate(node):
                for new in variants(v, value):
                    yield [*node[:i], new, *node[i + 1:]]

    for need, method, template, query, body in club_requests(x):
        if not isinstance(body, dict) or need == "superadmin" or template.endswith(("/anonymize", "/merge")):
            continue
        for value in ("\x00", "a\x00b", "\ud83d", "'; DROP TABLE athletes; --", "<img src=x onerror=alert(1)>"):
            for v in variants({k: b for k, b in body.items() if k not in ("answers",)}, value):
                r = clients[need].request(method, _url(template, query, x), content=json.dumps({**body, **v}),
                                          headers={"Content-Type": "application/json"})
                assert r.status_code < 500, (method, template, repr(value), str(v)[:200], r.text[:200])


def test_stored_markup_is_escaped_in_reports_and_neutral_in_csv(full):
    x, client_for = full
    coach = client_for("coach@example.org")
    evil = "<script>alert(1)</script>"
    r = coach.put(f"{V1}/athletes/{x['mert']}", json={
        "first_name": evil, "last_name": "=2+5", "sex": "male", "birth_date": "2015-01-01", "height_cm": 140,
        "weight_kg": 32, "group_name": evil, "confirm_warnings": True})
    assert r.status_code == 200, r.text
    for lang in ("tr", "ar"):
        for kind in ("parent", "coach"):
            r = coach.get(f"{V1}/athletes/{x['mert']}/reports/{kind}?lang={lang}")
            assert r.status_code == 200 and "<script" not in r.text.lower()
            assert "default-src 'none'" in r.headers["content-security-policy"]
    r = coach.get(f"{V1}/clubs/{x['a']}/reports/club?roster=true")
    assert r.status_code == 200 and "<script" not in r.text.lower()
    r = coach.post(f"{V1}/clubs/{x['a']}/comparison/athletes/export?format=csv",
                   json={"group_a": [x["mert"]], "test": SPRINT, "variable": "Süre (sn)"})
    assert r.status_code == 200
    assert not re.search(r"(^|;)\"?[=+@]", r.content.decode("utf-8-sig"), re.M)


def test_method_and_type_confusion(full):
    x, client_for = full
    c = client_for("coach@example.org")
    url = f"{V1}/clubs/{x['a']}/athletes"
    for body in (b"", b"[]", b"null", b"{", b"\xff\xfe", b"[" * 5000):
        r = c.post(url, content=body, headers={"Content-Type": "application/json"})
        assert r.status_code in (400, 422), body[:10]
    assert c.post(url, content=b"first_name=a", headers={"Content-Type": "application/x-www-form-urlencoded"}).status_code == 422
    assert c.request("TRACE", url).status_code == 405
    # Yöntem değiştirme başlığı etkisiz
    r = c.get(url, headers={"X-HTTP-Method-Override": "DELETE"})
    assert r.status_code == 200


def test_old_attempts_and_dead_sessions_are_purged_on_login(app):
    user = make_user()
    old = datetime.now(UTC) - timedelta(days=40)
    with owner_session() as db:
        db.add_all([LoginAttempt(email="eski@example.org", ip="203.0.113.9", succeeded=False, created_at=old),
                    LoginAttempt(email="yeni@example.org", succeeded=False),
                    AuthSession(user_id=user.id, token_hash=b"0" * 32, client="web", last_seen_at=old, expires_at=old)])
        db.commit()
    login(TestClient(app, base_url="http://testserver"), "user@example.org")
    with owner_session() as db:
        assert set(db.scalars(select(LoginAttempt.email))) == {"yeni@example.org", "user@example.org"}
        assert db.scalar(select(func.count()).select_from(AuthSession)) == 1


def _xlsx(parts: dict[str, bytes]) -> bytes:
    import openpyxl

    src, out = io.BytesIO(), io.BytesIO()
    wb = openpyxl.Workbook()
    wb.active.append(["Ad", "Soyad"])
    wb.active.append(["Ali", "Veli"])
    wb.save(src)
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n in a.namelist():
            if n not in parts:
                z.writestr(n, a.read(n))
        for n, data in parts.items():
            z.writestr(n, data)
    return out.getvalue()


def test_malicious_spreadsheets_are_refused_quickly(world):  # noqa: F811
    a, _, _, client_for = world
    coach = client_for("coach@example.org")
    laughs = "".join(f'<!ENTITY a{i} "{f"&a{i - 1};" * 10}">' for i in range(1, 10))
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    cell = '<row r="1"><c r="A1" t="inlineStr"><is><t>%s</t></is></c></row><row r="2"><c r="A2" t="inlineStr"><is><t>x</t></is></c></row>'
    sheet = "xl/worksheets/sheet1.xml"
    files = {
        "varlık genişletme": {sheet: f'<!DOCTYPE x [<!ENTITY a0 "ha">{laughs}]><worksheet {ns}><sheetData>{cell % "&a9;"}</sheetData></worksheet>'.encode()},
        "dış varlık": {sheet: f'<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><worksheet {ns}><sheetData>{cell % "&e;"}</sheetData></worksheet>'.encode()},
        "zip bombası": {sheet: b"<worksheet>" + b" " * (60 << 20)},
        "makro": {"xl/vbaProject.bin": b"x"},
    }
    for name, parts in files.items():
        t = time.monotonic()
        r = coach.post(f"{V1}/clubs/{a.id}/athletes/import/parse", json={
            "filename": "a.xlsx", "content_base64": base64.b64encode(_xlsx(parts)).decode()})
        assert r.status_code == 422, (name, r.status_code, r.text[:200])
        assert "root:" not in r.text and time.monotonic() - t < 5, name
    ok = coach.post(f"{V1}/clubs/{a.id}/athletes/import/parse", json={
        "filename": "a.xlsx", "content_base64": base64.b64encode(_xlsx({})).decode()})
    assert ok.status_code == 200
