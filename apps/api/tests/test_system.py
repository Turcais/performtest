"""Faz 4e: marka, SMTP, özellikler, yedek, sağlık ve denetimli kimliğe bürünme."""
from __future__ import annotations

import base64
import hashlib
import re
import smtplib
import struct
import zlib
from datetime import timedelta
from pathlib import Path
from typing import get_args

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from performetre_api import email_service, health_service
from performetre_api.accents import Accent
from performetre_api.auth import utcnow
from performetre_api.config import get_settings
from performetre_api.db import get_engine
from performetre_api.models import AuditEvent, AuthSession, BackupRun, ServiceStatus, SystemSetting

from .conftest import PASSWORD, audit_actions, login, make_club, make_user, owner_session
from .test_athlete_write import CHILD
from .test_team import make_athlete

SYS = "/api/v1/admin/system"
SMTP = {"enabled": True, "host": "smtp.example.org", "port": 587, "security": "starttls", "username": "u",
        "password": "gizli-parola", "from_email": "bilgi@example.org", "from_name": ""}


@pytest.fixture
def admin(client):
    make_user("admin@example.org", superadmin=True)
    return login(client, "admin@example.org")


@pytest.fixture
def second(app):
    with TestClient(app, base_url="http://testserver") as c:
        yield c


def png(w=64, h=32) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(b"\0" + b"\0" * w for _ in range(h)))) + chunk(b"IEND", b""))


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def last_audit(action: str) -> AuditEvent:
    db = owner_session()
    try:
        return db.scalars(select(AuditEvent).where(AuditEvent.action == action).order_by(AuditEvent.id.desc())).first()
    finally:
        db.close()


def owner_add(*rows) -> None:
    db = owner_session()
    try:
        db.add_all(rows)
        db.commit()
    finally:
        db.close()


# ── Marka ──────────────────────────────────────────────────────────────────


def test_accents_match_tokens():
    src = (Path(__file__).resolve().parents[3] / "packages/tokens/src/index.ts").read_text()
    block = src[src.index("export const accents"):]
    names = re.findall(r"^  (\w+): \{$", block[:block.index("\n} as const")], re.M)
    assert tuple(names) == get_args(Accent)


def test_brand_public_read_admin_write(admin, second):
    assert second.get("/api/v1/brand").json() == {"org_name": "", "accent": "petrol", "logo_version": None}
    assert admin.put(f"{SYS}/brand", json={"org_name": "Örnek Akademi", "accent": "indigo"}).status_code == 200
    r = admin.put(f"{SYS}/brand/logo", json={"content_base64": b64(png())})
    assert r.status_code == 200, r.text
    brand = second.get("/api/v1/brand").json()
    assert brand["org_name"] == "Örnek Akademi" and brand["accent"] == "indigo"
    logo = second.get("/api/v1/brand/logo", params={"v": brand["logo_version"]})
    assert logo.content == png() and logo.headers["content-type"] == "image/png" and "immutable" in logo.headers["cache-control"]
    assert "immutable" not in second.get("/api/v1/brand/logo?v=eski").headers["cache-control"]
    assert admin.delete(f"{SYS}/brand/logo").json()["logo_version"] is None
    assert second.get("/api/v1/brand/logo").status_code == 404
    assert admin.put(f"{SYS}/brand", json={"org_name": "a\nb", "accent": "petrol"}).status_code == 422
    assert admin.put(f"{SYS}/brand", json={"org_name": "", "accent": "#ff0000"}).status_code == 422


@pytest.mark.parametrize("data,code", [
    (b'<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>', "system.logo_invalid"),
    (b"\x89PNG\r\n\x1a\n" + b"x" * 60, "system.logo_invalid"),
    (png(4000, 20), "system.logo_dimensions"),
    (png(8, 8), "system.logo_dimensions"),
    (b"\x00" * (512 * 1024 + 1), "system.logo_too_large"),
])
def test_logo_is_checked_by_content(admin, data, code):
    r = admin.put(f"{SYS}/brand/logo", json={"content_base64": b64(data)})
    assert r.status_code == 422 and r.json()["error"]["code"] == code


