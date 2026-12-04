"""
Test altyapısı: gerçek PostgreSQL (performetre_test), şema Alembic göçüyle kurulur
(göçün kendisi de test edilmiş olur); her testten önce tablolar boşaltılır.

Veritabanı adresi: PERFORMETRE_TEST_DATABASE_URL (varsayılan yerel geliştirme).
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
os.environ.update(
    PERFORMETRE_ENV="test",
    PERFORMETRE_DATABASE_URL=TEST_DB,
    PERFORMETRE_COOKIE_SECURE="false",
    PERFORMETRE_SECRET_KEY="test-secret-key-that-is-long-enough-0123456789",
    PERFORMETRE_CORS_ORIGINS="http://localhost:3000",
)

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from performetre_api.db import get_engine, new_session  # noqa: E402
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


@pytest.fixture(autouse=True)
def _clean() -> None:
    with get_engine().begin() as con:
        con.execute(text("TRUNCATE audit_events, login_attempts, auth_sessions, memberships, clubs, users RESTART IDENTITY CASCADE"))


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
