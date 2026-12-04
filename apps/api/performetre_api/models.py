"""
Faz 0 veri modeli: kimlik, kulüp, üyelik, oturum, giriş denemesi, denetim kaydı.

İlkeler
- Birincil anahtarlar UUID (sporcu adına bağlı eski kimlik hatası tekrarlanmaz).
- Zamanlar `timestamptz` (UTC).
- Kurallar veritabanında: benzersizlik, CHECK, yabancı anahtar. Uygulama hatası
  veriyi bozamaz.
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class ClubRole(str, enum.Enum):
    """Kulüp içi roller. Genel yetki (`is_superadmin`) kullanıcı üzerindedir."""

    CLUB_ADMIN = "club_admin"
    COACH = "coach"
    PARENT = "parent"


CLUB_ROLES = tuple(r.value for r in ClubRole)
LOCALES = ("tr", "en", "de", "fr", "es", "ru", "ar")


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_superadmin: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    preferred_locale: Mapped[str] = mapped_column(String(5), nullable=False, server_default=text("'tr'"))
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    memberships: Mapped[list[Membership]] = relationship(back_populates="user", cascade="all, delete-orphan")

    __table_args__ = (
        # E-posta büyük/küçük harf duyarsız benzersiz.
        Index("uq_users_email_lower", func.lower(email), unique=True),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint("length(trim(full_name)) > 0", name="full_name_not_blank"),
        CheckConstraint(f"preferred_locale IN {LOCALES!r}", name="preferred_locale_valid"),
    )


class Club(Base):
    __tablename__ = "clubs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    city: Mapped[str] = mapped_column(String(120), nullable=False, server_default=text("''"))
    country: Mapped[str] = mapped_column(String(2), nullable=False, server_default=text("'TR'"))
    # Kulüpler arası karşılaştırmaya katılım (karşılıklılık ilkesi; varsayılan kapalı).
    comparison_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()

    memberships: Mapped[list[Membership]] = relationship(back_populates="club", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("code ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="code_slug"),
        CheckConstraint("length(trim(name)) > 0", name="name_not_blank"),
        CheckConstraint("country ~ '^[A-Z]{2}$'", name="country_iso2"),
    )


class Membership(Base):
    __tablename__ = "memberships"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    club_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clubs.id", ondelete="CASCADE"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = _created_at()

    user: Mapped[User] = relationship(back_populates="memberships")
    club: Mapped[Club] = relationship(back_populates="memberships")

    __table_args__ = (
        UniqueConstraint("user_id", "club_id", name="uq_memberships_user_club"),
        CheckConstraint(f"role IN {CLUB_ROLES!r}", name="role_valid"),
    )


class AuthSession(Base):
    """
    Sunucu tarafı oturum. Token'ın kendisi saklanmaz; yalnız SHA-256 özeti.
    Çıkış ya da iptal = satır silinir (token anında geçersiz).
    """

    __tablename__ = "auth_sessions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False, unique=True)
    client: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = _created_at()
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str] = mapped_column(String(400), nullable=False, server_default=text("''"))

    user: Mapped[User] = relationship()

    __table_args__ = (CheckConstraint("client IN ('web', 'mobile')", name="client_valid"),)


class LoginAttempt(Base):
    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    ip: Mapped[str | None] = mapped_column(INET)
    succeeded: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        Index("ix_login_attempts_email_created", "email", "created_at"),
        Index("ix_login_attempts_ip_created", "ip", "created_at"),
    )


class AuditEvent(Base):
    """Değiştirilemez denetim kaydı: kim, ne yaptı, sonuç, nerede."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    actor_email: Mapped[str] = mapped_column(String(320), nullable=False, server_default=text("''"))
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    outcome: Mapped[str] = mapped_column(String(10), nullable=False)
    club_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("clubs.id", ondelete="SET NULL"))
    target_type: Mapped[str] = mapped_column(String(40), nullable=False, server_default=text("''"))
    target_id: Mapped[str] = mapped_column(String(80), nullable=False, server_default=text("''"))
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str] = mapped_column(String(400), nullable=False, server_default=text("''"))
    request_id: Mapped[str] = mapped_column(String(64), nullable=False, server_default=text("''"))
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))

    __table_args__ = (
        CheckConstraint("outcome IN ('success', 'denied', 'failure')", name="outcome_valid"),
        Index("ix_audit_events_occurred", "occurred_at"),
        Index("ix_audit_events_actor", "actor_user_id", "occurred_at"),
        Index("ix_audit_events_club", "club_id", "occurred_at"),
        Index("ix_audit_events_action", "action", "occurred_at"),
    )
