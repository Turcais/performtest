"""Kimlik doğrulama ve oturum güvenliği."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from performetre_api.config import Settings
from performetre_api.db import get_engine

from .conftest import PASSWORD, audit_actions, login, make_user


def test_health_is_public_and_minimal(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert set(r.json()) == {"status", "version"}


def test_security_headers(client):
    h = client.get("/api/v1/health").headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "no-referrer"
    assert "default-src 'none'" in h["content-security-policy"]
    assert h["cache-control"] == "no-store"
    assert len(h["x-request-id"]) >= 8


def test_web_login_sets_httponly_cookie_and_returns_no_token(client):
    make_user("a@example.org")
    r = client.post("/api/v1/auth/login", json={"email": "A@Example.org", "password": PASSWORD})
    assert r.status_code == 200
    assert r.json()["token"] is None
    set_cookie = ";".join(r.headers.get_list("set-cookie"))
    assert "pf_session=" in set_cookie and "HttpOnly" in set_cookie and "SameSite=lax" in set_cookie
    assert client.get("/api/v1/auth/me").json()["email"] == "a@example.org"
    assert "auth.login" in audit_actions("success")


@pytest.mark.parametrize("email,password", [("a@example.org", "wrong-password"), ("nobody@example.org", PASSWORD)])
def test_bad_credentials_same_response(client, email, password):
    make_user("a@example.org")
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "auth.invalid_credentials"


def test_inactive_user_cannot_login_and_is_indistinguishable(client):
    make_user("off@example.org", active=False)
    r = client.post("/api/v1/auth/login", json={"email": "off@example.org", "password": PASSWORD})
    assert r.status_code == 401 and r.json()["error"]["code"] == "auth.invalid_credentials"


def test_account_lockout_after_repeated_failures(client):
    make_user("a@example.org")
    for _ in range(5):
        client.post("/api/v1/auth/login", json={"email": "a@example.org", "password": "nope-nope-nope"})
    r = client.post("/api/v1/auth/login", json={"email": "a@example.org", "password": PASSWORD})
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "auth.locked"
    assert int(r.headers["retry-after"]) > 0


def test_unknown_fields_rejected_on_login(client):
    r = client.post("/api/v1/auth/login", json={"email": "a@example.org", "password": "x", "is_superadmin": True})
    assert r.status_code == 422


def test_cookie_post_without_csrf_rejected(client):
    make_user("a@example.org")
    login(client, "a@example.org")
    del client.headers["X-CSRF-Token"]
    r = client.post("/api/v1/auth/logout")
    assert r.status_code == 403 and r.json()["error"]["code"] == "auth.csrf_failed"
    client.headers["X-CSRF-Token"] = "0" * 64
    assert client.post("/api/v1/auth/logout").status_code == 403


def test_cookie_post_from_foreign_origin_rejected(client):
    make_user("a@example.org")
    login(client, "a@example.org")
    r = client.post("/api/v1/auth/logout", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "auth.origin_rejected"


def test_login_from_foreign_origin_rejected_before_password_check(client):
    """Giriş CSRF'i: yabancı köken parolayı denetletemez, kilit sayacını da ilerletemez."""
    make_user("a@example.org")
    for _ in range(6):
        r = client.post("/api/v1/auth/login", json={"email": "a@example.org", "password": PASSWORD},
                        headers={"Origin": "https://evil.example"})
        assert r.status_code == 403 and r.json()["error"]["code"] == "auth.origin_rejected"
        assert "set-cookie" not in r.headers
    # Kendi kökeninden (ya da Origin göndermeyen mobil istemciden) giriş etkilenmez.
    ok = client.post("/api/v1/auth/login", json={"email": "a@example.org", "password": PASSWORD},
                     headers={"Origin": "http://testserver"})
    assert ok.status_code == 200


def test_logout_invalidates_session_server_side(client):
    make_user("a@example.org")
    login(client, "a@example.org")
    stolen = client.cookies["pf_session"]
    assert client.post("/api/v1/auth/logout").status_code == 204
    # Çalınmış çerez çıkıştan sonra işe yaramaz.
    r = client.get("/api/v1/auth/me", cookies={"pf_session": stolen})
    assert r.status_code == 401


def test_mobile_login_bearer_token_no_csrf_needed(client):
    make_user("m@example.org")
    r = client.post("/api/v1/auth/login", json={"email": "m@example.org", "password": PASSWORD, "client": "mobile"})
    token = r.json()["token"]
    assert token and "set-cookie" not in r.headers
    client.cookies.clear()
    auth = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/auth/me", headers=auth).status_code == 200
    assert client.post("/api/v1/auth/logout", headers=auth).status_code == 204
    assert client.get("/api/v1/auth/me", headers=auth).status_code == 401


def test_idle_session_expires(client):
    make_user("a@example.org")
    login(client, "a@example.org")
    with get_engine().begin() as con:
        con.execute(text("UPDATE auth_sessions SET last_seen_at = now() - interval '13 hours'"))
    assert client.get("/api/v1/auth/me").status_code == 401
    with get_engine().connect() as con:
        assert con.execute(text("SELECT count(*) FROM auth_sessions")).scalar() == 0


