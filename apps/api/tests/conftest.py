"""
Test altyapısı: gerçek PostgreSQL (performetre_test), şema Alembic göçüyle kurulur
(göçün kendisi de test edilmiş olur); her testten önce tablolar boşaltılır.

Üretimdeki gibi iki rol: uygulama (API) `performetre_app` ile bağlanır ve RLS'e tabidir;
şema, temizlik ve test verisi kurulumu tablo sahibi `performetre` ile yapılır.

Adresler: PERFORMETRE_TEST_DATABASE_URL (sahip) ve PERFORMETRE_TEST_APP_DATABASE_URL (uygulama).
"""
from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

TEST_DB = os.environ.get(
    "PERFORMETRE_TEST_DATABASE_URL",
    "postgresql+psycopg://performetre:performetre_dev@localhost:5432/performetre_test",
)
TEST_APP_DB = os.environ.get(
    "PERFORMETRE_TEST_APP_DATABASE_URL",
    "postgresql+psycopg://performetre_app:performetre_app_dev@localhost:5432/performetre_test",
)
os.environ.update(
    PERFORMETRE_ENV="test",
    PERFORMETRE_DATABASE_URL=TEST_APP_DB,
    PERFORMETRE_MIGRATION_DATABASE_URL=TEST_DB,
    PERFORMETRE_COOKIE_SECURE="false",
    PERFORMETRE_SECRET_KEY="test-secret-key-that-is-long-enough-0123456789",
    PERFORMETRE_CORS_ORIGINS="http://localhost:3000",
    # Zorunluluk test_mfa.py'de açılarak denetlenir.
    PERFORMETRE_SUPERADMIN_MFA_REQUIRED="false",
)

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from performetre_api import text_service  # noqa: E402
from performetre_api.engine import overlay  # noqa: E402
from performetre_api.db import RlsContext, get_engine, new_session, set_rls_context  # noqa: E402
from performetre_api.main import create_app  # noqa: E402
from performetre_api.models import Club, Membership, User  # noqa: E402
from performetre_api.security.passwords import hash_password  # noqa: E402

API_DIR = Path(__file__).resolve().parents[1]
PASSWORD = "Correct-Horse-Battery-9"


@pytest.fixture(scope="session", autouse=True)
def _schema() -> None:
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "migrations"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


_owner_engine = create_engine(TEST_DB, connect_args={"options": "-c timezone=UTC"})

ALL_TABLES = ("system_settings, brand_logo, service_status, backup_runs, text_revisions, text_overrides, catalog_releases, catalog_draft, session_drafts, change_log, interest_surveys, test_results, test_sessions, studies, guardianships, athletes, "
              "audit_events, login_attempts, auth_sessions, recovery_codes, invitations, memberships, clubs, users")


def owner_session() -> Session:
    """Tablo sahibi rolle, sistem bağlamında oturum: test verisi kurmak ve doğrulamak için (RLS FORCE)."""
    db = Session(bind=_owner_engine, autoflush=False, expire_on_commit=False)
    set_rls_context(db, RlsContext.system())
    return db


@pytest.fixture(autouse=True)
def _clean() -> None:
    with _owner_engine.begin() as con:
        con.execute(text(f"TRUNCATE {ALL_TABLES} RESTART IDENTITY CASCADE"))
    overlay.reset()
    text_service.reset()


@pytest.fixture
def app():
    return create_app()


@pytest.fixture
def client(app) -> Iterator[TestClient]:
    with TestClient(app, base_url="http://testserver") as c:
        yield c


def make_club(code: str = "kulup-a", name: str = "Kulüp A") -> Club:
    db = new_session()
    try:
        club = Club(code=code, name=name)
        db.add(club)
        db.commit()
        return club
    finally:
        db.close()


def make_user(
    email: str = "user@example.org",
    *,
    superadmin: bool = False,
    active: bool = True,
    memberships: list[tuple[Club, str]] | None = None,
    must_change: bool = False,
) -> User:
    db = new_session()
    try:
        user = User(email=email, full_name="Test Kullanıcı", password_hash=hash_password(PASSWORD),
                    is_superadmin=superadmin, is_active=active, must_change_password=must_change)
        db.add(user)
        db.flush()
        for club, role in memberships or []:
            db.add(Membership(user_id=user.id, club_id=club.id, role=role))
        db.commit()
        return user
    finally:
        db.close()


def login(client: TestClient, email: str, password: str = PASSWORD) -> TestClient:
    """Web girişi yapar ve sonraki isteklerde CSRF başlığını otomatik gönderir."""
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    client.headers["X-CSRF-Token"] = client.cookies["pf_csrf"]
    return client


def audit_actions(outcome: str | None = None) -> list[str]:
    with get_engine().connect() as con:
        q = "SELECT action FROM audit_events" + (" WHERE outcome = :o" if outcome else "") + " ORDER BY id"
        return [r[0] for r in con.execute(text(q), {"o": outcome})]
