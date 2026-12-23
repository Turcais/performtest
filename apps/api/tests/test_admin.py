"""Yönetim uçları: yetki matrisi, kilitlenme korumaları, kulüpler, denetim."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text


from .conftest import PASSWORD, audit_actions, login, make_club, make_user, owner_session

ADMIN_ENDPOINTS = [
    *((m, "/api/v1/admin/catalog" + p) for m, p in (
        ("GET", "/draft"), ("POST", "/discard"), ("GET", "/tests"), ("GET", "/test"), ("POST", "/test"), ("PUT", "/test"),
        ("POST", "/test/revert"), ("GET", "/norms"), ("GET", "/norm"), ("GET", "/norm/table"), ("POST", "/norm/parse"),
        ("PUT", "/norm"), ("POST", "/norm/revert"), ("POST", "/publish"), ("GET", "/releases"),
        ("POST", "/releases/0/restore"))),
    *((m, "/api/v1/admin/texts" + p) for m, p in (
        ("GET", "/overview"), ("GET", ""), ("GET", "/entry"), ("PUT", "/entry"), ("POST", "/review"), ("GET", "/export"),
        ("POST", "/import"))),
    *((m, "/api/v1/admin/system" + p) for m, p in (
        ("GET", "/health"), ("PUT", "/brand"), ("PUT", "/brand/logo"), ("DELETE", "/brand/logo"), ("GET", "/smtp"),
        ("PUT", "/smtp"), ("POST", "/smtp/test"), ("GET", "/features"), ("PUT", "/features"), ("GET", "/backups"),
        ("PUT", "/backups/config"), ("POST", "/backups"),
        ("POST", "/backups/00000000-0000-0000-0000-000000000000/download"))),
    ("POST", "/api/v1/admin/users/00000000-0000-0000-0000-000000000000/impersonate"),
    ("GET", "/api/v1/admin/overview"),
    ("GET", "/api/v1/admin/users"),
    ("POST", "/api/v1/admin/users"),
    ("PATCH", "/api/v1/admin/users/00000000-0000-0000-0000-000000000000"),
    ("PUT", "/api/v1/admin/users/00000000-0000-0000-0000-000000000000/memberships"),
    ("POST", "/api/v1/admin/users/00000000-0000-0000-0000-000000000000/revoke-sessions"),
    ("POST", "/api/v1/admin/users/00000000-0000-0000-0000-000000000000/reset-password"),
    ("POST", "/api/v1/admin/users/00000000-0000-0000-0000-000000000000/reset-mfa"),
    ("POST", "/api/v1/admin/users/00000000-0000-0000-0000-000000000000/anonymize"),
    ("GET", "/api/v1/admin/clubs"),
    ("POST", "/api/v1/admin/clubs"),
    ("PATCH", "/api/v1/admin/clubs/00000000-0000-0000-0000-000000000000"),
    ("GET", "/api/v1/admin/audit"),
    ("GET", "/api/v1/admin/audit/export"),
]


@pytest.mark.parametrize("method,path", ADMIN_ENDPOINTS)
def test_admin_requires_authentication(client, method, path):
    r = client.request(method, path, json={})
    assert r.status_code == 401


@pytest.mark.parametrize("role", ["club_admin", "coach", "parent"])
@pytest.mark.parametrize("method,path", ADMIN_ENDPOINTS)
def test_admin_forbidden_for_club_roles(client, method, path, role):
    club = make_club()
    make_user("u@example.org", memberships=[(club, role)])
    login(client, "u@example.org")
    r = client.request(method, path, json={})
    assert r.status_code == 403
    assert audit_actions("denied") == ["auth.denied"]


def test_route_inventory_is_covered(app):
    """Yeni bir /admin ucu eklenip bu dosyadaki yetki testine eklenmezse test kırılır."""
    zero = "00000000-0000-0000-0000-000000000000"
    routes = {
        (method.upper(), path.replace("{user_id}", zero).replace("{club_id}", zero).replace("{run_id}", zero)
         .replace("{release_id}", "0"))
        for path, ops in app.openapi()["paths"].items() if path.startswith("/api/v1/admin")
        for method in ops
    }
    assert routes == set(ADMIN_ENDPOINTS)


@pytest.fixture
def admin(client) -> TestClient:
    make_user("root@example.org", superadmin=True)
    return login(client, "root@example.org")


def test_create_user_flow_with_temporary_password(admin, app):
    club = make_club()
    r = admin.post("/api/v1/admin/users", json={
        "email": "Coach@Example.org", "full_name": "Koç Bir",
        "memberships": [{"club_id": str(club.id), "role": "coach"}],
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["user"]["email"] == "coach@example.org"
    assert body["user"]["must_change_password"] is True
    assert body["user"]["memberships"][0]["role"] == "coach"
    temp = body["temporary_password"]
    assert len(temp) == 19

    coach = login(TestClient(app), "coach@example.org", temp)
    assert coach.get("/api/v1/dashboard").json()["error"]["code"] == "auth.password_change_required"

    assert admin.post("/api/v1/admin/users", json={"email": "coach@example.org", "full_name": "X"}).status_code == 409
    assert "admin.user_create" in audit_actions("success")


def test_create_user_rejects_unknown_fields_and_archived_club(admin):
    club = make_club()
    r = admin.post("/api/v1/admin/users", json={"email": "x@example.org", "full_name": "X", "password_hash": "x"})
    assert r.status_code == 422
    admin.patch(f"/api/v1/admin/clubs/{club.id}", json={"archived": True})
    r = admin.post("/api/v1/admin/users", json={"email": "x@example.org", "full_name": "X",
                                                "memberships": [{"club_id": str(club.id), "role": "coach"}]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "admin.club_not_found"


def test_cannot_demote_self_or_remove_last_superadmin(admin, client):
    me = admin.get("/api/v1/auth/me").json()
    r = admin.patch(f"/api/v1/admin/users/{me['id']}", json={"is_superadmin": False})
    assert r.status_code == 409 and r.json()["error"]["code"] == "admin.cannot_demote_self"
    r = admin.patch(f"/api/v1/admin/users/{me['id']}", json={"is_active": False})
    assert r.status_code == 409


def test_last_superadmin_guard_when_two_exist(admin):
    other = make_user("root2@example.org", superadmin=True)
    r = admin.patch(f"/api/v1/admin/users/{other.id}", json={"is_superadmin": False})
    assert r.status_code == 200 and r.json()["is_superadmin"] is False


def test_deactivation_and_role_change_kill_sessions(admin, app):
    user = make_user("u@example.org")
    victim = login(TestClient(app), "u@example.org")
    assert admin.patch(f"/api/v1/admin/users/{user.id}", json={"is_active": False}).status_code == 200
    assert victim.get("/api/v1/auth/me").status_code == 401


def test_memberships_replace_and_duplicates(admin):
    a, b = make_club("a", "A"), make_club("b", "B")
    user = make_user("u@example.org", memberships=[(a, "parent")])
    r = admin.put(f"/api/v1/admin/users/{user.id}/memberships",
                  json={"memberships": [{"club_id": str(b.id), "role": "club_admin"}]})
    assert [m["club"]["code"] for m in r.json()["memberships"]] == ["b"]
    r = admin.put(f"/api/v1/admin/users/{user.id}/memberships", json={"memberships": [
        {"club_id": str(a.id), "role": "coach"}, {"club_id": str(a.id), "role": "parent"}]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "admin.duplicate_membership"
    r = admin.put(f"/api/v1/admin/users/{user.id}/memberships", json={"memberships": [
        {"club_id": str(a.id), "role": "owner"}]})
    assert r.status_code == 422


def test_reset_password_forces_change_and_kills_sessions(admin, app):
    user = make_user("u@example.org")
    victim = login(TestClient(app), "u@example.org")
    temp = admin.post(f"/api/v1/admin/users/{user.id}/reset-password").json()["temporary_password"]
    assert victim.get("/api/v1/auth/me").status_code == 401
    fresh = TestClient(app)
    assert fresh.post("/api/v1/auth/login", json={"email": "u@example.org", "password": PASSWORD}).status_code == 401
    assert fresh.post("/api/v1/auth/login", json={"email": "u@example.org", "password": temp}).json()["user"]["must_change_password"]


def test_user_search_escapes_like_wildcards(admin):
    make_user("percent@example.org")
    r = admin.get("/api/v1/admin/users", params={"q": "%"})
    assert r.json()["total"] == 0
    assert admin.get("/api/v1/admin/users", params={"q": "percent"}).json()["total"] == 1


def test_club_slug_generation_and_archive(admin):
    r = admin.post("/api/v1/admin/clubs", json={"name": "Çağlayan Spor Kulübü", "city": "İzmir"})
    assert r.status_code == 201 and r.json()["code"] == "caglayan-spor-kulubu"
    r2 = admin.post("/api/v1/admin/clubs", json={"name": "Çağlayan Spor Kulübü"})
    assert r2.json()["code"] == "caglayan-spor-kulubu-2"
    assert admin.post("/api/v1/admin/clubs", json={"name": "X", "code": "caglayan-spor-kulubu"}).status_code == 409
    assert admin.post("/api/v1/admin/clubs", json={"name": "X", "code": "Bad Code"}).status_code == 422
    club_id = r.json()["id"]
    assert admin.patch(f"/api/v1/admin/clubs/{club_id}", json={"archived": True}).json()["archived_at"]
    codes = [c["code"] for c in admin.get("/api/v1/admin/clubs").json()]
    assert "caglayan-spor-kulubu" not in codes
    codes = [c["code"] for c in admin.get("/api/v1/admin/clubs", params={"include_archived": True}).json()]
    assert "caglayan-spor-kulubu" in codes


def test_audit_pagination_and_filters(admin):
    for i in range(5):
        admin.post("/api/v1/admin/clubs", json={"name": f"Kulüp {i}"})
    page = admin.get("/api/v1/admin/audit", params={"limit": 3, "action": "admin.club"}).json()
    assert len(page["items"]) == 3 and page["next_before_id"]
    rest = admin.get("/api/v1/admin/audit", params={"limit": 3, "action": "admin.club",
                                                    "before_id": page["next_before_id"]}).json()
    assert len(rest["items"]) == 2 and rest["next_before_id"] is None


def test_dashboard_overview_only_for_superadmin(admin, app):
    assert admin.get("/api/v1/dashboard").json()["overview"]["users_active"] == 1
    make_user("c@example.org")
    coach = login(TestClient(app), "c@example.org")
    body = coach.get("/api/v1/dashboard").json()
    assert body["overview"] is None
    assert all(e["actor_email"] == "c@example.org" for e in body["recent_activity"])


def test_overview_security_counts_come_from_audit_log(admin, app):
    """Başarısız giriş ve reddedilen erişim denetim kaydından sayılır; kilit sayacı temizlense de kaybolmaz."""
    make_user("c@example.org")
    anon = TestClient(app)
    for _ in range(2):
        r = anon.post("/api/v1/auth/login", json={"email": "c@example.org", "password": "yanlis-parola-123"})
        assert r.status_code == 401
    coach = login(TestClient(app), "c@example.org")
    assert coach.get("/api/v1/admin/overview").status_code == 403
    with owner_session() as db:  # TRUNCATE yalnız tablo sahibine açık
        db.execute(text("TRUNCATE login_attempts"))
        db.commit()
    ov = admin.get("/api/v1/admin/overview").json()
    assert ov["failed_logins_24h"] == 2
    assert ov["denied_24h"] == 1