def test_mobile_session_survives_a_few_offline_days(client):
    make_user("m@example.org")
    r = client.post("/api/v1/auth/login", json={"email": "m@example.org", "password": PASSWORD, "client": "mobile"})
    auth = {"Authorization": f"Bearer {r.json()['token']}"}
    for days, status in ((6, 200), (8, 401)):
        with get_engine().begin() as con:
            con.execute(text("UPDATE auth_sessions SET last_seen_at = now() - make_interval(days => :d)"), {"d": days})
        assert client.get("/api/v1/auth/me", headers=auth).status_code == status


def test_absolute_session_expiry(client):
    make_user("a@example.org")
    login(client, "a@example.org")
    with get_engine().begin() as con:
        con.execute(text("UPDATE auth_sessions SET expires_at = now() - interval '1 second'"))
    assert client.get("/api/v1/auth/me").status_code == 401


def test_superadmin_session_is_short(client):
    make_user("root@example.org", superadmin=True)
    r = client.post("/api/v1/auth/login", json={"email": "root@example.org", "password": PASSWORD})
    expires = datetime.fromisoformat(r.json()["expires_at"])
    assert expires - datetime.now(UTC) <= timedelta(hours=12, minutes=1)


def test_profile_update_rejects_privilege_fields(client):
    make_user("a@example.org")
    login(client, "a@example.org")
    r = client.patch("/api/v1/auth/me", json={"is_superadmin": True})
    assert r.status_code == 422
    r = client.patch("/api/v1/auth/me", json={"preferred_locale": "ar", "full_name": "Yeni Ad"})
    assert r.status_code == 200 and r.json()["preferred_locale"] == "ar"
    assert client.patch("/api/v1/auth/me", json={"preferred_locale": "xx"}).status_code == 422


def test_password_change_policy_and_revokes_other_sessions(client, app):
    from fastapi.testclient import TestClient

    make_user("a@example.org")
    other = TestClient(app)
    login(other, "a@example.org")
    login(client, "a@example.org")

    r = client.post("/api/v1/auth/password", json={"current_password": "wrong", "new_password": "Another-Strong-Pass-1"})
    assert r.status_code == 400
    r = client.post("/api/v1/auth/password", json={"current_password": PASSWORD, "new_password": "short"})
    assert r.status_code == 422
    assert {"field": "new_password", "type": "password.too_short"} in r.json()["error"]["details"]["fields"]

    r = client.post("/api/v1/auth/password", json={"current_password": PASSWORD, "new_password": "Another-Strong-Pass-1"})
    assert r.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 200  # bu oturum kalır
    assert other.get("/api/v1/auth/me").status_code == 401  # öteki kapandı


def test_must_change_password_blocks_everything_else(client):
    make_user("tmp@example.org", superadmin=True, must_change=True)
    login(client, "tmp@example.org")
    assert client.get("/api/v1/auth/me").status_code == 200
    r = client.get("/api/v1/admin/users")
    assert r.status_code == 403 and r.json()["error"]["code"] == "auth.password_change_required"
    client.post("/api/v1/auth/password", json={"current_password": PASSWORD, "new_password": "Brand-New-Secret-77"})
    assert client.get("/api/v1/admin/users").status_code == 200


def test_cannot_revoke_someone_elses_session(client, app):
    from fastapi.testclient import TestClient

    make_user("a@example.org")
    make_user("b@example.org")
    other = login(TestClient(app), "b@example.org")
    b_session = other.get("/api/v1/auth/sessions").json()[0]["id"]
    login(client, "a@example.org")
    assert client.delete(f"/api/v1/auth/sessions/{b_session}").status_code == 404
    assert other.get("/api/v1/auth/me").status_code == 200


def test_audit_log_is_append_only():
    """İki katman: uygulama rolünün UPDATE/DELETE yetkisi yok; tablo sahibine de tetikleyici izin vermez."""
    from performetre_api.db import new_session
    from performetre_api.models import AuditEvent

    from .conftest import owner_session

    db = new_session()
    db.add(AuditEvent(action="x", outcome="success"))
    db.commit()
    for sql in ("DELETE FROM audit_events", "UPDATE audit_events SET action = 'y'"):
        with pytest.raises(Exception, match="permission denied"):
            db.execute(text(sql))
        db.rollback()
    db.close()

    owner = owner_session()
    try:
        for sql in ("DELETE FROM audit_events", "UPDATE audit_events SET action = 'y'"):
            with pytest.raises(Exception, match="append-only"):
                owner.execute(text(sql))
            owner.rollback()
    finally:
        owner.close()


@pytest.mark.parametrize(
    "overrides,fragment",
    [
        ({}, "SECRET_KEY"),
        ({"secret_key": "x" * 40}, "DATABASE_URL"),
        ({"secret_key": "x" * 40, "database_url": "postgresql+psycopg://u:p@db/x"}, "CORS_ORIGINS"),
        ({"secret_key": "x" * 40, "database_url": "postgresql+psycopg://u:p@db/x", "cors_origins": ["*"]}, "'*'"),
        ({"secret_key": "x" * 40, "database_url": "postgresql+psycopg://u:p@db/x", "cors_origins": ["https://a.b"],
          "cookie_secure": False}, "COOKIE_SECURE"),
    ],
)
def test_production_refuses_insecure_config(monkeypatch, overrides, fragment):
    for var in ("PERFORMETRE_SECRET_KEY", "PERFORMETRE_DATABASE_URL", "PERFORMETRE_CORS_ORIGINS", "PERFORMETRE_COOKIE_SECURE"):
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(ValueError, match=fragment):
        Settings(env="production", _env_file=None, **overrides)
