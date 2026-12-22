"""İki adımlı doğrulama: kurulum, giriş, tek kullanım, kurtarma kodu, zorunluluk, sıfırlama."""
from __future__ import annotations

import base64
import time

import pytest
from pydantic import ValidationError
from sqlalchemy import text

from performetre_api.config import Settings, get_settings
from performetre_api.db import get_engine
from performetre_api.security import totp

from .conftest import PASSWORD, audit_actions, login, make_club, make_user

LOGIN = "/api/v1/auth/login"
MFA = "/api/v1/auth/mfa"


def _secret(b32: str) -> bytes:
    return base64.b32decode(b32 + "=" * (-len(b32) % 8))


def _code(secret: bytes, offset: int = 0) -> str:
    return totp.code_at(secret, totp.current_step() + offset)


def _forget_used_step() -> None:
    """Zamanın ilerlemesini beklemeden yeni kod kullanabilmek için."""
    with get_engine().begin() as con:
        con.execute(text("UPDATE users SET totp_last_step = NULL"))


def _enable(client) -> tuple[bytes, list[str]]:
    r = client.post(f"{MFA}/setup", json={"password": PASSWORD})
    assert r.status_code == 200, r.text
    secret = _secret(r.json()["secret"])
    r = client.post(f"{MFA}/confirm", json={"code": _code(secret)})
    assert r.status_code == 200, r.text
    _forget_used_step()
    return secret, r.json()["recovery_codes"]


@pytest.mark.parametrize("t,expected", [(59, "287082"), (1111111109, "081804"), (1234567890, "005924"),
                                        (20000000000, "353130")])