def test_brand_appears_on_reports(admin):
    club = make_club()
    athlete = make_athlete(club)
    admin.put(f"{SYS}/brand", json={"org_name": "Kurum <b>A</b>", "accent": "petrol"})
    admin.put(f"{SYS}/brand/logo", json={"content_base64": b64(png())})
    for url in (f"/api/v1/athletes/{athlete}/reports/parent", f"/api/v1/athletes/{athlete}/reports/coach",
                f"/api/v1/clubs/{club.id}/reports/club"):
        r = admin.get(url)
        assert r.status_code == 200, r.text
        head = r.text[r.text.index('<div class="sp-kimlik">'):][:600]
        assert "Kurum &lt;b&gt;A&lt;/b&gt;" in head and "data:image/png;base64," in head


# ── SMTP ───────────────────────────────────────────────────────────────────


class FakeSMTP:
    sent: list = []
    calls: list = []
    fail: Exception | None = None

    def __init__(self, host, port, timeout=None, context=None):
        FakeSMTP.calls.append((host, port))

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return None

    def starttls(self, context=None):
        assert context is not None and context.check_hostname
        FakeSMTP.calls.append("starttls")

    def login(self, user, password):
        FakeSMTP.calls.append((user, password))
        if FakeSMTP.fail:
            raise FakeSMTP.fail

    def send_message(self, message):
        assert "starttls" in FakeSMTP.calls
        FakeSMTP.sent.append(message)


@pytest.fixture
def smtp(monkeypatch):
    FakeSMTP.sent, FakeSMTP.calls, FakeSMTP.fail = [], [], None
    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", FakeSMTP)
    return FakeSMTP