def test_rfc6238_vectors(t, expected):
    assert totp.code_at(b"12345678901234567890", t // 30) == expected


def test_secret_is_encrypted_and_bound_to_user(client):
    u = make_user("a@example.org")
    login(client, "a@example.org")
    secret, codes = _enable(client)
    with get_engine().connect() as con:
        blob = bytes(con.execute(text("SELECT totp_secret FROM users")).scalar_one())
        hashes = [bytes(h) for h in con.execute(text("SELECT code_hash FROM recovery_codes")).scalars()]
    assert secret not in blob
    key = get_settings().secret_key
    assert totp.decrypt_secret(blob, u.id, key) == secret
    assert totp.decrypt_secret(blob, make_user("b@example.org").id, key) is None
    assert totp.decrypt_secret(blob, u.id, "x" * 40) is None
    assert len(codes) == len(set(codes)) == 10 and set(hashes) == {totp.hash_recovery_code(c) for c in codes}


def test_login_needs_second_factor(client):
    make_user("a@example.org")
    login(client, "a@example.org")
    secret, _ = _enable(client)
    client.cookies.clear()
    body = {"email": "a@example.org", "password": PASSWORD}
    r = client.post(LOGIN, json=body)
    assert r.status_code == 401 and r.json()["error"]["code"] == "auth.mfa_required" and "set-cookie" not in r.headers
    # Yanlış parolada ikinci adımın varlığı sezdirilmez.
    r = client.post(LOGIN, json={**body, "password": "wrong-password"})
    assert r.json()["error"]["code"] == "auth.invalid_credentials"
    code = _code(secret)
    assert client.post(LOGIN, json={**body, "mfa_code": code}).status_code == 200
    # Aynı kod ikinci kez geçmez.
    r = client.post(LOGIN, json={**body, "mfa_code": code})
    assert r.status_code == 401 and r.json()["error"]["code"] == "auth.mfa_invalid"


def test_wrong_codes_lock_the_account(client):
    make_user("a@example.org")
    login(client, "a@example.org")
    secret, _ = _enable(client)
    body = {"email": "a@example.org", "password": PASSWORD}
    bad = "000000" if _code(secret) != "000000" else "111111"
    for _ in range(5):
        assert client.post(LOGIN, json={**body, "mfa_code": bad}).status_code == 401
    r = client.post(LOGIN, json={**body, "mfa_code": _code(secret)})
    assert r.status_code == 429


def test_recovery_code_works_once(client):
    make_user("a@example.org")
    login(client, "a@example.org")
    _, codes = _enable(client)
    body = {"email": "a@example.org", "password": PASSWORD, "mfa_code": codes[0].lower().replace("-", " ")}
    assert client.post(LOGIN, json=body).status_code == 200
    assert client.post(LOGIN, json=body).status_code == 401


def test_code_outside_window_rejected():
    s = totp.new_secret()
    now = time.time()
    step = totp.current_step(now)
    assert totp.matching_step(s, totp.code_at(s, step - 1), now=now) == step - 1
    assert totp.matching_step(s, totp.code_at(s, step - 1), now=now, after=step - 1) is None
    assert totp.matching_step(s, totp.code_at(s, step - 3), now=now) in (None, step - 1, step, step + 1)


def test_setup_needs_password_and_confirm_closes_other_sessions(client, app):
    from fastapi.testclient import TestClient

    make_user("a@example.org")
    login(client, "a@example.org")
    assert client.post(f"{MFA}/confirm", json={"code": "123456"}).json()["error"]["code"] == "auth.mfa_not_started"
    r = client.post(f"{MFA}/setup", json={"password": "wrong-password"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "auth.current_password_wrong"
    with TestClient(app) as other:
        login(other, "a@example.org")
        _enable(client)
        assert other.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me").json()["mfa_enabled"] is True
    assert client.post(f"{MFA}/setup", json={"password": PASSWORD}).status_code == 409


def test_new_recovery_codes_and_disable(client):
    make_user("a@example.org")
    login(client, "a@example.org")
    secret, old = _enable(client)
    r = client.post(f"{MFA}/recovery-codes", json={"password": PASSWORD, "code": _code(secret)})
    new = r.json()["recovery_codes"]
    assert not set(new) & set(old)
    assert client.post(f"{MFA}/disable", json={"password": PASSWORD, "code": old[0]}).status_code == 400
    assert client.post(f"{MFA}/disable", json={"password": PASSWORD, "code": new[0]}).status_code == 204
    assert client.get("/api/v1/auth/me").json()["mfa_enabled"] is False
    assert "auth.mfa_disable" in audit_actions("success")
    with get_engine().connect() as con:
        assert con.execute(text("SELECT count(*) FROM recovery_codes")).scalar() == 0


def test_mandatory_for_superadmin(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "superadmin_mfa_required", True)
    make_user("root@example.org", superadmin=True)
    login(client, "root@example.org")
    assert client.get("/api/v1/auth/me").json()["mfa_setup_required"] is True
    for path in ("/api/v1/admin/overview", "/api/v1/admin/users", "/api/v1/auth/sessions"):
        r = client.get(path)
        assert r.status_code == 403 and r.json()["error"]["code"] == "auth.mfa_setup_required"
    secret, _ = _enable(client)
    assert client.get("/api/v1/admin/overview").status_code == 200
    r = client.post(f"{MFA}/disable", json={"password": PASSWORD, "code": _code(secret)})
    assert r.status_code == 409 and r.json()["error"]["code"] == "auth.mfa_mandatory"


def test_not_mandatory_for_club_roles(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "superadmin_mfa_required", True)
    make_user("c@example.org", memberships=[(make_club(), "club_admin")])
    login(client, "c@example.org")
    assert client.get("/api/v1/auth/sessions").status_code == 200


def test_production_cannot_turn_requirement_off():
    base = dict(env="production", database_url="postgresql+psycopg://performetre_app:x@db/performetre",
                secret_key="k" * 48, cors_origins="https://example.org", cookie_secure=True, _env_file=None)
    Settings(**base, superadmin_mfa_required=True)
    with pytest.raises(ValidationError, match="SUPERADMIN_MFA_REQUIRED"):
        Settings(**base, superadmin_mfa_required=False)


def test_admin_resets_lost_device(client, app):
    from fastapi.testclient import TestClient

    u = make_user("a@example.org")
    root = make_user("root@example.org", superadmin=True)
    with TestClient(app) as user_client:
        login(user_client, "a@example.org")
        _enable(user_client)
        login(client, "root@example.org")
        assert client.post(f"/api/v1/admin/users/{root.id}/reset-mfa").status_code == 409
        assert client.post(f"/api/v1/admin/users/{u.id}/reset-mfa").status_code == 204
        assert user_client.get("/api/v1/auth/me").status_code == 401
        user_client.cookies.clear()
        login(user_client, "a@example.org")
    assert "admin.user_reset_mfa" in audit_actions("success")