def test_smtp_password_is_sealed_and_never_returned(admin):
    r = admin.put(f"{SYS}/smtp", json=SMTP)
    assert r.status_code == 200, r.text
    assert r.json()["has_password"] is True and "gizli-parola" not in r.text and "sealed" not in r.text
    db = owner_session()
    raw = str(db.scalar(select(SystemSetting.value).where(SystemSetting.key == "smtp")))
    db.close()
    assert "gizli-parola" not in raw
    assert "gizli-parola" not in str(last_audit("system.smtp").details)
    keep = {k: v for k, v in SMTP.items() if k != "password"}
    assert admin.put(f"{SYS}/smtp", json={**keep, "from_name": "Kulüp"}).json()["has_password"] is True
    # Kayıtlı parola başka bir sunucuya gönderilemez.
    r = admin.put(f"{SYS}/smtp", json={**keep, "host": "saldirgan.example.net"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "system.smtp_password_required"
    assert admin.put(f"{SYS}/smtp", json={**SMTP, "password": ""}).json()["has_password"] is False
    for bad in ({"port": 22}, {"security": "none"}, {"host": "a b"}, {"from_name": "x\r\nBcc: y"}):
        assert admin.put(f"{SYS}/smtp", json={**SMTP, **bad}).status_code == 422


def test_smtp_test_goes_only_to_own_address(admin, smtp):
    r = admin.post(f"{SYS}/smtp/test")
    assert r.status_code == 409 and r.json()["error"]["code"] == "system.email_not_configured"
    admin.put(f"{SYS}/smtp", json=SMTP)
    r = admin.post(f"{SYS}/smtp/test")
    assert r.status_code == 200 and r.json()["last_ok"] is True
    assert [m["To"] for m in smtp.sent] == ["admin@example.org"] and ("u", "gizli-parola") in smtp.calls
    smtp.fail = smtplib.SMTPAuthenticationError(535, b"5.7.8 gizli sunucu yaniti")
    r = admin.post(f"{SYS}/smtp/test")
    assert r.status_code == 409 and r.json()["error"]["code"] == "system.email_auth" and "gizli sunucu" not in r.text
    assert admin.get(f"{SYS}/smtp").json()["last_code"] == "auth"


def test_invitation_email(admin, app, second, smtp, monkeypatch):
    club = make_club(name="Kulüp & Co")
    make_user("yonetici@example.org", memberships=[(club, "club_admin")])
    login(second, "yonetici@example.org")
    url = f"/api/v1/clubs/{club.id}/invitations"
    first = second.post(url, json={"email": "a@example.org", "role": "coach", "locale": "de"}).json()
    assert first["email"] == "off" and not smtp.sent

    admin.put(f"{SYS}/smtp", json=SMTP)
    r = second.post(url, json={"email": "b@example.org", "role": "parent", "locale": "de"}).json()
    assert r["email"] == "sent"
    m = smtp.sent[0]
    plain, rich = (p.get_content() for p in m.iter_parts())
    link = f"{get_settings().web_url}/de/invite#{r['token']}"
    assert m["To"] == "b@example.org" and "Einladung" in m["Subject"] and link in plain and link in rich
    assert "Kulüp &amp; Co" in rich and "Elternteil" in plain
    assert "http" not in rich.replace(link, "")  # uzak görsel / izleme yok

    # Gönderilemezse davet durur ve bağlantı yine döner; token denetim kaydına girmez.
    smtp.fail = smtplib.SMTPServerDisconnected("x")
    r = second.post(url, json={"email": "c@example.org", "role": "coach", "locale": "tr"})
    assert r.status_code == 201 and r.json()["email"] == "failed" and r.json()["token"]
    ev = last_audit("club.invite_email")
    assert ev.outcome == "failure" and ev.details["result"] == "connect" and r.json()["token"] not in str(ev.details)
    # Aynı adrese saatte en çok 3 gönderim denemesi.
    smtp.fail = None
    results = [second.post(f"{url}/{r.json()['invitation']['id']}/renew").json()["email"] for _ in range(3)]
    assert results == ["sent", "sent", "limited"]


# ── Özellikler ─────────────────────────────────────────────────────────────


def test_features_are_enforced_by_api(admin, second):
    club = make_club()
    athlete = make_athlete(club)
    make_user("koc@example.org", memberships=[(club, "coach")])
    login(second, "koc@example.org")
    assert second.get("/api/v1/auth/me").json()["features"]["athlete_import"] is True
    off = dict.fromkeys(("club_comparison", "parent_reports", "server_pdf", "athlete_import", "camera_measurement"), False)
    assert admin.put(f"{SYS}/features", json=off).status_code == 200
    assert last_audit("system.features").details == off
    assert second.get("/api/v1/auth/me").json()["features"] == off
    blocked = [
        second.get(f"/api/v1/clubs/{club.id}/comparison/clubs/options"),
        second.post(f"/api/v1/clubs/{club.id}/comparison/clubs", json={"test": "x", "variable": "y"}),
        second.post(f"/api/v1/clubs/{club.id}/athletes/import/parse", json={"filename": "a.csv", "content_base64": "QUFB"}),
        second.get(f"/api/v1/athletes/{athlete}/reports/coach?format=pdf"),
        second.get(f"/api/v1/athletes/{athlete}/reports/parent?format=pdf"),
        second.get(f"/api/v1/clubs/{club.id}/reports/club?format=pdf"),
    ]
    for r in blocked:
        assert r.status_code == 403 and r.json()["error"]["code"] == "features.disabled", r.text
    # Veli raporu kapalıyken antrenör önizlemesi sürer; veli kendi çocuğununkini açamaz.
    assert second.get(f"/api/v1/athletes/{athlete}/reports/parent").status_code == 200
    second.cookies.clear()
    assert second.get(f"/api/v1/clubs/{club.id}/comparison/clubs/options").status_code == 401


def test_parent_reports_off_blocks_parent(admin, second):
    from performetre_api.models import Guardianship
    club = make_club()
    athlete = make_athlete(club)
    parent = make_user("veli@example.org", memberships=[(club, "parent")])
    owner_add(Guardianship(user_id=parent.id, athlete_id=athlete, club_id=club.id))
    login(second, "veli@example.org")
    url = f"/api/v1/athletes/{athlete}/reports/parent"
    assert second.get(url).status_code == 200
    admin.put(f"{SYS}/features", json={"club_comparison": True, "parent_reports": False, "server_pdf": True, "athlete_import": True, "camera_measurement": True})
    assert second.get(url).json()["error"]["code"] == "features.disabled"


# ── Yedek ──────────────────────────────────────────────────────────────────


def beat() -> None:
    owner_add(ServiceStatus(name="backup", ok=True, detail="idle", seen_at=utcnow()))


def test_backup_request_needs_live_worker_and_is_single(admin):
    assert admin.post(f"{SYS}/backups").json()["error"]["code"] == "system.backup_worker_down"
    beat()
    r = admin.post(f"{SYS}/backups")
    assert r.status_code == 202 and r.json()["status"] == "queued"
    assert admin.post(f"{SYS}/backups").json()["error"]["code"] == "system.backup_already_running"
    out = admin.get(f"{SYS}/backups").json()
    assert out["worker_alive"] and len(out["runs"]) == 1 and out["config"] == {"enabled": True, "hour": 3, "keep_days": 14}
    assert admin.put(f"{SYS}/backups/config", json={"enabled": True, "hour": 24, "keep_days": 1}).status_code == 422
    assert admin.put(f"{SYS}/backups/config", json={"enabled": False, "hour": 1, "keep_days": 30}).status_code == 200


def test_api_role_cannot_forge_backup_result(admin):
    beat()
    admin.post(f"{SYS}/backups")
    from sqlalchemy.exc import ProgrammingError
    for sql in ("UPDATE backup_runs SET status = 'failed'", "DELETE FROM backup_runs",
                "INSERT INTO backup_runs (kind, file_name) VALUES ('manual', 'x')"):
        with get_engine().connect() as con, pytest.raises(ProgrammingError):
            con.execute(text(sql))


def test_backup_download_requires_reauth(admin, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "backup_dir", str(tmp_path))
    name, data = "performetre_20261222-030000_0a1b2c3d.dump", b"PGDMP-deneme"
    (tmp_path / name).write_bytes(data)
    run = BackupRun(kind="scheduled", status="done", file_name=name, size_bytes=len(data),
                    sha256=hashlib.sha256(data).hexdigest(), finished_at=utcnow())
    owner_add(run)
    url = f"{SYS}/backups/{run.id}/download"
    assert admin.post(url, json={"password": "yanlis"}).json()["error"]["code"] == "auth.current_password_wrong"
    assert last_audit("system.backup_download").outcome == "failure"
    r = admin.post(url, json={"password": PASSWORD})
    assert r.status_code == 200 and r.content == data and name in r.headers["content-disposition"]
    assert last_audit("system.backup_download").details["file"] == name
    (tmp_path / name).unlink()
    assert admin.post(url, json={"password": PASSWORD}).status_code == 404


def test_file_name_cannot_carry_a_path():
    from sqlalchemy.exc import IntegrityError
    with pytest.raises(IntegrityError):
        owner_add(BackupRun(kind="manual", status="done", file_name="../../etc/passwd", size_bytes=1, sha256="x"))


# ── Sağlık ─────────────────────────────────────────────────────────────────


def test_health(admin):
    checks = {c["name"]: c for c in admin.get(f"{SYS}/health").json()["checks"]}
    assert checks["database"]["status"] == "ok" and checks["database"]["data"]["size_bytes"] > 0
    assert checks["migrations"]["code"] == "ok" and checks["migrations"]["data"]["expected"] == health_service.migration_head()
    assert checks["backup"]["code"] == "worker_down" and checks["email"]["status"] == "off"
    beat()
    assert {c["name"]: c for c in admin.get(f"{SYS}/health").json()["checks"]}["backup"]["code"] == "never"
    owner_add(BackupRun(kind="scheduled", status="failed", finished_at=utcnow(), error="disk"))
    assert {c["name"]: c for c in admin.get(f"{SYS}/health").json()["checks"]}["backup"]["code"] == "failed"


# ── Kimliğe bürünme ────────────────────────────────────────────────────────


@pytest.fixture
def coach_view(admin):
    club = make_club()
    other = make_club("kulup-b", "Kulüp B")
    athlete, hidden = make_athlete(club), make_athlete(other, "Gizli")
    coach = make_user("koc@example.org", memberships=[(club, "coach")], must_change=True)
    r = admin.post(f"/api/v1/admin/users/{coach.id}/impersonate", json={"reason": "Destek talebi 42"})
    assert r.status_code == 200, r.text
    return admin, club, other, athlete, hidden, coach


def test_impersonation_sees_exactly_what_the_user_sees(coach_view):
    c, club, other, athlete, hidden, coach = coach_view
    me = c.get("/api/v1/auth/me").json()
    assert me["email"] == "koc@example.org" and me["is_superadmin"] is False and me["must_change_password"] is False
    assert me["impersonation"]["admin_name"] == "Test Kullanıcı"
    assert c.get(f"/api/v1/athletes/{athlete}").status_code == 200
    assert c.get(f"/api/v1/athletes/{hidden}").status_code == 404
    assert c.get(f"/api/v1/clubs/{other.id}/athletes").status_code in (403, 404)
    assert c.get("/api/v1/admin/users").status_code == 403
    assert c.get("/api/v1/auth/sessions").json() == []


def test_impersonation_is_read_only(coach_view):
    c, club, _, athlete, _, _ = coach_view
    attempts = [
        c.post(f"/api/v1/clubs/{club.id}/athletes", json={**CHILD, "confirm_warnings": True}),
        c.post(f"/api/v1/athletes/{athlete}/archive"),
        c.patch("/api/v1/auth/me", json={"full_name": "Başka Ad"}),
        c.post("/api/v1/auth/password", json={"current_password": PASSWORD, "new_password": "Blue-Lantern-River-7"}),
        c.post("/api/v1/auth/mfa/setup", json={"password": PASSWORD}),
        c.post(f"/api/v1/clubs/{club.id}/session-drafts", json={}),
    ]
    codes = [(r.status_code, r.json()["error"]["code"]) for r in attempts]
    assert codes[:5] == [(403, "auth.impersonation_read_only")] * 5, codes
    assert codes[5][0] in (403, 422)
    db = owner_session()
    assert db.scalar(text("SELECT count(*) FROM athletes")) == 2
    assert db.scalar(text("SELECT count(*) FROM athletes WHERE archived_at IS NOT NULL")) == 0
    db.close()


def test_every_write_route_is_refused_while_impersonating(coach_view, app):
    """Yeni yazma ucu unutulmasın: hiçbir veri tablosu bürünmüşken değişmez."""
    c, *_ = coach_view
    tables = [t for t in ("athletes", "test_results", "session_drafts", "memberships", "invitations", "users",
                          "guardianships", "system_settings", "text_overrides", "catalog_draft", "change_log", "login_attempts")]

    def snapshot():
        db = owner_session()
        try:
            return {t: db.scalar(text(f"SELECT md5(coalesce(string_agg(x::text, '|' ORDER BY x::text), '')) FROM {t} x"))
                    for t in tables}
        finally:
            db.close()

    before = snapshot()
    for route in app.routes:
        for method in getattr(route, "methods", None) or ():
            if method in ("GET", "HEAD", "OPTIONS") or route.path in (
                    "/api/v1/auth/logout", "/api/v1/auth/impersonation/stop", "/api/v1/auth/login",
                    "/api/v1/invitations/preview", "/api/v1/invitations/register"):
                continue
            path = re.sub(r"\{[^}]*\}", "00000000-0000-0000-0000-000000000000", route.path)
            r = c.request(method, path, json={})
            assert r.status_code >= 400 or "check" in path or "options" in path or "warnings" in path, (method, path, r.status_code)
    assert snapshot() == before
    assert c.get("/api/v1/auth/me").json()["impersonation"]


def test_impersonated_actions_are_logged_as_the_admin(coach_view):
    c, club, *_, coach = coach_view
    assert last_audit("admin.impersonate_start").details["reason"] == "Destek talebi 42"
    assert c.get(f"/api/v1/clubs/{club.id}/comparison/clubs/options").status_code == 200
    assert c.get("/api/v1/admin/users").status_code == 403  # reddedilen erişim kaydı
    db = owner_session()
    ev = db.scalars(select(AuditEvent).where(AuditEvent.outcome == "denied").order_by(AuditEvent.id.desc())).first()
    db.close()
    assert ev.actor_email == "admin@example.org" and ev.details["impersonating"]["user_id"] == str(coach.id)
    assert c.post("/api/v1/auth/impersonation/stop").status_code == 204
    me = c.get("/api/v1/auth/me").json()
    assert me["email"] == "admin@example.org" and me["impersonation"] is None
    stop = last_audit("admin.impersonate_stop")
    assert stop.actor_email == "admin@example.org" and stop.target_id == str(coach.id)
    assert c.get("/api/v1/admin/users").status_code == 200


def test_impersonation_expires_once_then_returns_to_admin(coach_view):
    c, *_ = coach_view
    db = owner_session()
    db.query(AuthSession).update({"impersonation_expires_at": utcnow() - timedelta(seconds=1)})
    db.commit()
    db.close()
    r = c.get("/api/v1/dashboard")
    assert r.status_code == 409 and r.json()["error"]["code"] == "auth.impersonation_ended"
    assert c.get("/api/v1/auth/me").json()["email"] == "admin@example.org"


def test_impersonation_limits(admin, second, app):
    root = make_user("ikinci@example.org", superadmin=True)
    passive = make_user("pasif@example.org", active=False)
    coach = make_user("koc@example.org", memberships=[(make_club(), "coach")])
    me = admin.get("/api/v1/auth/me").json()["id"]
    for uid in (root.id, passive.id, me):
        r = admin.post(f"/api/v1/admin/users/{uid}/impersonate", json={"reason": "deneme gerekçesi"})
        assert r.status_code == 409 and r.json()["error"]["code"] == "admin.cannot_impersonate"
    assert admin.post(f"/api/v1/admin/users/{coach.id}/impersonate", json={"reason": "  a  "}).status_code == 422
    login(second, "koc@example.org")
    assert second.post(f"/api/v1/admin/users/{coach.id}/impersonate", json={"reason": "yetkisiz deneme"}).status_code == 403


def test_impersonation_ends_when_target_deactivated_and_logout_kills_session(coach_view):
    c, *_, coach = coach_view
    db = owner_session()
    db.execute(text("UPDATE users SET is_active = false WHERE id = :i"), {"i": coach.id})
    db.commit()
    db.close()
    assert c.get("/api/v1/auth/me").status_code == 409
    assert c.get("/api/v1/auth/me").json()["is_superadmin"] is True


def test_logout_while_impersonating(coach_view):
    c, *_ = coach_view
    assert c.post("/api/v1/auth/logout").status_code == 204
    assert last_audit("auth.logout").actor_email == "admin@example.org"
    assert c.get("/api/v1/auth/me").status_code == 401
    assert "admin.impersonate_start" in audit_actions()
